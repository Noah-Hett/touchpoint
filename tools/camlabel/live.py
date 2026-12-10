#!/usr/bin/env python3
"""Live camera labelling: see the fingertip position and the tap accuracy as you tap.

    python3 tools/camlabel/live.py                      # iPhone (Continuity Camera) or webcam + its mic
    python3 tools/camlabel/live.py --list               # list cameras and microphones
    python3 tools/camlabel/live.py --source VIDEO.mp4   # replay a video (and its audio) instead of a camera

In the window:
  1. click the 4 reference points in the order shown (default: the 4 disc centres, +-125 mm),
  2. click 1-6 times on the green fingertip band, then press Enter (Enter alone keeps the preset colour),
  3. tap. Each tap (heard on the microphone) is placed on the board and compared with the nearest grid mark.

Guided round (default): the next grid point is ringed and named (A2, A3, ... F5; the disc corners are skipped).
Each tap is assigned to it and locked in; z undoes the last one. After the last point the round locks: further
taps are ignored until x starts a new round. Key presses never count as taps (clicks within 0.4 s are dropped).
--free scores taps against the nearest grid point instead.

Keys:  q quit | r redo reference points | c re-pick band colour | b apply current bias correction
       x new round (clear taps) | z undo last tap | s save setup now | +/- tap sensitivity | k mask out an area (click its corners, Enter) | u remove all masks
Every tap is appended to the log CSV (--log). `camlabel.py livelog LOG.csv WAV` later attaches these labels
to the piezo events of a recording made at the same time.
"""
import argparse
import collections
import csv
import queue
import sys
import threading
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import camlabel as cl  # noqa: E402

PASS_RMS, PASS_MAX = 5.0, 12.5


class OnsetStream:
    """Streaming click detector: first-difference high-pass, 1 ms block-max envelope, threshold
    max(median + k * robust sigma, k/2 * median) of the last 2 s of envelope, refractory period between onsets."""

    def __init__(self, rate, k=6.0, refractory=0.3, warmup=0.5, floor=1e-5):
        self.rate, self.k, self.refr, self.floor = rate, k, refractory, floor
        self.blk = max(1, int(rate / 1000))
        self.hist = collections.deque(maxlen=2000)
        self.prev = 0.0
        self.buf = np.zeros(0)
        self.last = -1e9
        self.n_blocks = 0
        self.warm = int(warmup * 1000)
        self.thr = np.inf
        self.peak = 0.0          # loudest envelope block since last read (for the level display)

    def feed(self, x, t_end):
        """x: mono samples ending at time t_end (s, any clock). Returns onset times on that clock."""
        x = np.asarray(x, float)
        d = np.diff(np.r_[self.prev, x])
        self.prev = x[-1] if len(x) else self.prev
        self.buf = np.r_[self.buf, d]
        nb = len(self.buf) // self.blk
        if nb == 0:
            return []
        env = np.abs(self.buf[:nb * self.blk]).reshape(nb, self.blk).max(axis=1)
        left = len(self.buf) - nb * self.blk
        self.buf = self.buf[nb * self.blk:]
        t0 = t_end - (nb * self.blk + left) / self.rate          # time of the first block's start
        out = []
        if len(self.hist) >= 50:
            h = np.fromiter(self.hist, float)
            med = np.median(h)
            # above the noise spread AND clearly above the typical background level (k/2 times), so random noise
            # peaks in a very steady background don't trigger
            self.thr = max(med + self.k * max(1.4826 * np.median(np.abs(h - med)), self.floor), 0.5 * self.k * med)
        self.peak = max(self.peak, float(env.max()))
        for i, e in enumerate(env):
            self.n_blocks += 1
            t = t0 + i * self.blk / self.rate
            if self.n_blocks > self.warm and e > self.thr and t - self.last > self.refr:
                out.append(t)
                self.last = t
            if t - self.last > 0.05:      # keep clicks out of the noise estimate
                self.hist.append(e)
        return out


class Labeller:
    """Matches heard taps to the frame where the band is lowest (finger on the board) and keeps scores.

    Guided rounds (targets given): each accepted tap is assigned to the next target point and locked in;
    `undo()` removes the last one; once every target has a tap the round is complete and further taps are
    ignored until `reset()`. Key presses call `mute()`, so keyboard clicks never count as taps."""

    # the camera's frames arrive ~90-145 ms after the sound of the same tap (first real use, 7 Dec), so the search
    # window reaches 0.3 s past the click
    def __init__(self, setup, grid, before=0.25, after=0.30, min_dip_px=4.0, targets=None, names=None,
                 mute_s=0.4, max_off_mm=25.0):
        self.st, self.grid, self.min_dip_px = setup, grid, min_dip_px
        self.before, self.after = before, after
        self.frames = collections.deque(maxlen=600)   # (t, xy_mm or None, v_px)
        self.pending = collections.deque()
        self.taps = []
        self.targets = None if targets is None else np.asarray(targets, float)
        self.names = names
        self.idx = 0
        self.mute_s = mute_s
        self.max_off_mm = max_off_mm    # half the grid spacing: further than this, the tap was meant for another point
        self.mutes = collections.deque(maxlen=20)

    @property
    def guided(self):
        return self.targets is not None

    @property
    def complete(self):
        return self.guided and self.idx >= len(self.targets)

    def next_target(self):
        if not self.guided or self.complete:
            return None, None
        return self.targets[self.idx], self.names[self.idx]

    def add_frame(self, t, frame):
        r = cl.tip_mm(frame, self.st)
        self.frames.append((t, None if r is None else r[0], None if r is None else r[2]))
        return r

    def _muted(self, t):
        return any(abs(t - m) <= self.mute_s for m in self.mutes)

    def mute(self, t_key):
        """A key was pressed at t_key: drop clicks within +-mute_s of it (the keyboard's own sound)."""
        self.mutes.append(t_key)
        self.pending = collections.deque(t for t in self.pending if not self._muted(t))

    def add_onset(self, t):
        if not self._muted(t):
            self.pending.append(t)

    def undo(self):
        """Withdraw the last assigned tap (guided) or the last tap. It stays in the log flagged 'undone' (with
        the point it was for in mark_x/mark_y), so retakes are visible; it is never scored."""
        for i in range(len(self.taps) - 1, -1, -1):
            tp = self.taps[i]
            if tp["flag"] in ("undone", "after_round"):
                continue
            if not self.guided or tp.get("point"):
                if self.guided:
                    self.idx -= 1
                    tp["undone_point"] = tp["point"]
                tp["point"], tp["flag"] = "", "undone"
                return {**tp, "point": tp.get("undone_point", "")}
        return None

    def reset(self):
        self.taps, self.idx = [], 0
        self.pending.clear()

    def process(self, now):
        """Resolve taps whose search window has passed. Returns the new taps."""
        new = []
        while self.pending and now > self.pending[0] + self.after:
            ta = self.pending.popleft()
            if self._muted(ta):
                continue
            win = [f for f in self.frames if ta - self.before <= f[0] <= ta + self.after]
            hit = [f for f in win if f[1] is not None]
            if not hit:
                tap = {"t": ta, "x_mm": np.nan, "y_mm": np.nan, "confidence": 0.0, "lag_ms": np.nan,
                       "dip_px": np.nan, "flag": "no_tip"}
            else:
                f = max(hit, key=lambda f: f[2])
                # a real tap: the band came down to this frame (finger lowered onto the board); a click with
                # the finger hovering or resting (a knock, speech, the other hand) shows no dip
                before = [h[2] for h in hit if h[0] < f[0]]
                dip = f[2] - min(before) if before else 0.0
                tap = {"t": ta, "x_mm": float(f[1][0]), "y_mm": float(f[1][1]),
                       "confidence": len(hit) / max(1, len(win)), "lag_ms": (f[0] - ta) * 1e3,
                       "dip_px": float(dip), "flag": "ok" if dip >= self.min_dip_px else "no_dip"}
            tap["point"] = ""
            if self.complete:
                tap["flag"] = "after_round"           # round finished: logged, never scored
            if self.guided and tap["flag"] == "ok":
                tgt, name = self.next_target()
                if np.hypot(tap["x_mm"] - tgt[0], tap["y_mm"] - tgt[1]) > self.max_off_mm:
                    tap["flag"] = "off_target"        # a re-tap of the last point, or the wrong point: not assigned
            if self.guided and tap["flag"] == "ok":
                tap.update(point=name, mark_x=float(tgt[0]), mark_y=float(tgt[1]),
                           err_mm=float(np.hypot(tap["x_mm"] - tgt[0], tap["y_mm"] - tgt[1])))
                self.idx += 1
            elif np.isfinite(tap["x_mm"]):
                d = np.linalg.norm(self.grid - [tap["x_mm"], tap["y_mm"]], axis=1)
                k = int(d.argmin())
                tap.update(mark_x=float(self.grid[k, 0]), mark_y=float(self.grid[k, 1]), err_mm=float(d[k]))
            else:
                tap.update(mark_x=np.nan, mark_y=np.nan, err_mm=np.nan)
            self.taps.append(tap)
            new.append(tap)
        return new

    def stats(self):
        lags = [t["lag_ms"] for t in self.taps if np.isfinite(t["lag_ms"])]
        if self.guided:
            a = [t for t in self.taps if t.get("point")]
            if len(a) < 2:
                return None
            sc = cl.score_assigned([[t["x_mm"], t["y_mm"]] for t in a], [[t["mark_x"], t["mark_y"]] for t in a])
            missed = sum(t["flag"] == "no_tip" for t in self.taps)
            sc["n_taps"] = len(a) + missed
        else:
            taps = [t for t in self.taps if t["flag"] not in ("no_dip", "after_round", "undone", "off_target")]
            rows = [{"flag": t["flag"], "confidence": t["confidence"], "x_mm": t["x_mm"], "y_mm": t["y_mm"]}
                    for t in taps]
            if len([r for r in rows if r["flag"] == "ok"]) < 2:
                return None
            sc = cl.score_labels(rows, self.grid)
            sc["n_taps"] = len(taps)
        sc["n_no_dip"] = sum(t["flag"] == "no_dip" for t in self.taps)
        sc["frac_labelled"] = sc["n_labelled"] / max(1, sc["n_taps"])
        sc["lag_ms"] = float(np.median(lags)) if lags else np.nan
        return sc


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------

class MicThread:
    """sounddevice input -> onset times on the time.monotonic() clock."""

    def __init__(self, device=None, rate=48000, k=6.0):
        import sounddevice as sd
        self.q = queue.Queue()
        self.det = OnsetStream(rate, k=k)
        self.level = 0.0

        def cb(indata, frames, tinfo, status):
            now = time.monotonic()
            x = indata[:, 0].copy()
            self.level = float(np.abs(x).max())
            for t in self.det.feed(x, now - self.stream.latency):
                self.q.put(t)

        self.stream = sd.InputStream(device=device, channels=1, samplerate=rate, blocksize=480, callback=cb)
        self.stream.start()

    def onsets(self):
        out = []
        while not self.q.empty():
            out.append(self.q.get())
        return out

    def close(self):
        self.stream.stop()
        self.stream.close()


class FileSource:
    """Replay a video file as if live: frames on the video clock, onsets from its audio track fed
    through the same streaming detector in 10 ms chunks. realtime=False runs as fast as possible."""

    def __init__(self, path, realtime=True):
        self.it = cl.iter_frames(path)
        a, rate, shift = cl.video_audio(path)
        self.a, self.rate, self.shift = a, rate, shift
        self.det = OnsetStream(rate)
        self.pos = 0
        self.realtime = realtime
        self.t0 = time.monotonic()
        self.t = 0.0

    def read(self):
        try:
            self.t, fr = next(self.it)
        except StopIteration:
            return None, None
        if self.realtime:
            dt = self.t - (time.monotonic() - self.t0)
            if dt > 0:
                time.sleep(dt)
        return self.t, fr

    def onsets(self):
        out = []
        end = int((self.t - self.shift) * self.rate)
        step = self.rate // 100
        while self.pos + step <= min(end, len(self.a)):
            chunk = self.a[self.pos:self.pos + step]
            self.pos += step
            out += [t + self.shift for t in self.det.feed(chunk, self.pos / self.rate)]
        return out


class CameraSource:
    """Grabs frames on its own thread, stamping each with time.monotonic() as it arrives, so processing time
    never delays capture: if the main loop falls behind, it gets the newest frame and older ones are dropped
    (counted in .dropped)."""

    STARTUP_S = 10.0   # Continuity Camera can fail its first reads or take seconds to send frame 1
    STALL_S = 5.0      # after that, give up only when no frame has arrived for this long

    def __init__(self, index, width=1920, height=1080, fps=30):
        import cv2
        self.cap = cv2.VideoCapture(index, cv2.CAP_AVFOUNDATION) if sys.platform == "darwin" else cv2.VideoCapture(index)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_FPS, fps)
        if not self.cap.isOpened():
            raise SystemExit(f"camera {index} didn't open (check System Settings > Privacy > Camera for this terminal)")
        self._start_thread()

    def _start_thread(self):
        self.cond = threading.Condition()
        self.latest, self.seq, self.taken, self.dropped, self.grabbed = None, 0, 0, 0, 0
        self.failed_reads, self.error = 0, None
        self.alive = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        """Failed reads are retried: before the first frame for up to STARTUP_S, afterwards until STALL_S pass
        with no frame. Only then does the source stop, with a message saying why."""
        t_last = time.monotonic()
        while self.alive:
            ok, fr = self.cap.read()
            t = time.monotonic()
            with self.cond:
                if ok and fr is not None:
                    self.latest = (t, fr)
                    self.seq += 1
                    self.grabbed += 1
                    t_last = t
                else:
                    self.failed_reads += 1
                    limit = self.STALL_S if self.grabbed else self.STARTUP_S
                    if t - t_last > limit:
                        self.error = (f"camera: no frame for {limit:.0f} s after {self.grabbed} frames "
                                      f"({self.failed_reads} failed reads); is the camera still connected and "
                                      f"not in use by another app?" if self.grabbed else
                                      f"camera: opened but sent no frame in {limit:.0f} s "
                                      f"({self.failed_reads} failed reads); unlock/wake the iPhone, or check "
                                      f"that no other app is using the camera")
                        print(self.error, file=sys.stderr)
                        self.alive = False
                self.cond.notify_all()
            if not ok:
                time.sleep(0.02)

    def read(self):
        """Newest frame not yet returned. Waits until one arrives or the grab thread gives up (it has its own
        startup and stall limits), then returns (None, None)."""
        with self.cond:
            self.cond.wait_for(lambda: self.seq > self.taken or not self.alive)
            if self.seq == self.taken:
                return (None, None)
            self.dropped += self.seq - self.taken - 1
            self.taken = self.seq
            return self.latest

    def close(self):
        self.alive = False
        self.thread.join(timeout=1.0)
        self.cap.release()


def run_headless(video, setup, grid, log=None):
    """Replay a file without a window (tests): returns the Labeller."""
    src = FileSource(video, realtime=False)
    lab = Labeller(setup, grid)
    while True:
        t, fr = src.read()
        if fr is None:
            break
        lab.add_frame(t, fr)
        for o in src.onsets():
            lab.add_onset(o)
        lab.process(t)
    lab.process(np.inf)
    if log:
        write_log(log, lab.taps, None)
    return lab


def write_log(path, taps, wall_offset):
    cols = ["t_wall", "t", "x_mm", "y_mm", "confidence", "flag", "point", "mark_x", "mark_y", "err_mm", "lag_ms",
            "dip_px"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for t in taps:
            w.writerow({"t_wall": round(t["t"] + (wall_offset or 0.0), 4),
                        **{k: (round(t[k], 4) if isinstance(t[k], float) else t.get(k, "")) for k in cols[1:]}})


# ---------------------------------------------------------------------------
# Interactive window
# ---------------------------------------------------------------------------

def draw_masks(out, st):
    """Shade masked-out areas dark blue."""
    import cv2
    if st is None or not st.exclude_px:
        return
    ov = out.copy()
    for poly in st.exclude_px:
        cv2.fillPoly(ov, [np.int32(poly)], (90, 30, 0))
    cv2.addWeighted(ov, 0.5, out, 0.5, 0, dst=out)


def list_devices():
    import cv2
    print("Cameras (OpenCV index); a snapshot of each is saved to /tmp/camlabel-camN.png:")
    for i in range(5):
        cap = cv2.VideoCapture(i, cv2.CAP_AVFOUNDATION) if sys.platform == "darwin" else cv2.VideoCapture(i)
        if not cap.isOpened():
            break
        fr, t0 = None, time.monotonic()
        while time.monotonic() - t0 < 3.0:          # Continuity Camera can take a second or two to deliver frames
            ok, f = cap.read()
            if ok and f is not None and f.mean() > 2:
                fr = f
                break
            time.sleep(0.05)
        if fr is not None:
            cv2.imwrite(f"/tmp/camlabel-cam{i}.png", fr)
            print(f"  {i}: {fr.shape[1]}x{fr.shape[0]}  (/tmp/camlabel-cam{i}.png)")
        else:
            print(f"  {i}: opens, no frame within 3 s")
        cap.release()
    try:
        import sounddevice as sd
        print("Microphones:")
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0:
                print(f"  {i}: {d['name']}")
    except ImportError:
        print("sounddevice not installed: pip3 install sounddevice")


def pick_mic():
    """System default input. The iPhone's Continuity microphone delivered only silence in the first real test
    (7 Dec), so it is not chosen automatically; pass --mic N to use it."""
    return None


def mictest(args, secs=10.0):
    """Print the microphone's level twice a second and every detected click, for secs seconds."""
    import sounddevice as sd
    dev = args.mic if args.mic is not None else pick_mic()
    name = sd.query_devices(dev if dev is not None else sd.default.device[0])["name"]
    print(f"microphone: {name}. Tap the board for {secs:.0f} s...")
    m = MicThread(dev, k=args.sensitivity)
    t0 = time.monotonic()
    n = 0
    peak = 0.0
    while time.monotonic() - t0 < secs:
        time.sleep(0.5)
        peak = max(peak, m.level)
        on = m.onsets()
        n += len(on)
        pk, m.det.peak = m.det.peak, 0.0
        print(f"  t {time.monotonic() - t0:4.1f} s  click strength {pk:.5f}  threshold {m.det.thr:.5f}  "
              f"({pk / max(m.det.thr, 1e-12):4.1f}x)  taps heard {len(on)}")
    m.close()
    if peak == 0.0:
        print("ONLY SILENCE: macOS is not giving this app the microphone. System Settings > Privacy & Security >"
              " Microphone: switch on the app you ran this from (Terminal or Claude), then quit and reopen it.")
    else:
        print(f"{n} taps heard; loudest level {peak:.4f}")
    return 0


def preview(args):
    """Feed only, for positioning: thirds guide, band mask overlay (m), saved setup overlay if present."""
    import cv2
    src = CameraSource(args.camera, fps=args.fps) if not args.source else FileSource(args.source)
    st = cl.Setup.load(args.setup) if Path(args.setup).exists() else None
    lo, hi = cl.COLOUR_PRESETS[args.colour]
    rng = {"lo": list(st.hsv_lo) if st else list(lo), "hi": list(st.hsv_hi) if st else list(hi), "clicks": []}
    show_mask = False
    win = "camlabel preview  (click band = pick colour, m = mask, p = snapshot, q = quit)"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cur = {"fr": None}

    def on_mouse(ev, u, v, flags, _):
        if ev == cv2.EVENT_LBUTTONDOWN and cur["fr"] is not None:
            rng["clicks"].append((u, v))
            a, b = cl.hsv_range_from_samples(cur["fr"], rng["clicks"])
            rng["lo"], rng["hi"] = list(a), list(b)
            print(f"band colour from {len(rng['clicks'])} clicks: HSV {rng['lo']}..{rng['hi']}  (right-click resets)")
        if ev == cv2.EVENT_RBUTTONDOWN:
            rng["clicks"] = []
            rng["lo"], rng["hi"] = list(lo), list(hi)
            print(f"reset to preset {args.colour}: HSV {rng['lo']}..{rng['hi']}")
    cv2.setMouseCallback(win, on_mouse)
    while True:
        t, fr = src.read()
        if fr is None:
            break
        cur["fr"] = fr
        out = fr.copy()
        h, w = out.shape[:2]
        for k in (1, 2):
            cv2.line(out, (w * k // 3, 0), (w * k // 3, h), (200, 200, 200), 1)
            cv2.line(out, (0, h * k // 3), (w, h * k // 3), (200, 200, 200), 1)
        if show_mask:
            hsv = cv2.cvtColor(fr, cv2.COLOR_BGR2HSV)
            m = cv2.inRange(hsv, np.array(rng["lo"]), np.array(rng["hi"]))
            out[m > 0] = (255, 0, 255)
            cv2.putText(out, f"mask: {100 * (m > 0).mean():.2f}% of pixels", (20, 80),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 0, 255), 2)
        if st:
            mm = cl.BOARD_HALF_MM
            cv2.polylines(out, [cl.mm_to_px(st.H, [(-mm, mm), (mm, mm), (mm, -mm), (-mm, -mm)]).astype(np.int32)],
                          True, (0, 0, 255), 2)
        cv2.putText(out, "Fit the 4 outer grid marks in view. Click the band to pick its colour, m = show it", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        cv2.imshow(win, out)
        k = cv2.waitKey(1) & 0xFF
        if k == ord("m"):
            show_mask = not show_mask
        elif k == ord("p"):
            cv2.imwrite("/tmp/camlabel-preview.png", fr)
            cv2.imwrite("/tmp/camlabel-preview-overlay.png", out)
            print("saved /tmp/camlabel-preview.png and -overlay.png")
        elif k == ord("q"):
            break
    cv2.destroyAllWindows()
    return 0


def main():
    import cv2
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=0, help="camera index (see --list)")
    ap.add_argument("--fps", type=float, default=30, help="frame rate to ask the camera for (it may deliver less)")
    ap.add_argument("--mic", type=int, help="microphone index (default: the system default input, e.g. the MacBook microphone)")
    ap.add_argument("--source", help="replay this video file instead of a camera")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--mictest", action="store_true", help="print microphone levels and detected taps for 10 s")
    ap.add_argument("--sensitivity", type=float, default=6.0,
                    help="tap threshold in noise units (lower = more sensitive; +/- keys change it live)")
    ap.add_argument("--preview", action="store_true", help="just show the feed to position the phone (m = band mask)")
    ap.add_argument("--setup", default="live.camsetup.json", help="setup JSON to load/save")
    ap.add_argument("--ref", default="discs", choices=sorted(cl.REFS),
                    help="click the 4 disc centres (default), the board corners, or the +-100 mm marks")
    ap.add_argument("--grid", default=cl.DEFAULT_GRID, help="grid scored against (default 6x6:50, the main grid)")
    ap.add_argument("--colour", default="green", choices=sorted(cl.COLOUR_PRESETS))
    ap.add_argument("--points", help="guided round over these grid points only, e.g. B2,B5,C3,D4,E2,E5")
    ap.add_argument("--repeat", type=int, default=1, help="taps per point in a guided round (default 1)")
    ap.add_argument("--free", action="store_true",
                    help="free tapping: score each tap against the nearest grid point (default: guided round)")
    ap.add_argument("--log", default=f"live-taps-{time.strftime('%Y%m%d-%H%M%S')}.csv")
    args = ap.parse_args()
    if args.list:
        list_devices()
        return 0

    if args.mictest:
        return mictest(args)
    if args.preview:
        return preview(args)
    grid = cl.parse_grid(args.grid)
    ref_mm, ref_names = cl.REFS[args.ref]
    src = FileSource(args.source) if args.source else CameraSource(args.camera, fps=args.fps)
    mic = None
    if not args.source:
        mic = MicThread(args.mic if args.mic is not None else pick_mic(), k=args.sensitivity)
    wall_offset = time.time() - time.monotonic() if not args.source else 0.0

    st = None
    if Path(args.setup).exists():
        st = cl.Setup.load(args.setup)
        print(f"loaded {args.setup} (press r to redo the reference points)")
    state = {"mode": "run" if st else "ref", "pts": [], "col": [], "poly": [], "frame": None}

    def on_mouse(ev, u, v, flags, _):
        if ev == cv2.EVENT_LBUTTONDOWN:
            if state["mode"] == "ref":
                state["pts"].append((u, v))
            elif state["mode"] == "colour":
                state["col"].append((u, v))
            elif state["mode"] == "mask":
                state["poly"].append((u, v))
        if ev == cv2.EVENT_RBUTTONDOWN and state["mode"] == "ref" and state["pts"]:
            state["pts"].pop()
        if ev == cv2.EVENT_RBUTTONDOWN and state["mode"] == "mask" and state["poly"]:
            state["poly"].pop()

    win = "camlabel live"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.setMouseCallback(win, on_mouse)
    if args.free:
        targets, tnames = None, None
    else:
        targets, tnames = cl.guided_targets(grid, cl.REFS["discs"][0])
        if args.points:
            want = [p.strip().upper() for p in args.points.split(",") if p.strip()]
            allp = dict(zip(cl.grid_point_names(grid), grid))
            bad = [p for p in want if p not in allp]
            if bad:
                ap.error(f"unknown grid points {bad} (rows A-F, columns 1-6)")
            tnames = [p for p in want for _ in range(args.repeat)]
            targets = np.array([allp[p] for p in tnames])
        print(f"guided round: {len(targets)} points, " + " ".join(tnames))
    make_lab = lambda s_: Labeller(s_, grid, targets=targets, names=tnames)  # noqa: E731
    lab = make_lab(st) if st else None
    font = cv2.FONT_HERSHEY_SIMPLEX
    last_log_n = 0
    fps_t = collections.deque(maxlen=30)

    while True:
        t, fr = src.read()
        if fr is None:
            break
        fps_t.append(t)
        state["frame"] = fr
        onsets = mic.onsets() if mic else src.onsets()
        out = fr.copy()
        key = cv2.waitKey(1) & 0xFF
        if key != 255 and lab is not None:
            lab.mute(time.monotonic() if mic else t)   # the keyboard's own click is not a tap

        if state["mode"] == "ref":
            n = len(state["pts"])
            for i, p in enumerate(state["pts"]):
                cv2.circle(out, p, 6, (0, 0, 255), 2)
                cv2.putText(out, str(i + 1), (p[0] + 8, p[1] - 8), font, 0.8, (0, 0, 255), 2)
            msg = f"Click {ref_names[n]}  (right-click undoes)" if n < 4 else "Press Enter to accept, right-click to undo"
            cv2.putText(out, msg, (20, 40), font, 1.0, (0, 0, 255), 3)
            if n == 4 and key in (13, 10):
                st = cl.Setup(state["pts"], ref_mm, colour=args.colour)
                state["mode"], state["col"] = "colour", []
        elif state["mode"] == "colour":
            for p in state["col"]:
                cv2.circle(out, p, 5, (255, 0, 255), 2)
            cv2.putText(out, f"Click the green band 1-6 times, then Enter ({len(state['col'])} clicks; Enter alone = preset)",
                        (20, 40), font, 0.8, (255, 0, 255), 2)
            if key in (13, 10):
                if state["col"]:
                    lo, hi = cl.hsv_range_from_samples(fr, state["col"])
                    st.hsv_lo, st.hsv_hi = list(map(int, lo)), list(map(int, hi))
                st.save(args.setup)
                print(f"saved {args.setup}: HSV {st.hsv_lo}..{st.hsv_hi}")
                lab = make_lab(st) if lab is None else lab
                lab.st = st
                state["mode"] = "run"
        elif state["mode"] == "mask":
            draw_masks(out, st)
            if state["poly"]:
                cv2.polylines(out, [np.int32(state["poly"])], False, (255, 255, 0), 2)
            cv2.putText(out, f"Mask: click around the area to ignore ({len(state['poly'])} points), Enter = done, "
                             "Esc = cancel, right-click undoes", (20, 40), font, 0.8, (255, 255, 0), 2)
            if key in (13, 10):
                if len(state["poly"]) >= 3:
                    st.add_exclusion(state["poly"])
                    st.save(args.setup)
                    print(f"masked area added ({len(st.exclude_px)} in total), saved {args.setup}")
                state["mode"], state["poly"] = "run", []
            elif key == 27:
                state["mode"], state["poly"] = "run", []
        else:
            r = lab.add_frame(t, fr)
            draw_masks(out, st)
            for o in onsets:
                lab.add_onset(o)
            new = lab.process(t)
            m = cl.BOARD_HALF_MM
            cv2.polylines(out, [cl.mm_to_px(st.H, [(-m, m), (m, m), (m, -m), (-m, -m)]).astype(np.int32)], True,
                          (0, 0, 255), 2)
            for g in grid:
                u, v = cl.mm_to_px(st.H, [g])[0]
                cv2.drawMarker(out, (int(u), int(v)), (0, 255, 255), cv2.MARKER_CROSS, 16, 2)
            tgt, tname = lab.next_target()
            if tgt is not None:
                u, v = cl.mm_to_px(st.H, [tgt])[0]
                cv2.circle(out, (int(u), int(v)), 22, (255, 255, 0), 3)
                cv2.putText(out, tname, (int(u) + 26, int(v) + 8), font, 1.0, (255, 255, 0), 3)
            for tp in lab.taps[-40:]:
                if tp["flag"] in ("after_round", "undone"):
                    continue
                if np.isfinite(tp["x_mm"]):
                    u, v = cl.mm_to_px(st.H, [(tp["x_mm"], tp["y_mm"])])[0]
                    e = tp["err_mm"]
                    c = (0, 200, 0) if e <= PASS_RMS else (0, 200, 255) if e <= PASS_MAX else (0, 0, 255)
                    c = (150, 150, 150) if tp["flag"] in ("no_dip", "off_target") else c
                    cv2.circle(out, (int(u), int(v)), 6, c, -1)
            y = 40
            if r is not None:
                (x_mm, y_mm), area, vpx = r
                u, v = cl.mm_to_px(st.H, [(x_mm, y_mm)])[0]
                cv2.circle(out, (int(u), int(v)), 12, (255, 0, 255), 2)
                d = np.linalg.norm(grid - [x_mm, y_mm], axis=1)
                k = int(d.argmin())
                txt = f"tip x {x_mm:+6.1f}  y {y_mm:+6.1f} mm   nearest mark ({grid[k, 0]:+.0f},{grid[k, 1]:+.0f}) {d[k]:.1f} mm"
            else:
                txt = "tip: band not found"
            cv2.putText(out, txt, (20, y), font, 0.8, (255, 255, 255), 2)
            if lab.guided:
                y += 34
                if lab.complete:
                    gmsg = (f"ROUND COMPLETE ({len(lab.targets)} points, locked). b = apply offset, x = new round, "
                            "z = undo last")
                else:
                    gmsg = f"Next: {tname}   ({lab.idx}/{len(lab.targets)} done)   z = undo last tap"
                cv2.putText(out, gmsg, (20, y), font, 0.8, (255, 255, 0), 2)
            sc = lab.stats()
            if sc:
                y += 34
                rms = sc.get("rms_corrected_mm", np.nan)
                ok = (np.isfinite(rms) and rms <= PASS_RMS and sc.get("max_corrected_mm", 99) <= PASS_MAX
                      and sc["frac_labelled"] >= 0.95)
                cv2.putText(out, f"taps {sc['n_taps']} (+{sc['n_no_dip']} no-dip)  labelled {100 * sc['frac_labelled']:.0f}%  bias "
                                 f"{sc['bias_mm'][0]:+.1f},{sc['bias_mm'][1]:+.1f} mm  raw RMS {sc['rms_raw_mm']:.1f}  "
                                 f"corrected RMS {rms:.1f} max {sc.get('max_corrected_mm', np.nan):.1f}  "
                                 f"lag {sc['lag_ms']:.0f} ms", (20, y), font, 0.7, (255, 255, 255), 2)
                y += 34
                cv2.putText(out, ("PASS" if ok else "not passing yet") + f" (RMS <= {PASS_RMS:g}, max <= {PASS_MAX:g} mm, "
                            ">= 95% labelled)", (20, y), font, 0.7, (0, 220, 0) if ok else (0, 160, 255), 2)
            for tp in new:
                if not np.isfinite(tp["x_mm"]):     # clicks with no finger in view (talking, typing): not printed
                    continue
                print(f"tap {tp.get('point') or '--':>3}  x {tp['x_mm']:+6.1f}  y {tp['y_mm']:+6.1f}  err {tp['err_mm']:5.1f} mm  "
                      f"conf {tp['confidence']:.2f}  lag {tp['lag_ms']:+.0f} ms  dip {tp['dip_px']:.0f} px  {tp['flag']}")
            if len(lab.taps) != last_log_n:
                write_log(args.log, lab.taps, wall_offset)
                last_log_n = len(lab.taps)
            if key == ord("r"):
                state["mode"], state["pts"] = "ref", []
            elif key == ord("c"):
                state["mode"], state["col"] = "colour", []
            elif key == ord("b") and sc:
                st.bias_mm = [st.bias_mm[0] - sc["bias_mm"][0], st.bias_mm[1] - sc["bias_mm"][1]]
                st.save(args.setup)
                print(f"bias correction now {st.bias_mm} (saved); press x to clear old taps")
            elif key == ord("x"):
                if lab.taps:                       # keep the finished round's log; the new round gets its own file
                    write_log(args.log, lab.taps, wall_offset)
                    stem = Path(args.log).stem.split("-r")[0]
                    n_round = getattr(lab, "n_round", 1) + 1
                    lab.n_round = n_round
                    args.log = str(Path(args.log).with_name(f"{stem}-r{n_round}.csv"))
                lab.reset()
                last_log_n = 0
                print(f"taps cleared: new round, logging to {args.log}")
            elif key == ord("z"):
                u_ = lab.undo()
                if u_:
                    print(f"undone: {u_.get('point') or 'last tap'}")
            elif key == ord("s"):
                st.save(args.setup)
            elif key in (ord("+"), ord("=")) and mic:
                mic.det.k = max(2.0, mic.det.k / 1.25)
                print(f"tap threshold {mic.det.k:.1f} x noise (more sensitive)")
            elif key in (ord("-"), ord("_")) and mic:
                mic.det.k = mic.det.k * 1.25
                print(f"tap threshold {mic.det.k:.1f} x noise (less sensitive)")
            elif key == ord("k"):
                state["mode"], state["poly"] = "mask", []
            elif key == ord("u"):
                st.clear_exclusions()
                st.save(args.setup)
                print("all masked areas removed")
        if mic:
            cv2.putText(out, f"mic threshold {mic.det.k:.1f}x noise (+/-)", (out.shape[1] - 420, out.shape[0] - 30),
                        font, 0.7, (0, 255, 0), 2)
            lv = min(1.0, mic.level * 5)
            cv2.rectangle(out, (out.shape[1] - 40, out.shape[0] - 20 - int(200 * lv)), (out.shape[1] - 20, out.shape[0] - 20),
                          (0, 255, 0), -1)
        if len(fps_t) > 1:
            drop = f"  ({src.dropped} dropped)" if getattr(src, "dropped", 0) else ""
            cv2.putText(out, f"{(len(fps_t) - 1) / (fps_t[-1] - fps_t[0] + 1e-9):.0f} fps{drop}",
                        (out.shape[1] - 140 - 14 * len(drop), 40), font, 0.8, (255, 255, 255), 2)
        cv2.imshow(win, out)
        if key == ord("q"):
            break

    if mic:
        mic.close()
    if hasattr(src, "close"):
        src.close()
        print(f"camera: {src.grabbed} frames grabbed, {src.dropped} dropped by the processing loop")
    cv2.destroyAllWindows()
    if lab and lab.taps:
        write_log(args.log, lab.taps, wall_offset)
        print(f"wrote {args.log} ({len(lab.taps)} taps)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
