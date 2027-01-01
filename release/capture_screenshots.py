"""Capture REAL headless Chrome screenshots of Blood Rush across all 6 sections and 4 viewports."""

from __future__ import annotations

import subprocess
import threading
import time
from pathlib import Path

from app.server import create_server

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT_DIR = Path(__file__).resolve().parent / "screenshots"

CAPTURES = [
    ("overview_1440x900.png", "#overview", 1440, 900),
    ("race_1440x900.png", "#race", 1440, 900),
    ("blink_1440x900.png", "#blink", 1440, 900),
    ("mazelab_1440x900.png", "#mazelab", 1440, 900),
    ("results_1440x900.png", "#results", 1440, 900),
    ("discovery_1440x900.png", "#discovery", 1440, 900),
    ("overview_1366x768.png", "#overview", 1366, 768),
    ("overview_768x1024.png", "#overview", 768, 1024),
    ("overview_390x844.png", "#overview", 390, 844),
    ("mazelab_390x844.png", "#mazelab", 390, 844),
]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    server = create_server("127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    time.sleep(0.3)

    try:
        for fname, hash_frag, w, h in CAPTURES:
            out_path = OUT_DIR / fname
            url = f"http://127.0.0.1:{port}/{hash_frag}"
            cmd = [
                CHROME,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--no-first-run",
                "--no-default-browser-check",
                f"--window-size={w},{h}",
                "--virtual-time-budget=5000",
                f"--screenshot={out_path}",
                url,
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
            size = out_path.stat().st_size if out_path.exists() else 0
            print(f"{fname:26s} {w}x{h:4d} exit={res.returncode} size={size} B")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
