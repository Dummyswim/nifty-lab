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

from lab import data, volfc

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
            sessions_logged: int) -> dict:
    """Everything the page draws, as plain JSON."""
    rr = realised_range(bars) if bars is not None and len(bars) else pd.Series(dtype=float)
    pts = []
    for r in rows:
        t = pd.Timestamp(r["ts"])
        real = rr.get(t, np.nan)
        pts.append({"t": r["ts"][11:16], "p40": r["p_ge_40"], "p30": r["p_ge_30"], "range_med": r["range_med"],
                    "spot": r["spot"], "vix": r["vix"], "verdict": r["verdict"], "in_window": r["in_window"],
                    "real": None if pd.isna(real) else round(float(real), 2), "no_trade": r.get("no_trade", "")})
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
            "sessions_logged": sessions_logged, "sessions_needed": 20}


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
        return payload(rows, self.bars(), data.ist_now(), day, n)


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

    httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://127.0.0.1:{port}/"
    print(f"lab view: {url}  (read-only; Ctrl+C to stop)")
    if open_browser:
        import webbrowser
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
