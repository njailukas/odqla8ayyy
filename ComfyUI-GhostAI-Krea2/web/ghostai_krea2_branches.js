// GhostAI Krea2: your character on top, then two ways down: Prompt or ControlNet (2026-12-26, replaces the switch in the
// Scene panel). Each branch has its own words, frame and RUN. The one you used last is active: the small Branch node in
// RENDER holds that choice, and ComfyUI's own Run button and the gallery's Regenerate follow it.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { h, sectionHead, segmented, hideWidget, ghostIcon, ghostButton } from "./ghost_ui.js";
import { base, mount, textBox, boxLine, field, photoSlot, aspectPicker, loraSelect, strengthSlider, triggerGuess, SHOTS, shotOf, cleanText,
  scenePrompt, parseRef, PHONE_END, PLAIN_END, ASPECTS, SLOT_CSS } from "./ghostai_krea2_nodes.js";

const CHAR = "GhostAIKrea2Character", TEXT = "GhostAIKrea2PromptBranch", CTL = "GhostAIKrea2ControlBranch", SWITCH = "GhostAIKrea2Branch";
const CHAR_W = 2372, CHAR_H = 330, TEXT_W = 1000, CTL_W = 1320, BRANCH_H = 920;   // = build_k2_famegrid.py
const allNodes = () => { const g = app.rootGraph || app.graph; return g?._nodes || g?.nodes || []; };
const typeOf = (n) => n.comfyClass || n.type;
const find = (t) => allNodes().find((n) => typeOf(n) === t);
const widget = (n, name) => n?.widgets?.find((w) => w.name === name);
const view = (r, type) => api.apiURL(`/view?filename=${encodeURIComponent(r.filename)}&type=${r.type || type}&subfolder=${encodeURIComponent(r.subfolder || "")}`);

const CSS = String.raw`
.gxbr .gx-main{padding:20px 20px 20px; gap:20px}
.gxbr .bh{display:flex; align-items:center; gap:18px; padding:18px 20px 16px; border-bottom:1px solid var(--gx-line)}
.gxbr .bh .let{flex:none; width:54px; height:54px; border-radius:14px; display:flex; align-items:center; justify-content:center; font:750 26px/1 var(--gx-sans);
  color:var(--gx-ecto); border:1.5px solid var(--gx-line-3); background:rgba(var(--gx-w-rgb),.04)}
.gxbr .bh .tt{flex:1; min-width:0; display:flex; flex-direction:column; gap:8px}
.gxbr .bh .tt b{font:750 28px/1 var(--gx-sans); letter-spacing:-.01em; color:var(--gx-ecto)}
.gxbr .bh .tt span{font:500 14px/1.2 var(--gx-sans); color:var(--gx-dim)}
.gxbr .state{flex:none; display:flex; align-items:center; gap:9px; height:34px; padding:0 14px; border-radius:17px; border:1px solid var(--gx-line-2); color:var(--gx-faint);
  font:650 11.5px/1 var(--gx-sans); letter-spacing:.04em; transition:color .3s, border-color .3s, box-shadow .3s}
.gxbr .state i{width:8px; height:8px; border-radius:50%; background:currentColor}
.gxbr.live .state{color:#7ff0ae; border-color:rgba(127,240,174,.45); box-shadow:0 0 16px rgba(127,240,174,.16)}
/* the branch you didn't pick steps back a little; pointing at it brings it closer, so you can still work in it */
.gxbr .bh, .gxbr .gx-main{transition:opacity .35s var(--gx-ease)}
.gxbr:not(.live) :is(.bh, .gx-main){opacity:.6} .gxbr:not(.live):is(:hover, :focus-within) :is(.bh, .gx-main){opacity:.92}
.gxbr .run{height:60px; margin-top:0; font:750 15px/1 var(--gx-sans); letter-spacing:.09em; border-radius:14px}
.gxbr .run svg{width:15px; height:15px}
.gxbr textarea.gx-field{font-size:15px}
.gxbr .out{font-size:13px; height:auto; flex:1; min-height:0}
.gxbr .tpl{grid-template-columns:1fr; margin:0; gap:14px; flex:1}
.gxbr .words{display:flex; flex-direction:column; min-height:0}
.gxbr .words .tpl.closed + .out{display:block} .gxbr .words .tpl:not(.closed) + .out{display:none}
.gxbr .col{display:flex; flex-direction:column; gap:18px; min-width:0; min-height:0}

/* the character on top, with the fork below */
.gxch .gx-main{gap:18px; padding:16px 18px 18px}
.gxch .cg{flex:1; min-height:0; display:grid; grid-template-columns:minmax(0,1.2fr) minmax(0,.8fr) minmax(0,1fr); gap:36px; align-items:end}
.gxch .fork{flex:none; display:grid; grid-template-columns:982fr 1302fr; gap:52px}
.gxch .way{appearance:none; cursor:pointer; position:relative; height:84px; padding:0 24px; border-radius:16px; display:flex; align-items:center; gap:18px; text-align:left;
  color:var(--gx-dim); background:rgba(var(--gx-w-rgb),.025); border:1px solid var(--gx-line-2); transition:border-color .3s, box-shadow .35s, background .3s, color .3s, opacity .35s}
.gxch .way b{font:750 23px/1 var(--gx-sans); color:var(--gx-text)} .gxch .way span{flex:1; font:500 14px/1.3 var(--gx-sans)}
.gxch .way svg{width:30px; height:30px; flex:none; fill:none; stroke:currentColor; stroke-width:2; stroke-linecap:round; stroke-linejoin:round}
.gxch .way:not(.on){opacity:.6} .gxch .way:not(.on):hover{opacity:.9}
.gxch .way:hover{border-color:var(--gx-line-3); background:rgba(var(--gx-w-rgb),.05)}
.gxch .way.on{color:var(--gx-ecto); border-color:var(--gx-ecto-2); background:rgba(var(--gx-acc2-rgb),.09); box-shadow:var(--gx-glow-soft)}
.gxch .way.on svg{animation:gxbr-down 1.6s ease-in-out infinite}
@keyframes gxbr-down{0%,100%{transform:translateY(-4px)}50%{transform:translateY(5px)}}

/* ControlNet: photo -> pose -> your character */
.gxcn .bh .let{color:var(--gx-bg); border-color:transparent; background:var(--gx-ecto); box-shadow:var(--gx-glow-soft)}
.gxcn .bh .tt b{font-size:34px} .gxcn .bh .tt span{color:var(--gx-text)}
.gxcn .hero{flex:none; display:grid; grid-template-columns:minmax(0,1fr) 34px minmax(0,1fr) 34px minmax(0,1fr); align-items:center}
.gxcn .hero .slot{height:404px; border-radius:18px; border-color:var(--gx-line-2)}
.gxcn .hero .slot.has{border-color:var(--gx-line-3)}
.gxcn .hero .slot.drop0:hover, .gxcn .hero .slot.over{border-color:var(--gx-ecto-2); box-shadow:var(--gx-glow-soft)}
.gxcn .hero .slot.need:not(.has){border-color:var(--gx-ecto-2); border-width:2px; background:radial-gradient(60% 50% at 50% 45%, rgba(var(--gx-acc2-rgb),.12), transparent 75%), var(--gx-deep)}
.gxcn .hero .slot .ph b{font-size:20px} .gxcn .hero .slot .ph i{font-size:14px} .gxcn .hero .slot.need .ph svg{color:var(--gx-ecto)}
.gxcn .hero .slot .ph .fig svg{width:165px; height:231px; margin:0; opacity:.5}
.gxcn .hero .slot .ph .who svg{width:88px; height:88px; color:var(--gx-dim)}
.gxcn .hero .num{position:absolute; left:13px; top:13px; z-index:2; width:32px; height:32px; border-radius:50%; display:flex; align-items:center; justify-content:center;
  font:750 15px/1 var(--gx-sans); color:var(--gx-bg); background:var(--gx-ecto)}
.gxcn .hero .arr{display:flex; justify-content:center; color:var(--gx-ecto)}
.gxcn .hero .arr svg{width:24px; height:24px; fill:none; stroke:currentColor; stroke-width:2.4; stroke-linecap:round; stroke-linejoin:round; opacity:.7}
/* moves only while a ControlNet photo is being made */
.gxcn.gen .hero .arr svg{animation:gxcn-go 1.8s ease-in-out infinite}
@keyframes gxcn-go{0%,100%{transform:translateX(-4px); opacity:.45}50%{transform:translateX(4px); opacity:1}}
.gxcn .hero .res.has{cursor:zoom-in}
.gxcn .hero .slot.scan::after{content:""; position:absolute; left:0; right:0; height:90px; top:-90px; z-index:1; pointer-events:none;
  background:linear-gradient(180deg, transparent, rgba(var(--gx-acc2-rgb),.30)); border-bottom:2px solid var(--gx-ecto); animation:gxcn-scan 1.5s linear infinite}
@keyframes gxcn-scan{to{top:100%}}
.gxcn .low{flex:1; min-height:0; display:grid; grid-template-columns:minmax(0,1.1fr) minmax(0,1fr); gap:24px}
.gxcn .strength{height:40px}
`;
// the figure in the empty pose box: the same colours ControlNet's stick figures have
const FIGURE = (() => {
  const P = { n: [50, 18], k: [50, 34], ra: [36, 35], re: [24, 52], rw: [36, 66], la: [64, 35], le: [79, 46], lw: [88, 28], rh: [42, 74], rk: [35, 100], rf: [40, 128], lh: [58, 74], lk: [68, 98], lf: [62, 127] };
  const B = [["k", "ra", "#f50"], ["k", "la", "#fa0"], ["ra", "re", "#ff0"], ["re", "rw", "#af0"], ["la", "le", "#5f0"], ["le", "lw", "#0f0"], ["k", "rh", "#0f8"], ["rh", "rk", "#0fc"], ["rk", "rf", "#0ff"],
    ["k", "lh", "#0af"], ["lh", "lk", "#06f"], ["lk", "lf", "#33f"], ["k", "n", "#a3f"]];
  return `<svg viewBox="8 6 92 128" fill="none" stroke-width="3.6" stroke-linecap="round">${B.map(([a, b, c]) => `<path d="M${P[a]} L${P[b]}" stroke="${c}"/>`).join("")}${Object.values(P).map((p) => `<circle cx="${p[0]}" cy="${p[1]}" r="2.6" fill="#fff" stroke="none"/>`).join("")}</svg>`;
})();
const ARROW = '<svg viewBox="0 0 24 24"><path d="M4 12h15M13 6l6 6-6 6"/></svg>';
const DOWN = '<svg viewBox="0 0 24 24"><path d="M12 4v15M6 13l6 6 6-6"/></svg>';
const PLAY = '<svg viewBox="0 0 12 12"><path d="M2 1.2v9.6L10.6 6z"/></svg>';

// ---- which branch is active
const branchNow = () => widget(find(SWITCH), "branch")?.value || "prompt";
function drawActive() {
  const b = branchNow();
  for (const n of allNodes()) if ([CHAR, TEXT, CTL].includes(typeOf(n))) n._gxActive?.(b);
}
function activate(b) {
  const w = widget(find(SWITCH), "branch");
  if (w && w.value !== b) { w.value = b; w.callback?.(b); app.graph?.setDirtyCanvas?.(true, true); }
  drawActive();
}
// which branch each queued run used: the ControlNet panel shows its own results only, and moves only while the run being made
// right now is its own. (Not called _gxBusy: the gallery calls that on every node for every run, so this panel used to
// say "Making the photo…" during Prompt runs too.)
const runs = new Map(), ended = new Set();
let current = null;
const busy = () => find(CTL)?._gxMaking?.(current != null && runs.get(current) === "control");
if (!api.__gxBranchWrapped) {
  api.__gxBranchWrapped = true;
  const orig = api.queuePrompt.bind(api);
  api.queuePrompt = async function (number, data, ...rest) {
    const sw = Object.values(data?.output || {}).find((n) => n.class_type === SWITCH);
    const r = await orig(number, data, ...rest), id = r?.prompt_id;
    if (sw && id && !ended.has(id)) { runs.set(id, sw.inputs?.branch); busy(); }
    return r;
  };
  api.addEventListener("execution_start", ({ detail: d }) => { current = d?.prompt_id ?? null; busy(); });
  api.addEventListener("executed", ({ detail: d }) => {
    if (runs.get(d?.prompt_id) === "control" && d.output?.gx_images?.[0]) find(CTL)?._gxResult?.(d.output.gx_images[0]);
  });
  for (const ev of ["execution_success", "execution_error", "execution_interrupted"]) api.addEventListener(ev, ({ detail: d }) => {
    const id = d?.prompt_id;
    runs.delete(id); ended.add(id); if (ended.size > 50) ended.delete(ended.values().next().value);
    if (current === id) current = null;
    busy();
  });
  api.addEventListener("status", ({ detail: d }) => { if (d?.exec_info?.queue_remaining === 0) { current = null; busy(); } });   // nothing left to make
}

function start(node, cls) {
  const b = base(node, cls);
  b.root.classList.add("gxscene");
  if (!document.getElementById("gxk2-slot-css")) document.head.appendChild(h("style", { id: "gxk2-slot-css" }, SLOT_CSS));
  if (!document.getElementById("gxbr-css")) document.head.appendChild(h("style", { id: "gxbr-css" }, CSS));
  (node.widgets || []).forEach((w) => hideWidget(w));
  node.widgets_start_y = 4;
  return b;
}

// ================================================================================ your character
function setupCharacter(node) {
  const { W, setW: setRaw, root, body } = start(node, "gxch");
  const setW = (n, v) => { setRaw(n, v); for (const t of [TEXT, CTL]) find(t)?._gxLive?.(); };
  const loraW = (n) => widget(allNodes().find((x) => x.properties?.gx_char), n);
  const setLora = (n, v) => { const w = loraW(n); if (w) { w.value = v; w.callback?.(v); } app.graph?.setDirtyCanvas?.(true, true); };
  const picker = loraSelect(() => loraW("lora_name"), (f) => { follow(); setLora("lora_name", f); drawLora(); });
  const strength = strengthSlider((v) => setLora("strength_model", v));
  const trig = boxLine("", (v) => setW("trigger", v), "e.g. M1ra");
  trig.classList.add("trig"); trig.title = "Her trigger word: fills in from the LoRA you pick; you can change it";
  let last = null;
  function drawLora() {
    const cur = loraW("lora_name")?.value || "";
    if (cur !== last) {
      const before = last ? triggerGuess(last) : "", now = W("trigger")?.value || "";
      if (cur && (!now || now === before)) setW("trigger", triggerGuess(cur));
      last = cur;
    }
    trig.value = W("trigger")?.value || "";
    picker.show(cur); strength.show(loraW("strength_model")?.value ?? 1);
  }
  function follow() {   // the loader's own boxes changed by hand
    for (const n of ["lora_name", "strength_model"]) {
      const w = loraW(n);
      if (!w || w._gxFollow) continue;
      const cb = w.callback; w._gxFollow = true;
      w.callback = function () { const r = cb?.apply(this, arguments); setTimeout(drawLora, 0); return r; };
    }
  }
  const refresh = ghostButton("Refresh list", async () => { try { await app.refreshComboInNodes?.(); } catch (e) { /* older frontends */ } drawLora(); }, "small");
  const way = (b, cls, title, text) => h("button", { type: "button", class: `way ${cls}`, onclick: () => activate(b) }, h("b", {}, title), h("span", {}, text), h("i", { html: DOWN }));
  const wayA = way("prompt", "", "Prompt", "Describe the photo in your own words"), wayB = way("control", "cn", "ControlNet", "Copy the pose from any photo");
  const trigField = field("Trigger word", trig, "always in the prompt"); trigField.classList.add("key");
  body.append(h("div", { class: "gx-head" }, ghostIcon(), h("span", { class: "ttl" }, "Your character"), h("span", { class: "gx-spacer" }), refresh));
  body.append(h("div", { class: "gx-main" },
    h("div", { class: "cg" }, field("Pick her LoRA", picker.el), trigField, field("LoRA strength", strength.el, "1.00 = tested")),
    h("div", { class: "fork" }, wayA, wayB)));
  node._gxActive = (b) => { wayA.classList.toggle("on", b !== "control"); wayB.classList.toggle("on", b === "control"); };
  node._gxRefresh = () => {
    // an older workflow's photos and look words have no box any more: they'd work unseen
    for (const n of ["look", "body_words", "front", "back", "full_body"]) if (W(n)?.value) setRaw(n, "");
    follow(); drawLora(); drawActive();
  };
  const removed = node.onRemoved;
  node.onRemoved = function () { picker.close(); return removed?.apply(this, arguments); };
  mount(node, root, CHAR_W, CHAR_H);
  setTimeout(() => node._gxRefresh(), 0);
}

// ================================================================================ the two branches
function setupBranch(node, ctl) {
  const { W, setW: setRaw, root, body } = start(node, ctl ? "gxcn" : "gxpr");
  root.classList.add("gxbr");
  const me = ctl ? "control" : "prompt";
  const setW = (n, v) => { setRaw(n, v); activate(me); live(); };
  const auto = { scene: "" };
  const mark = () => { scene.classList.toggle("auto", !!auto.scene && scene.value === auto.scene); node.properties.gx_auto = { ...auto }; };

  // ---- the words
  const scene = textBox(5, "", (v) => { setW("scene", v); mark(); }, ctl ? "Leave this empty: her outfit, the place and the light are read from the photo on RUN. Or write your own."
    : "What she wears, what she does, where, the light. E.g. in her white apartment living room in a fitted black mini dress");
  scene.title = "Keep it short, like a photo caption. Only the scene: her face and body come from her LoRA. For a man, start with \"a young man\".";
  let shotNow = SHOTS[3];
  const pose = boxLine("", () => (ctl ? setW("pose", pose.value.trim()) : savePose()));
  const putEnds = () => {   // only over one of the picker's own starts and ends
    const now = (n) => String(W(n)?.value || "").trim(), end = shotNow.style || PHONE_END;
    if (SHOTS.some((s) => s.lead === now("lead"))) { setRaw("lead", shotNow.lead); lead.value = shotNow.lead; }
    if ([PHONE_END, PLAIN_END].includes(now("style"))) { setRaw("style", end); style.value = end; }
  };
  const savePose = () => { putEnds(); setW("pose", [shotNow.words, pose.value.trim()].filter(Boolean).join(", ")); };
  const drawPh = () => { pose.placeholder = ctl ? "only her expression, e.g. soft smile" : shotNow.ph; };
  const shot = segmented(SHOTS, "own",
    (v) => { shotNow = SHOTS.find((s) => s.value === v); savePose(); drawPh(); });
  const showPose = () => {
    let v = W("pose")?.value || "";
    if (ctl) {   // saved with the old picker: its words, start and end go, so the photo decides
      const was = shotOf(v).words;
      if (was) { v = v.slice(was.length).replace(/^[,\s]+/, ""); setRaw("pose", v); }
      for (const n of ["lead", "style"]) if (W(n)?.value) setRaw(n, "");
      pose.value = v; return;
    }
    shotNow = shotOf(v); shot.set(shotNow.value);
    pose.value = v.slice(shotNow.words.length).replace(/^[,\s]+/, "");
  };
  const lead = boxLine("", (v) => setW("lead", v)), style = boxLine("", (v) => setW("style", v));
  const tpl = h("div", { class: "tpl closed" }, field("Starts with", lead), field("Ends with (photo style)", style)), out = h("div", { class: "out" });
  const fold = h("button", { type: "button", class: "fold" }, "Fine-tune ▾");
  fold.addEventListener("click", () => { const c = tpl.classList.toggle("closed"); fold.textContent = c ? "Fine-tune ▾" : "Done ▴"; });
  let facts = { words: [], full: false };   // ControlNet: what the pose points say (from the server)
  function live() {
    const c = find(CHAR), v = { trigger: widget(c, "trigger")?.value, look: widget(c, "look")?.value, body_words: widget(c, "body_words")?.value };
    for (const n of ["scene", "lead", "style", "pose"]) v[n] = W(n)?.value;
    if (ctl) { v.lead = facts.full ? "candid full-length photo of" : "candid photo of"; v.style = PLAIN_END; v.pose = [...facts.words, cleanText(v.pose)].filter(Boolean).join(", "); }
    const txt = scenePrompt(v), t = String(v.trigger || "").trim(), i = t ? txt.indexOf(t) : -1, empty = !cleanText(v.scene);
    out.replaceChildren(...(i < 0 ? [txt] : [txt.slice(0, i), h("b", {}, t), txt.slice(i + t.length)]));
    if (ctl && empty) out.append(h("i", {}, "  + outfit, place and light from the photo"));
    again.style.display = ctl && !empty ? "" : "none";
  }
  node._gxLive = live;
  const words = (n) => h("div", { class: "words", style: { flex: "1" } }, sectionHead(n, "The prompt Krea gets", ctl ? null : fold), ctl ? null : tpl, out);

  const size = aspectPicker(W, (n, v) => { setW(n, v); if (ctl) readPose(); }, true, 1.5);
  const st = h("div", { class: "runst" }, "About a minute per photo. The first one after a pod start takes longer.");
  const run = h("button", { type: "button", class: "gx-btn run" }, h("span", { html: PLAY }), h("span", {}, ctl ? "RUN CONTROLNET" : "RUN PROMPT"));
  run.addEventListener("click", async () => {
    if (run.disabled) return;
    if (ctl && !W("control_photo")?.value) { st.textContent = "Drop a pose photo in box 1 first."; return; }
    activate(me);
    run.disabled = true; st.textContent = "Queued…";
    try { await app.queuePrompt(0, 1); st.textContent = "Queued. The photo shows up in the gallery when it's done."; }
    catch (e) { st.textContent = `Couldn't queue: ${e.message || e}`; }
    finally { setTimeout(() => { run.disabled = false; }, 800); }
  });
  const stateT = h("span", {}), state = h("div", { class: "state", title: "ComfyUI's own Run button and Regenerate use the active branch" }, h("i", {}), stateT);
  node._gxActive = (b) => { root.classList.toggle("live", b === me); stateT.textContent = b === me ? "Active" : "Press RUN to use"; };
  const again = h("button", { type: "button", class: "fold again", title: "Clears the box: the next RUN reads the photo" }, "Read the photo again");
  again.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); forget(true); });
  const sceneField = h("div", { class: "fld", style: { flex: "1", minHeight: "0" } }, h("span", {}, ctl ? "Outfit, place and light" : "Describe the photo", h("i", {}, ctl ? "" : "clothes, what she does, place, light"), again), scene);
  scene.style.flex = "1"; scene.style.minHeight = "0";
  // the frame picker and RUN: the same column in both branches
  const side = (n) => h("div", { class: "side" }, sectionHead(n, "Frame"), size.el, h("div", { style: { height: "4px" } }), run, st);
  const headBar = (letter, title, sub) => h("div", { class: "bh" }, h("div", { class: "let" }, letter), h("div", { class: "tt" }, h("b", {}, title), h("span", {}, sub)), state);

  // ---- ControlNet: photo -> pose -> her
  const fig = h("img", { alt: "", draggable: "false" }), figLab = h("span", { class: "lab" }, "What Krea follows");
  const figPh = h("b", {}, "The pose"), figNote = h("i", {}, "read the moment you drop a photo");
  const figEl = h("div", { class: "slot view" }, h("span", { class: "num" }, "2"), fig, h("div", { class: "ph" }, h("span", { class: "fig", html: FIGURE }), figPh, figNote), figLab);
  fig.addEventListener("error", () => { if (fig.getAttribute("src")) setFigure(""); });   // a temp file: gone after a restart
  function setFigure(f, kind) {
    figEl.classList.toggle("has", !!f);
    figLab.textContent = "What Krea follows";
    if (f) fig.src = `${api.apiURL(`/view?filename=${encodeURIComponent(f)}&type=temp`)}`; else fig.removeAttribute("src");
  }
  node._gxDepth = setFigure;
  let ask = 0;
  async function readPose() {
    const v = W("control_photo")?.value, id = ++ask;
    setFigure(""); figPh.textContent = "The pose"; figNote.textContent = "read the moment you drop a photo";
    figEl.classList.toggle("scan", !!v);
    if (!v) return;
    figPh.textContent = "Reading the pose…"; figNote.textContent = "";
    let f = null, got = { words: [], full: false };
    try { const r = await api.fetchApi(`/ghostai_krea2/pose?photo=${encodeURIComponent(v)}&size=${encodeURIComponent(W("size")?.value || "3:4")}`); if (r.ok) { const j = await r.json(); f = j.file; got = { words: j.words || [], full: !!j.full }; } } catch (e) { /* shown on RUN instead */ }
    if (id !== ask) return;
    facts = got; live();
    figEl.classList.remove("scan");
    if (f) setFigure(f, "pose");
    else { figPh.textContent = "The pose"; figNote.textContent = "shows up on RUN"; }
  }
  const resImg = h("img", { alt: "", draggable: "false" });
  const resPh = h("b", {}, "Your character"), resNote = h("i", {}, "same pose, her own face and body");
  const resEl = h("div", { class: "slot view res" }, h("span", { class: "num" }, "3"), resImg,
    h("div", { class: "ph" }, h("span", { class: "who", html: '<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="24" cy="16" r="8"/><path d="M8 43c1.500-10 8-14 16-14s14.500 4 16 14"/><path d="M38 6l1.300 3.200L42.500 10.500l-3.200 1.300L38 15l-1.300-3.200L33.500 10.500l3.200-1.300Z"/></svg>' }), resPh, resNote), h("span", { class: "lab" }, "Your character, same pose"));
  function showResult() {
    const r = node.properties.gx_result;
    resEl.classList.toggle("has", !!r);
    if (r) resImg.src = api.apiURL(`/ghostai_krea2/thumb?filename=${encodeURIComponent(r.filename)}&type=${r.type || "output"}&subfolder=${encodeURIComponent(r.subfolder || "")}&w=900`); else resImg.removeAttribute("src");
  }
  resImg.addEventListener("error", () => { if (resImg.getAttribute("src")) { resEl.classList.remove("has"); resImg.removeAttribute("src"); } });   // deleted in the gallery
  resEl.addEventListener("click", () => { const r = node.properties.gx_result; if (r && resEl.classList.contains("has")) window.open(view(r, "output"), "_blank"); });
  node._gxResult = (r) => { node.properties.gx_result = r; showResult(); };
  node._gxMaking = (on) => { root.classList.toggle("gen", on); resEl.classList.toggle("scan", on); resPh.textContent = on ? "Making the photo…" : "Your character"; };
  // words read from an old pose photo go when a new one comes in, unless most of them were changed
  function forget(all) {
    const parts = String(auto.scene || "").split(", ").filter(Boolean), now = W("scene")?.value || "";
    if (all || (parts.length && parts.filter((x) => now.includes(x)).length >= parts.length * 0.4)) { setW("scene", ""); scene.value = ""; }
    auto.scene = ""; mark(); live();
  }
  node._gxScene = (txt, photo) => {
    if (!txt || W("control_photo")?.value !== photo || cleanText(W("scene")?.value)) return;
    auto.scene = txt; setRaw("scene", txt); scene.value = txt; mark(); live();
  };
  async function fitFrame() {   // the frame closest to the photo's own shape
    const v = W("control_photo")?.value; if (!v) return;
    const im = new Image(); im.src = view(parseRef(v));
    try { await im.decode(); } catch (e) { return; }
    if (W("control_photo")?.value !== v) return;
    const own = Math.log(im.naturalWidth / im.naturalHeight), off = (a) => { const [x, y] = a.split(":").map(Number); return Math.abs(Math.log(x / y) - own); };
    const best = [...ASPECTS].sort((a, b) => off(a) - off(b))[0];
    setW("size", best); size.set(best);
  }
  const poseSlot = ctl ? photoSlot(W, setW, "control_photo", "Drop any photo", "a pose you like: Pinterest, Instagram, your own", async () => {
    forget(false); node.properties.gx_result = null; showResult(); await fitFrame(); readPose(); }) : null;

  if (ctl) {
    poseSlot.el.classList.add("need", "drop0"); poseSlot.el.prepend(h("span", { class: "num" }, "1"));
    poseSlot.el.querySelector(".lab").textContent = "The photo";
    const close = strengthSlider((v) => setW("control_strength", v));
    node._gxClose = () => close.show(Number(W("control_strength")?.value ?? 1));
    body.append(headBar("B", "ControlNet", "Drop in any photo. Your character does the same pose."));
    body.append(h("div", { class: "gx-main" }, h("div", { class: "cols" },
      h("div", { class: "left" },
        h("div", { class: "hero" }, poseSlot.el, h("div", { class: "arr", html: ARROW }), figEl, h("div", { class: "arr", html: ARROW }), resEl),
        h("div", { class: "low" },
          h("div", { class: "col" }, sceneField, field("Expression", pose, "optional")),
          h("div", { class: "col" }, field("How closely she follows the pose", close.el, "1.00 = tested"), words("01")))),
      side("02"))));
  } else {
    body.append(headBar("A", "Prompt", "Describe the photo. Everything comes from your words."));
    body.append(h("div", { class: "gx-main" }, h("div", { class: "cols" },
      h("div", { class: "left" }, h("div", {}, sectionHead("01", "How it's taken"), h("div", { class: "shot" }, shot.el)),
        h("div", { style: { flex: "1.5", minHeight: "0", display: "flex", flexDirection: "column" } }, sectionHead("02", "The photo"), sceneField),
        field("Pose and expression", pose, "optional"), words("03")),
      side("04"))));
  }
  node._gxRefresh = () => {
    Object.assign(auto, { scene: "" }, node.properties.gx_auto || {});
    scene.value = W("scene")?.value || ""; showPose(); drawPh(); lead.value = W("lead")?.value || ""; style.value = W("style")?.value || "";
    size.set(W("size")?.value || "3:4"); mark(); live(); drawActive();
    if (ctl) { poseSlot.show(); node._gxClose(); showResult(); readPose(); }
  };
  mount(node, root, ctl ? CTL_W : TEXT_W, BRANCH_H);
  setTimeout(() => node._gxRefresh(), 0);
}

const SETUP = { [CHAR]: setupCharacter, [TEXT]: (n) => setupBranch(n, false), [CTL]: (n) => setupBranch(n, true) };
app.registerExtension({
  name: "GhostAI.Krea2.Branches",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    const setup = SETUP[nodeData.name];
    if (nodeData.name === SWITCH) {   // changed by hand: the panels follow
      const made = nodeType.prototype.onNodeCreated;
      nodeType.prototype.onNodeCreated = function () {
        const r = made?.apply(this, arguments), w = widget(this, "branch"), cb = w?.callback;
        if (w) w.callback = function () { const x = cb?.apply(this, arguments); setTimeout(drawActive, 0); return x; };
        return r;
      };
      return;
    }
    if (!setup) return;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () { const r = created?.apply(this, arguments); setup(this); return r; };
    const executed = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (msg) {
      const r = executed?.apply(this, arguments);
      if (msg?.gx_depth) this._gxDepth?.(msg.gx_depth[0], msg.gx_depth[1]);
      if (msg?.gx_scene) this._gxScene?.(msg.gx_scene[0], msg.gx_scene[1]);
      return r;
    };
    const configured = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const r = configured?.apply(this, arguments);
      setTimeout(() => { this._gxRefresh?.(); this.setSize([this.size[0], this.computeSize()[1]]); }, 0);
      return r;
    };
  },
});
