// The top bar, side rail and menus every page shares.

function llmrToggleStudios(event) {
  if (event) event.stopPropagation();
  var panel = document.getElementById('studiosPanel'), shade = document.getElementById('studiosOv');
  var button = document.getElementById('nav-studios');
  var open = panel.style.display === 'none';
  panel.style.display = open ? 'block' : 'none';
  shade.classList.toggle('open', open);
  button.classList.toggle('open', open);
  button.setAttribute('aria-expanded', open ? 'true' : 'false');
  if (open) {
    var box = button.getBoundingClientRect();
    panel.style.left = Math.max(12, Math.min(box.left - 8, window.innerWidth - panel.offsetWidth - 12)) + 'px';
    panel.style.top = (box.bottom + 8) + 'px';
  }
}

document.addEventListener('keydown', function(event) {
  if (event.key === 'Escape' && document.getElementById('studiosPanel').style.display !== 'none') {
    llmrToggleStudios();
    document.getElementById('nav-studios').focus();
  }
});

// Reuse the desktop destinations so the two navigation layouts stay in sync.
(function() {
  var toggle = document.getElementById('ritaMobMenuBtn');
  var drawer = document.getElementById('ritaMobMenu');
  var studios = document.getElementById('nav-studios');
  var mobile = window.matchMedia('(max-width: 980px)');
  function setOpen(open) {
    drawer.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
  }
  var gallery = document.createElement('button');
  gallery.type = 'button';
  gallery.textContent = studios.textContent;
  gallery.setAttribute('aria-controls', 'studiosPanel');
  gallery.onclick = function() {
    setOpen(false);
    llmrToggleStudios();
    document.querySelector('#studiosPanel a').focus();
  };
  drawer.appendChild(gallery);
  ['#nav-cli', '#nav-docs', '#ohAssets', '#ohMenu a[href="/settings"]', '.rita-site-link'].forEach(function(selector) {
    var source = document.querySelector(selector);
    var link = document.createElement('a');
    link.href = source.href;
    link.textContent = source.textContent.trim();
    if (source.target) {
      link.target = source.target;
      link.rel = 'noopener';
    }
    drawer.appendChild(link);
  });
  toggle.onclick = function() {
    if (studios.getAttribute('aria-expanded') === 'true') llmrToggleStudios();
    setOpen(drawer.hidden);
  };
  document.addEventListener('click', function(event) {
    if (!drawer.hidden && !toggle.contains(event.target) && !drawer.contains(event.target)) setOpen(false);
  }, true);
  document.addEventListener('keydown', function(event) {
    if (event.key === 'Escape' && !drawer.hidden) {
      setOpen(false);
      toggle.focus();
    }
  });
  document.addEventListener('focusin', function(event) {
    if (!drawer.hidden && !drawer.contains(event.target) && event.target !== toggle) setOpen(false);
  });
  mobile.addEventListener('change', function() { setOpen(false); });
})();

// Image / Video / Audio switch in place on the create page; elsewhere they are ordinary links.
function ohGo(event, kind) {
  if (location.pathname !== '/studio' || typeof stSetKind !== 'function' || event.metaKey || event.ctrlKey) return;
  event.preventDefault();
  history.pushState({}, '', '/studio?kind=' + kind);
  stSetKind(kind === 'audio' ? 'voicestudio' : kind);
}

function ohToggleTheme() {
  var next = document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
  document.documentElement.setAttribute('data-theme', next);
  try { localStorage.setItem('llmr-theme', next); } catch (e) {}
}

// The account menu: #ohMenuBtn[aria-expanded] always mirrors #ohMenu.open.
function ohSetMenu(open) {
  var menu = document.getElementById('ohMenu'), button = document.getElementById('ohMenuBtn');
  if (!menu) return;
  menu.classList.toggle('open', open);
  if (button) button.setAttribute('aria-expanded', open ? 'true' : 'false');
}

function ohToggleMenu(event) {
  event.stopPropagation();
  ohSetMenu(!document.getElementById('ohMenu').classList.contains('open'));
}

document.addEventListener('click', function(event) {
  var menu = document.getElementById('ohMenu');
  if (menu && menu.classList.contains('open') && !menu.contains(event.target)) ohSetMenu(false);
});

document.addEventListener('keydown', function(event) {
  var menu = document.getElementById('ohMenu');
  if (event.key !== 'Escape' || !menu || !menu.classList.contains('open')) return;
  ohSetMenu(false);
  var button = document.getElementById('ohMenuBtn');
  if (button) button.focus();
});

// Trying to generate without a key asks for it right there, then does what you clicked.
(function() {
  var plainFetch = window.fetch.bind(window);
  var asking = null;   // the open question: settles to true once a key is saved, false when it is closed

  function ask() {
    if (asking) return asking;
    asking = new Promise(function(resolve) {
      plainFetch('/studio/api/providers').then(function(r) { return r.json(); }).then(function(d) {
        if (d.has_key) return resolve(true);
        if (d.platform_managed) return resolve(false);
        var provider = d.providers.filter(function(p) { return p.id === d.current; })[0] || d.providers[0];
        var trigger = document.activeElement;   // focus goes back here when the dialog closes
        var overlay = document.createElement('div');
        overlay.className = 'oh-key';
        overlay.innerHTML = '<div class="oh-key-card" role="dialog" aria-modal="true" aria-labelledby="ohKeyTitle">'
          + '<div class="oh-key-icon"><svg aria-hidden="true" width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
          + 'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="15" r="4"/>'
          + '<path d="M10.8 12.2 20 3M16 7l3 3M14 9l2 2"/></svg></div>'
          + '<h2 id="ohKeyTitle">Add an API key</h2><p></p>'
          + '<form><label for="ohKeyInput">API key</label>'
          + '<input id="ohKeyInput" type="password" autocomplete="off" spellcheck="false">'
          + '<div class="oh-key-error" role="alert"></div>'
          + '<button type="submit">Save and continue</button></form>'
          + '<span class="oh-key-get"><a target="_blank" rel="noopener">Get a key</a></span></div>';
        var input = overlay.querySelector('input'), error = overlay.querySelector('.oh-key-error');
        var button = overlay.querySelector('button');
        overlay.querySelector('p').textContent = 'Enter your ' + provider.name + ' API key.';
        input.placeholder = provider.placeholder || 'Paste your API key here...';
        var link = overlay.querySelector('.oh-key-get a');
        link.href = provider.key_url;
        var card = overlay.querySelector('.oh-key-card');

        function close(saved) {
          document.removeEventListener('keydown', onKey, true);
          overlay.remove();
          if (trigger && trigger.focus && document.contains(trigger)) trigger.focus();
          resolve(saved);
        }
        // Escape closes; Tab and Shift+Tab stay inside the card
        function onKey(event) {
          if (event.key === 'Escape') return close(false);
          if (event.key !== 'Tab') return;
          var stops = [].filter.call(card.querySelectorAll('a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])'),
            function(el) { return !el.disabled && el.offsetParent !== null; });
          if (!stops.length) return;
          var first = stops[0], last = stops[stops.length - 1];
          if (!card.contains(document.activeElement)) { event.preventDefault(); first.focus(); }
          else if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
          else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
        }
        document.addEventListener('keydown', onKey, true);
        overlay.addEventListener('mousedown', function(event) { if (event.target === overlay) close(false); });
        overlay.querySelector('form').addEventListener('submit', function(event) {
          event.preventDefault();
          error.textContent = '';
          button.disabled = true;
          plainFetch('/studio/api/key', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({provider: provider.id, key: input.value})})
            .then(function(r) { return r.json().then(function(body) { return {ok: r.ok, body: body}; }); })
            .then(function(res) {
              if (res.ok) return close(true);
              error.textContent = res.body.error && res.body.error.message || 'That key was not accepted.';
              button.disabled = false;
            })
            .catch(function() { error.textContent = 'The app is not responding.'; button.disabled = false; });
        });
        document.body.appendChild(overlay);
        input.focus();
      }, function() { resolve(false); });
    }).then(function(saved) { asking = null; return saved; });
    return asking;
  }
  window.ohAskKey = ask;

  window.fetch = function() {
    var args = arguments;
    return plainFetch.apply(null, args).then(function(response) {
      if (response.status !== 401) return response;
      return response.clone().json().then(function(d) {
        if (!d.error || d.error.code !== 'api_key_required') return response;
        // once the key is saved, the click that needed it goes through; closing the box shows the usual error
        return ask().then(function(saved) { return saved ? plainFetch.apply(null, args) : response; });
      }, function() { return response; });
    });
  };
  // the live voice changer is a WebSocket; it closes with 4401 when there is no key
  window.WebSocket = class extends window.WebSocket {
    constructor(url, protocols) {
      super(url, protocols);
      this.addEventListener('close', function(event) { if (event.code === 4401) ask(); });
    }
  };
})();

function ohNeedKeyIfNone() { window.ohAskKey(); }

(function() {
  var page = document.body.getAttribute('data-page');
  if (!page || page === 'settings') return;
  var link = page === 'agent' ? document.querySelector('.vn-item[data-page="agent"]') : page === 'mcp-cli' ? document.getElementById('nav-cli') : document.getElementById('nav-studios');
  if (link) link.classList.add('active');
})();
