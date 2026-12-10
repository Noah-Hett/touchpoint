#!/usr/bin/env python3
"""Reference implementation of the tap-locator algorithm (template matching).

The Bela project projects/tap-locator/render.cpp implements exactly these steps in C++;
change both together. This file also builds the template file the Bela app loads.

Per channel, sample by sample (44.1 kHz analog input, values in 0..1):
  1. Band-pass 60 Hz - 1 kHz: two high-pass and two low-pass biquads (4th-order Butterworth each),
     RBJ cookbook coefficients, direct form I, float64. The first high-pass starts primed at the first
     input value (its steady state for a constant bias), so there is no start-up transient.
  2. Noise level: exponential average of |y|, updated only outside taps. Time constant WARMUP_TC_S during
     the first WARMUP_S (no triggers then), NOISE_TC_S afterwards.
  3. Trigger when |y0|/n0 + |y1|/n1 > TRIGGER_X and at least REFRACTORY_S since the last trigger.
  4. Window: PRE_S before to POST_S after the trigger sample, both channels, decimated by DECIM
     (keep every DECIM-th sample, starting at the window's first sample).
Matching:
  5. Score against each template = max over lags -MAXLAG..+MAXLAG (decimated samples) of the normalised
     dot product of the two-channel window (channels concatenated, shifted together) with the template.
  6. Result = mark of the best-scoring template, and its score. A best score below MIN_SCORE is reported as
     "not sure" (rejected): genuine taps score about 0.87-1.0, stray electrical events 0.4-0.65.
  7. Interpolated position (relative-lag line fit):
     - for each mark, take its best-scoring template;
     - for the best mark and the nearest mark with templates on each side of it (if any), find each channel's
       own best lag against that template (lags -MAXLAG..+MAXLAG, parabolic sub-sample peak), and
       d = lag(disc 2) - lag(disc 1): how much later disc 2's signal is than in the template;
     - d grows steadily with template mark minus tap position (about 5.7 decimated samples per 25 mm),
       so fit a straight line d = a + b * mark and take the mark where d = 0;
     - limited to the range spanned by those neighbouring marks; if the slope b is not positive, the best mark.

Usage:
  python3 tools/tap_locator_ref.py build OUT.bin REC:MM [REC:MM ...]   build templates from calibration runs
  python3 tools/tap_locator_ref.py test REC:MM [REC:MM ...]            leave-one-out test on calibration runs
REC is a recording name like 20261103-015418 (in ./recordings), MM the mark in mm. An optional third field,
REC:MM:TMAX, ignores triggers after TMAX seconds (events after the protocol taps, e.g. handling).
"""
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plot_wav import read_wav  # noqa: E402

RATE = 44100
HP_HZ, LP_HZ = 60.0, 1000.0
BUTTER_Q = (0.5411961, 1.3065630)      # 4th-order Butterworth as two biquads
NOISE_TC_S = 2.0
WARMUP_S, WARMUP_TC_S = 1.0, 0.1
TRIGGER_X = 15.0
REFRACTORY_S = 0.35
PRE_S, POST_S = 0.010, 0.020
DECIM = 4
MAXLAG = 22                             # decimated samples = ±2.0 ms
MIN_SCORE = 0.8
TAPS_PER_RUN = 10                       # protocol: 5 soft then 5 loud; later events are extras
MARK_STEP_MM = 25
ROOT = Path(__file__).resolve().parent.parent


def biquad_coeffs(kind, f0, q, fs=RATE):
    w0 = 2 * np.pi * f0 / fs
    c, s = np.cos(w0), np.sin(w0)
    alpha = s / (2 * q)
    if kind == "lp":
        b = [(1 - c) / 2, 1 - c, (1 - c) / 2]
    else:
        b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
    a = [1 + alpha, -2 * c, 1 - alpha]
    return [x / a[0] for x in b], [a[1] / a[0], a[2] / a[0]]


SECTIONS = [biquad_coeffs("hp", HP_HZ, q) for q in BUTTER_Q] + [biquad_coeffs("lp", LP_HZ, q) for q in BUTTER_Q]


def bandpass(x):
    """Causal 4th+4th order band-pass, same arithmetic as the C++ (direct form I, float64)."""
    y = np.asarray(x, dtype=np.float64)
    for k, ((b0, b1, b2), (a1, a2)) in enumerate(SECTIONS):
        out = np.empty_like(y)
        x1 = x2 = (y[0] if k == 0 else 0.0)
        y1 = y2 = 0.0
        for n, xn in enumerate(y):
            yn = b0 * xn + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            x2, x1, y2, y1 = x1, xn, y1, yn
            out[n] = yn
        y = out
    return y


def detect(y0, y1):
    """Trigger samples, using the running noise estimate exactly as the C++ does."""
    k_slow, k_fast = 1.0 / (NOISE_TC_S * RATE), 1.0 / (WARMUP_TC_S * RATE)
    n0 = n1 = 1e-6
    warm = int(WARMUP_S * RATE)          # noise estimate settles quickly, no triggers
    refractory = int(REFRACTORY_S * RATE)
    last = -refractory
    trig = []
    for n in range(len(y0)):
        a0, a1 = abs(y0[n]), abs(y1[n])
        if n - last >= refractory:
            if n >= warm and a0 / n0 + a1 / n1 > TRIGGER_X:
                trig.append(n)
                last = n
            else:
                k = k_fast if n < warm else k_slow
                n0 += k * (a0 - n0)
                n1 += k * (a1 - n1)
    return trig


def windows(y0, y1, trig):
    pre, post = int(PRE_S * RATE), int(POST_S * RATE)
    out = []
    for t in trig:
        if t - pre - MAXLAG * DECIM < 0 or t + post + MAXLAG * DECIM >= len(y0):
            continue
        # capture with MAXLAG margin either side so the live window can be shifted against templates
        s = slice(t - pre - MAXLAG * DECIM, t + post + MAXLAG * DECIM, DECIM)
        out.append(np.stack([y0[s], y1[s]]).astype(np.float32))
    return out


def template_of(win):
    """Central part of a captured window (without the lag margins), channels concatenated."""
    return win[:, MAXLAG:win.shape[1] - MAXLAG].reshape(-1)


def score(win, tpl):
    """Max normalised dot product over lags; window channels shift together."""
    L = win.shape[1] - 2 * MAXLAG
    tn = np.linalg.norm(tpl) + 1e-12
    best = -1.0
    for lag in range(2 * MAXLAG + 1):
        seg = win[:, lag:lag + L].reshape(-1)
        v = float(np.dot(seg, tpl) / (np.linalg.norm(seg) * tn + 1e-12))
        best = max(best, v)
    return best


def process(name):
    x, rate = read_wav(ROOT / "recordings" / f"piezo-{name}.wav")
    assert rate == RATE and x.shape[1] == 2
    y0, y1 = bandpass(x[:, 0]), bandpass(x[:, 1])
    trig = detect(y0, y1)
    return trig, windows(y0, y1, trig)


def calibration_set(specs):
    wins, marks, strength = [], [], []
    for spec in specs:
        parts = spec.split(":")
        name, mm = parts[0], parts[1]
        tmax = float(parts[2]) if len(parts) > 2 else None
        trig, ws = process(name)
        if tmax is not None:
            ws = [w for t, w in zip(trig, ws) if t / RATE <= tmax]
        ws = ws[:TAPS_PER_RUN]
        print(f"  {name} @ {mm} mm: {len(trig)} triggers, using {len(ws)}")
        wins += ws
        marks += [int(mm)] * len(ws)
        # protocol is 5 soft then 5 firm; when soft taps were missed, the detected taps are the last (firm) ones
        strength += ["soft" if i < len(ws) - 5 else "loud" for i in range(len(ws))]
    return wins, np.array(marks), np.array(strength)


def write_templates(path, wins, marks):
    tpls = [template_of(w) for w in wins]
    n, length = len(tpls), len(tpls[0])
    with open(path, "wb") as f:
        f.write(struct.pack("<4sIII", b"TPL1", n, length, MAXLAG))
        f.write(np.asarray(marks, dtype="<f4").tobytes())
        f.write(np.stack(tpls).astype("<f4").tobytes())
    print(f"wrote {n} templates x {length} samples to {path}")


def channel_lag(wc, tc):
    """Best lag (decimated samples, 0..2*MAXLAG, sub-sample) of one channel window against one template channel."""
    tn = np.linalg.norm(tc) + 1e-12
    vals = []
    for lag in range(2 * MAXLAG + 1):
        seg = wc[lag:lag + len(tc)]
        vals.append(float(np.dot(seg, tc) / (np.linalg.norm(seg) * tn + 1e-12)))
    k = int(np.argmax(vals))
    d = 0.0
    if 0 < k < len(vals) - 1:
        y0, y1, y2 = vals[k - 1], vals[k], vals[k + 1]
        den = y0 - 2 * y1 + y2
        d = 0.5 * (y0 - y2) / den if den else 0.0
    return k + d


def locate(win, tpls, tpl_marks, exclude=None):
    """(best mark, best score, interpolated mm). exclude: indices of templates to skip."""
    exclude = set() if exclude is None else exclude
    best_at = {}                                    # mark -> (score, template index)
    for j, t in enumerate(tpls):
        if j in exclude:
            continue
        sc = score(win, t)
        m = float(tpl_marks[j])
        if m not in best_at or sc > best_at[m][0]:
            best_at[m] = (sc, j)
    best = max(best_at, key=lambda m: best_at[m][0])
    ms = sorted(best_at)
    k = ms.index(best)
    xs = ms[max(0, k - 1):k + 2]                    # best mark and its nearest neighbours
    ds = []
    for m in xs:
        t = tpls[best_at[m][1]]
        half = len(t) // 2
        ds.append(channel_lag(win[1], t[half:]) - channel_lag(win[0], t[:half]))
    pos = best
    if len(xs) >= 2:
        b, a = np.polyfit(xs, ds, 1)
        if b > 0:
            pos = float(np.clip(-a / b, xs[0], xs[-1]) if len(xs) == 3 else
                        np.clip(-a / b, best - MARK_STEP_MM, best + MARK_STEP_MM))
    return best, best_at[best][0], pos


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("build", "test"):
        sys.exit(__doc__)
    if sys.argv[1] == "build":
        wins, marks, _ = calibration_set(sys.argv[3:])
        write_templates(sys.argv[2], wins, marks)
    else:
        wins, marks, strength = calibration_set(sys.argv[2:])
        tpls = [template_of(w) for w in wins]
        # Only taps the app would show (best score >= MIN_SCORE) count towards position error
        # 1. leave one tap out
        res = [locate(w, tpls, marks, exclude={i}) for i, w in enumerate(wins)]
        shown = np.array([r[1] >= MIN_SCORE for r in res])
        e = np.array([r[2] for r in res]) - marks
        print(f"leave one tap out: shown {shown.sum()}/{len(res)}; interpolated error RMS "
              f"{np.sqrt(np.mean(e[shown] ** 2)):.1f} mm, within ±12.5 mm {np.sum(np.abs(e[shown]) <= 12.5)}/{shown.sum()}")
        for st in ("soft", "loud"):
            m = shown & (strength == st)
            print(f"  {st}: RMS {np.sqrt(np.mean(e[m] ** 2)):.1f} mm, within ±12.5 mm {np.sum(np.abs(e[m]) <= 12.5)}/{m.sum()}")
        # 2. leave one mark out (interior marks: the held-out mark has templates on both sides)
        rows = []
        for mk in sorted(set(marks))[1:-1]:
            held = set(np.flatnonzero(marks == mk))
            for i in held:
                b, sc, pos = locate(wins[i], tpls, marks, exclude=held)
                if sc >= MIN_SCORE:
                    rows.append((mk, pos))
        e = np.array([pos - mk for mk, pos in rows])
        print(f"leave one mark out: {len(rows)} shown; interpolated error RMS {np.sqrt(np.mean(e ** 2)):.1f} mm, "
              f"within ±12.5 mm {np.sum(np.abs(e) <= 12.5)}/{len(e)}, max {np.max(np.abs(e)):.0f} mm")
        for mk in sorted(set(r[0] for r in rows)):
            pe = [pos for m_, pos in rows if m_ == mk]
            print(f"   held-out {mk:3d} mm: {np.mean(pe):6.1f} ± {np.std(pe):4.1f} mm")
