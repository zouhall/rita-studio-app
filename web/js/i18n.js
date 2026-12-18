/* Languages: English, French, and Russian. The pages are written in English; in French or Russian this swaps each piece
   of English text for its translation in /js/i18n-fr.js or /js/i18n-ru.js. Text that has no entry stays English, so a
   screen can be translated a piece at a time. An entry may hold {0}, {1}… for the parts that change ("Step {0} of {1}…").
   Picked with the EN / FR / RU switch in the top bar or the menu, or with ?lang=fr / ?lang=ru / ?lang=en in the address,
   and remembered in this browser. */
(function() {
  var KEY = "oh_lang";
  var NAMES = { en: "English", fr: "Français", ru: "Русский" };

  function stored() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function store(code) { try { localStorage.setItem(KEY, code); } catch (e) {} }
  function queryLang() {
    var m = /[?&]lang=([^&#]*)/.exec(location.search);
    return m ? decodeURIComponent(m[1]).toLowerCase() : null;
  }

  var asked = queryLang();
  var lang = NAMES[asked] ? asked : stored() || "en";
  if (NAMES[asked]) store(asked);
  if (!NAMES[lang]) lang = "en";
  document.documentElement.lang = lang;
  window.ohLang = lang;

  // ohPlural(5, { one: "{0} element", other: "{0} elements" }) -> "5 elements"; in Russian
  // ohPlural(5, { one: "{0} элемент", few: "{0} элемента", many: "{0} элементов" }) -> "5 элементов".
  // Arrays are short for the same: [one, few, many] (Russian) or [one, other] (English). A form without {0}
  // gets the number in front ("5 элементов" from "элементов"). The rules come from Intl.PluralRules for the page language.
  var pluralRules = {};
  function pluralCategory(n, code) {
    try {
      if (!pluralRules[code]) pluralRules[code] = new Intl.PluralRules(code);
      return pluralRules[code].select(n);
    } catch (e) {                                    // no Intl: the Russian and English rules by hand
      var abs = Math.abs(n);
      if (code !== "ru") return abs === 1 ? "one" : "other";
      if (abs % 1 !== 0) return "other";
      var m10 = abs % 10, m100 = abs % 100;
      if (m10 === 1 && m100 !== 11) return "one";
      if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return "few";
      return "many";
    }
  }
  window.ohPlural = function(count, forms, code) {
    var n = Number(count);
    if (!isFinite(n)) n = 0;
    code = code || window.ohLang || "en";
    if (Array.isArray(forms)) {
      forms = forms.length >= 3 ? { one: forms[0], few: forms[1], many: forms[2], other: forms[3] || forms[2] }
        : { one: forms[0], other: forms[1] === undefined ? forms[0] : forms[1] };
    }
    forms = forms || {};
    var cat = pluralCategory(n, code);
    var form = forms[cat];
    if (form === undefined) form = forms.other !== undefined ? forms.other : forms.many !== undefined ? forms.many : forms.one;
    if (form === undefined || form === null) return String(n);
    var shown;
    try { shown = n.toLocaleString(code); } catch (e) { shown = String(n); }
    form = String(form);
    return /\{(0|n|count)\}/.test(form) ? form.replace(/\{(0|n|count)\}/g, shown) : shown + " " + form;
  };
  window.ohPlural.category = function(count, code) { return pluralCategory(Number(count) || 0, code || window.ohLang || "en"); };

  window.ohSetLang = function(code) {
    if (!NAMES[code]) return;
    var stale = queryLang();
    if (code === window.ohLang && !(stale && stale !== code)) return;      // the active segment: nothing to do
    store(code);
    if (stale !== null) {                       // ?lang= in the address would win over the choice on reload: drop it
      var url = new URL(location.href);
      url.searchParams.delete("lang");
      location.replace(url.href);
    } else location.reload();
  };

  function onReady(fn) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", fn);
    else fn();
  }

  // The table is a script next to this one. Its src is the absolute URL the browser resolved, so the table loads from
  // the same folder on any route (/studio/agent/123, /faceless-studio/1…). Written into the page so it runs before the
  // page does; if this script was loaded late, it is added the normal way and the page is translated when it arrives.
  if (lang !== "en") {
    var me = document.currentScript;
    if (!me) {
      var all = document.getElementsByTagName("script");
      for (var i = all.length - 1; i >= 0 && !me; i--) if (/\/i18n\.js(\?.*)?$/.test(all[i].src)) me = all[i];
    }
    var src = me ? me.src.replace(/i18n\.js(\?.*)?$/, "i18n-" + lang + ".js") : "/js/i18n-" + lang + ".js";
    window.ohI18nStart = start;
    if (document.readyState === "loading" && me && !me.async && !me.defer) {
      document.write('<script src="' + src + '"><\/script><script>window.ohI18nStart()<\/script>');
    } else {
      var s = document.createElement("script");
      s.src = src;
      s.onload = s.onerror = start;
      (document.head || document.documentElement).appendChild(s);
    }
  } else start();

  function start() {
  if (start.done) return;
  start.done = true;
  var table = lang === "en" ? null : (window.OH_I18N || {})[lang];
  if (!table) lang = "en";
  window.ohLang = lang;
  document.documentElement.lang = lang;

  var exact = {}, patterns = [];
  function squash(s) { return String(s).replace(/\s+/g, " ").trim(); }
  if (table) {
    Object.keys(table).forEach(function(k) {
      if (/\{\d+\}/.test(k)) {
        var rx = squash(k).split(/\{\d+\}/).map(function(p) { return p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }).join("(.+?)");
        patterns.push({ rx: new RegExp("^" + rx + "$", "s"), to: table[k] });
      } else exact[squash(k)] = table[k];
    });
  }

  function translate(text) {
    if (!table || !text) return text;
    var core = squash(text);
    if (!core || !/[A-Za-z]{2}/.test(core)) return text;
    var out = exact[core];
    if (out === undefined) {
      for (var i = 0; i < patterns.length && out === undefined; i++) {
        var m = patterns[i].rx.exec(core);
        if (m) out = patterns[i].to.replace(/\{(\d+)\}/g, function(_, n) { return translate(m[+n + 1]); });
      }
    }
    if (out === undefined) return text;
    return text.match(/^\s*/)[0] + out + text.match(/\s*$/)[0];
  }
  window.ohT = translate;

  var ATTRS = ["placeholder", "title", "aria-label", "alt", "data-tip", "data-label", "data-placeholder"];
  var SKIP = /^(SCRIPT|STYLE|TEXTAREA|CODE|PRE)$/;
  function skipped(node) {
    for (var n = node.parentNode; n && n.nodeType === 1; n = n.parentNode)
      if (SKIP.test(n.tagName) || n.isContentEditable || n.hasAttribute("data-no-i18n")) return true;
    return false;
  }
  function fixElement(el) {
    if (el.closest && el.closest("[data-no-i18n]")) return;      // left as written, labels and all
    ATTRS.forEach(function(a) {
      var v = el.getAttribute && el.getAttribute(a);
      if (v) { var t = translate(v); if (t !== v) el.setAttribute(a, t); }
    });
  }
  function fix(node) {
    if (!table || !node) return;
    if (node.nodeType === 3) {
      if (!skipped(node)) { var t = translate(node.nodeValue); if (t !== node.nodeValue) node.nodeValue = t; }
      return;
    }
    if (node.nodeType !== 1) return;
    fixElement(node);                         // a textarea's placeholder is shown; only its text is left alone
    if (SKIP.test(node.tagName)) return;
    var walker = document.createTreeWalker(node, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, null);
    for (var n = walker.nextNode(); n; n = walker.nextNode()) {
      if (n.nodeType === 3) fix(n); else fixElement(n);
    }
  }

  if (table) {
    ["alert", "confirm", "prompt"].forEach(function(name) {
      var original = window[name];
      window[name] = function(message) { var args = [].slice.call(arguments); args[0] = translate(String(message)); return original.apply(window, args); };
    });
    new MutationObserver(function(list) {
      list.forEach(function(m) {
        if (m.type === "childList") m.addedNodes.forEach(fix);
        else if (m.type === "characterData") fix(m.target);
        else if (m.type === "attributes") fixElement(m.target);
      });
    }).observe(document, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }

  onReady(function() {
    if (table) { document.title = translate(document.title); fix(document.body); }
    syncSwitch();
    addMenuPicker();
  });

  // EN / RU segments in the top bar: the active one is pressed. The group keeps "EN" / "RU" and each language's own
  // name; only its label follows the page language.
  function syncSwitch() {
    var groups = document.querySelectorAll("#ritaLangSwitch");
    for (var g = 0; g < groups.length; g++) groups[g].setAttribute("aria-label", translate("Language"));
    var buttons = document.querySelectorAll("#ritaLangSwitch button[data-lang]");
    for (var i = 0; i < buttons.length; i++)
      buttons[i].setAttribute("aria-pressed", String(buttons[i].dataset.lang === window.ohLang));
  }

  // the same choice in the account menu: a "Language" label and a select
  function addMenuPicker() {
    var menu = document.getElementById("ohMenu");
    if (!menu || document.getElementById("ohLangSelect")) return;
    var label = document.createElement("label");
    label.className = "um-item um-lang";
    label.setAttribute("data-no-i18n", "");
    label.htmlFor = "ohLangSelect";
    label.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:10px";
    var text = document.createElement("span");
    text.textContent = translate("Language");
    var select = document.createElement("select");
    select.id = "ohLangSelect";
    select.style.cssText = "background:transparent;color:inherit;border:1px solid var(--border-2);border-radius:6px;padding:2px 4px;font:inherit";
    Object.keys(NAMES).forEach(function(code) {
      var o = document.createElement("option");
      o.value = code; o.lang = code; o.textContent = NAMES[code]; o.selected = code === window.ohLang;
      select.appendChild(o);
    });
    select.onchange = function() { window.ohSetLang(select.value); };
    label.appendChild(text); label.appendChild(select);
    menu.appendChild(label);
  }
  }
  if (!window.__ritaAuthBarLoaded && document.head) {
    window.__ritaAuthBarLoaded = true;
    var ab = document.createElement("script");
    ab.src = "/js/auth-bar.js";
    ab.defer = true;
    document.head.appendChild(ab);
  }
})();

