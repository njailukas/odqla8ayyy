// GhostAI Krea2 Upscaler: the panel (photo, eye, hair, hand and skin detailer with their strengths, Upscale; see ghostai_krea2v2_up2x.py) and the Upscale Result
// panel (before / after slider). The gallery's "Upscale" button sends a photo here. Upscale queues only the upscaler; the
// workflow's own Run never runs it (see the queuePrompt wrap below).
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { injectGhostTheme, h, ghostIcon, ghostPanel, sectionHead, segmented, toggle, ghostButton, hideWidget, ghostNodeChrome, noDefaultPreview } from "./ghost_ui.js";

const UP = "GhostAIKrea2V2Upscale", RES = "GhostAIKrea2V2UpscaleResult";
const PANEL_W = 640, PANEL_H = 1124, RES_W = 1000, RES_H = 1780;
const LONG = 3840;   // at least 4K, as in ghostai_krea2v2_up2x.py

const CSS = String.raw`
.g2xup .g2x-main{flex:1; min-height:0; display:flex; flex-direction:column; gap:14px; padding:16px 18px 18px}
.g2xup .ttl{font:650 15px/1 var(--g2x-sans); color:var(--g2x-ecto); letter-spacing:.01em}
.g2xup .drop{position:relative; height:396px; flex:none; border-radius:12px; overflow:hidden; cursor:pointer; background:var(--g2x-deep);
  border:1px dashed var(--g2x-line-2); transition:border-color .3s, box-shadow .35s}
.g2xup .drop:hover{border-color:var(--g2x-line-3)}
.g2xup .drop.has{border-style:solid; border-color:var(--g2x-line)}
.g2xup .drop.over{border-color:var(--g2x-ecto); box-shadow:inset 0 0 40px rgba(var(--g2x-glow-rgb),.2)}
.g2xup .drop.flash{animation:g2xup-in .9s var(--g2x-ease)}
@keyframes g2xup-in{0%{box-shadow:inset 0 0 0 2px var(--g2x-ecto), 0 0 30px rgba(var(--g2x-glow-rgb),.5)}100%{box-shadow:none}}
.g2xup .drop img{position:absolute; inset:0; width:100%; height:100%; object-fit:contain}
.g2xup .drop .ph{position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:9px; text-align:center; padding:0 36px}
.g2xup .drop .ph b{font:600 14px/1.3 var(--g2x-sans); color:var(--g2x-ecto)}
.g2xup .drop .ph span{font:500 11px/1.5 var(--g2x-sans); color:var(--g2x-dim)}
.g2xup .drop.has .ph{display:none}
.g2xup .drop .name{position:absolute; left:10px; bottom:9px; max-width:calc(100% - 60px); padding:5px 8px; border-radius:7px;
  background:rgba(0,0,0,.6); color:var(--g2x-text); font:500 10.5px/1 var(--g2x-sans); white-space:nowrap; overflow:hidden; text-overflow:ellipsis}
.g2xup .drop:not(.has) .name, .g2xup .drop:not(.has) .x{display:none}
.g2xup .drop .x{position:absolute; right:8px; top:8px; z-index:2; width:26px; height:26px; padding:0; font:400 16px/1 var(--g2x-sans);
  display:flex; align-items:center; justify-content:center; background:rgba(var(--g2x-bg-rgb),.8)}
.g2xup .drop .x:hover{color:#ff8a8a}
.g2xup .sizes{display:flex; justify-content:space-between; align-items:center; margin-top:-4px}
.g2xup .sizes b{font:300 19px/1 var(--g2x-sans); color:var(--g2x-ecto); font-variant-numeric:tabular-nums; white-space:nowrap}
.g2xup .sizes b em{font-style:normal; color:var(--g2x-faint); margin:0 5px; font-size:13px}
.g2xup .sizes span{font:600 9.5px/1 var(--g2x-mono); letter-spacing:.1em; text-transform:uppercase; color:var(--g2x-dim)}
.g2xup .g2x-seg button{height:32px; font-size:10.5px; letter-spacing:.05em}
.g2xup .opt{display:grid; grid-template-columns:1fr 212px auto; align-items:center; gap:14px; padding:12px 14px; border-radius:12px;
  background:var(--g2x-raise); border:1px solid var(--g2x-line); transition:border-color .35s var(--g2x-ease), box-shadow .45s var(--g2x-ease)}
.g2xup .opt.on{border-color:var(--g2x-line-3); box-shadow:0 0 18px rgba(var(--g2x-acc2-rgb),.08)}
.g2xup .opt .nm{font:600 13px/1.2 var(--g2x-sans); color:var(--g2x-text)}
.g2xup .opt:not(.on) .nm{color:var(--g2x-dim)}
.g2xup .opt .g2x-seg{transition:opacity .3s var(--g2x-ease)}
.g2xup .opt:not(.on) .g2x-seg{opacity:.25; pointer-events:none}
.g2xup .opt .ds{font:500 10.5px/1.4 var(--g2x-sans); color:var(--g2x-faint); margin-top:4px}
.g2xup .opt.wide{grid-template-columns:1fr 300px}
.g2xup .dets{display:flex; flex-direction:column; gap:8px}
.g2xup .words{display:grid; grid-template-columns:1fr 1fr; gap:10px}
.g2xup .words .k{display:block; margin-bottom:6px; font:600 12px/1 var(--g2x-sans); color:var(--g2x-text)}
.g2xup .words textarea.g2x-field{display:block; width:100%; height:72px; box-sizing:border-box; resize:none; padding:9px 11px; font:12.5px/1.4 var(--g2x-sans); user-select:text}
.g2xup .run{width:100%; height:46px; margin-top:auto; display:flex; align-items:center; justify-content:center; gap:9px; font-size:11.5px; letter-spacing:.14em;
  color:var(--g2x-bg); background:var(--g2x-ecto); border-color:var(--g2x-ecto); box-shadow:var(--g2x-glow); position:relative; overflow:hidden}
.g2xup .run:hover{background:var(--g2x-hi); color:var(--g2x-bg)}
.g2xup .run:disabled{opacity:.5; cursor:default; box-shadow:none}
.g2xup .run.busy::after{content:""; position:absolute; inset:0; background:linear-gradient(100deg, transparent 30%, rgba(255,255,255,.35) 50%, transparent 70%);
  background-size:250% 100%; animation:g2xup-sh 1.2s linear infinite}
@keyframes g2xup-sh{from{background-position:120% 0}to{background-position:-120% 0}}
.g2xup .st{min-height:16px; text-align:center; font:500 10.5px/1.4 var(--g2x-sans); color:var(--g2x-faint)}
.g2xup .st.warn{color:#ffb4a8; font-size:13px; font-weight:600}

.g2xupr .g2x-main{flex:1; min-height:0; display:flex; flex-direction:column; padding:16px 18px 18px}
.g2xupr .viewer{position:relative; flex:none; height:1550px; border-radius:12px; overflow:hidden; background:var(--g2x-deep); border:1px solid var(--g2x-line);
  cursor:ew-resize; touch-action:none; --pos:50%}
.g2xupr .viewer img{position:absolute; inset:0; width:100%; height:100%; object-fit:contain; user-select:none; -webkit-user-drag:none; pointer-events:none;
  opacity:0; transition:opacity .5s var(--g2x-ease), transform .35s var(--g2x-ease); transform-origin:var(--ox,50%) var(--oy,50%)}
.g2xupr .viewer img.in{opacity:1}
.g2xupr .viewer.zoom img{transform:scale(3)}
.g2xupr .viewer .before{clip-path:inset(0 calc(100% - var(--pos)) 0 0)}
.g2xupr .viewer .line{position:absolute; top:0; bottom:0; left:var(--pos); width:1.5px; margin-left:-.75px; background:var(--g2x-ecto);
  box-shadow:0 0 10px rgba(var(--g2x-glow-rgb),.7); pointer-events:none}
.g2xupr .viewer .knob{position:absolute; top:50%; left:var(--pos); width:34px; height:34px; margin:-17px 0 0 -17px; border-radius:50%;
  background:rgba(var(--g2x-bg-rgb),.7); border:1.5px solid var(--g2x-ecto); box-shadow:var(--g2x-glow); pointer-events:none;
  display:flex; align-items:center; justify-content:center; color:var(--g2x-ecto); font:600 12px/1 var(--g2x-sans); letter-spacing:-1px}
.g2xupr .viewer .lbl{position:absolute; top:10px; font:600 9.5px/1 var(--g2x-sans); letter-spacing:.12em; text-transform:uppercase;
  color:var(--g2x-ecto); padding:5px 8px; border-radius:6px; background:rgba(var(--g2x-bg-rgb),.55); border:1px solid var(--g2x-line-2); pointer-events:none}
.g2xupr .viewer .lbl.l{left:10px} .g2xupr .viewer .lbl.r{right:10px}
.g2xupr .viewer .wait{position:absolute; inset:0; display:flex; flex-direction:column; gap:10px; align-items:center; justify-content:center; font:600 10px/1 var(--g2x-sans);
  letter-spacing:.12em; text-transform:uppercase; color:var(--g2x-faint)}
.g2xupr .viewer.empty .line, .g2xupr .viewer.empty .knob, .g2xupr .viewer.empty .lbl{display:none}
.g2xupr .viewer:not(.empty) .wait{display:none}
.g2xupr .viewer::after{content:""; position:absolute; inset:0; pointer-events:none; opacity:0; transition:opacity .4s var(--g2x-ease);
  background:linear-gradient(100deg, transparent 30%, rgba(var(--g2x-acc-rgb),.16) 50%, transparent 70%); background-size:250% 100%}
.g2xupr.busy .viewer::after{opacity:1; animation:g2xup-sh 1.3s linear infinite}
.g2xupr .hint{margin-top:8px; text-align:center; font:500 10px/1.3 var(--g2x-sans); color:var(--g2x-faint)}
.g2xupr .meta{margin-top:12px; display:flex; align-items:center; gap:10px}
.g2xupr .meta span{flex:1; font:600 10px/1 var(--g2x-sans); letter-spacing:.08em; text-transform:uppercase; color:var(--g2x-dim); white-space:nowrap; overflow:hidden; text-overflow:ellipsis}
.g2xupr .meta b{font:300 18px/1 var(--g2x-sans); color:var(--g2x-ecto); font-variant-numeric:tabular-nums; white-space:nowrap}
.g2xupr .meta .g2x-btn{height:32px; padding:0 14px; font-size:10.5px; letter-spacing:.08em; text-decoration:none; display:flex; align-items:center}
.g2xupr .meta .g2x-btn.dl{color:var(--g2x-bg); background:var(--g2x-ecto); border-color:var(--g2x-ecto); box-shadow:var(--g2x-glow-soft)}
.g2xupr .meta .g2x-btn:disabled{opacity:.35; cursor:default; box-shadow:none}
`;

const parseRef = (v) => {
  const m = /^(.*?)(?:\s*\[(input|output|temp)\])?$/.exec(v || "");
  const path = m[1], type = m[2] || "input", i = path.lastIndexOf("/");
  return { filename: i >= 0 ? path.slice(i + 1) : path, subfolder: i >= 0 ? path.slice(0, i) : "", type };
};
const viewUrl = (r) => api.apiURL(`/view?filename=${encodeURIComponent(r.filename)}&type=${r.type || "output"}&subfolder=${encodeURIComponent(r.subfolder || "")}`);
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
  if (!document.getElementById("g2xup-css")) document.head.appendChild(h("style", { id: "g2xup-css" }, CSS));
}

// ---- "Remove metadata" (Fix, the upscaled photo and the gallery): on = downloads have nothing inside but the picture,
// also a photo that was saved while the switch was off
let canClean = false;   // the server part is there (not before ComfyUI was restarted after an update)
api.fetchApi("/ghostai_krea2v2/clean?probe=1").then((r) => { canClean = r.status === 200; }).catch(() => {});
export function saveUrl(r, clean, dl = false) {
  if (!clean || !canClean || !/\.png$/i.test(r.filename)) return viewUrl(r);
  return api.apiURL(`/ghostai_krea2v2/clean?filename=${encodeURIComponent(r.filename)}&type=${r.type || "output"}&subfolder=${encodeURIComponent(r.subfolder || "")}${dl ? "&dl=1" : ""}`);
}
export function savePhoto(r, clean) {
  const a = h("a", { href: saveUrl(r, clean, true), download: r.filename, style: { display: "none" } });
  document.body.append(a); a.click(); a.remove();
}
const MS_CSS = String.raw`
.g2xms{display:flex; align-items:center; gap:16px; height:46px; padding:0 14px 0 20px; border-radius:23px; border:1px solid var(--g2x-line-2); background:rgba(var(--g2x-w-rgb),.035);
  font:650 17px/1 var(--g2x-sans); color:var(--g2x-dim); cursor:pointer; transition:border-color .25s, color .25s, box-shadow .3s}
.g2xms:hover{border-color:var(--g2x-line-3)}
.g2xms.on{color:var(--g2x-ecto); border-color:var(--g2x-line-3); box-shadow:var(--g2x-glow-soft)}
.g2xms .g2x-switch{width:52px; height:28px} .g2xms .g2x-switch::after{top:3px; left:3px; width:20px; height:20px}
.g2xms .g2x-switch.on::after{transform:translateX(24px)}
.g2xms{flex:none}
`;
// the switch for a node with a "remove_metadata" setting (on by default); on() = what it says now
export function metaSwitch(node, onChange) {
  if (!document.getElementById("g2xms-css")) document.head.appendChild(h("style", { id: "g2xms-css" }, MS_CSS));
  const w = () => node.widgets?.find((x) => x.name === "remove_metadata");
  if (w()) hideWidget(w());
  const on = () => w()?.value !== false;
  const el = h("span", { class: "g2xms", title: "On: saved and downloaded as a plain PNG, nothing inside but the picture (no prompt, no workflow), ready to post. Off: the prompt and the workflow are saved inside the next photo you make here" }, "Remove metadata");
  const sync = () => { sw.set(on()); el.classList.toggle("on", on()); el.style.display = w() ? "" : "none"; };
  const sw = toggle(true, (v) => { const x = w(); if (x) x.value = v; sync(); onChange?.(); app.graph?.setDirtyCanvas?.(true, true); });
  el.append(sw.el);
  el.addEventListener("click", (e) => { if (e.target === el) sw.el.click(); });
  sync();
  return { el, on, sync };
}

// ---- queueing: the workflow's Run leaves the upscaler out; Upscale queues only the upscaler and its result
window.__g2xUpRuns = window.__g2xUpRuns || new Set();
const isUpNode = (n) => n?.type === UP || n?.type === RES;
let upscaleNow = false;
if (!api.__g2xUpWrapped) {
  api.__g2xUpWrapped = true;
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
// what ComfyUI didn't like, in its own words (its plain message hides it)
function why(err) {
  const e = Object.values(err?.response?.node_errors || {})[0], d = e?.errors?.[0];
  return d ? `${e.class_type}: ${d.message}${d.details ? ` (${String(d.details).slice(0, 90)})` : ""}` : err?.message || String(err);
}
// Files a member may not have: Muse can't be passed on (everyone gets their own copy from its maker), and the two LoRAs come from
// Civitai with the member's own key. Without them the upscaler still runs: a loader whose file isn't in ComfyUI's list is stepped
// over, so eyes and hair are done by Krea 2 (the model the hands use) and the skin step works without its LoRA.
function fileMissing(id, widget) {
  const w = app.graph.getNodeById(Number(id))?.widgets?.find((x) => x.name === widget), all = w?.options?.values;
  return !!w && Array.isArray(all) && all.length > 0 && !all.includes(w.value);
}
function stepOverMissing(out, id) {
  const up = out[String(id)], notes = [];
  if (!up?.inputs?.hand_model) return notes;
  for (const [name, what] of [["model", "eyes and hair"], ["skin_model", "the skin"]]) {
    const src = up.inputs[name], lora = Array.isArray(src) ? out[String(src[0])] : null;
    if (!lora) continue;
    const isLora = lora.class_type === "LoraLoaderModelOnly";
    const baseId = isLora ? lora.inputs?.model?.[0] : src[0], base = out[String(baseId)];
    if (base?.class_type === "UNETLoader" && fileMissing(baseId, "unet_name")) {
      up.inputs[name] = up.inputs.hand_model;
      notes.push(`Muse isn't installed, so Krea 2 does ${what}.`);
    } else if (isLora && fileMissing(src[0], "lora_name")) {
      up.inputs[name] = lora.inputs.model;
      notes.push(`${lora.inputs.lora_name} isn't installed: ${what} run without it.`);
    }
  }
  return notes;
}
async function queueUpscale(node) {
  const p = await app.graphToPrompt();
  const outs = (app.graph._nodes || []).filter((n) => n.type === RES).map((n) => n.id);
  node._g2xLeftOut = stepOverMissing(p.output, node.id);
  upscaleNow = true; window.__g2xUpPending = true;
  try {
    const r = await api.queuePrompt(0, { output: onlyPart(p.output, [node.id, ...outs]), workflow: p.workflow });
    if (r?.prompt_id) window.__g2xUpRuns.add(r.prompt_id);
    return r;
  } finally { upscaleNow = false; window.__g2xUpPending = false; }   // the id is known now; pending only covers a start before the reply
}

// ---- what the gallery uses
export const upscaler = () => (app.graph?._nodes || []).find((n) => n.type === UP);
export function sendToUpscaler(item) {
  const n = upscaler();
  if (!n || !item) return false;
  n._g2xUse?.(`${item.subfolder ? `${item.subfolder}/` : ""}${item.filename} [${item.type || "output"}]`);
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
  ["image", "eyes", "hair", "take", "skin", "hands", "eyes_strength", "hair_strength", "hands_strength", "skin_strength", "positive", "negative"].forEach((n) => W(n) && hideWidget(W(n)));
  let running = false, progress = null, note = "";
  const { root, body } = ghostPanel();
  root.classList.add("g2xup");
  body.append(h("div", { class: "g2x-head" }, ghostIcon(), h("span", { class: "ttl" }, "Upscaler"), h("span", { class: "g2x-spacer" }),
    h("span", { class: "g2x-badge" }, "2× · 4K+")));

  // 01 photo
  const img = h("img", { alt: "", draggable: "false" });
  const nameTag = h("span", { class: "name" }, "");
  const x = ghostButton("×", (e) => { e.stopPropagation(); setW("image", ""); refresh(); }, "x");
  x.title = "Remove";
  const pick = h("input", { type: "file", accept: "image/*", style: { display: "none" } });
  const drop = h("div", { class: "drop", title: "Click to upload a photo, or drop one here" }, img,
    h("div", { class: "ph" }, h("b", {}, "Press “Upscale” in the gallery"), h("span", {}, "Or drop any photo here, or click to upload one.")),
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

  // 02 what gets its own close-up pass, and how much of it is drawn new
  const opt = (key, name, text, values) => {
    const sk = `${key}_strength`;
    const near = () => { const v = Number(W(sk)?.value) || values[1]; return values.reduce((a, b) => (Math.abs(b - v) < Math.abs(a - v) ? b : a)); };
    const seg = segmented(values.map((v) => ({ value: v, label: String(v) })), near(), (v) => { setW(sk, v); refresh(); });
    seg.el.title = "Strength: higher = more drawn new, lower = closer to your photo";
    const sw = toggle(W(key)?.value !== false, (v) => { setW(key, v); refresh(); });
    const el = h("div", { class: "opt" }, h("div", {}, h("div", { class: "nm" }, name), h("div", { class: "ds" }, text)), seg.el, sw.el);
    return { el, sync: () => { const on = W(key)?.value !== false; sw.set(on); seg.set(near()); el.classList.toggle("on", on); } };
  };
  const opts = [opt("eyes", "Eye detailer", "Sharper eyes and lashes.", [0.1, 0.15, 0.19, 0.25, 0.3]),
    opt("hair", "Hair detailer", "Separate strands. Style and colour stay.", [0.15, 0.22, 0.3, 0.4]),
    opt("hands", "Hand detailer", "Natural fingers and nails. The pose stays.", [0.2, 0.3, 0.4, 0.5]),
    opt("skin", "Skin detailer", "Real skin texture. Moles and colours stay.", [0.15, 0.25, 0.35, 0.45])];

  // 03 the user's own words, for every detailer that is on
  const words = (key, name, hint) => {
    const t = h("textarea", { class: "g2x-field", spellcheck: "false", placeholder: hint });
    t.addEventListener("input", () => { setW(key, t.value); refresh(); });
    t.addEventListener("wheel", (e) => { if (t.scrollHeight > t.clientHeight) e.stopPropagation(); });
    return { el: h("label", {}, h("span", { class: "k" }, name), t), sync: () => { const v = W(key)?.value || ""; if (t.value !== v) t.value = v; } };
  };
  const texts = [words("positive", "Positive prompt", "What you want more of, e.g. clean iPhone look, sharp detail"),
    words("negative", "Negative prompt", "What you don't want, e.g. black dots, marks on face. Takes about twice as long")];

  const runBtn = h("button", { type: "button", class: "g2x-btn run" }, h("span", {}, "UPSCALE"));
  const st = h("div", { class: "st" }, "");
  runBtn.addEventListener("click", async () => {
    if (running) return;
    if (!W("image")?.value) { note = "Pick a photo first: press Upscale in the gallery."; return refresh(); }
    note = ""; running = true; progress = null; refresh();
    setW("take", Math.floor(Math.random() * 2 ** 31));   // every Upscale is a new take (never ComfyUI's cached one)
    try { await queueUpscale(node); if (node._g2xLeftOut?.length) { note = node._g2xLeftOut.join(" "); refresh(); } }
    catch (err) { running = false; note = `Couldn't start: ${why(err)}`; refresh(); }
  });

  body.append(h("div", { class: "g2x-main" },
    sectionHead("01", "Photo"), drop, h("div", { class: "sizes" }, inSize, h("span", {}, "→"), outSize),
    sectionHead("02", "Detail", "strength"), h("div", { class: "dets" }, ...opts.map((o) => o.el)),
    sectionHead("03", "Prompt", "optional"), h("div", { class: "words" }, ...texts.map((o) => o.el)),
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
    const k = ok ? Math.max(2, LONG / Math.max(natural.w, natural.h)) : 0;
    outSize.replaceChildren(...(ok ? [String(Math.round(natural.w * k)), h("em", {}, "×"), String(Math.round(natural.h * k))] : ["—"]));
    opts.forEach((o) => o.sync()); texts.forEach((o) => o.sync());
    runBtn.disabled = running;
    runBtn.classList.toggle("busy", running);
    runBtn.firstChild.textContent = running ? (progress != null ? `UPSCALING… ${Math.round(progress * 100)}%` : "UPSCALING…") : "UPSCALE";
    st.textContent = running ? "Takes a few minutes, the first one longer while the models load."
      : note || (v ? "Saved as <photo>_upscaled.png next to your photos." : "");
    st.classList.toggle("warn", !!note);
  }
  node._g2xUse = (ref) => {
    setW("image", ref); note = ""; refresh();
    drop.classList.remove("flash"); void drop.offsetWidth; drop.classList.add("flash");
  };
  node._g2xRefresh = refresh;
  node._g2xUpBusy = (on, p) => { running = on; progress = on ? p : null; refresh(); };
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
  root.classList.add("g2xupr");
  const badge = h("span", { class: "g2x-badge dim" }, "No upscale yet");
  const meta = metaSwitch(node, () => { if (last) full.href = saveUrl(last, meta.on()); });
  body.append(h("div", { class: "g2x-head" }, ghostIcon(), h("span", { class: "ttl", style: { font: "650 15px/1 var(--g2x-sans)", color: "var(--g2x-ecto)" } }, "Upscaled"),
    h("span", { class: "g2x-spacer" }), meta.el, badge));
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
    if (last) savePhoto(last, meta.on());
  }, "dl");
  const full = h("a", { class: "g2x-btn", target: "_blank", style: { display: "none" } }, "Full size ↗");
  dl.disabled = true;
  body.append(h("div", { class: "g2x-main" }, sectionHead("04", "Before / After"), viewer,
    h("div", { class: "hint" }, "Drag to compare · double-click to zoom in 3× (and out again)"),
    h("div", { class: "meta" }, fileOut, sizeOut, full, dl)));
  node._g2xShow = (res) => {
    if (!res?.after) return;
    last = res.after;
    after.classList.remove("in"); before.classList.remove("in");
    const v = `&v=${Date.now()}`;
    after.src = thumbUrl(res.after, 2400) + v;
    if (res.before) before.src = thumbUrl(res.before, 2400) + v;
    viewer.classList.remove("empty", "zoom");
    viewer.style.setProperty("--pos", "50%");
    full.href = saveUrl(res.after, meta.on()); full.style.display = "flex";
    dl.disabled = false;
    fileOut.textContent = `Saved · ${res.after.filename}`;
    sizeOut.textContent = res.size ? res.size.replace("x", " × ") : "";
    badge.textContent = "Upscaled"; badge.classList.remove("dim");
  };
  node._g2xSyncMeta = meta.sync;
  full.addEventListener("click", () => { if (last) full.href = saveUrl(last, meta.on()); });
  node._g2xUpBusy = (on) => { root.classList.toggle("busy", on); waitTxt.textContent = on ? "Upscaling…" : "Your upscaled photo shows up here"; };
  node.addDOMWidget("ghostai_panel", "ghostai_panel", root, { serialize: false, getMinHeight: () => RES_H, getMaxHeight: () => RES_H });
  node.setSize([Math.max(RES_W, node.size[0]), node.computeSize()[1]]);
}

// ---- running state: only for upscale runs
let upRun = null;
const upNodes = () => (app.graph?._nodes || []).filter(isUpNode);
api.addEventListener("execution_start", (e) => {
  const id = e?.detail?.prompt_id;
  if (window.__g2xUpRuns.has(id) || window.__g2xUpPending) { window.__g2xUpRuns.add(id); upRun = id; upNodes().forEach((n) => n._g2xUpBusy?.(true, null)); }
});
api.addEventListener("progress", (e) => {
  const d = e?.detail;
  if (!upRun || !d || (d.prompt_id && d.prompt_id !== upRun)) return;
  const n = upscaler();
  if (n && String(d.node) === String(n.id) && d.max) n._g2xUpBusy?.(true, d.value / d.max);
});
for (const ev of ["executing", "execution_success", "execution_error", "execution_interrupted"]) {
  api.addEventListener(ev, (e) => {
    if (!upRun) return;
    const d = e?.detail;
    const done = ev !== "executing" || d == null || (typeof d === "object" && d.node == null);
    if (done && (!d?.prompt_id || d.prompt_id === upRun)) { upRun = null; upNodes().forEach((n) => n._g2xUpBusy?.(false)); }
  });
}

// the result message, read here too: ComfyUI's own hand-off to onExecuted skips runs queued with only some nodes
const showResult = (node, msg) => {
  const res = { after: msg?.g2x_after?.[0], before: msg?.g2x_before?.[0], size: msg?.g2x_size?.[0] };
  if (!res.after) return;
  node.properties = node.properties || {};
  node.properties.g2x_last = res;   // shown again when the workflow is reopened
  node._g2xShow?.(res);
};
api.addEventListener("executed", (e) => {
  const d = e?.detail, id = String(d?.display_node ?? d?.node ?? "");
  const n = (app.graph?._nodes || []).find((x) => x.type === RES && String(x.id) === id);
  if (n && d?.output) showResult(n, d.output);
});

app.registerExtension({
  name: "GhostAI.Krea2V2.Upscale",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name === UP) {
      const created = nodeType.prototype.onNodeCreated;
      nodeType.prototype.onNodeCreated = function () { const r = created?.apply(this, arguments); setup(this); return r; };
      const configured = nodeType.prototype.onConfigure;
      nodeType.prototype.onConfigure = function () {
        const r = configured?.apply(this, arguments);
        setTimeout(() => { this.setSize([Math.max(PANEL_W, this.size[0]), this.computeSize()[1]]); this._g2xRefresh?.(); }, 0);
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
        setTimeout(() => { this.setSize([Math.max(RES_W, this.size[0]), this.computeSize()[1]]); this._g2xSyncMeta?.(); this._g2xShow?.(this.properties?.g2x_last); }, 0);
        return r;
      };
    }
  },
});
