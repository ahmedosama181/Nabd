"""Weekend detection, typical move, missing prices, update check, QR code and phone access. All offline."""
import datetime as dt
import hashlib
import http.client
import json
import os
import re
import threading
import unittest
from unittest import mock

import app
from tracker import VERSION, analysis, collect, qr, updates
from tracker.fetch import FetchError
from tracker.live import Throttle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Weekend(unittest.TestCase):
    def test_closed_from_friday_evening_to_sunday_evening_in_new_york(self):
        for when, is_open in (("2026-12-25T21:59", True), ("2026-12-25T22:00", False), ("2026-12-26T12:00", False),
                              ("2026-12-27T22:59", False), ("2026-12-27T23:00", True), ("2026-12-30T03:00", True),  # winter: UTC-5
                              ("2026-07-10T20:59", True), ("2026-07-10T21:00", False), ("2026-07-12T21:59", False),
                              ("2026-07-12T22:00", True),  # summer: UTC-4
                              ("2026-03-08T21:59", False), ("2026-03-08T22:00", True),    # the day summer time starts
                              ("2026-11-01T22:59", False), ("2026-11-01T23:00", True)):   # the day it ends
            self.assertEqual(collect.market_open(dt.datetime.fromisoformat(when)), is_open, when)


class Numbers(unittest.TestCase):
    def test_typical_move_is_the_middle_day_not_the_wild_one(self):
        vals = [100, 101, 100, 101, 100, 130]
        pts = [("2026-01-%02d" % (i + 1), v) for i, v in enumerate(vals)]
        k = analysis.compute_kpis(pts, dt.date(2026, 1, 10))
        self.assertAlmostEqual(k["typical_move_pct"], 1.0, places=6)
        self.assertGreater(k["daily_volatility_pct"], 10)

    def test_missing_prices_are_named(self):
        days = {"2025-12-31": 50.0, "2026-01-02": 51.0}
        p = analysis.build({"EGP=X": days, "EURUSD=X": {}, "GBPUSD=X": {d: 1.3 for d in days}, "GC=F": {d: 3000.0 for d in days}},
                           None, dt.date(2026, 1, 2))
        self.assertEqual(p["missing"], ["eur", "silver"])


class Updates(unittest.TestCase):
    def check(self, tag):
        body = json.dumps({"tag_name": tag}).encode()
        with mock.patch.object(updates, "_latest", Throttle(86400)), mock.patch.object(updates, "get", return_value=body):
            try:
                updates._latest.get(updates._fetch)
            except FetchError:
                pass
            return updates.newer()

    def test_only_a_newer_version_is_announced(self):
        self.assertEqual(self.check("v99.0.0"), "99.0.0")
        for tag in ("v" + VERSION, "v1.0.0", "nightly", "v9.9<b>", ""):
            self.assertIsNone(self.check(tag), tag)

    def test_switched_off_asks_nothing(self):
        with mock.patch.object(updates, "enabled", False), mock.patch.object(updates, "get", side_effect=AssertionError):
            self.assertIsNone(updates.newer())

    def test_version_matches_the_changelog(self):
        with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as fh:
            self.assertEqual(re.search(r"^## \[(\d[\d.]*)\]", fh.read(), re.M).group(1), VERSION)


class QrCode(unittest.TestCase):
    def test_known_code(self):  # this exact code was read correctly by Apple's QR reader
        m = qr.matrix("http://192.168.1.23:8765/?k=aB3_xY-9kQ12")
        self.assertEqual({len(m)} | {len(r) for r in m}, {29})
        self.assertEqual(hashlib.sha256("".join(str(x) for r in m for x in r).encode()).hexdigest()[:16], "e05f101c7ffa2c20")

    def test_too_long(self):
        with self.assertRaises(ValueError):
            qr.matrix("x" * 54)


class PhoneAccess(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.patches = [mock.patch.object(app, "lan_address", return_value="127.0.0.1"),
                       mock.patch.object(app.collect, "get_payload", side_effect=lambda **k: {"past": False}),
                       mock.patch.object(app.updates, "newer", return_value=None)]
        for p in cls.patches:
            p.start()
        cls.server = app.Server(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.port = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        app.Phone.stop()
        cls.server.shutdown()
        cls.server.server_close()
        for p in cls.patches:
            p.stop()

    def tearDown(self):
        app.Phone.stop()

    def ask(self, path, method="GET", port=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=5)
        c.request(method, path, headers=headers or {})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, r.headers, body

    def start(self):
        status, _, body = self.ask("/api/phone/start", "POST", headers={"X-Nabd": "1"})
        self.assertEqual(status, 200)
        state = json.loads(body.decode())
        return state, int(re.search(r":(\d+)/", state["url"]).group(1)), state["url"].split("k=")[1]

    def test_off_until_asked(self):
        self.assertEqual(json.loads(self.ask("/api/phone")[2].decode()), {"on": False, "url": None, "qr": None})

    def test_only_nabds_own_page_can_switch_it_on(self):
        self.assertEqual(self.ask("/api/phone/start", "POST")[0], 403)
        self.assertEqual(self.ask("/api/phone/start", "POST", headers={"X-Nabd": "1", "Host": "evil.example"})[0], 403)
        self.assertEqual(self.ask("/api/phone", headers={"Host": "evil.example"})[0], 404)
        self.assertIsNone(app.Phone.server)

    def test_a_phone_needs_the_key(self):
        _, port, key = self.start()
        for path in ("/", "/api/data", "/app.js", "/?k=wrong", "/?k=%C3%A9"):
            self.assertEqual(self.ask(path, port=port)[0], 403, path)
        status, headers, _ = self.ask("/?k=" + key, port=port)
        self.assertEqual((status, headers["Location"]), (302, "/"))
        cookie = {"Cookie": "other=1; " + headers["Set-Cookie"].split(";")[0]}
        self.assertEqual(self.ask("/", port=port, headers=cookie)[0], 200)
        data = json.loads(self.ask("/api/data", port=port, headers=cookie)[2].decode())
        self.assertTrue(data["app"]["phone"])
        self.assertEqual(self.ask("/api/phone", port=port, headers=cookie)[0], 404)  # a phone can't control access
        self.assertEqual(self.ask("/api/phone/stop", "POST", port=port, headers=dict(cookie, **{"X-Nabd": "1"}))[0], 404)
        self.assertFalse(json.loads(self.ask("/api/data")[2].decode())["app"]["phone"])

    def test_turning_it_off_closes_it_and_changes_the_key(self):
        _, port, key = self.start()
        self.assertEqual(self.start()[2], key)  # asked twice: the same code
        self.ask("/api/phone/stop", "POST", headers={"X-Nabd": "1"})
        with self.assertRaises(OSError):
            self.ask("/", port=port)
        self.assertNotEqual(self.start()[2], key)

    def test_no_network(self):
        with mock.patch.object(app, "lan_address", return_value=None):
            self.assertEqual(self.ask("/api/phone/start", "POST", headers={"X-Nabd": "1"})[0], 503)


if __name__ == "__main__":
    unittest.main()
