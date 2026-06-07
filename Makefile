# DUIN DAW Makefile
# Targets:
#   install       — Install to ~/.local/ (user mode)
#   install-sys   — Install to /usr/local/ (system-wide, needs sudo)
#   run           — Launch from source
#   dev           — Launch with dev tools
#   web           — Launch in browser only
#   electron      — Reinstall Electron
#   pydeps        — Install Python dependencies
#   clean         — Remove installed files

PREFIX ?= $(HOME)/.local

install:
	@bash install.sh --user

install-sys:
	@sudo bash install.sh --system

run:
	@bash bin/duin

dev:
	@bash bin/duin --dev

web:
	@bash bin/duin --web

electron:
	cd electron && npm install --save-dev electron

pydeps:
	pip install --break-system-packages --user fastapi uvicorn soundfile numpy scipy 2>/dev/null || \
	pip install --user fastapi uvicorn soundfile numpy scipy

clean:
	rm -rf "$(PREFIX)/share/duin-daw"
	rm -f "$(PREFIX)/bin/duin"
	rm -f "$(PREFIX)/share/applications/duin-daw.desktop"
	rm -f "$(PREFIX)/share/icons/hicolor/256x256/apps/duin-daw.png"
	rm -f "$(PREFIX)/share/icons/hicolor/256x256/apps/duin-daw.svg"
	@echo "Removed DUIN DAW from $(PREFIX)"

uninstall: clean

.PHONY: install install-sys run dev web electron pydeps clean uninstall
