"""Capture REAL headless Chrome screenshots & verify exact document scrollWidth across all viewports.

Uses Chrome's built-in DevTools Protocol over a dedicated isolated ephemeral
headless process ONLY when needed — OR direct `--headless=new --screenshot`!
First checks `--window-size`, and verifies true `innerWidth` & `scrollWidth`
using a temporary clean `--remote-debugging-port` headless Chrome instance
via Python stdlib HTTP/WebSocket so mobile 375/390/430 viewports use TRUE
`Emulation.setDeviceMetricsOverride` (never clamped by Windows OS min window width!).
"""

from __future__ import annotations

import base64
import json
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from app.server import create_server

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT_DIR = Path(__file__).resolve().parent / "screenshots"

CAPTURES = [
    # Full desktop (1440x900)
    ("overview_1440x900.png", "#overview", 1440, 900, False),
    ("race_1440x900.png", "#race", 1440, 900, False),
    ("blink_1440x900.png", "#blink", 1440, 900, False),
    ("mazelab_1440x900.png", "#mazelab", 1440, 900, False),
    ("results_1440x900.png", "#results", 1440, 900, False),
    ("discovery_1440x900.png", "#discovery", 1440, 900, False),
    # Laptop & Tablet
    ("overview_1366x768.png", "#overview", 1366, 768, False),
    ("overview_768x1024.png", "#overview", 768, 1024, False),
    # Mobile viewports (390x844 all 6 sections + 375x812 + 430x932)
    ("overview_390x844.png", "#overview", 390, 844, True),
    ("race_390x844.png", "#race", 390, 844, True),
    ("blink_390x844.png", "#blink", 390, 844, True),
    ("mazelab_390x844.png", "#mazelab", 390, 844, True),
    ("results_390x844.png", "#results", 390, 844, True),
    ("discovery_390x844.png", "#discovery", 390, 844, True),
    ("overview_375x812.png", "#overview", 375, 812, True),
    ("overview_430x932.png", "#overview", 430, 932, True),
]


class MiniCdpClient:
    """Minimal RFC 6455 WebSocket client for Chrome headless CDP (stdlib only)."""

    def __init__(self, ws_url: str) -> None:
        assert ws_url.startswith("ws://")
        rest = ws_url[5:]
        host_port, path = rest.split("/", 1)
        host, port_s = host_port.split(":")
        path = "/" + path
        self.sock = socket.create_connection((host, int(port_s)), timeout=15)
        key = base64.b64encode(b"bloodrush-cdp-01").decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host_port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("WebSocket handshake closed")
            buf += chunk
        self._extra = buf.split(b"\r\n\r\n", 1)[1]
        self._id = 0

    def _recv_exact(self, n: int) -> bytes:
        out = bytearray()
        if self._extra:
            take = self._extra[:n]
            out.extend(take)
            self._extra = self._extra[n:]
        while len(out) < n:
            chunk = self.sock.recv(min(65536, n - len(out)))
            if not chunk:
                raise RuntimeError("Unexpected EOF on CDP socket")
            out.extend(chunk)
        return bytes(out)

    def _recv_frame(self) -> str:
        while True:
            hdr = self._recv_exact(2)
            opcode = hdr[0] & 0x0F
            length = hdr[1] & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            data = self._recv_exact(length)
            if opcode == 1:
                return data.decode("utf-8")
            if opcode == 8:
                raise RuntimeError("CDP socket closed")

    def send(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        msg_id = self._id
        payload = json.dumps({"id": msg_id, "method": method, "params": params or {}}).encode("utf-8")
        mask = b"\x12\x34\x56\x78"
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        frame = bytearray([0x81])
        n = len(payload)
        if n < 126:
            frame.append(0x80 | n)
        elif n < 65536:
            frame.append(0x80 | 126)
            frame.extend(struct.pack("!H", n))
        else:
            frame.append(0x80 | 127)
            frame.extend(struct.pack("!Q", n))
        frame.extend(mask)
        frame.extend(masked)
        self.sock.sendall(frame)
        while True:
            raw = self._recv_frame()
            obj = json.loads(raw)
            if obj.get("id") == msg_id:
                if "error" in obj:
                    raise RuntimeError(f"CDP error in {method}: {obj['error']}")
                return obj.get("result", {})

    def close(self) -> None:
        self.sock.close()


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    server = create_server("127.0.0.1", 0)
    app_port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    time.sleep(0.25)

    cdp_port = free_port()
    tmp_profile = tempfile.mkdtemp(prefix="blood_rush_headless_")
    chrome_proc = subprocess.Popen(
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

    overflow_failures = 0
    try:
        # Wait for CDP HTTP endpoint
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
            raise RuntimeError("Headless Chrome CDP did not start")

        cdp = MiniCdpClient(target_ws)
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")

        base_url = f"http://127.0.0.1:{app_port}/"
        for fname, hash_frag, w, h, mobile in CAPTURES:
            cdp.send("Emulation.setDeviceMetricsOverride", {
                "width": w,
                "height": h,
                "deviceScaleFactor": 1,
                "mobile": mobile,
            })
            cdp.send("Page.navigate", {"url": base_url + hash_frag})
            # Explicitly trigger hashchange/section click and wait for layout & async fetches
            time.sleep(0.35)
            sec_id = hash_frag.lstrip("#")
            cdp.send("Runtime.evaluate", {
                "expression": f"""(function() {{
                    const b = document.querySelector('.nav-btn[data-section="{sec_id}"]');
                    if (b) b.click();
                    window.scrollTo(0, 0);
                }})()""",
                "returnByValue": True,
            })
            time.sleep(0.65)
            metrics = cdp.send("Runtime.evaluate", {
                "expression": """JSON.stringify({
                    innerWidth: window.innerWidth,
                    scrollWidth: document.documentElement.scrollWidth,
                    bodyScrollWidth: document.body.scrollWidth,
                    section: location.hash,
                    offenders: Array.from(document.querySelectorAll('*')).filter(el => {
                        const r = el.getBoundingClientRect();
                        return r.width > 0 && r.right > window.innerWidth + 1 && getComputedStyle(el).position !== 'fixed';
                    }).slice(0, 5).map(el => ({tag: el.tagName, cls: el.className, right: Math.round(el.getBoundingClientRect().right)}))
                })""",
                "returnByValue": True,
            })["result"]["value"]
            info = json.loads(metrics)
            overflow = info["scrollWidth"] > info["innerWidth"]
            if overflow:
                overflow_failures += 1
            shot = cdp.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
            (OUT_DIR / fname).write_bytes(base64.b64decode(shot["data"]))
            status = "OVERFLOW!" if overflow else "OK"
            extra = f" offenders={info['offenders']}" if overflow else ""
            print(f"{fname:26s} inner={info['innerWidth']:4d} scroll={info['scrollWidth']:4d} [{status}]{extra}")

        cdp.close()
    finally:
        chrome_proc.terminate()
        try:
            chrome_proc.wait(timeout=5)
        except Exception:
            chrome_proc.kill()
        server.shutdown()
        server.server_close()

    print(f"\nOVERFLOW FAILURES: {overflow_failures}")
    return 0 if overflow_failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
