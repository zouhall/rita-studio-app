var PLS_PENDING_RECORDING_ID = "__pending_recording__";

var PLS_L = {
  song: {
    lullaby: "Cozy Lullaby",
    cartoon: "Cartoon Bounce",
    acoustic: "Acoustic Ballad",
    love: "Love Ballad",
    lofi: "Chill Vocal",
    piano: "Emotional Solo",
    meme: "Funny Meme",
    "latin-pop": "Latin Pop",
    "french-chanson": "French Chanson",
    jpop: "J-Pop Anthem",
    "kpop-ballad": "K-Pop Ballad",
    "italian-canzone": "Italian Canzone",
    "bossa-nova": "Bossa Nova",
    bollywood: "Bollywood Anthem",
    "arabic-pop": "Arabic Pop",
    afrobeat: "Afrobeat Groove",
    mandopop: "Mandopop Ballad",
    "german-schlager": "German Schlager",
    "russian-romance": "Russian Romance",
    "turkish-pop": "Turkish Pop",
    "greek-laiko": "Greek Laiko",
    "vietnamese-pop": "Vietnamese Ballad",
    "thai-pop": "Thai Pop",
    "indonesian-dangdut": "Indonesian Dangdut",
    "tagalog-opm": "Filipino OPM Ballad",
    "swahili-bongo": "Swahili Bongo Flava",
    "hebrew-pop": "Hebrew Pop",
    "polish-pop": "Polish Pop",
    "swedish-pop": "Swedish Pop",
    "dutch-pop": "Dutch Pop",
    "punjabi-bhangra": "Punjabi Bhangra",
    "bengali-pop": "Bengali Pop",
    "persian-pop": "Persian Pop",
    "ukrainian-pop": "Ukrainian Pop",
    "czech-pop": "Czech Pop",
    "hungarian-pop": "Hungarian Pop",
    "romanian-pop": "Romanian Pop",
    "finnish-pop": "Finnish Pop",
    "norwegian-pop": "Norwegian Pop",
    "danish-pop": "Danish Pop",
    "zulu-amapiano": "Zulu Amapiano",
    "amharic-pop": "Amharic Ethio-Pop",
    "tamil-kollywood": "Tamil Kollywood",
    "telugu-tollywood": "Telugu Tollywood",
    "malay-pop": "Malay Pop",
    "mongolian-pop": "Mongolian Pop",
    "icelandic-pop": "Icelandic Pop",
    "serbian-balkan": "Serbian Balkan Pop",
    "irish-celtic": "Irish Celtic Ballad",
    "hawaiian-mele": "Hawaiian Mele"
  },
  pet: {
    corgi: "Corgi",
    "tabby-cat": "Tabby Cat",
    bunny: "Bunny",
    hamster: "Hamster",
    parrot: "Parrot",
    tortoise: "Tortoise",
    "shiba-santa": "Shiba",
    "persian-suit": "Persian",
    "frenchie-sunglasses": "Frenchie",
    "calico-bowtie": "Calico",
    "guinea-pig": "Guinea Pig",
    "husky-snow": "Husky",
    "shorthair-hat": "Shorthair",
    "dachshund-scarf": "Dachshund",
    cockatiel: "Cockatiel",
    hedgehog: "Hedgehog",
    mainecoon: "Maine Coon",
    "pug-birthday": "Pug",
    ferret: "Ferret",
    beagle: "Beagle"
  },
  voice: {
    "mmx-narrator": "Expressive Narrator",
    "mmx-radiant-girl": "Radiant Girl",
    "mmx-magnetic-man": "Magnetic-voiced Male",
    "mmx-compelling-lady": "Compelling Lady",
    "mmx-aussie-bloke": "Aussie Bloke",
    "mmx-upbeat-woman": "Upbeat Woman",
    "mmx-trustworthy-man": "Trustworthy Man",
    "mmx-calm-woman": "Calm Woman",
    "mmx-gentle-man": "Gentle-voiced Man",
    "mmx-whispering-girl": "Whispering Girl",
    "mmx-graceful-lady": "Graceful Lady",
    "mmx-deep-voice-man": "Man With Deep Voice",
    "mmx-friendly-guy": "Friendly Guy",
    "mmx-patient-man": "Patient Man",
    "mmx-captivating-female": "Captivating Female",
    "mmx-upset-girl": "Upset Girl",
    "mmx-diligent-man": "Diligent Man",
    "mmx-reserved-young-man": "Reserved Young Man",
    "mmx-playful-girl": "Playful Girl",
    "mmx-mature-partner": "Mature Partner",
    "mmx-bossy-lady": "Bossy Lady",
    "mmx-male-debater": "Male Debater",
    "mmx-lovely-girl": "Lovely Girl",
    "mmx-reliable-man": "Reliable Man",
    "mmx-deep-voiced-gentleman": "Deep-voiced Gentleman",
    "mmx-wise-lady": "Wise Lady",
    "mmx-captivating-storyteller": "Captivating Storyteller",
    "mmx-decent-young-man": "Decent Young Man",
    "mmx-sentimental-lady": "Sentimental Lady",
    "mmx-imposing-queen": "Imposing Queen",
    "mmx-teen-boy": "Teen Boy",
    "mmx-passionate-warrior": "Passionate Warrior",
    "mmx-wise-scholar": "Wise Scholar",
    "mmx-soft-spoken-girl": "Soft-Spoken Girl",
    "mmx-serene-woman": "Serene Woman",
    "mmx-confident-woman": "Confident Woman",
    "mmx-comedian": "Comedian",
    "mmx-bossy-leader": "Bossy Leader",
    "mmx-strong-willed-boy": "Strong-Willed Boy",
    "mmx-stressed-lady": "Stressed Lady",
    "mmx-assertive-queen": "Assertive Queen",
    "mmx-female-narrator": "Female Narrator",
    "mmx-jovial-man": "Jovial Man",
    "mmx-whimsical-girl": "Whimsical Girl",
    "mmx-kind-hearted-girl": "Kind-Hearted Girl"
  }
};

function plsLbl(group, o) {
  var g = PLS_L[group];
  return g && g[o.id] || o.label;
}

var PLS = {
  photoUrl: null,
  photoUrls: [],
  tab: "song",
  styleId: null,
  voice: {
    id: "alloy",
    model: "tts-1",
    voice: "alloy",
    label: "Alloy"
  },
  audioUrl: null,
  recording: false,
  mediaRecorder: null,
  recChunks: [],
  recStream: null,
  optionsLoaded: false,
  voices: [],
  styles: [],
  photos: [],
  avatarPhotos: [],
  myPhotos: [],
  photoTab: "all",
  generic: false,
  playingPreview: null,
  modalStyleId: null,
  modalVoiceId: null,
  voiceModalTab: "public",
  voiceRecording: false,
  voiceMediaRecorder: null,
  voiceRecChunks: [],
  voiceRecStream: null,
  voiceRecordedBlob: null,
  voiceRecordedPreviewUrl: null
};

function plsToggleGeneric(g) {
  PLS.generic = g;
  if (PLS.surface !== (g ? "avatar" : "lipsync")) plsSetSurface(g ? "avatar" : "lipsync");
  document.getElementById("plsToggleHuman").className = g ? "active" : "";
  document.getElementById("plsTogglePet").className = g ? "" : "active";
  document.getElementById("plsToggleVideo").className = "";
  plsInit();
}

function plsToggleVideo() {
  PLS.generic = true;
  if (PLS.surface !== "video") plsSetSurface("video");
  document.getElementById("plsToggleHuman").className = "";
  document.getElementById("plsTogglePet").className = "";
  document.getElementById("plsToggleVideo").className = "active";
  plsInit();
}

function plsPickFile() {
  document.getElementById(PLS.surface === "video" ? "plsVideoFile" : "plsPhotoFile").click();
}

function plsUploadVideo(input) {
  var file = input.files[0];
  if (!file) return;
  stToolUpload(file, document.querySelector(".pls-photo-add")).then(function(res) {
    input.value = "";
    if (!res.ok) {
      plsShowErr(res.d.error && res.d.error.message || "Upload failed.");
      return;
    }
    PLS.videoUrl = res.d.url;
    plsRenderSelection();
    plsLoadPhotos();
  }).catch(function() {
    plsShowErr("Network error — try again.");
  });
}

var PLS_MODELS_LIPSYNC = [ {
  v: "omnihuman-2-0",
  l: "OmniHuman 2.0 (default)",
  res: null,
  prompt: true
}, {
  v: "omnihuman-1-5",
  l: "OmniHuman 1.5",
  res: "720p",
  prompt: true
}, {
  v: "infinitetalk-image-to-video",
  l: "InfiniteTalk",
  res: "480p",
  prompt: true
}, {
  v: "heygen-avatar-6",
  l: "HeyGen Avatar 6",
  res: "720p"
}, {
  v: "heygen-avatar-6-turbo",
  l: "HeyGen Avatar 6 Turbo",
  res: "720p"
}, {
  v: "ltx-2.3-lipsync",
  l: "LTX 2.3 Lip Sync",
  res: "720p",
  prompt: true
}, {
  v: "ltx-2-19b-lipsync",
  l: "LTX 2 19B Lip Sync",
  res: "720p",
  prompt: true
} ];

var PLS_MODELS_AVATAR = [ {
  v: "omnihuman-2-0",
  l: "OmniHuman 2.0 (default)",
  res: null,
  prompt: true
}, {
  v: "omnihuman-1-5",
  l: "OmniHuman 1.5",
  res: [ "480p", "720p", "1080p" ],
  prompt: true
}, {
  v: "kling-v2-avatar-pro",
  l: "Kling Avatar v2 Pro",
  res: null,
  prompt: true
}, {
  v: "kling-v2-avatar-standard",
  l: "Kling Avatar v2 Standard",
  res: null,
  prompt: true
}, {
  v: "kling-v1-avatar-pro",
  l: "Kling Avatar v1 Pro",
  res: null,
  prompt: true
}, {
  v: "kling-v1-avatar-standard",
  l: "Kling Avatar v1 Standard",
  res: null,
  prompt: true
}, {
  v: "heygen-avatar-6",
  l: "HeyGen Avatar 6",
  res: [ "720p", "1080p" ]
}, {
  v: "heygen-avatar-6-turbo",
  l: "HeyGen Avatar 6 Turbo",
  res: [ "720p", "1080p" ]
}, {
  v: "infinitetalk-image-to-video",
  l: "InfiniteTalk",
  res: "480p",
  prompt: true
}, {
  v: "ltx-2.3-lipsync",
  l: "LTX 2.3 Lip Sync",
  res: [ "480p", "720p" ],
  prompt: true
}, {
  v: "ltx-2-19b-lipsync",
  l: "LTX 2 19B Lip Sync",
  res: [ "480p", "720p" ],
  prompt: true
}, {
  v: "ltx-2.5-fast-audio-to-video",
  l: "LTX 2.5 Fast Audio-to-Video",
  res: [ "480p", "720p", "1080p" ],
  prompt: true
}, {
  v: "wan2.2-speech-to-video",
  l: "Wan 2.2 Speech-to-Video",
  res: [ "480p", "720p" ],
  prompt: true
} ];

var PLS_MODELS_VIDEO = [ {
  v: "sync-lipsync",
  l: "Sync Lipsync (default)",
  res: null
}, {
  v: "veed-lipsync",
  l: "VEED Lipsync",
  res: null
}, {
  v: "latent-sync",
  l: "Latent Sync (fast)",
  res: null
}, {
  v: "creatify-lipsync",
  l: "Creatify Lipsync",
  res: null
}, {
  v: "infinitetalk-video-to-video",
  l: "InfiniteTalk Video-to-Video",
  res: "480p"
}, {
  v: "volcengine-video-to-video-lip-sync",
  l: "Volcengine Video Lip Sync",
  res: null
}, {
  v: "heygen-video-translate",
  l: "HeyGen Video Translate",
  res: null
} ];

var PLS_MODELS = PLS_MODELS_LIPSYNC;

function plsSetSurface(surface) {
  PLS.surface = surface;
  PLS_MODELS = surface === "avatar" ? PLS_MODELS_AVATAR : surface === "video" ? PLS_MODELS_VIDEO : PLS_MODELS_LIPSYNC;
  var sel = document.getElementById("plsModel");
  sel.innerHTML = "";
  PLS_MODELS.forEach(function(m) {
    var o = document.createElement("option");
    o.value = m.v;
    o.textContent = m.l;
    sel.appendChild(o);
  });
  document.getElementById("plsPhotoFile").multiple = surface === "avatar";
  var vid = surface === "video";
  document.getElementById("plsAddLbl").textContent = vid ? "Video" : "Photo";
  document.querySelector(".pls-photo-tabs").style.display = vid ? "none" : "";
  if (PLS.photoUrls.length > 1 && surface !== "avatar") PLS.photoUrls = PLS.photoUrls.slice(-1);
  plsRenderSelection();
  plsModelChanged();
}

function plsModelChanged() {
  document.getElementById("plsPromptWrap").style.display = plsModel().prompt ? "" : "none";
  plsRefreshPrices();
}

var plsPriceSeq = 0;

function plsModel() {
  var sel = document.getElementById("plsModel");
  return PLS_MODELS.filter(function(m) {
    return m.v === sel.value;
  })[0] || PLS_MODELS[0];
}

function plsRenderEst() {
  var m = plsModel(), n = PLS.surface === "video" ? 1 : Math.max(1, PLS.photoUrls.length), el = document.getElementById("plsEstPrice");
  if (m.total == null) {
    el.textContent = "";
    return;
  }
  el.textContent = (n > 1 ? "Est. {price} ({n} videos)".replace("{n}", n) : "Est. {price}").replace("{price}", stFmtUsd(m.total * n)) + (PLS.audioSecs ? "" : " " + "(for a 10s clip)");
}

function plsRefreshPrices() {
  var sel = document.getElementById("plsModel"), seq = ++plsPriceSeq, secs = PLS.audioSecs || 10;
  if (!sel.options.length) {
    PLS_MODELS.forEach(function(m) {
      var o = document.createElement("option");
      o.value = m.v;
      o.textContent = m.l;
      sel.appendChild(o);
    });
  }
  PLS_MODELS.forEach(function(m, i) {
    fetch("/studio/api/estimate?lipsync=1&model=" + encodeURIComponent(m.v) + "&audio_secs=" + secs + (m.res ? "&resolution=" + encodeURIComponent(m.res) : "")).then(function(r) {
      return r.json();
    }).then(function(d) {
      if (seq !== plsPriceSeq) return;
      m.total = d && d.available ? d.total : null;
      var price = m.total != null ? stFmtUsd(m.total) : "";
      sel.options[i].textContent = !price ? m.l : PLS.audioSecs ? m.l + " — " + price : "{label} — {price} / 10s clip".replace("{label}", m.l).replace("{price}", price);
      if (m.v === sel.value) plsRenderEst();
    }).catch(function() {});
  });
}

function plsInit() {
  plsRefreshPrices();
  var dub = PLS.surface === "video";
  document.getElementById("plsHeading").textContent = dub ? "Dub a video: new speech, same footage" : PLS.surface === "avatar" ? "Avatar Video: image + audio" : PLS.generic ? "Want Avatar to Say" : "Want Pet to Sing or Say";
  document.getElementById("plsSectionTitle").textContent = dub ? "Your dubbed videos" : PLS.generic ? "Your avatar videos" : "Your pet videos";
  document.getElementById("plsEmptyHint").textContent = dub ? "Pick a video and hit Generate — it will show up here." : PLS.generic ? "Pick a photo and hit Generate — it will show up here." : "Pick a pet photo and hit Generate — it will show up here.";
  document.getElementById("plsPreviewEmpty").textContent = dub ? "Choose a video to get started" : "Choose a photo to get started";
  document.getElementById("plsTabSong").style.display = PLS.generic ? "none" : "";
  if (PLS.generic && PLS.tab === "song") {
    plsSetTab("text");
  }
  if (!PLS.optionsLoaded) {
    fetch("/studio/api/pet-lipsync/options").then(function(r) {
      return r.json();
    }).then(function(d) {
      PLS.styles = d.song_styles || [];
      PLS.voices = d.voices || [];
      PLS.optionsLoaded = true;
      PLS.photos = d.photo_presets || [];
      PLS.avatarPhotos = d.avatar_photo_presets || [];
      if (PLS.styles.length && !PLS.styleId) PLS.styleId = PLS.styles[0].id;
      if (PLS.voices.length) PLS.voice = PLS.voices[0];
      plsRenderStyles();
      plsRenderVoiceLabel();
      plsRenderPhotoStrip();
    }).catch(function() {});
  } else {
    plsRenderStyles();
    plsRenderVoiceLabel();
  }
  plsLoadPhotos();
}

function plsLoadPhotos() {
  fetch("/studio/api/uploads").then(function(r) {
    return r.json();
  }).then(function(d) {
    PLS.myPhotos = (d.items || []).filter(function(it) {
      return it.media_type === "image";
    });
    PLS.myVideos = (d.items || []).filter(function(it) {
      return it.media_type === "video";
    });
    plsRenderPhotoStrip();
  }).catch(function() {});
}

function plsSetPhotoTab(tab) {
  PLS.photoTab = tab;
  document.getElementById("plsPhotoTabAll").className = tab === "all" ? "active" : "";
  document.getElementById("plsPhotoTabMine").className = tab === "mine" ? "active" : "";
  plsRenderPhotoStrip();
}

function plsRenderVideoStrip(strip) {
  var items = PLS.myVideos || [];
  strip.innerHTML = items.length ? items.map(function(v, i) {
    return '<div class="pls-photo-thumb' + (v.url === PLS.videoUrl ? " sel" : "") + '" data-i="' + i + '"><video src="' + v.url + '#t=0.1" preload="metadata" muted></video></div>';
  }).join("") : '<div class="pls-photo-empty">No uploads yet.</div>';
  Array.prototype.forEach.call(strip.querySelectorAll(".pls-photo-thumb"), function(el) {
    el.onclick = function() {
      PLS.videoUrl = items[Number(el.getAttribute("data-i"))].url;
      plsRenderSelection();
    };
  });
}

function plsRenderPhotoStrip() {
  var strip = document.getElementById("plsPhotoStrip");
  if (PLS.surface === "video") return plsRenderVideoStrip(strip);
  var items = PLS.photoTab === "mine" ? (PLS.myPhotos || []).map(function(p) {
    return {
      url: p.url,
      label: null
    };
  }) : (PLS.generic ? PLS.avatarPhotos || [] : PLS.photos || []).map(function(p) {
    return {
      url: p.url,
      label: plsLbl("pet", p)
    };
  });
  if (!items.length) {
    strip.innerHTML = '<div class="pls-photo-empty">' + (PLS.photoTab === "mine" ? "No uploads yet." : "Loading…") + "</div>";
    return;
  }
  strip.innerHTML = items.map(function(p, i) {
    return '<div class="pls-photo-thumb' + (PLS.photoUrls.indexOf(p.url) >= 0 ? " sel" : "") + '" data-i="' + i + '">' + '<img src="' + p.url + '" loading="lazy"/>' + (p.label ? '<div class="cap">' + escapeHtml(p.label) + "</div>" : "") + "</div>";
  }).join("");
  Array.prototype.forEach.call(strip.querySelectorAll(".pls-photo-thumb"), function(el) {
    el.onclick = function() {
      plsSelectPhoto(items[Number(el.getAttribute("data-i"))].url);
    };
  });
}

var PLS_MAX_IMAGES = 6;

function plsMulti() {
  return PLS.surface === "avatar";
}

function plsSelectPhoto(url) {
  var i = PLS.photoUrls.indexOf(url);
  if (!plsMulti()) {
    PLS.photoUrls = [ url ];
  } else if (i >= 0) {
    PLS.photoUrls.splice(i, 1);
  } else if (PLS.photoUrls.length >= PLS_MAX_IMAGES) {
    plsShowErr("Up to {n} images at a time.".replace("{n}", PLS_MAX_IMAGES));
    return;
  } else {
    PLS.photoUrls.push(url);
  }
  plsRenderSelection();
}

function plsRenderSelection() {
  if (PLS.surface === "video") {
    var vid = document.getElementById("plsPreviewVid");
    document.getElementById("plsPreviewImg").style.display = "none";
    document.getElementById("plsSelBadge").style.display = "none";
    document.getElementById("plsPreviewEmpty").style.display = PLS.videoUrl ? "none" : "";
    vid.style.display = PLS.videoUrl ? "" : "none";
    if (PLS.videoUrl && vid.getAttribute("src") !== PLS.videoUrl) vid.src = PLS.videoUrl;
    plsRenderEst();
    plsRenderPhotoStrip();
    return;
  }
  document.getElementById("plsPreviewVid").style.display = "none";
  PLS.photoUrl = PLS.photoUrls.length ? PLS.photoUrls[PLS.photoUrls.length - 1] : null;
  var img = document.getElementById("plsPreviewImg"), badge = document.getElementById("plsSelBadge");
  document.getElementById("plsPreviewEmpty").style.display = PLS.photoUrl ? "none" : "";
  img.style.display = PLS.photoUrl ? "" : "none";
  if (PLS.photoUrl) img.src = PLS.photoUrl;
  var n = PLS.photoUrls.length;
  badge.style.display = plsMulti() && n ? "" : "none";
  badge.textContent = (n === 1 ? "{n} image selected" : "{n} images selected, one video each").replace("{n}", n);
  plsRenderEst();
  plsRenderPhotoStrip();
}

function plsUploadPhoto(input) {
  var files = Array.prototype.slice.call(input.files || []);
  if (!files.length) return;
  if (!plsMulti()) files = files.slice(0, 1);
  var pending = files.length, failed = null;
  files.forEach(function(file) {
    stToolUpload(file, document.querySelector(".pls-photo-add")).then(function(res) {
      if (!res.ok) {
        failed = res.d.error && res.d.error.message || "Upload failed.";
        return;
      }
      plsSelectPhoto(res.d.url);
    }).catch(function() {
      failed = "Network error — try again.";
    }).then(function() {
      if (--pending) return;
      input.value = "";
      if (failed) plsShowErr(failed);
      plsLoadPhotos();
    });
  });
}

function plsSetTab(tab) {
  PLS.tab = tab;
  document.getElementById("plsTabSong").className = tab === "song" ? "active" : "";
  document.getElementById("plsTabText").className = tab === "text" ? "active" : "";
  document.getElementById("plsTabAudio").className = tab === "audio" ? "active" : "";
  document.getElementById("plsSongPane").style.display = tab === "song" ? "" : "none";
  document.getElementById("plsTextPane").style.display = tab === "text" ? "" : "none";
  document.getElementById("plsAudioPane").style.display = tab === "audio" ? "" : "none";
}

function plsRenderStyles() {
  var summary = document.getElementById("plsStyleSummary");
  var grid = document.getElementById("plsStyleGrid");
  if (!PLS.styles.length) {
    summary.style.display = "none";
    grid.style.display = "none";
    return;
  }
  summary.style.display = "";
  grid.style.display = "";
  var current = PLS.styles.filter(function(s) {
    return s.id === PLS.styleId;
  })[0] || PLS.styles[0];
  var thumb = current.thumb_url ? '<img src="' + current.thumb_url + '" loading="lazy"/>' : "";
  summary.innerHTML = thumb + '<div class="lbl">' + escapeHtml(plsLbl("song", current)) + "</div>" + '<div class="more"><span>More</span><span class="chev">&#8250;</span></div>';
  summary.onclick = function() {
    plsOpenSongModal();
  };
  grid.innerHTML = PLS.styles.map(function(s, i) {
    var thumb = s.thumb_url ? '<img src="' + s.thumb_url + '" loading="lazy"/>' : "";
    var play = s.preview_url ? '<div class="play" data-i="' + i + '" title="Preview">&#9658;</div>' : "";
    return '<div class="pls-style-tile' + (s.id === PLS.styleId ? " sel" : "") + '" data-id="' + s.id + '">' + thumb + play + '<div class="lbl">' + escapeHtml(plsLbl("song", s)) + "</div></div>";
  }).join("");
  Array.prototype.forEach.call(grid.querySelectorAll(".pls-style-tile"), function(el) {
    el.onclick = function(e) {
      if (e.target.classList.contains("play")) return;
      PLS.styleId = el.getAttribute("data-id");
      plsRenderStyles();
    };
  });
  Array.prototype.forEach.call(grid.querySelectorAll(".play"), function(el) {
    el.onclick = function(e) {
      e.stopPropagation();
      plsTogglePreview(PLS.styles[Number(el.getAttribute("data-i"))], el);
    };
  });
}

function plsOpenSongModal() {
  PLS.modalStyleId = PLS.styleId;
  document.getElementById("plsSongSearch").value = "";
  plsRenderSongModalGrid();
  document.getElementById("plsSongModal").classList.add("open");
}

function plsCloseSongModal() {
  document.getElementById("plsSongModal").classList.remove("open");
}

function plsRenderSongModalGrid() {
  var q = (document.getElementById("plsSongSearch").value || "").trim().toLowerCase();
  var grid = document.getElementById("plsSongModalGrid");
  var list = PLS.styles.filter(function(s) {
    return !q || plsLbl("song", s).toLowerCase().indexOf(q) !== -1;
  });
  if (!list.length) {
    grid.innerHTML = '<div class="pls-picker-modal-empty">No songs match your search.</div>';
    return;
  }
  grid.innerHTML = list.map(function(s) {
    var i = PLS.styles.indexOf(s);
    var thumb = s.thumb_url ? '<img src="' + s.thumb_url + '" loading="lazy"/>' : "";
    var play = s.preview_url ? '<div class="pls-modal-tile-play" data-i="' + i + '" title="Preview">&#9658;</div>' : "";
    return '<div class="pls-modal-tile' + (s.id === PLS.modalStyleId ? " sel" : "") + '" data-id="' + s.id + '">' + '<div class="pls-modal-thumb">' + thumb + "</div>" + '<div class="pls-modal-tile-row"><span class="pls-modal-tile-lbl">' + escapeHtml(plsLbl("song", s)) + "</span>" + play + "</div>" + "</div>";
  }).join("");
  Array.prototype.forEach.call(grid.querySelectorAll(".pls-modal-tile"), function(el) {
    el.onclick = function(e) {
      if (e.target.classList.contains("pls-modal-tile-play")) return;
      PLS.modalStyleId = el.getAttribute("data-id");
      plsRenderSongModalGrid();
    };
  });
  Array.prototype.forEach.call(grid.querySelectorAll(".pls-modal-tile-play"), function(el) {
    el.onclick = function(e) {
      e.stopPropagation();
      plsTogglePreview(PLS.styles[Number(el.getAttribute("data-i"))], el);
    };
  });
}

function plsConfirmSongModal() {
  PLS.styleId = PLS.modalStyleId;
  plsRenderStyles();
  plsCloseSongModal();
}

var _plsPreviewAudio = null;

function plsTogglePreview(style, btnEl) {
  if (_plsPreviewAudio && PLS.playingPreview === style.id) {
    _plsPreviewAudio.pause();
    btnEl.classList.remove("playing");
    btnEl.innerHTML = "&#9658;";
    PLS.playingPreview = null;
    return;
  }
  if (_plsPreviewAudio) {
    _plsPreviewAudio.pause();
  }
  Array.prototype.forEach.call(document.querySelectorAll(".play.playing,.pls-modal-tile-play.playing"), function(el) {
    el.classList.remove("playing");
    el.innerHTML = "&#9658;";
  });
  _plsPreviewAudio = new Audio(style.preview_url);
  PLS.playingPreview = style.id;
  btnEl.classList.add("playing");
  btnEl.innerHTML = "&#10074;&#10074;";
  _plsPreviewAudio.play().catch(function() {});
  _plsPreviewAudio.onended = function() {
    btnEl.classList.remove("playing");
    btnEl.innerHTML = "&#9658;";
    PLS.playingPreview = null;
  };
}

function plsOpenVoiceModal() {
  vrShowClonePrice("plsClonePrice");
  PLS.modalVoiceId = PLS.voice.id;
  PLS.voiceModalTab = PLS.voice.source === "mine" ? "mine" : "public";
  plsClearVoiceModalErr();
  plsRenderVoiceModalTabs();
  plsRenderVoiceModalGrid();
  document.getElementById("plsVoiceModal").classList.add("open");
}

function plsShowVoiceModalErr(msg) {
  var el = document.getElementById("plsVoiceModalErr");
  el.textContent = msg;
  el.classList.add("show");
}

function plsClearVoiceModalErr() {
  var el = document.getElementById("plsVoiceModalErr");
  el.textContent = "";
  el.classList.remove("show");
}

function plsCloseVoiceModal() {
  if (PLS.voiceRecording) plsVoiceModalStopRecord();
  document.getElementById("plsVoiceModal").classList.remove("open");
}

function plsSetVoiceModalTab(tab) {
  PLS.voiceModalTab = tab;
  plsClearVoiceModalErr();
  plsRenderVoiceModalTabs();
  plsRenderVoiceModalGrid();
}

function plsRenderVoiceModalTabs() {
  document.getElementById("plsVoiceTabPublic").className = PLS.voiceModalTab === "public" ? "active" : "";
  document.getElementById("plsVoiceTabMine").className = PLS.voiceModalTab === "mine" ? "active" : "";
  document.getElementById("plsVoiceRecordBtn").style.display = PLS.voiceModalTab === "mine" ? "" : "none";
}

function plsVoiceModalToggleRecord() {
  if (PLS.voiceRecording) {
    plsVoiceModalStopRecord();
    return;
  }
  plsClearVoiceModalErr();
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    plsShowVoiceModalErr("Microphone recording is not supported in this browser.");
    return;
  }
  navigator.mediaDevices.getUserMedia({
    audio: true
  }).then(function(stream) {
    PLS.voiceRecStream = stream;
    PLS.voiceRecChunks = [];
    var mr;
    try {
      mr = new MediaRecorder(stream);
    } catch (e) {
      plsShowVoiceModalErr("Could not start recording.");
      return;
    }
    PLS.voiceMediaRecorder = mr;
    mr.ondataavailable = function(e) {
      if (e.data && e.data.size) PLS.voiceRecChunks.push(e.data);
    };
    mr.onstop = function() {
      stream.getTracks().forEach(function(t) {
        t.stop();
      });
      if (PLS.voiceRecordedPreviewUrl) URL.revokeObjectURL(PLS.voiceRecordedPreviewUrl);
      PLS.voiceRecordedBlob = new Blob(PLS.voiceRecChunks, {
        type: mr.mimeType || "audio/webm"
      });
      PLS.voiceRecordedPreviewUrl = URL.createObjectURL(PLS.voiceRecordedBlob);
      PLS.modalVoiceId = PLS_PENDING_RECORDING_ID;
      document.getElementById("plsVoiceRecordLbl").textContent = "🎙 Record again";
      plsRenderVoiceModalGrid();
    };
    mr.start();
    PLS.voiceRecording = true;
    document.getElementById("plsVoiceRecordBtn").classList.add("recording");
    document.getElementById("plsVoiceRecordLbl").textContent = "Recording… tap to stop";
  }).catch(function() {
    plsShowVoiceModalErr("Microphone permission denied.");
  });
}

function plsVoiceModalStopRecord() {
  PLS.voiceRecording = false;
  document.getElementById("plsVoiceRecordBtn").classList.remove("recording");
  if (PLS.voiceMediaRecorder && PLS.voiceMediaRecorder.state !== "inactive") PLS.voiceMediaRecorder.stop();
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

function plsConfirmPendingRecording() {
  if (!PLS.voiceRecordedBlob) return;
  plsClearVoiceModalErr();
  var btn = document.getElementById("plsVoiceModalConfirm");
  var oldLabel = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Cloning voice…";
  function fail(msg) {
    btn.disabled = false;
    btn.textContent = oldLabel;
    plsShowVoiceModalErr(msg);
  }
  var fd = new FormData;
  fd.append("file", PLS.voiceRecordedBlob, "recording.webm");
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
    var mineCount = PLS.voices.filter(function(v) {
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
      PLS.voices = d.voices || [];
      var picked = PLS.voices.filter(function(v) {
        return v.id === newVoiceId;
      })[0];
      if (picked) PLS.voice = picked;
      if (PLS.voiceRecordedPreviewUrl) URL.revokeObjectURL(PLS.voiceRecordedPreviewUrl);
      PLS.voiceRecordedBlob = null;
      PLS.voiceRecordedPreviewUrl = null;
      btn.disabled = false;
      btn.textContent = oldLabel;
      plsRenderVoiceLabel();
      plsCloseVoiceModal();
    }).catch(function() {
      fail("Cloned, but could not refresh the voice list — reopen this picker to see it.");
    });
  }).catch(function() {
    fail("Network error — try again.");
  });
}

function plsRenderVoiceModalGrid() {
  var grid = document.getElementById("plsVoiceModalGrid");
  var list = PLS.voices.filter(function(v) {
    return (v.source || "public") === PLS.voiceModalTab;
  });
  var pendingHtml = "";
  if (PLS.voiceModalTab === "mine" && PLS.voiceRecordedBlob) {
    pendingHtml = '<div class="pls-voice-tile' + (PLS.modalVoiceId === PLS_PENDING_RECORDING_ID ? " sel" : "") + '" data-id="' + PLS_PENDING_RECORDING_ID + '">' + '<span class="lbl">🎙 Your new recording (not saved yet)</span>' + '<div class="play" data-pending="1" title="Preview">&#9658;</div></div>';
  }
  if (!list.length && !pendingHtml) {
    grid.innerHTML = '<div class="pls-picker-modal-empty">' + (PLS.voiceModalTab === "mine" ? "No cloned voices yet — record one above, or clone one from Assets." : "No voices found.") + "</div>";
    return;
  }
  grid.innerHTML = pendingHtml + list.map(function(v) {
    var i = PLS.voices.indexOf(v);
    var play = v.preview_url ? '<div class="play" data-i="' + i + '" title="Preview">&#9658;</div>' : "";
    return '<div class="pls-voice-tile' + (v.id === PLS.modalVoiceId ? " sel" : "") + '" data-id="' + v.id + '">' + '<span class="lbl">' + escapeHtml(plsLbl("voice", v)) + "</span>" + play + "</div>";
  }).join("");
  Array.prototype.forEach.call(grid.querySelectorAll(".pls-voice-tile"), function(el) {
    el.onclick = function(e) {
      if (e.target.classList.contains("play")) return;
      PLS.modalVoiceId = el.getAttribute("data-id");
      plsRenderVoiceModalGrid();
    };
  });
  var pendingPlay = grid.querySelector("[data-pending]");
  if (pendingPlay) {
    pendingPlay.onclick = function(e) {
      e.stopPropagation();
      plsTogglePreview({
        id: PLS_PENDING_RECORDING_ID,
        preview_url: PLS.voiceRecordedPreviewUrl
      }, pendingPlay);
    };
  }
  Array.prototype.forEach.call(grid.querySelectorAll(".play[data-i]"), function(el) {
    el.onclick = function(e) {
      e.stopPropagation();
      plsTogglePreview(PLS.voices[Number(el.getAttribute("data-i"))], el);
    };
  });
}

function plsConfirmVoiceModal() {
  if (PLS.modalVoiceId === PLS_PENDING_RECORDING_ID) {
    plsConfirmPendingRecording();
    return;
  }
  var picked = PLS.voices.filter(function(v) {
    return v.id === PLS.modalVoiceId;
  })[0];
  if (picked) PLS.voice = picked;
  plsRenderVoiceLabel();
  plsCloseVoiceModal();
}

function plsRenderVoiceLabel() {
  document.getElementById("plsVoiceLbl").textContent = plsLbl("voice", PLS.voice);
}

function plsUploadAudio(input) {
  var file = input.files[0];
  if (!file) return;
  stToolUpload(file, document.querySelector(".pls-audio-drop")).then(function(res) {
    input.value = "";
    if (!res.ok) {
      plsShowErr(res.d.error && res.d.error.message || "Upload failed.");
      return;
    }
    PLS.audioUrl = res.d.url;
    var _a = new Audio;
    _a.preload = "metadata";
    _a.onloadedmetadata = function() {
      if (isFinite(_a.duration) && _a.duration > 0) {
        PLS.audioSecs = Math.round(_a.duration * 10) / 10;
        plsRefreshPrices();
      }
    };
    _a.src = res.d.url;
    document.getElementById("plsAudioFileLbl").textContent = file.name;
  }).catch(function() {
    plsShowErr("Network error — try again.");
  });
}

function plsToggleRecord() {
  if (PLS.recording) {
    plsStopRecord();
    return;
  }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    plsShowErr("Microphone recording is not supported in this browser.");
    return;
  }
  navigator.mediaDevices.getUserMedia({
    audio: true
  }).then(function(stream) {
    PLS.recStream = stream;
    PLS.recChunks = [];
    var mr;
    try {
      mr = new MediaRecorder(stream);
    } catch (e) {
      plsShowErr("Could not start recording.");
      return;
    }
    PLS.mediaRecorder = mr;
    mr.ondataavailable = function(e) {
      if (e.data && e.data.size) PLS.recChunks.push(e.data);
    };
    mr.onstop = function() {
      stream.getTracks().forEach(function(t) {
        t.stop();
      });
      var blob = new Blob(PLS.recChunks, {
        type: mr.mimeType || "audio/webm"
      });
      var fd = new FormData;
      fd.append("file", blob, "recording.webm");
      fd.append("drive", "0");
      document.getElementById("plsRecordLbl").textContent = "Uploading…";
      fetch("/studio/api/uploads", {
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
          plsShowErr(res.d.error && res.d.error.message || "Upload failed.");
          document.getElementById("plsRecordLbl").textContent = "🎙 Record";
          return;
        }
        PLS.audioUrl = res.d.url;
        document.getElementById("plsRecordLbl").textContent = "✓ Recorded — tap to re-record";
      }).catch(function() {
        plsShowErr("Network error — try again.");
      });
    };
    mr.start();
    PLS.recording = true;
    document.getElementById("plsRecordBtn").classList.add("recording");
    document.getElementById("plsRecordLbl").textContent = "Recording… tap to stop";
  }).catch(function() {
    plsShowErr("Microphone permission denied.");
  });
}

function plsStopRecord() {
  PLS.recording = false;
  document.getElementById("plsRecordBtn").classList.remove("recording");
  if (PLS.mediaRecorder && PLS.mediaRecorder.state !== "inactive") PLS.mediaRecorder.stop();
}

function plsShowErr(msg) {
  var el = document.getElementById("plsErr");
  el.textContent = msg;
  el.classList.add("show");
}

function plsClearErr() {
  var el = document.getElementById("plsErr");
  el.textContent = "";
  el.classList.remove("show");
}

function plsPrependGalleryItem(item) {
  document.getElementById("plsEmpty").style.display = "none";
  var gallery = document.getElementById("plsGallery");
  gallery.insertBefore(buildItemEl(item), gallery.firstChild);
}

function plsPollLipsync(lipsyncId) {
  if (ST.polling[lipsyncId]) return;
  ST.polling[lipsyncId] = true;
  var tries = 0;
  var iv = setInterval(function() {
    tries++;
    fetch("/studio/api/generate/lipsync/" + encodeURIComponent(lipsyncId)).then(function(r) {
      return r.json().then(function(d) {
        return {
          ok: r.ok,
          d: d
        };
      });
    }).then(function(res) {
      var d = res.d;
      if (d.status === "completed" || d.status === "succeeded") {
        clearInterval(iv);
        delete ST.polling[lipsyncId];
        var urls = (d.data || []).map(function(x) {
          return x.url;
        }).filter(Boolean);
        updateGalleryItem(lipsyncId, urls);
      } else if (d.status === "failed" || !res.ok || tries > 150) {
        clearInterval(iv);
        delete ST.polling[lipsyncId];
        var msg = typeof d.error === "string" ? d.error : d.error && d.error.message || null;
        updateGalleryItem(lipsyncId, [], true, msg);
      }
    }).catch(function() {});
  }, 4e3);
}

function plsLipsyncBody(audioUrl, imageUrl) {
  var m = plsModel(), b = {
    audio_url: audioUrl,
    model: m.v
  };
  b[PLS.surface === "video" ? "video_url" : "image_url"] = imageUrl;
  if (m.res) b.resolution = m.res;
  var prompt = m.prompt ? document.getElementById("plsPrompt").value.trim() : "";
  if (prompt) b.prompt = prompt;
  return b;
}

function plsLipsyncBodyPrompt() {
  return plsModel().prompt ? document.getElementById("plsPrompt").value.trim() : "";
}

function plsGenerate() {
  plsClearErr();
  var dub = PLS.surface === "video";
  if (dub ? !PLS.videoUrl : !PLS.photoUrls.length) {
    plsShowErr(dub ? "Choose a video first." : "Choose a photo first.");
    return;
  }
  var btn = document.getElementById("plsGenBtn");
  btn.disabled = true;
  btn.textContent = "Generating…";
  function fail(msg) {
    btn.disabled = false;
    btn.textContent = "Generate";
    plsShowErr(msg || "Generation failed.");
  }
  function withAudioUrl(cb) {
    if (PLS.tab === "song") {
      if (!PLS.styleId) {
        fail("Pick a song style.");
        return;
      }
      fetch("/studio/api/pet-lipsync/song", {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          style_id: PLS.styleId
        })
      }).then(function(r) {
        return r.json().then(function(d) {
          return {
            ok: r.ok,
            d: d
          };
        });
      }).then(function(res) {
        if (!res.ok) {
          fail(res.d.error && res.d.error.message || "Song generation failed.");
          return;
        }
        cb(res.d.url);
      }).catch(function() {
        fail("Network error — try again.");
      });
    } else if (PLS.tab === "text") {
      var text = document.getElementById("plsText").value.trim();
      if (!text) {
        fail(PLS.surface === "video" ? "Type what should be said." : "Type something for your pet to say.");
        return;
      }
      fetch("/studio/api/pet-lipsync/tts", {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          text: text,
          model: PLS.voice.model,
          voice: PLS.voice.voice
        })
      }).then(function(r) {
        return r.json().then(function(d) {
          return {
            ok: r.ok,
            d: d
          };
        });
      }).then(function(res) {
        if (!res.ok) {
          fail(res.d.error && res.d.error.message || "Voice synthesis failed.");
          return;
        }
        cb(res.d.url);
      }).catch(function() {
        fail("Network error — try again.");
      });
    } else {
      if (!PLS.audioUrl) {
        fail("Upload or record audio first.");
        return;
      }
      cb(PLS.audioUrl);
    }
  }
  withAudioUrl(function(audioUrl) {
    var urls = dub ? [ PLS.videoUrl ] : PLS.photoUrls.slice(), pending = urls.length, firstErr = null;
    urls.forEach(function(imageUrl) {
      fetch("/studio/api/generate/lipsync", {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify(plsLipsyncBody(audioUrl, imageUrl))
      }).then(function(r) {
        return r.json().then(function(d) {
          return {
            ok: r.ok,
            d: d
          };
        });
      }).then(function(res) {
        if (!res.ok) {
          firstErr = firstErr || res.d.error && res.d.error.message || "Generation failed.";
          return;
        }
        plsPrependGalleryItem({
          mode: "video",
          prompt: dub ? "Dubbed video" : PLS.surface === "avatar" ? plsLipsyncBodyPrompt() || "Avatar Video" : "Pet Lip Sync",
          status: 200,
          ts: (new Date).toISOString(),
          media_urls: [],
          video_id: res.d.id
        });
        if (res.d.id) plsPollLipsync(res.d.id);
      }).catch(function() {
        firstErr = firstErr || "Network error — try again.";
      }).then(function() {
        if (--pending) return;
        btn.disabled = false;
        btn.textContent = "Generate";
        if (firstErr) plsShowErr(urls.length > 1 ? "Some videos failed to start: {msg}".replace("{msg}", function() {
          return firstErr;
        }) : firstErr);
      });
    });
  });
}
