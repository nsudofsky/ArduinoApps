// Drawing Robot page. Talks to python/main.py over the web_ui brick's socket:
//   we send: hello, command {text}, stop, clear
//   we get:  hello {gallery, where, size, paper, history, status}, status, queued, result, paper
const socket = io(window.location.origin);
const $ = (id) => document.getElementById(id);

const PLACE = { center: "", top_left: "in the top left", top: "at the top", top_right: "in the top right",
  left: "on the left", right: "on the right", bottom_left: "in the bottom left", bottom: "at the bottom",
  bottom_right: "in the bottom right" };
const ARROW = { top_left: "↖", top: "↑", top_right: "↗", left: "←", center: "•", right: "→",
  bottom_left: "↙", bottom: "↓", bottom_right: "↘" };
const SPOT = { top_left: [0, 0], top: [1, 0], top_right: [2, 0], left: [0, 1], center: [1, 1], right: [2, 1],
  bottom_left: [0, 2], bottom: [1, 2], bottom_right: [2, 2] };
const BOX = { small: 60, medium: 85, large: 115 };   // on the 300 x 300 paper preview
const EXAMPLES = [
  "draw a little kitty",
  "draw a house and a sun, then tell me the yaw",
  'Type "Hi" on the LED matrix and then send back on MQTT on topic fred message "I am done"',
  "draw a big flower",
  "draw a dragon",
  "draw my friend Sam",
];

let gallery = {}, pick = { word: null, where: "center", size: "medium" };
let pending = [];   // commands sent but not answered yet, shown greyed in the log

// ---------------------------------------------------------------- drawing helpers
function strokesSvg(strokes, x = 0, y = 0, s = 100, cls = "stroke") {
  return strokes.map((st) => `<polyline class="${cls}" points="${st.map(([px, py]) =>
    `${(x + px * s).toFixed(1)},${(y + py * s).toFixed(1)}`).join(" ")}"/>`).join("");
}
const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ---------------------------------------------------------------- 1 · pick a doodle
function buildPicker(where, sizes) {
  $("gallery").innerHTML = Object.keys(gallery).map((w) =>
    `<button class="doodle" data-w="${esc(w)}"><svg viewBox="-6 -6 112 112">${strokesSvg(gallery[w])}</svg>
     <div class="name">${esc(w)}</div></button>`).join("");
  $("gallery").querySelectorAll(".doodle").forEach((b) => b.onclick = () => { pick.word = b.dataset.w; refresh(); });

  $("size").innerHTML = sizes.map((s) => `<button data-s="${s}">${s}</button>`).join("");
  $("size").querySelectorAll("button").forEach((b) => b.onclick = () => { pick.size = b.dataset.s; refresh(); });
  refresh();
}

function sentence() {
  if (!pick.word) return null;
  const size = pick.size === "medium" ? "" : (pick.size === "small" ? "small " : "big ");
  const what = `${size}${pick.word}`;
  const a = /^[aeiou]/.test(what) ? "an" : "a";
  return `draw ${a} ${what}`;
}

function refresh() {
  document.querySelectorAll(".doodle").forEach((b) => b.classList.toggle("on", b.dataset.w === pick.word));
  document.querySelectorAll("#size button").forEach((b) => b.classList.toggle("on", b.dataset.s === pick.size));
  const s = sentence();
  $("sentence").textContent = s ? `“${s}”` : "pick a doodle above";
  $("draw").disabled = !s;
}

function sendCommand(text) {
  text = text.trim();
  if (!text) return;
  socket.emit("command", { text });
}
$("draw").onclick = () => sendCommand(sentence());
$("free").onsubmit = (e) => { e.preventDefault(); sendCommand($("text").value); $("text").value = ""; };
$("examples").innerHTML = EXAMPLES.map((t) => `<button>${esc(t.length > 48 ? t.slice(0, 46) + "…" : t)}</button>`).join("");
$("examples").querySelectorAll("button").forEach((b, i) => b.onclick = () => { $("text").value = EXAMPLES[i]; $("text").focus(); });
$("stop").onclick = () => { socket.emit("stop", {}); pending = []; drawLog(); };
$("clear").onclick = () => socket.emit("clear", {});

// ---------------------------------------------------------------- the paper
function drawPaper(items) {
  // items carry box = [left, top, side] in mm on the drawing area (x -54..54, y 64..114, y = away from the robot)
  const X0 = -54, Y1 = 114, K = 2.5;      // 2.5 px per mm on a 270 x 125 view
  const n = items.length;
  $("paper").innerHTML = items.map((it, i) => {
    const [left, top, s] = it.box || [-16, 89, 32];
    const strokes = gallery[it.subject] || [];
    return strokesSvg(strokes, (left - X0) * K, (Y1 - top) * K, s * K, i === n - 1 ? "stroke new" : "stroke");
  }).join("");
}

// ---------------------------------------------------------------- the log
function stepChip(st) {
  const args = Object.entries(st).filter(([k]) => k !== "skill" && k !== "asked")
    .map(([k, v]) => `${k}=${esc(v)}`).join(" ");
  return `<span class="step"><b>${esc(st.skill)}</b> ${args}</span>`;
}

function entryHtml(r) {
  if (r.waiting) {
    return `<div class="entry"><span class="cmd">${esc(r.command)}</span><span class="src">${esc(r.source || "")}</span>
      <div class="res wait">waiting its turn / thinking…</div></div>`;
  }
  const res = String(r.result || "");
  const cls = res.startsWith("refused") ? "no" : (res.startsWith("error") || res.startsWith("stopped")) ? "err" : "ok";
  const icon = cls === "ok" ? "✓" : cls === "no" ? "✋" : "✕";
  const steps = Array.isArray(r.plan) ? r.plan.map(stepChip).join("") : "";
  const c = Array.isArray(r.confidence) ? (r.confidence.length ? Math.min(...r.confidence) : null) : r.confidence;
  const conf = typeof c === "number"
    ? `<span>sure: <span class="conf"><i class="${c < 0.85 ? "low" : ""}" style="width:${Math.round(c * 100)}%"></i></span> ${Math.round(c * 100)}%</span>` : "";
  const think = r.think_s != null ? `<span>thought for ${r.think_s} s</span>` : "";
  return `<div class="entry"><div class="cmd">${esc(r.command)}</div>
    ${steps ? `<div class="steps">${steps}</div>` : ""}
    <div class="res ${cls}">${icon} ${esc(res)}</div>
    <div class="meta">${think}${conf}</div></div>`;
}

let results = [];
function drawLog() {
  const all = [...pending.map((p) => ({ ...p, waiting: true })).reverse(), ...results.slice().reverse()];
  $("log").innerHTML = all.length ? all.map(entryHtml).join("") : `<div class="muted">Nothing yet.</div>`;
}

// ---------------------------------------------------------------- status
function showStatus(s) {
  const st = s.state || "?";
  const cls = st === "idle" ? "good" : (st === "thinking" || st === "running") ? "busy" : "wait";
  const label = st === "idle" ? "ready" : st === "warming up" ? "warming up (about a minute)" : st + (s.detail ? ` · ${s.detail}` : "");
  $("state").className = `pill ${cls}`;
  $("state").textContent = label;
  $("queue").textContent = s.queue ? `${s.queue} waiting` : "";
}

// ---------------------------------------------------------------- socket
socket.on("connect", () => socket.emit("hello", {}));
socket.on("disconnect", () => { $("state").className = "pill bad"; $("state").textContent = "disconnected"; });
socket.on("hello", (h) => {
  gallery = h.gallery || {};
  results = h.history || [];
  buildPicker(h.where || Object.keys(SPOT), h.size || ["small", "medium", "large"]);
  drawPaper(h.paper || []);
  if (h.status) showStatus(h.status);
  drawLog();
});
socket.on("status", showStatus);
socket.on("queued", (q) => { pending.push(q); drawLog(); });
socket.on("result", (r) => {
  const i = pending.findIndex((p) => p.command === r.command);
  if (i >= 0) pending.splice(i, 1);
  results.push(r);
  results = results.slice(-20);
  drawLog();
});
socket.on("paper", drawPaper);

// ---------------------------------------------------------------- 3 · classmates' robots
const FRIEND_EXAMPLES = ["/status", 'Type "Hi" on the LED matrix and then send back on MQTT on topic tasha message "hi from Tasha"'];
let friendLog = [];
$("friend-examples").innerHTML = FRIEND_EXAMPLES.map((t) => `<button>${esc(t.length > 48 ? t.slice(0, 46) + "…" : t)}</button>`).join("");
$("friend-examples").querySelectorAll("button").forEach((b, i) => b.onclick = () => { $("friend-text").value = FRIEND_EXAMPLES[i]; $("friend-text").focus(); });
$("friend-form").onsubmit = (e) => {
  e.preventDefault();
  socket.emit("friend_send", { name: $("friend-name").value.trim(), text: $("friend-text").value });
  $("friend-text").value = "";
};
function prettyFriend(text) {
  try { const j = JSON.parse(text); return typeof j === "object" ? Object.entries(j).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ") : String(j); }
  catch { return text; }
}
socket.on("friend_msg", (m) => {
  const t = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  friendLog.unshift({ ...m, t });
  friendLog = friendLog.slice(0, 60);
  $("friend-log").innerHTML = friendLog.map((f) => `<div class="entry fmsg ${f.mine ? "mine" : ""} ${f.error ? "err" : ""}">
      <div class="meta"><span>${esc(f.t)}</span><span>${f.mine ? "you → " : ""}${esc(f.topic)}</span></div>
      <div>${esc(prettyFriend(f.text))}</div></div>`).join("");
});
