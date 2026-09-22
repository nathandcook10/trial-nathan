"""Offline tests: python -m unittest -v  (run from this directory)."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone

import db
import monitor
import report
from notify import EMERGENCY, NORMAL, choose_priority
from target import (BadApiKey, RateLimited, TargetClient, classify_status,
                    extract_tcin, parse_online_availability)
from timeutil import PT


def payload(status, sold_out=False):
    return {"data": {"product": {"tcin": "1", "fulfillment": {
        "sold_out": sold_out,
        "shipping_options": {"availability_status": status},
        "store_options": [{"order_pickup": {"availability_status": "UNAVAILABLE"}}],
    }}}}


def pt(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=PT).astimezone(timezone.utc)


class TargetParsing(unittest.TestCase):
    def test_extract_tcin(self):
        self.assertEqual(extract_tcin("https://www.target.com/p/some-thing/-/A-87654321"), "87654321")
        self.assertEqual(extract_tcin("https://www.target.com/p/x/-/A-87654321#lnk=sametab"), "87654321")
        self.assertEqual(
            extract_tcin("https://www.target.com/p/x/-/A-11111111?preselect=22222222#lnk"), "22222222")
        with self.assertRaises(ValueError):
            extract_tcin("https://www.target.com/c/toys")

    def test_statuses(self):
        self.assertTrue(classify_status("IN_STOCK"))
        self.assertTrue(classify_status("LIMITED_STOCK"))
        self.assertFalse(classify_status("OUT_OF_STOCK"))
        self.assertFalse(classify_status("UNAVAILABLE"))
        self.assertIsNone(classify_status("SOMETHING_NEW"))
        self.assertIsNone(classify_status(None))

    def test_uses_shipping_not_store_status(self):
        self.assertEqual(parse_online_availability(payload("IN_STOCK")), (True, "IN_STOCK"))
        self.assertEqual(parse_online_availability(payload("OUT_OF_STOCK")), (False, "OUT_OF_STOCK"))
        self.assertEqual(parse_online_availability(payload("IN_STOCK", sold_out=True))[0], False)

    def test_http_errors(self):
        def fake(status, body="{}", headers=None):
            return lambda url, h: (status, body, headers or {})
        with self.assertRaises(RateLimited) as cm:
            TargetClient(http_get=fake(429, headers={"Retry-After": "120"})).check("1", "u")
        self.assertEqual(cm.exception.retry_after, 120)
        with self.assertRaises(RateLimited):
            TargetClient(http_get=fake(403, "<html>Access Denied</html>")).check("1", "u")
        with self.assertRaises(BadApiKey):
            TargetClient(http_get=fake(401)).check("1", "u")

    def test_find_api_key(self):
        html = '<script>window.__CONFIG__={"services":{"redsky":{"apiKey":"' + "ab" * 20 + '"}}}</script>'
        c = TargetClient(http_get=lambda url, h: (200, html, {}))
        self.assertEqual(c.find_api_key("https://www.target.com/p/x/-/A-1"), "ab" * 20)


class Priority(unittest.TestCase):
    def test_window(self):
        self.assertEqual(choose_priority("high", pt(2026, 1, 5, 23, 0)), EMERGENCY)
        self.assertEqual(choose_priority("high", pt(2026, 7, 5, 3, 30)), EMERGENCY)
        self.assertEqual(choose_priority("high", pt(2026, 7, 5, 6, 59)), EMERGENCY)
        self.assertEqual(choose_priority("high", pt(2026, 7, 5, 7, 0)), NORMAL)
        self.assertEqual(choose_priority("high", pt(2026, 7, 5, 22, 59)), NORMAL)
        self.assertEqual(choose_priority("normal", pt(2026, 7, 5, 2, 0)), NORMAL)


class FakeClient:
    def __init__(self, results):
        self.results = list(results)
        self.calls = 0
        self.api_key = "old"

    def check(self, tcin, url):
        self.calls += 1
        r = self.results.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class FakeNotifier:
    def __init__(self):
        self.sent = []

    def send_restock(self, name, url, prio, when):
        p = choose_priority(prio, when)
        self.sent.append((name, url, p))
        return p


class MonitorFlow(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        self.t = pt(2026, 9, 22, 1, 0)
        self.product = monitor.Product("Widget", "https://www.target.com/p/w/-/A-12345678", "high", "12345678")

    def make(self, results):
        from target import Availability
        conv = [Availability(r, "IN_STOCK" if r else "OUT_OF_STOCK", 200) if isinstance(r, bool) else r
                for r in results]
        self.client = FakeClient(conv)
        self.notifier = FakeNotifier()
        clock = lambda: self.t
        return monitor.Monitor(self.conn, self.client, self.notifier, monitor.Settings(),
                               clock=clock, sleep=lambda s: None)

    def tick(self, m, minutes=5):
        m.check_product(self.product)
        self.t += timedelta(minutes=minutes)

    def test_transitions_and_alert(self):
        m = self.make([False, False, True, True, False])
        for _ in range(5):
            self.tick(m)
        rows = self.conn.execute("SELECT in_stock FROM checks ORDER BY id").fetchall()
        self.assertEqual([r[0] for r in rows], ["no", "no", "yes", "yes", "no"])
        tr = self.conn.execute("SELECT new_state, ts_pt, prev_seen_pt, notified, notify_priority "
                               "FROM transitions ORDER BY id").fetchall()
        self.assertEqual([r["new_state"] for r in tr], ["in_stock", "out_of_stock"])
        self.assertEqual(tr[0]["ts_pt"], "2026-09-22T01:10:00-07:00")
        self.assertEqual(tr[0]["prev_seen_pt"], "2026-09-22T01:05:00-07:00")
        self.assertEqual(tr[0]["notified"], 1)
        self.assertEqual(tr[0]["notify_priority"], EMERGENCY)  # high priority at 1am PT
        self.assertEqual(len(self.notifier.sent), 1)
        self.assertEqual(self.notifier.sent[0][1], self.product.url)

    def test_first_check_in_stock_is_baseline_not_alert(self):
        m = self.make([True])
        self.tick(m)
        self.assertEqual(self.notifier.sent, [])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM transitions").fetchone()[0], 0)

    def test_errors_do_not_flip_state_and_back_off(self):
        from target import TargetError
        m = self.make([False, TargetError("boom", 500), TargetError("boom", 500), False])
        self.tick(m)                    # baseline: out
        self.tick(m)                    # error 1: no skip
        self.tick(m)                    # error 2: skip for 10 min
        m.check_product(self.product)   # 5 min later: skipped, no request made
        self.assertEqual(self.client.calls, 3)
        self.t += timedelta(minutes=6)
        m.check_product(self.product)   # after backoff: checked again, still out
        self.assertEqual(self.client.calls, 4)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM transitions").fetchone()[0], 0)
        nulls = self.conn.execute("SELECT COUNT(*) FROM checks WHERE in_stock IS NULL").fetchone()[0]
        self.assertEqual(nulls, 2)

    def test_rate_limit_pauses_whole_cycle(self):
        m = self.make([RateLimited("429", 429, None)])
        other = monitor.Product("Other", "https://www.target.com/p/o/-/A-99999999", "normal", "99999999")
        m.run_cycle([self.product, other])
        self.assertEqual(self.client.calls, 1)  # stopped after first 429
        self.assertGreater(m.paused_until(), self.t + timedelta(minutes=14))
        m.run_cycle([self.product, other])      # still paused: no requests
        self.assertEqual(self.client.calls, 1)

    def test_normal_priority_daytime(self):
        self.t = pt(2026, 9, 22, 14, 0)
        self.product.priority = "high"
        m = self.make([False, True])
        self.tick(m)
        self.tick(m)
        self.assertEqual(self.notifier.sent[0][2], NORMAL)


class Config(unittest.TestCase):
    def test_load_and_validate(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "products.json")
            with open(p, "w") as f:
                json.dump({"settings": {"interval_seconds": 10}, "products": [
                    {"name": "A", "url": "https://www.target.com/p/a/-/A-12345678", "priority": "HIGH"},
                    {"name": "B", "url": "https://www.target.com/p/b/-/A-87654321"},
                ]}, f)
            settings, products = monitor.load_config(p)
            self.assertEqual(settings.interval_seconds, 120)  # floor enforced
            self.assertEqual([x.priority for x in products], ["high", "normal"])
            with open(p, "w") as f:
                json.dump([{"name": "A", "url": "https://www.target.com/p/a/-/A-1234567", "priority": "urgent"}], f)
            with self.assertRaises(ValueError):
                monitor.load_config(p)

    def test_example_file_is_valid(self):
        here = os.path.dirname(os.path.abspath(__file__))
        monitor.load_config(os.path.join(here, "products.json"))


class Report(unittest.TestCase):
    def test_report(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "stock.db")
            conn = db.connect(path)
            m = monitor.Monitor(conn, None, FakeNotifier(), monitor.Settings(), dry_run=True,
                                sleep=lambda s: None)
            # Two restocks on Tuesdays at ~1am PT, one on a Friday afternoon.
            from target import Availability
            seq = [(pt(2026, 9, 15, 0, 50), False), (pt(2026, 9, 15, 1, 5), True),
                   (pt(2026, 9, 15, 1, 45), False), (pt(2026, 9, 18, 15, 0), True),
                   (pt(2026, 9, 18, 18, 0), False), (pt(2026, 9, 22, 1, 10), True)]
            p = monitor.Product("Widget", "https://www.target.com/p/w/-/A-12345678", "high", "12345678")
            for when, s in seq:
                m.clock = lambda when=when: when
                m.client = FakeClient([Availability(s, "X", 200)])
                m.check_product(p)
            conn.close()
            eps = report.build_episodes(db.connect(path).execute("SELECT * FROM transitions").fetchall())
            self.assertEqual(len(eps), 3)
            self.assertEqual(eps[0].seconds, 40 * 60)
            self.assertEqual(eps[1].seconds, 3 * 3600)
            self.assertIsNone(eps[2].end)
            out = io.StringIO()
            with redirect_stdout(out):
                report.main(["--db", path])
            text = out.getvalue()
            self.assertIn("Most common day:  Tuesday (2 of 3)", text)
            self.assertIn("Most common hour: 1am-2am PT (2 of 3)", text)
            self.assertIn("STILL IN STOCK", text)


if __name__ == "__main__":
    unittest.main()
