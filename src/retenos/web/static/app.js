const TOKEN = document.querySelector('meta[name="retenos-token"]').content;
const view = document.getElementById("view");
const nav = document.getElementById("nav");
const GRADES = [
  ["again", "Again", "again"],
  ["hard", "Hard", ""],
  ["good", "Good", ""],
  ["easy", "Easy", ""],
];
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)");

async function api(path, options = {}) {
  const init = { ...options, headers: { "x-retenos-token": TOKEN, ...(options.headers || {}) } };
  if (options.body !== undefined) {
    init.body = JSON.stringify(options.body);
    init.headers["content-type"] = "application/json";
  }
  const res = await fetch(path, init);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const cloze = (text, reveal) =>
  esc(text).replace(/\{\{c\d+::(.+?)(?:::(.+?))?\}\}/gs, (_, answer, hint) =>
    reveal ? `<span class="cloze">${answer}</span>` : `<span class="cloze blank">${hint || "&#8202;?&#8202;"}</span>`,
  );
const plain = (text) => String(text ?? "").replace(/\{\{c\d+::(.+?)(?:::.+?)?\}\}/gs, "$1");

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const range = (r) => (r[0] !== r[1] ? `${esc(r[0])}–${esc(r[1])}` : esc(r[0]));
const pad = (n, w = 3) => String(n).padStart(w, "0");
const chip = (label) => `<span class="chip ${esc(label)}">${esc(label)}</span>`;

/** "Designing Data-Intensive Applications, page 7" -> { unit: "Page", value: "7" } */
function locator(source) {
  const s = String(source || "");
  let m = s.match(/(?:page|p\.)\s*([^\s,]+)\s*$/i);
  if (m) return { unit: "Page", value: m[1] };
  m = s.match(/(\d{1,2}:\d{2}(?::\d{2})?)\s*$/);
  if (m) return { unit: "At", value: m[1] };
  const tail = s.split(",").pop().trim();
  return { unit: "Source", value: tail || "—" };
}

/** Compact time until an ISO date: NOW, 10M, 3H, 2D, 5W. */
function until(iso) {
  const ms = new Date(iso).getTime() - Date.now();
  if (!iso || Number.isNaN(ms) || ms <= 60_000) return "Now";
  const m = ms / 60_000;
  if (m < 60) return `${Math.round(m)}m`;
  if (m < 60 * 24) return `${Math.round(m / 60)}h`;
  if (m < 60 * 24 * 14) return `${Math.round(m / 1440)}d`;
  return `${Math.round(m / 10080)}w`;
}

/** Deterministic scan block from a card id: the pass's only texture. */
function scan(id) {
  let x = (Number(id) * 2654435761) >>> 0;
  let pos = 0;
  let bars = "";
  while (pos < 116) {
    x = (x * 1664525 + 1013904223) >>> 0;
    const w = 1 + (x % 3);
    const gap = 1 + ((x >>> 8) % 3);
    bars += `<rect x="${pos}" y="0" width="${w}" height="40"/>`;
    pos += w + gap;
  }
  return `<svg class="scan" viewBox="0 0 118 40" preserveAspectRatio="none" aria-hidden="true" fill="currentColor">${bars}</svg>`;
}

const ICONS = {
  library: '<path d="M4 5h4v14H4zM10 5h4v14h-4z"/><path d="M16.5 5.5l3.5-.8 3 13.6-3.5.8z"/>',
  review: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
  cards: '<path d="M8 4h11a1 1 0 0 1 1 1v11"/><rect x="3" y="8" width="13" height="12" rx="2"/>',
  summary: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
  list: '<path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01"/>',
  export: '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
  shuffle: '<path d="M16 3h5v5M4 20L21 3M21 16v5h-5M15 15l6 6M4 4l5 5"/>',
  chevron: '<path d="M9 6l6 6-6 6"/>',
  prev: '<path d="M15 18l-6-6 6-6"/>',
  next: '<path d="M9 6l6 6-6 6"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
};
const icon = (name) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;

function toast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (el.hidden = true), 2600);
}

function renderError(err) {
  view.innerHTML = `<div class="empty"><strong>Something went wrong</strong>${esc(err.message)}
    <p><a class="button" href="#/">Back to library</a></p></div>`;
}

let keys = null;

// --- navbar ----------------------------------------------------------------

const navState = { docs: [], summaries: {}, open: new Set(JSON.parse(localStorage.getItem("retenos.open") || "[]")) };

async function refreshNav() {
  const docs = await api("/api/documents");
  const lists = await Promise.all(docs.map((d) => api(`/api/documents/${d.id}/summaries`).catch(() => [])));
  navState.docs = docs;
  docs.forEach((d, i) => (navState.summaries[d.id] = lists[i]));
  renderNav();
}

const brandMark = `<span class="brand-mark" aria-hidden="true">${"<i></i>".repeat(6)}</span>`;

function renderNav() {
  const { docs, summaries, open } = navState;
  const totalDue = docs.reduce((n, d) => n + d.due, 0);
  const current = currentDocId();
  const docsHtml = docs.length
    ? docs
        .map((d) => {
          const sums = summaries[d.id] || [];
          const isOpen = open.has(d.id) || String(d.id) === current || docs.length === 1;
          const pct = d.progress ? d.progress.percent : 0;
          return `<details class="navdoc" data-doc="${d.id}" ${isOpen ? "open" : ""}>
            <summary>${icon("chevron")}<span class="navdoc-t" title="${esc(d.title)}">${esc(d.title)}</span>
              ${d.due ? `<span class="badge" title="${plural(d.due, "card")} due">${d.due}</span>` : ""}</summary>
            <div class="navdoc-body">
              <a class="navlink sub" href="#/doc/${d.id}">Overview<span class="count">${pct}% read</span></a>
              <div class="navgroup">
                <div class="navgroup-h">${icon("cards")}Flashcards<span class="count">${d.cards}</span></div>
                ${
                  d.cards
                    ? `<a class="navlink sub" href="#/doc/${d.id}/cards">Study all</a>
                       <a class="navlink sub" href="#/review/${d.id}">Review due<span class="count">${d.due}</span></a>
                       <a class="navlink sub" href="#/doc/${d.id}/cards/list">Edit cards</a>`
                    : `<span class="navnone">None yet</span>`
                }
              </div>
              <div class="navgroup">
                <div class="navgroup-h">${icon("summary")}Summaries<span class="count">${sums.length}</span></div>
                ${
                  sums.length
                    ? sums
                        .map(
                          (s) => `<a class="navlink sub" href="#/doc/${d.id}/summaries/${s.id}" title="${esc(s.title)}">
                            <span class="trunc">${esc(s.title)}</span><span class="count">${range(s.range)}</span></a>`,
                        )
                        .join("")
                    : `<span class="navnone">None yet</span>`
                }
              </div>
              <a class="navlink sub" href="#/doc/${d.id}/export">${icon("export")}Share &amp; export</a>
            </div>
          </details>`;
        })
        .join("")
    : `<p class="navnone">No documents yet.</p>`;

  nav.innerHTML = `
    <div class="navhead">
      <a class="brand" href="#/">${brandMark}Retenos</a>
      <button class="iconbtn navclose" data-close-nav aria-label="Close navigation">${icon("close")}</button>
    </div>
    <nav class="navprimary">
      <a class="navlink" href="#/">${icon("library")}Library</a>
      <a class="navlink" href="#/review">${icon("review")}Review all${totalDue ? `<span class="badge">${totalDue}</span>` : ""}</a>
    </nav>
    <h2 class="navsection">Documents</h2>
    <div class="navdocs">${docsHtml}</div>`;
  markActive();
}

function currentDocId() {
  const parts = location.hash.replace(/^#\/?/, "").split("/");
  if (parts[0] === "doc" || parts[0] === "review") return parts[1] || null;
  return null;
}

function markActive() {
  const hash = location.hash || "#/";
  let best = null;
  nav.querySelectorAll("a.navlink").forEach((a) => {
    a.removeAttribute("aria-current");
    const href = a.getAttribute("href");
    const match = hash === href || (href !== "#/" && href !== "#/review" && hash.startsWith(href + "/") && !/\/(list|export)$/.test(href));
    if (match && (!best || href.length > best.getAttribute("href").length)) best = a;
  });
  if (best) best.setAttribute("aria-current", "page");
}

nav.addEventListener(
  "toggle",
  (e) => {
    const d = e.target.closest?.("details[data-doc]");
    if (!d) return;
    const id = Number(d.dataset.doc);
    d.open ? navState.open.add(id) : navState.open.delete(id);
    localStorage.setItem("retenos.open", JSON.stringify([...navState.open]));
  },
  true,
);

function setNavOpen(open) {
  document.body.classList.toggle("nav-open", open);
  document.querySelector(".scrim").hidden = !open;
  document.querySelector("[data-open-nav]").setAttribute("aria-expanded", String(open));
}
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-open-nav]")) setNavOpen(true);
  else if (e.target.closest("[data-close-nav]") || e.target.closest(".nav a")) setNavOpen(false);
});

// --- library ---------------------------------------------------------------

async function library() {
  const docs = navState.docs;
  if (!docs.length) {
    view.innerHTML = `<div class="empty"><strong>No study material yet</strong>
      Ask your AI agent something like <code>add ~/books/biology.pdf, I studied up to page 17, make flashcards</code>.</div>`;
    return;
  }
  const totalDue = docs.reduce((n, d) => n + d.due, 0);
  view.innerHTML = `<div class="page">
    <div class="pagehead">
      <div><h1>Library</h1><p class="sub">${plural(docs.length, "document")} · ${plural(totalDue, "card")} due</p></div>
      ${totalDue ? `<a class="button alert-btn" href="#/review">${icon("review")}Review ${totalDue} due</a>` : ""}
    </div>
    <table class="table">
      <thead><tr><th>Document</th><th class="hide-xs">Read</th><th>Cards</th><th>Due</th><th class="hide-xs">Summaries</th><th class="end">Status</th></tr></thead>
      <tbody>${docs.map(docRow).join("")}</tbody>
    </table></div>`;
  view.onclick = (e) => {
    const row = e.target.closest("tr[data-href]");
    if (row && !e.target.closest("a, button")) location.hash = row.dataset.href;
  };
}

function docRow(d) {
  const p = d.progress;
  const pct = p ? p.percent : 0;
  return `<tr data-href="#/doc/${d.id}">
    <td><a class="title" href="#/doc/${d.id}">${esc(d.title)}</a>
      <div class="meta">${esc(d.kind).toUpperCase()} · ${p ? `${esc(d.unit)} ${esc(p.up_to)} of ${p.total}` : "not started"}</div></td>
    <td class="hide-xs"><span class="big">${pct}%</span><div class="meter"><span style="width:${pct}%"></span></div></td>
    <td class="big">${d.cards}</td>
    <td class="big">${d.due}</td>
    <td class="hide-xs big">${d.summaries}</td>
    <td class="end">${d.due ? `<a class="chip due" href="#/review/${d.id}">Due now</a>` : `<span class="chip ok">On track</span>`}</td>
  </tr>`;
}

// --- document overview ------------------------------------------------------

async function overview(id) {
  const [doc, sums] = await Promise.all([api(`/api/documents/${id}`), api(`/api/documents/${id}/summaries`)]);
  const listed = navState.docs.find((d) => String(d.id) === String(id));
  const due = listed ? listed.due : 0;
  const cardCount = listed ? listed.cards : 0;
  const c = doc.difficulty.cards;
  const seg = (n, cls) => (n ? `<span class="${cls}" style="flex:${n}" title="${n} ${cls}"></span>` : "");
  const p = doc.progress;
  view.innerHTML = `<div class="page">
    <div class="pagehead"><div><h1>${esc(doc.title)}</h1><p class="sub">${esc(doc.kind).toUpperCase()} · ${plural(doc.unit_count, doc.unit)}</p></div></div>
    <div class="docpass"><div class="segs">
      <div class="seg"><span class="label">Read</span><b>${p ? p.percent : 0}%</b></div>
      <div class="seg"><span class="label">Up to ${esc(doc.unit)}</span><b>${p ? esc(p.up_to) : "—"}</b></div>
      <div class="seg"><span class="label">Cards</span><b>${cardCount}</b></div>
      <div class="seg"><span class="label">Due now</span><b class="${due ? "due" : ""}">${due}</b></div>
      <div class="seg"><span class="label">Summaries</span><b>${sums.length}</b></div>
    </div></div>

    <section class="section">
      <div class="section-h"><h2>Flashcards</h2>
        <div class="row">${cardCount ? `<a class="button" href="#/doc/${id}/cards">${icon("cards")}Study all</a>` : ""}
          ${due ? `<a class="button alert-btn" href="#/review/${id}">${icon("review")}Review ${due} due</a>` : ""}</div></div>
      ${
        cardCount
          ? `<div class="panelbox"><div class="mix" aria-label="Card difficulty mix">${seg(c.easy, "easy")}${seg(c.medium, "medium")}${seg(c.hard, "hard")}${seg(c.new, "new")}</div>
             <ul class="legend"><li><i class="new"></i><b>${c.new}</b> new</li><li><i class="easy"></i><b>${c.easy}</b> easy</li><li><i class="medium"></i><b>${c.medium}</b> medium</li><li><i class="hard"></i><b>${c.hard}</b> hard</li></ul></div>`
          : `<p class="meta">No cards yet. Ask your agent: <code>make flashcards for what I studied</code>.</p>`
      }
    </section>

    <section class="section">
      <div class="section-h"><h2>Summaries</h2></div>
      ${
        sums.length
          ? `<table class="table"><thead><tr><th>Seq</th><th>Title</th><th class="hide-xs">${esc(doc.unit)}s</th><th class="end"></th></tr></thead><tbody>
            ${sums
              .map(
                (s, i) => `<tr data-href="#/doc/${id}/summaries/${s.id}"><td class="num">${pad(i + 1, 2)}</td>
                  <td><a class="title" href="#/doc/${id}/summaries/${s.id}">${esc(s.title)}</a></td>
                  <td class="num hide-xs">${range(s.range)}</td><td class="end">${icon("chevron")}</td></tr>`,
              )
              .join("")}</tbody></table>`
          : `<p class="meta">No summaries yet. Ask your agent: <code>summarize up to page 17</code>.</p>`
      }
    </section></div>`;
  view.onclick = (e) => {
    const row = e.target.closest("tr[data-href]");
    if (row && !e.target.closest("a, button")) location.hash = row.dataset.href;
  };
}

// --- summary reader ----------------------------------------------------------

async function summaryView(id, sid) {
  const [sums, doc] = await Promise.all([api(`/api/documents/${id}/summaries`), api(`/api/documents/${id}`)]);
  if (!sums.length) {
    view.innerHTML = `<div class="empty"><strong>No summaries yet</strong>Ask your agent: <code>summarize up to page 17</code>.</div>`;
    return;
  }
  const i = Math.max(0, sums.findIndex((s) => String(s.id) === String(sid)));
  const s = sums[i];
  if (!sid) history.replaceState(null, "", `#/doc/${id}/summaries/${s.id}`);
  const prev = sums[i - 1];
  const next = sums[i + 1];
  const nextHref = next ? `#/doc/${id}/summaries/${next.id}` : `#/doc/${id}/cards`;
  view.innerHTML = `
    <article class="reader">
      <div class="docpass"><div class="segs">
        <div class="seg"><span class="label">Document</span><b><a href="#/doc/${id}" style="text-decoration:none">${esc(doc.title)}</a></b></div>
        <div class="seg"><span class="label">${esc(doc.unit)}s</span><b>${range(s.range)}</b></div>
        <div class="seg"><span class="label">Summary</span><b>${pad(i + 1, 2)} / ${pad(sums.length, 2)}</b></div>
      </div></div>
      <div class="md">${s.html}</div>
      <nav class="pager" aria-label="Summaries">
        ${prev ? `<a class="button" href="#/doc/${id}/summaries/${prev.id}">${icon("prev")}<span class="trunc">${esc(prev.title)}</span></a>` : `<span></span>`}
        <span></span>
        <a class="button primary" href="${nextHref}"><span class="trunc">${next ? `Next: ${esc(next.title)}` : "Next: study the cards"}</span>${icon("next")}</a>
      </nav>
      <p class="keys"><span><kbd>←</kbd> <kbd>→</kbd> move between summaries</span>
        <button class="linkbtn danger" data-delete-summary="${s.id}">Delete summary</button></p>
    </article>`;
  view.onclick = async (e) => {
    const btn = e.target.closest("[data-delete-summary]");
    if (!btn || !confirm("Delete this summary?")) return;
    await api(`/api/summaries/${btn.dataset.deleteSummary}`, { method: "DELETE" });
    toast("Summary deleted");
    await refreshNav();
    location.hash = `#/doc/${id}`;
  };
  keys = (e) => {
    if (e.key === "ArrowRight") location.hash = nextHref;
    else if (e.key === "ArrowLeft" && prev) location.hash = `#/doc/${id}/summaries/${prev.id}`;
  };
}

// --- the pass (a card) ---------------------------------------------------------

function passFaces(card, { seq, total, dueLabel }) {
  const loc = locator(card.source);
  const kind = card.type === "cloze" ? "Fill the blank" : "Question";
  const dueCell = `<div class="seg"><span class="label">Due</span><b class="${dueLabel === "Now" ? "due" : ""}">${esc(dueLabel)}</b></div>`;
  const segs = `<div class="segs">
      <div class="seg"><span class="label">${esc(loc.unit)}</span><b>${esc(loc.value)}</b></div>
      ${dueCell}
      <div class="seg"><span class="label">Seq</span><b>${pad(seq)}/${pad(total)}</b></div>
      <div class="seg"><span class="label">State</span><b>${esc(card.difficulty_label)}</b></div>
    </div>`;
  const stub = `<div class="stub"><div class="gate"><small>${esc(loc.unit)}</small>${esc(loc.value)}</div>${scan(card.id)}</div>`;
  const front = card.type === "cloze" ? cloze(card.front, false) : esc(card.front);
  const revealed = card.type === "cloze" ? cloze(card.front, true) : esc(card.front);
  return {
    front: `<div class="pass-main">${segs}
        <div class="pass-body"><span class="label">${kind}</span><div class="qtext">${front}</div></div>
        <div class="pass-foot"><span class="label">Click or press <kbd>Space</kbd> to flip</span><span class="label hide-sm">${esc(card.source)}</span></div>
      </div>${stub}`,
    back: `<div class="pass-main">${segs}
        <div class="pass-body"><span class="label">Answer</span>
          <div class="qtext ${card.back ? "small" : ""}">${revealed}</div>
          ${card.back ? `<div class="answer">${esc(card.back)}</div>` : ""}
          ${card.quote ? `<figure class="quote"><span class="label">Source</span><blockquote>“${esc(card.quote)}”</blockquote></figure>` : ""}
        </div>
        <div class="pass-foot"><span class="label">${esc(card.source)}</span></div>
      </div>${stub}`,
  };
}

function boardRow(card, i, extra = "", st = "") {
  const loc = locator(card.source);
  return `<a class="brow ${extra}" href="#" data-jump="${i}" data-id="${card.id}">
    <span class="seq">${pad(i + 1)}</span><span class="txt">${esc(plain(card.front))}</span>
    <span class="loc">${esc(loc.value)}</span><span class="st">${esc(st || card.difficulty_label)}</span></a>`;
}

// --- card browser ------------------------------------------------------------

async function cardsView(id, sub) {
  const [cards, doc] = await Promise.all([api(`/api/cards?doc_id=${id}`), api(`/api/documents/${id}`)]);
  if (!cards.length) {
    view.innerHTML = `<div class="empty"><strong>No cards yet</strong>Ask your agent: <code>make flashcards for what I studied</code>.</div>`;
    return;
  }
  if (sub === "list") return cardList(id, cards, doc);

  let order = cards.slice();
  let shuffled = false;
  let i = Math.min(Math.max(Number(sub) - 1 || 0, 0), order.length - 1);
  let finished = false;
  const listed = navState.docs.find((d) => String(d.id) === String(id));

  view.innerHTML = `<div class="split">
    <div>
      <div class="pagehead">
        <div><h1>Flashcards</h1><p class="sub"><a href="#/doc/${id}">${esc(doc.title)}</a> · ${plural(cards.length, "card")}</p></div>
        <div class="row">
          <button class="small" data-shuffle aria-pressed="false">${icon("shuffle")}Shuffle</button>
          <a class="button small" href="#/doc/${id}/cards/list">${icon("list")}Edit cards</a>
        </div>
      </div>
      <div class="track" aria-hidden="true"><span></span></div>
      <div id="stage"></div>
    </div>
    <aside class="board" aria-label="Deck">
      <div class="board-h"><h2>Deck</h2><span class="label" id="boardpos"></span></div>
      <div class="board-cols"><span>Seq</span><span>Card</span><span>${esc(locator(cards[0].source).unit)}</span><span style="text-align:right">State</span></div>
      <div class="board-list" id="boardlist"></div>
      <div class="board-foot">Select a row to jump to that card</div>
    </aside></div>`;
  const stage = document.getElementById("stage");
  const trackFill = view.querySelector(".track span");
  const list = document.getElementById("boardlist");
  const pos = document.getElementById("boardpos");

  function renderBoard() {
    list.innerHTML = order.map((c, n) => boardRow(c, n, n === i && !finished ? "on" : "")).join("");
  }
  function syncBoard() {
    list.querySelectorAll(".brow").forEach((r) => r.classList.toggle("on", !finished && Number(r.dataset.jump) === i));
    pos.textContent = finished ? "Complete" : `${pad(i + 1)} of ${pad(order.length)}`;
    const on = list.querySelector(".brow.on");
    if (on) on.scrollIntoView({ block: "nearest", behavior: REDUCED.matches ? "auto" : "smooth" });
  }

  function render() {
    syncBoard();
    if (finished) {
      trackFill.style.width = "100%";
      stage.innerHTML = `<div class="done">
        <div class="gate">${order.length}/${order.length}</div>
        <p>You went through every card. Review the due ones so the scheduler can space them out.</p>
        <div class="row center">
          <button data-restart>${icon("prev")}Start over</button>
          ${listed && listed.due ? `<a class="button alert-btn" href="#/review/${id}">${icon("review")}Review ${listed.due} due</a>` : ""}
        </div></div>`;
      return;
    }
    const card = order[i];
    trackFill.style.width = `${((i + 1) / order.length) * 100}%`;
    if (!shuffled) history.replaceState(null, "", `#/doc/${id}/cards/${i + 1}`);
    const faces = passFaces(card, { seq: i + 1, total: order.length, dueLabel: until(card.due) });
    stage.innerHTML = `
      <div class="flipcard" role="button" tabindex="0" aria-pressed="false" aria-label="Card ${i + 1} of ${order.length}. Press to flip." data-flip>
        <div class="pass front">${faces.front}</div>
        <div class="pass back" aria-hidden="true">${faces.back}</div>
      </div>
      <nav class="pager" aria-label="Cards">
        <button data-prev ${i === 0 ? "disabled" : ""}>${icon("prev")}Previous</button>
        <span class="counter"><b>${pad(i + 1)}</b>/ ${pad(order.length)}</span>
        <button class="primary" data-next>${i === order.length - 1 ? "Finish" : "Next"}${icon("next")}</button>
      </nav>
      <p class="keys"><kbd>←</kbd> <kbd>→</kbd> move · <kbd>Space</kbd> flip</p>`;
  }

  function flip() {
    const el = stage.querySelector(".flipcard");
    if (!el) return;
    const on = !el.classList.contains("is-flipped");
    el.classList.toggle("is-flipped", on);
    el.setAttribute("aria-pressed", String(on));
    el.querySelector(".front").setAttribute("aria-hidden", String(on));
    el.querySelector(".back").setAttribute("aria-hidden", String(!on));
  }
  function go(delta) {
    if (finished) return;
    if (delta > 0 && i === order.length - 1) finished = true;
    else i = Math.min(Math.max(i + delta, 0), order.length - 1);
    render();
  }

  view.onclick = (e) => {
    const jump = e.target.closest("[data-jump]");
    if (jump) {
      e.preventDefault();
      finished = false;
      i = Number(jump.dataset.jump);
      render();
    } else if (e.target.closest("[data-flip]")) flip();
    else if (e.target.closest("[data-next]")) go(1);
    else if (e.target.closest("[data-prev]")) go(-1);
    else if (e.target.closest("[data-restart]")) {
      finished = false;
      i = 0;
      render();
    } else if (e.target.closest("[data-shuffle]")) {
      shuffled = !shuffled;
      order = shuffled ? cards.slice().sort(() => Math.random() - 0.5) : cards.slice();
      i = 0;
      finished = false;
      e.target.closest("[data-shuffle]").setAttribute("aria-pressed", String(shuffled));
      toast(shuffled ? "Deck shuffled" : "Back to book order");
      renderBoard();
      render();
    }
  };
  keys = (e) => {
    if (e.key === "ArrowRight") go(1);
    else if (e.key === "ArrowLeft") go(-1);
    else if ((e.key === " " || e.key === "Enter") && !finished && !e.target.closest("button, a")) {
      e.preventDefault();
      flip();
    }
  };
  renderBoard();
  render();
}

function cardList(id, cards, doc) {
  view.innerHTML = `<div class="page">
    <div class="pagehead">
      <div><h1>Edit cards</h1><p class="sub"><a href="#/doc/${id}">${esc(doc.title)}</a> · ${plural(cards.length, "card")}</p></div>
      <a class="button small" href="#/doc/${id}/cards">${icon("cards")}Study mode</a>
    </div>
    <table class="table"><thead><tr><th>Seq</th><th>Front</th><th class="hide-xs">Back</th><th>State</th><th class="end"></th></tr></thead>
    <tbody>${cards.map(cardRow).join("")}</tbody></table></div>`;
  view.onclick = async (e) => {
    const row = e.target.closest("[data-card]");
    if (!row) return;
    const cardId = row.dataset.card;
    const card = cards.find((c) => String(c.id) === cardId);
    if (e.target.closest("[data-del]")) {
      if (!confirm("Delete this card?")) return;
      await api(`/api/cards/${cardId}`, { method: "DELETE" });
      row.remove();
      toast("Card deleted");
      refreshNav();
    } else if (e.target.closest("[data-edit]")) {
      row.classList.add("editing");
      row.innerHTML = `<td class="num">${pad(cards.indexOf(card) + 1)}</td>
        <td colspan="3"><div class="row" style="align-items:stretch;flex-wrap:nowrap">
          <label style="flex:1"><span class="label">Front</span><textarea>${esc(card.front)}</textarea></label>
          <label style="flex:1"><span class="label">Back</span><textarea>${esc(card.back)}</textarea></label></div></td>
        <td class="end"><div class="row" style="justify-content:flex-end"><button class="small primary" data-save>Save</button><button class="small" data-cancel>Cancel</button></div></td>`;
      row.querySelector("textarea").focus();
    } else if (e.target.closest("[data-cancel]")) {
      row.outerHTML = cardRow(card, cards.indexOf(card));
    } else if (e.target.closest("[data-save]")) {
      const [front, back] = row.querySelectorAll("textarea");
      try {
        const updated = await api(`/api/cards/${cardId}`, { method: "PATCH", body: { front: front.value, back: back.value } });
        Object.assign(card, updated);
        row.outerHTML = cardRow(card, cards.indexOf(card));
        toast("Card saved");
      } catch (err) {
        toast(err.message);
      }
    }
  };
}

function cardRow(c, n) {
  const front = c.type === "cloze" ? cloze(c.front, true) : esc(c.front);
  return `<tr class="cardrow" data-card="${c.id}">
    <td class="num">${pad(n + 1)}</td>
    <td><div class="q">${front}</div><div class="label" style="margin-top:6px">${esc(locator(c.source).unit)} ${esc(locator(c.source).value)}</div></td>
    <td class="hide-xs"><div class="a">${esc(c.back)}</div></td>
    <td>${chip(c.difficulty_label)}</td>
    <td class="end"><div class="row" style="justify-content:flex-end"><button class="small" data-edit>Edit</button><button class="small danger" data-del>Delete</button></div></td>
  </tr>`;
}

// --- export ----------------------------------------------------------------

async function exportView(id) {
  const doc = await api(`/api/documents/${id}`);
  const formats = [
    ["html", "Shareable deck", ".html", "One file a friend can open in any browser, offline. Their progress stays in their browser."],
    ["apkg", "Anki", ".apkg", "Import into Anki on desktop or mobile."],
    ["csv", "Spreadsheet", ".csv", "Front, back, source and quote columns."],
    ["json", "Retenos deck", ".json", "Another Retenos user can import it with import_deck."],
  ];
  view.innerHTML = `<div class="page">
    <div class="pagehead"><div><h1>Share &amp; export</h1><p class="sub"><a href="#/doc/${id}">${esc(doc.title)}</a></p></div></div>
    <table class="table"><thead><tr><th>Format</th><th>File</th><th class="hide-xs">What it's for</th><th class="end"></th></tr></thead><tbody>
    ${formats
      .map(
        ([fmt, title, ext, text]) => `<tr class="static"><td class="title">${title}</td><td class="num">${ext}</td><td class="hide-xs meta">${text}</td>
          <td class="end"><a class="button small" href="/api/documents/${id}/export/${fmt}" download>${icon("export")}Download</a></td></tr>`,
      )
      .join("")}</tbody></table></div>`;
}

// --- review ----------------------------------------------------------------

async function reviewView(docId) {
  const query = docId ? `?doc_id=${docId}&limit=200` : "?limit=200";
  const { cards, due_total } = await api(`/api/due${query}`);
  const queue = cards.slice();
  const graded = []; // { card, label, grade }
  let revealed = false;
  let lastMovedId = null;
  const back = docId ? `#/doc/${docId}` : "#/";
  const title = docId ? (navState.docs.find((d) => String(d.id) === String(docId)) || {}).title : "All documents";

  view.innerHTML = `<div class="split">
    <div id="rmain"></div>
    <aside class="board" aria-label="Review queue">
      <div class="board-h"><h2>Due now</h2><span class="label" id="boardpos"></span></div>
      <div class="board-cols"><span>Seq</span><span>Card</span><span>Loc</span><span style="text-align:right">Next</span></div>
      <div class="board-list" id="boardlist"></div>
      <div class="board-foot">Graded cards move to their next slot and stay lit until you grade the next one.</div>
    </aside></div>`;
  const rmain = document.getElementById("rmain");
  const list = document.getElementById("boardlist");
  const pos = document.getElementById("boardpos");

  function renderBoard() {
    const before = new Map([...list.querySelectorAll(".brow")].map((r) => [r.dataset.id, r.getBoundingClientRect().top]));
    const rows = queue
      .map((c, n) => boardRow(c, n, n === 0 ? "on" : c.id === lastMovedId ? "moved" : "", n === 0 ? "Now" : c.id === lastMovedId ? "Again" : "Now"))
      .join("");
    const done = graded
      .map((g, n) => boardRow(g.card, queue.length + n, g.card.id === lastMovedId ? "moved" : "done", g.label))
      .reverse()
      .join("");
    list.innerHTML = rows + (graded.length ? `<div class="board-sep">Rescheduled · ${graded.length}</div>${done}` : "");
    pos.textContent = `${queue.length} left`;
    if (REDUCED.matches) return;
    list.querySelectorAll(".brow").forEach((r) => {
      const was = before.get(r.dataset.id);
      if (was === undefined) return;
      const dy = was - r.getBoundingClientRect().top;
      if (Math.abs(dy) > 1)
        r.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], { duration: 560, easing: "cubic-bezier(0.16, 1, 0.3, 1)" });
    });
    const moved = list.querySelector(".brow.moved");
    if (moved) moved.scrollIntoView({ block: "nearest" });
  }

  function render() {
    const card = queue[0];
    const total = graded.length + queue.length;
    if (!card) {
      rmain.innerHTML = `<div class="pagehead"><div><h1>Review</h1><p class="sub">${esc(title)}</p></div></div>
        <div class="done"><div class="gate">${graded.length ? `${pad(graded.length)}` : "000"}</div>
        <p>${graded.length ? `All caught up. You reviewed ${plural(graded.length, "card")}.` : "Nothing is due right now."}</p>
        <div class="row center"><a class="button" href="${back}">Back</a>
          ${docId ? `<a class="button primary" href="#/doc/${docId}/cards">${icon("cards")}Study all cards</a>` : ""}</div></div>`;
      return;
    }
    const faces = passFaces(card, { seq: graded.length + 1, total, dueLabel: "Now" });
    const controls = revealed
      ? `<div class="grades">${GRADES.map(([g, label, cls], n) => `<button class="${cls}" data-grade="${g}">${label}<span class="k">${n + 1}</span></button>`).join("")}</div>`
      : `<div class="revealrow"><button data-skip title="Move this card to the end of the queue">Skip <span class="k">S</span></button>
           <button class="primary" data-reveal>Show answer <span class="k">Space</span></button></div>`;
    rmain.innerHTML = `
      <div class="pagehead"><div><h1>Review</h1><p class="sub">${esc(title)} · ${graded.length} done · ${queue.length} left${due_total > cards.length ? ` of ${due_total}` : ""}</p></div>
        <a class="button small" href="${back}">End session</a></div>
      <div class="track" aria-hidden="true"><span style="width:${(graded.length / total) * 100}%"></span></div>
      <div class="flipcard ${revealed ? "is-flipped" : ""}" aria-live="polite">
        <div class="pass front" aria-hidden="${revealed}">${faces.front}</div>
        <div class="pass back" aria-hidden="${!revealed}">${faces.back}</div>
      </div>
      ${controls}`;
  }

  function reveal() {
    revealed = true;
    const el = rmain.querySelector(".flipcard");
    el.classList.add("is-flipped");
    el.querySelector(".front").setAttribute("aria-hidden", "true");
    el.querySelector(".back").setAttribute("aria-hidden", "false");
    rmain.querySelector(".revealrow").outerHTML = `<div class="grades">${GRADES.map(([g, label, cls], n) => `<button class="${cls}" data-grade="${g}">${label}<span class="k">${n + 1}</span></button>`).join("")}</div>`;
  }

  async function grade(g) {
    const card = queue[0];
    try {
      const result = await api(`/api/cards/${card.id}/review`, { method: "POST", body: { grade: g } });
      queue.shift();
      const updated = { ...card, difficulty: result.difficulty, difficulty_label: result.difficulty_label, due: result.due };
      if (g === "again") queue.push(updated);
      else graded.push({ card: updated, label: `+${until(result.due)}` });
      lastMovedId = card.id;
      toast(`Next review ${result.next_review}`);
      refreshNav();
    } catch (err) {
      toast(err.message);
    }
    revealed = false;
    render();
    renderBoard();
  }
  function skip() {
    if (queue.length > 1) queue.push(queue.shift());
    lastMovedId = null;
    revealed = false;
    render();
    renderBoard();
  }

  view.onclick = (e) => {
    if (e.target.closest("[data-jump]")) e.preventDefault();
    else if (e.target.closest("[data-reveal]") || (e.target.closest(".flipcard") && !revealed)) reveal();
    else if (e.target.closest("[data-skip]")) skip();
    else if (e.target.closest("[data-grade]")) grade(e.target.closest("[data-grade]").dataset.grade);
  };
  keys = (e) => {
    if (!queue.length) return;
    if (!revealed && (e.key === " " || e.key === "Enter")) {
      e.preventDefault();
      reveal();
    } else if (!revealed && e.key.toLowerCase() === "s") skip();
    else if (revealed && ["1", "2", "3", "4"].includes(e.key)) grade(GRADES[Number(e.key) - 1][0]);
  };
  render();
  renderBoard();
}

// --- router ----------------------------------------------------------------

async function route() {
  view.onclick = null;
  keys = null;
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  try {
    await refreshNav();
    if (parts[0] === "doc" && parts[1]) {
      const [, id, section, sub] = parts;
      if (section === "cards") await cardsView(id, sub);
      else if (section === "summaries") await summaryView(id, sub);
      else if (section === "export") await exportView(id);
      else await overview(id);
    } else if (parts[0] === "review") await reviewView(parts[1]);
    else await library();
  } catch (err) {
    renderError(err);
  }
  markActive();
  window.scrollTo(0, 0);
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") return setNavOpen(false);
  if (!keys || e.target.matches("textarea, input, select") || e.metaKey || e.ctrlKey || e.altKey) return;
  keys(e);
});
window.addEventListener("hashchange", route);
route();
