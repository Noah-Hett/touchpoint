#!/usr/bin/env python3
"""taplink receiver: talks to the ESP32-C3 (esp/) over Wi-Fi UDP or BLE, runs the link tests and logs CSV.

  python3 tools/esp_link/taplink.py --radio ble test1              # bench test 1: pings, then generator
  python3 tools/esp_link/taplink.py --radio wifi ping --n 500 --hz 20
  python3 tools/esp_link/taplink.py --radio wifi gen --n 1000 --hz 5
  python3 tools/esp_link/taplink.py --radio ble listen --secs 60    # events forwarded from the Bela
  python3 tools/esp_link/taplink.py --radio wifi busy --secs 120    # keep the radio sending (noise test)
  python3 tools/esp_link/taplink.py --radio wifi live               # draw taps from the Bela on the board
  python3 tools/esp_link/taplink.py --radio wifi live --gen 5 --secs 25   # self-test with the C3's fake taps
  python3 tools/esp_link/taplink.py --radio wifi send "text"        # pass one line down to the Bela
  python3 tools/esp_link/taplink.py --radio cloud --url wss://taplink.<account>.workers.dev test1
                                     # the same tests through the Cloudflare relay (cloud/); needs websockets,
                                     # viewer token from $TAPLINK_VIEW_TOKEN or cloud/.dev.vars

Wi-Fi sessions send a keepalive (H) every 2 s: the C3 forgets a client after 10 s of silence.

BLE needs `pip install bleak` (in a venv). Wi-Fi finds the C3 as taplink.local, or give --host <ip>
(the C3 prints its IP on USB serial: `pio device monitor`).

Logs: labbook/esp_link/<radio>-<test>-<YYYYmmdd-HHMMSS>.csv, one row per event:
  kind,id,t_send,t_recv,rtt_ms,src,x,y,score   (ping rows fill id..rtt_ms, tap rows id = seq, t_recv, src..score)
Times are seconds on the Mac's monotonic clock. One-way latency is taken as RTT / 2.

Pass criteria (bench tests 1 and 2): delivery >= 99.9 %, one-way latency p95 < 30 ms.
"""
import argparse
import asyncio
import csv
import os
import socket
import sys
import time

PORT = 4210
NUS_RX = "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"   # host writes commands here
NUS_TX = "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"   # C3 notifies lines here
PASS_DELIVERY = 0.999
PASS_P95_ONE_WAY_MS = 30.0
KEEPALIVE_S = 2.0
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "labbook", "esp_link")


# ------------------------------------------------------------------ pure helpers (tested)

def parse_line(text):
    """One radio line -> dict, or None if it isn't a known message."""
    f = text.strip().split(",")
    try:
        if f[0] == "T" and len(f) >= 7:
            return {"kind": "T", "seq": int(f[1]), "x": float(f[2]), "y": float(f[3]),
                    "score": float(f[4]), "sure": int(f[5]), "src": f[6]}
        if f[0] == "Q" and len(f) >= 2:
            return {"kind": "Q", "id": int(f[1])}
        if f[0] == "S" and len(f) >= 8:
            keys = ["radio", "uptime_ms", "from_bela", "sent", "send_failed", "no_client", "rssi"]
            out = {"kind": "S", **{k: (f[i + 1] if k == "radio" else int(f[i + 1])) for i, k in enumerate(keys)}}
            out["interval_ms"] = float(f[8]) if len(f) >= 9 else None   # BLE only; older firmware omits it
            out["to_bela"] = int(f[9]) if len(f) >= 10 else None
            return out
    except ValueError:
        return None
    return None


def seq_stats(seqs, expected=None):
    """Delivery from sequence numbers. expected: number sent (seq 0..expected-1); else inferred from min..max."""
    unique = set(seqs)
    if expected is None:
        span = range(min(unique), max(unique) + 1) if unique else range(0)
    else:
        span = range(expected)
    delivered = len(unique & set(span))
    out_of_order = sum(1 for a, b in zip(seqs, seqs[1:]) if b < a)
    return {"sent": len(span), "received": len(seqs), "unique": len(unique), "lost": len(span) - delivered,
            "dup": len(seqs) - len(unique), "out_of_order": out_of_order,
            "delivery": delivered / len(span) if len(span) else 0.0}


def percentile(values, p):
    """Linear-interpolated percentile, p in 0..100 (same as numpy's default)."""
    v = sorted(values)
    if not v:
        return float("nan")
    k = (len(v) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def rtt_stats(rtts_ms, sent):
    return {"sent": sent, "answered": len(rtts_ms), "delivery": len(rtts_ms) / sent if sent else 0.0,
            "median_ms": percentile(rtts_ms, 50), "p95_ms": percentile(rtts_ms, 95),
            "max_ms": max(rtts_ms) if rtts_ms else float("nan")}


def verdict(ping, gen):
    """Bench-test pass/fail from rtt_stats and seq_stats results."""
    one_way_p95 = ping["p95_ms"] / 2
    ok_delivery = gen["delivery"] >= PASS_DELIVERY and ping["delivery"] >= PASS_DELIVERY
    ok_latency = one_way_p95 < PASS_P95_ONE_WAY_MS
    return ok_delivery and ok_latency, one_way_p95


# ------------------------------------------------------------------ links

class UdpLink:
    def __init__(self, host):
        self.host = host
        self.on_line = lambda text, t: None
        self.transport = None

    async def open(self):
        addr = socket.getaddrinfo(self.host, PORT, socket.AF_INET, socket.SOCK_DGRAM)[0][4]
        link = self

        class Proto(asyncio.DatagramProtocol):
            def datagram_received(self, data, _addr):
                t = time.perf_counter()
                for line in data.decode(errors="replace").splitlines():
                    link.on_line(line, t)

        loop = asyncio.get_running_loop()
        self.transport, _ = await loop.create_datagram_endpoint(Proto, remote_addr=addr)
        print(f"wifi: C3 at {addr[0]}:{PORT}")
        await self.send("H")
        self._keepalive = asyncio.ensure_future(self._keep())

    async def _keep(self):
        while True:
            await asyncio.sleep(KEEPALIVE_S)
            await self.send("H")

    async def send(self, line):
        self.transport.sendto((line + "\n").encode())

    async def close(self):
        self._keepalive.cancel()
        if self.transport:
            self.transport.close()


class BleLink:
    def __init__(self, name):
        self.name = name
        self.on_line = lambda text, t: None
        self.client = None

    async def open(self):
        try:
            from bleak import BleakClient, BleakScanner
        except ImportError:
            sys.exit("BLE needs bleak: python3 -m venv .venv && .venv/bin/pip install bleak")
        dev = await BleakScanner.find_device_by_name(self.name, timeout=15)
        if dev is None:
            sys.exit(f"ble: no device named {self.name!r} (is the c3-ble firmware flashed and powered?)")
        self.client = BleakClient(dev)
        await self.client.connect()
        print(f"ble: connected to {dev.address}, MTU {self.client.mtu_size}")

        def cb(_char, data):
            t = time.perf_counter()
            for line in data.decode(errors="replace").splitlines():
                self.on_line(line, t)

        await self.client.start_notify(NUS_TX, cb)

    async def send(self, line):
        await self.client.write_gatt_char(NUS_RX, (line + "\n").encode(), response=False)

    async def close(self):
        if self.client:
            await self.client.disconnect()


class CloudLink:
    """Viewer connection to the Cloudflare relay (cloud/src/worker.js): Mac -> Cloudflare -> C3 and back."""
    def __init__(self, url):
        self.url = url.rstrip("/")
        self.on_line = lambda text, t: None
        self.ws = None

    @staticmethod
    def token():
        if os.environ.get("TAPLINK_VIEW_TOKEN"):
            return os.environ["TAPLINK_VIEW_TOKEN"]
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "cloud", ".dev.vars")
        for line in open(path):
            if line.startswith("VIEW_TOKEN="):
                return line.strip().split("=", 1)[1]
        sys.exit("cloud: no viewer token (set TAPLINK_VIEW_TOKEN or cloud/.dev.vars)")

    async def open(self):
        try:
            import websockets
        except ImportError:
            sys.exit("cloud needs websockets: pip install websockets")
        self.ws = await websockets.connect(f"{self.url}/view?token={self.token()}", max_queue=None)
        self.online = asyncio.get_running_loop().create_future()
        self._reader = asyncio.ensure_future(self._read())
        self._keepalive = asyncio.ensure_future(self._keep())
        state = await asyncio.wait_for(asyncio.shield(self.online), 5)
        print(f"cloud: relay {self.url}, board {'online' if state else 'OFFLINE'}")
        if not state:
            sys.exit("cloud: the C3 is not connected to the relay")

    async def _read(self):
        async for msg in self.ws:
            t = time.perf_counter()
            for line in str(msg).splitlines():
                if line.startswith("O,"):
                    if not self.online.done():
                        self.online.set_result(line == "O,1")
                    print(f"cloud: board {'online' if line == 'O,1' else 'offline'}")
                elif line.startswith("E,"):
                    print(f"cloud: relay says {line[2:]}")
                else:
                    self.on_line(line, t)

    async def _keep(self):
        while True:
            await asyncio.sleep(KEEPALIVE_S)
            await self.ws.send("H")

    async def send(self, line):
        await self.ws.send(line)

    async def close(self):
        self._keepalive.cancel()
        self._reader.cancel()
        if self.ws:
            await self.ws.close()


# ------------------------------------------------------------------ tests

class Session:
    """Collects every line from the link with its arrival time, and writes the CSV log."""

    def __init__(self, link, radio, test):
        self.link, self.radio, self.test = link, radio, test
        self.rows = []
        self.ping_sent = {}
        self.taps = []          # (seq, t, src)
        self.status = None
        link.on_line = self.on_line

    def on_line(self, text, t):
        m = parse_line(text)
        if m is None:
            return
        if m["kind"] == "Q" and m["id"] in self.ping_sent:
            ts = self.ping_sent[m["id"]]
            self.rows.append(["ping", m["id"], f"{ts:.6f}", f"{t:.6f}", f"{(t - ts) * 1e3:.3f}", "", "", "", ""])
        elif m["kind"] == "T":
            self.taps.append((m["seq"], t, m["src"]))
            self.rows.append(["tap", m["seq"], "", f"{t:.6f}", "", m["src"], m["x"], m["y"], m["score"]])
        elif m["kind"] == "S":
            self.status = m

    async def ping(self, n, hz):
        print(f"ping: {n} at {hz} Hz ...")
        for i in range(n):
            self.ping_sent[i] = time.perf_counter()
            await self.link.send(f"P,{i}")
            await asyncio.sleep(1.0 / hz)
        await asyncio.sleep(1.0)
        rtts = [float(r[4]) for r in self.rows if r[0] == "ping"]
        s = rtt_stats(rtts, n)
        print(f"ping: {s['answered']}/{n} answered, RTT median {s['median_ms']:.1f} ms, "
              f"p95 {s['p95_ms']:.1f} ms, max {s['max_ms']:.1f} ms")
        return s

    async def gen(self, n, hz):
        print(f"gen: {n} fake taps at {hz} Hz ({n / hz:.0f} s) ...")
        start = len(self.taps)
        await self.link.send(f"G,{hz},{n}")
        deadline = time.perf_counter() + n / hz + 3.0
        while time.perf_counter() < deadline:
            got = sum(1 for s, _, src in self.taps[start:] if src == "g")
            if got >= n:
                break
            await asyncio.sleep(0.1)
        await asyncio.sleep(0.5)
        g = [(s, t) for s, t, src in self.taps[start:] if src == "g"]
        st = seq_stats([s for s, _ in g], expected=n)
        gaps = [(b - a) * 1e3 for (_, a), (_, b) in zip(g, g[1:])]
        jitter = percentile([abs(x - 1e3 / hz) for x in gaps], 95) if gaps else float("nan")
        print(f"gen: {st['unique']}/{n} received ({st['delivery'] * 100:.2f} %), lost {st['lost']}, "
              f"dup {st['dup']}, out of order {st['out_of_order']}, interval jitter p95 {jitter:.1f} ms")
        st["jitter_p95_ms"] = jitter
        return st

    async def get_status(self):
        self.status = None
        await self.link.send("S")
        for _ in range(20):
            if self.status:
                break
            await asyncio.sleep(0.1)
        if self.status:
            s = self.status
            print(f"C3: {s['radio']}, up {s['uptime_ms'] / 1e3:.0f} s, from Bela {s['from_bela']}, sent {s['sent']}, "
                  f"send failed {s['send_failed']}, no client {s['no_client']}, rssi {s['rssi']} dBm"
                  + (f", BLE interval {s['interval_ms']:.2f} ms" if s.get("interval_ms") else ""))
        return self.status

    def save(self):
        if not self.rows:
            return
        os.makedirs(LOG_DIR, exist_ok=True)
        path = os.path.join(LOG_DIR, f"{self.radio}-{self.test}-{time.strftime('%Y%m%d-%H%M%S')}.csv")
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["kind", "id", "t_send", "t_recv", "rtt_ms", "src", "x", "y", "score"])
            w.writerows(self.rows)
        print(f"log: {os.path.relpath(path)}")


# ------------------------------------------------------------------ live view (Wi-Fi)

BOARD_MM = 320
DISCS = [(35, 285), (35, 35), (285, 35), (285, 285)]   # ch 1-4, mm from top-left (sketch.js, hardware 3)


def live(host, secs=None, gen_hz=None, gen_secs=20.0):
    """Draw taps from the Bela on the board as they arrive. Plain socket + matplotlib event loop (no asyncio)."""
    import matplotlib.pyplot as plt
    addr = socket.getaddrinfo(host, PORT, socket.AF_INET, socket.SOCK_DGRAM)[0][4]
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)
    sock.sendto(b"H\n", addr)
    print(f"live: C3 at {addr[0]}:{PORT}; close the window or Ctrl-C to stop")
    if gen_hz:      # self-test: the C3 makes fake taps (only one receiver can be the C3's client at a time)
        sock.sendto(f"G,{gen_hz},{int(gen_hz * gen_secs)}\n".encode(), addr)
        print(f"live: self-test, C3 generator {gen_hz} Hz for {gen_secs:.0f} s")

    fig, ax = plt.subplots(figsize=(6, 6.4))
    ax.set_xlim(0, BOARD_MM)
    ax.set_ylim(BOARD_MM, 0)            # y down, as the board is measured
    ax.set_aspect("equal")
    ax.set_xlabel("x (mm)")
    ax.set_ylabel("y (mm)")
    for i, (x, y) in enumerate(DISCS):
        ax.plot(x, y, "s", color="0.6", ms=10)
        ax.annotate(f"disc {i + 1}", (x, y), textcoords="offset points", xytext=(0, 10), ha="center", color="0.4")
    trail = ax.scatter([], [], s=60, c=[], cmap="Greys", vmin=0, vmax=1)
    last, = ax.plot([], [], "o", ms=18, mfc="none", mew=3)
    title = ax.set_title("waiting for taps ...")
    hist = []                           # (x, y)
    taps, seqs, t_start, t_keep = 0, [], time.monotonic(), 0.0
    rows = []
    try:
        while plt.fignum_exists(fig.number) and (secs is None or time.monotonic() - t_start < secs):
            now = time.monotonic()
            if now - t_keep > KEEPALIVE_S:
                sock.sendto(b"H\n", addr)
                t_keep = now
            while True:
                try:
                    data = sock.recv(512)
                except BlockingIOError:
                    break
                t = time.perf_counter()
                for line in data.decode(errors="replace").splitlines():
                    m = parse_line(line)
                    if not m or m["kind"] != "T":
                        continue
                    taps += 1
                    seqs.append(m["seq"])
                    hist = (hist + [(m["x"], m["y"])])[-10:]
                    rows.append(["tap", m["seq"], "", f"{t:.6f}", "", m["src"], m["x"], m["y"], m["score"]])
                    sure = m["sure"] == 1
                    print(f"tap {m['seq']:4d}: ({m['x']:5.1f}, {m['y']:5.1f}) mm  match {m['score']:.3f}"
                          f"{'' if sure else '  not sure'}")
                    trail.set_offsets(hist)
                    trail.set_array([(i + 1) / len(hist) * 0.6 for i in range(len(hist))])
                    last.set_data([m["x"]], [m["y"]])
                    last.set_color("tab:red" if sure else "tab:orange")
                    st = seq_stats(seqs)
                    title.set_text(f"tap {m['seq']}: ({m['x']:.0f}, {m['y']:.0f}) mm, match {m['score']:.2f}"
                                   f"{'' if sure else ' (not sure)'}   lost {st['lost']}")
            plt.pause(0.03)
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
        if seqs:
            st = seq_stats(seqs)
            print(f"live: {st['unique']} taps, lost {st['lost']} (from seq gaps)")
        if rows:
            os.makedirs(LOG_DIR, exist_ok=True)
            path = os.path.join(LOG_DIR, f"wifi-live-{time.strftime('%Y%m%d-%H%M%S')}.csv")
            with open(path, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["kind", "id", "t_send", "t_recv", "rtt_ms", "src", "x", "y", "score"])
                w.writerows(rows)
            print(f"log: {os.path.relpath(path)}")


async def main(args):
    link = (UdpLink(args.host) if args.radio == "wifi" else BleLink(args.name) if args.radio == "ble"
            else CloudLink(args.url))
    await link.open()
    s = Session(link, args.radio, args.test)
    try:
        await s.get_status()
        if args.test == "ping":
            await s.ping(args.n or 500, args.hz or 20)
        elif args.test == "gen":
            await s.gen(args.n or 1000, args.hz or 5)
        elif args.test == "test1":
            p = await s.ping(args.n or 500, 20)
            g = await s.gen(args.n or 1000, args.hz or 5)
            ok, one_way = verdict(p, g)
            print(f"\nTEST 1 ({args.radio}): {'PASS' if ok else 'FAIL'}  delivery ping {p['delivery'] * 100:.2f} % / "
                  f"taps {g['delivery'] * 100:.2f} % (need >= {PASS_DELIVERY * 100:.1f} %), "
                  f"one-way p95 {one_way:.1f} ms (need < {PASS_P95_ONE_WAY_MS:.0f} ms)")
        elif args.test == "listen":
            print(f"listen: {args.secs} s ...")
            await asyncio.sleep(args.secs)
            for src in sorted({src for _, _, src in s.taps}):
                st = seq_stats([q for q, _, sr in s.taps if sr == src])
                print(f"src {src}: {st['unique']} events, lost {st['lost']} (from seq gaps), "
                      f"delivery {st['delivery'] * 100:.2f} %, dup {st['dup']}")
        elif args.test == "send":
            await s.link.send("B," + args.text)
            await asyncio.sleep(0.3)
            print(f"sent to the Bela: {args.text}")
        elif args.test == "busy":
            hz = args.hz or 50
            print(f"busy: generator at {hz} Hz for {args.secs} s ...")
            await s.link.send(f"G,{hz},{int(hz * args.secs)}")
            await asyncio.sleep(args.secs + 1)
            print(f"busy: {len(s.taps)} taps received")
        await s.get_status()
    finally:
        await link.close()
        s.save()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--radio", choices=["wifi", "ble", "cloud"], required=True)
    ap.add_argument("--url", default="ws://127.0.0.1:8787", help="cloud: relay address (wss://... when deployed)")
    ap.add_argument("--host", default="taplink.local", help="Wi-Fi: C3 address")
    ap.add_argument("--name", default="taplink", help="BLE: device name")
    ap.add_argument("test", choices=["test1", "ping", "gen", "listen", "busy", "send", "live"])
    ap.add_argument("text", nargs="?", default="", help="send: the line for the Bela")
    ap.add_argument("--n", type=int, help="pings or fake taps to send")
    ap.add_argument("--hz", type=float, help="rate")
    ap.add_argument("--secs", type=float, default=60, help="listen / busy / live duration")
    ap.add_argument("--gen", type=float, help="live: self-test with the C3's fake taps at this rate (20 s)")
    a = ap.parse_args()
    if a.test == "live":
        if a.radio != "wifi":
            sys.exit("live: Wi-Fi only (decision 36)")
        live(a.host, a.secs if "--secs" in sys.argv else None, a.gen)
    else:
        asyncio.run(main(a))
