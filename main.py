"""Palmimo photo studio. Only a paired, explicit POST can start a round."""
import argparse
import hmac
import ipaddress
import json
import logging
import os
import re
import secrets
import signal
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from photo_game import Cancelled, NoCamera, perform

LOG = logging.getLogger("studio")
ROOT = Path(__file__).resolve().parent
TTL = 30 * 60
CAPACITY = 6
ASSETS = {
    "/": ("studio.html", "text/html; charset=utf-8"),
    "/studio.css": ("studio.css", "text/css; charset=utf-8"),
    "/studio.js": ("studio.js", "text/javascript; charset=utf-8"),
    "/lines.json": ("lines.json", "application/json"),
    "/voices.wav": ("voices.wav", "audio/wav"),
}


class Studio:
    def __init__(self, demo):
        self.demo = demo
        self.lock = threading.RLock()
        self.code = f"{secrets.randbelow(10**6):06d}"
        self.token = secrets.token_urlsafe(32)
        self.failures = deque()
        self.album = deque(maxlen=CAPACITY)
        self.round = 0
        self.stop = threading.Event()
        self.worker = None
        self.shutting_down = False
        self.preview = None
        self.status = dict(phase="idle", camera=False, cue="", panel=-1)

    def login(self, pin):
        with self.lock:
            now = time.monotonic()
            while self.failures and now - self.failures[0] >= 60:
                self.failures.popleft()
            if len(self.failures) >= 6:
                return 429, {"error": "1分ほど待ってから、もう一度お試しください。"}
            if (isinstance(pin, str) and re.fullmatch("[0-9]{6}", pin)
                    and hmac.compare_digest(pin, self.code)):
                self.failures.clear()
                return 200, {"token": self.token}
            self.failures.append(now)
            return 403, {"error": "最新の起動ログにある6桁を確認してください。"}

    def prune(self):
        with self.lock:
            now = time.monotonic()
            while self.album and now - self.album[0][0] >= TTL:
                self.album.popleft()

    def snapshot(self):
        with self.lock:
            self.prune()
            return dict(self.status, demo=self.demo, number=self.round,
                        has_preview=self.preview is not None,
                        album=[meta for _, meta, _ in reversed(self.album)])

    def photo(self, key, panel):
        with self.lock:
            self.prune()
            for _, meta, images in self.album:
                if meta["id"] == key and 0 <= panel < len(images):
                    return images[panel]
        return None

    def delete(self, key):
        with self.lock:
            for item in list(self.album):
                if item[1]["id"] == key:
                    self.album.remove(item)
                    return True
            return False

    def report(self, **values):
        with self.lock:
            if self.stop.is_set():
                return
            if "preview" in values:
                self.preview = values.pop("preview")
            self.status.update(values)

    def start(self, photos, quiet):
        with self.lock:
            if self.shutting_down or (self.worker and self.worker.is_alive()):
                return False
            self.round += 1
            self.stop = threading.Event()
            self.preview = None
            self.status = dict(phase="playing", camera=False, cue="", panel=-1,
                               photos=photos, quiet=quiet, warning="", phone_audio=False)
            self.worker = threading.Thread(target=self._run, args=(photos, quiet),
                                           name="photo-round", daemon=True)
            self.worker.start()
            return True

    def _run(self, photos, quiet):
        end = dict(phase="done", camera=False, cue="", panel=-1, photos=photos)
        try:
            result = perform(self.round - 1, photos, self.demo, quiet, self.stop, self.report)
            with self.lock:
                if result and not self.stop.is_set():
                    images, best, detected = result
                    key = secrets.token_hex(8)
                    meta = dict(id=key, best=best, detected=detected, at=int(time.time()*1000),
                                number=self.round, demo=self.demo)
                    self.album.append((time.monotonic(), meta, images))
                    end["result"] = key
        except Cancelled:
            pass
        except NoCamera as err:
            end.update(phase="error", error=str(err) or "写真を作れませんでした。もう一度お試しください。")
        except Exception as err:
            LOG.error("Round failed (%s)", type(err).__name__)
            end.update(phase="error", error="準備ができませんでした。機器の状態とログを確認してください。")
        finally:
            with self.lock:
                self.preview = None
                if self.stop.is_set():
                    if end.get("result"):
                        self.delete(end["result"])
                    end = dict(phase="idle", camera=False, panel=-1, cue="")
                self.status = end

    def cancel(self):
        with self.lock:
            if self.status["phase"] == "playing":
                self.stop.set()
                self.status["phase"] = "stopping"
                self.preview = None

    def close(self):
        with self.lock:
            self.shutting_down = True
            self.stop.set()
            self.album.clear()
            self.preview = None
        if self.worker:
            self.worker.join(7)


class Handler(BaseHTTPRequestHandler):
    server_version = "PalmimoPhoto"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(6)

    def log_message(self, *args):
        # No request paths, photo IDs, pairing input or IP addresses in the journal.
        pass

    def send_data(self, status, data, kind="application/json; charset=utf-8"):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob: data:; "
                         "media-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; "
                         "form-action 'self'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def authorized(self):
        auth = self.headers.get("Authorization", "")
        return auth.isascii() and hmac.compare_digest(auth, "Bearer " + self.server.studio.token)

    def do_GET(self):
        studio = self.server.studio
        path = self.path.split("?", 1)[0]
        if path in ASSETS:
            name, mime = ASSETS[path]
            return self.send_data(200, (ROOT / name).read_bytes(), mime)
        if path == "/api/info":
            return self.send_data(200, {"demo": studio.demo})
        if not self.authorized():
            return self.send_data(401, {})
        if path == "/api/state":
            return self.send_data(200, studio.snapshot())
        if path == "/api/preview":
            with studio.lock:
                frame = studio.preview
            if frame:
                return self.send_data(200, frame, "image/jpeg")
        match = re.fullmatch(r"/api/photo/([a-f0-9]{16})/([012])", path)
        if match:
            image = studio.photo(match[1], int(match[2]))
            if image:
                return self.send_data(200, image, "image/jpeg")
        self.send_data(404, {})

    def do_POST(self):
        studio = self.server.studio
        if self.headers.get("Origin") != "http://" + self.headers.get("Host", ""):
            return self.send_data(403, {})
        if self.headers.get_content_type() != "application/json":
            return self.send_data(415, {})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 1 <= n <= 512 or self.headers.get("Transfer-Encoding"):
                raise ValueError
            data = json.loads(self.rfile.read(n))
            if not isinstance(data, dict):
                raise ValueError
        except (ValueError, TypeError, RecursionError):
            return self.send_data(400, {})
        if self.path == "/api/login":
            return self.send_data(*studio.login(data.get("pin")))
        if not self.authorized():
            return self.send_data(401, {})
        if self.path == "/api/start":
            if type(data.get("photos")) is not bool or type(data.get("quiet")) is not bool:
                return self.send_data(400, {})
            if not studio.start(data["photos"], data["quiet"]):
                return self.send_data(409, {"error": "すでに対戦中です。"})
        elif self.path == "/api/cancel":
            studio.cancel()
        elif self.path == "/api/delete":
            if not studio.delete(data.get("id")):
                return self.send_data(404, {})
        else:
            return self.send_data(404, {})
        self.send_data(200, {"ok": True})


class Server(ThreadingHTTPServer):
    def verify_request(self, request, client_address):
        ip = ipaddress.ip_address(client_address[0])
        return ip.is_private or ip.is_loopback or ip.is_link_local

    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), (ConnectionError, TimeoutError)):
            LOG.warning("Request failed (%s)", type(sys.exception()).__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765, choices=range(1024, 65536), metavar="PORT")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    demo = args.demo or not os.environ.get("PALMIMO_APP_ID") or sys.platform != "linux"
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    address = "127.0.0.1" if demo else "0.0.0.0"
    studio = Studio(demo)
    running = True

    def request_exit(*_):
        nonlocal running
        running = False

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, request_exit)
    with Server((address, args.port), Handler) as server:
        server.studio = studio
        server.timeout = .35
        if demo:
            LOG.info("撮影なしのデモ http://127.0.0.1:%d/", args.port)
        else:
            LOG.info("パルミモ写真館を起動しました。ポート %d。カメラは待機中です。", args.port)
        LOG.info("写真館の入室コード　%s　（起動中のみ有効・共有しないでください）", studio.code)
        try:
            while running:
                server.handle_request()
                studio.prune()
        finally:
            studio.close()
            LOG.info("写真館を終了しました。写真を破棄しました。")


if __name__ == "__main__":
    main()
