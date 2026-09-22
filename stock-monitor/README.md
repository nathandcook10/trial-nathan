# Target stock monitor

Checks whether Target products are available online (ship-to-home) about every 5 minutes, logs every check to SQLite, and sends a Pushover alert when something comes back in stock.

**It only monitors and notifies.** It never logs in, adds to cart, or checks out. When you get an alert, you tap the link and buy the item yourself.

- Python 3.9+ with the standard library only, so there's nothing to `pip install`.
- One lightweight JSON request per product per check. That's the same availability call Target's own product page makes, so the monitor doesn't download the full page.
- It checks every 5 min ± up to 60 s, with 3–9 s between products. It never retries a failed request straight away:
  - A product that keeps failing backs off to 10, 20, 40 and then 60 min.
  - A `429` or `403` from Target pauses **all** checks for at least 15 min, doubling on repeats up to 4 h. It also honors `Retry-After`.
  - The config can't set an interval below 2 minutes.

## Files

| File | What it does |
|---|---|
| `products.json` | The products to watch. Edits are picked up on the next cycle without a restart. |
| `monitor.py` | The checker, logger and alerter. |
| `report.py` | The restock pattern report. |
| `target.py`, `notify.py`, `db.py`, `timeutil.py` | Supporting modules. |
| `test_monitor.py` | Offline tests: `python -m unittest -v`. |
| `deploy/` | The systemd unit and env file template for a VPS. |
| `../.github/workflows/stock-monitor.yml` | The GitHub Actions deployment. |

## 1. Configure products

```json
{
  "settings": { "zip": "94103", "state": "CA" },
  "products": [
    { "name": "Switch 2", "url": "https://www.target.com/p/.../-/A-12345678", "priority": "high" },
    { "name": "Some ETB", "url": "https://www.target.com/p/.../-/A-87654321", "priority": "normal" }
  ]
}
```

- `url`: paste it straight from your browser. The monitor reads the item number from `/A-12345678`. If the URL has `?preselect=NNNN` (a specific color or size), that variant is checked instead.
- `priority`: `high` or `normal`.
- `settings.zip` / `settings.state`: your shipping location. Online availability can vary by region.
- Optional settings: `interval_seconds` (default 300), `jitter_seconds` (default 60), and `store_id`.

## 2. Set up Pushover

1. Install Pushover on your phone and note your **User Key** from https://pushover.net.
2. Create an application at https://pushover.net/apps/build and note its **API Token**.
3. Export both, then send a test notification:
   ```bash
   export PUSHOVER_TOKEN=... PUSHOVER_USER=...
   python monitor.py --test-notify                   # normal priority
   python monitor.py --test-notify --test-priority 2 # critical: repeats until you acknowledge it
   ```

### Alert rules

| Product priority | 11pm–7am PT | 7am–11pm PT |
|---|---|---|
| high | **Critical** (Pushover emergency, priority 2) | Normal |
| normal | Normal | Normal |

- Only a change from out of stock to in stock sends an alert, and the alert links straight to the product page.
- A critical alert repeats every 60 s until you acknowledge it, for up to 30 min. You can change this with `PUSHOVER_EMERGENCY_RETRY` and `PUSHOVER_EMERGENCY_EXPIRE`.
- To make critical alerts break through Do Not Disturb or silent mode, enable **Critical Alerts** in the Pushover app's settings on iOS, or allow Pushover to override Do Not Disturb on Android.
- The first check of a new product only records a baseline. If the item is already in stock, you won't get an alert, because nothing changed.

## 3. Try it locally first

```bash
cd stock-monitor
python monitor.py --check "https://www.target.com/p/.../-/A-12345678"   # one-off, no DB, no alert
python monitor.py --once --dry-run                                     # one pass, logs to stock.db, no alerts
python report.py
```

Run `--check` on one of your real URLs before deploying. It should print `IN STOCK` or `OUT OF STOCK` along with Target's raw status. If it prints `UNKNOWN` or an error, see [Troubleshooting](#troubleshooting).

## 4. What gets logged

Everything goes into `stock.db`, a SQLite database.

- **`checks`**: one row per check.
  - Columns: `ts_pt` (for example `2026-09-22T01:14:07-07:00`), `ts_utc`, `product`, `tcin`, `url`, `in_stock` (`yes`/`no`), `status` (Target's raw value, such as `IN_STOCK`), `http_status` and `error`.
  - A failed check has `in_stock` set to NULL plus an error message. A failure is never recorded as out of stock, so network problems can't cause false restock alerts.
- **`transitions`**: one row per in-stock ↔ out-of-stock change.
  - `ts_pt`: the check that first saw the new state.
  - `prev_seen_pt`: the last check that still saw the old state. The real change happened somewhere between these two times.
  - `notified`, `notify_priority` and `notify_error` record what happened with the alert.

Some example queries:

```bash
sqlite3 stock.db "SELECT ts_pt, product, in_stock, status FROM checks ORDER BY id DESC LIMIT 20"
sqlite3 stock.db "SELECT ts_pt, product, new_state, prev_seen_pt, notified FROM transitions ORDER BY id DESC"
```

## 5. Restock report

```bash
python report.py              # all time
python report.py --days 30    # recent history only
python report.py --product switch
```

The report shows:

- the most common restock **day of week** and **hour** (PT), with histograms
- **products ranked by restock count**, with median, longest and shortest in-stock time
- **every restock episode** with how long it lasted, or `STILL IN STOCK`
- check health: the share of checks that found each product in stock, and how many checks failed

Durations are accurate to about one check interval (around 5 min).

---

## 6. Deploying it 24/7

Pick one of these two options.

| | **A. Cheap VPS** (recommended) | **B. GitHub Actions** |
|---|---|---|
| Cost | about $4–6/month, or $0 on Oracle Cloud's Always Free tier | $0, because this repo is public |
| Check cadence | a true 5 min ± jitter | 5 min ± jitter while a run is active; GitHub sometimes delays the start of scheduled runs, which leaves short gaps |
| Alert latency | real time | real time |
| Privacy | private | `products.json` and the history database are **public** (`stock-data` branch), because the repo is public |
| Risk | low | Target is more likely to block GitHub's shared datacenter IPs; GitHub also pauses scheduled workflows after 60 days with no repo activity |

### Option A: VPS with systemd

This works on any small Ubuntu or Debian box, such as Hetzner CX22, DigitalOcean's $4 droplet, Vultr, Lightsail, or Oracle Cloud Always Free. 512 MB of RAM is plenty.

1. **Create the server.** Choose Ubuntu 24.04, add your SSH key, and SSH in as root.
   ```bash
   apt update && apt install -y python3 git sqlite3
   timedatectl set-timezone America/Los_Angeles   # optional; logs and DB use PT regardless
   ```
2. **Get the code.**
   ```bash
   git clone https://github.com/nathandcook10/trial-nathan.git /opt/target-stock-monitor
   cd /opt/target-stock-monitor && git checkout claude/target-stock-monitor-qvdc5e   # or main once merged
   ```
3. **Create a service user and a data directory.**
   ```bash
   useradd --system --home /var/lib/stock-monitor --shell /usr/sbin/nologin stockmon
   mkdir -p /var/lib/stock-monitor && chown stockmon: /var/lib/stock-monitor
   ```
4. **Add your secrets.**
   ```bash
   cp stock-monitor/deploy/stock-monitor.env.example /etc/stock-monitor.env
   nano /etc/stock-monitor.env          # fill in PUSHOVER_TOKEN and PUSHOVER_USER
   chmod 600 /etc/stock-monitor.env
   ```
5. **Edit `stock-monitor/products.json`** with your real products and zip code. Then sanity-check one product:
   ```bash
   cd stock-monitor && python3 monitor.py --check "<one of your URLs>"
   ```
6. **Install and start the service.**
   ```bash
   cp deploy/stock-monitor.service /etc/systemd/system/
   systemctl daemon-reload
   systemctl enable --now stock-monitor
   journalctl -u stock-monitor -f        # watch it work (Ctrl-C to stop watching)
   ```
   From now on, systemd starts the monitor on boot and restarts it a minute after any crash.
7. **Use it day to day.**
   ```bash
   # Change products: edit products.json. It's re-read every cycle, so no restart is needed.
   sudo -u stockmon python3 /opt/target-stock-monitor/stock-monitor/report.py --db /var/lib/stock-monitor/stock.db
   # Update the code:
   cd /opt/target-stock-monitor && git pull && systemctl restart stock-monitor
   ```
8. **Optional: back up the database nightly.**
   ```bash
   echo '15 3 * * * stockmon sqlite3 /var/lib/stock-monitor/stock.db ".backup /var/lib/stock-monitor/backup.db"' > /etc/cron.d/stock-monitor-backup
   ```

### Option B: scheduled GitHub Action

The workflow is in `.github/workflows/stock-monitor.yml`. Here's how it works:

1. Each run restores `stock.db` from a `stock-data` branch.
2. It then monitors for about 55 minutes and pushes the updated database back to `stock-data`, along with a fresh `report.txt`.
3. A new run is queued every 15 minutes. The workflow's `concurrency` group holds each new run until the current one finishes, so coverage is nearly continuous. Alerts go out the moment a restock is seen.

To set it up:

1. **Add repository secrets.** Go to *Settings → Secrets and variables → Actions → New repository secret* and add `PUSHOVER_TOKEN` and `PUSHOVER_USER`. `TARGET_API_KEY` is optional.
2. **Edit `stock-monitor/products.json`** and commit it.
3. **Merge to the default branch.** GitHub only runs scheduled workflows from the default branch.
4. **Start the first run by hand.** Go to *Actions → Target stock monitor → Run workflow*. Watch the log for `IN STOCK` or `out of stock` lines. If you see `403` or `429`, Target is blocking GitHub's IPs, and you should use Option A.
5. **Read the report.** Open `report.txt` on the `stock-data` branch, or download `stock.db` from that branch and run `report.py` locally.

Things to know about this option:

- **Netlify:** this repo is also a Netlify site. The `stock-data` branch doesn't contain the site, so make sure Netlify's *Branch deploys* setting is **not** "All". The default, production branch only, is fine.
- **Privacy:** your Pushover secrets stay masked in logs, but because the repo is public, anyone can see which products you track and their history.
- **Inactivity:** GitHub disables scheduled workflows in a repo with no activity for 60 days. It emails you first, and you can re-enable the workflow from the Actions tab.
- **Repo size:** the database is force-pushed as a single commit, so the repo doesn't grow by one database copy every hour.

---

## Troubleshooting

- **`UNKNOWN` status or `unrecognised availability status`:** Target returned a status value the monitor doesn't know. The raw value is in the `status` column. Add it to `IN_STOCK_STATUSES` or `OUT_OF_STOCK_STATUSES` in `target.py`. These checks are logged as failures and never trigger alerts.
- **`API key rejected`:**
  - The monitor re-reads Target's public API key from one product page, at most once an hour.
  - If that doesn't fix it, open a product page in your browser, open DevTools → Network, and filter for `redsky`. Copy the `key=` value from any request and set it as `TARGET_API_KEY`.
- **`item not found (404)`:** the URL or item number is wrong, or the listing was removed.
- **Repeated `403`:** Target's bot protection is blocking your server's IP. The monitor already backs off automatically. Try a different VPS provider or region, and don't lower the interval.
- **Wrong availability for your area:** set `settings.zip` and `settings.state` in `products.json`.
