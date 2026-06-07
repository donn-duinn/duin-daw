#!/usr/bin/env bash
# DUIN DAW — Uninstaller
set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; CYAN='\033[0;36m'; NC='\033[0m'
info()  { echo -e "${CYAN}⟐${NC} $1"; }
ok()    { echo -e "${GREEN}✓${NC} $1"; }
err()   { echo -e "${RED}✗${NC} $1"; }

echo ""
echo "  DUIN DAW Uninstaller"
echo ""

read -p "  Remove DUIN DAW from ~/.local/? [y/N] " confirm
if [ "$confirm" != "y" ] && [ "$confirm" != "Y" ]; then
  echo "  Cancelled."
  exit 1
fi

PREFIX="$HOME/.local"

rm -rf "$PREFIX/share/duin-daw" 2>/dev/null && ok "Removed app files" || info "No app files found"
rm -f "$PREFIX/bin/duin" 2>/dev/null && ok "Removed CLI command" || info "No CLI command found"
rm -f "$PREFIX/share/applications/duin-daw.desktop" 2>/dev/null && ok "Removed desktop launcher" || info "No desktop launcher found"
rm -f "$PREFIX/share/icons/hicolor/256x256/apps/duin-daw.png" 2>/dev/null || true
rm -f "$PREFIX/share/icons/hicolor/256x256/apps/duin-daw.svg" 2>/dev/null || true

if command -v gtk-update-icon-cache &>/dev/null; then
  gtk-update-icon-cache -f "$PREFIX/share/icons/hicolor" 2>/dev/null || true
fi
if command -v update-desktop-database &>/dev/null; then
  update-desktop-database "$PREFIX/share/applications" 2>/dev/null || true
fi

echo ""
ok "DUIN DAW has been removed."
echo ""
