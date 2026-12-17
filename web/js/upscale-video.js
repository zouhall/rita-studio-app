_mkEnhanceTool({
  prefix: "vde",
  mediaType: "video",
  model: "topaz-upscale-video-precision",
  models: [ {
    value: "topaz-upscale-video-precision",
    label: "Topaz Precision"
  } ],
  generateUrl: "/studio/api/generate/video",
  extraBody: function(b) {
    vdeExtraBody(b);
  },
  hedgeSecs: function(clipSecs) {
    return Math.round(480 + 30 * clipSecs);
  }
});

var VDE_EDGE = {
  "720p": 1280,
  "1080p": 1920,
  "2k": 2560,
  "1440p": 2560,
  "4k": 3840
};

function vdeSrcLong() {
  var v = document.getElementById("vdePreview");
  return v && v.style.display !== "none" && v.videoWidth ? Math.max(v.videoWidth, v.videoHeight) : 0;
}

function vdeSyncTiers() {
  var sel = document.getElementById("vdeModel"), r = document.getElementById("vdeOpt");
  var o = sel.options[sel.selectedIndex];
  if (!o || r.style.display === "none") return;
  var hi = parseFloat(o.getAttribute("data-fmax")) || 0, src = vdeSrcLong();
  Array.prototype.forEach.call(r.options, function(e) {
    var edge = VDE_EDGE[e.value] || 0;
    e.disabled = !!(src && (edge < src * .95 || hi && edge / src > hi * 1.001));
  });
  if (r.options[r.selectedIndex] && r.options[r.selectedIndex].disabled) {
    var ok = Array.prototype.filter.call(r.options, function(e) {
      return !e.disabled;
    });
    if (ok.length) r.value = ok[ok.length - 1].value;
  }
}

function vdeModelChanged() {
  var sel = document.getElementById("vdeModel"), r = document.getElementById("vdeOpt"), pr = document.getElementById("vdePreset");
  var o = sel.options[sel.selectedIndex], ctl = o && o.getAttribute("data-control");
  var presets = o && o.getAttribute("data-presets");
  if (presets) {
    var pv = pr.value;
    pr.innerHTML = "";
    presets.split("|").forEach(function(p) {
      var kv = p.split("~");
      var e = document.createElement("option");
      e.value = kv[0];
      e.textContent = kv[1];
      pr.appendChild(e);
    });
    pr.value = pv || "proteus";
    pr.style.display = "";
  } else {
    pr.style.display = "none";
    pr.innerHTML = "";
  }
  if (!ctl) {
    r.style.display = "none";
    r.innerHTML = "";
    r.removeAttribute("data-control");
    vdeRefreshPrices();
    return;
  }
  var prev = r.value, opts = o.getAttribute("data-opts").split(","), def = o.getAttribute("data-def");
  r.innerHTML = "";
  r.setAttribute("data-control", ctl);
  opts.forEach(function(x) {
    var e = document.createElement("option");
    e.value = x;
    e.textContent = x === "2k" ? "2K" : x === "4k" ? "4K" : x;
    r.appendChild(e);
  });
  r.value = opts.indexOf(prev) >= 0 ? prev : opts.indexOf(def) >= 0 ? def : opts[0];
  r.style.display = "";
  vdeSyncTiers();
  vdeRefreshPrices();
}

function vdeExtraBody(body) {
  var r = document.getElementById("vdeOpt"), pr = document.getElementById("vdePreset");
  if (r.style.display !== "none" && r.value) body.resolution = r.value;
  if (pr.style.display !== "none" && pr.value) body.upscale_preset = pr.value;
}

var vdeSeq = 0;

function vdeEstExtra() {
  var r = document.getElementById("vdeOpt");
  if (r.style.display === "none" || !r.value) return "";
  return "&out_res=" + encodeURIComponent(r.value);
}

function vdeRefreshPrices() {
  var seq = ++vdeSeq;
  var v = document.getElementById("vdePreview");
  var have = v && v.style.display !== "none" && v.videoWidth && v.duration && isFinite(v.duration);
  var w = have ? v.videoWidth : 1280, h = have ? v.videoHeight : 720, secs = have ? v.duration : 5;
  var sel = document.getElementById("vdeModel");
  Array.prototype.forEach.call(sel.options, function(o) {
    fetch("/studio/api/estimate?upscale=1&model=" + encodeURIComponent(o.value) + "&in_w=" + w + "&in_h=" + h + "&in_secs=" + secs + vdeEstExtra()).then(function(r) {
      return r.json();
    }).then(function(d) {
      if (seq !== vdeSeq) return;
      var price = d && d.available ? stFmtUsd(d.total) : "";
      if (price) o.setAttribute("data-price", price + (have ? "" : " / 5s 720p")); else o.removeAttribute("data-price");
      if (o.value === sel.value) document.getElementById("vdeEstPrice").textContent = price ? "Est. {price}".replace("{price}", price) : "";
    }).catch(function() {});
  });
}

document.getElementById("vdePreview").addEventListener("loadedmetadata", function() {
  vdeSyncTiers();
  vdeRefreshPrices();
});

function vdeLoadModels() {
  var sel = document.getElementById("vdeModel");
  if (!sel || sel.options.length) return;
  fetch("/studio/api/upscale-video/models").then(function(r) {
    return r.json();
  }).then(function(d) {
    var groups = {};
    (d.models || []).forEach(function(m) {
      var g = groups[m.family];
      if (!g) {
        g = groups[m.family] = document.createElement("optgroup");
        g.label = m.family;
        sel.appendChild(g);
      }
      var o = document.createElement("option");
      o.value = m.slug;
      o.textContent = m.family + " · " + m.provider;
      o.setAttribute("data-name", m.provider);
      if (m.control && m.control !== "none") {
        o.setAttribute("data-control", m.control);
        o.setAttribute("data-opts", m.options.join(","));
        o.setAttribute("data-def", m.default);
        if (m.factor_range) o.setAttribute("data-fmax", m.factor_range[1]);
      }
      if (m.presets && m.presets.length) o.setAttribute("data-presets", m.presets.map(function(p) {
        return p.id + "~" + p.label;
      }).join("|"));
      g.appendChild(o);
    });
    stMiniPicker("vdeModel");
    vdeModelChanged();
  }).catch(function() {});
}

document.addEventListener("DOMContentLoaded", vdeLoadModels);
