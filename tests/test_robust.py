"""New year, missing days, damaged files, implausible live prices, and starting Nabd twice. All offline."""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from unittest import mock

from tracker import analysis, collect
from tracker.fetch import FetchError
from tracker.live import Throttle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RATES = {"EGP=X": 50.0, "EURUSD=X": 1.1, "GBPUSD=X": 1.3, "GC=F": 3000.0, "SI=F": 30.0}
DOWN = FetchError("offline")


def weekdays(start, end):
    return [d.isoformat() for d in (start + dt.timedelta(n) for n in range((end - start).days + 1)) if d.weekday() < 5]


class Case(unittest.TestCase):
    def setUp(self):
        self.old = collect.STORE_PATH
        self.dir = tempfile.mkdtemp()
        collect.STORE_PATH = os.path.join(self.dir, "store.json")
        self.reset()
        self.down = set()    # days the daily rates don't have
        self.online = True
        self.asked = []      # single days asked for again
        self.live = {"XAU": 3010.0, "XAG": 30.5}
        self.shops = {"error": "x"}

        def history(start, end):
            if not self.online:
                raise DOWN
            return {s: {d: v for d in weekdays(start, end) if d not in self.down} for s, v in RATES.items()}

        def days(wanted):
            self.asked.append(list(wanted))
            return {s: {d: v for d in wanted if d not in self.down} for s, v in RATES.items()}

        def metal(code):
            if not self.online or self.live[code] is None:
                raise DOWN
            return {"price": self.live[code], "updated_at": "t"}

        p = mock.patch.object
        for x in (p(collect.sources, "daily_history", history), p(collect.sources, "daily_days", days),
                  p(collect.sources, "yahoo_history", side_effect=DOWN), p(collect.sources, "frankfurter_usd_cross", side_effect=DOWN),
                  p(collect.sources, "coinbase_fx", side_effect=DOWN), p(collect.sources, "wise_fx", side_effect=DOWN),
                  p(collect.sources, "live_price", metal), p(collect.sources, "local_gold_snapshot", lambda: self.shops),
                  p(collect.time, "sleep"), p(collect, "print", create=True)):
            x.start()
            self.addCleanup(x.stop)

    def tearDown(self):
        collect.STORE_PATH = self.old
        self.reset()

    def reset(self):
        collect._fx, collect._metals, collect._shops = Throttle(300), Throttle(60), Throttle(600)
        collect._last_failed = 0.0

    def read(self, name="store.json"):
        with open(os.path.join(self.dir, name), encoding="utf-8") as fh:
            return json.load(fh)


class NewYear(Case):
    def start_2026(self):
        collect.get_payload(today=dt.date(2026, 12, 23))  # last opened on 23 December
        self.reset()

    def age(self):
        st = self.read()
        st["fetched_at"] = "2020-01-01T00:00:00"
        collect.save_store(st)

    def test_finished_year_is_kept_completed_and_can_be_shown(self):
        self.start_2026()
        p = collect.get_payload(today=dt.date(2027, 1, 4))
        self.assertEqual((p["year"], p["past"], p["years"]), (2027, False, [2027, 2026]))
        old = self.read("store-2026.json")
        self.assertTrue(old["complete"])
        self.assertEqual(max(old["series"]["EGP=X"]), "2026-12-31")  # the days after the last visit were added
        past = collect.get_payload(today=dt.date(2027, 1, 4), year=2026)
        self.assertEqual((past["year"], past["past"], past["live"], past["strip"]), (2026, True, None, None))
        self.assertEqual(past["period"]["end"], "2026-12-31")
        self.assertTrue(collect.to_csv(past))

    def test_offline_on_new_years_day_shows_the_finished_year(self):
        self.start_2026()
        self.online = False
        for _ in range(3):
            p = collect.get_payload(today=dt.date(2027, 1, 1))
            self.assertEqual((p["year"], p["past"], p["notice"]), (2026, True, "newYear"))
        self.online = True
        collect._last_failed -= collect.RETRY_SECONDS
        p = collect.get_payload(today=dt.date(2027, 1, 1))  # connection is back
        self.assertEqual((p["year"], p["past"], p["notice"]), (2027, False, None))

    def test_unfinished_archive_is_completed_later(self):
        self.start_2026()
        with mock.patch.object(collect, "finish_past_year"):
            collect.get_payload(today=dt.date(2027, 1, 4))
        self.assertEqual(max(self.read("store-2026.json")["series"]["EGP=X"]), "2026-12-23")
        self.age()
        collect.get_payload(today=dt.date(2027, 1, 5))
        self.assertEqual(max(self.read("store-2026.json")["series"]["EGP=X"]), "2026-12-31")

    def test_unknown_year(self):
        with self.assertRaises(RuntimeError):
            collect.get_payload(today=dt.date(2027, 1, 4), year=1999)


class MissingDays(Case):
    def test_missing_days_are_filled_in_later(self):
        self.down = {"2026-03-10", "2026-03-11"}
        st = collect._empty_store(2026)
        collect.update(st, dt.date(2026, 6, 30))
        self.assertNotIn("2026-03-10", st["series"]["EGP=X"])
        self.down = {"2026-03-11"}  # one of them answers now; the other was never published
        collect.update(st, dt.date(2026, 6, 30))
        self.assertIn("2026-03-10", st["series"]["EGP=X"])
        self.assertEqual(self.asked, [["2026-03-10", "2026-03-11"]])
        collect.update(st, dt.date(2026, 6, 30))
        self.assertEqual(len(self.asked), 1)  # not asked twice on the same day

    def test_a_day_that_was_never_published_is_given_up(self):
        self.down = {"2026-03-11"}
        st = collect._empty_store(2026)
        collect.update(st, dt.date(2026, 6, 30))
        for _ in range(12):  # twelve different days
            collect.update(st, dt.date(2026, 6, 30))
            for g in st["gaps"].values():
                g["last"] = "2026-01-01"
        self.assertEqual(len(self.asked), collect.GAP_TRIES)


class LiveMetals(Case):
    today = dt.date.today()

    def store(self, day=None):
        d = (day or self.today).isoformat()
        return {"series": {s: {d: v} for s, v in RATES.items()}}

    def test_implausible_price_is_not_used(self):
        self.live = {"XAU": 3.0, "XAG": 30.5}
        self.assertEqual(sorted(k for k in collect.fetch_live_metals(self.store()) if k != "at"), ["XAG"])
        self.assertFalse(collect.metal_plausible("XAU", 3700.0, self.store()))   # +23% since the daily price
        self.assertTrue(collect.metal_plausible("XAU", 3400.0, self.store()))
        self.assertTrue(collect.metal_plausible("XAG", 38.0, self.store()))      # silver moves more
        long_ago = self.store(self.today - dt.timedelta(days=60))
        self.assertTrue(collect.metal_plausible("XAU", 3900.0, long_ago))        # nothing recent to compare with

    def test_a_metal_that_stops_answering_is_not_shown_as_live(self):
        def ago(minutes):
            return (dt.datetime.now() - dt.timedelta(minutes=minutes)).isoformat(timespec="seconds")
        self.live["XAG"] = None
        collect._metals.value = {"XAG": {"price": 31.0, "at": ago(5)}, "at": ago(5)}
        out = collect.fetch_live_metals(self.store())
        self.assertEqual(out["XAG"]["at"], collect._metals.value["XAG"]["at"])  # kept briefly, with its own time
        collect._metals.value = {"XAG": {"price": 31.0, "at": ago(12)}, "at": ago(12)}
        self.assertNotIn("XAG", collect.fetch_live_metals(self.store()))
        self.live["XAU"] = None
        with self.assertRaises(FetchError):  # nothing answered: a failure, so the source is left alone for a while
            collect.fetch_live_metals(self.store())


class SamePrices(Case):
    def test_strip_and_cards_come_from_the_same_readings(self):
        p = collect.get_payload(today=dt.date.today())
        oz = next(a for a in p["assets"] if a["key"] == "gold_oz_usd")["kpis"]["end"]
        self.assertEqual(p["strip"]["metals"]["XAU"]["usd_oz"], oz)
        self.assertEqual(p["live"]["series"], ["GC=F", "SI=F"])

    def test_misread_shop_price_is_left_out(self):
        gram = 3010.0 * 50 / analysis.OUNCE_G
        self.shops = {"source": "s", "url": "u", "fetched_at": dt.datetime.now().isoformat(timespec="seconds"),
                      "karats": {"24": {"sell": gram, "buy": gram}, "21": {"sell": 99999, "buy": 99999}}}
        p = collect.get_payload(today=dt.date.today())
        self.assertEqual([r["suspect"] for r in p["local"]["rows"]], [False, True])
        self.assertEqual(list(collect.live_payload()["local"]["karats"]), ["24"])


class DamagedStore(Case):
    def test_damaged_files_are_set_aside(self):
        for bad in ("", "{", "[]", "null", '{"version":2,"year":2026}', '{"version":2,"year":2026,"series":null}',
                    '{"version":2,"year":2026,"series":{"EGP=X":[1]}}'):
            with open(collect.STORE_PATH, "w") as fh:
                fh.write(bad)
            self.assertEqual(collect.load_store(dt.date(2026, 12, 26)), collect._empty_store(2026), bad)
            with open(os.path.join(self.dir, "store.damaged.json")) as fh:
                self.assertEqual(fh.read(), bad)
            self.assertFalse(collect.get_payload(today=dt.date(2026, 12, 26))["past"])

    def test_bad_entries_are_dropped_and_the_rest_kept(self):
        st = collect._empty_store(2026)
        st["series"]["EGP=X"] = {"2026-01-02": 50.0, "2026-01-05": None, "x": 3, "2026-01-06": "50", "2026-01-07": -1}
        st.update(status=None, local={"fetched_at": 5}, fetched_at="yesterday")
        collect.save_store(st)
        got = collect.load_store(dt.date(2026, 12, 26))
        self.assertEqual(got["series"]["EGP=X"], {"2026-01-02": 50.0})
        self.assertEqual((got["status"], got["local"], got["fetched_at"]), ({}, None, None))


class StartedTwice(unittest.TestCase):
    def test_second_start_uses_the_running_copy(self):
        def start():
            return subprocess.Popen([sys.executable, "-u", "app.py", "--no-browser", "--port", "8931"], cwd=ROOT,
                                    stdout=subprocess.PIPE, universal_newlines=True)
        first = start()
        try:
            url = first.stdout.readline().split(" at ")[1].split()[0]
            for _ in range(50):
                try:
                    urllib.request.urlopen(url + "api/ping", timeout=2).close()
                    break
                except OSError:
                    time.sleep(0.1)
            second = start()
            out, _ = second.communicate(timeout=20)
            self.assertIn("already running at " + url, out)
        finally:
            first.kill()
            first.communicate()


if __name__ == "__main__":
    unittest.main()
