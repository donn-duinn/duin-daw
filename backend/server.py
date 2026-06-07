#!/usr/bin/env python3
"""
DUIN DAW — AI-Powered Digital Audio Workstation + DJ Mode
Backend server: FastAPI + WebSockets for real-time audio processing.
"""

import os
import json
import asyncio
import struct
import wave
import math
import random
import tempfile
from pathlib import Path
from typing import Optional
from datetime import datetime

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

app = FastAPI(title="DUIN DAW", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Paths ───────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent
PROJECTS_DIR = BASE_DIR / "projects"
FRONTEND_DIR = BASE_DIR / "frontend"
SAMPLE_RATE = 44100

PROJECTS_DIR.mkdir(exist_ok=True)

# ── Project management ─────────────────────────────────────────

class ProjectData(BaseModel):
    name: str = "Untitled"
    bpm: float = 130.0
    time_signature: str = "4/4"
    tracks: list = []
    clips: list = []
    mixer: dict = {}
    effects: list = []

# In-memory project store (per session)
projects: dict[str, dict] = {}
active_connections: list[WebSocket] = []

def create_project(name: str = "Untitled") -> str:
    pid = f"proj_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{random.randint(1000,9999)}"
    projects[pid] = {
        "id": pid,
        "name": name,
        "bpm": 130.0,
        "time_signature": "4/4",
        "sample_rate": SAMPLE_RATE,
        "tracks": [],
        "clips": [],
        "created": datetime.now().isoformat(),
        "modified": datetime.now().isoformat(),
    }
    return pid

def get_project(pid: str) -> dict:
    if pid not in projects:
        raise HTTPException(status_code=404, detail="Project not found")
    return projects[pid]

# ── Audio Engine ────────────────────────────────────────────────

class AudioEngine:
    """Real-time audio synthesis and processing engine."""

    def __init__(self, sr=SAMPLE_RATE):
        self.sr = sr

    def generate_tone(self, freq=440, duration=1.0, wave='sine', vol=0.5):
        t = np.arange(int(self.sr * duration)) / self.sr
        if wave == 'sine':
            sig = np.sin(2 * np.pi * freq * t)
        elif wave == 'saw':
            sig = 2 * (freq * t % 1) - 1
        elif wave == 'square':
            sig = np.where((freq * t % 1) < 0.5, 1.0, -1.0)
        elif wave == 'triangle':
            sig = 2 * np.abs(2 * (freq * t % 1) - 1) - 1
        else:
            sig = np.sin(2 * np.pi * freq * t)
        return (sig * vol).astype(np.float32)

    def generate_kick(self, duration=0.3, punch=1.0):
        n = int(self.sr * duration)
        t = np.arange(n) / self.sr
        freq = 150 * np.exp(-t * 20) + 40
        phase = 2 * np.pi * np.cumsum(freq) / self.sr
        sig = np.sin(phase)
        # Click
        click_n = min(int(0.006 * self.sr), n)
        click = np.random.uniform(-1, 1, click_n)
        click *= np.exp(-np.arange(click_n) / (self.sr * 0.001))
        sig[:click_n] += click * 0.5
        env = np.exp(-t / (0.12 * punch))
        return (sig * env).astype(np.float32)

    def generate_snare(self, duration=0.2):
        n = int(self.sr * duration)
        noise = np.random.uniform(-1, 1, n)
        # Bandpass approximation
        from scipy.signal import butter, sosfilt
        sos = butter(4, [1500, 8000], btype='band', fs=self.sr, output='sos')
        noise = sosfilt(sos, noise)
        tone = np.sin(2 * np.pi * 200 * np.arange(n) / self.sr) * np.exp(-np.arange(n) / (self.sr * 0.04))
        sig = noise * 0.6 + tone * 0.4
        env = np.exp(-np.arange(n) / (self.sr * 0.08))
        return (sig * env).astype(np.float32)

    def generate_hihat(self, duration=0.08, closed=True):
        n = int(self.sr * duration)
        sig = np.random.uniform(-1, 1, n)
        from scipy.signal import butter, sosfilt
        sos = butter(4, 7000, btype='high', fs=self.sr, output='sos')
        sig = sosfilt(sos, sig)
        decay = 0.04 if closed else 0.15
        env = np.exp(-np.arange(n) / (self.sr * decay))
        return (sig * env).astype(np.float32)

    def generate_bass(self, freq=65.41, duration=1.0, distort=True):
        n = int(self.sr * duration)
        t = np.arange(n) / self.sr
        sig = 2 * (freq * t % 1) - 1  # saw
        sig += np.sin(2 * np.pi * freq * t) * 0.5
        if distort:
            sig = np.tanh(sig * 3) * 0.6
        env = np.ones(n)
        env[int(n*0.8):] = np.linspace(1, 0, n - int(n*0.8))
        return (sig * env * 0.5).astype(np.float32)

    def generate_pad(self, freqs, duration=4.0):
        n = int(self.sr * duration)
        sig = np.zeros(n)
        for f in freqs:
            for det in [-0.003, 0, 0.003]:
                sig += (2 * ((f * (1+det)) * np.arange(n) / self.sr % 1) - 1) / (len(freqs) * 3)
        from scipy.signal import butter, sosfilt
        sos = butter(4, 3000, btype='low', fs=self.sr, output='sos')
        sig = sosfilt(sos, sig)
        # Slow envelope
        env = np.ones(n)
        fade_in = int(0.3 * self.sr)
        fade_out = int(0.5 * self.sr)
        env[:fade_in] = np.linspace(0, 1, fade_in)
        env[-fade_out:] = np.linspace(1, 0, fade_out)
        return (sig * env * 0.4).astype(np.float32)

    def generate_dark_lead(self, freq=261.63, duration=1.0):
        n = int(self.sr * duration)
        t = np.arange(n) / self.sr
        # PWM
        duty = 0.5 + 0.4 * np.sin(2 * np.pi * 3 * t)
        phase = (freq * t) % 1
        sig = np.where(phase < duty, 1.0, -1.0)
        sig += np.sin(2 * np.pi * freq * t) * 0.3
        # Distort
        sig = np.tanh(sig * 4) * 0.5
        from scipy.signal import butter, sosfilt
        cutoff = 800 + 4000 * np.exp(-np.arange(n) / (self.sr * 0.1))
        # Manual 1-pole
        out = np.zeros(n)
        y = 0.0
        for i in range(n):
            alpha = cutoff[i] / (cutoff[i] + self.sr)
            y += alpha * (sig[i] - y)
            out[i] = y
        env = np.ones(n)
        env[int(n*0.7):] = np.linspace(1, 0, n - int(n*0.7))
        return (out * env * 0.4).astype(np.float32)

    def generate_techno_loop(self, bpm=130, bars=4):
        """Generate a full techno loop at given BPM."""
        beat_dur = 60.0 / bpm
        bar_dur = beat_dur * 4
        total_dur = bar_dur * bars
        n = int(self.sr * total_dur)
        track = np.zeros(n, dtype=np.float32)

        for bar in range(bars):
            bar_start = int(bar * bar_dur * self.sr)
            for beat in range(4):
                # Kick
                offset = bar_start + int(beat * beat_dur * self.sr)
                kick = self.generate_kick()
                end = min(offset + len(kick), n)
                track[offset:end] += kick[:end - offset] * 0.8
                # Hi-hat
                offset = bar_start + int(beat * beat_dur * self.sr)
                hat = self.generate_hihat()
                end = min(offset + len(hat), n)
                track[offset:end] += hat[:end - offset] * 0.3
                # Open hat on off-beats
                offset = bar_start + int((beat + 0.5) * beat_dur * self.sr)
                ohat = self.generate_hihat(closed=False)
                end = min(offset + len(ohat), n)
                track[offset:end] += ohat[:end - offset] * 0.2
                # Clap on 2 and 4
                if beat in [1, 3]:
                    offset = bar_start + int(beat * beat_dur * self.sr)
                    clap = self.generate_snare()
                    end = min(offset + len(clap), n)
                    track[offset:end] += clap[:end - offset] * 0.4

        # Normalize
        mx = np.max(np.abs(track))
        if mx > 0:
            track = track / mx * 0.85
        return track

    def apply_effect(self, audio: np.ndarray, effect: str, params: dict) -> np.ndarray:
        """Apply an audio effect."""
        if effect == "reverb":
            return self._reverb(audio, params.get("room_size", 0.5), params.get("damping", 0.5))
        elif effect == "delay":
            return self._delay(audio, params.get("time", 0.3), params.get("feedback", 0.4), params.get("mix", 0.3))
        elif effect == "distortion":
            return self._distortion(audio, params.get("drive", 3.0), params.get("tone", 0.5))
        elif effect == "filter":
            return self._filter(audio, params.get("type", "lowpass"), params.get("cutoff", 2000), params.get("resonance", 0.5))
        elif effect == "compressor":
            return self._compressor(audio, params.get("threshold", -20), params.get("ratio", 4))
        elif effect == "bitcrush":
            return self._bitcrush(audio, params.get("bits", 8))
        elif effect == "chorus":
            return self._chorus(audio, params.get("rate", 1.5), params.get("depth", 0.3))
        return audio

    def _reverb(self, audio, room_size=0.5, damping=0.5):
        """Optimized Schroeder reverb with vectorized comb/allpass."""
        n = len(audio)
        sr = self.sr
        out = np.zeros(n, dtype=np.float64)
        scale = 0.8 + room_size * 0.4
        damp = 1 - damping * 0.3

        for delay_samples in [1557, 1617, 1491, 1422, 1277, 1356]:
            d = int(delay_samples * scale)
            gain = room_size * 0.8 * damp
            buf = np.zeros(d, dtype=np.float64)
            # Vectorized comb using buffer indexing
            for i in range(0, n, d):
                end = min(i + d, n)
                chunk = audio[i:end]
                out[i:end] += buf[:end - i]
                buf[:end - i] = chunk + buf[:end - i] * gain
        out /= 6

        # Allpass
        ap_delay = int(225 * scale)
        buf = np.zeros(ap_delay, dtype=np.float64)
        ap_gain = 0.5
        for i in range(0, n, ap_delay):
            end = min(i + ap_delay, n)
            chunk = out[i:end]
            v = buf[:end - i]
            buf[:end - i] = chunk + v * ap_gain
            out[i:end] = v - chunk * ap_gain

        return (audio * 0.6 + out[:n].astype(np.float32) * 0.4).astype(np.float32)

    def _delay(self, audio, time=0.3, feedback=0.4, mix=0.3):
        n = len(audio)
        delay_samples = int(time * self.sr)
        if delay_samples < 1 or delay_samples >= n:
            return audio.astype(np.float32)
        # Vectorized: use numpy indexing for delayed signal
        delayed = np.zeros(n, dtype=np.float32)
        delayed[delay_samples:] = audio[:-delay_samples]
        # Feedback loop (iterative, but with chunking)
        fb = np.array(audio, dtype=np.float64)
        for _ in range(3):  # a few feedback iterations
            fb[delay_samples:] += delayed[:-delay_samples] * feedback * 0.5
        out = audio * (1 - mix) + delayed * mix
        return out.astype(np.float32)

    def _distortion(self, audio, drive=3.0, tone=0.5):
        sig = audio * drive
        sig = np.tanh(sig)
        if tone < 0.5:
            cutoff = 1000 + tone * 6000
            sos = butter(2, cutoff, btype='low', fs=self.sr, output='sos')
            sig = sosfilt(sos, sig)
        return (sig * 0.6).astype(np.float32)

    def _filter(self, audio, ftype="lowpass", cutoff=2000, resonance=0.5):
        if ftype == "lowpass":
            sos = butter(4, cutoff, btype='low', fs=self.sr, output='sos')
        elif ftype == "highpass":
            sos = butter(4, cutoff, btype='high', fs=self.sr, output='sos')
        elif ftype == "bandpass":
            bw = cutoff * (1 - resonance * 0.5)
            sos = butter(4, [max(20, cutoff - bw), cutoff + bw], btype='band', fs=self.sr, output='sos')
        else:
            return audio
        return sosfilt(sos, audio).astype(np.float32)

    def _compressor(self, audio, threshold=-20, ratio=4):
        threshold_lin = 10 ** (threshold / 20)
        out = audio.copy()
        mask = np.abs(out) > threshold_lin
        if np.any(mask):
            excess = np.abs(out[mask]) - threshold_lin
            out[mask] = np.sign(out[mask]) * (threshold_lin + excess / ratio)
        return out.astype(np.float32)

    def _bitcrush(self, audio, bits=8):
        levels = 2 ** bits
        return (np.round(audio * levels) / levels).astype(np.float32)

    def _chorus(self, audio, rate=1.5, depth=0.3):
        n = len(audio)
        t = np.arange(n, dtype=np.float32) / self.sr
        max_delay = int(0.03 * self.sr)
        # Generate delay modulation (vectorized)
        mod_delays = (max_delay * (1 + depth * np.sin(2 * np.pi * rate * t))).astype(np.int32)
        out = np.zeros(n, dtype=np.float32)
        # Vectorized: for each unique delay value, apply bulk offset
        for delay_val in np.unique(mod_delays):
            if delay_val < 1:
                mask = (mod_delays == delay_val)
                out[mask] = audio[mask]
            else:
                mask = np.where(mod_delays == delay_val)[0]
                valid = mask[mask >= delay_val]
                if len(valid):
                    out[valid] = audio[valid] + audio[valid - delay_val] * 0.5
        mx = np.max(np.abs(out))
        if mx > 0:
            out = out / mx * 0.8
        return out.astype(np.float32)

    def mix_tracks(self, tracks: list[np.ndarray]) -> np.ndarray:
        """Mix multiple tracks together with auto-gain."""
        if not tracks:
            return np.zeros(0, dtype=np.float32)
        max_len = max(len(t) for t in tracks)
        mixed = np.zeros(max_len, dtype=np.float32)
        for t in tracks:
            mixed[:len(t)] += t
        mx = np.max(np.abs(mixed))
        if mx > 1.0:
            mixed = mixed / mx * 0.9
        return mixed

    def render_to_wav(self, audio: np.ndarray, path: str):
        """Render audio to WAV file."""
        sf.write(path, audio, self.sr)

engine = AudioEngine()

# ── AI Music Assistant ──────────────────────────────────────────

class AIAssistant:
    """AI-powered music editing assistant."""

    @staticmethod
    def analyze_audio(audio: np.ndarray, sr=SAMPLE_RATE) -> dict:
        """Analyze audio and return musical features."""
        # RMS energy
        rms = float(np.sqrt(np.mean(audio ** 2)))
        # Peak
        peak = float(np.max(np.abs(audio)))
        # Zero crossing rate (roughness indicator)
        zcr = float(np.mean(np.abs(np.diff(np.sign(audio)))) / 2)
        # Spectral centroid approximation
        fft = np.abs(np.fft.rfft(audio))
        freqs = np.fft.rfftfreq(len(audio), 1/sr)
        if np.sum(fft) > 0:
            centroid = float(np.sum(freqs * fft) / np.sum(fft))
        else:
            centroid = 0.0
        # Duration
        duration = len(audio) / sr
        # Estimated BPM (simple onset detection)
        # Use energy envelope
        hop = int(sr * 0.01)
        env = np.array([np.sqrt(np.mean(audio[i:i+hop]**2)) for i in range(0, len(audio)-hop, hop)])
        # Autocorrelation for tempo
        if len(env) > 100:
            ac = np.correlate(env - np.mean(env), env - np.mean(env), mode='full')
            ac = ac[len(ac)//2:]
            # Look for peaks in 60-200 BPM range
            min_lag = int(60/200 * sr / hop)  # 200 BPM
            max_lag = int(60/60 * sr / hop)   # 60 BPM
            if max_lag < len(ac):
                search = ac[min_lag:max_lag]
                if len(search) > 0:
                    best_lag = np.argmax(search) + min_lag
                    bpm = 60 / (best_lag * hop / sr)
                else:
                    bpm = 120.0
            else:
                bpm = 120.0
        else:
            bpm = 120.0

        return {
            "duration": round(duration, 2),
            "rms": round(rms, 4),
            "peak": round(peak, 4),
            "zero_crossing_rate": round(zcr, 4),
            "spectral_centroid": round(centroid, 1),
            "estimated_bpm": round(bpm, 1),
            "samples": len(audio),
        }

    @staticmethod
    def suggest_effects(analysis: dict) -> list[dict]:
        """Suggest effects based on audio analysis."""
        suggestions = []
        if analysis["rms"] < 0.1:
            suggestions.append({"effect": "compressor", "params": {"threshold": -25, "ratio": 4}, "reason": "Low RMS — add compression for punch"})
        if analysis["spectral_centroid"] > 5000:
            suggestions.append({"effect": "filter", "params": {"type": "lowpass", "cutoff": 4000}, "reason": "Bright sound — lowpass for warmth"})
        if analysis["spectral_centroid"] < 500:
            suggestions.append({"effect": "distortion", "params": {"drive": 2.0, "tone": 0.7}, "reason": "Dark sound — add harmonics with distortion"})
        if analysis["zero_crossing_rate"] > 0.3:
            suggestions.append({"effect": "filter", "params": {"type": "lowpass", "cutoff": 3000}, "reason": "Noisy — smooth with filter"})
        suggestions.append({"effect": "reverb", "params": {"room_size": 0.4, "damping": 0.6}, "reason": "Add space with reverb"})
        return suggestions

    @staticmethod
    def generate_arrangement(style: str, bpm: float, bars: int) -> dict:
        """Generate a full arrangement suggestion."""
        arrangements = {
            "techno": {
                "sections": [
                    {"name": "Intro", "bars": 8, "elements": ["kick", "hats"]},
                    {"name": "Build", "bars": 8, "elements": ["kick", "hats", "bass", "clap"]},
                    {"name": "Main", "bars": 16, "elements": ["kick", "hats", "bass", "clap", "stab", "arp"]},
                    {"name": "Breakdown", "bars": 8, "elements": ["kick", "pad", "fx"]},
                    {"name": "Build 2", "bars": 8, "elements": ["kick", "hats", "bass", "clap", "fx"]},
                    {"name": "Drop", "bars": 16, "elements": ["kick", "hats", "bass", "clap", "stab", "arp", "lead"]},
                    {"name": "Outro", "bars": 8, "elements": ["kick", "hats"]},
                ]
            },
            "house": {
                "sections": [
                    {"name": "Intro", "bars": 8, "elements": ["kick", "hats", "bass"]},
                    {"name": "Groove", "bars": 16, "elements": ["kick", "hats", "bass", "clap", "stab"]},
                    {"name": "Break", "bars": 8, "elements": ["hats", "pad", "fx"]},
                    {"name": "Drop", "bars": 16, "elements": ["kick", "hats", "bass", "clap", "stab", "vocal_chop"]},
                    {"name": "Outro", "bars": 8, "elements": ["kick", "hats"]},
                ]
            },
            "ambient": {
                "sections": [
                    {"name": "Fade In", "bars": 8, "elements": ["pad", "fx"]},
                    {"name": "Develop", "bars": 16, "elements": ["pad", "arp", "fx"]},
                    {"name": "Peak", "bars": 16, "elements": ["pad", "lead", "arp", "fx"]},
                    {"name": "Resolve", "bars": 16, "elements": ["pad", "fx"]},
                    {"name": "Fade Out", "bars": 8, "elements": ["pad"]},
                ]
            }
        }
        return arrangements.get(style, arrangements["techno"])

    @staticmethod
    def process_command(command: str, project: dict) -> dict:
        """Process a natural language command."""
        cmd = command.lower().strip()
        response = {"action": None, "data": {}, "message": ""}

        if "generate" in cmd or "create" in cmd or "make" in cmd:
            if "kick" in cmd:
                response["action"] = "generate"
                response["data"] = {"type": "kick"}
                response["message"] = "Generated kick drum"
            elif "snare" in cmd:
                response["action"] = "generate"
                response["data"] = {"type": "snare"}
                response["message"] = "Generated snare"
            elif "hihat" in cmd or "hat" in cmd:
                response["action"] = "generate"
                response["data"] = {"type": "hihat"}
                response["message"] = "Generated hi-hat"
            elif "bass" in cmd:
                response["action"] = "generate"
                response["data"] = {"type": "bass", "freq": 65.41}
                response["message"] = "Generated bass"
            elif "pad" in cmd:
                response["action"] = "generate"
                response["data"] = {"type": "pad", "freqs": [261.63, 329.63, 392.00]}
                response["message"] = "Generated pad"
            elif "lead" in cmd:
                response["action"] = "generate"
                response["data"] = {"type": "dark_lead", "freq": 261.63}
                response["message"] = "Generated dark lead"
            elif "loop" in cmd or "techno" in cmd:
                response["action"] = "generate_loop"
                response["data"] = {"bpm": project.get("bpm", 130), "bars": 4}
                response["message"] = f"Generated techno loop at {project.get('bpm', 130)} BPM"
            else:
                response["action"] = "generate"
                response["data"] = {"type": "kick"}
                response["message"] = "Generated kick drum (default)"

        elif "effect" in cmd or "add" in cmd:
            if "reverb" in cmd:
                response["action"] = "effect"
                response["data"] = {"effect": "reverb", "params": {"room_size": 0.5, "damping": 0.5}}
                response["message"] = "Added reverb"
            elif "delay" in cmd:
                response["action"] = "effect"
                response["data"] = {"effect": "delay", "params": {"time": 0.3, "feedback": 0.4, "mix": 0.3}}
                response["message"] = "Added delay"
            elif "distort" in cmd:
                response["action"] = "effect"
                response["data"] = {"effect": "distortion", "params": {"drive": 3.0, "tone": 0.5}}
                response["message"] = "Added distortion"
            elif "filter" in cmd:
                response["action"] = "effect"
                response["data"] = {"effect": "filter", "params": {"type": "lowpass", "cutoff": 2000}}
                response["message"] = "Added filter"
            else:
                response["action"] = "effect"
                response["data"] = {"effect": "reverb", "params": {"room_size": 0.5}}
                response["message"] = "Added reverb (default)"

        elif "bpm" in cmd or "tempo" in cmd:
            import re
            nums = re.findall(r'\d+', cmd)
            if nums:
                response["action"] = "set_bpm"
                response["data"] = {"bpm": int(nums[0])}
                response["message"] = f"Set BPM to {nums[0]}"
            else:
                response["action"] = "get_bpm"
                response["data"] = {"bpm": project.get("bpm", 130)}
                response["message"] = f"Current BPM: {project.get('bpm', 130)}"

        elif "arrange" in cmd or "structure" in cmd:
            style = "techno"
            if "house" in cmd: style = "house"
            elif "ambient" in cmd: style = "ambient"
            response["action"] = "arrange"
            response["data"] = AIAssistant.generate_arrangement(style, project.get("bpm", 130), 64)
            response["message"] = f"Generated {style} arrangement"

        elif "analyze" in cmd:
            response["action"] = "analyze"
            response["data"] = {}
            response["message"] = "Upload audio to analyze"

        else:
            response["action"] = "chat"
            response["data"] = {}
            response["message"] = f"Try: 'generate kick', 'add distortion', 'set bpm 140', 'generate techno loop', 'arrange techno'"

        return response

ai = AIAssistant()

# ── DJ Engine ───────────────────────────────────────────────────

class DJEngine:
    """DJ mixing engine with beat matching and crossfading."""

    def __init__(self):
        self.deck_a: Optional[np.ndarray] = None
        self.deck_b: Optional[np.ndarray] = None
        self.deck_a_bpm: float = 130.0
        self.deck_b_bpm: float = 130.0
        self.volume_a: float = 0.8
        self.volume_b: float = 0.8
        self.crossfader: float = 0.5  # 0 = full A, 1 = full B
        self.eq_a = {"low": 0.0, "mid": 0.0, "high": 0.0}
        self.eq_b = {"low": 0.0, "mid": 0.0, "high": 0.0}
        self.effects_a: list = []
        self.effects_b: list = []
        self.playing = False
        self.position_a = 0
        self.position_b = 0

    def load_deck(self, deck: str, audio: np.ndarray, bpm: float = 130.0):
        if deck == "a":
            self.deck_a = audio
            self.deck_a_bpm = bpm
            self.position_a = 0
        else:
            self.deck_b = audio
            self.deck_b_bpm = bpm
            self.position_b = 0

    def set_crossfade(self, value: float):
        self.crossfader = max(0.0, min(1.0, value))

    def set_volume(self, deck: str, value: float):
        if deck == "a":
            self.volume_a = max(0.0, min(1.0, value))
        else:
            self.volume_b = max(0.0, min(1.0, value))

    def set_eq(self, deck: str, band: str, value: float):
        val = max(-1.0, min(1.0, value))
        if deck == "a":
            self.eq_a[band] = val
        else:
            self.eq_b[band] = val

    def get_mix_chunk(self, chunk_size: int = 4096) -> np.ndarray:
        """Get a chunk of the mixed output."""
        out = np.zeros(chunk_size, dtype=np.float32)

        a_vol = self.volume_a * (1.0 - self.crossfader)
        b_vol = self.volume_b * self.crossfader

        if self.deck_a is not None and a_vol > 0.01:
            a_chunk = self._get_chunk("a", chunk_size)
            a_chunk = self._apply_eq(a_chunk, self.eq_a)
            out += a_chunk * a_vol

        if self.deck_b is not None and b_vol > 0.01:
            b_chunk = self._get_chunk("b", chunk_size)
            b_chunk = self._apply_eq(b_chunk, self.eq_b)
            out += b_chunk * b_vol

        # Soft limit
        mx = np.max(np.abs(out))
        if mx > 1.0:
            out = out / mx * 0.95

        return out

    def _get_chunk(self, deck: str, size: int) -> np.ndarray:
        if deck == "a":
            audio = self.deck_a
            pos = self.position_a
        else:
            audio = self.deck_b
            pos = self.position_b

        if audio is None:
            return np.zeros(size, dtype=np.float32)

        n = len(audio)
        # Vectorized: precompute all indices at once
        idx = (pos + np.arange(size, dtype=np.int64)) % n
        chunk = audio[idx].astype(np.float32)

        if deck == "a":
            self.position_a = (pos + size) % n
        else:
            self.position_b = (pos + size) % n

        return chunk

    def _apply_eq(self, audio: np.ndarray, eq: dict) -> np.ndarray:
        """Simple 3-band EQ."""
        from scipy.signal import butter, sosfilt
        sr = SAMPLE_RATE
        out = np.array(audio, dtype=np.float32)

        # Low shelf (below 250 Hz)
        if eq["low"] != 0:
            sos = butter(2, 250, btype='low', fs=sr, output='sos')
            low = sosfilt(sos, audio)
            out = out + low * eq["low"] * 0.5

        # Mid (250-4000 Hz)
        if eq["mid"] != 0:
            sos = butter(2, [250, 4000], btype='band', fs=sr, output='sos')
            mid = sosfilt(sos, audio)
            out = out + mid * eq["mid"] * 0.5

        # High shelf (above 4000 Hz)
        if eq["high"] != 0:
            sos = butter(2, 4000, btype='high', fs=sr, output='sos')
            high = sosfilt(sos, audio)
            out = out + high * eq["high"] * 0.5

        return out

    def beat_match(self, target_bpm: float):
        """Adjust playback speed to match BPM."""
        # In a real implementation this would use time-stretching
        # For now we just report the ratio
        if self.deck_a is not None:
            ratio_a = target_bpm / self.deck_a_bpm
        else:
            ratio_a = 1.0
        if self.deck_b is not None:
            ratio_b = target_bpm / self.deck_b_bpm
        else:
            ratio_b = 1.0
        return {"deck_a_ratio": ratio_a, "deck_b_ratio": ratio_b, "target_bpm": target_bpm}

dj = DJEngine()

# ── API Routes ──────────────────────────────────────────────────

@app.get("/")
async def root():
    return FileResponse(str(FRONTEND_DIR / "index.html"))

@app.post("/api/project/new")
async def new_project(name: str = "Untitled"):
    pid = create_project(name)
    return {"project_id": pid, "project": projects[pid]}

@app.get("/api/project/{pid}")
async def get_project_route(pid: str):
    return get_project(pid)

@app.post("/api/project/{pid}/save")
async def save_project(pid: str):
    proj = get_project(pid)
    path = PROJECTS_DIR / f"{pid}.json"
    with open(path, "w") as f:
        json.dump(proj, f, indent=2)
    return {"saved": True, "path": str(path)}

@app.get("/api/projects")
async def list_projects():
    files = list(PROJECTS_DIR.glob("*.json"))
    result = []
    for f in files:
        with open(f) as fp:
            data = json.load(fp)
        result.append({"id": data.get("id"), "name": data.get("name"), "modified": data.get("modified")})
    return result

# ── Audio generation endpoints ─────────────────────────────────

@app.post("/api/generate/{sound_type}")
async def generate_sound(sound_type: str, bpm: float = 130, bars: int = 4, freq: float = 440):
    if sound_type == "kick":
        audio = engine.generate_kick()
    elif sound_type == "snare":
        audio = engine.generate_snare()
    elif sound_type == "hihat":
        audio = engine.generate_hihat()
    elif sound_type == "bass":
        audio = engine.generate_bass(freq)
    elif sound_type == "pad":
        audio = engine.generate_pad([freq, freq * 1.25, freq * 1.5])
    elif sound_type == "dark_lead":
        audio = engine.generate_dark_lead(freq)
    elif sound_type == "loop":
        audio = engine.generate_techno_loop(bpm, bars)
    else:
        audio = engine.generate_tone(freq, 1.0, sound_type)

    # Save to temp file
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False, dir=PROJECTS_DIR)
    engine.render_to_wav(audio, tmp.name)

    return {
        "file": tmp.name,
        "duration": len(audio) / SAMPLE_RATE,
        "samples": len(audio),
        "analysis": ai.analyze_audio(audio),
    }

@app.post("/api/effect/{effect_name}")
async def apply_effect_route(effect_name: str, file_path: str, params: dict = {}):
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    audio, sr = sf.read(file_path)
    if audio.ndim > 1:
        audio = audio[:, 0]
    processed = engine.apply_effect(audio, effect_name, params)
    out_path = file_path.replace(".wav", f"_{effect_name}.wav")
    engine.render_to_wav(processed, out_path)
    return {"file": out_path, "analysis": ai.analyze_audio(processed)}

@app.post("/api/analyze")
async def analyze_route(file_path: str):
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    audio, sr = sf.read(file_path)
    if audio.ndim > 1:
        audio = audio[:, 0]
    analysis = ai.analyze_audio(audio)
    suggestions = ai.suggest_effects(analysis)
    return {"analysis": analysis, "suggestions": suggestions}

@app.get("/api/waveform")
async def get_waveform(file_path: str, points: int = 512):
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    audio, sr = sf.read(file_path)
    if audio.ndim > 1:
        audio = audio[:, 0]
    # Downsample to requested number of points
    step = max(1, len(audio) // points)
    wf = audio[::step]
    if len(wf) > points:
        wf = wf[:points]
    return {
        "waveform": [round(float(x), 6) for x in wf],
        "samples": len(audio),
        "sample_rate": sr,
        "duration": len(audio) / sr,
    }

@app.post("/api/arrange")
async def arrange_route(style: str = "techno", bpm: float = 130):
    arrangement = ai.generate_arrangement(style, bpm, 64)
    return arrangement

# ── AI Chat ─────────────────────────────────────────────────────

@app.post("/api/ai/command")
async def ai_command(command: str, project_id: str = ""):
    project = projects.get(project_id, {"bpm": 130})
    result = ai.process_command(command, project)
    return result

# ── DJ Endpoints ────────────────────────────────────────────────

@app.post("/api/dj/load/{deck}")
async def dj_load(deck: str, file_path: str, bpm: float = 130):
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    audio, sr = sf.read(file_path)
    if audio.ndim > 1:
        audio = audio[:, 0]
    dj.load_deck(deck, audio.astype(np.float32), bpm)
    return {"loaded": True, "deck": deck, "duration": len(audio) / sr, "bpm": bpm}

@app.post("/api/dj/crossfade")
async def dj_crossfade(value: float):
    dj.set_crossfade(value)
    return {"crossfader": dj.crossfader}

@app.post("/api/dj/volume/{deck}")
async def dj_volume(deck: str, value: float):
    dj.set_volume(deck, value)
    return {"deck": deck, "volume": value}

@app.post("/api/dj/eq/{deck}")
async def dj_eq(deck: str, low: float = 0, mid: float = 0, high: float = 0):
    dj.set_eq(deck, "low", low)
    dj.set_eq(deck, "mid", mid)
    dj.set_eq(deck, "high", high)
    return {"deck": deck, "eq": {"low": low, "mid": mid, "high": high}}

@app.post("/api/dj/beatmatch")
async def dj_beatmatch(target_bpm: float = 130):
    result = dj.beat_match(target_bpm)
    return result

@app.get("/api/dj/status")
async def dj_status():
    return {
        "crossfader": dj.crossfader,
        "volume_a": dj.volume_a,
        "volume_b": dj.volume_b,
        "eq_a": dj.eq_a,
        "eq_b": dj.eq_b,
        "deck_a_loaded": dj.deck_a is not None,
        "deck_b_loaded": dj.deck_b is not None,
        "deck_a_bpm": dj.deck_a_bpm,
        "deck_b_bpm": dj.deck_b_bpm,
    }

# ── WebSocket for real-time communication ──────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.append(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            action = msg.get("action")

            if action == "ai_command":
                project = projects.get(msg.get("project_id", ""), {"bpm": 130})
                result = ai.process_command(msg.get("command", ""), project)
                await websocket.send_json({"type": "ai_response", "data": result})

            elif action == "dj_mix":
                chunk = dj.get_mix_chunk(msg.get("chunk_size", 4096))
                # Send as binary
                await websocket.send_bytes(chunk.tobytes())

            elif action == "dj_control":
                ctrl = msg.get("control")
                if ctrl == "crossfade":
                    dj.set_crossfade(msg.get("value", 0.5))
                elif ctrl == "volume_a":
                    dj.set_volume("a", msg.get("value", 0.8))
                elif ctrl == "volume_b":
                    dj.set_volume("b", msg.get("value", 0.8))
                elif ctrl == "eq_a":
                    dj.set_eq("a", msg.get("band"), msg.get("value", 0))
                elif ctrl == "eq_b":
                    dj.set_eq("b", msg.get("band"), msg.get("value", 0))
                await websocket.send_json({"type": "dj_status", "data": {
                    "crossfader": dj.crossfader,
                    "volume_a": dj.volume_a,
                    "volume_b": dj.volume_b,
                }})

            elif action == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        active_connections.remove(websocket)

# ── Serve generated audio files ─────────────────────────────────
from fastapi.responses import FileResponse as FR

@app.get("/api/audio/{path:path}")
async def serve_audio(path: str):
    full = Path(path)
    if not full.is_absolute():
        full = PROJECTS_DIR / full.name
    if full.exists():
        return FR(str(full), media_type="audio/wav")
    # Also check techno directory
    techno_path = Path("/home/donn/dev/techno") / full.name
    if techno_path.exists():
        return FR(str(techno_path), media_type="audio/wav")
    raise HTTPException(status_code=404, detail="Audio file not found")

# ── Serve frontend static files ─────────────────────────────────
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=7777)
