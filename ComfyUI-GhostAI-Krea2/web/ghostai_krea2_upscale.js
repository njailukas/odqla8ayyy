// GhostAI Krea2 Upscaler: the panel (photo, size, Upscale; SeedVR2 does the work, see ghostai_krea2_upscale.py) and the Upscale Result panel (before / after slider). The gallery's "Upscale image" button sends a
// photo here. Upscale queues only the upscaler; the workflow's own Run never runs it (see the queuePrompt wrap below).
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { injectGhostTheme, h, ghostIcon, ghostPanel, sectionHead, segmented, toggle, ghostButton, hideWidget, ghostNodeChrome, noDefaultPreview } from "./ghost_ui.js";

const UP = "GhostAIKrea2Upscale", RES = "GhostAIKrea2UpscaleResult";
const PANEL_W = 640, PANEL_H = 980, RES_W = 1000, RES_H = 1390;
const MAX_LONG = 6144;   // as in ghostai_krea2_upscale.py
const SCALES = [{ value: "1x", label: "1× · sharpen" }, { value: "1.5x", label: "1.5×" }, { value: "2x", label: "2×" }];

const CSS = String.raw`
.gxup .gx-main{flex:1; min-height:0; display:flex; flex-direction:column; gap:14px; padding:16px 18px 18px}
.gxup .ttl{font:650 15px/1 var(--gx-sans); color:var(--gx-ecto); letter-spacing:.01em}
.gxup .drop{position:relative; height:520px; flex:none; border-radius:12px; overflow:hidden; cursor:pointer; background:var(--gx-deep);
  border:1px dashed var(--gx-line-2); transition:border-color .3s, box-shadow .35s}
.gxup .drop:hover{border-color:var(--gx-line-3)}
.gxup .drop.has{border-style:solid; border-color:var(--gx-line)}
.gxup .drop.over{border-color:var(--gx-ecto); box-shadow:inset 0 0 40px rgba(var(--gx-glow-rgb),.2)}
.gxup .drop.flash{animation:gxup-in .9s var(--gx-ease)}
@keyframes gxup-in{0%{box-shadow:inset 0 0 0 2px var(--gx-ecto), 0 0 30px rgba(var(--gx-glow-rgb),.5)}100%{box-shadow:none}}
.gxup .drop img{position:absolute; inset:0; width:100%; height:100%; object-fit:contain}
.gxup .drop .ph{position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:9px; text-align:center; padding:0 36px}
.gxup .drop .ph b{font:600 14px/1.3 var(--gx-sans); color:var(--gx-ecto)}
.gxup .drop .ph span{font:500 11px/1.5 var(--gx-sans); color:var(--gx-dim)}
.gxup .drop.has .ph{display:none}
.gxup .drop .name{position:absolute; left:10px; bottom:9px; max-width:calc(100% - 60px); padding:5px 8px; border-radius:7px;
  background:rgba(0,0,0,.6); color:var(--gx-text); font:500 10.5px/1 var(--gx-sans); white-space:nowrap; overflow:hidden; text-overflow:ellipsis}
.gxup .drop:not(.has) .name, .gxup .drop:not(.has) .x{display:none}
.gxup .drop .x{position:absolute; right:8px; top:8px; z-index:2; width:26px; height:26px; padding:0; font:400 16px/1 var(--gx-sans);
  display:flex; align-items:center; justify-content:center; background:rgba(var(--gx-bg-rgb),.8)}
.gxup .drop .x:hover{color:#ff8a8a}
.gxup .sizes{display:flex; justify-content:space-between; align-items:center; margin-top:-4px}
.gxup .sizes b{font:300 19px/1 var(--gx-sans); color:var(--gx-ecto); font-variant-numeric:tabular-nums; white-space:nowrap}
.gxup .sizes b em{font-style:normal; color:var(--gx-faint); margin:0 5px; font-size:13px}
.gxup .sizes span{font:600 9.5px/1 var(--gx-mono); letter-spacing:.1em; text-transform:uppercase; color:var(--gx-dim)}
.gxup .gx-seg button{height:32px; font-size:10.5px; letter-spacing:.05em}
.gxup .opt{display:grid; grid-template-columns:1fr auto; align-items:center; gap:16px; padding:12px 14px; border-radius:12px;
  background:var(--gx-raise); border:1px solid var(--gx-line); transition:border-color .35s var(--gx-ease), box-shadow .45s var(--gx-ease)}
.gxup .opt.on{border-color:var(--gx-line-3); box-shadow:0 0 18px rgba(var(--gx-acc2-rgb),.08)}
.gxup .opt .nm{font:600 13px/1.2 var(--gx-sans); color:var(--gx-text)}
.gxup .opt:not(.on) .nm{color:var(--gx-dim)}
.gxup .opt .ds{font:500 10.5px/1.4 var(--gx-sans); color:var(--gx-faint); margin-top:4px}
.gxup .opt.wide{grid-template-columns:1fr 300px}
.gxup .dets{display:flex; flex-direction:column; gap:8px}
.gxup .run{width:100%; height:46px; margin-top:auto; display:flex; align-items:center; justify-content:center; gap:9px; font-size:11.5px; letter-spacing:.14em;
  color:var(--gx-bg); background:var(--gx-ecto); border-color:var(--gx-ecto); box-shadow:var(--gx-glow); position:relative; overflow:hidden}
.gxup .run:hover{background:var(--gx-hi); color:var(--gx-bg)}
.gxup .run:disabled{opacity:.5; cursor:default; box-shadow:none}
.gxup .run.busy::after{content:""; position:absolute; inset:0; background:linear-gradient(100deg, transparent 30%, rgba(255,255,255,.35) 50%, transparent 70%);
  background-size:250% 100%; animation:gxup-sh 1.2s linear infinite}
@keyframes gxup-sh{from{background-position:120% 0}to{background-position:-120% 0}}
.gxup .st{min-height:16px; text-align:center; font:500 10.5px/1.4 var(--gx-sans); color:var(--gx-faint)}
.gxup .st.warn{color:#ffb4a8}

.gxupr .gx-main{flex:1; min-height:0; display:flex; flex-direction:column; padding:16px 18px 18px}
.gxupr .viewer{position:relative; flex:none; height:1160px; border-radius:12px; overflow:hidden; background:var(--gx-deep); border:1px solid var(--gx-line);
  cursor:ew-resize; touch-action:none; --pos:50%}
.gxupr .viewer img{position:absolute; inset:0; width:100%; height:100%; object-fit:contain; user-select:none; -webkit-user-drag:none; pointer-events:none;
  opacity:0; transition:opacity .5s var(--gx-ease), transform .35s var(--gx-ease); transform-origin:var(--ox,50%) var(--oy,50%)}
.gxupr .viewer img.in{opacity:1}
.gxupr .viewer.zoom img{transform:scale(3)}
.gxupr .viewer .before{clip-path:inset(0 calc(100% - var(--pos)) 0 0)}
.gxupr .viewer .line{position:absolute; top:0; bottom:0; left:var(--pos); width:1.5px; margin-left:-.75px; background:var(--gx-ecto);
  box-shadow:0 0 10px rgba(var(--gx-glow-rgb),.7); pointer-events:none}
.gxupr .viewer .knob{position:absolute; top:50%; left:var(--pos); width:34px; height:34px; margin:-17px 0 0 -17px; border-radius:50%;
  background:rgba(var(--gx-bg-rgb),.7); border:1.5px solid var(--gx-ecto); box-shadow:var(--gx-glow); pointer-events:none;
  display:flex; align-items:center; justify-content:center; color:var(--gx-ecto); font:600 12px/1 var(--gx-sans); letter-spacing:-1px}
.gxupr .viewer .lbl{position:absolute; top:10px; font:600 9.5px/1 var(--gx-sans); letter-spacing:.12em; text-transform:uppercase;
  color:var(--gx-ecto); padding:5px 8px; border-radius:6px; background:rgba(var(--gx-bg-rgb),.55); border:1px solid var(--gx-line-2); pointer-events:none}
.gxupr .viewer .lbl.l{left:10px} .gxupr .viewer .lbl.r{right:10px}
.gxupr .viewer .wait{position:absolute; inset:0; display:flex; flex-direction:column; gap:10px; align-items:center; justify-content:center; font:600 10px/1 var(--gx-sans);
  letter-spacing:.12em; text-transform:uppercase; color:var(--gx-faint)}
.gxupr .viewer.empty .line, .gxupr .viewer.empty .knob, .gxupr .viewer.empty .lbl{display:none}
.gxupr .viewer:not(.empty) .wait{display:none}
.gxupr .viewer::after{content:""; position:absolute; inset:0; pointer-events:none; opacity:0; transition:opacity .4s var(--gx-ease);
  background:linear-gradient(100deg, transparent 30%, rgba(var(--gx-acc-rgb),.16) 50%, transparent 70%); background-size:250% 100%}
.gxupr.busy .viewer::after{opacity:1; animation:gxup-sh 1.3s linear infinite}
.gxupr .hint{margin-top:8px; text-align:center; font:500 10px/1.3 var(--gx-sans); color:var(--gx-faint)}
.gxupr .meta{margin-top:12px; display:flex; align-items:center; gap:10px}
.gxupr .meta span{flex:1; font:600 10px/1 var(--gx-sans); letter-spacing:.08em; text-transform:uppercase; color:var(--gx-dim); white-space:nowrap; overflow:hidden; text-overflow:ellipsis}
.gxupr .meta b{font:300 18px/1 var(--gx-sans); color:var(--gx-ecto); font-variant-numeric:tabular-nums; white-space:nowrap}
.gxupr .meta .gx-btn{height:32px; padding:0 14px; font-size:10.5px; letter-spacing:.08em; text-decoration:none; display:flex; align-items:center}
.gxupr .meta .gx-btn.dl{color:var(--gx-bg); background:var(--gx-ecto); border-color:var(--gx-ecto); box-shadow:var(--gx-glow-soft)}
.gxupr .meta .gx-btn:disabled{opacity:.35; cursor:default; box-shadow:none}
`;

const parseRef = (v) => {
  const m = /^(.*?)(?:\s*\[(input|output|temp)\])?$/.exec(v || "");
  const path = m[1], type = m[2] || "input", i = path.lastIndexOf("/");
  return { filename: i >= 0 ? path.slice(i + 1) : path, subfolder: i >= 0 ? path.slice(0, i) : "", type };
};
const viewUrl = (r) => api.apiURL(`/view?filename=${encodeURIComponent(r.filename)}&type=${r.type || "output"}&subfolder=${encodeURIComponent(r.subfolder || "")}`);
const thumbUrl = (r, w) => api.apiURL(`/ghostai_krea2/thumb?filename=${encodeURIComponent(r.filename)}&type=${r.type || "output"}&subfolder=${encodeURIComponent(r.subfolder || "")}&w=${w}`);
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
  if (!document.getElementById("gxup-css")) document.head.appendChild(h("style", { id: "gxup-css" }, CSS));
}

// ---- queueing: the workflow's Run leaves the upscaler out; Upscale queues only the upscaler and its result
window.__gxUpRuns = window.__gxUpRuns || new Set();
const isUpNode = (n) => n?.type === UP || n?.type === RES;
let upscaleNow = false;
if (!api.__gxUpWrapped) {
  api.__gxUpWrapped = true;
  const orig = api.queuePrompt.bind(api);
  api.queuePrompt = async function (number, data, ...rest) {
    if (!upscaleNow && data?.output) {
      const drop = new Set((app.graph?._nodes || []).filter(isUpNode).map((n) => String(n.id)));
      if (drop.size && Object.keys(data.output).some((id) => drop.has(id))) {
        const output = Object.fromEntries(Object.entries(data.output).filter(([id]) => !drop.has(id)));
        data = { ...data, output };
      }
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
async function queueUpscale(node) {
  const p = await app.graphToPrompt();
  const outs = (app.graph._nodes || []).filter((n) => n.type === RES).map((n) => n.id);
  upscaleNow = true; window.__gxUpPending = true;
  try {
    const r = await api.queuePrompt(0, { output: onlyPart(p.output, [node.id, ...outs]), workflow: p.workflow });
    if (r?.prompt_id) window.__gxUpRuns.add(r.prompt_id);
    return r;
  } finally { upscaleNow = false; window.__gxUpPending = false; }   // the id is known now; pending only covers a start before the reply
}

// ---- what the gallery uses
export const upscaler = () => (app.graph?._nodes || []).find((n) => n.type === UP);
export function sendToUpscaler(item) {
  const n = upscaler();
  if (!n || !item) return false;
  n._gxUse?.(`${item.subfolder ? `${item.subfolder}/` : ""}${item.filename} [${item.type || "output"}]`);
  const c = app.canvas;
  if (c) {   // bring the upscaler into view
    const vw = c.canvas.clientWidth || c.canvas.width, vh = c.canvas.clientHeight || c.canvas.height;
    const res = (app.graph._nodes || []).find((x) => x.type === RES);
    const x0 = n.pos[0] - 40, x1 = (res ? Math.max(res.pos[0] + res.size[0], n.pos[0] + n.size[0]) : n.pos[0] + n.size[0]) + 40;
    const y0 = n.pos[1] - 80, y1 = Math.max(n.pos[1] + n.size[1], res ? res.pos[1] + res.size[1] : 0) + 40;
    const s = Math.max(0.2, Math.min(1, vw / (x1 - x0), vh / (y1 - y0)));
    c.ds.scale = s;
    c.ds.offset = [vw / s / 2 - (x0 + x1) / 2, vh / s / 2 - (y0 + y1) / 2];
    c.setDirty(true, true);
  }
  return true;
}

// ---- the panel
function setup(node) {
  injectCss();
  ghostNodeChrome(node);
  const W = (n) => node.widgets?.find((x) => x.name === n);
  const setW = (n, v) => { const x = W(n); if (x) { x.value = v; x.callback?.(v); } app.graph?.setDirtyCanvas?.(true, false); };
  ["image", "scale", "take"].forEach((n) => W(n) && hideWidget(W(n)));
  let running = false, progress = null, note = "";
  const { root, body } = ghostPanel();
  root.classList.add("gxup");
  body.append(h("div", { class: "gx-head" }, ghostIcon(), h("span", { class: "ttl" }, "Upscaler"), h("span", { class: "gx-spacer" }),
    h("span", { class: "gx-badge" }, "SeedVR2")));

  // 01 photo
  const img = h("img", { alt: "", draggable: "false" });
  const nameTag = h("span", { class: "name" }, "");
  const x = ghostButton("×", (e) => { e.stopPropagation(); setW("image", ""); refresh(); }, "x");
  x.title = "Remove";
  const pick = h("input", { type: "file", accept: "image/*", style: { display: "none" } });
  const drop = h("div", { class: "drop", title: "Click to upload a photo, or drop one here" }, img,
    h("div", { class: "ph" }, h("b", {}, "Press “Upscale image” in the gallery"), h("span", {}, "Or drop any photo here, or click to upload one.")),
    nameTag, x, pick);
  const takeFile = async (f) => {
    if (!f || !f.type.startsWith("image/")) return;
    try { setW("image", await upload(f)); note = ""; } catch (e) { note = String(e.message || e); }
    refresh();
  };
  drop.addEventListener("click", () => pick.click());
  pick.addEventListener("change", () => { takeFile(pick.files[0]); pick.value = ""; });
  drop.addEventListener("dragover", (e) => { e.preventDefault(); e.stopPropagation(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); e.stopPropagation(); drop.classList.remove("over"); takeFile(e.dataTransfer.files[0]); });
  const inSize = h("b", {}, "—"), outSize = h("b", {}, "—");
  let natural = { src: "", w: 0, h: 0 };

  // 02 size
  const scaleSeg = segmented(SCALES, W("scale")?.value || "2x", (v) => { setW("scale", v); refresh(); });
  const about = h("div", { class: "opt wide on" }, h("div", {}, h("div", { class: "nm" }, "Real detail, nothing made up"),
    h("div", { class: "ds" }, "Lashes, brows, hair strands, fabric and skin texture get sharper; faces, text and the background stay as they are. Blurry backgrounds stay soft.")));

  const runBtn = h("button", { type: "button", class: "gx-btn run" }, h("span", {}, "UPSCALE"));
  const st = h("div", { class: "st" }, "");
  runBtn.addEventListener("click", async () => {
    if (running) return;
    if (!W("image")?.value) { note = "Pick a photo first: press Upscale image in the gallery."; return refresh(); }
    note = ""; running = true; progress = null; refresh();
    setW("take", Math.floor(Math.random() * 2 ** 31));   // every Upscale is a new take (never ComfyUI's cached one)
    try { await queueUpscale(node); }
    catch (err) { running = false; note = `Couldn't start: ${err.message || err}`; refresh(); }
  });

  body.append(h("div", { class: "gx-main" },
    sectionHead("01", "Photo"), drop, h("div", { class: "sizes" }, inSize, h("span", {}, "→"), outSize),
    sectionHead("02", "Size"), scaleSeg.el, h("div", { class: "dets" }, about),
    runBtn, st));

  let shown = null;
  function refresh() {
    const v = W("image")?.value || "";
    if (v !== shown) {
      shown = v;
      if (v) {
        const r = parseRef(v);
        img.src = thumbUrl(r, 900); img.style.display = ""; nameTag.textContent = r.filename;
        const full = new Image();
        full.onload = () => { if ((W("image")?.value || "") === v) { natural = { src: v, w: full.naturalWidth, h: full.naturalHeight }; refresh(); } };
        full.src = viewUrl(r);
      } else { img.removeAttribute("src"); img.style.display = "none"; }
    }
    drop.classList.toggle("has", !!v);
    const ok = v && natural.src === v;
    inSize.replaceChildren(...(ok ? [String(natural.w), h("em", {}, "×"), String(natural.h)] : ["—"]));
    const k = ok ? Math.min(parseFloat(W("scale")?.value || "2"), MAX_LONG / Math.max(natural.w, natural.h)) : 0;
    outSize.replaceChildren(...(ok ? [String(Math.round(natural.w * k)), h("em", {}, "×"), String(Math.round(natural.h * k))] : ["—"]));
    scaleSeg.set(W("scale")?.value || "2x");
    runBtn.disabled = running;
    runBtn.classList.toggle("busy", running);
    runBtn.firstChild.textContent = running ? (progress != null ? `UPSCALING… ${Math.round(progress * 100)}%` : "UPSCALING…") : "UPSCALE";
    st.textContent = running ? "A 2× upscale takes about 20–40 s (the first one about a minute while the model loads)."
      : note || (v ? "Saved as <photo>_upscaled.png next to your photos." : "");
    st.classList.toggle("warn", !!note);
  }
  node._gxUse = (ref) => {
    setW("image", ref); note = ""; refresh();
    drop.classList.remove("flash"); void drop.offsetWidth; drop.classList.add("flash");
  };
  node._gxRefresh = refresh;
  node._gxUpBusy = (on, p) => { running = on; progress = on ? p : null; refresh(); };
  node.addDOMWidget("ghostai_panel", "ghostai_panel", root, { serialize: false, getMinHeight: () => PANEL_H, getMaxHeight: () => PANEL_H });
  node.setSize([Math.max(PANEL_W, node.size[0]), node.computeSize()[1]]);
  refresh();
}

// ---- the result: before / after
function setupResult(node) {
  injectCss();
  ghostNodeChrome(node);
  hideWidget(node.widgets?.find((x) => x.name === "folder"));
  const { root, body } = ghostPanel();
  root.classList.add("gxupr");
  const badge = h("span", { class: "gx-badge dim" }, "No upscale yet");
  body.append(h("div", { class: "gx-head" }, ghostIcon(), h("span", { class: "ttl", style: { font: "650 15px/1 var(--gx-sans)", color: "var(--gx-ecto)" } }, "Upscaled"),
    h("span", { class: "gx-spacer" }), badge));
  const after = h("img", { class: "after", alt: "" }), before = h("img", { class: "before", alt: "" });
  for (const im of [after, before]) im.addEventListener("load", () => im.classList.add("in"));
  const waitTxt = h("span", {}, "Your upscaled photo shows up here");
  const viewer = h("div", { class: "viewer empty" }, after, before, h("div", { class: "line" }), h("div", { class: "knob" }, "‹›"),
    h("span", { class: "lbl l" }, "Before"), h("span", { class: "lbl r" }, "After"), h("div", { class: "wait" }, waitTxt));
  const setPos = (e) => {
    const r = viewer.getBoundingClientRect();
    viewer.style.setProperty("--pos", `${Math.min(100, Math.max(0, ((e.clientX - r.left) / r.width) * 100))}%`);
  };
  let drag = false;
  viewer.addEventListener("pointerdown", (e) => { drag = true; viewer.setPointerCapture(e.pointerId); setPos(e); e.stopPropagation(); });
  viewer.addEventListener("pointermove", (e) => { if (drag) { e.stopPropagation(); setPos(e); } });
  for (const ev of ["pointerup", "pointercancel"]) viewer.addEventListener(ev, () => { drag = false; });
  viewer.addEventListener("dblclick", (e) => {   // 3x zoom where you double-click, again to zoom out
    e.stopPropagation();
    const r = viewer.getBoundingClientRect();
    viewer.style.setProperty("--ox", `${((e.clientX - r.left) / r.width) * 100}%`);
    viewer.style.setProperty("--oy", `${((e.clientY - r.top) / r.height) * 100}%`);
    viewer.classList.toggle("zoom");
  });
  const fileOut = h("span", {}, ""), sizeOut = h("b", {}, "");
  let last = null;
  const dl = ghostButton("Download", () => {
    if (!last) return;
    const a = h("a", { href: viewUrl(last), download: last.filename, style: { display: "none" } });
    document.body.append(a); a.click(); a.remove();
  }, "dl");
  const full = h("a", { class: "gx-btn", target: "_blank", style: { display: "none" } }, "Full size ↗");
  dl.disabled = true;
  body.append(h("div", { class: "gx-main" }, sectionHead("05", "Before / After"), viewer,
    h("div", { class: "hint" }, "Drag to compare · double-click to zoom in 3× (and out again)"),
    h("div", { class: "meta" }, fileOut, sizeOut, full, dl)));
  node._gxShow = (res) => {
    if (!res?.after) return;
    last = res.after;
    after.classList.remove("in"); before.classList.remove("in");
    const v = `&v=${Date.now()}`;
    after.src = thumbUrl(res.after, 2400) + v;
    if (res.before) before.src = thumbUrl(res.before, 2400) + v;
    viewer.classList.remove("empty", "zoom");
    viewer.style.setProperty("--pos", "50%");
    full.href = viewUrl(res.after); full.style.display = "flex";
    dl.disabled = false;
    fileOut.textContent = `Saved · ${res.after.filename}`;
    sizeOut.textContent = res.size ? res.size.replace("x", " × ") : "";
    badge.textContent = "Upscaled"; badge.classList.remove("dim");
  };
  node._gxUpBusy = (on) => { root.classList.toggle("busy", on); waitTxt.textContent = on ? "Upscaling…" : "Your upscaled photo shows up here"; };
  node.addDOMWidget("ghostai_panel", "ghostai_panel", root, { serialize: false, getMinHeight: () => RES_H, getMaxHeight: () => RES_H });
  node.setSize([Math.max(RES_W, node.size[0]), node.computeSize()[1]]);
}

// ---- running state: only for upscale runs
let upRun = null;
const upNodes = () => (app.graph?._nodes || []).filter(isUpNode);
api.addEventListener("execution_start", (e) => {
  const id = e?.detail?.prompt_id;
  if (window.__gxUpRuns.has(id) || window.__gxUpPending) { window.__gxUpRuns.add(id); upRun = id; upNodes().forEach((n) => n._gxUpBusy?.(true, null)); }
});
api.addEventListener("progress", (e) => {
  const d = e?.detail;
  if (!upRun || !d || (d.prompt_id && d.prompt_id !== upRun)) return;
  const n = upscaler();
  if (n && String(d.node) === String(n.id) && d.max) n._gxUpBusy?.(true, d.value / d.max);
});
for (const ev of ["executing", "execution_success", "execution_error", "execution_interrupted"]) {
  api.addEventListener(ev, (e) => {
    if (!upRun) return;
    const d = e?.detail;
    const done = ev !== "executing" || d == null || (typeof d === "object" && d.node == null);
    if (done && (!d?.prompt_id || d.prompt_id === upRun)) { upRun = null; upNodes().forEach((n) => n._gxUpBusy?.(false)); }
  });
}

// the result message, read here too: ComfyUI's own hand-off to onExecuted skips runs queued with only some nodes
const showResult = (node, msg) => {
  const res = { after: msg?.gx_after?.[0], before: msg?.gx_before?.[0], size: msg?.gx_size?.[0] };
  if (!res.after) return;
  node.properties = node.properties || {};
  node.properties.gx_last = res;   // shown again when the workflow is reopened
  node._gxShow?.(res);
};
api.addEventListener("executed", (e) => {
  const d = e?.detail, id = String(d?.display_node ?? d?.node ?? "");
  const n = (app.graph?._nodes || []).find((x) => x.type === RES && String(x.id) === id);
  if (n && d?.output) showResult(n, d.output);
});

app.registerExtension({
  name: "GhostAI.Krea2.Upscale",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name === UP) {
      const created = nodeType.prototype.onNodeCreated;
      nodeType.prototype.onNodeCreated = function () { const r = created?.apply(this, arguments); setup(this); return r; };
      const configured = nodeType.prototype.onConfigure;
      nodeType.prototype.onConfigure = function () {
        const r = configured?.apply(this, arguments);
        setTimeout(() => { this.setSize([Math.max(PANEL_W, this.size[0]), this.computeSize()[1]]); this._gxRefresh?.(); }, 0);
        return r;
      };
    } else if (nodeData.name === RES) {
      const created = nodeType.prototype.onNodeCreated;
      nodeType.prototype.onNodeCreated = function () { const r = created?.apply(this, arguments); setupResult(this); noDefaultPreview(this); return r; };
      const executed = nodeType.prototype.onExecuted;
      nodeType.prototype.onExecuted = function (msg) {
        const r = executed?.apply(this, arguments);
        showResult(this, msg);
        return r;
      };
      const configured = nodeType.prototype.onConfigure;
      nodeType.prototype.onConfigure = function () {
        const r = configured?.apply(this, arguments);
        setTimeout(() => { this.setSize([Math.max(RES_W, this.size[0]), this.computeSize()[1]]); this._gxShow?.(this.properties?.gx_last); }, 0);
        return r;
      };
    }
  },
});
