var ACT = {
  orientation: "image",
  quality: "std",
  imageUrl: null,
  videoUrl: null,
  pickedExampleId: null
};

function actSetOrientation(o) {
  ACT.orientation = o;
  document.getElementById("actTabImage").className = o === "image" ? "active" : "";
  document.getElementById("actTabVideo").className = o === "video" ? "active" : "";
  if (document.getElementById("actModel").options.length) actRefreshPrices();
}

var ACT_MODELS = [ {
  v: "kling-v3.0-std-motion-control",
  l: "Kling 3.0 Motion Control",
  q: "std"
}, {
  v: "kling-v3.0-pro-motion-control",
  l: "Kling 3.0 Motion Control",
  q: "pro"
}, {
  v: "kling-v2.6-std-motion-control",
  l: "Kling 2.6 Motion Control",
  q: "std"
}, {
  v: "kling-v2.6-pro-motion-control",
  l: "Kling 2.6 Motion Control",
  q: "pro"
}, {
  v: "seedance-2.5-motion-control",
  l: "Seedance 2.5 Motion Control",
  q: "pro"
}, {
  v: "seedance-2.5-intl-motion-control",
  l: "Seedance 2.5 Intl Motion Control",
  q: "pro"
}, {
  v: "seedance-2.5-spicy-motion-control",
  l: "Seedance 2.5 Spicy Motion Control",
  q: "pro"
}, {
  v: "seedance-2-motion-control",
  l: "Seedance 2.0 Motion Control",
  q: "std"
}, {
  v: "seedance-2-spicy-motion-control",
  l: "Seedance 2.0 Spicy Motion Control",
  q: "std"
}, {
  v: "wan2.2-animate",
  l: "Wan 2.2 Animate",
  q: "std"
} ];

var ACT_EX_LABELS = {
  "joyful-dance": "Joyful Dance",
  "glove-sync": "Glove Sync",
  bellydance: "Bellydance",
  "night-groove": "Night Groove",
  "elegant-twirl": "Elegant Twirl",
  "street-dance": "Street Dance",
  "sport-swing": "Sport Swing",
  "yoga-flow": "Yoga Flow",
  "friendly-wave": "Friendly Wave",
  "confident-strut": "Confident Strut",
  "cheerful-jump": "Cheerful Jump",
  "smooth-groove": "Smooth Groove"
};

var ACT_SWAP_MODELS = [ "kling-v3.0-pro-motion-control", "kling-v3.0-std-motion-control", "kling-v2.6-pro-motion-control", "kling-v2.6-std-motion-control", "seedance-2.5-motion-control", "seedance-2.5-intl-motion-control", "seedance-2-motion-control" ];

function actModelsFor(orientation) {
  return orientation === "image" ? ACT_MODELS.filter(function(m) {
    return ACT_SWAP_MODELS.indexOf(m.v) >= 0;
  }) : ACT_MODELS;
}

function actFillModels(models) {
  var sel = document.getElementById("actModel"), listed = models.map(function(m) {
    return m.v;
  }).join(",");
  if (sel.getAttribute("data-models") === listed) return;
  var was = ACT_MODELS.filter(function(m) {
    return m.v === sel.value;
  })[0];
  sel.innerHTML = "";
  models.forEach(function(m) {
    var o = document.createElement("option");
    o.value = m.v;
    o.textContent = actModelLabel(m);
    sel.appendChild(o);
  });
  var keep = was && (models.filter(function(m) {
    return m.v === was.v;
  })[0] || models.filter(function(m) {
    return m.q === was.q;
  })[0]);
  if (keep) sel.value = keep.v;
  sel.setAttribute("data-models", listed);
}

function actModelLabel(m) {
  return (m.q === "pro" ? "{name} — Pro" : "{name} — Standard").replace("{name}", m.l);
}

var actPriceSeq = 0;

function actRefreshPrices() {
  var sel = document.getElementById("actModel"), seq = ++actPriceSeq, models = actModelsFor(ACT.orientation);
  actFillModels(models);
  var vid = document.getElementById("actVideoPreview");
  var have = ACT.videoUrl && vid && vid.duration && isFinite(vid.duration);
  var secs = have ? Math.round(vid.duration * 10) / 10 : 5;
  models.forEach(function(m, i) {
    fetch("/studio/api/estimate?motion=1&model=" + encodeURIComponent(m.v) + "&orientation=" + ACT.orientation + "&in_secs=" + secs).then(function(r) {
      return r.json();
    }).then(function(d) {
      if (seq !== actPriceSeq) return;
      var price = d && d.available ? stFmtUsd(d.total) : "";
      sel.options[i].textContent = actModelLabel(m) + (price ? " — " + price + (have ? "" : " / 5s") : "");
      if (m.v === sel.value) document.getElementById("actEstPrice").textContent = price ? (have ? "Est. {price}" : "Est. {price} (for a 5s clip)").replace("{price}", price) : "";
    }).catch(function() {});
  });
}

function actClearErr() {
  var e = document.getElementById("actErr");
  e.textContent = "";
  e.classList.remove("show");
}

function actShowErr(msg) {
  var e = document.getElementById("actErr");
  e.textContent = msg;
  e.classList.add("show");
}

function actMaybeEnable() {
  document.getElementById("actGenBtn").disabled = !(ACT.imageUrl && ACT.videoUrl);
}

function actSetVideoPreview(url) {
  ACT.videoUrl = url;
  var tile = document.getElementById("actVideoDrop");
  tile.classList.add("filled");
  var vid = document.getElementById("actVideoPreview");
  vid.src = url;
  vid.style.display = "";
  actMaybeEnable();
}

function actUpload(input, kind) {
  var file = input.files[0];
  if (!file) return;
  stToolUpload(file, document.getElementById(kind === "image" ? "actImageDrop" : "actVideoDrop")).then(function(res) {
    input.value = "";
    actClearErr();
    if (!res.ok) {
      actShowErr(res.d.error && res.d.error.message || "Upload failed.");
      return;
    }
    if (kind === "image") {
      ACT.imageUrl = res.d.url;
      var tile = document.getElementById("actImageDrop");
      tile.classList.add("filled");
      var img = document.getElementById("actImagePreview");
      img.src = res.d.url;
      img.style.display = "";
      actMaybeEnable();
    } else {
      ACT.pickedExampleId = null;
      actRenderExamplePicked();
      actSetVideoPreview(res.d.url);
    }
  }).catch(function() {
    actShowErr("Upload failed — try again.");
  });
}

function actPrependGalleryItem(item) {
  var gallery = document.getElementById("actGallery");
  gallery.insertBefore(buildItemEl(item), gallery.firstChild);
}

function actGenerate() {
  actClearErr();
  if (!ACT.imageUrl || !ACT.videoUrl) {
    actShowErr("Pick a source video and upload a character image first.");
    return;
  }
  var btn = document.getElementById("actGenBtn");
  btn.disabled = true;
  btn.textContent = "Creating…";
  var body = {
    model: document.getElementById("actModel").value,
    start_image_url: ACT.imageUrl
  };
  if (ACT.orientation === "image") {
    body.input_references = [ {
      type: "video_url",
      video_url: {
        url: ACT.videoUrl
      }
    } ];
  } else {
    body.input_video_url = ACT.videoUrl;
  }
  fetch("/studio/api/generate/video", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(body)
  }).then(function(r) {
    return r.json().then(function(d) {
      return {
        ok: r.ok,
        d: d
      };
    });
  }).then(function(res) {
    btn.disabled = false;
    btn.textContent = "Create";
    actMaybeEnable();
    if (!res.ok) {
      actShowErr(res.d.error && res.d.error.message || "Generation failed.");
      return;
    }
    actPrependGalleryItem({
      mode: "video",
      model: body.model,
      status: 200,
      ts: (new Date).toISOString(),
      media_urls: [],
      video_id: res.d.id
    });
    if (res.d.id) pollVideo(res.d.id);
  }).catch(function() {
    btn.disabled = false;
    btn.textContent = "Create";
    actMaybeEnable();
    actShowErr("Network error — try again.");
  });
}

document.getElementById("actVideoPreview").addEventListener("loadedmetadata", actRefreshPrices);

var _actExamplesLoaded = false;

function actLoadExamples() {
  if (_actExamplesLoaded) return;
  _actExamplesLoaded = true;
  fetch("/studio/api/act/examples").then(function(r) {
    return r.json();
  }).then(function(d) {
    var grid = document.getElementById("actExamples");
    if (!(d.examples || []).length) _actExamplesLoaded = false;
    (d.examples || []).forEach(function(ex) {
      var card = document.createElement("div");
      card.className = "act-example";
      card.setAttribute("data-example-id", ex.id);
      card.onclick = function() {
        actPickExample(ex);
      };
      var vid = document.createElement("video");
      vid.src = ex.url;
      vid.preload = "metadata";
      vid.muted = true;
      vid.loop = true;
      vid.playsInline = true;
      var play = document.createElement("div");
      play.className = "play";
      play.title = "Preview";
      play.innerHTML = "&#9658;";
      play.onclick = function(e) {
        actToggleExamplePreview(vid, play, e);
      };
      var lbl = document.createElement("div");
      lbl.className = "lbl";
      lbl.textContent = ACT_EX_LABELS[ex.id] || ex.label;
      card.appendChild(vid);
      card.appendChild(play);
      card.appendChild(lbl);
      grid.appendChild(card);
    });
  }).catch(function() {
    _actExamplesLoaded = false;
  });
}

function actToggleExamplePreview(vid, btnEl, e) {
  e.stopPropagation();
  if (!vid.paused) {
    vid.pause();
    vid.currentTime = 0;
    btnEl.classList.remove("playing");
    btnEl.innerHTML = "&#9658;";
    return;
  }
  document.querySelectorAll(".act-example video").forEach(function(v) {
    if (v !== vid && !v.paused) {
      v.pause();
      v.currentTime = 0;
    }
  });
  document.querySelectorAll(".act-example .play.playing").forEach(function(el) {
    if (el !== btnEl) {
      el.classList.remove("playing");
      el.innerHTML = "&#9658;";
    }
  });
  vid.play().catch(function() {});
  btnEl.classList.add("playing");
  btnEl.innerHTML = "&#10074;&#10074;";
}

function actRenderExamplePicked() {
  document.querySelectorAll(".act-example").forEach(function(el) {
    el.classList.toggle("picked", el.getAttribute("data-example-id") === ACT.pickedExampleId);
  });
}

function actPickExample(ex) {
  ACT.pickedExampleId = ex.id;
  actRenderExamplePicked();
  actSetVideoPreview(ex.url);
}

function actSetRTab(t, byUser) {
  document.getElementById("actGrid").setAttribute("data-tab", t);
  if (byUser !== false) ACT.rtabChosen = true;
}

function actInit() {
  actSetOrientation("image");
  actRefreshPrices();
  actClearErr();
  actMaybeEnable();
  actLoadExamples();
  setTimeout(function() {
    if (ACT.rtabChosen) return;
    actSetRTab(document.getElementById("actGallery").children.length ? "history" : "how", false);
  }, 1500);
}
