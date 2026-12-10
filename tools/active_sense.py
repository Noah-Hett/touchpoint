#!/usr/bin/env python3
"""Analyse an active-sensing recording from projects/active-sense.

Usage: python3 tools/active_sense.py [recordings/active-XXXX.wav] [--segments SPEC] [--no-show]
  default file: newest recordings/active-*.wav
  SPEC: comma-separated start-end:label in seconds, e.g. "0-8:none,8-14:A,14-20:none,20-26:B,26-32:none,32-38:A"
        (the default is that protocol). Sweeps within 0.5 s of a segment boundary are not labelled.

For each sweep (one period of the sent signal):
  H(f) = spectrum of disc 1's signal / spectrum of the sweep sent, over the sweep band, in dB,
  averaged into 25 Hz bins. That is the board's transfer response from disc 2 to disc 1.
Reported:
  - SNR: received sweep power vs the noise in the same band during the quiet end of each period
  - distance of every sweep from the untouched baseline: RMS difference in dB across the band
  - repeatability (spread of untouched sweeps) vs the change a touch makes
  - nearest-mean classification of the labelled sweeps, leaving each sweep out
Writes <file>.png next to the recording.
"""
import sys
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plot_wav import read_wav  # noqa: E402

F0, F1 = 2000.0, 5000.0         # must match projects/active-sense/render.cpp (override with --band F0 F1)
SWEEP_S, PERIOD_S = 0.100, 0.250
QUIET_S = 0.060                 # last part of each period used as the noise reference
BIN_HZ = 25.0
FULL_SCALE_MV = 4096.0
DEFAULT_SEGMENTS = "0-8:none,8-14:A,14-20:none,20-26:B,26-32:none,32-38:A"


def sweep_starts(ref, rate):
    """Sample index where each sweep starts, from the sent signal."""
    on = np.abs(ref) > 1e-4
    starts = np.flatnonzero(on[1:] & ~on[:-1]) + 1
    if on[0]:
        starts = np.r_[0, starts]
    period = int(PERIOD_S * rate)
    keep = [s for i, s in enumerate(starts) if i == 0 or s - starts[i - 1] > period // 2]
    return [s for s in keep if s + period <= len(ref)]


def responses(x, rate):
    rx = x[:, 0] * FULL_SCALE_MV                        # disc 1, mV
    ref = x[:, 2]
    period = int(PERIOD_S * rate)
    quiet = int(QUIET_S * rate)
    f = np.fft.rfftfreq(period, 1 / rate)
    band = (f >= F0) & (f <= F1)
    edges = np.arange(F0, F1 + BIN_HZ, BIN_HZ)
    which = np.digitize(f[band], edges) - 1
    out = []
    for s in sweep_starts(ref, rate):
        r = rx[s:s + period] - np.median(rx[s:s + period])
        R = np.fft.rfft(r)
        S = np.fft.rfft(ref[s:s + period])
        h = np.abs(R[band]) / (np.abs(S[band]) + 1e-12)
        hb = np.array([np.mean(h[which == k] ** 2) for k in range(len(edges) - 1)])
        n = r[-quiet:]
        Nq = np.abs(np.fft.rfft(n * np.hanning(len(n)), period))[band] ** 2 / (np.sum(np.hanning(len(n)) ** 2) / len(n))
        snr = 10 * np.log10(np.sum(np.abs(R[band]) ** 2) / (np.sum(Nq) * period / quiet + 1e-12))
        out.append({"t": s / rate, "db": 10 * np.log10(hb + 1e-20), "snr": snr})
    return out, (edges[:-1] + edges[1:]) / 2


def label_for(t, segments):
    for a, b, lab in segments:
        if a + 0.5 <= t and t + PERIOD_S <= b - 0.5:
            return lab
    return None


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    spec = DEFAULT_SEGMENTS
    global F0, F1, PERIOD_S
    if "--band" in sys.argv:
        k = sys.argv.index("--band")
        F0, F1 = float(sys.argv[k + 1]), float(sys.argv[k + 2])
        args = [a for a in args if a not in sys.argv[k + 1:k + 3]]
    if "--period" in sys.argv:
        k = sys.argv.index("--period")
        PERIOD_S = float(sys.argv[k + 1])
        args = [a for a in args if a != sys.argv[k + 1]]
    if "--segments" in sys.argv:
        spec = sys.argv[sys.argv.index("--segments") + 1]
        args = [a for a in args if a != spec]
    if args:
        path = Path(args[0])
    else:
        files = sorted(Path(__file__).resolve().parent.parent.glob("recordings/active-*.wav"))
        if not files:
            sys.exit("No active-sensing recordings found. Run ./bela.sh fetch first, or pass a .wav path.")
        path = files[-1]
    segments = []
    for part in spec.split(","):
        rng, lab = part.split(":")
        a, b = rng.split("-")
        segments.append((float(a), float(b), lab))

    x, rate = read_wav(path)
    if x.shape[1] < 3:
        sys.exit(f"{path.name} has {x.shape[1]} channels; expected 3 (in0, in1, sweep sent)")
    sw, fc = responses(x, rate)
    labels = [label_for(s["t"], segments) for s in sw]
    D = np.array([s["db"] for s in sw])
    snr = np.array([s["snr"] for s in sw])

    base = [i for i, lab in enumerate(labels) if lab == "none"]
    if len(base) < 4:
        sys.exit("Fewer than 4 untouched sweeps; check --segments against the recording.")
    ref_db = np.mean(D[base], axis=0)
    dist = np.sqrt(np.mean((D - ref_db) ** 2, axis=1))
    # untouched spread: each untouched sweep against the mean of the other untouched sweeps
    spread = [np.sqrt(np.mean((D[i] - np.mean(D[[j for j in base if j != i]], axis=0)) ** 2)) for i in base]
    print(f"{path.name}: {len(sw)} sweeps, {sum(l is not None for l in labels)} labelled")
    print(f"SNR in band (all sweeps): median {np.median(snr):.1f} dB, min {np.min(snr):.1f} dB")
    print(f"untouched spread: median {np.median(spread):.2f} dB, 95th percentile {np.percentile(spread, 95):.2f} dB")
    names = sorted({l for l in labels if l is not None})
    for lab in names:
        idx = [i for i, l in enumerate(labels) if l == lab]
        print(f"  {lab:>6}: {len(idx):3d} sweeps, distance from untouched median {np.median(dist[idx]):.2f} dB "
              f"(min {np.min(dist[idx]):.2f})")
    # leave-one-out nearest-mean classification over the labels
    lab_idx = [i for i, l in enumerate(labels) if l is not None]
    correct = 0
    for i in lab_idx:
        means = {}
        for lab in names:
            idx = [j for j in lab_idx if labels[j] == lab and j != i]
            if idx:
                means[lab] = np.mean(D[idx], axis=0)
        pred = min(means, key=lambda k: np.sqrt(np.mean((D[i] - means[k]) ** 2)))
        correct += pred == labels[i]
    print(f"leave-one-out nearest-mean classification: {correct}/{len(lab_idx)} correct")

    colours = {lab: f"C{k}" for k, lab in enumerate(names)}
    fig, ax = plt.subplots(2, 1, figsize=(12, 8), constrained_layout=True)
    t = np.array([s["t"] for s in sw])
    for a, b, lab in segments:
        ax[0].axvspan(a, b, color=colours.get(lab, "k"), alpha=0.08)
        ax[0].text((a + b) / 2, 0, lab, ha="center", va="bottom", fontsize=9)
    ax[0].plot(t, dist, "k.-", lw=0.6, ms=4)
    ax[0].axhline(np.percentile(spread, 95), color="g", ls="--", lw=0.8, label="untouched spread (95th pct)")
    ax[0].set(xlabel="Time (s)", ylabel="Distance from untouched (dB RMS)",
              title=f"{path.name}: how much each sweep's response differs from the untouched board")
    ax[0].legend(loc="upper right", fontsize=8)
    for lab in names:
        idx = [i for i, l in enumerate(labels) if l == lab]
        m, sd = np.mean(D[idx], axis=0), np.std(D[idx], axis=0)
        ax[1].plot(fc, m, color=colours[lab], label=f"{lab} ({len(idx)} sweeps)")
        ax[1].fill_between(fc, m - sd, m + sd, color=colours[lab], alpha=0.15)
    ax[1].set(xlabel="Frequency (Hz)", ylabel="Response, disc 2 → disc 1 (dB)",
              title="Mean response per label (band = ±1 SD)")
    ax[1].legend(fontsize=8)
    out = path.with_suffix(".png")
    fig.savefig(out, dpi=110)
    print(f"saved {out}")
    if "--no-show" not in sys.argv:
        plt.show()


if __name__ == "__main__":
    main()
