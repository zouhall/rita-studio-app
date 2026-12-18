/* Remote MCP & CLI page: copy-ready configs pointing directly at this instance's /mcp endpoint. */
(function() {
  var base = location.pathname.replace(/\/studio\/mcp-cli\/?$/, "");
  var app = location.origin + base;
  var mcpUrl = app + "/mcp";
  var local = /^(127\.0\.0\.1|localhost)$/.test(location.hostname);
  var vars = {};
  if (app !== "http://127.0.0.1:8787" && app !== "http://localhost:8787") vars.OH_URL = app;
  if (!local) vars.OH_API_KEY = "rita_sk_YOUR_PERSONAL_KEY";
  var line = Object.keys(vars).map(function(k) { return k + "=" + vars[k] + " "; }).join("");
  var bearer = "Bearer rita_sk_YOUR_PERSONAL_KEY";

  var text = {
    mcEndpoint: mcpUrl,
    mcRemoteClaude:
      "claude mcp add --transport http rita-studio " + mcpUrl +
      " \\\n  --header \"Authorization: " + bearer + "\"",
    mcRemoteCursor: JSON.stringify({
      mcpServers: {
        "rita-studio": {
          url: mcpUrl,
          headers: { Authorization: bearer }
        }
      }
    }, null, 2),
    mcRemoteCodex:
      "[mcp_servers.rita-studio]\n" +
      "url = \"" + mcpUrl + "\"\n" +
      "http_headers = { Authorization = \"" + bearer + "\" }",
    mcGet: "curl -fsSL " + app + "/oh.py -o oh.py",
    mcCli: [
      "python3 oh.py models --kind video --search kling",
      "python3 oh.py image \"a luxury glass bottle on obsidian slate\" --aspect-ratio 1:1",
      "python3 oh.py video \"cinematic slow dolly over neon Tokyo rain\" --duration 5",
      "python3 oh.py history"
    ].map(function(l) { return line + l; }).join("\n"),
    mcClaude: "claude mcp add rita-studio" + Object.keys(vars).map(function(k) { return " -e " + k + "=" + vars[k]; }).join("") +
      " -- python3 /path/to/oh.py mcp",
    mcCodex: "[mcp_servers.rita-studio]\ncommand = \"python3\"\nargs = [\"/path/to/oh.py\", \"mcp\"]",
    mcCursor: JSON.stringify({ mcpServers: { "rita-studio": { command: "python3", args: ["/path/to/oh.py", "mcp"] } } }, null, 2)
  };

  document.addEventListener("DOMContentLoaded", function() {
    var h = document.getElementById("mcHosted");
    if (h) h.style.display = local ? "none" : "";
    Object.keys(text).forEach(function(id) {
      var el = document.getElementById(id);
      if (el) el.textContent = text[id];
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-copy]"), function(btn) {
      btn.onclick = function() {
        var done = function() {
          btn.textContent = "Copied";
          setTimeout(function() { btn.textContent = "Copy"; }, 1500);
        };
        var target = document.getElementById(btn.getAttribute("data-copy"));
        if (target && navigator.clipboard) navigator.clipboard.writeText(target.textContent).then(done, function() {});
      };
    });
  });
})();
