"""Snapshots of nifty_dev (read-only) to Parquet, the seal guard, and session/expiry tables.

Futures (1m bars and ticks) are merged from two read-only sources: nifty_dev, and the main platform DB
`nifty` for the IST days nifty_dev did not record (26-27 Nov 2026; user decision 9 Dec). See fill_days().

A snapshot is cut at `asof` (inclusive, IST date) so it reproduces the same rows forever.
Price-only research loads index series through `load()`, which drops sessions on or after SEAL
unless `final=True`; every final read is appended to data/seal_log.jsonl.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
from pathlib import Path

import pandas as pd
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def ist_now() -> dt.datetime:
    """Wall-clock time in India: sessions, dates and the watch loop run on IST whatever the machine's zone."""
    return dt.datetime.now(IST)


def ist_today() -> dt.date:
    return ist_now().date()


ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("LAB_DATA", ROOT / "data"))
SEAL = pd.Timestamp("2026-09-01")
FORWARD = pd.Timestamp("2026-11-26")  # first recorded option session: the forward sample starts here
SEALED = {"nifty", "vix"}  # price-only inputs; forward data (options, futures) starts after SEAL by design

MAIN_DB = "nifty"  # main platform DB: second read-only source, futures days nifty_dev lacks
NIFTY = "kite:NSE:NIFTY 50"
VIX = "kite:NSE:INDIA VIX"

_BARS = """
select distinct on (bar_start_utc) (bar_start_utc at time zone 'Asia/Kolkata') ts, open, high, low, close, volume
from bars where instrument_id = %(iid)s and timeframe = '1m'
  and bar_start_utc < (%(end)s::timestamp at time zone 'Asia/Kolkata')
order by bar_start_utc, revision desc
"""
_FUT = """
select distinct on (b.instrument_id, bar_start_utc) b.instrument_id, (bar_start_utc at time zone 'Asia/Kolkata') ts,
       open, high, low, close, volume
from bars b join instruments i using (instrument_id)
where i.underlying = 'NIFTY' and i.instrument_type = %(kind)s and b.timeframe = '1m'
  and bar_start_utc < (%(end)s::timestamp at time zone 'Asia/Kolkata')
order by b.instrument_id, bar_start_utc, revision desc
"""
_OPT_BARS = _FUT.replace("i.instrument_type = %(kind)s", "i.instrument_type in ('CE', 'PE')")
_QUOTES = """
select t.instrument_id, date_trunc('minute', ts_exchange at time zone 'Asia/Kolkata') ts,
       count(*) n, avg(ask - bid) spread_avg,
       percentile_cont(0.5) within group (order by ask - bid) spread_med,
       avg((ask + bid) / 2) mid, avg(ltp) ltp, avg(bid_qty) bid_qty, avg(ask_qty) ask_qty
from ticks t join instruments i using (instrument_id)
where i.underlying = 'NIFTY' and i.instrument_type in ('CE', 'PE', 'FUT')
  and bid > 0 and ask > 0 and ask >= bid
  and ts_exchange < (%(end)s::timestamp at time zone 'Asia/Kolkata')
group by 1, 2
"""
_FUT_TICKS = """
select t.instrument_id, (ts_exchange at time zone 'Asia/Kolkata') ts, ltp, volume_traded, oi, bid, ask,
       bid_qty, ask_qty, last_qty, total_buy_qty, total_sell_qty
from ticks t join instruments i using (instrument_id)
where i.underlying = 'NIFTY' and i.instrument_type = 'FUT'
  and ts_exchange >= (%(start)s::timestamp at time zone 'Asia/Kolkata')
  and ts_exchange < (%(end)s::timestamp at time zone 'Asia/Kolkata')
"""
_CLOSES = "select instrument_id, session_date, close from session_closes where session_date <= %(asof)s"
_INSTR = """select instrument_id, tradingsymbol, instrument_type, expiry, strike, option_type, lot_size
            from instruments where underlying = 'NIFTY' and instrument_type in ('CE', 'PE', 'FUT')"""
_DEPTH = """select count(*) n from tick_depth
            where ts_exchange < (%(end)s::timestamp at time zone 'Asia/Kolkata')"""


def db_url() -> str:
    """LAB_DB_URL from the environment or .env. Never printed."""
    if url := os.environ.get("LAB_DB_URL"):
        return url
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("LAB_DB_URL="):
                return line.split("=", 1)[1].strip()
    raise RuntimeError("LAB_DB_URL not set: run scripts/create_lab_ro.sh")


def main_db_url() -> str:
    """Same read-only role (lab_ro) on the main platform DB."""
    from psycopg.conninfo import make_conninfo
    return make_conninfo(db_url(), dbname=MAIN_DB)


def fill_days(dev: pd.DataFrame, main: pd.DataFrame, ts: str = "ts") -> pd.DataFrame:
    """All rows of `dev`, plus the rows of `main` on IST days where `dev` has none; adds `source`.
    Never mixes the two sources within a day (their tick sampling differs: features should use the
    cumulative fields volume_traded / total_buy_qty / total_sell_qty, not tick counts)."""
    dev = dev.assign(source="nifty_dev")
    if main.empty:
        return dev.reset_index(drop=True)
    have = set(pd.to_datetime(dev[ts]).dt.normalize()) if len(dev) else set()
    extra = main[~pd.to_datetime(main[ts]).dt.normalize().isin(have)].assign(source=MAIN_DB)
    out = pd.concat([dev, extra], ignore_index=True) if len(dev) else extra.reset_index(drop=True)
    return out.sort_values([c for c in ("instrument_id", ts) if c in out.columns]).reset_index(drop=True)


def day_sources(df: pd.DataFrame, ts: str = "ts") -> dict[str, list[str]]:
    """{source: [IST days]} of a fill_days() frame."""
    d = df.assign(_d=pd.to_datetime(df[ts]).dt.normalize().dt.date.astype(str))
    return {k: sorted(g._d.unique()) for k, g in d.groupby("source")}


def _git_commit() -> str:
    try:
        return subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def _summary(df: pd.DataFrame, ts: str = "ts") -> dict:
    if df.empty:
        return {"rows": 0, "sessions": 0, "first": None, "last": None}
    d = pd.to_datetime(df[ts]).dt.normalize()
    return {"rows": int(len(df)), "sessions": int(d.nunique()),
            "first": str(d.min().date()), "last": str(d.max().date())}


def snapshot(asof: str, out: Path | None = None) -> Path:
    """Export everything up to and including IST date `asof` into data/snapshots/<asof>/."""
    import psycopg

    asof_d = dt.date.fromisoformat(asof)
    end = str(asof_d + dt.timedelta(days=1))
    out = Path(out or DATA / "snapshots" / asof)
    out.mkdir(parents=True, exist_ok=True)
    p = {"end": end, "asof": asof, "start": str(FORWARD.date())}
    man: dict = {"asof": asof, "created": ist_now().isoformat(timespec="seconds"),
                 "git": _git_commit(), "tables": {}}

    def q(c, sql, **kw):
        with c.cursor() as cur:
            cur.execute(sql, {**p, **kw})
            cols = [d.name for d in cur.description]
            return pd.DataFrame(cur.fetchall(), columns=cols)

    with psycopg.connect(db_url()) as c:
        c.read_only = True
        frames = {
            "nifty": q(c, _BARS, iid=NIFTY),
            "vix": q(c, _BARS, iid=VIX),
            "fut": q(c, _FUT, kind="FUT"),
            "fut_ticks": q(c, _FUT_TICKS),
            "opt_bars": q(c, _OPT_BARS),
            "quotes_1m": q(c, _QUOTES),
            "closes": q(c, _CLOSES),
            "instruments": q(c, _INSTR),
        }
        depth_rows = int(q(c, _DEPTH).n.iloc[0])
    with psycopg.connect(main_db_url()) as c:
        c.read_only = True
        main = {"fut": q(c, _FUT, kind="FUT"), "fut_ticks": q(c, _FUT_TICKS)}
    for name in ("fut", "fut_ticks"):
        frames[name] = fill_days(frames[name], main[name])
        man.setdefault("sources", {})[name] = day_sources(frames[name])
    for name, df in frames.items():
        for col in df.columns:  # numeric columns arrive as Decimal
            if df[col].dtype == object and len(df) and type(df[col].iloc[0]).__name__ == "Decimal":
                df[col] = df[col].astype(float)
        df.to_parquet(out / f"{name}.parquet", index=False)
        ts = "session_date" if name == "closes" else "ts"
        man["tables"][name] = _summary(df, ts) if ts in df.columns else {"rows": int(len(df))}
    inst = frames["instruments"]
    traded = set(frames["opt_bars"].instrument_id) if len(frames["opt_bars"]) else set()
    man["option_contracts"] = {k: int(inst[(inst.instrument_type == k) & inst.instrument_id.isin(traded)].shape[0])
                               for k in ("CE", "PE")}
    man["tick_depth_rows"] = depth_rows
    (out / "manifest.json").write_text(json.dumps(man, indent=2))
    return out


def latest_snapshot() -> Path:
    snaps = sorted((DATA / "snapshots").glob("*/manifest.json"))
    if not snaps:
        raise FileNotFoundError("no snapshot: run `lab snapshot`")
    return snaps[-1].parent


def _log_final(name: str, snap: Path, why: str) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA / "seal_log.jsonl", "a") as f:
        f.write(json.dumps({"at": ist_now().isoformat(timespec="seconds"), "table": name,
                            "snapshot": str(snap), "git": _git_commit(), "why": why}) + "\n")


def load(name: str, snap: Path | str | None = None, final: bool = False, why: str = "",
         forward: bool = False) -> pd.DataFrame:
    """Load a snapshot table. Sealed tables (nifty, vix) stop before SEAL unless final=True (logged).
    forward=True gives only the forward sample (>= FORWARD), for option-quote work, never for price-only models."""
    snap = Path(snap) if snap else latest_snapshot()
    df = pd.read_parquet(snap / f"{name}.parquet")
    if "ts" in df.columns:
        df["ts"] = pd.to_datetime(df["ts"])
    if name in SEALED:
        if forward:
            df = df[df["ts"] >= FORWARD]
        elif final:
            if not why:
                raise ValueError("final=True needs a reason (why=...)")
            _log_final(name, snap, why)
        else:
            df = df[df["ts"] < SEAL]
    return df.reset_index(drop=True)


def with_session_cols(df: pd.DataFrame) -> pd.DataFrame:
    """Add day and mins (0 = 09:15 bar), as the preview scripts did."""
    df = df.copy()
    df["day"] = df["ts"].dt.normalize()
    df["mins"] = df["ts"].dt.hour * 60 + df["ts"].dt.minute - (9 * 60 + 15)
    return df


def sessions(df: pd.DataFrame, min_bars: int = 360):
    """Yield (day, frame) for full sessions only (>= min_bars 1m bars)."""
    for d, g in df.groupby("day", sort=True):
        if len(g) >= min_bars:
            yield d, g.reset_index(drop=True)


def calendar(nifty: pd.DataFrame) -> pd.DataFrame:
    """Trading sessions seen in the NIFTY 1m bars, with bar counts."""
    d = nifty["ts"].dt.normalize()
    return d.value_counts().sort_index().rename_axis("day").reset_index(name="bars")


def expiries(instruments: pd.DataFrame) -> pd.DataFrame:
    """Recorded NIFTY option expiries (weekly and monthly) from the instruments table."""
    opt = instruments[instruments.instrument_type.isin(["CE", "PE"])]
    e = opt.groupby("expiry").agg(contracts=("instrument_id", "size")).reset_index()
    e["expiry"] = pd.to_datetime(e["expiry"])
    return e.sort_values("expiry").reset_index(drop=True)


_LIVE = """
select distinct on (bar_start_utc) (bar_start_utc at time zone 'Asia/Kolkata') ts, open, high, low, close
from bars where instrument_id = %(iid)s and timeframe = '1m' and finalized
  and bar_start_utc >= now() - %(days)s * interval '1 day'
order by bar_start_utc, revision desc
"""


def live_bars(conn, iid: str, days: int = 40) -> pd.DataFrame:
    """LIVE READOUT ONLY: finalized 1m bars of the last `days` calendar days, straight from nifty_dev.
    These rows feed the minute-by-minute readout and its logged forecasts; they are never written to a
    snapshot and never used to fit or test a price-only model (that goes through load() and the seal)."""
    with conn.cursor() as cur:
        cur.execute(_LIVE, {"iid": iid, "days": days})
        cols = [d.name for d in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)
    for c in ("open", "high", "low", "close"):
        df[c] = df[c].astype(float)
    df["ts"] = pd.to_datetime(df["ts"])
    return with_session_cols(df)
