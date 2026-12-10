#!/usr/bin/env python3
"""Tests for camlabel on synthetic data with known homography, offset, drift and fingertip path.

    python3 -m unittest tools/camlabel/test_camlabel.py -v      (needs opencv-python and ffmpeg)

Pass criteria (stated before running):
  sync      offset within 10 ms (the piezo peak lags the contact by ~5 ms), drift within 20 ppm, residual RMS < 5 ms
  flags     every real tap 'ok'; the silent burst 'no_video_tap'; the extra click unmatched
  taps      bias-corrected RMS < 2 mm, raw RMS < 6 mm, validate PASS
  swipes    frame times within 10 ms of truth on the WAV clock; in-contact path RMS < 1.5 mm after removing
            the mean offset; >= 90% of swipe frames in contact
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import camlabel as cl  # noqa: E402
import live  # noqa: E402
import synth  # noqa: E402

HAVE_VIDEO = shutil.which("ffmpeg") is not None
try:
    import cv2  # noqa: F401
except ImportError:
    HAVE_VIDEO = False


class TestSync(unittest.TestCase):
    def test_offset_drift_outliers(self):
        rng = np.random.default_rng(0)
        tv = np.cumsum(rng.uniform(0.5, 0.9, 60))
        tp = 3.21 + (1 + 80e-6) * tv + rng.normal(0, 0.002, 60)
        tp = np.r_[tp[5:], 1.0, 20.05]            # 5 taps missed by the piezo, 2 piezo-only events
        tv = np.r_[tv, 15.333, 30.777]            # 2 extra clicks (speech, a knock)
        s = cl.fit_sync(tp, tv)
        self.assertAlmostEqual(s["offset"], 3.21, delta=0.005)
        self.assertAlmostEqual(s["drift_ppm"], 80, delta=40)
        self.assertEqual(s["n_matched"], 55)
        self.assertLess(s["resid_rms_ms"], 3)
        self.assertFalse(s["ambiguous"])

    def test_regular_rhythm_is_flagged(self):
        tv = np.arange(40) * 0.6                  # metronome tapping: shifting by one beat fits nearly as well
        tp = 1.0 + tv[3:]
        self.assertTrue(cl.fit_sync(tp, tv)["ambiguous"])


class TestEvents(unittest.TestCase):
    def test_picker_merges_within_window(self):
        rate = 1000
        env = np.zeros(5000)
        env[[1000, 1100, 3000]] = [50, 80, 30]    # 1.0 and 1.1 s are within 0.25 s: one event, at the bigger
        ev = cl.peak_events(env, rate, 20)
        self.assertEqual([round(t, 3) for t, _ in ev], [1.1, 3.0])

    def test_audio_onset_timing(self):
        rate = 48000
        rng = np.random.default_rng(2)
        a = rng.normal(0, 0.002, rate * 5)
        ts = [0.7, 1.9, 3.33]
        for t in ts:
            c = synth.click(rate, rng)
            a[int(t * rate):int(t * rate) + len(c)] += c
        on = [t for t, _ in cl.audio_onsets(a, rate)]
        self.assertEqual(len(on), 3)
        self.assertLess(np.max(np.abs(np.array(on) - ts)), 0.002)


class TestGeometry(unittest.TestCase):
    @unittest.skipUnless(HAVE_VIDEO, "needs opencv")
    def test_homography_roundtrip(self):
        st = cl.Setup(synth.CORNERS_PX.tolist())
        Hm = synth.true_homography()
        for xy in [(0, 0), (-100, 50), (100, -100), (37, 81)]:
            px = synth.project(Hm, xy)
            np.testing.assert_allclose(cl.px_to_mm(st.H, [px])[0], xy, atol=1e-6)

    @unittest.skipUnless(HAVE_VIDEO, "needs opencv")
    def test_colour_from_clicks(self):
        img = np.full((100, 100, 3), (95, 140, 175), np.uint8)
        img[40:60, 40:60] = (40, 200, 60)
        lo, hi = cl.hsv_range_from_samples(img, [(50, 50), (45, 55)])
        st = cl.Setup([(0, 0), (100, 0), (100, 100), (0, 100)], hsv_lo=lo, hsv_hi=hi)   # image = the board
        st._roi = np.full((100, 100), 255, np.uint8)
        (u, v), area, _ = cl.find_tip(img, st) + (None,)
        self.assertEqual(area, 400)
        self.assertGreater(v, 54)                 # 'bottom' mode: lower edge of the band

    @unittest.skipUnless(HAVE_VIDEO, "needs opencv")
    def test_off_board_blob_and_mask_ignored(self):
        """A bigger yellow object beyond the board edge (the wires) must not beat the fingertip band, and a
        masked-out area on the board is never detected."""
        import cv2
        img = np.full((540, 960, 3), (95, 140, 175), np.uint8)
        st = cl.Setup(synth.CORNERS_PX.tolist(), colour="yellow")
        Hm = synth.true_homography()
        band = synth.project(Hm, (20, -40))
        wire = synth.project(Hm, (0, 200))          # 40 mm past the top edge, inside the ROI's upper strip
        yellow = (0, 220, 230)
        cv2.rectangle(img, (int(band[0]) - 6, int(band[1]) - 8), (int(band[0]) + 6, int(band[1])), yellow, -1)
        cv2.line(img, (int(wire[0]) - 80, int(wire[1])), (int(wire[0]) + 80, int(wire[1])), yellow, 6)
        xy = cl.tip_mm(img, st)[0]
        self.assertLess(np.linalg.norm(xy - [20, -40]), 5)
        onb = synth.project(Hm, (-80, 60))           # a wire lying on the board, bigger than the band
        cv2.line(img, (int(onb[0]) - 60, int(onb[1])), (int(onb[0]) + 60, int(onb[1])), yellow, 6)
        self.assertGreater(np.linalg.norm(cl.tip_mm(img, st)[0] - [20, -40]), 20)   # wire wins without a mask
        u, v = onb
        st.add_exclusion([(u - 70, v - 10), (u + 70, v - 10), (u + 70, v + 10), (u - 70, v + 10)])
        self.assertLess(np.linalg.norm(cl.tip_mm(img, st)[0] - [20, -40]), 5)
        st2 = cl.Setup(**st.to_json())               # masks survive save/load
        self.assertEqual(len(st2.exclude_px), 1)

    def test_score_fold_on_even_grid(self):
        g = cl.parse_grid("6x6:50")                 # half-integer positions (+-25, 75, 125 mm)
        rows = [{"flag": "ok", "confidence": 1.0, "x_mm": x - 4 + 0.5 * np.cos(i), "y_mm": y + 1}
                for i, (x, y) in enumerate(g)]
        sc = cl.score_labels(rows, g)
        self.assertLess(sc["rms_corrected_mm"], 0.6)
        self.assertGreater(sc["rms_raw_mm"], 3.9)

    def test_score_fold_removes_constant_bias(self):
        g = cl.parse_grid("5x5:50")
        rows = [{"flag": "ok", "confidence": 1.0, "x_mm": x + 3 + 0.5 * np.sin(i), "y_mm": y - 4}
                for i, (x, y) in enumerate(g)]
        rows.append({"flag": "no_video_tap", "confidence": 0.0, "x_mm": 0, "y_mm": 0})
        sc = cl.score_labels(rows, g)
        self.assertAlmostEqual(sc["bias_mm"][1], -4, places=6)
        self.assertGreater(sc["rms_raw_mm"], 4.5)
        self.assertLess(sc["rms_corrected_mm"], 0.6)
        self.assertEqual(sc["n_heard"], 25)


@unittest.skipUnless(HAVE_VIDEO, "needs opencv and ffmpeg")
class TestEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="camlabel-"))
        cls.burst_wav = 2.47 + 4.0
        cls.truth = synth.make(cls.tmp / "taps", extra_click_at=3.0, burst_at=cls.burst_wav)
        cls.st = cl.Setup(cls.truth["corners_px"])
        cls.rows, cls.sync = cl.label_taps(cls.tmp / "taps" / "video.mp4", cls.tmp / "taps" / "piezo.wav", cls.st)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _truth_for(self, t):
        T = np.array([q["t_wav_contact"] for q in self.truth["taps"]])
        k = int(np.argmin(np.abs(T - t)))
        return self.truth["taps"][k], abs(T[k] - t)

    def test_sync(self):
        s = self.sync
        self.assertAlmostEqual(s["offset"], self.truth["offset"], delta=0.010)
        self.assertAlmostEqual(s["drift_ppm"], self.truth["drift_ppm"], delta=20)
        self.assertLess(s["resid_rms_ms"], 5)
        self.assertFalse(s["ambiguous"])
        self.assertEqual(s["n_video"], len(self.truth["taps"]) + 1)   # + the extra click

    def test_flags(self):
        for r in self.rows:
            g, dt = self._truth_for(r["t"])
            if abs(r["t"] - self.burst_wav) < 0.5:
                self.assertTrue(r["flag"].startswith("no_video_tap"), r)
            else:
                self.assertLess(dt, 0.02)
                self.assertEqual(r["flag"], "ok", r)
        self.assertEqual(len(self.rows), len(self.truth["taps"]) + 1)

    def test_positions(self):
        E = []
        for r in self.rows:
            if r["flag"] == "ok":
                g, _ = self._truth_for(r["t"])
                E.append([r["x_mm"] - g["x_mm"], r["y_mm"] - g["y_mm"]])
        E = np.array(E)
        self.assertLess(np.sqrt(np.mean(np.sum(E ** 2, 1))), 6.0)
        Ec = E - E.mean(axis=0)
        self.assertLess(np.sqrt(np.mean(np.sum(Ec ** 2, 1))), 2.0)

    def test_validate_cli(self):
        out = self.tmp / "labels.csv"
        cl.write_csv(self.rows, out)
        self.assertEqual(cl.main(["validate", str(out), "--grid", "3x3:100"]), 0)

    def test_swipe(self):
        tr = synth.make(self.tmp / "swipe", swipe=True)
        rows, sync, iv = cl.label_swipes(self.tmp / "swipe" / "video.mp4", self.tmp / "swipe" / "piezo.wav", self.st)
        s0, s1 = tr["swipe_wav"]
        T = np.array([q["t_wav"] for q in tr["path"]])
        X = np.array([[q["x_mm"], q["y_mm"]] for q in tr["path"]])
        E, inside = [], []
        for r in rows:
            if s0 + 0.05 < r["t"] < s1 - 0.05:
                inside.append(r["in_contact"])
                k = int(np.argmin(np.abs(T - r["t"])))
                self.assertLess(abs(T[k] - r["t"]), 0.010)  # on the WAV clock; ~5 ms late: sync uses the piezo peak, not contact
                E.append([r["x_mm"] - X[k, 0], r["y_mm"] - X[k, 1]])
        E = np.array(E)
        self.assertGreater(len(E), 0.9 * len(T) - 6)
        self.assertGreaterEqual(np.mean(inside), 0.9)
        Ec = E - E.mean(axis=0)
        self.assertLess(np.sqrt(np.mean(np.sum(Ec ** 2, 1))), 1.5)


class TestLiveOnsets(unittest.TestCase):
    def test_cli_entry_points_exist(self):
        for name in ("main", "mictest", "preview", "list_devices", "run_headless"):
            self.assertTrue(callable(getattr(live, name, None)), name)

    def test_streaming_detector_matches_clicks(self):
        rate = 48000
        rng = np.random.default_rng(3)
        a = rng.normal(0, 0.002, rate * 4)
        ts = [1.0, 1.5, 2.71]
        for t in ts:
            c = synth.click(rate, rng)
            a[int(t * rate):int(t * rate) + len(c)] += c
        det = live.OnsetStream(rate)
        on = []
        for i in range(0, len(a), 480):              # 10 ms chunks, as from the microphone
            on += det.feed(a[i:i + 480], (i + len(a[i:i + 480])) / rate)
        self.assertEqual(len(on), 3)
        self.assertLess(np.max(np.abs(np.array(on) - ts)), 0.002)


@unittest.skipUnless(HAVE_VIDEO, "needs opencv and ffmpeg")
class TestGuided(unittest.TestCase):
    """Guided round: taps locked to named points, key clicks muted, undo, round locks at the end."""

    def setUp(self):
        self.grid = cl.parse_grid("6x6:50")
        self.T, self.names = cl.guided_targets(self.grid, cl.REFS["discs"][0])
        self.lab = live.Labeller(None, self.grid, targets=self.T, names=self.names)

    def tap(self, t, xy, dip=10.0):
        """Fake a tap at time t: band high, then lowest (dip px lower) 0.12 s later at xy (board mm)."""
        lab = self.lab
        lab.frames.append((t - 0.1, (xy[0], xy[1] + 20), 100.0))
        lab.frames.append((t + 0.12, tuple(xy), 100.0 + dip))
        lab.add_onset(t)

    def test_targets(self):
        self.assertEqual(len(self.T), 32)
        self.assertEqual(self.names[:4], ["A2", "A3", "A4", "A5"])
        self.assertEqual(self.names[-1], "F5")
        np.testing.assert_allclose(self.T[0], [-75, 125])     # A2: top row, second from the left
        self.assertNotIn("A1", self.names)

    def test_round_locks_and_mutes_keys(self):
        lab, t = self.lab, 10.0
        for i, g in enumerate(self.T):
            self.tap(t, g + [3.0, -1.0])
            lab.process(t + 1.0)
            t += 1.0
        self.assertTrue(lab.complete)
        pts = [tp["point"] for tp in lab.taps if tp["point"]]
        self.assertEqual(pts, self.names)
        # a tap after the round is logged but never assigned or scored
        self.tap(t, (0.0, 0.0))
        lab.process(t + 1.0)
        self.assertEqual(lab.taps[-1]["flag"], "after_round")
        sc = lab.stats()
        np.testing.assert_allclose(sc["bias_mm"], [3.0, -1.0], atol=1e-9)
        self.assertEqual(sc["n_labelled"], 32)
        # key press: its click (0.05 s later) is dropped, also one heard just before it
        t += 2.0
        lab.reset()
        self.tap(t - 0.1, (0.0, 0.0))
        lab.mute(t)
        self.tap(t + 0.05, (0.0, 0.0))
        self.assertEqual(lab.process(t + 2.0), [])
        self.assertEqual(lab.idx, 0)

    def test_undo_and_no_dip(self):
        lab = self.lab
        self.tap(1.0, self.T[0])
        self.tap(2.0, self.T[1], dip=0.0)            # resting finger: no dip -> not assigned
        self.tap(3.0, self.T[1] + [15, 0])           # sloppy tap at A3 (15 mm off)
        lab.process(5.0)
        self.assertEqual([tp["point"] for tp in lab.taps], ["A2", "", "A3"])
        self.assertEqual(lab.undo()["point"], "A3")
        self.assertEqual(lab.next_target()[1], "A3")
        self.assertEqual(lab.taps[-1]["flag"], "undone")      # kept in the log, not scored
        self.assertEqual(lab.undo()["point"], "A2")
        self.assertEqual(lab.undo(), None)
        self.tap(5.5, self.T[0])
        lab.process(5.9)
        self.tap(6.0, self.T[1])
        lab.process(7.0)
        self.assertEqual(lab.taps[-1]["point"], "A3")
        self.assertAlmostEqual(lab.taps[-1]["err_mm"], 0.0)

    def test_far_tap_not_assigned(self):
        lab = self.lab
        self.tap(1.0, self.T[0])
        self.tap(2.0, self.T[0] + [2, 1])             # re-tap of A2 while the ring is on A3 (50 mm away)
        lab.process(4.0)
        self.assertEqual([tp["flag"] for tp in lab.taps], ["ok", "off_target"])
        self.assertEqual(lab.next_target()[1], "A3")

    def test_score_assigned_constant_bias(self):
        rng = np.random.default_rng(1)
        sc = cl.score_assigned(self.T + [4.0, -2.0] + rng.normal(0, 0.1, self.T.shape), self.T)
        self.assertGreater(sc["rms_raw_mm"], 4.0)
        self.assertLess(sc["rms_corrected_mm"], 0.3)


class TestCameraThread(unittest.TestCase):
    @staticmethod
    def make(cap, startup_s=10.0, stall_s=5.0):
        src = object.__new__(live.CameraSource)
        src.cap, src.STARTUP_S, src.STALL_S = cap, startup_s, stall_s
        src._start_thread()
        return src

    def test_slow_start_is_tolerated(self):
        """Continuity Camera: failed reads and ~0.5 s before the first frame must not end the run."""
        import time as _t
        t0 = _t.monotonic()

        class SlowCap:
            n = 0

            def read(self):
                _t.sleep(0.01)
                if _t.monotonic() - t0 < 0.5:
                    return False, None
                SlowCap.n += 1
                return (SlowCap.n <= 5), np.zeros((2, 2, 3), np.uint8)

            def release(self):
                pass

        src = self.make(SlowCap(), startup_s=2.0, stall_s=0.2)
        n = 0
        while src.read()[1] is not None:
            n += 1
        self.assertGreaterEqual(n, 1)
        self.assertEqual(src.grabbed, 5)
        self.assertGreater(src.failed_reads, 0)
        self.assertIn("no frame for", src.error)     # stops only after the stall limit, with a message

    def test_dead_camera_gives_up_with_message(self):
        import time as _t

        class DeadCap:
            def read(self):
                _t.sleep(0.01)
                return False, None

            def release(self):
                pass

        src = self.make(DeadCap(), startup_s=0.3)
        t0 = _t.monotonic()
        self.assertIsNone(src.read()[1])
        self.assertGreater(_t.monotonic() - t0, 0.25)
        self.assertIn("sent no frame", src.error)
        self.assertEqual(src.grabbed, 0)

    def test_slow_loop_drops_old_frames(self):
        import threading
        import time as _t

        class FakeCap:
            n = 0

            def read(self):
                _t.sleep(0.005)
                FakeCap.n += 1
                return (FakeCap.n <= 60), np.full((2, 2, 3), FakeCap.n, np.uint8)

            def release(self):
                pass

        src = self.make(FakeCap(), stall_s=0.2)
        got = []
        while True:
            t, fr = src.read()
            if fr is None:
                break
            got.append((t, int(fr[0, 0, 0])))
            _t.sleep(0.02)                         # processing slower than the camera
        ts, ids = zip(*got)
        self.assertTrue(all(b > a for a, b in zip(ids, ids[1:])))      # always newer frames, never repeats
        self.assertTrue(all(b > a for a, b in zip(ts, ts[1:])))
        self.assertEqual(len(got) + src.dropped, src.grabbed)
        self.assertGreater(src.dropped, 0)


class TestLive(unittest.TestCase):
    """live.py replaying the synthetic video: same taps and accuracy as offline; the extra click
    (finger in the air) is rejected as no_dip; the log attaches to the WAV via livelog."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="camlive-"))
        cls.truth = synth.make(cls.tmp, extra_click_at=3.0, burst_at=2.47 + 4.0)
        cls.lab = live.run_headless(cls.tmp / "video.mp4", cl.Setup(cls.truth["corners_px"]),
                                    cl.parse_grid("3x3:100"), log=cls.tmp / "log.csv")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_taps_and_extra_click(self):
        ok = [t for t in self.lab.taps if t["flag"] == "ok"]
        self.assertEqual(len(ok), len(self.truth["taps"]))
        bad = [t for t in self.lab.taps if t["flag"] != "ok"]
        self.assertEqual(len(bad), 1)
        self.assertAlmostEqual(bad[0]["t"], 3.0, delta=0.01)
        sc = self.lab.stats()
        self.assertLess(sc["rms_corrected_mm"], 2.0)

    def test_livelog_to_wav(self):
        rows, sync = cl.label_from_live_log(self.tmp / "log.csv", self.tmp / "piezo.wav")
        self.assertAlmostEqual(sync["offset"], self.truth["offset"], delta=0.010)
        flags = [r["flag"] for r in rows]
        self.assertEqual(flags.count("ok"), len(self.truth["taps"]))
        self.assertEqual(flags.count("no_video_tap"), 2)        # the silent 0.35 s burst: 2 events at a 0.3 s gap

    def test_training_csv(self):
        import csv as _csv
        rows, sync = cl.label_from_live_log(self.tmp / "log.csv", self.tmp / "piezo.wav")
        out = self.tmp / "labels-piezo.csv"
        cl.write_training_csv(rows, self.tmp / "piezo.wav", out)
        r = list(_csv.DictReader(open(out)))
        self.assertEqual(len(r), len(rows))
        self.assertEqual(r[0]["wav"], "piezo.wav")
        self.assertEqual(sum(int(x["matched"]) for x in r), len(self.truth["taps"]))
        un = [x for x in r if x["matched"] == "0"]
        self.assertEqual(len(un), 2)                              # the silent burst, kept with blank x/y
        self.assertEqual(un[0]["x_mm"], "")
        m = next(i for i, x in enumerate(r) if x["matched"] == "1")
        self.assertAlmostEqual(float(r[m]["x_mm"]), rows[m]["x_mm"] + 160, places=1)
        self.assertAlmostEqual(float(r[m]["y_mm"]), 160 - rows[m]["y_mm"], places=1)
        self.assertEqual(cl.to_top_left(-125, 125), (35, 35))     # disc 1 at (35, 35) in main's frame
        self.assertEqual(cl.to_top_left(125, -125), (285, 285))   # disc 3


if __name__ == "__main__":
    unittest.main()
