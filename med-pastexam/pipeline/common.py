"""共通処理: Claude API呼び出し・JSON抽出・簡易検索(TF-IDF)。標準ライブラリのみ使用。"""
import base64
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
INPUT = ROOT / "input"
DOCS = ROOT / "docs"
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
API_URL = "https://api.anthropic.com/v1/messages"


def load_env():
    """.env があれば ANTHROPIC_API_KEY を読み込む"""
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def claude(content, system="", max_tokens=8000, retries=4):
    """Claude APIを1回呼ぶ。content は文字列、またはcontentブロックのリスト。"""
    load_env()
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise SystemExit("ANTHROPIC_API_KEY が未設定です（.env に書くか環境変数で設定）")
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    body = json.dumps({
        "model": MODEL,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": content}],
    }).encode("utf-8")
    req = urllib.request.Request(API_URL, data=body, method="POST", headers={
        "x-api-key": key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    })
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = json.loads(r.read())
            return "".join(b.get("text", "") for b in data["content"] if b["type"] == "text")
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "ignore")
            if e.code in (429, 500, 502, 503, 529) and attempt < retries - 1:
                time.sleep(2 ** (attempt + 2))
                continue
            raise SystemExit(f"API error {e.code}: {msg[:500]}")
        except (urllib.error.URLError, TimeoutError):
            if attempt < retries - 1:
                time.sleep(2 ** (attempt + 2))
                continue
            raise


def pdf_block(pdf_bytes):
    return {"type": "document", "source": {
        "type": "base64", "media_type": "application/pdf",
        "data": base64.b64encode(pdf_bytes).decode()}}


def extract_json(text):
    """応答から最初のJSON(配列/オブジェクト)を取り出す"""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.M)
    start = min([i for i in (text.find("["), text.find("{")) if i >= 0], default=-1)
    if start < 0:
        raise ValueError("JSONが見つかりません: " + text[:200])
    dec = json.JSONDecoder()
    obj, _ = dec.raw_decode(text[start:])
    return obj


# ---- 簡易検索（日本語向け: 文字2-gram/3-gram TF-IDF）----
def _grams(text):
    t = re.sub(r"\s+", "", text.lower())
    out = Counter()
    for n in (2, 3):
        for i in range(len(t) - n + 1):
            out[t[i:i + n]] += 1
    return out


class Index:
    def __init__(self, texts):
        self.vecs = [_grams(t) for t in texts]
        df = Counter()
        for v in self.vecs:
            df.update(v.keys())
        n = len(texts)
        self.idf = {g: math.log((n + 1) / (c + 1)) + 1 for g, c in df.items()}
        self.norm_vecs = [self._weight(v) for v in self.vecs]

    def _weight(self, v):
        w = {g: (1 + math.log(c)) * self.idf.get(g, 1.0) for g, c in v.items()}
        norm = math.sqrt(sum(x * x for x in w.values())) or 1.0
        return {g: x / norm for g, x in w.items()}

    def query(self, text, k=8):
        q = self._weight(_grams(text))
        scores = []
        for i, d in enumerate(self.norm_vecs):
            s = sum(x * d.get(g, 0.0) for g, x in q.items())
            scores.append((s, i))
        scores.sort(reverse=True)
        return scores[:k]

    def sim(self, i, j):
        a, b = self.norm_vecs[i], self.norm_vecs[j]
        if len(a) > len(b):
            a, b = b, a
        return sum(x * b.get(g, 0.0) for g, x in a.items())
