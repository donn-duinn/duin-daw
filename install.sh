#!/usr/bin/env bash
# ── DUIN DAW Installer ───────────────────────────────────────────
# Installes: desktop launcher, CLI command, icons, dependencies
# Usage: bash install.sh [--user|--system|--prefix=/path]
#
# Options:
#   --user      Install to ~/.local/ (default)
#   --system    Install to /usr/local/ (requires sudo)
#   --prefix=P  Install to custom prefix
# ─────────────────────────────────────────────────────────────────
set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; CYAN='\033[0;36m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()  { echo -e "${CYAN}⟐${NC} $1"; }
ok()    { echo -e "${GREEN}✓${NC} $1"; }
warn()  { echo -e "${YELLOW}⚠${NC} $1"; }
err()   { echo -e "${RED}✗${NC} $1"; }

DUIN_SRC="$(cd "$(dirname "$0")" && pwd)"
APP_NAME="duin-daw"
APP_DISPLAY="DUIN DAW"

# ── Parse options ──
INSTALL_MODE="user"
CUSTOM_PREFIX=""

for arg in "$@"; do
  case "$arg" in
    --system) INSTALL_MODE="system" ;;
    --user)   INSTALL_MODE="user" ;;
    --prefix=*) CUSTOM_PREFIX="${arg#*=}" ;;
    --help|-h)
      echo "Usage: bash install.sh [--user|--system|--prefix=PATH]"
      exit 0
      ;;
  esac
done

if [ -n "$CUSTOM_PREFIX" ]; then
  INSTALL_MODE="custom"
fi

case "$INSTALL_MODE" in
  system)
    PREFIX="/usr/local"
    BIN_DIR="/usr/local/bin"
    APP_DIR="/usr/local/share/$APP_NAME"
    DESKTOP_DIR="/usr/local/share/applications"
    ICON_DIR="/usr/local/share/icons/hicolor/256x256/apps"
    SUDO="sudo"
    ;;
  user)
    PREFIX="$HOME/.local"
    BIN_DIR="$HOME/.local/bin"
    APP_DIR="$HOME/.local/share/$APP_NAME"
    DESKTOP_DIR="$HOME/.local/share/applications"
    ICON_DIR="$HOME/.local/share/icons/hicolor/256x256/apps"
    SUDO=""
    ;;
  custom)
    PREFIX="$CUSTOM_PREFIX"
    BIN_DIR="$PREFIX/bin"
    APP_DIR="$PREFIX/share/$APP_NAME"
    DESKTOP_DIR="$PREFIX/share/applications"
    ICON_DIR="$PREFIX/share/icons/hicolor/256x256/apps"
    SUDO=""
    ;;
esac

echo ""
echo "  ╔══════════════════════════════╗"
echo "  ║      DUIN DAW Installer      ║"
echo "  ╚══════════════════════════════╝"
echo ""
info "Install mode: $INSTALL_MODE"
info "Target: $PREFIX"
echo ""

# ── Step 1: Verify source ──
info "Verifying source files..."
for f in "backend/server.py" "frontend/index.html" "electron/main.js" "electron/package.json"; do
  if [ ! -f "$DUIN_SRC/$f" ]; then
    err "Missing: $f"
    err "Run this script from the duin-daw project root."
    exit 1
  fi
done
ok "Source files OK"

# ── Step 2: Install Python dependencies ──
info "Installing Python dependencies..."
PYTHON=""
for cmd in python3 python; do
  if command -v "$cmd" &>/dev/null; then
    PYTHON="$cmd"
    break
  fi
done

if [ -n "$PYTHON" ]; then
  $PYTHON -m pip install --break-system-packages --user fastapi uvicorn soundfile numpy scipy 2>/dev/null \
    || $PYTHON -m pip install --user fastapi uvicorn soundfile numpy scipy 2>/dev/null \
    || warn "Could not install Python deps. The app will attempt to install them at first launch."
  ok "Python dependencies checked"
fi

# ── Step 3: Install Electron dependencies ──
info "Installing Electron dependencies..."
cd "$DUIN_SRC/electron"
if [ -f "node_modules/.package-lock.json" ]; then
  ok "Electron already installed"
else
  npm install --save-dev electron 2>&1 | tail -3
  ok "Electron installed"
fi

# ── Step 4: Create directories ──
info "Creating install directories..."
$SUDO mkdir -p "$BIN_DIR" "$APP_DIR" "$DESKTOP_DIR" "$ICON_DIR"

# ── Step 5: Copy application files ──
info "Copying application files to $APP_DIR ..."
$SUDO cp -r "$DUIN_SRC/backend" "$APP_DIR/"
$SUDO cp -r "$DUIN_SRC/frontend" "$APP_DIR/"
$SUDO cp -r "$DUIN_SRC/electron" "$APP_DIR/"
$SUDO cp "$DUIN_SRC/package.json" "$APP_DIR/"
ok "Application files copied"

# ── Step 6: Install CLI command ──
info "Installing CLI command to $BIN_DIR ..."
$SUDO cp "$DUIN_SRC/bin/duin" "$BIN_DIR/duin"
$SUDO chmod +x "$BIN_DIR/duin"
# Fix the path inside the CLI script to point to the installed location
$SUDO sed -i "s|DUIN_DIR=\"\$(cd \"\$(dirname \"\$0\")/..\" && pwd)\"|DUIN_DIR=\"$APP_DIR\"|g" "$BIN_DIR/duin"
ok "CLI command: duin"

# ── Step 7: Install desktop launcher ──
info "Installing desktop launcher..."
$SUDO cp "$DUIN_SRC/duin.desktop" "$DESKTOP_DIR/$APP_NAME.desktop"
$SUDO sed -i "s|Exec=duin|Exec=$BIN_DIR/duin|g" "$DESKTOP_DIR/$APP_NAME.desktop"
$SUDO sed -i "s|Icon=duin-daw|Icon=$ICON_DIR/duin-daw.png|g" "$DESKTOP_DIR/$APP_NAME.desktop"
ok "Desktop launcher installed"

# ── Step 8: Install icon ──
info "Installing app icon..."
$SUDO cp "$DUIN_SRC/assets/icon.svg" "$ICON_DIR/duin-daw.svg" 2>/dev/null || true
# Generate PNG from SVG if convert available
if command -v convert &>/dev/null; then
  $SUDO convert "$DUIN_SRC/assets/icon.svg" -resize 256x256 "$ICON_DIR/duin-daw.png" 2>/dev/null || true
fi
ok "Icon installed"

# ── Step 9: Update icon cache ──
if command -v gtk-update-icon-cache &>/dev/null; then
  $SUDO gtk-update-icon-cache -f "$(dirname "$ICON_DIR")" 2>/dev/null || true
fi
if command -v update-desktop-database &>/dev/null; then
  $SUDO update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
fi

# ── Done ──
echo ""
echo "  ╔══════════════════════════════════════╗"
echo "  ║    DUIN DAW installed successfully!  ║"
echo "  ╚══════════════════════════════════════╝"
echo ""
echo "  To launch:"
echo "    duin                    # Desktop app (Electron)"
echo "    duin --web              # Browser mode"
echo ""
echo "  Or find 'DUIN DAW' in your applications menu."
echo ""
