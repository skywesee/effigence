"""
Effigence analytics — real energy history, derived from the sensor log.

WHY THIS EXISTS
---------------
`database.db` stores instantaneous samples (~1 Hz). It never stores *energy*.
To show "how much have I actually used, and what did it cost", you have to
integrate measured power over time. This module does that and materialises the
result into 5-minute buckets in its OWN database (`dashboard_history.db`), so:

  * brain.py's database.db is only ever read, never written;
  * queries stay fast no matter how long the boards have been running
    (1 Hz = ~86k rows/day, far too many to integrate on every page load).

THE OFFSET PROBLEM
------------------
The ACS712's zero point drifts — on 28 Nov it sat at ~2.68 A with nothing
plugged in, then fell to ~0.0 A within the same hour. A single global offset
would therefore invent ~615 W of phantom load for part of the day and hide real
load for the rest. So the offset is computed PER BUCKET: the 10th percentile of
that bucket's own readings is taken as "nothing on", and real load is measured
up from there. A percentile rather than the strict minimum keeps a single noisy
dip from dragging the baseline down.

A load that runs for an entire bucket is partly absorbed into that bucket's
baseline and so is under-counted. With 5-minute buckets that is a small error,
and it is the honest trade for a sensor with no stable zero.
"""

import os
import sqlite3
import datetime as dt

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DB = os.environ.get("EFFIGENCE_DB") or os.path.join(BASE_DIR, "database.db")
if not os.path.isabs(SRC_DB):
    SRC_DB = os.path.join(BASE_DIR, SRC_DB)
HIST_DB = os.environ.get("EFFIGENCE_HISTORY_DB") or os.path.join(BASE_DIR, "dashboard_history.db")
if not os.path.isabs(HIST_DB):
    HIST_DB = os.path.join(BASE_DIR, HIST_DB)

BUCKET_S = 300                 # 5-minute rollups
# The zero point must be taken over a LONG window. Using one bucket's own
# percentile meant any load running for most of those 5 minutes BECAME the
# baseline and was subtracted away — the sensor would read correctly for a
# minute then flatline at 0 W. A load has to run for hours to shift a 6-hour
# 1st percentile, while a genuine sensor re-zero downward still lands within
# minutes (the true zero can never be above the observed floor).
BASELINE_WINDOW_S = 6 * 3600
BASELINE_PCT = 0.01
MAX_GAP_S = 60                 # longer than this = boards were offline, don't integrate across
SUPPLY_VOLTAGE = 230.0
OFFSET_PERCENTILE = 0.10      # legacy, kept for the per-minute fallback
BASELINE_STEP_A = 0.8          # a floor moving more than this inside one bucket = sensor re-zero
NOISE_FLOOR_W = 8.0           # ACS712 noise with a stable zero is a few watts
TS_FMT = "%Y-%m-%d %H:%M:%S"


# --------------------------------------------------------------------------- #
# storage
# --------------------------------------------------------------------------- #
def _hist():
    con = sqlite3.connect(HIST_DB, timeout=5)
    con.row_factory = sqlite3.Row
    return con


def _src():
    con = sqlite3.connect("file:%s?mode=ro" % SRC_DB, uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    return con


def init():
    with _hist() as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS energy_bucket(
                bucket       TEXT PRIMARY KEY,   -- 'YYYY-MM-DD HH:MM:00', bucket start
                kwh          REAL NOT NULL,      -- integrated, offset-corrected
                avg_w        REAL NOT NULL,
                max_w        REAL NOT NULL,
                samples      INTEGER NOT NULL,
                seconds      REAL NOT NULL,      -- covered time (excludes gaps)
                offset_a     REAL NOT NULL,      -- the zero point used
                avg_temp     REAL,
                avg_humidity REAL,
                avg_light    REAL,
                occupied_frac REAL,
                relay_on_frac REAL,
                baseline_shift INTEGER DEFAULT 0
            )""")
        c.execute("CREATE INDEX IF NOT EXISTS ix_bucket ON energy_bucket(bucket)")
        c.execute("CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)")


def _meta_get(k, default=None):
    with _hist() as c:
        r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r["v"] if r else default


def _meta_set(k, v):
    with _hist() as c:
        c.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                  (k, str(v)))


# --------------------------------------------------------------------------- #
# integration
# --------------------------------------------------------------------------- #
def _bucket_of(ts):
    d = dt.datetime.strptime(ts, TS_FMT)
    return d.replace(second=(d.second // BUCKET_S) * BUCKET_S if BUCKET_S < 60 else 0,
                     minute=(d.minute // (BUCKET_S // 60)) * (BUCKET_S // 60)).strftime(TS_FMT)


def _percentile(sorted_vals, p):
    if not sorted_vals:
        return 0.0
    return sorted_vals[min(len(sorted_vals) - 1, int(len(sorted_vals) * p))]


def rebuild(since=None, full=False):
    """(Re)compute buckets from the raw log. Only touches buckets at/after
    `since`; the most recent bucket is always recomputed since it's still
    filling. Returns how many buckets were written."""
    init()
    if full:
        with _hist() as c:
            c.execute("DELETE FROM energy_bucket")
        since = None
    if since is None and not full:
        since = _meta_get("last_bucket")

    q = "SELECT timestamp, current, relay FROM smart_socket"
    args = ()
    if since:
        q += " WHERE timestamp >= ?"
        args = (since,)
    q += " ORDER BY timestamp"

    with _src() as c:
        rows = c.execute(q, args).fetchall()
        rq = "SELECT timestamp, temperature, humidity, light, motion FROM room_sensor"
        if since:
            rq += " WHERE timestamp >= ?"
        rq += " ORDER BY timestamp"
        room = c.execute(rq, args if since else ()).fetchall()

    if not rows:
        return 0

    # group raw samples by bucket
    groups = {}
    for r in rows:
        groups.setdefault(_bucket_of(r["timestamp"]), []).append(r)

    rgroups = {}
    for r in room:
        rgroups.setdefault(_bucket_of(r["timestamp"]), []).append(r)

    # Trailing-window baseline, computed in time order across all buckets.
    all_sorted = sorted(rows, key=lambda r: r["timestamp"])
    win = []            # (ts_epoch, current) for the trailing BASELINE_WINDOW_S
    win_i = 0
    baseline_at = {}    # bucket -> zero point to use
    for r in all_sorted:
        t = dt.datetime.strptime(r["timestamp"], TS_FMT).timestamp()
        win.append((t, float(r["current"] or 0)))
        while win and t - win[0][0] > BASELINE_WINDOW_S:
            win.pop(0)
        b = _bucket_of(r["timestamp"])
        if b not in baseline_at or len(win) % 97 == 0:    # refresh as the bucket fills
            vals = sorted(v for _, v in win)
            baseline_at[b] = _percentile(vals, BASELINE_PCT)
    win_i = win_i  # (kept for clarity)

    out = []
    for b, samples in groups.items():
        # --- work out the zero point for this bucket -------------------------
        # Normally the 10th percentile of the whole 5-minute bucket. But if the
        # sensor RE-ZEROED part-way through (it stepped 2.7 A -> 0.0 A at
        # 21:26 on 28 Nov), one offset for the bucket would score every
        # pre-step reading as ~565 W of load that never existed. So compare the
        # first and last minute: if the floor moved, fall back to a per-minute
        # offset for this bucket and flag it.
        by_min = {}
        for s_ in samples:
            by_min.setdefault(s_["timestamp"][:16], []).append(float(s_["current"] or 0))
        min_keys = sorted(by_min)
        min_off = {k: _percentile(sorted(v), OFFSET_PERCENTILE) for k, v in by_min.items()}

        currents = sorted(float(s_["current"] or 0) for s_ in samples)
        # long-window zero point; fall back to this bucket's own floor
        bucket_off = baseline_at.get(b, _percentile(currents, BASELINE_PCT))
        shifted = (len(min_keys) > 1 and
                   abs(min_off[min_keys[0]] - min_off[min_keys[-1]]) > BASELINE_STEP_A)
        # never let the zero point sit above this bucket's own floor: that would
        # subtract a real load away. The floor is the most the zero can be.
        own_floor = _percentile(currents, 0.02)
        bucket_off = min(bucket_off, own_floor)

        def offset_for(ts):
            return min_off[ts[:16]] if shifted else bucket_off

        kwh = 0.0
        secs = 0.0
        wsum = 0.0
        wmax = 0.0
        prev_t = prev_w = None
        relay_on = 0
        for s_ in samples:
            on = str(s_["relay"] or "").upper() == "ON"
            # an open relay cannot pass current: whatever the sensor reports is
            # offset, so it contributes no energy. This is physically certain.
            if not on:
                w = 0.0
            else:
                w = max(0.0, float(s_["current"] or 0) - offset_for(s_["timestamp"])) * SUPPLY_VOLTAGE
                if w < NOISE_FLOOR_W:
                    w = 0.0
            t = dt.datetime.strptime(s_["timestamp"], TS_FMT)
            if prev_t is not None:
                dtv = (t - prev_t).total_seconds()
                if 0 < dtv <= MAX_GAP_S:
                    kwh += (prev_w + w) / 2.0 * dtv / 3600.0 / 1000.0   # trapezoid, Wh->kWh
                    secs += dtv
            prev_t, prev_w = t, w
            wsum += w
            wmax = max(wmax, w)
            if on:
                relay_on += 1

        rs = rgroups.get(b, [])
        def avg(key):
            vals = [float(x[key]) for x in rs if x[key] is not None]
            return round(sum(vals) / len(vals), 2) if vals else None

        out.append((
            b, round(kwh, 6), round(wsum / len(samples), 1), round(wmax, 1),
            len(samples), round(secs, 1), round(bucket_off, 4),
            avg("temperature"), avg("humidity"), avg("light"),
            round(sum(1 for x in rs if x["motion"]) / len(rs), 3) if rs else None,
            round(relay_on / len(samples), 3),
            1 if shifted else 0,
        ))

    with _hist() as c:
        c.executemany("""
            INSERT INTO energy_bucket
              (bucket,kwh,avg_w,max_w,samples,seconds,offset_a,
               avg_temp,avg_humidity,avg_light,occupied_frac,relay_on_frac,baseline_shift)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(bucket) DO UPDATE SET
              kwh=excluded.kwh, avg_w=excluded.avg_w, max_w=excluded.max_w,
              samples=excluded.samples, seconds=excluded.seconds, offset_a=excluded.offset_a,
              avg_temp=excluded.avg_temp, avg_humidity=excluded.avg_humidity,
              avg_light=excluded.avg_light, occupied_frac=excluded.occupied_frac,
              relay_on_frac=excluded.relay_on_frac, baseline_shift=excluded.baseline_shift
        """, out)

    newest = max(g for g in groups)
    _meta_set("last_bucket", newest)      # recompute this one next time; it may still be filling
    return len(out)


# --------------------------------------------------------------------------- #
# queries
# --------------------------------------------------------------------------- #
def _range_start(period):
    now = dt.datetime.now()
    if period == "today":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "24h":
        return now - dt.timedelta(hours=24)
    if period == "week":
        return now - dt.timedelta(days=7)
    if period == "month":
        return now - dt.timedelta(days=30)
    return None   # all


def totals(period="today"):
    start = _range_start(period)
    q = "SELECT COALESCE(SUM(kwh),0) kwh, COALESCE(SUM(seconds),0) secs, COALESCE(MAX(max_w),0) peak_w, COUNT(*) n FROM energy_bucket"
    args = ()
    if start:
        q += " WHERE bucket >= ?"
        args = (start.strftime(TS_FMT),)
    with _hist() as c:
        r = c.execute(q, args).fetchone()
    return {"kwh": round(r["kwh"], 4), "seconds": r["secs"],
            "peak_w": round(r["peak_w"], 1), "buckets": r["n"]}


def series(period="today", granularity="auto"):
    """Bucketed series for the charts."""
    start = _range_start(period)
    if granularity == "auto":
        granularity = {"today": "15min", "24h": "hour", "week": "hour",
                       "month": "day"}.get(period, "day")
    keyexpr = {
        "5min":  "bucket",
        "15min": "substr(bucket,1,15)||'0:00'",
        "hour":  "substr(bucket,1,13)||':00:00'",
        "day":   "substr(bucket,1,10)",
    }.get(granularity, "substr(bucket,1,13)||':00:00'")

    q = ("SELECT %s AS k, SUM(kwh) kwh, AVG(avg_w) avg_w, MAX(max_w) max_w, "
         "AVG(avg_temp) temp, AVG(avg_humidity) humidity, AVG(avg_light) light, "
         "AVG(occupied_frac) occupied, SUM(seconds) secs "
         "FROM energy_bucket" % keyexpr)
    args = ()
    if start:
        q += " WHERE bucket >= ?"
        args = (start.strftime(TS_FMT),)
    q += " GROUP BY k ORDER BY k"
    with _hist() as c:
        rows = c.execute(q, args).fetchall()
    return [{
        "t": r["k"],
        "kwh": round(r["kwh"] or 0, 5),
        "avg_w": round(r["avg_w"] or 0, 1),
        "max_w": round(r["max_w"] or 0, 1),
        "temp": round(r["temp"], 2) if r["temp"] is not None else None,
        "humidity": round(r["humidity"], 1) if r["humidity"] is not None else None,
        "light": round(r["light"], 0) if r["light"] is not None else None,
        "occupied": round(r["occupied"], 3) if r["occupied"] is not None else None,
        "seconds": r["secs"],
    } for r in rows]


def hour_profile(period="week"):
    """Average draw by hour of day — 'when does this room use power'."""
    start = _range_start(period)
    q = ("SELECT CAST(substr(bucket,12,2) AS INTEGER) hr, SUM(kwh) kwh, AVG(avg_w) avg_w, "
         "AVG(occupied_frac) occupied FROM energy_bucket")
    args = ()
    if start:
        q += " WHERE bucket >= ?"
        args = (start.strftime(TS_FMT),)
    q += " GROUP BY hr ORDER BY hr"
    with _hist() as c:
        rows = c.execute(q, args).fetchall()
    by = {r["hr"]: r for r in rows}
    return [{
        "hour": h,
        "kwh": round(by[h]["kwh"], 5) if h in by else 0.0,
        "avg_w": round(by[h]["avg_w"] or 0, 1) if h in by else 0.0,
        "occupied": round(by[h]["occupied"] or 0, 3) if h in by else 0.0,
    } for h in range(24)]


def coverage():
    """What span the history actually covers."""
    with _hist() as c:
        r = c.execute("SELECT MIN(bucket) a, MAX(bucket) b, COUNT(*) n, "
                      "COALESCE(SUM(kwh),0) kwh, COALESCE(SUM(seconds),0) s "
                      "FROM energy_bucket").fetchone()
    return {"first": r["a"], "last": r["b"], "buckets": r["n"],
            "kwh_all_time": round(r["kwh"], 4), "seconds_measured": r["s"]}


if __name__ == "__main__":
    import json
    init()
    n = rebuild(full=True)
    print("rebuilt %d buckets" % n)
    print("coverage:", json.dumps(coverage(), indent=2))
    for p in ("today", "24h", "week", "all"):
        print("%-6s %s" % (p, totals(p)))
