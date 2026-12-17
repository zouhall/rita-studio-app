// The create page: which tabs it has and what differs from the hosted studio.
// Loaded after the studio scripts and before boot.js.

// Lip sync: there are no bundled sample photos, so the photo strip shows your own uploads.
PLS.photoTab = 'mine';

// Face swap lives on the create page here (the website has it under More Tools).
_EXTRA_VIEWS.push('stFaceSwapView');
_TOOL_VIEW_ID.faceswap = 'stFaceSwapView';
_TOOL_INIT.faceswap = function() {
  llmrNavKind('video');
  stLoadToolGallery('stFaceSwapView');
  fswInit();
};
ST_TOOL_GALLERY.stFaceSwapView = ['fswGallery', 'face_swap'];

// Saved Elements: /js/elements.js (deferred) replaces these. Until it loads, the composer sees an empty library.
window.stElementsStale = window.stElementsStale || function() { return false; };
window.stLoadElements = window.stLoadElements || function(done) { if (done) done(); };

// Assets > Voices: the voices you cloned.
function stLoadVoices(done) {
  fetch('/studio/api/voices').then(function(r) { return r.json(); }).then(function(d) {
    ST.voices = d.voices || [];
    if (done) done();
  }).catch(function() {});
}

function renderVoicesGallery() {
  var list = document.getElementById('voicesGallery');
  list.innerHTML = '';
  document.getElementById('assetsVoicesEmpty').style.display = ST.voices.length ? 'none' : 'block';
  ST.voices.forEach(function(voice) {
    var row = document.createElement('div');
    row.className = 'oh-voice';
    var name = document.createElement('b');
    name.textContent = voice.name;
    var sample = document.createElement('audio');
    sample.controls = true;
    sample.preload = 'none';
    sample.src = voice.sample_url;
    var remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'btn btn-sm';
    remove.textContent = 'Delete';
    remove.onclick = function() {
      stConfirm('Delete the voice “' + voice.name + '”?', function() {
        fetch('/studio/api/voices/' + voice.id, {method: 'DELETE'}).then(function() { stLoadVoices(renderVoicesGallery); });
      });
    };
    row.append(name, sample, remove);
    list.appendChild(row);
  });
}
window.elAddHistoryImage = window.elAddHistoryImage || function() {};
window.stOpenElementPicker = window.stOpenElementPicker || function() {};

function llmrNavKind(kind) {
  ['image', 'video', 'audio'].forEach(function(k) {
    var link = document.querySelector('.vn-item[data-kind="' + k + '"]');
    if (link) link.classList.toggle('active', k === kind || (k === 'audio' && kind === 'voicestudio'));
  });
  document.getElementById('ohAssets').classList.toggle('active', kind === 'elements');
}

// A new generation shows in History, so switch the right panel to it.
var ohPrepend = prependGalleryItem;
prependGalleryItem = function(item) {
  stSetRTab('history');
  ohPrepend(item);
};

// A new voiceover or song shows in History, like a new picture does.
var ohSpeak = vstGenerate;
vstGenerate = function() {
  vstSetRTab('history');
  ohSpeak();
};
var ohAddPending = msAddPending;
msAddPending = function(label) {
  vstRTabOf('vstMusicPane', 'history');
  return ohAddPending(label);
};

// Converted recordings are kept in your library: list the latest ones again after a reload.
fetch('/studio/api/voice-changer/history').then(function(r) { return r.json(); }).then(function(d) {
  var items = (d.items || []).reverse();   // oldest first, because each one is added on top
  return Promise.all(items.map(function(item) {
    return fetch(item.url).then(function(r) { return r.ok ? r.blob() : null; });
  })).then(function(blobs) {
    blobs.forEach(function(blob, i) {
      if (!blob) return;
      var cost = items[i].cost_usd == null ? '' : '$' + items[i].cost_usd.toFixed(4);
      vcAddResult(blob, items[i].voice, cost, 'mp3');
    });
  });
}).catch(function() {});
