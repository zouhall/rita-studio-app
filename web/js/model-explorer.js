// Unified 920-Model Explorer, Family Picker Styling & Inline Quick-Run Drawer for RITA STUDIO
(function() {
  if (window.__ritaModelExplorerInit) return;
  window.__ritaModelExplorerInit = true;

  var FAV_KEY = "rita-fav-models";
  var PAGE_SIZE = 80;
  var state = {
    data: null,
    loading: false,
    open: false,
    tab: "all",
    query: "",
    sort: "featured",
    shown: PAGE_SIZE,
    activeModel: null,
    running: false,
    pollTimer: null
  };

  var t = function(s) { return typeof window.ohT === "function" ? window.ohT(s) : s; };

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function getFavs() {
    try {
      var a = JSON.parse(localStorage.getItem(FAV_KEY) || "[]");
      return Array.isArray(a) ? a : [];
    } catch (e) { return []; }
  }

  function isFav(slug) {
    return getFavs().indexOf(slug) !== -1;
  }

  function toggleFav(slug) {
    var favs = getFavs();
    var idx = favs.indexOf(slug);
    if (idx !== -1) favs.splice(idx, 1);
    else favs.push(slug);
    try { localStorage.setItem(FAV_KEY, JSON.stringify(favs)); } catch (e) {}
    renderGrid();
    renderTabs();
  }

  function classify(m) {
    var cat = (m.category || "").toLowerCase();
    var slug = (m.slug || "").toLowerCase();
    if (cat.indexOf("3d") !== -1 || /meshy|tripo|hunyuan-3d|trellis|rodin|3d/.test(slug)) return "3d";
    if (cat.indexOf("train") !== -1 || /lora-train|trainer|train-/.test(slug)) return "lora";
    if (cat.indexOf("lipsync") !== -1 || /lipsync|lip-sync|omnihuman|latentsync|sync-|infinitetalk|heygen|talking/.test(slug)) return "lipsync";
    if (cat === "text-to-text" || cat.indexOf("text-to-text") !== -1) return "text";
    if (cat.indexOf("audio") !== -1 || cat.indexOf("music") !== -1 || cat.indexOf("speech") !== -1 || /suno-|lyria|elevenlabs|minimax-speech|seed-tts|fish-s2|mmaudio|whisper/.test(slug)) return "audio";
    if (cat.indexOf("video-to-video") !== -1 || cat.indexOf("video-edit") !== -1 || /video-edit|upscale-video|reframe|motion-control|face-swap|remix-video|dubbing/.test(slug)) return "v2v";
    if (cat.indexOf("image-to-video") !== -1 || /-i2v$|image-to-video/.test(slug)) return "i2v";
    if (cat.indexOf("video") !== -1 || /text-to-video|-t2v$/.test(slug)) return "video";
    if (cat.indexOf("image-to-image") !== -1 || cat.indexOf("image-edit") !== -1 || /-edit$|upscale|background-remov|inpaint|outpaint|skin-enhancer/.test(slug)) return "i2i";
    if (cat.indexOf("image") !== -1 || /text-to-image|-t2i$/.test(slug)) return "image";
    return "other";
  }

  var TABS = [
    { id: "all", label: "All" },
    { id: "fav", label: "★ Saved" },
    { id: "image", label: "Image" },
    { id: "i2i", label: "I2I / Edit" },
    { id: "video", label: "Video" },
    { id: "i2v", label: "I2V" },
    { id: "v2v", label: "V2V / Tools" },
    { id: "audio", label: "Audio & Music" },
    { id: "lipsync", label: "Lip Sync" },
    { id: "3d", label: "3D" },
    { id: "lora", label: "LoRA / Train" },
    { id: "text", label: "Text / Agent" },
    { id: "other", label: "Other" }
  ];

  function injectStyles() {
    if (document.getElementById("ritaModelExplorerCss")) return;
    var css = [
      /* Composer dropdown pills, favorites & footer */
      ".studio-dd-pills{display:flex;gap:6px;padding:8px 10px 6px;overflow-x:auto;scrollbar-width:none;border-bottom:1px solid var(--border-subtle,rgba(255,255,255,.07));flex:0 0 auto}",
      ".studio-dd-pills::-webkit-scrollbar{display:none}",
      ".studio-dd-pill{flex:0 0 auto;padding:4px 10px;border-radius:999px;border:1px solid var(--border-2,rgba(255,255,255,.14));background:transparent;color:var(--text-muted);font:inherit;font-size:11.5px;font-weight:600;cursor:pointer;white-space:nowrap;transition:.14s}",
      ".studio-dd-pill:hover{border-color:var(--text-faint);color:var(--text)}",
      ".studio-dd-pill.on{background:var(--accent,#ff0099);border-color:var(--accent,#ff0099);color:var(--accent-fg,#fff)}",
      ".studio-dd-fav{flex:0 0 auto;border:none;background:none;color:var(--text-faint);font-size:15px;line-height:1;padding:4px 6px;border-radius:6px;cursor:pointer;margin-left:auto}",
      ".studio-dd-fav:hover{color:var(--text);background:var(--surface-3,rgba(255,255,255,.08))}",
      ".studio-dd-fav.on{color:#facc15}",
      ".studio-dd-foot{padding:8px 10px;border-top:1px solid var(--border-subtle,rgba(255,255,255,.07));background:var(--surface);flex:0 0 auto}",
      ".studio-dd-explore{width:100%;padding:8px 12px;border-radius:10px;border:1px solid var(--border-2,rgba(255,255,255,.14));background:var(--surface-2,rgba(255,255,255,.04));color:var(--text);font:inherit;font-size:12.5px;font-weight:600;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:6px;transition:.15s}",
      ".studio-dd-explore:hover{border-color:var(--accent,#ff0099);color:var(--accent,#ff0099)}",
      /* Apps page explorer banner */
      ".rme-banner{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;padding:18px 22px;margin:0 0 24px;border-radius:18px;border:1px solid var(--border-2,rgba(255,255,255,.14));background:linear-gradient(135deg,color-mix(in srgb,var(--accent,#ff0099) 14%,var(--surface)),var(--surface-2,rgba(255,255,255,.04)))}",
      ".rme-banner h2{margin:0 0 4px;font-size:17px;font-weight:700;color:var(--text)}",
      ".rme-banner p{margin:0;font-size:13px;color:var(--text-muted)}",
      /* Explorer modal */
      ".rme-ov{position:fixed;inset:0;z-index:1200;display:none;align-items:center;justify-content:center;padding:20px;background:rgba(10,5,16,.76);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px)}",
      ".rme-ov.open{display:flex}",
      ".rme-modal{position:relative;width:min(1180px,96vw);height:min(860px,92vh);display:flex;flex-direction:column;overflow:hidden;border-radius:22px;border:1px solid var(--border-2,rgba(255,255,255,.14));background:var(--surface,#170a24);color:var(--text,#f8f5fb);box-shadow:0 30px 90px rgba(0,0,0,.55)}",
      ".rme-head{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:16px 20px;border-bottom:1px solid var(--border-subtle,rgba(255,255,255,.08))}",
      ".rme-title-wrap{display:flex;align-items:center;gap:10px;margin-right:auto}",
      ".rme-title-wrap h2{margin:0;font-size:18px;font-weight:800;letter-spacing:-.02em}",
      ".rme-count{font-size:11.5px;font-weight:700;padding:3px 10px;border-radius:999px;background:var(--accent-soft,rgba(255,0,153,.16));color:var(--accent,#ff0099)}",
      ".rme-search{flex:1 1 220px;max-width:340px;height:36px;padding:0 12px;border-radius:10px;border:1px solid var(--border-2,rgba(255,255,255,.14));background:var(--surface-2,rgba(255,255,255,.04));color:var(--text);font:inherit;font-size:13px}",
      ".rme-sort{height:36px;padding:0 10px;border-radius:10px;border:1px solid var(--border-2,rgba(255,255,255,.14));background:var(--surface-2,rgba(255,255,255,.04));color:var(--text);font:inherit;font-size:12.5px}",
      ".rme-close{width:34px;height:34px;border-radius:50%;border:1px solid var(--border-2,rgba(255,255,255,.14));background:transparent;color:var(--text);font-size:20px;line-height:1;cursor:pointer;display:grid;place-items:center}",
      ".rme-close:hover{background:var(--surface-3,rgba(255,255,255,.1))}",
      ".rme-tabs{display:flex;gap:6px;padding:10px 20px;overflow-x:auto;scrollbar-width:none;border-bottom:1px solid var(--border-subtle,rgba(255,255,255,.08));flex:0 0 auto}",
      ".rme-tabs::-webkit-scrollbar{display:none}",
      ".rme-tab{flex:0 0 auto;padding:6px 12px;border-radius:999px;border:1px solid var(--border-2,rgba(255,255,255,.14));background:transparent;color:var(--text-muted);font:inherit;font-size:12px;font-weight:600;cursor:pointer;white-space:nowrap;transition:.14s}",
      ".rme-tab:hover{color:var(--text);border-color:var(--text-faint)}",
      ".rme-tab.on{background:var(--accent,#ff0099);border-color:var(--accent,#ff0099);color:var(--accent-fg,#fff)}",
      ".rme-body{flex:1;min-height:0;overflow-y:auto;padding:16px 20px 24px}",
      ".rme-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}",
      ".rme-card{display:flex;flex-direction:column;gap:8px;padding:14px;border-radius:14px;border:1px solid var(--border,rgba(255,255,255,.1));background:var(--surface-2,rgba(255,255,255,.03));transition:border-color .15s,transform .15s}",
      ".rme-card:hover{border-color:var(--accent,#ff0099)}",
      ".rme-card-top{display:flex;align-items:flex-start;justify-content:space-between;gap:8px}",
      ".rme-creator{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;color:var(--text-faint)}",
      ".rme-name{font-size:14px;font-weight:700;line-height:1.28;color:var(--text);word-break:break-word}",
      ".rme-slug{font-family:'JetBrains Mono',ui-monospace,monospace;font-size:11px;color:var(--text-faint);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}",
      ".rme-desc{font-size:12px;line-height:1.45;color:var(--text-muted);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;min-height:1.4em}",
      ".rme-meta{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:auto}",
      ".rme-tag{font-size:10.5px;font-weight:600;padding:2px 8px;border-radius:999px;background:var(--surface-3,rgba(255,255,255,.08));color:var(--text-muted)}",
      ".rme-price{font-size:11px;font-weight:700;color:var(--accent,#ff0099);margin-left:auto}",
      ".rme-acts{display:flex;gap:6px;margin-top:4px}",
      ".rme-btn{flex:1;padding:7px 10px;border-radius:9px;border:1px solid var(--border-2,rgba(255,255,255,.16));background:transparent;color:var(--text);font:inherit;font-size:12px;font-weight:600;cursor:pointer;text-align:center;transition:.14s}",
      ".rme-btn:hover{border-color:var(--text-faint);background:var(--surface-3,rgba(255,255,255,.06))}",
      ".rme-btn.primary{background:var(--accent,#ff0099);border-color:var(--accent,#ff0099);color:var(--accent-fg,#fff)}",
      ".rme-btn.primary:hover{filter:brightness(1.08)}",
      ".rme-fav{border:none;background:none;color:var(--text-faint);font-size:16px;cursor:pointer;padding:2px 4px;line-height:1;flex:0 0 auto}",
      ".rme-fav.on{color:#facc15}",
      ".rme-more{display:block;margin:18px auto 0;padding:9px 20px;border-radius:999px;border:1px solid var(--border-2);background:var(--surface-2);color:var(--text);font:inherit;font-size:13px;font-weight:600;cursor:pointer}",
      ".rme-more:hover{border-color:var(--accent)}",
      /* Quick-Run Drawer */
      ".rme-drawer{position:absolute;inset:0;z-index:10;display:none;flex-direction:column;background:var(--surface,#170a24)}",
      ".rme-drawer.open{display:flex}",
      ".rme-dhead{display:flex;align-items:center;gap:12px;padding:14px 20px;border-bottom:1px solid var(--border-subtle,rgba(255,255,255,.08))}",
      ".rme-dbody{flex:1;min-height:0;overflow-y:auto;padding:18px 20px;display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,.95fr);gap:20px}",
      "@media(max-width:820px){.rme-dbody{grid-template-columns:1fr}}",
      ".rme-field{display:flex;flex-direction:column;gap:5px;margin-bottom:12px}",
      ".rme-field label{font-size:12px;font-weight:600;color:var(--text-muted);display:flex;align-items:center;gap:6px}",
      ".rme-req{color:var(--accent,#ff0099);font-size:11px}",
      ".rme-field input,.rme-field textarea,.rme-field select{width:100%;box-sizing:border-box;padding:9px 11px;border-radius:10px;border:1px solid var(--border-2,rgba(255,255,255,.15));background:var(--surface-2,rgba(255,255,255,.04));color:var(--text);font:inherit;font-size:13px}",
      ".rme-field textarea{min-height:86px;resize:vertical}",
      ".rme-upload-row{display:flex;gap:8px;align-items:center}",
      ".rme-upload-row input{flex:1}",
      ".rme-out{border-radius:14px;border:1px solid var(--border,rgba(255,255,255,.1));background:var(--surface-2,rgba(255,255,255,.03));padding:16px;display:flex;flex-direction:column;gap:12px;min-height:240px}",
      ".rme-out img,.rme-out video{max-width:100%;max-height:420px;border-radius:10px;object-fit:contain;background:#000}",
      ".rme-out audio{width:100%}",
      ".rme-out-text{white-space:pre-wrap;font-size:13.5px;line-height:1.6;color:var(--text)}",
      ".rme-err{color:#f87171;font-size:13px;font-weight:500}"
    ].join("\n");
    var st = document.createElement("style");
    st.id = "ritaModelExplorerCss";
    st.textContent = css;
    document.head.appendChild(st);
  }

  function ensureModal() {
    var existing = document.getElementById("ritaModelExplorerOv");
    if (existing) return existing;
    injectStyles();
    var ov = document.createElement("div");
    ov.className = "rme-ov";
    ov.id = "ritaModelExplorerOv";
    ov.innerHTML = [
      '<div class="rme-modal" role="dialog" aria-modal="true" aria-label="Model Explorer">',
      '  <div class="rme-head">',
      '    <div class="rme-title-wrap">',
      '      <h2>' + esc(t("Model Explorer")) + '</h2>',
      '      <span class="rme-count" id="rmeCount">…</span>',
      '    </div>',
      '    <input type="search" class="rme-search" id="rmeSearch" placeholder="' + esc(t("Search 920+ models, creators, 3D, LoRA…")) + '"/>',
      '    <select class="rme-sort" id="rmeSort" aria-label="Sort">',
      '      <option value="featured">' + esc(t("Featured")) + '</option>',
      '      <option value="name">' + esc(t("Name A–Z")) + '</option>',
      '      <option value="price_asc">' + esc(t("Price: Low → High")) + '</option>',
      '      <option value="price_desc">' + esc(t("Price: High → Low")) + '</option>',
      '    </select>',
      '    <button type="button" class="rme-close" id="rmeClose" aria-label="Close">×</button>',
      '  </div>',
      '  <div class="rme-tabs" id="rmeTabs"></div>',
      '  <div class="rme-body" id="rmeBody">',
      '    <div class="rme-grid" id="rmeGrid"></div>',
      '    <button type="button" class="rme-more" id="rmeMore" hidden></button>',
      '  </div>',
      '  <div class="rme-drawer" id="rmeDrawer">',
      '    <div class="rme-dhead">',
      '      <button type="button" class="rme-btn" id="rmeBack" style="flex:0 0 auto;padding:6px 12px">← ' + esc(t("Back to catalog")) + '</button>',
      '      <div style="min-width:0;flex:1">',
      '        <div class="rme-name" id="rmeDName"></div>',
      '        <div class="rme-slug" id="rmeDSlug"></div>',
      '      </div>',
      '      <span class="rme-count" id="rmeDPrice" hidden></span>',
      '      <button type="button" class="rme-close" id="rmeDClose" aria-label="Close">×</button>',
      '    </div>',
      '    <div class="rme-dbody">',
      '      <form id="rmeForm"></form>',
      '      <div class="rme-out" id="rmeOut">',
      '        <div style="color:var(--text-faint);font-size:13px">' + esc(t("Configure inputs and click Run Model to generate via RITA Engine.")) + '</div>',
      '      </div>',
      '    </div>',
      '  </div>',
      '</div>'
    ].join("");
    document.body.appendChild(ov);

    ov.addEventListener("click", function(e) {
      if (e.target === ov) closeModal();
    });
    document.getElementById("rmeClose").onclick = closeModal;
    document.getElementById("rmeDClose").onclick = closeModal;
    document.getElementById("rmeBack").onclick = closeDrawer;
    document.getElementById("rmeSearch").oninput = function() {
      state.query = this.value;
      state.shown = PAGE_SIZE;
      renderGrid();
    };
    document.getElementById("rmeSort").onchange = function() {
      state.sort = this.value;
      state.shown = PAGE_SIZE;
      renderGrid();
    };
    document.getElementById("rmeMore").onclick = function() {
      state.shown += PAGE_SIZE;
      renderGrid();
    };
    document.addEventListener("keydown", function(e) {
      if (e.key === "Escape" && state.open) {
        if (state.activeModel) closeDrawer();
        else closeModal();
      }
    });
    return ov;
  }

  function loadCatalog() {
    if (state.data) return Promise.resolve(state.data);
    if (state.loading) return state.loading;
    state.loading = fetch("/studio/api/models/all")
      .then(function(r) { return r.json(); })
      .then(function(d) {
        var list = (d && Array.isArray(d.models)) ? d.models : [];
        list.forEach(function(m, idx) {
          m._tab = classify(m);
          m._idx = idx;
        });
        state.data = { total: d.total || list.length, models: list };
        updateExploreLabels(state.data.total);
        return state.data;
      })
      .catch(function() {
        state.loading = false;
        return { total: 0, models: [] };
      });
    return state.loading;
  }

  function updateExploreLabels(total) {
    if (!total) return;
    var btn = document.getElementById("stExploreModelsBtn");
    if (btn) btn.textContent = t("Explore all {n} models →").replace("{n}", total);
    var bc = document.getElementById("rmeBannerCount");
    if (bc) bc.textContent = total;
  }

  function filteredModels() {
    if (!state.data) return [];
    var q = (state.query || "").trim().toLowerCase();
    var favs = getFavs();
    var rows = state.data.models.filter(function(m) {
      if (state.tab === "fav" && favs.indexOf(m.slug) === -1) return false;
      if (state.tab !== "all" && state.tab !== "fav" && m._tab !== state.tab) return false;
      if (!q) return true;
      var hay = (m.name + " " + m.slug + " " + (m.creator || "") + " " + (m.family || "") + " " + (m.category || "") + " " + (m.description || "")).toLowerCase();
      return hay.indexOf(q) !== -1;
    });
    if (state.sort === "name") {
      rows.sort(function(a, b) { return a.name.localeCompare(b.name); });
    } else if (state.sort === "price_asc") {
      rows.sort(function(a, b) {
        var av = typeof a.cost === "number" ? a.cost : 999999;
        var bv = typeof b.cost === "number" ? b.cost : 999999;
        return av - bv || a.name.localeCompare(b.name);
      });
    } else if (state.sort === "price_desc") {
      rows.sort(function(a, b) {
        var av = typeof a.cost === "number" ? a.cost : -1;
        var bv = typeof b.cost === "number" ? b.cost : -1;
        return bv - av || a.name.localeCompare(b.name);
      });
    } else {
      rows.sort(function(a, b) {
        var af = favs.indexOf(a.slug) !== -1 ? 0 : 1;
        var bf = favs.indexOf(b.slug) !== -1 ? 0 : 1;
        return af - bf || a._idx - b._idx;
      });
    }
    return rows;
  }

  function renderTabs() {
    var el = document.getElementById("rmeTabs");
    if (!el || !state.data) return;
    var counts = { all: state.data.models.length, fav: 0 };
    var favs = getFavs();
    state.data.models.forEach(function(m) {
      counts[m._tab] = (counts[m._tab] || 0) + 1;
      if (favs.indexOf(m.slug) !== -1) counts.fav++;
    });
    el.innerHTML = TABS.map(function(tb) {
      var n = counts[tb.id] || 0;
      return '<button type="button" class="rme-tab' + (state.tab === tb.id ? " on" : "") + '" data-tab="' + tb.id + '">' + esc(t(tb.label)) + ' <span style="opacity:.75">(' + n + ')</span></button>';
    }).join("");
    Array.prototype.forEach.call(el.querySelectorAll(".rme-tab"), function(b) {
      b.onclick = function() {
        state.tab = b.getAttribute("data-tab") || "all";
        state.shown = PAGE_SIZE;
        renderTabs();
        renderGrid();
        var body = document.getElementById("rmeBody");
        if (body) body.scrollTop = 0;
      };
    });
  }

  function studioLinkFor(m) {
    if (m._tab === "image" || m._tab === "i2i") {
      return { kind: "image", tab: "text_to_image", label: t("Open in Studio"), url: "/studio?kind=image&tab=text_to_image&model=" + encodeURIComponent(m.slug) };
    }
    if (m._tab === "video") {
      return { kind: "video", tab: "text_to_video", label: t("Open in Studio"), url: "/studio?kind=video&tab=text_to_video&model=" + encodeURIComponent(m.slug) };
    }
    if (m._tab === "i2v") {
      return { kind: "video", tab: "image_to_video", label: t("Open in Studio"), url: "/studio?kind=video&tab=image_to_video&model=" + encodeURIComponent(m.slug) };
    }
    if (m._tab === "text") {
      return { kind: "agent", label: t("Use in Agent"), url: "/studio/agent?model=" + encodeURIComponent(m.slug) };
    }
    return null;
  }

  function openInStudio(m) {
    var link = studioLinkFor(m);
    if (!link) {
      openDrawer(m);
      return;
    }
    if (link.kind === "agent") {
      location.href = link.url;
      return;
    }
    if (location.pathname === "/studio" && typeof window.stSetKind === "function" && typeof window.stWantModel === "function") {
      closeModal();
      window.stWantModel(m.slug, link.tab);
      window.stSetKind(link.kind);
      if (typeof window.stSetSubtab === "function") {
        try { window.stSetSubtab(link.kind, link.tab); } catch (e) {}
      }
      return;
    }
    location.href = link.url;
  }

  function renderGrid() {
    var grid = document.getElementById("rmeGrid");
    var moreBtn = document.getElementById("rmeMore");
    var countEl = document.getElementById("rmeCount");
    if (!grid) return;
    var rows = filteredModels();
    if (countEl && state.data) {
      countEl.textContent = rows.length === state.data.total
        ? (state.data.total + " " + t("live models"))
        : (rows.length + " / " + state.data.total);
    }
    if (!rows.length) {
      grid.innerHTML = '<div style="grid-column:1/-1;text-align:center;padding:42px 16px;color:var(--text-faint);font-size:13.5px">' + esc(t("No matching models found.")) + '</div>';
      if (moreBtn) moreBtn.hidden = true;
      return;
    }
    var slice = rows.slice(0, state.shown);
    grid.innerHTML = slice.map(function(m) {
      var fav = isFav(m.slug);
      var link = studioLinkFor(m);
      var acts = link
        ? '<button type="button" class="rme-btn primary" data-open="' + esc(m.slug) + '">' + esc(link.label) + '</button><button type="button" class="rme-btn" data-run="' + esc(m.slug) + '">' + esc(t("Quick Run")) + '</button>'
        : '<button type="button" class="rme-btn primary" data-run="' + esc(m.slug) + '">' + esc(t("Quick Run")) + '</button>';
      return [
        '<div class="rme-card">',
        '  <div class="rme-card-top">',
        '    <div style="min-width:0;flex:1">',
        '      <div class="rme-creator">' + esc(m.creator || m.family || "RITA") + '</div>',
        '      <div class="rme-name">' + esc(m.name) + '</div>',
        '    </div>',
        '    <button type="button" class="rme-fav' + (fav ? ' on' : '') + '" data-fav="' + esc(m.slug) + '" title="Favorite">' + (fav ? '★' : '☆') + '</button>',
        '  </div>',
        '  <div class="rme-slug" title="' + esc(m.slug) + '">' + esc(m.slug) + '</div>',
        m.description ? ('  <div class="rme-desc">' + esc(m.description) + '</div>') : '',
        '  <div class="rme-meta">',
        '    <span class="rme-tag">' + esc(m.category || "model") + '</span>',
        m.price ? ('    <span class="rme-price">' + esc(m.price) + '</span>') : '',
        '  </div>',
        '  <div class="rme-acts">' + acts + '</div>',
        '</div>'
      ].join("");
    }).join("");

    var bySlug = {};
    slice.forEach(function(m) { bySlug[m.slug] = m; });

    Array.prototype.forEach.call(grid.querySelectorAll("[data-fav]"), function(b) {
      b.onclick = function() { toggleFav(b.getAttribute("data-fav")); };
    });
    Array.prototype.forEach.call(grid.querySelectorAll("[data-open]"), function(b) {
      b.onclick = function() {
        var m = bySlug[b.getAttribute("data-open")];
        if (m) openInStudio(m);
      };
    });
    Array.prototype.forEach.call(grid.querySelectorAll("[data-run]"), function(b) {
      b.onclick = function() {
        var m = bySlug[b.getAttribute("data-run")];
        if (m) openDrawer(m);
      };
    });

    if (moreBtn) {
      var rem = rows.length - slice.length;
      moreBtn.hidden = rem <= 0;
      if (rem > 0) moreBtn.textContent = t("Show more") + " (" + rem + " " + t("remaining") + ")";
    }
  }

  function isMediaField(name) {
    if (/image|mask|swap|face|photo|frame|avatar/i.test(name) && /url|list|image/i.test(name)) return "image";
    if (/video/i.test(name) && /url|list|video/i.test(name)) return "video";
    if (/audio|voice|song|music/i.test(name) && /url|list|audio/i.test(name)) return "audio";
    return null;
  }

  function renderFieldHtml(name, isReq) {
    var mediaKind = isMediaField(name);
    var reqMark = isReq ? '<span class="rme-req">*</span>' : '';
    var id = "rme_f_" + name.replace(/[^a-zA-Z0-9_]/g, "_");
    if (/prompt|text|lyrics|script|caption|description|instruction/i.test(name)) {
      return '<div class="rme-field"><label for="' + id + '">' + esc(name) + reqMark + '</label><textarea id="' + id + '" name="' + esc(name) + '"' + (isReq ? ' required' : '') + ' placeholder="' + esc("Enter " + name.replace(/_/g, " ") + "…") + '"></textarea></div>';
    }
    if (mediaKind) {
      var acc = mediaKind + "/*";
      return [
        '<div class="rme-field">',
        '  <label for="' + id + '">' + esc(name) + reqMark + '</label>',
        '  <div class="rme-upload-row">',
        '    <input type="text" id="' + id + '" name="' + esc(name) + '"' + (isReq ? ' required' : '') + ' placeholder="https://… or upload ' + mediaKind + '"/>',
        '    <button type="button" class="rme-btn" data-up-for="' + id + '" data-accept="' + acc + '" style="flex:0 0 auto;padding:8px 12px">' + esc(t("Upload")) + '</button>',
        '  </div>',
        '</div>'
      ].join("");
    }
    if (name === "aspect_ratio") {
      return '<div class="rme-field"><label for="' + id + '">' + esc(name) + reqMark + '</label><select id="' + id + '" name="' + esc(name) + '"><option value="">Default</option><option>1:1</option><option>16:9</option><option>9:16</option><option>4:3</option><option>3:4</option><option>3:2</option><option>2:3</option></select></div>';
    }
    if (/^(seed|duration|steps|num_|max_|width|height|fps|upscale_factor|scale)/i.test(name)) {
      return '<div class="rme-field"><label for="' + id + '">' + esc(name) + reqMark + '</label><input type="number" step="any" id="' + id + '" name="' + esc(name) + '"' + (isReq ? ' required' : '') + '/></div>';
    }
    return '<div class="rme-field"><label for="' + id + '">' + esc(name) + reqMark + '</label><input type="text" id="' + id + '" name="' + esc(name) + '"' + (isReq ? ' required' : '') + '/></div>';
  }

  function openDrawer(m) {
    state.activeModel = m;
    if (state.pollTimer) { clearTimeout(state.pollTimer); state.pollTimer = null; }
    var drawer = document.getElementById("rmeDrawer");
    document.getElementById("rmeDName").textContent = m.name;
    document.getElementById("rmeDSlug").textContent = m.slug + " · " + (m.category || "model");
    var pr = document.getElementById("rmeDPrice");
    if (pr) {
      pr.hidden = !m.price;
      pr.textContent = m.price || "";
    }
    var form = document.getElementById("rmeForm");
    var out = document.getElementById("rmeOut");
    out.innerHTML = '<div style="color:var(--text-faint);font-size:13px">' + esc(m.description || t("Configure inputs and click Run Model to generate via RITA Engine.")) + '</div>';

    var fields = (m.input_fields && m.input_fields.length) ? m.input_fields.slice() : ["prompt"];
    var reqSet = {};
    (m.required_fields || []).forEach(function(r) { reqSet[r] = true; });
    var primary = [];
    var extra = [];
    fields.forEach(function(f) {
      if (reqSet[f] || /^(prompt|text|image_url|images_list|video_url|audio_url|aspect_ratio|resolution|duration)$/i.test(f)) {
        primary.push(f);
      } else {
        extra.push(f);
      }
    });
    if (!primary.length) primary = fields.slice(0, 4);

    var html = primary.map(function(f) { return renderFieldHtml(f, !!reqSet[f]); }).join("");
    if (extra.length) {
      html += '<details style="margin:8px 0 14px"><summary style="cursor:pointer;font-size:12.5px;font-weight:600;color:var(--text-muted);margin-bottom:10px">' + esc(t("Advanced fields")) + ' (' + extra.length + ')</summary>'
        + extra.map(function(f) { return renderFieldHtml(f, !!reqSet[f]); }).join("")
        + '</details>';
    }
    html += '<button type="submit" class="rme-btn primary" id="rmeRunBtn" style="width:100%;padding:11px 16px;font-size:13.5px">' + esc(t("Run Model")) + '</button>';
    form.innerHTML = html;

    Array.prototype.forEach.call(form.querySelectorAll("[data-up-for]"), function(btn) {
      btn.onclick = function() {
        var inp = document.getElementById(btn.getAttribute("data-up-for"));
        var fileInp = document.createElement("input");
        fileInp.type = "file";
        fileInp.accept = btn.getAttribute("data-accept") || "*/*";
        fileInp.onchange = function() {
          var f = fileInp.files && fileInp.files[0];
          if (!f) return;
          btn.disabled = true;
          btn.textContent = "…";
          var fd = new FormData();
          fd.append("file", f);
          fetch("/studio/api/uploads", { method: "POST", body: fd })
            .then(function(r) { return r.json().then(function(d) { return { ok: r.ok, d: d }; }); })
            .then(function(res) {
              btn.disabled = false;
              btn.textContent = t("Upload");
              if (res.ok && res.d && res.d.url && inp) inp.value = res.d.url;
            })
            .catch(function() {
              btn.disabled = false;
              btn.textContent = t("Upload");
            });
        };
        fileInp.click();
      };
    });

    form.onsubmit = function(ev) {
      ev.preventDefault();
      runQuickModel(m, form);
    };
    drawer.classList.add("open");
  }

  function closeDrawer() {
    state.activeModel = null;
    if (state.pollTimer) { clearTimeout(state.pollTimer); state.pollTimer = null; }
    var d = document.getElementById("rmeDrawer");
    if (d) d.classList.remove("open");
  }

  function renderOutputs(data, text) {
    var out = document.getElementById("rmeOut");
    if (!out) return;
    if (text != null) {
      out.innerHTML = '<div class="rme-out-text">' + esc(text) + '</div>';
      return;
    }
    var items = Array.isArray(data) ? data : [];
    if (!items.length) {
      out.innerHTML = '<div class="rme-err">' + esc(t("Model completed without returning output files.")) + '</div>';
      return;
    }
    out.innerHTML = items.map(function(it) {
      var u = it.url || "";
      if (it.kind === "image") return '<img src="' + esc(u) + '" alt="Generated output"/><a class="rme-btn" href="' + esc(u) + '" download target="_blank" rel="noopener">' + esc(t("Download image")) + '</a>';
      if (it.kind === "video") return '<video src="' + esc(u) + '" controls autoplay loop playsinline></video><a class="rme-btn" href="' + esc(u) + '" download target="_blank" rel="noopener">' + esc(t("Download video")) + '</a>';
      if (it.kind === "audio") return '<audio src="' + esc(u) + '" controls></audio><a class="rme-btn" href="' + esc(u) + '" download target="_blank" rel="noopener">' + esc(t("Download audio")) + '</a>';
      return '<div style="font-size:13px;color:var(--text-muted)">' + esc(it.kind === "3d" ? t("3D model asset ready") : t("Output file ready")) + '</div><a class="rme-btn primary" href="' + esc(u) + '" target="_blank" rel="noopener">' + esc(t("Open / Download output")) + '</a>';
    }).join("");
  }

  function runQuickModel(m, form) {
    var btn = document.getElementById("rmeRunBtn");
    var out = document.getElementById("rmeOut");
    var inputs = {};
    Array.prototype.forEach.call(form.querySelectorAll("input, textarea, select"), function(el) {
      if (!el.name) return;
      var val = (el.value || "").trim();
      if (!val) return;
      if (el.type === "number") {
        var n = Number(val);
        if (isFinite(n)) inputs[el.name] = n;
      } else if (/_list$|_urls$/i.test(el.name)) {
        inputs[el.name] = val.split(/\s*,\s*/).filter(Boolean);
      } else {
        inputs[el.name] = val;
      }
    });
    if (btn) { btn.disabled = true; btn.textContent = t("Running…"); }
    out.innerHTML = '<div style="font-size:13.5px;color:var(--text-muted)">' + esc(t("Submitting to RITA Engine…")) + '</div>';

    fetch("/studio/api/generate/model", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: m.slug, inputs: inputs })
    })
      .then(function(r) { return r.json().then(function(d) { return { ok: r.ok, d: d }; }); })
      .then(function(res) {
        if (!res.ok) {
          if (btn) { btn.disabled = false; btn.textContent = t("Run Model"); }
          out.innerHTML = '<div class="rme-err">' + esc((res.d && res.d.error && res.d.error.message) || t("Generation failed.")) + '</div>';
          return;
        }
        if (res.d.status === "completed") {
          if (btn) { btn.disabled = false; btn.textContent = t("Run Model"); }
          renderOutputs(res.d.data, res.d.text);
          return;
        }
        var jobId = res.d.id;
        out.innerHTML = '<div style="font-size:13.5px;color:var(--text-muted)">' + esc(t("Rendering in RITA Engine…")) + '</div>';
        function poll() {
          fetch("/studio/api/generate/model/" + encodeURIComponent(jobId))
            .then(function(r) { return r.json().then(function(d) { return { ok: r.ok, d: d }; }); })
            .then(function(pr) {
              if (!state.activeModel || state.activeModel.slug !== m.slug) return;
              if (!pr.ok || pr.d.status === "failed") {
                if (btn) { btn.disabled = false; btn.textContent = t("Run Model"); }
                out.innerHTML = '<div class="rme-err">' + esc((pr.d && (pr.d.error && pr.d.error.message || pr.d.error)) || t("Generation failed.")) + '</div>';
                return;
              }
              if (pr.d.status === "completed") {
                if (btn) { btn.disabled = false; btn.textContent = t("Run Model"); }
                renderOutputs(pr.d.data, pr.d.text);
                return;
              }
              state.pollTimer = setTimeout(poll, 2500);
            })
            .catch(function() {
              state.pollTimer = setTimeout(poll, 3500);
            });
        }
        state.pollTimer = setTimeout(poll, 2000);
      })
      .catch(function() {
        if (btn) { btn.disabled = false; btn.textContent = t("Run Model"); }
        out.innerHTML = '<div class="rme-err">' + esc(t("Network error — try again.")) + '</div>';
      });
  }

  function openModal(initialTab) {
    var ov = ensureModal();
    closeDrawer();
    state.open = true;
    state.shown = PAGE_SIZE;
    if (initialTab && TABS.some(function(tb) { return tb.id === initialTab; })) {
      state.tab = initialTab;
    } else {
      state.tab = "all";
    }
    ov.classList.add("open");
    var search = document.getElementById("rmeSearch");
    if (search) {
      search.value = state.query;
      setTimeout(function() { search.focus(); }, 30);
    }
    loadCatalog().then(function() {
      renderTabs();
      renderGrid();
    });
  }

  function closeModal() {
    closeDrawer();
    state.open = false;
    var ov = document.getElementById("ritaModelExplorerOv");
    if (ov) ov.classList.remove("open");
  }

  window.ritaOpenModelExplorer = openModal;

  function mountAppsBanner() {
    var list = document.getElementById("apList");
    if (!list || document.getElementById("rmeAppsBanner")) return;
    injectStyles();
    var box = document.createElement("div");
    box.className = "rme-banner";
    box.id = "rmeAppsBanner";
    box.innerHTML = [
      '<div>',
      '  <h2>' + esc(t("Unified Model Explorer")) + ' · <span id="rmeBannerCount">920</span> ' + esc(t("live models")) + '</h2>',
      '  <p>' + esc(t("Browse and run every Image, Video, Audio, Lip Sync, 3D, LoRA, and Agent model on RITA Engine.")) + '</p>',
      '</div>',
      '<button type="button" class="btn btn-accent" id="rmeAppsOpenBtn">' + esc(t("Explore all models")) + '</button>'
    ].join("");
    list.parentNode.insertBefore(box, list);
    document.getElementById("rmeAppsOpenBtn").onclick = function() { openModal("all"); };
    loadCatalog();
  }

  function boot() {
    injectStyles();
    if (document.body && document.body.getAttribute("data-page") === "apps") {
      mountAppsBanner();
    } else {
      // Pre-fetch count quietly so the Composer dropdown footer shows exact live count
      setTimeout(loadCatalog, 600);
    }
    if (/[?&]explorer=1(?:&|$)/.test(location.search)) {
      openModal("all");
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
