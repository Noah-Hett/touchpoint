#!/usr/bin/env python3
"""Regenerate every figure and table in the lab book from the raw recordings.

Usage: python3 labbook/make_figures.py
Reads  ./recordings/*.wav  (fetched from the board with ./bela.sh fetch)
Writes ./labbook/figures/*.png  and  ./labbook/tables.md

All numbers use the methods described in the lab book's "Analysis methods" section:
  - analog readings are converted to mV (1.0 full scale = 4096 mV)
  - band levels: Hann-windowed periodogram, scaled so the bands sum to the signal variance
  - tap band: 60 Hz - 1 kHz, zero-phase FFT band-pass (sharp below 60 Hz to reject 50 Hz hum,
    raised-cosine taper 1.0-1.5 kHz to avoid ringing)
  - noise: robust RMS (1.4826 x median absolute deviation) of the band-passed signal
  - tap events: peaks of the band-passed signal that exceed 5x noise (14 dB) and are the largest
    within +/-0.25 s; margin = 20 log10(peak / noise); first and last 0.25 s ignored
"""
import sys
import warnings
import re
import os
import shutil
import struct
import tempfile
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from plot_wav import read_wav, plot_recording  # noqa: E402

REC = Path(os.environ["REC_DIR"]) if os.environ.get("REC_DIR") else ROOT / "recordings"   # REC_DIR: run on another copy
FIG = ROOT / "labbook" / "figures"
FULL_SCALE_MV = 4096.0
TAP_BAND = (60, 1000)
PASS_DB = 30.0
CANDIDATE_X = 5.0

plt.rcParams.update({"figure.dpi": 120, "font.size": 10, "axes.grid": True, "grid.alpha": 0.3})


def load(name, analog=True, ch=0):
    x, rate = read_wav(REC / f"piezo-{name}.wav")
    v = x[:, ch] * (FULL_SCALE_MV if analog else 1.0)
    return v - np.median(v), rate


def bandpass(v, rate, lo, hi, taper=1.5):
    """Zero-phase band-pass: sharp below lo, raised-cosine roll-off from hi to taper*hi."""
    F = np.fft.rfft(v)
    f = np.fft.rfftfreq(len(v), 1 / rate)
    gain = np.ones_like(f)
    gain[f < lo] = 0
    roll = (f > hi) & (f < taper * hi)
    gain[roll] = 0.5 * (1 + np.cos(np.pi * (f[roll] - hi) / ((taper - 1) * hi)))
    gain[f >= taper * hi] = 0
    return np.fft.irfft(F * gain, len(v))


def band_levels(seg, rate):
    """RMS in each band (same units as seg), from a Hann periodogram scaled to the segment variance."""
    q = seg - seg.mean()
    P = np.abs(np.fft.rfft(q * np.hanning(len(q)))) ** 2
    P = P / P.sum() * np.mean(q ** 2)
    f = np.fft.rfftfreq(len(q), 1 / rate)
    band = lambda lo, hi: np.sqrt(P[(f >= lo) & (f < hi)].sum())
    harm = np.sqrt(sum(P[(f >= 50 * k - 2) & (f <= 50 * k + 2)].sum() for k in range(2, 11)))
    return {"rms": np.sqrt(np.mean(q ** 2)), "hum50": band(45, 55), "harm": harm,
            "tap": band(*TAP_BAND), "1-5k": band(1000, 5000), "5-22k": band(5000, rate / 2)}


def welch_db(seg, rate, n=8192):
    """Averaged spectrum in dB re 1 mV/sqrt(Hz)."""
    w = np.hanning(n)
    segs = [seg[i:i + n] - seg[i:i + n].mean() for i in range(0, len(seg) - n, n // 2)]
    P = np.mean([np.abs(np.fft.rfft(s * w)) ** 2 for s in segs], axis=0) * 2 / (rate * np.sum(w ** 2))
    return np.fft.rfftfreq(n, 1 / rate), 10 * np.log10(P + 1e-20)


def robust_noise(y):
    return 1.4826 * np.median(np.abs(y - np.median(y)))


def tap_events(y, rate, noise, t0=0.0, t1=None, x=CANDIDATE_X, half_window=0.25, edge=0.25):
    """Peaks above x*noise that are the largest within +/-half_window. Returns (time, peak, margin dB)."""
    env = np.abs(y)
    a = max(int(t0 * rate), int(edge * rate))
    b = min(int((t1 if t1 is not None else len(y) / rate) * rate), len(y) - int(edge * rate))
    h = int(half_window * rate)
    out = []
    i = a
    while i < b:
        if env[i] > x * noise:
            j = i + int(np.argmax(env[i:min(i + h, len(y))]))
            lo, hi = max(0, j - h), min(len(y), j + h)
            if env[j] >= env[lo:hi].max() and a <= j < b:
                out.append((j / rate, env[j], 20 * np.log10(env[j] / noise)))
            i = j + h
        else:
            i += 1
    return out


def save(fig, name):
    fig.savefig(FIG / name, dpi=120)
    plt.close(fig)
    print(f"  figures/{name}")


tables = []


def table(title, header, rows, note=None):
    lines = [f"### {title}", "", "| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    if note:
        lines += ["", note]
    tables.append("\n".join(lines) + "\n")


# ---------------------------------------------------------------------------
def fig_synthetic():
    """Analysis-tool validation: a synthetic decaying 850 Hz 'tap' in noise."""
    rate = 44100
    t = np.arange(3 * rate) / rate
    rng = np.random.default_rng(0)
    x = 0.001 * rng.standard_normal(len(t))
    m = t > 1.2
    x[m] += 0.5 * np.exp(-(t[m] - 1.2) * 30) * np.sin(2 * np.pi * 850 * (t[m] - 1.2))
    d = x.astype("<f4").tobytes()
    fmt = struct.pack("<HHIIHH", 3, 1, rate, rate * 4, 4, 32)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "synthetic-850Hz-tap.wav"
        p.write_bytes(b"RIFF" + struct.pack("<I", 36 + len(d)) + b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt
                      + b"data" + struct.pack("<I", len(d)) + d)
        fig, _, dom = plot_recording(p, FIG / "fig01_synthetic_validation.png")
        plt.close(fig)
    print(f"  figures/fig01_synthetic_validation.png (detected {dom:.0f} Hz, expected 850 Hz)")


def figs_four_panel():
    for name, out in [("20261030-183403", "fig02_audio_no_ground.png"),
                      ("20261030-183658", "fig03_audio_intermittent_ground.png"),
                      ("20261102-225938", "fig04_audio_first_clean.png"),
                      ("20261102-231919", "fig05_analog_first_biased.png")]:
        fig, _, _ = plot_recording(REC / f"piezo-{name}.wav", FIG / out)
        plt.close(fig)
        print(f"  figures/{out}")


def audio_tables():
    rows = []
    for name, label in [("20261030-183258", "R01 piezo not on input L"),
                        ("20261030-183403", "R02 signal wire only (no ground)"),
                        ("20261030-183658", "R03 ground intermittent"),
                        ("20261102-225938", "R04 ground fixed (first clean)")]:
        v, rate = load(name, analog=False)
        q = v[int(2 * rate):int(5 * rate)]
        lv = band_levels(q, rate)
        db = lambda a: f"{20 * np.log10(a + 1e-12):.1f}"
        raw = read_wav(REC / f"piezo-{name}.wav")[0][:, 0]
        clipped = np.mean(np.abs(raw) > 0.99) * 100
        rows.append([label, db(lv["rms"]), db(lv["hum50"]), db(np.max(np.abs(v))), f"{clipped:.1f}"])
    table("T1  Audio input (day 1–2): background level, 2–5 s", ["Recording", "Background RMS (dBFS)",
          "50 Hz (dBFS)", "Peak (dBFS)", "Samples clipped (%)"], rows,
          "Audio input L, +10 dB input gain. dBFS = relative to the codec's full scale.")

    v, rate = load("20261102-225938", analog=False)
    y = bandpass(v, rate, *TAP_BAND)
    n = robust_noise(y)
    ev = [e for e in tap_events(y, rate, n, 0.5, 18.5) if e[2] > 30]
    table("T2  R04 first clean audio recording: taps", ["Time (s)", "Peak (full scale)", "Margin (dB)"],
          [[f"{t:.2f}", f"{p:.3f}", f"{m:.1f}"] for t, p, m in ev],
          f"Tap-band noise {n:.5f} of full scale; events above 30 dB listed.")


def fig_noise_sources():
    runs = [("20261102-232510", "A1  100 k bias, no piezo", (0.5, 8.5)),
            ("20261102-232858", "A2  100 k bias + piezo", (0.5, 4.5)),
            ("20261102-233529", "H5  100 k bias + piezo (hum test, clean)", (0.5, 13.5)),
            ("20261102-235132", "A0  1 k bias, no piezo, charger", (0.5, 8.5)),
            ("20261102-235706", "A0c 1 k bias, no piezo, battery", (0.5, 8.5)),
            ("20261102-235823", "A0d 1 k bias, no piezo, charger again", (0.5, 8.5)),
            ("20261103-003752", "G0  LM358 x5, no piezo", (0.5, 8.5))]
    rows, spectra = [], []
    for name, label, (a, b) in runs:
        v, rate = load(name)
        seg = v[int(a * rate):int(b * rate)]
        lv = band_levels(seg, rate)
        rows.append([label, f"{a}–{b}", f"{lv['rms']:.3f}", f"{lv['hum50']:.3f}", f"{lv['harm']:.3f}",
                     f"{lv['tap']:.3f}", f"{lv['1-5k']:.3f}", f"{lv['5-22k']:.3f}"])
        spectra.append((label, *welch_db(seg, rate)))
    table("T3  Noise-source tests (no tapping): band levels in mV RMS",
          ["Run", "Window (s)", "Total", "50 Hz", "100–500 Hz harmonics", "Tap band 60 Hz–1 kHz", "1–5 kHz", "5–22 kHz"],
          rows, "Converter step (1 LSB) = 0.0625 mV. G0 is measured at the op-amp output (gain 5).")

    fig, ax = plt.subplots(1, 2, figsize=(14, 5), constrained_layout=True)
    for label, f, db in spectra:
        if label.startswith(("A1", "A2", "A0 ", "A0c", "A0d")):
            ax[0].semilogx(f[1:], db[1:], lw=0.8, label=label)
    ax[0].axvspan(*TAP_BAND, color="k", alpha=0.06, label="tap band")
    ax[0].set(title="Background spectra, no tapping", xlabel="Frequency (Hz)",
              ylabel="dB re 1 mV/√Hz", xlim=(10, 22050))
    ax[0].legend(fontsize=8)
    labels = [r[0].split()[0] for r in rows]
    cols = [("50 Hz", 3), ("Tap band", 5), ("5–22 kHz", 7)]
    xs = np.arange(len(rows))
    for k, (name, c) in enumerate(cols):
        ax[1].bar(xs + (k - 1) * 0.27, [float(r[c]) for r in rows], 0.27, label=name)
    ax[1].set(yscale="log", title="Band levels (mV RMS)", xticks=xs, xticklabels=labels, ylabel="mV RMS")
    ax[1].axhline(0.0625, color="k", ls=":", lw=1, label="1 LSB")
    ax[1].legend(fontsize=8)
    save(fig, "fig06_noise_sources.png")


def fig_hum_faults():
    runs = [("20261102-232604", "A2 try 1: ground not connected"),
            ("20261102-232707", "A2 try 2: bad contact"),
            ("20261102-232858", "A2 try 3: clean"),
            ("20261102-233215", "H3: untouched, loose resistor"),
            ("20261102-233400", "H4: untouched, loose resistor"),
            ("20261102-233529", "H5: untouched, clean")]
    fig, ax = plt.subplots(figsize=(12, 5), constrained_layout=True)
    rows = []
    for name, label in runs:
        v, rate = load(name)
        per = [band_levels(v[s * rate:(s + 1) * rate], rate)["hum50"] for s in range(int(len(v) / rate))]
        ax.semilogy(np.arange(len(per)) + 0.5, per, "o-", ms=3, label=label)
        rows.append([label, f"{min(per):.2f}", f"{np.median(per):.2f}", f"{max(per):.2f}"])
    ax.set(title="50 Hz hum per second, piezo connected and untouched", xlabel="Time (s)", ylabel="50 Hz level (mV RMS)")
    ax.legend(fontsize=8)
    save(fig, "fig07_hum_vs_connection_quality.png")
    table("T4  Hum with good vs faulty connections (50 Hz, mV RMS per 1 s window)",
          ["Run", "Min", "Median", "Max"], rows)

    v, rate = load("20261102-232707")
    t = np.arange(len(v)) / rate
    fig, ax = plt.subplots(2, 1, figsize=(12, 6), constrained_layout=True)
    ax[0].plot(t, v, lw=0.4)
    ax[0].set(title="A2 try 2: hum bursts below the bias only (bad contact)", xlabel="Time (s)", ylabel="mV from bias")
    i = int(np.argmin(v[:3 * rate]))
    s = slice(max(0, i - int(0.1 * rate)), i + int(0.1 * rate))
    ax[1].plot((np.arange(len(v))[s] - i) / rate * 1000, v[s], lw=0.6)
    ax[1].set(title="Zoom: 20 ms period (50 Hz), one-sided", xlabel="ms", ylabel="mV from bias")
    save(fig, "fig08_one_sided_hum.png")


def fig_test_b_first():
    v, rate = load("20261102-232949")
    t = np.arange(len(v)) / rate
    y = bandpass(v, rate, 150, 5000)
    fig, ax = plt.subplots(2, 1, figsize=(12, 6), constrained_layout=True, sharex=True)
    ax[0].plot(t, v, lw=0.4)
    ax[0].set(title="Test B try 1 (resistor loose): raw", ylabel="mV from bias")
    ax[1].plot(t, y, lw=0.4, color="C1")
    ax[1].set(title="150 Hz – 5 kHz", xlabel="Time (s)", ylabel="mV")
    save(fig, "fig09_testB_try1_hum_swells.png")


def fig_disconnected():
    fig, ax = plt.subplots(figsize=(10, 5), constrained_layout=True)
    for name, label, (a, b) in [("20261102-232510", "A1  piezo deliberately disconnected", (0.5, 8.5)),
                                ("20261102-233529", "H5  piezo connected", (0.5, 13.5)),
                                ("20261102-233839", "Test B try 2", (0.5, 28))]:
        v, rate = load(name)
        f, db = welch_db(v[int(a * rate):int(b * rate)], rate)
        ax.semilogx(f[1:], db[1:], lw=0.8, label=label)
    ax.set(title="Test B try 2 has the 'piezo disconnected' signature", xlabel="Frequency (Hz)",
           ylabel="dB re 1 mV/√Hz", xlim=(10, 22050))
    ax.legend()
    save(fig, "fig10_disconnected_signature.png")


def tap_figure(name, title, windows, fname, extra_note=None):
    v, rate = load(name)
    t = np.arange(len(v)) / rate
    y = bandpass(v, rate, *TAP_BAND)
    n = robust_noise(y)
    fig, ax = plt.subplots(2, 1, figsize=(12, 6), constrained_layout=True, sharex=True)
    ax[0].plot(t, v, lw=0.4)
    ax[0].set(title=f"{title}: raw", ylabel="mV from bias")
    ax[1].plot(t, y, lw=0.4, color="C1")
    ax[1].axhline(n * 10 ** (PASS_DB / 20), color="g", ls="--", lw=0.8, label="30 dB pass mark")
    ax[1].axhline(-n * 10 ** (PASS_DB / 20), color="g", ls="--", lw=0.8)
    for (a, b, lab) in windows:
        for k in ax:
            k.axvspan(a, b, color="k", alpha=0.05)
        ax[0].text((a + b) / 2, ax[0].get_ylim()[1], lab, ha="center", va="top", fontsize=8)
    ax[1].set(title=f"60 Hz – 1 kHz (noise {n:.3f} mV RMS)", xlabel="Time (s)", ylabel="mV")
    ax[1].legend(loc="lower right", fontsize=8)
    save(fig, fname)
    rows = []
    for (a, b, lab) in windows:
        for tt, pk, m in tap_events(y, rate, n, a, b):
            rows.append([lab, f"{tt:.2f}", f"{pk:.2f}", f"{m:.1f}", "pass" if m >= PASS_DB else "fail"])
    return n, rows


def taps_tables():
    n, rows = tap_figure("20261102-234249", "Soft taps, no op-amp (Test B try 3)",
                         [(0, 3, "still"), (3, 13, "soft 250 mm"), (13, 28, "soft 30 mm")],
                         "fig11_soft_taps_no_opamp.png")
    table("T5  Soft taps, no op-amp (Test B try 3)", ["Window", "Time (s)", "Peak (mV)", "Margin (dB)", "≥ 30 dB"],
          rows, f"Tap-band noise {n:.3f} mV RMS. Events = peaks above 5x noise (14 dB), largest within ±0.25 s. "
                "Events in the 'still' window are movement, not taps.")
    n, rows = tap_figure("20261102-234507", "Loud taps, no op-amp (benchmark)",
                         [(0, 3, "still"), (3, 8, "loud 250 mm"), (8, 14, "loud 30 mm")],
                         "fig12_loud_taps_no_opamp.png")
    table("T6  Loud taps, no op-amp (benchmark)", ["Window", "Time (s)", "Peak (mV)", "Margin (dB)", "≥ 30 dB"],
          rows, f"Tap-band noise {n:.3f} mV RMS.")
    n, rows = tap_figure("20261103-004117", "LM358 stage, piezo on the wrong node: loud taps",
                         [(0, 2, "still"), (2, 7.5, "loud 250 mm")], "fig13_opamp_miswired.png")
    table("T7  LM358 stage, piezo miswired (on Vref side of 100 k)", ["Window", "Time (s)", "Peak (mV)", "Margin (dB)",
          "≥ 30 dB"], rows, f"Tap-band noise {n:.3f} mV RMS.")
    n, rows = tap_figure("20261103-004254", "LM358 stage, wiring fixed: loud taps, then music playing",
                         [(0.5, 3.2, "loud 250 mm"), (3.5, 14, "music in room, no taps")], "fig14_opamp_loud_and_music.png")
    table("T8  LM358 stage: loud taps, then background music", ["Window", "Time (s)", "Peak (mV)", "Margin (dB)",
          "≥ 30 dB"], rows, f"Tap-band noise {n:.3f} mV RMS. Every event in the music window is a false trigger.")
    n, rows = tap_figure("20261103-004436", "LM358 stage: soft taps",
                         [(0, 3.5, "still"), (3.5, 7.5, "soft 250 mm"), (8.5, 11.5, "soft 30 mm"),
                          (18.5, 25.5, "not taps (handling?)")], "fig15_opamp_soft_taps.png")
    table("T9  LM358 stage: soft taps", ["Window", "Time (s)", "Peak (mV)", "Margin (dB)", "≥ 30 dB"], rows,
          f"Tap-band noise {n:.3f} mV RMS.")


def fig_snr_comparison():
    groups = []
    for name, a, b, label in [("20261102-234249", 3, 13, "soft 250 mm\nno op-amp"),
                              ("20261103-004436", 3.5, 7.5, "soft 250 mm\nLM358 x5"),
                              ("20261103-004436", 8.5, 11.5, "soft 30 mm\nLM358 x5"),
                              ("20261102-234507", 3, 8, "loud 250 mm\nno op-amp"),
                              ("20261102-234507", 8, 14, "loud 30 mm\nno op-amp")]:
        v, rate = load(name)
        y = bandpass(v, rate, *TAP_BAND)
        groups.append((label, [m for _, _, m in tap_events(y, rate, robust_noise(y), a, b)]))
    fig, ax = plt.subplots(figsize=(10, 5), constrained_layout=True)
    for k, (label, ms) in enumerate(groups):
        ax.scatter(np.full(len(ms), k) + np.linspace(-0.12, 0.12, len(ms)), ms, s=40, zorder=3)
    ax.axhline(PASS_DB, color="g", ls="--", label="30 dB pass mark")
    ax.axhline(20 * np.log10(CANDIDATE_X), color="grey", ls=":", label="detection floor (14 dB)")
    ax.set(xticks=range(len(groups)), xticklabels=[g[0] for g in groups], ylabel="Margin above tap-band noise (dB)",
           title="Tap margin by condition (each dot = one detected event)")
    ax.legend()
    save(fig, "fig16_tap_margin_comparison.png")


def fig_periodic_spikes():
    v, rate = load("20261103-004436")
    t = np.arange(len(v)) / rate
    y = bandpass(v, rate, *TAP_BAND)
    fig, ax = plt.subplots(2, 1, figsize=(12, 5), constrained_layout=True, sharex=True)
    ax[0].plot(t, v, lw=0.4)
    ax[0].set(xlim=(12, 18.5), ylim=(-20, 20), title="Periodic electrical spikes (~2.3 s apart) in the raw signal",
              ylabel="mV from bias")
    ax[1].plot(t, y, lw=0.4, color="C1")
    ax[1].set(ylim=(-20, 20), title="Same window, 60 Hz – 1 kHz: spikes removed", xlabel="Time (s)", ylabel="mV")
    save(fig, "fig17_periodic_spikes_filtered.png")


# ---------------------------------------------------------------------------
# Stage 7: two discs
DISC_SPACING_M = 0.25        # disc centre to centre
TAP_TO_FAR_M = 0.24          # taps were ~10 mm from the tapped disc


def two_channel_tables():
    runs = [("20261103-012322", "D1  both discs, disc 2 ground loose"),
            ("20261103-012629", "D2  discs disconnected (stages only)"),
            ("20261103-012620", "D2' discs disconnected, repeat"),
            ("20261103-012912", "D3  both discs, disc 2 ground reseated")]
    rows, levels = [], []
    for name, label in runs:
        for ch in range(2):
            v, rate = load(name, ch=ch)
            lv = band_levels(v[int(0.5 * rate):int(6.5 * rate)], rate)
            rows.append([label, f"in{ch} (disc {ch + 1})", f"{lv['hum50']:.3f}", f"{lv['harm']:.3f}",
                         f"{lv['tap']:.3f}", f"{lv['1-5k']:.3f}", f"{lv['5-22k']:.3f}"])
            levels.append((label.split()[0], ch, lv))
    table("T10  Two-channel quiet baseline (mV RMS, 0.5–6.5 s)",
          ["Run", "Channel", "50 Hz", "100–500 Hz harmonics", "Tap band", "1–5 kHz", "5–22 kHz"], rows,
          "LM358 x5 stages on both channels, shared Vref, no tapping.")
    fig, ax = plt.subplots(figsize=(12, 4.5), constrained_layout=True)
    xs = np.arange(len(levels))
    for k, (key, lab) in enumerate([("hum50", "50 Hz"), ("tap", "Tap band"), ("1-5k", "1–5 kHz")]):
        ax.bar(xs + (k - 1) * 0.27, [lv[key] for _, _, lv in levels], 0.27, label=lab)
    ax.set(yscale="log", xticks=xs, xticklabels=[f"{r}\nin{c}" for r, c, _ in levels], ylabel="mV RMS",
           title="Two-channel baseline: disc 2's extra hum disappears with the discs off, and after reseating its ground")
    ax.legend()
    save(fig, "fig18_two_channel_baseline.png")

    v0, rate = load("20261103-012912", ch=0)
    v1, _ = load("20261103-012912", ch=1)
    t = np.arange(len(v0)) / rate
    fig, ax = plt.subplots(2, 1, figsize=(12, 6), constrained_layout=True)
    ax[0].plot(t, v0, lw=0.4, label="in0 (disc 1)")
    ax[0].plot(t, v1, lw=0.4, alpha=0.7, label="in1 (disc 2)")
    ax[0].set(title="Both discs quiet (D3): spike bursts every ≈2.3 s on both channels at once", xlabel="Time (s)",
              ylabel="mV from bias")
    ax[0].legend()
    i = int(1.888 * rate)
    w = slice(i - int(0.009 * rate), i + int(0.036 * rate))
    tt = (np.arange(w.start, w.stop) - i) / rate * 1000
    ax[1].plot(tt, v0[w], label="in0")
    ax[1].plot(tt, v1[w], label="in1")
    ax[1].set(title="Zoom on the burst at 1.89 s", xlabel="ms", ylabel="mV from bias")
    ax[1].legend()
    save(fig, "fig19_spike_bursts_both_channels.png")


def tap_onsets(name, k=10.0):
    """Loud taps in a two-channel run: baseline-removed signals, tapped channel and onset sample per tap."""
    x, rate = read_wav(REC / f"piezo-{name}.wav")
    v = [x[:, c] * FULL_SCALE_MV for c in range(2)]
    env = np.abs(v[0] - np.median(v[0])) + np.abs(v[1] - np.median(v[1]))
    starts = []
    for i in np.flatnonzero(env > 100):
        if not starts or i - starts[-1] > 0.3 * rate:
            starts.append(int(i))
    out = []
    for i in starts:
        pre = slice(i - int(0.03 * rate), i - int(0.005 * rate))
        d = [vv - np.median(vv[pre]) for vv in v]
        sd = [np.std(dd[pre]) for dd in d]
        ons = []
        for c in range(2):
            hit = np.flatnonzero(np.abs(d[c][i - int(0.005 * rate):i + int(0.02 * rate)]) > k * max(sd[c], 0.3))
            ons.append(i - int(0.005 * rate) + int(hit[0]))
        near = int(np.argmin(ons))
        out.append({"t": i / rate, "near": near, "far": 1 - near, "on": ons[near], "on_far": ons[1 - near],
                    "d": d, "sd": sd})
    return out, rate


def copy_gain(tap, rate, ms):
    w = slice(tap["on"], tap["on"] + int(ms / 1000 * rate))
    n, f = tap["d"][tap["near"]][w], tap["d"][tap["far"]][w]
    return float(np.dot(n, f) / np.dot(n, n)), float(np.corrcoef(n, f)[0, 1]), float(np.abs(n).max()), float(np.abs(f).max())


def crosstalk_tables_and_figures():
    rows = []
    for name, label in [("20261103-013110", "X1 shared Vref"), ("20261103-014410", "X2 separate Vrefs")]:
        taps, rate = tap_onsets(name)
        for tp in taps:
            g1, c1, n1, f1 = copy_gain(tp, rate, 1.0)
            _, _, n03, f03 = copy_gain(tp, rate, 0.3)
            rows.append([label, f"{tp['t']:.2f}", f"disc {tp['near'] + 1}", f"{n03:.1f}", f"{f03:.2f}",
                         f"{tp['sd'][tp['far']]:.2f}", f"{g1:+.3f}", f"{20 * np.log10(abs(g1)):.1f}", f"{c1:+.2f}"])
    table("T11  Crosstalk: loud taps ~10 mm from one disc, discs 250 mm apart",
          ["Run", "Time (s)", "Tapped", "Tapped peak, first 0.3 ms (mV)", "Other disc peak, first 0.3 ms (mV)",
           "Other disc pre-tap SD (mV)", "Copy gain, first 1 ms", "Copy gain (dB)", "Correlation, first 1 ms"],
          rows, "No vibration can reach the other disc within 0.3 ms (it would need > 800 m/s). Copy gain = "
                "least-squares scale of the tapped disc's signal found in the other disc's signal.")

    for name, fname, title in [("20261103-013110", "fig20_crosstalk_shared_vref.png",
                                "Shared Vref: the untapped disc shows a flipped copy, ≈1/7 the size, at the same instant"),
                               ("20261103-014410", "fig22_crosstalk_separate_vref.png",
                                "Separate Vrefs: no copy; the untapped disc stays flat until the vibration arrives")]:
        taps, rate = tap_onsets(name)
        pick = [next(tp for tp in taps if tp["near"] == 0), next(tp for tp in taps if tp["near"] == 1)]
        fig, ax = plt.subplots(1, 2, figsize=(13, 4.8), constrained_layout=True)
        for a, tp in zip(ax, pick):
            o, n, f = tp["on"], tp["near"], tp["far"]
            w = slice(o - int(0.0005 * rate), o + int((0.0015 if "shared" in fname else 0.004) * rate))
            t = (np.arange(w.start, w.stop) - o) / rate * 1000
            a.plot(t, tp["d"][n][w], lw=1.5, label=f"disc {n + 1} (tapped), in{n}")
            a.plot(t, tp["d"][f][w], lw=1.5, label=f"disc {f + 1} (not tapped), in{f}")
            if "shared" in fname:
                g = copy_gain(tp, rate, 1.0)[0]
                a.plot(t, tp["d"][f][w] / g, "--", lw=1, color="grey", label=f"disc {f + 1} ÷ ({g:+.2f})")
            a.axvline(0, color="k", lw=0.6)
            a.set(title=f"Loud tap next to disc {n + 1}", xlabel="ms after the tap first appears", ylabel="mV from bias")
            a.legend(fontsize=8)
        fig.suptitle(title)
        save(fig, fname)

    # Test 1 with the measured copy subtracted: the real arrival at the other disc
    taps, rate = tap_onsets("20261103-013110")
    pick = [taps[3], taps[6]]
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.5), constrained_layout=True)
    for a, tp in zip(ax, pick):
        o, n, f = tp["on"], tp["near"], tp["far"]
        g = copy_gain(tp, rate, 1.0)[0]
        resid = tp["d"][f] - g * tp["d"][n]
        w = slice(o - int(0.0005 * rate), o + int(0.005 * rate))
        t = (np.arange(w.start, w.stop) - o) / rate * 1000
        a.plot(t, tp["d"][f][w], lw=1, label=f"disc {f + 1} as recorded")
        a.plot(t, resid[w], lw=1.5, label=f"disc {f + 1} with the copy ({g:+.2f}×) removed")
        a.set(ylim=(-300, 300), title=f"Shared Vref, tap next to disc {n + 1}", xlabel="ms after tap onset", ylabel="mV")
        a.legend(fontsize=8)
    fig.suptitle("Removing the crosstalk copy reveals the real vibration arriving ≈1.5–2 ms later")
    save(fig, "fig21_arrival_after_crosstalk_removed.png")

    # Separate Vrefs: far-disc arrival time vs tap strength (threshold detection, 10x pre-tap SD)
    taps, rate = tap_onsets("20261103-014410")
    rows, pts = [], []
    for tp in taps:
        delay = (tp["on_far"] - tp["on"]) / rate * 1000
        peak = float(np.abs(tp["d"][tp["near"]][tp["on"]:tp["on"] + int(0.001 * rate)]).max())
        pts.append((tp["near"], peak, delay))
        rows.append([f"{tp['t']:.2f}", f"disc {tp['near'] + 1}", f"{peak:.0f}",
                     f"{tp['on_far'] - tp['on']}", f"{delay:.2f}", f"{TAP_TO_FAR_M / (delay / 1000):.0f}"])
    table("T12  Separate Vrefs: arrival at the far disc by simple threshold (10x pre-tap SD)",
          ["Time (s)", "Tapped", "Tapped peak, first 1 ms (mV)", "Delay (samples)", "Delay (ms)",
           "Apparent speed over 0.24 m (m/s)"], rows,
          "Louder taps are detected earlier at the far disc: the threshold catches faster, higher-frequency "
          "parts of the wave (bending waves in a plate are dispersive), so a simple threshold is not a reliable "
          "arrival time.")
    fig, ax = plt.subplots(figsize=(8, 4.5), constrained_layout=True)
    for n, mk in [(0, "o"), (1, "s")]:
        p = [(pk, dl) for nn, pk, dl in pts if nn == n]
        ax.scatter([a for a, _ in p], [b for _, b in p], marker=mk, s=50, label=f"tap next to disc {n + 1}")
    ax.set(xscale="log", xlabel="Tapped disc peak in first 1 ms (mV)", ylabel="Threshold-detected delay at far disc (ms)",
           title="Simple-threshold arrival time depends on how hard the tap is")
    ax.legend()
    save(fig, "fig23_threshold_delay_vs_tap_strength.png")


# ---------------------------------------------------------------------------
# Stage 8: calibration runs at known positions (distance from disc 1 centre, mm)
CAL_TAPS = 10                # protocol: 5 soft then 5 loud; later events are extras (movement, spikes)
CAL_RUNS = {"20261103-015418": 25, "20261103-015746": 75, "20261103-015918": 125, "20261103-020042": 175, "20261103-020221": 225}


def find_two_channel_taps(name, x_noise=25.0, half_window=0.3):
    """Taps in a two-channel run: peaks of the summed, noise-normalised tap-band envelopes."""
    x, rate = read_wav(REC / f"piezo-{name}.wav")
    v = [x[:, c] * FULL_SCALE_MV - np.median(x[:, c] * FULL_SCALE_MV) for c in range(2)]
    y = [bandpass(vv, rate, *TAP_BAND) for vv in v]
    noise = [robust_noise(yy) for yy in y]
    env = np.abs(y[0]) / noise[0] + np.abs(y[1]) / noise[1]
    h, edge = int(half_window * rate), int(0.25 * rate)
    taps, i = [], edge
    while i < len(env) - edge:
        if env[i] > x_noise:
            j = i + int(np.argmax(env[i:i + h]))
            if env[j] >= env[max(0, j - h):j + h].max():
                taps.append(j)
            i = j + h
        else:
            i += 1
    out = []
    for j in taps:
        a0 = j
        while a0 > edge and env[a0] > 5.0:     # walk back to where the envelope leaves the noise
            a0 -= 1
        pre = slice(a0 - int(0.05 * rate), a0 - int(0.01 * rate))
        d = [vv - np.median(vv[pre]) for vv in v]
        sd = [max(np.std(dd[pre]), 0.3) for dd in d]
        on = []
        for c in range(2):
            a = a0 - int(0.01 * rate)
            hit = np.flatnonzero(np.abs(d[c][a:j + int(0.005 * rate)]) > 10 * sd[c])
            on.append(a + int(hit[0]) if len(hit) else None)
        w = slice(a0, j + int(0.05 * rate))
        out.append({"i": j, "a0": a0, "t": j / rate, "d": d, "on": on,
                    "peak": [float(np.abs(dd[w]).max()) for dd in d],
                    "margin": [float(20 * np.log10(np.abs(yy[w]).max() / nn)) for yy, nn in zip(y, noise)]})
    return out, v, rate


def calibration_figures(only=None):
    for name, pos in CAL_RUNS.items():
        if only and name not in only:
            continue
        taps, v, rate = find_two_channel_taps(name)
        t = np.arange(len(v[0])) / rate
        fig = plt.figure(figsize=(13, 8), constrained_layout=True)
        gs = fig.add_gridspec(2, 2, height_ratios=[1, 1])
        top = fig.add_subplot(gs[0, :])
        top.plot(t, v[0], lw=0.4, label="disc 1 (in0)")
        top.plot(t, v[1], lw=0.4, alpha=0.8, label="disc 2 (in1)")
        ylim = top.get_ylim()
        for k, tp in enumerate(taps, 1):
            top.text(tp["t"], ylim[1], str(k) if k <= CAL_TAPS else f"x{k}", ha="center", va="bottom", fontsize=8,
                     color="k" if k <= CAL_TAPS else "grey")
        extra = len(taps) - CAL_TAPS
        top.set(title=f"Calibration run at {pos} mm from disc 1 ({DISC_SPACING_M * 1000:.0f} mm spacing): "
                      f"{min(len(taps), CAL_TAPS)} protocol taps" + (f", {extra} extra event(s) (x)" if extra > 0 else ""),
                xlabel="Time (s)", ylabel="mV from bias")
        top.legend(loc="lower right", fontsize=8)
        ordered = sorted(taps[:CAL_TAPS], key=lambda tp: max(tp["peak"]))
        for ax, tp, label in [(fig.add_subplot(gs[1, 0]), ordered[0], "softest"),
                              (fig.add_subplot(gs[1, 1]), ordered[-1], "loudest")]:
            starts = [o for o in tp["on"] if o is not None]
            o = min(starts) if starts else tp["a0"]
            w = slice(o - int(0.003 * rate), o + int(0.02 * rate))
            tt = (np.arange(w.start, w.stop) - o) / rate * 1000
            for c in range(2):
                ax.plot(tt, tp["d"][c][w], lw=1.3, label=f"disc {c + 1}")
                if tp["on"][c] is not None:
                    ax.axvline((tp["on"][c] - o) / rate * 1000, color=f"C{c}", ls="--", lw=0.8)
            k = taps.index(tp) + 1
            ax.set(title=f"Tap {k} ({label}): disc 1 {tp['peak'][0]:.0f} mV, disc 2 {tp['peak'][1]:.0f} mV",
                   xlabel="ms after the tap starts (dashed = each disc's threshold onset)", ylabel="mV from bias")
            ax.legend(fontsize=8)
        save(fig, f"fig_cal_{pos:03d}mm.png")
        rows = []
        for k, tp in enumerate(taps, 1):
            dl = (tp["on"][1] - tp["on"][0]) / rate * 1000 if None not in tp["on"] else None
            rows.append([k if k <= CAL_TAPS else f"x{k} (extra)", f"{tp['t']:.2f}", f"{tp['peak'][0]:.1f}", f"{tp['peak'][1]:.1f}",
                         f"{tp['margin'][0]:.0f}", f"{tp['margin'][1]:.0f}",
                         "—" if dl is None else f"{dl:+.2f}"])
        table(f"Cal {pos} mm  ({name})", ["Tap", "Time (s)", "Disc 1 peak (mV)", "Disc 2 peak (mV)",
              "Disc 1 margin (dB)", "Disc 2 margin (dB)", "Threshold onset, disc 2 − disc 1 (ms)"], rows,
              "Threshold onset = first raw sample beyond 10x pre-tap SD; '—' = not crossed (tap too soft at that disc). "
              "Not yet the chosen arrival-time method (see stage 8).")



def _xcorr(a, b, maxlag, phat=False, rate=44100, band=TAP_BAND):
    """Cross-correlation of a and b over lags -maxlag..+maxlag; returns (lag in samples, interpolated; peak NCC)."""
    n = len(a) + len(b)
    N = 1 << (n - 1).bit_length()
    R = np.conj(np.fft.rfft(a, N)) * np.fft.rfft(b, N)
    if phat:
        R = R / (np.abs(R) + 1e-12)
        f = np.fft.rfftfreq(N, 1 / rate)
        R[(f < band[0]) | (f > band[1])] = 0
    cc = np.fft.irfft(R, N)
    cc = np.concatenate([cc[-maxlag:], cc[:maxlag + 1]])
    k = int(np.argmax(cc))
    d = 0.0
    if 0 < k < len(cc) - 1:
        y0, y1, y2 = cc[k - 1], cc[k], cc[k + 1]
        den = y0 - 2 * y1 + y2
        d = 0.5 * (y0 - y2) / den if den else 0.0
    return (k - maxlag) + d, cc[k] / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12)


def _envelope(x):
    n = len(x)
    h = np.zeros(n)
    h[0] = 1
    if n % 2 == 0:
        h[n // 2] = 1
        h[1:n // 2] = 2
    else:
        h[1:(n + 1) // 2] = 2
    return np.abs(np.fft.ifft(np.fft.fft(x) * h))


XC_WINDOW_S = (0.005, 0.015)   # 5 ms before the tap start to 15 ms after
XC_MAXLAG_S = 0.003            # physical limit: 250 mm / ~100 m/s ≈ 2.5 ms


def calibration_taps():
    """All protocol taps of all calibration runs with the band-passed two-channel window around each."""
    out = []
    for name, pos in CAL_RUNS.items():
        taps, v, rate = find_two_channel_taps(name)
        yb = [bandpass(vv, rate, *TAP_BAND) for vv in v]
        for k, tp in enumerate(taps[:CAL_TAPS]):
            a0 = tp["a0"]
            w = slice(a0 - int(XC_WINDOW_S[0] * rate), a0 + int(XC_WINDOW_S[1] * rate))
            seg = [yb[c][w] - yb[c][w].mean() for c in range(2)]
            out.append({"pos": pos, "soft": k < 5, "tap": tp, "seg": seg, "rate": rate,
                        "ratio": tp["peak"][0] / tp["peak"][1]})
    return out


def arrival_methods(ct):
    """Time difference t(disc 2) - t(disc 1) in ms for each candidate method."""
    rate, seg, tp = ct["rate"], ct["seg"], ct["tap"]
    ml = int(XC_MAXLAG_S * rate)
    env = [_envelope(sg) for sg in seg]
    return {
        "threshold (raw, 10x SD)": (tp["on"][1] - tp["on"][0]) / rate * 1000 if None not in tp["on"] else np.nan,
        "cross-correlation": _xcorr(seg[0], seg[1], ml)[0] / rate * 1000,
        "GCC-PHAT": _xcorr(seg[0], seg[1], ml, phat=True, rate=rate)[0] / rate * 1000,
        "envelope cross-correlation": _xcorr(env[0] - env[0].mean(), env[1] - env[1].mean(), ml)[0] / rate * 1000,
    }


def method_comparison():
    cts = calibration_taps()
    res = [arrival_methods(ct) for ct in cts]
    P = np.array([ct["pos"] for ct in cts])
    soft = np.array([ct["soft"] for ct in cts])
    positions = sorted(set(P))
    names = list(res[0].keys())
    rows, summary = [], []
    for m in names:
        D = np.array([r[m] for r in res])
        cells = []
        for pos in positions:
            s_, l_ = D[(P == pos) & soft], D[(P == pos) & ~soft]
            cells.append(f"{np.nanmean(s_):+.2f} ± {np.nanstd(s_):.2f} / {np.nanmean(l_):+.2f} ± {np.nanstd(l_):.2f}"
                         if np.any(~np.isnan(s_)) else f"— / {np.nanmean(l_):+.2f} ± {np.nanstd(l_):.2f}")
        rows.append([m] + cells)
        ok = ~np.isnan(D)
        errs = []
        for pos in positions:                      # leave one position out: fit on the other four
            tr, te = ok & (P != pos), ok & (P == pos)
            b, a = np.polyfit(D[tr], P[tr], 1)
            errs += list(a + b * D[te] - P[te])
        errs = np.array(errs)
        b, a = np.polyfit(D[ok], P[ok], 1)
        summary.append([m, f"{ok.sum()}", f"{np.sqrt(np.mean(errs ** 2)):.1f}", f"{np.max(np.abs(errs)):.0f}",
                        f"{np.sum(np.abs(errs) <= 20)}/{len(errs)}", f"{abs(2 * b):.0f}"])
    ratio = [f"{np.median([ct['ratio'] for ct in cts if ct['pos'] == pos]):.1f}" for pos in positions]
    table("T13  Arrival-time difference t(disc 2) − t(disc 1) by method, ms (mean ± SD, soft / loud)",
          ["Method"] + [f"{p} mm" for p in positions], rows + [["Amplitude ratio disc 1 / disc 2 (median)"] + ratio],
          "Expected for a non-dispersive wave at ~140 m/s: +1.43, +0.71, 0, −0.71, −1.43 ms. Cross-correlation methods "
          "use the 60 Hz – 1 kHz band, a 20 ms window (5 ms before to 15 ms after the tap start) and lags limited to ±3 ms.")
    table("T14  Position from a straight-line fit, leave-one-position-out",
          ["Method", "Taps used", "RMS error (mm)", "Max error (mm)", "Within ±20 mm", "Implied speed (m/s)"], summary,
          "Each position is predicted from a fit to the other four, so the error reflects positions the fit has not seen.")

    fig, ax = plt.subplots(2, 2, figsize=(13, 8), constrained_layout=True, sharex=True)
    exp = (DISC_SPACING_M * 1000 - 2 * np.array(positions)) / 140.0
    for a, m in zip(ax.flat, names):
        D = np.array([r[m] for r in res])
        jit = (np.arange(len(P)) % 5 - 2) * 1.5
        a.scatter(P[soft] + jit[soft] - 3, D[soft], s=22, label="soft taps")
        a.scatter(P[~soft] + jit[~soft] + 3, D[~soft], s=22, marker="s", label="loud taps")
        a.plot(positions, exp, "k--", lw=0.8, label="ideal, 140 m/s")
        a.set(title=m, ylabel="t(disc 2) − t(disc 1) (ms)", ylim=(-5.5, 7.5))
        a.legend(fontsize=8)
    for a in ax[1]:
        a.set(xlabel="Tap position from disc 1 (mm)")
    fig.suptitle("Arrival-time difference against true position, 50 calibration taps")
    save(fig, "fig24_arrival_methods_vs_position.png")

    # Template matching: nearest stored tap signature (both channels), leave one tap out
    ml = int(0.002 * cts[0]["rate"])
    sig = [np.concatenate(ct["seg"]) for ct in cts]
    n = len(sig)
    S = np.full((n, n), -np.inf)
    for i in range(n):
        for j in range(n):
            if i != j:
                S[i, j] = _xcorr(sig[i], sig[j], ml)[1]
    pred = np.array([P[int(np.argmax(S[i]))] for i in range(n)])
    pred_soft_vs_loud = np.array([P[int(np.argmax(np.where(~soft, S[i], -np.inf)))] for i in range(n)])
    pred_loud_vs_soft = np.array([P[int(np.argmax(np.where(soft, S[i], -np.inf)))] for i in range(n)])
    conf = np.zeros((len(positions), len(positions)), int)
    for t_, p_ in zip(P, pred):
        conf[positions.index(t_), positions.index(p_)] += 1
    table("T15  Template matching (nearest stored tap, both channels), leave one tap out",
          ["Templates allowed", "Correct mark"],
          [["all other taps", f"{np.sum(pred == P)}/50"],
           ["soft taps matched against loud templates only", f"{np.sum((pred_soft_vs_loud == P) & soft)}/25"],
           ["loud taps matched against soft templates only", f"{np.sum((pred_loud_vs_soft == P) & ~soft)}/25"]],
          "Score = peak normalised cross-correlation of the concatenated two-channel windows, lags ±2 ms.")
    fig, ax = plt.subplots(figsize=(6, 5), constrained_layout=True)
    im = ax.imshow(conf, cmap="Blues")
    for i in range(len(positions)):
        for j in range(len(positions)):
            ax.text(j, i, conf[i, j], ha="center", va="center", color="w" if conf[i, j] > 5 else "k")
    ax.set(xticks=range(len(positions)), xticklabels=positions, yticks=range(len(positions)), yticklabels=positions,
           xlabel="Matched mark (mm)", ylabel="True mark (mm)", title="Template matching, leave one tap out (45/50)"
           if np.sum(pred == P) == 45 else f"Template matching, leave one tap out ({np.sum(pred == P)}/50)")
    ax.grid(False)
    save(fig, "fig25_template_matching_confusion.png")



# Sensor matching checks at the midpoint (125 mm): (recording, label, number of protocol taps)
MATCH_RUNS = [("20261103-015918", "before: original taping (C125)", 10),
              ("20261103-021243", "after: re-taped with electrical tape (M1)", 5),
              ("20261103-021545", "swap: disc leads swapped at the circuit (M2)", 5),
              ("20261103-021823", "disc 2 lead reseated, channels normal (M3)", 5)]


def sensor_match_check():
    rows, per_run = [], []
    for name, label, ntaps in MATCH_RUNS:
        taps, v, rate = find_two_channel_taps(name)
        yb = [bandpass(vv, rate, *TAP_BAND) for vv in v]
        ratios, nccs = [], []
        for tp in taps[:ntaps]:
            a0 = tp["a0"]
            w = slice(a0 - int(XC_WINDOW_S[0] * rate), a0 + int(XC_WINDOW_S[1] * rate))
            a, b = yb[0][w] - yb[0][w].mean(), yb[1][w] - yb[1][w].mean()
            ratios.append(np.abs(a).max() / np.abs(b).max())
            nccs.append(_xcorr(a, b, int(XC_MAXLAG_S * rate))[1])
        per_run.append((label, ratios, nccs))
        rows.append([label, f"{len(ratios)}", f"{np.median(ratios):.2f} ({min(ratios):.2f}–{max(ratios):.2f})",
                     f"{np.median(nccs):.2f} ({min(nccs):.2f}–{max(nccs):.2f})",
                     "pass" if 0.7 <= np.median(ratios) <= 1.4 else "fail",
                     "pass" if np.median(nccs) > 0.9 else "fail"])
    table("T16  Sensor match at the midpoint (125 mm), tap band",
          ["Run", "Taps", "Amplitude ratio in0 / in1, median (range)", "Shape correlation, median (range)",
           "Ratio 0.7–1.4", "Correlation > 0.9"], rows,
          "in0 / in1 = channel 0 ÷ channel 1. In C125, M1 and M3 that is disc 1 ÷ disc 2; in M2 the leads are swapped, so it is "
          "disc 2 ÷ disc 1. Shape correlation = peak normalised cross-correlation of the two tap-band windows, lags ±3 ms. "
          "Pass criteria set before the test.")
    fig, ax = plt.subplots(1, 2, figsize=(11, 4), constrained_layout=True)
    for k, (label, ratios, nccs) in enumerate(per_run):
        ax[0].scatter(np.full(len(ratios), k) + np.linspace(-0.1, 0.1, len(ratios)), ratios, s=40)
        ax[1].scatter(np.full(len(nccs), k) + np.linspace(-0.1, 0.1, len(nccs)), nccs, s=40)
    ax[0].axhspan(0.7, 1.4, color="g", alpha=0.1, label="pass band")
    ax[1].axhline(0.9, color="g", ls="--", label="pass mark")
    for a, yl in zip(ax, ["Amplitude ratio in0 / in1", "Shape correlation"]):
        a.set(xticks=range(len(per_run)), xticklabels=[p[0].split(":")[0] for p in per_run], ylabel=yl)
        a.legend(fontsize=8)
    fig.suptitle("Sensor match at the midpoint, before and after re-taping")
    save(fig, "fig26_sensor_match.png")



# ---------------------------------------------------------------------------
# Stages 9-10: template-matching locator, loose contact, new table, circuit upgrade
FAULT_RUNS = [("20261103-022103", 25), ("20261103-022231", 50), ("20261103-022306", 75), ("20261103-022342", 100),
              ("20261103-022412", 125), ("20261103-022448", 150), ("20261103-022524", 175), ("20261103-022558", 200),
              ("20261103-022648", 225)]
OLD_TABLE_CAL = [("20261103-024853", 25), ("20261103-024921", 50), ("20261103-024950", 75), ("20261103-025020", 100),
                 ("20261103-025052", 125), ("20261103-025122", 150), ("20261103-025204", 175), ("20261103-025240", 200),
                 ("20261103-025311", 225)]
NEW_TABLE_CAL = [("20261103-174201", 25), ("20261103-174312", 50), ("20261103-174341", 75), ("20261103-174409", 100),
                 ("20261103-174456", 125), ("20261103-174544", 150), ("20261103-174747", 175), ("20261103-174817", 200),
                 ("20261103-174846", 225)]
NEW_TABLE_CHECKS = [("20261103-023201", "old table, reference (S4)", True),
                    ("20261103-163345", "new table, other laptop charging nearby (S4)", True),
                    ("20261103-163655", "new table, after moving the charger (S4)", True),
                    ("20261103-172537", "S5 upgrade, first attempt (wiring faults)", False),
                    ("20261103-172845", "S5 upgrade, wiring fixed", True),
                    ("20261103-173003", "S5, quiet, diodes in", False),
                    ("20261103-173114", "S5, quiet, diodes out", False),
                    ("20261103-173631", "S5, quiet, diodes in again", False)]


def resting_spread(name, ch=1):
    x, rate = read_wav(REC / f"piezo-{name}.wav")
    med = [np.median(x[int(s * rate / 2):int((s + 1) * rate / 2), ch]) * FULL_SCALE_MV
           for s in range(int(2 * len(x) / rate))]
    return max(med) - min(med), min(med), max(med)


def loose_contact_table():
    rows = []
    for runs, label in [(FAULT_RUNS, "before fix"), (OLD_TABLE_CAL, "after fix")]:
        for name, mk in runs:
            sp, lo, hi = resting_spread(name)
            rows.append([label, f"{mk}", f"`{name}`", f"{lo:.0f}–{hi:.0f}", f"{sp:.1f}", "pass" if sp < 5 else "fail"])
    sp, lo, hi = resting_spread("20261103-023201")
    rows.insert(len(FAULT_RUNS), ["stability test", "125", "`20261103-023201`", f"{lo:.0f}–{hi:.0f}", f"{sp:.1f}",
                                  "pass" if sp < 5 else "fail"])
    table("T17  Disc 2 resting level during calibration runs (0.5 s medians), old table",
          ["Set", "Mark (mm)", "Recording", "Range (mV)", "Spread (mV)", "< 5 mV"], rows,
          "A loose contact on disc 2's channel made its resting level jump during loud taps; reseating it fixed it.")
    fig, ax = plt.subplots(figsize=(12, 4), constrained_layout=True)
    for runs, label, mk in [(FAULT_RUNS, "before fix", "o"), (OLD_TABLE_CAL, "after fix", "s")]:
        ax.semilogy([m for _, m in runs], [max(resting_spread(n)[0], 0.5) for n, _ in runs], mk + "-", label=label)
    ax.axhline(5, color="g", ls="--", label="pass mark (5 mV)")
    ax.set(xlabel="Calibration mark (mm), runs in recording order", ylabel="Disc 2 resting-level spread (mV)",
           title="Loose contact on disc 2's channel: resting level moved during loud taps")
    ax.legend()
    save(fig, "fig27_disc2_loose_contact.png")


def new_table_checks():
    rows, labels, hums = [], [], []
    for name, label, has_taps in NEW_TABLE_CHECKS:
        x, rate = read_wav(REC / f"piezo-{name}.wav")
        taps = find_two_channel_taps(name)[0] if has_taps else []
        t0 = taps[0]["t"] if taps else 8.5
        lv = [band_levels(x[int(0.5 * rate):int((t0 - 0.3) * rate), c] * FULL_SCALE_MV, rate) for c in range(2)]
        bias = [np.median(x[:, c]) * FULL_SCALE_MV for c in range(2)]
        nccs = []
        if taps:
            yb = [bandpass(x[:, c] * FULL_SCALE_MV - bias[c], rate, *TAP_BAND) for c in range(2)]
            for tp in taps:
                w = slice(tp["a0"] - int(XC_WINDOW_S[0] * rate), tp["a0"] + int(XC_WINDOW_S[1] * rate))
                nccs.append(_xcorr(yb[0][w] - yb[0][w].mean(), yb[1][w] - yb[1][w].mean(), int(XC_MAXLAG_S * rate))[1])
        rows.append([label, f"`{name}`", f"{bias[0]:.0f} / {bias[1]:.0f}", f"{lv[0]['hum50']:.2f} / {lv[1]['hum50']:.2f}",
                     f"{lv[0]['tap']:.2f} / {lv[1]['tap']:.2f}", f"{lv[0]['5-22k']:.2f} / {lv[1]['5-22k']:.2f}",
                     f"{np.median(nccs):.2f}" if nccs else "—"])
        labels.append(label.split(",")[0] if len(label) > 30 else label)
        hums.append((lv[0]["hum50"], lv[1]["hum50"]))
    table("T18  Health checks on the new table and the circuit upgrade (quiet part of each run)",
          ["Run", "Recording", "Bias in0 / in1 (mV)", "50 Hz (mV)", "Tap band (mV)", "5–22 kHz (mV)", "Shape match"], rows,
          "Bias ≈3380 mV on in1 = op-amp B saturated (wiring fault). Shape match = median peak NCC of the two discs' "
          "tap-band windows over the taps in that run.")
    fig, ax = plt.subplots(figsize=(12, 4.5), constrained_layout=True)
    xs = np.arange(len(hums))
    ax.bar(xs - 0.2, [h[0] for h in hums], 0.4, label="in0 (disc 1)")
    ax.bar(xs + 0.2, [h[1] for h in hums], 0.4, label="in1 (disc 2)")
    ax.set(xticks=xs, xticklabels=[f"{i + 1}" for i in xs], ylabel="50 Hz hum (mV RMS)",
           title="50 Hz hum by run (numbers = rows of T18): the new table is 5–12x worse and varies minute to minute")
    ax.legend()
    save(fig, "fig28_new_table_hum.png")



# ---------------------------------------------------------------------------
# Stage 12: S7 (MCP6004, new 20 mm discs) health checks, channels in0 (disc 1) and in3 (disc 4)
S7_CHECKS = [("20261206-191520", "S7-1: Rb 1 MΩ both, untouched"),
             ("20261206-192348", "S7-2: Rb ch 1 → 100 kΩ (ch 4 control), untouched"),
             ("20261206-192749", "S7-3: Rb ch 1 back to 1 MΩ, disc 1 leads twisted, untouched"),
             ("20261206-193050", "S7-4: as S7-3, ch 1 Rb reseated, untouched"),
             ("20261206-193341", "S7-5: control, disc 1 red lead unplugged (Rb 1 MΩ to Vref only)"),
             ("20261206-194442", "S7-6: breadboard at centre, equal leads, screw terminals, discs ≈200 mm apart"),
             ("20261206-194738", "S7-7: disc 1 replaced with a spare"),
             ("20261206-195011", "S7-8: as S7-7, nobody within 1 m (5–8.7 s, after the drift settled)", 5.0),
             ("20261206-195534", "S7-9: disc + terminal units swapped between channels (5–8.7 s)", 5.0),
             ("20261207-145911", "S7-10: tap check, quiet part (0.5–15 s)", 0.5),
             ("20261207-150406", "S7-11: tap check repeated, quiet part (0.5–9 s)", 0.5)]


QUIET_END = {"20261207-145911": 15.0, "20261207-150406": 9.0}


def s7_checks():
    rows = []
    for name, label, *t0 in S7_CHECKS:
        x, rate = read_wav(REC / f"piezo-{name}.wav")
        t0 = t0[0] if t0 else 0.5
        cells = [label, f"`{name}`"]
        per = []
        for c in (0, 3):
            v = x[int(t0 * rate):int(QUIET_END.get(name, 1e9) * rate), c] * FULL_SCALE_MV
            lv = band_levels(v, rate)
            per.append((np.median(v), np.ptp(np.convolve(v, np.ones(int(rate)) / rate, "valid")), lv))
        cells += [" / ".join(f"{p[0]:.0f}" for p in per), " / ".join(f"{p[1]:.0f}" for p in per)]
        cells += [" / ".join(f"{p[2][k]:.2f}" for p in per) for k in ("hum50", "tap", "5-22k")]
        rows.append(cells)
    table("T21  S7 health checks (in0 = disc 1 / in3 = disc 4; whole run after 0.5 s unless noted)",
          ["Run", "Recording", "Bias (mV)", "Bias drift, 1 s means (mV)", "50 Hz (mV)", "Tap band (mV)", "5–22 kHz (mV)"], rows,
          "Pass (step 12a/12d criteria, §16): 50 Hz no worse than the home check (1.19 / 1.60 mV); tap band ≤ 0.2 mV. "
          "Bias: Vref isn't measured on its own, so the check is 1.55–1.75 V and the two channels within 20 mV of each other.")


# ---------------------------------------------------------------------------
# Stage 12b: M1, one disc moved across channels 1-4 (quiet runs only, all four channels built)
M1_RUNS = [("20261207-162059", 3, "M1-1: disc on ch 4 (after reseat)"),
           ("20261207-162252", 0, "M1-2: disc on ch 1"),
           ("20261207-162425", 1, "M1-3: disc on ch 2"),
           ("20261207-162533", 2, "M1-4: disc on ch 3 (disturbed: tap band 2 mV)"),
           ("20261207-162733", 3, "M1-5: disc back on ch 4 (room drift check)")]


def _slice_hum(v, rate, t0=2.0, w=2.0):
    """Median 50 Hz level over w-second slices from t0, robust to one disturbed slice."""
    n = int(len(v) / rate)
    return float(np.median([band_levels(v[int(t * rate):int((t + w) * rate)], rate)["hum50"]
                            for t in np.arange(t0, n - w + 1e-9, w)]))


def m1_channels():
    rows = []
    for name, ch, label in M1_RUNS:
        x, rate = read_wav(REC / f"piezo-{name}.wav")
        v = x * FULL_SCALE_MV
        hum = [_slice_hum(v[:, c], rate) for c in range(4)]
        empty = np.mean([hum[c] for c in range(4) if c != ch])
        q = v[int(2 * rate):, ch]
        rows.append([label, f"`{name}`", f"{hum[ch]:.1f}", " / ".join(f"{hum[c]:.1f}" for c in range(4) if c != ch),
                     f"{empty:.1f}", f"{hum[ch] / empty:.2f}", f"{band_levels(q, rate)['tap']:.2f}",
                     f"{np.median(q[:rate]):.0f} → {np.median(q[-rate:]):.0f}"])
    table("T22  M1: one disc on each channel in turn (quiet runs, 2 s slices from 2 s, median)",
          ["Run", "Recording", "50 Hz, disc channel (mV)", "50 Hz, empty channels (mV, in order)",
           "Empty mean (mV)", "Ratio disc / empty", "Tap band, disc channel (mV)", "Bias, disc channel (mV)"], rows,
          "The ratio divides out the room's hum level, which fell ≈ 1.8× during the session (M1-1 vs M1-5). "
          "Pass (§16 plan): 50 Hz within ±3 dB across channels and ≤ 1.6 mV.")


# ---------------------------------------------------------------------------
# Stage 12c: M2, every disc unit on channel 2 (in1), quiet + 3 drops of a small object from ~100 mm
M2_RUNS = [("20261207-165623", "Disc 1"), ("20261207-165820", "Disc 2"),
           ("20261207-170102", "Disc 3"), ("20261207-170239", "Disc 4"),
           ("20261207-170715", "Disc 2, terminal redone")]
M2_MIDDLE = ("Disc 1", "Disc 2, terminal redone", "Disc 3", "Disc 4")   # current set of four
M2_CH = 1


def _m2_run(name):
    """Drops = filtered (60 Hz-1 kHz) peaks > 100 mV on the test channel; quiet = 1 s slices >= 1 s from any event > 20 mV."""
    x, rate = read_wav(REC / f"piezo-{name}.wav")
    v = x * FULL_SCALE_MV
    b = bandpass(v[:, M2_CH] - v[:, M2_CH].mean(), rate, *TAP_BAND)
    a = np.abs(b)
    a[:rate] = 0
    ev = []
    while a.max() >= 20:
        i = int(np.argmax(a))
        ev.append((i / rate, abs(b[i])))
        a[max(0, i - int(0.4 * rate)):i + int(0.4 * rate)] = 0
    n = len(v) / rate
    qs = [t for t in np.arange(1, n - 1, 1.0) if all(not (e - 1 < t + 1 and t < e + 1) for e, _ in ev)]
    hum = [np.median([band_levels(v[int(t * rate):int((t + 1) * rate), c], rate)["hum50"] for t in qs]) for c in range(4)]
    tap = np.median([band_levels(v[int(t * rate):int((t + 1) * rate), M2_CH], rate)["tap"] for t in qs])
    qpk = max(a_.max() for a_ in (np.abs(b[int(t * rate):int((t + 1) * rate)]) for t in qs))
    drops = sorted([p for _, p in ev if p >= 100])
    empty = np.mean([hum[c] for c in range(4) if c != M2_CH])
    return {"hum": hum[M2_CH], "ratio": hum[M2_CH] / empty, "tap": tap, "qpk": qpk, "drops": drops,
            "quiet_s": len(qs), "bias": np.median(v[:, M2_CH])}


def m2_discs():
    res = [(label, name, _m2_run(name)) for name, label in M2_RUNS]
    mid = np.median([np.median(r["drops"]) for label, _, r in res if label in M2_MIDDLE])
    rows = []
    for label, name, r in res:
        d = np.median(r["drops"])
        rows.append([label, f"`{name}`", f"{r['hum']:.2f}", f"{r['ratio']:.2f}", f"{r['tap']:.2f}", f"{r['qpk']:.1f}",
                     ", ".join(f"{p:.0f}" for p in r["drops"]), f"{20 * np.log10(d / mid):+.1f}", f"{r['bias']:.0f}"])
    table("T23  M2: each disc unit on channel 2 (quiet 1 s slices away from events; drops of a small object from ≈ 100 mm, 25 mm from the disc)",
          ["Disc", "Recording", "50 Hz (mV)", "Ratio to empty channels", "Tap band, quiet (mV)", "Largest quiet peak, filtered (mV)",
           "Drop peaks, filtered (mV)", "Median drop vs middle disc (dB)", "Bias (mV)"], rows,
          f"Middle disc = median of the current four discs' medians ({mid:.0f} mV; disc 2 counted after its terminal was redone). Pass (§16 plan): ratio within ±3 dB across discs; "
          "drop peak within ±3 dB of the middle; tap band ≤ 0.2 mV with no bursts.")


# ---------------------------------------------------------------------------
# Stage 12d: four discs mounted at the corners, quiet checks while faults were fixed
MOUNT_RUNS = [("20261207-175630", "Q1: four discs mounted"),
              ("20261207-180141", "Q2: after disc 4 recheck (shared bursts)"),
              ("20261207-180604", "Q3: power/GND reseated"),
              ("20261207-180840", "Q4: as Q3"),
              ("20261207-181704", "Q5: disc 4 → backup B1"),
              ("20261207-182505", "Q6: jumper-doubling test (on ch 1 by mistake), 120 s"),
              ("20261207-182921", "Q7: ch 1 disc leads reversed"),
              ("20261207-183159", "Q8: ch 1 restored, ch 4 checked"),
              ("20261207-183432", "Q9: still check"),
              ("20261207-183624", "Q10: ch 3 leads reseated"),
              ("20261207-194555", "Q11: workspace cleared, before grid (burst at 16 s)"),
              ("20261207-194837", "Q12: rerun, user still")]


def mount_checks():
    rows = []
    for name, label in MOUNT_RUNS:
        x, rate = read_wav(REC / f"piezo-{name}.wav")
        v = x * FULL_SCALE_MV
        n = int(len(v) / rate)
        cells = [label, f"`{name}`"]
        hum, pk = [], []
        for c in range(4):
            b = bandpass(v[:, c] - v[:, c].mean(), rate, *TAP_BAND)
            hum.append(np.median([band_levels(v[t * rate:(t + 1) * rate, c], rate)["hum50"] for t in range(2, n)]))
            pk.append(np.median([np.abs(b[t * rate:(t + 1) * rate]).max() for t in range(2, n)]))
            mx = np.abs(b[2 * rate:]).max()
            pk[-1] = (pk[-1], mx)
        cells += [" / ".join(f"{h:.1f}" for h in hum), " / ".join(f"{p[0]:.0f}" for p in pk), " / ".join(f"{p[1]:.0f}" for p in pk),
                  f"{np.median(v[:, 0]):.0f}–{np.median(v[:, 3]):.0f}"]
        rows.append(cells)
    table("T24  Four discs mounted: quiet checks (ch 1 / 2 / 3 / 4; medians of 1 s slices from 2 s)",
          ["Run", "Recording", "50 Hz (mV)", "Filtered peak, typical 1 s (mV)", "Filtered peak, max (mV)", "Bias ch 1–ch 4 (mV)"], rows,
          "Filtered = 60 Hz–1 kHz, the locator's band. A typical peak of a few mV with a max far above it means bursts.")


# ---------------------------------------------------------------------------
# Stage 11: active sensing (disc 2 driven with a sweep, disc 1 listens)
def _active_link(name, t0=0.0, t1=float("inf")):
    x, rate = read_wav(REC / f"{name}.wav")
    rx, ref = x[:, 0] * FULL_SCALE_MV, x[:, 2]
    idx = np.flatnonzero(np.abs(ref) > 1e-4)
    starts = np.r_[idx[0], idx[1:][np.diff(idx) > int(0.01 * rate)]]
    period = int(np.median(np.diff(starts)))
    starts = [s for s in starts if s + period <= len(rx) and t0 <= s / rate <= t1]
    R = np.array([rx[s:s + period] - np.median(rx[s:s + period]) for s in starts])
    avg = R.mean(axis=0)
    Sf = np.fft.rfft(ref[starts[0]:starts[0] + period])
    f = np.fft.rfftfreq(period, 1 / rate)
    sent = np.abs(Sf) > 0.05 * np.abs(Sf).max()
    H = np.fft.rfft(avg) / (Sf + 1e-12)
    N1 = np.sqrt(np.mean(np.abs(np.fft.rfft(R - avg, axis=1)) ** 2, axis=0))
    snr1 = 20 * np.log10(np.abs(np.fft.rfft(avg)) / (N1 + 1e-12))
    h = np.fft.irfft(np.where(sent, H, 0), period)
    return {"f": f, "sent": sent, "H": H, "snr1": snr1, "h": h, "rate": rate, "n": len(starts)}


ACTIVE_RUNS = [("active-20261206-132524", "A1 200 Hz–1.4 kHz, out L only, touch protocol", None),
               ("active-20261206-132823", "A2 200 Hz–15 kHz, out L only, untouched", None),
               ("active-20261206-133220", "A3 control: transmitter disconnected", None),
               ("active-20261206-133846", "A4 200 Hz–15 kHz, bridged L/−R, 0.5–12 s", (0.5, 12)),
               ("active-20261206-133846", "A4 bridged, 23–41 s", (23, 41)),
               ("active-20261206-133846", "A4 bridged, 53–58 s", (53, 58))]
SYSTEM_DELAY_MS = 1.27


def active_sensing():
    rows, links = [], {}
    for name, label, rng in ACTIVE_RUNS:
        L = _active_link(name, *(rng or (0.0, float("inf"))))
        links[label] = L
        f, H, sent, snr1 = L["f"], L["H"], L["sent"], L["snr1"]
        t_ms = np.arange(len(L["h"])) / L["rate"] * 1000
        d = SYSTEM_DELAY_MS
        early = np.sum(L["h"][(t_ms >= d - 0.2) & (t_ms < d + 0.3)] ** 2)
        late = np.sum(L["h"][(t_ms >= d + 0.3) & (t_ms < d + 6)] ** 2)
        cells = []
        for a, b in [(200, 1000), (1000, 2000), (2000, 4000), (4000, 6000), (6000, 15000)]:
            m = sent & (f >= a) & (f < b)
            cells.append(f"{10 * np.log10(np.mean(np.abs(H[m]) ** 2)):.1f} / {np.median(snr1[m]):.1f}" if m.any() else "—")
        rows.append([label, f"{L['n']}"] + cells + [f"{10 * np.log10(early + 1e-20):.1f}", f"{10 * np.log10(late + 1e-20):.1f}"])
    table("T19  Active sensing: link from disc 2 to disc 1, untouched (response dB / single-sweep SNR dB)",
          ["Run", "Sweeps", "0.2–1 kHz", "1–2 kHz", "2–4 kHz", "4–6 kHz", "6–15 kHz", "No-delay energy (dB)",
           "Later energy (dB)"], rows,
          "No-delay = arriving within 0.3 ms of the 1.27 ms output-to-input delay (electrical coupling); later = vibration "
          "through the board. A1 includes touch segments and only covers 0.2–1.4 kHz.")

    fig, ax = plt.subplots(2, 1, figsize=(12, 8), constrained_layout=True)
    sm = lambda v, n=41: np.convolve(v, np.ones(n) / n, mode="same")
    for label in ["A2 200 Hz–15 kHz, out L only, untouched", "A3 control: transmitter disconnected",
                  "A4 200 Hz–15 kHz, bridged L/−R, 0.5–12 s"]:
        L = links[label]
        m = L["sent"]
        ax[0].semilogx(L["f"][m], 10 * np.log10(sm(np.abs(L["H"]) ** 2)[m] + 1e-20), label=label)
        ax[1].plot(np.arange(len(L["h"])) / L["rate"] * 1000, L["h"], lw=0.8, label=label)
    ax[0].set(xlabel="Frequency (Hz)", ylabel="Response (dB)", title="Disc 2 → disc 1 link, untouched")
    ax[0].legend(fontsize=8)
    ax[1].axvline(SYSTEM_DELAY_MS, color="grey", ls=":", lw=0.8)
    ax[1].set(xlim=(0, 8), xlabel="ms after the sweep leaves (dotted: system delay)", ylabel="Impulse response",
              title="Arrival: a spike at the system delay is electrical; later, spread-out arrivals are vibration")
    ax[1].legend(fontsize=8)
    save(fig, "fig29_active_link.png")

    # touch test (2-5 kHz, bridged)
    import importlib
    sys.path.insert(0, str(ROOT / "tools"))
    A = importlib.import_module("active_sense")
    A.F0, A.F1, A.PERIOD_S = 2000.0, 5000.0, 0.250
    x, rate = read_wav(REC / "active-20261206-134142.wav")
    sw, fc = A.responses(x, rate)
    t = np.array([q["t"] for q in sw])
    D = np.array([q["db"] for q in sw])
    segs = [("untouched", 0.5, 8), ("press 75 mm", 8, 14), ("untouched", 14, 20), ("press 175 mm", 20, 26),
            ("untouched", 26, 32), ("press 75 mm", 32, 38.9)]
    idx = [np.flatnonzero((t >= a + 0.5) & (t + 0.25 <= b - 0.5)) for _, a, b in segs]
    rows = []
    for k, (lab, a, b) in enumerate(segs):
        v = D[idx[k]]
        jit = np.median(np.sqrt(np.mean(np.diff(v, axis=0) ** 2, axis=1))) / np.sqrt(2)
        prev = "—" if k == 0 else f"{np.sqrt(np.mean((v.mean(0) - D[idx[k - 1]].mean(0)) ** 2)):.2f}"
        lvl = "—" if k == 0 else f"{v.mean() - D[idx[k - 1]].mean():+.2f}"
        rows.append([f"{a:g}–{b:g} s", lab, f"{len(v)}", f"{jit:.2f}", prev, lvl])
    table("T20  Active sensing touch test (2–5 kHz, bridged drive), each segment vs the one before",
          ["Time", "Segment", "Sweeps", "Sweep-to-sweep jitter (dB)", "Change vs previous segment (dB RMS)",
           "Level change (dB)"], rows,
          "The +7.8 dB jump appears at 19.75 s, as the hand reached 175 mm, and stays after release: a lasting change "
          "in the setup, not a touch effect.")
    lvl = D.mean(axis=1)
    fig, ax = plt.subplots(2, 1, figsize=(12, 7.5), constrained_layout=True)
    for lab, a, b in segs:
        ax[0].axvspan(a, b, color="C1" if "press" in lab else "C2", alpha=0.08)
        ax[0].text((a + b) / 2, lvl.max() + 0.5, lab, ha="center", fontsize=8)
    ax[0].plot(t, lvl, "k.-", lw=0.6, ms=3)
    ax[0].set(xlabel="Time (s)", ylabel="Mean response 2–5 kHz (dB)",
              title="Touch test: presses at 75 mm move the response ~0.5 dB; at 19.75 s the whole response jumps +7.8 dB and stays")
    for k, (lab, a, b) in enumerate(segs):
        ax[1].plot(fc, D[idx[k]].mean(axis=0), color=f"C{k}", label=f"{a:g}–{b:g} s {lab}")
    ax[1].set(xlabel="Frequency (Hz)", ylabel="Response (dB)", title="Mean response per segment")
    ax[1].legend(fontsize=8, ncol=2)
    save(fig, "fig30_active_touch_test.png")


# ---------------------------------------------------------------------------
# Stage 12e/12f: 2D grid (6 x 6 at 50 mm, corners left out) and the offline method comparison
GRID_MM = [35, 85, 135, 185, 235, 285]          # from the left edge (columns 1-6) and from the top edge (rows A-F)
DISC_XY = np.array([[35, 35], [285, 35], [285, 285], [35, 285]])   # ch 1 top-left, ch 2 top-right, ch 3 bottom-right, ch 4 bottom-left
# Each point's time window (s) in its row recording, from the event grouping (gaps > 2 s); see §16 "2D grid".
GRID_RUNS = {
    "20261207-201716": {"A2": (15, 21), "A3": (22, 28), "A4": (32, 38), "A5": (41, 47)},
    "20261207-202306": {"B1": (4, 11), "B2": (13, 19), "B3": (20, 26), "B4": (28, 34), "B5": (36, 42), "B6": (44, 50)},
    "20261207-202621": {"C1": (6.2, 13), "C2": (15, 20), "C3": (22, 27), "C4": (29, 34.5), "C5": (36, 41), "C6": (43.5, 48.5)},
    "20261207-202901": {"D1": (4, 10), "D2": (12, 18), "D3": (20, 25), "D4": (28, 31), "D5": (35, 40), "D6": (43, 47.5)},
    "20261207-203121": {"E1": (4, 9), "E2": (11, 16), "E3": (18, 23), "E4": (24.3, 28.5), "E5": (31.5, 36), "E6": (38, 42.5)},
    "20261207-203350": {"F2": (6, 11), "F3": (12.5, 17), "F4": (20, 24.5), "F5": (27.5, 32)},
}
GRID_THRESH_MV = 20.0
GRID_SLOW_MAX = 0.25        # 1-10 Hz peak / tap-band peak above this = shared burst, tap dropped
GRID_WIN_S = (0.005, 0.015)
GRID_MAXLAG_S = 0.0035      # diagonal 354 mm at >= 100 m/s


def _point_xy(name):
    return np.array([GRID_MM[int(name[1]) - 1], GRID_MM["ABCDEF".index(name[0])]], float)


def grid_taps():
    """Every usable grid tap: 4-channel tap-band window around its start, with its true position (mm)."""
    taps = []
    for run, points in GRID_RUNS.items():
        x, rate = read_wav(REC / f"piezo-{run}.wav")
        v = x * FULL_SCALE_MV
        B = np.array([bandpass(v[:, c] - v[:, c].mean(), rate, *TAP_BAND) for c in range(4)])
        L = np.array([bandpass(v[:, c] - v[:, c].mean(), rate, 1, 10) for c in range(4)])
        env = np.abs(B).max(axis=0)
        noise = np.median([robust_noise(B[c]) for c in range(4)])
        for name, (t0, t1) in points.items():
            i, end = int(t0 * rate), int(t1 * rate)
            while i < end:
                if env[i] < GRID_THRESH_MV:
                    i += 1
                    continue
                k = i + int(np.argmax(env[i:i + int(0.03 * rate)]))
                w = slice(k - int(0.2 * rate), k + int(0.2 * rate))
                slow = np.abs(L[:, w]).max() / np.abs(B[:, w]).max()
                a0 = i
                while env[a0] > 5 * noise and a0 > i - int(0.02 * rate):   # walk back to where the tap leaves the noise
                    a0 -= 1
                seg = B[:, a0 - int(GRID_WIN_S[0] * rate):a0 + int(GRID_WIN_S[1] * rate)]
                raw = v[k - int(0.08 * rate):k + int(0.02 * rate)].T.copy()   # raw mV, 80 ms before the peak to 20 ms after
                taps.append({"point": name, "xy": _point_xy(name) if name[0] in "ABCDEF" else None, "run": run, "t": k / rate, "rate": rate, "raw": raw,
                             "seg": seg - seg.mean(axis=1, keepdims=True), "peak": np.abs(B[:, w]).max(axis=1),
                             "burst": slow > GRID_SLOW_MAX})
                i += int(0.3 * rate)
    return taps


def _tdoa_lags(seg, rate):
    """Lag t(ch j) - t(ch i) in ms for the 6 disc pairs, by cross-correlation (the best 1D method, T14)."""
    ml = int(GRID_MAXLAG_S * rate)
    return np.array([_xcorr(seg[i], seg[j], ml)[0] / rate * 1000 for i in range(4) for j in range(i + 1, 4)])


def _first_arrivals(raw, rate, k=10.0, base_s=0.04):
    """Raw-signal onset per channel (ms into the window): first sample beyond k x baseline SD after removing a
    50 Hz sine fitted to the 40 ms baseline. Raw, because the zero-phase tap-band filter smears the onset backwards."""
    nb = int(base_s * rate)
    tt = np.arange(raw.shape[1]) / rate
    M = np.c_[np.sin(2 * np.pi * 50 * tt), np.cos(2 * np.pi * 50 * tt), np.ones_like(tt)]
    out = []
    for x in raw:
        d = x - M @ np.linalg.lstsq(M[:nb], x[:nb], rcond=None)[0]
        hit = np.flatnonzero(np.abs(d[nb:]) > k * max(np.std(d[:nb]), 0.3))
        out.append((nb + hit[0]) / rate * 1000 if len(hit) else np.nan)
    return np.array(out)


def _tdoa_locate(lags, speed, xs, ys):
    """Least-squares position on a 2 mm search grid for given pair lags (ms) and wave speed (m/s)."""
    X, Y = np.meshgrid(xs, ys)
    d = [np.hypot(X - dx, Y - dy) for dx, dy in DISC_XY]
    pairs = [(i, j) for i in range(4) for j in range(i + 1, 4)]
    cost = sum((((d[j] - d[i]) / speed) - lags[n]) ** 2 for n, (i, j) in enumerate(pairs))
    k = np.unravel_index(np.argmin(cost), cost.shape)
    return np.array([X[k], Y[k]])


def grid_methods():
    taps = [t for t in grid_taps() if not t["burst"]]
    n = len(taps)
    P = np.array([t["xy"] for t in taps])
    names = [t["point"] for t in taps]
    pts = sorted(set(names), key=lambda s: (s[0], int(s[1])))
    rate = taps[0]["rate"]
    counts = {p: names.count(p) for p in pts}

    # Template matching: peak normalised cross-correlation of the concatenated 4-channel windows, lags +-2 ms
    ml = int(0.002 * rate)
    sig = [np.concatenate(t["seg"]) for t in taps]
    S = np.full((n, n), -np.inf)
    for i in range(n):
        for j in range(i + 1, n):
            S[i, j] = S[j, i] = _xcorr(sig[i], sig[j], ml)[1]
    # (a) leave one tap out: nearest stored tap
    nn = np.array([int(np.argmax(S[i])) for i in range(n)])
    e_tap = np.hypot(*(P[nn] - P).T)
    # (b) leave one point out: all taps of that point removed; best score per remaining point,
    #     position = score-weighted mean of the 3 best points (interpolation between grid points)
    def lopo(i, k=3):
        others = [p for p in pts if p != names[i]]
        best = np.array([max(S[i, j] for j in range(n) if names[j] == p) for p in others])
        top = np.argsort(best)[::-1][:k]
        wts = np.maximum(best[top] - best[top[-1]] + 1e-3, 0)
        xy = np.array([_point_xy(others[t]) for t in top])
        return xy[0], (wts[:, None] * xy).sum(0) / wts.sum()
    L1 = np.array([lopo(i)[0] for i in range(n)])
    L3 = np.array([lopo(i)[1] for i in range(n)])
    e_lopo1, e_lopo3 = np.hypot(*(L1 - P).T), np.hypot(*(L3 - P).T)

    # TDOA: pair lags (ms), least-squares position on a 2 mm grid; speed chosen leaving each point out
    xs = ys = np.arange(0, 321, 2.0)
    pairs = [(i, j) for i in range(4) for j in range(i + 1, 4)]
    def tdoa(lags, speeds):
        est = {v: np.array([_tdoa_locate(l, v, xs, ys) for l in lags]) for v in speeds}   # m/s = mm/ms
        err = {v: np.hypot(*(est[v] - P).T) for v in speeds}
        T = np.zeros_like(P)
        for i in range(n):
            tr = np.array([nm != names[i] for nm in names])
            T[i] = est[min(speeds, key=lambda v: np.sqrt(np.mean(err[v][tr] ** 2)))][i]
        return T, min(speeds, key=lambda v: np.sqrt(np.mean(err[v] ** 2)))
    lags_xc = np.array([_tdoa_lags(t["seg"], rate) for t in taps])
    T_xc, v_xc = tdoa(lags_xc, list(range(40, 401, 20)))
    on = np.array([_first_arrivals(t["raw"], rate) for t in taps])
    on = np.where(np.isnan(on), np.nanmax(on, axis=1, keepdims=True) + 1.0, on)   # never crossed: treat as last
    lags_fa = np.array([[o[j] - o[i] for i, j in pairs] for o in on])
    T, v_fa = tdoa(lags_fa, list(range(10, 201, 5)))
    e_xc, e_tdoa = np.hypot(*(T_xc - P).T), np.hypot(*(T - P).T)
    pinned = np.mean(np.abs(lags_xc) >= GRID_MAXLAG_S * 1000 - 0.02)

    def row(label, test, e):
        return [label, test, f"{len(e)}", f"{np.sqrt(np.mean(e ** 2)):.1f}", f"{np.median(e):.1f}", f"{np.max(e):.0f}",
                f"{np.mean(e <= 25):.0%}", "yes" if np.sqrt(np.mean(e ** 2)) <= 20 else "no"]
    table("T25  2D locator, offline comparison on the grid (154 taps, 32 points, 50 mm spacing)",
          ["Method", "Test", "Taps", "RMS error (mm)", "Median (mm)", "Max (mm)", "Within 25 mm", "RMS ≤ 20 mm?"],
          [row("Template matching, nearest tap", "leave one tap out (point seen)", e_tap),
           row("Template matching, best point", "leave one point out (point unseen)", e_lopo1),
           row("Template matching, weighted 3 best points", "leave one point out (point unseen)", e_lopo3),
           row("TDOA, cross-correlation lags", f"speed fitted leaving the point out (all taps: {v_xc} m/s)", e_xc),
           row("TDOA, first-arrival lags (raw, 10x SD)", f"speed fitted leaving the point out (all taps: {v_fa} m/s)", e_tdoa)],
          "Error = distance from the true grid point. 'Leave one point out' removes every tap of that point from the "
          "templates, so the point must be found from its neighbours: the stand-in for the planned off-grid test set. "
          "The nearest other point is 50 mm away, so 'best point' can't do better than 50 mm when it's unseen; "
          "the weighted version can interpolate. Taps flagged as shared bursts are excluded. "
          f"{pinned:.0%} of cross-correlation lags sit at the ±{GRID_MAXLAG_S * 1000:.1f} ms search limit. "
          "First arrivals use the raw signal because the zero-phase tap-band filter smears each onset earlier. "
          f"Taps per point: min {min(counts.values())}, max {max(counts.values())}.")

    per = []
    for p in pts:
        m = np.array([nm == p for nm in names])
        per.append([p, f"{m.sum()}", f"{np.mean(e_tap[m]):.0f}", f"{np.mean(e_lopo3[m]):.0f}", f"{np.mean(e_tdoa[m]):.0f}"])
    table("T26  2D locator, mean error per grid point (mm)",
          ["Point", "Taps", "Template, tap out", "Template, point out (3 best)", "TDOA, first arrival"], per)

    fig, ax = plt.subplots(1, 3, figsize=(16, 5.6), constrained_layout=True)
    for a, (title, E) in zip(ax, [("Template matching, leave one tap out", P[nn]),
                                  ("Template matching, leave one point out (3 best)", L3),
                                  ("TDOA, first-arrival lags", T)]):
        a.add_patch(plt.Rectangle((0, 0), 320, 320, fill=False, lw=1))
        a.scatter(*DISC_XY.T, s=260, facecolors="none", edgecolors="grey", lw=1.5, label="discs")
        jit = (np.random.default_rng(0).random(P.shape) - 0.5) * 6
        for i in range(n):
            a.plot([P[i, 0], E[i, 0] + jit[i, 0]], [P[i, 1], E[i, 1] + jit[i, 1]], color="C3", lw=0.5, alpha=0.5)
        a.scatter(*(E + jit).T, s=8, color="C3", label="estimate")
        a.scatter(*np.array([_point_xy(p) for p in pts]).T, s=30, color="k", marker="+", label="true point")
        e = np.hypot(*(E - P).T)
        a.set(title=f"{title}\nRMS {np.sqrt(np.mean(e ** 2)):.0f} mm", xlim=(-10, 330), ylim=(330, -10), aspect="equal",
              xlabel="mm from left edge", ylabel="mm from top edge")
        a.legend(fontsize=7, loc="lower right")
    fig.suptitle("2D tap location on the grid: each line joins a tap's true point to its estimate")
    save(fig, "fig_grid_methods.png")
    return {"taps": taps, "S": S, "lags_xc": lags_xc, "lags_fa": lags_fa, "v_fa": v_fa}


def _tps(Xs, Ys, q):
    """Thin-plate spline through values Ys (k x m) at points Xs (k x 2), evaluated at q (j x 2)."""
    dist = lambda A, B: np.linalg.norm(A[:, None] - B[None], axis=2)
    U = lambda r: np.where(r > 0, r ** 2 * np.log(r + 1e-12), 0)
    k = len(Xs)
    Pm = np.c_[np.ones(k), Xs]
    A = np.block([[U(dist(Xs, Xs)) + 1e-6 * np.eye(k), Pm], [Pm.T, np.zeros((3, 3))]])
    sol = np.linalg.solve(A, np.r_[Ys, np.zeros((3, Ys.shape[1]))])
    return U(dist(q, Xs)) @ sol[:k] + np.c_[np.ones(len(q)), q] @ sol[k:]


def grid_interpolation(res=None):
    """Calibrated feature maps: each feature's median per grid point is interpolated (thin-plate spline) from the
    other points; a left-out tap is placed where the maps best match it (5 mm search grid, features scaled by their
    within-point spread)."""
    res = res or grid_methods()
    taps, S = res["taps"], res["S"]
    n = len(taps)
    rate = taps[0]["rate"]
    names = [t["point"] for t in taps]
    P = np.array([t["xy"] for t in taps])
    pts = sorted(set(names), key=lambda s: (s[0], int(s[1])))
    PXY = {p: _point_xy(p) for p in pts}
    pairs = [(i, j) for i in range(4) for j in range(i + 1, 4)]
    on = np.array([_first_arrivals(t["raw"], rate) for t in taps])
    on = np.where(np.isnan(on), np.nanmax(on, axis=1, keepdims=True) + 1.0, on)
    LAG = np.array([[o[j] - o[i] for i, j in pairs] for o in on])
    AMP = np.log(np.array([t["peak"] for t in taps]))
    AMP = AMP - AMP.mean(axis=1, keepdims=True)          # relative size at each disc (tap strength cancels)

    def feat(F):
        med = {p: np.median(F[[k for k in range(n) if names[k] == p]], axis=0) for p in pts}
        within = np.sqrt(np.mean([(F[k] - med[names[k]]) ** 2 for k in range(n)], axis=0))
        step = np.mean([np.abs(med[a] - med[b]) for a in pts for b in pts
                        if a < b and abs(np.hypot(*(PXY[a] - PXY[b])) - 50) < 1], axis=0)
        return med, within, step, F
    fl, fa = feat(LAG), feat(AMP)
    table("T27  Repeatability of the features: spread between taps at one point vs change over 50 mm",
          ["Feature", "Within-point RMS", "Mean change between neighbouring points (50 mm)", "Change / spread"],
          [["First-arrival lag, 6 disc pairs (ms)", " / ".join(f"{x:.2f}" for x in fl[1]), " / ".join(f"{x:.2f}" for x in fl[2]),
            " / ".join(f"{x:.1f}" for x in fl[2] / fl[1])],
           ["Relative log amplitude, ch 1–4", " / ".join(f"{x:.2f}" for x in fa[1]), " / ".join(f"{x:.2f}" for x in fa[2]),
            " / ".join(f"{x:.1f}" for x in fa[2] / fa[1])]],
          "Pairs in the order 1–2, 1–3, 1–4, 2–3, 2–4, 3–4. A feature can only be interpolated if it changes between "
          "points much more than it varies between taps at the same point.")

    g = np.arange(35, 286, 5.0)
    Q = np.array([[x, y] for y in g for x in g])
    def lopo(feats):
        E = np.zeros_like(P)
        for p in pts:
            tr = [q for q in pts if q != p]
            Xs = np.array([PXY[q] for q in tr])
            maps = [_tps(Xs, np.array([f[0][q] for q in tr]), Q) / f[1] for f in feats]
            for k in [k for k in range(n) if names[k] == p]:
                E[k] = Q[np.argmin(sum(((mp - f[3][k] / f[1]) ** 2).sum(axis=1) for mp, f in zip(maps, feats)))]
        return np.hypot(*(E - P).T)
    e = {"Calibrated TDOA (first-arrival lag maps)": lopo([fl]),
         "Calibrated amplitude (relative size maps)": lopo([fa]),
         "Calibrated amplitude + TDOA": lopo([fa, fl])}
    E3 = []
    for i in range(n):                                     # template matching, 3 best points (as T25)
        others = [p for p in pts if p != names[i]]
        best = np.array([max(S[i, j] for j in range(n) if names[j] == p) for p in others])
        top = np.argsort(best)[::-1][:3]
        w = np.maximum(best[top] - best[top[-1]] + 1e-3, 0)
        E3.append((w[:, None] * np.array([PXY[others[k]] for k in top])).sum(0) / w.sum())
    e["Template matching, 3 best points (T25)"] = np.hypot(*(np.array(E3) - P).T)
    inner = np.array([nm[0] in "BCDE" and nm[1] in "2345" for nm in names])
    rows = []
    for lab, ee in e.items():
        rows.append([lab] + [f"{np.sqrt(np.mean(x ** 2)):.0f} / {np.median(x):.0f} / {np.mean(x <= 25):.0%}"
                             for x in (ee, ee[inner])])
    table("T28  Interpolation at unseen points (leave one point out): RMS / median error (mm) / share within 25 mm",
          ["Method", f"All 32 points ({n} taps)", f"Inner 16 points, B–E × 2–5 ({inner.sum()} taps)"], rows,
          "Outer points can only be reached by extrapolating from one side; inner points have neighbours all round, "
          "which is the case for a tap between calibrated points.")
    return e


HF_BANDS = [(60, 1000), (1000, 3000), (2000, 8000), (5000, 15000)]


def grid_hf_arrivals(res=None):
    """Are arrival times sharper in higher bands? Onset per channel in each band (first sample beyond 10x the
    band's baseline SD), then the 6 pair lags' spread at one point and change over 50 mm, as T27."""
    res = res or grid_methods()
    taps = res["taps"]
    n, rate = len(taps), taps[0]["rate"]
    names = [t["point"] for t in taps]
    pts = sorted(set(names))
    PXY = {p: _point_xy(p) for p in pts}
    pairs = [(i, j) for i in range(4) for j in range(i + 1, 4)]
    nb = int(0.04 * rate)
    rows = []
    for lo, hi in HF_BANDS:
        O, SN = [], []
        for t in taps:
            o, sn = [], []
            for x in t["raw"]:
                y = bandpass(x - x.mean(), rate, lo, hi)
                sd = np.std(y[:nb]) + 1e-9
                sn.append(np.abs(y[nb:]).max() / sd)
                h = np.flatnonzero(np.abs(y[nb:]) > 10 * sd)
                o.append((nb + h[0]) / rate * 1000 if len(h) else np.nan)
            O.append(o)
            SN.append(sn)
        O, SN = np.array(O), np.array(SN)
        L = np.array([[o[j] - o[i] for i, j in pairs] for o in O])
        with np.errstate(all="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            med = {p: np.nanmedian(L[[k for k in range(n) if names[k] == p]], axis=0) for p in pts}
            within = np.sqrt(np.nanmean([(L[k] - med[names[k]]) ** 2 for k in range(n)], axis=0))
            step = np.nanmean([np.abs(med[a] - med[b]) for a in pts for b in pts
                               if a < b and abs(np.hypot(*(PXY[a] - PXY[b])) - 50) < 1], axis=0)
        ok = ~np.isnan(O).any(axis=1)
        rows.append([f"{lo}–{hi} Hz", f"{np.median(SN.min(axis=1)):.0f}", f"{ok.mean():.0%}",
                     f"{np.nanmin(within):.1f}–{np.nanmax(within):.1f}" if ok.any() else "—",
                     f"{np.nanmin(step / within):.1f}–{np.nanmax(step / within):.1f}" if ok.any() else "—"])
    table("T29  Arrival times by frequency band (raw recording band-passed, onset = 10x baseline SD)",
          ["Band", "Weakest disc: median peak / noise", "Taps with an onset on all 4 discs",
           "Lag spread at one point (ms)", "Change over 50 mm / spread"], rows,
          "The circuit's output RC (10 kΩ, 10 nF) cuts above ≈ 1.6 kHz, so the upper bands are attenuated by it "
          "(≈ −3 dB at 1.6 kHz, ≈ −14 dB at 8 kHz) before the ADC.")


def grid_combination(res=None):
    """Template matching where a tap closely matches a stored tap, the amplitude + lag map otherwise.
    Tested on taps at calibrated points (leave one tap out) and at unseen points (leave one point out)."""
    res = res or grid_methods()
    taps, S = res["taps"], res["S"]
    n, rate = len(taps), taps[0]["rate"]
    names = [t["point"] for t in taps]
    P = np.array([t["xy"] for t in taps])
    pts = sorted(set(names), key=lambda s: (s[0], int(s[1])))
    PXY = {p: _point_xy(p) for p in pts}
    pairs = [(i, j) for i in range(4) for j in range(i + 1, 4)]
    on = np.array([_first_arrivals(t["raw"], rate) for t in taps])
    on = np.where(np.isnan(on), np.nanmax(on, axis=1, keepdims=True) + 1.0, on)
    LAG = np.array([[o[j] - o[i] for i, j in pairs] for o in on])
    AMP = np.log(np.array([t["peak"] for t in taps]))
    AMP = AMP - AMP.mean(axis=1, keepdims=True)
    F = np.c_[AMP, LAG]
    idx = {p: [k for k in range(n) if names[k] == p] for p in pts}
    med = {p: np.median(F[idx[p]], axis=0) for p in pts}
    scale = np.sqrt(np.mean([(F[k] - med[names[k]]) ** 2 for k in range(n)], axis=0))
    g = np.arange(35, 286, 5.0)
    Q = np.array([[x, y] for y in g for x in g])

    def map_pos(k, drop_point):
        use = [p for p in pts if p != names[k]] if drop_point else pts
        meds = [med[p] if (drop_point or p != names[k] or len(idx[p]) < 2)
                else np.median(F[[j for j in idx[p] if j != k]], axis=0) for p in use]
        M = _tps(np.array([PXY[p] for p in use]), np.array(meds), Q) / scale
        return Q[np.argmin(((M - F[k] / scale) ** 2).sum(axis=1))]

    out = {}
    for case, drop in [("seen", False), ("unseen", True)]:
        mp = np.array([map_pos(k, drop) for k in range(n)])
        tp, sc = np.zeros_like(P), np.zeros(n)
        for k in range(n):
            allowed = [j for j in range(n) if j != k and not (drop and names[j] == names[k])]
            j = max(allowed, key=lambda j: S[k, j])
            tp[k], sc[k] = P[j], S[k, j]
        out[case] = (tp, mp, sc)
    allsc = np.r_[out["seen"][2], out["unseen"][2]]
    taus = np.round(np.quantile(allsc, np.linspace(0.05, 0.95, 19)), 3)

    def err(E):
        return np.hypot(*(E - P).T)

    def combo(case, tau):
        tp, mp, sc = out[case]
        return err(np.where((sc >= tau)[:, None], tp, mp))
    rms = lambda e: np.sqrt(np.mean(e ** 2))
    best = min(taus, key=lambda t: rms(combo("seen", t)) + rms(combo("unseen", t)))
    inner = np.array([nm[0] in "BCDE" and nm[1] in "2345" for nm in names])

    def cells(e_seen, e_unseen):
        return [f"{rms(e_seen):.0f} / {np.median(e_seen):.0f} / {np.mean(e_seen <= 25):.0%}",
                f"{rms(e_unseen):.0f} / {np.median(e_unseen):.0f} / {np.mean(e_unseen <= 25):.0%}",
                f"{rms(e_unseen[inner]):.0f} / {np.median(e_unseen[inner]):.0f} / {np.mean(e_unseen[inner] <= 25):.0%}"]
    rows = [["Template matching (nearest tap)"] + cells(err(out["seen"][0]), err(out["unseen"][0])),
            ["Map (amplitude + lags)"] + cells(err(out["seen"][1]), err(out["unseen"][1])),
            [f"Combined: template if score ≥ {best:.3f}, else map"] + cells(combo("seen", best), combo("unseen", best))]
    sw = [np.mean(out[c][2] >= best) for c in ("seen", "unseen")]
    table("T30  Combined locator: RMS / median error (mm) / share within 25 mm",
          ["Method", f"Point seen (one tap out, {n} taps)", "Point unseen (all 32)", f"Point unseen, inner 16 ({inner.sum()} taps)"],
          rows,
          f"Template score = peak normalised cross-correlation with the best stored tap. Median score: seen "
          f"{np.median(out['seen'][2]):.3f}, unseen {np.median(out['unseen'][2]):.3f}. At the chosen threshold the "
          f"template answer is used for {sw[0]:.0%} of seen-point taps and {sw[1]:.0%} of unseen-point taps. The "
          "threshold was chosen on these same taps (lowest seen + unseen RMS over 19 quantiles), so the combined row "
          "is slightly optimistic.")
    out["tau"] = best
    return out


FREE_RUNS = ["20261207-233823"]     # camera-labelled free taps (finger), labels from tools/camlabel livelog


def free_taps(run):
    # (rows with a "point" column also keep it, for guided control runs)
    """Events of a free-tap run, detected exactly as grid_taps() (whole recording), joined to the camera labels
    (recordings/labels-piezo-<run>.csv) by peak time within 5 ms. Only matched, non-burst events are kept."""
    import csv
    rows = list(csv.DictReader(open(REC / f"labels-piezo-{run}.csv")))
    x, rate = read_wav(REC / f"piezo-{run}.wav")
    saved = dict(GRID_RUNS)
    GRID_RUNS.clear()
    GRID_RUNS[run] = {"free": (0.5, len(x) / rate - 0.3)}
    try:
        ev = grid_taps()
    finally:
        GRID_RUNS.clear()
        GRID_RUNS.update(saved)
    out = []
    for r in rows:
        if r["matched"] != "1" or r["burst"] == "1":
            continue
        t = float(r["t_peak_s"])
        k = min(range(len(ev)), key=lambda j: abs(ev[j]["t"] - t))
        if abs(ev[k]["t"] - t) <= 0.005 and not ev[k]["burst"]:
            e = dict(ev[k])
            e["xy"] = np.array([float(r["x_mm"]), float(r["y_mm"])])
            e["point"] = r.get("point") or "free"
            out.append(e)
    return out, len(rows)


def free_tap_test(gm, comb, runs=None, control=False):
    """Every locator calibrated on all grid taps, tested on camera-labelled free taps (both fingertip taps)."""
    G = gm["taps"]
    rate = G[0]["rate"]
    names = [t["point"] for t in G]
    pts = sorted(set(names), key=lambda s: (s[0], int(s[1])))
    PXY = {p: _point_xy(p) for p in pts}
    PG = np.array([t["xy"] for t in G])
    pairs = [(i, j) for i in range(4) for j in range(i + 1, 4)]
    F = []
    nlab = 0
    for run in runs or FREE_RUNS:
        f, n_all = free_taps(run)
        F += f
        nlab += n_all
    P = np.array([t["xy"] for t in F])
    n = len(F)

    def feats(T):
        on = np.array([_first_arrivals(t["raw"], rate) for t in T])
        on = np.where(np.isnan(on), np.nanmax(on, axis=1, keepdims=True) + 1.0, on)
        lag = np.array([[o[j] - o[i] for i, j in pairs] for o in on])
        amp = np.log(np.array([t["peak"] for t in T]))
        return np.c_[amp - amp.mean(axis=1, keepdims=True), lag]
    FG, FF = feats(G), feats(F)
    idx = {p: [k for k in range(len(G)) if names[k] == p] for p in pts}
    med = {p: np.median(FG[idx[p]], axis=0) for p in pts}
    scale = np.sqrt(np.mean([(FG[k] - med[names[k]]) ** 2 for k in range(len(G))], axis=0))
    g = np.arange(35, 286, 5.0)
    Q = np.array([[a, b] for b in g for a in g])
    Xs = np.array([PXY[p] for p in pts])

    def map_est(cols):
        M = _tps(Xs, np.array([med[p][cols] for p in pts]), Q) / scale[cols]
        return np.array([Q[np.argmin(((M - FF[k, cols] / scale[cols]) ** 2).sum(axis=1))] for k in range(n)])
    amp_c, lag_c, all_c = list(range(4)), list(range(4, 10)), list(range(10))
    E = {}
    E["Map, amplitude + lags (T28)"] = map_est(all_c)
    E["Map, amplitude only"] = map_est(amp_c)
    E["Calibrated TDOA (lag map only)"] = map_est(lag_c)
    ml = int(0.002 * rate)
    sg = [np.concatenate(t["seg"]) for t in G]
    S = np.array([[_xcorr(np.concatenate(f["seg"]), s, ml)[1] for s in sg] for f in F])
    E["Template matching, nearest tap"] = PG[S.argmax(axis=1)]
    T3 = []
    for k in range(n):
        best = np.array([S[k, idx[p]].max() for p in pts])
        top = np.argsort(best)[::-1][:3]
        w = np.maximum(best[top] - best[top[-1]] + 1e-3, 0)
        T3.append((w[:, None] * Xs[top]).sum(0) / w.sum())
    E["Template matching, weighted 3 best points"] = np.array(T3)
    sc = S.max(axis=1)
    E[f"Combined (template if score ≥ {comb['tau']:.3f}, else map; T30)"] = np.where(
        (sc >= comb["tau"])[:, None], E["Template matching, nearest tap"], E["Map, amplitude + lags (T28)"])
    xs = np.arange(0, 321, 2.0)
    E[f"TDOA, first-arrival lags ({gm['v_fa']} m/s from the grid)"] = np.array(
        [_tdoa_locate(FF[k, 4:], gm["v_fa"], xs, xs) for k in range(n)])
    E["Baseline: always the board centre (160, 160)"] = np.tile([160.0, 160.0], (n, 1))

    if control:
        return F, P, E
    dgrid = np.min(np.linalg.norm(P[:, None] - Xs[None], axis=2), axis=1)
    inner = (P >= 85 - 25).all(axis=1) & (P <= 235 + 25).all(axis=1)
    near, betw = dgrid <= 10, dgrid > 15
    rms = lambda e: np.sqrt(np.mean(e ** 2))
    def cell(e):
        return f"{rms(e):.0f} / {np.median(e):.0f} / {np.mean(e <= 25):.0%}" if len(e) else "—"
    rows, errs = [], {}
    for lab, est in E.items():
        e = np.hypot(*(est - P).T)
        errs[lab] = e
        rows.append([lab, cell(e), cell(e[inner]), cell(e[near]), cell(e[betw])])
    table("T31  Camera ground truth: every locator, calibrated on the grid, tested on free finger taps "
          "(RMS / median error (mm) / share within 25 mm)",
          ["Method", f"All ({n} taps)", f"Central 210 mm square ({inner.sum()})",
           f"≤ 10 mm from a grid point ({near.sum()})", f"> 15 mm from every grid point ({betw.sum()})"], rows,
          f"Truth = camera position (TC2: 2.9 mm RMS). Run {', '.join(FREE_RUNS)}: {nlab} piezo events, {n} kept "
          "(camera-matched, not a burst, found again by the grid detector). Calibration = all 154 grid taps "
          "(5 taps per point, recorded ≈ 3 h earlier). Both sets are fingertip taps. The central square is 60–260 mm on both axes (inner grid points ± 25 mm). Nothing is "
          "tuned on these taps; the combined threshold comes from T30.")

    # Control: calibrate on the free taps themselves (leave one tap out), to see whether the methods or the grid
    # calibration are at fault. k nearest taps in feature space (features scaled to unit SD), mean of their camera positions.
    def knn(X, k=3):
        X = X / X.std(axis=0)
        D = np.linalg.norm(X[:, None] - X[None], axis=2)
        np.fill_diagonal(D, np.inf)
        return np.array([P[np.argsort(D[i])[:k]].mean(axis=0) for i in range(n)])
    sf = [np.concatenate(t["seg"]) for t in F]
    SF = np.full((n, n), -np.inf)
    for i in range(n):
        for j in range(i + 1, n):
            SF[i, j] = SF[j, i] = _xcorr(sf[i], sf[j], ml)[1]
    D = np.linalg.norm(P[:, None] - P[None], axis=2)
    np.fill_diagonal(D, np.inf)
    ctl = {"Amplitude, 3 nearest free taps": knn(FF[:, :4]),
           "Amplitude + lags, 3 nearest free taps": knn(FF),
           "Template matching, nearest free tap": P[SF.argmax(axis=1)]}
    rows2 = [[lab, cell(np.hypot(*(est - P).T)), cell(errs[ref]), cell(D.min(axis=1)) if i == 0 else ""]
             for i, (lab, est, ref) in enumerate(zip(ctl, ctl.values(), ["Map, amplitude only", "Map, amplitude + lags (T28)",
                                                                       "Template matching, nearest tap"]))]
    table("T32  Control: the same free taps, calibrated on the other free taps instead of the grid "
          "(RMS / median error (mm) / share within 25 mm)",
          ["Method (leave one tap out)", "Calibrated on the other free taps", "Same features, calibrated on the grid (T31)",
           "Floor: distance to the nearest other free tap"], rows2,
          f"Leave one tap out over the {n} free taps: each tap is placed from the other {n - 1}, which are scattered "
          "randomly, not on a grid. The floor is how far the nearest other tap is, the error of a perfect "
          "nearest-tap lookup. Median tap-band peak: free taps "
          f"{np.median(np.array([t['peak'] for t in F]).max(axis=1)):.0f} mV, grid taps "
          f"{np.median(np.array([t['peak'] for t in G]).max(axis=1)):.0f} mV.")

    fig, ax = plt.subplots(1, 3, figsize=(16, 5.6), constrained_layout=True)
    keys = ["Map, amplitude + lags (T28)", "Template matching, weighted 3 best points",
            [k for k in E if k.startswith("TDOA")][0]]
    for a, lab in zip(ax, keys):
        est = E[lab]
        a.add_patch(plt.Rectangle((0, 0), 320, 320, fill=False, lw=1))
        a.scatter(*DISC_XY.T, s=260, facecolors="none", edgecolors="grey", lw=1.5, label="discs")
        a.scatter(*Xs.T, s=20, color="grey", marker="+", label="grid points (calibration)")
        for i in range(n):
            a.plot([P[i, 0], est[i, 0]], [P[i, 1], est[i, 1]], color="C3", lw=0.6, alpha=0.6)
        a.scatter(*P.T, s=10, color="k", label="camera (truth)")
        a.scatter(*est.T, s=8, color="C3", label="estimate")
        a.set(title=f"{lab}\nRMS {rms(errs[lab]):.0f} mm, median {np.median(errs[lab]):.0f} mm",
              xlim=(-10, 330), ylim=(330, -10), aspect="equal", xlabel="mm from left edge", ylabel="mm from top edge")
        a.legend(fontsize=7, loc="lower right")
    fig.suptitle("Free taps: each line joins the camera position to the locator's estimate")
    save(fig, "fig_free_taps.png")
    return errs, P



CTRL_RUNS = ["20261208-000317"]     # guided: 3 taps on each of B2, B5, C3, D4, E2, E5, camera-labelled


def control_known_points(gm, comb):
    """Known-points control: grid-calibrated locators on taps at six grid points, recorded after FREE-1 in the
    same setup. Error against the nominal point (the camera's position is checked against it too)."""
    F, P, E = free_tap_test(gm, comb, runs=CTRL_RUNS, control=True)
    nom = np.array([_point_xy(t["point"]) for t in F])
    cam = np.hypot(*(P - nom).T)
    rows = [["Camera position (check of the labels)", f"{np.sqrt(np.mean(cam ** 2)):.1f}", f"{np.median(cam):.1f}",
             f"{cam.max():.1f}", "—"]]
    for lab, est in E.items():
        e = np.hypot(*(est - nom).T)
        rows.append([lab, f"{np.sqrt(np.mean(e ** 2)):.0f}", f"{np.median(e):.0f}", f"{e.max():.0f}",
                     "yes" if np.median(e) <= 25 else "no"])
    per = {}
    for t, est in zip(F, E["Map, amplitude + lags (T28)"]):
        per.setdefault(t["point"], []).append(np.hypot(*(est - _point_xy(t["point"]))))
    table("T33  Known-points control: grid-calibrated locators on taps at six grid points, after FREE-1 (error vs the nominal point, mm)",
          ["Method", "RMS", "Median", "Max", "Median ≤ 25 mm?"], rows,
          f"Run {', '.join(CTRL_RUNS)}: {len(F)} taps kept (camera-matched, not a burst) on "
          f"{', '.join(sorted(per))}. Same calibration as T31 (all 154 grid taps). If the setup were unchanged since the "
          "grid, these taps should be placed about as well as in the grid's own leave-one-tap-out test (T30: map 19 mm "
          "RMS, template 21 mm). Map error per point (median): "
          + ", ".join(f"{p} {np.median(v):.0f}" for p, v in sorted(per.items())) + ".")
    return F, E


def live_locator_table():
    """T34: the live 2D locator (projects/tap-locator-2d, the exact C++ the Bela runs, built on the Mac as
    tools/locator2d_tool.cpp) with different calibration sets, tested on the camera-labelled taps."""
    import subprocess
    import tempfile
    exe = Path(tempfile.gettempdir()) / "locator2d_tool"
    subprocess.run(["clang++", "-std=c++11", "-O2", str(ROOT / "tools" / "locator2d_tool.cpp"), "-o", str(exe)], check=True)
    cal = ROOT / "labbook" / "calibration"
    G = ",".join(str(p) for p in sorted(cal.glob("grid-*.csv")))
    F = str(REC / f"labels-piezo-{FREE_RUNS[0]}.csv")
    C = str(REC / f"labels-piezo-{CTRL_RUNS[0]}.csv")

    def run(train, test, k):
        out = subprocess.run([str(exe), "test", train, test], capture_output=True, text=True, check=True,
                             env={**os.environ, "REC_DIR": str(REC), "TOPK": str(k)}, cwd=ROOT).stdout
        m = re.search(r"test (\d+) taps.*RMS ([\d.]+)\s+median ([\d.]+)\s+within 25 mm (\d+)%\s+max (\d+)", out)
        return f"{float(m[2]):.0f} / {float(m[3]):.0f} / {m[4]}%"
    rows = []
    for lab, train, k in [("Grid only (12e)", G, 5), ("Free taps only (FREE-1)", F, 1), ("Free taps only (FREE-1)", F, 5),
                          ("Grid + free taps (live calibration)", G + "," + F, 5)]:
        rows.append([lab, f"{k}", run(train, F, k), run(train, C, k)])
    table("T34  Live 2D locator (Bela code), calibration sets compared: RMS / median error (mm) / share within 25 mm",
          ["Calibration", "Top-k templates averaged", "Free taps (94; each left out of its own match)",
           "Control taps (15, not in the calibration)"], rows,
          "Same C++ as the Bela: causal 60 Hz–1 kHz band-pass, trigger on the sum of the four channels' "
          "noise-normalised levels (> 20), 30 ms window from 10 ms before the trigger decimated by 4, normalised "
          "cross-correlation with lags ±2 ms, position = score-weighted mean of the k best templates. Error against "
          "the camera position. The live templates.bin also includes the 15 control taps (262 taps in all).")


def live_locator_figure():
    """Figure for T34: where the live locator (grid + free-tap calibration, top 5) puts each camera-labelled tap.
    Free taps are each left out of their own match; control taps are not in the calibration. Per-tap estimates
    come from the same Bela C++ (tools/locator2d_tool.cpp, VERBOSE=1)."""
    import subprocess
    exe = Path(tempfile.gettempdir()) / "locator2d_tool"
    subprocess.run(["clang++", "-std=c++11", "-O2", str(ROOT / "tools" / "locator2d_tool.cpp"), "-o", str(exe)], check=True)
    G = ",".join(str(p) for p in sorted((ROOT / "labbook" / "calibration").glob("grid-*.csv")))
    F = str(REC / f"labels-piezo-{FREE_RUNS[0]}.csv")
    C = str(REC / f"labels-piezo-{CTRL_RUNS[0]}.csv")

    def per_tap(test):
        out = subprocess.run([str(exe), "test", G + "," + F, test], capture_output=True, text=True, check=True,
                             env={**os.environ, "REC_DIR": str(REC), "TOPK": "5", "VERBOSE": "1"}, cwd=ROOT).stdout
        m = re.findall(r"true (-?\d+),(-?\d+) est (-?\d+),(-?\d+)", out)
        a = np.array(m, dtype=float)
        return a[:, :2], a[:, 2:]
    (Pf, Ef), (Pc, Ec) = per_tap(F), per_tap(C)
    ef, ec = np.hypot(*(Ef - Pf).T), np.hypot(*(Ec - Pc).T)
    rms = lambda e: np.sqrt(np.mean(e ** 2))
    gx = [35 + 50 * i for i in range(6)]
    grid = np.array([(x, y) for x in gx for y in gx if not (x in (35, 285) and y in (35, 285))])

    fig, ax = plt.subplots(1, 2, figsize=(9, 4.7), constrained_layout=True, gridspec_kw={"width_ratios": [1.1, 1]})
    a = ax[0]
    a.add_patch(plt.Rectangle((0, 0), 320, 320, fill=False, lw=1))
    a.scatter(*DISC_XY.T, s=200, facecolors="none", edgecolors="grey", lw=1.5, label="discs")
    a.scatter(*grid.T, s=18, color="grey", marker="+", label="grid points")
    for P, E, col, lab in [(Pf, Ef, "C3", "free taps"), (Pc, Ec, "C0", "control taps")]:
        for p, e in zip(P, E):
            a.plot([p[0], e[0]], [p[1], e[1]], color=col, lw=0.7, alpha=0.7)
        a.scatter(*P.T, s=9, color="k")
        a.scatter(*E.T, s=9, color=col, label=f"{lab}: estimate")
    a.scatter([], [], s=9, color="k", label="camera (truth)")
    a.set(xlim=(-10, 330), ylim=(330, -10), aspect="equal", xlabel="mm from left edge", ylabel="mm from top edge",
          title="Truth to estimate, each line one tap")
    a.legend(fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=3, frameon=False)
    b = ax[1]
    for e, col, lab in [(ef, "C3", f"free taps ({len(ef)}): RMS {rms(ef):.0f} mm, median {np.median(ef):.0f} mm"),
                        (ec, "C0", f"control taps ({len(ec)}): RMS {rms(ec):.0f} mm, median {np.median(ec):.0f} mm")]:
        s = np.sort(e)
        b.step(s, np.arange(1, len(s) + 1) / len(s) * 100, where="post", color=col, label=lab)
    b.axvline(20, color="k", ls="--", lw=0.8, label="20 mm target (RMS)")
    b.axvline(25, color="grey", ls=":", lw=0.8, label="25 mm (half the grid spacing)")
    b.set(xlabel="error against the camera (mm)", ylabel="taps with error ≤ x (%)", xlim=(0, 60), ylim=(0, 101),
          title="Cumulative error")
    b.grid(alpha=0.3)
    b.legend(fontsize=7, loc="lower right")
    save(fig, "fig_live_locator.png")
    return ef, ec


# Wireless link bench test L1 runs (labbook/esp_link/, written by tools/esp_link/taplink.py test1)
LINK_RUNS = [
    ("ble-test1-20261208-015631", "BLE, interval left to the Mac (`c3-ble`)"),
    ("ble-test1-20261208-020041", "BLE, C3 asks for 15 ms (`c3-ble-15ms`); Mac kept 30 ms"),
    ("wifi-test1-20261208-020526", "Wi-Fi UDP, home network, C3 modem sleep off (`c3-wifi`), RSSI −53 dBm"),
    ("wifi-test1-20261208-025346", "Wi-Fi as L1-c, bridge firmware, C3 on the Bela's USB for power (control for L2)"),
]


def link_tests():
    """T35: wireless link bench test L1, C3 on the Mac's USB for power only. 500 pings at 20 Hz (one-way latency
    = RTT / 2), then 1000 generator taps at 5 Hz (delivery from seq, interval jitter)."""
    import csv
    sys.path.insert(0, str(ROOT / "tools" / "esp_link"))
    import taplink as tl
    rows = []
    for name, label in LINK_RUNS:
        with open(ROOT / "labbook" / "esp_link" / f"{name}.csv") as f:
            recs = list(csv.DictReader(f))
        rtts = [float(r["rtt_ms"]) for r in recs if r["kind"] == "ping"]
        taps = [(int(r["id"]), float(r["t_recv"])) for r in recs if r["kind"] == "tap" and r["src"] == "g"]
        p = tl.rtt_stats(rtts, 500)
        g = tl.seq_stats([s for s, _ in taps], expected=1000)
        gaps = [(b - a) * 1e3 for (_, a), (_, b) in zip(taps, taps[1:])]
        jit = tl.percentile([abs(x - 200.0) for x in gaps], 95)
        ok, one_way = tl.verdict(p, g)
        rows.append([f"`{name}`", label, f"{p['answered']}/500", f"{p['median_ms']:.1f} / {p['p95_ms']:.1f} / "
                     f"{p['max_ms']:.1f}", f"{p['median_ms'] / 2:.1f} / {one_way:.1f}", f"{g['unique']}/1000",
                     f"{jit:.1f}", f"{100 * sum(r > 20 for r in rtts) / len(rtts):.0f} %", "PASS" if ok else "FAIL"])
    table("T35  Wireless link bench test L1 (C3 on the Mac's USB for power only)",
          ["Run", "Radio / setting", "Pings answered", "RTT median / p95 / max (ms)", "One-way median / p95 (ms)",
           "Fake taps delivered", "Interval jitter p95 (ms)", "Slow pings", "Verdict"], rows,
          "Pass: delivery ≥ 99.9 % (pings and taps) and one-way p95 < 30 ms. One-way = RTT / 2. Interval jitter: "
          "|gap between arrivals − 200 ms|, 95th percentile. Slow pings: share with RTT > 20 ms.")


# Cloud relay (cloud/): the same L1 test, Mac -> Cloudflare Worker -> C3 -> Cloudflare -> Mac. L1-c is the local
# Wi-Fi reference (same C3, same home network, UDP straight to the Mac).
CLOUD_RUNS = [
    ("wifi-test1-20261208-020526", "L1-c (reference): local Wi-Fi UDP, Mac and C3 on the home network"),
    ("cloud-test1-20261209-184027", "C1: through the Cloudflare relay (TLS WebSocket both ends), C3 on the Mac's USB"),
]


def cloud_tests():
    """T47: cloud relay test C1 against local Wi-Fi L1-c. Same method as T35 (500 pings at 20 Hz, 1000 generator
    taps at 5 Hz). Pass for C1: 100 % delivery; latency is reported, not judged (the internet path)."""
    import csv
    sys.path.insert(0, str(ROOT / "tools" / "esp_link"))
    import taplink as tl
    rows = []
    for name, label in CLOUD_RUNS:
        with open(ROOT / "labbook" / "esp_link" / f"{name}.csv") as f:
            recs = list(csv.DictReader(f))
        rtts = [float(r["rtt_ms"]) for r in recs if r["kind"] == "ping"]
        taps = [(int(r["id"]), float(r["t_recv"])) for r in recs if r["kind"] == "tap" and r["src"] == "g"]
        p = tl.rtt_stats(rtts, 500)
        g = tl.seq_stats([q for q, _ in taps], expected=1000)
        gaps = [(b - a) * 1e3 for (_, a), (_, b) in zip(taps, taps[1:])]
        jit = tl.percentile([abs(x - 200.0) for x in gaps], 95)
        rows.append([f"`{name}`", label, f"{p['answered']}/500",
                     f"{p['median_ms']:.1f} / {tl.percentile(rtts, 5):.1f} / {p['p95_ms']:.1f} / {p['max_ms']:.1f}",
                     f"{g['unique']}/1000", f"{jit:.1f}",
                     "PASS" if g["unique"] == 1000 and p["answered"] == 500 else "FAIL"])
    table("T47  Cloud relay C1 vs local Wi-Fi L1-c (round trip Mac -> C3 -> Mac)",
          ["Run", "Path", "Pings answered", "RTT median / p5 / p95 / max (ms)", "Fake taps delivered",
           "Interval jitter p95 (ms)", "Delivery (C1 criterion)"], rows,
          "C1 pass: 1000/1000 taps and 500/500 pings. RTT is the full loop Mac -> relay -> C3 -> relay -> Mac; a "
          "viewer elsewhere sees roughly half of it after the tap. Jitter as T35.")


# L3: does the C3 on the Bela's USB add noise? piezo-recorder, quiet table, 30 s each, in this order.
# (recording, role, label). role "control" = C3 unplugged; the first and last runs are controls, and their
# mean is the reference. Fill in as the runs are made.
NOISE_LINK_RUNS = [
    ("20261208-022700", "control", "N0: C3 unplugged"),
    ("20261208-023325", "test", "N1: C3 on the Bela's USB, Wi-Fi joined, idle (one disturbance at 24 s)"),
    ("20261208-023423", "test", "N2: C3 on the Bela's USB, sending at 23 Hz"),
    ("20261208-023632", "control", "N3: C3 unplugged again"),
    ("20261208-023957", "test", "N1b: repeat of N1 (C3 plugged back in, idle)"),
]


def noise_link_checks():
    """T36: L3, quiet-table noise with the C3 unplugged / plugged and idle / plugged and sending (generator at
    23 Hz, not a mains harmonic, so traffic-related interference would show at 23 Hz multiples). Same method as T24:
    medians of 1 s slices from 2 s, filtered = the locator's 60 Hz–1 kHz band."""
    if not NOISE_LINK_RUNS:
        return
    res = []
    for name, role, label in NOISE_LINK_RUNS:
        x, rate = read_wav(REC / f"piezo-{name}.wav")
        v = x * FULL_SCALE_MV
        n = int(len(v) / rate)
        per = []
        for c in range(4):
            sl = [band_levels(v[t * rate:(t + 1) * rate, c], rate) for t in range(2, n)]
            b = bandpass(v[:, c] - v[:, c].mean(), rate, *TAP_BAND)
            per.append({"hum": np.median([s["hum50"] for s in sl]), "tap": np.median([s["tap"] for s in sl]),
                        "hf": np.median([s["5-22k"] for s in sl]), "peak": np.abs(b[2 * rate:]).max()})
        res.append((name, role, label, per))
    ctrl = [r[3] for r in res if r[1] == "control"]
    ref = [{k: np.mean([p[c][k] for p in ctrl]) for k in ("hum", "tap", "hf", "peak")} for c in range(4)]
    rows = []
    for name, role, label, per in res:
        d_tap = [20 * np.log10(per[c]["tap"] / ref[c]["tap"]) for c in range(4)]
        peak_ratio = [per[c]["peak"] / ref[c]["peak"] for c in range(4)]
        ok = all(abs(d) < 1.0 for d in d_tap) and all(r <= 2.0 for r in peak_ratio)
        ok_rise = all(d < 1.0 for d in d_tap) and all(r <= 2.0 for r in peak_ratio)
        rows.append([label, f"`{name}`", " / ".join(f"{p['hum']:.2f}" for p in per),
                     " / ".join(f"{p['tap']:.3f}" for p in per), " / ".join(f"{d:+.1f}" for d in d_tap),
                     " / ".join(f"{p['hf']:.3f}" for p in per), " / ".join(f"{p['peak']:.1f}" for p in per),
                     "control" if role == "control" else ("PASS" if ok else "FAIL"),
                     "control" if role == "control" else ("PASS" if ok_rise else "FAIL")])
    table("T36  L3: noise with the C3 on the Bela's USB (ch 1 / 2 / 3 / 4; medians of 1 s slices from 2 s)",
          ["Run", "Recording", "50 Hz (mV)", "Tap band 60 Hz–1 kHz (mV)", "Tap band vs controls (dB)",
           "5–22 kHz (mV)", "Filtered peak, max (mV)", "Verdict, ±1 dB (lab book)", "Verdict, rise < 1 dB (as first stated)"], rows,
          "Reference = mean of the C3-unplugged controls (N0 and N3). Pass: tap band within ±1 dB of the reference on "
          "every channel (lab book) or less than 1 dB above it (as the test was first stated; Appendix C), and the "
          "filtered max peak at most 2× the reference (no new bursts). The two "
          "controls must agree within 1 dB, or the room changed and the set is repeated.")


# Camera ground truth (tools/camlabel): checked on synthetic data, then on validation runs
# ---------------------------------------------------------------------------
CAM_START, CAM_END = "<!-- camera tables start -->", "<!-- camera tables end -->"


def camera_synthetic_check():
    """TC1 + fig_cam1: run the camera labeller on a synthetic video whose homography, clock offset,
    drift and fingertip positions are known (tools/camlabel/synth.py)."""
    sys.path.insert(0, str(ROOT / "tools" / "camlabel"))
    import cv2
    import camlabel as cl
    import synth
    tmp = Path(tempfile.mkdtemp(prefix="camcheck-"))
    burst = 2.47 + 4.0
    tr = synth.make(tmp, extra_click_at=3.0, burst_at=burst, seed=1)
    st = cl.Setup(tr["corners_px"])
    rows, s = cl.label_taps(tmp / "video.mp4", tmp / "piezo.wav", st)
    T = np.array([q["t_wav_contact"] for q in tr["taps"]])
    E = []
    for r in rows:
        if r["flag"] == "ok":
            g = tr["taps"][int(np.argmin(np.abs(T - r["t"])))]
            E.append([r["x_mm"] - g["x_mm"], r["y_mm"] - g["y_mm"]])
    E = np.array(E)
    sc = cl.score_labels(rows, cl.parse_grid("3x3:100"))
    flags = {}
    for r in rows:
        flags[r["flag"]] = flags.get(r["flag"], 0) + 1
    rms = lambda e: np.sqrt(np.mean(np.sum(e ** 2, 1)))  # noqa: E731
    table("TC1  Camera labeller on synthetic data (known truth)",
          ["Quantity", "True", "Recovered", "Pass criterion", "Pass?"],
          [["Clock offset (s)", f"{tr['offset']:.3f}", f"{s['offset']:.4f}", "within 10 ms",
            "yes" if abs(s["offset"] - tr["offset"]) < 0.01 else "no"],
           ["Clock drift (ppm)", f"{tr['drift_ppm']:.0f}", f"{s['drift_ppm']:.0f}", "within 20 ppm",
            "yes" if abs(s["drift_ppm"] - tr["drift_ppm"]) < 20 else "no"],
           ["Sync residual RMS / max (ms)", "—", f"{s['resid_rms_ms']:.1f} / {s['resid_max_ms']:.1f}", "RMS < 5 ms",
            "yes" if s["resid_rms_ms"] < 5 else "no"],
           ["Events matched", f"{len(tr['taps'])} taps + 1 silent burst + 1 extra click",
            f"{s['n_matched']} of {s['n_piezo']} piezo / {s['n_video']} clicks; flags {flags}",
            "all taps ok, burst flagged", "yes" if flags.get("ok") == len(tr["taps"]) and flags.get("no_video_tap") == 1 else "no"],
           ["Position error, raw RMS / max (mm)", "0", f"{rms(E):.1f} / {np.linalg.norm(E, axis=1).max():.1f}",
            "< 6 mm", "yes" if rms(E) < 6 else "no"],
           ["Mean error (bias) dx, dy (mm)", "—", f"{E[:, 0].mean():+.1f}, {E[:, 1].mean():+.1f}", "—", "—"],
           ["Bias-corrected RMS / max (mm), 2-fold", "0",
            f"{sc['rms_corrected_mm']:.1f} / {sc['max_corrected_mm']:.1f}", "< 2 mm",
            "yes" if sc["rms_corrected_mm"] < 2 else "no"]],
          "Synthetic: 960×540, 30 fps, board seen at an angle (far edge ≈1 px/mm, near edge ≈2 px/mm), "
          "3 taps at each of 9 points plus a 3-tap sync pattern. The bias is the green band sitting a few mm "
          "above the board; it is removed using the other half of the points (2-fold), as in the validation protocol.")
    fr = cl.grab_frame(tmp / "video.mp4", tr["taps"][12]["t_video"] + 0.01)
    m = cl.BOARD_HALF_MM
    poly = cl.mm_to_px(st.H, [(-m, m), (m, m), (m, -m), (-m, -m)]).astype(np.int32)
    cv2.polylines(fr, [poly], True, (0, 0, 255), 2)
    for r in rows:
        if r["flag"] == "ok":
            u, v = cl.mm_to_px(st.H, [(r["x_mm"], r["y_mm"])])[0]
            cv2.circle(fr, (int(u), int(v)), 4, (255, 0, 255), -1)
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.8), constrained_layout=True, gridspec_kw={"width_ratios": [1.6, 1]})
    ax[0].imshow(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
    ax[0].set(title="Synthetic camera view: board outline from the 4 corner points (red), tap labels (magenta)")
    ax[0].axis("off")
    ax[1].scatter(E[:, 0], E[:, 1], s=14, label=f"raw (RMS {rms(E):.1f} mm)")
    Ec = sc["errors_corrected"]
    ax[1].scatter(Ec[:, 0], Ec[:, 1], s=14, marker="x", label=f"bias-corrected, 2-fold (RMS {rms(Ec):.1f} mm)")
    ax[1].add_patch(plt.Circle((0, 0), 5, fill=False, ls="--", color="k"))
    ax[1].set(xlim=(-8, 8), ylim=(-8, 8), aspect="equal", xlabel="x error (mm)", ylabel="y error (mm)",
              title="Label error vs truth (dashed: 5 mm)")
    ax[1].legend(fontsize=8, loc="lower left")
    save(fig, "fig_cam1_synthetic_check.png")
    shutil.rmtree(tmp, ignore_errors=True)


def camera_validation(labels_csv, grid="6x6:50", name=None, n_first=None):
    """TC2 + fig_cam2: score a real validation run's camera labels against the nearest grid point
    (validation protocol in tools/camlabel/README.md)."""
    sys.path.insert(0, str(ROOT / "tools" / "camlabel"))
    import camlabel as cl
    rows = cl.read_csv(labels_csv)
    for r in rows:
        r["x_mm"], r["y_mm"] = float(r["x_mm"]), float(r["y_mm"])
    if n_first:   # protocol span only: first to n_first-th labelled tap (clicks before/after it are outside the protocol)
        ok_idx = [i for i, r in enumerate(rows) if r["flag"] == "ok"]
        rows = rows[ok_idx[0]:ok_idx[n_first - 1] + 1] if len(ok_idx) >= n_first else rows
    g = cl.parse_grid(grid)
    if any(r.get("point") for r in rows):   # guided round: each tap belongs to a named point
        a = [r for r in rows if r.get("point")]
        sc = cl.score_assigned([[r["x_mm"], r["y_mm"]] for r in a], [[float(r["mark_x"]), float(r["mark_y"])] for r in a])
        sc["n_events"] = len(rows)
        sc["n_heard"] = len(a) + sum(r["flag"] == "no_tip" for r in rows)
        sc["frac_labelled"] = len(a) / max(1, sc["n_heard"])
    else:
        sc = cl.score_labels(rows, g)
    name = (name or Path(labels_csv).name) + (f", first {n_first} labelled taps" if n_first else ", all taps")
    ok = sc["rms_corrected_mm"] <= 5 and sc["max_corrected_mm"] <= 12.5 and sc["frac_labelled"] >= 0.95
    table(f"TC2  Camera validation: {name}", ["Quantity", "Value", "Pass criterion"],
          [["Events / taps (excl. piezo-only and no-dip clicks) / labelled",
            f"{sc['n_events']} / {sc['n_heard']} / {sc['n_labelled']}", "≥ 95% of taps labelled"],
           ["Bias dx, dy (mm)", f"{sc['bias_mm'][0]:+.1f}, {sc['bias_mm'][1]:+.1f}", "—"],
           ["Raw RMS / max (mm)", f"{sc['rms_raw_mm']:.1f} / {sc['max_raw_mm']:.1f}", "—"],
           ["Bias-corrected RMS / max (mm), 2-fold", f"{sc['rms_corrected_mm']:.1f} / {sc['max_corrected_mm']:.1f}",
            "RMS ≤ 5 mm, max ≤ 12.5 mm"],
           ["Result", "PASS" if ok else "FAIL", ""]])
    fig, ax = plt.subplots(figsize=(5.5, 5.5), constrained_layout=True)
    Ec = sc["errors_corrected"]
    ax.scatter(Ec[:, 0], Ec[:, 1], s=14)
    ax.add_patch(plt.Circle((0, 0), 5, fill=False, ls="--", color="k"))
    ax.set(aspect="equal", xlabel="x error (mm)", ylabel="y error (mm)", title=f"Camera label error, {name}")
    save(fig, f"fig_cam2_validation_{Path(labels_csv).stem}{'_n' + str(n_first) if n_first else ''}.png")
    return sc


def write_camera_tables(cam_tables):
    """Replace the camera block of tables.md (so `make_figures.py camera` needn't rerun everything)."""
    p = ROOT / "labbook" / "tables.md"
    old = p.read_text() if p.exists() else "# Generated tables\n\n"
    block = CAM_START + "\n\n" + "\n".join(cam_tables) + "\n" + CAM_END + "\n"
    if CAM_START in old:
        old = old[:old.index(CAM_START)] + block + old[old.index(CAM_END) + len(CAM_END) + 1:]
    else:
        old = old.rstrip("\n") + "\n\n" + block
    p.write_text(old)


HW3_RUNS = [("20261208-180919", "H3-1: after the flip and case", 9.0),
            ("20261208-181546", "H3-2: disc 1 lead fixed", 9.0),
            ("20261208-182027", "H3-3: quiet only", 19.0)]
   # name, label, end of the quiet start (s)


def hw3_checks():
    """T37: hardware 3 checks. Quiet part (1 s slices from 2 s to the end of the quiet start) as T24; output range
    over the whole run (clipping); live-detector triggers (tools/locator2d_tool.cpp, same code as the Bela)."""
    import subprocess
    import tempfile
    exe = Path(tempfile.gettempdir()) / "locator2d_tool"
    subprocess.run(["clang++", "-std=c++11", "-O2", str(ROOT / "tools" / "locator2d_tool.cpp"), "-o", str(exe)], check=True)
    rows = []
    for name, label, q1 in HW3_RUNS:
        x, rate = read_wav(REC / f"piezo-{name}.wav")
        v = x * FULL_SCALE_MV
        hum, bg, rng = [], [], []
        for c in range(4):
            b = bandpass(v[:, c] - v[:, c].mean(), rate, *TAP_BAND)
            sl = range(2, int(q1))
            hum.append(np.median([band_levels(v[t * rate:(t + 1) * rate, c], rate)["hum50"] for t in sl]))
            bg.append(np.median([np.sqrt(np.mean(b[t * rate:(t + 1) * rate] ** 2)) for t in sl]))
            bias = np.median(v[2 * rate:int(q1 * rate), c])
            rng.append(max(bias - v[:, c].min(), v[:, c].max() - bias))
        trig = subprocess.run([str(exe), "triggers", str(REC / f"piezo-{name}.wav")], capture_output=True, text=True,
                              check=True).stdout.split()
        rows.append([label, f"`{name}`", " / ".join(f"{h:.1f}" for h in hum), " / ".join(f"{b:.2f}" for b in bg),
                     " / ".join(f"{r:.0f}" for r in rng), f"{len(trig)}: " + ", ".join(f"{float(t):.1f}" for t in trig[:12])
                     + (" …" if len(trig) > 12 else "")])
    table("T37  Hardware 3 checks (board flipped, felt feet, case): ch 1 / 2 / 3 / 4",
          ["Run", "Recording", "50 Hz, quiet (mV)", "Tap-band RMS, quiet (mV)", "Largest swing from bias (mV)",
           "Live-detector triggers (s)"], rows,
          "Reference Q12 (T24, before the flip): 50 Hz 3.3 / 1.2 / 2.4 / 7.0 mV. Clipping would be a swing near ≈ 1600 mV. "
          "After the flip the channels sit at: ch 1 top-right, ch 2 top-left, ch 3 bottom-left, ch 4 bottom-right.")


def soft_tap_limit(name):
    """T38: super-soft taps at the centre. Offline events = tap-band peaks (FFT band-pass) where the sum over channels
    of |y| / quiet RMS exceeds 15, 0.5 s apart, after the quiet start; each is checked against the live detector's
    triggers (within 50 ms). Margin = peak / quiet RMS per channel."""
    import subprocess
    import tempfile
    exe = Path(tempfile.gettempdir()) / "locator2d_tool"
    subprocess.run(["clang++", "-std=c++11", "-O2", str(ROOT / "tools" / "locator2d_tool.cpp"), "-o", str(exe)], check=True)
    x, rate = read_wav(REC / f"piezo-{name}.wav")
    v = x * FULL_SCALE_MV
    B = np.array([bandpass(v[:, c] - v[:, c].mean(), rate, *TAP_BAND) for c in range(4)])
    q = slice(int(1 * rate), int(4.5 * rate))
    rms = np.sqrt(np.mean(B[:, q] ** 2, axis=1))
    stat = (np.abs(B) / rms[:, None]).sum(axis=0)
    trig = np.array([float(t) for t in subprocess.run([str(exe), "triggers", str(REC / f"piezo-{name}.wav")],
                                                      capture_output=True, text=True, check=True).stdout.split()])
    rows, i = [], int(4.5 * rate)
    while i < len(stat) - int(0.1 * rate):
        if stat[i] < 15:
            i += 1
            continue
        k = i + int(np.argmax(stat[i:i + int(0.05 * rate)]))
        pk = np.abs(B[:, k - int(0.01 * rate):k + int(0.03 * rate)]).max(axis=1)
        hit = len(trig) and np.min(np.abs(trig - k / rate)) < 0.05
        rows.append([f"{k / rate:.2f}", " / ".join(f"{p:.1f}" for p in pk), " / ".join(f"{20 * np.log10(p / r):.0f}" for p, r in zip(pk, rms)),
                     "yes" if hit else "**no**"])
        i = k + int(0.5 * rate)
    table(f"T38  Super-soft taps at the centre (`{name}`): ch 1 / 2 / 3 / 4",
          ["Time (s)", "Tap-band peak (mV)", "Peak / quiet RMS (dB)", "Live detector triggered?"], rows,
          f"Quiet RMS (1–4.5 s): {' / '.join(f'{r:.2f}' for r in rms)} mV. Live-detector triggers in the run: "
          f"{len(trig)}. The live detector triggers when the sum over channels of |y| / running mean |y| exceeds 20 "
          "(causal filter, so part of the 50 Hz stays in its noise estimate).")


def detector_notch_test():
    """T39: live detector with and without a 50 Hz notch, over trigger thresholds (tools/locator2d_tool.cpp = Bela code)."""
    import subprocess
    import tempfile
    exe = Path(tempfile.gettempdir()) / "locator2d_tool"
    subprocess.run(["clang++", "-std=c++11", "-O2", str(ROOT / "tools" / "locator2d_tool.cpp"), "-o", str(exe)], check=True)
    soft_t = [7.0, 8.7, 10.2, 12.3, 15.0]           # H3-4 taps (T38)
    G = ",".join(str(p) for p in sorted((ROOT / "labbook" / "calibration").glob("grid-*.csv")))
    F = str(REC / f"labels-piezo-{FREE_RUNS[0]}.csv")

    def trig(name, env):
        out = subprocess.run([str(exe), "triggers", str(REC / f"piezo-{name}.wav")], capture_output=True, text=True,
                             check=True, env=env).stdout.split()
        return np.array([float(t) for t in out])
    rows = []
    for notch, x in [(0, 20), (0, 12), (1, 20), (1, 30), (1, 40), (1, 50)]:
        env = {**os.environ, "NOTCH50": str(notch), "TRIGGER_X": str(x), "TOPK": "5", "REC_DIR": str(REC)}
        ts = trig("20261208-182542", env)
        soft = sum(1 for t in soft_t if len(ts) and np.min(np.abs(ts - t)) < 0.2)
        h2 = trig("20261208-181546", env)
        q3 = trig("20261208-182027", env)
        out = subprocess.run([str(exe), "test", G + "," + F, F], capture_output=True, text=True, check=True, env=env,
                             cwd=ROOT).stdout
        mm = re.search(r"missed, (\d+) triggers\): RMS ([\d.]+)\s+median ([\d.]+)", out)
        miss = re.search(r"\((\d+) labels, (\d+) missed", out)
        rows.append(["on" if notch else "off", f"{x}", f"{soft} / 5", f"{len(h2)} (8 taps; {sum(h2 < 10)} in the quiet start)",
                     f"{len(q3)}", f"{94 - int(miss[2])} / 94, {mm[1]} triggers", f"{float(mm[2]):.1f} / {float(mm[3]):.1f}"])
    table("T39  Live detector: 50 Hz notch and trigger threshold",
          ["50 Hz notch", "Threshold", "H3-4 super-soft taps detected", "H3-2 triggers", "H3-3 'quiet' triggers",
           "FREE-1 taps detected", "FREE-1 RMS / median error (mm)"], rows,
          "Notch: biquad at 50 Hz, Q 5, after the 60 Hz–1 kHz band-pass. H3-3 was meant to be quiet but contains six real "
          "events of the same size as the super-soft taps (21–53 dB above background at 3.3, 3.6, 4.9, 15.6, 16.0, 17.0 s); "
          "events after 17.0 s are at the background level. FREE-1 error: grid + FREE-1 templates built with the same "
          "detector setting, each tap left out (as T34).")


HW3_CAM_RUNS = [("CAM-H3-1", "live-taps-hw3-check2.csv", "none (setup just made)"),
                ("CAM-H3-2", "live-taps-hw3-check2-r2.csv", "CAM-H3-1's mean error removed (-2.5, -4.1 mm)"),
                ("CAM-H3-3", "live-taps-hw3-check3.csv", "none (second setup, before runs 6-10)")]


def camera_hw3_check():
    """TC4 + fig_cam4: camera accuracy on hardware 3 (flipped board, references = the drawn disc centres clicked
    by channel, `--ref channels`). Two guided 32-point rounds; the second ran with the first's bias removed, so its
    raw error is a held-out test of that correction."""
    sys.path.insert(0, str(ROOT / "tools" / "camlabel"))
    import camlabel as cl
    rows_out, scs = [], []
    for name, f, applied in HW3_CAM_RUNS:
        rows = cl.read_csv(REC / f)
        a = [r for r in rows if r.get("point")]
        P = [[float(r["x_mm"]), float(r["y_mm"])] for r in a]
        T = [[float(r["mark_x"]), float(r["mark_y"])] for r in a]
        sc = cl.score_assigned(P, T)
        lags = np.array([float(r["lag_ms"]) for r in a])
        n = {k: sum(r["flag"] == k for r in rows) for k in ("undone", "no_tip", "no_dip", "off_target", "after_round")}
        ok = sc["rms_corrected_mm"] <= 5 and sc["max_corrected_mm"] <= 12.5
        rows_out.append([name, f"`{f}`", applied, f"{len(set(r['point'] for r in a))} / 32", str(n["undone"]),
                         f"{sc['bias_mm'][0]:+.1f}, {sc['bias_mm'][1]:+.1f}",
                         f"{sc['rms_raw_mm']:.1f} / {sc['max_raw_mm']:.1f}",
                         f"{sc['rms_corrected_mm']:.1f} / {sc['max_corrected_mm']:.1f}",
                         f"{np.median(lags):.0f} ({np.percentile(lags, 25):.0f}–{np.percentile(lags, 75):.0f})",
                         f"{n['no_tip']} / {n['no_dip'] + n['off_target'] + n['after_round']}",
                         "**PASS**" if ok else "FAIL"])
        scs.append((name, sc))
    table("TC4  Camera accuracy on hardware 3 (disc-centre references, guided 32-point rounds)",
          ["Round", "Log", "Bias already applied", "Points labelled", "Retakes (undone)", "Mean error dx, dy (mm)",
           "Raw RMS / max (mm)", "Bias-corrected RMS / max (mm), 2-fold", "Lag, median (IQR) ms",
           "Mic clicks with no finger / other unassigned", "Accuracy (RMS ≤ 5, max ≤ 12.5 mm)"], rows_out,
          "Truth = the grid point the tool asked for. Camera 1 (iPhone, Continuity), mic 2 (MacBook), yellow band, "
          "references = the four disc centres drawn on the tapping side, clicked in channel order. 'Mic clicks with no "
          "finger' are sounds with no band in view (talking, keyboard, hand movement); the tool's ≥ 95 % labelled rule "
          "counts them as missed taps, so it is not met as written, but every one of the 32 targets got a label.")
    fig, axs = plt.subplots(1, 3, figsize=(14, 5), constrained_layout=True)
    for ax, (name, sc), key, lab in zip(axs, scs, ["errors_corrected", "errors", "errors_corrected"],
                                        ["bias-corrected (2-fold)", "raw, with CAM-H3-1's bias removed",
                                         "bias-corrected (2-fold)"]):
        E = sc[key]
        ax.scatter(E[:, 0], E[:, 1], s=16)
        for r in (5, 12.5):
            ax.add_patch(plt.Circle((0, 0), r, fill=False, ls="--", color="k" if r == 5 else "0.6"))
        ax.axhline(0, color="0.85", lw=0.8)
        ax.axvline(0, color="0.85", lw=0.8)
        ax.set(aspect="equal", xlim=(-14, 14), ylim=(-14, 14), xlabel="x error (mm)", ylabel="y error (mm)",
               title=f"{name}: {lab}")
    save(fig, "fig_cam4_hw3_accuracy.png")
    return scs


# Hardware 3 calibration runs (camera-labelled free fingertip taps, 2 min each, 8 Dec evening). The last one is
# held out as the test set of the learning curve (T40) and never trained on.
HW3_CAL_RUNS = ["20261208-215629", "20261208-220001", "20261208-220454", "20261208-221027", "20261208-221909",
                "20261208-223658", "20261208-224225", "20261208-224608", "20261208-225008", "20261208-225449"]
HW3_DISCS = np.array([[35, 285], [35, 35], [285, 35], [285, 285]], float)   # ch 1-4, top-left frame (C 27)


def hw3_tap_set(runs=None, drop_off_board=True):
    """Every labelled tap of the hardware 3 runs through the Bela's own detector (notch on, threshold 40,
    decision 44): dict with run index, xy (mm, top-left frame), the detector window (decimated) and the
    full-rate band-passed window. Off-board labels (outside 0-320 mm) are dropped."""
    import subprocess
    runs = runs or HW3_CAL_RUNS
    exe = Path(tempfile.gettempdir()) / "locator2d_tool"
    subprocess.run(["clang++", "-std=c++11", "-O2", str(ROOT / "tools" / "locator2d_tool.cpp"), "-o", str(exe)], check=True)
    out = Path(tempfile.gettempdir()) / "hw3_taps.bin"
    lst = ",".join(str(REC / f"labels-piezo-{r}.csv") for r in runs)
    subprocess.run([str(exe), "dump", str(out), lst], check=True, capture_output=True,
                   env={**os.environ, "REC_DIR": str(REC), "NOTCH50": "1", "TRIGGER_X": "40"}, cwd=ROOT)
    b = out.read_bytes()
    n, nch, wl, fl, pre, dec = struct.unpack("<6i", b[:24])
    rec = 4 + 12 + 4 * nch * (wl + fl)
    src, xy, W, F = [], [], [], []
    for i in range(n):
        o = 24 + i * rec
        src.append(struct.unpack("<i", b[o:o + 4])[0])
        xy.append(struct.unpack("<3f", b[o + 4:o + 16])[1:])
        a = np.frombuffer(b, "<f4", nch * (wl + fl), o + 16)
        W.append(a[:nch * wl].reshape(nch, wl))
        F.append(a[nch * wl:].reshape(nch, fl))
    xy = np.array(xy, float)
    keep = np.all((xy >= 0) & (xy <= 320), axis=1) if drop_off_board else np.ones(len(xy), bool)
    return {"run": np.array(src)[keep], "xy": xy[keep], "W": np.array(W)[keep], "F": np.array(F)[keep],
            "pre": pre, "dec": dec, "n_dropped": int((~keep).sum()), "runs": runs}


def _tm_scores(W, maxlag=22):
    """S[i, j] = the Bela's template score of window i against tap j's template (max over lags of the
    normalised dot product, all channels shifted together), as loc2d::templateScore."""
    n, nch, wl = W.shape
    L = wl - 2 * maxlag
    T = W[:, :, maxlag:maxlag + L].reshape(n, -1)
    T = T / (np.linalg.norm(T, axis=1, keepdims=True) + 1e-12)
    S = np.full((n, n), -2.0)
    for lag in range(2 * maxlag + 1):
        seg = W[:, :, lag:lag + L].reshape(n, -1)
        seg = seg / (np.linalg.norm(seg, axis=1, keepdims=True) + 1e-12)
        S = np.maximum(S, seg @ T.T)
    return S


def _tm_predict(S, xy, test, train, k):
    """loc2d::match: score-weighted mean of the k best templates, weights above the (k+1)-th score."""
    s = S[np.ix_(test, train)]
    o = np.argsort(-s, axis=1)[:, :k + 1]
    so = np.take_along_axis(s, o, 1)
    use = min(k, len(train))
    floor = so[:, use] if so.shape[1] > use else so[:, use - 1] - 1e-3
    w = so[:, :use] - floor[:, None] + 1e-3
    P = xy[np.asarray(train)[o[:, :use]]]
    return (w[:, :, None] * P).sum(1) / w.sum(1, keepdims=True)


def _levels(d, ms=20.0):
    """log10 RMS per channel over the first `ms` after the trigger, minus the mean over channels."""
    seg = d["F"][:, :, d["pre"]:d["pre"] + int(round(ms * 44.1))]
    a = np.log10(np.sqrt((seg ** 2).mean(axis=2)) + 1e-9)
    return a - a.mean(axis=1, keepdims=True)


def _amp_predict(Aw, xy, test, train, rng):
    """Amplitude map: k-NN (5, inverse-distance) on the channel level ratios. The level window (3, 5, 10 or
    20 ms after the trigger) is chosen by 3-fold CV on the training taps only: later in the tap the board's
    ringing dominates and the levels say little about position (dry run, 8 Dec: 20 ms 82-91 mm, 3-5 ms 37-39)."""
    train = np.asarray(train)
    folds = np.array_split(rng.permutation(train), 3)
    best, bw = np.inf, None
    for w, A in Aw.items():
        e = []
        for f in range(3):
            tr = np.concatenate([folds[q] for q in range(3) if q != f])
            e.append(((_knn_predict(A, xy, folds[f], tr) - xy[folds[f]]) ** 2).sum(1))
        r = float(np.mean(np.concatenate(e)))
        if r < best:
            best, bw = r, w
    return _knn_predict(Aw[bw], xy, test, train), bw


def _onsets(d, frac=0.25):
    """Arrival time per channel (s): first crossing of frac x the channel's peak |y| in the 20 ms after the
    trigger, searched from 5 ms before it, linearly interpolated."""
    F, pre = d["F"], d["pre"]
    seg = np.abs(F[:, :, pre - 220:pre + 882])
    thr = frac * seg.max(axis=2, keepdims=True)
    above = seg >= thr
    i = above.argmax(axis=2)
    a0 = np.take_along_axis(seg, np.maximum(i - 1, 0)[..., None], 2)[..., 0]
    a1 = np.take_along_axis(seg, i[..., None], 2)[..., 0]
    th = thr[..., 0]
    frac_i = np.where(a1 > a0, (th - a0) / (a1 - a0 + 1e-12), 0.0)
    return (i - 1 + np.clip(frac_i, 0, 1)) / 44100.0


_PAIRS = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
_GRID = np.stack(np.meshgrid(np.arange(0, 321, 4.0), np.arange(0, 321, 4.0)), -1).reshape(-1, 2)


def _tdoa_predict(dt, xy, test, train):
    """Time difference of arrival: one wave speed fitted on the training taps (least squares on
    dt_ij = (d_i - d_j) / v), then each test tap placed at the grid point (4 mm) whose predicted
    differences best match the measured ones."""
    D = np.linalg.norm(xy[:, None, :] - HW3_DISCS[None], axis=2)
    dd = np.stack([D[:, i] - D[:, j] for i, j in _PAIRS], 1)[train].ravel() / 1000.0
    meas = np.stack([dt[:, i] - dt[:, j] for i, j in _PAIRS], 1)
    slow = float(dd @ meas[train].ravel() / (dd @ dd))          # 1 / v
    G = np.linalg.norm(_GRID[:, None, :] - HW3_DISCS[None], axis=2) / 1000.0
    pred = np.stack([G[:, i] - G[:, j] for i, j in _PAIRS], 1) * slow
    err = ((meas[test][:, None, :] - pred[None]) ** 2).sum(2)
    return _GRID[err.argmin(1)], 1 / slow


def _knn_predict(X, xy, test, train, k=5):
    d = np.linalg.norm(X[test][:, None, :] - X[train][None], axis=2)
    o = np.argsort(d, axis=1)[:, :k]
    w = 1 / (np.take_along_axis(d, o, 1) + 1e-6)
    return (w[:, :, None] * xy[np.asarray(train)[o]]).sum(1) / w.sum(1, keepdims=True)


def _xcorr_features(d, maxlag=22):
    """Pairwise normalised cross-correlation of the detector windows (6 pairs x 45 lags) + channel levels."""
    W = d["W"]
    L = W.shape[2] - 2 * maxlag
    core = W[:, :, maxlag:maxlag + L]
    out = []
    for i, j in _PAIRS:
        a = core[:, i]
        a = a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-12)
        cc = []
        for lag in range(2 * maxlag + 1):
            b = W[:, j, lag:lag + L]
            b = b / (np.linalg.norm(b, axis=1, keepdims=True) + 1e-12)
            cc.append((a * b).sum(1))
        out.append(np.stack(cc, 1))
    return np.hstack(out + [3 * _dec_levels(W, d["pre"], d["dec"])])


def _dec_levels(W, pre, dec):
    """log10 RMS per channel over the 20 ms after the trigger, from the decimated detector window (so the Bela
    can compute it), minus the mean over channels."""
    i0, i1 = -(-pre // dec), (pre + 882) // dec
    a = np.log10(np.sqrt((W[:, :, i0:i1] ** 2).mean(axis=2)) + 1e-9)
    return a - a.mean(axis=1, keepdims=True)


def _krr_fit(X, xy, train, rng):
    """Kernel ridge regression (RBF) from the cross-correlation features to x, y. gamma and lambda chosen by
    3-fold cross-validation on the training taps only. Returns the model as the Bela uses it (krr.bin)."""
    train = np.asarray(train)
    mu, sd = X[train].mean(0), X[train].std(0) + 1e-9
    Z = (X - mu) / sd
    p = Z.shape[1]
    d2 = lambda A, B: (A ** 2).sum(1)[:, None] + (B ** 2).sum(1)[None] - 2 * A @ B.T   # noqa: E731

    def fit(tr, g, lam):
        K = np.exp(-g / p * d2(Z[tr], Z[tr]))
        m = xy[tr].mean(0)
        return np.linalg.solve(K + lam * np.eye(len(tr)), xy[tr] - m), m
    best, bp = np.inf, None
    folds = np.array_split(rng.permutation(train), 3)
    for g in (0.1, 0.3, 1.0):
        for lam in (0.01, 0.1, 1.0):
            e = []
            for f in range(3):
                tr = np.concatenate([folds[q] for q in range(3) if q != f])
                a, m = fit(tr, g, lam)
                P = np.exp(-g / p * d2(Z[folds[f]], Z[tr])) @ a + m
                e.append(((P - xy[folds[f]]) ** 2).sum(1))
            r = float(np.sqrt(np.mean(np.concatenate(e))))
            if r < best:
                best, bp = r, (g, lam)
    a, m = fit(train, *bp)
    return {"mu": mu, "sd": sd, "Z": Z[train], "alpha": a, "mean": m, "gamma": bp[0] / p, "lam": bp[1], "g": bp[0]}


def _krr_apply(model, X):
    Z = (X - model["mu"]) / model["sd"]
    d2 = (Z ** 2).sum(1)[:, None] + (model["Z"] ** 2).sum(1)[None] - 2 * Z @ model["Z"].T
    K = np.exp(-model["gamma"] * d2)
    return K @ model["alpha"] + model["mean"], K.max(1)


def _krr_predict(X, xy, test, train, rng):
    return _krr_apply(_krr_fit(X, xy, train, rng), X[np.asarray(test)])[0]


def export_krr(path, train_runs=None, seed=0):
    """Train kernel ridge on the given hardware 3 runs (default: all ten) and write it for the Bela:
    'KRR1', int32 n, p, float32 gamma, mean x, mean y, mu[p], sd[p], Z[n][p], alpha[n][2]."""
    d = hw3_tap_set()
    X = _xcorr_features(d)
    tr = np.where(np.isin(d["run"], train_runs if train_runs is not None else range(len(d["runs"]))))[0]
    m = _krr_fit(X, d["xy"], tr, np.random.default_rng(seed))
    n, p = m["Z"].shape
    with open(path, "wb") as f:
        f.write(b"KRR1" + struct.pack("<2i3f", n, p, m["gamma"], *m["mean"]))
        for a in (m["mu"], m["sd"], m["Z"], m["alpha"]):
            f.write(np.asarray(a, "<f4").tobytes())
    return m, d, X


def _ridge_predict(X, xy, test, train, lam=10.0):
    """Linear ridge regression from the standardised features to x, y."""
    tr = np.asarray(train)
    mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
    Z = (X - mu) / sd
    A = Z[tr]
    m = xy[tr].mean(0)
    w = np.linalg.solve(A.T @ A + lam * np.eye(A.shape[1]), A.T @ (xy[tr] - m))
    return Z[np.asarray(test)] @ w + m


def _krr_kernel_predict(X, xy, test, train, kind="rbf", g=1.0, lam=0.01, weights=None):
    """Kernel ridge with fixed settings; kind 'rbf' exp(-g d^2/p) or 'exp' exp(-g d/sqrt p)."""
    tr = np.asarray(train)
    mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
    Z = (X - mu) / sd
    p = Z.shape[1]
    d2 = lambda A, B: np.maximum((A ** 2).sum(1)[:, None] + (B ** 2).sum(1)[None] - 2 * A @ B.T, 0)  # noqa: E731
    k = (lambda D: np.exp(-g / p * D)) if kind == "rbf" else (lambda D: np.exp(-g * np.sqrt(D / p)))
    K = k(d2(Z[tr], Z[tr]))
    m = xy[tr].mean(0)
    Ainv = np.linalg.inv(K + lam * np.eye(len(tr)))
    a = Ainv @ (xy[tr] - m)
    return k(d2(Z[np.asarray(test)], Z[tr])) @ a + m, a, Ainv


def _mlp_predict(X, xy, test, train, hidden=64, epochs=1500, wd=1e-3, seed=0):
    """Small neural network (2 hidden layers of 64, tanh), full-batch Adam, numpy only."""
    rng = np.random.default_rng(seed)
    tr = np.asarray(train)
    mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
    Z = (X - mu) / sd
    ym, ys = xy[tr].mean(0), xy[tr].std(0)
    Y = (xy[tr] - ym) / ys
    sizes = [Z.shape[1], hidden, hidden, 2]
    P = []
    for a, b in zip(sizes[:-1], sizes[1:]):
        P += [rng.normal(0, 1 / np.sqrt(a), (a, b)), np.zeros(b)]
    M = [np.zeros_like(q) for q in P]
    V = [np.zeros_like(q) for q in P]

    def fwd(A, keep=False):
        hs = [A]
        for i in range(0, len(P) - 2, 2):
            hs.append(np.tanh(hs[-1] @ P[i] + P[i + 1]))
        out = hs[-1] @ P[-2] + P[-1]
        return (out, hs) if keep else out
    for t in range(1, epochs + 1):
        out, hs = fwd(Z[tr], True)
        gr = 2 * (out - Y) / len(tr)
        grads = [None] * len(P)
        for i in range(len(P) - 2, -1, -2):
            grads[i] = hs[i // 2].T @ gr + wd * P[i]
            grads[i + 1] = gr.sum(0)
            if i:
                gr = (gr @ P[i].T) * (1 - hs[i // 2] ** 2)
        for i in range(len(P)):
            M[i] = 0.9 * M[i] + 0.1 * grads[i]
            V[i] = 0.999 * V[i] + 0.001 * grads[i] ** 2
            P[i] -= 1e-3 * (M[i] / (1 - 0.9 ** t)) / (np.sqrt(V[i] / (1 - 0.999 ** t)) + 1e-8)
    return fwd(Z[np.asarray(test)]) * ys + ym


def _mirror(d):
    """Mirror augmentation: reflect the board left-right (x -> 320 - x). Discs 1<->4 and 2<->3 swap places, so
    swap those channels. Assumes the four disc channels respond alike (not true in detail: glue, hum)."""
    W = d["W"][:, [3, 2, 1, 0]]
    xy = d["xy"].copy()
    xy[:, 0] = 320 - xy[:, 0]
    return {**d, "W": W, "xy": xy}


MODEL_ROWS = [
    ("Template matching, weighted top 5 (decision 46)", "model"),
    ("Nearest neighbours on the features (k = 5)", "model"),
    ("Linear ridge regression on the features", "model"),
    ("Kernel ridge, RBF kernel (live, decision 47)", "model"),
    ("Kernel ridge, exponential kernel", "model"),
    ("Neural network (2 x 64, tanh)", "model"),
    ("KRR RBF, drop worst 5 % of training taps", "data"),
    ("KRR RBF, drop worst 10 % of training taps", "data"),
    ("KRR RBF, + mirrored copies of the training taps", "data"),
    ("KRR RBF, + level-jittered copies (+-2 dB per channel)", "data"),
]


def model_comparison(seed=0):
    """T43: compare models and training-data treatments on the hardware 3 taps. Leave one run out over all ten
    runs (each tap located by a model trained on the other nine), plus the T40 split (train runs 1-9, test run
    10). Cleaning and augmentation are applied to the training taps only; the test taps are never touched.
    'Worst taps' = largest leave-one-out residual of a KRR fitted to the training taps (exact for KRR)."""
    d = hw3_tap_set()
    xy, run = d["xy"], d["run"]
    X = _xcorr_features(d)
    dm = _mirror(d)
    Xm = _xcorr_features(dm)
    S = _tm_scores(d["W"])
    rng = np.random.default_rng(seed)
    n = len(xy)

    def krr_aug(test, train, extra_X, extra_xy):
        XA = np.vstack([X, extra_X])
        yA = np.vstack([xy, extra_xy])
        tr = np.concatenate([train, n + np.arange(len(extra_X))])
        return _krr_kernel_predict(XA, yA, test, tr)[0]

    def drop_worst(test, train, q):
        _, a, Ainv = _krr_kernel_predict(X, xy, train[:1], train)
        loo = np.linalg.norm(a / np.diag(Ainv)[:, None], axis=1)
        keep = train[loo <= np.quantile(loo, 1 - q)]
        return _krr_kernel_predict(X, xy, test, keep)[0]

    def jitter(train, copies=2):
        nl = 4
        out = []
        for _ in range(copies):
            Xj = X[train].copy()
            lv = Xj[:, -nl:] / 3 + rng.normal(0, 0.1, (len(train), nl))
            Xj[:, -nl:] = 3 * (lv - lv.mean(1, keepdims=True))
            out.append(Xj)
        return np.vstack(out), np.vstack([xy[train]] * copies)

    def predict(name, test, train):
        if name.startswith("Template"):
            score[test] = S[np.ix_(test, train)].max(1)
            return _tm_predict(S, xy, test, train, 5)
        if name.startswith("Nearest"):
            Z = (X - X[train].mean(0)) / (X[train].std(0) + 1e-9)
            return _knn_predict(Z, xy, test, train, 5)
        if name.startswith("Linear"):
            return _ridge_predict(X, xy, test, train)
        if name.startswith("Kernel ridge, RBF"):
            mod = _krr_fit(X, xy, train, np.random.default_rng(seed))
            Pk, score[test] = _krr_apply(mod, X[np.asarray(test)])
            return Pk
        if name.startswith("Kernel ridge, exp"):
            return _krr_kernel_predict(X, xy, test, train, "exp", g=1.0, lam=0.01)[0]
        if name.startswith("Neural"):
            return _mlp_predict(X, xy, test, train, seed=seed)
        if "5 %" in name:
            return drop_worst(test, train, 0.05)
        if "10 %" in name:
            return drop_worst(test, train, 0.10)
        if "mirrored" in name:
            return krr_aug(test, train, Xm[train], dm["xy"][train])
        if "jitter" in name:
            return krr_aug(test, train, *jitter(train))
    res = {}
    for name, _ in MODEL_ROWS:
        score = np.full(n, np.nan)
        P = np.zeros_like(xy)
        for r in np.unique(run):
            te, tr = np.where(run == r)[0], np.where(run != r)[0]
            P[te] = predict(name, te, tr)
        e = np.linalg.norm(P - xy, axis=1)
        last = run == run.max()
        res[name] = {"loro_rms": float(np.sqrt(np.mean(e ** 2))), "loro_med": float(np.median(e)),
                     "loro_p90": float(np.percentile(e, 90)), "run10": float(np.sqrt(np.mean(e[last] ** 2))),
                     "err": e, "score": score}
        print(f"  {name}: LORO {res[name]['loro_rms']:.1f} mm RMS, median {res[name]['loro_med']:.1f}, "
              f"run 10 {res[name]['run10']:.1f}", flush=True)
    cost = {"Template": "750 ms (measured)", "Nearest": "≈ 5 ms", "Linear": "< 1 ms", "Kernel ridge, RBF": "10 ms (measured)",
            "Kernel ridge, exp": "≈ 10 ms", "Neural": "< 1 ms", "KRR RBF, drop": "≈ 9 ms", "KRR RBF, + mirrored": "≈ 20 ms",
            "KRR RBF, + level": "≈ 30 ms"}
    hdr = ["Model or training data", "Kind", "LORO RMS (mm)", "Median", "90th pct", "Within 10 mm", "Within 20 mm",
           "Runs 1–2 RMS", "Runs 3–10 RMS", "Run 10 (T40 split)", "Time per tap on the Bela"]
    rows = []
    early = run <= 1
    for name, kind in MODEL_ROWS:
        r = res[name]
        e = r["err"]
        rows.append([name, kind, f"{r['loro_rms']:.1f}", f"{r['loro_med']:.1f}", f"{r['loro_p90']:.1f}",
                     f"{100 * np.mean(e < 10):.0f} %", f"{100 * np.mean(e < 20):.1f} %",
                     f"{np.sqrt(np.mean(e[early] ** 2)):.1f}", f"{np.sqrt(np.mean(e[~early] ** 2)):.1f}",
                     f"{r['run10']:.1f}", next(v for k, v in cost.items() if name.startswith(k))])
    sc_rows = []
    for nm in (MODEL_ROWS[0][0], MODEL_ROWS[3][0]):
        sc, e = res[nm]["score"], res[nm]["err"]
        q = np.quantile(sc, [0, .25, .5, .75, 1])
        sc_rows.append(nm.split(" (")[0] + ": " + ", ".join(
            f"{np.sqrt(np.mean(e[(sc >= q[i]) & (sc <= q[i + 1])] ** 2)):.0f}" for i in range(4)))
    table(f"T43  Models and training-data treatments, hardware 3 ({n} taps, ten runs, leave one run out)", hdr, rows,
          "Each tap is located by a model trained on the other nine runs, so every number is on unseen data. "
          "Cleaning and augmentation change the training taps only. Features for every model except template matching: "
          "6 × 45 pairwise cross-correlations + 4 channel levels (`_xcorr_features`). Kernel ridge RBF: gamma, lambda by "
          "3-fold CV on the training taps; the other kernel ridge rows use the values CV chose for all ten runs (g = 1, λ = 0.01). "
          "'Worst taps' = largest exact leave-one-out residual of kernel ridge on the training taps. Mirrored = the board "
          "reflected left-right with channels 1↔4 and 2↔3 swapped. Bela times: measured for template matching and kernel "
          "ridge RBF (T42), the rest estimated from the arithmetic. On-screen score against error, RMS (mm) by score "
          "quartile, lowest score first: " + "; ".join(sc_rows) + ".")
    fig, axs = plt.subplots(1, 3, figsize=(16, 4.6), constrained_layout=True)
    R = np.linspace(0, 60, 121)
    names = [nm for nm, k in MODEL_ROWS if k == "model" and not nm.startswith("Linear")]
    for nm in names:
        axs[0].plot(R, [100 * np.mean(res[nm]["err"] < q) for q in R], label=nm, lw=2.2 if "decision" in nm else 1)
    axs[0].axvline(20, color="0.5", ls="--", lw=1)
    axs[0].set(xlabel="radius R (mm)", ylabel="taps placed within R of the true spot (%)", ylim=(0, 100), xlim=(0, 60),
               title="Accuracy: share of taps within R (unseen runs)")
    axs[0].legend(fontsize=7, loc="lower right")
    x = np.arange(len(names))
    for j, (m, lab) in enumerate(((early, "runs 1–2"), (~early, "runs 3–10"))):
        axs[1].bar(x + (j - 0.5) * 0.38, [np.sqrt(np.mean(res[nm]["err"][m] ** 2)) for nm in names], 0.38, label=lab)
    axs[1].set_xticks(x, [nm.split(" (")[0].replace(", weighted top 5", "") for nm in names], rotation=25, ha="right", fontsize=8)
    axs[1].set(ylabel="RMS error (mm)", title="Unseen-run error: first two runs vs the rest")
    axs[1].legend(fontsize=8)
    for nm, c in ((MODEL_ROWS[0][0], "C0"), (MODEL_ROWS[3][0], "C3")):
        sc, e = res[nm]["score"], res[nm]["err"]
        q = np.quantile(sc, np.linspace(0, 1, 11))
        b = np.clip(np.digitize(sc, q[1:-1]), 0, 9)
        axs[2].plot(np.arange(10) * 10 + 5, [np.sqrt(np.mean(e[b == i] ** 2)) for i in range(10)], "o-", color=c,
                    label=nm.split(" (")[0])
    axs[2].set(xlabel="on-screen score, percentile among all taps (low = least sure)", ylabel="RMS error (mm)",
               ylim=(0, None), title="Does the on-screen score predict the error?")
    axs[2].legend(fontsize=8)
    save(fig, "fig_model_comparison.png")
    return res, d


HW3D2_CAL_RUNS = ["20261209-170556", "20261209-170920", "20261209-171237", "20261209-171712", "20261209-173048",
                  "20261209-173758", "20261209-174017", "20261209-174237", "20261209-174606", "20261209-174829"]
HUM_CHECKS = [("CHK-D2-1", "20261209-161531", "16:15, all discs on their channels"),
              ("CAL-D2-10", "20261209-174829", "17:48, last calibration run (taps)"),
              ("HUM-1", "20261209-185748", "18:57, hands off"),
              ("HUM-2", "20261209-190315", "19:03, hands off, after the user's first check"),
              ("HUM-3", "20261209-190828", "19:08, disc 3 moved to ch 2, ch 3 input empty"),
              ("HUM-4", "20261209-191304", "19:13, after the user's inspection, discs back on their channels")]


def hum_check():
    """T46: channel 3 hum on 9 Dec. Per channel: bias, 50 Hz RMS and the median |signal| in the detector band
    (60 Hz-1 kHz, notch on) for the hands-off checks, plus detector triggers with and without the strength gate."""
    import subprocess
    exe = Path(tempfile.gettempdir()) / "locator2d_tool"
    subprocess.run(["clang++", "-std=c++11", "-O2", str(ROOT / "tools" / "locator2d_tool.cpp"), "-o", str(exe)], check=True)
    rows = []
    for name, stamp, what in HUM_CHECKS:
        x, rate = read_wav(REC / f"piezo-{stamp}.wav")
        x = x[:, :4] * FULL_SCALE_MV
        hum = [bandpass(x[:, c] - np.median(x[:, c]), rate, 45, 55, 1.1).std() for c in range(4)]
        flo = [np.median(np.abs(bandpass(x[:, c] - np.median(x[:, c]), rate, 200, 8000))) for c in range(4)]
        tr = subprocess.run([str(exe), "triggers", str(REC / f"piezo-{stamp}.wav")], capture_output=True, text=True,
                            env={**os.environ, "NOTCH50": "1", "TRIGGER_X": "40"}).stdout.split()
        rows.append([name, f"`piezo-{stamp}`", what, f"{len(x) / rate:.0f}",
                     " / ".join(f"{v:.0f}" for v in x.mean(0)), " / ".join(f"{v:.1f}" for v in hum),
                     " / ".join(f"{v:.2f}" for v in flo), str(len(tr))])
    table("T46  Channel 3 hum and the strength gate, 9 Dec (ch 1 / 2 / 3 / 4)",
          ["Check", "Recording", "Condition", "s", "Bias (mV)", "50 Hz RMS (mV)", "Floor 200 Hz–8 kHz (mV)",
           "Detector triggers (with gate)"], rows,
          "Floor = median |x| after a 200 Hz–8 kHz band-pass. Triggers: `locator2d_tool triggers` (the Bela's detector, notch on, "
          "threshold 40, strength gate 15 mV). Without the gate the 19:13 recording gives 9 triggers (all four channels at once, "
          "loudest 1.4–9.3 mV in 60 Hz–1 kHz) and 18:57 gives 1.")


LC_METHODS = ["Template matching, best match (k = 1)", "Template matching, weighted top 5 (live)",
              "Amplitude map (k-NN on channel level ratios)", "TDOA (one fitted wave speed)",
              "Kernel ridge regression (learned model)"]


def learning_curve(runs=None, n_picks=20, seed=0):
    """T40 + fig_learning_curve: test RMS error against the number of training runs for five methods. The last
    run is the fixed test set (never trained on). For each count of training runs, up to n_picks random
    choices of which runs go in; mean and spread over them."""
    import itertools
    d = hw3_tap_set(runs)
    runs = d["runs"]
    xy, run = d["xy"], d["run"]
    test = np.where(run == len(runs) - 1)[0]
    pool = list(range(len(runs) - 1))
    S = _tm_scores(d["W"])
    Aw = {ms: _levels(d, ms) for ms in (3, 5, 10, 20)}
    dt = _onsets(d)
    X = _xcorr_features(d)
    rng = np.random.default_rng(seed)
    res = {m: [] for m in LC_METHODS}
    ntaps, speeds, amp_w = [], [], []
    for c in range(1, len(pool) + 1):
        combos = list(itertools.combinations(pool, c))
        if len(combos) > n_picks:
            combos = [combos[i] for i in rng.choice(len(combos), n_picks, replace=False)]
        per = {m: [] for m in LC_METHODS}
        nt = []
        for cb in combos:
            train = np.where(np.isin(run, cb))[0]
            nt.append(len(train))
            preds = [_tm_predict(S, xy, test, train, 1), _tm_predict(S, xy, test, train, 5),
                     ]
            pa, aw = _amp_predict(Aw, xy, test, train, rng)
            amp_w.append(aw)
            preds.append(pa)
            pt, v = _tdoa_predict(dt, xy, test, train)
            speeds.append(v)
            preds += [pt, _krr_predict(X, xy, test, train, rng)]
            for m, P in zip(LC_METHODS, preds):
                per[m].append(float(np.sqrt(np.mean(((P - xy[test]) ** 2).sum(1)))))
        for m in LC_METHODS:
            res[m].append((np.mean(per[m]), np.min(per[m]), np.max(per[m])))
        ntaps.append((np.mean(nt), len(combos)))
    hdr = ["Training runs", "Training taps (mean)", "Picks"] + LC_METHODS
    rows = [[str(c + 1), f"{ntaps[c][0]:.0f}", str(ntaps[c][1])] +
            [f"{res[m][c][0]:.1f} ({res[m][c][1]:.0f}–{res[m][c][2]:.0f})" for m in LC_METHODS]
            for c in range(len(pool))]
    table(f"T40  Learning curve: test RMS error (mm) against training runs, hardware 3 (test = run "
          f"{runs[-1]}, {len(test)} taps)", hdr, rows,
          f"Mean over the picks of which runs train (range in brackets). All runs: camera-labelled free fingertip "
          f"taps, 2 min each; taps through the Bela's own detector (notch on, threshold 40) via `locator2d_tool "
          f"dump`; {d['n_dropped']} off-board labels dropped. Template matching = the Bela's scoring re-implemented in numpy; it gives the "
          f"same numbers as `locator2d_tool test` (runs 1–4 → run 5 with every label kept, k = 5 and k = 1: RMS / "
          f"median / max 51.9 / 9.5 / 347 and 59.4 / 13.8 / 368 mm in both). Off-board labels are wrong labels (the "
          f"band seen past the edge), and keeping them in training costs ≈ 3 mm RMS on the on-board test taps. TDOA wave speed fitted per training set: {np.median(speeds):.0f} m/s median. Amplitude map level window chosen by CV on the training taps: {", ".join(f"{w} ms ×{amp_w.count(w)}" for w in sorted(set(amp_w)))}. Kernel ridge: "
          f"RBF on 6 × 45 pairwise cross-correlations + 4 channel levels (20 ms), gamma and lambda by 3-fold CV on the "
          f"training taps. Floor: camera label error ≈ 3 mm (TC4).")
    fig, ax = plt.subplots(figsize=(7.5, 4.8), constrained_layout=True)
    x = [t for t, _ in ntaps]
    for m in LC_METHODS:
        r = np.array(res[m])
        ax.plot(x, r[:, 0], "o-", label=m)
        ax.fill_between(x, r[:, 1], r[:, 2], alpha=0.15)
    ax.axhline(3, color="k", ls=":", lw=1)
    ax.text(x[0], 3.5, "camera label error ≈ 3 mm (TC4)", fontsize=8)
    ax.axhline(20, color="0.5", ls="--", lw=1)
    ax.text(x[0], 21, "target 20 mm", fontsize=8, color="0.4")
    ax.set(xlabel="training taps (mean over picks of whole runs)", ylabel="test RMS error (mm)", ylim=(0, None),
           title=f"Learning curve, hardware 3 (test: {len(test)} taps from a held-out run)")
    ax.legend(fontsize=7)
    save(fig, "fig_learning_curve.png")
    return res, ntaps, d


LC2_METHODS = ["Shortlist 25 + template matching (live, decision 48)", "Template matching, weighted top 5", "Template matching, best match (k = 1)",
               "Nearest neighbours on the features (k = 5)", "Kernel ridge regression (RBF)",
               "Neural network (2 x 64, tanh)", "Amplitude map (k-NN on channel level ratios)",
               "TDOA (one fitted wave speed)"]


def _shortlist_predict(X, S, xy, test, train, N=25):
    """Shortlist (N nearest training taps in standardised feature space) then template matching, top 5 (T45)."""
    train = np.asarray(train)
    Z = (X - X[train].mean(0)) / (X[train].std(0) + 1e-9)
    D = ((Z[np.asarray(test)][:, None, :] - Z[train][None]) ** 2).sum(2)
    o = np.argsort(D, 1)[:, :N]
    return np.array([_tm_predict(S, xy, [t], train[o[i]], 5)[0] for i, t in enumerate(test)])


def learning_curve_loro(picks=2, seed=0, runs=None, tag="T44", figname="fig_learning_curve_loro.png", when=""):
    """T44 + fig_learning_curve_loro: error against the amount of training data for seven methods, with every
    run taking a turn as the test run (T40 always tested on run 10, an easy run, C28). For each test run and each
    count c of training runs (from the other nine), `picks` random choices of which runs train (one for c = 9).
    Errors of all test taps are pooled per count."""
    d = hw3_tap_set(runs)
    xy, run = d["xy"], d["run"]
    nr = int(run.max()) + 1
    S = _tm_scores(d["W"])
    Aw = {ms: _levels(d, ms) for ms in (3, 5, 10, 20)}
    dt = _onsets(d)
    X = _xcorr_features(d)
    rng = np.random.default_rng(seed)
    err = {m: {c: [] for c in range(1, nr)} for m in LC2_METHODS}
    ntaps = {c: [] for c in range(1, nr)}
    for r in range(nr):
        test = np.where(run == r)[0]
        others = [q for q in range(nr) if q != r]
        for c in range(1, nr):
            for _ in range(1 if c == nr - 1 else picks):
                cb = rng.choice(others, c, replace=False)
                train = np.where(np.isin(run, cb))[0]
                ntaps[c].append(len(train))
                Z = (X - X[train].mean(0)) / (X[train].std(0) + 1e-9)
                preds = [_shortlist_predict(X, S, xy, test, train), _tm_predict(S, xy, test, train, 5), _tm_predict(S, xy, test, train, 1),
                         _knn_predict(Z, xy, test, train, 5), _krr_predict(X, xy, test, train, rng),
                         _mlp_predict(X, xy, test, train, seed=seed), _amp_predict(Aw, xy, test, train, rng)[0],
                         _tdoa_predict(dt, xy, test, train)[0]]
                for m, P in zip(LC2_METHODS, preds):
                    err[m][c].append(np.linalg.norm(P - xy[test], axis=1))
        print(f"  test run {r + 1} done", flush=True)
    cs = list(range(1, nr))
    rms = {m: [float(np.sqrt(np.mean(np.concatenate(err[m][c]) ** 2))) for c in cs] for m in LC2_METHODS}
    w20 = {m: [float(100 * np.mean(np.concatenate(err[m][c]) < 20)) for c in cs] for m in LC2_METHODS}
    med = {m: [float(np.median(np.concatenate(err[m][c]))) for c in cs] for m in LC2_METHODS}
    nt = [float(np.mean(ntaps[c])) for c in cs]
    hdr = ["Training runs", "Training taps (mean)"] + [f"{m}: RMS / median / within 20 mm" for m in LC2_METHODS]
    rows = [[str(c), f"{nt[i]:.0f}"] + [f"{rms[m][i]:.1f} / {med[m][i]:.1f} / {w20[m][i]:.0f} %" for m in LC2_METHODS]
            for i, c in enumerate(cs)]
    table(f"{tag}  Learning curve with every run as the test run, hardware 3{when} ({len(xy)} taps, ten runs)", hdr, rows,
          f"For each of the ten test runs and each count of training runs (chosen at random from the other nine; "
          f"{picks} picks per count, one at nine), errors of all test taps pooled. Same features and settings as T43. "
          f"Replaces T40's single test run (C28).")
    fig, axs = plt.subplots(1, 2, figsize=(14, 5), constrained_layout=True)
    for m in LC2_METHODS:
        st = dict(lw=2.4) if m.startswith(("Shortlist", "Template matching, w", "Kernel", "Nearest")) else dict(lw=1, alpha=0.8)
        axs[0].plot(nt, rms[m], "o-", ms=3, label=m, **st)
        axs[1].plot(nt, w20[m], "o-", ms=3, label=m, **st)
    axs[0].axhline(20, color="0.5", ls="--", lw=1)
    axs[0].set(xlabel="training taps (mean)", ylabel="RMS error on unseen runs (mm)", ylim=(0, 80),
               title=f"Error against training data (every run tested){when}")
    axs[1].axhline(95, color="0.5", ls=":", lw=1)
    axs[1].set(xlabel="training taps (mean)", ylabel="taps within 20 mm (%)", ylim=(0, 100),
               title=f"Accuracy against training data (every run tested){when}")
    axs[1].legend(fontsize=7, loc="lower right")
    save(fig, figname)
    return rms, w20, med, nt


def shortlist_hybrid(sizes=(5, 10, 25, 50, 100, 200, 400), seed=0):
    """T45 + fig_shortlist: template matching on a shortlist. For each tap (leave one run out), keep the N training
    taps nearest in feature space (standardised `_xcorr_features`, as the Bela's loc2d::Shortlist), or the N whose
    labels are nearest kernel ridge's predicted position, then template matching (weighted top 5) on those only."""
    d = hw3_tap_set()
    xy, run = d["xy"], d["run"]
    X = _xcorr_features(d)
    S = _tm_scores(d["W"])
    n = len(xy)
    E = {(k, N): np.zeros(n) for k in ("feat", "pos") for N in sizes}
    full = np.zeros(n)
    for r in np.unique(run):
        te, tr = np.where(run == r)[0], np.where(run != r)[0]
        full[te] = np.linalg.norm(_tm_predict(S, xy, te, tr, 5) - xy[te], axis=1)
        Z = (X - X[tr].mean(0)) / (X[tr].std(0) + 1e-9)
        Df = ((Z[te][:, None, :] - Z[tr][None]) ** 2).sum(2)
        Pk = _krr_predict(X, xy, te, tr, np.random.default_rng(seed))
        Dp = ((Pk[:, None, :] - xy[tr][None]) ** 2).sum(2)
        for kind, D in (("feat", Df), ("pos", Dp)):
            o = np.argsort(D, 1)
            for N in sizes:
                for i, t in enumerate(te):
                    E[(kind, N)][t] = np.linalg.norm(_tm_predict(S, xy, [t], tr[o[i, :N]], 5)[0] - xy[t])
    ms_tpl = 750 / 1119          # measured: 750 ms for 1119 templates (T42)
    stat = lambda e: (np.sqrt(np.mean(e ** 2)), np.median(e), 100 * np.mean(e < 10), 100 * np.mean(e < 20))  # noqa: E731
    hdr = ["Shortlist", "N", "RMS (mm)", "Median", "Within 10 mm", "Within 20 mm", "Time per tap on the Bela (est.)"]
    rows = [["none (every template, decision 46)", "all (≈ 1000)", *[f"{v:.1f}" for v in stat(full)[:2]],
             *[f"{v:.1f} %" for v in stat(full)[2:]], "750 ms (measured)"]]
    for kind, lab, extra in (("feat", "nearest features", 5), ("pos", "nearest to kernel ridge's position", 10)):
        for N in sizes:
            st = stat(E[(kind, N)])
            rows.append([lab, str(N), f"{st[0]:.1f}", f"{st[1]:.1f}", f"{st[2]:.1f} %", f"{st[3]:.1f} %",
                         f"≈ {N * ms_tpl + extra:.0f} ms"])
    table(f"T45  Shortlist then template matching, hardware 3 ({n} taps, leave one run out)", hdr, rows,
          "Template matching (weighted top 5) over only the N shortlisted training taps. Times: N × 0.67 ms (template "
          "matching measured at 750 ms for 1119 templates, T42) + ≈ 5 ms for the features and distances (≈ 10 ms with "
          "kernel ridge). C++ (`loc2d::matchShortlist`, `locator2d_tool test` with SHORTLIST=25) = Python on runs 1–9 → "
          "run 10: 162 taps, largest difference 0.5 mm, RMS 8.3 mm in both.")
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.6), constrained_layout=True)
    for kind, lab, c in (("feat", "shortlist by nearest features", "C2"), ("pos", "shortlist near kernel ridge's position", "C3")):
        axs[0].plot(sizes, [stat(E[(kind, N)])[3] for N in sizes], "o-", color=c, label=lab)
        axs[1].plot(sizes, [stat(E[(kind, N)])[0] for N in sizes], "o-", color=c, label=lab)
    for ax, v in ((axs[0], stat(full)[3]), (axs[1], stat(full)[0])):
        ax.axhline(v, color="C0", ls="--", lw=1.5, label="every template (750 ms)")
        ax.set_xscale("log")
        ax.set_xticks(sizes, [str(N) for N in sizes])
        ax.set_xlabel("shortlist size N (templates scored per tap)")
    axs[0].set(ylabel="taps within 20 mm (%)", title="Accuracy against shortlist size (unseen runs)")
    axs[1].set(ylabel="RMS error (mm)", ylim=(0, None), title="Error against shortlist size")
    sec = axs[0].secondary_xaxis("top", functions=(lambda N: N * ms_tpl + 5, lambda t: (t - 5) / ms_tpl))
    sec.set_xlabel("estimated time per tap on the Bela (ms)")
    axs[0].legend(fontsize=8, loc="lower right")
    save(fig, "fig_shortlist.png")
    return E, full


def error_heatmap(nbin=6):
    """T41 + fig_error_heatmap: where on the board the live method (template matching, weighted top 5) is
    accurate. Each tap of the ten hardware 3 runs is placed by templates from the other nine runs (leave one
    run out), so every tap gets an honest error; errors and tap counts are binned on a nbin x nbin grid."""
    d = hw3_tap_set()
    xy, run = d["xy"], d["run"]
    S = _tm_scores(d["W"])
    P = np.zeros_like(xy)
    for r in np.unique(run):
        te, tr = np.where(run == r)[0], np.where(run != r)[0]
        P[te] = _tm_predict(S, xy, te, tr, 5)
    e = np.linalg.norm(P - xy, axis=1)
    edges = np.linspace(0, 320, nbin + 1)
    ix = np.clip(np.digitize(xy[:, 0], edges) - 1, 0, nbin - 1)
    iy = np.clip(np.digitize(xy[:, 1], edges) - 1, 0, nbin - 1)
    rms = np.full((nbin, nbin), np.nan)
    cnt = np.zeros((nbin, nbin), int)
    for a in range(nbin):
        for b in range(nbin):
            m = (iy == a) & (ix == b)
            cnt[a, b] = m.sum()
            if m.sum() >= 5:
                rms[a, b] = np.sqrt(np.mean(e[m] ** 2))
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.9), constrained_layout=True)
    ext = (0, 320, 320, 0)
    im = axs[0].imshow(rms, extent=ext, cmap="viridis_r" if False else "magma_r", vmin=0, vmax=np.nanmax(rms))
    for a in range(nbin):
        for b in range(nbin):
            c = (edges[b] + edges[b + 1]) / 2, (edges[a] + edges[a + 1]) / 2
            axs[0].text(*c, "–" if np.isnan(rms[a, b]) else f"{rms[a, b]:.0f}", ha="center", va="center", fontsize=9,
                        color="w" if not np.isnan(rms[a, b]) and rms[a, b] > 0.6 * np.nanmax(rms) else "k")
            axs[1].text(*c, str(cnt[a, b]), ha="center", va="center", fontsize=9)
    fig.colorbar(im, ax=axs[0], label="RMS error (mm)")
    im1 = axs[1].imshow(cnt, extent=ext, cmap="Blues")
    fig.colorbar(im1, ax=axs[1], label="taps")
    sc = axs[2].scatter(xy[:, 0], xy[:, 1], c=np.minimum(e, 40), s=7, cmap="magma_r")
    fig.colorbar(sc, ax=axs[2], label="error (mm, capped at 40)")
    axs[2].set(xlim=(0, 320), ylim=(320, 0), aspect="equal")
    for ax, t in zip(axs, ["RMS error per cell (leave one run out)", "Labelled taps per cell", "Each tap's error"]):
        ax.plot(HW3_DISCS[:, 0], HW3_DISCS[:, 1], "o", mfc="none", mec="c", ms=12, mew=2)
        for k, (u, v) in enumerate(HW3_DISCS):
            ax.text(u + 9, v - 9, f"ch {k + 1}", color="c", fontsize=8)
        ax.set(title=t, xlabel="x (mm, from the left edge)", ylabel="y (mm, from the far edge)")
    fig.suptitle("Live method accuracy across the board, hardware 3 (seen from where you tap; electronics box on the left)")
    save(fig, "fig_error_heatmap.png")
    # regions: centre vs edge band vs corners
    edge = np.minimum.reduce([xy[:, 0], xy[:, 1], 320 - xy[:, 0], 320 - xy[:, 1]])
    disc = np.linalg.norm(xy[:, None] - HW3_DISCS[None], axis=2).min(1)
    rows = []
    for lab, m in [("All taps", np.ones(len(e), bool)), ("Within 40 mm of a disc", disc < 40),
                   ("Within 30 mm of an edge (not near a disc)", (edge < 30) & (disc >= 40)),
                   ("Interior (≥ 30 mm from edges, ≥ 40 mm from discs)", (edge >= 30) & (disc >= 40))]:
        rows.append([lab, str(int(m.sum())), f"{np.sqrt(np.mean(e[m] ** 2)):.1f}", f"{np.median(e[m]):.1f}",
                     f"{100 * np.mean(e[m] <= 25):.0f}%"])
    worst = np.dstack(np.unravel_index(np.argsort(-np.nan_to_num(rms, nan=-1), axis=None)[:3], rms.shape))[0]
    table("T41  Live method accuracy by board region, hardware 3 (leave one run out)",
          ["Region", "Taps", "RMS (mm)", "Median (mm)", "Within 25 mm"], rows,
          f"Template matching, weighted top 5, each run placed by templates from the other nine. Worst "
          f"{nbin} × {nbin} cells (≥ 5 taps): " + ", ".join(
              f"x {edges[b]:.0f}–{edges[b + 1]:.0f}, y {edges[a]:.0f}–{edges[a + 1]:.0f} mm: {rms[a, b]:.0f} mm "
              f"({cnt[a, b]} taps)" for a, b in worst) + ". Figure: fig_error_heatmap.png.")
    return rms, cnt, e


if __name__ == "__main__":
    FIG.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:2] == ["noise"]:
        noise_link_checks()
        print("\n".join(tables))
        sys.exit()
    if sys.argv[1:2] == ["locator"]:
        live_locator_figure()
        sys.exit()
    if sys.argv[1:2] == ["cloud"]:
        cloud_tests()
        print("\n".join(tables))
        sys.exit()
    if sys.argv[1:2] == ["link"]:
        link_tests()
        print("\n".join(tables))
        sys.exit()
    if sys.argv[1:2] == ["camera"]:
        # Camera ground-truth tool only: synthetic check, plus validation runs given as LABELS.csv[:GRID]
        camera_synthetic_check()
        for arg in sys.argv[2:]:   # LABELS.csv[:NXxNY:SPACING[:N_FIRST]], e.g. log.csv:6x6:50:32
            parts = arg.split(":")
            grid = ":".join(parts[1:3]) if len(parts) >= 3 else "6x6:50"
            camera_validation(parts[0], grid, n_first=int(parts[3]) if len(parts) > 3 else None)
        write_camera_tables(tables)
        print("\n".join(tables))
        sys.exit()
    if sys.argv[1:2] == ["hum"]:
        hum_check()
        print("\n".join(tables))
        sys.exit()
    if sys.argv[1:2] == ["short"]:
        shortlist_hybrid()
        print("\n".join(tables))
        sys.exit()
    if sys.argv[1:2] == ["lc2d2"]:
        learning_curve_loro(runs=HW3D2_CAL_RUNS, tag="T44-D2", figname="fig_learning_curve_loro_day2.png", when=", day 2 (9 Dec)")
        print("\n".join(tables))
        sys.exit()
    if sys.argv[1:2] == ["lc2"]:
        learning_curve_loro()
        print("\n".join(tables))
        sys.exit()
    if sys.argv[1:2] == ["models"]:
        model_comparison()
        print("\n".join(tables))
        sys.exit()
    if sys.argv[1:2] == ["lc"]:
        learning_curve()
        error_heatmap()
        print("\n".join(tables))
        sys.exit()
    if sys.argv[1:2] == ["cal"]:
        # Quick mode: only the calibration-run figures (all, or the recordings named after "cal")
        calibration_figures(sys.argv[2:] or None)
        if not sys.argv[2:]:
            method_comparison()
            sensor_match_check()
        print("\n".join(tables))
        sys.exit()
    print("Figures:")
    fig_synthetic()
    figs_four_panel()
    audio_tables()
    fig_noise_sources()
    fig_hum_faults()
    fig_test_b_first()
    fig_disconnected()
    taps_tables()
    fig_snr_comparison()
    fig_periodic_spikes()
    two_channel_tables()
    crosstalk_tables_and_figures()
    calibration_figures()
    method_comparison()
    sensor_match_check()
    loose_contact_table()
    new_table_checks()
    active_sensing()
    s7_checks()
    m1_channels()
    m2_discs()
    mount_checks()
    _gm = grid_methods()
    grid_interpolation(_gm)
    grid_hf_arrivals(_gm)
    _gc = grid_combination(_gm)
    free_tap_test(_gm, _gc)
    control_known_points(_gm, _gc)
    live_locator_table()
    live_locator_figure()
    hw3_checks()
    soft_tap_limit("20261208-182542")
    detector_notch_test()
    camera_hw3_check()
    learning_curve()
    error_heatmap()
    model_comparison()
    learning_curve_loro()
    learning_curve_loro(runs=HW3D2_CAL_RUNS, tag="T44-D2", figname="fig_learning_curve_loro_day2.png", when=", day 2 (9 Dec)")
    shortlist_hybrid()
    hum_check()
    link_tests()
    cloud_tests()
    noise_link_checks()
    prev = (ROOT / "labbook" / "tables.md").read_text() if (ROOT / "labbook" / "tables.md").exists() else ""
    (ROOT / "labbook" / "tables.md").write_text(
        "# Generated tables\n\nWritten by `labbook/make_figures.py`; do not edit by hand.\n\n" + "\n".join(tables))
    if CAM_START in prev:  # camera tables are made by `make_figures.py camera` (needs OpenCV); keep them
        (ROOT / "labbook" / "tables.md").write_text(
            (ROOT / "labbook" / "tables.md").read_text() + "\n" + prev[prev.index(CAM_START):])
    print("Tables: labbook/tables.md")
