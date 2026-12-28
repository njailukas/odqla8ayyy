// GhostAI Krea2 Fix: change one thing in a finished photo (a mug, a sign's text, a logo...). The gallery's "Fix this"
// sends a photo here; say what to change (and, if you like, drag a box around it) and press FIX. Qwen Edit makes the
// change and only the part that changed goes back into your photo. FIX queues only this panel (and its three model
// loaders); the workflow's own Run never runs it (see the queuePrompt wrap below).
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { injectGhostTheme, h, ghostIcon, ghostPanel, sectionHead, ghostButton, hideWidget, ghostNodeChrome, noDefaultPreview } from "./ghost_ui.js";
import { upscaler, sendToUpscaler, metaSwitch, savePhoto } from "./ghostai_krea2v2_upscale.js";

const FIX = "GhostAIKrea2V2Fix";
const PANEL_W = 760, PANEL_H = 1392, VIEW_H = 940;

const CSS = String.raw`
.g2xfix .g2x-main{flex:1; min-height:0; display:flex; flex-direction:column; gap:12px; padding:16px 18px 18px}
.g2xfix .ttl{font:650 15px/1 var(--g2x-sans); color:var(--g2x-ecto); letter-spacing:.01em}
.g2xfix .view{position:relative; height:${VIEW_H}px; flex:none; border-radius:12px; overflow:hidden; background:var(--g2x-deep);
  border:1px dashed var(--g2x-line-2); touch-action:none; --pos:50%}
.g2xfix .view.has{border-style:solid; border-color:var(--g2x-line); cursor:crosshair}
.g2xfix .view.cmp{cursor:ew-resize}
.g2xfix .view.flash{animation:g2xfix-in .9s var(--g2x-ease)}
@keyframes g2xfix-in{0%{box-shadow:inset 0 0 0 2px var(--g2x-ecto), 0 0 30px rgba(var(--g2x-glow-rgb),.5)}100%{box-shadow:none}}
.g2xfix .view img{position:absolute; inset:0; width:100%; height:100%; object-fit:contain; user-select:none; -webkit-user-drag:none; pointer-events:none}
.g2xfix .view .after, .g2xfix .view .before{display:none}
.g2xfix .view.cmp .photo{display:none}
.g2xfix .view.cmp .after, .g2xfix .view.cmp .before{display:block}
.g2xfix .view .before{clip-path:inset(0 calc(100% - var(--pos)) 0 0)}
.g2xfix .view .line, .g2xfix .view .knob, .g2xfix .view .lbl{display:none}
.g2xfix .view.cmp .line{display:block; position:absolute; top:0; bottom:0; left:var(--pos); width:1.5px; margin-left:-.75px; background:var(--g2x-ecto);
  box-shadow:0 0 10px rgba(var(--g2x-glow-rgb),.7); pointer-events:none}
.g2xfix .view.cmp .knob{display:flex; position:absolute; top:50%; left:var(--pos); width:34px; height:34px; margin:-17px 0 0 -17px; border-radius:50%;
  background:rgba(var(--g2x-bg-rgb),.7); border:1.5px solid var(--g2x-ecto); box-shadow:var(--g2x-glow); pointer-events:none;
  align-items:center; justify-content:center; color:var(--g2x-ecto); font:600 12px/1 var(--g2x-sans); letter-spacing:-1px}
.g2xfix .view.cmp .lbl{display:block; position:absolute; top:10px; font:600 9.5px/1 var(--g2x-sans); letter-spacing:.12em; text-transform:uppercase;
  color:var(--g2x-ecto); padding:5px 8px; border-radius:6px; background:rgba(var(--g2x-bg-rgb),.55); border:1px solid var(--g2x-line-2); pointer-events:none}
.g2xfix .view .lbl.l{left:10px} .g2xfix .view .lbl.r{right:10px}
.g2xfix .view .ph{position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:9px; text-align:center; padding:0 40px}
.g2xfix .view .ph b{font:600 14px/1.3 var(--g2x-sans); color:var(--g2x-ecto)}
.g2xfix .view .ph span{font:500 11px/1.5 var(--g2x-sans); color:var(--g2x-dim)}
.g2xfix .view.has .ph{display:none}
.g2xfix .view .box{position:absolute; display:none; border:1.5px solid var(--g2x-ecto); border-radius:4px; pointer-events:none;
  box-shadow:0 0 0 9999px rgba(0,0,0,.38), 0 0 14px rgba(var(--g2x-glow-rgb),.55)}
.g2xfix .view .box.on{display:block}
.g2xfix .view.cmp .box{display:none}
.g2xfix .view .x{position:absolute; right:8px; top:8px; z-index:2; height:26px; padding:0 9px; font:600 10px/1 var(--g2x-sans); letter-spacing:.06em;
  display:none; align-items:center; background:rgba(var(--g2x-bg-rgb),.8)}
.g2xfix .view .x.on{display:flex}
.g2xfix .view.cmp .x{display:none}
.g2xfix .view.cmp .x.back{display:flex}
.g2xfix .view::after{content:""; position:absolute; inset:0; pointer-events:none; opacity:0; transition:opacity .4s var(--g2x-ease);
  background:linear-gradient(100deg, transparent 30%, rgba(var(--g2x-acc-rgb),.16) 50%, transparent 70%); background-size:250% 100%}
.g2xfix.busy .view::after{opacity:1; animation:g2xfix-sh 1.3s linear infinite}
.g2xfix .hint{margin-top:-4px; text-align:center; font:500 10.5px/1.4 var(--g2x-sans); color:var(--g2x-faint)}
.g2xfix textarea.g2x-field{display:block; resize:none; padding:10px 12px; font:13px/1.45 var(--g2x-sans); user-select:text}
.g2xfix .run{width:100%; height:46px; flex:none; display:flex; align-items:center; justify-content:center; gap:9px; font-size:11.5px; letter-spacing:.14em;
  color:var(--g2x-bg); background:var(--g2x-ecto); border-color:var(--g2x-ecto); box-shadow:var(--g2x-glow); position:relative; overflow:hidden}
.g2xfix .run:hover{background:var(--g2x-hi); color:var(--g2x-bg)}
.g2xfix .run:disabled{opacity:.5; cursor:default; box-shadow:none}
.g2xfix .run.busy::after{content:""; position:absolute; inset:0; background:linear-gradient(100deg, transparent 30%, rgba(255,255,255,.35) 50%, transparent 70%);
  background-size:250% 100%; animation:g2xfix-sh 1.2s linear infinite}
@keyframes g2xfix-sh{from{background-position:120% 0}to{background-position:-120% 0}}
.g2xfix .st{min-height:16px; text-align:center; font:500 10.5px/1.4 var(--g2x-sans); color:var(--g2x-faint)}
.g2xfix .st.warn{color:#ffb4a8}
.g2xfix .acts{display:flex; gap:8px}
.g2xfix .acts .g2x-btn{flex:1; height:32px; padding:0 8px; font-size:10.5px; letter-spacing:.06em}
.g2xfix .acts .g2x-btn:disabled{opacity:.35; cursor:default}
.g2xfix .acts .g2x-btn.dl{color:var(--g2x-bg); background:var(--g2x-ecto); border-color:var(--g2x-ecto); box-shadow:var(--g2x-glow-soft)}
`;

const parseRef = (v) => {
  const m = /^(.*?)(?:\s*\[(input|output|temp)\])?$/.exec(v || "");
  const path = m[1], type = m[2] || "input", i = path.lastIndexOf("/");
  return { filename: i >= 0 ? path.slice(i + 1) : path, subfolder: i >= 0 ? path.slice(0, i) : "", type };
};
const toRef = (it) => `${it.subfolder ? `${it.subfolder}/` : ""}${it.filename} [${it.type || "output"}]`;
const thumbUrl = (r, w) => api.apiURL(`/ghostai_krea2v2/thumb?filename=${encodeURIComponent(r.filename)}&type=${r.type || "output"}&subfolder=${encodeURIComponent(r.subfolder || "")}&w=${w}`);
async function upload(file) {
  const body = new FormData();
  body.append("image", file);
  const r = await api.fetchApi("/upload/image", { method: "POST", body });
  if (r.status !== 200) throw new Error(`upload failed (${r.status})`);
  const d = await r.json();
  return `${d.subfolder ? `${d.subfolder}/` : ""}${d.name} [input]`;
}
function injectCss() {
  injectGhostTheme();
  if (!document.getElementById("g2xfix-css")) document.head.appendChild(h("style", { id: "g2xfix-css" }, CSS));
}

// ---- queueing: the workflow's Run leaves Fix out; FIX queues only Fix (and the loaders it needs)
window.__g2xFixRuns = window.__g2xFixRuns || new Set();
let fixNow = false;
if (!api.__g2xFixWrapped) {
  api.__g2xFixWrapped = true;
  const orig = api.queuePrompt.bind(api);
  api.queuePrompt = async function (number, data, ...rest) {
    if (!fixNow && data?.output) {
      const drop = new Set((app.graph?._nodes || []).filter((n) => n.type === FIX).map((n) => String(n.id)));
      if (drop.size && Object.keys(data.output).some((id) => drop.has(id)))
        data = { ...data, output: Object.fromEntries(Object.entries(data.output).filter(([id]) => !drop.has(id))) };
    }
    return orig(number, data, ...rest);
  };
}
function onlyPart(out, ids) {
  const keep = {}, todo = ids.map(String);
  while (todo.length) {
    const id = todo.pop();
    if (keep[id] || !out[id]) continue;
    keep[id] = out[id];
    for (const v of Object.values(out[id].inputs || {})) if (Array.isArray(v) && v.length === 2) todo.push(String(v[0]));
  }
  return keep;
}
async function queueFix(node) {
  const p = await app.graphToPrompt();
  fixNow = true; window.__g2xFixPending = true;
  try {
    const r = await api.queuePrompt(0, { output: onlyPart(p.output, [node.id]), workflow: p.workflow });
    if (r?.prompt_id) window.__g2xFixRuns.add(r.prompt_id);
    return r;
  } finally { fixNow = false; window.__g2xFixPending = false; }
}
export const fixer = () => (app.graph?._nodes || []).find((n) => n.type === FIX);

// ---- the panel
function setup(node) {
  injectCss();
  ghostNodeChrome(node);
  const W = (n) => node.widgets?.find((x) => x.name === n);
  const setW = (n, v) => { const x = W(n); if (x) { x.value = v; x.callback?.(v); } app.graph?.setDirtyCanvas?.(true, false); };
  ["image", "instruction", "area", "take"].forEach((n) => W(n) && hideWidget(W(n)));
  let running = false, progress = null, note = "", warn = false, result = null;   // result: {after, before, info}
  const { root, body } = ghostPanel();
  root.classList.add("g2xfix");
  const meta = metaSwitch(node, () => refresh());
  node._g2xSyncMeta = meta.sync;
  body.append(h("div", { class: "g2x-head" }, ghostIcon(), h("span", { class: "ttl" }, "Fix"), h("span", { class: "g2x-spacer" }), meta.el,
    h("span", { class: "g2x-badge" }, "Qwen Edit")));

  // 01 the photo: drag to mark where (optional); after a fix, before / after
  const photo = h("img", { class: "photo", alt: "", draggable: "false" });
  const after = h("img", { class: "after", alt: "" }), before = h("img", { class: "before", alt: "" });
  const box = h("div", { class: "box" });
  const clearBox = ghostButton("Clear box", (e) => { e.stopPropagation(); setW("area", ""); refresh(); }, "x");
  const backBtn = ghostButton("Back to photo", (e) => { e.stopPropagation(); result = null; refresh(); }, "x back");
  backBtn.title = "Back to your photo (to mark another area or change the request)";
  const pick = h("input", { type: "file", accept: "image/*", style: { display: "none" } });
  const view = h("div", { class: "view", title: "" }, photo, after, before, box, h("div", { class: "line" }), h("div", { class: "knob" }, "‹›"),
    h("span", { class: "lbl l" }, "Before"), h("span", { class: "lbl r" }, "After"),
    h("div", { class: "ph" }, h("b", {}, "Press “Fix this” on a photo in the gallery"), h("span", {}, "Or drop any photo here, or click to upload one.")),
    clearBox, backBtn, pick);
  let nat = { w: 0, h: 0 };
  photo.addEventListener("load", () => { nat = { w: photo.naturalWidth, h: photo.naturalHeight }; drawBox(); });
  const shown = () => {   // where the photo sits inside the view (object-fit: contain)
    const r = view.getBoundingClientRect(), k = r.width / view.offsetWidth || 1;   // canvas zoom
    const vw = view.offsetWidth, vh = view.offsetHeight;
    const s = nat.w ? Math.min(vw / nat.w, vh / nat.h) : 1, dw = nat.w * s, dh = nat.h * s;
    return { r, k, ox: (vw - dw) / 2, oy: (vh - dh) / 2, dw, dh };
  };
  const frac = (e) => {
    const g = shown();
    return [Math.min(1, Math.max(0, ((e.clientX - g.r.left) / g.k - g.ox) / g.dw)), Math.min(1, Math.max(0, ((e.clientY - g.r.top) / g.k - g.oy) / g.dh))];
  };
  function drawBox(a = W("area")?.value) {
    const v = (a || "").split(",").map(Number);
    const on = v.length === 4 && v.every((x) => isFinite(x)) && !!W("image")?.value;
    box.classList.toggle("on", on);
    clearBox.classList.toggle("on", on && !running);
    if (!on) return;
    const g = shown();
    Object.assign(box.style, { left: `${g.ox + Math.min(v[0], v[2]) * g.dw}px`, top: `${g.oy + Math.min(v[1], v[3]) * g.dh}px`,
      width: `${Math.abs(v[2] - v[0]) * g.dw}px`, height: `${Math.abs(v[3] - v[1]) * g.dh}px` });
  }
  let drag = null;
  view.addEventListener("pointerdown", (e) => {
    if (e.target.closest("button")) return;
    if (!W("image")?.value) { pick.click(); return; }
    e.stopPropagation(); view.setPointerCapture(e.pointerId);
    if (result) { drag = { cmp: true }; setPos(e); return; }
    if (running) return;
    drag = { a: frac(e), moved: false };
  });
  view.addEventListener("pointermove", (e) => {
    if (!drag) return;
    e.stopPropagation();
    if (drag.cmp) return setPos(e);
    const b = frac(e);
    if (!drag.moved && Math.hypot(b[0] - drag.a[0], b[1] - drag.a[1]) < 0.01) return;
    drag.moved = true;
    drawBox([drag.a[0], drag.a[1], b[0], b[1]].map((x) => x.toFixed(4)).join(","));
  });
  const endDrag = (e) => {
    if (!drag) return;
    if (!drag.cmp && drag.moved) {
      const b = frac(e), [x0, x1] = [drag.a[0], b[0]].sort((p, q) => p - q), [y0, y1] = [drag.a[1], b[1]].sort((p, q) => p - q);
      setW("area", (x1 - x0) * nat.w < 16 || (y1 - y0) * nat.h < 16 ? "" : [x0, y0, x1, y1].map((x) => x.toFixed(4)).join(","));
      refresh();
    }
    drag = null;
  };
  view.addEventListener("pointerup", endDrag);
  view.addEventListener("pointercancel", () => { drag = null; drawBox(); });
  function setPos(e) {
    const r = view.getBoundingClientRect();
    view.style.setProperty("--pos", `${Math.min(100, Math.max(0, ((e.clientX - r.left) / r.width) * 100))}%`);
  }
  const takeFile = async (f) => {
    if (!f || !f.type.startsWith("image/")) return;
    try { use(await upload(f)); } catch (err) { note = String(err.message || err); warn = true; refresh(); }
  };
  pick.addEventListener("change", () => { takeFile(pick.files[0]); pick.value = ""; });
  view.addEventListener("dragover", (e) => { e.preventDefault(); e.stopPropagation(); });
  view.addEventListener("drop", (e) => { e.preventDefault(); e.stopPropagation(); takeFile(e.dataTransfer.files[0]); });
  const hint = h("div", { class: "hint" }, "");

  // 02 what to fix
  const text = h("textarea", { class: "g2x-field", rows: "3", spellcheck: "false",
    placeholder: "Say what to change, e.g. remove the mug from the table · change the text on the sign to “OPEN” · remove the logo on her top" });
  for (const ev of ["keydown", "keyup", "keypress"]) text.addEventListener(ev, (e) => e.stopPropagation());
  text.value = W("instruction")?.value || "";
  text.addEventListener("input", () => { setW("instruction", text.value); refresh(); });

  // FIX, then: try again / keep fixing this one / upscale / download
  const runBtn = h("button", { type: "button", class: "g2x-btn run" }, h("span", {}, "FIX"));
  const st = h("div", { class: "st" }, "");
  async function go() {
    if (running) return;
    if (!W("image")?.value) { note = "Pick a photo first: press “Fix this” on a photo in the gallery."; warn = true; return refresh(); }
    if (!(W("instruction")?.value || "").trim()) { note = "Say what to change first."; warn = true; text.focus(); return refresh(); }
    note = ""; warn = false; running = true; progress = null; result = null; refresh();
    setW("take", Math.floor(Math.random() * 2 ** 31));   // every Fix is a new take (never ComfyUI's cached one)
    try { await queueFix(node); }
    catch (err) { running = false; note = `Couldn't start: ${err.message || err}`; warn = true; refresh(); }
  }
  runBtn.addEventListener("click", go);
  const again = ghostButton("Try again", (e) => { e.stopPropagation(); go(); });
  again.title = "The same fix on the same photo, another take";
  const more = ghostButton("Fix more on this", (e) => { e.stopPropagation(); if (result?.after) use(toRef(result.after)); });
  more.title = "Use the fixed photo and fix something else on it";
  const up = ghostButton("Upscale", (e) => { e.stopPropagation(); if (result?.after) sendToUpscaler({ ...result.after }); });
  up.title = "Send the fixed photo to the upscaler";
  const dl = ghostButton("Download", (e) => {
    e.stopPropagation();
    if (result?.after) savePhoto(result.after, meta.on());
  }, "dl");
  const acts = h("div", { class: "acts" }, again, more, up, dl);

  body.append(h("div", { class: "g2x-main" },
    sectionHead("01", "Photo", "drag to mark where (optional)"), view, hint,
    sectionHead("02", "What to fix"), text,
    runBtn, st, acts));

  let showing = null;
  function refresh() {
    const v = W("image")?.value || "";
    if (v !== showing) {
      showing = v;
      if (v) { nat = { w: 0, h: 0 }; photo.src = thumbUrl(parseRef(v), 1600); photo.style.display = ""; }
      else { photo.removeAttribute("src"); photo.style.display = "none"; }
    }
    view.classList.toggle("has", !!v);
    view.classList.toggle("cmp", !!result?.after);
    if (text.value !== (W("instruction")?.value || "") && document.activeElement !== text) text.value = W("instruction")?.value || "";
    drawBox();
    hint.textContent = result?.after ? "Drag to compare before and after"
      : v ? (box.classList.contains("on") ? "Only the marked area can change. Clear box to let the fix find the spot itself."
        : "Optional: drag a box around the thing to fix. Without one, only what changed is kept.") : "";
    runBtn.disabled = running;
    runBtn.classList.toggle("busy", running);
    runBtn.firstChild.textContent = running ? (progress != null ? `FIXING… ${Math.round(progress * 100)}%` : "FIXING…") : "FIX";
    st.textContent = running ? "A fix takes about 20–40 s (the first one about a minute while Qwen Edit loads)."
      : note || (result?.info || (v ? `Saved as <photo>_fix.png next to your photos${meta.on() ? ", without metadata" : ""}. Your photo itself stays as it is.` : ""));
    st.classList.toggle("warn", warn && !running);
    for (const b of [again, more, up, dl]) b.disabled = running || !result?.after;
    again.disabled = running || !v || !(W("instruction")?.value || "").trim();
    up.style.display = upscaler() ? "" : "none";
  }
  function use(ref) {   // the request box keeps what you typed (often the same fix on the next photo)
    setW("image", ref); setW("area", ""); result = null; note = ""; warn = false;
    refresh();
    view.classList.remove("flash"); void view.offsetWidth; view.classList.add("flash");
  }
  node._g2xAcceptEdit = async (it) => {   // the gallery's "Fix this"
    use(toRef(it));
    const c = app.canvas;
    if (c) {   // bring Fix into view
      const vw = c.canvas.clientWidth || c.canvas.width, vh = c.canvas.clientHeight || c.canvas.height;
      const s = Math.max(0.2, Math.min(1, vw / (node.size[0] + 80), vh / (node.size[1] + 120)));
      c.ds.scale = s;
      c.ds.offset = [vw / s / 2 - (node.pos[0] + node.size[0] / 2), vh / s / 2 - (node.pos[1] + node.size[1] / 2)];
      c.setDirty(true, true);
    }
  };
  node._g2xEditLabel = "Fix this";
  node._g2xEditSent = "In Fix ✓";
  node._g2xFixShow = (msg) => {
    const a = msg?.g2x_after?.[0], b = msg?.g2x_before?.[0], info = msg?.g2x_info?.[0] || "";
    if (a) {
      result = { after: a, before: b, info };
      const t = `&v=${Date.now()}`;
      after.src = thumbUrl(a, 1600) + t;
      if (b) before.src = thumbUrl(b, 1600) + t;
      view.style.setProperty("--pos", "50%");
      note = ""; warn = false;
      node.properties = node.properties || {};
      node.properties.g2x_last = result;
    } else if (info) { result = null; note = info; warn = true; }
    refresh();
  };
  node._g2xFixBusy = (on, p) => { running = on; progress = on ? p : null; root.classList.toggle("busy", on); refresh(); };
  node._g2xRefresh = () => { const r = node.properties?.g2x_last; if (r?.after && !result && W("image")?.value) node._g2xFixShow({ g2x_after: [r.after], g2x_before: [r.before], g2x_info: [r.info] }); else refresh(); };
  node.addDOMWidget("ghostai_panel", "ghostai_panel", root, { serialize: false, getMinHeight: () => PANEL_H, getMaxHeight: () => PANEL_H });
  node.setSize([Math.max(PANEL_W, node.size[0]), node.computeSize()[1]]);
  refresh();
}

// ---- running state: only for fix runs
let fixRun = null;
api.addEventListener("execution_start", (e) => {
  const id = e?.detail?.prompt_id;
  if (window.__g2xFixRuns.has(id) || window.__g2xFixPending) { window.__g2xFixRuns.add(id); fixRun = id; fixer()?._g2xFixBusy?.(true, null); }
});
api.addEventListener("progress", (e) => {
  const d = e?.detail;
  if (!fixRun || !d || (d.prompt_id && d.prompt_id !== fixRun)) return;
  const n = fixer();
  if (n && String(d.node) === String(n.id) && d.max) n._g2xFixBusy?.(true, d.value / d.max);
});
for (const ev of ["executing", "execution_success", "execution_error", "execution_interrupted"]) {
  api.addEventListener(ev, (e) => {
    if (!fixRun) return;
    const d = e?.detail;
    const done = ev !== "executing" || d == null || (typeof d === "object" && d.node == null);
    if (done && (!d?.prompt_id || d.prompt_id === fixRun)) {
      fixRun = null;
      const n = fixer();
      n?._g2xFixBusy?.(false);
      if (ev === "execution_error") n?._g2xFixShow?.({ g2x_info: [`Fix failed: ${d?.exception_message || "see the ComfyUI console"}`.slice(0, 300)] });
    }
  });
}
// the result message, read here too: ComfyUI's own hand-off to onExecuted skips runs queued with only some nodes
api.addEventListener("executed", (e) => {
  const d = e?.detail, id = String(d?.display_node ?? d?.node ?? "");
  const n = (app.graph?._nodes || []).find((x) => x.type === FIX && String(x.id) === id);
  if (n && d?.output) n._g2xFixShow?.(d.output);
});

app.registerExtension({
  name: "GhostAI.Krea2V2.Fix",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== FIX) return;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () { const r = created?.apply(this, arguments); setup(this); noDefaultPreview(this); return r; };
    const configured = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const r = configured?.apply(this, arguments);
      setTimeout(() => { this.setSize([Math.max(PANEL_W, this.size[0]), this.computeSize()[1]]); this._g2xSyncMeta?.(); this._g2xRefresh?.(); }, 0);
      return r;
    };
  },
});
