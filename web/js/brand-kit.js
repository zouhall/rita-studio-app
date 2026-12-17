/* RITA STUDIO · Brand Kit, Products and the in-browser Typography & Logo Overlay Studio.
   Self-contained: injects its own scoped styles and mounts into Ads Studio, Marketing Studio and the main studio.
   Public API: ritaOpenBrandKit(), ritaGetActiveBrand(), ritaApplyBrandToPrompt(textarea), ritaOpenOverlayStudio(url, opts). */
(() => {
  "use strict";
  if (window.ritaOpenBrandKit) return;

  const API = "/studio/api/brands";
  const FONTS = ["Unbounded", "Golos Text", "Playfair Display", "Inter", "JetBrains Mono", "Space Grotesk"];
  const COLORS = [["primary_color", "Primary"], ["secondary_color", "Secondary"], ["accent_color", "Accent"], ["bg_color", "Background"]];
  const PROMPT_IDS = ["stPrompt", "adsBrief", "mkBrief"];
  const BLANK = {
    name: "", tagline: "", primary_color: "#D92B7A", secondary_color: "#24112F", accent_color: "#F4A935",
    bg_color: "#FAF8F6", display_font: "Unbounded", body_font: "Golos Text", tone: "", guidelines: "",
    logo_key: null, logo_url_external: null, logo_url: null,
  };
  const SAMPLE = {
    ...BLANK, name: "RITA STUDIO", tagline: "Editorial AI studio for fashion & beauty",
    logo_url_external: "/assets/brand/logo.png", logo_url: "/assets/brand/logo.png",
    tone: "Editorial fashion: confident, warm, a little playful. Magazine-cover polish, never generic stock.",
    guidelines: "Soft directional studio light, rich magenta and deep aubergine accents on warm off-white. " +
      "Generous negative space, tactile fabrics, film-like grain. Models styled with intent; no clutter, no clip-art.",
  };
  const LAYOUTS = {
    "editorial-bottom": { label: "Editorial Bottom", align: "left", anchor: "bottom", maxW: 0.84, hl: 8.6, sub: 3.4, eb: 2.3, cta: 3.0, pad: 6, scrim: "bottom" },
    "hero-center": { label: "Hero Center", align: "center", anchor: "center", maxW: 0.82, hl: 10, sub: 3.6, eb: 2.4, cta: 3.2, pad: 6, scrim: "full" },
    "top-banner": { label: "Top Banner", align: "left", anchor: "top", maxW: 0.84, hl: 7.6, sub: 3.2, eb: 2.2, cta: 2.8, pad: 6, scrim: "top" },
    "minimal-corner": { label: "Minimal Corner", align: "left", anchor: "bottom", maxW: 0.5, hl: 5.2, sub: 2.6, eb: 1.9, cta: 2.4, pad: 5, scrim: "corner" },
  };
  const THEMES = { brand: "Brand palette", light: "High-contrast light", dark: "High-contrast dark" };
  const CORNERS = { "top-left": "Top left", "top-right": "Top right", "bottom-left": "Bottom left", "bottom-right": "Bottom right" };
  const MAX_CANVAS_SIDE = 8192;

  const S = { brands: [], activeId: null, loading: null, open: false, tab: "identity", editingId: null, draft: null, productId: null, lastField: null };

  const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const el = (html) => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstElementChild; };
  const byId = (id) => document.getElementById(id);
  const icon = {
    palette: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3a9 9 0 1 0 0 18c1.1 0 1.7-.8 1.7-1.6 0-.5-.2-.9-.5-1.2-.3-.3-.5-.7-.5-1.2 0-.9.7-1.6 1.6-1.6H16a5 5 0 0 0 5-5C21 6.4 17 3 12 3Z"/><circle cx="7.5" cy="11" r="1.2"/><circle cx="10" cy="7" r="1.2"/><circle cx="14.5" cy="7" r="1.2"/></svg>',
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>',
    type: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7V5h16v2M9 19h6M12 5v14"/></svg>',
    upload: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 16V4m0 0-4 4m4-4 4 4M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/></svg>',
  };

  /* ---------------------------------------------------------------- styles */

  function injectStyle() {
    if (byId("rbkStyle")) return;
    const css = `
.rbk-trigger{display:inline-flex;align-items:center;gap:7px;cursor:pointer;font:inherit;white-space:nowrap;max-width:100%}
.rbk-trigger svg{width:17px;height:17px;flex:none}
.rbk-trigger .rbk-dot{width:10px;height:10px;border-radius:50%;flex:none;box-shadow:0 0 0 2px var(--surface,#1b0f24),0 0 0 3px var(--border,#402a4d)}
.rbk-trigger .rbk-name{max-width:120px;overflow:hidden;text-overflow:ellipsis;font-size:.86em;opacity:.8}
.rbk-top{height:36px;padding:0 12px;border-radius:999px;border:1px solid var(--border,#402a4d);background:var(--surface,#1b0f24);color:var(--text,#fffdfd);font-size:13px;font-weight:600}
.rbk-top:hover{border-color:var(--accent,#f21d80)}
@media (max-width:720px){.rbk-trigger .rbk-lbl,.rbk-trigger .rbk-name{display:none}.rbk-top{width:36px;padding:0;justify-content:center;gap:0}.rbk-top .rbk-dot{position:absolute;right:6px;bottom:6px;width:8px;height:8px}.rbk-top{position:relative}}

.rbk-lock{overflow:hidden!important}
.rbk-scrim{position:fixed;inset:0;background:var(--scrim,rgb(14 10 18/74%));z-index:10000;opacity:0;pointer-events:none;transition:opacity .2s ease}
.rbk-scrim.on{opacity:1;pointer-events:auto}
.rbk-drawer{position:fixed;top:0;right:0;bottom:0;width:min(500px,100vw);z-index:10001;background:var(--bg,#120919);color:var(--text,#fffdfd);
  border-left:1px solid var(--border,#402a4d);display:flex;flex-direction:column;transform:translateX(100%);visibility:hidden;transition:transform .26s cubic-bezier(.2,.8,.2,1),visibility 0s linear .26s;
  font-family:var(--font-ui,"Golos Text",system-ui,sans-serif);box-shadow:var(--shadow-lg,0 12px 36px -12px #000)}
.rbk-drawer.on{transform:none;visibility:visible;transition:transform .26s cubic-bezier(.2,.8,.2,1)}
@media (prefers-reduced-motion:reduce){.rbk-drawer,.rbk-scrim{transition:none}}
.rbk-drawer *{box-sizing:border-box}
.rbk-head{display:flex;align-items:center;gap:10px;padding:16px 18px 12px}
.rbk-head h2{margin:0;font:600 18px/1.2 var(--font-display,"Unbounded",sans-serif);letter-spacing:-.01em;flex:1;min-width:0}
.rbk-x{width:36px;height:36px;border-radius:50%;border:1px solid var(--border,#402a4d);background:var(--surface,#1b0f24);color:inherit;display:grid;place-items:center;cursor:pointer;flex:none}
.rbk-x svg{width:16px;height:16px}
.rbk-switch{display:flex;gap:8px;overflow-x:auto;padding:0 18px 12px;scrollbar-width:thin}
.rbk-chip{display:inline-flex;align-items:center;gap:7px;flex:none;height:34px;padding:0 12px;border-radius:999px;border:1px solid var(--border,#402a4d);
  background:var(--surface,#1b0f24);color:var(--text,#fffdfd);font:500 13px/1 inherit;font-family:inherit;cursor:pointer;max-width:220px}
.rbk-chip span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rbk-chip.sel{border-color:var(--accent,#f21d80);box-shadow:0 0 0 1px var(--accent,#f21d80) inset}
.rbk-chip i{width:10px;height:10px;border-radius:50%;flex:none}
.rbk-chip em{font-style:normal;font-size:10.5px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--accent,#f21d80)}
.rbk-chip.ghost{border-style:dashed;color:var(--text-muted,#c6b7ce)}
.rbk-tabs{display:flex;gap:4px;margin:0 18px;padding:4px;border-radius:999px;background:var(--surface-2,#241630);border:1px solid var(--border,#402a4d)}
.rbk-tabs button{flex:1;height:32px;border:0;border-radius:999px;background:transparent;color:var(--text-muted,#c6b7ce);font:600 13px/1 inherit;font-family:inherit;cursor:pointer}
.rbk-tabs button[aria-selected="true"]{background:var(--accent,#f21d80);color:var(--accent-fg,#fff)}
.rbk-body{flex:1;overflow-y:auto;padding:16px 18px 20px;display:flex;flex-direction:column;gap:14px;overscroll-behavior:contain}
.rbk-body>*,.rbo-ctl>*{flex-shrink:0}
.rbk-preview{border-radius:16px;padding:16px;display:flex;gap:14px;align-items:center;border:1px solid var(--border,#402a4d);min-height:92px}
.rbk-preview .lg{width:64px;height:64px;border-radius:12px;display:grid;place-items:center;flex:none;overflow:hidden;background:rgba(255,255,255,.08)}
.rbk-preview .lg img{max-width:100%;max-height:100%;object-fit:contain}
.rbk-preview .tx{min-width:0;flex:1}
.rbk-preview b{display:block;font-size:19px;line-height:1.15;overflow-wrap:anywhere}
.rbk-preview small{display:block;margin-top:4px;font-size:13px;opacity:.85;overflow-wrap:anywhere}
.rbk-preview .sw{display:flex;gap:5px;margin-top:9px}
.rbk-preview .sw i{width:20px;height:20px;border-radius:6px;border:1px solid rgba(127,127,127,.35)}
.rbk-f{display:flex;flex-direction:column;gap:6px;min-width:0}
.rbk-f>label,.rbk-lab{font-size:12px;font-weight:600;letter-spacing:.02em;color:var(--text-muted,#c6b7ce)}
.rbk-in{width:100%;min-width:0;height:40px;padding:0 12px;border-radius:12px;border:1px solid var(--border,#402a4d);background:var(--surface,#1b0f24);color:var(--text,#fffdfd);font:14px/1.3 inherit;font-family:inherit}
textarea.rbk-in{height:auto;min-height:76px;padding:10px 12px;resize:vertical}
.rbk-in:focus-visible,.rbk-btn:focus-visible,.rbk-chip:focus-visible,.rbk-x:focus-visible,.rbk-tabs button:focus-visible,.rbo-seg button:focus-visible{outline:2px solid var(--accent,#f21d80);outline-offset:2px}
.rbk-grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.rbk-colors{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
.rbk-color{display:flex;flex-direction:column;gap:6px;align-items:stretch;min-width:0}
.rbk-color input[type=color]{width:100%;height:44px;border-radius:12px;border:1px solid var(--border,#402a4d);background:none;padding:3px;cursor:pointer}
.rbk-color input[type=text]{height:30px;font:12px var(--font-mono,"JetBrains Mono",monospace);padding:0 6px;text-transform:uppercase;text-align:center}
.rbk-color span{font-size:11px;color:var(--text-muted,#c6b7ce);text-align:center}
.rbk-sample{font-size:15px;color:var(--text-muted,#c6b7ce);overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.rbk-logo{display:flex;gap:12px;align-items:center}
.rbk-logo .box{width:72px;height:72px;border-radius:14px;border:1px dashed var(--border,#402a4d);display:grid;place-items:center;overflow:hidden;flex:none;background:var(--surface,#1b0f24);color:var(--text-muted,#c6b7ce);font-size:11px}
.rbk-logo .box img{max-width:100%;max-height:100%;object-fit:contain}
.rbk-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.rbk-btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;height:38px;padding:0 14px;border-radius:999px;border:1px solid var(--border,#402a4d);
  background:var(--surface,#1b0f24);color:var(--text,#fffdfd);font:600 13px/1 inherit;font-family:inherit;cursor:pointer;white-space:nowrap}
.rbk-btn svg{width:16px;height:16px}
.rbk-btn:disabled{opacity:.5;cursor:default}
.rbk-btn.pri{background:var(--accent,#f21d80);border-color:var(--accent,#f21d80);color:var(--accent-fg,#fff)}
.rbk-btn.inv{background:var(--contrast-bg,#faf6f8);border-color:var(--contrast-bg,#faf6f8);color:var(--contrast-fg,#24112f)}
.rbk-btn.danger{color:var(--danger,#ff8492)}
.rbk-btn.sm{height:30px;padding:0 10px;font-size:12px}
.rbk-foot{border-top:1px solid var(--border,#402a4d);padding:12px 18px calc(12px + env(safe-area-inset-bottom));display:flex;flex-direction:column;gap:8px;background:var(--bg,#120919)}
.rbk-foot .rbk-row{justify-content:space-between}
.rbk-foot .grow{flex:1}
.rbk-foot [data-act=apply],.rbk-foot [data-act=overlay]{flex:1 1 auto}
.rbk-err{color:var(--danger,#ff8492);font-size:12.5px;min-height:0}
.rbk-err:empty{display:none}
.rbk-note{font-size:12.5px;color:var(--text-muted,#c6b7ce);line-height:1.45}
.rbk-empty{padding:22px;border:1px dashed var(--border,#402a4d);border-radius:14px;text-align:center;color:var(--text-muted,#c6b7ce);font-size:13px}
.rbk-prods{display:flex;flex-direction:column;gap:8px}
.rbk-prod{display:flex;gap:12px;align-items:center;padding:10px;border-radius:14px;border:1px solid var(--border,#402a4d);background:var(--surface,#1b0f24)}
.rbk-prod.sel{border-color:var(--accent,#f21d80)}
.rbk-prod .th{width:56px;height:56px;border-radius:10px;overflow:hidden;flex:none;background:var(--surface-2,#241630);display:grid;place-items:center;color:var(--text-muted,#c6b7ce)}
.rbk-prod .th img{width:100%;height:100%;object-fit:cover}
.rbk-prod .tx{flex:1;min-width:0;font-size:13px}
.rbk-prod .tx b{display:block;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rbk-prod .tx span{display:block;color:var(--text-muted,#c6b7ce);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rbk-prod .ac{display:flex;flex-direction:column;gap:6px;flex:none}
.rbk-card{border:1px solid var(--border,#402a4d);border-radius:16px;padding:14px;display:flex;flex-direction:column;gap:12px;background:var(--surface-2,#241630)}
.rbk-card h3{margin:0;font-size:14px}
.rbk-thumbs{display:flex;gap:6px;flex-wrap:wrap}
.rbk-thumbs img,.rbk-thumbs button{width:52px;height:52px;border-radius:10px;object-fit:cover;border:1px solid var(--border,#402a4d)}
.rbk-thumbs button{background:var(--surface,#1b0f24);color:var(--text-muted,#c6b7ce);font-size:20px;cursor:pointer}
@media (max-width:560px){
  .rbk-drawer{width:100vw;border-left:0}
  .rbk-in,.rbo-ctl .rbk-in{font-size:16px}
  .rbk-colors{grid-template-columns:repeat(2,minmax(0,1fr))}
  .rbk-grid2{grid-template-columns:1fr}
}
.rbk-toast{position:fixed;left:50%;bottom:24px;transform:translate(-50%,20px);z-index:10010;max-width:calc(100vw - 32px);padding:11px 16px;border-radius:14px;
  background:var(--contrast-bg,#faf6f8);color:var(--contrast-fg,#24112f);font:600 13px/1.35 var(--font-ui,"Golos Text",sans-serif);box-shadow:var(--shadow-lg,0 8px 24px #0006);
  opacity:0;pointer-events:none;transition:opacity .2s,transform .2s}
.rbk-toast.on{opacity:1;transform:translate(-50%,0)}

.rbo-hook{position:absolute;left:8px;bottom:8px;z-index:3;display:inline-flex;align-items:center;gap:5px;height:28px;padding:0 10px;border-radius:999px;border:0;
  background:rgb(20 10 26/72%);color:#fff;font:600 11.5px/1 var(--font-ui,"Golos Text",sans-serif);cursor:pointer;backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}
.rbo-hook svg{width:14px;height:14px}
.rbo-hook:hover{background:var(--accent,#f21d80)}
.rbo{position:fixed;inset:0;z-index:10002;background:var(--bg,#120919);color:var(--text,#fffdfd);display:flex;flex-direction:column;font-family:var(--font-ui,"Golos Text",system-ui,sans-serif)}
.rbo *{box-sizing:border-box}
.rbo-head{display:flex;align-items:center;gap:12px;padding:12px 16px;border-bottom:1px solid var(--border,#402a4d)}
.rbo-head .t{flex:1;min-width:0}
.rbo-head h2{margin:0;font:600 17px/1.2 var(--font-display,"Unbounded",sans-serif)}
.rbo-head p{margin:2px 0 0;font-size:12.5px;color:var(--text-muted,#c6b7ce);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rbo-main{flex:1;min-height:0;display:grid;grid-template-columns:minmax(0,1fr) 360px}
.rbo-stage{min-width:0;min-height:0;display:flex;flex-direction:column;gap:10px;padding:16px;background:var(--surface-2,#241630)}
.rbo-canvaswrap{flex:1;min-height:0;display:flex;align-items:center;justify-content:center;position:relative}
.rbo-canvaswrap canvas{max-width:100%;max-height:100%;border-radius:10px;box-shadow:0 10px 40px -10px rgba(0,0,0,.55);background:repeating-conic-gradient(#8883 0 25%,#0000 0 50%) 0 0/18px 18px}
.rbo-drop{width:min(440px,100%);padding:32px 20px;border:1.5px dashed var(--border-2,#543c61);border-radius:18px;text-align:center;color:var(--text-muted,#c6b7ce);display:flex;flex-direction:column;gap:12px;align-items:center}
.rbo-drop b{color:var(--text,#fffdfd);font-size:15px}
.rbo-drop.over{border-color:var(--accent,#f21d80)}
.rbo-strip{display:flex;gap:8px;overflow-x:auto;flex:none;padding-bottom:2px}
.rbo-strip button{flex:none;width:54px;height:54px;padding:0;border-radius:10px;overflow:hidden;border:2px solid transparent;background:var(--surface,#1b0f24);cursor:pointer;color:var(--text-muted,#c6b7ce)}
.rbo-strip button.on{border-color:var(--accent,#f21d80)}
.rbo-strip img{width:100%;height:100%;object-fit:cover;display:block}
.rbo-ctl{min-height:0;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:14px;border-left:1px solid var(--border,#402a4d);overscroll-behavior:contain}
.rbo-seg{display:flex;flex-wrap:wrap;gap:6px}
.rbo-seg button{height:32px;padding:0 11px;border-radius:999px;border:1px solid var(--border,#402a4d);background:var(--surface,#1b0f24);color:var(--text,#fffdfd);font:500 12.5px/1 inherit;font-family:inherit;cursor:pointer}
.rbo-seg button[aria-pressed="true"]{background:var(--accent,#f21d80);border-color:var(--accent,#f21d80);color:var(--accent-fg,#fff)}
.rbo-range{display:flex;align-items:center;gap:10px}
.rbo-range input{flex:1;accent-color:var(--accent,#f21d80);min-width:0}
.rbo-range output{font:12px var(--font-mono,"JetBrains Mono",monospace);color:var(--text-muted,#c6b7ce);width:42px;text-align:right}
.rbo-check{display:flex;align-items:center;gap:8px;font-size:13.5px;cursor:pointer}
.rbo-check input{accent-color:var(--accent,#f21d80);width:17px;height:17px}
.rbo-sec{font:700 11px/1 inherit;font-family:inherit;letter-spacing:.12em;text-transform:uppercase;color:var(--text-faint,#ad9bb9);margin-top:4px}
.rbo-dl{position:sticky;bottom:-16px;margin:0 -16px -16px;padding:12px 16px calc(12px + env(safe-area-inset-bottom));background:var(--bg,#120919);border-top:1px solid var(--border,#402a4d);display:flex;flex-direction:column;gap:6px}
.rbo-dl .rbk-btn{height:44px;font-size:14px}
@media (max-width:860px){
  .rbo-main{grid-template-columns:1fr;grid-template-rows:minmax(220px,46vh) minmax(0,1fr)}
  .rbo-ctl{border-left:0;border-top:1px solid var(--border,#402a4d)}
  .rbo-stage{padding:10px}
}`;
    const style = document.createElement("style");
    style.id = "rbkStyle";
    style.textContent = css;
    document.head.appendChild(style);
  }

  let fontsLinked = false;
  function ensureFonts() {
    if (fontsLinked) return;
    fontsLinked = true;
    const families = FONTS.map((f) => "family=" + f.replace(/ /g, "+") + ":wght@400;500;600;700").join("&");
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = "https://fonts.googleapis.com/css2?" + families + "&display=swap";
    document.head.appendChild(link);
  }

  /* ------------------------------------------------------------------ data */

  async function api(path, opts = {}) {
    const init = { method: opts.method || "GET", credentials: "same-origin", headers: {} };
    if (opts.json !== undefined) {
      init.method = opts.method || "POST";
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(opts.json);
    } else if (opts.body) {
      init.body = opts.body;
    }
    const res = await fetch(path, init);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error((data.error && data.error.message) || data.detail || "Request failed (" + res.status + ")");
    return data;
  }

  function load(force) {
    if (!S.loading || force) {
      S.loading = api(API).then((d) => {
        S.brands = d.brands || [];
        S.activeId = d.active_brand_id || null;
        refreshTriggers();
        return S.brands;
      }).catch((e) => { S.loading = null; throw e; });
    }
    return S.loading;
  }

  const activeBrand = () => S.brands.find((b) => b.id === S.activeId) || null;
  const brandById = (id) => S.brands.find((b) => b.id === id) || null;

  function upsertBrand(b) {
    const i = S.brands.findIndex((x) => x.id === b.id);
    if (i >= 0) S.brands[i] = b; else S.brands.unshift(b);
    if (b.is_active) S.activeId = b.id;
  }

  async function uploadImage(file) {
    const fd = new FormData();
    fd.append("file", file);
    return api(API + "/upload", { method: "POST", body: fd });
  }

  /* ----------------------------------------------------------------- toast */

  let toastTimer = 0;
  function toast(msg) {
    let t = byId("rbkToast");
    if (!t) {
      t = el('<div class="rbk-toast" id="rbkToast" role="status" aria-live="polite"></div>');
      document.body.appendChild(t);
    }
    t.textContent = msg;
    t.classList.add("on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove("on"), 2800);
  }

  /* ---------------------------------------------------------- color helper */

  function rgb(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
    const n = m ? parseInt(m[1], 16) : 0;
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function luminance(hex) {
    const [r, g, b] = rgb(hex).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }
  function contrast(a, b) {
    const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
    return (x + 0.05) / (y + 0.05);
  }
  const readableOn = (hex) => (contrast(hex, "#FFFFFF") >= contrast(hex, "#111111") ? "#FFFFFF" : "#111111");
  const firstSentence = (t) => ((String(t || "").match(/^[\s\S]*?[.!?](?=\s|$)/) || [t || ""])[0]).trim();
  const rgba = (hex, a) => { const [r, g, b] = rgb(hex); return `rgba(${r},${g},${b},${a})`; };

  /* -------------------------------------------------------------- triggers */

  function triggerInner(compact) {
    const b = activeBrand();
    return icon.palette + '<span class="rbk-lbl">Brand Kit</span>' +
      (b ? '<i class="rbk-dot" style="background:' + esc(b.primary_color) + '"></i>' + (compact ? "" : '<span class="rbk-name">' + esc(b.name) + "</span>") : "");
  }

  function makeTrigger(cls, compact) {
    const btn = el('<button type="button" class="rbk-trigger ' + cls + '" data-rbk-trigger aria-haspopup="dialog"></button>');
    btn.dataset.compact = compact ? "1" : "";
    btn.innerHTML = triggerInner(compact);
    btn.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); openBrandKit(); });
    return btn;
  }

  function refreshTriggers() {
    const b = activeBrand();
    document.querySelectorAll("[data-rbk-trigger]").forEach((btn) => {
      btn.innerHTML = triggerInner(!!btn.dataset.compact);
      btn.title = b ? "Brand Kit · " + b.name : "Brand Kit";
      btn.setAttribute("aria-label", btn.title);
    });
  }

  // One trigger per page: inside the studio's own control bar when there is one, otherwise in the top bar.
  function mountTriggers() {
    if (document.querySelector("[data-rbk-trigger]")) return;
    const anchors = [
      ["adsChipAvatar", "ads-chip"],
      ["mkChipProduct", "mkt-chip"],
    ];
    for (const [id, cls] of anchors) {
      const a = byId(id);
      if (a && a.parentNode) {
        a.parentNode.insertBefore(makeTrigger(cls, false), a.nextSibling);
        refreshTriggers();
        return;
      }
    }
    const bar = document.querySelector(".topbar .vn-right, .topbar .rita-topbar-actions");
    if (bar) {
      const theme = bar.querySelector("#ritaThemeBtn");
      bar.insertBefore(makeTrigger("rbk-top", true), theme || bar.firstChild);
      refreshTriggers();
    }
  }

  /* --------------------------------------------------------- prompt field */

  const visible = (n) => !!(n && (n.offsetWidth || n.offsetHeight || n.getClientRects().length));

  function promptField() {
    if (S.lastField && document.contains(S.lastField) && visible(S.lastField)) return S.lastField;
    for (const id of PROMPT_IDS) { const f = byId(id); if (visible(f)) return f; }
    return null;
  }

  function brandBlock(b, product) {
    const lines = ["[Brand context: " + b.name + (b.tagline ? " — " + b.tagline : "") + "]"];
    lines.push("Palette: primary " + b.primary_color + ", secondary " + b.secondary_color + ", accent " + b.accent_color +
      ", background " + b.bg_color + ". Build set, styling and light around these colors.");
    lines.push("Type feel: " + b.display_font + " for display, " + b.body_font + " for body.");
    if (b.tone) lines.push("Tone: " + b.tone);
    if (b.guidelines) lines.push("Art direction: " + b.guidelines);
    if (product) {
      const bits = [product.name, product.category && "(" + product.category + ")", product.price && "· " + product.price].filter(Boolean).join(" ");
      lines.push("Product: " + bits + (product.description ? ". " + product.description : ""));
    }
    lines.push("Leave clean negative space for a headline and logo. Do not render any text or logos in the image.");
    lines.push("[/Brand context]");
    return lines.join("\n");
  }

  const BLOCK_RE = /\n*\[Brand context[^\]\n]*\][\s\S]*?\[\/Brand context\]\n*/g;

  function applyToPrompt(field, brand, product) {
    field = field || promptField();
    brand = brand || activeBrand();
    if (!field) { toast("Open a studio prompt first, then apply the brand."); return false; }
    if (!brand) { toast("Create or load a Brand Kit first."); openBrandKit(); return false; }
    const own = field.value.replace(BLOCK_RE, "\n").trim();
    let block = brandBlock(brand, product);
    const max = field.maxLength > 0 ? field.maxLength : Infinity;
    const room = max - own.length - (own ? 2 : 0);
    if (block.length > room) {
      if (room < 120) { toast("The prompt is full. Shorten it to add the brand context."); return false; }
      block = block.slice(0, room - 20).trimEnd() + "…\n[/Brand context]";
    }
    field.value = (own ? own + "\n\n" : "") + block;
    field.dispatchEvent(new Event("input", { bubbles: true }));
    field.focus();
    field.scrollTop = field.scrollHeight;
    toast("Brand context added: " + brand.name + (product ? " · " + product.name : ""));
    return true;
  }

  /* --------------------------------------------------------- brand drawer */

  let drawer = null, scrim = null, returnFocus = null;

  function lockScroll() {
    document.documentElement.classList.toggle("rbk-lock", S.open || !!overlay);
  }

  async function openBrandKit() {
    injectStyle();
    ensureFonts();
    returnFocus = document.activeElement;
    if (!drawer) {
      scrim = el('<div class="rbk-scrim"></div>');
      drawer = el('<div class="rbk-drawer" role="dialog" aria-modal="true" aria-labelledby="rbkTitle"></div>');
      scrim.addEventListener("click", closeBrandKit);
      document.body.append(scrim, drawer);
    }
    S.open = true;
    lockScroll();
    drawer.innerHTML = '<div class="rbk-head"><h2 id="rbkTitle">Brand Kit</h2></div><div class="rbk-body"><div class="rbk-note">Loading your brands…</div></div>';
    requestAnimationFrame(() => { scrim.classList.add("on"); drawer.classList.add("on"); });
    try {
      await load(true);
    } catch (e) {
      drawer.querySelector(".rbk-body").innerHTML = '<div class="rbk-err">' + esc(e.message) + "</div>";
      return;
    }
    const start = (S.editingId && brandById(S.editingId)) || activeBrand() || S.brands[0];
    selectBrand(start ? start.id : null);
  }

  function closeBrandKit() {
    if (!drawer || !S.open) return;
    S.open = false;
    scrim.classList.remove("on");
    drawer.classList.remove("on");
    lockScroll();
    if (returnFocus && document.contains(returnFocus)) returnFocus.focus();
  }

  function selectBrand(id, tab) {
    const b = id ? brandById(id) : null;
    if ((b ? b.id : null) !== S.editingId) pendingImages.length = 0;
    S.editingId = b ? b.id : null;
    S.draft = { ...BLANK, ...(b || {}) };
    if (!b || !b.products.some((p) => p.id === S.productId)) S.productId = null;
    if (tab) S.tab = tab;
    if (!b) S.tab = "identity";
    renderDrawer();
  }

  function renderDrawer() {
    const b = S.editingId ? brandById(S.editingId) : null;
    const chips = S.brands.map((x) =>
      '<button type="button" class="rbk-chip' + (x.id === S.editingId ? " sel" : "") + '" data-brand="' + x.id + '">' +
      '<i style="background:' + esc(x.primary_color) + '"></i><span>' + esc(x.name) + "</span>" + (x.id === S.activeId ? "<em>Active</em>" : "") + "</button>").join("");
    const field = promptField();
    drawer.innerHTML =
      '<div class="rbk-head"><h2 id="rbkTitle">Brand Kit</h2><button type="button" class="rbk-x" data-act="close" aria-label="Close">' + icon.close + "</button></div>" +
      '<div class="rbk-switch" role="list">' + chips +
      '<button type="button" class="rbk-chip ghost' + (!S.editingId ? " sel" : "") + '" data-act="new">+ New brand</button>' +
      '<button type="button" class="rbk-chip ghost" data-act="sample">Load RITA sample brand</button></div>' +
      '<div class="rbk-tabs" role="tablist">' +
      '<button type="button" role="tab" data-tab="identity" aria-selected="' + (S.tab === "identity") + '">Identity</button>' +
      '<button type="button" role="tab" data-tab="products" aria-selected="' + (S.tab === "products") + '">Products' + (b && b.products.length ? " · " + b.products.length : "") + "</button></div>" +
      '<div class="rbk-body">' + (S.tab === "identity" ? identityHtml() : productsHtml(b)) + "</div>" +
      '<div class="rbk-foot"><div class="rbk-err" id="rbkErr"></div>' +
      (S.tab === "identity"
        ? '<div class="rbk-row">' + (b ? '<button type="button" class="rbk-btn sm danger" data-act="delete">Delete</button>' : "") + '<span class="grow"></span>' +
          (b && b.id !== S.activeId ? '<button type="button" class="rbk-btn" data-act="activate">Set as active</button>' : "") +
          '<button type="button" class="rbk-btn pri" data-act="save">' + (b ? "Save changes" : "Create brand") + "</button></div>"
        : "") +
      (b
        ? '<div class="rbk-row"><button type="button" class="rbk-btn inv grow" data-act="apply"' + (field ? "" : ' disabled title="No prompt field on this page"') + ">Apply brand context to prompt</button>" +
          '<button type="button" class="rbk-btn" data-act="overlay">' + icon.type + "Overlay studio</button>" +
          '<button type="button" class="rbk-btn pri" data-act="campaign">Campaign Pack</button></div>'
        : "") +
      "</div>";
    bindDrawer();
    updatePreview();
  }

  function fontOptions(selected) {
    return FONTS.map((f) => '<option value="' + esc(f) + '"' + (f === selected ? " selected" : "") + ">" + esc(f) + "</option>").join("");
  }

  function identityHtml() {
    const d = S.draft;
    const colors = COLORS.map(([k, label]) =>
      '<label class="rbk-color"><input type="color" data-color="' + k + '" value="' + esc(d[k]) + '" aria-label="' + label + ' color">' +
      '<input type="text" class="rbk-in" data-hex="' + k + '" value="' + esc(d[k]) + '" maxlength="7" spellcheck="false" aria-label="' + label + ' hex"><span>' + label + "</span></label>").join("");
    return '<div class="rbk-preview" id="rbkPreview"><div class="lg" id="rbkPrevLogo"></div><div class="tx"><b id="rbkPrevName"></b><small id="rbkPrevTag"></small><div class="sw" id="rbkPrevSw"></div></div></div>' +
      '<div class="rbk-f"><label for="rbkName">Brand name</label><input class="rbk-in" id="rbkName" data-k="name" maxlength="80" placeholder="e.g. Maison Lune" value="' + esc(d.name) + '"></div>' +
      '<div class="rbk-f"><label for="rbkTag">Tagline</label><input class="rbk-in" id="rbkTag" data-k="tagline" maxlength="160" placeholder="One line that sums the brand up" value="' + esc(d.tagline) + '"></div>' +
      '<div class="rbk-f"><span class="rbk-lab">Logo</span><div class="rbk-logo"><div class="box" id="rbkLogoBox"></div><div class="rbk-row">' +
      '<button type="button" class="rbk-btn sm" data-act="logo">' + icon.upload + "Upload logo</button>" +
      (d.logo_url ? '<button type="button" class="rbk-btn sm danger" data-act="nologo">Remove</button>' : "") +
      '<input type="file" id="rbkLogoFile" accept="image/*" hidden></div></div><div class="rbk-note">Transparent PNG or SVG works best on top of images.</div></div>' +
      '<div class="rbk-f"><span class="rbk-lab">Colors</span><div class="rbk-colors">' + colors + "</div></div>" +
      '<div class="rbk-grid2"><div class="rbk-f"><label for="rbkDF">Display font</label><select class="rbk-in" id="rbkDF" data-k="display_font">' + fontOptions(d.display_font) + '</select><div class="rbk-sample" id="rbkDFS">Aa Headline 123</div></div>' +
      '<div class="rbk-f"><label for="rbkBF">Body font</label><select class="rbk-in" id="rbkBF" data-k="body_font">' + fontOptions(d.body_font) + '</select><div class="rbk-sample" id="rbkBFS">The quick brown fox</div></div></div>' +
      '<div class="rbk-f"><label for="rbkTone">Tone of voice</label><textarea class="rbk-in" id="rbkTone" data-k="tone" maxlength="400" rows="2" placeholder="e.g. Confident, warm, a little playful">' + esc(d.tone) + "</textarea></div>" +
      '<div class="rbk-f"><label for="rbkGuide">Art direction guidelines</label><textarea class="rbk-in" id="rbkGuide" data-k="guidelines" maxlength="2000" rows="4" placeholder="Light, materials, framing, what to avoid…">' + esc(d.guidelines) + "</textarea></div>";
  }

  function productsHtml(b) {
    if (!b) return '<div class="rbk-empty">Save the brand first, then add its products here.</div>';
    const list = b.products.length
      ? '<div class="rbk-prods">' + b.products.map((p) =>
        '<div class="rbk-prod' + (p.id === S.productId ? " sel" : "") + '"><div class="th">' + (p.image_urls[0] ? '<img src="' + esc(p.image_urls[0]) + '" alt="">' : "No photo") + "</div>" +
        '<div class="tx"><b>' + esc(p.name) + "</b><span>" + esc([p.category, p.price].filter(Boolean).join(" · ") || "—") + "</span>" +
        (p.cta_text ? "<span>CTA: " + esc(p.cta_text) + "</span>" : "") + "</div>" +
        '<div class="ac"><button type="button" class="rbk-btn sm' + (p.id === S.productId ? " pri" : "") + '" data-pick="' + p.id + '" aria-pressed="' + (p.id === S.productId) + '">' + (p.id === S.productId ? "In prompt" : "Use in prompt") + "</button>" +
        '<button type="button" class="rbk-btn sm danger" data-delp="' + p.id + '">Delete</button></div></div>').join("") + "</div>"
      : '<div class="rbk-empty">No products yet. Add one below to bring its photo, price and CTA into prompts and overlays.</div>';
    return list +
      '<div class="rbk-card"><h3>Add a product</h3>' +
      '<div class="rbk-thumbs" id="rbkPThumbs"></div><input type="file" id="rbkPFile" accept="image/*" multiple hidden>' +
      '<div class="rbk-grid2"><div class="rbk-f"><label for="rbkPName">Name</label><input class="rbk-in" id="rbkPName" maxlength="80" placeholder="Silk scarf"></div>' +
      '<div class="rbk-f"><label for="rbkPCat">Category</label><input class="rbk-in" id="rbkPCat" maxlength="60" placeholder="Accessories"></div>' +
      '<div class="rbk-f"><label for="rbkPPrice">Price</label><input class="rbk-in" id="rbkPPrice" maxlength="40" placeholder="€120"></div>' +
      '<div class="rbk-f"><label for="rbkPCta">CTA text</label><input class="rbk-in" id="rbkPCta" maxlength="40" placeholder="Shop now"></div></div>' +
      '<div class="rbk-f"><label for="rbkPDesc">Description</label><textarea class="rbk-in" id="rbkPDesc" maxlength="1000" rows="2" placeholder="What it is and who it is for"></textarea></div>' +
      '<div class="rbk-row" style="justify-content:flex-end"><button type="button" class="rbk-btn pri" data-act="addp">Add product</button></div></div>';
  }

  const pendingImages = [];

  function renderPendingThumbs() {
    const box = byId("rbkPThumbs");
    if (!box) return;
    box.innerHTML = pendingImages.map((im) => '<img src="' + esc(im.url) + '" alt="">').join("") +
      (pendingImages.length < 6 ? '<button type="button" data-act="pfile" aria-label="Add product photo">+</button>' : "");
  }

  function updatePreview() {
    const d = S.draft, box = byId("rbkPreview");
    if (!box) return;
    box.style.background = d.bg_color;
    box.style.color = readableOn(d.bg_color);
    const name = byId("rbkPrevName"), tag = byId("rbkPrevTag");
    name.textContent = d.name || "Your brand";
    name.style.fontFamily = '"' + d.display_font + '", sans-serif';
    name.style.color = contrast(d.primary_color, d.bg_color) >= 3 ? d.primary_color : readableOn(d.bg_color);
    tag.textContent = d.tagline || "Tagline goes here";
    tag.style.fontFamily = '"' + d.body_font + '", sans-serif';
    byId("rbkPrevSw").innerHTML = COLORS.map(([k]) => '<i style="background:' + esc(d[k]) + '"></i>').join("");
    const logo = d.logo_url ? '<img src="' + esc(d.logo_url) + '" alt="">' : "";
    byId("rbkPrevLogo").innerHTML = logo || icon.palette;
    byId("rbkPrevLogo").style.background = d.secondary_color;
    byId("rbkPrevLogo").style.color = readableOn(d.secondary_color);
    const lb = byId("rbkLogoBox");
    if (lb) lb.innerHTML = logo || "No logo";
    const dfs = byId("rbkDFS"), bfs = byId("rbkBFS");
    if (dfs) dfs.style.fontFamily = '"' + d.display_font + '", sans-serif';
    if (bfs) bfs.style.fontFamily = '"' + d.body_font + '", sans-serif';
  }

  function setErr(msg) { const e = byId("rbkErr"); if (e) e.textContent = msg || ""; }

  function draftPayload() {
    const d = S.draft, out = {};
    for (const k of ["name", "tagline", "primary_color", "secondary_color", "accent_color", "bg_color", "display_font", "body_font", "tone", "guidelines"]) out[k] = d[k];
    out.logo_key = d.logo_key || null;
    out.logo_url_external = d.logo_key ? null : d.logo_url_external || null;
    return out;
  }

  async function busy(btn, fn) {
    if (btn) btn.disabled = true;
    setErr("");
    try { await fn(); } catch (e) { setErr(e.message); } finally { if (btn && document.contains(btn)) btn.disabled = false; }
  }

  function bindDrawer() {
    drawer.querySelectorAll("[data-brand]").forEach((c) => c.addEventListener("click", () => selectBrand(+c.dataset.brand)));
    drawer.querySelectorAll("[data-tab]").forEach((t) => t.addEventListener("click", () => { S.tab = t.dataset.tab; renderDrawer(); }));
    drawer.querySelectorAll("[data-k]").forEach((inp) => {
      const sync = () => { S.draft[inp.dataset.k] = inp.value; updatePreview(); };
      inp.addEventListener("input", sync);
      inp.addEventListener("change", sync);
    });
    drawer.querySelectorAll("[data-color]").forEach((inp) => inp.addEventListener("input", () => {
      const k = inp.dataset.color;
      S.draft[k] = inp.value.toUpperCase();
      drawer.querySelector('[data-hex="' + k + '"]').value = S.draft[k];
      updatePreview();
    }));
    drawer.querySelectorAll("[data-hex]").forEach((inp) => inp.addEventListener("input", () => {
      let v = inp.value.trim();
      if (v && v[0] !== "#") v = "#" + v;
      if (/^#[0-9a-f]{6}$/i.test(v)) {
        const k = inp.dataset.hex;
        S.draft[k] = v.toUpperCase();
        drawer.querySelector('[data-color="' + k + '"]').value = v.toLowerCase();
        updatePreview();
      }
    }));
    const logoFile = byId("rbkLogoFile");
    if (logoFile) logoFile.addEventListener("change", () => {
      const f = logoFile.files[0];
      if (!f) return;
      busy(null, async () => {
        const up = await uploadImage(f);
        Object.assign(S.draft, { logo_key: up.key, logo_url: up.url, logo_url_external: null });
        renderDrawer();
      });
    });
    const pFile = byId("rbkPFile");
    if (pFile) {
      renderPendingThumbs();
      pFile.addEventListener("change", () => {
        const files = Array.from(pFile.files).slice(0, 6 - pendingImages.length);
        pFile.value = "";
        busy(null, async () => {
          for (const f of files) { pendingImages.push(await uploadImage(f)); renderPendingThumbs(); }
        });
      });
    }
    drawer.querySelectorAll("[data-pick]").forEach((btn) => btn.addEventListener("click", () => {
      const id = +btn.dataset.pick;
      S.productId = S.productId === id ? null : id;
      renderDrawer();
    }));
    drawer.querySelectorAll("[data-delp]").forEach((btn) => btn.addEventListener("click", () => {
      if (!confirm("Delete this product?")) return;
      busy(btn, async () => {
        await api(API + "/products/" + btn.dataset.delp, { method: "DELETE" });
        const b = brandById(S.editingId);
        b.products = b.products.filter((p) => p.id !== +btn.dataset.delp);
        if (S.productId === +btn.dataset.delp) S.productId = null;
        renderDrawer();
      });
    }));
    drawer.querySelectorAll("[data-act]").forEach((btn) => btn.addEventListener("click", () => onAction(btn.dataset.act, btn)));
  }

  function onAction(act, btn) {
    const b = S.editingId ? brandById(S.editingId) : null;
    switch (act) {
      case "close": return closeBrandKit();
      case "new": return selectBrand(null);
      case "logo": return byId("rbkLogoFile").click();
      case "pfile": return byId("rbkPFile").click();
      case "nologo":
        Object.assign(S.draft, { logo_key: null, logo_url: null, logo_url_external: null });
        return renderDrawer();
      case "sample":
        return busy(btn, async () => {
          let s = S.brands.find((x) => x.name === SAMPLE.name);
          if (!s) {
            const { logo_url, ...fields } = SAMPLE;
            s = (await api(API, { json: fields })).brand;
            upsertBrand(s);
          }
          await activate(s.id);
          selectBrand(s.id, "identity");
          toast("RITA sample brand loaded and active.");
        });
      case "save":
        return busy(btn, async () => {
          const payload = draftPayload();
          const res = b ? await api(API + "/" + b.id, { method: "PATCH", json: payload }) : await api(API, { json: payload });
          upsertBrand(res.brand);
          refreshTriggers();
          selectBrand(res.brand.id);
          toast(b ? "Brand saved." : "Brand created" + (res.brand.is_active ? " and set active." : "."));
        });
      case "activate":
        return busy(btn, async () => { await activate(b.id); renderDrawer(); toast(b.name + " is now the active brand."); });
      case "delete":
        if (!confirm("Delete " + b.name + " and all its products?")) return;
        return busy(btn, async () => {
          const res = await api(API + "/" + b.id, { method: "DELETE" });
          S.brands = S.brands.filter((x) => x.id !== b.id);
          S.activeId = res.active_brand_id || null;
          S.brands.forEach((x) => { x.is_active = x.id === S.activeId; });
          refreshTriggers();
          selectBrand(S.activeId || (S.brands[0] && S.brands[0].id) || null);
          toast("Brand deleted.");
        });
      case "addp":
        return busy(btn, async () => {
          const val = (id) => byId(id).value.trim();
          const res = await api(API + "/" + b.id + "/products", {
            json: { name: val("rbkPName"), category: val("rbkPCat"), price: val("rbkPPrice"), cta_text: val("rbkPCta"),
              description: val("rbkPDesc"), image_keys: pendingImages.map((im) => im.key) },
          });
          b.products.push(res.product);
          pendingImages.length = 0;
          S.productId = res.product.id;
          renderDrawer();
          toast("Product added.");
        });
      case "apply": {
        const product = b && b.products.find((p) => p.id === S.productId);
        if (applyToPrompt(promptField(), { ...b, ...S.draft }, product)) closeBrandKit();
        return;
      }
      case "overlay": {
        const product = b && b.products.find((p) => p.id === S.productId);
        closeBrandKit();
        return openOverlayStudio(null, { brandId: b && b.id, productId: product && product.id });
      }
      case "campaign": {
        const cur = { ...b, ...S.draft };
        const product = b && (b.products.find((p) => p.id === S.productId) || b.products[0]);
        const palette = [cur.primary_color, cur.secondary_color, cur.accent_color, cur.bg_color].filter(Boolean).join(", ");
        const mood = [cur.tone, cur.guidelines].filter(Boolean).join(" — ") || "Editorial luxury campaign lighting";
        try {
          sessionStorage.setItem("rita_wf_prefill", JSON.stringify({
            app: "campaign-pack",
            values: {
              brand: cur.name || "RITA STUDIO",
              product: (product && (product.name + (product.description ? " (" + product.description + ")" : ""))) || cur.tagline || "flagship collection",
              mood: mood.slice(0, 260),
              palette: palette,
            },
          }));
        } catch (_) {}
        closeBrandKit();
        location.href = "/studio/workflows?app=campaign-pack";
        return;
      }
    }
  }

  async function activate(id) {
    await api(API + "/" + id + "/activate", { method: "POST" });
    S.activeId = id;
    S.brands.forEach((x) => { x.is_active = x.id === id; });
    refreshTriggers();
  }

  /* ------------------------------------------------------ overlay studio */

  let overlay = null;

  const imageCache = new Map();
  function loadImage(url) {
    if (!url) return Promise.resolve(null);
    if (imageCache.has(url)) return imageCache.get(url);
    const attempt = (cors) => new Promise((resolve, reject) => {
      const im = new Image();
      if (cors) im.crossOrigin = "anonymous";
      im.decoding = "async";
      im.onload = () => resolve(im);
      im.onerror = () => reject(new Error("Could not load that image."));
      im.src = url;
    });
    let crossOrigin = false;
    try { crossOrigin = new URL(url, location.href).origin !== location.origin && !/^(blob|data):/.test(url); } catch (_) { /* relative */ }
    const p = (crossOrigin ? attempt(true).catch(() => attempt(false).then((im) => { im.dataset.tainted = "1"; return im; })) : attempt(false))
      .catch((e) => { imageCache.delete(url); throw e; });
    imageCache.set(url, p);
    return p;
  }

  function pageImages() {
    const urls = [];
    document.querySelectorAll(".ads-card .ads-media img").forEach((im) => { if (im.src && !urls.includes(im.src)) urls.push(im.src); });
    return urls.slice(0, 16);
  }

  async function openOverlayStudio(imageUrl, opts = {}) {
    injectStyle();
    ensureFonts();
    if (S.open) closeBrandKit();
    try { await load(); } catch (_) { /* brands are optional for the overlay */ }
    const brand = brandById(opts.brandId) || activeBrand();
    const product = brand && brand.products.find((p) => p.id === opts.productId);
    const o = {
      img: null, imgUrl: null, images: [...(opts.images || []), ...pageImages()].filter((u, i, a) => u && a.indexOf(u) === i),
      brandId: brand ? brand.id : null,
      productId: product ? product.id : null,
      eyebrow: opts.eyebrow != null ? opts.eyebrow : (product && product.category) || (brand && brand.tagline) || "New collection",
      headline: opts.headline != null ? opts.headline : (product && product.name) || (brand && brand.name) || "Your headline here",
      sub: opts.subheadline != null ? opts.subheadline : (product && product.description ? firstSentence(product.description) : "Made with intent. Rendered pixel-perfect."),
      cta: opts.cta != null ? opts.cta : (product && product.cta_text) || "Shop now",
      layout: opts.layout in LAYOUTS ? opts.layout : "editorial-bottom",
      theme: opts.theme in THEMES ? opts.theme : brand ? "brand" : "dark",
      displayFont: (brand && brand.display_font) || "Unbounded",
      bodyFont: (brand && brand.body_font) || "Golos Text",
      scrim: 75, scale: 100, logo: !!(brand && brand.logo_url), corner: "top-left", logoSize: 16,
    };
    if (imageUrl && !o.images.includes(imageUrl)) o.images.unshift(imageUrl);
    closeOverlay();
    returnFocus = document.activeElement;
    overlay = { o, root: null, canvas: null, raf: 0 };
    buildOverlay();
    lockScroll();
    if (imageUrl) setOverlayImage(imageUrl);
  }

  function closeOverlay() {
    if (!overlay) return;
    cancelAnimationFrame(overlay.raf);
    overlay.root.remove();
    overlay = null;
    lockScroll();
    if (returnFocus && document.contains(returnFocus)) returnFocus.focus();
  }

  const seg = (name, map, current) => '<div class="rbo-seg" role="group" data-seg="' + name + '">' +
    Object.entries(map).map(([k, v]) => '<button type="button" data-v="' + k + '" aria-pressed="' + (k === current) + '">' + esc(typeof v === "string" ? v : v.label) + "</button>").join("") + "</div>";

  const range = (key, label, min, max, val, unit) => '<div class="rbk-f"><span class="rbk-lab">' + label + '</span><div class="rbo-range"><input type="range" data-o="' + key +
    '" min="' + min + '" max="' + max + '" value="' + val + '" aria-label="' + label + '"><output>' + val + unit + "</output></div></div>";

  function buildOverlay() {
    const o = overlay.o;
    const brandOpts = '<option value="">No brand</option>' + S.brands.map((b) => '<option value="' + b.id + '"' + (b.id === o.brandId ? " selected" : "") + ">" + esc(b.name) + "</option>").join("");
    const root = el(
      '<div class="rbo" role="dialog" aria-modal="true" aria-labelledby="rboTitle">' +
      '<div class="rbo-head"><div class="t"><h2 id="rboTitle">Brand Overlay</h2><p>Sharp type, CTA and logo drawn in your browser, so the AI never mangles them.</p></div>' +
      '<button type="button" class="rbk-x" data-x aria-label="Close">' + icon.close + "</button></div>" +
      '<div class="rbo-main"><div class="rbo-stage"><div class="rbo-canvaswrap" id="rboWrap"></div><div class="rbo-strip" id="rboStrip"></div></div>' +
      '<div class="rbo-ctl">' +
      '<div class="rbk-grid2"><div class="rbk-f"><label for="rboBrand">Brand</label><select class="rbk-in" id="rboBrand">' + brandOpts + "</select></div>" +
      '<div class="rbk-f"><label for="rboProd">Product</label><select class="rbk-in" id="rboProd"></select></div></div>' +
      '<div class="rbo-sec">Copy</div>' +
      '<div class="rbk-f"><label for="rboEb">Eyebrow tag</label><input class="rbk-in" id="rboEb" data-o="eyebrow" maxlength="40"></div>' +
      '<div class="rbk-f"><label for="rboHl">Headline</label><textarea class="rbk-in" id="rboHl" data-o="headline" rows="2" maxlength="120"></textarea></div>' +
      '<div class="rbk-f"><label for="rboSub">Subheadline</label><textarea class="rbk-in" id="rboSub" data-o="sub" rows="2" maxlength="200"></textarea></div>' +
      '<div class="rbk-f"><label for="rboCta">CTA pill</label><input class="rbk-in" id="rboCta" data-o="cta" maxlength="32" placeholder="Leave empty to hide"></div>' +
      '<div class="rbo-sec">Layout</div>' + seg("layout", LAYOUTS, o.layout) +
      range("scale", "Text size", 60, 150, o.scale, "%") +
      range("scrim", "Gradient scrim", 0, 100, o.scrim, "%") +
      '<div class="rbo-sec">Style</div>' + seg("theme", THEMES, o.theme) +
      '<div class="rbk-grid2"><div class="rbk-f"><label for="rboDF">Display font</label><select class="rbk-in" id="rboDF" data-o="displayFont">' + fontOptions(o.displayFont) + "</select></div>" +
      '<div class="rbk-f"><label for="rboBF">Body font</label><select class="rbk-in" id="rboBF" data-o="bodyFont">' + fontOptions(o.bodyFont) + "</select></div></div>" +
      '<div class="rbo-sec">Logo</div>' +
      '<label class="rbo-check"><input type="checkbox" id="rboLogo"' + (o.logo ? " checked" : "") + "> Show brand logo</label>" +
      seg("corner", CORNERS, o.corner) +
      range("logoSize", "Logo size", 6, 40, o.logoSize, "%") +
      '<div class="rbo-dl"><button type="button" class="rbk-btn pri" id="rboDl" disabled>Download crisp PNG</button><div class="rbk-note" id="rboInfo">Pick or upload an image to start.</div></div>' +
      '</div></div><input type="file" id="rboFile" accept="image/*" hidden></div>');
    overlay.root = root;
    document.body.appendChild(root);
    root.querySelector("#rboEb").value = o.eyebrow;
    root.querySelector("#rboHl").value = o.headline;
    root.querySelector("#rboSub").value = o.sub;
    root.querySelector("#rboCta").value = o.cta;
    fillProducts();
    renderStrip();
    renderStageEmpty();

    root.querySelector("[data-x]").addEventListener("click", closeOverlay);
    root.querySelectorAll("[data-o]").forEach((inp) => inp.addEventListener("input", () => {
      o[inp.dataset.o] = inp.type === "range" ? +inp.value : inp.value;
      if (inp.type === "range") inp.nextElementSibling.textContent = inp.value + "%";
      if (inp.tagName === "SELECT") preloadFonts();
      draw();
    }));
    root.querySelectorAll("[data-seg]").forEach((g) => g.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-v]");
      if (!b) return;
      o[g.dataset.seg] = b.dataset.v;
      g.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      draw();
    }));
    root.querySelector("#rboLogo").addEventListener("change", (e) => { o.logo = e.target.checked; draw(); });
    root.querySelector("#rboBrand").addEventListener("change", (e) => {
      const b = brandById(+e.target.value);
      o.brandId = b ? b.id : null;
      o.productId = null;
      if (b) { o.displayFont = b.display_font; o.bodyFont = b.body_font; o.logo = !!b.logo_url; }
      root.querySelector("#rboDF").value = o.displayFont;
      root.querySelector("#rboBF").value = o.bodyFont;
      root.querySelector("#rboLogo").checked = o.logo;
      fillProducts();
      preloadFonts();
      draw();
    });
    root.querySelector("#rboProd").addEventListener("change", (e) => {
      const b = brandById(o.brandId), p = b && b.products.find((x) => x.id === +e.target.value);
      o.productId = p ? p.id : null;
      if (p) {
        o.headline = p.name;
        o.eyebrow = p.category || o.eyebrow;
        o.cta = p.cta_text || o.cta;
        if (p.description) o.sub = firstSentence(p.description);
        for (const [id, k] of [["rboEb", "eyebrow"], ["rboHl", "headline"], ["rboSub", "sub"], ["rboCta", "cta"]]) root.querySelector("#" + id).value = o[k];
        if (p.image_urls[0] && !o.images.includes(p.image_urls[0])) { o.images.push(p.image_urls[0]); renderStrip(); }
      }
      draw();
    });
    const file = root.querySelector("#rboFile");
    file.addEventListener("change", () => {
      const f = file.files[0];
      file.value = "";
      if (f) useFile(f);
    });
    root.querySelector("#rboDl").addEventListener("click", download);
    preloadFonts();
    root.querySelector("[data-x]").focus();
  }

  function fillProducts() {
    const b = brandById(overlay.o.brandId), sel = overlay.root.querySelector("#rboProd");
    sel.innerHTML = '<option value="">' + (b && b.products.length ? "No product" : "No products saved") + "</option>" +
      (b ? b.products.map((p) => '<option value="' + p.id + '"' + (p.id === overlay.o.productId ? " selected" : "") + ">" + esc(p.name) + "</option>").join("") : "");
    sel.disabled = !(b && b.products.length);
  }

  function useFile(f) {
    if (!/^image\//.test(f.type)) { toast("Pick an image file."); return; }
    const url = URL.createObjectURL(f);
    overlay.o.images.unshift(url);
    renderStrip();
    setOverlayImage(url);
  }

  function renderStrip() {
    const o = overlay.o, strip = overlay.root.querySelector("#rboStrip");
    strip.innerHTML = '<button type="button" data-up aria-label="Upload image" title="Upload image">' + icon.upload + "</button>" +
      o.images.map((u, i) => '<button type="button" data-i="' + i + '" class="' + (u === o.imgUrl ? "on" : "") + '" aria-label="Use image ' + (i + 1) + '"><img src="' + esc(u) + '" alt="" loading="lazy"></button>').join("");
    strip.querySelector("[data-up] svg").style.cssText = "width:20px;height:20px";
    strip.querySelector("[data-up]").addEventListener("click", () => overlay.root.querySelector("#rboFile").click());
    strip.querySelectorAll("[data-i]").forEach((b) => b.addEventListener("click", () => setOverlayImage(o.images[+b.dataset.i])));
  }

  function renderStageEmpty() {
    const wrap = overlay.root.querySelector("#rboWrap");
    wrap.innerHTML = '<div class="rbo-drop" id="rboDrop">' + icon.upload.replace("<svg", '<svg width="32" height="32"') +
      "<b>Drop an image here</b><span>or pick one from the strip below, or upload from your device.</span>" +
      '<button type="button" class="rbk-btn pri">Upload image</button></div>';
    const drop = wrap.querySelector("#rboDrop");
    drop.querySelector("button").addEventListener("click", () => overlay.root.querySelector("#rboFile").click());
    wrap.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList && drop.classList.add("over"); });
    wrap.addEventListener("dragleave", () => drop.classList && drop.classList.remove("over"));
    wrap.addEventListener("drop", (e) => {
      e.preventDefault();
      const f = e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) useFile(f);
    });
  }

  async function setOverlayImage(url) {
    const ov = overlay, info = ov.root.querySelector("#rboInfo");
    info.textContent = "Loading image…";
    try {
      const im = await loadImage(url);
      if (overlay !== ov) return;
      ov.o.img = im;
      ov.o.imgUrl = url;
      if (!ov.canvas) {
        ov.canvas = document.createElement("canvas");
        ov.canvas.setAttribute("role", "img");
        ov.canvas.setAttribute("aria-label", "Overlay preview");
        const wrap = ov.root.querySelector("#rboWrap");
        wrap.innerHTML = "";
        wrap.appendChild(ov.canvas);
      }
      const k = Math.min(1, MAX_CANVAS_SIDE / Math.max(im.naturalWidth, im.naturalHeight));
      ov.canvas.width = Math.round(im.naturalWidth * k);
      ov.canvas.height = Math.round(im.naturalHeight * k);
      const tainted = im.dataset.tainted === "1";
      ov.root.querySelector("#rboDl").disabled = tainted;
      info.textContent = tainted
        ? "This image is hosted elsewhere and blocks export. Download it, then upload it here."
        : "Exports at " + ov.canvas.width + " × " + ov.canvas.height + " px.";
      renderStrip();
      draw();
    } catch (e) {
      if (overlay === ov) info.textContent = e.message;
    }
  }

  function preloadFonts() {
    if (!overlay || !document.fonts) return;
    const { displayFont, bodyFont } = overlay.o;
    const want = [`700 64px "${displayFont}"`, `600 32px "${bodyFont}"`, `400 32px "${bodyFont}"`];
    Promise.all(want.map((f) => document.fonts.load(f).catch(() => null))).then(() => draw());
  }

  function draw() {
    if (!overlay || !overlay.canvas || !overlay.o.img) return;
    cancelAnimationFrame(overlay.raf);
    overlay.raf = requestAnimationFrame(() => compose(overlay.canvas, overlay.o));
  }

  function overlayColors(theme, brand) {
    if (theme === "light") return { scrim: "#FFFFFF", head: "#111111", body: "#2B2B2B", eyebrow: brand ? (contrast(brand.primary_color, "#FFFFFF") >= 3 ? brand.primary_color : "#111111") : "#111111", ctaBg: "#111111", ctaFg: "#FFFFFF" };
    if (theme === "brand" && brand) {
      const [dark, light] = luminance(brand.secondary_color) <= luminance(brand.bg_color) ? [brand.secondary_color, brand.bg_color] : [brand.bg_color, brand.secondary_color];
      const head = contrast(light, dark) >= 4.5 ? light : readableOn(dark);
      return {
        scrim: dark, head, body: head,
        eyebrow: contrast(brand.accent_color, dark) >= 3 ? brand.accent_color : head,
        ctaBg: brand.primary_color, ctaFg: readableOn(brand.primary_color),
      };
    }
    return { scrim: "#000000", head: "#FFFFFF", body: "#F1F1F1", eyebrow: "#FFFFFF", ctaBg: "#FFFFFF", ctaFg: "#111111" };
  }

  function wrapLines(ctx, text, maxW) {
    const out = [];
    for (const para of String(text).split("\n")) {
      const words = para.split(/\s+/).filter(Boolean);
      let line = "";
      for (const w of words) {
        const next = line ? line + " " + w : w;
        if (line && ctx.measureText(next).width > maxW) { out.push(line); line = w; } else line = next;
      }
      if (line) out.push(line);
    }
    return out;
  }

  function setFont(ctx, weight, size, family, spacing) {
    ctx.font = `${weight} ${size}px "${family}", system-ui, sans-serif`;
    if ("letterSpacing" in ctx) ctx.letterSpacing = spacing ? spacing + "px" : "0px";
  }

  function compose(canvas, o) {
    const ctx = canvas.getContext("2d");
    const W = canvas.width, H = canvas.height, L = LAYOUTS[o.layout];
    const brand = brandById(o.brandId);
    const c = overlayColors(o.theme, brand);
    const u = (Math.min(W, H) / 100) * (o.scale / 100);
    const unit = Math.min(W, H) / 100;
    const pad = L.pad * unit;
    const strength = o.scrim / 100;

    ctx.clearRect(0, 0, W, H);
    ctx.drawImage(o.img, 0, 0, W, H);

    if (strength > 0) {
      let g;
      if (L.scrim === "bottom") { g = ctx.createLinearGradient(0, H, 0, H * 0.2); }
      else if (L.scrim === "top") { g = ctx.createLinearGradient(0, 0, 0, H * 0.8); }
      else if (L.scrim === "corner") { g = ctx.createRadialGradient(0, H, 0, 0, H, Math.max(W, H) * 0.8); }
      if (g) {
        g.addColorStop(0, rgba(c.scrim, 0.95 * strength));
        g.addColorStop(0.45, rgba(c.scrim, 0.8 * strength));
        g.addColorStop(1, rgba(c.scrim, 0));
        ctx.fillStyle = g;
      } else {
        ctx.fillStyle = rgba(c.scrim, 0.55 * strength);
      }
      ctx.fillRect(0, 0, W, H);
    }

    // Logo first, so text can be pushed clear of it when they share an edge.
    let logoBox = null;
    const logoImg = o.logo && brand && brand.logo_url ? overlayLogo(brand.logo_url) : null;
    if (logoImg) {
      const lw = W * (o.logoSize / 100), lh = lw * (logoImg.naturalHeight / logoImg.naturalWidth || 1);
      const m = pad * 0.8;
      const x = o.corner.endsWith("left") ? m : W - m - lw;
      const y = o.corner.startsWith("top") ? m : H - m - lh;
      ctx.save();
      ctx.shadowColor = "rgba(0,0,0,0.28)";
      ctx.shadowBlur = unit * 1.2;
      ctx.drawImage(logoImg, x, y, lw, lh);
      ctx.restore();
      logoBox = { top: o.corner.startsWith("top"), h: lh + m };
    }

    const maxW = W * L.maxW;
    const blocks = [];
    if (o.eyebrow.trim()) {
      const size = L.eb * u;
      setFont(ctx, 600, size, o.bodyFont, size * 0.18);
      blocks.push({ kind: "text", weight: 600, size, family: o.bodyFont, spacing: size * 0.18, lh: 1.2, color: c.eyebrow, gap: size * 0.9,
        lines: wrapLines(ctx, o.eyebrow.trim().toUpperCase(), maxW) });
    }
    if (o.headline.trim()) {
      const size = L.hl * u;
      setFont(ctx, 700, size, o.displayFont, -size * 0.01);
      blocks.push({ kind: "text", weight: 700, size, family: o.displayFont, spacing: -size * 0.01, lh: 1.06, color: c.head, gap: size * 0.32,
        lines: wrapLines(ctx, o.headline.trim(), maxW) });
    }
    if (o.sub.trim()) {
      const size = L.sub * u;
      setFont(ctx, 400, size, o.bodyFont, 0);
      blocks.push({ kind: "text", weight: 400, size, family: o.bodyFont, spacing: 0, lh: 1.35, color: c.body, gap: size * 0.4,
        lines: wrapLines(ctx, o.sub.trim(), maxW) });
    }
    if (o.cta.trim()) {
      const size = L.cta * u;
      setFont(ctx, 600, size, o.bodyFont, size * 0.02);
      const tw = ctx.measureText(o.cta.trim()).width;
      blocks.push({ kind: "cta", text: o.cta.trim(), size, w: tw + size * 2.4, h: size * 2.5, gap: size * 0.6 });
    }
    if (!blocks.length) return;

    const heightOf = (b) => (b.kind === "cta" ? b.h : b.lines.length * b.size * b.lh);
    const gapAfter = (i) => (i < blocks.length - 1 ? blocks[i].gap + (blocks[i + 1].kind === "cta" ? blocks[i + 1].size * 0.6 : 0) : 0);
    const total = blocks.reduce((sum, b, i) => sum + heightOf(b) + gapAfter(i), 0);

    let y = L.anchor === "top" ? pad : L.anchor === "bottom" ? H - pad - total : (H - total) / 2;
    if (logoBox && L.anchor === "top" && logoBox.top) y += logoBox.h;
    if (logoBox && L.anchor === "bottom" && !logoBox.top) y -= logoBox.h;
    const x = L.align === "center" ? W / 2 : pad;
    ctx.textBaseline = "middle";

    blocks.forEach((b, i) => {
      if (b.kind === "text") {
        setFont(ctx, b.weight, b.size, b.family, b.spacing);
        ctx.textAlign = L.align;
        ctx.fillStyle = b.color;
        b.lines.forEach((line, li) => ctx.fillText(line, x, y + (li + 0.5) * b.size * b.lh));
      } else {
        const bx = L.align === "center" ? x - b.w / 2 : x;
        ctx.fillStyle = c.ctaBg;
        ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(bx, y, b.w, b.h, b.h / 2); else ctx.rect(bx, y, b.w, b.h);
        ctx.fill();
        setFont(ctx, 600, b.size, o.bodyFont, b.size * 0.02);
        ctx.textAlign = "center";
        ctx.fillStyle = c.ctaFg;
        ctx.fillText(b.text, bx + b.w / 2, y + b.h / 2);
      }
      y += heightOf(b) + gapAfter(i);
    });
  }

  // Logos are drawn synchronously from a cache; a logo still loading triggers a redraw once ready.
  const logoReady = new Map();
  function overlayLogo(url) {
    if (logoReady.has(url)) return logoReady.get(url);
    logoReady.set(url, null);
    loadImage(url).then((im) => {
      if (im.dataset.tainted === "1") { toast("The logo is hosted elsewhere and can't be exported. Upload it in the Brand Kit."); return; }
      logoReady.set(url, im);
      draw();
    }).catch(() => toast("Could not load the brand logo."));
    return null;
  }

  function download() {
    const ov = overlay;
    if (!ov || !ov.canvas) return;
    compose(ov.canvas, ov.o);
    const brand = brandById(ov.o.brandId);
    const slug = ((brand && brand.name) || "rita").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "rita";
    try {
      ov.canvas.toBlob((blob) => {
        if (!blob) { toast("Export failed. Try a smaller image."); return; }
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = slug + "-overlay-" + ov.canvas.width + "x" + ov.canvas.height + ".png";
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 4000);
        toast("PNG downloaded at " + ov.canvas.width + " × " + ov.canvas.height + " px.");
      }, "image/png");
    } catch (_) {
      toast("This image blocks export. Download it, then upload it in the Overlay Studio.");
    }
  }

  /* ------------------------------------------------------ gallery hooks */

  function hookGallery() {
    document.querySelectorAll(".ads-card .ads-media").forEach((media) => {
      if (media.querySelector(".rbo-hook")) return;
      const imgs = media.querySelectorAll("img");
      if (!imgs.length) return;
      const btn = el('<button type="button" class="rbo-hook" title="Add sharp headline, CTA and logo">' + icon.type + "Brand Overlay</button>");
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        const urls = Array.from(media.querySelectorAll("img")).map((im) => im.currentSrc || im.src);
        openOverlayStudio(urls[0], { images: urls });
      });
      media.appendChild(btn);
    });
  }

  /* --------------------------------------------------------------- boot */

  let scanQueued = false;
  function scan() {
    if (scanQueued) return;
    scanQueued = true;
    requestAnimationFrame(() => {
      scanQueued = false;
      mountTriggers();
      hookGallery();
    });
  }

  function boot() {
    injectStyle();
    mountTriggers();
    hookGallery();
    new MutationObserver(scan).observe(document.body, { childList: true, subtree: true });
    document.addEventListener("focusin", (e) => { if (e.target && PROMPT_IDS.includes(e.target.id)) S.lastField = e.target; });
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      if (overlay) { e.stopPropagation(); closeOverlay(); } else if (S.open) { e.stopPropagation(); closeBrandKit(); }
    }, true);
    load().catch(() => { /* no key yet or offline: the button still opens the kit */ });
  }

  window.ritaOpenBrandKit = openBrandKit;
  window.ritaGetActiveBrand = () => activeBrand();
  window.ritaApplyBrandToPrompt = (textarea) => load().then(() => applyToPrompt(textarea || promptField(), activeBrand(), null), () => applyToPrompt(textarea, null, null));
  window.ritaOpenOverlayStudio = (imageUrl, opts) => openOverlayStudio(imageUrl || null, opts || {});

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
