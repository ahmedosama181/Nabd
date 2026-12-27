#!/usr/bin/env python3
"""Nabd (نبض) - Egyptian pound market pulse. Local dashboard. Standard library only (Python 3.8+).

    python3 app.py                 # start the dashboard (year to date) and open it in your browser
    python3 app.py --no-browser    # just print the URL
"""
import argparse
import datetime as dt
import hashlib
import hmac
import ipaddress
import json
import mimetypes
import os
import secrets
import socket
import socketserver
import sys
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # the portable Windows Python doesn't add it
from tracker import VERSION, collect, qr, updates  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ROOT, "web")


def fingerprint():
    """Identifies this copy of Nabd (its folder and code), to recognise it when it is already running."""
    parts = [os.path.realpath(ROOT)]
    for folder in (ROOT, os.path.join(ROOT, "tracker")):
        for name in sorted(os.listdir(folder)):
            if name.endswith(".py"):
                with open(os.path.join(folder, name), "rb") as fh:
                    parts.append(hashlib.sha256(fh.read()).hexdigest())
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


ID = fingerprint()


class Server(ThreadingHTTPServer):
    """On Windows, address reuse would let a second copy share the port of the first one: ask for it exclusively."""
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)  # HTTPServer's own version looks the name up, which can take seconds
        self.server_name, self.server_port = self.server_address[:2]


def already_running(port):
    """True when this same copy of Nabd already answers on the port."""
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy
        with opener.open("http://127.0.0.1:%d/api/ping" % port, timeout=2) as resp:
            return json.loads(resp.read(200).decode("utf-8")).get("nabd") == ID
    except Exception:  # another program, or an older Nabd
        return False


def lan_address():
    """This computer's address on the home network, or None. Sends nothing."""
    found = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # a documentation address: only picks the network that would be used
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        found += [x[4][0] for x in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    usable = [ip for ip in found if ipaddress.ip_address(ip).is_private
              and not ipaddress.ip_address(ip).is_loopback and not ipaddress.ip_address(ip).is_link_local]
    usable.sort(key=lambda ip: not ip.startswith("192.168."))  # home networks before a VPN's address
    return usable[0] if usable else None


class Phone:
    """"Open on your phone": off until it is switched on in the page. A second, read-only server on the home network
    that answers only to a random key, which changes every time and stops with Nabd."""
    lock = threading.Lock()
    server = key = url = None

    @classmethod
    def start(cls):
        with cls.lock:
            if cls.server:
                return
            ip = lan_address()
            if not ip:
                raise RuntimeError("no-network")
            for port in range(8765, 8785):
                try:
                    server = Server((ip, port), PhoneHandler)
                    break
                except OSError:
                    continue
            else:
                raise RuntimeError("no-network")
            cls.key = secrets.token_urlsafe(9)
            cls.url = "http://%s:%d/?k=%s" % (ip, port, cls.key)
            cls.server = server
            threading.Thread(target=server.serve_forever, daemon=True).start()

    @classmethod
    def stop(cls):
        with cls.lock:
            server, cls.server, cls.key, cls.url = cls.server, None, None, None
        if server:
            server.shutdown()
            server.server_close()

    @classmethod
    def state(cls):
        url = cls.url
        return {"on": bool(url), "url": url, "qr": ["".join(map(str, row)) for row in qr.matrix(url)] if url else None}


class Handler(BaseHTTPRequestHandler):
    server_version = "Nabd"
    phone = False  # True for the server that phones use

    def log_message(self, fmt, *args):  # keep the terminal quiet
        pass

    def _send(self, code, body, ctype, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

    def _payload(self, force, query):
        year = parse_qs(query).get("year", [""])[0]
        try:
            payload = collect.get_payload(force=force, year=int(year) if year.isdigit() else None)
            payload["app"] = {"version": VERSION, "update": None if self.phone else updates.newer(), "phone": self.phone}
            return payload, None
        except Exception as exc:  # shown to the user in the page
            return None, str(exc)

    def _own_page(self):
        """Phone access may be controlled only from Nabd's own page on this computer, not from another website."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return not self.phone and host in ("127.0.0.1", "localhost")

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/phone/start", "/api/phone/stop"):
            return self._send(404, b"Not found", "text/plain")
        if not self._own_page() or self.headers.get("X-Nabd") != "1":  # other sites can't send this header
            return self._send(403, b"Not allowed", "text/plain")
        try:
            Phone.start() if path.endswith("start") else Phone.stop()
        except RuntimeError as exc:
            return self._json(503, {"error": str(exc)})
        return self._json(200, Phone.state())

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/ping":
            return self._json(200, {"nabd": ID})
        if url.path == "/api/phone":
            return self._json(200, Phone.state()) if self._own_page() else self._send(404, b"Not found", "text/plain")
        if url.path == "/api/data":
            force = parse_qs(url.query).get("refresh", ["0"])[0] == "1"
            payload, err = self._payload(force, url.query)
            return self._json(200, payload) if payload else self._json(502, {"error": err})
        if url.path == "/api/live":
            try:
                return self._json(200, collect.live_payload())
            except Exception as exc:  # live prices are optional: the page simply hides the live strip
                return self._json(502, {"error": str(exc)})
        if url.path == "/api/export.csv":
            payload, err = self._payload(False, url.query)
            if not payload:
                return self._json(502, {"error": err})
            lang = parse_qs(url.query).get("lang", ["en"])[0]
            name = "nabd-%s.csv" % (payload["year"] if payload["past"] else dt.date.today().isoformat())
            return self._send(200, collect.to_csv(payload, lang), "text/csv; charset=utf-8",
                              {"Content-Disposition": 'attachment; filename="%s"' % name})
        if url.path == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")
        rel = "index.html" if url.path in ("/", "") else url.path.lstrip("/")
        full = os.path.realpath(os.path.join(WEB, rel))
        if not full.startswith(os.path.realpath(WEB) + os.sep) or not os.path.isfile(full):
            return self._send(404, b"Not found", "text/plain")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as fh:
            self._send(200, fh.read(), ctype)


class PhoneHandler(Handler):
    phone = True
    timeout = 30

    def do_POST(self):
        self._send(404, b"Not found", "text/plain")

    def do_GET(self):
        url, key = urlparse(self.path), Phone.key or secrets.token_urlsafe(9)
        given = parse_qs(url.query).get("k", [""])[0]
        if given and hmac.compare_digest(given.encode("utf-8"), key.encode("utf-8")):  # from the QR code: remember it, clean the address
            return self._send(302, b"", "text/plain", {"Location": "/", "Referrer-Policy": "no-referrer",
                                                       "Set-Cookie": "nabd=%s; HttpOnly; SameSite=Lax; Path=/; Max-Age=86400" % key})
        cookies = [c.strip()[5:] for c in (self.headers.get("Cookie") or "").split(";") if c.strip().startswith("nabd=")]
        if not any(hmac.compare_digest(c.encode("utf-8"), key.encode("utf-8")) for c in cookies):
            text = "Open Nabd again by scanning the code shown on the computer.\nافتح نبض من جديد بمسح الرمز الظاهر على الكمبيوتر."
            return self._send(403, text.encode("utf-8"), "text/plain; charset=utf-8")
        super().do_GET()


def main():
    ap = argparse.ArgumentParser(description="Nabd - gold, silver and currencies in Egyptian pounds")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--no-update-check", action="store_true", help="don't ask GitHub once a day whether a newer Nabd exists")
    ap.add_argument("--version", action="version", version="Nabd " + VERSION)
    args = ap.parse_args()
    updates.enabled = not args.no_update_check

    server = None
    for port in range(args.port, args.port + 20):  # pick the next free port if busy
        try:
            server = Server(("127.0.0.1", port), Handler)
            break
        except OSError:
            if already_running(port):  # started twice: show the one that is running instead of a second copy
                url = "http://127.0.0.1:%d/" % port
                print("Nabd is already running at %s" % url)
                if not args.no_browser:
                    webbrowser.open(url)
                return
            continue
    if server is None:
        sys.exit("Could not find a free port near %d." % args.port)
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    print("Nabd " + VERSION + " is running at %s  (close this window or press Ctrl+C to stop)" % url)
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
