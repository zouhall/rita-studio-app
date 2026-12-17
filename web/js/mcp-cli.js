/* CLI & MCP page: copy-ready commands that use this page's own address. */
(function() {
  // the app's address: where the site is, plus the prefix when hosted at a sub-path (/open-higgsfield)
  var base = location.pathname.replace(/\/studio\/mcp-cli\/?$/, "");
  var app = location.origin + base;
  var local = /^(127\.0\.0\.1|localhost)$/.test(location.hostname);
  var vars = {};
  if (app !== "http://127.0.0.1:8787" && app !== "http://localhost:8787") vars.OH_URL = app;
  if (!local) vars.OH_API_KEY = "your-api-key";
  var line = Object.keys(vars).map(function(k) { return k + "=" + vars[k] + " "; }).join("");
  var text = {
    mcGet: "curl -fsSL " + app + "/oh.py -o oh.py",
    mcCli: [
      "python3 oh.py models --kind video --search kling",
      "python3 oh.py image \"a red panda in a teacup\" --aspect-ratio 1:1",
      "python3 oh.py video \"a red panda surfing\" --duration 5",
      "python3 oh.py edit-video clip.mp4 \"make it rain\"",
      "python3 oh.py motion-control dance.mp4 person.png",
      "python3 oh.py lip-sync --image face.png --text \"Hello\"",
      "python3 oh.py history"
    ].map(function(l) { return line + l; }).join("\n"),
    mcClaude: "claude mcp add rita-studio" + Object.keys(vars).map(function(k) { return " -e " + k + "=" + vars[k]; }).join("") +
      " -- python3 /path/to/oh.py mcp",
    mcCodex: "[mcp_servers.rita-studio]\ncommand = \"python3\"\nargs = [\"/path/to/oh.py\", \"mcp\"]" +
      (Object.keys(vars).length ? "\nenv = { " + Object.keys(vars).map(function(k) { return k + " = \"" + vars[k] + "\""; }).join(", ") + " }" : ""),
    mcCursor: JSON.stringify({ mcpServers: { "rita-studio": Object.assign({ command: "python3", args: ["/path/to/oh.py", "mcp"] },
      Object.keys(vars).length ? { env: vars } : {}) } }, null, 2)
  };
  document.addEventListener("DOMContentLoaded", function() {
    document.getElementById("mcHosted").style.display = local ? "none" : "";
    Object.keys(text).forEach(function(id) { document.getElementById(id).textContent = text[id]; });
    Array.prototype.forEach.call(document.querySelectorAll("[data-copy]"), function(btn) {
      btn.onclick = function() {
        var done = function() {
          btn.textContent = "Copied";
          setTimeout(function() { btn.textContent = "Copy"; }, 1500);
        };
        var value = document.getElementById(btn.getAttribute("data-copy")).textContent;
        if (navigator.clipboard) navigator.clipboard.writeText(value).then(done, function() {});
      };
    });
  });
})();
