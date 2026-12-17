var RM = {
  mode: "transfer",
  videoUrl: null,
  videoSecs: 0,
  images: [],
  busy: 0
};

var RM_SWAP_PROMPT = "Replace the person or object in the video with the one in the reference image. Keep the scene, camera, lighting and motion unchanged.";

var RM_WAN = "Wan 2.2 Animate Mix";

var RM_MODELS = {
  transfer: [ {
    v: "remix-video",
    l: "Remix Video",
    max: 4
  }, {
    v: "wan2.2-animate",
    l: "Wan 2.2 Animate",
    max: 1,
    res: true,
    note: "Takes 1 photo and keeps the clip's scene and motion."
  }, {
    v: "kling-v3.0-pro-motion-control",
    l: "Kling 3.0 Pro Motion Control",
    max: 1,
    res: true,
    note: "High-fidelity subject motion transfer."
  } ],
  swap: [ {
    v: "seedance-2.5-video-edit",
    l: "Seedance 2.5 Video Edit",
    max: 4,
    audio: true,
    defprompt: RM_SWAP_PROMPT,
    note: "Multi-reference video editing with preserved audio."
  }, {
    v: "seedance-2.5-flash-video-edit",
    l: "Seedance 2.5 Flash Video Edit",
    max: 4,
    audio: true,
    defprompt: RM_SWAP_PROMPT,
    note: "Faster Seedance 2.5 video object & subject swap."
  }, {
    v: "wan2.7-video-edit",
    l: "Wan 2.7 Video Edit",
    max: 4,
    audio: true,
    defprompt: RM_SWAP_PROMPT,
    note: "Instruction-guided video editing with Wan 2.7."
  } ]
};

function rmCur() {
  var v = document.getElementById("rmModel").value, list = RM_MODELS[RM.mode];
  return list.filter(function(x) {
    return x.v === v;
  })[0] || list[0];
}

function rmSetMode(m) {
  RM.mode = m;
  document.getElementById("rmTabTransfer").className = m === "transfer" ? "active" : "";
  document.getElementById("rmTabSwap").className = m === "swap" ? "active" : "";
  document.getElementById("rmHint").textContent = m === "transfer" ? "People or things in the clip become the ones in your photos. The clip's scene and motion stay." : "Swap a person or object in the clip for the one in your photo. Everything else stays.";
  var sel = document.getElementById("rmModel"), prev = sel.value;
  sel.innerHTML = "";
  RM_MODELS[m].forEach(function(x) {
    var o = document.createElement("option");
    o.value = x.v;
    o.textContent = x.l;
    sel.appendChild(o);
  });
  if (RM_MODELS[m].some(function(x) {
    return x.v === prev;
  })) sel.value = prev;
  rmSyncPicks();
  rmClearErr();
  rmRefresh();
}

function rmSyncPicks() {
  var m = document.getElementById("rmModel"), r = document.getElementById("rmRes");
  document.getElementById("rmModelVal").textContent = m.options.length ? m.options[m.selectedIndex].textContent : "";
  document.getElementById("rmResVal").textContent = r.value;
  var cur = rmCur();
  document.querySelector(".rm-pick-res").style.display = cur.res === false ? "none" : "";
  document.getElementById("rmPromptRow").style.display = cur.noprompt ? "none" : "";
  document.getElementById("rmAudio").style.display = cur.audio ? "inline-flex" : "none";
  document.getElementById("rmMaxHint").innerHTML = cur.max === 1 ? "(1)" : "(1&ndash;" + cur.max + ")";
  rmRenderImages();
  rmMaybeEnable();
}

function rmTogglePrompt() {
  var row = document.getElementById("rmPromptRow");
  row.classList.toggle("on");
  if (row.classList.contains("on")) document.getElementById("rmPrompt").focus();
}

function rmRefsClick(e) {
  if (e.target.closest(".rm-img,.rm-add")) return;
  if (!RM.images.length) document.getElementById("rmImgFile").click();
}

var rmPriceSeq = 0;

function rmRefresh() {
  rmSyncPicks();
  var model = document.getElementById("rmModel").value, res = document.getElementById("rmRes").value, seq = ++rmPriceSeq;
  var have = RM.videoUrl && RM.videoSecs > 0, secs = have ? RM.videoSecs : 5;
  var cur = rmCur();
  rmNoteSet(cur.note || "");
  fetch("/studio/api/estimate?motion=1&orientation=video&model=" + encodeURIComponent(model) + "&resolution=" + res + "&in_secs=" + secs).then(function(r) {
    return r.json();
  }).then(function(d) {
    if (seq !== rmPriceSeq) return;
    var price = d && d.available ? stFmtUsd(d.total) : "";
    document.getElementById("rmEst").textContent = price ? (have ? "Est. {price}" : "Est. {price} (for a 5s clip)").replace("{price}", price) : "";
  }).catch(function() {});
}

function rmNoteSet(t) {
  document.getElementById("rmNote").textContent = t;
}

function rmClearErr() {
  var e = document.getElementById("rmErr");
  e.textContent = "";
  e.classList.remove("show");
  e.setAttribute("data-max", "");
}

function rmShowErr(msg) {
  var e = document.getElementById("rmErr");
  e.textContent = msg;
  e.classList.add("show");
}

function rmMaybeEnable() {
  var cur = rmCur(), over = RM.images.length > cur.max;
  if (over) rmShowErr("This model takes {n} photo(s) — remove the extras or pick another model.".replace("{n}", cur.max)); else if (document.getElementById("rmErr").getAttribute("data-max")) rmClearErr();
  document.getElementById("rmErr").setAttribute("data-max", over ? "1" : "");
  document.getElementById("rmGenBtn").disabled = !(RM.videoUrl && RM.images.length && !RM.busy && !over);
}

function rmUploadVideo(input) {
  var file = input.files[0];
  if (!file) return;
  RM.busy++;
  rmMaybeEnable();
  stToolUpload(file, document.getElementById("rmVideoDrop")).then(function(res) {
    RM.busy--;
    input.value = "";
    rmClearErr();
    if (!res.ok) {
      rmMaybeEnable();
      rmShowErr(res.d.error && res.d.error.message || "Upload failed.");
      return;
    }
    RM.videoUrl = res.d.url;
    RM.videoSecs = 0;
    var vid = document.getElementById("rmVideoPreview");
    vid.onloadedmetadata = function() {
      RM.videoSecs = isFinite(vid.duration) ? Math.round(vid.duration * 10) / 10 : 0;
      if (RM.videoSecs && RM.videoSecs < 4) rmShowErr("The video must be at least 4 seconds long.");
      rmRefresh();
    };
    vid.src = res.d.url;
    vid.style.display = "";
    document.getElementById("rmVideoDrop").classList.add("filled");
    rmMaybeEnable();
    rmRefresh();
  }).catch(function() {
    RM.busy--;
    rmMaybeEnable();
    rmShowErr("Network error — try again.");
  });
}

function rmUploadImages(input) {
  var files = Array.prototype.slice.call(input.files || []).slice(0, Math.max(0, rmCur().max - RM.images.length));
  input.value = "";
  files.forEach(function(file) {
    var holder = document.getElementById("rmRefs");
    RM.busy++;
    rmMaybeEnable();
    stToolUpload(file, holder).then(function(res) {
      RM.busy--;
      if (!res.ok) {
        rmMaybeEnable();
        rmShowErr(res.d.error && res.d.error.message || "Upload failed.");
        return;
      }
      if (RM.images.length < rmCur().max) RM.images.push(res.d.url);
      rmRenderImages();
      rmMaybeEnable();
    }).catch(function() {
      RM.busy--;
      rmMaybeEnable();
      rmShowErr("Network error — try again.");
    });
  });
}

function rmRemoveImage(i) {
  RM.images.splice(i, 1);
  rmRenderImages();
  rmMaybeEnable();
}

function rmRenderImages() {
  var box = document.getElementById("rmImgs"), refs = document.getElementById("rmRefs");
  box.innerHTML = "";
  refs.classList.toggle("has", RM.images.length > 0);
  refs.classList.toggle("empty", RM.images.length === 0);
  RM.images.forEach(function(u, i) {
    var d = document.createElement("div");
    d.className = "rm-img";
    var im = document.createElement("img");
    im.src = u;
    var x = document.createElement("span");
    x.className = "rm-x";
    x.innerHTML = "&times;";
    x.onclick = function() {
      rmRemoveImage(i);
    };
    d.appendChild(im);
    d.appendChild(x);
    box.appendChild(d);
  });
  if (RM.images.length < rmCur().max) {
    var a = document.createElement("div");
    a.className = "rm-add";
    a.innerHTML = "+";
    a.onclick = function() {
      document.getElementById("rmImgFile").click();
    };
    if (RM.images.length) box.appendChild(a);
  }
}

function rmGenerate() {
  rmClearErr();
  if (!RM.videoUrl || !RM.images.length) {
    rmShowErr("Add a video and at least one reference image first.");
    return;
  }
  if (RM.videoSecs && RM.videoSecs < 4) {
    rmShowErr("The video must be at least 4 seconds long.");
    return;
  }
  var btn = document.getElementById("rmGenBtn");
  btn.disabled = true;
  btn.textContent = "Generating…";
  var cur = rmCur();
  var body = {
    model: cur.v,
    input_video_url: RM.videoUrl,
    input_references: RM.images.map(function(u) {
      return {
        type: "image_url",
        image_url: {
          url: u
        }
      };
    })
  };
  if (cur.res !== false) body.resolution = document.getElementById("rmRes").value;
  if (cur.audio) body.generate_audio = stAudioIsOn(document.getElementById("rmAudio"));
  var own = document.getElementById("rmPromptRow").classList.contains("on") ? document.getElementById("rmPrompt").value.trim() : "";
  own = stToolRefPrompt(own, cur.v, RM.images.length, 1);
  var prompt = cur.noprompt ? "" : cur.defprompt ? cur.defprompt + (own ? " " + own : "") : own;
  if (prompt) body.prompt = prompt;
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
    btn.textContent = "Generate";
    rmMaybeEnable();
    if (!res.ok) {
      rmShowErr(res.d.error && res.d.error.message || "Generation failed.");
      return;
    }
    var g = document.getElementById("rmGallery");
    g.insertBefore(buildItemEl({
      mode: "video",
      model: body.model,
      status: 200,
      ts: (new Date).toISOString(),
      media_urls: [],
      video_id: res.d.id
    }), g.firstChild);
    if (res.d.id) pollVideo(res.d.id);
  }).catch(function() {
    btn.textContent = "Generate";
    rmMaybeEnable();
    rmShowErr("Network error — try again.");
  });
}

refThumbs(document.getElementById("rmPrompt"), function() {
  var list = RM.images.map(function(u, i) {
    return {
      tag: "Image" + (i + 1),
      url: u,
      kind: "image",
      loose: true
    };
  });
  if (RM.videoUrl) list.push({
    tag: "Video1",
    url: RM.videoUrl,
    kind: "video",
    loose: true
  });
  return list;
}, [ document.getElementById("rmImgs"), document.getElementById("rmVideoDrop") ], {
  menu: true
});

function rmSetRTab(t, byUser) {
  document.getElementById("rmGrid").setAttribute("data-tab", t);
  if (byUser !== false) RM.rtabChosen = true;
}

function rmInit() {
  rmSetMode(RM.mode);
  rmRenderImages();
  rmMaybeEnable();
  setTimeout(function() {
    if (RM.rtabChosen) return;
    rmSetRTab(document.getElementById("rmGallery").children.length ? "history" : "how", false);
  }, 1500);
}
