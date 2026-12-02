"""各問題に対し、授業スライドを検索して根拠つきで解答・解説をAIに作らせる。
入力: work/exams/*.json（01_ocr.py の出力、または別チャットで作った同形式のファイル）, work/slides.json
出力: work/answers/<試験ファイル名>.json   （問題ごとに保存。途中で止めても続きから再開できます）
      exams/<試験ファイル名>.json          （解答を埋め込んだ問題ファイル。これをGitHubに上げる）
使い方: python pipeline/03_answer.py [--topk 6]

出典のごまかし防止:
  - AIには「渡したスライドのIDだけを出典にしてよい」と指示
  - 返ってきた出典IDが渡したものか、引用文がそのスライド本文に実在するかをプログラムで検査
  - 検査に落ちた出典は verified=false にして画面で「未確認」と表示
"""
import argparse
import json
import re

from common import ROOT, WORK, Index, claude, extract_json

SYSTEM = ("あなたは医学部の教員です。学生向けの過去問解説を書きます。"
          "授業スライドに根拠がある場合は必ずそれを出典に挙げ、根拠が無い場合は無理にこじつけず正直にそう答えます。")

PROMPT = """次の問題に答えてください。

# 問題
{question}

# 授業スライド候補（この中のIDだけを出典に使えます）
{slides}

# 出力（JSONオブジェクトのみ。説明文は不要）
{{
  "answer": ["正解の選択肢キー（複数可）。記述式なら模範解答を文字列1つで配列に入れる"],
  "explanation": "解説（なぜ正解か、他の選択肢がなぜ誤りか）。日本語で簡潔に",
  "sources": [{{"slide_id": "候補のID", "quote": "そのスライド本文からの短い抜き出し(40字以内、一字一句そのまま)"}}],
  "in_slides": true,
  "confidence": "high / medium / low"
}}

ルール:
- 出典は候補スライドに本当に書いてあるものだけ。quoteは候補本文からそのまま抜き出す。
- スライドに根拠が見つからない場合は sources を空配列、in_slides を false にし、一般的な医学知識で解説する。
- 問題文が途中で切れている・読み取り不能で判断できない場合は confidence を low にし、解説にその旨を書く。"""


def norm(s):
    return re.sub(r"\s+", "", s or "")


def fmt_question(q):
    s = q["text"]
    for c in q.get("choices") or []:
        s += f"\n{c['key']}. {c['text']}"
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topk", type=int, default=6, help="検索で渡すスライド枚数")
    args = ap.parse_args()

    slides_path = WORK / "slides.json"
    if not slides_path.exists():
        raise SystemExit("先に python pipeline/02_slides.py を実行してください")
    slides = json.loads(slides_path.read_text(encoding="utf-8"))
    by_id = {s["id"]: s for s in slides}
    idx = Index([s["text"] for s in slides])

    out_dir = WORK / "answers"
    out_dir.mkdir(exist_ok=True)
    for f in sorted((WORK / "exams").glob("*.json")):
        exam = json.loads(f.read_text(encoding="utf-8"))
        out = out_dir / f.name
        done = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
        for n, q in enumerate(exam["questions"]):
            key = str(q.get("qno") or n + 1)
            if key in done:
                continue
            qtext = fmt_question(q)
            hits = [slides[i] for s, i in idx.query(qtext, args.topk) if s > 0]
            cand = "\n".join(f"[{h['id']}] {h['text'][:900]}" for h in hits) or "（候補なし）"
            print(f"{f.name} 問{key} (候補{len(hits)}枚)")
            res = extract_json(claude(PROMPT.format(question=qtext, slides=cand),
                                      system=SYSTEM, max_tokens=3000))
            allowed = {h["id"] for h in hits}
            for s in res.get("sources", []):
                sid = s.get("slide_id")
                s["verified"] = bool(sid in allowed and s.get("quote") and
                                     norm(s["quote"]) in norm(by_id[sid]["text"]))
                if sid in by_id:
                    s["lecture"], s["page"] = by_id[sid]["lecture"], by_id[sid]["page"]
            res["in_slides"] = bool(res.get("sources")) and res.get("in_slides", True)
            done[key] = res
            out.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
        # GitHubに上げる用: 解答を埋め込んだ問題ファイルを exams/ に書き出す
        for n, q in enumerate(exam["questions"]):
            if str(q.get("qno") or n + 1) in done:
                q["ai"] = done[str(q.get("qno") or n + 1)]
        (ROOT / "exams").mkdir(exist_ok=True)
        (ROOT / "exams" / f.name).write_text(json.dumps(exam, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  -> exams/{f.name}（GitHubに上げるファイル）")
    print("完了")


if __name__ == "__main__":
    main()
