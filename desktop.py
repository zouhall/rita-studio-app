"""RITA STUDIO as a desktop app: the same app in its own window, with everything it keeps in your user folder.

Run it with `python desktop.py`, or build the installable app with `packaging/build.sh`.
"""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

NAME = "RITA STUDIO"


def user_folder() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / NAME


def free_port(preferred: int = 8787) -> int:
    """The usual port when it is free, so the page keeps the same address (and its saved settings) between launches."""
    for port in (preferred, 0):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
                return probe.getsockname()[1]
            except OSError:
                continue
    raise SystemExit("No free port.")


def main() -> None:
    home = user_folder()
    home.mkdir(parents=True, exist_ok=True)
    port = free_port()
    os.environ.setdefault("DATA_DIR", str(home / "data"))
    os.environ.setdefault("MODELS_DIR", str(home / "models"))
    os.environ.setdefault("ENGINE_HOME", str(home))
    os.environ["HOST"], os.environ["PORT"] = "127.0.0.1", str(port)
    if sys.platform == "darwin":        # an app opened from Finder has a short PATH: ffmpeg is usually in Homebrew's
        os.environ["PATH"] += os.pathsep + os.pathsep.join(["/opt/homebrew/bin", "/usr/local/bin"])

    import uvicorn

    import app as application

    server = uvicorn.Server(uvicorn.Config(application.app, host="127.0.0.1", port=port, log_config=None))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    else:
        raise SystemExit("The app did not start.")
    url = f"http://127.0.0.1:{port}/studio"

    try:
        import webview
    except ImportError:                 # no window toolkit here (Linux, or a plain install): use the browser
        webview = None
    if webview is not None and not os.environ.get("OH_BROWSER"):
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.create_window(NAME, url, width=1360, height=900, min_size=(900, 640))
        webview.start()
    else:
        webbrowser.open(url)
        print(f"{NAME} is running at {url}. Press Ctrl+C to stop it.")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
    server.should_exit = True


if __name__ == "__main__":
    main()
