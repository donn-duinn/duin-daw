# DUIN DAW

> Open-source AI-powered Digital Audio Workstation with multi-track timeline, session view, MIDI, music theory, and 15+ genre templates.

Ableton-inspired desktop DAW that runs as a local Electron app on Linux, macOS, and Windows. Built with Tone.js (synthesis), wavesurfer.js (waveforms), FastAPI (backend), and a single-file HTML frontend.

## Features

### Studio
- **Dual view**: Session (clip launcher matrix) + Arrangement (multi-track timeline)
- **Multi-track timeline**: draggable, resizable clips per track lane with mini-waveforms
- **Session view**: 8 scenes × N tracks clip launcher, quantize launch
- **Track import**: load any WAV from your filesystem
- **Real-time waveform display** for each loaded clip
- **Track list** with Mute / Solo / Automation-per-track

### Sequencing
- **Pattern-based composition** (Pat tab): BB editor (per-track 16-step grid) + Song arrangement timeline
- **Pattern chaining**: cycle through 16-bar arrangements with playhead
- **5 built-in synths** (kick, snare, hihat, bass, lead, pad, sub, FM) — synthesized live via Tone.js
- **Per-track automation** with draggable nodes (Volume, Pan, …) and linear interpolation

### Piano roll
- **Canvas-based** pitch × time grid with piano key labels
- **Draw notes** by clicking, drag to move/resize, right-click to delete
- **Velocity bars** (color intensity per note)
- **Quantize** snap (1/4, 1/8, 1/16, 1/32)
- **Mouse wheel**: scroll pitch / Ctrl+wheel: zoom beats
- **MIDI input**: lights up notes as you play

### Music theory (Theory tab)
- **34 scales** — all 7 modes, harmonic/melodic minor, pentatonic, blues, bebop, world (Hirajoshi, Hijaz, Rast…), symmetric
- **40+ chord types** — triads, 6ths, 7ths, 9ths, 11ths, 13ths, altered
- **25 chord progressions** — pop, jazz, blues, EDM, modal
- **Interactive circle of fifths** — click a major/minor key to apply that scale
- **15 genre templates** (techno, house, DnB, hip-hop, trap, dubstep, lofi, reggaeton…) — sets BPM and pre-fills a 16-step pattern
- **One-click chord generator** from any chord symbol
- **Scale highlighting** in the piano roll: scale-valid notes are lit, off-scale notes are dimmed

### Effects
- **7 effects** (Reverb, Delay, Distortion, Filter, Compressor, Bitcrusher, Chorus) wired in series
- **Tone.js FX chain** with built-in impulse-response reverb

### AI assistant
- Natural-language commands: `generate kick`, `add distortion`, `arrange techno`, `set bpm 140`
- AI maps commands to actions (set BPM, generate sound, apply effect, suggest arrangement)

### DJ mode
- Dual-deck player with crossfader
- 3-band EQ per deck (high/mid/low)
- Per-deck FX (reverb, delay, distortion)
- Load your own WAV tracks into each deck
- Beat-match to project BPM

### MIDI
- Web MIDI API auto-detects connected devices
- Note-on lights up the piano roll
- Route MIDI notes to any built-in synth

### Spectrum analyzer
- Real-time FFT visualization connected to the master bus

### Keyboard shortcuts
| Key | Action |
|---|---|
| `Space` | Play / stop |
| `←` / `→` | Nudge playhead by 1 beat |
| `↑` / `↓` | Select previous / next track |
| `Delete` / `Backspace` | Remove selected note |
| `Ctrl+Z` / `Ctrl+Y` | Undo / Redo |
| `Ctrl+S` | Save project |

## Installation

### One-line install (recommended)
```sh
curl -fsSL https://raw.githubusercontent.com/donn-duinn/duin-daw/main/install.sh | bash
duin
```

### From source
```sh
git clone https://github.com/donn-duinn/duin-daw
cd duin-daw
make install           # user-local install
# or
make install-sys       # system-wide
```

Then run:
```sh
duin                    # Desktop app (Electron)
duin --web              # Browser mode (no Electron)
```

The install script:
1. Installs Python deps (`fastapi`, `uvicorn`, `soundfile`, `numpy`, `scipy`) into the user site
2. Installs Electron via `npm install`
3. Copies app files to `~/.local/share/duin-daw/`
4. Drops a `duin` CLI in `~/.local/bin/`
5. Registers a `.desktop` entry and installs the app icon

## Architecture

```
duin-daw/
├── backend/                # FastAPI + WebSocket server
│   └── server.py           # Audio generation, analysis, file serving, AI commands
├── frontend/               # Single-file HTML app (≈2500 lines)
│   └── index.html          # All UI, Tone.js engine, canvas piano roll, timeline editor
├── electron/               # Electron wrapper
│   ├── main.js             # Splash screen, backend lifecycle, single-instance lock
│   └── package.json
├── bin/duin                # CLI entry point
├── install.sh              # Installer
├── Makefile
├── duin.desktop            # Linux app launcher
└── assets/icon.svg
```

### Tech stack
- **Audio engine**: Tone.js 14.x (WebAudio synths + Transport scheduling)
- **Waveforms**: wavesurfer.js 7.x
- **Backend**: FastAPI + uvicorn (Python 3.10+)
- **Wrapper**: Electron 42.x
- **Styling**: hand-rolled CSS (no framework), CSS custom properties for theming

### Audio flow
```
Tone.Player (loaded audio)
    → per-clip gain → per-track Gain → per-track Panner
    → global FX chain (Reverb → Delay → Distortion → …)
    → master bus (Gain) → AudioContext.destination
    → spectrum analyser (tap)
```

## Development

```sh
# Run backend standalone
python3 backend/server.py

# Run Electron with dev tools
bin/duin --dev

# Run frontend in any browser
bin/duin --web
# then open http://localhost:7777/
```

### Project layout for contributors
- `frontend/index.html` — open this in your editor. Sections are marked with `// ── … ──` comments
- `backend/server.py` — all REST + WebSocket endpoints
- `electron/main.js` — Electron main process

## Roadmap
- [ ] Real-time automation playback (values already editable, wiring in progress)
- [ ] VST/CLAP plugin support
- [ ] Sends/returns bus routing
- [ ] Groove pool + time-stretching
- [ ] Multi-select / comping
- [ ] MIDI output (currently input-only)
- [ ] Real-time collaboration

## Contributing
PRs welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License
[MIT](LICENSE)
