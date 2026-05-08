"""
Convert morning_brief_output.html to a single-page PDF (no page breaks)
using Chrome DevTools Protocol.
"""
import json
import subprocess
import sys
import time
import base64
import urllib.request
import urllib.error
import threading
import socket
from pathlib import Path

HTML_FILE = Path(__file__).parent.parent / "morning_brief_output.html"
PDF_FILE  = Path(__file__).parent.parent / "morning_brief_output.pdf"
CDP_PORT  = 9223

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def find_free_port():
    with socket.socket() as s:
        s.bind(("", 0))
        return s.getsockname()[1]


def wait_for_cdp(port, timeout=15):
    url = f"http://localhost:{port}/json/version"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url, timeout=1)
            return True
        except Exception:
            time.sleep(0.3)
    return False


def cdp_targets(port):
    raw = urllib.request.urlopen(f"http://localhost:{port}/json", timeout=5).read()
    return json.loads(raw)


# ── minimal synchronous CDP over raw HTTP long-poll isn't possible;
#    we use the built-in http.server trick with websocket via Python stdlib ──

def send_cdp(ws, method, params=None, msg_id=1):
    """Send a CDP command over an already-open websocket and return the response."""
    payload = json.dumps({"id": msg_id, "method": method, "params": params or {}})
    ws.send(payload)
    while True:
        raw = ws.recv()
        msg = json.loads(raw)
        if msg.get("id") == msg_id:
            return msg


def main():
    port = find_free_port()
    file_url = HTML_FILE.as_uri()

    proc = subprocess.Popen(
        [
            CHROME,
            f"--remote-debugging-port={port}",
            "--remote-allow-origins=*",
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-extensions",
            file_url,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        if not wait_for_cdp(port):
            print("ERROR: Chrome CDP did not start in time", file=sys.stderr)
            sys.exit(1)

        time.sleep(1.5)  # let page render

        targets = cdp_targets(port)
        target = next((t for t in targets if "morning_brief" in t.get("url", "")), targets[0])
        ws_url = target["webSocketDebuggerUrl"]

        try:
            import websocket
        except ImportError:
            print("websocket-client not installed — falling back to fixed-height PDF")
            _fallback_print(port, ws_url, PDF_FILE)
            return

        ws = websocket.create_connection(ws_url, timeout=20)
        try:
            # Wait for page load
            send_cdp(ws, "Runtime.enable", msg_id=10)
            time.sleep(1)

            # Get exact scroll height
            r = send_cdp(ws, "Runtime.evaluate", {
                "expression": "Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)"
            }, msg_id=11)
            height_px = int(r["result"]["result"]["value"])
            width_px  = 1200  # matches CSS max-width + padding

            # inches at 96 dpi
            width_in  = round(width_px / 96, 4)
            height_in = round((height_px + 40) / 96, 4)   # +40px breathing room

            print(f"Content size: {width_px}x{height_px}px -> {width_in}\" x {height_in}\"")

            r = send_cdp(ws, "Page.printToPDF", {
                "printBackground": True,
                "paperWidth":  width_in,
                "paperHeight": height_in,
                "marginTop":    0,
                "marginBottom": 0,
                "marginLeft":   0,
                "marginRight":  0,
                "displayHeaderFooter": False,
                "scale": 1.0,
            }, msg_id=12)

            pdf_bytes = base64.b64decode(r["result"]["data"])
            PDF_FILE.write_bytes(pdf_bytes)
            print(f"PDF saved: {PDF_FILE}  ({len(pdf_bytes):,} bytes)")

        finally:
            ws.close()

    finally:
        proc.terminate()


def _fallback_print(port, ws_url, pdf_file):
    """Fallback when websocket-client is absent: use urllib-based HTTP CDP (not possible for PDF)."""
    print("Install websocket-client:  pip install websocket-client", file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
