"""問題・AI解答をまとめ、類題をグループ化して、サイト用データ docs/data/ を作る（API不要）。
入力: exams/*.json, work/exams/*.json, work/answers/*.json(あれば), work/slides.json(あれば)
出力: docs/data/index.json（試験一覧）, docs/data/exams/*.json（問題本体）
使い方: python pipeline/04_build.py [--threshold 0.4]

類題のまとめ方: 新しい年度から順に、「まだどこにも属していない問題」を代表にして、
文章が似ている(TF-IDFコサイン類似度 >= しきい値)問題をその仲間にします。
画面では代表だけを出題し、仲間は「その他の問題検討」に参考として表示します。
"""
import argparse
import json
import re
import shutil

from common import DOCS, ROOT, WORK, Index


def safe(s):
    return re.sub(r"[^\w\-]+", "_", s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--threshold", type=float, default=0.4, help="類題とみなす類似度(0〜1)。高いほど厳しい")
    args = ap.parse_args()

    # exams/ (GitHubに上げる問題ファイル。解答込みでも可) と work/exams/ (01_ocr.pyの出力)。同名はwork側を優先
    srcs = {f.stem: f for f in sorted((ROOT / "exams").glob("*.json"))}
    srcs.update({f.stem: f for f in sorted((WORK / "exams").glob("*.json"))})
    files = [srcs[k] for k in sorted(srcs)]
    if not files:  # まだ問題が無い（最初の公開時など）: 空のデータを作って正常終了
        (DOCS / "data").mkdir(parents=True, exist_ok=True)
        (DOCS / "data" / "index.json").write_text('{"exams": []}', encoding="utf-8")
        print("問題ファイルがまだありません（空のデータを作成）")
        return

    all_q = []
    exams = []
    for f in files:
        exam = json.loads(f.read_text(encoding="utf-8"))
        meta = exam.get("meta", {})
        ans_path = WORK / "answers" / f.name
        answers = json.loads(ans_path.read_text(encoding="utf-8")) if ans_path.exists() else {}
        exam_id = safe(f.stem)
        qs = []
        for n, q in enumerate(exam["questions"]):
            key = str(q.get("qno") or n + 1)
            ai = answers.get(key) or q.get("ai")  # 03_answer.pyの結果、無ければ問題ファイルに埋め込まれた解答
            item = {
                "id": f"{exam_id}:{key}",
                "qno": key,
                "format": q.get("format", "choice"),
                "text": q["text"],
                "choices": q.get("choices") or [],
                "official_answer": q.get("given_answer"),
                "uncertain": bool(q.get("uncertain")),
                "ai": None,
            }
            if ai:
                item["ai"] = {
                    "answer": ai.get("answer", []),
                    "explanation": ai.get("explanation", ""),
                    "confidence": ai.get("confidence", ""),
                    "in_slides": bool(ai.get("in_slides", bool(ai.get("sources")))),
                    "sources": [{"lecture": s.get("lecture", s.get("slide_id", "")), "page": s.get("page"),
                                 "quote": (s.get("quote") or "")[:80], "verified": s.get("verified")}
                                for s in ai.get("sources", [])],
                }
            qs.append(item)
            all_q.append((meta, item))
        exams.append({"id": exam_id, "subject": meta.get("subject", ""), "year": meta.get("year", ""),
                      "exam": meta.get("exam", ""), "count": len(qs), "_qs": qs})

    # ---- 類題グルーピング ----
    texts = [q["text"] + " " + " ".join(c["text"] for c in q["choices"]) for _, q in all_q]
    idx = Index(texts)
    order = sorted(range(len(all_q)), key=lambda i: str(all_q[i][0].get("year", "")), reverse=True)
    group_of = {}
    for i in order:
        if i in group_of:
            continue
        group_of[i] = i
        for j in order:
            if j not in group_of and idx.sim(i, j) >= args.threshold:
                group_of[j] = i
    members = {}
    for j, rep in group_of.items():
        members.setdefault(rep, []).append(j)
    for i, (meta, q) in enumerate(all_q):
        rep = group_of[i]
        q["representative"] = rep == i
        q["group"] = [all_q[k][1]["id"] for k in members[rep] if k != i] if rep == i else \
            [all_q[rep][1]["id"]] + [all_q[k][1]["id"] for k in members[rep] if k not in (i, rep)]
        q["year"] = meta.get("year", "")
        q["subject"] = meta.get("subject", "")

    # しきい値の調整用: 惜しくも類題にならなかったペアを表示
    near = sorted(((idx.sim(i, j), i, j) for i in range(len(all_q)) for j in range(i + 1, len(all_q))
                   if args.threshold * 0.6 <= idx.sim(i, j) < args.threshold), reverse=True)[:5]
    for sc, i, j in near:
        print(f"  惜しいペア {sc:.2f}: {all_q[i][1]['id']} / {all_q[j][1]['id']}")

    # ---- 書き出し ----
    out_dir = DOCS / "data"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    (out_dir / "exams").mkdir(parents=True)
    index = []
    for e in exams:
        qs = e.pop("_qs")
        (out_dir / "exams" / f"{e['id']}.json").write_text(
            json.dumps({"id": e["id"], "questions": qs}, ensure_ascii=False), encoding="utf-8")
        index.append(e)
    (out_dir / "index.json").write_text(json.dumps({"exams": index}, ensure_ascii=False, indent=1), encoding="utf-8")
    groups = sum(1 for _, q in all_q if q["representative"])
    print(f"{len(all_q)}問 → 類題をまとめて {groups}グループ（しきい値 {args.threshold}）")
    print(f"-> {out_dir}")


if __name__ == "__main__":
    main()
