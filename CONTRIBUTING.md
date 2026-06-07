# Contributing to DUIN DAW

Thanks for your interest. PRs, issues, and feature requests are welcome.

## Setup

```sh
git clone https://github.com/donn-duinn/duin-daw
cd duin-daw
make install
```

The first install will pull Electron (~250MB) and the Python deps. After that, `duin` will launch the desktop app from the source tree (any edits in `frontend/` are picked up on next launch — just `Ctrl+R` in the Electron window).

## Where to put things

- **UI changes / new features** → `frontend/index.html` (single file, look for `// ── … ──` section banners)
- **Backend endpoints / AI** → `backend/server.py`
- **Electron wrapper / splash / menus** → `electron/main.js`
- **CLI** → `bin/duin`
- **Install / packaging** → `install.sh`, `Makefile`, `electron/package.json`

## Conventions

- **No build step on the frontend** — we use CDN script tags for Tone.js + wavesurfer.js, hand-written CSS, and vanilla JS. Keep it that way. If you need a new dep, add it to `install.sh` so it lands in the installed copy.
- **State object** — there's one `S` global holding app state. Add new fields there rather than scattering globals.
- **Canvas rendering** — the piano roll (`prRedraw`), automation lane (`autoRedraw`), and timeline (`tlDraw`) all follow the same pattern: clear → draw grid → draw objects → draw overlay (playhead / selection). Match that pattern if you add a new canvas.
- **Add `pushHistory()` calls** before any mutation that should be undoable. The history stack snapshots `tracks`, `prNotes`, `patterns`, and `songArrangement` — extend that list in `pushHistory` / `undo` / `redo` if you add new persistent state.

## Testing

There's no test framework yet. Manual test checklist before opening a PR:

- [ ] `bin/duin` launches the desktop window
- [ ] `bin/duin --web` serves and the page loads in a browser
- [ ] Generate a sound, drop it on a track, hit play
- [ ] Switch DAW → DJ → Pat → Theory tabs without console errors
- [ ] Draw notes in the piano roll, drag-resize, delete
- [ ] Add an automation node, drag it, see the curve update
- [ ] Switch to Session view, click a clip slot — launches
- [ ] Undo/Redo with Ctrl+Z / Ctrl+Y reverts and re-applies the last change
- [ ] Music theory tab: switch between scales, click a progression, hear it

## Reporting bugs

Open an issue with:
- What you did
- What you expected
- What happened
- The contents of the browser DevTools console (F12 in Electron, `--dev` mode)

## Adding new features

For new DAW features, look at how the existing systems work first:
- **Tracks / clips / mixer** → `S.tracks`, `addTrack`, `renderTL`, `renderMix`
- **Piano roll** → `prRedraw`, `prInitCanvas`, `prCanvasMouse`, `prHitTest`
- **Patterns** → `S.patterns`, `initPatterns`, `renderBB`, `renderSong`, `playArrangement`
- **Automation** → `S.tracks[i].automation`, `autoRedraw`, `autoGetValue`
- **Music theory** → `SCALES`, `CHORDS`, `PROGRESSIONS`, `GENRES` constants near the top of the script
- **Session view** → `renderSession`, `launchClip`, `launchScene`

The theory constants are the easiest entry point — add a new scale, chord, progression, or genre and the UI updates for free.

## Style

- 2-space indent
- Single quotes
- Semicolons
- `camelCase` for functions and vars
- `SCREAMING_SNAKE_CASE` for top-level constants
- Keep functions short; prefer small composable helpers

## License

By contributing, you agree that your contributions will be licensed under the MIT License.
