"""過去問スキャンPDFを Claude(画像読み取り) で文字起こしし、問題単位のJSONにする。
入力: input/exams/*.pdf   出力: work/exams/<ファイル名>.json
使い方: python pipeline/01_ocr.py [--chunk 6]
ファイル名は「科目_年度_試験名.pdf」(例: 内科学_2024_本試験.pdf) にすると科目・年度が自動で入ります。
"""
import argparse
import io
import json

from pypdf import PdfReader, PdfWriter

from common import INPUT, WORK, claude, extract_json, pdf_block

SYSTEM = "あなたは医学部の試験問題を正確に文字起こしする専門家です。推測で内容を補わず、読めた通りに書き起こします。"

PROMPT = """添付PDFは医学部の過去問のスキャンです。含まれる問題をすべて文字起こしし、次のJSON配列だけを出力してください（説明文は不要）。

[{
  "qno": "問題番号(例: 12, 3-2)。不明なら null",
  "format": "choice(選択式) / free(記述・穴埋め)",
  "text": "問題文(図表の内容は[図: 〜の説明]として簡潔に書く)",
  "choices": [{"key": "A", "text": "選択肢本文"}],
  "given_answer": "PDFに正解が書かれていればその値、なければ null",
  "uncertain": "読み取りに自信がない箇所があれば true"
}]

注意:
- 選択肢のキーは原文の表記(a〜e, 1〜5, ア〜オ 等)をそのまま使う。
- 前ページから続く問題・次ページに続く問題は、見えている部分だけを書き、"text" の末尾に「(続く)」を付ける。
- 医学用語・薬剤名・数値・単位は特に正確に。
- 問題が1つも無いページ(表紙など)は無視する。"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunk", type=int, default=6, help="1回に読むページ数")
    args = ap.parse_args()

    out_dir = WORK / "exams"
    out_dir.mkdir(parents=True, exist_ok=True)
    pdfs = sorted((INPUT / "exams").glob("*.pdf"))
    if not pdfs:
        raise SystemExit("input/exams/ にPDFを入れてください")

    for pdf in pdfs:
        out = out_dir / (pdf.stem + ".json")
        if out.exists():
            print(f"skip (済): {pdf.name}")
            continue
        reader = PdfReader(str(pdf))
        n = len(reader.pages)
        questions = []
        for start in range(0, n, args.chunk):
            w = PdfWriter()
            for p in range(start, min(start + args.chunk, n)):
                w.add_page(reader.pages[p])
            buf = io.BytesIO()
            w.write(buf)
            print(f"{pdf.name}: p.{start + 1}-{min(start + args.chunk, n)} / {n}")
            text = claude([pdf_block(buf.getvalue()), {"type": "text", "text": PROMPT}],
                          system=SYSTEM, max_tokens=12000)
            for q in extract_json(text):
                q["page_range"] = [start + 1, min(start + args.chunk, n)]
                questions.append(q)
        questions = merge_continued(questions)
        parts = pdf.stem.split("_")
        meta = {"subject": parts[0] if parts else "", "year": parts[1] if len(parts) > 1 else "",
                "exam": "_".join(parts[2:]) if len(parts) > 2 else "", "file": pdf.name}
        out.write_text(json.dumps({"meta": meta, "questions": questions},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  -> {len(questions)}問 {out.name}")


def merge_continued(qs):
    """チャンク境界で分断された「(続く)」問題を、同じ番号の次の断片と結合する"""
    merged = []
    for q in qs:
        if merged and merged[-1]["text"].rstrip().endswith("(続く)") and (
                q.get("qno") in (None, merged[-1].get("qno"))):
            prev = merged[-1]
            prev["text"] = prev["text"].rstrip()[:-4].rstrip() + "\n" + q["text"]
            prev["choices"] = (prev.get("choices") or []) + (q.get("choices") or [])
            prev["given_answer"] = prev.get("given_answer") or q.get("given_answer")
        else:
            merged.append(q)
    return merged


if __name__ == "__main__":
    main()
