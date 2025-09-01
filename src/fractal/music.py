from __future__ import annotations

import math
import struct
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple


SR = 44100


def midi_freq(n: int) -> float:
    return 440.0 * (2.0 ** ((n - 69) / 12.0))


MAJOR_PENT = [0, 2, 4, 7, 9]  # degrees in semitones from root
MINOR_PENT = [0, 3, 5, 7, 10]


def adsr_amp(pos: float, total: float, a: float = 0.01, d: float = 0.05, s: float = 0.8, r: float = 0.08) -> float:
    # pos in seconds, total note length
    if pos < 0:
        return 0.0
    if pos < a:
        return pos / a if a > 0 else 1.0
    if pos < a + d:
        return 1.0 - (1.0 - s) * ((pos - a) / max(1e-6, d))
    if pos < max(0.0, total - r):
        return s
    # release phase
    rel = pos - max(0.0, total - r)
    return s * max(0.0, 1.0 - rel / max(1e-6, r))


def choose_scale(kind: str, palette: str) -> Tuple[List[int], int]:
    # root MIDI note and scale degrees
    if kind == "julia":
        scale = MAJOR_PENT if palette == "neon" else MINOR_PENT
        root = 60  # C4
    else:
        scale = MINOR_PENT if palette == "sunset" else MAJOR_PENT
        root = 57  # A3
    return scale, root


def write_music_wav(path: Path, seconds: float, params) -> None:
    """
    Generate a simple procedural music bed synced to the loop timeline.
    - Tempo based on symmetry and fractal kind
    - Scale based on palette/kind
    - Bass, pad, and simple lead arpeggio
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    n_samples = int(SR * seconds)
    scale, root = choose_scale(params.kind, params.palette)

    # tempo (beats per minute) influenced by symmetry and julia radius
    julia_mag = (abs(getattr(params, 'c_re', 0.0)) + abs(getattr(params, 'c_im', 0.0)))
    tempo = 80 + 10 * max(1, int(getattr(params, 'sym', 1))) + int(10 * julia_mag)
    spb = 60.0 / tempo  # seconds per beat

    # voices amplitudes
    bass_amp = 0.25
    pad_amp = 0.18
    lead_amp = 0.12

    # chord progression: four chords over the clip
    chords = [0, 3, 4, 2] if scale is MAJOR_PENT else [0, 3, 1, 4]
    chord_len_beats = 2.0

    with wave.open(str(path), 'wb') as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(SR)

        t = 0.0
        dt = 1.0 / SR
        for i in range(n_samples):
            # which beat/chord
            beat = t / spb
            chord_idx = int((beat // chord_len_beats) % len(chords))
            degree = chords[chord_idx]
            # Pad: sustained chord (root + fifth)
            pad_note = root + scale[degree]
            pad_f = midi_freq(pad_note)
            pad2_f = midi_freq(pad_note + 7)  # fifth
            # Bass: root every beat
            bass_note = root - 12 + scale[degree % len(scale)]
            bass_f = midi_freq(bass_note)
            beat_pos = beat - math.floor(beat)
            bass_env = adsr_amp(beat_pos * spb, spb, a=0.01, d=0.05, s=0.7, r=0.08)
            # Lead: arpeggio cycles through scale notes quickly
            lead_step = int((beat * 2) % len(scale))  # two notes per beat
            lead_note = root + 12 + scale[(degree + lead_step) % len(scale)]
            lead_f = midi_freq(lead_note)
            lead_pos = (beat * 0.5) - math.floor(beat * 0.5)
            lead_env = adsr_amp(lead_pos * (2*spb), 2*spb, a=0.005, d=0.04, s=0.6, r=0.05)

            # Simple mixing
            val = 0.0
            val += bass_amp * bass_env * math.sin(2 * math.pi * bass_f * t)
            # slow pad LFO linked to rotation
            pad_lfo = 0.85 + 0.15 * math.sin(2 * math.pi * 0.1 * t + params.rotate)
            val += pad_amp * pad_lfo * (0.6 * math.sin(2 * math.pi * pad_f * t) + 0.4 * math.sin(2 * math.pi * pad2_f * t))
            val += lead_amp * lead_env * math.sin(2 * math.pi * lead_f * t)

            # soft clip
            val = math.tanh(val * 1.5)
            s = int(max(-1.0, min(1.0, val)) * 32767)
            # stereo slight width: phase offset for pad
            rch = s
            lch = s
            wf.writeframes(struct.pack('<hh', lch, rch))
            t += dt

