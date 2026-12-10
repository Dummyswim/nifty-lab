"""`lab view`: a local browser page for the live readout (http://127.0.0.1:8765).

Reads what `lab watch` logs (data/shadow/<date>.jsonl) and, for minutes whose 30 minutes have passed,
the realised 30-min range from finalized NIFTY 1m bars in nifty_dev (read-only). Writes nothing,
places no orders, listens on 127.0.0.1 only. Start `lab watch` as usual; the page shows its output.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pandas as pd

from lab import data, labels, volfc

PAGE = Path(__file__).with_name("view.html")
K = 30            # minutes in the forecast horizon
STALE_S = 150     # no new row for this long during the session -> "watch not running?"
OPEN, FIRST, CLOSE = dt.time(9, 15), dt.time(9, 45), dt.time(15, 31)


def realised_range(bars: pd.DataFrame) -> pd.Series:
    """Range (max high - min low) of the K bars after each bar, same day; NaN until all K exist.
    Same definition as volfc.frame's `frange` (bars t+1 .. t+K)."""
    b = bars.sort_values("ts").reset_index(drop=True)
    day = b.ts.dt.normalize()
    out = pd.Series(np.nan, index=b.index)
    for _, idx in b.groupby(day).groups.items():
        g = b.loc[idx]
        hi = g.high[::-1].rolling(K, min_periods=K).max()[::-1].shift(-1)
        lo = g.low[::-1].rolling(K, min_periods=K).min()[::-1].shift(-1)
        out.loc[idx] = (hi - lo).to_numpy()
    return pd.Series(out.to_numpy(), index=b.ts)


H_DIR = 60        # default exit's max hold: a direction outcome is known at most 61 bars after the readout


def direction_outcomes(bars: pd.DataFrame, day: dt.date) -> pd.DataFrame:
    """Per readout minute of `day`: did long / short reach the +20 floor before the -10 stop (default exit,
    same call as the nightly scorer)? Only minutes whose outcome is final: 61 bars later, or the session is over."""
    b = data.with_session_cols(bars.sort_values("ts"))
    g = b[b.day == pd.Timestamp(day)].reset_index(drop=True)
    if len(g) < 2:
        return pd.DataFrame(columns=["ts", "hit_long", "hit_short"])
    out = None
    for side, k in ((1, "long"), (-1, "short")):
        r = labels.floor_lock_trail_day(g, A=20, S=10, D=10, H=H_DIR, side=side)
        r = pd.DataFrame({"ts": g.ts.to_numpy()[r.i.to_numpy()], f"hit_{k}": r.reached.to_numpy(bool)})
        out = r if out is None else out.merge(r, on="ts")
    over = g.mins.iloc[-1] >= 374
    return out[over | (out.ts + pd.Timedelta(minutes=H_DIR + 1) <= g.ts.iloc[-1])].reset_index(drop=True)


def lean_score(df: pd.DataFrame) -> dict:
    """Of minutes with a known outcome: how often the side the model leaned to reached +20, vs the other side.
    Skill would show as the first clearly above the second."""
    x = df.dropna(subset=["p_long", "p_short", "hit_long", "hit_short"])
    if x.empty:
        return {"minutes": 0, "leaned": None, "other": None}
    up = x.p_long >= x.p_short
    leaned = np.where(up, x.hit_long, x.hit_short).astype(float)
    other = np.where(up, x.hit_short, x.hit_long).astype(float)
    return {"minutes": int(len(x)), "leaned": float(leaned.mean()), "other": float(other.mean())}


def status(rows: list[dict], now: dt.datetime, day: dt.date) -> dict:
    """What the big tile says: OK / SKIP from the last row, or WAITING / STALE / CLOSED."""
    live = day == now.date()
    if not rows:
        if live and now.time() < FIRST:
            return {"state": "WAITING", "note": "first readout at 09:45 IST"}
        if live and now.time() <= CLOSE:
            return {"state": "STALE", "note": "no readout yet today: is `lab watch` running?"}
        return {"state": "CLOSED", "note": "no readouts logged for this day"}
    last = rows[-1]
    if live and now.time() <= CLOSE:
        at = dt.datetime.fromisoformat(last["logged_at"])
        age = (now - (at if at.tzinfo else at.replace(tzinfo=now.tzinfo))).total_seconds()
        if age > STALE_S:
            return {"state": "STALE", "note": f"last readout {int(age // 60)} min ago: is `lab watch` running?"}
        return {"state": last["verdict"], "note": ""}
    return {"state": "CLOSED", "note": f"session over; last verdict {last['verdict']}"}


def payload(rows: list[dict], bars: pd.DataFrame | None, now: dt.datetime, day: dt.date,
            sessions_logged: int, history: pd.DataFrame | None = None) -> dict:
    """Everything the page draws, as plain JSON. `history`: nightly-scored rows of earlier sessions."""
    have = bars is not None and len(bars)
    rr = realised_range(bars) if have else pd.Series(dtype=float)
    do = direction_outcomes(bars, day).set_index("ts") if have else pd.DataFrame(columns=["hit_long", "hit_short"])
    pts, drows = [], []
    for r in rows:
        t = pd.Timestamp(r["ts"])
        real = rr.get(t, np.nan)
        if r.get("in_window") and "p_long" in r:
            hl, hs = (bool(do.at[t, "hit_long"]), bool(do.at[t, "hit_short"])) if t in do.index else (None, None)
            drows.append({"p_long": r["p_long"], "p_short": r["p_short"], "hit_long": hl, "hit_short": hs})
        pts.append({"t": r["ts"][11:16], "p40": r["p_ge_40"], "p30": r["p_ge_30"], "range_med": r["range_med"],
                    "spot": r["spot"], "vix": r["vix"], "verdict": r["verdict"], "in_window": r["in_window"],
                    "real": None if pd.isna(real) else round(float(real), 2), "no_trade": r.get("no_trade", ""),
                    "p_long": r.get("p_long"), "p_short": r.get("p_short")})
    done = [p for p in pts if p["real"] is not None and p["in_window"]]
    by = {}
    for v in ("OK", "SKIP"):
        x = [p for p in done if p["verdict"] == v]
        by[v] = {"minutes": len(x), "hit40": (sum(p["real"] >= 40 for p in x) / len(x)) if x else None}
    return {"day": str(day), "now": now.strftime("%H:%M:%S"), "skip_p40": volfc.SKIP_P40,
            "status": status(rows, now, day), "last": pts[-1] if pts else None, "points": pts,
            "scored": {"minutes": len(done), "by_verdict": by,
                       "pred40": (sum(p["p40"] for p in done) / len(done)) if done else None,
                       "hit40": (sum(p["real"] >= 40 for p in done) / len(done)) if done else None},
            "sessions_logged": sessions_logged, "sessions_needed": 20,
            "direction": {"today": lean_score(pd.DataFrame(drows, columns=["p_long", "p_short", "hit_long", "hit_short"])),
                          "all": lean_score(_with_today(history, drows, day))}}


def _with_today(history: pd.DataFrame | None, drows: list[dict], day: dt.date) -> pd.DataFrame:
    cols = ["p_long", "p_short", "hit_long", "hit_short"]
    parts = [pd.DataFrame(drows, columns=cols)]
    if history is not None and len(history):
        h = history[(pd.to_datetime(history.ts).dt.date != day) & history.in_window.astype(bool)]
        parts.append(h[cols])
    return pd.concat(parts, ignore_index=True)


class _Source:
    """Reads the log every request and the bars at most every 20 s (one read-only connection)."""

    def __init__(self, day: str | None):
        self.fixed = dt.date.fromisoformat(day) if day else None
        self.shadow = data.DATA / "shadow"
        self._bars, self._bars_at, self._lock = None, 0.0, threading.Lock()

    def _day(self) -> dt.date:
        if self.fixed:
            return self.fixed
        today = data.ist_today()
        if (self.shadow / f"{today}.jsonl").exists() or data.ist_now().time() >= OPEN:
            return today
        logs = sorted(self.shadow.glob("*.jsonl"))
        return dt.date.fromisoformat(logs[-1].stem) if logs else today

    def bars(self) -> pd.DataFrame | None:
        with self._lock:
            if time.time() - self._bars_at > 20:
                try:
                    import psycopg
                    with psycopg.connect(data.db_url()) as c:
                        c.read_only = True
                        self._bars = data.live_bars(c, data.NIFTY, days=10)
                except Exception:
                    pass  # keep the last bars; the page still shows the forecast
                self._bars_at = time.time()
            return self._bars

    def get(self) -> dict:
        day = self._day()
        f = self.shadow / f"{day}.jsonl"
        rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []
        n = sum(1 for p in self.shadow.glob("*.jsonl")
                if any(json.loads(x).get("in_window") for x in p.read_text().splitlines() if x.strip()))
        sc = sorted((data.DATA / "scored").glob("*.parquet"))
        hist = pd.concat([pd.read_parquet(p) for p in sc], ignore_index=True) if sc else None
        return payload(rows, self.bars(), data.ist_now(), day, n, hist)


def serve(port: int = 8765, day: str | None = None, open_browser: bool = True) -> None:
    src = _Source(day)

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/api/today"):
                body, ctype = json.dumps(src.get()).encode(), "application/json"
            elif self.path in ("/", "/index.html"):
                body, ctype = PAGE.read_bytes(), "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    url = f"http://127.0.0.1:{port}/"
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
    except OSError as e:
        if e.errno != 98:
            raise
        print(f"lab view is already running at {url} -- open that in the browser.\n"
              f"To restart it, stop the old one first (Ctrl+C in its terminal, or: fuser -k {port}/tcp).\n"
              f"Do not stop `lab watch`: it makes the readouts the page shows.")
        raise SystemExit(1)
    print(f"lab view: {url}  (read-only; Ctrl+C to stop)")
    if open_browser:
        import webbrowser
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
