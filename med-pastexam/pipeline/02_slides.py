"""授業スライドPDFをページ単位のテキストにして work/slides.json に保存する（解答の出典検索に使う）。
入力: input/slides/*.pdf   出力: work/slides.json
使い方: python pipeline/02_slides.py [--ocr-empty]
ファイル名は「講義名.pdf」(例: 循環器_03_心不全.pdf)。この名前が出典として画面に表示されます。
文字が取れないページ(画像だけのスライド)は --ocr-empty を付けるとAIで読み取ります。
"""
import argparse
import io
import json

from pypdf import PdfReader, PdfWriter

from common import INPUT, WORK, claude, pdf_block

MIN_CHARS = 20  # これより少ないページは「画像スライド」とみなす


def ocr_page(reader, p):
    w = PdfWriter()
    w.add_page(reader.pages[p])
    buf = io.BytesIO()
    w.write(buf)
    return claude([pdf_block(buf.getvalue()), {"type": "text", "text":
                   "このスライド1枚の文字(図中の語句も)を、読めた通りに書き起こしてください。説明や前置きは不要です。"}],
                  max_tokens=2000).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ocr-empty", action="store_true", help="文字が取れないページをAIで読む")
    args = ap.parse_args()

    pdfs = sorted((INPUT / "slides").glob("*.pdf"))
    if not pdfs:
        raise SystemExit("input/slides/ にスライドPDFを入れてください")
    WORK.mkdir(exist_ok=True)
    out = WORK / "slides.json"
    old = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
    cache = {s["id"]: s for s in old}

    pages = []
    for pdf in pdfs:
        reader = PdfReader(str(pdf))
        lecture = pdf.stem
        empty = 0
        for i, page in enumerate(reader.pages):
            sid = f"{lecture}#{i + 1}"
            text = " ".join((page.extract_text() or "").split())
            if len(text) < MIN_CHARS and args.ocr_empty:
                text = cache.get(sid, {}).get("text", "") if len(cache.get(sid, {}).get("text", "")) >= MIN_CHARS \
                    else " ".join(ocr_page(reader, i).split())
            if len(text) < MIN_CHARS:
                empty += 1
            pages.append({"id": sid, "lecture": lecture, "page": i + 1, "text": text})
        note = f"（文字なし {empty}枚。--ocr-empty で読み取れます）" if empty and not args.ocr_empty else ""
        print(f"{pdf.name}: {len(reader.pages)}枚 {note}")
    out.write_text(json.dumps(pages, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"-> {out} （計{len(pages)}枚）")


if __name__ == "__main__":
    main()
