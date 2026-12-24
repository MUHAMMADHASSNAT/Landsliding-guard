"""Take real-time screenshots of the web app with headless Edge/Chrome (CDP).

Used for smoke checks and for report figures. No extra installs: needs only
the `websockets` package and an installed Edge or Chrome.

  python scripts/screenshot.py http://localhost:3000/ out.png --wait 15
  python scripts/screenshot.py http://localhost:3000/?lang=ur out.png --mobile

Prints browser console errors and uncaught exceptions so they are not missed.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

import websockets

CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
]


def find_browser() -> str:
    for c in CANDIDATES:
        if os.path.exists(c):
            return c
    for name in ("msedge", "chrome", "chromium"):
        p = shutil.which(name)
        if p:
            return p
    raise SystemExit("No Edge/Chrome found")


async def run(url: str, out: str, wait: float, width: int, height: int, mobile: bool, js: list[str]) -> int:
    port = 9333
    prof = tempfile.mkdtemp(prefix="lsg-shot-")
    proc = subprocess.Popen([find_browser(), "--headless=new", "--disable-gpu", f"--remote-debugging-port={port}",
                             f"--user-data-dir={prof}", "--no-first-run", "--disable-extensions", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
                page = next(t for t in tabs if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.2)
        else:
            raise SystemExit("browser did not start")
        problems: list[str] = []
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=64 * 2**20) as ws:
            n = 0
            pending: dict[int, asyncio.Future] = {}

            async def reader():
                async for raw in ws:
                    msg = json.loads(raw)
                    if "id" in msg and msg["id"] in pending:
                        pending.pop(msg["id"]).set_result(msg)
                    elif msg.get("method") == "Runtime.exceptionThrown":
                        d = msg["params"]["exceptionDetails"]
                        problems.append("EXCEPTION " + (d.get("exception", {}).get("description") or d.get("text", ""))[:300])
                    elif msg.get("method") == "Runtime.consoleAPICalled" and msg["params"]["type"] in ("error", "warning"):
                        args = " ".join(str(a.get("value", a.get("description", ""))) for a in msg["params"]["args"])
                        problems.append(f"console.{msg['params']['type']}: {args[:300]}")
                    elif msg.get("method") == "Network.loadingFailed" and not msg["params"].get("canceled"):
                        problems.append("NETWORK " + msg["params"].get("errorText", ""))

            task = asyncio.create_task(reader())

            async def send(method, **params):
                nonlocal n
                n += 1
                fut = asyncio.get_running_loop().create_future()
                pending[n] = fut
                await ws.send(json.dumps({"id": n, "method": method, "params": params}))
                return (await asyncio.wait_for(fut, 60)).get("result", {})

            await send("Runtime.enable")
            await send("Network.enable")
            await send("Emulation.setDeviceMetricsOverride", width=width, height=height,
                       deviceScaleFactor=2 if mobile else 1, mobile=mobile)
            await send("Page.navigate", url=url)
            await asyncio.sleep(wait)
            for expr in js:
                r = await send("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
                print("JS>", expr[:60], "=>", r.get("result", {}).get("value"))
                await asyncio.sleep(2)
            shot = await send("Page.captureScreenshot", format="png")
            with open(out, "wb") as f:
                f.write(base64.b64decode(shot["data"]))
            task.cancel()
        for p in problems:
            print(p)
        print(f"saved {out} ({len(problems)} problems)")
        return 1 if any(p.startswith("EXCEPTION") for p in problems) else 0
    finally:
        proc.terminate()
        shutil.rmtree(prof, ignore_errors=True)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Urdu / symbols on Windows consoles
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("out")
    ap.add_argument("--wait", type=float, default=12)
    ap.add_argument("--mobile", action="store_true")
    ap.add_argument("--js", action="append", default=[], help="JS to evaluate after the wait")
    a = ap.parse_args()
    w, h = (390, 844) if a.mobile else (1280, 860)
    raise SystemExit(asyncio.run(run(a.url, a.out, a.wait, w, h, a.mobile, a.js)))


if __name__ == "__main__":
    main()
