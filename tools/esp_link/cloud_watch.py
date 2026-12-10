#!/usr/bin/env python3
"""Watch the cloud relay as a viewer and log every line with its arrival time (labbook/esp_link/cloud-watch-*.csv).
Used for C3 (offline/online events, 'O,0'/'O,1') and live taps from the Bela.

  python tools/esp_link/cloud_watch.py --url wss://taplink.<account>.workers.dev --secs 600
"""
import argparse, asyncio, csv, os, sys, time
import websockets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from taplink import CloudLink, LOG_DIR  # noqa: E402


async def main(url, secs):
    path = os.path.join(LOG_DIR, time.strftime("cloud-watch-%Y%m%d-%H%M%S.csv"))
    t0 = time.time()
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_unix", "t_s", "line"])
        async with websockets.connect(f"{url}/view?token={CloudLink.token()}") as ws:
            async def keep():
                while True:
                    await asyncio.sleep(2)
                    await ws.send("H")
            k = asyncio.ensure_future(keep())
            end = time.monotonic() + secs
            while time.monotonic() < end:
                try:
                    msg = await asyncio.wait_for(ws.recv(), end - time.monotonic())
                except asyncio.TimeoutError:
                    break
                now = time.time()
                for line in str(msg).splitlines():
                    w.writerow([f"{now:.3f}", f"{now - t0:.3f}", line])
                    f.flush()
                    if not line.startswith("S,"):
                        print(f"{now - t0:7.1f} s  {line}", flush=True)
            k.cancel()
    print(f"log: {os.path.relpath(path)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True)
    ap.add_argument("--secs", type=float, default=600)
    a = ap.parse_args()
    asyncio.run(main(a.url.rstrip("/"), a.secs))
