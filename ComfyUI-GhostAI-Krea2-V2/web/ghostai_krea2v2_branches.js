// GhostAI Krea2: your character on top, then two ways down: Prompt or ControlNet (2026-12-26, replaces the switch in the
// Scene panel). Each branch has its own words, frame and RUN. The one you used last is active: the small Branch node in
// RENDER holds that choice, and ComfyUI's own Run button and the gallery's Regenerate follow it.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { h, sectionHead, segmented, hideWidget, ghostIcon, ghostButton } from "./ghost_ui.js";
import { base, mount, textBox, boxLine, field, photoSlot, aspectPicker, loraSelect, strengthSlider, triggerGuess, SHOTS, shotOf, cleanText,
  scenePrompt, parseRef, PHONE_END, PLAIN_END, ASPECTS, MORE, SLOT_CSS } from "./ghostai_krea2v2_nodes.js";

const CHAR = "GhostAIKrea2V2Character", TEXT = "GhostAIKrea2V2PromptBranch", CTL = "GhostAIKrea2V2ControlBranch", SWITCH = "GhostAIKrea2V2Branch";
const CHAR_W = 2372, CHAR_H = 228, TEXT_W = 1000, CTL_W = 1320, BRANCH_H = 1022;   // = build_k2_famegrid.py
const allNodes = () => { const g = app.rootGraph || app.graph; return g?._nodes || g?.nodes || []; };
const typeOf = (n) => n.comfyClass || n.type;
const find = (t) => allNodes().find((n) => typeOf(n) === t);
const widget = (n, name) => n?.widgets?.find((w) => w.name === name);
const view = (r, type) => api.apiURL(`/view?filename=${encodeURIComponent(r.filename)}&type=${r.type || type}&subfolder=${encodeURIComponent(r.subfolder || "")}`);

const CSS = String.raw`
.g2xbr .g2x-main{padding:20px 20px 20px; gap:20px}
.g2xbr .bh{display:flex; align-items:center; gap:18px; padding:18px 20px 16px; border-bottom:1px solid var(--g2x-line)}
.g2xbr .bh .let{flex:none; width:54px; height:54px; border-radius:14px; display:flex; align-items:center; justify-content:center; font:750 26px/1 var(--g2x-sans);
  color:var(--g2x-ecto); border:1.5px solid var(--g2x-line-3); background:rgba(var(--g2x-w-rgb),.04)}
.g2xbr .bh .tt{flex:1; min-width:0; display:flex; flex-direction:column; gap:8px}
.g2xbr .bh .tt b{font:750 28px/1 var(--g2x-sans); letter-spacing:-.01em; color:var(--g2x-ecto)}
.g2xbr .bh .tt span{font:500 14px/1.2 var(--g2x-sans); color:var(--g2x-dim)}
.g2xbr .state{flex:none; display:flex; align-items:center; gap:9px; height:34px; padding:0 14px; border-radius:17px; border:1px solid var(--g2x-line-2); color:var(--g2x-faint);
  font:650 11.5px/1 var(--g2x-sans); letter-spacing:.04em; transition:color .3s, border-color .3s, box-shadow .3s}
.g2xbr .state i{width:8px; height:8px; border-radius:50%; background:currentColor}
.g2xbr.live .state{color:#7ff0ae; border-color:rgba(127,240,174,.45); box-shadow:0 0 16px rgba(127,240,174,.16)}
.g2xbr .run{height:60px; margin-top:0; font:750 15px/1 var(--g2x-sans); letter-spacing:.09em; border-radius:14px}
.g2xbr .run svg{width:15px; height:15px}
.g2xbr textarea.g2x-field{font-size:15px}
.g2xbr .out{font-size:13px; height:auto; flex:1; min-height:0}
.g2xbr .tpl{grid-template-columns:1fr; margin:0; gap:14px; flex:1}
.g2xbr .words{display:flex; flex-direction:column; min-height:0}
.g2xbr .words .tpl.closed + .out{display:block} .g2xbr .words .tpl:not(.closed) + .out{display:none}
.g2xbr .col{display:flex; flex-direction:column; gap:18px; min-width:0; min-height:0}

/* the character on top */
.g2xch .g2x-main{gap:18px; padding:16px 18px 18px}
.g2xch .cg{flex:1; min-height:0; display:grid; grid-template-columns:minmax(0,1.2fr) minmax(0,.8fr) minmax(0,1fr); gap:36px; align-items:end}

/* ControlNet: photo -> what Krea follows (the finished photo shows up in the gallery) */
.g2xcn .bh .let{color:var(--g2x-bg); border-color:transparent; background:var(--g2x-ecto); box-shadow:var(--g2x-glow-soft)}
.g2xcn .bh .tt b{font-size:34px} .g2xcn .bh .tt span{color:var(--g2x-text)}
.g2xcn .hero{flex:none; display:grid; grid-template-columns:minmax(0,1fr) 46px minmax(0,1fr); align-items:center}
.g2xcn .hero .slot{height:478px; border-radius:18px; border-color:var(--g2x-line-2)}
.g2xcn .hero .slot.has{border-color:var(--g2x-line-3)}
.g2xcn .hero .slot.drop0:hover, .g2xcn .hero .slot.over{border-color:var(--g2x-ecto-2); box-shadow:var(--g2x-glow-soft)}
.g2xcn .hero .slot.need:not(.has){border-color:var(--g2x-ecto-2); border-width:2px; background:radial-gradient(60% 50% at 50% 45%, rgba(var(--g2x-acc2-rgb),.12), transparent 75%), var(--g2x-deep)}
.g2xcn .hero .slot .ph b{font-size:20px} .g2xcn .hero .slot .ph i{font-size:14px} .g2xcn .hero .slot.need .ph svg{color:var(--g2x-ecto)}
.g2xcn .hero .slot .ph .pic{width:132px; height:132px; margin-bottom:12px; border-radius:34px; display:flex; align-items:center; justify-content:center; border:1px solid var(--g2x-line-3);
  background:rgba(var(--g2x-w-rgb),.05); transition:border-color .3s var(--g2x-ease), background .3s var(--g2x-ease), transform .3s var(--g2x-ease)}
.g2xcn .hero .slot .ph .pic svg{width:74px; height:74px; margin:0; fill:none; stroke:currentColor; stroke-width:3; stroke-linecap:round; stroke-linejoin:round}
.g2xcn .hero .slot .ph .pic .plus{stroke-width:4}
.g2xcn .hero .slot:is(:hover, .over) .ph .pic{border-color:var(--g2x-ecto); background:rgba(var(--g2x-w-rgb),.1); transform:translateY(-4px)}
.g2xcn .hero .slot .ph .fig svg{width:165px; height:231px; margin:0; opacity:.5}
.g2xcn .hero .num{position:absolute; left:13px; top:13px; z-index:2; width:32px; height:32px; border-radius:50%; display:flex; align-items:center; justify-content:center;
  font:750 15px/1 var(--g2x-sans); color:var(--g2x-bg); background:var(--g2x-ecto)}
.g2xcn .hero .arr{display:flex; justify-content:center; color:var(--g2x-ecto)}
.g2xcn .hero .arr svg{width:24px; height:24px; fill:none; stroke:currentColor; stroke-width:2.4; stroke-linecap:round; stroke-linejoin:round; opacity:.7}
/* moves only while a ControlNet photo is being made */
.g2xcn.gen .hero .arr svg{animation:g2xcn-go 1.8s ease-in-out infinite}
@keyframes g2xcn-go{0%,100%{transform:translateX(-4px); opacity:.45}50%{transform:translateX(4px); opacity:1}}
.g2xcn .hero .slot.scan::after{content:""; position:absolute; left:0; right:0; height:90px; top:-90px; z-index:1; pointer-events:none;
  background:linear-gradient(180deg, transparent, rgba(var(--g2x-acc2-rgb),.30)); border-bottom:2px solid var(--g2x-ecto); animation:g2xcn-scan 1.5s linear infinite}
@keyframes g2xcn-scan{to{top:100%}}
.g2xcn .low{flex:1; min-height:0; display:grid; grid-template-columns:minmax(0,1.1fr) minmax(0,1fr); gap:24px}
.g2xcn .strength{height:40px}
`;
// the figure in the empty pose box: the same colours ControlNet's stick figures have
const FIGURE = (() => {
  const P = { n: [50, 18], k: [50, 34], ra: [36, 35], re: [24, 52], rw: [36, 66], la: [64, 35], le: [79, 46], lw: [88, 28], rh: [42, 74], rk: [35, 100], rf: [40, 128], lh: [58, 74], lk: [68, 98], lf: [62, 127] };
  const B = [["k", "ra", "#f50"], ["k", "la", "#fa0"], ["ra", "re", "#ff0"], ["re", "rw", "#af0"], ["la", "le", "#5f0"], ["le", "lw", "#0f0"], ["k", "rh", "#0f8"], ["rh", "rk", "#0fc"], ["rk", "rf", "#0ff"],
    ["k", "lh", "#0af"], ["lh", "lk", "#06f"], ["lk", "lf", "#33f"], ["k", "n", "#a3f"]];
  return `<svg viewBox="8 6 92 128" fill="none" stroke-width="3.6" stroke-linecap="round">${B.map(([a, b, c]) => `<path d="M${P[a]} L${P[b]}" stroke="${c}"/>`).join("")}${Object.values(P).map((p) => `<circle cx="${p[0]}" cy="${p[1]}" r="2.6" fill="#fff" stroke="none"/>`).join("")}</svg>`;
})();
const ARROW = '<svg viewBox="0 0 24 24"><path d="M4 12h15M13 6l6 6-6 6"/></svg>';
// a picture with a plus: "put a photo here"
const PHOTO = '<svg viewBox="0 0 64 64"><path d="M37 10H15a7 7 0 0 0-7 7v30a7 7 0 0 0 7 7h32a7 7 0 0 0 7-7V27"/><circle cx="21.500" cy="23.500" r="4.500"/><path d="M8.500 46 21 34.500a4 4 0 0 1 5.400 0L46.500 53.500M35 42.500l5.200-5a4 4 0 0 1 5.500 0L54 45.500"/><path class="plus" d="M52 4.500v15M44.500 12h15"/></svg>';
const PLAY = '<svg viewBox="0 0 12 12"><path d="M2 1.2v9.6L10.6 6z"/></svg>';

// ---- which branch is active
const branchNow = () => widget(find(SWITCH), "branch")?.value || "prompt";
function drawActive() {
  const b = branchNow();
  for (const n of allNodes()) if ([TEXT, CTL].includes(typeOf(n))) n._g2xActive?.(b);
}
function activate(b) {
  const w = widget(find(SWITCH), "branch");
  if (w && w.value !== b) { w.value = b; w.callback?.(b); app.graph?.setDirtyCanvas?.(true, true); }
  drawActive();
}
// which branch each queued run used: the ControlNet panel moves only while the run being made right now is its own. (Not called _g2xBusy: the gallery calls that on every node for every run, so this panel used to
// say "Making the photo…" during Prompt runs too.)
const runs = new Map(), ended = new Set();
let current = null;
const busy = () => find(CTL)?._g2xMaking?.(current != null && runs.get(current) === "control");
if (!api.__g2xBranchWrapped) {
  api.__g2xBranchWrapped = true;
  const orig = api.queuePrompt.bind(api);
  api.queuePrompt = async function (number, data, ...rest) {
    const sw = Object.values(data?.output || {}).find((n) => n.class_type === SWITCH);
    const r = await orig(number, data, ...rest), id = r?.prompt_id;
    if (sw && id && !ended.has(id)) { runs.set(id, sw.inputs?.branch); busy(); }
    return r;
  };
  api.addEventListener("execution_start", ({ detail: d }) => { current = d?.prompt_id ?? null; busy(); });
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
  b.root.classList.add("g2xscene");
  if (!document.getElementById("g2xk2-slot-css")) document.head.appendChild(h("style", { id: "g2xk2-slot-css" }, SLOT_CSS));
  if (!document.getElementById("g2xbr-css")) document.head.appendChild(h("style", { id: "g2xbr-css" }, CSS));
  (node.widgets || []).forEach((w) => hideWidget(w));
  node.widgets_start_y = 4;
  return b;
}

// ================================================================================ your character
function setupCharacter(node) {
  const { W, setW: setRaw, root, body } = start(node, "g2xch");
  const setW = (n, v) => { setRaw(n, v); for (const t of [TEXT, CTL]) find(t)?._g2xLive?.(); };
  const loraW = (n) => widget(allNodes().find((x) => x.properties?.g2x_char), n);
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
      if (!w || w._g2xFollow) continue;
      const cb = w.callback; w._g2xFollow = true;
      w.callback = function () { const r = cb?.apply(this, arguments); setTimeout(drawLora, 0); return r; };
    }
  }
  const refresh = ghostButton("Refresh list", async () => { try { await app.refreshComboInNodes?.(); } catch (e) { /* older frontends */ } drawLora(); }, "small");
  const trigField = field("Trigger word", trig, "always in the prompt"); trigField.classList.add("key");
  body.append(h("div", { class: "g2x-head" }, ghostIcon(), h("span", { class: "ttl" }, "Your character"), h("span", { class: "g2x-spacer" }), refresh));
  body.append(h("div", { class: "g2x-main" },
    h("div", { class: "cg" }, field("Pick her LoRA", picker.el), trigField, field("LoRA strength", strength.el, "1.00 = tested"))));
  node._g2xRefresh = () => {
    // an older workflow's photos and look words have no box any more: they'd work unseen
    for (const n of ["look", "body_words", "front", "back", "full_body"]) if (W(n)?.value) setRaw(n, "");
    follow(); drawLora(); drawActive();
  };
  const removed = node.onRemoved;
  node.onRemoved = function () { picker.close(); return removed?.apply(this, arguments); };
  mount(node, root, CHAR_W, CHAR_H);
  setTimeout(() => node._g2xRefresh(), 0);
}

// ================================================================================ the two branches
function setupBranch(node, ctl) {
  const { W, setW: setRaw, root, body } = start(node, ctl ? "g2xcn" : "g2xpr");
  root.classList.add("g2xbr");
  const me = ctl ? "control" : "prompt";
  const setW = (n, v) => { setRaw(n, v); activate(me); live(); };
  const auto = { scene: "" };
  const mark = () => { scene.classList.toggle("auto", !!auto.scene && scene.value === auto.scene); node.properties.g2x_auto = { ...auto }; };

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
  node._g2xLive = live;
  const words = (n) => h("div", { class: "words", style: { flex: "1" } }, sectionHead(n, "The prompt Krea gets", ctl ? null : fold), ctl ? null : tpl, out);

  const size = aspectPicker(W, (n, v) => { setW(n, v); if (ctl) readPose(); }, true, 1.5);
  const st = h("div", { class: "runst" }, "About a minute per photo. The first one after a pod start takes longer.");
  const run = h("button", { type: "button", class: "g2x-btn run" }, h("span", { html: PLAY }), h("span", {}, ctl ? "RUN CONTROLNET" : "RUN PROMPT"));
  run.addEventListener("click", async () => {
    if (run.disabled) return;
    if (ctl && !W("control_photo")?.value) { st.textContent = "Drop a pose photo in box 1 first."; return; }
    const lora = allNodes().find((x) => x.properties?.g2x_char);
    if (lora && !widget(lora, "lora_name")?.value) { st.textContent = "Pick her LoRA first, in Your character at the top."; return; }
    activate(me);
    run.disabled = true; st.textContent = "Queued…";
    try { await app.queuePrompt(0, 1); st.textContent = "Queued. The photo shows up in the gallery when it's done."; }
    catch (e) { st.textContent = `Couldn't queue: ${e.message || e}`; }
    finally { setTimeout(() => { run.disabled = false; }, 800); }
  });
  const stateT = h("span", {}), state = h("div", { class: "state", title: "ComfyUI's own Run button and Regenerate use the active branch" }, h("i", {}), stateT);
  node._g2xActive = (b) => { root.classList.toggle("live", b === me); stateT.textContent = b === me ? "Active" : "Press RUN to use"; };
  const again = h("button", { type: "button", class: "fold again", title: "Clears the box: the next RUN reads the photo" }, "Read the photo again");
  again.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); forget(true); });
  const sceneField = h("div", { class: "fld", style: { flex: "1", minHeight: "0" } }, h("span", {}, ctl ? "Outfit, place and light" : "Describe the photo", h("i", {}, ctl ? "" : "clothes, what she does, place, light"), again), scene);
  scene.style.flex = "1"; scene.style.minHeight = "0";
  // the frame picker and RUN: the same column in both branches
  const side = (n) => h("div", { class: "side" }, sectionHead(n, "Frame"), size.el, h("div", { style: { height: "4px" } }), run, st);
  const headBar = (letter, title, sub) => h("div", { class: "bh" }, h("div", { class: "let" }, letter), h("div", { class: "tt" }, h("b", {}, title), h("span", {}, sub)), state);

  // ---- ControlNet: photo -> what Krea follows
  const fig = h("img", { alt: "", draggable: "false" }), figLab = h("span", { class: "lab" }, "What Krea follows");
  const figPh = h("b", {}, "The pose"), figNote = h("i", {}, "read the moment you drop a photo");
  const figEl = h("div", { class: "slot view" }, h("span", { class: "num" }, "2"), fig, h("div", { class: "ph" }, h("span", { class: "fig", html: FIGURE }), figPh, figNote), figLab);
  fig.addEventListener("error", () => { if (fig.getAttribute("src")) setFigure(""); });   // a temp file: gone after a restart
  function setFigure(f, kind) {
    figEl.classList.toggle("has", !!f);
    figLab.textContent = "What Krea follows";
    figPh.textContent = kind === "none" ? "No pose found" : "The pose"; figNote.textContent = kind === "none" ? "this photo is followed by its words only" : "read the moment you drop a photo";
    if (f) fig.src = `${api.apiURL(`/view?filename=${encodeURIComponent(f)}&type=temp`)}`; else fig.removeAttribute("src");
  }
  node._g2xDepth = setFigure;
  let ask = 0;
  async function readPose() {
    const v = W("control_photo")?.value, id = ++ask;
    setFigure(""); figPh.textContent = "The pose"; figNote.textContent = "read the moment you drop a photo";
    figEl.classList.toggle("scan", !!v);
    if (!v) return;
    figPh.textContent = "Reading the pose…"; figNote.textContent = "";
    let f = null, got = { words: [], full: false }, read = false;
    try { const r = await api.fetchApi(`/ghostai_krea2v2/pose?photo=${encodeURIComponent(v)}&size=${encodeURIComponent(W("size")?.value || "3:4")}`); if (r.ok) { const j = await r.json(); read = true; f = j.file; got = { words: j.words || [], full: !!j.full }; } } catch (e) { /* shown on RUN instead */ }
    if (id !== ask) return;
    facts = got; live();
    figEl.classList.remove("scan");
    if (f) setFigure(f, "pose");
    else if (read) setFigure("", "none");
    else { figPh.textContent = "The pose"; figNote.textContent = "shows up on RUN"; }
  }
  node._g2xMaking = (on) => { root.classList.toggle("gen", on); figEl.classList.toggle("scan", on); };
  // words read from an old pose photo go when a new one comes in, unless most of them were changed
  function forget(all) {
    const parts = String(auto.scene || "").split(", ").filter(Boolean), now = W("scene")?.value || "";
    if (all || (parts.length && parts.filter((x) => now.includes(x)).length >= parts.length * 0.4)) { setW("scene", ""); scene.value = ""; }
    auto.scene = ""; mark(); live();
  }
  node._g2xScene = (txt, photo) => {
    if (!txt || W("control_photo")?.value !== photo || cleanText(W("scene")?.value)) return;
    auto.scene = txt; setRaw("scene", txt); scene.value = txt; mark(); live();
  };
  async function fitFrame() {   // the frame closest to the photo's own shape, wide ones too: a frame of another shape cuts her off (12-28)
    const v = W("control_photo")?.value; if (!v) return;
    const im = new Image(); im.src = view(parseRef(v));
    try { await im.decode(); } catch (e) { return; }
    if (W("control_photo")?.value !== v) return;
    const own = Math.log(im.naturalWidth / im.naturalHeight), off = (a) => { const [x, y] = a.split(":").map(Number); return Math.abs(Math.log(x / y) - own); };
    const best = [...ASPECTS, ...MORE].sort((a, b) => off(a) - off(b))[0];
    setW("size", best); size.set(best);
  }
  const poseSlot = ctl ? photoSlot(W, setW, "control_photo", "Drop any photo", "a pose you like: Pinterest, Instagram, your own", async () => {
    forget(false); await fitFrame(); readPose(); }) : null;

  if (ctl) {
    poseSlot.el.querySelector(".ph > span").replaceWith(h("span", { class: "pic", html: PHOTO }));
    poseSlot.el.classList.add("need", "drop0"); poseSlot.el.prepend(h("span", { class: "num" }, "1"));
    poseSlot.el.querySelector(".lab").textContent = "The photo";
    const close = strengthSlider((v) => setW("control_strength", v));
    node._g2xClose = () => close.show(Number(W("control_strength")?.value ?? 1));
    body.append(headBar("B", "ControlNet", "Drop in any photo. Your character does the same pose."));
    body.append(h("div", { class: "g2x-main" }, h("div", { class: "cols" },
      h("div", { class: "left" },
        h("div", { class: "hero" }, poseSlot.el, h("div", { class: "arr", html: ARROW }), figEl),
        h("div", { class: "low" },
          h("div", { class: "col" }, sceneField, field("Expression", pose, "optional")),
          h("div", { class: "col" }, field("How closely she follows the pose", close.el, "1.00 = tested"), words("01")))),
      side("02"))));
  } else {
    body.append(headBar("A", "Prompt", "Describe the photo. Everything comes from your words."));
    body.append(h("div", { class: "g2x-main" }, h("div", { class: "cols" },
      h("div", { class: "left" }, h("div", {}, sectionHead("01", "How it's taken"), h("div", { class: "shot" }, shot.el)),
        h("div", { style: { flex: "1.5", minHeight: "0", display: "flex", flexDirection: "column" } }, sectionHead("02", "The photo"), sceneField),
        field("Pose and expression", pose, "optional"), words("03")),
      side("04"))));
  }
  node._g2xRefresh = () => {
    Object.assign(auto, { scene: "" }, node.properties.g2x_auto || {});
    scene.value = W("scene")?.value || ""; showPose(); drawPh(); lead.value = W("lead")?.value || ""; style.value = W("style")?.value || "";
    size.set(W("size")?.value || "3:4"); mark(); live(); drawActive();
    if (ctl) { poseSlot.show(); node._g2xClose(); readPose(); }
  };
  mount(node, root, ctl ? CTL_W : TEXT_W, BRANCH_H);
  setTimeout(() => node._g2xRefresh(), 0);
}

const SETUP = { [CHAR]: setupCharacter, [TEXT]: (n) => setupBranch(n, false), [CTL]: (n) => setupBranch(n, true) };
app.registerExtension({
  name: "GhostAI.Krea2V2.Branches",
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
      if (msg?.g2x_depth) this._g2xDepth?.(msg.g2x_depth[0], msg.g2x_depth[1]);
      if (msg?.g2x_scene) this._g2xScene?.(msg.g2x_scene[0], msg.g2x_scene[1]);
      return r;
    };
    const configured = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const r = configured?.apply(this, arguments);
      setTimeout(() => { this._g2xRefresh?.(); this.setSize([this.size[0], this.computeSize()[1]]); }, 0);
      return r;
    };
  },
});
