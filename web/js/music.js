function msFmt(t, v) {
  return t.replace(/\{(\w+)\}/g, function(m, k) {
    return v[k] != null ? v[k] : m;
  });
}

var MS_BLURB = {
  "suno-create-music": "Full songs with natural vocals or instrumental, style & structure control.",
  "minimax-music-3.0": "Full arranged songs with section-tag control ([Verse]/[Chorus]).",
  "lyria-3-pro": "Google's high-fidelity full-song music model.",
  "lyria-3": "Google Lyria 3 music generation from natural descriptions.",
  "lyria-2": "Fast musical sketching and instrumental ideas with Lyria 2.",
  "suno-generate-sounds": "Sound effects, loops, stems and Foley audio.",
  "suno-extend-music": "Continue and extend an existing music track seamlessly.",
  "suno-remix-music": "Remix and re-arrange an existing song into a new style.",
  "suno-add-vocals": "Layer generated vocals onto an instrumental track.",
  "suno-add-instrumental": "Generate an instrumental arrangement around vocals.",
  "suno-generate-mashup": "Blend multiple audio tracks into a cohesive mashup.",
  "mmaudio-v2-text-to-audio": "Cinematic sound effects and ambient foley from text.",
  "seed-audio-1.5-text-to-audio": "Multi-modal audio & soundscape generation.",
  "suno-convert-to-wav": "Convert generated tracks to lossless WAV."
};

var MS = {
  models: [],
  byId: {},
  loaded: false,
  mode: "describe",
  instr: false,
  gender: "",
  pending: 0,
  audio: null,
  playingEl: null
};

var MS_EXAMPLES = [ "Lo-fi beats to study to", "Epic cinematic orchestral trailer", "Upbeat 80s synth-pop road trip", "Acoustic folk ballad about leaving home", "Heavy trap with booming 808s", "Smooth late-night jazz" ];

var MS_MODEL_KEY = "llmr-studio-music-model";

function msInit() {
  if (!MS.chipsBuilt) {
    MS.chipsBuilt = true;
    document.getElementById("msChips").innerHTML = MS_EXAMPLES.map(function(t, i) {
      return '<button class="ms-chip" data-i="' + i + '">' + escapeHtml(t) + "</button>";
    }).join("");
    Array.prototype.forEach.call(document.querySelectorAll("#msChips .ms-chip"), function(el) {
      el.onclick = function() {
        var p = document.getElementById("msPrompt");
        p.value = MS_EXAMPLES[Number(el.getAttribute("data-i"))];
        msCount();
        p.focus();
      };
    });
    MS.audio = new Audio;
    MS.audio.ontimeupdate = msTick;
    MS.audio.onended = function() {
      msSetPlaying(null);
    };
  }
  if (MS.loaded) return;
  MS.loaded = true;
  fetch("/studio/api/music/options").then(function(r) {
    return r.json();
  }).then(function(d) {
    MS.models = d.models || [];
    MS.models.forEach(function(m) {
      MS.byId[m.id] = m;
    });
    var sel = document.getElementById("msModel"), groups = {}, order = [];
    MS.models.forEach(function(m) {
      if (!groups[m.group]) {
        groups[m.group] = [];
        order.push(m.group);
      }
      groups[m.group].push(m);
    });
    sel.innerHTML = order.map(function(g) {
      return '<optgroup label="' + escapeHtml(g) + '">' + groups[g].map(function(m) {
        return '<option value="' + escapeHtml(m.id) + '">' + escapeHtml(m.label) + "</option>";
      }).join("") + "</optgroup>";
    }).join("");
    var saved = null;
    try {
      saved = localStorage.getItem(MS_MODEL_KEY);
    } catch (e) {}
    sel.value = saved && MS.byId[saved] ? saved : d.default || MS.models[0] && MS.models[0].id || "";
    msModelChanged();
  }).catch(function() {
    msShowErr("Could not load music models — refresh and try again.");
  });
  msLoadHistory();
}

function msShowErr(text) {
  var e = document.getElementById("msErr");
  e.textContent = text || "";
  e.classList.toggle("show", !!text);
}

function msCurModel() {
  return MS.byId[document.getElementById("msModel").value] || null;
}

function msCount() {
  document.getElementById("msPromptCount").textContent = document.getElementById("msPrompt").value.length + " / 2000";
  document.getElementById("msLyricsCount").textContent = document.getElementById("msLyrics").value.length + " / 3500";
  msSyncDuration();
}

function msDurationAllowed() {
  var m = msCurModel();
  if (!m || !m.suno) return true;
  var useLyrics = MS.mode === "lyrics" && !MS.instr && m.lyrics;
  return !!(document.getElementById("msTitle").value.trim() || useLyrics && document.getElementById("msLyrics").value.trim());
}

function msSyncDuration() {
  var m = msCurModel();
  if (!m || !m.duration) return;
  var ok = msDurationAllowed();
  document.getElementById("msDuration").disabled = !ok;
  document.getElementById("msDurationHint").style.display = ok ? "none" : "";
  msDurationChanged();
}

function msSetMode(mode) {
  var m = msCurModel();
  if (mode === "lyrics" && m && !m.lyrics) mode = "describe";
  MS.mode = mode;
  document.getElementById("msModeDescribe").className = mode === "describe" ? "active" : "";
  document.getElementById("msModeLyrics").className = mode === "lyrics" ? "active" : "";
  document.getElementById("msLyricsWrap").style.display = mode === "lyrics" && !MS.instr ? "" : "none";
  document.getElementById("msPromptLabel").textContent = mode === "lyrics" ? "Style" : "Song description";
  document.getElementById("msPrompt").placeholder = mode === "lyrics" ? "e.g. Warm indie folk, fingerpicked guitar, soft female vocal" : "e.g. Dreamy lo-fi hip hop with warm Rhodes chords, vinyl crackle, and a slow head-nodding beat";
  document.getElementById("msChips").style.display = mode === "lyrics" ? "none" : "";
  msSyncDuration();
}

function msToggleInstr() {
  var m = msCurModel();
  if (m && !m.instrumental) return;
  MS.instr = !MS.instr;
  document.getElementById("msInstrSwitch").classList.toggle("on", MS.instr);
  msSetMode(MS.mode);
}

function msSetGender(g) {
  MS.gender = g;
  document.getElementById("msGenderAny").className = g === "" ? "active" : "";
  document.getElementById("msGenderF").className = g === "f" ? "active" : "";
  document.getElementById("msGenderM").className = g === "m" ? "active" : "";
}

function msFmtDuration(s) {
  s = Number(s);
  return Math.floor(s / 60) + ":" + ("0" + Math.round(s % 60)).slice(-2);
}

function msModelChanged() {
  var m = msCurModel();
  if (!m) return;
  try {
    localStorage.setItem(MS_MODEL_KEY, m.id);
  } catch (e) {}
  document.getElementById("msModelBlurb").textContent = MS_BLURB[m.id] || m.blurb || "";
  document.getElementById("msModeLyrics").disabled = !m.lyrics;
  document.getElementById("msInstrCard").style.display = m.instrumental ? "" : "none";
  if (!m.instrumental && MS.instr) {
    MS.instr = false;
    document.getElementById("msInstrSwitch").classList.remove("on");
  }
  [ "msTitleField", "msStyleField", "msNegField", "msGenderField" ].forEach(function(id) {
    document.getElementById(id).style.display = m.suno ? "" : "none";
  });
  var dur = document.getElementById("msDurationField");
  if (m.duration) {
    var r = document.getElementById("msDuration");
    r.min = m.duration[0];
    r.max = Math.min(m.duration[1], 360);
    r.step = 5;
    r.value = m.usd_per_minute ? 60 : Math.min(120, r.max);
    delete r.dataset.touched;
    dur.style.display = "";
    msDurationChanged();
  } else {
    dur.style.display = "none";
  }
  document.getElementById("msAdv").style.display = m.suno || m.duration ? "" : "none";
  msSetMode(MS.mode);
  msUpdatePrice();
}

function msDurationChanged(touched) {
  var r = document.getElementById("msDuration"), m = msCurModel();
  if (touched) r.dataset.touched = "1";
  var auto = m && !m.usd_per_minute && (!r.dataset.touched || !msDurationAllowed());
  document.getElementById("msDurationOut").textContent = auto ? "Auto" : msFmtDuration(r.value);
  msUpdatePrice();
}

function msPriceLabel(m) {
  var p = m.price || "";
  if (m.usd_per_minute) return msFmt("{price} / minute", {
    price: "$" + m.usd_per_minute.toFixed(2)
  });
  if (m.usd_per_song === 0) return "Free (preview)";
  if (m.usd_per_song) return msFmt("{price} / song", {
    price: p.split(" / ")[0]
  });
  return p;
}

function msUpdatePrice() {
  var m = msCurModel();
  if (!m) return;
  var label = msPriceLabel(m);
  var gen = "Generate song";
  if (m.usd_per_minute && m.duration) {
    var secs = Number(document.getElementById("msDuration").value);
    var est = m.usd_per_minute * secs / 60;
    label = msFmt("{price} / minute", {
      price: "$" + m.usd_per_minute.toFixed(2)
    });
    gen = msFmt("Generate song · {price}", {
      price: "$" + est.toFixed(3)
    });
  } else if (m.usd_per_song) {
    gen = msFmt("Generate song · {price}", {
      price: "$" + m.usd_per_song.toFixed(2)
    });
  } else if (m.usd_per_song === 0) {
    gen = "Generate song · Free";
  }
  document.getElementById("msModelPrice").textContent = label;
  var btn = document.getElementById("msGenBtn");
  if (!MS.pending) btn.textContent = gen;
  MS.genLabel = gen;
}

function msHue(str) {
  var h = 0;
  for (var i = 0; i < str.length; i++) {
    h = (h * 31 + str.charCodeAt(i)) % 360;
  }
  return h;
}

function msCoverStyle(t) {
  if (t.cover_url) return 'background-image:url("' + t.cover_url.replace(/"/g, "%22") + '")';
  var h = msHue((t.title || "") + (t.prompt || "") + (t.model || ""));
  return "background-image:linear-gradient(135deg,hsl(" + h + ",70%,58%),hsl(" + (h + 55) % 360 + ",75%,42%))";
}

function msTrackHtml(t) {
  var m = MS.byId[t.model] || {
    label: t.model || "Music"
  };
  var title = t.title || (t.prompt ? t.prompt.slice(0, 48) : "Untitled");
  var when = t.ts ? new Date(t.ts).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit"
  }) : "Just now";
  var cost = typeof t.cost_usd === "number" && t.cost_usd > 0 ? "$" + t.cost_usd.toFixed(3) : "";
  return '<div class="ms-track" data-url="' + escapeHtml(t.url) + '">' + '<div class="ms-cover" style="' + escapeHtml(msCoverStyle(t)) + '"><div class="ms-play">&#9658;</div></div>' + '<div class="ms-body"><div class="ms-title">' + escapeHtml(title) + "</div>" + '<div class="ms-sub"><span class="ms-pill">' + escapeHtml(m.label) + "</span><span>" + escapeHtml(when) + "</span>" + (cost ? "<span>" + cost + "</span>" : "") + "</div>" + (t.prompt ? '<div class="ms-prompt">' + escapeHtml(t.prompt) + "</div>" : "") + '<div class="ms-bar"><span class="tm cur">0:00</span><div class="ms-prog"><i></i></div><span class="tm dur">--:--</span></div>' + '<div class="ms-actions"><a href="' + escapeHtml(t.url) + '" target="_blank" rel="noopener" download="song.mp3">Download</a>' + (t.trace_id ? '<a href="/community/new?trace=' + encodeURIComponent(t.trace_id) + '" target="_blank" rel="noopener" title="Share this song, with its prompt, to the Creator Community">Share</a>' : "") + (t.lyrics ? '<button class="ms-lyr">Lyrics</button>' : "") + '<button class="ms-reuse">Reuse</button></div>' + (t.lyrics ? '<div class="ms-lyrics">' + escapeHtml(t.lyrics) + "</div>" : "") + "</div></div>";
}

function msWireTrack(el, t) {
  el._track = t;
  el.querySelector(".ms-cover").onclick = function() {
    msTogglePlay(el);
  };
  el.querySelector(".ms-prog").onclick = function(ev) {
    if (MS.playingEl !== el) {
      msTogglePlay(el);
    }
    var rect = this.getBoundingClientRect();
    if (MS.audio.duration) MS.audio.currentTime = MS.audio.duration * Math.min(1, Math.max(0, (ev.clientX - rect.left) / rect.width));
  };
  var lyr = el.querySelector(".ms-lyr");
  if (lyr) lyr.onclick = function() {
    el.querySelector(".ms-lyrics").classList.toggle("open");
  };
  el.querySelector(".ms-reuse").onclick = function() {
    msReuse(t);
  };
}

function msTogglePlay(el) {
  if (MS.playingEl === el) {
    if (MS.audio.paused) MS.audio.play().catch(function() {}); else MS.audio.pause();
    msSyncPlayState();
    return;
  }
  MS.audio.src = el.getAttribute("data-url");
  MS.audio.play().catch(function() {
    msShowErr("Could not play this track — the link may have expired. Refresh the page.");
  });
  msSetPlaying(el);
}

function msSetPlaying(el) {
  if (MS.playingEl) {
    MS.playingEl.classList.remove("playing");
    MS.playingEl.querySelector(".ms-play").innerHTML = "&#9658;";
    MS.playingEl.querySelector(".ms-prog i").style.width = "0";
    MS.playingEl.querySelector(".cur").textContent = "0:00";
  }
  MS.playingEl = el;
  msSyncPlayState();
}

function msSyncPlayState() {
  var el = MS.playingEl;
  if (!el) return;
  el.classList.add("playing");
  el.querySelector(".ms-play").innerHTML = MS.audio.paused ? "&#9658;" : "&#10074;&#10074;";
}

function msTick() {
  var el = MS.playingEl;
  if (!el || !MS.audio.duration) return;
  el.querySelector(".ms-prog i").style.width = MS.audio.currentTime / MS.audio.duration * 100 + "%";
  el.querySelector(".cur").textContent = msFmtDuration(MS.audio.currentTime);
  el.querySelector(".dur").textContent = msFmtDuration(MS.audio.duration);
  msSyncPlayState();
}

function msReuse(t) {
  var sel = document.getElementById("msModel");
  if (t.model && MS.byId[t.model]) {
    sel.value = t.model;
    msModelChanged();
  }
  document.getElementById("msPrompt").value = t.prompt || "";
  document.getElementById("msLyrics").value = t.lyrics || "";
  msSetMode(t.lyrics && msCurModel() && msCurModel().lyrics ? "lyrics" : "describe");
  msCount();
  window.scrollTo({
    top: 0,
    behavior: "smooth"
  });
}

function msRenderEmpty() {
  var list = document.getElementById("msList");
  if (list.children.length) return;
  list.innerHTML = '<div class="ms-empty" id="msEmpty">' + (MS.q ? msFmt("No songs match “{q}”.", {
    q: escapeHtml(MS.q)
  }) : "Your songs will appear here.<br>Describe a vibe, pick a model, and hit Generate.") + "</div>";
}

function msClearEmpty() {
  var e = document.getElementById("msEmpty");
  if (e) e.remove();
}

var MS_PAGE_SIZE = 12, MS_SEARCH_TIMER = null;

MS.page = 0;

MS.q = "";

MS.total = 0;

function msSearchInput() {
  clearTimeout(MS_SEARCH_TIMER);
  MS_SEARCH_TIMER = setTimeout(function() {
    MS.q = document.getElementById("msSearch").value.trim();
    MS.page = 0;
    msLoadHistory();
  }, 300);
}

function msGoPage(delta) {
  MS.page = Math.max(0, MS.page + delta);
  msLoadHistory();
  msScrollToList();
}

function msScrollToList() {
  var h = document.querySelector(".ms-results-hd");
  if (h) h.scrollIntoView({
    behavior: "smooth",
    block: "start"
  });
}

function msRenderPager() {
  var pager = document.getElementById("msPager");
  var pages = Math.max(1, Math.ceil(MS.total / MS_PAGE_SIZE));
  if (MS.total <= MS_PAGE_SIZE) {
    pager.innerHTML = MS.total ? "<span>" + msFmt(MS.total === 1 ? "{n} song" : "{n} songs", {
      n: MS.total
    }) + "</span>" : "";
    return;
  }
  pager.innerHTML = '<button id="msPrev"' + (MS.page === 0 ? " disabled" : "") + ">‹ Prev</button>" + "<span>" + msFmt("Page {page} of {pages} · {total} songs", {
    page: MS.page + 1,
    pages: pages,
    total: MS.total
  }) + "</span>" + '<button id="msNext"' + (MS.page >= pages - 1 ? " disabled" : "") + ">Next ›</button>";
  document.getElementById("msPrev").onclick = function() {
    msGoPage(-1);
  };
  document.getElementById("msNext").onclick = function() {
    msGoPage(1);
  };
}

function msLoadHistory() {
  var url = "/studio/api/music/history?limit=" + MS_PAGE_SIZE + "&offset=" + MS.page * MS_PAGE_SIZE + (MS.q ? "&q=" + encodeURIComponent(MS.q) : "");
  var reqQ = MS.q, reqPage = MS.page;
  fetch(url).then(function(r) {
    return r.json();
  }).then(function(d) {
    if (reqQ !== MS.q || reqPage !== MS.page) return;
    var list = document.getElementById("msList");
    Array.prototype.slice.call(list.children).forEach(function(el) {
      if (!el.classList.contains("pending")) el.remove();
    });
    if (MS.playingEl && !document.body.contains(MS.playingEl)) {
      MS.audio.pause();
      MS.playingEl = null;
    }
    MS.total = d.total || 0;
    if (MS.page > 0 && !(d.items || []).length && MS.total) {
      MS.page = Math.ceil(MS.total / MS_PAGE_SIZE) - 1;
      msLoadHistory();
      return;
    }
    (d.items || []).forEach(function(t) {
      var wrap = document.createElement("div");
      wrap.innerHTML = msTrackHtml(t);
      var el = wrap.firstChild;
      list.appendChild(el);
      msWireTrack(el, t);
    });
    msRenderPager();
    if (!MS.restored) {
      MS.restored = true;
      (d.running || []).forEach(msResume);
    }
    if (!list.querySelector(".ms-track")) msRenderEmpty(); else msClearEmpty();
  }).catch(function() {
    msRenderEmpty();
  });
}

function msAddPending(label) {
  msClearEmpty();
  var el = document.createElement("div");
  el.className = "ms-track pending";
  el.innerHTML = '<div class="ms-cover"><div class="ms-eq"><i></i><i></i><i></i><i></i><i></i></div></div>' + '<div class="ms-body"><div class="ms-title">Composing…</div>' + '<div class="ms-sub"><span class="ms-pill">' + escapeHtml(label) + "</span><span>Usually 30–90 seconds. You can keep working — it will land here.</span></div></div>";
  document.getElementById("msList").insertBefore(el, document.getElementById("msList").firstChild);
  return el;
}

function msPendingHandlers(pendingEl) {
  var btn = document.getElementById("msGenBtn");
  function done() {
    MS.pending--;
    msUpdatePrice();
    if (MS.pending) btn.textContent = msFmt("Generating… ({n})", {
      n: MS.pending
    });
  }
  function fail(text) {
    pendingEl.classList.remove("pending");
    pendingEl.classList.add("failed");
    pendingEl.querySelector(".ms-cover").innerHTML = "";
    pendingEl.querySelector(".ms-title").textContent = "Generation failed";
    pendingEl.querySelector(".ms-sub").innerHTML = "<span>" + escapeHtml(text) + "</span>";
    done();
  }
  MS.pending++;
  btn.textContent = msFmt("Generating… ({n})", {
    n: MS.pending
  });
  return {
    done: done,
    fail: fail
  };
}

function msResume(job) {
  var el = msAddPending(job.label);
  var h = msPendingHandlers(el);
  msPollJob(job.job_id, el, h.done, h.fail, Date.now());
}

function msGenerate() {
  msShowErr("");
  var m = msCurModel();
  if (!m) {
    msShowErr("No music models are available right now.");
    return;
  }
  var prompt = document.getElementById("msPrompt").value.trim();
  var lyrics = document.getElementById("msLyrics").value.trim();
  var useLyrics = MS.mode === "lyrics" && !MS.instr && m.lyrics;
  if (!prompt) {
    msShowErr(useLyrics ? "Add a short style description for your lyrics." : "Describe the song you want first.");
    return;
  }
  if (useLyrics && !lyrics) {
    msShowErr("Paste your lyrics, or switch to Describe and let the model write them.");
    return;
  }
  var body = {
    model: m.id,
    prompt: prompt,
    instrumental: MS.instr
  };
  if (useLyrics) body.lyrics = lyrics;
  if (m.suno) {
    var title = document.getElementById("msTitle").value.trim(), style = document.getElementById("msStyle").value.trim();
    var neg = document.getElementById("msNeg").value.trim();
    if (title) body.title = title;
    if (style) body.style = style;
    if (neg) body.negative_tags = neg;
    if (MS.gender) body.vocal_gender = MS.gender;
  }
  if (m.duration && msDurationAllowed() && (m.usd_per_minute || document.getElementById("msDuration").dataset.touched)) body.duration = Number(document.getElementById("msDuration").value);
  var pendingEl = msAddPending(m.label);
  var h = msPendingHandlers(pendingEl), done = h.done, fail = h.fail;
  fetch("/studio/api/music/generate", {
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
    if (!res.ok) {
      pendingEl.remove();
      msRenderEmpty();
      msShowErr(res.d.error && res.d.error.message || "Could not start generation.");
      done();
      return;
    }
    msPollJob(res.d.job_id, pendingEl, done, fail, Date.now());
  }).catch(function() {
    pendingEl.remove();
    msRenderEmpty();
    msShowErr("Network error — try again.");
    done();
  });
}

function msPollJob(jobId, pendingEl, done, fail, startedAt) {
  if (Date.now() - startedAt > 15 * 60 * 1e3) {
    fail("Timed out waiting for the song. Check History in a minute — it may still finish.");
    return;
  }
  setTimeout(function() {
    fetch("/studio/api/music/jobs/" + jobId).then(function(r) {
      return r.json().then(function(d) {
        return {
          ok: r.ok,
          d: d
        };
      });
    }).then(function(res) {
      if (!res.ok) {
        fail("Lost track of this song. Refresh to see if it finished.");
        return;
      }
      if (res.d.status === "running") {
        msPollJob(jobId, pendingEl, done, fail, startedAt);
        return;
      }
      if (res.d.status === "failed") {
        fail(res.d.error || "Generation failed.");
        return;
      }
      var t = res.d.result;
      t.ts = (new Date).toISOString();
      var wrap = document.createElement("div");
      wrap.innerHTML = msTrackHtml(t);
      var el = wrap.firstChild;
      pendingEl.replaceWith(el);
      msWireTrack(el, t);
      msTogglePlay(el);
      done();
    }).catch(function() {
      msPollJob(jobId, pendingEl, done, fail, startedAt);
    });
  }, 3e3);
}

(function() {
  var sel = document.getElementById("msModel");
  if (!sel) return;
  function sync() {
    var o = sel.options[sel.selectedIndex], n = document.getElementById("msHeroName"), s = document.getElementById("msHeroSub"), b = document.getElementById("msModelBlurb");
    if (n) n.textContent = o ? o.textContent.replace(/\s+[—–-]\s+.*$/, "") : "—";
    if (s) s.textContent = b ? b.textContent : "";
    var ch = document.querySelector("#msHero .st-change");
    if (ch) ch.style.display = sel.options.length > 1 ? "" : "none";
  }
  sel.addEventListener("change", sync);
  new MutationObserver(sync).observe(sel, {
    childList: true,
    subtree: true,
    characterData: true
  });
  var bl = document.getElementById("msModelBlurb");
  if (bl) new MutationObserver(sync).observe(bl, {
    childList: true,
    characterData: true,
    subtree: true
  });
  sync();
})();
