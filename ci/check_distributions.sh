#!/usr/bin/env bash
# Run after forge-ci build, with the quality environment active.
set -euo pipefail
cd "$(dirname "$0")/.."
python -m build --wheel --outdir dist/apps products/messagingforge-apps
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
python -m venv "$scratch"
python="$scratch/bin/python"
"$python" -Im pip install --no-index dist/libmessagingforge-*.whl
"$python" -I - <<'PY'
from importlib.metadata import distribution
from importlib.util import find_spec
import sys

from messagingforge import Message, MessagingTransport

assert "tkinter" not in sys.modules
assert not distribution("libMessagingForge").entry_points
assert find_spec("messagingforge_apps") is None
for module in ("__main__", "desktop", "layout", "picker", "presentation", "theme", "options"):
    assert find_spec("messagingforge." + module) is None, module
PY
"$python" -Im pip install --no-index dist/apps/messagingforge_apps-*.whl
"$python" -Im pip check
"$scratch/bin/messagingforge" --help
"$scratch/bin/messagingforge-desktop" --help
