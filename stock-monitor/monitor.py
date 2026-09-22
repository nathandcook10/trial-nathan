#!/usr/bin/env python3
"""Target stock monitor: checks online availability, logs to SQLite, alerts via Pushover.

Monitoring and notifications only. It never logs in, adds to cart, or checks out.

Usage:
  python monitor.py                      # run forever (VPS / systemd)
  python monitor.py --once               # one pass over all products (cron)
  python monitor.py --duration 3400      # loop for ~57 min then exit (GitHub Actions)
  python monitor.py --check URL          # print one product's status, no DB/alerts
  python monitor.py --test-notify        # send a test Pushover message
"""

import argparse
import json
import logging
import os
import random
import signal
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional

import db
from notify import Pushover, choose_priority
from target import (DEFAULT_API_KEY, DEFAULT_ENDPOINT, BadApiKey, RateLimited,
                    TargetClient, TargetError, extract_tcin)
from timeutil import PT, iso_pt, iso_utc, now_utc, parse_iso, pretty_pt

HERE = os.path.dirname(os.path.abspath(__file__))
log = logging.getLogger("stock-monitor")

# Politeness knobs. One request per product per cycle, no immediate retries.
INTERVAL_SECONDS = 300          # every 5 minutes...
JITTER_SECONDS = 60             # ...plus/minus up to a minute
GAP_BETWEEN_PRODUCTS = (3, 9)   # seconds between requests within a cycle
MAX_PRODUCT_BACKOFF = 3600      # a failing product is retried at most hourly
MIN_GLOBAL_PAUSE = 900          # after a 429/403, pause everything >= 15 min
MAX_GLOBAL_PAUSE = 4 * 3600
KEY_REFRESH_COOLDOWN = 3600

_stop = threading.Event()


@dataclass
class Product:
    name: str
    url: str
    priority: str
    tcin: str


@dataclass
class Settings:
    zip: str = ""
    state: str = ""
    store_id: str = ""
    endpoint: str = DEFAULT_ENDPOINT
    interval_seconds: int = INTERVAL_SECONDS
    jitter_seconds: int = JITTER_SECONDS


def load_config(path: str):
    with open(path) as f:
        raw = json.load(f)
    if isinstance(raw, list):
        raw = {"products": raw}
    s = raw.get("settings", {})
    settings = Settings(
        zip=str(s.get("zip", "")),
        state=str(s.get("state", "")),
        store_id=str(s.get("store_id", "")),
        endpoint=s.get("endpoint", DEFAULT_ENDPOINT),
        # Never allow faster than every 2 minutes, whatever the config says.
        interval_seconds=max(120, int(s.get("interval_seconds", INTERVAL_SECONDS))),
        jitter_seconds=max(0, int(s.get("jitter_seconds", JITTER_SECONDS))),
    )
    products = []
    seen = set()
    for i, p in enumerate(raw.get("products", [])):
        name, url = p.get("name"), p.get("url")
        if not name or not url:
            raise ValueError(f"products[{i}] needs both 'name' and 'url'")
        priority = str(p.get("priority", "normal")).lower()
        if priority not in ("high", "normal"):
            raise ValueError(f"products[{i}] priority must be 'high' or 'normal', got {priority!r}")
        tcin = extract_tcin(url)
        if tcin in seen:
            raise ValueError(f"products[{i}] duplicates item {tcin}")
        seen.add(tcin)
        products.append(Product(name=name, url=url, priority=priority, tcin=tcin))
    if not products:
        raise ValueError(f"No products in {path}")
    return settings, products


def backoff_seconds(consecutive_errors: int, interval: int) -> int:
    """First failure: just wait for the next normal cycle. Then 2x, 4x, ... capped."""
    if consecutive_errors <= 1:
        return 0
    return min(MAX_PRODUCT_BACKOFF, interval * 2 ** (consecutive_errors - 1))


class Monitor:
    def __init__(self, conn, client: TargetClient, notifier: Pushover,
                 settings: Settings, dry_run: bool = False, clock=now_utc, sleep=None):
        self.conn = conn
        self.client = client
        self.notifier = notifier
        self.settings = settings
        self.dry_run = dry_run
        self.clock = clock
        self.sleep = sleep or (lambda s: _stop.wait(s))

    # --- global pause (rate limiting) ------------------------------------
    def paused_until(self) -> Optional[datetime]:
        v = db.get_meta(self.conn, "pause_until_utc")
        return parse_iso(v) if v else None

    def _pause(self, err: RateLimited) -> None:
        prev = int(db.get_meta(self.conn, "pause_seconds") or 0)
        seconds = max(MIN_GLOBAL_PAUSE, err.retry_after or 0, min(MAX_GLOBAL_PAUSE, prev * 2))
        until = self.clock() + timedelta(seconds=seconds)
        db.set_meta(self.conn, "pause_seconds", str(seconds))
        db.set_meta(self.conn, "pause_until_utc", iso_utc(until))
        log.warning("Target returned %s; pausing ALL checks until %s", err.http_status, pretty_pt(until))

    # --- API key refresh ---------------------------------------------------
    def _refresh_key(self, product: Product) -> bool:
        last = db.get_meta(self.conn, "key_refresh_utc")
        if last and (self.clock() - parse_iso(last)).total_seconds() < KEY_REFRESH_COOLDOWN:
            return False
        db.set_meta(self.conn, "key_refresh_utc", iso_utc(self.clock()))
        try:
            key = self.client.find_api_key(product.url)
        except TargetError as e:
            log.warning("Could not fetch page to refresh API key: %s", e)
            return False
        if not key or key == self.client.api_key:
            log.warning("No new API key found on product page")
            return False
        log.info("Refreshed Target API key")
        self.client.api_key = key
        db.set_meta(self.conn, "api_key", key)
        return True

    # --- one product ------------------------------------------------------
    def check_product(self, product: Product) -> None:
        """Check one product, log it, record transitions, alert. Raises RateLimited."""
        state = db.get_state(self.conn, product.tcin)
        now = self.clock()
        if state and state["skip_until_utc"] and parse_iso(state["skip_until_utc"]) > now:
            log.info("%-30s skipped (backing off after errors)", product.name)
            return

        avail, error, http_status = None, None, None
        try:
            try:
                avail = self.client.check(product.tcin, product.url)
            except BadApiKey:
                if not self._refresh_key(product):
                    raise
                self.sleep(random.uniform(*GAP_BETWEEN_PRODUCTS))
                avail = self.client.check(product.tcin, product.url)
        except RateLimited as e:
            self._log_check(product, now, None, None, e.http_status, str(e))
            self.conn.commit()
            raise
        except TargetError as e:
            error, http_status = str(e), e.http_status

        in_stock = avail.in_stock if avail else None
        status = avail.status if avail else None
        if avail:
            http_status = avail.http_status
            if in_stock is None:
                error = f"unrecognised availability status: {status!r}"

        now = self.clock()
        self._log_check(product, now, in_stock, status, http_status, error)

        if in_stock is None:
            errors = (state["consecutive_errors"] if state else 0) + 1
            skip = backoff_seconds(errors, self.settings.interval_seconds)
            db.upsert_state(
                self.conn, product.tcin, product=product.name, url=product.url,
                consecutive_errors=errors,
                skip_until_utc=iso_utc(now + timedelta(seconds=skip)) if skip else None,
            )
            self.conn.commit()
            log.warning("%-30s check failed (%d in a row): %s", product.name, errors, error)
            return

        new = "yes" if in_stock else "no"
        old = state["in_stock"] if state else None
        db.upsert_state(
            self.conn, product.tcin, product=product.name, url=product.url,
            in_stock=new, last_definite_utc=iso_utc(now),
            consecutive_errors=0, skip_until_utc=None,
        )

        if old is None:
            self.conn.commit()
            log.info("%-30s first check: %s (%s)", product.name,
                     "IN STOCK" if in_stock else "out of stock", status)
            return
        if old == new:
            self.conn.commit()
            log.info("%-30s %s (%s)", product.name, "IN STOCK" if in_stock else "out of stock", status)
            return

        prev_seen = parse_iso(state["last_definite_utc"]) if state["last_definite_utc"] else None
        tid = db.insert_transition(
            self.conn,
            ts_pt=iso_pt(now), ts_utc=iso_utc(now),
            product=product.name, tcin=product.tcin, url=product.url,
            new_state="in_stock" if in_stock else "out_of_stock",
            prev_seen_pt=iso_pt(prev_seen) if prev_seen else None,
            prev_seen_utc=iso_utc(prev_seen) if prev_seen else None,
        )
        self.conn.commit()
        log.info("%-30s TRANSITION -> %s at %s", product.name,
                 "IN STOCK" if in_stock else "OUT OF STOCK", pretty_pt(now))

        if in_stock:
            self._alert(tid, product, now)

    def _alert(self, transition_id: int, product: Product, when: datetime) -> None:
        priority = choose_priority(product.priority, when)
        if self.dry_run:
            log.info("[dry-run] would send Pushover (priority %d) for %s", priority, product.name)
            return
        try:
            priority = self.notifier.send_restock(product.name, product.url, product.priority, when)
            db.mark_notified(self.conn, transition_id, True, priority, None)
            log.info("Pushover sent (priority %d) for %s", priority, product.name)
        except Exception as e:  # never let an alert failure stop monitoring
            db.mark_notified(self.conn, transition_id, False, priority, str(e))
            log.error("Pushover FAILED for %s: %s", product.name, e)
        self.conn.commit()

    def _log_check(self, product, when, in_stock, status, http_status, error):
        db.insert_check(
            self.conn,
            ts_pt=iso_pt(when), ts_utc=iso_utc(when),
            product=product.name, tcin=product.tcin, url=product.url,
            in_stock=None if in_stock is None else ("yes" if in_stock else "no"),
            status=status, http_status=http_status, error=error,
        )

    # --- one pass over every product -------------------------------------
    def run_cycle(self, products: List[Product]) -> None:
        paused = self.paused_until()
        if paused and paused > self.clock():
            log.info("Paused after rate limiting until %s", pretty_pt(paused))
            return
        # High-priority items first; shuffle within each group so the request
        # pattern isn't identical every cycle.
        high = [p for p in products if p.priority == "high"]
        normal = [p for p in products if p.priority != "high"]
        random.shuffle(high)
        random.shuffle(normal)
        for i, product in enumerate(high + normal):
            if _stop.is_set():
                return
            if i:
                self.sleep(random.uniform(*GAP_BETWEEN_PRODUCTS))
            try:
                self.check_product(product)
            except RateLimited as e:
                self._pause(e)
                return
        db.set_meta(self.conn, "pause_seconds", "0")


def run(args) -> int:
    settings, products = load_config(args.products)
    conn = db.connect(args.db)
    api_key = os.environ.get("TARGET_API_KEY") or db.get_meta(conn, "api_key") or DEFAULT_API_KEY
    client = TargetClient(api_key=api_key, endpoint=settings.endpoint,
                          zip_code=settings.zip, state=settings.state, store_id=settings.store_id)
    notifier = Pushover()
    if not notifier.configured and not args.dry_run:
        log.warning("PUSHOVER_TOKEN / PUSHOVER_USER not set: checks will be logged but no alerts sent")
    monitor = Monitor(conn, client, notifier, settings, dry_run=args.dry_run)

    deadline = time.monotonic() + args.duration if args.duration else None
    if args.start_jitter:
        _stop.wait(random.uniform(0, args.start_jitter))

    log.info("Monitoring %d products every ~%ds (+/-%ds). DB: %s",
             len(products), settings.interval_seconds, settings.jitter_seconds, args.db)
    while not _stop.is_set():
        started = time.monotonic()
        try:
            settings, products = load_config(args.products)  # pick up edits live
            monitor.settings = settings
        except (OSError, ValueError) as e:
            log.error("Could not reload %s, keeping previous list: %s", args.products, e)
        monitor.run_cycle(products)
        if args.once:
            break
        wait = settings.interval_seconds + random.uniform(-settings.jitter_seconds, settings.jitter_seconds)
        wait = max(60.0, wait - (time.monotonic() - started))
        if deadline and time.monotonic() + wait > deadline:
            break
        _stop.wait(wait)
    conn.close()
    return 0


def check_one(url: str) -> int:
    client = TargetClient(api_key=os.environ.get("TARGET_API_KEY") or DEFAULT_API_KEY)
    tcin = extract_tcin(url)
    try:
        a = client.check(tcin, url)
    except TargetError as e:
        print(f"TCIN {tcin}: ERROR {e}")
        return 1
    label = {True: "IN STOCK", False: "OUT OF STOCK", None: "UNKNOWN"}[a.in_stock]
    print(f"TCIN {tcin}: {label} (status={a.status}, http={a.http_status})")
    return 0


def test_notify(priority: int) -> int:
    n = Pushover()
    n.send("Target monitor test", f"Test notification, sent {pretty_pt(now_utc())}.",
           "https://www.target.com", "Open Target", priority)
    print("Sent.")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--products", default=os.path.join(HERE, "products.json"))
    ap.add_argument("--db", default=os.environ.get("STOCK_DB", os.path.join(HERE, "stock.db")))
    ap.add_argument("--once", action="store_true", help="one pass over all products, then exit")
    ap.add_argument("--duration", type=int, default=0, help="exit after about this many seconds")
    ap.add_argument("--start-jitter", type=int, default=0, help="random delay (s) before the first pass")
    ap.add_argument("--dry-run", action="store_true", help="log everything, send no notifications")
    ap.add_argument("--check", metavar="URL", help="print one product's availability and exit")
    ap.add_argument("--test-notify", action="store_true", help="send a test Pushover message")
    ap.add_argument("--test-priority", type=int, default=0, choices=[0, 2])
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )
    # Log lines in Pacific time regardless of the server's timezone.
    logging.Formatter.converter = lambda *_: datetime.now(PT).timetuple()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: _stop.set())

    if args.check:
        return check_one(args.check)
    if args.test_notify:
        return test_notify(args.test_priority)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
