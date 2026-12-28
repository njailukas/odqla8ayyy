// GhostAI Workflow: the workflow's header card (name) with a small theme dropdown. Picking a theme recolours every GhostAI
// panel (CSS variables), plus the workflow's nodes and boxed groups (by role). Saved with the workflow.
import { app } from "../../scripts/app.js";
import { h, ghostPanel, hideWidget, ghostNodeChrome, injectGhostTheme, THEMES, THEME_KEYS, applyThemeCss, recolourGraph } from "./ghost_ui.js";

const PANEL_W = 560, PANEL_H = 78;

const CSS = String.raw`
.g2xwf .wrap{flex:1; display:flex; align-items:center; gap:14px; padding:0 16px 0 14px}
.g2xwf .logo{flex:none; width:54px; height:54px; border-radius:13px; display:block; user-select:none; -webkit-user-drag:none;
  box-shadow:0 0 0 1px rgba(255,255,255,.08), 0 0 18px rgba(var(--g2x-glow-rgb),.22)}
.g2xwf .name{flex:1; min-width:0; background:transparent; border:0; border-bottom:1px solid transparent; outline:none; padding:2px 0 3px;
  font:650 24px/1.1 var(--g2x-sans); letter-spacing:-.01em; color:var(--g2x-ecto); text-shadow:0 0 16px rgba(var(--g2x-glow-rgb),.32);
  transition:border-color .25s; text-overflow:ellipsis}
.g2xwf .name:hover{border-bottom-color:var(--g2x-line)} .g2xwf .name:focus{border-bottom-color:var(--g2x-line-3)}
.g2xwf .pick{flex:none; display:flex; align-items:center; gap:8px; height:30px; padding:0 10px 0 9px; border-radius:9px; cursor:pointer;
  border:1px solid var(--g2x-line); background:transparent; color:var(--g2x-dim); font:600 9.5px/1 var(--g2x-sans); letter-spacing:.12em;
  text-transform:uppercase; transition:color .2s, border-color .2s, background .2s}
.g2xwf .pick:hover, .g2xwf .pick.open{color:var(--g2x-text); border-color:var(--g2x-line-2); background:rgba(var(--g2x-acc-rgb),.04)}
.g2xwf .pick .chev{width:9px; height:9px; transition:transform .25s var(--g2x-ease)}
.g2xwf .pick.open .chev{transform:rotate(180deg)}
.g2xwf-dot{flex:none; width:11px; height:11px; border-radius:50%}
.g2xwf-pop{position:fixed; z-index:10000; width:176px; height:auto; padding:6px; border-radius:12px; border:1px solid var(--g2x-line-3);
  background:rgba(var(--g2x-bg-rgb),.97); box-shadow:0 12px 32px rgba(0,0,0,.6), var(--g2x-glow-soft); display:flex; flex-direction:column; gap:2px;
  animation:g2x-materialize .22s var(--g2x-ease); overflow:visible}
.g2xwf-pop button{appearance:none; border:0; cursor:pointer; height:32px; padding:0 10px; border-radius:8px; display:flex; align-items:center; gap:10px;
  background:transparent; color:var(--g2x-text); font:600 11px/1 var(--g2x-sans); text-align:left; transition:background .15s}
.g2xwf-pop button:hover{background:rgba(var(--g2x-acc-rgb),.07)}
.g2xwf-pop button.on{background:rgba(var(--g2x-acc-rgb),.1)}
.g2xwf-pop button .ok{margin-left:auto; color:var(--g2x-ecto); opacity:0}
.g2xwf-pop button.on .ok{opacity:1}
`;

const dot = (k) => {
  const v = THEMES[k].vars;
  return h("span", { class: "g2xwf-dot", style: {
    background: `radial-gradient(circle at 35% 30%, ${v.ecto} 0 20%, ${v["ecto-2"]} 60%, ${v.bg} 100%)`,
    boxShadow: `0 0 8px rgba(${v["glow-rgb"]},.5)` } });
};

function setup(node) {
  injectGhostTheme();
  if (!document.getElementById("g2xwf-css")) document.head.appendChild(h("style", { id: "g2xwf-css" }, CSS));
  ghostNodeChrome(node);
  const W = (n) => node.widgets.find((x) => x.name === n);
  const setW = (n, v) => { const x = W(n); if (x) { x.value = v; x.callback?.(v); } };
  ["name", "icon", "theme"].forEach((n) => hideWidget(W(n)));

  const { root, body } = ghostPanel();
  root.classList.add("g2xwf");
  const name = h("input", { class: "name", spellcheck: "false", placeholder: "Workflow name" });
  name.addEventListener("input", () => setW("name", name.value));
  const pickDot = h("span"), pickLabel = h("span", {}, "Theme");
  const chev = h("span", { class: "chev" });
  chev.innerHTML = '<svg viewBox="0 0 10 10" width="100%" height="100%"><path d="M1.5 3.5 5 7l3.5-3.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const pick = h("button", { type: "button", class: "pick", title: "Choose a theme" }, pickDot, pickLabel, chev);
  const logo = h("img", { class: "logo", src: new URL("./krea2_logo.png", import.meta.url).href, alt: "Krea 2", draggable: "false" });
  body.append(h("div", { class: "wrap" }, logo, name, pick));

  // dropdown lives on <body> (the node panel clips its overflow); it carries the theme variables via .gx
  let pop = null;
  const close = () => { pop?.remove(); pop = null; pick.classList.remove("open"); document.removeEventListener("pointerdown", outside, true); };
  const outside = (e) => { if (pop && !pop.contains(e.target) && !pick.contains(e.target)) close(); };
  pick.addEventListener("click", (e) => {
    e.stopPropagation();
    if (pop) return close();
    const cur = W("theme").value || "ghost";
    pop = h("div", { class: "gx g2xwf-pop" }, THEME_KEYS.map((k) => {
      const b = h("button", { type: "button", class: k === cur ? "on" : "" }, dot(k), THEMES[k].label, h("span", { class: "ok" }, "✓"));
      b.addEventListener("click", (ev) => {
        ev.stopPropagation();
        setW("theme", k); applyThemeCss(k); recolourGraph(app.rootGraph || app.graph, k); refresh(); close();
      });
      return b;
    }));
    document.body.append(pop);
    const r = pick.getBoundingClientRect();
    pop.style.left = `${Math.max(8, r.right - pop.offsetWidth)}px`;
    pop.style.top = `${r.bottom + 6}px`;
    pick.classList.add("open");
    document.addEventListener("pointerdown", outside, true);
  });
  app.canvas?.canvas?.addEventListener("wheel", close, { passive: true });

  function refresh() {
    const th = W("theme").value || "ghost";
    if (document.activeElement !== name) name.value = W("name").value || "";
    pickDot.replaceChildren(dot(th));
    pickLabel.textContent = THEMES[th]?.label || "Ghost";
  }
  node.addDOMWidget("ghostai_panel", "ghostai_panel", root, { serialize: false, getMinHeight: () => PANEL_H, getMaxHeight: () => PANEL_H });
  node._g2xRefresh = refresh;
  refresh();
  node.setSize([Math.max(PANEL_W, node.size[0]), node.computeSize()[1]]);
}

// keep the open workflow in its saved theme (on load and when switching tabs)
let lastKey = null, lastGraph = null;
setInterval(() => {
  const g = app.rootGraph || app.graph;
  if (!g) return;
  const wf = (g.nodes || g._nodes || []).find((n) => n.type === "GhostAIKrea2V2Workflow");
  const key = wf?.widgets?.find((w) => w.name === "theme")?.value || "ghost";
  if (key === lastKey && g === lastGraph) return;
  lastKey = key; lastGraph = g;
  applyThemeCss(key);
  recolourGraph(g, key);
}, 700);

// readable when zoomed out (2026-12-24, the user: "visible from more afar"): ComfyUI blanks node contents and the GhostAI
// panels below a font-size threshold (default 8 px). Opening this workflow turns that off (0), once, if it is still on.
const LOD = "LiteGraph.Canvas.MinFontSizeForLOD";
async function keepDetailZoomedOut() {
  try {
    const st = app.extensionManager?.setting;
    const cur = st?.get ? st.get(LOD) : app.ui?.settings?.getSettingValue?.(LOD);
    if (cur == null || Number(cur) <= 0) return;
    if (st?.set) await st.set(LOD, 0); else app.ui?.settings?.setSettingValue?.(LOD, 0);
    if (app.canvas) { app.canvas.min_font_size_for_lod = 0; app.canvas.setDirty(true, true); }
  } catch (e) { console.warn("GhostAI: could not change the zoom detail setting", e); }
}

app.registerExtension({
  name: "GhostAI.Workflow.krea2v2",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== "GhostAIKrea2V2Workflow") return;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () { const r = created?.apply(this, arguments); setup(this); keepDetailZoomedOut(); return r; };
    const configured = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const r = configured?.apply(this, arguments);
      setTimeout(() => { this.setSize([Math.max(PANEL_W, this.size[0]), this.computeSize()[1]]); this._g2xRefresh?.(); keepDetailZoomedOut(); }, 0);
      return r;
    };
  },
});
