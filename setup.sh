#!/usr/bin/env bash
# =============================================================================
# Topic2Manim — sandbox environment setup
#
# Reproducibly installs everything needed to run the full app on a minimal
# Debian bookworm sandbox WITHOUT access to apt (only GitHub / npm / PyPI are
# reachable). Run from the repository root:
#
#   ./setup.sh
# =============================================================================
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$REPO/.venv"
SYSROOT="${SYSROOT:-/home/user/.sysroot}"
BUILD="/home/user/build"
FFBIN="/home/user/ffbin"

# pkg-config tweak: pkgconf filters -I/-L flags that point into its own prefix,
# which breaks builds against $SYSROOT. Overriding these restores full flags.
export PKG_CONFIG_SYSTEM_INCLUDE_PATH="${PKG_CONFIG_SYSTEM_INCLUDE_PATH:-/nonexistent-usr-include}"
export PKG_CONFIG_SYSTEM_LIBRARY_PATH="${PKG_CONFIG_SYSTEM_LIBRARY_PATH:-/nonexistent-usr-lib}"

echo "==> [1/6] Python virtual environment + app dependencies"
python3 -m venv "$VENV" 2>/dev/null || true
"$VENV/bin/pip" install -q --upgrade pip wheel setuptools meson ninja cmake
# pycairo needs cairo headers → only buildable after the graphics stack (step 3)
"$VENV/bin/pip" install -q manimpango==0.7.1 2>/dev/null || true
PKG_CONFIG_PATH="$SYSROOT/lib/pkgconfig:$SYSROOT/lib/x86_64-linux-gnu/pkgconfig:$SYSROOT/lib" \
    "$VENV/bin/pip" install -q pycairo || true
"$VENV/bin/pip" install -q -r "$REPO/requirements.txt"

echo "==> [2/6] ffmpeg / ffprobe static binaries (npm registry)"
if ! command -v ffmpeg >/dev/null 2>&1; then
    mkdir -p "$FFBIN" && cd "$FFBIN"
    [ -f package.json ] || npm init -y >/dev/null 2>&1
    npm install --no-audit --no-fund @ffmpeg-installer/linux-x64 @ffprobe-installer/linux-x64
    sudo ln -sf "$FFBIN/node_modules/@ffmpeg-installer/linux-x64/ffmpeg" /usr/local/bin/ffmpeg
    sudo ln -sf "$FFBIN/node_modules/@ffprobe-installer/linux-x64/ffprobe" /usr/local/bin/ffprobe
fi

echo "==> [3/6] Graphics stack (cairo/pango and friends) — skipped if already present"
if ! "$VENV/bin/python" -c "import cairo, manimpango" 2>/dev/null; then
    bash "$REPO/build-graphics-stack.sh"
fi

echo "==> [4/6] Python headers for C-extension builds (pycairo etc.)"
if [ ! -f /usr/include/python3.11/Python.h ]; then
    mkdir -p "$BUILD" && cd "$BUILD"
    [ -d cpython-3.11.2 ] || curl -sL -o cpython.zip "https://codeload.github.com/python/cpython/zip/refs/tags/v3.11.2" && unzip -q -o cpython.zip
    cd cpython-3.11.2
    [ -f pyconfig.h ] || ./configure --prefix=/tmp/pygen --without-ensurepip > /dev/null 2>&1
    sudo mkdir -p /usr/include/python3.11
    sudo cp -r Include/* /usr/include/python3.11/
    sudo cp pyconfig.h /usr/include/python3.11/
fi

echo "==> [5/6] Shared libraries into system loader path"
# Copy fresh-built libs into /usr/lib/x86_64-linux-gnu (glibc default search
# path) so python/ffmpeg find them without LD_LIBRARY_PATH. Never overwrite
# system libz/libpng (ABI-compatible older versions already present).
for pattern in libcairo libpixman libpango libharfbuzz libfribidi libglib libgobject libgio libgmodule libgirepository libfontconfig libfreetype; do
    for f in "$SYSROOT"/lib/x86_64-linux-gnu/${pattern}*.so*; do
        [ -e "$f" ] && sudo cp -P "$f" /usr/lib/x86_64-linux-gnu/ || true
    done
done
for f in "$SYSROOT"/lib/libexpat.so* "$SYSROOT"/lib/x86_64-linux-gnu/libexpat.so*; do
    [ -e "$f" ] && sudo cp -P "$f" /usr/lib/x86_64-linux-gnu/ || true
done
for f in "$SYSROOT"/lib/x86_64-linux-gnu/libffi*.so* "$SYSROOT"/lib/x86_64-linux-gnu/libpcre2*.so*; do
    [ -e "$f" ] && sudo cp -P "$f" /usr/lib/x86_64-linux-gnu/ || true
done

# The Flask backend spawns `manim` as a subprocess — make sure it is on PATH
sudo ln -sf "$VENV/bin/manim" /usr/local/bin/manim

echo "==> [6/6] .env"
[ -f "$REPO/.env" ] || cp "$REPO/.env.example" "$REPO/.env"

echo ""
echo "Setup complete. Start the server with:"
echo "  .venv/bin/python src/main.py"
echo ""
echo "Then open http://localhost:5000 and configure at least one API key via"
echo "the 'API Keys' button (Claude or OpenAI)."
