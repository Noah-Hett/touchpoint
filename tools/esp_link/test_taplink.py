"""Tests for the pure helpers in taplink.py.  python3 tools/esp_link/test_taplink.py  (or pytest)"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import taplink as tl  # noqa: E402


def test_parse_tap_ping_status():
    t = tl.parse_line("T,12,140.0,35.5,0.912,1,b\n")
    assert t == {"kind": "T", "seq": 12, "x": 140.0, "y": 35.5, "score": 0.912, "sure": 1, "src": "b"}
    assert tl.parse_line("Q,7") == {"kind": "Q", "id": 7}
    s = tl.parse_line("S,ble,12000,3,40,0,2,-61")
    assert s["radio"] == "ble" and s["sent"] == 40 and s["rssi"] == -61 and s["interval_ms"] is None
    assert tl.parse_line("S,ble,12000,3,40,0,2,0,30.00")["interval_ms"] == 30.0
    assert tl.parse_line("S,wifi,12000,3,40,0,2,-55,0.00,4")["to_bela"] == 4


def test_parse_rejects_junk():
    for junk in ["", "# log line", "T,1,2", "T,x,1,1,1,1,g", "Z,1"]:
        assert tl.parse_line(junk) is None, junk


def test_seq_stats_expected():
    st = tl.seq_stats([0, 1, 3, 3, 2, 5], expected=6)     # 4 missing, 3 duplicated, 2 out of order
    assert st["unique"] == 5 and st["lost"] == 1 and st["dup"] == 1 and st["out_of_order"] == 1
    assert math.isclose(st["delivery"], 5 / 6)


def test_seq_stats_inferred_span():
    st = tl.seq_stats([10, 11, 13])                        # Bela stream joined mid-way: 12 lost
    assert st["sent"] == 4 and st["lost"] == 1 and math.isclose(st["delivery"], 0.75)


def test_seq_stats_empty():
    assert tl.seq_stats([], expected=5)["delivery"] == 0.0
    assert tl.seq_stats([])["delivery"] == 0.0


def test_percentile_matches_numpy_linear():
    v = [1, 2, 3, 4, 10]
    assert tl.percentile(v, 50) == 3
    assert math.isclose(tl.percentile(v, 95), 8.8)        # numpy.percentile(v, 95) == 8.8
    assert math.isnan(tl.percentile([], 50))


def test_verdict():
    good_ping = tl.rtt_stats([20.0] * 1000, 1000)          # one-way 10 ms
    good_gen = tl.seq_stats(list(range(1000)), expected=1000)
    assert tl.verdict(good_ping, good_gen)[0]
    lossy_gen = tl.seq_stats(list(range(998)), expected=1000)  # 99.8 %
    assert not tl.verdict(good_ping, lossy_gen)[0]
    slow_ping = tl.rtt_stats([70.0] * 1000, 1000)          # one-way 35 ms
    assert not tl.verdict(slow_ping, good_gen)[0]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
