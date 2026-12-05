"""Synthesize a lively, upbeat 120 BPM Nu-Jazz / Tech-Groove soundtrack for Echo.

120 BPM (1 beat = 0.500 s, 1 bar = 2.000 s, 16th = 0.125 s), 56 bars = 112.0 s.
Features bouncy electric Rhodes chord stabs, crisp marimba/kalimba melodic hooks,
syncopated octave bass, punchy kick/snare/hi-hat/shaker groove, and bar-synced
transition fills & risers aligned to Echo's 7 acts.
"""

from __future__ import annotations

import math
from pathlib import Path
import numpy as np
from scipy import signal
import soundfile as sf

SR = 48000
BPM = 120.0
BEAT = 60.0 / BPM           # 0.500 s
BAR = 4.0 * BEAT            # 2.000 s
SIXTEENTH = BEAT / 4.0      # 0.125 s
TOTAL_BARS = 56
DURATION = TOTAL_BARS * BAR # 112.0 s
N_SAMPLES = int(round(DURATION * SR))


def mtof(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


# MIDI pitch helpers
C1, D1, E1, F1, G1, Gs1, A1, B1 = 24, 26, 28, 29, 31, 32, 33, 35
C2, D2, E2, F2, G2, Gs2, A2, B2 = 36, 38, 40, 41, 43, 44, 45, 47
C3, D3, E3, F3, G3, Gs3, A3, B3 = 48, 50, 52, 53, 55, 56, 57, 59
C4, D4, E4, F4, G4, Gs4, A4, B4 = 60, 62, 64, 65, 67, 68, 69, 71
C5, D5, E5, F5, G5, Gs5, A5, B5 = 72, 74, 76, 77, 79, 80, 81, 83
C6, D6, E6, F6, G6 = 84, 86, 88, 89, 91


def add_stereo(buf: np.ndarray, start_s: float, mono: np.ndarray, pan: float = 0.0, gain: float = 1.0) -> None:
    idx = int(round(start_s * SR))
    if idx >= N_SAMPLES or idx + len(mono) <= 0:
        return
    src_start = max(0, -idx)
    dst_start = max(0, idx)
    length = min(len(mono) - src_start, N_SAMPLES - dst_start)
    if length <= 0:
        return
    angle = (np.clip(pan, -1.0, 1.0) + 1.0) * (math.pi / 4.0)
    seg = mono[src_start : src_start + length]
    buf[dst_start : dst_start + length, 0] += seg * (gain * math.cos(angle))
    buf[dst_start : dst_start + length, 1] += seg * (gain * math.sin(angle))


def rhodes_note(midi: float, dur_s: float, vel: float = 0.7) -> np.ndarray:
    """Bright electric Rhodes tine + warm bell fundamental."""
    total_s = dur_s + 0.35
    n = int(total_s * SR)
    t = np.arange(n, dtype=np.float64) / SR
    f0 = mtof(midi)
    att = np.minimum(1.0, t / 0.006)
    rel = np.where(t > dur_s, np.exp(-(t - dur_s) * 9.0), 1.0)
    # Classic Rhodes bark/tine transient + gentle tremolo warmth
    tine = np.sin(2 * np.pi * (f0 * 7.0) * t) * np.exp(-t * 36.0) * 0.14
    body = (
        1.00 * np.sin(2 * np.pi * f0 * t) * np.exp(-t * 1.6)
        + 0.42 * np.sin(2 * np.pi * (f0 * 2.0) * t + 0.1) * np.exp(-t * 3.0)
        + 0.14 * np.sin(2 * np.pi * (f0 * 3.0) * t) * np.exp(-t * 5.2)
    )
    return (body + tine) * att * rel * vel * 0.18


def marimba_pluck(midi: float, dur_s: float = 0.24, vel: float = 0.7) -> np.ndarray:
    """Bright bouncy marimba/kalimba pluck."""
    n = int((dur_s + 0.22) * SR)
    t = np.arange(n, dtype=np.float64) / SR
    f0 = mtof(midi)
    env = (1.0 - np.exp(-t / 0.0025)) * np.exp(-t * 10.5)
    y = (
        1.00 * np.sin(2 * np.pi * f0 * t)
        + 0.30 * np.sin(2 * np.pi * (f0 * 2.0) * t) * np.exp(-t * 16.0)
        + 0.18 * np.sin(2 * np.pi * (f0 * 3.98) * t) * np.exp(-t * 34.0)
    )
    return y * env * vel * 0.16


def groovy_bass(midi: float, dur_s: float, vel: float = 0.8) -> np.ndarray:
    """Punchy fingered/synth funk bass with harmonic pluck envelope."""
    total_s = dur_s + 0.12
    n = int(total_s * SR)
    t = np.arange(n, dtype=np.float64) / SR
    f0 = mtof(midi)
    att = np.minimum(1.0, t / 0.008)
    rel = np.where(t > dur_s, np.exp(-(t - dur_s) * 16.0), 1.0)
    # Fast harmonic pluck on attack -> warm sub hold
    y = (
        1.00 * np.sin(2 * np.pi * f0 * t) * np.exp(-t * 1.1)
        + 0.52 * np.sin(2 * np.pi * (f0 * 2.0) * t) * np.exp(-t * 4.5)
        + 0.24 * np.sin(2 * np.pi * (f0 * 3.0) * t) * np.exp(-t * 9.0)
        + 0.10 * np.sin(2 * np.pi * (f0 * 4.0) * t) * np.exp(-t * 14.0)
    )
    return y * att * rel * vel * 0.30


def drum_kick() -> np.ndarray:
    n = int(0.18 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    freq = 128.0 * np.exp(-t * 36.0) + 50.0
    phase = 2 * np.pi * np.cumsum(freq) / SR
    click = np.sin(2 * np.pi * 1800.0 * t) * np.exp(-t * 160.0) * 0.18
    body = np.sin(phase) * np.minimum(1.0, t / 0.002) * np.exp(-t * 15.0)
    return (body + click) * 0.38


def drum_snare(rng: np.random.Generator, accent: float = 1.0) -> np.ndarray:
    n = int(0.16 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    tone = (np.sin(2 * np.pi * 195.0 * t) + 0.5 * np.sin(2 * np.pi * 340.0 * t)) * np.exp(-t * 28.0) * 0.42
    noise = rng.standard_normal(n)
    sos = signal.butter(2, [1200.0 / (0.5 * SR), 6800.0 / (0.5 * SR)], btype="band", output="sos")
    snappy = signal.sosfilt(sos, noise) * np.exp(-t * 22.0) * 0.85
    return (tone + snappy) * 0.28 * accent


def drum_hat(rng: np.random.Generator, open_hat: bool = False, vel: float = 1.0) -> np.ndarray:
    dur = 0.20 if open_hat else 0.045
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    noise = rng.standard_normal(n)
    sos = signal.butter(2, 6500.0 / (0.5 * SR), btype="high", output="sos")
    decay = 16.0 if open_hat else 90.0
    h = signal.sosfilt(sos, noise) * np.exp(-t * decay)
    return h * (0.14 if open_hat else 0.11) * vel


def drum_shaker(rng: np.random.Generator, vel: float = 0.7) -> np.ndarray:
    n = int(0.035 * SR)
    t = np.arange(n, dtype=np.float64) / SR
    noise = rng.standard_normal(n)
    sos = signal.butter(2, [3800.0 / (0.5 * SR), 9200.0 / (0.5 * SR)], btype="band", output="sos")
    env = np.sin(np.pi * t / 0.035) ** 1.4
    return signal.sosfilt(sos, noise) * env * 0.065 * vel


def transition_riser(rng: np.random.Generator, dur_s: float = 0.85) -> np.ndarray:
    """Short uplifting filtered white-noise sweep into scene drops."""
    n = int(dur_s * SR)
    t = np.arange(n, dtype=np.float64) / SR
    noise = rng.standard_normal(n)
    sos_low = signal.butter(2, 3200.0 / (0.5 * SR), btype="low", output="sos")
    sos_hi = signal.butter(2, 650.0 / (0.5 * SR), btype="high", output="sos")
    sw = signal.sosfilt(sos_low, signal.sosfilt(sos_hi, noise))
    env = (t / dur_s) ** 2.4 * np.where(t > dur_s - 0.02, np.linspace(1, 0, len(t)), 1.0)
    return sw * env * 0.14


def tight_reverb(stereo: np.ndarray, wet: float = 0.14) -> np.ndarray:
    """Tight modern studio room reverb to keep groove snappy."""
    n = len(stereo)
    out = np.zeros_like(stereo)
    delays_l = [1103, 1277, 1429, 1559]
    delays_r = [1123, 1301, 1451, 1583]
    gains = [0.64, 0.62, 0.60, 0.58]
    for ch, dlist in enumerate((delays_l, delays_r)):
        inp = stereo[:, ch]
        acc = np.zeros(n, dtype=np.float64)
        for d, g in zip(dlist, gains):
            b = np.zeros(d + 1, dtype=np.float64)
            b[d] = 1.0
            a = np.zeros(d + 1, dtype=np.float64)
            a[0] = 1.0
            a[d] = -g
            acc += signal.lfilter(b, a, inp)
        sos = signal.butter(2, 4200.0 / (0.5 * SR), btype="low", output="sos")
        out[:, ch] = signal.sosfilt(sos, acc * 0.25)
    return (1.0 - wet) * stereo + wet * out


def swing_time(beat_sixteenth: int) -> float:
    """Subtle 16th swing for Nu-Jazz bounce."""
    s = beat_sixteenth * SIXTEENTH
    if beat_sixteenth % 2 == 1:
        s += 0.011
    return s


def build_soundtrack() -> np.ndarray:
    rng = np.random.default_rng(20261124)
    buf = np.zeros((N_SAMPLES, 2), dtype=np.float64)

    # Bar boundaries matching scene.html (120 BPM = 2.0 s/bar):
    # Act 1: 0..4    (0..8s)    Kinetic Hook
    # Act 2: 4..12   (8..24s)   Core Animation 1: Prefix Cache & One-Forward
    # Act 3: 12..21  (24..42s)  Core Animation 2: KV Branch Translation
    # Act 4: 21..33  (42..66s)  Demo 1: Echo Decoder & Ctrl CN->EN
    # Act 5: 33..41  (66..82s)  Demo 2: Glosses, Learned & Practice
    # Act 6: 41..53  (82..106s) Demo 3: Browser Extension (Web/YT/LAN)
    # Act 7: 53..56  (106..112s)Results & Closing

    prog_bright = [
        (F2, [F3, A3, C4, E4, G4],  [A4, C5, E5, G5, A5]),
        (G2, [G3, B3, D4, E4, A4],  [B4, D5, E5, G5, B5]),
        (E2, [E3, G3, B3, D4, G4],  [G4, B4, D5, G5, E5]),
        (A2, [A3, C4, E4, G4, B4],  [C5, E5, G5, A5, B5]),
    ]
    prog_groove = [
        (F2, [F3, A3, C4, E4, G4],  [C5, E5, G5, A5, F5]),
        (D2, [D3, F3, A3, C4, E4],  [A4, C5, E5, F5, A5]),
        (G2, [G3, B3, D4, F4, A4],  [B4, D5, F5, A5, G5]),
        (C2, [C3, G3, B3, D4, E4],  [G4, B4, D5, E5, G5]),
    ]
    prog_tech = [
        (A1, [A2, E3, G3, B3, C4],  [E4, G4, A4, B4, C5, E5]),
        (F1, [F2, C3, E3, G3, A3],  [C4, E4, G4, A4, C5, E5]),
        (D2, [D3, A3, C4, E4, F4],  [A4, C5, E5, F5, A5]),
        (E1, [E2, B2, D3, Gs3, B3], [E4, Gs4, B4, D5, E5]),
    ]
    prog_climax = [
        (F2, [F3, A3, C4, E4, G4],  [C5, E5, G5, A5, C6]),
        (G2, [G3, B3, D4, F4, A4],  [D5, F5, A5, B5, D6]),
        (E2, [E3, G3, B3, D4, G4],  [B4, D5, G5, B5, E5]),
        (A2, [A3, C4, E4, G4, B4],  [C5, E5, G5, B5, C6]),
    ]

    kick = drum_kick()

    # Crisp bouncy Rhodes comp rhythm (in 16th steps): stabs on 0, 3, 6, 10, 14
    stab_steps = [(0, 0.22, 0.92), (3, 0.16, 0.72), (6, 0.24, 0.86), (10, 0.18, 0.78), (14, 0.14, 0.68)]
    bass_pattern = [(0, 0.34, 0, 0.95), (3, 0.20, 12, 0.76), (6, 0.30, 0, 0.85), (10, 0.22, 7, 0.78), (14, 0.18, 12, 0.82)]

    for bar in range(TOTAL_BARS):
        t0 = bar * BAR
        is_drop = bar in (4, 12, 21, 33, 41, 53)
        is_pre_drop = bar in (3, 11, 20, 32, 40, 52)

        if bar < 4:
            chord = prog_bright[bar % 4]
            energy = 0.76 + 0.05 * bar
        elif bar < 12:
            chord = prog_tech[(bar - 4) % 4]
            energy = 0.90
        elif bar < 21:
            chord = prog_climax[(bar - 12) % 4]
            energy = 0.94
        elif bar < 33:
            chord = prog_groove[(bar - 21) % 4]
            energy = 0.88
        elif bar < 41:
            chord = prog_bright[(bar - 33) % 4]
            energy = 0.92
        elif bar < 53:
            chord = prog_groove[(bar - 41) % 4] if (bar - 41) < 8 else prog_climax[(bar - 41) % 4]
            energy = 0.96
        else:
            # Final 3-bar slam + outro (53..56)
            chord = prog_bright[(bar - 53) % 4]
            energy = 1.00 if bar < 54 else 0.78

        bass_root, stabs, arp = chord

        # Final outro stinger on bar 54, then decay cleanly through bar 55
        if bar == 54:
            for idx, m in enumerate([C3, G3, B3, D4, E4, G4, B4]):
                rn = rhodes_note(m, 2.8, vel=0.82)
                add_stereo(buf, t0 + idx * 0.028, rn, pan=-0.35 + 0.11 * idx, gain=0.95)
            add_stereo(buf, t0, groovy_bass(C2, 2.4, vel=0.9), pan=0.0, gain=1.0)
            add_stereo(buf, t0, kick, pan=0.0, gain=0.95)
            add_stereo(buf, t0, drum_hat(rng, open_hat=True, vel=1.0), pan=0.2, gain=1.0)
            for i, m in enumerate([C5, E5, G5, B5, D6]):
                add_stereo(buf, t0 + i * 0.09, marimba_pluck(m, dur_s=0.5, vel=0.75), pan=-0.2 + 0.1 * i, gain=0.85)
            continue
        if bar == 55:
            continue

        # 1. Bouncy Rhodes chord stabs
        for step, dur, vel in stab_steps:
            st = swing_time(step)
            for i, m in enumerate(stabs):
                rn = rhodes_note(m, dur, vel=vel * energy)
                add_stereo(buf, t0 + st + i * 0.006, rn, pan=-0.32 + 0.16 * i, gain=0.82)

        # 2. Syncopated bass groove
        if bar >= 1:
            for step, dur, offset, vel in bass_pattern:
                bn = groovy_bass(bass_root + offset, dur, vel=vel * energy)
                add_stereo(buf, t0 + swing_time(step), bn, pan=0.0, gain=0.95)

        # 3. Catchy marimba/kalimba 16th/8th melodic hook
        hook_steps = [0, 2, 3, 5, 6, 8, 10, 11, 13, 14] if (4 <= bar < 21 or bar >= 45) else [0, 2, 4, 6, 7, 10, 12, 14]
        for idx, step in enumerate(hook_steps):
            m = arp[(idx + bar * 2) % len(arp)]
            if (12 <= bar < 21) and idx % 4 == 2:
                m += 12
            vel = (0.85 if step % 4 == 0 else 0.62) * energy
            mp = marimba_pluck(m, dur_s=0.22, vel=vel)
            pan = math.sin((idx / len(hook_steps)) * 2 * math.pi) * 0.45
            add_stereo(buf, t0 + swing_time(step), mp, pan=pan, gain=0.78)

        # 4. Punchy drums & groove
        if bar >= 1:
            # Kick on 1, 2&, 3, and occasional 4&
            add_stereo(buf, t0, kick, pan=0.0, gain=0.92 * energy)
            if bar >= 4:
                add_stereo(buf, t0 + swing_time(6), kick, pan=0.0, gain=0.72 * energy)
            add_stereo(buf, t0 + BEAT * 2.0, kick, pan=0.0, gain=0.88 * energy)

            # Snare on 2 and 4 (+ syncopated ghost on 14 before drops)
            add_stereo(buf, t0 + BEAT * 1.0, drum_snare(rng, 0.95 * energy), pan=-0.05, gain=0.90)
            add_stereo(buf, t0 + BEAT * 3.0, drum_snare(rng, 1.00 * energy), pan=0.05, gain=0.92)
            if is_pre_drop:
                for fill_step in (12, 13, 14, 15):
                    add_stereo(buf, t0 + swing_time(fill_step), drum_snare(rng, 0.55 + 0.12 * (fill_step - 12)), pan=-0.15 + 0.1 * (fill_step - 12), gain=0.85)

            # Lively 16th shaker + crisp hi-hats
            for s in range(16):
                st = swing_time(s)
                if s % 2 == 0:
                    oh = (s == 14 and bar % 2 == 1)
                    add_stereo(buf, t0 + st, drum_hat(rng, open_hat=oh, vel=(0.95 if s % 4 == 2 else 0.68) * energy), pan=0.26, gain=0.85)
                else:
                    add_stereo(buf, t0 + st, drum_shaker(rng, vel=0.75 * energy), pan=-0.28, gain=0.85)

        # 5. Scene-drop risers & crashes
        if is_pre_drop:
            riser = transition_riser(rng, dur_s=0.9)
            add_stereo(buf, t0 + BAR - 0.9, riser, pan=0.0, gain=0.95)
        if is_drop:
            add_stereo(buf, t0, drum_hat(rng, open_hat=True, vel=1.15), pan=0.0, gain=1.0)

    # Tight studio room reverb
    buf = tight_reverb(buf, wet=0.14)

    # Quick crisp fade-in (0.05s) and clean fade-out on final 1.2s
    fi_n = int(0.05 * SR)
    fo_n = int(1.2 * SR)
    buf[:fi_n] *= np.linspace(0.0, 1.0, fi_n)[:, None]
    buf[-fo_n:] *= np.linspace(1.0, 0.0, fo_n)[:, None] ** 1.5

    # Loudness polish & soft limiter to -1.0 dBFS
    peak = float(np.max(np.abs(buf)))
    if peak > 1e-6:
        target_peak = 10.0 ** (-1.0 / 20.0)
        buf = np.tanh(buf / peak * 1.45) / math.tanh(1.45) * target_peak

    return buf.astype(np.float32)


def main() -> None:
    out_path = Path(__file__).resolve().parent / "tmp" / "soundtrack.wav"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    audio = build_soundtrack()
    sf.write(str(out_path), audio, SR, subtype="PCM_24")
    rms_db = 20.0 * math.log10(float(np.sqrt(np.mean(audio.astype(np.float64) ** 2))) + 1e-12)
    peak_db = 20.0 * math.log10(float(np.max(np.abs(audio))) + 1e-12)
    print(f"Wrote {out_path} | duration={len(audio)/SR:.3f}s | sr={SR} | ch=2 | rms={rms_db:.2f}dBFS | peak={peak_db:.2f}dBFS")


if __name__ == "__main__":
    main()
