#!/usr/bin/env python3
"""End-to-end checks of the cloud relay (cloud/), with a fake C3 and a fake viewer. Needs `pip install websockets`.

  cd cloud && npx wrangler dev                     # local relay on :8787, tokens from cloud/.dev.vars
  python tools/esp_link/test_cloud.py              # against ws://localhost:8787
  python tools/esp_link/test_cloud.py --url wss://taplink.<account>.workers.dev   # against the deployed relay

Tokens are read from cloud/.dev.vars (DEVICE_TOKEN=..., VIEW_TOKEN=...); the deployed relay must use the same ones.
W1 auth, W2 relay, W3 allow-list, W4 offline detection, W5 a second device replaces the first,
W6 a C3 that vanishes without closing (power cut) does not make a later C3 look offline.
"""
import argparse
import asyncio
import base64
import os
import sys
import time

import websockets

HERE = os.path.dirname(os.path.abspath(__file__))
DEV_VARS = os.path.join(HERE, "..", "..", "cloud", ".dev.vars")


def tokens():
    vals = {}
    for line in open(DEV_VARS):
        if "=" in line:
            k, v = line.strip().split("=", 1)
            vals[k] = v
    return vals["DEVICE_TOKEN"], vals["VIEW_TOKEN"]


async def recv_until(ws, pred, timeout):
    """Collect lines until pred(line) or timeout; return (matched line or None, all lines)."""
    got = []
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            msg = await asyncio.wait_for(ws.recv(), end - time.monotonic())
        except asyncio.TimeoutError:
            break
        for line in str(msg).split("\n"):
            if line:
                got.append(line)
                if pred(line):
                    return line, got
    return None, got


async def vanishing_device(url):
    """A device that connects, sends one H, then never reads or answers again (like a C3 losing power: no close
    handshake, TCP left open). Raw socket, because the websockets library would answer the relay's close frame."""
    from urllib.parse import urlsplit
    u = urlsplit(url)
    ssl = u.scheme == "wss"
    port = u.port or (443 if ssl else 80)
    reader, writer = await asyncio.open_connection(u.hostname, port, ssl=ssl or None,
                                                   server_hostname=u.hostname if ssl else None)
    key = base64.b64encode(os.urandom(16)).decode()
    writer.write((f"GET {u.path}?{u.query} HTTP/1.1\r\nHost: {u.hostname}\r\nUpgrade: websocket\r\n"
                  f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
    await writer.drain()
    head = await reader.readuntil(b"\r\n\r\n")
    assert b" 101 " in head.split(b"\r\n")[0], head[:60]
    mask = os.urandom(4)
    writer.write(bytes([0x81, 0x80 | 1]) + mask + bytes([ord("H") ^ mask[0]]))   # one masked text frame "H"
    await writer.drain()
    return writer   # never read from again; closed by the caller at the very end


async def refused(url):
    try:
        async with websockets.connect(url, open_timeout=10):
            return False
    except websockets.exceptions.InvalidStatus as e:
        return e.response.status_code == 403
    except Exception as e:   # older websockets versions
        return "403" in str(e)


async def main(base):
    dev_tok, view_tok = tokens()
    dev_url, view_url = f"{base}/device?token={dev_tok}", f"{base}/view?token={view_tok}"
    results = []

    def check(name, ok, detail=""):
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")

    # W1 auth
    check("W1a device, wrong token refused", await refused(f"{base}/device?token=wrong"))
    check("W1b viewer, no token refused", await refused(f"{base}/view"))
    check("W1c viewer, device token refused", await refused(f"{base}/view?token={dev_tok}"))

    async with websockets.connect(view_url) as viewer:
        first, _ = await recv_until(viewer, lambda l: l.startswith("O,"), 5)
        print(f"      viewer joined, device state {first}")
        async with websockets.connect(dev_url) as dev:
            on, _ = await recv_until(viewer, lambda l: l == "O,1", 5)
            check("W2a viewer told the device is online", on == "O,1")
            await dev.send("H")
            await dev.send("# a log line\n")
            for i in range(20):
                await dev.send(f"T,{i},{i * 10}.0,{i * 5}.0,0.900,1,b\n")
            _, lines = await recv_until(viewer, lambda l: l.startswith("T,19,"), 5)
            taps = [l for l in lines if l.startswith("T,")]
            check("W2b 20/20 tap lines relayed", len(taps) == 20, f"({len(taps)})")
            check("W2c heartbeat and # lines not relayed", not any(l == "H" or l.startswith("#") for l in lines))

            # W3 allow-list
            for cmd in ["P,42", "G,5,10", "S", "B,rotate"]:
                await viewer.send(cmd)
                m, _ = await recv_until(dev, lambda l, c=cmd: l == c, 3)
                check(f"W3 '{cmd}' reaches the device", m == cmd)
            for bad in ["rm -rf /", "B,Hello!", "G,5,99999999", "P,1;S", "X"]:
                await viewer.send(bad)
                e, _ = await recv_until(viewer, lambda l: l.startswith("E,not allowed"), 3)
                leak, _ = await recv_until(dev, lambda l: True, 0.5)
                check(f"W3 '{bad}' refused", e is not None and leak is None)

            # W4a silent device goes offline (no H for > 10 s)
            t0 = time.monotonic()
            off, _ = await recv_until(viewer, lambda l: l == "O,0", 20)
            dt = time.monotonic() - t0
            check("W4a silent device shown offline within 15 s", off == "O,0" and dt <= 15, f"({dt:.1f} s)")

        # W4b closed device goes offline at once
        async with websockets.connect(dev_url) as dev:
            await recv_until(viewer, lambda l: l == "O,1", 5)
        t0 = time.monotonic()
        off, _ = await recv_until(viewer, lambda l: l == "O,0", 5)
        dt = time.monotonic() - t0
        check("W4b closed device shown offline within 2 s", off == "O,0" and dt <= 2, f"({dt:.1f} s)")

        # W5 a second device replaces the first: the old one gets close code 4000 and can no longer reach viewers
        async with websockets.connect(dev_url, close_timeout=1) as d1:
            await recv_until(viewer, lambda l: l == "O,1", 5)
            async with websockets.connect(dev_url) as d2:
                async def beat():   # the real C3 sends H every 3 s
                    while True:
                        await d2.send("H")
                        await asyncio.sleep(3)
                hb = asyncio.create_task(beat())
                # the close frame arrives at once; wrangler dev is slow to drop TCP afterwards, so read the frame
                code = None
                for _ in range(50):
                    rcvd = d1.protocol.close_rcvd
                    if rcvd is not None:
                        code = rcvd.code
                        break
                    await asyncio.sleep(0.1)
                try:
                    await d1.send("T,99,9.0,9.0,0.9,1,b\n")
                except websockets.exceptions.ConnectionClosed:
                    pass
                await d2.send("T,0,1.0,1.0,0.9,1,b\n")
                _, got = await recv_until(viewer, lambda l: l.startswith("T,0,1.0"), 3)
                check("W5 old device closed with 4000", code == 4000, f"(code {code})")
                check("W5 only the new device is relayed",
                      any(l.startswith("T,0,1.0") for l in got) and not any(l.startswith("T,99") for l in got))
                hb.cancel()

        # W6 a C3 that vanishes (no close handshake) must not haunt the next connection
        zombie = await vanishing_device(dev_url)
        await recv_until(viewer, lambda l: l == "O,1", 5)
        off, _ = await recv_until(viewer, lambda l: l == "O,0", 20)
        check("W6a vanished device shown offline", off == "O,0")
        async with websockets.connect(dev_url) as d3:
            async def beat3():
                while True:
                    await d3.send("H")
                    await asyncio.sleep(3)
            hb3 = asyncio.create_task(beat3())
            _, got = await recv_until(viewer, lambda l: False, 12)
            hb3.cancel()
            check("W6b reconnected device not reported offline while it sends", "O,0" not in got,
                  f"({got.count('O,0')} false O,0 in 12 s)")
            await viewer.send("P,7")
            m, _ = await recv_until(d3, lambda l: l == "P,7", 3)
            check("W6c commands reach the new device, not the vanished one", m == "P,7")
        zombie.close()

    print(f"\n{sum(results)}/{len(results)} checks passed")
    return all(results)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="ws://localhost:8787")
    sys.exit(0 if asyncio.run(main(ap.parse_args().url.rstrip("/"))) else 1)
