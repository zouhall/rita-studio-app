// The Settings page: platform-managed RITA Engine status.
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
    rita: 'Managed by RITA STUDIO at the platform level — powers Image, Video, Audio, Music, Voice, Lip Sync, Face Swap, 3D, Layers, and AI Agent.'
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
          ? t('RITA Engine is connected at the platform level. All studios and models are ready to use with no personal API key required.')
          : t('RITA Engine is configured at the platform level by the server administrator. No personal browser key is needed here.');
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

  var quotaCard = document.getElementById('quotaCard');
  var quotaSummary = document.getElementById('quotaSummary');
  var quotaBar = document.getElementById('quotaBar');
  var quotaMeta = document.getElementById('quotaMeta');
  var accessCard = document.getElementById('accessCard');
  var accessBadge = document.getElementById('accessBadge');
  var accessInputRow = document.getElementById('accessInputRow');
  var accessCodeInput = document.getElementById('accessCodeInput');
  var accessError = document.getElementById('accessError');

  function renderQuota(q) {
    if (!q) return;
    if (quotaCard) {
      var showQuota = !!(q.enabled && (q.daily_limit_usd || q.rpm_limit));
      quotaCard.hidden = !showQuota;
      if (showQuota) {
        var used = Number(q.used_today_usd || 0);
        var limit = Number(q.daily_limit_usd || 0);
        if (limit > 0) {
          var pct = Math.min(100, Math.max(0, (used / limit) * 100));
          quotaSummary.textContent = '$' + used.toFixed(2) + ' / $' + limit.toFixed(2);
          quotaBar.style.width = pct.toFixed(1) + '%';
          quotaMeta.textContent = (q.requests_today || 0) + ' ' + t('generations today')
            + (q.rpm_limit ? (' · ' + q.rpm_limit + '/min ' + t('burst limit')) : '')
            + ' · ' + t('Resets at 00:00 UTC.');
        } else {
          quotaSummary.textContent = '$' + used.toFixed(2) + ' ' + t('today');
          quotaBar.style.width = '0%';
          quotaMeta.textContent = (q.requests_today || 0) + ' ' + t('generations today')
            + (q.rpm_limit ? (' · ' + q.rpm_limit + '/min ' + t('burst limit')) : '');
        }
      }
    }
    if (accessCard) {
      accessCard.hidden = !q.access_required;
      if (q.access_required) {
        var ok = !!q.access_granted;
        if (accessBadge) {
          accessBadge.textContent = ok ? t('Unlocked') : t('Required');
          accessBadge.style.background = ok ? 'rgba(34,197,94,0.14)' : 'rgba(245,158,11,0.15)';
          accessBadge.style.color = ok ? '#4ade80' : '#fbbf24';
          accessBadge.style.border = ok ? '1px solid rgba(34,197,94,0.32)' : '1px solid rgba(245,158,11,0.35)';
        }
        if (accessInputRow) accessInputRow.hidden = ok;
      }
    }
  }

  function loadQuota() {
    fetch('/studio/api/quota').then(function(r) { return r.json(); }).then(renderQuota).catch(function() {});
  }

  if (accessCard) {
    accessCard.addEventListener('submit', function(event) {
      event.preventDefault();
      if (accessError) accessError.textContent = '';
      var code = (accessCodeInput && accessCodeInput.value || '').trim();
      if (!code) {
        if (accessError) accessError.textContent = t('Enter your access code.');
        return;
      }
      fetch('/studio/api/access', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({code: code})
      })
        .then(function(r) { return r.json().then(function(d) { return {ok: r.ok, d: d}; }); })
        .then(function(res) {
          if (!res.ok) {
            if (accessError) accessError.textContent = (res.d.error && res.d.error.message) || t('Invalid access code.');
            return;
          }
          if (accessCodeInput) accessCodeInput.value = '';
          if (res.d && res.d.quota) renderQuota(res.d.quota);
          if (next) location.replace(next);
        })
        .catch(function() { if (accessError) accessError.textContent = t('The app is not responding.'); });
    });
  }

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

  // ── Account, Personal API Keys & Remote MCP ───────────────────────────────────────────
  var accountSummary = document.getElementById('accountSummary');
  var accountRoleBadge = document.getElementById('accountRoleBadge');
  var accountActions = document.getElementById('accountActions');
  var pwForm = document.getElementById('pwForm');
  var pwMsg = document.getElementById('pwMsg');
  var apiKeysCard = document.getElementById('apiKeysCard');
  var apiKeysList = document.getElementById('apiKeysList');
  var createKeyForm = document.getElementById('createKeyForm');
  var newKeyName = document.getElementById('newKeyName');
  var newKeyReveal = document.getElementById('newKeyReveal');
  var newKeySecret = document.getElementById('newKeySecret');
  var copyNewKeyBtn = document.getElementById('copyNewKeyBtn');
  var mcpSnippet = document.getElementById('mcpSnippet');
  var copyMcpCmdBtn = document.getElementById('copyMcpCmdBtn');
  var keysError = document.getElementById('keysError');
  var latestSecretKey = 'YOUR_RITA_SK_KEY';

  function escHtml(s) {
    return String(s || '').replace(/[&<>"']/g, function(c) {
      return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];
    });
  }

  function renderMcpSnippet() {
    if (!mcpSnippet) return;
    var endpoint = location.origin + '/mcp';
    mcpSnippet.textContent =
      'claude mcp add --transport http rita-studio ' + endpoint +
      ' \\\n  --header "Authorization: Bearer ' + latestSecretKey + '"';
  }

  function loadKeys() {
    if (!apiKeysList) return;
    fetch('/api/auth/keys').then(function(r) { return r.ok ? r.json() : null; }).then(function(d) {
      if (!d || !Array.isArray(d.keys)) return;
      var active = d.keys.filter(function(k) { return !k.revoked_at; });
      if (!active.length) {
        apiKeysList.innerHTML = '<div style="font-size:12.5px;color:var(--text-muted)">No active API keys yet.</div>';
        return;
      }
      apiKeysList.innerHTML = active.map(function(k) {
        return '<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:9px 12px;border-radius:10px;border:1px solid var(--border);background:var(--surface-2,rgba(255,255,255,.03))">' +
          '<div><strong style="font-size:13px">' + escHtml(k.name) + '</strong> <code style="font-size:12px;opacity:.8">' + escHtml(k.prefix) + '…</code>' +
          '<div style="font-size:11.5px;color:var(--text-muted)">Created ' + escHtml((k.created_at || '').slice(0, 10)) +
          (k.last_used_at ? ' · Last used ' + escHtml(k.last_used_at.slice(0, 10)) : '') + '</div></div>' +
          '<button type="button" class="btn btn-sm" data-revoke-key="' + k.id + '">Revoke</button></div>';
      }).join('');
      Array.prototype.forEach.call(apiKeysList.querySelectorAll('[data-revoke-key]'), function(b) {
        b.onclick = function() {
          fetch('/api/auth/keys/' + b.getAttribute('data-revoke-key'), {method: 'DELETE'}).then(loadKeys);
        };
      });
    }).catch(function() {});
  }

  function loadAccount() {
    if (!accountSummary) return;
    fetch('/api/auth/me').then(function(r) { return r.ok ? r.json() : null; }).then(function(d) {
      if (!d) return;
      if (d.authenticated && d.user) {
        var u = d.user;
        accountSummary.textContent = 'Signed in as ' + (u.name || u.email) + ' (' + u.email + ').';
        if (accountRoleBadge) {
          accountRoleBadge.hidden = false;
          accountRoleBadge.textContent = (u.role || 'user').toUpperCase();
        }
        if (accountActions) {
          accountActions.innerHTML =
            (u.role === 'admin' ? '<a class="btn btn-accent" href="/admin" style="text-decoration:none">Open Admin Console</a>' : '') +
            '<button type="button" class="btn" id="togglePwBtn">Change password</button>' +
            '<button type="button" class="btn" id="settingsLogoutBtn">Sign out</button>';
          var tp = document.getElementById('togglePwBtn');
          if (tp && pwForm) tp.onclick = function() { pwForm.hidden = !pwForm.hidden; };
          var lo = document.getElementById('settingsLogoutBtn');
          if (lo) lo.onclick = function() {
            fetch('/api/auth/logout', {method: 'POST'}).then(function() { location.href = '/login'; });
          };
        }
        if (apiKeysCard) apiKeysCard.hidden = false;
        renderMcpSnippet();
        loadKeys();
      } else {
        accountSummary.textContent = 'Sign in to sync your library, manage personal API keys, and connect Remote MCP.';
        if (accountActions) {
          accountActions.innerHTML = '<a class="btn btn-accent" href="/login?next=/settings" style="text-decoration:none">Sign in / Create account</a>';
        }
        if (apiKeysCard) apiKeysCard.hidden = true;
      }
    }).catch(function() {});
  }

  if (pwForm) {
    pwForm.addEventListener('submit', function(ev) {
      ev.preventDefault();
      if (pwMsg) pwMsg.textContent = '';
      fetch('/api/auth/password', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          current_password: document.getElementById('curPw').value,
          new_password: document.getElementById('newPw').value
        })
      }).then(function(r) { return r.json().then(function(d) { return {ok: r.ok, d: d}; }); }).then(function(res) {
        if (!res.ok) {
          if (pwMsg) pwMsg.textContent = (res.d.error && res.d.error.message) || 'Could not update password.';
          return;
        }
        pwForm.reset();
        pwForm.hidden = true;
        if (pwMsg) pwMsg.textContent = '';
      });
    });
  }

  if (createKeyForm) {
    createKeyForm.addEventListener('submit', function(ev) {
      ev.preventDefault();
      if (keysError) keysError.textContent = '';
      fetch('/api/auth/keys', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name: (newKeyName && newKeyName.value.trim()) || 'MCP & API Key'})
      }).then(function(r) { return r.json().then(function(d) { return {ok: r.ok, d: d}; }); }).then(function(res) {
        if (!res.ok) {
          if (keysError) keysError.textContent = (res.d.error && res.d.error.message) || 'Could not create key.';
          return;
        }
        if (newKeyName) newKeyName.value = '';
        if (res.d && res.d.key) {
          latestSecretKey = res.d.key;
          if (newKeySecret) newKeySecret.textContent = res.d.key;
          if (newKeyReveal) newKeyReveal.hidden = false;
          renderMcpSnippet();
        }
        loadKeys();
      });
    });
  }

  if (copyNewKeyBtn && newKeySecret) {
    copyNewKeyBtn.onclick = function() {
      navigator.clipboard && navigator.clipboard.writeText(newKeySecret.textContent).then(function() {
        copyNewKeyBtn.textContent = 'Copied';
        setTimeout(function() { copyNewKeyBtn.textContent = 'Copy'; }, 1500);
      });
    };
  }
  if (copyMcpCmdBtn && mcpSnippet) {
    copyMcpCmdBtn.onclick = function() {
      navigator.clipboard && navigator.clipboard.writeText(mcpSnippet.textContent).then(function() {
        copyMcpCmdBtn.textContent = 'Copied';
        setTimeout(function() { copyMcpCmdBtn.textContent = 'Copy Claude Code cmd'; }, 1500);
      });
    };
  }

  load();
  loadQuota();
  loadAccount();
})();

