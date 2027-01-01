"""Interactive Stage 8 Browser QA — drives Live Visual Race, Overlay, 4-engine, and Presentation Mode."""

from __future__ import annotations

import base64
import json
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from app.server import create_server
from release.capture_screenshots import CHROME, MiniCdpClient, free_port

OUT_DIR = Path(__file__).resolve().parent / "screenshots" / "stage8"


def eval_js(cdp: MiniCdpClient, expr: str):
    return cdp.send("Runtime.evaluate", {"expression": expr, "returnByValue": True})["result"].get("value")


def snap(cdp: MiniCdpClient, name: str, w: int, h: int) -> None:
    scroll_w = eval_js(cdp, "document.documentElement.scrollWidth")
    inner_w = eval_js(cdp, "window.innerWidth")
    shot = cdp.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
    out = OUT_DIR / name
    out.write_bytes(base64.b64decode(shot["data"]))
    print(f"{name:34s} {w}x{h:4d} inner={inner_w} scroll={scroll_w} size={out.stat().st_size} B")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    server = create_server("127.0.0.1", 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    time.sleep(0.25)

    cdp_port = free_port()
    tmp_profile = tempfile.mkdtemp(prefix="blood_rush_s8_")
    chrome = subprocess.Popen(
        [
            CHROME,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={tmp_profile}",
            f"--remote-debugging-port={cdp_port}",
            "--remote-allow-origins=*",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        target_ws = None
        for _ in range(40):
            try:
                tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json/list", timeout=2).read().decode("utf-8"))
                page = next((t for t in tabs if t.get("type") == "page"), None)
                if page:
                    target_ws = page["webSocketDebuggerUrl"]
                    break
            except Exception:
                time.sleep(0.15)
        if not target_ws:
            raise RuntimeError("Headless Chrome CDP failed to start")

        cdp = MiniCdpClient(target_ws)
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        errors = []

        url = f"http://127.0.0.1:{port}/#live-race"
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": url})
        time.sleep(1.2)
        eval_js(cdp, "document.querySelector('.nav-btn[data-section=\"live-race\"]').click()")
        time.sleep(0.6)

        # 1. Start screen (1440x900)
        snap(cdp, "s8_start_1440x900.png", 1440, 900)

        # 2. Interactive mid-race state (start -> step -> wait for native verify)
        eval_js(cdp, "document.getElementById('vrStartBtn').click()")
        time.sleep(0.45)
        eval_js(cdp, "document.getElementById('vrPauseBtn').click()")
        snap(cdp, "s8_midrace_paused_1440x900.png", 1440, 900)

        # 3. Instant completion + final parity result screen (1920x1080)
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1920, "height": 1080, "deviceScaleFactor": 1, "mobile": False})
        eval_js(cdp, "document.getElementById('vrInstantBtn').click(); window.scrollTo(0, 260);")
        time.sleep(1.0)
        snap(cdp, "s8_complete_parity_1920x1080.png", 1920, 1080)

        # 4. Overlay comparison with alternate neighbor order (1440x900)
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        eval_js(cdp, """
            document.getElementById('vrAltOrderB').checked = true;
            document.getElementById('vrAltOrderB').dispatchEvent(new Event('change'));
            document.querySelector('[data-vrmode="overlay"]').click();
            document.getElementById('vrInstantBtn').click();
            window.scrollTo(0, 140);
        """)
        time.sleep(1.0)
        snap(cdp, "s8_overlay_alt_order_1440x900.png", 1440, 900)

        # 5. Presentation Mode 16:9 (1920x1080)
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1920, "height": 1080, "deviceScaleFactor": 1, "mobile": False})
        eval_js(cdp, """
            document.getElementById('vrAltOrderB').checked = false;
            document.querySelector('[data-vrmode="presentation"]').click();
            document.getElementById('vrInstantBtn').click();
            window.scrollTo(0, 0);
        """)
        time.sleep(1.0)
        snap(cdp, "s8_presentation_1920x1080.png", 1920, 1080)

        # 6. Laptop 1366x768 side-by-side completed
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
        eval_js(cdp, """
            document.querySelector('[data-vrmode="side-by-side"]').click();
            document.getElementById('vrInstantBtn').click();
            window.scrollTo(0, 0);
        """)
        time.sleep(0.8)
        snap(cdp, "s8_side_by_side_1366x768.png", 1366, 768)

        banner_text = eval_js(cdp, "document.getElementById('vrResultBanner').innerText.slice(0, 180)")
        print("RESULT BANNER:", repr(banner_text))
        cdp.close()
    finally:
        chrome.terminate()
        try:
            chrome.wait(timeout=5)
        except Exception:
            chrome.kill()
        server.shutdown()
        server.server_close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
