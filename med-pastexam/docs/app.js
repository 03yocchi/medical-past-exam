"use strict";
// 過去問演習ビューア（ビルド不要・ブラウザだけで動く）。データは data/ 以下のJSONを読むだけ。
const $ = (id) => document.getElementById(id);
const Q = new Map();        // id -> 問題（試験情報つき）
let order = [];             // 表示中の問題id
let cur = null;             // 選択中の問題id
const STORE = "pastexam.progress.v1";

// ---- 進捗（このブラウザのlocalStorageにだけ保存） ----
let progress = {};
try { progress = JSON.parse(localStorage.getItem(STORE) || "{}"); } catch (e) { progress = {}; }
function save() { try { localStorage.setItem(STORE, JSON.stringify(progress)); } catch (e) { /* 保存できなくても動作は続ける */ } }

// ---- DOM作成（textContentだけ使い、HTML注入を避ける） ----
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v);
  }
  for (const c of kids.flat()) if (c != null) el.append(c.nodeType ? c : document.createTextNode(c));
  return el;
}

const label = (q) => [q.subject, q.year && q.year + "年度", q.exam, "問" + q.qno].filter(Boolean).join(" ");
const keys = (s) => String(s || "").toLowerCase().split(/[\s,、・]+/).filter(Boolean);

// 正解: 問題冊子に書かれた正解があればそれを優先、なければAIの解答
function correctOf(q) {
  if (q.official_answer) return { keys: keys(q.official_answer), by: "問題ファイルの正解" };
  if (q.ai && q.format === "choice") return { keys: q.ai.answer.flatMap(keys), by: "AIの解答（要確認）" };
  return null;
}

// ---- 読み込み ----
async function load() {
  const idx = await (await fetch("data/index.json")).json();
  if (!idx.exams.length) { $("view").textContent = "問題データがありません。"; return; }
  const subj = new Set(), years = new Set();
  await Promise.all(idx.exams.map(async (e) => {
    const d = await (await fetch(`data/exams/${e.id}.json`)).json();
    d.questions.forEach((q) => Q.set(q.id, { ...q, exam: e.exam }));
    if (e.subject) subj.add(e.subject);
    if (e.year) years.add(e.year);
  }));
  [...subj].sort().forEach((s) => $("f-subject").append(h("option", { value: s }, s)));
  [...years].sort().reverse().forEach((y) => $("f-year").append(h("option", { value: y }, y + "年度")));
  for (const id of ["f-subject", "f-year", "f-status", "f-q", "f-group"]) $(id).addEventListener("input", renderList);
  window.addEventListener("hashchange", () => open(decodeURIComponent(location.hash.slice(1))));
  renderList();
  if (location.hash.length > 1) open(decodeURIComponent(location.hash.slice(1)));
}

// ---- 一覧 ----
function renderList() {
  const s = $("f-subject").value, y = $("f-year").value, st = $("f-status").value;
  const kw = $("f-q").value.trim().toLowerCase(), grp = $("f-group").checked;
  order = [...Q.values()].filter((q) => {
    if (grp && !q.representative) return false;
    if (s && q.subject !== s) return false;
    if (y && q.year !== y) return false;
    const p = progress[q.id];
    if (st === "todo" && p) return false;
    if (st === "wrong" && !(p && !p.ok)) return false;
    if (st === "right" && !(p && p.ok)) return false;
    if (kw && !(q.text + q.choices.map((c) => c.text).join("")).toLowerCase().includes(kw)) return false;
    return true;
  }).map((q) => q.id);
  const ol = $("list");
  ol.replaceChildren(...order.map((id) => {
    const q = Q.get(id), p = progress[id];
    const li = h("li", { class: id === cur ? "cur" : "",
                         onclick: () => { location.hash = encodeURIComponent(id); } },
      h("div", { class: p ? (p.ok ? "st-right" : "st-wrong") : "" }, label(q), q.group.length && grp ? h("span", { class: "badge" }, "類題" + q.group.length) : null),
      h("div", { class: "meta" }, q.text.replace(/\s+/g, " ").slice(0, 44)));
    return li;
  }));
  const done = Object.keys(progress).filter((id) => Q.has(id));
  $("stats").textContent = `${order.length}問表示 ／ 回答済み ${done.length}問・正解 ${done.filter((id) => progress[id].ok).length}問`;
}

// ---- 問題表示 ----
function open(id) {
  const q = Q.get(id);
  if (!q) return;
  cur = id;
  renderList();
  const ans = correctOf(q);
  const multi = ans && ans.keys.length > 1;
  let sel = new Set((progress[id] && progress[id].sel) || []);
  const answered = !!progress[id];

  const box = h("div", {});
  const choices = h("ul", { class: "choices" });
  const result = h("div", {});
  const explain = h("div", {});

  function paintChoices(reveal) {
    choices.replaceChildren(...q.choices.map((c) => {
      const k = c.key.toLowerCase();
      let cls = "choice" + (sel.has(k) ? " sel" : "");
      if (reveal && ans) cls = "choice" + (ans.keys.includes(k) ? " correct" : sel.has(k) ? " wrong" : "");
      return h("li", { class: cls, onclick: () => {
        if (reveal) return;
        if (multi) sel.has(k) ? sel.delete(k) : sel.add(k); else sel = new Set([k]);
        paintChoices(false);
      } }, h("span", { class: "k" }, c.key), h("span", {}, c.text));
    }));
  }

  function reveal() {
    if (q.format === "choice" && ans) {
      const ok = sel.size === ans.keys.length && ans.keys.every((k) => sel.has(k));
      progress[id] = { sel: [...sel], ok };
      save();
      result.replaceChildren(h("div", { class: "result " + (ok ? "ok" : "ng") }, ok ? "正解" : "不正解"),
        h("div", { class: "muted" }, `正解: ${ans.keys.join(", ").toUpperCase()}（${ans.by}）`));
    }  // 記述式は自己採点なので、正誤の記録には含めない
    paintChoices(true);
    explain.replaceChildren(aiBlock(q));
    renderList();
  }

  paintChoices(answered);
  if (answered) { reveal(); }

  box.append(
    h("div", { class: "card" },
      h("div", { class: "muted" }, label(q), q.uncertain ? h("span", { class: "badge" }, "OCR要確認") : null),
      h("div", { class: "qtext" }, q.text), choices,
      h("button", { onclick: reveal }, q.format === "choice" ? "答え合わせ" : "解答を見る"),
      result, explain),
    relatedBlock(q));
  $("view").replaceChildren(box);
  window.scrollTo(0, 0);
}

// ---- AI解答・解説・出典 ----
function aiBlock(q) {
  if (!q.ai) return h("p", { class: "muted" }, "この問題のAI解説はまだありません。");
  const a = q.ai;
  const kids = [];
  if (q.format !== "choice") kids.push(h("div", { class: "result" }, "模範解答: " + a.answer.join(" ")));
  else if (q.official_answer && a.answer.length && keys(q.official_answer).join() !== a.answer.flatMap(keys).join())
    kids.push(h("div", { class: "notice" }, `注意: AIの解答(${a.answer.join(", ")})が問題ファイルの正解と食い違っています。解説は参考程度に。`));
  kids.push(h("div", { class: "qtext" }, a.explanation));
  kids.push(h("div", { class: "notice" }, "AIが作成した解説です。誤りを含む可能性があるため、スライド・教科書で確認してください。"
    + (a.confidence === "low" ? "（AI自身の確信度: 低）" : "")));
  if (a.sources.length) {
    kids.push(h("h4", {}, "授業スライドの出典"));
    a.sources.forEach((s) => kids.push(h("div", { class: "src" + (s.verified === false ? " unv" : "") },
      `${s.lecture}　p.${s.page ?? "?"}`, s.verified === false ? "（引用が本文と一致せず・未確認）" : "",
      s.quote ? h("div", { class: "q" }, "「" + s.quote + "」") : null)));
  } else {
    kids.push(h("div", { class: "notice" }, "授業スライドに該当する記載を見つけられませんでした（一般的な医学知識による解説）。"));
  }
  return h("div", {}, ...kids);
}

// ---- その他の問題検討（類題） ----
function relatedBlock(q) {
  const rel = q.group.map((id) => Q.get(id)).filter(Boolean);
  if (!rel.length) return h("span", {});
  return h("details", { class: "card rel" },
    h("summary", {}, `その他の問題検討（類題 ${rel.length}問・参考）`),
    ...rel.map((r) => {
      const a = correctOf(r);
      return h("div", { class: "relitem" },
        h("div", { class: "muted" }, label(r), " ", h("span", { class: "go", onclick: () => { location.hash = encodeURIComponent(r.id); } }, "この問題を開く")),
        h("div", { class: "qtext" }, r.text.slice(0, 240) + (r.text.length > 240 ? "…" : "")),
        r.choices.length ? h("div", { class: "muted" }, r.choices.map((c) => `${c.key}. ${c.text}`).join("　")) : null,
        a ? h("div", {}, "正解: " + a.keys.join(", ").toUpperCase() + `（${a.by}）`) : null,
        r.ai ? h("div", { class: "muted" }, "解説: " + r.ai.explanation.slice(0, 160) + "…") : null,
        r.ai && r.ai.sources.length ? h("div", { class: "muted" }, "出典: " + r.ai.sources.map((s) => `${s.lecture} p.${s.page}`).join(" / ")) : null);
    }));
}

load().catch((e) => { $("view").textContent = "データの読み込みに失敗しました: " + e.message; });
