/* Frame Picker — panel logic (CEP, Node enabled). */
/* global window, document, require */
(function () {
"use strict";

const cep = window.__adobe_cep__;
const node = typeof require === "function";
const fs = node ? require("fs") : null;
const path = node ? require("path") : null;
const $ = (id) => document.getElementById(id);
/* Debug log of key events and playhead moves, read through the debug port. */
const LOG = []; window.WPlog = LOG;
function log(...a) { LOG.push([Date.now() % 100000, ...a]); if (LOG.length > 500) LOG.shift(); }

const LABEL = { yes: "נבחר", must: "חובה", no: "נדחה", "": "" };
let counts = null;   // {yes, must, no, open, seconds} for the active sequence
let countsFor = "";

function host(fn, arg) {
  return new Promise((resolve, reject) => {
    if (!cep) { reject(new Error("לא רץ בתוך פרמייר")); return; }
    const call = arg === undefined ? `WP.${fn}()` : `WP.${fn}(${JSON.stringify(arg)})`;
    cep.evalScript(call, (res) => {
      if (res === "EvalScript error.") { reject(new Error("שגיאת סקריפט בפרמייר")); return; }
      try {
        const v = JSON.parse(res);
        if (v && v.error) reject(new Error(v.error)); else resolve(v);
      } catch (e) { reject(new Error(`תשובה לא צפויה מפרמייר: ${res}`)); }
    });
  });
}
window.WPhost = host;  // used by the automated checks through the debug port

let sayTimer = null;
function say(t, kind) {
  const m = $("msg");
  m.textContent = t || ""; m.className = `msg ${kind || ""}`;
  clearTimeout(sayTimer);
  if (t && kind !== "ok") sayTimer = setTimeout(() => { m.textContent = ""; }, 4000);
}
function clock(s) {
  const m = Math.floor(s / 60), r = Math.round(s - m * 60);
  return `${m}:${String(r).padStart(2, "0")}`;
}

function show(d) {
  if (!d) return;
  if (d.sequence) $("seq").textContent = d.sequence;
  if (d.none) { $("pos").textContent = `${d.total || 0} רגעים`; $("name").textContent = "הסמן לא על רגע"; $("state").textContent = ""; return; }
  $("pos").textContent = `${d.index + 1} מתוך ${d.total} · ${(d.end - d.start).toFixed(1)} שניות`;
  $("name").textContent = d.name;
  $("state").textContent = LABEL[d.state] || "";
  $("state").className = `state ${d.state}`;
}

function showCounts() {
  if (!counts) { $("count").textContent = ""; return; }
  const c = counts;
  $("count").textContent =
    `נבחרו ${c.yes + c.must} (מהם ${c.must} חובה) · ${clock(c.seconds)} דקות · נדחו ${c.no} · נשארו ${c.open}`;
}

async function recount() {
  const l = await host("list");
  const c = { yes: 0, must: 0, no: 0, open: 0, seconds: 0 };
  for (const r of l.rows) {
    if (r[0]) c[r[0]] += 1; else c.open += 1;
    if (r[0] === "yes" || r[0] === "must") c.seconds += r[6] - r[5];
  }
  counts = c; countsFor = l.sequence; showCounts();
  return l;
}

async function refresh() {
  try {
    const d = await host("current");
    show(d);
    if (d.sequence !== countsFor) await recount();
  } catch (e) { say(e.message, "err"); }
}

/* Playback state belongs to the user: only space (or the play button) pauses it. Every jump,
   mark, skip or fast scan moves the playhead, which stops Premiere's playback, so afterwards we
   start it again when the user was playing. */
let playing = false;
async function resume() {
  if (playing) { try { await host("play"); } catch (e) { /* ignore */ } }
}
async function togglePlay() {
  try { await host(playing ? "stop" : "play"); playing = !playing; } catch (e) { say(e.message, "err"); }
}

async function mark(state) {
  try {
    const before = await host("current");
    if (before.none) { say("הסמן לא על רגע"); return; }
    const r = await host("mark", { state, advance: true, play: false });
    if (counts && r.marked) {
      const len = r.marked.end - r.marked.start, old = before.state;
      if (old) counts[old] -= 1; else counts.open -= 1;
      if (old === "yes" || old === "must") counts.seconds -= len;
      if (state) counts[state] += 1; else counts.open += 1;
      if (state === "yes" || state === "must") counts.seconds += len;
      showCounts();
    }
    say("");
    if (!playing && $("autoplay").checked) playing = true;
    await resume();
    await refresh();
  } catch (e) { say(e.message, "err"); }
}

async function go(dir) {
  try {
    const d = await host("go", { dir, play: false });
    if (d.edge) say(dir > 0 ? "זה הרגע האחרון" : "זה הרגע הראשון"); else { say(""); show(d); }
    if (dir > 0 && !playing && $("autoplay").checked) playing = true;
    await resume();
  } catch (e) { say(e.message, "err"); }
}

/* Cmd + arrow: jump 5 seconds. */
async function skip(sec) {
  try { await host("nudge", { d: sec }); await resume(); await refresh(); } catch (e) { say(e.message, "err"); }
}

/* Writes pipeline/selections.json next to the project file. */
async function finish() {
  say("שומר…");
  try {
    const l = await recount();
    if (!l.folder) { say("שמרו את הפרויקט קודם"); return; }
    const row = (r) => ({ name: r[1], file: r[2], in: +r[3].toFixed(3), out: +r[4].toFixed(3),
                          at: +r[5].toFixed(3), rating: r[0] });
    const picked = l.rows.filter((r) => r[0] === "yes" || r[0] === "must").map(row);
    const rejected = l.rows.filter((r) => r[0] === "no").map(row);
    const open = l.rows.filter((r) => !r[0]).map(row);
    const dir = path.join(l.folder, "pipeline");
    fs.mkdirSync(dir, { recursive: true });
    const file = path.join(dir, "selections.json");
    let all = {};
    try { all = JSON.parse(fs.readFileSync(file, "utf8")); } catch (e) { /* first time */ }
    all.project = l.project;
    all.sequences = all.sequences || {};
    all.sequences[l.sequence] = { saved: new Date().toISOString(), picked, rejected, undecided: open };
    fs.writeFileSync(file, JSON.stringify(all, null, 1));
    say(`✓ נשמר. ${picked.length} נבחרו, ${rejected.length} נדחו, ${open.length} בלי החלטה. הקובץ: pipeline/selections.json ליד הפרויקט.`, "ok");
    $("finish").textContent = "נשמר ✓";
    setTimeout(() => { $("finish").textContent = "סיימתי לבחור"; }, 2500);
  } catch (e) { say(e.message, "err"); }
}

/* ---------- keys ----------
   Each action has one key combo, stored per computer and changeable with "לימוד מקשים".
   A combo is e.code (layout independent, so Hebrew/English keyboard doesn't matter) plus modifiers.
   Premiere only hands a panel the keys it doesn't use itself: plain ← → need the "Frame Picker"
   keyboard layout. ↑ ↓ stay Premiere's own (jump to the next/previous edit, which stops playback);
   the panel only sees their release and restarts playback then. */
const ACTIONS = [
  ["yes", "כן"], ["must", "חובה"], ["no", "לא"], ["clear", "ביטול סימון"],
  ["next", "הרגע הבא"], ["prev", "הרגע הקודם"], ["play", "ניגון / עצירה"],
  ["fwd", "ריצה מהירה קדימה (להחזיק)"], ["back", "ריצה מהירה אחורה (להחזיק)"],
  ["skipf", "קפיצה 5 שניות קדימה"], ["skipb", "קפיצה 5 שניות אחורה"],
];
const DEFAULT_KEYS = {
  yes: "Digit3", must: "Digit4", no: "Digit5", clear: "Backspace",
  next: "ArrowDown", prev: "ArrowUp", play: "Space",
  fwd: "ArrowRight", back: "ArrowLeft", skipf: "Meta+ArrowRight", skipb: "Meta+ArrowLeft",
};
const KEY_STORE = "wp.keys.v1";
let keys = Object.assign({}, DEFAULT_KEYS);
try { Object.assign(keys, JSON.parse(localStorage.getItem(KEY_STORE) || "{}")); } catch (e) { /* defaults */ }
function saveKeys() { try { localStorage.setItem(KEY_STORE, JSON.stringify(keys)); } catch (e) { /* ignore */ } }

function comboOf(e) {
  const mods = (e.metaKey ? "Meta+" : "") + (e.ctrlKey ? "Ctrl+" : "") + (e.altKey ? "Alt+" : "") + (e.shiftKey ? "Shift+" : "");
  return mods + e.code;
}
const KEY_NAMES = { ArrowRight: "→", ArrowLeft: "←", ArrowUp: "↑", ArrowDown: "↓", Space: "רווח",
                    Backspace: "⌫", Enter: "Enter", Tab: "Tab", Escape: "Esc" };
function keyLabel(c) {
  if (!c) return "—";
  return c.split("+").map((p) => p === "Meta" ? "⌘" : p === "Ctrl" ? "⌃" : p === "Alt" ? "⌥" : p === "Shift" ? "⇧" :
    KEY_NAMES[p] || p.replace(/^Digit/, "").replace(/^Key/, "").replace(/^Numpad/, "Num ")).join(" ");
}
function actionOf(combo) { return Object.keys(keys).find((a) => keys[a] === combo) || ""; }

/* Ask Premiere for every key, plain and with ⌘ (macOS virtual key codes 0–126). Keys Premiere
   uses itself still won't arrive; the learn screen says so. */
if (cep && cep.registerKeyEventsInterest) {
  const list = [];
  for (let k = 0; k <= 126; k++) { list.push({ keyCode: k }); list.push({ keyCode: k, metaKey: true }); }
  cep.registerKeyEventsInterest(JSON.stringify(list));
}

/* ---------- fast scan ---------- */
const STEP = 40;
let scan = null, scanDir = 0, scanT0 = 0, scanBusy = false, scanCombo = "";
function scanSpeed(ms) { return ms < 1000 ? 4 : ms < 2500 ? 8 : 16; }
function startScan(dir, combo) {
  if (scan && scanDir === dir) return;
  if (scan) clearInterval(scan);
  if (playing) host("stop").catch(() => {});
  scanDir = dir; scanT0 = Date.now(); scanCombo = combo;
  scan = setInterval(async () => {
    if (scanBusy) return;
    scanBusy = true;
    try { await host("nudge", { d: scanDir * scanSpeed(Date.now() - scanT0) * STEP / 1000 }); } catch (e) { /* ignore */ }
    scanBusy = false;
  }, STEP);
}
function endScan() {
  if (!scan) return;
  clearInterval(scan); scan = null; scanDir = 0; scanCombo = "";
  resume().then(refresh);
}
window.addEventListener("blur", endScan);

/* ---------- learn screen ---------- */
let learning = "";   // action waiting for a key
function drawKeys() {
  for (const [id] of ACTIONS) {
    const b = document.querySelector(`#${id} b`);
    if (b) b.textContent = keyLabel(keys[id]);
  }
  const box = $("keylist");
  box.innerHTML = "";
  for (const [id, label] of ACTIONS) {
    const row = document.createElement("button");
    row.className = "krow" + (learning === id ? " wait" : "");
    row.innerHTML = `<span></span><kbd></kbd>`;
    row.firstChild.textContent = label;
    row.lastChild.textContent = learning === id ? "לחצו מקש…" : keyLabel(keys[id]);
    row.onclick = () => { learning = learning === id ? "" : id; drawKeys(); document.body.focus(); };
    box.appendChild(row);
  }
  $("hint").textContent = `להחזיק ${keyLabel(keys.fwd)} / ${keyLabel(keys.back)}: ריצה מהירה, מאיצה ככל שמחזיקים. ` +
    `${keyLabel(keys.skipf)} / ${keyLabel(keys.skipb)}: קפיצה של 5 שניות.`;
}
function learnKey(e) {
  if (["Meta", "Control", "Alt", "Shift"].includes(e.key)) return;   // wait for the real key
  if (e.code === "Escape") { learning = ""; drawKeys(); return; }
  const combo = comboOf(e), other = actionOf(combo);
  if (other && other !== learning) keys[other] = "";                 // a key does one thing only
  keys[learning] = combo;
  saveKeys();
  say(other && other !== learning ? `${keyLabel(combo)} עבר מ"${ACTIONS.find((x) => x[0] === other)[1]}". צריך לבחור שם מקש חדש.` :
      `${keyLabel(combo)} נשמר.`, other && other !== learning ? "err" : "ok");
  learning = "";
  drawKeys();
}
$("learn").onclick = () => {
  const open = $("learnbox").hidden;
  $("learnbox").hidden = !open; learning = "";
  $("learn").classList.toggle("on", open);
  drawKeys(); document.body.focus();
};
$("resetkeys").onclick = () => { keys = Object.assign({}, DEFAULT_KEYS); saveKeys(); learning = ""; drawKeys(); say("המקשים חזרו לברירת המחדל.", "ok"); };

/* ---------- key handling ---------- */
let downSeen = {};   // code -> true when its key-down reached us (Premiere may keep it)
document.addEventListener("keydown", (e) => {
  log("down", e.code, e.repeat, e.metaKey);
  if (learning) { e.preventDefault(); if (!e.repeat) learnKey(e); return; }
  const combo = comboOf(e), act = actionOf(combo);
  downSeen[e.code] = true;
  if (!act) { if (e.code === "Escape") e.preventDefault(); return; }
  e.preventDefault();
  if (act === "fwd") { startScan(1, combo); return; }
  if (act === "back") { startScan(-1, combo); return; }
  if (e.repeat) return;                       // no auto-repeat for everything else
  if (act === "yes" || act === "must" || act === "no") mark(act);
  else if (act === "clear") mark("");
  else if (act === "next") go(1);
  else if (act === "prev") go(-1);
  else if (act === "play") togglePlay();
  else if (act === "skipf") skip(5);
  else if (act === "skipb") skip(-5);
});
document.addEventListener("keyup", (e) => {
  log("up", e.code, e.metaKey);
  if (learning) return;
  const seen = downSeen[e.code]; delete downSeen[e.code];
  if (scan && (e.code === scanCombo.split("+").pop())) { e.preventDefault(); endScan(); return; }
  /* ↑ ↓ (or any next/prev key Premiere keeps): Premiere already jumped, so just restart playback. */
  const act = actionOf(comboOf(e));
  if (!seen && (act === "next" || act === "prev")) {
    if (!playing && act === "next" && $("autoplay").checked) playing = true;
    resume().then(refresh);
  }
});

$("yes").onclick = () => mark("yes");
$("must").onclick = () => mark("must");
drawKeys();
$("no").onclick = () => mark("no");
$("next").onclick = () => go(1);
$("prev").onclick = () => go(-1);
$("play").onclick = togglePlay;
$("finish").onclick = finish;
window.addEventListener("focus", refresh);
document.body.tabIndex = 0;
refresh();
}());
