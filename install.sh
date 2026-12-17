#!/bin/sh
# One-line install for macOS and Linux:
#   curl -fsSL https://raw.githubusercontent.com/zouhall/rita-studio-app/main/install.sh | sh
# Puts RITA STUDIO in ~/RITA-STUDIO (override with RITA_DIR or OH_DIR; RITA_REPO picks the git repository), installs it in its own Python environment and
# prints how to start it. Run it again to update. Needs git and Python 3.9 or newer. Nothing is installed system-wide.
set -eu

DIR="${RITA_DIR:-${OH_DIR:-$HOME/RITA-STUDIO}}"
REPO="${RITA_REPO:-https://github.com/zouhall/rita-studio-app.git}"

need() { command -v "$1" >/dev/null 2>&1 || { echo "RITA STUDIO needs $1. Install it and run this again." >&2; exit 1; }; }
need git
need python3
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { echo "RITA STUDIO needs Python 3.9 or newer." >&2; exit 1; }

if [ -d "$DIR/.git" ]; then
  echo "Updating $DIR"
  git -C "$DIR" pull --ff-only
else
  echo "Installing into $DIR"
  git clone --depth 1 "$REPO" "$DIR"
fi

cd "$DIR"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt

command -v ffmpeg >/dev/null 2>&1 || echo "Note: ffmpeg is not installed. Faceless Studio, AI Clipping and Vibe Motion need it (macOS: brew install ffmpeg)."

cat <<DONE

Installed. Start it with:

  cd "$DIR" && .venv/bin/python app.py

then open http://localhost:8787 and paste your API key when it asks (https://videorouter.sh/api-keys).
DONE
