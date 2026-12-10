#!/usr/bin/env python3
"""Camera ground truth for piezo taps and swipes (offline, on the Mac).

A phone on a stand films the board at an angle. A bright coloured band of tape sits on the
tapping fingertip. This tool:
  1. maps image pixels to board millimetres with a homography from points clicked once per video
     (the four board corners by default; nothing is stuck on the board),
  2. syncs the video to the piezo WAV with the video's own audio track (each tap is a click),
  3. labels every piezo event with the fingertip position at the moment of contact (taps),
     or the fingertip path while it is in contact (swipes).

Board coordinates: millimetres, origin at the board centre, x and y as on the grid sheet.

Commands (see tools/camlabel/README.md):
  setup    VIDEO                      click the board corners and the fingertip band once -> VIDEO.camsetup.json
  taps     VIDEO WAV [-o CSV]         one row per piezo event: t, x_mm, y_mm, confidence, flag, ...
  swipes   VIDEO WAV [-o CSV]         one row per video frame with the fingertip visible, on the WAV clock
  validate LABELS.csv --grid 5x5:50   score tap labels against the nearest grid point (validation protocol)
  livelog  LOG.csv WAV                attach a live.py tap log to the piezo events of a WAV (live mode)
  overlay  VIDEO                      save a frame with the mapped board outline and grid drawn on it (check)
"""
import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from plot_wav import read_wav  # noqa: E402

FULL_SCALE_MV = 4096.0          # same as labbook/make_figures.py
TAP_BAND = (60, 1000)           # same as labbook/make_figures.py
EVENT_MV = 20.0                 # a piezo event is a band-passed peak >= 20 mV
EVENT_WINDOW = 0.25             # ... and the largest within +/-0.25 s (lab book §2)
BOARD_HALF_MM = 160.0           # 320 x 320 mm board

# Click order for `setup`: the four corners of the board's top surface, in board mm.
DEFAULT_POINTS_MM = [(-BOARD_HALF_MM, BOARD_HALF_MM), (BOARD_HALF_MM, BOARD_HALF_MM),
                     (BOARD_HALF_MM, -BOARD_HALF_MM), (-BOARD_HALF_MM, -BOARD_HALF_MM)]
POINT_NAMES = ["corner (-x, +y)", "corner (+x, +y)", "corner (+x, -y)", "corner (-x, -y)"]
# Board frame used by the main grid (lab book §16, 2D grid): origin at the board centre, +x towards the
# right edge (away from disc 1's side), +y towards the top edge (the disc 1 / disc 2 side). Grid 6x6 at 50 mm:
# columns 1-6 and rows A-F at 35..285 mm from the left/top edges = -125..+125 mm here. The grid's corner
# points A1, A6, F6, F1 are the disc centres: disc 1 top-left, disc 2 top-right.
REFS = {"corners": (DEFAULT_POINTS_MM, ["1 board corner (-x,+y)", "2 board corner (+x,+y)",
                                        "3 board corner (+x,-y)", "4 board corner (-x,-y)"]),
        "discs": ([(-125, 125), (125, 125), (125, -125), (-125, -125)],
                  ["1: centre of disc 1 (top-left, A1)", "2: centre of disc 2 (top-right, A6)",
                   "3: centre of the bottom-right disc (F6)", "4: centre of the bottom-left disc (F1)"]),
        # Hardware 3 (board flipped, discs underneath, centres marked on top): click by channel, ch 1 -> 4.
        # Seen from where the user taps (top = far edge, electronics box on the left): ch 1 bottom-left, then
        # clockwise: ch 2 top-left, ch 3 top-right, ch 4 bottom-right (user, 8 Dec).
        "channels": ([(-125, -125), (-125, 125), (125, 125), (125, -125)],
                     ["1: ch 1 disc mark (bottom-left, near you)", "2: ch 2 disc mark (top-left)",
                      "3: ch 3 disc mark (top-right)", "4: ch 4 disc mark (bottom-right, near you)"]),
        "marks": ([(-100, 100), (100, 100), (100, -100), (-100, -100)],
                  ["1 grid mark (-100,+100)", "2 grid mark (+100,+100)", "3 grid mark (+100,-100)",
                   "4 grid mark (-100,-100)"])}
DEFAULT_GRID = "6x6:50"

# HSV ranges (OpenCV: H 0-179). Used when no colour is clicked in `setup`.
COLOUR_PRESETS = {
    "green": ((40, 90, 70), (85, 255, 255)),
    "yellow": ((20, 110, 120), (35, 255, 255)),
    "blue": ((95, 120, 60), (125, 255, 255)),
    "pink": ((150, 90, 90), (175, 255, 255)),
}


def _bandpass(v, rate, lo, hi, taper=1.5):
    """Identical to labbook/make_figures.py bandpass(): zero-phase FFT band-pass."""
    F = np.fft.rfft(v)
    f = np.fft.rfftfreq(len(v), 1 / rate)
    gain = np.ones_like(f)
    gain[f < lo] = 0
    roll = (f > hi) & (f < taper * hi)
    gain[roll] = 0.5 * (1 + np.cos(np.pi * (f[roll] - hi) / ((taper - 1) * hi)))
    gain[f >= taper * hi] = 0
    return np.fft.irfft(F * gain, len(v))


# ---------------------------------------------------------------------------
# Piezo side
# ---------------------------------------------------------------------------

def piezo_envelope(wav_path, channels=None):
    """Band-passed (60 Hz-1 kHz) |signal| in mV, max over channels. Returns (env, rate, per-channel peaks fn)."""
    x, rate = read_wav(wav_path)
    if x.ndim == 1:
        x = x[:, None]
    chans = range(x.shape[1]) if channels is None else channels
    ys = []
    for c in chans:
        v = x[:, c] * FULL_SCALE_MV
        ys.append(_bandpass(v - np.median(v), rate, *TAP_BAND))
    Y = np.abs(np.array(ys))
    return Y.max(axis=0), rate, Y


def peak_events(env, rate, thr, half_window=EVENT_WINDOW, edge=0.25):
    """Peaks of env >= thr that are the largest within +/-half_window (lab book §2 picker). -> [(t, peak)]"""
    a, b = int(edge * rate), len(env) - int(edge * rate)
    h = int(half_window * rate)
    out, i = [], a
    above = np.flatnonzero(env[a:b] >= thr) + a
    k = 0
    while k < len(above):
        i = above[k]
        j = i + int(np.argmax(env[i:min(i + h, len(env))]))
        lo, hi = max(0, j - h), min(len(env), j + h)
        if env[j] >= env[lo:hi].max() and a <= j < b:
            out.append((j / rate, float(env[j])))
        k = np.searchsorted(above, j + h)
    return out


def piezo_events(wav_path, thr_mv=EVENT_MV):
    """Piezo tap events: (time s, peak mV, per-channel peak mV list)."""
    env, rate, Y = piezo_envelope(wav_path)
    w = int(0.01 * rate)
    ev = []
    for t, pk in peak_events(env, rate, thr_mv):
        j = int(t * rate)
        ev.append((t, pk, [float(y[max(0, j - w):j + w].max()) for y in Y]))
    return ev


SLOW_BAND = (1, 10)
BURST_RATIO = 0.25              # 1-10 Hz peak / tap-band peak above this = slow shared burst (main's GRID_SLOW_MAX)
BOARD_ORIGIN_TL_MM = 160.0      # board centre in the top-left frame (discs at 35 and 285 mm)


def _wav_seconds(path):
    x, rate = read_wav(path)
    return len(x) / rate


def training_events(wav_path, thr_mv=EVENT_MV, gap_s=0.3):
    """Piezo events exactly as labbook/make_figures.py grid_taps() finds them (main branch), so labels line up
    with its features: first sample where the 60 Hz-1 kHz envelope (max over channels, mean removed) reaches
    thr_mv, peak = max within the next 30 ms, next search gap_s after that first sample. Burst = 1-10 Hz peak /
    tap-band peak over +-0.2 s > BURST_RATIO. -> [{t, peak, ch_peaks, burst, slow_ratio}]"""
    x, rate = read_wav(wav_path)
    if x.ndim == 1:
        x = x[:, None]
    v = x * FULL_SCALE_MV
    B = np.array([_bandpass(v[:, c] - v[:, c].mean(), rate, *TAP_BAND) for c in range(v.shape[1])])
    L = np.array([_bandpass(v[:, c] - v[:, c].mean(), rate, *SLOW_BAND) for c in range(v.shape[1])])
    env = np.abs(B).max(axis=0)
    h = int(0.2 * rate)
    out, i = [], h
    above = np.flatnonzero(env >= thr_mv)
    while True:
        k0 = np.searchsorted(above, i)
        if k0 >= len(above):
            break
        i = int(above[k0])
        if i >= len(env) - h:
            break
        k = i + int(np.argmax(env[i:i + int(0.03 * rate)]))
        w = slice(max(0, k - h), k + h)
        ratio = float(np.abs(L[:, w]).max() / np.abs(B[:, w]).max())
        out.append({"t": k / rate, "peak": float(env[k]), "ch_peaks": np.abs(B[:, w]).max(axis=1).tolist(),
                    "burst": ratio > BURST_RATIO, "slow_ratio": ratio})
        i += int(gap_s * rate)
    return out


def to_top_left(x_mm, y_mm):
    """Board-centre frame (+y up, towards discs 1/2) -> top-left frame (+y down) used by make_figures DISC_XY."""
    return x_mm + BOARD_ORIGIN_TL_MM, BOARD_ORIGIN_TL_MM - y_mm


def write_training_csv(rows, wav, path, tool="finger"):
    """Labels in the format the locator/training side asked for (one row per piezo event, top-left frame)."""
    cols = ["wav", "t_peak_s", "x_mm", "y_mm", "conf", "match_resid_ms", "matched", "burst",
            "peak_mV_ch1", "peak_mV_ch2", "peak_mV_ch3", "peak_mV_ch4", "tool", "point"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            m = r["flag"] == "ok"
            xt, yt = to_top_left(r["x_mm"], r["y_mm"]) if m else ("", "")
            w.writerow({"wav": Path(wav).name, "t_peak_s": f"{r['t']:.4f}",
                        "x_mm": f"{xt:.2f}" if m else "", "y_mm": f"{yt:.2f}" if m else "",
                        "conf": f"{r['confidence']:.3f}" if m else "",
                        "match_resid_ms": f"{r['sync_resid_ms']:.2f}" if m else "", "matched": int(m),
                        "burst": int(r["burst"]),
                        **{f"peak_mV_ch{c + 1}": f"{r.get(f'peak_ch{c}_mv', float('nan')):.1f}" for c in range(4)},
                        "tool": tool, "point": r.get("point", "")})


def contact_intervals(wav_path, thr_mv=8.0, smooth_s=0.03, min_len=0.15, max_gap=0.1):
    """Intervals where the piezo envelope (max over channels, moving max over smooth_s) exceeds thr_mv.
    Used for swipes: friction keeps the tap band active while the finger is on the board."""
    env, rate, _ = piezo_envelope(wav_path)
    from numpy.lib.stride_tricks import sliding_window_view
    n = max(1, int(smooth_s * rate))
    pad = np.pad(env, (n // 2, n - 1 - n // 2), mode="edge")
    sm = sliding_window_view(pad, n).max(axis=1)
    on = sm > thr_mv
    edges = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
    iv = [[s / rate, e / rate] for s, e in zip(edges[::2], edges[1::2])]
    merged = []
    for s, e in iv:
        if merged and s - merged[-1][1] < max_gap:
            merged[-1][1] = e
        else:
            merged.append([s, e])
    return [(s, e) for s, e in merged if e - s >= min_len]


# ---------------------------------------------------------------------------
# Video audio side
# ---------------------------------------------------------------------------

def _ffprobe_start(video, kind):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", f"{kind}:0", "-show_entries",
                              "stream=start_time", "-of", "csv=p=0", str(video)],
                             capture_output=True, text=True, check=True).stdout.strip()
        return float(out) if out not in ("", "N/A") else 0.0
    except (subprocess.CalledProcessError, ValueError, FileNotFoundError):
        return 0.0


def video_audio(video, rate=48000):
    """Mono float audio of the video, and its start time relative to the first video frame (s)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", str(rate),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    shift = _ffprobe_start(video, "a") - _ffprobe_start(video, "v")
    return np.frombuffer(raw, "<f4").astype(float), rate, shift


def audio_onsets(a, rate, hp=1000.0, k=12.0, min_gap=0.12, frac=0.3):
    """Click onsets in the video's audio: high-pass above hp, 1 ms envelope, peaks above
    median + k * robust sigma that are the largest within +/-min_gap; onset = first sample before the
    peak where the envelope rises past frac * peak. -> [(onset s, peak)]"""
    F = np.fft.rfft(a)
    f = np.fft.rfftfreq(len(a), 1 / rate)
    F[f < hp] = 0
    y = np.abs(np.fft.irfft(F, len(a)))
    n = max(1, int(0.001 * rate))
    env = np.convolve(y, np.ones(n) / n, mode="same")
    med = np.median(env)
    sig = 1.4826 * np.median(np.abs(env - med))
    thr = med + k * max(sig, 1e-9)
    out = []
    for t, pk in peak_events(env, rate, thr, half_window=min_gap, edge=0.0):
        j = int(round(t * rate))
        lvl = max(frac * pk, thr * 0.5)
        i = j
        while i > 0 and env[i] > lvl:
            i -= 1
        out.append((i / rate, pk))
    return out


# ---------------------------------------------------------------------------
# Sync: t_wav = offset + slope * t_video
# ---------------------------------------------------------------------------

def _match(tp, tv_mapped, tol):
    """One-to-one nearest matching. Returns list of (i_piezo, j_video)."""
    if len(tp) == 0 or len(tv_mapped) == 0:
        return []
    idx = np.clip(np.searchsorted(tp, tv_mapped), 1, len(tp) - 1)
    best = {}
    for j, t in enumerate(tv_mapped):
        cand = [i for i in (idx[j] - 1, idx[j]) if 0 <= i < len(tp)]
        i = min(cand, key=lambda i: abs(tp[i] - t))
        d = abs(tp[i] - t)
        if d <= tol and (i not in best or d < best[i][1]):
            best[i] = (j, d)
    return sorted((i, j) for i, (j, _) in best.items())


def fit_sync(tp, tv, tol=0.03, fit_drift=True):
    """Find offset (and drift) mapping video onset times tv to piezo event times tp.

    Exhaustive search over all pairwise differences for the offset that matches the most events,
    then least-squares refinement. 'ambiguous' is True when a clearly different offset matches almost
    as many events (regular tapping rhythm): start each recording with an irregular sync pattern."""
    tp, tv = np.sort(np.asarray(tp, float)), np.sort(np.asarray(tv, float))
    if len(tp) == 0 or len(tv) == 0:
        raise ValueError("no events to sync (piezo %d, video %d)" % (len(tp), len(tv)))
    cands = np.unique(np.round((tp[:, None] - tv[None, :]).ravel(), 3))
    scores = np.array([len(_match(tp, tv + c, tol)) for c in cands])
    order = np.argsort(-scores, kind="stable")
    c0, n0 = cands[order[0]], scores[order[0]]
    n1 = max([scores[i] for i in order if abs(cands[i] - c0) > 2 * tol] or [0])
    a, b = c0, 1.0
    for _ in range(4):
        pairs = _match(tp, a + b * tv, tol)
        P = np.array([tp[i] for i, _ in pairs])
        V = np.array([tv[j] for _, j in pairs])
        if fit_drift and len(pairs) >= 6 and V.max() - V.min() > 10:
            b, a = np.polyfit(V, P, 1)
        else:
            b, a = 1.0, float(np.median(P - V))
    res = P - (a + b * V)
    return {"offset": float(a), "slope": float(b), "drift_ppm": float((b - 1) * 1e6),
            "n_matched": len(pairs), "n_piezo": len(tp), "n_video": len(tv),
            "resid_rms_ms": float(np.sqrt(np.mean(res ** 2)) * 1e3), "resid_max_ms": float(np.abs(res).max() * 1e3),
            "runner_up_matches": int(n1), "ambiguous": bool(n1 >= 0.8 * n0 and n0 > 2),
            "pairs": pairs, "tol_s": tol}


# ---------------------------------------------------------------------------
# Geometry and fingertip
# ---------------------------------------------------------------------------

def homography(points_px, points_mm):
    import cv2
    H, _ = cv2.findHomography(np.float64(points_px), np.float64(points_mm), 0)
    return H


def px_to_mm(H, pts):
    p = np.c_[np.atleast_2d(pts), np.ones(len(np.atleast_2d(pts)))] @ H.T
    return p[:, :2] / p[:, 2:3]


def mm_to_px(H, pts):
    return px_to_mm(np.linalg.inv(H), pts)


class Setup:
    """Per-video setup: clicked reference points, fingertip colour range, bias correction."""

    def __init__(self, points_px, points_mm=None, hsv_lo=None, hsv_hi=None, colour="green",
                 bias_mm=(0.0, 0.0), roi_margin_mm=25.0, min_area_px=20, tip="bottom", exclude_px=None,
                 on_board_margin_mm=10.0):
        self.points_px = [list(map(float, p)) for p in points_px]
        self.points_mm = [list(map(float, p)) for p in (points_mm or DEFAULT_POINTS_MM)]
        lo, hi = COLOUR_PRESETS[colour] if hsv_lo is None else (hsv_lo, hsv_hi)
        self.hsv_lo, self.hsv_hi = list(map(int, lo)), list(map(int, hi))
        self.bias_mm = list(map(float, bias_mm))
        self.roi_margin_mm, self.min_area_px, self.tip = roi_margin_mm, min_area_px, tip
        self.exclude_px = [[list(map(float, q)) for q in poly] for poly in (exclude_px or [])]  # masked-out areas
        self.on_board_margin_mm = on_board_margin_mm
        self.H = homography(self.points_px, self.points_mm)
        self._roi = None

    def to_json(self):
        return {k: getattr(self, k) for k in ("points_px", "points_mm", "hsv_lo", "hsv_hi", "bias_mm",
                                               "roi_margin_mm", "min_area_px", "tip", "exclude_px",
                                               "on_board_margin_mm")}

    @classmethod
    def load(cls, path):
        d = json.loads(Path(path).read_text())
        return cls(**d)

    def save(self, path):
        Path(path).write_text(json.dumps(self.to_json(), indent=1))

    def roi(self, shape):
        """Mask of the board area (+ margin) in the image."""
        import cv2
        if self._roi is None or self._roi.shape != shape[:2]:
            m = BOARD_HALF_MM + self.roi_margin_mm
            poly = mm_to_px(self.H, [(-m, m), (m, m), (m, -m), (-m, -m)])
            # the fingertip band sits above the board plane, so extend the ROI upwards in the image
            top = poly.copy()
            top[:, 1] -= 0.25 * (poly[:, 1].max() - poly[:, 1].min())
            hull = cv2.convexHull(np.vstack([poly, top]).astype(np.int32))
            self._roi = np.zeros(shape[:2], np.uint8)
            cv2.fillConvexPoly(self._roi, hull, 255)
            for poly in self.exclude_px:
                cv2.fillPoly(self._roi, [np.int32(poly)], 0)
        return self._roi

    def add_exclusion(self, poly):
        self.exclude_px.append([list(map(float, q)) for q in poly])
        self._roi = None

    def clear_exclusions(self):
        self.exclude_px = []
        self._roi = None


def find_tip(frame, setup):
    """Fingertip band -> (u, v) contact pixel estimate, blob area; or None.
    Contact point = mean of the band pixels in the lowest 25% of the blob (the band's lower edge,
    nearest the finger pad), which is less sensitive to finger height than the centroid."""
    import cv2
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    lo, hi = np.array(setup.hsv_lo), np.array(setup.hsv_hi)
    if lo[0] <= hi[0]:
        mask = cv2.inRange(hsv, lo, hi)
    else:  # hue wraps (red)
        mask = cv2.inRange(hsv, lo, np.r_[179, hi[1:]]) | cv2.inRange(hsv, np.r_[0, lo[1:]], hi)
    mask &= setup.roi(frame.shape)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask)
    if n <= 1:
        return None
    # largest blob first; take the first whose contact point maps onto the board (+ small margin), so a bigger
    # same-coloured object off the board (wires, clothing) can't win over the fingertip band
    lim = BOARD_HALF_MM + setup.on_board_margin_mm
    for k in 1 + np.argsort(-stats[1:, cv2.CC_STAT_AREA]):
        area = int(stats[k, cv2.CC_STAT_AREA])
        if area < setup.min_area_px:
            return None
        # only this blob's bounding box (same pixels as scanning the whole frame, ~100x less work: a full-frame
        # scan per rejected blob took the live frame rate from 30 to 14 fps with the band off the board)
        x0, y0 = stats[k, cv2.CC_STAT_LEFT], stats[k, cv2.CC_STAT_TOP]
        vs, us = np.nonzero(lab[y0:y0 + stats[k, cv2.CC_STAT_HEIGHT], x0:x0 + stats[k, cv2.CC_STAT_WIDTH]] == k)
        vs, us = vs + y0, us + x0
        if setup.tip == "centroid":
            uv = (float(us.mean()), float(vs.mean()))
        else:
            sel = vs >= np.quantile(vs, 0.75)
            uv = (float(us[sel].mean()), float(vs[sel].mean()))
        xy = px_to_mm(setup.H, [uv])[0]
        if abs(xy[0]) <= lim and abs(xy[1]) <= lim:
            return uv, area
    return None


def tip_mm(frame, setup):
    r = find_tip(frame, setup)
    if r is None:
        return None
    p = px_to_mm(setup.H, [r[0]])[0] + np.array(setup.bias_mm)
    return p, r[1], r[0][1]


def iter_frames(video, want=None):
    """Yield (t_video s, frame) for frames; if want(t) is given, only decode frames where want(t) is True."""
    import cv2
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise IOError(f"cannot open {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    i = 0
    while cap.grab():
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
        if t <= 0 and i > 0:  # backend without timestamps
            t = i / fps
        if want is None or want(t):
            ok, fr = cap.retrieve()
            if ok:
                yield t, fr
        i += 1
    cap.release()


def video_fps(video):
    import cv2
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.release()
    return fps


# ---------------------------------------------------------------------------
# Pipelines
# ---------------------------------------------------------------------------

def sync_video(video, wav, tol=0.03, thr_mv=EVENT_MV):
    ev = piezo_events(wav, thr_mv)
    a, rate, shift = video_audio(video)
    on = audio_onsets(a, rate)
    tv = np.array([t + shift for t, _ in on])
    sync = fit_sync([t for t, _, _ in ev], tv, tol=tol)
    return ev, tv, sync


def label_taps(video, wav, setup, tol=0.03, thr_mv=EVENT_MV, settle_frames=1):
    """One label per piezo event. Frames from half a frame before contact to settle_frames after it are
    searched for the band; a fingertip is on the board for only ~30-80 ms, so the frame where the band is
    lowest in the image (closest to the board) is taken as the contact frame.
    confidence = (fraction of window frames with the band found) x exp(-spread / 10 mm), spread being how
    far the band moved across the window (motion = less sure which frame is the contact)."""
    ev, tv, sync = sync_video(video, wav, tol, thr_mv)
    a, b = sync["offset"], sync["slope"]
    matched = {i: j for i, j in sync["pairs"]}
    tp = np.array([t for t, _, _ in ev])
    # contact time on the video clock: the matched click onset if there is one, else mapped from the WAV
    tc = np.array([tv[matched[i]] if i in matched else (tp[i] - a) / b for i in range(len(ev))])
    fps = video_fps(video)
    w0, w1 = 0.5 / fps, (settle_frames + 0.5) / fps
    srt = np.sort(tc)

    def want(t):
        k = np.searchsorted(srt - w0, t, side="right") - 1
        return k >= 0 and t <= srt[k] + w1

    hits = {i: [] for i in range(len(ev))}
    nframes = {i: 0 for i in range(len(ev))}
    for t, fr in iter_frames(video, want):
        idx = np.flatnonzero((t >= tc - w0) & (t <= tc + w1))
        r = tip_mm(fr, setup) if len(idx) else None
        for i in idx:
            nframes[i] += 1
            if r is not None:
                hits[i].append((r[2], r[0]))
    rows = []
    for i, (t, pk, chpk) in enumerate(ev):
        flag = "ok" if i in matched else "no_video_tap"
        if not hits[i]:
            x = y = float("nan")
            conf = 0.0
            flag = "no_tip" if flag == "ok" else flag + "+no_tip"
        else:
            P = np.array([p for _, p in hits[i]])
            x, y = max(hits[i], key=lambda h: h[0])[1]
            spread = float(np.max(np.linalg.norm(P - P[0], axis=1))) if len(P) > 1 else 0.0
            conf = len(P) / max(1, nframes[i]) * float(np.exp(-spread / 10.0))
        resid = (tp[i] - (a + b * tc[i])) * 1e3 if i in matched else float("nan")
        rows.append({"t": round(t, 4), "x_mm": round(float(x), 2), "y_mm": round(float(y), 2),
                     "confidence": round(conf, 3), "flag": flag, "peak_mv": round(pk, 1),
                     "t_video": round(float(tc[i]), 4), "sync_resid_ms": round(float(resid), 2),
                     **{f"peak_ch{c}_mv": round(v, 1) for c, v in enumerate(chpk)}})
    return rows, sync


def label_swipes(video, wav, setup, tol=0.03, thr_mv=EVENT_MV, contact_mv=8.0):
    """Fingertip path on the WAV clock for every frame where the band is found; in_contact from the
    piezo envelope (contact_intervals). Sync comes from taps in the same recording (tap 3x at start/end)."""
    ev, tv, sync = sync_video(video, wav, tol, thr_mv)
    a, b = sync["offset"], sync["slope"]
    iv = contact_intervals(wav, contact_mv)
    rows = []
    for t, fr in iter_frames(video):
        r = tip_mm(fr, setup)
        if r is None:
            continue
        tw = a + b * t
        inc = any(s <= tw <= e for s, e in iv)
        rows.append({"t": round(tw, 4), "x_mm": round(float(r[0][0]), 2), "y_mm": round(float(r[0][1]), 2),
                     "in_contact": int(inc), "area_px": r[1], "t_video": round(t, 4)})
    return rows, sync, iv


def label_from_live_log(log_csv, wav, tol=0.03, thr_mv=EVENT_MV):
    """Attach live-mode tap labels (live.py log: t_wall, x_mm, y_mm, confidence, flag) to the piezo events
    of a WAV recorded at the same time (events as main's grid_taps(), see training_events). Sync as for video:
    heard tap times vs piezo event times. Unmatched events are kept as no_video_tap."""
    with open(log_csv) as f:
        log = [r for r in csv.DictReader(f) if r.get("flag", "ok") == "ok"]
    ev = training_events(wav, thr_mv)
    tl = np.array([float(r["t_wall"]) for r in log])
    o = np.argsort(tl)
    log, tl = [log[i] for i in o], tl[o]
    sync = fit_sync([e["t"] for e in ev], tl, tol=tol)
    matched = dict(sync["pairs"])
    a, b = sync["offset"], sync["slope"]
    dur = _wav_seconds(wav)
    tw = a + b * tl                                  # camera taps on the WAV clock
    inside = (tw >= 0.2) & (tw <= dur - 0.2)         # taps outside the recording can't match anything
    sync["n_video_in_wav"] = int(inside.sum())
    sync["unmatched_video_in_wav"] = [round(float(x), 3) for j, x in enumerate(tw)
                                      if inside[j] and j not in set(matched.values())]
    rows = []
    for i, e in enumerate(ev):
        t = e["t"]
        if i in matched:
            r = log[matched[i]]
            x, y, conf, flag = float(r["x_mm"]), float(r["y_mm"]), float(r["confidence"]), "ok"
            resid = (t - (a + b * tl[matched[i]])) * 1e3
            point = r.get("point", "")
        else:
            x = y = float("nan")
            conf, flag, resid, point = 0.0, "no_video_tap", float("nan"), ""
        rows.append({"point": point, "t": round(t, 4), "x_mm": round(x, 2), "y_mm": round(y, 2), "confidence": round(conf, 3),
                     "flag": flag, "peak_mv": round(e["peak"], 1), "sync_resid_ms": round(resid, 2),
                     "burst": int(e["burst"]), "slow_ratio": round(e["slow_ratio"], 3),
                     **{f"peak_ch{c}_mv": round(v, 1) for c, v in enumerate(e["ch_peaks"])}})
    return rows, sync


def write_csv(rows, path):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def sync_report(s):
    return (f"sync: t_wav = {s['offset']:.4f} + {s['slope']:.7f} * t_video  (drift {s['drift_ppm']:+.0f} ppm)\n"
            f"      matched {s['n_matched']} of {s['n_piezo']} piezo events / {s['n_video']} video clicks; "
            f"residual RMS {s['resid_rms_ms']:.1f} ms, max {s['resid_max_ms']:.1f} ms; "
            f"runner-up offset matches {s['runner_up_matches']}" + ("  ** AMBIGUOUS **" if s["ambiguous"] else ""))


# ---------------------------------------------------------------------------
# Validation against a grid of known points
# ---------------------------------------------------------------------------

def parse_grid(spec):
    """'5x5:50' -> 25 points, spacing 50 mm, centred on the origin."""
    dims, sp = spec.split(":")
    nx, ny = map(int, dims.split("x"))
    sp = float(sp)
    xs = (np.arange(nx) - (nx - 1) / 2) * sp
    ys = (np.arange(ny) - (ny - 1) / 2) * sp
    return np.array([(x, y) for y in ys[::-1] for x in xs])


def score_labels(rows, grid, min_conf=0.5, fold=True):
    """Error of each label against its nearest grid point.
    fold=True: 2-fold bias correction, the mean error of one checkerboard half is subtracted from the
    other half (held out), so the reported RMS is never fitted to the taps it is measured on."""
    ok = [r for r in rows if r["flag"].startswith("ok") and r["confidence"] >= min_conf
          and np.isfinite(float(r["x_mm"]))]
    P = np.array([[float(r["x_mm"]), float(r["y_mm"])] for r in ok]).reshape(-1, 2)
    d = np.linalg.norm(P[:, None, :] - grid[None], axis=2)
    k = d.argmin(axis=1)
    E = P - grid[k]
    spacing = np.min([np.linalg.norm(g - h) for i, g in enumerate(grid) for h in grid[i + 1:]]) if len(grid) > 1 else 1e9
    # taps the tool knows happened: not piezo-only events (no_video_tap) and not live-mode clicks without a finger
    # coming down (no_dip: knocks, speech, a tap's own echo)
    heard = [r for r in rows if not r["flag"].startswith("no_video_tap") and r["flag"] != "no_dip"]
    out = {"n_events": len(rows), "n_heard": len(heard), "n_labelled": len(ok),
           "frac_labelled": len(ok) / max(1, len(heard)),
           "bias_mm": E.mean(axis=0).tolist() if len(E) else [np.nan, np.nan],
           "rms_raw_mm": float(np.sqrt(np.mean(np.sum(E ** 2, 1)))) if len(E) else np.nan,
           "max_raw_mm": float(np.max(np.linalg.norm(E, axis=1))) if len(E) else np.nan,
           "near_midway": int(np.sum(np.linalg.norm(E, axis=1) > 0.4 * spacing)), "errors": E, "grid_idx": k}
    if fold and len(E):
        gx = np.round((grid[k] - grid.min(axis=0)) / max(spacing, 1e-9)).astype(int)   # integer column/row index
        half = (gx[:, 0] + gx[:, 1]) % 2 == 0
        Ec = E.copy()
        for h in (half, ~half):
            if (~h).sum():
                Ec[h] = E[h] - E[~h].mean(axis=0)
        out["errors_corrected"] = Ec
        out["rms_corrected_mm"] = float(np.sqrt(np.mean(np.sum(Ec ** 2, 1))))
        out["max_corrected_mm"] = float(np.max(np.linalg.norm(Ec, axis=1)))
    return out


def grid_point_names(grid):
    """Names as on the main grid sheet: rows A.. from the top (+y), columns 1.. from the left (-x)."""
    xs, ys = np.unique(grid[:, 0]), np.unique(grid[:, 1])[::-1]
    return ["ABCDEFGHIJ"[int(np.flatnonzero(ys == y)[0])] + str(int(np.flatnonzero(xs == x)[0]) + 1) for x, y in grid]


def guided_targets(grid, skip_mm=None):
    """Grid points in reading order (row A left to right, then B, ...), leaving out points within 1 mm of
    skip_mm (the disc centres, which can't be tapped). -> (points Nx2, names)"""
    names = grid_point_names(grid)
    keep = [i for i, g in enumerate(grid)
            if not skip_mm or min(np.hypot(g[0] - a, g[1] - b) for a, b in skip_mm) > 1.0]
    return grid[keep], [names[i] for i in keep]


def score_assigned(P, T):
    """Errors of labels P against their assigned targets T (guided rounds: each tap belongs to a known point).
    Same keys as score_labels; 2-fold bias correction on a checkerboard of the targets."""
    P, T = np.asarray(P, float).reshape(-1, 2), np.asarray(T, float).reshape(-1, 2)
    E = P - T
    out = {"n_labelled": len(E), "bias_mm": E.mean(axis=0).tolist() if len(E) else [np.nan, np.nan],
           "rms_raw_mm": float(np.sqrt(np.mean(np.sum(E ** 2, 1)))) if len(E) else np.nan,
           "max_raw_mm": float(np.max(np.linalg.norm(E, axis=1))) if len(E) else np.nan,
           "near_midway": 0, "errors": E}
    if len(E) >= 2:
        xs, ys = np.unique(T[:, 0]), np.unique(T[:, 1])
        ix = np.searchsorted(xs, T[:, 0])
        iy = np.searchsorted(ys, T[:, 1])
        half = (ix + iy) % 2 == 0
        Ec = E.copy()
        for h in (half, ~half):
            if (~h).sum():
                Ec[h] = E[h] - E[~h].mean(axis=0)
        out.update(errors_corrected=Ec, rms_corrected_mm=float(np.sqrt(np.mean(np.sum(Ec ** 2, 1)))),
                   max_corrected_mm=float(np.max(np.linalg.norm(Ec, axis=1))))
    return out


def read_csv(path):
    with open(path) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["confidence"] = float(r["confidence"])
    return rows


# ---------------------------------------------------------------------------
# Interactive setup (matplotlib clicks; no OpenCV GUI needed)
# ---------------------------------------------------------------------------

def grab_frame(video, at=1.0):
    for t, fr in iter_frames(video):
        if t >= at:
            return fr
    raise ValueError("video shorter than --at")


def hsv_range_from_samples(frame, pts, r=3):
    import cv2
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    S = np.vstack([hsv[int(v) - r:int(v) + r + 1, int(u) - r:int(u) + r + 1].reshape(-1, 3) for u, v in pts])
    h = S[:, 0].astype(int)
    hm = int(np.median(h))
    if hm < 15 or hm > 165:  # red: work around the wrap
        hh = (h + 90) % 180
        lo_h, hi_h = (int(np.percentile(hh, 2)) - 8 - 90) % 180, (int(np.percentile(hh, 98)) + 8 - 90) % 180
    else:
        lo_h, hi_h = max(0, int(np.percentile(h, 2)) - 8), min(179, int(np.percentile(h, 98)) + 8)
    lo = (lo_h, max(50, int(np.percentile(S[:, 1], 5)) - 40), max(40, int(np.percentile(S[:, 2], 5)) - 50))
    return lo, (hi_h, 255, 255)


def interactive_setup(video, at, n_points, names):
    import cv2
    import matplotlib
    import matplotlib.pyplot as plt
    fr = grab_frame(video, at)
    plt.figure(figsize=(13, 8))
    plt.imshow(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
    plt.title("Click, in order: " + ", ".join(names[:n_points]) + ".\nZoom first if needed; right-click undoes.",
              fontsize=10)
    pts = plt.ginput(n_points, timeout=0)
    plt.title("Now click 3-6 times on the fingertip band, then press Enter (or Enter to use the preset colour).")
    plt.draw()
    col = plt.ginput(-1, timeout=0)
    plt.close()
    print(f"backend: {matplotlib.get_backend()}")
    return fr, pts, col


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("video")
    s.add_argument("--at", type=float, default=1.0, help="frame time to click on (s)")
    s.add_argument("--points", help="skip clicking: 'u,v;u,v;u,v;u,v' pixel positions of the points")
    s.add_argument("--ref", default="discs", choices=sorted(REFS),
                   help="what you click: 'discs' = the 4 disc centres (+-125 mm, grid corners A1 A6 F6 F1), "
                        "'corners' = board corners (+-160 mm), 'marks' = +-100 mm marks")
    s.add_argument("--points-mm", help="board mm of the points, 'x,y;x,y;...' (overrides --ref)")
    s.add_argument("--colour", default="green", choices=sorted(COLOUR_PRESETS))
    s.add_argument("--tip", default="bottom", choices=["bottom", "centroid"])
    s.add_argument("-o", help="setup JSON (default VIDEO.camsetup.json)")
    for name in ("taps", "swipes"):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.add_argument("wav")
        p.add_argument("--setup", help="default VIDEO.camsetup.json")
        p.add_argument("--tol", type=float, default=0.03, help="sync match tolerance (s)")
        p.add_argument("--thr-mv", type=float, default=EVENT_MV)
        p.add_argument("--settle-frames", type=int, default=1, help="frames after contact searched (taps)")
        p.add_argument("--bias", help="'dx,dy' mm subtracted from every label (from validate)")
        p.add_argument("-o", help="output CSV (default VIDEO.taps.csv / VIDEO.swipes.csv)")
        if name == "swipes":
            p.add_argument("--contact-mv", type=float, default=8.0)
    lg = sub.add_parser("livelog", help="attach a live.py tap log to the piezo events of a WAV")
    lg.add_argument("log")
    lg.add_argument("wav")
    lg.add_argument("--tol", type=float, default=0.03)
    lg.add_argument("-o", help="output CSV (default labels-<wav stem>.csv next to the WAV)")
    lg.add_argument("--tool", default="finger", help="finger or pen (written to every row)")
    v = sub.add_parser("validate")
    v.add_argument("labels")
    v.add_argument("--grid", default=DEFAULT_GRID)
    v.add_argument("--min-conf", type=float, default=0.5)
    o = sub.add_parser("overlay")
    o.add_argument("video")
    o.add_argument("--setup")
    o.add_argument("--at", type=float, default=1.0)
    o.add_argument("--grid", default=DEFAULT_GRID)
    o.add_argument("-o")
    args = ap.parse_args(argv)

    if args.cmd == "setup":
        if args.points_mm:
            pmm = [tuple(map(float, q.split(","))) for q in args.points_mm.split(";")]
            names = [f"{i + 1} point {p}" for i, p in enumerate(pmm)]
        else:
            pmm, names = REFS[args.ref]
        n = len(pmm)
        if args.points:
            pts = [tuple(map(float, q.split(","))) for q in args.points.split(";")]
            col = []
            fr = None
        else:
            fr, pts, col = interactive_setup(args.video, args.at, n, names)
        kw = {}
        if col:
            kw["hsv_lo"], kw["hsv_hi"] = hsv_range_from_samples(fr, col)
        if len(pts) != n:
            print(f"got {len(pts)} points, need {n}; nothing written")
            return 1
        st = Setup(pts, pmm, colour=args.colour, tip=args.tip, **kw)
        out = args.o or str(args.video) + ".camsetup.json"
        st.save(out)
        print(f"wrote {out}: points {pmm}, band colour HSV {st.hsv_lo}..{st.hsv_hi}"
              + (" (clicked)" if col else " (preset)") + f". Check it with: camlabel.py overlay {args.video}")
        return 0

    if args.cmd == "overlay":
        import cv2
        st = Setup.load(args.setup or str(args.video) + ".camsetup.json")
        fr = grab_frame(args.video, args.at)
        m = BOARD_HALF_MM
        poly = mm_to_px(st.H, [(-m, m), (m, m), (m, -m), (-m, -m)]).astype(np.int32)
        cv2.polylines(fr, [poly], True, (0, 0, 255), 2)
        for g in parse_grid(args.grid):
            u, vv = mm_to_px(st.H, [g])[0]
            cv2.drawMarker(fr, (int(u), int(vv)), (0, 255, 255), cv2.MARKER_CROSS, 14, 2)
        r = find_tip(fr, st)
        if r:
            cv2.circle(fr, (int(r[0][0]), int(r[0][1])), 8, (255, 0, 255), 2)
        out = args.o or str(args.video) + ".overlay.png"
        cv2.imwrite(out, fr)
        print(f"wrote {out}: red = board outline, yellow = grid points, magenta = detected fingertip")
        return 0

    if args.cmd in ("taps", "swipes"):
        st = Setup.load(args.setup or str(args.video) + ".camsetup.json")
        if args.bias:
            dx, dy = map(float, args.bias.split(","))
            st.bias_mm = [st.bias_mm[0] - dx, st.bias_mm[1] - dy]
        if args.cmd == "taps":
            rows, sync = label_taps(args.video, args.wav, st, args.tol, args.thr_mv, args.settle_frames)
        else:
            rows, sync, iv = label_swipes(args.video, args.wav, st, args.tol, args.thr_mv, args.contact_mv)
            print(f"contact intervals (WAV s): " + ", ".join(f"{a:.2f}-{b:.2f}" for a, b in iv))
        out = args.o or f"{args.video}.{args.cmd}.csv"
        if rows:
            write_csv(rows, out)
        print(sync_report(sync))
        if args.cmd == "taps":
            from collections import Counter
            print("flags:", dict(Counter(r["flag"] for r in rows)))
        Path(out + ".sync.json").write_text(json.dumps({k: v for k, v in sync.items() if k != "pairs"}, indent=1))
        print(f"wrote {out} ({len(rows)} rows)")
        if sync["ambiguous"]:
            print("WARNING: another offset matches almost as many events. Check the sync pattern at the start.")
        return 0

    if args.cmd == "livelog":
        rows, sync = label_from_live_log(args.log, args.wav, args.tol)
        out = args.o or str(Path(args.wav).with_name(f"labels-{Path(args.wav).stem}.csv"))
        write_training_csv(rows, args.wav, out, args.tool)
        print(sync_report(sync))
        n_cam = sync["n_video_in_wav"]
        print(f"{sync['n_video']} camera taps in the log, {n_cam} inside the recording")
        n_burst = sum(r["burst"] for r in rows)
        n_unm = sum(r["flag"] != "ok" for r in rows)
        print(f"{len(rows)} piezo events ({n_burst} flagged burst), {n_unm} with no camera tap; "
              f"{sync['n_matched']} of {n_cam} camera taps matched ({100 * sync['n_matched'] / max(1, n_cam):.0f}%)")
        ok = (sync["n_matched"] >= 0.9 * n_cam and sync["resid_rms_ms"] <= 10 and not sync["ambiguous"])
        print(("PASS" if ok else "FAIL") + " (>= 90% of camera taps matched, residual RMS <= 10 ms, not ambiguous)")
        print(f"wrote {out} ({len(rows)} rows; top-left frame, mm)")
        if sync["ambiguous"]:
            print("WARNING: another offset matches almost as many events. Check the sync pattern at the start.")
        return 0

    if args.cmd == "validate":
        sc = score_labels(read_csv(args.labels), parse_grid(args.grid), args.min_conf)
        print(f"{sc['n_events']} piezo events, {sc['n_heard']} heard in the video; labelled {sc['n_labelled']} "
              f"({100 * sc['frac_labelled']:.0f}%) with flag ok and confidence >= {args.min_conf}. "
              f"{sc['n_events'] - sc['n_heard']} not heard (possible shared bursts; excluded)")
        print(f"bias (mean error) dx {sc['bias_mm'][0]:+.1f} mm, dy {sc['bias_mm'][1]:+.1f} mm")
        print(f"raw:            RMS {sc['rms_raw_mm']:.1f} mm, max {sc['max_raw_mm']:.1f} mm")
        if "rms_corrected_mm" in sc:
            print(f"bias-corrected: RMS {sc['rms_corrected_mm']:.1f} mm, max {sc['max_corrected_mm']:.1f} mm "
                  "(2-fold, bias from the other checkerboard half)")
        if sc["near_midway"]:
            print(f"WARNING: {sc['near_midway']} labels are > 40% of the grid spacing from any point; "
                  "nearest-point truth may be wrong for them")
        rms = sc.get("rms_corrected_mm", sc["rms_raw_mm"])
        mx = sc.get("max_corrected_mm", sc["max_raw_mm"])
        ok = rms <= 5.0 and mx <= 12.5 and sc["frac_labelled"] >= 0.95
        print("PASS" if ok else "FAIL", "(criterion: RMS <= 5 mm, max <= 12.5 mm, >= 95% labelled)")
        if ok and "rms_corrected_mm" in sc:
            print(f"use: --bias {sc['bias_mm'][0]:.1f},{sc['bias_mm'][1]:.1f}")
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
