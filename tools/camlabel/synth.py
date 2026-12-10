#!/usr/bin/env python3
"""Synthetic test data for camlabel: a phone-style video (with an audio track of tap clicks) of a
fingertip with a green band tapping and swiping on the board, plus the matching 4-channel piezo WAV.

Everything is known: the homography (board mm -> image px), the WAV/video offset and clock drift,
the contact times and the true fingertip path. The tests check camlabel recovers them.

    python3 tools/camlabel/synth.py OUTDIR [--swipe]
"""
import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

W, H = 960, 540
FPS = 30.0
AUDIO_RATE = 48000
WAV_RATE = 44100
DISCS_MM = [(-125, 125), (125, 125), (125, -125), (-125, -125)]
WAVE_SPEED = 150.0  # m/s, order of the lab book's estimate

# Board corners in the image: a 320 mm board seen from the front and above at an angle.
CORNERS_PX = np.float64([[330, 95], [640, 95], [800, 470], [170, 470]])
CORNERS_MM = np.float64([[-160, 160], [160, 160], [160, -160], [-160, -160]])


def true_homography():
    import cv2
    return cv2.getPerspectiveTransform(np.float32(CORNERS_MM), np.float32(CORNERS_PX))  # mm -> px


def project(Hm, xy):
    p = np.array([xy[0], xy[1], 1.0]) @ Hm.T
    return p[:2] / p[2]


def write_wav_float(path, x, rate):
    x = np.asarray(x, np.float32)
    if x.ndim == 1:
        x = x[:, None]
    n, ch = x.shape
    data = x.tobytes()
    hdr = b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE" + b"fmt " + struct.pack(
        "<IHHIIHH", 16, 3, ch, rate, rate * ch * 4, ch * 4, 32) + b"data" + struct.pack("<I", len(data))
    Path(path).write_bytes(hdr + data)


def background(Hm, rng):
    """Table + MDF board with faint grain and the drawn grid marks, as seen by the camera."""
    import cv2
    s = 2.0  # texture px per mm
    half = 200
    n = int(2 * half * s)
    tex = np.full((n, n, 3), (70, 75, 80), np.uint8)              # grey table (BGR)
    b0, b1 = int((half - 160) * s), int((half + 160) * s)
    tex[b0:b1, b0:b1] = (95, 140, 175)                            # MDF brown
    grain = rng.normal(0, 6, (n, n, 1))
    tex = np.clip(tex + grain, 0, 255).astype(np.uint8)
    for gx in range(-100, 101, 50):
        for gy in range(-100, 101, 50):
            u, v = int((gx + half) * s), int((half - gy) * s)
            cv2.circle(tex, (u, v), 2, (40, 50, 60), -1)
    # texture px -> mm: x = u/s - half, y = half - v/s
    T = np.array([[1 / s, 0, -half], [0, -1 / s, half], [0, 0, 1]])
    return cv2.warpPerspective(tex, Hm @ T, (W, H), flags=cv2.INTER_LINEAR)


def draw_finger(img, Hm, x, y, h):
    """Fingertip at board (x, y), h mm above the board. The band (12 mm long, 14 mm wide) starts 1 mm
    above the contact point; the finger and hand rise up the image from there."""
    import cv2
    p0 = project(Hm, (x, y))
    # local scale (px per mm) at this point, and an 'up' direction ~ image -v, foreshortened by 0.75
    sx = np.linalg.norm(project(Hm, (x + 1, y)) - p0)
    up = np.array([0.0, -0.75 * sx])
    base = p0 + up * h
    skin = (120, 150, 205)
    top = base + up * 120 + np.array([25 * sx, 0])
    cv2.line(img, tuple(np.int32(base + up * 10)), tuple(np.int32(top)), skin, int(16 * sx))
    cv2.ellipse(img, tuple(np.int32(top)), (int(45 * sx), int(30 * sx)), 0, 0, 360, skin, -1)   # hand
    c = base + up * 7.0
    cv2.ellipse(img, tuple(np.int32(c)), (int(7 * sx), max(2, int(6 * 0.75 * sx))), 0, 0, 360, (40, 200, 60), -1)
    # skin finger pad below the band (occludes nothing: drawn last but small)
    cv2.ellipse(img, tuple(np.int32(base + up * 0.5)), (int(6 * sx), max(1, int(1 * 0.75 * sx))), 0, 0, 360, skin, -1)
    return img


def tap_script(rng, points, reps=3, start=1.5, irregular=True):
    """Contact times and positions: a sync triple at the centre, then reps taps at each point."""
    events, t = [], start
    for dt in (0.0, 0.4, 1.1):                # sync pattern: three taps, uneven gaps, all > 0.3 s
        events.append((t + dt, 0.0, 0.0))
    t += 3.4  # quiet gap (video 2.1-4.9 s) for the extra-click and burst controls
    for (x, y) in points:
        for _ in range(reps):
            events.append((t, x, y))
            t += 0.55 + (rng.uniform(0, 0.25) if irregular else 0.0)
        t += 0.6
    return events, t + 1.0


def finger_state(t, events, swipe=None):
    """Fingertip (x, y, h) at video time t. Taps: descend over 0.12 s, rest 0.06 s, lift over 0.15 s."""
    if swipe is not None:
        t0, t1, path = swipe
        if t0 <= t <= t1:
            x, y = path((t - t0) / (t1 - t0))
            return x, y, 0.0
    times = np.array([e[0] for e in events])
    k = np.searchsorted(times, t)
    nxt = events[min(k, len(events) - 1)]
    prv = events[max(k - 1, 0)]
    if t <= prv[0] + 0.06 and t >= prv[0]:
        return prv[1], prv[2], 0.0
    if prv[0] + 0.06 < t < prv[0] + 0.21:
        return prv[1], prv[2], 25.0 * (t - prv[0] - 0.06) / 0.15
    if nxt[0] - 0.12 <= t <= nxt[0]:
        return nxt[1], nxt[2], 25.0 * (nxt[0] - t) / 0.12
    # in the air between taps: glide from previous to next position at 25 mm height
    if nxt[0] > prv[0] and t > prv[0]:
        f = np.clip((t - prv[0] - 0.21) / max(1e-3, nxt[0] - 0.12 - prv[0] - 0.21), 0, 1)
    else:
        f = 1.0
    return prv[1] + f * (nxt[1] - prv[1]), prv[2] + f * (nxt[2] - prv[2]), 25.0


def click(rate, rng, amp=0.3):
    n = int(0.006 * rate)
    return amp * rng.normal(0, 1, n) * np.exp(-np.arange(n) / (0.0012 * rate))


def piezo_tap(rate, x, y, amp_mv, rng):
    """4 channels: a decaying 180 Hz wave arriving at each disc after distance / speed."""
    n = int(0.25 * rate)
    t = np.arange(n) / rate
    out = np.zeros((n, 4))
    for c, (dx, dy) in enumerate(DISCS_MM):
        d = np.hypot(x - dx, y - dy) / 1000.0
        delay = d / WAVE_SPEED
        a = amp_mv / FULL_MV * (1.0 / (1.0 + 3 * d))
        tt = t - delay
        out[:, c] = np.where(tt > 0, a * np.sin(2 * np.pi * 180 * tt) * np.exp(-tt / 0.03), 0)
    return out


FULL_MV = 4096.0


def make(outdir, swipe=False, seed=1, offset=2.47, drift_ppm=60.0, extra_click_at=None, burst_at=None,
         reps=3, points=None, irregular=True):
    """Write OUTDIR/{video.mp4, piezo.wav, truth.json}. Returns the truth dict."""
    import cv2
    rng = np.random.default_rng(seed)
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    Hm = true_homography()
    if points is None:
        points = [(x, y) for y in (100, 0, -100) for x in (-100, 0, 100)]
    events, dur = tap_script(rng, points, reps=reps, irregular=irregular)
    sw = None
    if swipe:
        t0 = dur
        t1 = t0 + 3.0
        path = lambda f: (-90 + 180 * f, 60 * np.sin(2 * np.pi * f))  # noqa: E731
        sw = (t0, t1, path)
        # finish with a sync triple after the swipe, so the sync spans the whole recording
        t2 = t1 + 1.2
        events += [(t2, 0.0, 0.0), (t2 + 0.4, 0.0, 0.0), (t2 + 1.1, 0.0, 0.0)]
        dur = t2 + 2.0

    # --- video frames
    bg = background(Hm, rng)
    vpath = outdir / "frames.avi"
    vw = cv2.VideoWriter(str(vpath), cv2.VideoWriter_fourcc(*"MJPG"), FPS, (W, H))
    nfr = int(dur * FPS)
    for i in range(nfr):
        t = i / FPS
        x, y, h = finger_state(t, events, sw)
        img = draw_finger(bg.copy(), Hm, x, y, h)
        img = np.clip(img + rng.normal(0, 3, img.shape), 0, 255).astype(np.uint8)
        vw.write(img)
    vw.release()

    # --- video audio: clicks at contact (video clock), background noise, a 'voice' tone burst
    na = int(dur * AUDIO_RATE)
    a = rng.normal(0, 0.002, na)
    tt = np.arange(na) / AUDIO_RATE
    a += 0.05 * np.sin(2 * np.pi * 220 * tt) * ((tt > 0.5) & (tt < 1.0))
    clicks = [e[0] for e in events] + ([extra_click_at] if extra_click_at is not None else [])
    for tc in clicks:
        c = click(AUDIO_RATE, rng)
        j = int(tc * AUDIO_RATE)
        a[j:j + len(c)] += c[:max(0, na - j)]
    if swipe:  # friction hiss, quieter than the clicks
        j0, j1 = int(sw[0] * AUDIO_RATE), int(sw[1] * AUDIO_RATE)
        a[j0:j1] += rng.normal(0, 0.006, j1 - j0)
    apath = outdir / "audio.wav"
    write_wav_float(apath, a, AUDIO_RATE)
    mp4 = outdir / "video.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(vpath), "-i", str(apath), "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-shortest", str(mp4)],
                   check=True)
    vpath.unlink()
    apath.unlink()

    # --- piezo WAV on the Bela clock: t_wav = offset + (1 + drift) * t_video
    slope = 1 + drift_ppm * 1e-6
    wdur = offset + dur * slope + 1.0
    nw = int(wdur * WAV_RATE)
    P = rng.normal(0, 0.3 / FULL_MV, (nw, 4))
    truth_taps = []
    for (tc, x, y) in events:
        tw = offset + slope * tc
        amp = rng.uniform(80, 700)
        s = piezo_tap(WAV_RATE, x, y, amp, rng)
        j = int(tw * WAV_RATE)
        P[j:j + len(s)] += s[:max(0, nw - j)]
        truth_taps.append({"t_wav_contact": tw, "t_video": tc, "x_mm": x, "y_mm": y})
    if burst_at is not None:  # 'shared burst': all four channels, 2:1:1:2, no sound
        n = int(0.4 * WAV_RATE)
        b = rng.normal(0, 1, n)
        F = np.fft.rfft(b)
        f = np.fft.rfftfreq(n, 1 / WAV_RATE)
        F[(f < 30) | (f > 200)] = 0
        b = np.fft.irfft(F, n)
        b *= 150 / FULL_MV / np.abs(b).max()
        j = int(burst_at * WAV_RATE)
        for c, r in enumerate((2, 1, 1, 2)):
            P[j:j + n, c] += r * b
    truth_path = []
    if swipe:
        tw0, tw1 = offset + slope * sw[0], offset + slope * sw[1]
        n0, n1 = int(tw0 * WAV_RATE), int(tw1 * WAV_RATE)
        fr = rng.normal(0, 1, n1 - n0)
        F = np.fft.rfft(fr)
        f = np.fft.rfftfreq(n1 - n0, 1 / WAV_RATE)
        F[(f < 100) | (f > 800)] = 0
        fr = np.fft.irfft(F, n1 - n0)
        fr *= 15 / FULL_MV / np.std(fr)
        P[n0:n1] += fr[:, None] * np.array([1.0, 0.8, 0.7, 0.9])
        for i in range(int(sw[0] * FPS) + 1, int(sw[1] * FPS)):
            t = i / FPS
            x, y = sw[2]((t - sw[0]) / (sw[1] - sw[0]))
            truth_path.append({"t_wav": offset + slope * t, "x_mm": float(x), "y_mm": float(y)})
    write_wav_float(outdir / "piezo.wav", np.clip(P, -1, 1), WAV_RATE)

    truth = {"offset": offset, "drift_ppm": drift_ppm, "fps": FPS, "corners_px": CORNERS_PX.tolist(),
             "corners_mm": CORNERS_MM.tolist(), "taps": truth_taps, "path": truth_path,
             "extra_click_at": extra_click_at, "burst_at": burst_at,
             "swipe_wav": [offset + slope * sw[0], offset + slope * sw[1]] if swipe else None}
    (outdir / "truth.json").write_text(json.dumps(truth, indent=1))
    return truth


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("outdir")
    ap.add_argument("--swipe", action="store_true")
    a = ap.parse_args()
    tr = make(a.outdir, swipe=a.swipe, extra_click_at=3.0, burst_at=2.47 + 4.0)
    print(f"wrote {a.outdir}: {len(tr['taps'])} taps, offset {tr['offset']} s, drift {tr['drift_ppm']} ppm")
    sys.exit(0)
