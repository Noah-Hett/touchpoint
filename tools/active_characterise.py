#!/usr/bin/env python3
"""Characterise the transmitter -> receiver link from an untouched active-sense recording.

Usage: python3 tools/active_characterise.py [recordings/active-XXXX.wav] [--range START END] [--no-show]
  --range: only use sweeps starting between START and END seconds (to skip disturbed parts)
Averages all sweep periods (the board untouched), then:
  - response magnitude per frequency: received / sent, in dB, with the averaged noise floor beside it
  - SNR per frequency for ONE sweep (averaged response vs single-sweep noise)
  - impulse response by deconvolution: when the signal arrives at the receiver.
    Electrical leakage arrives at 0 ms; vibration crossing 250 mm of MDF arrives after ~1.5-3 ms.
Writes <file>-link.png.
"""
import sys
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plot_wav import read_wav  # noqa: E402

FULL_SCALE_MV = 4096.0
# Output -> input delay of the Bela itself, measured as the arrival of pure wiring leakage with the transmitter
# disconnected (active-20261206-133220): anything arriving within ~0.3 ms of it has crossed no distance.
SYSTEM_DELAY_MS = 1.27
EARLY_MS = 0.3


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    t0, t1 = 0.0, float("inf")
    if "--range" in sys.argv:
        k = sys.argv.index("--range")
        t0, t1 = float(sys.argv[k + 1]), float(sys.argv[k + 2])
        args = [a for a in args if a not in sys.argv[k + 1:k + 3]]
    path = Path(args[0]) if args else sorted(Path(__file__).resolve().parent.parent.glob("recordings/active-*.wav"))[-1]
    x, rate = read_wav(path)
    rx = x[:, 0] * FULL_SCALE_MV
    ref = x[:, 2]
    # a sweep starts where the sent signal resumes after at least 10 ms of silence
    # (zero crossings inside a sweep are much shorter than that)
    on = np.abs(ref) > 1e-4
    idx = np.flatnonzero(on)
    gaps = np.diff(idx)
    starts = np.r_[idx[0], idx[1:][gaps > int(0.01 * rate)]]
    period = int(np.median(np.diff(starts)))
    starts = [s for s in starts if s + period <= len(rx) and t0 <= s / rate <= t1]
    R = np.array([rx[s:s + period] - np.median(rx[s:s + period]) for s in starts])
    S = ref[starts[0]:starts[0] + period]
    avg = R.mean(axis=0)
    noise = R - avg                                   # what changes from sweep to sweep
    f = np.fft.rfftfreq(period, 1 / rate)
    Sf = np.fft.rfft(S)
    sent = np.abs(Sf) > 0.05 * np.abs(Sf).max()       # frequencies the sweep actually covers
    H = np.fft.rfft(avg) / (Sf + 1e-12)
    Nsingle = np.sqrt(np.mean(np.abs(np.fft.rfft(noise, axis=1)) ** 2, axis=0))
    snr1 = 20 * np.log10(np.abs(np.fft.rfft(avg)) / (Nsingle + 1e-12))

    def smooth(v, n=31):
        n = max(1, min(n, len(v)))
        return np.convolve(v, np.ones(n) / n, mode="same")

    # impulse response: deconvolve over the swept band only
    Hb = np.where(sent, H, 0)
    h = np.fft.irfft(Hb, period)
    t_ms = np.arange(period) / rate * 1000
    k = int(np.argmax(np.abs(h[:int(0.02 * rate)])))
    first = np.flatnonzero(np.abs(h[:int(0.02 * rate)]) > 0.25 * np.abs(h[k]))[0]

    print(f"{path.name}: {len(starts)} sweeps of {period / rate * 1000:.0f} ms averaged")
    bands = [(200, 1000), (1000, 2000), (2000, 4000), (4000, 6000), (6000, 8000), (8000, 11000), (11000, 15000)]
    for a, b in bands:
        m = sent & (f >= a) & (f < b)
        if m.any():
            print(f"  {a:5d}-{b:5d} Hz: response {10 * np.log10(np.mean(np.abs(H[m]) ** 2)):6.1f} dB, "
                  f"single-sweep SNR median {np.median(snr1[m]):5.1f} dB")
    print(f"impulse response: first arrival at {t_ms[first]:.2f} ms, strongest at {t_ms[k]:.2f} ms")
    d = SYSTEM_DELAY_MS
    early = (t_ms >= d - 0.2) & (t_ms < d + EARLY_MS)
    late = (t_ms >= d + EARLY_MS) & (t_ms < d + 6)
    e_early, e_late = np.sum(h[early] ** 2), np.sum(h[late] ** 2)
    print(f"energy arriving with no delay (electrical, {d - 0.2:.2f}-{d + EARLY_MS:.2f} ms): {10 * np.log10(e_early + 1e-20):6.1f} dB")
    print(f"energy arriving later (vibration, {d + EARLY_MS:.2f}-{d + 6:.2f} ms):          {10 * np.log10(e_late + 1e-20):6.1f} dB")

    fig, ax = plt.subplots(3, 1, figsize=(12, 10), constrained_layout=True)
    ax[0].semilogx(f[sent], smooth(20 * np.log10(np.abs(H[sent]) + 1e-12)), label="response (received / sent)")
    ax[0].set(xlabel="Frequency (Hz)", ylabel="dB (mV per full scale)", title=f"{path.name}: disc 2 → disc 1 link, untouched")
    ax[0].legend(fontsize=8)
    ax[1].semilogx(f[sent], smooth(snr1[sent]))
    ax[1].axhline(20, color="g", ls="--", lw=0.8, label="20 dB")
    ax[1].set(xlabel="Frequency (Hz)", ylabel="dB", title="SNR of a single sweep, per frequency")
    ax[1].legend(fontsize=8)
    ax[2].plot(t_ms, h, lw=0.8)
    ax[2].axvline(t_ms[first], color="C1", ls="--", lw=0.8, label=f"first arrival {t_ms[first]:.2f} ms")
    ax[2].set(xlim=(-0.5, 15), xlabel="ms after the sweep leaves", ylabel="impulse response",
              title="When the signal arrives (0 ms = electrical; ≈1.5–3 ms = vibration across 250 mm)")
    ax[2].legend(fontsize=8)
    out = path.with_name(path.stem + ("-link.png" if t1 == float("inf") else f"-link-{t0:g}-{t1:g}s.png"))
    fig.savefig(out, dpi=110)
    print(f"saved {out}")
    if "--no-show" not in sys.argv:
        plt.show()


if __name__ == "__main__":
    main()
