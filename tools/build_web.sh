#!/usr/bin/env bash
# Build the browser version of Graph Clash with pygbag.
#
#   PYTHON=/path/to/python-with-pygbag tools/build_web.sh          # build only
#   PYTHON=... tools/build_web.sh --serve                          # build + local test server on :8000
#
# Only game files are staged (no tests, docs, tools or .git). Output:
#   build/web-stage/graph_clash/build/web/        (index.html + graph_clash.apk)
#   build/web-stage/graph_clash/build/web.zip     (upload this to itch.io as an HTML game)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
PYGBAG_VERSION="0.9.3"
STAGE="$ROOT/build/web-stage/graph_clash"

if ! "$PYTHON" -c "import pygbag" 2>/dev/null; then
  echo "pygbag is not installed for $PYTHON. Install with:  $PYTHON -m pip install pygbag==$PYGBAG_VERSION" >&2
  exit 1
fi

# pygbag downloads its page template from its CDN. python.org builds of Python on macOS ship without
# trusted CA certificates, so use certifi's bundle when it is available.
if [ -z "${SSL_CERT_FILE:-}" ]; then
  CERTS="$("$PYTHON" -c "import certifi; print(certifi.where())" 2>/dev/null || true)"
  if [ -n "$CERTS" ]; then export SSL_CERT_FILE="$CERTS"; fi
fi

rm -rf "$STAGE"
mkdir -p "$STAGE"
cp "$ROOT/main.py" "$STAGE/"
for pkg in game gfx ui modes assets; do
  if [ -d "$ROOT/$pkg" ]; then
    rsync -a --exclude "__pycache__" "$ROOT/$pkg" "$STAGE/"
  fi
done

# --icon: the game's own favicon (otherwise pygbag downloads its default mascot icon)
ARGS=(--title "Graph Clash" --app_name graph_clash --width 1280 --height 720 --ume_block 0 --icon "$ROOT/assets/icon.png")
if [ "${1:-}" = "--serve" ]; then
  exec "$PYTHON" -m pygbag "${ARGS[@]}" "$STAGE"
fi
"$PYTHON" -m pygbag --build --archive "${ARGS[@]}" "$STAGE"
echo "Built: $STAGE/build/web (zip: $STAGE/build/web.zip)"
