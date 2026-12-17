/* Workflows: a saved chain of generation steps. Each step makes a picture or a video through the same
   endpoints as the Image and Video pages; a later step can start from the picture an earlier one made.
   Prompts may hold {{variables}}, filled in when you run it. */
(function() {
  var RATIOS = ["16:9", "9:16", "1:1", "4:3", "3:4"];
  var catalog = { image: [], video: [] };
  var state = { id: null, name: "", steps: [] };
  var saved = [];
  var running = false, stopped = false;
  var view = {};                    // what each step last showed, so editing or saving does not wipe the results
  var $ = function(id) { return document.getElementById(id); };

  var TEMPLATES = [
    { name: "A picture, then a video from it", steps: [
      { type: "image", prompt: "{{idea}}", aspect: "16:9" },
      { type: "video", from: 0, prompt: "{{motion}}", aspect: "16:9" }] },
    { name: "Three pictures of one idea", steps: [
      { type: "image", prompt: "{{idea}}, wide shot", aspect: "16:9" },
      { type: "image", prompt: "{{idea}}, close-up", aspect: "16:9" },
      { type: "image", prompt: "{{idea}}, seen from above", aspect: "16:9" }] },
    { name: "Make a picture, change it, animate it", steps: [
      { type: "image", prompt: "{{idea}}", aspect: "16:9" },
      { type: "image", from: 0, prompt: "The same scene at night, {{idea}}", aspect: "16:9" },
      { type: "video", from: 1, prompt: "{{motion}}", aspect: "16:9" }] }
  ];

  var counter = 0;
  function newId() { counter += 1; return "s" + Date.now().toString(36) + counter; }
  function byId(id) {
    for (var i = 0; i < state.steps.length; i++) if (state.steps[i].id === id) return i;
    return -1;
  }
  function linked(step) { return !!step.from; }
  function modeOf(step) {
    if (step.type === "image") return linked(step) ? "reference_to_image" : "text_to_image";
    return linked(step) ? "image_to_video" : "text_to_video";
  }
  /* saved steps carry ids; the starting templates name their source by position */
  function normalize(steps) {
    var copy = JSON.parse(JSON.stringify(steps));
    copy.forEach(function(step) { if (!step.id) step.id = newId(); });
    copy.forEach(function(step) {
      if (typeof step.from === "number") step.from = copy[step.from] ? copy[step.from].id : "";
      if (step.from === undefined || step.from === null) step.from = "";
    });
    return copy;
  }
  function hostsFor(step) {
    var mode = modeOf(step), out = [];
    (catalog[step.type] || []).forEach(function(row) {
      (row.providers || []).forEach(function(p) {
        if ((p.modes || []).indexOf(mode) >= 0) out.push({ slug: p.slug, key: row.key, label: row.label + " · " + p.provider + (p.price ? " · " + p.price : ""), p: p });
      });
    });
    return out;
  }
  /* Without a choice, a well-known model rather than whatever the catalog lists first; the label shows its price */
  var LIKED = { image: ["seedream", "flux", "gpt-image", "nano", "qwen"], video: ["seedance", "kling", "wan", "hailuo", "veo"] };
  function preferred(hosts, type) {
    var list = LIKED[type] || [];
    for (var i = 0; i < list.length; i++) {
      for (var j = 0; j < hosts.length; j++) if (String(hosts[j].key).toLowerCase().indexOf(list[i]) >= 0) return hosts[j];
    }
    return hosts[0];
  }
  function hostOf(step) {
    var found = null;
    hostsFor(step).forEach(function(h) { if (h.slug === step.model) found = h; });
    return found;
  }
  function el(tag, attrs, kids) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function(k) {
      if (k === "text") node.textContent = attrs[k];
      else if (k === "class") node.className = attrs[k];
      else if (k.slice(0, 2) === "on") node.addEventListener(k.slice(2), attrs[k]);
      else node.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function(c) { if (c) node.appendChild(c); });
    return node;
  }
  function select(options, value, onchange) {
    var s = el("select", {});
    options.forEach(function(o) {
      var opt = el("option", { value: o.value, text: o.text });
      if (String(o.value) === String(value)) opt.selected = true;
      s.appendChild(opt);
    });
    s.addEventListener("change", function() { onchange(s.value); });
    return s;
  }
  function field(label, control, grow) {
    return el("label", grow ? { class: "grow" } : {}, [document.createTextNode(label), control]);
  }

  // ── editing ────────────────────────────────────────────────────────────────
  function fixStep(step, index) {
    var hosts = hostsFor(step);
    if (!hostOf(step)) step.model = hosts.length ? preferred(hosts, step.type).slug : "";
    var h = hostOf(step);
    var ratios = h && h.p.ratios && h.p.ratios.length ? h.p.ratios : RATIOS;
    if (ratios.indexOf(step.aspect) < 0) step.aspect = ratios[0];
    if (step.type === "video") {
      var durations = h && h.p.durations && h.p.durations.length ? h.p.durations : [5];
      if (durations.indexOf(Number(step.duration)) < 0) step.duration = durations.indexOf(5) >= 0 ? 5 : durations[0];
      var res = h && h.p.resolutions && h.p.resolutions.length ? h.p.resolutions : [];
      if (res.length && res.indexOf(step.resolution) < 0) step.resolution = res[0];
      if (!res.length) step.resolution = "";
    }
    if (step.from) {
      var at = byId(step.from);
      if (at < 0 || at >= index || state.steps[at].type !== "image") step.from = "";
    }
  }
  function render() {
    $("wfName").value = state.name;
    $("wfDelete").hidden = !state.id;
    var box = $("wfSteps");
    box.textContent = "";
    state.steps.forEach(function(step, i) { fixStep(step, i); box.appendChild(stepCard(step, i)); });
    state.steps.forEach(function(step, i) {
      var seen = view[step.id];
      if (seen && !(running && seen.kind === "run")) show(i, seen.kind, seen.urls, seen.text);
    });
    renderVars();
    renderLists();
  }
  function stepCard(step, i) {
    var hosts = hostsFor(step), h = hostOf(step);
    var card = el("div", { class: "wf-step", id: "wfStep" + i });
    var move = function(by) { return function() { swap(i, i + by); }; };
    card.appendChild(el("div", { class: "wf-head" }, [
      el("b", { text: "Step " + (i + 1) }),
      el("button", { type: "button", title: "Move up", text: "↑", onclick: move(-1) }),
      el("button", { type: "button", title: "Move down", text: "↓", onclick: move(1) }),
      el("button", { type: "button", title: "Remove this step", text: "✕", onclick: function() { removeStep(i); } })]));
    var row = el("div", { class: "wf-row" });
    row.appendChild(field("Makes", select([{ value: "image", text: "A picture" }, { value: "video", text: "A video" }], step.type,
      function(v) { step.type = v; step.model = ""; render(); })));
    var fromOptions = [{ value: "", text: "Nothing: from the prompt alone" }];
    state.steps.forEach(function(s, j) { if (j < i && s.type === "image") fromOptions.push({ value: s.id, text: "The picture from step " + (j + 1) }); });
    row.appendChild(field("Starts from", select(fromOptions, step.from || "", function(v) { step.from = v; step.model = ""; render(); })));
    row.appendChild(field("Model and host", select(hosts.length ? hosts.map(function(x) { return { value: x.slug, text: x.label }; })
      : [{ value: "", text: "No model for this" }], step.model, function(v) { step.model = v; render(); }), true));
    card.appendChild(row);
    var row2 = el("div", { class: "wf-row" });
    var ratios = h && h.p.ratios && h.p.ratios.length ? h.p.ratios : RATIOS;
    row2.appendChild(field("Shape", select(ratios.map(function(r) { return { value: r, text: r }; }), step.aspect, function(v) { step.aspect = v; })));
    if (step.type === "video") {
      var durations = h && h.p.durations && h.p.durations.length ? h.p.durations : [5];
      row2.appendChild(field("Length", select(durations.map(function(d) { return { value: d, text: d + " s" }; }), step.duration,
        function(v) { step.duration = Number(v); })));
      var res = h && h.p.resolutions && h.p.resolutions.length ? h.p.resolutions : [];
      if (res.length) row2.appendChild(field("Resolution", select(res.map(function(r) { return { value: r, text: r }; }), step.resolution,
        function(v) { step.resolution = v; })));
    }
    card.appendChild(row2);
    var text = el("textarea", { placeholder: step.type === "video" ? "What moves, and how" : "Describe the picture" });
    text.value = step.prompt || "";
    text.addEventListener("input", function() { step.prompt = text.value; renderVars(); });
    card.appendChild(text);
    card.appendChild(el("div", { class: "wf-out", id: "wfOut" + i }));
    return card;
  }
  function swap(a, b) {
    if (b < 0 || b >= state.steps.length) return;
    var moved = state.steps[a]; state.steps[a] = state.steps[b]; state.steps[b] = moved;
    render();                       // a link that no longer points at an earlier picture is dropped by fixStep
  }
  function removeStep(i) {
    state.steps.splice(i, 1);
    render();
  }
  function addStep(step) {
    if (state.steps.length >= 20) return;
    state.steps.push(step || { id: newId(), type: "image", prompt: "", from: "" });
    render();
  }

  // ── variables ──────────────────────────────────────────────────────────────
  var VAR = /\{\{\s*([^{}]{1,40}?)\s*\}\}/g;
  function varNames() {
    var names = [];
    state.steps.forEach(function(step) {
      String(step.prompt || "").replace(VAR, function(_, n) { if (names.indexOf(n) < 0) names.push(n); return ""; });
    });
    return names;
  }
  var values = {};
  function renderVars() {
    var box = $("wfVars");
    var names = varNames();
    box.textContent = "";
    if (!names.length) return;
    var grid = el("div", { class: "wf-vars" });
    names.forEach(function(n) {
      var input = el("input", { type: "text", placeholder: n });
      input.value = values[n] || "";
      input.addEventListener("input", function() { values[n] = input.value; });
      grid.appendChild(el("label", {}, [document.createTextNode(n), input]));
    });
    box.appendChild(grid);
  }
  function fill(prompt) { return String(prompt || "").replace(VAR, function(_, n) { return values[n] || ""; }).trim(); }

  // ── saved workflows ────────────────────────────────────────────────────────
  function renderLists() {
    var list = $("wfSaved");
    list.textContent = "";
    if (!saved.length) list.appendChild(el("li", { class: "empty", text: "Nothing saved yet" }));
    saved.forEach(function(w) {
      var li = el("li", state.id === w.id ? { class: "on" } : {});
      li.appendChild(el("button", { type: "button", text: w.name, onclick: function() { open(w); } }));
      list.appendChild(li);
    });
    var t = $("wfTemplates");
    t.textContent = "";
    TEMPLATES.forEach(function(tpl) {
      var li = el("li");
      li.appendChild(el("button", { type: "button", text: tpl.name, onclick: function() { open({ id: null, name: tpl.name, steps: JSON.parse(JSON.stringify(tpl.steps)) }); } }));
      t.appendChild(li);
    });
  }
  function open(w) {
    if (running) return;
    state = { id: w.id, name: w.name, steps: normalize(w.steps) };
    values = {}; view = {};
    setStatus("");
    render();
  }
  function api(method, url, body) {
    return fetch(url, { method: method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined })
      .then(function(r) { return r.json().catch(function() { return {}; }).then(function(d) { return { ok: r.ok, d: d }; }); });
  }
  function message(res, fallback) { return res.d && res.d.error && (res.d.error.message || res.d.error) || fallback; }
  function reload() {
    return api("GET", "/studio/api/workflows").then(function(res) { saved = res.ok ? res.d.workflows || [] : []; renderLists(); });
  }
  function save() {
    var name = $("wfName").value.trim();
    state.name = name;
    api("POST", "/studio/api/workflows", { id: state.id || undefined, name: name, steps: state.steps }).then(function(res) {
      if (!res.ok) { setStatus(message(res, "Could not save.")); return; }
      state.id = res.d.id;
      setStatus("Saved.");
      reload().then(render);
    });
  }
  function remove() {
    if (!state.id || !confirm("Delete this workflow?")) return;
    api("DELETE", "/studio/api/workflows/" + state.id).then(function() {
      state = { id: null, name: "", steps: [] }; view = {};
      reload().then(function() { addStep(); });
    });
  }

  // ── running ────────────────────────────────────────────────────────────────
  function setStatus(text) { $("wfStatus").textContent = text; }
  function show(i, kind, urls, text) {
    var out = $("wfOut" + i);
    if (!out) return;
    if (state.steps[i]) view[state.steps[i].id] = { kind: kind, urls: urls, text: text };
    out.textContent = "";
    var card = $("wfStep" + i);
    card.classList.toggle("run", kind === "run");
    card.classList.toggle("bad", kind === "err");
    if (kind === "run" || kind === "err") out.appendChild(el("span", { class: kind === "err" ? "err" : "", text: text }));
    (urls || []).forEach(function(u) {
      out.appendChild(state.steps[i].type === "video" ? el("video", { src: u, controls: "", loop: "", muted: "" }) : el("img", { src: u, alt: "" }));
    });
  }
  function wait(ms) { return new Promise(function(r) { setTimeout(r, ms); }); }
  /* The size and quality the Image page starts on for this host (its cheapest), so a workflow costs what the same
     picture costs there; without these the gateway picks its own, larger, default. */
  function imageOptions(step) {
    var host = hostsFor(step).filter(function(h) { return h.slug === step.model; })[0], p = host ? host.p : {};
    var tiers = p.img_tiers || [], quals = p.img_qualities || [], out = {};
    if (tiers.length > 1) out.resolution = tiers[0];
    if (quals.length > 1) out.quality = quals.indexOf("medium") >= 0 ? "medium" : quals[0];
    return out;
  }
  function body(step, from) {
    var b = { model: step.model, prompt: fill(step.prompt), aspect_ratio: step.aspect };
    if (step.type === "image") {
      b.n = 1;
      Object.assign(b, imageOptions(step));
      if (from) b.input_references = [{ type: "image_url", image_url: { url: from } }];
    } else {
      b.duration_secs = Number(step.duration);
      if (step.resolution) b.resolution = step.resolution;
      if (from) b.start_image_url = from;
    }
    return b;
  }
  function runStep(step, from, i) {
    var url = step.type === "image" ? "/studio/api/generate/image" : "/studio/api/generate/video";
    return api("POST", url, body(step, from)).then(function(res) {
      if (!res.ok) throw new Error(message(res, "That step failed."));
      if (step.type === "image") {
        var urls = (res.d.data || []).map(function(x) { return x.url; }).filter(Boolean);
        if (!urls.length) throw new Error("No picture came back.");
        return urls;
      }
      if (!res.d.id) throw new Error("No video came back.");
      return pollVideo(res.d.id, i);
    });
  }
  function pollVideo(id, i) {
    var started = Date.now();
    function tick() {
      if (stopped) throw new Error("Stopped.");
      if (Date.now() - started > 20 * 60 * 1000) throw new Error("The video is taking too long. It may still finish: look in Assets.");
      return wait(4000).then(function() { return api("GET", "/studio/api/generate/video/" + encodeURIComponent(id)); }).then(function(res) {
        var d = res.d || {};
        if (d.status === "completed" || d.status === "succeeded") {
          var urls = (d.data || []).map(function(x) { return x.url; }).filter(Boolean);
          if (!urls.length) throw new Error("No video came back.");
          return urls;
        }
        if (d.status === "failed" || !res.ok) throw new Error(typeof d.error === "string" ? d.error : message(res, "The video failed."));
        show(i, "run", [], "Making the video…");
        return tick();
      });
    }
    return tick();
  }
  function check() {
    for (var i = 0; i < state.steps.length; i++) {
      var s = state.steps[i];
      if (!s.model) return "Step " + (i + 1) + " has no model.";
      var names = [], m, re = new RegExp(VAR.source, "g");
      while ((m = re.exec(String(s.prompt || "")))) if (!String(values[m[1]] || "").trim()) names.push(m[1]);
      if (names.length) return "Step " + (i + 1) + " needs a value for: " + names.join(", ") + ".";
      if (!fill(s.prompt) && !(s.type === "video" && linked(s))) return "Step " + (i + 1) + " has an empty prompt.";
    }
    return state.steps.length ? "" : "Add a step first.";
  }
  /* What a step will cost, from the same quote the Image and Video pages show; null when there is none */
  function quote(step) {
    var q = "kind=" + step.type + "&model=" + encodeURIComponent(step.model) + "&aspect_ratio=" + encodeURIComponent(step.aspect);
    var opts = step.type === "image" ? imageOptions(step) : {};
    q += step.type === "image" ? "&n=1" + (opts.resolution ? "&img_resolution=" + encodeURIComponent(opts.resolution) : "") + (opts.quality ? "&img_quality=" + encodeURIComponent(opts.quality) : "") : "&duration_secs=" + encodeURIComponent(step.duration) + (step.resolution ? "&resolution=" + encodeURIComponent(step.resolution) : "");
    return fetch("/studio/api/estimate?" + q).then(function(r) { return r.json(); })
      .then(function(d) { return d && d.available ? d.total : null; }, function() { return null; });
  }
  function usd(x) { return "$" + (x < 0.1 ? x.toFixed(3) : x.toFixed(2)); }
  function sure(quotes) {
    var n = quotes.length, known = quotes.filter(function(x) { return x !== null; });
    var text = "Run " + n + " step" + (n === 1 ? "" : "s") + "?";
    if (known.length) {
      text += " Estimated cost: about " + usd(known.reduce(function(a, b) { return a + b; }, 0))
        + (known.length < n ? " plus " + (n - known.length) + " step" + (n - known.length === 1 ? "" : "s") + " with no estimate" : "")
        + " (" + quotes.map(function(x, i) { return (i + 1) + ": " + (x === null ? "?" : usd(x)); }).join(", ") + ").";
    }
    return text + " Each step is billed to your API key like the same generation on the Image or Video page.";
  }
  function run() {
    if (running) return;
    var problem = check();
    if (problem) { setStatus(problem); return; }
    running = true;
    setStatus("Checking the price…");
    Promise.all(state.steps.map(quote)).then(function(quotes) {
      running = false;
      if (!confirm(sure(quotes))) { setStatus(""); return; }
      go();
    });
  }
  function go() {
    running = true; stopped = false;
    $("wfRun").hidden = true; $("wfStop").hidden = false;
    state.steps.forEach(function(_, i) { show(i, "wait", [], ""); });
    var results = {};
    var chain = Promise.resolve();
    state.steps.forEach(function(step, i) {
      chain = chain.then(function() {
        if (stopped) throw new Error("Stopped.");
        setStatus("Step " + (i + 1) + " of " + state.steps.length + "…");
        show(i, "run", [], step.type === "video" ? "Starting the video…" : "Making the picture…");
        var from = linked(step) ? (results[step.from] || [])[0] : "";
        return runStep(step, from, i).then(function(urls) { results[step.id] = urls; show(i, "done", urls); },
          function(err) { show(i, "err", [], err.message); throw err; });
      });
    });
    chain.then(function() { setStatus("Done. The results are also in Assets."); },
      function(err) { setStatus(err.message === "Stopped." ? "Stopped." : "Stopped at an error."); })
      .then(function() { running = false; $("wfRun").hidden = false; $("wfStop").hidden = true; });
  }

  // ── start ──────────────────────────────────────────────────────────────────
  function catalogOf(kind) {
    return fetch("/studio/api/catalog?kind=" + kind).then(function(r) { return r.json(); }).then(function(d) { return d.models || []; }).catch(function() { return []; });
  }
  document.addEventListener("DOMContentLoaded", function() {
    $("wfAdd").addEventListener("click", function() { addStep(); });
    $("wfSave").addEventListener("click", save);
    $("wfDelete").addEventListener("click", remove);
    $("wfRun").addEventListener("click", run);
    $("wfStop").addEventListener("click", function() { stopped = true; setStatus("Stopping after this step…"); });
    $("wfNew").addEventListener("click", function() { if (!running) { state = { id: null, name: "", steps: [] }; view = {}; addStep(); } });
    Promise.all([catalogOf("image"), catalogOf("video"), reload()]).then(function(parts) {
      catalog.image = parts[0]; catalog.video = parts[1];
      var wanted = (location.search.match(/[?&]app=([\w-]+)/) || [])[1];
      var app = (window.OH_APPS || []).filter(function(a) { return a.id === wanted; })[0];
      if (app) {
        open({ id: null, name: app.name, steps: JSON.parse(JSON.stringify(app.steps)) });
        try {
          var pre = JSON.parse(sessionStorage.getItem("rita_wf_prefill") || "null");
          if (pre && (!pre.app || pre.app === app.id) && pre.values) {
            Object.keys(pre.values).forEach(function(k) { if (pre.values[k]) values[k] = String(pre.values[k]); });
            sessionStorage.removeItem("rita_wf_prefill");
            renderVars();
          }
        } catch (e) {}
      }
      else if (saved.length) open(saved[0]);
      else open({ id: null, name: TEMPLATES[0].name, steps: JSON.parse(JSON.stringify(TEMPLATES[0].steps)) });
    });
  });
})();
