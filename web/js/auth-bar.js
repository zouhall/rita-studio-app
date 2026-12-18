/* Global topbar Account Pill & Dropdown for RITA STUDIO */
(function(){
  if (window.__ritaAuthBarInit) return;
  window.__ritaAuthBarInit = true;

  function injectStyle(){
    if (document.getElementById("ritaAuthBarStyle")) return;
    var s = document.createElement("style");
    s.id = "ritaAuthBarStyle";
    s.textContent =
      ".rita-acct-wrap{position:relative;display:inline-flex;align-items:center}" +
      ".rita-acct-btn{display:inline-flex;align-items:center;gap:7px;height:34px;padding:0 11px;border-radius:999px;border:1px solid var(--border,rgba(255,255,255,.14));background:var(--surface-2,rgba(255,255,255,.05));color:var(--text,#f5f5f7);font:600 12.5px/1 inherit;cursor:pointer;text-decoration:none;white-space:nowrap}" +
      ".rita-acct-btn:hover{border-color:var(--accent,#ff0099)}" +
      ".rita-acct-av{width:20px;height:20px;border-radius:50%;background:linear-gradient(135deg,#ff0099,#e3ff32);color:#09090d;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:800}" +
      ".rita-acct-dd{position:absolute;top:calc(100% + 8px);right:0;min-width:210px;padding:8px;border-radius:14px;background:var(--card,#14141d);border:1px solid var(--border,rgba(255,255,255,.14));box-shadow:0 16px 40px rgba(0,0,0,.5);z-index:900;display:none}" +
      ".rita-acct-dd.open{display:block}" +
      ".rita-acct-meta{padding:6px 10px 8px;border-bottom:1px solid var(--border,rgba(255,255,255,.1));margin-bottom:6px}" +
      ".rita-acct-meta strong{display:block;font-size:13px;color:var(--text,#fff)}" +
      ".rita-acct-meta span{display:block;font-size:11.5px;color:var(--text-muted,#9a9ab0);overflow:hidden;text-overflow:ellipsis}" +
      ".rita-acct-item{display:flex;align-items:center;justify-content:space-between;width:100%;border:0;background:transparent;color:var(--text,#f5f5f7);text-decoration:none;padding:8px 10px;border-radius:9px;font:500 13px/1.2 inherit;cursor:pointer;text-align:left}" +
      ".rita-acct-item:hover{background:rgba(255,255,255,.07)}" +
      ".rita-acct-item.danger{color:#ff5c7c}" +
      "@media(max-width:720px){.rita-acct-name{display:none}}";
    document.head.appendChild(s);
  }

  function esc(s){ return String(s || "").replace(/[&<>"']/g, function(c){ return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]; }); }

  function mount(data){
    var bar = document.querySelector(".rita-topbar-actions");
    if (!bar || document.getElementById("ritaAcctWrap")) return;
    injectStyle();
    var wrap = document.createElement("div");
    wrap.className = "rita-acct-wrap";
    wrap.id = "ritaAcctWrap";
    if (data && data.authenticated && data.user) {
      var u = data.user;
      var initial = (u.name || u.email || "U").trim().charAt(0).toUpperCase();
      wrap.innerHTML =
        '<button type="button" class="rita-acct-btn" id="ritaAcctBtn" aria-expanded="false">' +
          '<span class="rita-acct-av">' + esc(initial) + '</span>' +
          '<span class="rita-acct-name">' + esc(u.name || u.email) + '</span>' +
        '</button>' +
        '<div class="rita-acct-dd" id="ritaAcctDd">' +
          '<div class="rita-acct-meta"><strong>' + esc(u.name || u.email) + '</strong><span>' + esc(u.email) + '</span></div>' +
          '<a class="rita-acct-item" href="/settings">Settings &amp; API Keys</a>' +
          '<a class="rita-acct-item" href="/studio/mcp-cli">Remote MCP</a>' +
          (u.role === "admin" ? '<a class="rita-acct-item" href="/admin">Admin Console</a>' : '') +
          '<button type="button" class="rita-acct-item danger" id="ritaAcctLogout">Sign out</button>' +
        '</div>';
      bar.insertBefore(wrap, bar.firstChild);
      var btn = wrap.querySelector("#ritaAcctBtn");
      var dd = wrap.querySelector("#ritaAcctDd");
      btn.onclick = function(e){
        e.stopPropagation();
        var open = dd.classList.toggle("open");
        btn.setAttribute("aria-expanded", open ? "true" : "false");
      };
      document.addEventListener("click", function(){ dd.classList.remove("open"); btn.setAttribute("aria-expanded", "false"); });
      wrap.querySelector("#ritaAcctLogout").onclick = function(){
        fetch("/api/auth/logout", { method: "POST" }).then(function(){ location.href = "/login"; });
      };
    } else {
      wrap.innerHTML = '<a class="rita-acct-btn" href="/login?next=' + encodeURIComponent(location.pathname + location.search) + '">Sign in</a>';
      bar.insertBefore(wrap, bar.firstChild);
    }
  }

  function init(){
    fetch("/api/auth/me").then(function(r){ return r.ok ? r.json() : null; }).then(function(d){
      if (d) mount(d);
    }).catch(function(){});
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
