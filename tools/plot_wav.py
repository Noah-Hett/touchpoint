#!/usr/bin/env python3
"""Plot a recording in time and frequency: waveform, zoom on the loudest hit, spectrogram, spectrum.

Usage: python3 tools/plot_wav.py [file.wav]   (default: newest file in ./recordings)
Saves <file>.png next to the recording and opens a window.
"""
import struct
import sys
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt


def read_wav(path):
    """Read a mono/multichannel WAV (16/24/32-bit PCM or 32-bit float) -> (samples[frames, ch], rate)."""
    data = Path(path).read_bytes()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError(f"{path} is not a WAV file")
    pos, fmt_body, raw = 12, None, None
    while pos + 8 <= len(data):
        cid, size = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + size]
        if cid == b"fmt ":
            fmt_body = body
        elif cid == b"data":
            raw = body
        pos += 8 + size + (size & 1)
    tag, channels, rate, _, _, bits = struct.unpack("<HHIIHH", fmt_body[:16])
    if tag == 0xFFFE:  # WAVE_FORMAT_EXTENSIBLE: real format is in the sub-format GUID
        tag = struct.unpack("<H", fmt_body[24:26])[0]
    if tag == 3 and bits == 32:
        x = np.frombuffer(raw, "<f4")
    elif tag == 1 and bits == 16:
        x = np.frombuffer(raw, "<i2") / 32768.0
    elif tag == 1 and bits == 32:
        x = np.frombuffer(raw, "<i4") / 2147483648.0
    elif tag == 1 and bits == 24:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        x = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int8).astype(np.int32) << 16)) / 8388608.0
    else:
        raise ValueError(f"unsupported WAV format tag={tag} bits={bits}")
    return x.reshape(-1, channels).astype(np.float64), rate


def spectrum_db(x, rate):
    w = np.hanning(len(x))
    mag = np.abs(np.fft.rfft(x * w)) / (w.sum() / 2)
    return np.fft.rfftfreq(len(x), 1 / rate), 20 * np.log10(mag + 1e-12)


def plot_recording(path, out=None):
    """Draw the four-panel figure for one recording and save it (default: next to the .wav)."""
    path = Path(path)
    x, rate = read_wav(path)
    x = x[:, 0] - np.mean(x[:, 0])  # first channel, DC removed
    t = np.arange(len(x)) / rate

    # Window around the loudest hit: 20 ms before, 300 ms after
    peak = int(np.argmax(np.abs(x)))
    a, b = max(0, peak - int(0.02 * rate)), min(len(x), peak + int(0.3 * rate))
    hit = x[a:b]

    fig, ax = plt.subplots(2, 2, figsize=(14, 8), constrained_layout=True)
    fig.suptitle(f"{path.name}  ({len(x) / rate:.1f} s at {rate} Hz, peak {20 * np.log10(np.max(np.abs(x)) + 1e-12):.1f} dBFS)")

    ax[0, 0].plot(t, x, lw=0.5)
    ax[0, 0].axvspan(t[a], t[b - 1], color="C1", alpha=0.2, label="loudest hit")
    ax[0, 0].set(title="Waveform", xlabel="Time (s)", ylabel="Amplitude (full scale = 1)", xlim=(0, t[-1]))
    ax[0, 0].legend(loc="upper right")

    ax[0, 1].plot((np.arange(a, b) - peak) / rate * 1000, hit, lw=0.8, color="C1")
    ax[0, 1].set(title="Loudest hit (zoomed)", xlabel="Time from peak (ms)", ylabel="Amplitude")

    nfft = 1024
    _, _, _, im = ax[1, 0].specgram(x, NFFT=nfft, Fs=rate, noverlap=nfft * 3 // 4, cmap="magma", vmin=-140)
    ax[1, 0].set(title="Spectrogram", xlabel="Time (s)", ylabel="Frequency (Hz)", ylim=(0, rate / 2))
    fig.colorbar(im, ax=ax[1, 0], label="Power (dB)")

    f_all, db_all = spectrum_db(x, rate)
    f_hit, db_hit = spectrum_db(hit, rate)
    ax[1, 1].semilogx(f_all[1:], db_all[1:], lw=0.6, alpha=0.6, label="whole recording")
    ax[1, 1].semilogx(f_hit[1:], db_hit[1:], lw=0.8, color="C1", label="loudest hit")
    dom = f_hit[1:][np.argmax(db_hit[1:])]
    ax[1, 1].axvline(dom, color="C1", ls="--", lw=0.8)
    ax[1, 1].text(dom, ax[1, 1].get_ylim()[1], f" {dom:.0f} Hz", color="C1", va="top")
    ax[1, 1].set(title="Spectrum (FFT)", xlabel="Frequency (Hz)", ylabel="Magnitude (dBFS)", xlim=(10, rate / 2))
    ax[1, 1].grid(True, which="both", alpha=0.3)
    ax[1, 1].legend(loc="lower left")

    out = Path(out) if out else path.with_suffix(".png")
    fig.savefig(out, dpi=120)
    return fig, out, dom


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        path = Path(args[0])
    else:
        files = sorted(Path(__file__).resolve().parent.parent.glob("recordings/*.wav"))
        if not files:
            sys.exit("No recordings found. Run ./bela.sh fetch first, or pass a .wav path.")
        path = files[-1]

    _, out, dom = plot_recording(path)
    print(f"saved {out}  (dominant frequency of loudest hit: {dom:.0f} Hz)")
    if "--no-show" not in sys.argv:
        plt.show()


if __name__ == "__main__":
    main()
