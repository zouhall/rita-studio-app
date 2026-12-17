// Elements Studio: saved characters, locations, props, styles and voices you call into any prompt with @handle.
// Loaded with `defer` on the create page and the AI Agent, after the composer scripts. It replaces the composer's
// Element stubs (open.js / agent.html) and owns the Element modal, Assets > Elements, and the @mention menu.
(function() {
  "use strict";

  var API = "/studio/api/elements";
  var MAX_REFS = 4;
  var STALE_MS = 60e3;
  var CATS = [
    { id: "character", tag: "characters", label: "Character / Casting", short: "Characters", one: "Character",
      icon: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>' },
    { id: "location", tag: "scenes", label: "Location", short: "Locations", one: "Location",
      icon: '<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>' },
    { id: "prop", tag: "items", label: "Prop", short: "Props", one: "Prop",
      icon: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5L12 12l8-4.5M12 12v9"/>' },
    { id: "style", tag: "styles", label: "Style", short: "Styles", one: "Style",
      icon: '<path d="M12 3a9 9 0 1 0 0 18c1.1 0 2-.9 2-2 0-.5-.2-1-.5-1.3-.3-.4-.5-.8-.5-1.3 0-1.1.9-2 2-2h2.4A4.6 4.6 0 0 0 22 9.8C22 6 17.5 3 12 3z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="15" cy="7" r="1"/>' },
    { id: "voice", tag: "voices", label: "Voice", short: "Voices", one: "Voice",
      icon: '<path d="M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3z"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>' }
  ];
  var CAT = {};
  CATS.forEach(function(c) { CAT[c.id] = c; });
  var TAG_CAT = { characters: "character", animals: "character", scenes: "location", items: "prop", costumes: "prop",
    styles: "style", effects: "style", voices: "voice" };

  var ST = window.ST || (window.ST = { elements: [], elementsLoaded: false, refs: [] });
  var IS_AGENT = !!document.getElementById("agPrompt");

  // ── small helpers ────────────────────────────────────────────────────────────────────
  function T(s) { return typeof window.ohT === "function" ? window.ohT(s) : s; }
  function fmt(s, vars) { return T(s).replace(/\{(\w+)\}/g, function(m, k) { return vars[k] == null ? m : vars[k]; }); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function(c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function svg(d, size) {
    return '<svg width="' + (size || 16) + '" height="' + (size || 16) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + d + "</svg>";
  }
  var ICON = {
    plus: '<path d="M12 5v14M5 12h14"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>',
    edit: '<path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16z"/>',
    star: '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
    upload: '<path d="M12 15V4M7.5 8.5L12 4l4.5 4.5M5 20h14"/>',
    lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
    sparkle: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/>',
    at: '<circle cx="12" cy="12" r="4"/><path d="M16 8v5a3 3 0 0 0 6 0v-1a10 10 0 1 0-4 8"/>',
    history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/>'
  };
  function slugify(s) {
    return String(s || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
      .replace(/[^a-z0-9_-]+/g, "-").replace(/^[-_]+|[-_]+$/g, "").replace(/-{2,}/g, "-").slice(0, 32).replace(/[-_]+$/, "");
  }
  function catOf(el) { return CAT[el.category] ? el.category : TAG_CAT[el.tag] || "character"; }
  function handleOf(el) { return el.handle || slugify(el.name) || "element"; }
  function refsOf(el) { return el.ref_urls || el.ref_image_urls || el.image_urls || []; }
  function coverOf(el) { return el.cover_url || refsOf(el)[0] || ""; }
  function pathOf(url) { return String(url || "").split("?")[0]; }

  function api(method, url, body) {
    var opts = { method: method, headers: {} };
    if (body instanceof FormData) opts.body = body;
    else if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    return fetch(url, opts).then(function(r) {
      return r.json().catch(function() { return {}; }).then(function(d) {
        if (!r.ok) throw new Error((d && d.error && d.error.message) || T("Something went wrong. Please try again."));
        return d;
      });
    });
  }

  var toastTimer = null;
  function toast(msg) {
    var t = document.getElementById("relToast");
    if (!t) {
      t = document.createElement("div");
      t.id = "relToast";
      t.className = "rel-toast";
      t.setAttribute("role", "status");
      document.body.appendChild(t);
    }
    t.textContent = msg;
    t.classList.add("on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function() { t.classList.remove("on"); }, 3200);
  }

  // ── scoped styles ────────────────────────────────────────────────────────────────────
  var CSS = [
    ".rel-overlay{position:fixed;inset:0;z-index:120;background:var(--scrim,rgba(0,0,0,.6));display:none;align-items:center;justify-content:center;padding:16px}",
    ".rel-overlay.open{display:flex}",
    ".rel-modal{width:100%;max-width:560px;max-height:calc(100vh - 32px);overflow:auto;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:var(--radius-lg,16px);box-shadow:var(--shadow-lg);padding:22px 22px 18px;display:flex;flex-direction:column;gap:16px}",
    ".rel-head{display:flex;align-items:center;gap:10px}",
    ".rel-head h3{margin:0;font:600 19px/1.2 var(--font-display,inherit);letter-spacing:-.01em;flex:1}",
    ".rel-x{width:32px;height:32px;border-radius:999px;border:1px solid var(--border);background:var(--surface-2);color:var(--text-muted);display:grid;place-items:center;cursor:pointer}",
    ".rel-x:hover{color:var(--text);border-color:var(--border-2)}",
    ".rel-lbl{display:flex;justify-content:space-between;gap:8px;font-size:12px;font-weight:600;color:var(--text-muted);margin:0 0 6px;text-transform:none}",
    ".rel-lbl .rel-faint{font-weight:400;color:var(--text-faint)}",
    ".rel-pills{display:flex;flex-wrap:wrap;gap:6px}",
    ".rel-pill{display:inline-flex;align-items:center;gap:6px;padding:7px 12px;border-radius:999px;border:1px solid var(--border);background:var(--surface-2);color:var(--text-muted);font-size:12.5px;cursor:pointer;line-height:1}",
    ".rel-pill:hover{color:var(--text);border-color:var(--border-2)}",
    ".rel-pill.on{background:var(--accent);border-color:var(--accent);color:var(--accent-fg)}",
    ".rel-pill .rel-n{opacity:.7;font-variant-numeric:tabular-nums}",
    ".rel-slots{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}",
    ".rel-slot{position:relative;aspect-ratio:3/4;border-radius:var(--radius,12px);border:1.5px dashed var(--border-2);background:var(--surface-2);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;color:var(--text-faint);font-size:11px;text-align:center;padding:6px;cursor:pointer;overflow:hidden;transition:border-color .15s,background .15s}",
    ".rel-slot:hover,.rel-slots.drag .rel-slot:not(.full){border-color:var(--accent);color:var(--text)}",
    ".rel-slots.drag .rel-slot:not(.full){background:var(--accent-soft)}",
    ".rel-slot.full{border-style:solid;border-color:var(--border);cursor:default;padding:0}",
    ".rel-slot.full img{width:100%;height:100%;object-fit:cover;display:block}",
    ".rel-slot .rel-badge{position:absolute;left:6px;top:6px;padding:3px 7px;border-radius:999px;background:rgba(10,4,14,.66);color:#fff;font-size:10px;font-weight:600;letter-spacing:.02em}",
    ".rel-slot.cover{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}",
    ".rel-slot .rel-sbtn{position:absolute;top:6px;width:24px;height:24px;border-radius:999px;border:0;background:rgba(10,4,14,.66);color:#fff;display:grid;place-items:center;cursor:pointer;padding:0}",
    ".rel-slot .rel-rm{right:6px}.rel-slot .rel-cv{right:34px}",
    ".rel-slot .rel-sbtn:hover{background:var(--accent)}",
    ".rel-slot .spin{width:18px;height:18px;border:2px solid var(--border-2);border-top-color:var(--accent);border-radius:50%;animation:relspin .8s linear infinite}",
    "@keyframes relspin{to{transform:rotate(360deg)}}",
    ".rel-hint{font-size:12px;color:var(--text-muted);line-height:1.45;margin:8px 0 0;display:flex;gap:8px;flex-wrap:wrap;align-items:center}",
    ".rel-hint b{color:var(--text)}",
    ".rel-link{background:none;border:0;padding:0;color:var(--link,var(--accent));font:inherit;cursor:pointer;display:inline-flex;align-items:center;gap:4px}",
    ".rel-row{display:grid;grid-template-columns:1fr 1fr;gap:12px}",
    ".rel-field input,.rel-field textarea{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:var(--radius-sm,7px);border:1px solid var(--border-2);background:var(--surface-2);color:var(--text);font:inherit;font-size:13.5px}",
    ".rel-field textarea{resize:vertical;min-height:84px;line-height:1.45}",
    ".rel-field input:focus,.rel-field textarea:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}",
    ".rel-handle{position:relative}.rel-handle span{position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--text-faint);font-size:13.5px;pointer-events:none}",
    ".rel-handle input{padding-left:26px}",
    ".rel-voice{display:flex;align-items:center;gap:10px;flex-wrap:wrap}",
    ".rel-voice audio{height:34px;flex:1;min-width:160px}",
    ".rel-err{color:var(--danger);font-size:12.5px;min-height:0}",
    ".rel-err:empty{display:none}",
    ".rel-actions{display:flex;gap:8px;align-items:center;justify-content:flex-end;flex-wrap:wrap}",
    ".rel-actions .rel-del{margin-right:auto;color:var(--danger)}",
    ".rel-btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;padding:9px 16px;border-radius:999px;border:1px solid var(--border-2);background:var(--surface-2);color:var(--text);font:inherit;font-size:13px;font-weight:600;cursor:pointer;white-space:nowrap}",
    ".rel-btn:hover{border-color:var(--outline,var(--border-2));background:var(--surface-3,var(--surface-2))}",
    ".rel-btn.pri{background:var(--accent);border-color:var(--accent);color:var(--accent-fg)}",
    ".rel-btn.pri:hover{filter:brightness(1.08)}",
    ".rel-btn.ghost{background:transparent}",
    ".rel-btn:disabled{opacity:.55;cursor:default}",
    ".rel-btn.sm{padding:6px 11px;font-size:12px}",
    // Assets > Elements
    ".rel-view{display:flex;flex-direction:column;gap:16px}",
    ".rel-top{display:flex;gap:10px;align-items:center;flex-wrap:wrap}",
    ".rel-top .rel-intro{flex:1 1 260px;min-width:0}",
    ".rel-intro h2{margin:0 0 2px;font:600 20px/1.2 var(--font-display,inherit);letter-spacing:-.01em}",
    ".rel-intro p{margin:0;color:var(--text-muted);font-size:13px}",
    ".rel-search{position:relative;flex:1 1 200px;max-width:300px}",
    ".rel-search input{width:100%;box-sizing:border-box;padding:9px 12px 9px 34px;border-radius:999px;border:1px solid var(--border-2);background:var(--surface-2);color:var(--text);font:inherit;font-size:13px}",
    ".rel-search svg{position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--text-faint)}",
    ".rel-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(178px,1fr));gap:14px}",
    ".rel-card{display:flex;flex-direction:column;border:1px solid var(--border);border-radius:var(--radius-lg,16px);background:var(--surface);overflow:hidden;transition:border-color .15s,transform .15s}",
    ".rel-card:hover{border-color:var(--border-2);transform:translateY(-1px)}",
    ".rel-cover{position:relative;aspect-ratio:4/5;background:var(--surface-2);display:grid;place-items:center;color:var(--text-faint);cursor:pointer;border:0;padding:0;width:100%}",
    ".rel-cover img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}",
    ".rel-cover .rel-chip{position:absolute;left:8px;top:8px;display:inline-flex;align-items:center;gap:4px;padding:4px 8px;border-radius:999px;background:rgba(10,4,14,.66);color:#fff;font-size:10.5px;font-weight:600}",
    ".rel-cover .rel-lock{left:auto;right:8px}",
    ".rel-meta{padding:10px 12px 12px;display:flex;flex-direction:column;gap:3px;min-width:0}",
    ".rel-name{font-weight:600;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
    ".rel-at{font:500 12px/1.3 var(--font-mono,monospace);color:var(--accent);background:none;border:0;padding:0;text-align:left;cursor:copy;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
    ".rel-desc{font-size:12px;color:var(--text-muted);line-height:1.4;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;min-height:2.8em}",
    ".rel-cardacts{display:flex;gap:6px;margin-top:8px}",
    ".rel-cardacts .rel-btn{flex:1}",
    ".rel-empty{border:1.5px dashed var(--border-2);border-radius:var(--radius-lg,16px);padding:34px 20px;text-align:center;display:flex;flex-direction:column;align-items:center;gap:10px}",
    ".rel-empty h3{margin:0;font:600 17px/1.3 var(--font-display,inherit)}",
    ".rel-empty p{margin:0;max-width:440px;color:var(--text-muted);font-size:13px;line-height:1.5}",
    ".rel-empty .rel-actions{justify-content:center}",
    // @mention menu (the Agent's own; the create page reuses #stMentionPop)
    ".rel-pop{position:fixed;z-index:130;background:var(--surface);border:1px solid var(--border);border-radius:var(--radius,12px);box-shadow:var(--shadow-lg);max-height:300px;overflow:auto;display:none;padding:4px 0}",
    ".rel-pop.open{display:block}",
    ".rel-pop .sec,#stMentionPop .sec{padding:6px 12px 2px;font-size:10.5px;text-transform:uppercase;letter-spacing:.04em;color:var(--text-faint)}",
    ".rel-pop .row,#stMentionPop .row.rel-mrow{display:flex;align-items:center;gap:10px;padding:7px 12px;cursor:pointer;font-size:13px}",
    ".rel-pop .row:hover,.rel-pop .row.act,#stMentionPop .row.act{background:var(--surface-2)}",
    ".rel-mrow img,.rel-mrow .rel-mico{width:28px;height:28px;border-radius:7px;object-fit:cover;flex:none;background:var(--surface-2);display:grid;place-items:center;color:var(--text-faint)}",
    ".rel-mrow .rel-mt{display:flex;flex-direction:column;min-width:0}",
    ".rel-mrow .rel-mt b{font:500 12.5px/1.3 var(--font-mono,monospace);color:var(--accent)}",
    ".rel-mrow .rel-mt span{font-size:11.5px;color:var(--text-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
    ".rel-pop .hd,.rel-pop .empty{padding:8px 12px;font-size:12.5px;color:var(--text-muted)}",
    ".rel-pop .hd{font-weight:600;color:var(--text);cursor:pointer;border-bottom:1px solid var(--border-subtle,var(--border))}",
    ".rel-toast{position:fixed;left:50%;bottom:24px;transform:translate(-50%,20px);opacity:0;z-index:140;background:var(--contrast-bg,#222);color:var(--contrast-fg,#fff);padding:10px 16px;border-radius:999px;font-size:13px;box-shadow:var(--shadow-lg);pointer-events:none;transition:opacity .2s,transform .2s;max-width:calc(100vw - 32px)}",
    ".rel-toast.on{opacity:1;transform:translate(-50%,0)}",
    "@media(max-width:600px){",
    ".rel-overlay{align-items:flex-end;padding:0}",
    ".rel-modal{max-width:none;max-height:92vh;border-radius:var(--radius-lg,16px) var(--radius-lg,16px) 0 0;padding:18px 16px 16px}",
    ".rel-row{grid-template-columns:1fr}",
    ".rel-slots{gap:6px}",
    ".rel-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}",
    ".rel-search{max-width:none;flex-basis:100%}",
    ".rel-top .rel-btn{flex:1}",
    ".rel-cardacts{flex-direction:column}",
    "}",
    // pickers the Element form opens sit above it
    "#stHistoryPicker{z-index:125}#stConfirmModal{z-index:126}",
    "@media(prefers-reduced-motion:reduce){.rel-card,.rel-toast,.rel-slot{transition:none}.rel-card:hover{transform:none}}"
  ].join("\n");
  var style = document.createElement("style");
  style.id = "relStyles";
  style.textContent = CSS;
  document.head.appendChild(style);

  // ── the library ──────────────────────────────────────────────────────────────────────
  var loadWaiters = null;

  function stElementsStale() {
    return !ST.elementsLoaded || Date.now() - (ST.elementsLoadedAt || 0) > STALE_MS;
  }

  function stLoadElements(done) {
    if (loadWaiters) {
      if (done) loadWaiters.push(done);
      return;
    }
    loadWaiters = done ? [done] : [];
    api("GET", API).then(function(d) {
      ST.elements = d.elements || [];
    }).catch(function() {}).then(function() {
      ST.elementsLoaded = true;
      ST.elementsLoadedAt = Date.now();
      var waiters = loadWaiters;
      loadWaiters = null;
      elementsChanged();
      waiters.forEach(function(fn) { fn(); });
    });
  }

  function reloadElements(done) {
    ST.elementsLoaded = false;
    stLoadElements(done);
  }

  function elementsChanged() {
    var count = document.getElementById("elCountLbl");
    if (count) count.textContent = ST.elements.length ? String(ST.elements.length) : "";
    if (typeof window.mpElementsChanged === "function") window.mpElementsChanged();
    var sub = document.getElementById("assetsElementsSubView");
    if (sub && sub.style.display !== "none") stRenderElementsView();
  }

  function findElement(id) {
    return (ST.elements || []).find(function(e) { return String(e.id) === String(id); });
  }

  // ── attaching an Element to the prompt ───────────────────────────────────────────────
  function promptInput() {
    return document.getElementById(IS_AGENT ? "agPrompt" : "stPrompt");
  }

  function attached(url) {
    if (IS_AGENT) return typeof window.mpAttached === "function" && window.mpAttached(url);
    return (ST.refs || []).some(function(r) { return pathOf(r.url) === pathOf(url); });
  }

  function mentionLabel(el) {
    var d = (el.description || "").replace(/\s+/g, " ").trim();
    return "@" + handleOf(el) + (d ? " - " + (d.length > 160 ? d.slice(0, 157) + "..." : d) : "");
  }

  function attachElement(el) {
    var refs = refsOf(el).filter(function(u) { return !attached(u); });
    if (IS_AGENT) {
      refs.forEach(function(u) {
        if (typeof window.agAddMedia === "function") window.agAddMedia(u, "image", mentionLabel(el));
      });
      return;
    }
    if (refsOf(el).some(attached)) return;
    stAddElementRef(el);
  }

  // The composer's own: add the Element's pictures (and voice, for video) as references labelled @handle.
  function stAddElementRef(el) {
    if (typeof window.stAddRefEntry !== "function") return;
    var label = handleOf(el), images = refsOf(el);
    var voice = el.voice && el.voice.ref_audio_url;
    if (ST.kind === "image") {
      if (!images.length && voice && typeof window.stShowErr === "function") window.stShowErr(T("Image generation only takes image references."));
      images.forEach(function(u) { window.stAddRefEntry(u, "image", label); });
      return;
    }
    if (el.ref_video_url) window.stAddRefEntry(el.ref_video_url, "video", label);
    else images.forEach(function(u) { window.stAddRefEntry(u, "image", label); });
    if (voice) window.stAddRefEntry(voice, "audio", label, el.voice.name || el.name);
  }

  function mentionAllowed() {
    return IS_AGENT || typeof window.stMentionAllowed !== "function" || window.stMentionAllowed();
  }

  // Put @handle in the prompt: over the typed "@que" when there is one, else at the caret.
  function insertMention(el, from, to) {
    var ta = promptInput();
    if (!ta) return;
    var tag = "@" + handleOf(el);
    if (from == null || from < 0) {
      if (new RegExp("(^|\\s)" + tag.replace(/[-]/g, "\\-") + "(\\s|$)").test(ta.value)) return;
      from = to = ta.selectionStart == null ? ta.value.length : ta.selectionStart;
    }
    var before = ta.value.slice(0, from), after = ta.value.slice(to);
    var ins = (before && !/\s$/.test(before) ? " " : "") + tag + (/^\s/.test(after) ? "" : " ");
    ta.value = before + ins + after;
    var caret = (before + ins).length;
    ta.focus();
    ta.setSelectionRange(caret, caret);
    ta.dispatchEvent(new Event("input", { bubbles: true }));
  }

  function useElement(el, from, to) {
    if (typeof window.stClearErr === "function") window.stClearErr();
    if (typeof window.agClearErr === "function") window.agClearErr();
    attachElement(el);
    if (mentionAllowed()) insertMention(el, from, to);
    closeMention();
  }

  // ── @mention menu ────────────────────────────────────────────────────────────────────
  var MEN = { input: null, pop: null, from: -1, to: -1, rows: [], act: -1 };

  function agentPop() {
    var pop = document.getElementById("relMentionPop");
    if (!pop) {
      pop = document.createElement("div");
      pop.id = "relMentionPop";
      pop.className = "rel-pop";
      pop.setAttribute("role", "listbox");
      document.body.appendChild(pop);
    }
    return pop;
  }

  // ref-thumbs.js draws a rich editor over the textarea; focus and clicks land on it.
  function owns(ta, node) {
    return !!ta && (node === ta || (!!ta._refThumbs && ta._refThumbs.contains(node)));
  }

  function closeMention() {
    ["stMentionPop", "relMentionPop"].forEach(function(id) {
      var pop = document.getElementById(id);
      if (pop) pop.classList.remove("open");
    });
    MEN.rows = [];
    MEN.act = -1;
  }

  function matchElements(q) {
    q = (q || "").toLowerCase();
    var list = (ST.elements || []).filter(function(el) {
      return !q || handleOf(el).indexOf(q) !== -1 || String(el.name || "").toLowerCase().indexOf(q) !== -1;
    });
    if (!IS_AGENT && ST.kind === "image") list = list.filter(function(el) { return refsOf(el).length || !el.voice; });
    return list.sort(function(a, b) {
      return (handleOf(b).indexOf(q) === 0) - (handleOf(a).indexOf(q) === 0);
    }).slice(0, 8);
  }

  function mentionRow(thumbHtml, title, sub, onPick) {
    var row = document.createElement("div");
    row.className = "row rel-mrow";
    row.setAttribute("role", "option");
    row.innerHTML = thumbHtml + '<span class="rel-mt"><b>' + esc(title) + "</b>" + (sub ? "<span>" + esc(sub) + "</span>" : "") + "</span>";
    row.addEventListener("mousedown", function(e) { e.preventDefault(); });
    row.addEventListener("click", onPick);
    MEN.rows.push(row);
    return row;
  }

  function thumbFor(el) {
    var c = coverOf(el);
    return c ? '<img src="' + esc(c) + '" alt=""/>' : '<span class="rel-mico">' + svg(CAT[catOf(el)].icon, 15) + "</span>";
  }

  function section(pop, text) {
    var s = document.createElement("div");
    s.className = "sec";
    s.textContent = T(text);
    pop.appendChild(s);
  }

  function renderMention(ta, pop, q) {
    MEN.rows = [];
    MEN.act = -1;
    pop.innerHTML = "";
    var refTags = [];
    if (!IS_AGENT && typeof window.stRefsOfKind === "function" && window.ST_KIND_LABEL) {
      ["image", "video", "audio"].forEach(function(k) {
        window.stRefsOfKind(k).forEach(function(r, i) {
          var tag = window.ST_KIND_LABEL[k] + (i + 1);
          if (!q || tag.toLowerCase().indexOf(q.toLowerCase()) === 0) refTags.push({ tag: tag, ref: r, kind: k });
        });
      });
    }
    if (refTags.length) {
      section(pop, "References");
      refTags.forEach(function(t) {
        var thumb = t.kind === "image" ? '<img src="' + esc(t.ref.url) + '" alt=""/>' : '<span class="rel-mico">' + (t.kind === "video" ? "▶" : "♪") + "</span>";
        pop.appendChild(mentionRow(thumb, "@" + t.tag, t.ref.label ? "@" + t.ref.label : "", function() {
          if (typeof window.stPickRefTag === "function") {
            ST.mentionFrom = MEN.from;
            ST.mentionTo = MEN.to;
            window.stPickRefTag(t.tag);
          }
          closeMention();
        }));
      });
    }
    var matches = matchElements(q);
    if (matches.length) {
      section(pop, "Elements");
      matches.forEach(function(el) {
        pop.appendChild(mentionRow(thumbFor(el), "@" + handleOf(el), el.name + " · " + T(CAT[catOf(el)].one), function() {
          useElement(el, MEN.from, MEN.to);
        }));
      });
    } else if (!refTags.length) {
      var empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = ST.elements && ST.elements.length ? fmt("No matches for \"{q}\".", { q: "@" + q }) : T("No saved elements yet.");
      pop.appendChild(empty);
    }
    var hd = document.createElement("div");
    hd.className = "hd";
    hd.textContent = T(ST.elements && ST.elements.length ? "Browse the Element Library…" : "Create an Element…");
    hd.addEventListener("mousedown", function(e) { e.preventDefault(); });
    hd.addEventListener("click", function() {
      closeMention();
      if (ST.elements && ST.elements.length) stOpenElementPicker(); else stOpenElementModal(null);
    });
    pop.appendChild(hd);
    if (MEN.rows.length) setActive(refTags.length && matches.length ? refTags.length : 0);
  }

  function setActive(i) {
    if (!MEN.rows.length) return;
    MEN.act = (i + MEN.rows.length) % MEN.rows.length;
    MEN.rows.forEach(function(r, j) { r.classList.toggle("act", j === MEN.act); });
    MEN.rows[MEN.act].scrollIntoView({ block: "nearest" });
  }

  // Studio prompt: the composer's oninput calls this.
  function stPromptInput(ta) {
    var pop = document.getElementById("stMentionPop");
    if (!pop) return;
    MEN.input = ta;
    MEN.pop = pop;
    if (!mentionAllowed()) return closeMention();
    var pos = ta.selectionStart, m = ta.value.slice(0, pos).match(/(^|\s)@([^\s@]*)$/);
    if (!m) return closeMention();
    MEN.from = pos - m[2].length - 1;
    MEN.to = pos;
    ST.mentionFrom = MEN.from;
    ST.mentionTo = MEN.to;
    renderMention(ta, pop, m[2]);
    pop.style.top = ta.offsetTop + ta.offsetHeight + "px";
    pop.style.left = "0px";
    pop.classList.add("open");
    if (stElementsStale()) stLoadElements(function() {
      if (pop.classList.contains("open") && owns(ta, document.activeElement)) stPromptInput(ta);
    });
  }

  function agentPromptInput(ta) {
    var pop = agentPop();
    MEN.input = ta;
    MEN.pop = pop;
    var pos = ta.selectionStart, m = ta.value.slice(0, pos).match(/(^|\s)@([^\s@]*)$/);
    // ref-thumbs' own menu (@Image1, @Video1 for attached files) answers first; one menu at a time.
    if (!m || document.querySelector(".ref-menu")) return closeMention();
    MEN.from = pos - m[2].length - 1;
    MEN.to = pos;
    renderMention(ta, pop, m[2]);
    var r = ta.getBoundingClientRect(), vw = document.documentElement.clientWidth;
    var width = Math.min(360, Math.max(240, r.width), vw - 16);
    pop.style.width = width + "px";
    pop.style.left = Math.max(8, Math.min(r.left, vw - width - 8)) + "px";
    pop.style.top = "";
    pop.style.bottom = window.innerHeight - r.top + 6 + "px";
    pop.classList.add("open");
    if (stElementsStale()) stLoadElements(function() {
      if (pop.classList.contains("open") && owns(ta, document.activeElement)) agentPromptInput(ta);
    });
  }

  // Arrow keys, Enter and Tab drive the open menu before the prompt sees them (Enter would send the Agent message).
  document.addEventListener("keydown", function(e) {
    if (!MEN.pop || !MEN.pop.classList.contains("open") || e.target !== MEN.input || e.isComposing) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") setActive(MEN.act + (e.key === "ArrowDown" ? 1 : -1));
    else if ((e.key === "Enter" || e.key === "Tab") && MEN.act >= 0 && MEN.rows[MEN.act]) MEN.rows[MEN.act].click();
    else if (e.key === "Escape") closeMention();
    else return;
    e.preventDefault();
    e.stopPropagation();
  }, true);

  document.addEventListener("mousedown", function(e) {
    if (MEN.pop && !MEN.pop.contains(e.target) && !owns(MEN.input, e.target)) closeMention();
  });

  function stPickMention(elementId) {
    var el = findElement(elementId);
    if (el) useElement(el, ST.mentionFrom, ST.mentionTo);
  }

  // ── the media picker's Elements tab ─────────────────────────────────────────────────
  function mpPickElement(el) {
    if (typeof window.mpClose === "function") window.mpClose();
    useElement(el);
  }

  function mpInsertMention(nameOrEl) {
    var el = typeof nameOrEl === "object" ? nameOrEl : (ST.elements || []).find(function(e) { return e.name === nameOrEl || e.handle === nameOrEl; });
    insertMention(el || { handle: slugify(nameOrEl), name: nameOrEl });
  }

  function mpRenderElements(grid) {
    var MP = window.MP || {};
    var mpButton = window.mpButton, mpNewTile = window.mpNewTile, mpMediaHtml = window.mpMediaHtml;
    grid.appendChild(mpNewTile("plus", T("New element"), function() {
      var cats = window.MP_CATS && window.MP_CATS[MP.cat];
      stOpenElementModal(null, { category: cats ? TAG_CAT[cats[0]] : null });
    }));
    if (MP.loading) {
      if (typeof window.mpSpinner === "function") grid.appendChild(window.mpSpinner());
      return;
    }
    var tags = MP.tag ? [MP.tag] : window.MP_CATS && window.MP_CATS[MP.cat], q = String(MP.q || "").trim().toLowerCase();
    var shown = (ST.elements || []).filter(function(el) {
      return (!tags || tags.indexOf(el.tag) !== -1) && (!q || handleOf(el).indexOf(q) !== -1 || el.name.toLowerCase().indexOf(q) !== -1);
    });
    shown.forEach(function(el) {
      var box = document.createElement("div");
      box.className = "mp-el";
      var on = refsOf(el).some(attached), cover = coverOf(el);
      var thumb = mpButton("mp-tile" + (on ? " on" : ""), el.name, cover ? mpMediaHtml({ url: cover, kind: "image" }) : '<span class="mp-av">' + svg(CAT[catOf(el)].icon, 24) + "</span>", function() {
        mpPickElement(el);
      });
      var edit = mpButton("mp-edit", T("Edit Element"), svg(ICON.edit, 13), function() { stOpenElementModal(el); });
      var cap = document.createElement("div");
      cap.className = "mp-cap";
      cap.textContent = T(CAT[catOf(el)].one) + " • " + el.name;
      var name = document.createElement("div");
      name.className = "mp-name";
      name.textContent = "@" + handleOf(el);
      var frame = document.createElement("div");
      frame.className = "mp-frame";
      frame.append(thumb, edit);
      box.append(frame, cap, name);
      grid.appendChild(box);
    });
    if (!shown.length) {
      grid.appendChild(window.mpNote(T(q || tags ? "No matching elements." : "No saved elements yet.")));
      if (!ST.elements.length) {
        grid.appendChild(mpNewTile("sparkle", T("Add RITA starter cast"), function() { addStarterCast(); }));
      }
    }
  }

  function stOpenElementPicker(btn) {
    if (typeof window.mpToggle !== "function") return stOpenElementModal(null);
    var opener = btn || document.getElementById("stElementsBtn");
    if (!opener || opener.offsetParent === null) opener = document.getElementById("stAtBtn");
    window.mpToggle("elements", opener);
  }

  // ── create / edit modal ──────────────────────────────────────────────────────────────
  // ELD is the open draft. ai-influencer.js pushes into ELD.imageKeys/imageUrls, then calls elRenderPrimary().
  var ELD = null, modal = null, draftDone = null;

  function buildModal() {
    modal = document.createElement("div");
    modal.className = "rel-overlay";
    modal.id = "relElModal";
    modal.innerHTML =
      '<div class="rel-modal" role="dialog" aria-modal="true" aria-labelledby="relTitle">' +
        '<div class="rel-head"><h3 id="relTitle"></h3><button type="button" class="rel-x" data-a="close" aria-label="' + esc(T("Close")) + '">' + svg(ICON.x, 15) + "</button></div>" +
        '<div><div class="rel-lbl">' + esc(T("Category")) + '</div><div class="rel-pills" id="relCats"></div></div>' +
        '<div><div class="rel-lbl"><span>' + esc(T("Reference photos")) + '</span><span class="rel-faint" id="relPhotoCnt"></span></div>' +
          '<div class="rel-slots" id="relSlots"></div>' +
          '<div class="rel-hint" id="relHint"></div>' +
          '<input type="file" id="relFile" accept="image/*" multiple hidden/>' +
        "</div>" +
        '<div class="rel-row">' +
          '<div class="rel-field"><label class="rel-lbl" for="relName">' + esc(T("Name")) + '</label><input id="relName" maxlength="60" autocomplete="off" placeholder="' + esc(T("e.g. Anastasia")) + '"/></div>' +
          '<div class="rel-field"><label class="rel-lbl" for="relHandle"><span>' + esc(T("Handle")) + '</span><span class="rel-faint">' + esc(T("Type it after @ in a prompt")) + '</span></label><div class="rel-handle"><span>@</span><input id="relHandle" maxlength="32" autocomplete="off" spellcheck="false" placeholder="anastasia"/></div></div>' +
        "</div>" +
        '<div class="rel-field"><label class="rel-lbl" for="relDesc"><span>' + esc(T("Prompt DNA")) + '</span><span class="rel-faint" id="relDescCnt"></span></label>' +
          '<textarea id="relDesc" maxlength="2000" rows="3" placeholder="' + esc(T("What must stay the same in every shot: face, hair, build, outfit, colours, materials, mood…")) + '"></textarea></div>' +
        '<div class="rel-field"><label class="rel-lbl" for="relTags"><span>' + esc(T("Tags")) + '</span><span class="rel-faint">' + esc(T("Comma separated")) + '</span></label><input id="relTags" autocomplete="off" placeholder="' + esc(T("casting, summer campaign")) + '"/></div>' +
        '<div><div class="rel-lbl"><span>' + esc(T("Voice sample")) + '</span><span class="rel-faint">' + esc(T("Optional. Used in video references")) + '</span></div><div class="rel-voice" id="relVoice"></div>' +
          '<input type="file" id="relVoiceFile" accept="audio/*,.wav,.wave,.mp3,.m4a,.aac,.ogg,.opus,.flac" hidden/></div>' +
        '<div class="rel-err" id="relErr" role="alert"></div>' +
        '<div class="rel-actions"><button type="button" class="rel-btn ghost rel-del" data-a="delete" id="relDel">' + esc(T("Delete")) + "</button>" +
          '<button type="button" class="rel-btn" data-a="close">' + esc(T("Cancel")) + "</button>" +
          '<button type="button" class="rel-btn pri" data-a="save" id="relSave">' + esc(T("Save Element")) + "</button></div>" +
      "</div>";
    document.body.appendChild(modal);
    modal.addEventListener("mousedown", function(e) { if (e.target === modal) closeModal(); });
    modal.addEventListener("click", function(e) {
      var a = e.target.closest("[data-a]");
      if (!a) return;
      ({ close: closeModal, save: saveDraft, "delete": deleteDraft })[a.getAttribute("data-a")]();
    });
    modal.addEventListener("keydown", function(e) {
      if (e.key === "Escape") { e.stopPropagation(); closeModal(); }
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) saveDraft();
    });
    var name = q("relName"), handle = q("relHandle");
    name.addEventListener("input", function() {
      ELD.name = name.value;
      if (!ELD.handleTouched) handle.value = ELD.handle = slugify(name.value);
    });
    handle.addEventListener("input", function() {
      var v = handle.value.toLowerCase().replace(/^@+/, "").replace(/[^a-z0-9_-]/g, "");
      if (v !== handle.value) handle.value = v;
      ELD.handle = v;
      ELD.handleTouched = !!v;
    });
    q("relDesc").addEventListener("input", function() {
      ELD.description = this.value;
      q("relDescCnt").textContent = this.value.length + " / 2000";
    });
    q("relTags").addEventListener("input", function() { ELD.tags = this.value; });
    q("relFile").addEventListener("change", function() {
      uploadPhotos(this.files);
      this.value = "";
    });
    q("relVoiceFile").addEventListener("change", function() {
      if (this.files[0]) uploadVoice(this.files[0]);
      this.value = "";
    });
    var slots = q("relSlots");
    ["dragenter", "dragover"].forEach(function(t) {
      slots.addEventListener(t, function(e) {
        if (!e.dataTransfer || [].indexOf.call(e.dataTransfer.types, "Files") < 0) return;
        e.preventDefault();
        slots.classList.add("drag");
      });
    });
    ["dragleave", "drop"].forEach(function(t) {
      slots.addEventListener(t, function(e) {
        if (t === "dragleave" && slots.contains(e.relatedTarget)) return;
        slots.classList.remove("drag");
      });
    });
    slots.addEventListener("drop", function(e) {
      e.preventDefault();
      uploadPhotos(e.dataTransfer.files);
    });
  }

  function q(id) { return document.getElementById(id); }

  function renderCats() {
    var box = q("relCats");
    box.innerHTML = "";
    CATS.forEach(function(c) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "rel-pill" + (ELD.category === c.id ? " on" : "");
      b.setAttribute("aria-pressed", ELD.category === c.id);
      b.innerHTML = svg(c.icon, 14) + esc(T(c.label));
      b.onclick = function() {
        ELD.category = c.id;
        renderCats();
        renderPhotos();
      };
      box.appendChild(b);
    });
  }

  function renderPhotos() {
    var slots = q("relSlots");
    slots.innerHTML = "";
    var n = ELD.imageUrls.length;
    for (var i = 0; i < MAX_REFS; i++) {
      var slot = document.createElement("div");
      slot.className = "rel-slot";
      if (i < n) {
        slot.classList.add("full");
        if (i === 0) slot.classList.add("cover");
        slot.innerHTML = '<img src="' + esc(ELD.imageUrls[i]) + '" alt=""/>' +
          '<span class="rel-badge">' + esc(T(i === 0 ? "Cover" : "Angle {n}").replace("{n}", i + 1)) + "</span>" +
          '<button type="button" class="rel-sbtn rel-rm" aria-label="' + esc(T("Remove photo")) + '">' + svg(ICON.x, 12) + "</button>" +
          (i ? '<button type="button" class="rel-sbtn rel-cv" aria-label="' + esc(T("Use as cover")) + '" title="' + esc(T("Use as cover")) + '">' + svg(ICON.star, 12) + "</button>" : "");
        (function(at) {
          slot.querySelector(".rel-rm").onclick = function() { removePhoto(at); };
          var cv = slot.querySelector(".rel-cv");
          if (cv) cv.onclick = function() { makeCover(at); };
        })(i);
      } else if (i < n + ELD.uploading) {
        slot.innerHTML = '<div class="spin"></div>';
      } else {
        slot.setAttribute("role", "button");
        slot.tabIndex = 0;
        slot.innerHTML = svg(i === n ? ICON.upload : ICON.plus, 18) + "<span>" + esc(T(i === 0 ? "Front photo" : i === n ? "Add angle" : "")) + "</span>";
        slot.onclick = function() { q("relFile").click(); };
        slot.onkeydown = function(e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); q("relFile").click(); } };
      }
      slots.appendChild(slot);
    }
    q("relPhotoCnt").textContent = n + " / " + MAX_REFS;
    var hint = q("relHint");
    var lock = ELD.category === "character"
      ? (n >= 3 ? "<b>" + esc(T("Character Lock on.")) + "</b> " + esc(T("Three angles keep the face the same in every shot."))
        : "<b>" + esc(T("3-Photo Character Lock:")) + "</b> " + esc(T("add a front photo plus 2 more angles so the face stays the same.")))
      : esc(T("Drop up to 4 photos. The first one is the cover."));
    hint.innerHTML = "<span>" + lock + "</span>";
    if (typeof window.stOpenHistoryPicker === "function" && document.getElementById("stHistoryPicker")) {
      var h = document.createElement("button");
      h.type = "button";
      h.className = "rel-link";
      h.innerHTML = svg(ICON.history, 13) + esc(T("Pick from History"));
      h.onclick = function() { window.stOpenHistoryPicker(); };
      hint.appendChild(h);
    }
  }

  function renderVoice() {
    var box = q("relVoice");
    box.innerHTML = "";
    if (ELD.voiceUploading) {
      box.innerHTML = '<span class="rel-faint">' + esc(T("Uploading…")) + "</span>";
      return;
    }
    if (ELD.voiceUrl) {
      var a = document.createElement("audio");
      a.controls = true;
      a.preload = "none";
      a.src = ELD.voiceUrl;
      var rm = document.createElement("button");
      rm.type = "button";
      rm.className = "rel-btn sm";
      rm.textContent = T("Remove");
      rm.onclick = function() {
        ELD.voiceKey = ELD.voiceUrl = null;
        renderVoice();
      };
      box.append(a, rm);
      return;
    }
    var add = document.createElement("button");
    add.type = "button";
    add.className = "rel-btn sm";
    add.innerHTML = svg(ICON.upload, 13) + esc(T("Upload a voice sample"));
    add.onclick = function() { q("relVoiceFile").click(); };
    box.appendChild(add);
  }

  function renderDraft() {
    renderCats();
    renderPhotos();
    renderVoice();
  }

  function setErr(msg) { q("relErr").textContent = msg || ""; }

  function upload(file) {
    var fd = new FormData();
    fd.append("file", file, file.name || "upload");
    return api("POST", API + "/upload", fd);
  }

  function uploadPhotos(files) {
    var list = [].slice.call(files || []).filter(function(f) { return /^image\//.test(f.type); });
    var room = MAX_REFS - ELD.imageUrls.length - ELD.uploading;
    if (!list.length) return;
    if (list.length > room) setErr(fmt("An Element keeps up to {n} photos.", { n: MAX_REFS }));
    else setErr("");
    var draft = ELD;
    list.slice(0, Math.max(0, room)).forEach(function(file) {
      draft.uploading++;
      renderPhotos();
      upload(file).then(function(d) {
        draft.imageKeys.push(d.key);
        draft.imageUrls.push(d.url || "/files/" + d.key.split("/").pop());
      }).catch(function(err) {
        if (draft === ELD) setErr(err.message);
      }).then(function() {
        draft.uploading--;
        if (draft === ELD) renderPhotos();
      });
    });
  }

  function uploadVoice(file) {
    var draft = ELD;
    draft.voiceUploading = true;
    renderVoice();
    upload(file).then(function(d) {
      if (d.type !== "audio") throw new Error(T("Add an audio file for the voice."));
      draft.voiceKey = d.key;
      draft.voiceUrl = d.url;
    }).catch(function(err) {
      if (draft === ELD) setErr(err.message);
    }).then(function() {
      draft.voiceUploading = false;
      if (draft === ELD) renderVoice();
    });
  }

  function addPhotoUrl(url) {
    if (!ELD || !url) return;
    if (ELD.imageUrls.length >= MAX_REFS) return setErr(fmt("An Element keeps up to {n} photos.", { n: MAX_REFS }));
    if (ELD.imageUrls.some(function(u) { return pathOf(u) === pathOf(url); })) return;
    var draft = ELD;
    keyForUrl(url).then(function(key) {
      draft.imageKeys.push(key);
      draft.imageUrls.push(url);
      if (draft === ELD) renderPhotos();
    }).catch(function(err) {
      if (draft === ELD) setErr(err.message);
    });
  }

  // The server takes /files/ links and bundled /assets/rita/ pictures as they are; anything else is uploaded first.
  function keyForUrl(url) {
    var p = pathOf(url);
    if (/^\/(files|assets\/rita)\//.test(p) || /^elements-media\//.test(p)) return Promise.resolve(p);
    return fetch(url).then(function(r) {
      if (!r.ok) throw new Error(T("Couldn't load that picture."));
      return r.blob();
    }).then(function(blob) {
      return upload(new File([blob], "element." + ((blob.type.split("/")[1] || "png").split("+")[0]), { type: blob.type || "image/png" }));
    }).then(function(d) { return d.key; });
  }

  function removePhoto(i) {
    ELD.imageKeys.splice(i, 1);
    ELD.imageUrls.splice(i, 1);
    renderPhotos();
  }

  function makeCover(i) {
    ELD.imageKeys.unshift(ELD.imageKeys.splice(i, 1)[0]);
    ELD.imageUrls.unshift(ELD.imageUrls.splice(i, 1)[0]);
    renderPhotos();
  }

  function stOpenElementModal(editEl, opts) {
    opts = opts || {};
    if (!modal) buildModal();
    if (ELD && draftDone) draftDone(null);
    var el = editEl && editEl.id != null ? editEl : null;
    ELD = window.ELD = {
      id: el ? el.id : null,
      name: el ? el.name : opts.name || "",
      handle: el ? handleOf(el) : opts.handle || slugify(opts.name || ""),
      handleTouched: !!(el || opts.handle),
      category: el ? catOf(el) : CAT[opts.category] ? opts.category : "character",
      description: el ? el.description || "" : opts.description || "",
      tags: el ? (el.tags || []).join(", ") : (opts.tags || []).join(", "),
      imageKeys: el ? (el.ref_keys || refsOf(el)).slice() : [],
      imageUrls: el ? refsOf(el).slice() : [],
      voiceKey: el ? el.voice_key || null : null,
      voiceUrl: el ? el.voice_url || (el.voice && el.voice.ref_audio_url) || null : null,
      uploading: 0,
      voiceUploading: false
    };
    draftDone = opts.onDone || null;
    q("relTitle").textContent = T(el ? "Edit Element" : "New Element");
    q("relName").value = ELD.name;
    q("relHandle").value = ELD.handle;
    q("relDesc").value = ELD.description;
    q("relDescCnt").textContent = ELD.description.length + " / 2000";
    q("relTags").value = ELD.tags;
    q("relDel").style.display = el ? "" : "none";
    q("relSave").disabled = false;
    setErr("");
    renderDraft();
    (opts.imageUrls || []).forEach(addPhotoUrl);
    modal.classList.add("open");
    setTimeout(function() { (ELD.name ? q("relDesc") : q("relName")).focus(); }, 30);
  }

  function closeModal() {
    if (!modal) return;
    modal.classList.remove("open");
    if (draftDone) draftDone(null);
    draftDone = null;
    ELD = window.ELD = null;
  }

  function saveDraft() {
    if (!ELD) return;
    if (ELD.uploading || ELD.voiceUploading) return setErr(T("Wait for the uploads to finish."));
    var name = q("relName").value.trim();
    if (!name) {
      q("relName").focus();
      return setErr(T("Give the Element a name."));
    }
    var body = {
      name: name,
      category: ELD.category,
      description: q("relDesc").value.trim(),
      tags: q("relTags").value.split(",").map(function(t) { return t.trim(); }).filter(Boolean),
      ref_keys: ELD.imageKeys.slice(),
      cover_key: ELD.imageKeys[0] || null,
      voice_key: ELD.voiceKey || null
    };
    var handle = q("relHandle").value.trim();
    if (handle) body.handle = handle;
    var draft = ELD, btn = q("relSave");
    btn.disabled = true;
    setErr("");
    api(draft.id != null ? "PATCH" : "POST", API + (draft.id != null ? "/" + draft.id : ""), body).then(function(d) {
      var saved = d.element;
      if (draftDone) draftDone(saved);
      draftDone = null;
      closeModal();
      toast(fmt(draft.id != null ? "Saved @{h}." : "Saved @{h}. Type it in any prompt.", { h: saved.handle }));
      reloadElements();
    }).catch(function(err) {
      if (draft === ELD) {
        setErr(err.message);
        btn.disabled = false;
      }
    });
  }

  function deleteDraft() {
    if (!ELD || ELD.id == null) return;
    var draft = ELD;
    var go = function() {
      api("DELETE", API + "/" + draft.id).then(function() {
        closeModal();
        toast(fmt("Deleted @{h}.", { h: draft.handle }));
        reloadElements();
      }).catch(function(err) { setErr(err.message); });
    };
    var msg = fmt("Delete @{h}? Prompts that use it keep the text but lose the pictures.", { h: draft.handle });
    if (typeof window.stConfirm === "function" && document.getElementById("stConfirmModal")) window.stConfirm(msg, go);
    else if (window.confirm(msg)) go();
  }

  // ── Assets > Elements ────────────────────────────────────────────────────────────────
  var VIEW = { cat: "all", q: "" };

  function viewRoot() {
    var sub = document.getElementById("assetsElementsSubView");
    if (!sub) return null;
    var root = document.getElementById("relView");
    if (!root) {
      root = document.createElement("div");
      root.id = "relView";
      root.className = "rel-view";
      sub.insertBefore(root, sub.firstChild);
      ["elGallery", "assetsElementsPager"].forEach(function(id) {
        var old = document.getElementById(id);
        if (old) old.hidden = true;
      });
      root.innerHTML =
        '<div class="rel-top">' +
          '<div class="rel-intro"><h2>' + esc(T("Casting library")) + "</h2><p>" + esc(T("Save a face, a place or a product once. Call it with @handle in any prompt and its photos come along.")) + "</p></div>" +
          '<label class="rel-search">' + svg(ICON.search, 15) + '<input type="search" id="relSearch" maxlength="100" autocomplete="off" placeholder="' + esc(T("Search Elements")) + '" aria-label="' + esc(T("Search Elements")) + '"/></label>' +
          '<button type="button" class="rel-btn" id="relStarter">' + svg(ICON.sparkle, 14) + esc(T("Add RITA starter cast")) + "</button>" +
          '<button type="button" class="rel-btn pri" id="relNew">' + svg(ICON.plus, 14) + esc(T("New Element")) + "</button>" +
        "</div>" +
        '<div class="rel-pills" id="relFilter"></div>' +
        '<div id="relBody"></div>';
      q("relSearch").addEventListener("input", function() {
        VIEW.q = this.value.trim().toLowerCase();
        renderViewBody();
      });
      q("relStarter").onclick = function() { addStarterCast(this); };
      q("relNew").onclick = function() { stOpenElementModal(null, { category: VIEW.cat !== "all" ? VIEW.cat : null }); };
    }
    return root;
  }

  function stRenderElementsView() {
    if (!viewRoot()) return;
    if (!ST.elementsLoaded) {
      q("relBody").innerHTML = '<div class="rel-empty"><p>' + esc(T("Loading…")) + "</p></div>";
      return stLoadElements();
    }
    renderFilter();
    renderViewBody();
  }

  function renderFilter() {
    var box = q("relFilter");
    box.innerHTML = "";
    var counts = { all: ST.elements.length };
    ST.elements.forEach(function(el) { counts[catOf(el)] = (counts[catOf(el)] || 0) + 1; });
    [{ id: "all", short: "All" }].concat(CATS).forEach(function(c) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "rel-pill" + (VIEW.cat === c.id ? " on" : "");
      b.setAttribute("aria-pressed", VIEW.cat === c.id);
      b.innerHTML = (c.icon ? svg(c.icon, 14) : "") + esc(T(c.short)) + ' <span class="rel-n">' + (counts[c.id] || 0) + "</span>";
      b.onclick = function() {
        VIEW.cat = c.id;
        renderFilter();
        renderViewBody();
      };
      box.appendChild(b);
    });
  }

  function renderViewBody() {
    var body = q("relBody");
    if (!body) return;
    body.innerHTML = "";
    if (!ST.elements.length) {
      body.innerHTML = '<div class="rel-empty">' + svg(ICON.at, 30) + "<h3>" + esc(T("No Elements yet")) + "</h3><p>" +
        esc(T("Save a character with three photos, a location or a product. Then type @ in a prompt to cast it. Or start with the RITA models and places.")) +
        '</p><div class="rel-actions"><button type="button" class="rel-btn" data-x="starter">' + svg(ICON.sparkle, 14) + esc(T("Add RITA starter cast")) +
        '</button><button type="button" class="rel-btn pri" data-x="new">' + svg(ICON.plus, 14) + esc(T("New Element")) + "</button></div></div>";
      body.querySelector('[data-x="starter"]').onclick = function() { addStarterCast(this); };
      body.querySelector('[data-x="new"]').onclick = function() { stOpenElementModal(null); };
      return;
    }
    var list = ST.elements.filter(function(el) {
      if (VIEW.cat !== "all" && catOf(el) !== VIEW.cat) return false;
      if (!VIEW.q) return true;
      return [el.name, handleOf(el), el.description, (el.tags || []).join(" ")].join(" ").toLowerCase().indexOf(VIEW.q) !== -1;
    });
    if (!list.length) {
      body.innerHTML = '<div class="rel-empty"><h3>' + esc(T("Nothing matches")) + "</h3><p>" + esc(T("Try another name, @handle or category.")) + "</p></div>";
      return;
    }
    var grid = document.createElement("div");
    grid.className = "rel-grid";
    list.forEach(function(el) { grid.appendChild(card(el)); });
    body.appendChild(grid);
  }

  function card(el) {
    var c = document.createElement("article");
    c.className = "rel-card";
    var cover = coverOf(el), n = refsOf(el).length, cat = CAT[catOf(el)];
    c.innerHTML =
      '<button type="button" class="rel-cover" aria-label="' + esc(fmt("Edit {name}", { name: el.name })) + '">' +
        (cover ? '<img src="' + esc(cover) + '" alt="" loading="lazy"/>' : svg(cat.icon, 34)) +
        '<span class="rel-chip">' + svg(cat.icon, 11) + esc(T(cat.one)) + "</span>" +
        (cat.id === "character" && n >= 3 ? '<span class="rel-chip rel-lock" title="' + esc(T("3-Photo Character Lock")) + '">' + svg(ICON.lock, 11) + n + "</span>"
          : n > 1 ? '<span class="rel-chip rel-lock">' + n + " " + esc(T("photos")) + "</span>" : "") +
      "</button>" +
      '<div class="rel-meta"><div class="rel-name"></div><button type="button" class="rel-at" title="' + esc(T("Copy")) + '"></button><div class="rel-desc"></div>' +
        '<div class="rel-cardacts"><button type="button" class="rel-btn sm pri" data-x="use">' + svg(ICON.at, 13) + esc(T("Use")) + "</button>" +
        '<button type="button" class="rel-btn sm" data-x="edit">' + svg(ICON.edit, 13) + esc(T("Edit")) + "</button></div></div>";
    c.querySelector(".rel-name").textContent = el.name;
    c.querySelector(".rel-at").textContent = "@" + handleOf(el);
    c.querySelector(".rel-desc").textContent = el.description || (el.tags || []).map(function(t) { return "#" + t; }).join(" ");
    c.querySelector(".rel-cover").onclick = c.querySelector('[data-x="edit"]').onclick = function() { stOpenElementModal(el); };
    c.querySelector(".rel-at").onclick = function() {
      var text = "@" + handleOf(el);
      (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).then(function() {
        toast(fmt("Copied {h}.", { h: text }));
      }, function() { toast(text); });
    };
    c.querySelector('[data-x="use"]').onclick = function() { useFromAssets(el); };
    return c;
  }

  // From Assets: open the image creator in reference mode with the Element attached and @handle typed.
  function useFromAssets(el) {
    if (typeof window.stSetKind !== "function") return useElement(el);
    var kind = el.voice && !refsOf(el).length ? "video" : "image";
    if (location.pathname !== "/studio") history.pushState({ kind: kind }, "", "/studio?kind=" + kind);
    if (kind === "video") window.stSetSubtab("video", "reference_to_video");
    else window.stSetKind("image");
    setTimeout(function() { useElement(el); }, 80);
  }

  function addStarterCast(btn) {
    if (btn) btn.disabled = true;
    api("POST", API + "/presets").then(function(d) {
      var added = (d.added || []).map(function(e) { return "@" + e.handle; });
      toast(added.length ? fmt("Added {n} Elements: {list}", { n: added.length, list: added.join(", ") }) : T("The RITA starter cast is already in your library."));
      reloadElements();
    }).catch(function(err) { toast(err.message); }).then(function() {
      if (btn) btn.disabled = false;
    });
  }

  function stChangeElementsPage() {}

  // ── save any creation as an Element (History Tools) ─────────────────────────────────
  // Opens the Element form filled in; resolves with the saved Element, or null when closed.
  // { instant: true } saves straight away instead.
  function ritaSaveAsElement(opts) {
    opts = opts || {};
    var name = String(opts.name || "").trim() || T("New Element");
    var images = [].concat(opts.imageUrls || [], opts.imageUrl ? [opts.imageUrl] : []).slice(0, MAX_REFS);
    var description = String(opts.prompt || opts.description || "").trim().slice(0, 2000);
    if (opts.instant) {
      return Promise.all(images.map(keyForUrl)).then(function(keys) {
        return api("POST", API, { name: name.slice(0, 60), category: opts.category || "character", description: description,
          tags: opts.tags || [], ref_keys: keys });
      }).then(function(d) {
        toast(fmt("Saved @{h}. Type it in any prompt.", { h: d.element.handle }));
        reloadElements();
        return d.element;
      });
    }
    return new Promise(function(resolve) {
      stOpenElementModal(null, { name: opts.name ? name.slice(0, 60) : "", category: opts.category, description: description,
        tags: opts.tags, imageUrls: images, onDone: resolve });
    });
  }

  // Expand @handles into their Prompt DNA, for callers that send text to a model that can't see the pictures.
  function ritaExpandMentions(text) {
    var notes = [];
    String(text || "").replace(/@([a-z0-9][a-z0-9_-]*)/gi, function(m, h) {
      var el = (ST.elements || []).find(function(e) { return handleOf(e) === h.toLowerCase(); });
      if (el && el.description && notes.indexOf(el) < 0) notes.push(el);
      return m;
    });
    return notes.length ? text + "\n\n" + notes.map(function(el) { return "@" + handleOf(el) + ": " + el.description; }).join("\n") : text;
  }

  // ── wire into the page ───────────────────────────────────────────────────────────────
  window.ELEMENT_TAGS = CATS.map(function(c) { return c.tag; });
  window.EL_TAG_LABELS = Object.assign(window.EL_TAG_LABELS || {}, { characters: "Characters", scenes: "Locations", items: "Props",
    costumes: "Props", animals: "Characters", styles: "Styles", voices: "Voices" });
  if (window.MP_CATS) {
    window.MP_CATS.styles = ["styles", "effects"];
    window.MP_CATS.voices = ["voices"];
  }
  if (window.MP_CAT_LABELS) Object.assign(window.MP_CAT_LABELS, { styles: "Styles", voices: "Voices" });
  if (window.MP_ICONS) Object.assign(window.MP_ICONS, { styles: CAT.style.icon, voices: CAT.voice.icon, sparkle: ICON.sparkle });
  if (window.MP_TYPE_LABELS) Object.assign(window.MP_TYPE_LABELS, { styles: "Style", voices: "Voice" });

  Object.assign(window, {
    stElementsStale: stElementsStale,
    stLoadElements: stLoadElements,
    stOpenElementPicker: stOpenElementPicker,
    stOpenElementModal: stOpenElementModal,
    stRenderElementsView: stRenderElementsView,
    stChangeElementsPage: stChangeElementsPage,
    elOpenModal: stOpenElementModal,
    elCloseModal: closeModal,
    elAddHistoryImage: function(url) {
      if (!ELD) stOpenElementModal(null);
      addPhotoUrl(url);
    },
    elRenderPrimary: function() { if (ELD) renderPhotos(); },
    elRenderAngles: function() { if (ELD) renderPhotos(); },
    mpPickElement: mpPickElement,
    mpInsertMention: mpInsertMention,
    ritaSaveAsElement: ritaSaveAsElement,
    ritaExpandMentions: ritaExpandMentions
  });
  if (typeof window.mpRenderElements === "function" && typeof window.mpButton === "function") window.mpRenderElements = mpRenderElements;

  if (IS_AGENT) {
    var ag = document.getElementById("agPrompt");
    ag.addEventListener("input", function() { setTimeout(function() { agentPromptInput(ag); }, 0); });
    ag.addEventListener("blur", function() { setTimeout(closeMention, 120); });
  } else if (document.getElementById("stPrompt")) {
    Object.assign(window, { stPromptInput: stPromptInput, stPickMention: stPickMention, stAddElementRef: stAddElementRef,
      stCloseMentionPop: closeMention });
  }

  // Load once in the background so @ shows the library on the first keystroke, and fill Assets if it is open now.
  stLoadElements();
})();
