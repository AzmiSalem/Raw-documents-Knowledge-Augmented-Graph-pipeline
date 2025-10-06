#!/usr/bin/env bash
# ----------------------------------------------------------------------
# setup_venv.sh  —  create .venv and install deps for kg_client_gui.py
# ----------------------------------------------------------------------
# Usage:
#   chmod +x setup_venv.sh
#   ./setup_venv.sh
#
# You can override the Python interpreter with:
#   PY=python3.11 ./setup_venv.sh
# ----------------------------------------------------------------------

set -euo pipefail

PY=${PY:-python3}                 # allow "PY=python3.11 ./setup_venv.sh"
APP_DIR="$(cd "$(dirname "$0")" && pwd)"

# --- sanity checks ----------------------------------------------------
command -v "$PY" >/dev/null 2>&1 || {
  echo "❌  $PY not found in PATH" >&2
  exit 1
}

# Some distros ship the venv module separately (e.g. ubuntu: python3-venv)
if ! "$PY" -m venv --help >/dev/null 2>&1; then
  echo "❌  The 'venv' module is missing. Install python3-venv (Debian/Ubuntu) or equivalent." >&2
  exit 1
fi

# --- create & initialise venv ----------------------------------------
VENV_DIR="$APP_DIR/.venv"

echo "→ Creating virtual environment in $VENV_DIR"
"$PY" -m venv "$VENV_DIR"

# shellcheck disable=SC1090
source "$VENV_DIR/bin/activate"

echo "→ Upgrading pip / wheel"
pip install --upgrade pip wheel >/dev/null

echo "→ Installing GUI client dependencies"
pip install --quiet requests

echo -e "\n✅  Done!"
echo "Activate via:"
echo "    source .venv/bin/activate"
echo "Then run:"
echo "    python kg_client_gui.py"
echo
echo "NOTE: tkinter is part of the Python standard library."
echo "      If you get 'ModuleNotFoundError: _tkinter', install your distro’s Tk bindings (e.g. 'sudo apt install python3-tk')."

