var VST_PENDING_RECORDING_ID = "__vst_pending_recording__";

var VST = {
  voice: {
    id: "elevenlabs-tts-turbo-2-5:Rachel",
    model: "elevenlabs-tts-turbo-2-5",
    voice: "21m00Tcm4TlvDq8ikWAM",
    label: "Rachel · Warm Editorial"
  },
  voices: [],
  optionsLoaded: false,
  subtab: "tts",
  modalVoiceId: null,
  voiceModalTab: "public",
  playingPreview: null,
  voiceRecording: false,
  voiceMediaRecorder: null,
  voiceRecChunks: [],
  voiceRecStream: null,
  voiceRecordedBlob: null,
  voiceRecordedPreviewUrl: null
};

var VST_VOICE_KEY = "llmr-studio-voice";

function vstSaveVoicePref() {
  try {
    localStorage.setItem(VST_VOICE_KEY, JSON.stringify(VST.voice));
  } catch (e) {}
}

function vstLoadVoicePref() {
  try {
    return JSON.parse(localStorage.getItem(VST_VOICE_KEY)) || null;
  } catch (e) {
    return null;
  }
}

function vstInit() {
  vstSetSubtab("voicechange");
  if (!VST.optionsLoaded) {
    fetch("/studio/api/pet-lipsync/options").then(function(r) {
      return r.json();
    }).then(function(d) {
      VST.voices = d.voices || [];
      VST.optionsLoaded = true;
      var savedVoice = vstLoadVoicePref();
      var matched = savedVoice && VST.voices.filter(function(v) {
        return v.id === savedVoice.id;
      })[0];
      if (matched) VST.voice = matched; else if (VST.voices.length) VST.voice = VST.voices[0];
      vstRenderVoiceLabel();
    }).catch(function() {});
  }
}

var _VST_PANES = {
  tts: "vstTtsPane",
  voicechange: "vstVcPane",
  translate: "vstTrPane",
  music: "vstMusicPane"
};

function vstRTabOf(paneId, t) {
  document.getElementById(paneId).setAttribute("data-tab", t);
  VST.rtabChosen = true;
}

function vstRT(btn, t) {
  btn.closest(".vst-two").setAttribute("data-tab", t);
  VST.rtabChosen = true;
}

function vstSetRTab(t, byUser) {
  document.getElementById("vstTtsPane").setAttribute("data-tab", t);
  if (byUser !== false) VST.rtabChosen = true;
}

function vstDefaultRT(paneId, hasItems) {
  var p = document.getElementById(paneId);
  if (!p || p.getAttribute("data-chosen")) return;
  if (p.getAttribute("data-tab") !== "voices") p.setAttribute("data-tab", hasItems ? "history" : "how");
}

function vstSetSubtab(tab) {
  VST.subtab = tab;
  Object.keys(_VST_PANES).forEach(function(k) {
    var pane = document.getElementById(_VST_PANES[k]);
    if (pane) pane.style.display = k === tab ? "" : "none";
  });
  var tabs = document.getElementById("vstVTabs"), left = document.querySelector("#" + _VST_PANES[tab] + " .vst-left");
  if (tabs && left) {
    if (tabs.parentNode !== left) left.insertBefore(tabs, left.firstChild);
    Array.prototype.forEach.call(tabs.children, function(b) {
      b.className = b.getAttribute("data-t") === tab ? "on" : "";
    });
  }
  if (tab === "tts") {
    vstPage = 0;
    vstLoadList();
  }
  if (tab === "music") msInit();
  if (tab === "voicechange") vcInit(); else if (VC.loaded) {
    vcStopLive();
    vcStopRecord();
  }
  if (tab === "translate") vstDefaultRT("vstTrPane", false);
  if (tab === "voicechange") vstDefaultRT("vstVcPane", !!document.getElementById("vcResults").children.length);
}

function vstOpenVoiceModal() {
  vrShowClonePrice("vstClonePrice");
  VST.modalVoiceId = VST.voice.id;
  VST.voiceModalTab = VST.voice.source === "mine" ? "mine" : "public";
  vstClearVoiceModalErr();
  vstRenderVoiceModalTabs();
  vstRenderVoiceModalGrid();
  document.getElementById("vstVoiceModal").classList.add("open");
}

function vstShowVoiceModalErr(msg) {
  var el = document.getElementById("vstVoiceModalErr");
  el.textContent = msg;
  el.classList.add("show");
}

function vstClearVoiceModalErr() {
  var el = document.getElementById("vstVoiceModalErr");
  el.textContent = "";
  el.classList.remove("show");
}

function vstCloseVoiceModal() {
  if (VST.voiceRecording) vstVoiceModalStopRecord();
  document.getElementById("vstVoiceModal").classList.remove("open");
}

function vstSetVoiceModalTab(tab) {
  VST.voiceModalTab = tab;
  vstClearVoiceModalErr();
  vstRenderVoiceModalTabs();
  vstRenderVoiceModalGrid();
}

function vstRenderVoiceModalTabs() {
  document.getElementById("vstVoiceTabPublic").className = VST.voiceModalTab === "public" ? "active" : "";
  document.getElementById("vstVoiceTabMine").className = VST.voiceModalTab === "mine" ? "active" : "";
  document.getElementById("vstVoiceRecordBtn").style.display = VST.voiceModalTab === "mine" ? "" : "none";
}

function vstVoiceModalToggleRecord() {
  if (VST.voiceRecording) {
    vstVoiceModalStopRecord();
    return;
  }
  vstClearVoiceModalErr();
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    vstShowVoiceModalErr("Microphone recording is not supported in this browser.");
    return;
  }
  navigator.mediaDevices.getUserMedia({
    audio: true
  }).then(function(stream) {
    VST.voiceRecStream = stream;
    VST.voiceRecChunks = [];
    var mr;
    try {
      mr = new MediaRecorder(stream);
    } catch (e) {
      vstShowVoiceModalErr("Could not start recording.");
      return;
    }
    VST.voiceMediaRecorder = mr;
    mr.ondataavailable = function(e) {
      if (e.data && e.data.size) VST.voiceRecChunks.push(e.data);
    };
    mr.onstop = function() {
      stream.getTracks().forEach(function(t) {
        t.stop();
      });
      if (VST.voiceRecordedPreviewUrl) URL.revokeObjectURL(VST.voiceRecordedPreviewUrl);
      VST.voiceRecordedBlob = new Blob(VST.voiceRecChunks, {
        type: mr.mimeType || "audio/webm"
      });
      VST.voiceRecordedPreviewUrl = URL.createObjectURL(VST.voiceRecordedBlob);
      VST.modalVoiceId = VST_PENDING_RECORDING_ID;
      document.getElementById("vstVoiceRecordLbl").textContent = "🎙 Record again";
      vstRenderVoiceModalGrid();
    };
    mr.start();
    VST.voiceRecording = true;
    document.getElementById("vstVoiceRecordBtn").classList.add("recording");
    document.getElementById("vstVoiceRecordLbl").textContent = "Recording… tap to stop";
  }).catch(function() {
    vstShowVoiceModalErr("Microphone permission denied.");
  });
}

function vstVoiceModalStopRecord() {
  VST.voiceRecording = false;
  document.getElementById("vstVoiceRecordBtn").classList.remove("recording");
  if (VST.voiceMediaRecorder && VST.voiceMediaRecorder.state !== "inactive") VST.voiceMediaRecorder.stop();
}

function vrShowClonePrice(elId) {
  var n = document.getElementById(elId);
  if (!n) return;
  fetch("/studio/api/voices/clone-price").then(function(r) {
    return r.json();
  }).then(function(d) {
    if (typeof d.usd === "number") n.textContent = "Cloning a new voice is a paid MiniMax service: ${price} is charged to your balance when you confirm, even if you never use the voice.".replace("{price}", d.usd.toFixed(2));
  }).catch(function() {});
}

function vstConfirmPendingRecording() {
  if (!VST.voiceRecordedBlob) return;
  vstClearVoiceModalErr();
  var btn = document.getElementById("vstVoiceModalConfirm");
  var oldLabel = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Cloning voice…";
  function fail(msg) {
    btn.disabled = false;
    btn.textContent = oldLabel;
    vstShowVoiceModalErr(msg);
  }
  var fd = new FormData;
  fd.append("file", VST.voiceRecordedBlob, "recording.webm");
  fetch("/studio/api/voices/upload", {
    method: "POST",
    body: fd
  }).then(function(r) {
    return r.json().then(function(d) {
      return {
        ok: r.ok,
        d: d
      };
    });
  }).then(function(res) {
    if (!res.ok) {
      fail(res.d.error && res.d.error.message || "Upload failed.");
      return null;
    }
    var mineCount = VST.voices.filter(function(v) {
      return v.source === "mine";
    }).length;
    var name = "My Voice {n}".replace("{n}", mineCount + 1);
    return fetch("/studio/api/voices", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        name: name,
        sample_key: res.d.key
      })
    }).then(function(r) {
      return r.json().then(function(vd) {
        return {
          ok: r.ok,
          vd: vd
        };
      });
    });
  }).then(function(res) {
    if (!res) return;
    if (!res.ok) {
      fail(res.vd.error && res.vd.error.message || "Voice cloning failed.");
      return;
    }
    var newVoiceId = "cloned:" + res.vd.id;
    fetch("/studio/api/pet-lipsync/options").then(function(r) {
      return r.json();
    }).then(function(d) {
      VST.voices = d.voices || [];
      var picked = VST.voices.filter(function(v) {
        return v.id === newVoiceId;
      })[0];
      if (picked) VST.voice = picked;
      if (VST.voiceRecordedPreviewUrl) URL.revokeObjectURL(VST.voiceRecordedPreviewUrl);
      VST.voiceRecordedBlob = null;
      VST.voiceRecordedPreviewUrl = null;
      btn.disabled = false;
      btn.textContent = oldLabel;
      vstRenderVoiceLabel();
      vstSaveVoicePref();
      vstCloseVoiceModal();
    }).catch(function() {
      fail("Cloned, but could not refresh the voice list — reopen this picker to see it.");
    });
  }).catch(function() {
    fail("Network error — try again.");
  });
}

function vstRenderVoiceModalGrid() {
  var grid = document.getElementById("vstVoiceModalGrid");
  var list = VST.voices.filter(function(v) {
    return (v.source || "public") === VST.voiceModalTab;
  });
  var pendingHtml = "";
  if (VST.voiceModalTab === "mine" && VST.voiceRecordedBlob) {
    pendingHtml = '<div class="pls-voice-tile' + (VST.modalVoiceId === VST_PENDING_RECORDING_ID ? " sel" : "") + '" data-id="' + VST_PENDING_RECORDING_ID + '">' + '<span class="lbl">🎙 Your new recording (not saved yet)</span>' + '<div class="play" data-pending="1" title="Preview">&#9658;</div></div>';
  }
  if (!list.length && !pendingHtml) {
    grid.innerHTML = '<div class="pls-picker-modal-empty">' + (VST.voiceModalTab === "mine" ? "No cloned voices yet — record one above, or clone one from Assets." : "No voices found.") + "</div>";
    return;
  }
  grid.innerHTML = pendingHtml + list.map(function(v) {
    var i = VST.voices.indexOf(v);
    var play = v.preview_url ? '<div class="play" data-i="' + i + '" title="Preview">&#9658;</div>' : "";
    return '<div class="pls-voice-tile' + (v.id === VST.modalVoiceId ? " sel" : "") + '" data-id="' + v.id + '">' + '<span class="lbl">' + escapeHtml(v.label) + "</span>" + play + "</div>";
  }).join("");
  Array.prototype.forEach.call(grid.querySelectorAll(".pls-voice-tile"), function(el) {
    el.onclick = function(e) {
      if (e.target.classList.contains("play")) return;
      VST.modalVoiceId = el.getAttribute("data-id");
      vstRenderVoiceModalGrid();
    };
  });
  var pendingPlay = grid.querySelector("[data-pending]");
  if (pendingPlay) {
    pendingPlay.onclick = function(e) {
      e.stopPropagation();
      vstTogglePreview({
        id: VST_PENDING_RECORDING_ID,
        preview_url: VST.voiceRecordedPreviewUrl
      }, pendingPlay);
    };
  }
  Array.prototype.forEach.call(grid.querySelectorAll(".play[data-i]"), function(el) {
    el.onclick = function(e) {
      e.stopPropagation();
      vstTogglePreview(VST.voices[Number(el.getAttribute("data-i"))], el);
    };
  });
}

function vstConfirmVoiceModal() {
  if (VST.modalVoiceId === VST_PENDING_RECORDING_ID) {
    vstConfirmPendingRecording();
    return;
  }
  var picked = VST.voices.filter(function(v) {
    return v.id === VST.modalVoiceId;
  })[0];
  if (picked) VST.voice = picked;
  vstRenderVoiceLabel();
  vstSaveVoicePref();
  vstCloseVoiceModal();
}

function vstRenderVoiceLabel() {
  var ml = document.getElementById("vstModelLbl");
  if (ml) ml.textContent = VST.voice.model || "";
  document.getElementById("vstVoiceLbl").textContent = VST.voice.label;
  var sub = document.getElementById("vstVoiceSub");
  if (sub) sub.textContent = VST.voice.model || "";
}

var _vstPreviewAudio = null;

function vstTogglePreview(voice, btnEl) {
  if (_vstPreviewAudio && VST.playingPreview === voice.id) {
    _vstPreviewAudio.pause();
    btnEl.classList.remove("playing");
    btnEl.innerHTML = "&#9658;";
    VST.playingPreview = null;
    return;
  }
  if (_vstPreviewAudio) {
    _vstPreviewAudio.pause();
  }
  Array.prototype.forEach.call(document.querySelectorAll("#vstVoiceModalGrid .play.playing"), function(el) {
    el.classList.remove("playing");
    el.innerHTML = "&#9658;";
  });
  _vstPreviewAudio = new Audio(voice.preview_url);
  VST.playingPreview = voice.id;
  btnEl.classList.add("playing");
  btnEl.innerHTML = "&#10074;&#10074;";
  _vstPreviewAudio.play().catch(function() {});
  _vstPreviewAudio.onended = function() {
    btnEl.classList.remove("playing");
    btnEl.innerHTML = "&#9658;";
    VST.playingPreview = null;
  };
}

function vstAddItem(list, text, url) {
  var item = document.createElement("div");
  item.className = "vst-item";
  item.innerHTML = '<div class="txt">' + escapeHtml(text) + "</div>" + (url ? '<audio src="' + url + '" controls preload="metadata"></audio>' : '<div class="vst-wait"><span class="spin"></span> Generating…</div>');
  list.appendChild(item);
  return item;
}

var VST_PAGE_SIZE = 15, vstPage = 0, vstSeq = 0;

function vstLoadList() {
  var seq = ++vstSeq, page = vstPage;
  fetch("/studio/api/speech/history?limit=" + (VST_PAGE_SIZE + 1) + "&offset=" + page * VST_PAGE_SIZE).then(function(r) {
    return r.json();
  }).then(function(d) {
    if (seq !== vstSeq || !d.items) return;
    var items = d.items.slice(0, VST_PAGE_SIZE);
    if (page > 0 && !items.length) {
      vstPage = page - 1;
      vstLoadList();
      return;
    }
    var list = document.getElementById("vstList");
    list.innerHTML = "";
    if (!VST.rtabChosen) vstSetRTab(!items.length && page === 0 ? "how" : "history", false);
    items.forEach(function(x) {
      vstAddItem(list, x.text, x.url);
    });
    stListPager(list, page, d.items.length > VST_PAGE_SIZE, function(to) {
      vstPage = to;
      vstLoadList();
    });
    stWatchRunning("vstList", items, vstLoadList);
  }).catch(function() {});
}

function vstGenerate() {
  var errEl = document.getElementById("vstErr");
  errEl.textContent = "";
  errEl.classList.remove("show");
  var text = document.getElementById("vstText").value.trim();
  if (!text) {
    errEl.textContent = "Type a script first.";
    errEl.classList.add("show");
    return;
  }
  var btn = document.getElementById("vstGenBtn");
  btn.disabled = true;
  btn.textContent = "Generating…";
  var list = document.getElementById("vstList");
  var waiting = list.insertBefore(vstAddItem(list, text, null), list.firstChild);
  fetch("/studio/api/pet-lipsync/tts", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      text: text,
      model: VST.voice.model,
      voice: VST.voice.voice
    })
  }).then(function(r) {
    return r.json().then(function(d) {
      return {
        ok: r.ok,
        d: d
      };
    });
  }).then(function(res) {
    btn.disabled = false;
    btn.textContent = "Generate";
    waiting.remove();
    if (!res.ok) {
      errEl.textContent = res.d.error && res.d.error.message || "Generation failed.";
      errEl.classList.add("show");
      return;
    }
    list.insertBefore(vstAddItem(list, text, res.d.url), list.firstChild);
  }).catch(function() {
    waiting.remove();
    btn.disabled = false;
    btn.textContent = "Generate";
    errEl.textContent = "Network error — try again.";
    errEl.classList.add("show");
  });
}
