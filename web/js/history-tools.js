/* History tools for the studio: Recreate, Use in…, Compare (wipe / side by side) on every creation card and in the
   lightbox, a model + cost line under Generate, and prompt drafts that survive a reload.
   Loaded after boot.js. It changes no other file: it wraps buildItemEl / openLightbox to remember each card's item,
   and adds its own buttons, styles and dialogs. All text is written in English; i18n.js translates it on screen. */
(function() {
  "use strict";
  if (window.RitaHistoryTools) return;

  var NS = "rht";
  var ITEMS = new WeakMap();          // .studio-item -> the history item it was built from
  var LB = null;                      // what the lightbox shows: {url, mode, item}
  var CMP = { a: null };              // the first pick while comparing
  var HANDOFF_KEY = "rita_handoff";
  var DRAFT_PREFIX = "rita_draft_";

  // ── small helpers ──────────────────────────────────────────────────────────────────────────
  function $(id) { return document.getElementById(id); }
  function fn(name) { return typeof window[name] === "function" ? window[name] : null; }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function tr(s) { return typeof window.ohT === "function" ? window.ohT(s) : s; }
  function safe(f) { return function() { try { return f.apply(this, arguments); } catch (e) { if (window.console) console.warn("[history-tools]", e); } }; }
  function store(kind) { try { return window[kind]; } catch (e) { return null; } }
  function sget(kind, k) { try { var s = store(kind); return s ? s.getItem(k) : null; } catch (e) { return null; } }
  function sset(kind, k, v) { try { var s = store(kind); if (s) s.setItem(k, v); } catch (e) {} }
  function sdel(kind, k) { try { var s = store(kind); if (s) s.removeItem(k); } catch (e) {} }
  function plural(n, en, ru) {
    var forms = window.ohLang === "ru" ? ru : en;
    return typeof window.ohPlural === "function" ? window.ohPlural(n, forms) : n + " " + (n === 1 ? en[0] : en[en.length - 1]);
  }
  function isVideoUrl(u) { return /\.(mp4|webm|mov|m4v)(\?|#|$)/i.test(u || ""); }
  function onStudio() { return location.pathname === "/studio" || location.pathname.indexOf("/studio/tools/") === 0 || location.pathname === "/studio/nsfw"; }

  var ICONS = {
    recreate: '<path d="M21 12a9 9 0 1 1-2.64-6.36M21 3v6h-6"/>',
    use: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    compare: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M12 2v20"/>',
    share: '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>'
  };
  function icon(name, size) {
    return '<svg width="' + (size || 13) + '" height="' + (size || 13) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ICONS[name] + "</svg>";
  }

  // ── styles (scoped to .rht-*) ──────────────────────────────────────────────────────────────
  var CSS = [
    ".rht-ov{position:absolute;left:6px;bottom:6px;display:flex;gap:4px;z-index:3;opacity:0;transform:translateY(3px);transition:opacity .14s,transform .14s}",
    ".studio-item:hover .rht-ov,.studio-item:focus-within .rht-ov,.studio-item.rht-picked .rht-ov{opacity:1;transform:none}",
    "@media (hover:none){.rht-ov{opacity:1;transform:none}}",
    ".rht-ib{width:28px;height:28px;border-radius:50%;border:0;padding:0;display:inline-flex;align-items:center;justify-content:center;background:rgba(0,0,0,.58);color:#fff;cursor:pointer;-webkit-backdrop-filter:blur(6px);backdrop-filter:blur(6px)}",
    ".rht-ib:hover,.rht-ib:focus-visible{background:var(--accent,#f21d80);color:var(--accent-fg,#fff);outline:none}",
    ".rht-ib.on{background:var(--accent,#f21d80);color:var(--accent-fg,#fff)}",
    ".studio-item.rht-picked{outline:2px solid var(--accent,#f21d80);outline-offset:2px}",
    ".rht-lbbar{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px;justify-content:center}",
    ".rht-btn{display:inline-flex;align-items:center;gap:6px;height:32px;padding:0 12px;border-radius:999px;border:1px solid var(--border-2,#543c61);background:var(--surface,#1b0f24);color:var(--text,#fff);font:500 12.5px/1 var(--font-ui,system-ui,sans-serif);cursor:pointer;white-space:nowrap;text-decoration:none}",
    ".rht-btn:hover,.rht-btn:focus-visible{border-color:var(--accent,#f21d80);color:var(--accent,#f21d80);outline:none}",
    ".rht-btn.pri{background:var(--accent,#f21d80);border-color:var(--accent,#f21d80);color:var(--accent-fg,#fff)}",
    ".rht-btn.pri:hover{filter:brightness(1.08);color:var(--accent-fg,#fff)}",
    /* Use in… menu */
    ".rht-menu{position:fixed;z-index:1200;min-width:220px;max-width:min(300px,calc(100vw - 24px));max-height:min(70vh,520px);overflow:auto;padding:6px;border-radius:14px;background:var(--surface,#1b0f24);color:var(--text,#fff);border:1px solid var(--border-2,#543c61);box-shadow:var(--shadow-lg,0 12px 36px -12px rgba(0,0,0,.6));font:13px/1.3 var(--font-ui,system-ui,sans-serif);animation:rht-in .14s ease-out}",
    ".rht-menu h4{margin:4px 8px 6px;font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--text-muted,#c6b7ce);font-weight:600}",
    ".rht-menu button{display:flex;width:100%;align-items:center;gap:10px;padding:8px 10px;border:0;border-radius:9px;background:none;color:inherit;font:inherit;text-align:left;cursor:pointer}",
    ".rht-menu button:hover,.rht-menu button:focus-visible{background:var(--surface-3,#32203f);outline:none}",
    ".rht-menu button small{display:block;color:var(--text-muted,#c6b7ce);font-size:11.5px;margin-top:2px}",
    ".rht-menu .rht-dot{width:6px;height:6px;border-radius:50%;background:var(--accent,#f21d80);flex:none}",
    "@media (max-width:480px){.rht-menu{left:8px!important;right:8px!important;top:auto!important;bottom:calc(8px + env(safe-area-inset-bottom));max-width:none;width:auto;max-height:62vh}}",
    /* toast and the comparing pill */
    ".rht-toast{position:fixed;left:50%;bottom:calc(22px + env(safe-area-inset-bottom));transform:translate(-50%,8px);z-index:1300;max-width:calc(100vw - 32px);padding:9px 16px;border-radius:999px;background:var(--contrast-bg,#faf6f8);color:var(--contrast-fg,#24112f);font:500 13px/1.3 var(--font-ui,system-ui,sans-serif);box-shadow:var(--shadow-lg,0 12px 36px -12px rgba(0,0,0,.6));opacity:0;pointer-events:none;transition:opacity .18s,transform .18s}",
    ".rht-toast.show{opacity:1;transform:translate(-50%,0)}",
    ".rht-pill{position:fixed;left:50%;bottom:calc(16px + env(safe-area-inset-bottom));transform:translateX(-50%);z-index:1100;display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:center;max-width:calc(100vw - 24px);padding:8px 8px 8px 16px;border-radius:999px;background:var(--surface,#1b0f24);color:var(--text,#fff);border:1px solid var(--accent,#f21d80);box-shadow:var(--shadow-lg,0 12px 36px -12px rgba(0,0,0,.6));font:500 13px/1.3 var(--font-ui,system-ui,sans-serif);animation:rht-in .16s ease-out}",
    ".rht-pill b{color:var(--accent,#f21d80)}",
    ".rht-pill .rht-btn{height:28px}",
    "@media (max-width:480px){.rht-pill{border-radius:16px;padding:10px 12px;left:8px;right:8px;transform:none;max-width:none}}",
    /* share dialog */
    ".rht-share-ov{position:fixed;inset:0;z-index:1280;background:rgba(12,6,18,.72);display:flex;align-items:center;justify-content:center;padding:16px;backdrop-filter:blur(6px);animation:rht-in .14s ease-out}",
    ".rht-share-box{width:min(460px,100%);border-radius:20px;background:var(--surface,#1b0f24);color:var(--text,#fff);border:1px solid var(--border-2,#543c61);padding:20px;display:flex;flex-direction:column;gap:12px;box-shadow:var(--shadow-lg,0 16px 48px rgba(0,0,0,.65));font:13.5px/1.4 var(--font-ui,system-ui,sans-serif)}",
    ".rht-share-hd{display:flex;align-items:center;justify-content:space-between;gap:10px}",
    ".rht-share-hd h3{margin:0;font:700 16px/1.2 var(--font-display,sans-serif)}",
    ".rht-share-in{width:100%;box-sizing:border-box;padding:9px 12px;border-radius:11px;border:1px solid var(--border,#402a4d);background:var(--bg,#120919);color:var(--text,#fff);font:13.5px/1.35 inherit}",
    ".rht-share-chk{display:flex;align-items:center;gap:8px;font-size:13px;cursor:pointer}",
    ".rht-share-chk input{accent-color:var(--accent,#f21d80);width:16px;height:16px}",
    ".rht-share-res{display:flex;gap:8px;align-items:center;padding:10px;border-radius:12px;background:var(--surface-2,#241630);border:1px solid var(--accent,#f21d80)}",
    ".rht-share-res input{flex:1;min-width:0;background:none;border:0;color:var(--text,#fff);font:12.5px var(--font-mono,monospace);outline:none}",
    /* pre-run summary */
    ".rht-sum{display:flex;align-items:center;justify-content:flex-end;gap:8px;flex-wrap:wrap;margin:8px 0 0;font:500 12px/1.3 var(--font-ui,system-ui,sans-serif);color:var(--text-muted,#c6b7ce)}",
    ".rht-sum[hidden]{display:none}",
    ".rht-sum .rht-chip{display:inline-flex;align-items:center;gap:6px;max-width:100%;padding:4px 10px;border-radius:999px;background:var(--surface-2,#241630);border:1px solid var(--border-subtle,#30203b)}",
    ".rht-sum .rht-model{color:var(--text,#fff);font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:220px}",
    ".rht-sum .rht-sep{opacity:.45}",
    ".rht-sum .rht-cost{color:var(--text,#fff);font-variant-numeric:tabular-nums}",
    ".rht-sum .rht-cost.free{color:var(--success,#68d8ab)}",
    "@media (max-width:440px){.rht-sum{justify-content:flex-start}.rht-sum .rht-model{max-width:150px}}",
    /* compare dialog */
    ".rht-cmp{position:fixed;inset:0;z-index:1250;display:flex;flex-direction:column;background:var(--paper,#120919);color:var(--text,#fff);font:13px/1.4 var(--font-ui,system-ui,sans-serif);animation:rht-in .16s ease-out}",
    ".rht-cmp-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 14px;border-bottom:1px solid var(--line,#402a4d)}",
    ".rht-cmp-head h3{margin:0 auto 0 0;font:600 15px/1.2 var(--font-ui,system-ui,sans-serif)}",
    ".rht-seg{display:inline-flex;padding:3px;border-radius:999px;background:var(--surface-2,#241630);border:1px solid var(--border-subtle,#30203b)}",
    ".rht-seg button{height:28px;padding:0 14px;border:0;border-radius:999px;background:none;color:var(--text-muted,#c6b7ce);font:600 12.5px/1 var(--font-ui,system-ui,sans-serif);cursor:pointer}",
    ".rht-seg button[aria-pressed=true]{background:var(--accent,#f21d80);color:var(--accent-fg,#fff)}",
    ".rht-x{width:34px;height:34px;border-radius:50%;border:1px solid var(--border-2,#543c61);background:var(--surface,#1b0f24);color:var(--text,#fff);display:inline-flex;align-items:center;justify-content:center;cursor:pointer}",
    ".rht-x:hover{border-color:var(--accent,#f21d80)}",
    ".rht-stage{position:relative;flex:1;min-height:0;display:flex;align-items:center;justify-content:center;padding:12px;overflow:hidden}",
    ".rht-wipe{position:relative;width:100%;height:100%;touch-action:none;user-select:none;-webkit-user-select:none;cursor:ew-resize;outline:none}",
    ".rht-wipe .rht-layer{position:absolute;inset:0;display:flex;align-items:center;justify-content:center}",
    ".rht-wipe .rht-layer :is(img,video){max-width:100%;max-height:100%;width:100%;height:100%;object-fit:contain;pointer-events:none;-webkit-user-drag:none}",
    ".rht-wipe .rht-top{clip-path:inset(0 calc(100% - var(--rht-pos,50%)) 0 0);background:var(--paper,#120919)}",
    ".rht-bar{position:absolute;top:0;bottom:0;left:var(--rht-pos,50%);width:2px;margin-left:-1px;background:#fff;box-shadow:0 0 0 1px rgba(0,0,0,.35);pointer-events:none}",
    ".rht-knob{position:absolute;top:50%;left:50%;width:40px;height:40px;margin:-20px 0 0 -20px;border-radius:50%;background:#fff;color:#24112f;display:flex;align-items:center;justify-content:center;box-shadow:0 4px 18px rgba(0,0,0,.4)}",
    ".rht-wipe:focus-visible .rht-knob{box-shadow:0 0 0 3px var(--accent,#f21d80),0 4px 18px rgba(0,0,0,.4)}",
    ".rht-tag{position:absolute;top:10px;padding:3px 10px;border-radius:999px;background:rgba(0,0,0,.6);color:#fff;font:600 11px/1.4 var(--font-ui,system-ui,sans-serif);letter-spacing:.04em;pointer-events:none;z-index:2}",
    ".rht-tag.l{left:10px}.rht-tag.r{right:10px}",
    ".rht-sbs{display:grid;grid-template-columns:1fr 1fr;gap:10px;width:100%;height:100%}",
    ".rht-pane{position:relative;min-height:0;display:flex;align-items:center;justify-content:center;border-radius:12px;background:var(--surface,#1b0f24);overflow:hidden}",
    ".rht-pane :is(img,video){max-width:100%;max-height:100%;object-fit:contain}",
    "@media (max-width:640px){.rht-sbs{grid-template-columns:1fr;grid-template-rows:1fr 1fr}}",
    ".rht-play{position:absolute;left:50%;bottom:18px;transform:translateX(-50%);z-index:3}",
    ".rht-diff{border-top:1px solid var(--line,#402a4d);padding:10px 14px calc(10px + env(safe-area-inset-bottom));display:grid;grid-template-columns:auto 1fr 1fr;gap:4px 14px;max-height:34vh;overflow:auto;background:var(--surface,#1b0f24)}",
    ".rht-diff .k{color:var(--text-muted,#c6b7ce);font-size:11px;text-transform:uppercase;letter-spacing:.06em;padding-top:2px}",
    ".rht-diff .v{min-width:0;overflow-wrap:anywhere}",
    ".rht-diff .v.p{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}",
    ".rht-diff .v.d{color:var(--accent,#f21d80)}",
    ".rht-diff .hd{font-weight:600}",
    ".rht-diff .acts{grid-column:1/-1;display:flex;gap:8px;flex-wrap:wrap;margin-top:6px}",
    "@media (max-width:440px){.rht-cmp-head{padding:8px 10px}.rht-cmp-head h3{flex-basis:100%;order:-1}.rht-diff{grid-template-columns:64px 1fr 1fr;gap:4px 8px;padding:8px 10px}}",
    "@keyframes rht-in{from{opacity:0}to{opacity:1}}",
    "@media (prefers-reduced-motion:reduce){.rht-ov,.rht-toast,.rht-menu,.rht-pill,.rht-cmp{transition:none;animation:none}}"
  ].join("\n");

  function injectCss() {
    if ($("rhtStyles")) return;
    var s = document.createElement("style");
    s.id = "rhtStyles";
    s.textContent = CSS;
    (document.head || document.documentElement).appendChild(s);
  }

  // ── toast ──────────────────────────────────────────────────────────────────────────────────
  var toastTimer = null;
  function toast(text, extra) {
    var t = $("rhtToast");
    if (!t) {
      t = el("div", "rht-toast");
      t.id = "rhtToast";
      t.setAttribute("role", "status");
      t.setAttribute("aria-live", "polite");
      document.body.appendChild(t);
    }
    t.innerHTML = "";
    t.appendChild(el("span", null, text));
    if (extra) {
      var x = el("span", null, " · " + extra);
      x.setAttribute("data-no-i18n", "");
      t.appendChild(x);
    }
    t.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function() { t.classList.remove("show"); }, 2600);
  }

  // ── what a card holds ──────────────────────────────────────────────────────────────────────
  function domMedia(card) {
    var m = card && card.querySelector(".thumb img, .thumb video");
    return m ? m.currentSrc || m.getAttribute("src") || "" : "";
  }
  function info(item, card) {
    item = item || {};
    var p = item.params || {};
    var url = (item.media_urls || [])[0] || domMedia(card);
    var mode = item.mode || (card && card.getAttribute("data-mode")) || "";
    var video = mode === "video" || (!mode && isVideoUrl(url)) || (mode !== "images" && isVideoUrl(url));
    var refs = [];
    [p.start_image].concat(p.image_refs || []).forEach(function(u) { if (u && refs.indexOf(u) < 0) refs.push(u); });
    var promptEl = card && card.querySelector(".meta .prompt");
    return {
      item: item, card: card || null, url: url, kind: video ? "video" : "image",
      prompt: item.prompt || (promptEl ? promptEl.textContent : "") || "",
      model: p.model || item.model || "", aspect: p.aspect_ratio || "",
      seed: p.seed === null || p.seed === undefined ? "" : String(p.seed),
      resolution: p.resolution || "", duration: p.duration_secs ? String(p.duration_secs) === "-1" ? "auto" : p.duration_secs + "s" : "",
      refs: refs, params: item.params || null
    };
  }
  function cardInfo(card) { return info(ITEMS.get(card), card); }
  function lbInfo() {
    if (!LB) return null;
    var i = info(LB.item, null);
    if (LB.url) i.url = LB.url;
    if (LB.mode) i.kind = LB.mode === "video" ? "video" : "image";
    return i;
  }

  // ── Recreate ───────────────────────────────────────────────────────────────────────────────
  function scrollToComposer() {
    var ta = $("stPrompt");
    var card = ta && (ta.closest(".studio-card") || ta);
    if (card && card.scrollIntoView) card.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function composerReady() { return !!($("stPrompt") && fn("stSetSubtab") && window.ST); }

  function recreate(i) {
    if (!i) return;
    if (!composerReady()) {
      handoff({ type: "recreate", item: i.item, prompt: i.prompt, kind: i.kind, refs: i.refs });
      location.href = "/studio?kind=" + i.kind;
      return;
    }
    closeLightbox();
    var item = i.item || {};
    if (item.edit && fn("evReuse")) {
      window.evReuse(item);
    } else if (item.params && fn("stReuse")) {
      window.stReuse(item);           // model, aspect, seed, resolution, length and references, after the catalog loads
    } else {
      fillPrompt(i.kind, i.prompt, i.refs);
    }
    setTimeout(scrollToComposer, 60);
    var n = i.refs.length;
    toast("Loaded into composer", n ? plural(n, ["reference", "references"], ["референс", "референса", "референсов"]) : "");
  }

  // Prompt and references only (creations made by a tool have no saved composer settings).
  function fillPrompt(kind, prompt, refs) {
    var ST = window.ST;
    var tab = kind === "video" ? refs.length ? "image_to_video" : "text_to_video" : "text_to_image";
    var apply = function() {
      var ta = $("stPrompt");
      if (!ta) return;
      ta.value = prompt || "";
      quietInput(ta);
      if (fn("stAddRefEntry")) refs.slice(0, kind === "video" ? 1 : 8).forEach(function(u) { window.stAddRefEntry(u, "image"); });
      ta.focus();
      if (fn("stUpdateEstimate")) window.stUpdateEstimate();
    };
    ST.afterApply = apply;
    window.stSetSubtab(kind, tab);
  }

  // ── Use in… ────────────────────────────────────────────────────────────────────────────────
  var IMAGE_TARGETS = [
    { id: "i2v", label: "Image to Video", sub: "Animate it as the start frame" },
    { id: "edit_image", label: "Edit Image", sub: "Use it as a reference" },
    { id: "layers", label: "Layers", sub: "Split into editable layers" },
    { id: "upscale_image", label: "Upscale Image", sub: "Sharper, larger" },
    { id: "motion_control", label: "Motion Control", sub: "Drive it with a motion clip" },
    { id: "lip_sync_photo", label: "Lip Sync", sub: "Make it talk or sing" },
    { id: "face_swap", label: "Face Swap", sub: "Swap a face into it" },
    { id: "overlay", label: "Brand Overlay Studio", sub: "Add headline, CTA and logo" },
    { id: "element", label: "Save as Element", sub: "Reuse it with @mention" },
    { id: "agent", label: "AI Agent", sub: "Ask the agent to work with it" }
  ];
  var VIDEO_TARGETS = [
    { id: "edit_video", label: "Edit Video", sub: "Change part of a clip" },
    { id: "extend_video", label: "Extend Video", sub: "Keep the clip going" },
    { id: "upscale_video", label: "Upscale Video", sub: "Increase resolution" },
    { id: "reframe_video", label: "Reframe", sub: "Resize for any format" },
    { id: "lip_sync_video", label: "Lip Sync", sub: "Sync lips to new audio" },
    { id: "clipping", label: "AI Clipping", sub: "Cut it into shorts" }
  ];

  // a tool tab on the studio page, and the file input its upload button uses
  var TOOL_ROUTES = {
    upscale_image: { kind: "image", tab: "upscale_image", input: "pheFile", label: "Upscale Image" },
    face_swap: { kind: "image", tab: "face_swap", input: "fspTargetFile", label: "Face Swap" },
    motion_control: { kind: "video", tab: "motion_control", input: "actImageFile", label: "Motion Control" },
    lip_sync_photo: { kind: "video", tab: "lip_sync", input: "plsPhotoFile", label: "Lip Sync" },
    lip_sync_video: { kind: "video", tab: "lip_sync", input: "plsVideoFile", surface: "video", label: "Lip Sync" },
    edit_video: { kind: "video", tab: "edit_video", input: "evFile", setter: "evSetClip", label: "Edit Video" },
    extend_video: { kind: "video", tab: "extend_video", input: "xvFile", label: "Extend Video" },
    upscale_video: { kind: "video", tab: "upscale_video", input: "vdeFile", label: "Upscale Video" },
    reframe_video: { kind: "video", tab: "reframe_video", input: "rfFile", label: "Reframe" }
  };

  function closeMenu() {
    var m = $("rhtMenu");
    if (m) m.remove();
    document.removeEventListener("keydown", menuKeys, true);
  }
  function menuKeys(e) {
    var m = $("rhtMenu");
    if (!m) return;
    if (e.key === "Escape") { e.stopPropagation(); closeMenu(); return; }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    var bs = Array.prototype.slice.call(m.querySelectorAll("button")), at = bs.indexOf(document.activeElement);
    var next = e.key === "ArrowDown" ? (at + 1) % bs.length : (at - 1 + bs.length) % bs.length;
    if (bs[next]) bs[next].focus();
  }

  function openUseMenu(i, anchor) {
    closeMenu();
    if (!i || !i.url) { toast("This creation has no media yet"); return; }
    var m = el("div", "rht-menu");
    m.id = "rhtMenu";
    m.setAttribute("role", "menu");
    m.appendChild(el("h4", null, "Use in…"));
    (i.kind === "video" ? VIDEO_TARGETS : IMAGE_TARGETS).forEach(function(t) {
      var b = el("button");
      b.type = "button";
      b.setAttribute("role", "menuitem");
      b.appendChild(el("span", "rht-dot"));
      var txt = el("span");
      txt.appendChild(el("span", null, t.label));
      txt.appendChild(el("small", null, t.sub));
      b.appendChild(txt);
      b.onclick = safe(function(e) {
        e.stopPropagation();
        closeMenu();
        useIn(t.id, i);
      });
      m.appendChild(b);
    });
    document.body.appendChild(m);
    var r = anchor.getBoundingClientRect(), w = m.offsetWidth, h = m.offsetHeight;
    var left = Math.min(Math.max(8, r.left), window.innerWidth - w - 8);
    var top = r.bottom + 6 + h > window.innerHeight - 8 ? Math.max(8, r.top - h - 6) : r.bottom + 6;
    m.style.left = left + "px";
    m.style.top = top + "px";
    document.addEventListener("keydown", menuKeys, true);
    var first = m.querySelector("button");
    if (first) first.focus({ preventScroll: true });
  }

  function handoff(data) {
    data.t = Date.now();
    sset("sessionStorage", HANDOFF_KEY, JSON.stringify(data));
  }

  function fileFrom(url) {
    return fetch(url, { credentials: "same-origin" }).then(function(r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.blob();
    }).then(function(blob) {
      var ext = (blob.type.split("/")[1] || (isVideoUrl(url) ? "mp4" : "png")).replace("jpeg", "jpg").replace("quicktime", "mov");
      var base = (String(url).split("?")[0].split("/").pop() || "creation").replace(/\.[a-z0-9]+$/i, "");
      return new File([blob], base + "." + ext, { type: blob.type || (isVideoUrl(url) ? "video/mp4" : "image/png") });
    });
  }

  function feedInput(inputId, url) {
    var input = $(inputId);
    if (!input || typeof DataTransfer !== "function") return Promise.reject(new Error("no input"));
    return fileFrom(url).then(function(file) {
      var dt = new DataTransfer();
      dt.items.add(file);
      input.files = dt.files;
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
  }

  function toTool(route, url) {
    closeLightbox();
    window.stSetSubtab(route.kind, route.tab);
    if (route.surface && fn("plsSetSurface")) { try { window.plsSetSurface(route.surface); } catch (e) {} }
    var done = function() { toast("Sent to " + route.label); };
    if (route.setter && fn(route.setter)) {
      window[route.setter](url);
      done();
    } else {
      feedInput(route.input, url).then(done, function() { toast("Opened — add the file in the tool"); });
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function useIn(id, i) {
    var url = i.url;
    try { document.dispatchEvent(new CustomEvent("rita:use-in", { detail: { target: id, url: url, kind: i.kind, prompt: i.prompt } })); } catch (e) {}
    if (id === "overlay") {
      if (fn("ritaOpenOverlayStudio")) { closeLightbox(); window.ritaOpenOverlayStudio(url); }
      else toast("Brand Overlay Studio is not available on this page");
      return;
    }
    if (id === "element") {
      if (fn("ritaSaveAsElement")) { closeLightbox(); window.ritaSaveAsElement({ imageUrl: url, prompt: i.prompt }); }
      else toast("Elements are not available on this page");
      return;
    }
    if (id === "layers") { location.href = "/studio/layers?image=" + encodeURIComponent(url); return; }
    if (id === "agent") {
      handoff({ type: "agent", url: url, prompt: i.prompt });
      copy(url);
      location.href = "/studio/agent";
      return;
    }
    if (id === "clipping") {
      handoff({ type: "clipping", url: url });
      copy(url);
      location.href = "/studio/clipping";
      return;
    }
    if (!composerReady()) {             // another page: carry it to the studio and finish there
      handoff({ type: "use", target: id, url: url, kind: i.kind, prompt: i.prompt });
      var r = TOOL_ROUTES[id];
      location.href = "/studio?kind=" + (r ? r.kind : id === "i2v" ? "video" : "image") + "&tab=" + (r ? r.tab : id === "i2v" ? "image_to_video" : "text_to_image");
      return;
    }
    if (id === "i2v" || id === "edit_image") {
      closeLightbox();
      var kind = id === "i2v" ? "video" : "image", tab = id === "i2v" ? "image_to_video" : "text_to_image";
      window.ST.afterApply = function() {
        if (fn("stAddRefEntry")) window.stAddRefEntry(url, "image");
        var ta = $("stPrompt");
        if (ta) ta.focus();
      };
      window.stSetSubtab(kind, tab);
      setTimeout(scrollToComposer, 60);
      toast(id === "i2v" ? "Added as the start frame" : "Added as a reference");
      return;
    }
    if (TOOL_ROUTES[id]) toTool(TOOL_ROUTES[id], url);
  }

  function copy(text) {
    try { if (navigator.clipboard) navigator.clipboard.writeText(text).catch(function() {}); } catch (e) {}
  }

  function resumeHandoff() {
    var raw = sget("sessionStorage", HANDOFF_KEY);
    if (!raw) return;
    var h;
    try { h = JSON.parse(raw); } catch (e) { h = null; }
    if (!h || Date.now() - (h.t || 0) > 10 * 60 * 1000) { sdel("sessionStorage", HANDOFF_KEY); return; }
    if ((h.type === "recreate" || h.type === "use") && onStudio() && composerReady()) {
      sdel("sessionStorage", HANDOFF_KEY);
      setTimeout(safe(function() {
        if (h.type === "recreate") recreate(info(h.item, null));
        else useIn(h.target, { url: h.url, kind: h.kind, prompt: h.prompt || "", refs: [] });
      }), 300);
    } else if ((h.type === "agent" && location.pathname.indexOf("/studio/agent") === 0) || (h.type === "clipping" && location.pathname === "/studio/clipping")) {
      sdel("sessionStorage", HANDOFF_KEY);
      setTimeout(function() { toast("Media link copied — paste it here"); }, 400);
    }
  }

  // ── Compare ────────────────────────────────────────────────────────────────────────────────
  function clearPick() {
    if (CMP.a && CMP.a.card) CMP.a.card.classList.remove("rht-picked");
    CMP.a = null;
    var p = $("rhtPill");
    if (p) p.remove();
    Array.prototype.forEach.call(document.querySelectorAll(".rht-ib.on"), function(b) { b.classList.remove("on"); });
  }

  function startCompare(i) {
    if (!i || !i.url) { toast("This creation has no media yet"); return; }
    if (CMP.a) {
      var a = CMP.a;
      if (a.url === i.url) { clearPick(); return; }      // the same card again: cancel
      clearPick();
      closeLightbox();
      openCompare(a, i);
      return;
    }
    closeLightbox();
    CMP.a = i;
    if (i.card) {
      i.card.classList.add("rht-picked");
      var b = i.card.querySelector('.rht-ib[data-rht="compare"]');
      if (b) b.classList.add("on");
    }
    var pill = el("div", "rht-pill");
    pill.id = "rhtPill";
    pill.setAttribute("role", "status");
    var txt = el("span");
    txt.appendChild(el("b", null, "Comparing 1/2"));
    txt.appendChild(el("span", null, " — pick a second creation or compare with input reference"));
    pill.appendChild(txt);
    if (i.refs.length) {
      var vs = el("button", "rht-btn pri", "Compare vs Input");
      vs.type = "button";
      vs.onclick = safe(function() {
        var a = CMP.a;
        clearPick();
        openCompare({ url: a.refs[0], kind: "image", prompt: "", model: "Input", aspect: "", seed: "", refs: [], item: null, isInput: true }, a);
      });
      pill.appendChild(vs);
    }
    var cancel = el("button", "rht-btn", "Cancel");
    cancel.type = "button";
    cancel.onclick = clearPick;
    pill.appendChild(cancel);
    document.body.appendChild(pill);
  }

  function media(i, cls) {
    var m;
    if (i.kind === "video") {
      m = document.createElement("video");
      m.src = i.url;
      m.muted = true;
      m.loop = true;
      m.playsInline = true;
      m.preload = "auto";
    } else {
      m = document.createElement("img");
      m.src = i.url;
      m.alt = "";
      m.draggable = false;
    }
    if (cls) m.className = cls;
    return m;
  }

  function linkVideos(vids, btn) {
    if (!vids.length) return;
    var busy = false;
    function mirror(src, act) {
      if (busy) return;
      busy = true;
      vids.forEach(function(v) {
        if (v === src) return;
        try {
          if (Math.abs(v.currentTime - src.currentTime) > 0.15) v.currentTime = src.currentTime;
          if (act === "play") { var p = v.play(); if (p && p.catch) p.catch(function() {}); }
          if (act === "pause") v.pause();
        } catch (e) {}
      });
      busy = false;
      setLabel();
    }
    function setLabel() { if (btn) btn.textContent = vids[0].paused ? "Play both" : "Pause both"; }
    vids.forEach(function(v) {
      v.addEventListener("play", function() { mirror(v, "play"); });
      v.addEventListener("pause", function() { mirror(v, "pause"); });
      v.addEventListener("seeked", function() { mirror(v, "seek"); });
    });
    if (btn) {
      btn.onclick = function() {
        var go = vids[0].paused;
        vids.forEach(function(v) {
          if (go) { var p = v.play(); if (p && p.catch) p.catch(function() {}); } else v.pause();
        });
        setTimeout(setLabel, 30);
      };
      setLabel();
    }
  }

  function openCompare(a, b) {
    closeCompare();
    var box = el("div", "rht-cmp");
    box.id = "rhtCmp";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-label", "Compare");
    var head = el("div", "rht-cmp-head");
    head.appendChild(el("h3", null, "Compare"));
    var seg = el("div", "rht-seg");
    seg.setAttribute("role", "group");
    seg.setAttribute("aria-label", "Compare mode");
    var bWipe = el("button", null, "Wipe"), bSide = el("button", null, "Side by Side");
    bWipe.type = bSide.type = "button";
    seg.appendChild(bWipe);
    seg.appendChild(bSide);
    head.appendChild(seg);
    var x = el("button", "rht-x");
    x.type = "button";
    x.title = "Close";
    x.setAttribute("aria-label", "Close");
    x.innerHTML = icon("close", 16);
    x.onclick = closeCompare;
    head.appendChild(x);
    box.appendChild(head);

    var stage = el("div", "rht-stage");
    box.appendChild(stage);
    box.appendChild(diffStrip(a, b));
    document.body.appendChild(box);
    document.documentElement.style.overflow = "hidden";

    var mode = sget("localStorage", "rita_compare_mode") === "side" ? "side" : "wipe";
    function render() {
      stage.innerHTML = "";
      bWipe.setAttribute("aria-pressed", String(mode === "wipe"));
      bSide.setAttribute("aria-pressed", String(mode === "side"));
      if (mode === "wipe") renderWipe(stage, a, b); else renderSide(stage, a, b);
    }
    bWipe.onclick = function() { mode = "wipe"; sset("localStorage", "rita_compare_mode", mode); render(); };
    bSide.onclick = function() { mode = "side"; sset("localStorage", "rita_compare_mode", mode); render(); };
    render();
    document.addEventListener("keydown", cmpKeys, true);
    x.focus({ preventScroll: true });
  }

  function cmpKeys(e) {
    if (e.key === "Escape" && $("rhtCmp")) { e.stopPropagation(); e.preventDefault(); closeCompare(); }
  }

  function closeCompare() {
    var c = $("rhtCmp");
    if (!c) return;
    Array.prototype.forEach.call(c.querySelectorAll("video"), function(v) { try { v.pause(); } catch (e) {} });
    c.remove();
    document.documentElement.style.overflow = "";
    document.removeEventListener("keydown", cmpKeys, true);
  }

  function sideLabel(i, fallback) { return i.isInput ? "Input" : fallback; }

  function renderWipe(stage, a, b) {
    var w = el("div", "rht-wipe");
    w.tabIndex = 0;
    w.setAttribute("role", "slider");
    w.setAttribute("aria-label", "Wipe position");
    w.setAttribute("aria-valuemin", "0");
    w.setAttribute("aria-valuemax", "100");
    var under = el("div", "rht-layer"), top = el("div", "rht-layer rht-top");
    var mb = media(b), ma = media(a);
    under.appendChild(mb);
    top.appendChild(ma);
    w.appendChild(under);
    w.appendChild(top);
    var bar = el("div", "rht-bar"), knob = el("div", "rht-knob");
    knob.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 6-6 6 6 6M15 6l6 6-6 6"/></svg>';
    bar.appendChild(knob);
    w.appendChild(bar);
    w.appendChild(el("span", "rht-tag l", sideLabel(a, "Before")));
    w.appendChild(el("span", "rht-tag r", sideLabel(b, "After")));
    stage.appendChild(w);
    var pos = 50;
    function set(p) {
      pos = Math.max(0, Math.min(100, p));
      w.style.setProperty("--rht-pos", pos + "%");
      w.setAttribute("aria-valuenow", String(Math.round(pos)));
    }
    set(50);
    var dragging = false;
    function at(e) {
      var r = w.getBoundingClientRect();
      return r.width ? (e.clientX - r.left) / r.width * 100 : 50;
    }
    w.addEventListener("pointerdown", function(e) {
      dragging = true;
      try { w.setPointerCapture(e.pointerId); } catch (er) {}
      set(at(e));
      w.focus({ preventScroll: true });
    });
    w.addEventListener("pointermove", function(e) { if (dragging) set(at(e)); });
    function stop(e) {
      dragging = false;
      try { w.releasePointerCapture(e.pointerId); } catch (er) {}
    }
    w.addEventListener("pointerup", stop);
    w.addEventListener("pointercancel", stop);
    w.addEventListener("keydown", function(e) {
      var step = e.shiftKey ? 10 : 2;
      if (e.key === "ArrowLeft") set(pos - step);
      else if (e.key === "ArrowRight") set(pos + step);
      else if (e.key === "Home") set(0);
      else if (e.key === "End") set(100);
      else return;
      e.preventDefault();
    });
    var vids = [ma, mb].filter(function(m) { return m.tagName === "VIDEO"; });
    if (vids.length) {
      var play = el("button", "rht-btn pri rht-play");
      play.type = "button";
      stage.appendChild(play);
      linkVideos(vids, play);
    }
  }

  function renderSide(stage, a, b) {
    var g = el("div", "rht-sbs");
    var ma = media(a), mb = media(b);
    [[a, ma, "Before"], [b, mb, "After"]].forEach(function(x) {
      var pane = el("div", "rht-pane");
      pane.appendChild(x[1]);
      pane.appendChild(el("span", "rht-tag l", sideLabel(x[0], x[2])));
      g.appendChild(pane);
    });
    stage.appendChild(g);
    var vids = [ma, mb].filter(function(m) { return m.tagName === "VIDEO"; });
    vids.forEach(function(v) { v.controls = true; });
    if (vids.length) {
      var play = el("button", "rht-btn pri rht-play");
      play.type = "button";
      stage.appendChild(play);
      linkVideos(vids, play);
    }
  }

  function diffStrip(a, b) {
    var d = el("div", "rht-diff");
    function row(k, va, vb, cls) {
      d.appendChild(el("div", "k", k));
      var same = String(va || "") === String(vb || "");
      [va, vb].forEach(function(v) {
        var c = el("div", "v" + (cls ? " " + cls : "") + (same ? "" : " d"), v === "" || v === null || v === undefined ? "—" : String(v));
        c.setAttribute("data-no-i18n", "");
        if (cls === "p" && v) c.title = String(v);
        d.appendChild(c);
      });
    }
    d.appendChild(el("div", "k", ""));
    d.appendChild(el("div", "v hd", sideLabel(a, "A")));
    d.appendChild(el("div", "v hd", sideLabel(b, "B")));
    row("Model", a.model, b.model);
    row("Aspect", a.aspect, b.aspect);
    row("Seed", a.seed, b.seed);
    row("Prompt", a.prompt, b.prompt, "p");
    var acts = el("div", "acts");
    [[a, "Recreate A"], [b, "Recreate B"]].forEach(function(x) {
      if (x[0].isInput || !(x[0].params || x[0].prompt)) return;
      var btn = el("button", "rht-btn", x[1]);
      btn.type = "button";
      btn.onclick = safe(function() { closeCompare(); recreate(x[0]); });
      acts.appendChild(btn);
    });
    if (acts.firstChild) d.appendChild(acts);
    return d;
  }

  // ── buttons on cards and in the lightbox ───────────────────────────────────────────────────
  function closeLightbox() {
    var lb = $("stLightbox");
    if (lb && lb.classList.contains("open") && fn("closeLightbox")) window.closeLightbox();
  }

  function iconBtn(action, title) {
    var b = el("button", "rht-ib");
    b.type = "button";
    b.setAttribute("data-rht", action);
    b.title = title;
    b.setAttribute("aria-label", title);
    b.innerHTML = icon(action);
    return b;
  }

  // ── Client Review share link modal ────────────────────────────────────────────────────────
  function openShareModal(i) {
    if (!i || !i.url) return;
    var old = $("rhtShareOv");
    if (old) old.remove();
    var brand = typeof window.ritaGetActiveBrand === "function" ? window.ritaGetActiveBrand() : null;
    var ov = el("div", "rht-share-ov");
    ov.id = "rhtShareOv";
    var box = el("div", "rht-share-box");
    var hd = el("div", "rht-share-hd");
    hd.appendChild(el("h3", null, "Share for Client Review"));
    var closeBtn = el("button", "rht-x");
    closeBtn.type = "button";
    closeBtn.setAttribute("aria-label", "Close");
    closeBtn.innerHTML = icon("close", 15);
    closeBtn.onclick = function() { ov.remove(); };
    hd.appendChild(closeBtn);
    box.appendChild(hd);

    var titleIn = el("input", "rht-share-in");
    titleIn.placeholder = "Deliverable title";
    titleIn.value = (i.prompt || "").slice(0, 64) || "Campaign Deliverable";
    box.appendChild(titleIn);

    var clientIn = el("input", "rht-share-in");
    clientIn.placeholder = "Client name (optional)";
    box.appendChild(clientIn);

    var noteIn = el("textarea", "rht-share-in");
    noteIn.rows = 2;
    noteIn.placeholder = "Creative note for the client (optional)";
    box.appendChild(noteIn);

    var wmLbl = el("label", "rht-share-chk");
    var wmChk = document.createElement("input");
    wmChk.type = "checkbox";
    wmChk.checked = true;
    wmLbl.appendChild(wmChk);
    wmLbl.appendChild(el("span", null, "Show diagonal preview watermark"));
    box.appendChild(wmLbl);

    var dlLbl = el("label", "rht-share-chk");
    var dlChk = document.createElement("input");
    dlChk.type = "checkbox";
    dlChk.checked = true;
    dlLbl.appendChild(dlChk);
    dlLbl.appendChild(el("span", null, "Allow client download"));
    box.appendChild(dlLbl);

    var resBox = el("div");
    box.appendChild(resBox);

    var row = el("div");
    row.style.cssText = "display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap";
    var createBtn = el("button", "rht-btn pri", "Create Review Link");
    createBtn.type = "button";
    createBtn.onclick = function() {
      createBtn.disabled = true;
      createBtn.textContent = "Creating…";
      fetch("/studio/api/shares", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: titleIn.value.trim() || "Campaign Deliverable",
          client_name: clientIn.value.trim(),
          note: noteIn.value.trim(),
          media_url: i.url,
          media_type: i.kind,
          prompt: i.prompt || "",
          model: i.model || "",
          brand_name: (brand && brand.name) || "RITA STUDIO",
          watermark: wmChk.checked,
          allow_download: dlChk.checked
        })
      }).then(function(r) { return r.json().then(function(d) { return { ok: r.ok, d: d }; }); })
        .then(function(res) {
          createBtn.disabled = false;
          createBtn.textContent = "Create Review Link";
          if (!res.ok || !res.d.url) {
            toast((res.d && res.d.error && res.d.error.message) || "Could not create share link.");
            return;
          }
          var full = location.origin + res.d.url;
          resBox.innerHTML = "";
          var wrap = el("div", "rht-share-res");
          var urlIn = document.createElement("input");
          urlIn.readOnly = true;
          urlIn.value = full;
          var copyBtn = el("button", "rht-btn pri", "Copy");
          copyBtn.type = "button";
          copyBtn.onclick = function() {
            urlIn.select();
            if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(full).catch(function() {});
            toast("Review link copied");
          };
          var openA = el("a", "rht-btn", "Open");
          openA.href = full;
          openA.target = "_blank";
          openA.rel = "noopener";
          wrap.appendChild(urlIn);
          wrap.appendChild(copyBtn);
          wrap.appendChild(openA);
          resBox.appendChild(wrap);
          toast("Client review link ready");
        }).catch(function() {
          createBtn.disabled = false;
          createBtn.textContent = "Create Review Link";
          toast("Network error");
        });
    };
    row.appendChild(createBtn);
    box.appendChild(row);
    ov.appendChild(box);
    ov.addEventListener("click", function(ev) { if (ev.target === ov) ov.remove(); });
    document.body.appendChild(ov);
    titleIn.focus();
  }

  function decorate(card) {
    if (!card || card.nodeType !== 1 || !card.classList.contains("studio-item")) return;
    var thumb = card.querySelector(".thumb");
    if (!thumb || !thumb.classList.contains("clickable") || thumb.querySelector(".rht-ov")) return;
    var i = cardInfo(card);
    if (!i.url) return;
    var ov = el("div", "rht-ov");
    if (i.params || i.prompt) ov.appendChild(iconBtn("recreate", "Recreate"));
    ov.appendChild(iconBtn("use", "Use in…"));
    var cmp = iconBtn("compare", "Compare");
    if (CMP.a && CMP.a.card === card) cmp.classList.add("on");
    ov.appendChild(cmp);
    ov.appendChild(iconBtn("share", "Share for review"));
    thumb.appendChild(ov);
  }

  function decorateLightbox() {
    var body = $("stLightboxBody");
    if (!body || !LB || body.querySelector(".rht-lbbar")) return;
    var i = lbInfo();
    var bar = el("div", "rht-lbbar");
    function add(action, label) {
      var b = el("button", "rht-btn");
      b.type = "button";
      b.setAttribute("data-rht", action);
      b.setAttribute("data-rht-lb", "1");
      b.innerHTML = icon(action);
      b.appendChild(el("span", null, label));
      bar.appendChild(b);
    }
    if (i.params || i.prompt) add("recreate", "Recreate");
    add("use", "Use in…");
    add("compare", "Compare");
    add("share", "Share");
    body.appendChild(bar);
  }

  function onClick(e) {
    var b = e.target.closest && e.target.closest("[data-rht]");
    if (!b) {
      var m = $("rhtMenu");
      if (m && !m.contains(e.target)) closeMenu();
      return;
    }
    e.stopPropagation();
    e.preventDefault();
    var action = b.getAttribute("data-rht");
    var i = b.hasAttribute("data-rht-lb") ? lbInfo() : cardInfo(b.closest(".studio-item"));
    if (!i) return;
    if (action === "recreate") recreate(i);
    else if (action === "use") { if ($("rhtMenu")) closeMenu(); else openUseMenu(i, b); }
    else if (action === "compare") startCompare(i);
    else if (action === "share") openShareModal(i);
  }

  // ── remember each card's item (wrap the builders in shared.js) ─────────────────────────────
  function wrapBuilders() {
    var build = fn("buildItemEl");
    if (build && !build.__rht) {
      var wrapped = function(item) {
        var card = build.apply(this, arguments);
        try { if (card && item) { ITEMS.set(card, item); decorate(card); } } catch (e) {}
        return card;
      };
      wrapped.__rht = true;
      window.buildItemEl = wrapped;
    }
    var open = fn("openLightbox");
    if (open && !open.__rht) {
      var wrappedOpen = function(url, mode, item) {
        var out = open.apply(this, arguments);
        try { LB = { url: url, mode: mode, item: item || null }; decorateLightbox(); } catch (e) {}
        return out;
      };
      wrappedOpen.__rht = true;
      window.openLightbox = wrappedOpen;
    }
    // clear the draft once the job was accepted: an image came back, or a video job started
    var upd = fn("updateGalleryItemByGenId");
    if (upd && !upd.__rht) {
      var wrappedUpd = function(genId, mode, urls, failed) {
        if (!failed && urls && urls.length) draftSubmitted();
        return upd.apply(this, arguments);
      };
      wrappedUpd.__rht = true;
      window.updateGalleryItemByGenId = wrappedUpd;
    }
    var poll = fn("pollVideo");
    if (poll && !poll.__rht) {
      var wrappedPoll = function() {
        draftSubmitted();
        return poll.apply(this, arguments);
      };
      wrappedPoll.__rht = true;
      window.pollVideo = wrappedPoll;
    }
    var gen = fn("stGenerate");
    if (gen && !gen.__rht) {
      var wrappedGen = function() {
        DRAFT.pending = { key: draftKey(), at: Date.now() };
        return gen.apply(this, arguments);
      };
      wrappedGen.__rht = true;
      window.stGenerate = wrappedGen;
    }
  }

  function watchCards() {
    Array.prototype.forEach.call(document.querySelectorAll(".studio-item"), decorate);
    new MutationObserver(function(list) {
      list.forEach(function(m) {
        m.addedNodes.forEach(function(n) {
          if (n.nodeType !== 1) return;
          if (n.classList.contains("studio-item")) decorate(n);
          else if (n.classList.contains("thumb") && n.parentNode) decorate(n.parentNode);
          else if (n.querySelectorAll) Array.prototype.forEach.call(n.querySelectorAll(".studio-item"), decorate);
        });
      });
    }).observe(document.body, { childList: true, subtree: true });
  }

  // ── pre-run model and cost line ────────────────────────────────────────────────────────────
  var SUM = { box: null, timer: null, cache: {}, fetchTimer: null, seq: 0 };

  function sumValue(id) {
    var n = $(id);
    return n && n.style.display !== "none" && !n.disabled ? n.value : "";
  }

  function buildSummary() {
    var btn = $("stGenBtn");
    if (!btn || $("rhtSum")) return;
    var row = btn.closest(".studio-row") || btn.parentNode;
    var box = el("div", "rht-sum");
    box.id = "rhtSum";
    box.setAttribute("aria-live", "polite");
    var chip = el("span", "rht-chip");
    var model = el("span", "rht-model");
    model.setAttribute("data-no-i18n", "");
    var spec = el("span", "rht-spec");
    spec.setAttribute("data-no-i18n", "");
    var cost = el("span", "rht-cost");
    chip.appendChild(model);
    chip.appendChild(el("span", "rht-sep", "·"));
    chip.appendChild(spec);
    chip.appendChild(el("span", "rht-sep", "·"));
    chip.appendChild(cost);
    box.appendChild(chip);
    row.parentNode.insertBefore(box, row.nextSibling);
    SUM.box = box;
    SUM.model = model;
    SUM.spec = spec;
    SUM.cost = cost;

    var watch = ["stModelLbl", "stGenPrice", "stEstPrice"].map($).filter(Boolean);
    var mo = new MutationObserver(scheduleSummary);
    watch.forEach(function(n) { mo.observe(n, { childList: true, characterData: true, subtree: true }); });
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-st-kind", "data-st-sub", "data-st-grp"] });
    ["stAspect", "stResolution", "stDuration", "stN", "stImgRes", "stImgQuality"].forEach(function(id) {
      var n = $(id);
      if (n) n.addEventListener("change", scheduleSummary);
    });
    scheduleSummary();
  }

  function scheduleSummary() {
    clearTimeout(SUM.timer);
    SUM.timer = setTimeout(safe(renderSummary), 120);
  }

  function renderSummary() {
    var ST = window.ST, box = SUM.box;
    if (!box) return;
    var gen = $("stGenView");
    var show = ST && ST.provider && (ST.kind === "image" || ST.kind === "video") && (!gen || gen.style.display !== "none");
    box.hidden = !show;
    if (!show) return;
    SUM.model.textContent = (ST.model && ST.model.label) || ($("stModelLbl") || {}).textContent || "—";
    SUM.model.title = ST.provider.slug || "";
    var parts = [];
    var aspect = sumValue("stAspect");
    if (aspect) parts.push(aspect === "auto" ? tr("Auto") : aspect);
    if (ST.kind === "video") {
      var res = sumValue("stResolution"), dur = sumValue("stDuration");
      if (res) parts.push(res);
      if (dur) parts.push(dur === "auto" ? tr("Auto") : dur + "s");
    } else {
      var ir = sumValue("stImgRes");
      if (ir) parts.push(ir);
    }
    var n = parseInt(sumValue("stN"), 10);
    if (n > 1) parts.push("×" + n);
    SUM.spec.textContent = parts.join(" · ") || "—";

    var local = String(ST.provider.slug || "").indexOf("local/") === 0;
    var price = (($("stGenPrice") || {}).textContent || "").trim();
    SUM.cost.classList.toggle("free", local);
    if (local) {
      SUM.cost.textContent = "Local GPU · Free";
    } else if (price) {
      SUM.cost.textContent = "Est. " + price;
    } else if (!fn("stUpdateEstimate")) {
      fetchEstimate();
    } else {
      SUM.cost.textContent = "Estimate on run";
    }
  }

  // Only used where the composer does not price the run itself. One request per distinct setting, debounced.
  function fetchEstimate() {
    var ST = window.ST;
    var qs = "kind=" + encodeURIComponent(ST.kind) + "&model=" + encodeURIComponent(ST.provider.slug) + "&aspect_ratio=" + encodeURIComponent(sumValue("stAspect"));
    if (ST.kind === "video") qs += "&duration_secs=" + encodeURIComponent(sumValue("stDuration") || 8) + "&resolution=" + encodeURIComponent(sumValue("stResolution") || "720p");
    if (SUM.cache[qs] !== undefined) { SUM.cost.textContent = SUM.cache[qs] || "Estimate on run"; return; }
    SUM.cost.textContent = "Estimate on run";
    clearTimeout(SUM.fetchTimer);
    var seq = ++SUM.seq;
    SUM.fetchTimer = setTimeout(function() {
      fetch("/studio/api/estimate?" + qs).then(function(r) { return r.json(); }).then(function(d) {
        var v = d && d.available && typeof d.total === "number" ? "Est. $" + (d.total < 0.01 ? d.total.toFixed(4) : d.total.toFixed(2)) : "";
        SUM.cache[qs] = v;
        if (seq === SUM.seq) SUM.cost.textContent = v || "Estimate on run";
      }).catch(function() { SUM.cache[qs] = ""; });
    }, 500);
  }

  // ── drafts ─────────────────────────────────────────────────────────────────────────────────
  var DRAFT = { timer: null, key: null, pending: null, mute: 0 };

  // Our own refills fire "input" too (the rich prompt editor listens for it); they are not drafts.
  function quietInput(ta) {
    DRAFT.mute++;
    try { ta.dispatchEvent(new Event("input", { bubbles: true })); } catch (e) {}
    DRAFT.mute--;
  }

  function draftKey() {
    var ST = window.ST || {};
    var kind = ST.kind || "video", tab = ST.subtab || "text_to_video";
    return DRAFT_PREFIX + String(kind).replace(/\W/g, "") + "_" + String(tab).replace(/\W/g, "");
  }

  function saveDraft() {
    var ta = $("stPrompt");
    if (!ta) return;
    var k = draftKey(), v = ta.value;
    if (v.trim()) sset("localStorage", k, JSON.stringify({ v: v, t: Date.now() }));
    else sdel("localStorage", k);
  }

  function readDraft(k) {
    var raw = sget("localStorage", k);
    if (!raw) return "";
    try {
      var d = JSON.parse(raw);
      if (d && Date.now() - (d.t || 0) < 14 * 24 * 3600 * 1000) return String(d.v || "");
    } catch (e) {}
    sdel("localStorage", k);
    return "";
  }

  function restoreDraft() {
    var ta = $("stPrompt");
    if (!ta) return;
    var k = draftKey();
    if (k === DRAFT.key) return;
    DRAFT.key = k;
    if (ta.value.trim() || (window.ST && window.ST.pendingReuse)) return;
    var v = readDraft(k);
    if (!v) return;
    ta.value = v;
    quietInput(ta);
    toast("Draft restored");
  }

  function draftSubmitted() {
    var p = DRAFT.pending;
    if (!p || Date.now() - p.at > 15 * 60 * 1000) return;
    DRAFT.pending = null;
    clearTimeout(DRAFT.timer);
    sdel("localStorage", p.key);
  }

  function watchDrafts() {
    var ta = $("stPrompt");
    if (!ta) return;
    ta.addEventListener("input", function(e) {
      if (DRAFT.mute) return;                 // typing reaches here as a synthetic event from the rich editor
      clearTimeout(DRAFT.timer);
      DRAFT.timer = setTimeout(saveDraft, 400);
    });
    window.addEventListener("pagehide", function() { if (DRAFT.timer) { clearTimeout(DRAFT.timer); saveDraft(); } });
    new MutationObserver(function() { setTimeout(restoreDraft, 250); })
      .observe(document.documentElement, { attributes: true, attributeFilter: ["data-st-kind", "data-st-sub"] });
    setTimeout(restoreDraft, 400);
  }

  // ── start ──────────────────────────────────────────────────────────────────────────────────
  var init = safe(function() {
    if (init.done) return;
    init.done = true;
    injectCss();
    wrapBuilders();
    document.addEventListener("click", safe(onClick), true);
    window.addEventListener("resize", closeMenu);
    window.addEventListener("scroll", function(e) {
      var m = $("rhtMenu");
      if (m && !(e.target && e.target.nodeType === 1 && m.contains(e.target))) closeMenu();
    }, true);
    if (document.body) watchCards();
    buildSummary();
    watchDrafts();
    resumeHandoff();
  });

  window.RitaHistoryTools = { recreate: recreate, compare: openCompare, useIn: useIn, toast: toast };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
