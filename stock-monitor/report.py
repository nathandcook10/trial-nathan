#!/usr/bin/env python3
"""Summarize restock patterns from the monitor's SQLite database.

  python report.py                     # everything
  python report.py --days 30           # last 30 days only
  python report.py --product switch    # products whose name contains "switch"
"""

import argparse
import os
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional

import db
from timeutil import human_duration, iso_utc, now_utc, parse_iso, pretty_pt, to_pt

HERE = os.path.dirname(os.path.abspath(__file__))
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@dataclass
class Episode:
    tcin: str
    product: str
    start: datetime             # first check that saw it in stock
    end: Optional[datetime]     # first check that saw it gone (None = still in stock)

    @property
    def seconds(self) -> Optional[float]:
        return (self.end - self.start).total_seconds() if self.end else None


def build_episodes(transitions) -> List[Episode]:
    """Pair each in-stock transition with the next out-of-stock one for the same item."""
    by_item = defaultdict(list)
    for t in transitions:
        by_item[t["tcin"]].append(t)
    episodes = []
    for tcin, rows in by_item.items():
        rows.sort(key=lambda r: r["ts_utc"])
        open_ep = None
        for r in rows:
            ts = parse_iso(r["ts_utc"])
            if r["new_state"] == "in_stock":
                open_ep = Episode(tcin, r["product"], ts, None)
                episodes.append(open_ep)
            elif open_ep is not None:
                open_ep.end = ts
                open_ep = None
    episodes.sort(key=lambda e: e.start)
    return episodes


def bar(n: int, top: int, width: int = 24) -> str:
    return "#" * max(1 if n else 0, round(width * n / top)) if top else ""


def fmt_hour(h: int) -> str:
    return f"{(h % 12) or 12}{'am' if h < 12 else 'pm'}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("STOCK_DB", os.path.join(HERE, "stock.db")))
    ap.add_argument("--days", type=int, help="only include the last N days")
    ap.add_argument("--product", help="case-insensitive substring filter on product name")
    args = ap.parse_args(argv)

    if not os.path.exists(args.db):
        print(f"No database at {args.db}. Run monitor.py first.")
        return 1
    conn = db.connect(args.db)

    where, params = [], []
    if args.days:
        where.append("ts_utc >= ?")
        params.append(iso_utc(now_utc() - timedelta(days=args.days)))
    if args.product:
        where.append("LOWER(product) LIKE ?")
        params.append(f"%{args.product.lower()}%")
    clause = ("WHERE " + " AND ".join(where)) if where else ""

    transitions = conn.execute(f"SELECT * FROM transitions {clause} ORDER BY ts_utc", params).fetchall()
    check_stats = conn.execute(
        f"""SELECT tcin, MAX(product) AS product, COUNT(*) AS n,
                   SUM(in_stock = 'yes') AS yes, SUM(in_stock IS NULL) AS failed,
                   MIN(ts_utc) AS first, MAX(ts_utc) AS last
            FROM checks {clause} GROUP BY tcin""",
        params,
    ).fetchall()
    # Latest name per item, so renamed products show their current name.
    names = {r["tcin"]: r["product"] for r in conn.execute(
        "SELECT tcin, product FROM checks WHERE id IN (SELECT MAX(id) FROM checks GROUP BY tcin)")}

    episodes = build_episodes(transitions)
    for e in episodes:
        e.product = names.get(e.tcin, e.product)

    total_checks = sum(r["n"] for r in check_stats)
    title = "TARGET RESTOCK REPORT"
    scope = f"last {args.days} days" if args.days else "all time"
    if args.product:
        scope += f", products matching '{args.product}'"
    print(f"{title}  ({scope})")
    print(f"Generated {pretty_pt(now_utc())}")
    if check_stats:
        first = min(parse_iso(r["first"]) for r in check_stats)
        last = max(parse_iso(r["last"]) for r in check_stats)
        print(f"Data: {total_checks:,} checks from {pretty_pt(first)} to {pretty_pt(last)}")
    print("=" * 72)

    if not episodes:
        print("\nNo restocks recorded yet. (The first check of each product sets its baseline;")
        print("a restock is an out-of-stock -> in-stock change after that.)")
        _print_check_table(check_stats, names)
        return 0

    # --- When do restocks happen? ------------------------------------------
    starts_pt = [to_pt(e.start) for e in episodes]
    by_dow = Counter(d.weekday() for d in starts_pt)
    by_hour = Counter(d.hour for d in starts_pt)
    top_dow, top_dow_n = by_dow.most_common(1)[0]
    top_hour, top_hour_n = by_hour.most_common(1)[0]

    print(f"\nRESTOCKS: {len(episodes)} across {len({e.tcin for e in episodes})} product(s)")
    print(f"  Most common day:  {DAYS[top_dow]} ({top_dow_n} of {len(episodes)})")
    print(f"  Most common hour: {fmt_hour(top_hour)}-{fmt_hour((top_hour + 1) % 24)} PT "
          f"({top_hour_n} of {len(episodes)})")

    print("\n  By day of week (PT)")
    top = max(by_dow.values())
    for d in range(7):
        print(f"    {DAYS[d][:3]}  {by_dow[d]:>4}  {bar(by_dow[d], top)}")

    print("\n  By hour of day (PT)")
    top = max(by_hour.values())
    for h in range(24):
        if by_hour[h]:
            print(f"    {fmt_hour(h):>4}  {by_hour[h]:>4}  {bar(by_hour[h], top)}")

    # --- Which products restock most? --------------------------------------
    per_item = defaultdict(list)
    for e in episodes:
        per_item[e.tcin].append(e)
    print("\nPRODUCTS BY RESTOCK COUNT")
    print(f"  {'Product':<32} {'Restocks':>8} {'Median lasted':>14} {'Longest':>10} {'Shortest':>10}")
    for tcin, eps in sorted(per_item.items(), key=lambda kv: (-len(kv[1]), names.get(kv[0], ""))):
        durations = [e.seconds for e in eps if e.seconds is not None]
        med = human_duration(statistics.median(durations)) if durations else "-"
        mx = human_duration(max(durations)) if durations else "-"
        mn = human_duration(min(durations)) if durations else "-"
        print(f"  {names.get(tcin, eps[0].product)[:32]:<32} {len(eps):>8} {med:>14} {mx:>10} {mn:>10}")

    # --- Every restock and how long it lasted ------------------------------
    print("\nEVERY RESTOCK (newest first)")
    print("  Durations run from the first in-stock check to the first out-of-stock check,")
    print("  so each is accurate to about one check interval (~5 min).")
    for e in reversed(episodes):
        if e.end:
            lasted = human_duration(e.seconds)
            tail = f"gone by {pretty_pt(e.end)}"
        else:
            lasted = f"{human_duration((now_utc() - e.start).total_seconds())}+"
            tail = "STILL IN STOCK"
        print(f"  {pretty_pt(e.start):<26} {e.product[:30]:<30} lasted {lasted:<10} {tail}")

    _print_check_table(check_stats, names)
    return 0


def _print_check_table(check_stats, names) -> None:
    if not check_stats:
        return
    print("\nCHECK HEALTH")
    print(f"  {'Product':<32} {'Checks':>7} {'In stock':>9} {'Failed':>7}")
    for r in sorted(check_stats, key=lambda r: names.get(r["tcin"], r["product"])):
        ok = r["n"] - r["failed"]
        pct = f"{100 * r['yes'] / ok:.1f}%" if ok else "-"
        print(f"  {names.get(r['tcin'], r['product'])[:32]:<32} {r['n']:>7} {pct:>9} {r['failed']:>7}")
    print("  ('In stock' = share of successful checks that found it available.)")


if __name__ == "__main__":
    sys.exit(main())
