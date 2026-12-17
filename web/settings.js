// The Settings page: your API provider and key.
(function() {
  var select = document.getElementById('provider'), input = document.getElementById('key');
  var status = document.getElementById('keyStatus'), error = document.getElementById('keyError');
  var remove = document.getElementById('keyRemove');
  var providers = [], saved = {};
  var next = new URLSearchParams(location.search).get('next') || '';
  if (!/^\/(?![\/\\])/.test(next)) next = '';   // only a path on this app
  document.getElementById('keyWhy').hidden = !next;

  var balanceEl = document.getElementById('keyBalance');
  var hintEl = document.getElementById('providerHint');
  var HINTS = {
    muapi: 'Recommended — one MuAPI key powers Nano Banana, Seedream, Midjourney, Kling 3.0, Seedance, Veo 3.1, Sora 2, Suno Music, ElevenLabs, Lip Sync, Face Swap and AI Agent.',
    openrouter: 'Image generation and AI Agent chat via OpenRouter.',
    vercel: 'Image, video and AI Agent chat via Vercel AI Gateway.',
    videorouter: 'Multi-model routing via VideoRouter.'
  };

  function show() {
    var p = providers.filter(function(x) { return x.id === select.value; })[0];
    if (!p) return;
    input.placeholder = p.placeholder || p.name + ' API key';
    document.getElementById('keyGet').href = p.key_url;
    if (hintEl) hintEl.textContent = HINTS[p.id] || '';
  }

  function loadBalance() {
    if (!balanceEl) return;
    balanceEl.textContent = '';
    fetch('/studio/api/providers/balance').then(function(r) { return r.json(); }).then(function(b) {
      if (b && b.supported && b.has_key && b.balance !== null && b.balance !== undefined) {
        var n = Number(b.balance);
        balanceEl.textContent = isFinite(n) ? ('Balance: $' + n.toFixed(2) + '.') : ('Balance: ' + b.balance + '.');
      }
    }).catch(function() {});
  }

  function load() {
    fetch('/studio/api/providers').then(function(r) { return r.json(); }).then(function(d) {
      providers = d.providers;
      saved = d;
      select.innerHTML = '';
      providers.forEach(function(p) { select.add(new Option(p.name, p.id, false, p.id === d.current)); });
      document.getElementById('providerRow').hidden = providers.length < 2;
      show();
      status.textContent = !d.has_key ? 'No key yet.' : d.from_env ? 'A key is set by an environment variable (ends in '
        + d.key_hint + ').' : 'A key is saved in this browser (ends in ' + d.key_hint + ').';
      remove.hidden = !d.has_key || d.from_env;
      if (d.has_key) loadBalance();
      else if (balanceEl) balanceEl.textContent = '';
    });
  }

  select.onchange = show;
  remove.onclick = function() {
    fetch('/studio/api/key', {method: 'DELETE'}).then(load);
  };
  document.getElementById('keyForm').addEventListener('submit', function(event) {
    event.preventDefault();
    error.textContent = '';
    fetch('/studio/api/key', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({provider: select.value, key: input.value})})
      .then(function(r) { return r.json().then(function(d) { return {ok: r.ok, d: d}; }); })
      .then(function(res) {
        if (!res.ok) { error.textContent = res.d.error.message; return; }
        if (next) { location.replace(next); return; }
        input.value = '';
        load();
      })
      .catch(function() { error.textContent = 'The app is not responding.'; });
  });
  load();
})();
