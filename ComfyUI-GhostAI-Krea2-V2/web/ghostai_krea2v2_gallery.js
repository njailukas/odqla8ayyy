// GhostAI Gallery: shows the saved takes (1-4) with download and regenerate, in the Ghost UI style.
// Edit results also get Compare: a before/after slider against the image that was edited.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { upscaler, sendToUpscaler, savePhoto } from "./ghostai_krea2v2_upscale.js";
import { injectGhostTheme, h, ghostIcon, ghostPanel, sectionHead, ghostButton, hideWidget, ghostNodeChrome, noDefaultPreview, toggle } from "./ghost_ui.js";

const GAL_W = 1000, GAL_H = 1452, HIST_H = 390;
// the newest results always get this height: it used to take what was left of the panel, and when the panel had been
// sized before the Earlier pages switched on, nothing was left and the results shrank to a thin strip (2026-12-11)
const STAGE_H = 1214;   // HIST_H: the "Earlier" pages (Content Generator only)
const PER_PAGE = 4, HIST_SHUT = 60;   // HIST_SHUT: Earlier folded away (only its heading)                               // Earlier: 4 cards a page, arrows to turn

const CSS = String.raw`
.g2xfgal .strip{display:none; align-items:center; gap:16px; height:46px; padding:0 14px 0 20px; border-radius:23px; border:1px solid var(--g2x-line-2); background:rgba(var(--g2x-w-rgb),.035);
  font:650 17px/1 var(--g2x-sans); color:var(--g2x-dim); cursor:pointer; transition:border-color .25s, color .25s, box-shadow .3s}
.g2xfgal.has-strip .strip{display:flex}
.g2xfgal .strip:hover{border-color:var(--g2x-line-3)}
.g2xfgal .strip.on{color:var(--g2x-ecto); border-color:var(--g2x-line-3); box-shadow:var(--g2x-glow-soft)}
.g2xfgal .strip .g2x-switch{width:52px; height:28px} .g2xfgal .strip .g2x-switch::after{top:3px; left:3px; width:20px; height:20px}
.g2xfgal .strip .g2x-switch.on::after{transform:translateX(24px)}
.g2xfgal .g2x-main{flex:1; min-height:0; display:flex; flex-direction:column; padding:16px 18px 18px}
.g2xfgal .stage{position:relative; flex:none; height:${STAGE_H}px; border-radius:12px; border:1px solid var(--g2x-line); background:var(--g2x-deep); overflow:hidden}
.g2xfgal .grid{position:absolute; inset:0; display:grid; gap:8px; padding:8px}
.g2xfgal .grid.n1{grid-template-columns:1fr} .g2xfgal .grid.n2{grid-template-columns:1fr 1fr; align-content:center}
.g2xfgal .grid.n3, .g2xfgal .grid.n4{grid-template-columns:1fr 1fr; grid-template-rows:1fr 1fr}
.g2xfgal .tile{position:relative; min-height:0; border-radius:9px; overflow:hidden; background:var(--g2x-bg); border:1px solid var(--g2x-line); cursor:zoom-in;
  transition:border-color .3s var(--g2x-ease), box-shadow .35s var(--g2x-ease)}
.g2xfgal .grid.n2 .tile{aspect-ratio:1/1}
.g2xfgal .tile:hover{border-color:var(--g2x-line-3); box-shadow:0 0 18px rgba(var(--g2x-acc2-rgb),.12)}
.g2xfgal .tile img, .g2xfgal .big img{position:absolute; inset:0; width:100%; height:100%; object-fit:contain; opacity:0; filter:blur(6px);
  transition:opacity .5s var(--g2x-ease), filter .6s var(--g2x-ease)}
.g2xfgal .tile img.in, .g2xfgal .big img.in{opacity:1; filter:none}
.g2xfgal .num{position:absolute; top:8px; left:9px; z-index:2; font:600 10.5px/1 var(--g2x-sans); letter-spacing:.06em; color:var(--g2x-ecto);
  text-shadow:0 0 8px rgba(0,0,0,.85)}
.g2xfgal .tbtns{position:absolute; right:8px; bottom:8px; z-index:2; display:flex; gap:6px; opacity:0; transform:translateY(4px); transition:opacity .2s, transform .2s}
.g2xfgal .tile:hover .tbtns, .g2xfgal .big .tbtns{opacity:1; transform:none}
.g2xfgal .dl{height:26px; padding:0 10px; font-size:10px; letter-spacing:.08em; background:rgba(var(--g2x-bg-rgb),.7); transition:background .2s, color .2s, box-shadow .3s}
.g2xfgal .dl:hover{color:var(--g2x-bg); background:var(--g2x-ecto); border-color:var(--g2x-ecto); box-shadow:var(--g2x-glow)}
.g2xfgal .dl.sent{color:var(--g2x-bg); background:var(--g2x-ecto); border-color:var(--g2x-ecto); box-shadow:var(--g2x-glow)}
.g2xfgal .big{position:absolute; inset:0; z-index:3; background:var(--g2x-bg); opacity:0; pointer-events:none; transition:opacity .25s var(--g2x-ease)}
.g2xfgal .big.open{opacity:1; pointer-events:auto; cursor:zoom-out}
.g2xfgal .big .back{position:absolute; top:8px; right:8px; z-index:2; height:26px; padding:0 10px; font-size:10px; letter-spacing:.08em; background:rgba(var(--g2x-bg-rgb),.7)}
.g2xfgal .big .bin{position:absolute; right:16px; bottom:16px; z-index:2; height:64px; min-width:64px; padding:0 18px; border-radius:16px; display:flex; align-items:center; justify-content:center; gap:12px;
  font:700 17px/1 var(--g2x-sans); letter-spacing:.01em; text-transform:none; color:var(--g2x-text); background:rgba(var(--g2x-bg-rgb),.78); border-color:var(--g2x-line-3)}
.g2xfgal .big .bin svg{width:28px; height:28px; flex:none; fill:none; stroke:currentColor; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round}
.g2xfgal .big .bin span:empty{display:none}
.g2xfgal .big .bin:hover{color:#fff; background:#a8323a; border-color:#a8323a} .g2xfgal .big .bin.sure{color:#fff; background:#c0392b; border-color:#c0392b}
.g2xfgal .big .tbtns{right:auto; left:16px; bottom:16px}
.g2xfgal .cmp{position:absolute; inset:0; z-index:4; background:var(--g2x-bg); opacity:0; pointer-events:none; transition:opacity .25s var(--g2x-ease);
  cursor:ew-resize; touch-action:none; --x:50%}
.g2xfgal .cmp.open{opacity:1; pointer-events:auto}
.g2xfgal .cmp img{position:absolute; inset:0; width:100%; height:100%; object-fit:contain; pointer-events:none; user-select:none; -webkit-user-drag:none}
.g2xfgal .cmp .after{clip-path:inset(0 0 0 var(--x))}
.g2xfgal .cmp .handle{position:absolute; top:0; bottom:0; left:var(--x); width:0; border-left:1.5px solid var(--g2x-ecto);
  filter:drop-shadow(0 0 6px rgba(var(--g2x-glow-rgb),.7)); pointer-events:none}
.g2xfgal .cmp .knob{position:absolute; top:50%; left:0; transform:translate(-50%,-50%); width:32px; height:32px; border-radius:50%;
  background:rgba(var(--g2x-bg-rgb),.8); border:1.5px solid var(--g2x-ecto); box-shadow:var(--g2x-glow); display:flex; align-items:center; justify-content:center;
  color:var(--g2x-ecto); font:600 13px/1 var(--g2x-sans); letter-spacing:2px}
.g2xfgal .cmp .lab{position:absolute; bottom:10px; z-index:2; padding:5px 8px; border-radius:6px; font:600 9.5px/1 var(--g2x-sans); letter-spacing:.14em;
  text-transform:uppercase; color:var(--g2x-ecto); background:rgba(var(--g2x-bg-rgb),.72); border:1px solid var(--g2x-line-2); pointer-events:none}
.g2xfgal .cmp .lab.l{left:10px} .g2xfgal .cmp .lab.r{right:10px}
.g2xfgal .cmp .back{position:absolute; top:8px; right:8px; z-index:2; height:26px; padding:0 10px; font-size:10px; letter-spacing:.08em; background:rgba(var(--g2x-bg-rgb),.7)}
.g2xfgal .cmp .hint{position:absolute; top:12px; left:12px; z-index:2; font:600 9px/1 var(--g2x-sans); letter-spacing:.12em; text-transform:uppercase; color:var(--g2x-dim); pointer-events:none}
.g2xfgal .wait{position:absolute; inset:0; display:flex; flex-direction:column; gap:10px; align-items:center; justify-content:center;
  font:600 10px/1 var(--g2x-sans); letter-spacing:.12em; text-transform:uppercase; color:var(--g2x-faint)}
.g2xfgal .wait .bar{width:120px; height:2px; border-radius:2px; background:var(--g2x-line); overflow:hidden; opacity:0}
.g2xfgal .wait .bar i{display:block; width:40%; height:100%; background:var(--g2x-ecto); box-shadow:var(--g2x-glow); animation:g2xfgal-run 1.2s ease-in-out infinite}
.g2xfgal.busy .wait .bar{opacity:1}
/* while rendering: the Character Sheet's highlight slide sweeps across the results */
.g2xfgal .stage::after{content:""; position:absolute; inset:0; z-index:4; pointer-events:none; opacity:0; transition:opacity .4s var(--g2x-ease);
  background:linear-gradient(100deg, transparent 30%, rgba(var(--g2x-acc-rgb),.16) 50%, transparent 70%); background-size:250% 100%}
.g2xfgal.busy .stage::after{opacity:1; animation:g2xfgal-sh 1.3s linear infinite}
@keyframes g2xfgal-sh{from{background-position:120% 0}to{background-position:-120% 0}}
@media (prefers-reduced-motion: reduce){.g2xfgal.busy .stage::after{animation:none}}
@keyframes g2xfgal-run{0%{transform:translateX(-100%)}100%{transform:translateX(260%)}}
.g2xfgal .actions{display:grid; grid-auto-flow:column; grid-auto-columns:minmax(0,1fr); gap:14px; margin-top:14px}
.g2xfgal .actions .g2x-btn{height:64px; border-radius:14px; font:700 18px/1 var(--g2x-sans); letter-spacing:.02em; text-transform:none}
.g2xfgal .actions .g2x-btn:not(.regen){color:var(--g2x-text); background:rgba(var(--g2x-w-rgb),.05); border-color:var(--g2x-line-3)}
.g2xfgal .actions .g2x-btn:not(.regen):not(:disabled):hover, .g2xfgal .actions .g2x-btn.sent{color:var(--g2x-bg); background:var(--g2x-ecto); border-color:var(--g2x-ecto); box-shadow:var(--g2x-glow)}
.g2xfgal .tile.sel{border-color:var(--g2x-ecto); box-shadow:var(--g2x-glow-soft)}
.g2xfgal .regen{color:var(--g2x-bg); background:var(--g2x-ecto); border-color:var(--g2x-ecto); box-shadow:var(--g2x-glow)}
.g2xfgal .regen:hover{background:var(--g2x-hi); color:var(--g2x-bg)}
.g2xfgal .actions .g2x-btn:disabled{opacity:.35; cursor:default; box-shadow:none}
/* Earlier: every previous result of this gallery, newest first (Content Generator), 8 cards a page with arrows */
.g2xfgal .hist{display:none; margin-top:18px} .g2xfgal.has-hist .hist{display:block}
.g2xfgal .hist .g2x-sec{gap:10px}
.g2xfgal .hist .htools{display:flex; align-items:center; gap:6px}
.g2xfgal .hist .htools .r{margin-right:6px}
.g2xfgal .hist .htools .g2x-btn{height:24px; padding:0 10px; font-size:9.5px; letter-spacing:.1em}
.g2xfgal .hist .htools .delall:not(:disabled):hover{color:#fff; background:#a8323a; border-color:#a8323a}
.g2xfgal .hist .htools .delall.sure{color:#fff; background:#c0392b; border-color:#c0392b}
.g2xfgal .hist .htools .zip{border-color:transparent; background:none; box-shadow:none; opacity:.55; padding:0 6px}
.g2xfgal .hist .htools .zip:not(:disabled):hover{opacity:1}
.g2xfgal .hist .htools .zip:disabled{opacity:.3; cursor:default}
.g2xfgal .hist .htools .delall:disabled{opacity:.35; cursor:default}
.g2xfgal.hist-shut .hgrid, .g2xfgal.hist-shut .pager{display:none}
.g2xfgal .hgrid{display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); grid-template-rows:minmax(0,1fr); gap:12px 10px; height:${HIST_H - 112}px}
.g2xfgal .ht{position:relative; min-height:0; display:flex; flex-direction:column; gap:6px; transition:opacity .3s}
.g2xfgal .ht.gone{opacity:0; pointer-events:none}
.g2xfgal .ht .ti{position:relative; flex:1; min-height:0; border-radius:9px; overflow:hidden; background:var(--g2x-deep); border:1px solid var(--g2x-line); cursor:zoom-in;
  transition:border-color .25s var(--g2x-ease), box-shadow .3s var(--g2x-ease)}
.g2xfgal .ht .ti:hover{border-color:var(--g2x-line-3); box-shadow:0 0 16px rgba(var(--g2x-acc2-rgb),.12)}
.g2xfgal .ht.on .ti{border-color:var(--g2x-ecto); box-shadow:var(--g2x-glow-soft)}
.g2xfgal .ht img{position:absolute; inset:0; width:100%; height:100%; object-fit:contain; opacity:0; transition:opacity .4s var(--g2x-ease)}
.g2xfgal .ht img.in{opacity:1}
.g2xfgal .ht .x2{position:absolute; top:6px; left:6px; z-index:1; padding:4px 6px; border-radius:5px; font:700 9.5px/1 var(--g2x-sans); letter-spacing:.06em;
  color:var(--g2x-bg); background:var(--g2x-ecto)}
.g2xfgal .hempty{grid-column:1/-1; grid-row:1/-1; display:flex; align-items:center; justify-content:center; border:1px dashed var(--g2x-line-2); border-radius:10px;
  font:600 10px/1 var(--g2x-sans); letter-spacing:.12em; text-transform:uppercase; color:var(--g2x-faint)}
.g2xfgal .pager{display:flex; align-items:center; justify-content:center; gap:14px; margin-top:14px}
.g2xfgal .pager .arr{width:44px; height:34px; padding:0; font:400 22px/1 var(--g2x-sans); display:flex; align-items:center; justify-content:center}
.g2xfgal .pager .arr:not(:disabled):hover{color:var(--g2x-bg); background:var(--g2x-ecto); border-color:var(--g2x-ecto); box-shadow:var(--g2x-glow)}
.g2xfgal .pager .arr:disabled{opacity:.3; cursor:default}
.g2xfgal .pager .pg{min-width:150px; text-align:center; font:600 10.5px/1 var(--g2x-sans); letter-spacing:.12em; text-transform:uppercase; color:var(--g2x-dim)}
.g2xfgal .pager .pg b{color:var(--g2x-text); font-weight:600}
.g2xfgal .pager .dots{display:flex; gap:5px; justify-content:center; margin-top:7px}
.g2xfgal .pager .dots i{width:5px; height:5px; border-radius:50%; background:var(--g2x-line-2); cursor:pointer}
.g2xfgal .pager .dots i.on{background:var(--g2x-ecto); box-shadow:var(--g2x-glow-soft)}
/* the big view, opened from Earlier: arrows step through every earlier result */
.g2xfgal .big .nav{position:absolute; top:50%; z-index:2; transform:translateY(-50%); width:40px; height:40px; padding:0; border-radius:50%;
  font:400 22px/1 var(--g2x-sans); display:none; align-items:center; justify-content:center; background:rgba(var(--g2x-bg-rgb),.72)}
.g2xfgal .big.hist-on .nav{display:flex}
.g2xfgal .big .nav.l{left:10px} .g2xfgal .big .nav.r{right:10px}
.g2xfgal .big .nav:not(:disabled):hover{color:var(--g2x-bg); background:var(--g2x-ecto); border-color:var(--g2x-ecto); box-shadow:var(--g2x-glow)}
.g2xfgal .big .nav:disabled{opacity:.25; cursor:default}
.g2xfgal .big .pos{position:absolute; top:14px; left:14px; z-index:2; display:none; font:600 10px/1 var(--g2x-sans); letter-spacing:.12em; color:var(--g2x-dim);
  text-shadow:0 0 8px rgba(0,0,0,.8)}
.g2xfgal .big.hist-on .pos{display:block}
.g2xfgal .meta{margin-top:10px; display:flex; justify-content:space-between; font:600 10px/1 var(--g2x-sans); letter-spacing:.08em; text-transform:uppercase; color:var(--g2x-dim)}
`;

function injectCss() {
  injectGhostTheme();
  if (document.getElementById("g2xfgal-css")) return;
  document.head.appendChild(h("style", { id: "g2xfgal-css" }, CSS));
}
// a node on the canvas that takes a result for editing (e.g. GhostAI Body Builder)
const editor = () => app.graph?._nodes?.find((n) => n._g2xAcceptEdit);
const editLabel = () => editor()?._g2xEditLabel || "Edit this";   // the Fix panel calls it "Fix this"
function editButton(getItem, cls = "") {
  const b = ghostButton(editLabel(), async (e) => {
    e.stopPropagation();
    const it = getItem(), ed = editor();
    if (!it || !ed) return;
    b.textContent = "Sending…";
    try { await ed._g2xAcceptEdit(it); b.textContent = ed._g2xEditSent || "In Edit ✓"; b.classList.add("sent"); }
    catch (err) { b.textContent = "Failed"; console.error(err); }
    setTimeout(() => { b.textContent = editLabel(); b.classList.remove("sent"); }, 1800);
  }, cls);
  b.title = editor()?._g2xEditLabel ? "Send this photo to Fix (change one thing in it)" : "Send this take to Edit mode";
  return b;
}
const thumbUrl = (img, w = 320) => api.apiURL(`/ghostai_krea2v2/thumb?filename=${encodeURIComponent(img.filename)}&subfolder=${encodeURIComponent(img.subfolder || "")}&w=${w}&v=${Math.round(img.mtime || 0)}&i=1`);
// what the panel shows: a JPEG of at most w px (a 16 MP take is ~20 MB as PNG, slow through a cloud proxy); Download
// still gets the full file
const largeUrl = (img, w = 2400) => api.apiURL(`/ghostai_krea2v2/thumb?filename=${encodeURIComponent(img.filename)}&type=${img.type || "output"}&subfolder=${encodeURIComponent(img.subfolder || "")}&w=${w}&v=${Math.round(img.mtime || 0)}`);

const BIN = '<svg viewBox="0 0 24 24"><path d="M4 7h16M9.500 7V4.500h5V7M6.500 7l.9 12.500h9.200L17.500 7M10.200 10.800v5.400M13.800 10.800v5.400"/></svg>';

function setupGallery(node) {
  injectCss();
  ghostNodeChrome(node);
  hideWidget(node.widgets.find((x) => x.name === "filename_prefix"));
  const { root, body } = ghostPanel();
  root.classList.add("g2xfgal");
  const badge = h("span", { class: "g2x-badge dim" }, "No takes yet");
  // Remove metadata: on (default) = plain PNGs; off = prompt and workflow inside, like ComfyUI's own Save Image
  node.properties = node.properties || {};
  const stripW = () => node.widgets?.find((x) => x.name === "remove_metadata");
  hideWidget(stripW());
  const stripBox = h("span", { class: "strip", title: "On: every take is saved as a plain PNG with no metadata (no prompt, no workflow, nothing about how it was made), ready to post. Off: the prompt and the workflow are saved inside the photo" }, "Remove metadata");
  const strip = toggle(false, (v) => {
    node.properties.g2x_strip = v;
    const w = stripW(); if (w) w.value = v;
    stripBox.classList.toggle("on", v);
    app.graph?.setDirtyCanvas?.(true, true);
  });
  stripBox.append(strip.el);
  stripBox.addEventListener("click", (e) => { if (e.target === stripBox) strip.el.click(); });
  node._g2xSyncStrip = () => {
    const w = stripW();
    if (w && node.properties.g2x_strip === undefined) node.properties.g2x_strip = true;   // clean by default
    if (w && node.properties.g2x_strip !== undefined) w.value = !!node.properties.g2x_strip;
    root.classList.toggle("has-strip", !!w);
    strip.set(!!w?.value); stripBox.classList.toggle("on", !!w?.value);
  };
  body.append(h("div", { class: "g2x-head" }, ghostIcon(), h("span", { class: "g2x-spacer" }), stripBox, badge));

  const grid = h("div", { class: "grid n1" });
  const bigImg = h("img", { alt: "" });
  bigImg.addEventListener("load", () => bigImg.classList.add("in"));
  let bigItem = null;
  const back = ghostButton("Back to all", (e) => { e.stopPropagation(); closeBig(); }, "back");
  const bigCmp = ghostButton("Compare", (e) => { e.stopPropagation(); if (bigItem) openCompare(bigItem); }, "dl");
  const navL = ghostButton("‹", (e) => { e.stopPropagation(); stepBig(-1); }, "nav l"), navR = ghostButton("›", (e) => { e.stopPropagation(); stepBig(1); }, "nav r");
  navL.title = "Newer"; navR.title = "Older";
  const bigPos = h("span", { class: "pos" }, "");
  // delete the open photo: two clicks, the first one asks
  const binTxt = h("span", {}, ""), bin = h("button", { type: "button", class: "g2x-btn bin", title: "Delete this photo" }, h("i", { html: BIN, style: { display: "flex" } }), binTxt);
  const binAsk = (on, txt = "") => { clearTimeout(bin._t); bin.classList.toggle("sure", on); binTxt.textContent = txt; };
  bin.addEventListener("click", async (e) => {
    e.stopPropagation();
    const it = bigItem;
    if (!it || bin.disabled) return;
    if (!bin.classList.contains("sure")) { binAsk(true, "Delete? Click again"); bin._t = setTimeout(() => binAsk(false), 3000); return; }
    binAsk(true, "Deleting…"); bin.disabled = true;
    try {
      const r = await api.fetchApi("/ghostai_krea2v2/results_delete", { method: "POST", body: JSON.stringify({ prefix: prefix(), filename: it.filename, subfolder: it.subfolder || "" }) });
      if (!r.ok) throw new Error(await r.text());
      gone(it); binAsk(false);
    } catch (err) { console.error(err); binAsk(false, "Couldn't delete"); bin._t = setTimeout(() => binAsk(false), 2500); }
    bin.disabled = false;
  });
  const big = h("div", { class: "big" }, bigImg, back, bigPos, navL, navR, h("div", { class: "tbtns" }, bigCmp), bin);
  big.addEventListener("click", () => closeBig());
  const waitTxt = h("span", {}, "Run to see your results");
  const wait = h("div", { class: "wait" }, waitTxt, h("div", { class: "bar" }, h("i")));
  // ---- before / after compare (edit results only)
  let before = null;
  const cmpBefore = h("img", { alt: "", class: "before", draggable: "false" }), cmpAfter = h("img", { alt: "", class: "after", draggable: "false" });
  const cmpBack = ghostButton("Back", (e) => { e.stopPropagation(); closeCompare(); }, "back");
  const cmp = h("div", { class: "cmp" }, cmpBefore, cmpAfter, h("div", { class: "handle" }, h("div", { class: "knob" }, "‹›")),
    h("span", { class: "lab l" }, "Before"), h("span", { class: "lab r" }, "After"), h("span", { class: "hint" }, "Drag to compare"), cmpBack);
  let dragging = false;
  const slide = (e) => {
    const r = cmp.getBoundingClientRect();
    cmp.style.setProperty("--x", `${Math.min(100, Math.max(0, ((e.clientX - r.left) / r.width) * 100)).toFixed(2)}%`);
  };
  cmp.addEventListener("pointerdown", (e) => { if (e.target.closest(".back")) return; e.stopPropagation(); dragging = true; cmp.setPointerCapture(e.pointerId); slide(e); });
  cmp.addEventListener("pointermove", (e) => { if (dragging) { e.stopPropagation(); slide(e); } });
  for (const ev of ["pointerup", "pointercancel"]) cmp.addEventListener(ev, (e) => { dragging = false; try { cmp.releasePointerCapture(e.pointerId); } catch {} });
  function openCompare(it) {
    if (!before) return;
    cmpBefore.src = largeUrl(before); cmpAfter.src = largeUrl(it);
    cmp.style.setProperty("--x", "50%"); cmp.classList.add("open");
  }
  function closeCompare() { cmp.classList.remove("open"); }
  const stage = h("div", { class: "stage" }, wait, grid, big, cmp);

  let items = [];
  const regen = ghostButton("Regenerate", () => { if (!regen.disabled) app.queuePrompt(0, 1); }, "regen");
  // Download and Fix this take the selected photo: the one open large, else the take you last clicked, else the newest
  let sel = null;
  const chosen = () => bigItem || sel || items[0] || null;
  const getBtn = ghostButton("Download", () => { const it = chosen(); if (it) savePhoto(it, stripW()?.value !== false); }, "get3");
  getBtn.title = "Download the selected photo (full size)";
  const fixBtn = editButton(chosen, "fix3");
  const upBtn = ghostButton("Upscale", () => { const it = chosen(); if (it) sendToUpscaler(it); }, "up3");   // the Upscale section (12-27)
  const syncActs = () => {
    const none = !chosen();
    for (const b of [getBtn, fixBtn, upBtn]) b.disabled = none;
    if (!fixBtn.classList.contains("sent")) fixBtn.textContent = editLabel();
    fixBtn.style.display = editor() ? "" : "none"; upBtn.style.display = upscaler() ? "" : "none";
    grid.querySelectorAll(".tile").forEach((t, i) => t.classList.toggle("sel", items.length > 1 && items[i] === (sel || items[0])));
  };
  node._g2xSyncActs = syncActs;
  const metaL = h("span", {}, ""), metaR = h("span", {}, "");
  // ---- Earlier: the previous results of this gallery's prefix, newest first; click to view, Download, Delete
  const prefix = () => node.widgets?.find((x) => x.name === "filename_prefix")?.value || "";
  const histOn = () => true;
  const hgrid = h("div", { class: "hgrid" }), hcount = h("span", { class: "r" }, "");
  let hlist = [], page = 0;
  const pages = () => Math.max(1, Math.ceil(hlist.length / PER_PAGE));
  const prev = ghostButton("‹", () => showPage(page - 1), "arr"), next = ghostButton("›", () => showPage(page + 1), "arr");
  prev.title = "Newer results"; next.title = "Older results";
  const pgTxt = h("div", { class: "pg" }), dots = h("div", { class: "dots" });
  const pager = h("div", { class: "pager" }, prev, h("div", {}, pgTxt, dots), next);
  node.properties = node.properties || {};
  const histShut = () => !!node.properties.g2x_hist_shut;
  const foldBtn = ghostButton("Hide", (e) => {
    e.stopPropagation();
    node.properties.g2x_hist_shut = !histShut(); showFold();
    node.setSize([Math.max(GAL_W, node.size[0]), node.computeSize()[1]]); app.graph?.setDirtyCanvas?.(true, true);
  }, "fold");
  foldBtn.title = "Show or hide your earlier results";
  // Delete all: every earlier result (not the newest takes above), two clicks, the second one says how many
  const delAll = ghostButton("Delete all", async (e) => {
    e.stopPropagation();
    if (!hlist.length) return;
    if (!delAll.classList.contains("sure")) {
      delAll.classList.add("sure"); delAll.textContent = `Delete ${hlist.length}? Click again`;
      clearTimeout(delAll._t); delAll._t = setTimeout(() => { delAll.classList.remove("sure"); delAll.textContent = "Delete all"; }, 3500);
      return;
    }
    clearTimeout(delAll._t); delAll.classList.remove("sure"); delAll.textContent = "Deleting…"; delAll.disabled = true;
    try {
      const r = await api.fetchApi("/ghostai_krea2v2/results_delete", { method: "POST", body: JSON.stringify({ prefix: prefix(), filenames: hlist.map((x) => ({ filename: x.filename, subfolder: x.subfolder || "" })) }) });
      if (!r.ok) throw new Error(await r.text());
      if (bigFromHist) closeBig();
    } catch (err) { console.error(err); }
    delAll.textContent = "Delete all";
    await loadHistory();
  }, "delall");
  delAll.title = "Delete every earlier result from the output folder (click twice)";
  // small on purpose: every photo of this gallery (fixed ones too) in one zip, straight to the browser's downloads
  const zipBtn = ghostButton("Zip", (e) => {
    e.stopPropagation();
    if (!hlist.length || zipBtn.disabled) return;
    const a = h("a", { href: api.apiURL(`/ghostai_krea2v2/results_zip?prefix=${encodeURIComponent(prefix())}${stripW()?.value !== false ? "&clean=1" : ""}`), download: "", style: { display: "none" } });
    document.body.append(a); a.click(); a.remove();
    zipBtn.disabled = true; zipBtn.textContent = "Starting…";   // no second click while the browser starts it
    setTimeout(() => { zipBtn.textContent = "Zip"; zipBtn.disabled = !hlist.length; }, 3000);
  }, "zip");
  zipBtn.title = "Download every photo in one zip file";
  const hist = h("div", { class: "hist" }, sectionHead("02", "Earlier", h("span", { class: "htools" }, hcount, zipBtn, delAll, foldBtn)), hgrid, pager);
  function showFold() {
    root.classList.toggle("hist-shut", histShut());
    foldBtn.textContent = histShut() ? "Show" : "Hide";
  }
  showFold();
  body.append(h("div", { class: "g2x-main" }, sectionHead("01", "Results"), stage,
    h("div", { class: "actions" }, regen, getBtn, fixBtn, upBtn), h("div", { class: "meta" }, metaL, metaR), hist));
  function histTile(it) {
    const im = h("img", { alt: "", loading: "lazy", draggable: "false" });
    im.addEventListener("load", () => im.classList.add("in"));
    im.src = thumbUrl(it, 400);
    const isNew = items.some((x) => x.filename === it.filename && (x.subfolder || "") === (it.subfolder || ""));
    const ti = h("div", { class: "ti", title: "Click to view large" }, im, it.upscaled ? h("span", { class: "x2" }, "×2") : null,
      isNew ? h("span", { class: "x2" }, "New") : null);
    const tile = h("div", { class: "ht", "data-f": it.filename }, ti);
    ti.addEventListener("click", () => openBig(it, true));
    return tile;
  }
  function showPage(p) {
    page = Math.min(pages() - 1, Math.max(0, p));
    const n = hlist.length;
    hcount.textContent = n ? `${n} result${n > 1 ? "s" : ""}` : "";
    delAll.disabled = !n;
    if (zipBtn.textContent === "Zip") zipBtn.disabled = !n;
    if (!n) hgrid.replaceChildren(h("div", { class: "hempty" }, "Your earlier results show up here"));
    else hgrid.replaceChildren(...hlist.slice(page * PER_PAGE, (page + 1) * PER_PAGE).map(histTile));
    pager.style.visibility = n > PER_PAGE ? "" : "hidden";
    prev.disabled = page === 0; next.disabled = page >= pages() - 1;
    pgTxt.innerHTML = `Page <b>${page + 1}</b> of <b>${pages()}</b>`;
    dots.replaceChildren(...(pages() <= 14 ? Array.from({ length: pages() }, (_, i) => {
      const d = h("i", { class: i === page ? "on" : "", title: `Page ${i + 1}` });
      d.addEventListener("click", () => showPage(i));
      return d;
    }) : []));
    if (bigItem) markOn(bigItem);
  }
  const same = (a, b) => a?.filename === b?.filename && (a?.subfolder || "") === (b?.subfolder || "");
  function gone(it) {   // a photo was deleted: out of Earlier and the results; in Earlier the next one opens
    const i = hlist.findIndex((x) => same(x, it)), fromHist = bigFromHist;
    hlist = hlist.filter((x) => !same(x, it));
    if (items.some((x) => same(x, it))) {
      const last = { ...(node.properties.g2x_last || {}), images: items.filter((x) => !same(x, it)) };
      node.properties.g2x_last = last; node._g2xShow(last);
    }
    showPage(page);
    if (fromHist && hlist.length) openBig(hlist[Math.min(Math.max(0, i), hlist.length - 1)], true); else closeBig();
  }
  const markOn = (it) => hgrid.querySelectorAll(".ht").forEach((t) => t.classList.toggle("on", t.dataset.f === it?.filename));
  let histBusy = false;
  async function loadHistory() {
    const on = histOn();
    root.classList.toggle("has-hist", on);
    // the node's height always follows the panel (a node sized before the Earlier pages switched on was 600 px short)
    requestAnimationFrame(() => {
      const want = node.computeSize()[1];
      if (Math.abs(node.size[1] - want) > 2) { node.setSize([Math.max(GAL_W, node.size[0]), want]); app.graph?.setDirtyCanvas?.(true, true); }
    });
    if (!on || histBusy) return;
    histBusy = true;
    try {
      const r = await api.fetchApi(`/ghostai_krea2v2/results?prefix=${encodeURIComponent(prefix())}`);
      // the photo you just made is listed too (first, marked New)
      hlist = r.ok ? await r.json() : [];
      showPage(0);
    } catch (err) { console.error(err); }
    histBusy = false;
  }
  node._g2xRefreshHistory = loadHistory;

  let bigFromHist = false;
  function openBig(it, fromHist = false) {
    bigFromHist = fromHist;
    bigCmp.style.display = before && !fromHist ? "" : "none";
    bigItem = it; if (!fromHist) sel = it;
    if (!bin.disabled) binAsk(false);
    bigImg.classList.remove("in"); bigImg.src = largeUrl(it); big.classList.add("open");
    syncActs();
    big.classList.toggle("hist-on", fromHist);
    if (fromHist) {
      const i = hlist.indexOf(it);
      bigPos.textContent = `Earlier · ${i + 1} / ${hlist.length}`;
      navL.disabled = i <= 0; navR.disabled = i >= hlist.length - 1;
      if (Math.floor(i / PER_PAGE) !== page) showPage(Math.floor(i / PER_PAGE));
      markOn(it);
    }
  }
  function stepBig(d) {
    if (!bigFromHist) return;
    const i = hlist.indexOf(bigItem) + d;
    if (i >= 0 && i < hlist.length) openBig(hlist[i], true);
  }
  function closeBig() { big.classList.remove("open", "hist-on"); bigItem = null; bigFromHist = false; markOn(null); syncActs(); }

  node._g2xShow = (res) => {
    items = res?.images || []; sel = null;
    before = res?.before || null;
    closeBig(); closeCompare();
    grid.replaceChildren();
    grid.className = `grid n${Math.min(4, Math.max(1, items.length))}`;
    items.forEach((it, i) => {
      const im = h("img", { alt: "" });
      im.addEventListener("load", () => im.classList.add("in"));
      im.src = largeUrl(it, 1200);
      const cb = before ? ghostButton("Compare", (e) => { e.stopPropagation(); openCompare(it); }, "dl") : null;
      const tile = h("div", { class: "tile", title: "Click to view large" }, im, h("span", { class: "num" }, String(i + 1).padStart(2, "0")), h("div", { class: "tbtns" }, cb));
      tile.addEventListener("click", () => openBig(it));
      grid.append(tile);
    });
    wait.style.display = items.length ? "none" : "";
    syncActs();
    badge.textContent = items.length ? (items.length === 1 ? "1 take" : `${items.length} takes`) : "No takes yet";
    badge.classList.toggle("dim", !items.length);
    metaL.textContent = items.length ? `Saved${res?.clean ? " without metadata" : ""} · ${items.map((x) => x.filename).join(", ")}` : "";
    metaR.textContent = res?.size ? res.size.replace("x", " × ") : "";
  };
  node._g2xBusy = (on) => {
    root.classList.toggle("busy", on);
    regen.disabled = on;
    regen.textContent = on ? "Generating…" : "Regenerate";
    if (on && !items.length) waitTxt.textContent = "Generating…";
    if (!on) waitTxt.textContent = "Run to see your results";
  };
  const galH = () => GAL_H + (histOn() ? (histShut() ? HIST_SHUT : HIST_H) : 0);
  node.addDOMWidget("ghostai_panel", "ghostai_panel", root, { serialize: false, getMinHeight: galH, getMaxHeight: galH });
  node.setSize([Math.max(GAL_W, node.size[0]), node.computeSize()[1]]);
  node._g2xShow(null);
}

// show a "generating" state on every gallery while a prompt runs
api.addEventListener("execution_start", (ev) => {
  if (window.__g2xQuietRuns?.has(ev?.detail?.prompt_id)) return;   // the Content panel's Enhance job: nothing to show
  if (window.__g2xUpRuns?.has(ev?.detail?.prompt_id) || window.__g2xUpPending) return;   // an upscale: the upscaler shows it
  if (window.__g2xFixRuns?.has(ev?.detail?.prompt_id) || window.__g2xFixPending) return;   // a fix: the Fix panel shows it
  // remember what was being edited (if anything) so the finished takes can be compared against it
  const src = app.graph?._nodes?.find((n) => n._g2xEditSource)?._g2xEditSource?.() || null;
  app.graph?._nodes?.forEach((n) => { if (n._g2xShow) n._g2xPendingBefore = src; n._g2xBusy?.(true); });
});
for (const ev of ["executing", "execution_error", "execution_interrupted"]) {
  api.addEventListener(ev, (e) => {
    // "executing" carries the running node (a plain id in newer ComfyUI, {node} in older); null = the run finished
    const d = e?.detail;
    const done = ev !== "executing" || d == null || (typeof d === "object" && d.node == null);
    if (done) app.graph?._nodes?.forEach((n) => n._g2xBusy?.(false));
  });
}

app.registerExtension({
  name: "GhostAI.Gallery.krea2v2",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== "GhostAIKrea2V2Gallery") return;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () { const r = created?.apply(this, arguments); setupGallery(this); noDefaultPreview(this); return r; };
    const executed = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (msg) {
      const r = executed?.apply(this, arguments);
      const res = { images: msg?.g2x_images || [], size: msg?.g2x_size?.[0], clean: !!msg?.g2x_clean?.[0], before: this._g2xPendingBefore || null };
      this.properties = this.properties || {};
      this.properties.g2x_last = res;
      this._g2xShow?.(res);
      this._g2xRefreshHistory?.();
      return r;
    };
    const configured = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const r = configured?.apply(this, arguments);
      setTimeout(() => { this._g2xSyncStrip?.(); this._g2xShow?.(this.properties?.g2x_last); this._g2xSyncActs?.(); this._g2xRefreshHistory?.(); this.setSize([Math.max(GAL_W, this.size[0]), this.computeSize()[1]]); }, 0);
      return r;
    };
  },
});
