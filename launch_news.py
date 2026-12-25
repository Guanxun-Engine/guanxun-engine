from pathlib import Path
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8003/"
SERVER = ROOT / "\u65b0\u95fb\u7f51\u7ad9\u542f\u52a8.py"
LOG_DIR = ROOT / "\u8fd0\u884c\u65e5\u5fd7"


def listening():
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", 8003)) == 0


def ready():
    try:
        with urllib.request.urlopen(URL, timeout=2) as response:
            return response.status == 200
    except Exception:
        return False


def main():
    process = None
    if not listening():
        if not SERVER.is_file():
            print("Cannot find the server file:", SERVER)
            return 1
        LOG_DIR.mkdir(exist_ok=True)
        with (LOG_DIR / "launcher.log").open("ab") as log:
            process = subprocess.Popen(
                [sys.executable, str(SERVER)], cwd=str(ROOT),
                stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                close_fds=True,
            )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if ready():
            webbrowser.open(URL)
            print("News website is ready:", URL)
            return 0
        if process and process.poll() is not None:
            break
        time.sleep(0.5)
    print("Website failed to start. Check launcher.log in the log folder.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
