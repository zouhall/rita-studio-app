// The Settings page: platform-managed MuAPI status and optional alternative providers.
(function() {
  var select = document.getElementById('provider'), input = document.getElementById('key');
  var status = document.getElementById('keyStatus'), error = document.getElementById('keyError');
  var remove = document.getElementById('keyRemove');
  var platformBox = document.getElementById('platformBox');
  var platformBadge = document.getElementById('platformBadge');
  var platformDesc = document.getElementById('platformDesc');
  var platformBalance = document.getElementById('platformBalance');
  var platformActions = document.getElementById('platformActions');
  var platformUseBtn = document.getElementById('platformUseBtn');
  var byokFields = document.getElementById('byokFields');
  var providers = [], saved = {};
  var next = new URLSearchParams(location.search).get('next') || '';
  if (!/^\/(?![\/\\])/.test(next)) next = '';   // only a path on this app
  document.getElementById('keyWhy').hidden = !next;

  var balanceEl = document.getElementById('keyBalance');
  var hintEl = document.getElementById('providerHint');
  var t = window.ohT || function(s) { return s; };
  var HINTS = {
    muapi: 'Managed by RITA STUDIO at the platform level — powers Nano Banana, Seedream, Midjourney, Kling 3.0, Seedance, Veo 3.1, Sora 2, Suno Music, ElevenLabs, Lip Sync, Face Swap and AI Agent.',
    openrouter: 'Optional personal key for image generation and AI Agent chat via OpenRouter.',
    vercel: 'Optional personal key for image, video and AI Agent chat via Vercel AI Gateway.',
    videorouter: 'Optional personal key for multi-model routing via VideoRouter.'
  };

  function show() {
    var p = providers.filter(function(x) { return x.id === select.value; })[0];
    if (!p) return;
    error.textContent = '';
    if (hintEl) hintEl.textContent = t(HINTS[p.id] || '');
    var isPlatform = !!p.platform_managed;
    if (platformBox) platformBox.hidden = !isPlatform;
    if (byokFields) byokFields.hidden = isPlatform;
    if (input) input.required = !isPlatform;

    if (isPlatform) {
      var configured = !!p.configured;
      if (platformBadge) {
        platformBadge.textContent = configured
          ? t('Platform-managed · Active')
          : t('Platform-managed · Pending server key');
        platformBadge.style.background = configured ? 'rgba(34,197,94,0.14)' : 'rgba(245,158,11,0.15)';
        platformBadge.style.color = configured ? '#4ade80' : '#fbbf24';
        platformBadge.style.borderColor = configured ? 'rgba(34,197,94,0.32)' : 'rgba(245,158,11,0.35)';
      }
      if (platformDesc) {
        platformDesc.textContent = configured
          ? t('MuAPI is connected at the platform level. All studios and models are ready to use with no personal API key required.')
          : t('MuAPI is configured at the platform level via the server environment variable MUAPI_API_KEY. No personal browser key is needed here.');
      }
      if (platformActions) platformActions.hidden = (saved.current === p.id);
      return;
    }

    input.placeholder = p.placeholder || p.name + ' API key';
    document.getElementById('keyGet').href = p.key_url;
  }

  function loadBalance() {
    if (balanceEl) balanceEl.textContent = '';
    if (platformBalance) platformBalance.textContent = '';
    fetch('/studio/api/providers/balance').then(function(r) { return r.json(); }).then(function(b) {
      if (!b || b.balance_hidden || !b.supported || !b.has_key || b.balance === null || b.balance === undefined) return;
      var n = Number(b.balance);
      var text = isFinite(n) ? ('Balance: $' + n.toFixed(2)) : ('Balance: ' + b.balance);
      if (b.platform_managed && platformBalance) platformBalance.textContent = text;
      else if (balanceEl) balanceEl.textContent = text + '.';
    }).catch(function() {});
  }

  function load() {
    fetch('/studio/api/providers').then(function(r) { return r.json(); }).then(function(d) {
      providers = d.providers;
      saved = d;
      select.innerHTML = '';
      providers.forEach(function(p) {
        var label = p.platform_managed ? (p.name + ' (Platform)') : p.name;
        select.add(new Option(label, p.id, false, p.id === d.current));
      });
      document.getElementById('providerRow').hidden = providers.length < 2;
      show();
      if (!d.platform_managed) {
        status.textContent = !d.has_key ? t('No key yet.')
          : d.from_env ? (t('A key is set by an environment variable') + (d.key_hint ? ' (…' + d.key_hint + ').' : '.'))
          : (t('A key is saved in this browser') + (d.key_hint ? ' (…' + d.key_hint + ').' : '.'));
        remove.hidden = !d.has_key || d.from_env;
      } else {
        status.textContent = '';
        remove.hidden = true;
      }
      if (d.has_key) loadBalance();
      else {
        if (balanceEl) balanceEl.textContent = '';
        if (platformBalance) platformBalance.textContent = '';
      }
    });
  }

  select.onchange = show;

  if (platformUseBtn) {
    platformUseBtn.onclick = function() {
      error.textContent = '';
      fetch('/studio/api/provider', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({provider: select.value})
      })
        .then(function(r) { return r.json().then(function(d) { return {ok: r.ok, d: d}; }); })
        .then(function(res) {
          if (!res.ok) { error.textContent = (res.d.error && res.d.error.message) || t('Could not switch provider.'); return; }
          if (next) { location.replace(next); return; }
          load();
        })
        .catch(function() { error.textContent = t('The app is not responding.'); });
    };
  }

  remove.onclick = function() {
    fetch('/studio/api/key', {method: 'DELETE'}).then(load);
  };

  document.getElementById('keyForm').addEventListener('submit', function(event) {
    event.preventDefault();
    var p = providers.filter(function(x) { return x.id === select.value; })[0];
    if (p && p.platform_managed) {
      if (platformUseBtn) platformUseBtn.click();
      return;
    }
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
      .catch(function() { error.textContent = t('The app is not responding.'); });
  });
  load();
})();
