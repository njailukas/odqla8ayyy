// GhostAI Krea2 panels: Photo, Prompt Writer and Prompt (Prompt to Image), in the Ghost UI style.
// The node's real widgets stay (hidden) and are what the workflow saves; the panel just edits them.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { injectGhostTheme, h, ghostIcon, ghostPanel, sectionHead, segmented, ghostButton, toggle, hideWidget, ghostNodeChrome, noDefaultPreview, dismissable } from "./ghost_ui.js";

const CSS = String.raw`
.gxk2 .gx-main{flex:1; min-height:0; display:flex; flex-direction:column; gap:16px; padding:16px 18px 18px}
.gxk2 .ttl{font:650 15px/1 var(--gx-sans); color:var(--gx-ecto); letter-spacing:.01em}
.gxk2 .sub{font:500 11px/1.4 var(--gx-sans); color:var(--gx-faint)}
.gxk2 .drop{position:relative; flex:1; min-height:0; border-radius:12px; border:1px dashed var(--gx-line-2); background:var(--gx-deep);
  overflow:hidden; cursor:pointer; transition:border-color .25s, box-shadow .3s}
.gxk2 .drop:hover, .gxk2 .drop.over{border-color:var(--gx-line-3); box-shadow:0 0 18px rgba(var(--gx-acc2-rgb),.12)}
.gxk2 .drop img{position:absolute; inset:0; width:100%; height:100%; object-fit:contain}
.gxk2 .drop .ph{position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:8px;
  color:var(--gx-dim); font:600 11px/1 var(--gx-sans); letter-spacing:.1em; text-transform:uppercase}
.gxk2 .drop .ph b{font:650 13px/1 var(--gx-sans); letter-spacing:0; text-transform:none; color:var(--gx-text)}
.gxk2 .drop.has .ph{display:none}
.gxk2 .drop .name{position:absolute; left:10px; bottom:9px; max-width:calc(100% - 20px); padding:5px 8px; border-radius:7px;
  background:rgba(0,0,0,.55); color:var(--gx-text); font:500 10.5px/1 var(--gx-sans); white-space:nowrap; overflow:hidden; text-overflow:ellipsis}
.gxk2 .drop:not(.has) .name{display:none}
.gxk2 .px{margin-top:8px; font:500 10.5px/1 var(--gx-sans); color:var(--gx-faint); letter-spacing:.05em}
.gxk2 .gx-line{font:600 15px/1.2 var(--gx-sans); padding:4px 0 6px}
.gxk2 textarea.gx-field{display:block; resize:none; padding:10px 12px; font:12.5px/1.45 var(--gx-sans); user-select:text}
.gxk2 .out{flex:1; min-height:90px; overflow:auto; padding:11px 13px; border-radius:10px; border:1px solid var(--gx-line);
  background:rgba(var(--gx-w-rgb),.015); color:var(--gx-text); font:12px/1.5 var(--gx-sans); white-space:pre-wrap; user-select:text}
.gxk2 .out.empty{color:var(--gx-faint)}
.gxk2 .row{display:flex; align-items:center; gap:10px}
.gxk2 .row .gx-btn{height:28px; padding:0 11px; font-size:10.5px}
.gxk2 .hint{font:500 11px/1.4 var(--gx-sans); color:var(--gx-dim); margin-top:8px}
.gxk2 .adv{display:none} .gxk2.show-adv .adv{display:block}
.gxk2 .enh{display:flex; align-items:center; gap:10px; margin-top:10px; flex-wrap:wrap}
.gxk2 .enh .gx-btn.go{height:34px; padding:0 18px; font:650 12px/1 var(--gx-sans); letter-spacing:.02em; color:var(--gx-bg);
  background:var(--gx-ecto); border-color:var(--gx-ecto); box-shadow:var(--gx-glow-soft)}
.gxk2 .enh .gx-btn.go:hover{box-shadow:var(--gx-glow); filter:brightness(1.08)}
.gxk2 .enh .gx-btn.go[disabled]{opacity:.55; cursor:progress; filter:none}
.gxk2 .enh .gx-seg{width:190px}
.gxk2 .enh .st{font:500 11px/1.3 var(--gx-sans); color:var(--gx-dim); flex:1; min-width:140px}
.gxk2 .enh .st.err{color:#ff8a8a}
.gxk2 textarea.gx-field.busy{opacity:.55}
@keyframes gxk2pulse{0%,100%{opacity:.45}50%{opacity:1}}
.gxk2 .enh .st.busy{animation:gxk2pulse 1.4s ease-in-out infinite; color:var(--gx-ecto)}
.gxk2 .aspects{display:grid; grid-template-columns:repeat(3,1fr); gap:8px}
.gxk2 .asp{appearance:none; cursor:pointer; height:60px; padding:0 8px; border-radius:11px; border:1px solid var(--gx-line-2); background:rgba(var(--gx-w-rgb),.035);
  display:flex; flex-direction:row; align-items:center; justify-content:center; gap:11px; color:var(--gx-text);
  transition:border-color .25s var(--gx-ease), color .25s var(--gx-ease), box-shadow .35s var(--gx-ease), background .25s, transform .12s}
.gxk2 .asp i{display:block; flex:none; border:2px solid currentColor; border-radius:3px; transition:box-shadow .3s}
.gxk2 .asp .lb{display:flex; flex-direction:column; align-items:flex-start; gap:5px}
.gxk2 .asp .lb b{font:700 18px/1 var(--gx-sans); letter-spacing:.04em; font-variant-numeric:tabular-nums}
.gxk2 .asp:hover{border-color:var(--gx-line-3); box-shadow:var(--gx-glow-soft); background:rgba(var(--gx-w-rgb),.06)}
.gxk2 .asp:active{transform:scale(.97)}
.gxk2 .asp.on{color:var(--gx-bg); background:var(--gx-ecto); border-color:var(--gx-ecto); box-shadow:var(--gx-glow)}
.gxk2 .asp.on:hover{background:var(--gx-hi)}
.gxk2 .preview{position:relative; height:176px; margin-top:9px; border-radius:11px; border:1px solid var(--gx-line); overflow:hidden;
  background-color:rgba(var(--gx-w-rgb),.012);
  background-image:radial-gradient(rgba(var(--gx-acc-rgb),.16) 1px, transparent 1.2px); background-size:12px 12px; background-position:6px 6px}
.gxk2 .preview .tag{position:absolute; font:600 9.5px/1 var(--gx-mono); letter-spacing:.1em; color:var(--gx-faint); text-transform:uppercase}
.gxk2 .preview .tag.tl{top:9px; left:10px} .gxk2 .preview .tag.br{bottom:9px; right:10px; color:var(--gx-ecto-2)}
.gxk2 .frame{position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); border:1.5px solid var(--gx-ecto); border-radius:3px;
  background:linear-gradient(180deg,rgba(var(--gx-acc-rgb),.07),rgba(var(--gx-acc-rgb),.02)); box-shadow:var(--gx-glow), inset 0 0 24px rgba(var(--gx-glow-rgb),.08);
  transition:width .55s var(--gx-ease), height .55s var(--gx-ease)}
.gxk2 .frame::after{content:""; position:absolute; right:-3px; bottom:-3px; width:7px; height:7px; border-right:2px solid var(--gx-ecto); border-bottom:2px solid var(--gx-ecto)}
.gxk2 .readout{display:flex; align-items:center; justify-content:space-between; margin-top:10px}
.gxk2 .readout b{font:300 24px/1 var(--gx-sans); font-variant-numeric:tabular-nums; letter-spacing:.02em; color:var(--gx-ecto); text-shadow:0 0 14px rgba(var(--gx-glow-rgb),.3); white-space:nowrap}
.gxk2 .readout b em{font-style:normal; color:var(--gx-faint); font-size:16px; margin:0 6px}
.gxk2 .readout span{font:600 10px/1 var(--gx-mono); letter-spacing:.1em; color:var(--gx-dim); text-transform:uppercase}
.gxk2 .run{width:100%; height:44px; margin-top:12px; display:flex; align-items:center; justify-content:center; gap:9px; font-size:11.5px; letter-spacing:.14em;
  color:var(--gx-bg); background:var(--gx-ecto); border-color:var(--gx-ecto); box-shadow:var(--gx-glow)}
.gxk2 .run svg{width:12px; height:12px; fill:currentColor}
.gxk2 .run:hover{background:var(--gx-hi); color:var(--gx-bg); box-shadow:0 0 14px rgba(var(--gx-acc-rgb),.55), 0 0 34px rgba(var(--gx-acc2-rgb),.22)}
.gxk2 .run:disabled{opacity:.45; cursor:default; box-shadow:none}
.gxk2 .runst{margin-top:8px; text-align:center; font:500 10.5px/1.3 var(--gx-sans); color:var(--gx-faint)}
.gxk2 .cols{flex:1; min-height:0; display:flex; gap:22px}
.gxk2 .cols .left{flex:1; min-width:0; display:flex; flex-direction:column; gap:16px}
.gxk2 .cols .side{width:330px; flex:none; display:flex; flex-direction:column}
.gxk2 .cols .side .grow{flex:1; display:flex; flex-direction:column; min-height:0}
.gxk2 .cols .side .preview{flex:1; height:auto; min-height:200px}
.gxk2 .lora{appearance:none; cursor:pointer; flex:none; height:50px; padding:0 14px; border-radius:11px; border:1px solid var(--gx-line-2);
  background:rgba(var(--gx-w-rgb),.03); display:flex; align-items:center; gap:12px; text-align:left; color:var(--gx-text);
  transition:border-color .25s var(--gx-ease), box-shadow .35s var(--gx-ease), background .25s, transform .12s}
.gxk2 .lora:hover{border-color:var(--gx-line-3); box-shadow:var(--gx-glow-soft); background:rgba(var(--gx-w-rgb),.06)}
.gxk2 .lora:active{transform:scale(.985)}
.gxk2 .lora .dot{flex:none; width:12px; height:12px; border-radius:50%; border:1.5px solid var(--gx-line-3)}
.gxk2 .lora .nm{flex:1; min-width:0; display:flex; flex-direction:column; gap:5px}
.gxk2 .lora .nm b{font:700 15px/1 var(--gx-sans); letter-spacing:.02em; white-space:nowrap; overflow:hidden; text-overflow:ellipsis}
.gxk2 .lora .nm small{font:500 11.5px/1.1 var(--gx-sans); color:var(--gx-dim); white-space:nowrap; overflow:hidden; text-overflow:ellipsis}
.gxk2 .lora.on{color:var(--gx-bg); background:var(--gx-ecto); border-color:var(--gx-ecto); box-shadow:var(--gx-glow)}
.gxk2 .lora.on .nm small{color:rgba(var(--gx-bg-rgb),.6)}
.gxk2 .lora.on .dot{border-color:var(--gx-bg); background:var(--gx-bg)}
.gxk2 .lora.sel{width:100%; height:62px; padding:0 16px; border-color:var(--gx-line-3); background:rgba(var(--gx-w-rgb),.05); box-shadow:var(--gx-glow-soft)}
.gxk2 .lora.sel .dot{border-color:var(--gx-ecto); background:var(--gx-ecto); box-shadow:0 0 8px rgba(var(--gx-glow-rgb),.6)}
.gxk2 .lora.sel .nm b{font-size:18px}
.gxk2 .lora .chev{flex:none; width:16px; height:16px; color:var(--gx-dim); transition:transform .3s var(--gx-ease), color .25s}
.gxk2 .lora .chev svg{width:100%; height:100%; display:block}
.gxk2 .lora.sel:hover .chev, .gxk2 .lora.sel.open .chev{color:var(--gx-ecto)}
.gxk2 .lora.sel.open .chev{transform:rotate(180deg)}
.gx-off .gx-main > div:not(:first-child){opacity:.38}
.gxlora-pop.gx{height:auto; max-height:330px; overflow:auto; z-index:10000; padding:8px; display:flex; flex-direction:column; gap:6px;
  border-color:var(--gx-line-3); box-shadow:0 18px 50px rgba(0,0,0,.6), var(--gx-glow-soft); animation:gxk2pop .18s var(--gx-ease)}
@keyframes gxk2pop{from{opacity:0; margin-top:-6px}to{opacity:1; margin-top:0}}
.gxk2 .none{padding:14px; border-radius:11px; border:1px dashed var(--gx-line-2); color:var(--gx-dim); font:500 11.5px/1.45 var(--gx-sans)}
.gxk2 .strength{display:flex; align-items:center; gap:16px}
.gxk2 .strength b{width:62px; flex:none; font:300 26px/1 var(--gx-sans); font-variant-numeric:tabular-nums; color:var(--gx-ecto); text-shadow:0 0 14px rgba(var(--gx-glow-rgb),.3)}
.gxk2 input.gx-range{flex:1; appearance:none; -webkit-appearance:none; height:6px; border-radius:6px; outline:none; cursor:pointer;
  background:linear-gradient(90deg,var(--gx-ecto) 0 var(--p,66%),rgba(var(--gx-w-rgb),.08) var(--p,66%) 100%)}
.gxk2 input.gx-range::-webkit-slider-thumb{-webkit-appearance:none; width:18px; height:18px; border-radius:50%; background:var(--gx-ecto); box-shadow:var(--gx-glow); border:none}
.gxk2 input.gx-range::-moz-range-thumb{width:18px; height:18px; border-radius:50%; background:var(--gx-ecto); box-shadow:var(--gx-glow); border:none}
`;

// same aspect choices as the GhostAI builders; sizes match the node (about 2 MP, multiples of 32)
const ASPECTS = ["1:1", "3:4", "9:16"];
const PX = { "1:1": [1440, 1440], "4:5": [1312, 1632], "3:4": [1248, 1664], "2:3": [1184, 1760], "9:16": [1088, 1920] };
const LEGACY = { portrait: "3:4", square: "1:1", story: "9:16", landscape: "3:4", "4:5": "3:4", "2:3": "3:4" };
const aspectOf = (v) => (ASPECTS.includes(v) ? v : LEGACY[v] || "3:4");
const WRITERS = [
  { value: "fast", label: "Fast · 7B", hint: "Qwen2.5-VL 7B · about 30 s. Good for most photos." },
  { value: "best", label: "Best · 30B", hint: "Qwen3-VL 30B · about 60 s. Follows clothes, room and light more closely." },
];

function base(node, cls) {
  injectGhostTheme();
  if (!document.getElementById("gxk2-css")) document.head.appendChild(h("style", { id: "gxk2-css" }, CSS));
  ghostNodeChrome(node);
  node.properties = node.properties || {};
  const W = (n) => node.widgets?.find((x) => x.name === n);
  const setW = (n, v) => { const x = W(n); if (x) { x.value = v; x.callback?.(v); } app.graph?.setDirtyCanvas?.(true, false); };
  const { root, body } = ghostPanel();
  root.classList.add("gxk2", cls);
  return { W, setW, root, body };
}
function mount(node, root, width, height) {
  node.addDOMWidget("ghostai_panel", "ghostai_panel", root, { serialize: false, getMinHeight: () => height, getMaxHeight: () => height });
  node.setSize([Math.max(width, node.size[0]), node.computeSize()[1]]);
}
const quiet = (el) => { for (const ev of ["keydown", "keyup", "keypress"]) el.addEventListener(ev, (e) => e.stopPropagation()); return el; };
const head = (title, right) => h("div", { class: "gx-head" }, ghostIcon(), h("span", { class: "ttl" }, title), h("span", { class: "gx-spacer" }), right);
function textBox(rows, value, onInput, placeholder = "") {
  const t = quiet(h("textarea", { class: "gx-field", rows: String(rows), spellcheck: "false", placeholder }));
  t.value = value || "";
  t.addEventListener("input", () => onInput(t.value));
  return t;
}
function lineBox(value, onInput, placeholder = "") {
  const t = quiet(h("input", { class: "gx-line", spellcheck: "false", placeholder }));
  t.value = value || "";
  t.addEventListener("input", () => onInput(t.value));
  return t;
}
function outBox(node, empty) {
  const box = h("div", { class: "out empty" }, empty);
  const show = (txt) => { box.textContent = txt || empty; box.classList.toggle("empty", !txt); };
  show(node.properties.gx_prompt || "");
  node._gxPrompt = (txt) => { node.properties.gx_prompt = txt; show(txt); };
  return box;
}
// the GhostAI builders' frame picker: shape buttons, a frame preview and the pixel readout
// (up: how much bigger the saved photo is than the size Krea draws)
function aspectPicker(W, setW, tall = false, up = 1) {
  const btns = ASPECTS.map((a) => {
    const [x, y] = a.split(":").map(Number), sc = 24 / Math.max(x, y);
    const b = h("button", { type: "button", class: "asp", onclick: () => { setW("size", a); set(a); } },
      h("i", { style: { width: `${Math.round(x * sc)}px`, height: `${Math.round(y * sc)}px` } }),
      h("span", { class: "lb" }, h("b", {}, a)));
    return [a, b];
  });
  const frame = h("div", { class: "frame" });
  const tag = h("span", { class: "tag br" }, "3:4");
  const preview = h("div", { class: "preview" }, h("span", { class: "tag tl" }, "Output"), frame, tag);
  const sizeOut = h("b", {}), mpOut = h("span", {});
  let cur = "3:4";
  const layout = () => {
    const [x, y] = cur.split(":").map(Number);
    const pw = (preview.clientWidth || 264) - 60, ph = (preview.clientHeight || 176) - 50;
    const k = Math.min(pw / x, ph / y);
    frame.style.width = `${Math.round(x * k)}px`; frame.style.height = `${Math.round(y * k)}px`;
  };
  new ResizeObserver(layout).observe(preview);
  function set(v) {
    cur = aspectOf(v);
    const sw = W("size");
    if (sw && sw.value !== cur) sw.value = cur;   // an older saved size: snap it to one of the three
    btns.forEach(([a, b]) => b.classList.toggle("on", a === cur));
    tag.textContent = cur;
    const [w, hh] = PX[cur].map((v) => v * up);
    sizeOut.innerHTML = `${w}<em>×</em>${hh}`; mpOut.textContent = `${(w * hh / 1e6).toFixed(1)} MP`;
    layout();
  }
  set(W("size")?.value || "3:4");
  const el = h("div", { class: tall ? "grow" : "" }, h("div", { class: "aspects" }, btns.map(([, b]) => b)), preview,
    h("div", { class: "readout" }, sizeOut, mpOut));
  return { el, set };
}

// Run: queues the whole workflow, same as ComfyUI's own Run
function runButton() {
  const st = h("div", { class: "runst" }, "Each photo takes about a minute (the first one after a pod start takes a few minutes).");
  const b = h("button", { type: "button", class: "gx-btn run", title: "Run the workflow" },
    h("span", { html: '<svg viewBox="0 0 12 12"><path d="M2 1.2v9.6L10.6 6z"/></svg>' }), h("span", {}, "RUN"));
  b.addEventListener("click", async () => {
    if (b.disabled) return;
    b.disabled = true; st.textContent = "Queued…";
    try { await app.queuePrompt(0, 1); st.textContent = "Queued. The photo shows up in the gallery when it's done."; }
    catch (e) { st.textContent = `Couldn't queue: ${e.message || e}`; }
    finally { setTimeout(() => { b.disabled = false; }, 800); }
  });
  return h("div", {}, b, st);
}

// ---------------------------------------------------------------- Photo
const parseRef = (v) => {
  const m = /^(.*?)(?:\s*\[(input|output|temp)\])?$/.exec(v || "");
  const path = m[1], i = path.lastIndexOf("/");
  return { filename: i >= 0 ? path.slice(i + 1) : path, subfolder: i >= 0 ? path.slice(0, i) : "", type: m[2] || "input" };
};
async function upload(file) {
  const body = new FormData();
  body.append("image", file);
  const r = await api.fetchApi("/upload/image", { method: "POST", body });
  if (r.status !== 200) throw new Error(`upload failed (${r.status})`);
  const d = await r.json();
  return d.subfolder ? `${d.subfolder}/${d.name}` : d.name;
}

function setupPhoto(node) {
  const { W, setW, root, body } = base(node, "gxphoto");
  noDefaultPreview(node);
  ["image", "size"].forEach((n) => hideWidget(W(n)));
  node.widgets?.filter((w) => w.type === "button" || w.name === "upload").forEach(hideWidget);
  const img = h("img", { alt: "", draggable: "false" });
  const name = h("span", { class: "name" });
  const file = h("input", { type: "file", accept: "image/*", style: { display: "none" } });
  const drop = h("div", { class: "drop", title: "Click or drop a photo" }, img,
    h("div", { class: "ph" }, h("b", {}, "Drop a photo here"), "or click to upload"), name, file);
  const pick = ghostButton("Upload", (e) => { e.stopPropagation(); file.click(); }, "small");
  body.append(head("Reference photo", pick));
  const size = aspectPicker(W, setW);
  body.append(h("div", { class: "gx-main" }, drop, h("div", {}, sectionHead("02", "Frame"), size.el)));

  async function use(f) {
    try {
      name.textContent = "Uploading…"; drop.classList.add("has");
      const v = await upload(f);
      const w = W("image");
      if (w && !w.options.values.includes(v)) w.options.values.push(v);
      setW("image", v); refresh();
    } catch (err) { name.textContent = `Upload failed: ${err.message}`; }
  }
  drop.addEventListener("click", () => file.click());
  file.addEventListener("change", () => { if (file.files[0]) use(file.files[0]); file.value = ""; });
  drop.addEventListener("dragover", (e) => { e.preventDefault(); e.stopPropagation(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); e.stopPropagation(); drop.classList.remove("over"); const f = e.dataTransfer.files[0]; if (f) use(f); });

  // the gallery's Compare shows this photo as "before"
  node._gxEditSource = () => { const v = W("image")?.value; return v ? { ...parseRef(v), mtime: 0 } : null; };
  function refresh() {
    const v = W("image")?.value;
    drop.classList.toggle("has", !!v);
    if (v) {
      const r = parseRef(v);
      img.src = api.apiURL(`/view?filename=${encodeURIComponent(r.filename)}&type=${r.type}&subfolder=${encodeURIComponent(r.subfolder)}`);
      name.textContent = r.filename;
    } else img.removeAttribute("src");
    size.set(W("size")?.value || "3:4");
  }
  node._gxRefresh = refresh;
  mount(node, root, 560, 880);
  refresh();
}

// ---------------------------------------------------------------- Prompt Writer
function setupWriter(node) {
  const { W, setW, root, body } = base(node, "gxwriter");
  ["trigger", "writer", "style", "instructions", "seed"].forEach((n) => hideWidget(W(n)));
  node.widgets?.filter((w) => w.name === "control_after_generate").forEach(hideWidget);
  const advBtn = ghostButton("Writer instructions", () => { root.classList.toggle("show-adv"); }, "small");
  body.append(head("Prompt writer", advBtn));
  const trig = lineBox(W("trigger")?.value, (v) => setW("trigger", v), "Trigger word, e.g. M1ra");
  const hint = h("div", { class: "hint" });
  const showHint = (v) => { hint.textContent = (WRITERS.find((x) => x.value === v) || WRITERS[0]).hint; };
  const seg = segmented(WRITERS.map(({ value, label }) => ({ value, label })), W("writer")?.value || "fast", (v) => { setW("writer", v); showHint(v); });
  showHint(W("writer")?.value || "fast");
  const style = textBox(3, W("style")?.value, (v) => setW("style", v), "Added to the end of every prompt");
  const instr = textBox(14, W("instructions")?.value, (v) => setW("instructions", v));
  const reset = ghostButton("Reset to tested", () => {
    const d = node.constructor?.nodeData?.input?.required?.instructions?.[1]?.default;
    if (d) { instr.value = d; setW("instructions", d); }
  }, "small");
  const newCap = ghostButton("New caption next run", () => { setW("seed", ((W("seed")?.value || 0) + 1) % 2147483647); note.textContent = "The next run writes a fresh caption."; }, "small");
  const note = h("span", { class: "sub" }, "Same photo: the caption is reused, so re-runs skip the wait.");
  const out = outBox(node, "Run once to see the prompt sent to Krea 2.");
  body.append(h("div", { class: "gx-main" },
    h("div", {}, sectionHead("01", "Character trigger word"), trig),
    h("div", {}, sectionHead("02", "Prompt writer"), seg.el, hint),
    h("div", {}, sectionHead("03", "Photo style"), style),
    h("div", { class: "adv" }, sectionHead("··", "Writer instructions", reset), instr),
    h("div", { style: { flex: "1", minHeight: "0", display: "flex", flexDirection: "column" } },
      sectionHead("04", "Final prompt"), out, h("div", { class: "row", style: { marginTop: "10px" } }, newCap, note))));
  node._gxRefresh = () => {
    trig.value = W("trigger")?.value || ""; style.value = W("style")?.value || ""; instr.value = W("instructions")?.value || "";
    seg.set(W("writer")?.value || "fast"); showHint(W("writer")?.value || "fast");
  };
  mount(node, root, 600, 880);
}

// ---------------------------------------------------------------- Prompt (Prompt to Image)
// The Enhance button's model is picked in the GhostAI Krea2 Prompt Model node (a plain ComfyUI dropdown) wired into
// the Prompt node's "enhancer" input; without one it uses the 30B.
const ENHANCE_NAMES = { best: "Qwen3-VL 30B", fast: "Qwen2.5-VL 7B" };
function enhancerOf(node) {
  const g = node.graph || app.graph;
  const inp = node.inputs?.find((i) => i.name === "enhancer");
  const link = inp?.link != null ? (g?.links?.get?.(inp.link) || g?.links?.[inp.link]) : null;
  let src = link ? g?.getNodeById?.(link.origin_id) : null;
  if (!src) src = (g?._nodes || g?.nodes || []).find((n) => (n.comfyClass || n.type) === "GhostAIKrea2PromptModel");
  const v = String(src?.widgets?.find((w) => w.name === "model")?.value || "");
  return /7B|fast/i.test(v) ? "fast" : "best";
}
function setupPrompt(node) {
  const { W, setW, root, body } = base(node, "gxprompt");
  ["trigger", "prompt", "style", "size", "enhancer"].forEach((n) => hideWidget(W(n)));   // enhancer: old saved widget
  body.append(head("Your prompt", h("span", { class: "gx-badge dim" }, "Prompt to Image")));
  const trig = lineBox(W("trigger")?.value, (v) => setW("trigger", v), "Trigger word, e.g. M1ra");
  const prompt = textBox(11, W("prompt")?.value, (v) => setW("prompt", v), "Write a basic idea, e.g. \"gym mirror selfie, black matching set\", then press Enhance prompt…");

  // Enhance: the local prompt writer turns the idea into a full photo description, right here in the box
  let undoText = null, busy = false;
  const st = h("span", { class: "st" });
  const status = (txt, cls = "") => { st.textContent = txt; st.className = `st ${cls}`.trim(); };
  const showEnhHint = () => status(`Uses ${ENHANCE_NAMES[enhancerOf(node)]} (pick the model in the Prompt Model node).`);
  const undo = ghostButton("Undo", () => {
    if (undoText == null) return;
    prompt.value = undoText; setW("prompt", undoText); undoText = null; undo.style.display = "none"; status("Back to your original prompt.");
  }, "small");
  undo.style.display = "none";
  const go = ghostButton("✦  Enhance prompt", async () => {
    const idea = prompt.value.trim();
    if (!idea) { status("Type a basic idea first.", "err"); prompt.focus(); return; }
    if (busy) return;
    busy = true; go.disabled = true; prompt.classList.add("busy");
    const t0 = Date.now();
    const writer = enhancerOf(node);
    const tick = setInterval(() => status(`Enhancing with ${ENHANCE_NAMES[writer]}… ${Math.round((Date.now() - t0) / 1000)} s`, "busy"), 500);
    try {
      // plain fetch: ComfyUI's fetchApi gives up after about a minute, and on a fresh pod the 30B's first load
      // (19 GB from the network volume) takes longer. The server side waits up to 10 minutes.
      const r = await fetch(api.apiURL("/ghostai_krea2/enhance"), { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: idea, writer, seed: Math.floor(Math.random() * 2147483647) }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || !d.prompt) throw new Error(d.error || `HTTP ${r.status}`);
      undoText = idea; prompt.value = d.prompt; setW("prompt", d.prompt); undo.style.display = "";
      status(`Enhanced in ${Math.round((Date.now() - t0) / 1000)} s. Edit it freely, press again for another version, or Undo.`);
    } catch (e) {
      status(`Enhance failed: ${e.message}`, "err");
    } finally {
      clearInterval(tick); busy = false; go.disabled = false; prompt.classList.remove("busy");
    }
  }, "go");
  go.classList.add("go");
  showEnhHint();

  const style = textBox(3, W("style")?.value, (v) => setW("style", v));
  const size = aspectPicker(W, setW, true);
  const out = outBox(node, "Run once to see the prompt sent to Krea 2.");
  body.append(h("div", { class: "gx-main" }, h("div", { class: "cols" },
    h("div", { class: "left" },
      h("div", {}, sectionHead("01", "Character trigger word", "added for you"), trig),
      h("div", {}, sectionHead("02", "Describe the photo"), prompt, h("div", { class: "enh" }, go, undo, st)),
      h("div", {}, sectionHead("03", "Photo style"), style),
      h("div", { style: { flex: "1", minHeight: "0", display: "flex", flexDirection: "column" } }, sectionHead("05", "Final prompt"), out)),
    h("div", { class: "side" },
      sectionHead("04", "Frame"), size.el, runButton()))));
  node._gxRefresh = () => {
    trig.value = W("trigger")?.value || ""; prompt.value = W("prompt")?.value || ""; style.value = W("style")?.value || "";
    size.set(W("size")?.value || "3:4"); if (!busy) showEnhHint();
  };
  mount(node, root, 1180, 980);
}

// Text to image: describe the scene; the short template is added for you (no Enhance: long, detailed prompts looked
// worse in the 2026-12-22/23 tests). With a character, three optional photos fill her hair and body words.
const SLOT_CSS = String.raw`
.gxscene .gx-main{gap:22px}
.gxscene .who{display:grid; grid-template-columns:minmax(0,1.2fr) minmax(0,.8fr) minmax(0,.9fr); gap:18px; align-items:end}
.gxscene .two{display:grid; grid-template-columns:1fr 1fr; gap:14px}
.gxscene .fld{display:flex; flex-direction:column; gap:7px; min-width:0}
.gxscene .fld > span{display:flex; justify-content:space-between; gap:10px; font:600 11.5px/1 var(--gx-sans); color:var(--gx-dim)}
.gxscene .fld > span i{font-style:normal; font-weight:500; color:var(--gx-faint)}
.gxscene input.gx-field, .gxscene textarea.gx-field{font:500 13.5px/1.5 var(--gx-sans); padding:11px 13px; border-color:var(--gx-line-2); background:rgba(var(--gx-w-rgb),.03); user-select:text}
.gxscene input.gx-field{height:42px; padding:0 13px}
.gxscene .fld .again{margin-left:auto}
.gxscene .gx-field.auto{color:#9fe8b4; border-color:rgba(120,220,150,.35)}
.gxscene input.trig{height:62px; padding:0 18px; font:750 24px/1 var(--gx-sans); letter-spacing:.02em; color:var(--gx-ecto); border:1.5px solid var(--gx-ecto-2);
  background:rgba(var(--gx-acc2-rgb),.10); box-shadow:var(--gx-glow-soft); text-shadow:0 0 14px rgba(var(--gx-glow-rgb),.35)}
.gxscene input.trig::placeholder{font:600 15px/1 var(--gx-sans); letter-spacing:0; text-shadow:none}
.gxscene input.trig:placeholder-shown{border-style:dashed; border-color:#ffb86b; background:rgba(255,184,107,.07)}
.gxscene .fld.key > span{color:var(--gx-ecto); font-weight:700}
.gxscene .strength{height:62px}
.gxscene .shot .gx-seg button{height:42px; font:650 13px/1 var(--gx-sans); letter-spacing:0; text-transform:none}
.gxscene .slots{display:grid; grid-template-columns:repeat(3,1fr); gap:14px; margin:18px 0 0}
.gxscene .slot{position:relative; height:492px; border-radius:14px; border:1px dashed var(--gx-line-3); background:var(--gx-deep); overflow:hidden; cursor:pointer;
  transition:border-color .25s, box-shadow .3s}
.gxscene .slot.has{border-style:solid; border-color:var(--gx-line-2)}
.gxscene .slot:hover, .gxscene .slot.over{border-color:var(--gx-ecto-2); box-shadow:0 0 18px rgba(var(--gx-acc2-rgb),.16)}
.gxscene .slot img{position:absolute; inset:0; width:100%; height:100%; object-fit:contain}
.gxscene .slot:not(.has) img{display:none}
.gxscene .slot .ph{position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:10px; color:var(--gx-dim); text-align:center}
.gxscene .slot .ph svg{width:54px; height:54px; color:var(--gx-faint); margin-bottom:6px}
.gxscene .slot .ph b{font:650 17px/1 var(--gx-sans); color:var(--gx-text)}
.gxscene .slot .ph i{font:500 12.5px/1.3 var(--gx-sans); color:var(--gx-dim)}
.gxscene .slot .ph em{font:500 11.5px/1.3 var(--gx-sans); color:var(--gx-faint)}
.gxscene .slot.has .ph{display:none}
.gxscene .slot .lab{position:absolute; left:11px; bottom:11px; padding:7px 11px; border-radius:8px; background:rgba(0,0,0,.65); color:#fff; font:650 12.5px/1 var(--gx-sans)}
.gxscene .slot:not(.has) .lab{display:none}
.gxscene .slot .x{position:absolute; right:10px; top:10px; width:30px; height:30px; border-radius:50%; border:none; background:rgba(0,0,0,.65); color:#fff;
  font:600 17px/30px var(--gx-sans); text-align:center; cursor:pointer; padding:0}
.gxscene .slot:not(.has) .x{display:none}
.gxscene .mode{margin-bottom:2px}
.gxscene .mode .gx-seg{padding:4px; border-radius:14px}
.gxscene .mode .gx-seg .thumb{top:4px; bottom:4px; left:4px; border-radius:11px}
.gxscene .mode .gx-seg button{height:50px; font:700 15.5px/1 var(--gx-sans); letter-spacing:.01em; text-transform:none}
.gxscene .slots.off{display:none}
.gxscene .slot.need:not(.has){border-color:#ffb86b; background:rgba(255,184,107,.05)}
.gxscene .slot.view{cursor:default}
.gxscene .slot.view:hover{border-color:var(--gx-line-3); box-shadow:none}
.gxscene .slot.view.has:hover{border-color:var(--gx-line-2)}
.gxscene .ctl{display:flex; flex-direction:column; gap:20px; padding:20px; height:492px; box-sizing:border-box; border-radius:14px; border:1px solid var(--gx-line-2); background:rgba(var(--gx-w-rgb),.02)}
.gxscene .ctl .strength{height:44px}
.gxscene .ctl p{margin:0; font:500 13px/1.6 var(--gx-sans); color:var(--gx-dim)}
.gxscene .ctl p b{color:var(--gx-text); font-weight:650}
.gxscene .ctl .end{margin-top:auto; font-size:12px; color:var(--gx-faint)}
.gxscene .gx-sec{margin-bottom:14px}
.gxscene .cols .left{gap:20px}
.gxscene .grow1 .fld{flex:1; min-height:0}
.gxscene .grow1 textarea.gx-field{flex:1; min-height:90px}
.gxscene .grow1{flex:1; min-height:0; display:flex; flex-direction:column}
.gxscene .out{flex:none; height:118px; min-height:0; color:var(--gx-dim); font:12.5px/1.55 var(--gx-sans)}
.gxscene .out b{font-weight:650; color:var(--gx-ecto)}
.gxscene .fold{appearance:none; border:0; background:none; cursor:pointer; padding:0; color:var(--gx-dim); font:600 10.5px/1 var(--gx-sans); letter-spacing:.07em; text-transform:uppercase}
.gxscene .fold:hover{color:var(--gx-text)}
.gxscene .tpl{display:grid; grid-template-columns:1fr 1fr; gap:12px 14px; margin-bottom:12px}
.gxscene .tpl.closed{display:none}
.gxscene .hint{margin-top:8px}
`;
const PERSON_ICON = {
  front: '<circle cx="24" cy="18" r="8.5"/><path d="M8 43c1.5-9 8-13 16-13s14.500 4 16 13"/><path d="M21 18.500h.01M27 18.500h.01M21.500 22.200q2.500 1.600 5 0"/>',
  back: '<path d="M15.500 31V18a8.500 8.500 0 0 1 17 0v13q-8.500 3-17 0Z"/><path d="M8 43c1-6.500 4-10 7.500-11.700M40 43c-1-6.500-4-10-7.500-11.700"/><path d="M21 15v13M27 15v13"/>',
  full_body: '<circle cx="24" cy="8.500" r="4.500"/><path d="M17 17h14l-1.500 12h-1.500l-1 15h-6l-1-15h-1.500Z"/><path d="M17 17l-3.500 12M31 17l3.500 12"/>',
};
PERSON_ICON.control_photo = '<circle cx="31" cy="8" r="4.500"/><path d="M29 15 20 24l9 6-4 14M29 15l9 8 6-3M20 24l-9 1"/>';
PERSON_ICON.depth = '<circle cx="24" cy="9" r="3.500"/><path d="M24 12.500v14M24 17l-9 6M24 17l9 6M24 26.500 17 41M24 26.500 31 41"/>';
// how the photo is taken: camera words tested on IOR v3 (2026-12-24). They go in front of the pose words in the node's
// "pose" setting, so the node itself is unchanged and an old workflow with its own words opens as "My own words".
// 2026-12-26: the shot also sets how the prompt STARTS ("lead"). With "candid photo of" + the shot in the middle her LoRA made
// selfies of 6 in 8 Classic photos. Said first, with "full-length" and without "iPhone / social media" at the end: 32 of 32 right.
// "old" = earlier words: a workflow saved with them gets the new ones. A "Starts with" / "Ends with" of your own is left alone.
const PHONE_END = "iPhone photo, Smart HDR, crisp detail, everyday social media photo", PLAIN_END = "Smart HDR, crisp detail, everyday photo";
const SHOTS = [
  { value: "selfie", label: "Selfie", lead: "front camera selfie of", words: "one outstretched arm cut off by the edge of the photo",
    old: "front camera selfie from arm's length", ph: "soft smile, chin resting on her hand" },
  { value: "mirror", label: "Mirror selfie", lead: "mirror selfie of", words: "reflected in a large mirror, one hand holding a phone at chest height, face above the phone",
    old: "mirror selfie with the back phone camera, phone held at chest height, her face clearly visible above the phone", ph: "full body, one hand on her hip" },
  { value: "classic", label: "Classic photo", lead: "candid full-length photo of", style: PLAIN_END, words: "seen from several metres away",
    old: ["candid photo taken from a few steps away", "photo taken by a friend from a few steps away with the back phone camera, she holds no phone"], ph: "looking at the camera, soft smile" },
  { value: "own", label: "My own words", lead: "candid photo of", words: "", ph: "say how the photo is taken too, e.g. photo from a low angle, sitting on the steps" },
];
const shotOf = (pose) => SHOTS.find((s) => s.words && [s.words, s.old].flat().some((w) => w && String(pose || "").startsWith(w))) || SHOTS[3];
const field = (label, el, note = null) => h("label", { class: "fld" }, h("span", {}, label, note ? h("i", {}, note) : null), el);
function boxLine(value, onInput, placeholder = "") {
  const t = quiet(h("input", { class: "gx-field", spellcheck: "false", placeholder }));
  t.value = value || "";
  t.addEventListener("input", () => onInput(t.value));
  return t;
}
// the prompt the Scene node will send, live (same steps as GhostAIKrea2Scene.run in ghostai_krea2_nodes.py)
const cleanText = (t) => String(t || "").replace(/\s+/g, " ").trim().replace(/^[,. ]+|[,. ]+$/g, "");
const PERSON_RE = /^((?:a|an)\s+(?:[\w'-]+\s+){0,3}?(?:woman|man|girl|guy|boy|lady))\b[\s,]*(.*)$/is;
function scenePrompt(v) {
  const lead = String(v.lead || "").trim().replace(/,+$/, "").replace(/\bfamegrid\b\s*,?\s*/gi, "").replace(/^[ ,]+|[ ,]+$/g, "");
  const t = String(v.trigger || "").trim().replace(/,+$/, "");
  const st = String(v.style || "").trim(), tail = st ? `, ${st.replace(/^,+/, "").trim()}` : "";
  let plain = cleanText(v.scene);
  if (t) plain = cleanText(plain.replace(new RegExp(`\\b${t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b('s)?,?\\s*`, "gi"), ""));
  const m = PERSON_RE.exec(plain), person = m ? m[1] : "a young woman", rest = m ? cleanText(m[2]) : plain;
  const lk = [cleanText(v.look), cleanText(v.body_words)].filter(Boolean).join(", ");
  const mid = [lk ? `${person} with ${lk}` : person, cleanText(v.pose), rest].filter(Boolean).join(", ");
  return [lead, `${t || "(her trigger word)"}, ${mid}`].filter(Boolean).join(" ") + tail;
}
function photoSlot(W, setW, name, label, hint, onChange) {
  const img = h("img", { alt: "", draggable: "false" });
  const file = h("input", { type: "file", accept: "image/*", style: { display: "none" } });
  const x = h("button", { type: "button", class: "x", title: "Remove" }, "×");
  const el = h("div", { class: "slot", title: `${label}: click or drop a photo (optional)` }, img,
    h("div", { class: "ph" }, h("span", { html: `<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${PERSON_ICON[name] || ""}</svg>` }),
      h("b", {}, label), h("i", {}, hint), h("em", {}, "Click or drop a photo")), h("span", { class: "lab" }, label), x, file);
  const show = () => {
    const v = W(name)?.value || "";
    el.classList.toggle("has", !!v);
    if (v) { const r = parseRef(v); img.src = api.apiURL(`/view?filename=${encodeURIComponent(r.filename)}&type=${r.type}&subfolder=${encodeURIComponent(r.subfolder)}`); }
    else img.removeAttribute("src");
  };
  const set = (v) => { setW(name, v); show(); onChange(); };
  async function use(f) {
    try { el.classList.add("has"); set(await upload(f)); } catch (err) { el.title = `Upload failed: ${err.message}`; show(); }
  }
  el.addEventListener("click", (e) => { if (e.target !== x) file.click(); });
  x.addEventListener("click", (e) => { e.stopPropagation(); set(""); });
  file.addEventListener("change", () => { if (file.files[0]) use(file.files[0]); file.value = ""; });
  el.addEventListener("dragover", (e) => { e.preventDefault(); e.stopPropagation(); el.classList.add("over"); });
  el.addEventListener("dragleave", () => el.classList.remove("over"));
  el.addEventListener("drop", (e) => { e.preventDefault(); e.stopPropagation(); el.classList.remove("over"); const f = e.dataTransfer.files[0]; if (f) use(f); });
  return { el, show };
}
function setupScene(node) {
  const { W, setW: setRaw, root, body } = base(node, "gxprompt");
  root.classList.add("gxscene");
  if (!document.getElementById("gxk2-slot-css")) document.head.appendChild(h("style", { id: "gxk2-slot-css" }, SLOT_CSS));
  const NAMES = ["scene", "trigger", "lead", "style", "size", "look", "body_words", "pose", "front", "back", "full_body", "mode", "control_photo", "control_strength"];
  NAMES.forEach((n) => hideWidget(W(n)));
  const setW = (n, v) => { setRaw(n, v); live(); };
  const graphNodes = () => app.graph?._nodes || app.graph?.nodes || [];

  // ---- 01 Your character: her LoRA (the loader node in MODELS, marked gx_char, is what the render uses; the picker
  // sets it and follows it), trigger word, three big photos, her hair and body in words
  const loraNode = () => graphNodes().find((n) => n.properties?.gx_char) || graphNodes().find((n) => n.properties?.gx_lora) || null;   // gx_lora: workflows saved before 12-25
  const loraW = (n) => loraNode()?.widgets?.find((w) => w.name === n);
  const setLora = (n, v) => { const w = loraW(n); if (w) { w.value = v; w.callback?.(v); } app.graph?.setDirtyCanvas?.(true, true); };
  const picker = loraSelect(() => loraW("lora_name"), (f) => { followLora(); setLora("lora_name", f); drawLora(); });
  const strength = strengthSlider((v) => setLora("strength_model", v));
  let lastLora = null;
  function drawLora() {
    const cur = loraW("lora_name")?.value || "";
    if (cur !== lastLora) {   // a new LoRA: its trigger word, when the box was empty or still held the previous one's
      const before = lastLora ? triggerGuess(lastLora) : "", now = W("trigger")?.value || "";
      if (cur && (!now || now === before)) setW("trigger", triggerGuess(cur));
      lastLora = cur;
    }
    trig.value = W("trigger")?.value || "";
    picker.show(cur); strength.show(loraW("strength_model")?.value ?? 1);
  }
  // the loader's own boxes changed by hand: the panel follows
  function followLora() {
    for (const n of ["lora_name", "strength_model"]) {
      const w = loraW(n);
      if (!w || w._gxFollow) continue;
      const cb = w.callback; w._gxFollow = true;
      w.callback = function () { const r = cb?.apply(this, arguments); setTimeout(drawLora, 0); return r; };
    }
  }
  const refresh = ghostButton("Refresh list", async () => { try { await app.refreshComboInNodes?.(); } catch (e) { /* older frontends */ } drawLora(); }, "small");
  const trig = boxLine(W("trigger")?.value, (v) => setW("trigger", v), "e.g. M1ra");
  trig.classList.add("trig"); trig.title = "Her trigger word: fills in from the LoRA you pick; you can change it";
  // boxes filled from her photos show in green; typing in them makes them yours
  node.properties.gx_auto = node.properties.gx_auto || {};
  const auto = node.properties.gx_auto;
  const mark = () => { look.classList.toggle("auto", !!auto.look && look.value === auto.look); shape.classList.toggle("auto", !!auto.body && shape.value === auto.body); scene.classList.toggle("auto", isCtl() && !!auto.scene && scene.value === auto.scene); };
  const look = boxLine(W("look")?.value, (v) => { setW("look", v); mark(); }, "long straight black hair");
  const shape = boxLine(W("body_words")?.value, (v) => { setW("body_words", v); mark(); }, "a curvy figure with wide hips");
  // a new photo: words that came from the old photos are read again on the next RUN
  const photosChanged = () => {
    if (auto.look && W("look")?.value === auto.look) { setW("look", ""); look.value = ""; }
    if (auto.body && W("body_words")?.value === auto.body) { setW("body_words", ""); shape.value = ""; }
    auto.look = auto.body = ""; mark(); live();
  };
  const slots = [photoSlot(W, setW, "front", "Front", "her face and hair colour", photosChanged),
    photoSlot(W, setW, "back", "Back", "how long her hair is", photosChanged),
    photoSlot(W, setW, "full_body", "Full body", "her build", photosChanged)];
  node._gxLook = (hair, bod) => {
    if (hair && !W("look")?.value) { setW("look", hair); look.value = hair; auto.look = hair; }
    if (bod && !W("body_words")?.value) { setW("body_words", bod); shape.value = bod; auto.body = bod; }
    mark();
  };

  // ---- Text to image or ControlNet (the switch at the very top): a photo whose pose, framing and room are followed
  const isCtl = () => W("mode")?.value === "control";
  const badge = h("span", { class: "gx-badge dim" });
  const mode = segmented([{ value: "text", label: "Text to image" }, { value: "control", label: "ControlNet · copy a pose" }], "text", (v) => { switchMode(v); });
  const poseSlot = photoSlot(W, setW, "control_photo", "Pose photo", "any photo with the pose you want", () => { setDepth(""); forgetScene(false); fitFrame(); });
  poseSlot.el.classList.add("need");
  const depthImg = h("img", { alt: "", draggable: "false" });
  const depthLab = h("span", { class: "lab" }, "What Krea follows");
  const depthEl = h("div", { class: "slot view" }, depthImg,
    h("div", { class: "ph" }, h("span", { html: `<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${PERSON_ICON.depth}</svg>` }),
      h("b", {}, "What Krea follows"), h("i", {}, "pose and place, with her build"), h("em", {}, "Shows up on RUN")), depthLab);
  depthImg.addEventListener("error", () => setDepth(""));   // the preview is a temp file: gone after a pod restart
  function setDepth(f, kind) {
    depthEl.classList.toggle("has", !!f);
    depthLab.textContent = f && kind === "shapes" ? "No pose found: follows the shapes" : "What Krea follows";
    if (f) depthImg.src = api.apiURL(`/view?filename=${encodeURIComponent(f)}&type=temp`); else depthImg.removeAttribute("src");
  }
  node._gxDepth = setDepth;
  // each mode keeps its own description: Text to image yours, ControlNet the one read from the pose photo (or yours)
  function switchMode(v) {
    const now = isCtl() ? "control" : "text";
    if (v === now) return;
    const kept = { ...(node.properties.gx_scenes || {}), [now]: W("scene")?.value || "" };
    node.properties.gx_scenes = kept;
    setRaw("mode", v); setW("scene", kept[v] || ""); scene.value = kept[v] || "";
    drawMode(); mark();
  }
  // a new pose photo (or "Read the photo again"): words read from the old one go, also when a few were changed (or the
  // sofa photo gets the old one's park); a description that is mostly yours stays
  const fromOldPhoto = () => {
    const parts = String(auto.scene || "").split(", ").filter(Boolean), now = W("scene")?.value || "";
    return parts.length > 0 && parts.filter((x) => now.includes(x)).length >= parts.length * 0.4;
  };
  function forgetScene(all) {
    if (!isCtl()) return;
    if (all || fromOldPhoto()) { setW("scene", ""); scene.value = ""; }
    auto.scene = ""; mark(); live();
  }
  node._gxScene = (words, photo) => {
    if (!words || W("control_photo")?.value !== photo) return;
    if (!isCtl()) { const k = node.properties.gx_scenes || {}; if (!k.control) { node.properties.gx_scenes = { ...k, control: words }; auto.scene = words; } return; }
    if (cleanText(W("scene")?.value)) return;
    auto.scene = words; setW("scene", words); scene.value = words; mark();
  };
  // a new pose photo picks the frame closest to its own shape (the rest is cropped)
  async function fitFrame() {
    const v = W("control_photo")?.value; if (!v) return;
    const r = parseRef(v), im = new Image();
    im.src = api.apiURL(`/view?filename=${encodeURIComponent(r.filename)}&type=${r.type}&subfolder=${encodeURIComponent(r.subfolder)}`);
    try { await im.decode(); } catch (e) { return; }
    if (W("control_photo")?.value !== v) return;
    const own = Math.log(im.naturalWidth / im.naturalHeight), off = (a) => { const [x, y] = a.split(":").map(Number); return Math.abs(Math.log(x / y) - own); };
    const best = [...ASPECTS].sort((a, b) => off(a) - off(b))[0];
    setW("size", best); size.set(best);
  }
  const followFine = strengthSlider((v) => { setW("control_strength", v); drawFollow(); });
  function drawFollow() {
    followFine.show(Number(W("control_strength")?.value ?? 1));
  }
  const ctl = h("div", { class: "ctl" },
    field("How closely", followFine.el, "1.00 = tested"),
    h("p", {}, h("b", {}, "From the photo: "), "only the pose and where she is in the frame."),
    h("p", {}, h("b", {}, "From the description: "), "clothes, place and light (similar, not the same room). Left empty, it's read from the photo on RUN and fills in below. Change any word you like."),
    h("p", {}, h("b", {}, "From her LoRA: "), "her face, hair and body, whoever is in the photo."),
    h("p", { class: "end" }, "Pick Selfie, Mirror selfie or Classic below to match the photo."));
  const textRow = h("div", { class: "slots" }, slots.map((s) => s.el)), ctlRow = h("div", { class: "slots" }, poseSlot.el, depthEl, ctl);
  function drawMode() {
    const c = isCtl();
    mode.set(c ? "control" : "text"); badge.textContent = c ? "ControlNet" : "Text to Image";
    textRow.classList.toggle("off", c); ctlRow.classList.toggle("off", !c);
    pose.placeholder = c ? "the photo sets the pose: only her expression, e.g. soft smile" : shotNow.ph;
    scene.placeholder = c ? "Leave this empty: the outfit, place and light are read from the pose photo on RUN. Or write your own." : SCENE_PH;
  }

  // ---- 02 the photo
  const SCENE_PH = "What she wears, what she does, where, the light. E.g. in her white apartment living room in a fitted black mini dress";
  const scene = textBox(5, W("scene")?.value, (v) => { setW("scene", v); mark(); }, SCENE_PH);
  const again = h("button", { type: "button", class: "fold again", title: "Clears the box: the next RUN reads the pose photo" }, "Read the photo again");
  again.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); forgetScene(true); });
  scene.title = "Keep it short, like a photo caption. Only the scene: her face and body come from her LoRA. For a man, start with \"a young man\".";
  let shotNow = SHOTS[3];
  const pose = boxLine("", () => savePose());
  const putLead = () => {   // only over one of the picker's own starts and ends
    const now = (n) => String(W(n)?.value || "").trim(), end = shotNow.style || PHONE_END;
    if (SHOTS.some((s) => s.lead === now("lead"))) { setRaw("lead", shotNow.lead); lead.value = shotNow.lead; }
    if ([PHONE_END, PLAIN_END].includes(now("style"))) { setRaw("style", end); style.value = end; }
  };
  const savePose = () => { putLead(); setW("pose", [shotNow.words, pose.value.trim()].filter(Boolean).join(", ")); };
  const shot = segmented(SHOTS, "own", (v) => { shotNow = SHOTS.find((s) => s.value === v); savePose(); drawMode(); });
  const showPose = () => {
    let v = W("pose")?.value || "";
    shotNow = shotOf(v);
    const old = [shotNow.old || []].flat().find((w) => v.startsWith(w));
    if (old) { v = shotNow.words + v.slice(old.length); setRaw("pose", v); putLead(); }
    shot.set(shotNow.value);
    const rest = v.slice(shotNow.words.length).replace(/^[,\s]+/, "");
    if (pose.value.trim() !== rest.trim()) pose.value = rest;
  };

  // ---- 03 the prompt, live; the fixed words around it fold open
  const lead = boxLine(W("lead")?.value, (v) => setW("lead", v));
  const style = boxLine(W("style")?.value, (v) => setW("style", v));
  const tpl = h("div", { class: `tpl${node.properties.gx_tpl_open ? "" : " closed"}` }, field("Her hair", look, "empty = her LoRA / photos"), field("Her body", shape, "empty = her LoRA / photos"),
    field("Starts with", lead), field("Ends with (photo style)", style));
  const foldBtn = h("button", { type: "button", class: "fold" });
  const drawFold = () => { foldBtn.textContent = tpl.classList.contains("closed") ? "Fine-tune the words ▾" : "Done ▴"; };
  foldBtn.addEventListener("click", () => { tpl.classList.toggle("closed"); node.properties.gx_tpl_open = !tpl.classList.contains("closed"); drawFold(); });
  drawFold();
  const out = h("div", { class: "out" }), readNote = h("div", { class: "hint" });
  function live() {
    if (!out) return;
    const v = Object.fromEntries(NAMES.map((n) => [n, W(n)?.value]));
    const txt = scenePrompt(v), t = String(v.trigger || "").trim(), i = t ? txt.indexOf(t) : -1;
    const fromPose = v.mode === "control" && !cleanText(v.scene);
    again.style.display = v.mode === "control" && !fromPose ? "" : "none";
    out.replaceChildren(...(i < 0 ? [txt] : [txt.slice(0, i), h("b", {}, t), txt.slice(i + t.length)]));
    if (fromPose) out.append(h("i", {}, "  + outfit, place and light from the pose photo"));
    const miss = [!cleanText(v.look) && "hair", !cleanText(v.body_words) && "build"].filter(Boolean);
    const reads = miss.length && (v.front || v.back || v.full_body);
    readNote.textContent = reads ? `Her ${miss.join(" and ")} will be read from her photos on RUN and added here.` : "";
    readNote.style.display = reads ? "" : "none";
  }

  const size = aspectPicker(W, setW, true);
  // the Colour finish node after the photo (GhostAI Krea2 Finish): this picker sets its look and amount
  const finishNode = () => graphNodes().find((n) => (n.comfyClass || n.type) === "GhostAIKrea2Finish");
  const colourNow = () => {
    const f = finishNode(), lk = f?.widgets?.find((w) => w.name === "look")?.value, amt = Number(f?.widgets?.find((w) => w.name === "amount")?.value ?? 0);
    return !f || lk !== "vivid" || amt <= 0 ? "off" : amt >= 0.75 ? "v10" : "v05";
  };
  const colour = segmented([{ value: "off", label: "Off" }, { value: "v05", label: "Vivid 0.5" }, { value: "v10", label: "Vivid 1.0" }], "off", (v) => {
    const f = finishNode(); if (!f) return;
    const set = (n, x) => { const w = f.widgets?.find((k) => k.name === n); if (w) { w.value = x; w.callback?.(x); } };
    if (v === "off") set("look", "off"); else { set("look", "vivid"); set("amount", v === "v10" ? 1.0 : 0.5); }
    app.graph?.setDirtyCanvas?.(true, true);
  });

  // a div, not a label: a click on a label's text would press the button in it
  const sceneField = h("div", { class: "fld" }, h("span", {}, "Describe the photo", h("i", {}, "clothes, what she does, place, light"), again), scene);
  const trigField = field("Trigger word", trig, "always in the prompt"); trigField.classList.add("key");
  body.append(head("Your photo", badge));
  body.append(h("div", { class: "gx-main" },
    h("div", { class: "mode" }, mode.el),
    h("div", {}, sectionHead("01", "Your character", refresh),
      h("div", { class: "who" }, field("Her LoRA", picker.el), trigField, field("LoRA strength", strength.el, "1.00 = tested")),
      textRow, ctlRow),
    h("div", { class: "cols" },
      h("div", { class: "left" },
        h("div", { class: "grow1" }, sectionHead("02", "The photo"), h("div", { class: "shot", style: { marginBottom: "18px" } }, shot.el), sceneField),
        field("Pose and expression", pose, "optional"),
        h("div", {}, sectionHead("03", "The prompt Krea gets", foldBtn), tpl, out, readNote)),
      h("div", { class: "side" },
        sectionHead("04", "Frame"), size.el,
        h("div", { style: { marginTop: "18px" } }, sectionHead("05", "Colour", "after the photo"), colour.el),
        runButton()))));
  node._gxRefresh = () => {
    // a loaded workflow brings its own properties: which words came from her photos, fine-tune open or not
    const kept = { look: "", body: "", scene: "", ...(node.properties.gx_auto || {}) };   // a copy first: ComfyUI may hand back a wrapper of the same object
    Object.assign(auto, kept); node.properties.gx_auto = auto;
    tpl.classList.toggle("closed", !node.properties.gx_tpl_open); drawFold();
    followLora(); drawLora();
    colour.set(colourNow());
    scene.value = W("scene")?.value || ""; showPose(); trig.value = W("trigger")?.value || "";
    look.value = W("look")?.value || ""; shape.value = W("body_words")?.value || ""; lead.value = W("lead")?.value || "";
    style.value = W("style")?.value || ""; size.set(W("size")?.value || "3:4"); slots.forEach((s) => s.show()); poseSlot.show(); drawFollow(); drawMode(); mark(); live();
  };
  const removed = node.onRemoved;
  node.onRemoved = function () { picker.close(); return removed?.apply(this, arguments); };
  node.widgets_start_y = 4;   // the panel starts at the top: the wire dots sit on the node's edges beside it
  mount(node, root, 1180, SCENE_H);
  setTimeout(() => node._gxRefresh(), 0);
}
const SCENE_H = 1460;

const SETUP = { GhostAIKrea2Photo: setupPhoto, GhostAIKrea2PromptWriter: setupWriter, GhostAIKrea2Prompt: setupPrompt, GhostAIKrea2Scene: setupScene };
app.registerExtension({
  name: "GhostAI.Krea2.Panels",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    const setup = SETUP[nodeData.name];
    if (!setup) return;
    nodeType.nodeData = nodeData;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () { const r = created?.apply(this, arguments); setup(this); return r; };
    const executed = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (msg) {
      const r = executed?.apply(this, arguments);
      if (msg?.gx_prompt?.[0] != null) this._gxPrompt?.(msg.gx_prompt[0]);
      if (msg?.gx_depth) this._gxDepth?.(msg.gx_depth[0], msg.gx_depth[1]);
      if (msg?.gx_scene) this._gxScene?.(msg.gx_scene[0], msg.gx_scene[1]);
      if (msg?.gx_look) this._gxLook?.(msg.gx_look[0], msg.gx_look[1]);
      return r;
    };
    const configured = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const r = configured?.apply(this, arguments);
      setTimeout(() => { this._gxRefresh?.(); this.setSize([Math.max(this.size[0], 560), this.computeSize()[1]]); }, 0);
      return r;
    };
  },
});

// ComfyUI's own loaders in this workflow (marked gx_tidy): only the setting that matters shows; the rest keeps its value
const TIDY = { UNETLoader: ["weight_dtype"], CLIPLoader: ["type", "device"], GhostAIKrea2CharacterFace: ["skin", "skin_lock", "pad", "sampler"] };
app.registerExtension({
  name: "GhostAI.Krea2.TidyLoaders",
  loadedGraphNode(node) {
    if (!node.properties?.gx_tidy) return;
    for (const n of TIDY[node.comfyClass || node.type] || []) hideWidget(node.widgets?.find((w) => w.name === n));
    requestAnimationFrame(() => node.setSize([node.size[0], node.computeSize()[1]]));
  },
});

// ComfyUI's own LoRA loader (marked gx_lora): a GhostAI "Your character" panel. Its two widgets stay (hidden) and are
// what the workflow saves. Picking a LoRA also fills the trigger word in the prompt panels when that box was empty or
// still held the previous LoRA's guess.
const TOOL_LORA = /depth|slider|control|lightning|turbo|detail|famegrid/i;
const loraName = (f) => String(f).split(/[\\/]/).pop().replace(/\.safetensors$|\.ckpt$|\.pt$/i, "");
const triggerGuess = (f) => loraName(f).split(/[_\-\s]/)[0];
// one button shows the LoRA in use; clicking it opens the list (a popup over the canvas, at the canvas zoom)
function loraSelect(widget, onPick) {
  const chev = h("span", { class: "chev", html: '<svg viewBox="0 0 12 12"><path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>' });
  const selName = h("b", {}), selFile = h("small", {});
  const sel = h("button", { type: "button", class: "lora sel" }, h("span", { class: "dot" }), h("span", { class: "nm" }, selName, selFile), chev);
  let pop = null;
  const close = () => { pop?.remove(); pop = null; sel.classList.remove("open"); window.removeEventListener("wheel", wheel, true); };
  const wheel = (e) => { if (!pop?.contains(e.target)) close(); };   // the canvas moves under it: just close (scrolling the list itself is fine)
  const arm = dismissable(() => !!pop, () => [pop, sel], close);
  function open() {
    if (pop) return close();
    const r = sel.getBoundingClientRect(), k = r.width / (sel.offsetWidth || r.width), w = widget();
    const cur = w?.value, items = (w?.options?.values || []).filter((f) => !TOOL_LORA.test(loraName(f)) || f === cur);
    pop = h("div", { class: "gx gxk2 gxlora-pop", style: { position: "fixed", left: `${r.left}px`, top: `${r.bottom + 6 * k}px`, width: `${sel.offsetWidth}px`,
      transform: `scale(${k})`, transformOrigin: "top left" } },
      items.length ? items.map((f) => h("button", { type: "button", class: `lora${f === cur ? " on" : ""}`, title: f, onclick: () => { onPick(f); close(); } },
        h("span", { class: "dot" }), h("span", { class: "nm" }, h("b", {}, triggerGuess(f)), h("small", {}, f))))
        : h("div", { class: "none" }, "No character LoRA found. Put your .safetensors file in models/loras, then press Refresh list."));
    document.body.append(pop);
    sel.classList.add("open");
    arm();
    window.addEventListener("wheel", wheel, true);
  }
  sel.addEventListener("click", open);
  const show = (cur) => { selName.textContent = cur ? triggerGuess(cur) : "Pick your character"; selFile.textContent = cur || "Click to choose her LoRA"; sel.title = cur || ""; };
  return { el: sel, close, show };
}
function strengthSlider(onSet) {
  const val = h("b", {});
  const range = quiet(h("input", { type: "range", class: "gx-range", min: "0", max: "1.5", step: "0.05" }));
  const show = (v) => { const n = Number(v); val.textContent = n.toFixed(2); range.value = String(n); range.style.setProperty("--p", `${(n / 1.5) * 100}%`); };
  range.addEventListener("input", () => { const v = Math.round(Number(range.value) * 100) / 100; onSet(v); show(v); });
  for (const ev of ["pointerdown", "mousedown"]) range.addEventListener(ev, (e) => e.stopPropagation());
  return { el: h("div", { class: "strength" }, val, range), show };
}
function setupLora(node) {
  if (node._gxLora) return;
  node._gxLora = true;
  const { W, setW, root, body } = base(node, "gxlora");
  const wName = W("lora_name"), wStr = W("strength_model");
  [wName, wStr].forEach(hideWidget);
  const { el: sel, close, show: showSel } = loraSelect(() => W("lora_name"), (f) => pick(f));
  const refresh = ghostButton("Refresh list", async () => {
    try { await app.refreshComboInNodes?.(); } catch (e) { /* older frontends */ }
    draw();
  }, "small");
  body.append(head("Your character", refresh));
  const str = strengthSlider((v) => setW("strength_model", v));
  const graphNodes = () => app.graph?._nodes || app.graph?.nodes || [];
  // trigger boxes of the prompt panels: filled when empty or still holding the previous LoRA's guess
  function setTriggers(before, now) {
    for (const n of graphNodes()) {
      const t = n.widgets?.find((w) => w.name === "trigger");
      if (!t || !/GhostAIKrea2(Prompt|PromptWriter|Scene)$/.test(n.comfyClass || n.type)) continue;
      if (!t.value || t.value === before) { t.value = now; n._gxRefresh?.(); }
    }
  }
  // Famegrid workflow (gx_toggle): one switch turns the character on/off: the LoRA node itself (bypass), the trigger
  // word in the panels, and the background-people step (only needed with a character)
  const hasSwitch = !!node.properties?.gx_toggle;
  const isOn = () => node.mode !== 4;
  function setOn(v) {
    node.mode = v ? 0 : 4;
    const g = triggerGuess(wName?.value);
    setTriggers(v ? "" : g, v ? g : "");
    for (const n of graphNodes()) {
      if ((n.comfyClass || n.type) !== "GhostAIKrea2OtherFaces") continue;
      const fx = n.widgets?.find((w) => w.name === "fix");
      if (fx) { fx.value = v; fx.callback?.(v); }
    }
    app.graph?.setDirtyCanvas?.(true, true);
    draw();
  }
  function pick(f) {
    const before = wName?.value;
    setW("lora_name", f);
    if (hasSwitch && !isOn()) return setOn(true);   // picking a character switches it on
    setTriggers(triggerGuess(before), triggerGuess(f));
    draw();
  }
  const sw = hasSwitch ? toggle(isOn(), (v) => setOn(v)) : null;
  function draw() {
    const cur = wName?.value;
    if (sw) { sw.set(isOn()); root.classList.toggle("gx-off", !isOn()); }
    showSel(cur);
    str.show(wStr?.value ?? 1);
  }
  const onRow = sw ? h("div", { class: "hint", style: { display: "flex", alignItems: "center", gap: "10px", cursor: "pointer" },
      onclick: (e) => { if (!e.target.closest(".gx-switch")) sw.el.click(); } }, sw.el,
    h("span", {}, "Use my character: switches the LoRA and its trigger word on or off together. The photo is taken first, then her face is put in.")) : null;
  body.append(h("div", { class: "gx-main" },
    ...(onRow ? [h("div", {}, sectionHead("00", "On / off"), onRow)] : []),
    h("div", {}, sectionHead("01", "Character LoRA", "click to change"), sel),
    h("div", {}, sectionHead("02", "Strength", "1.00 = tested"), str.el,
      h("div", { class: "hint" }, "Lower it (0.8) if she looks overdone. Raise it if she doesn't look like herself."))));
  node._gxRefresh = draw;
  node.title = "Your character · LoRA";
  const removed = node.onRemoved;
  node.onRemoved = function () { close(); return removed?.apply(this, arguments); };
  mount(node, root, 560, hasSwitch ? 380 : 300);
  draw();
  // a LoRA already picked (a saved workflow) but an empty trigger box: fill it in once the panels exist
  if (isOn() && wName?.value) setTimeout(() => setTriggers("", triggerGuess(wName.value)), 0);
}
app.registerExtension({
  name: "GhostAI.Krea2.LoraPanel",
  loadedGraphNode(node) { if (node.properties?.gx_lora) setupLora(node); },
  nodeCreated(node) { setTimeout(() => { if (node.properties?.gx_lora) setupLora(node); }, 0); },
});

// shared with the branch panels (ghostai_krea2_branches.js)
export { base, mount, quiet, textBox, boxLine, field, photoSlot, aspectPicker, loraSelect, strengthSlider, triggerGuess, SHOTS, shotOf, cleanText,
  scenePrompt, parseRef, PHONE_END, PLAIN_END, ASPECTS, SLOT_CSS };

// Boxes with nodes inside (subgraphs, e.g. "Render"): their open icon sits in the title bar, and the "drag the canvas by
// a pinned node" helper in ghost_ui.js (every GhostAI pack has it) swallows clicks there. This runs before all of them
// (window, capture) and opens the box. A double-click on the box already works in ComfyUI itself.
window.addEventListener("pointerdown", (e) => {
  const c = app.canvas;
  if (e.button !== 0 || !c?.ds || e.target !== c.canvas || e.shiftKey || e.ctrlKey || e.metaKey || e.altKey) return;
  const r = c.canvas.getBoundingClientRect();
  const x = (e.clientX - r.left) / c.ds.scale - c.ds.offset[0], y = (e.clientY - r.top) / c.ds.scale - c.ds.offset[1];
  const n = c.graph?.getNodeOnPos?.(x, y);
  if (!n?.subgraph || !n.flags?.pinned || typeof c.openSubgraph !== "function") return;
  if (y >= n.pos[1] || x < n.pos[0] + n.size[0] - 40) return;
  e.preventDefault(); e.stopImmediatePropagation();
  // once the click is over, so its release doesn't land on a node inside
  window.addEventListener("pointerup", (u) => { u.stopImmediatePropagation(); setTimeout(() => c.openSubgraph(n.subgraph, n), 0); }, { capture: true, once: true });
}, true);
