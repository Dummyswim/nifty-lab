"""Next-30-minute movement forecast (plan S4) and its SKIP/OK verdict (plan 10.2).

log(realised variance over the next 30 one-minute bars) = b0 + b1 log(past-30 realised variance)
                                                         + b2 log(VIX-implied 30-min variance) + b3 tod_mean
Features at minute t use bars <= t only. The model also stores, from its training rows, the median 30-min
range and P(range >= 20/30/40) by forecast bin, so a forecast can be read in index points.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

K = 30
TRADING_MIN = 252 * 375
THRESH = (20, 30, 40)
NBINS = 20
SKIP_QUINTILES = (1, 2)  # plan 10.2 as first decided (7 Dec): SKIP in quintiles 1-2 of the last 20 sessions
SKIP_P40 = 0.35          # plan 10.2 as revised (8 Dec): SKIP when forecast P(30-min range >= 40) < 35 %,
                         # the boundary between S4 quintiles 2 (31 %) and 3 (40 %) on pre-seal data


def frame(nifty: pd.DataFrame, vix: pd.DataFrame, targets: bool = True, full_only: bool = True) -> pd.DataFrame:
    """Per-minute features (and forward targets) where NIFTY and VIX both have bars.
    full_only keeps complete sessions (>= 360 bars) for research; the live readout passes False so the
    session in progress is kept."""
    v = vix[["ts", "close"]].rename(columns={"close": "vix"})
    df = nifty.merge(v, on="ts", how="inner")
    if full_only:
        df = df[df.groupby("day").close.transform("size") >= 360]
    df = df.reset_index(drop=True)
    g = df.groupby("day")
    df["r"] = g.close.diff()
    df["pv"] = df.r.pow(2).groupby(df.day).transform(lambda s: s.rolling(K, min_periods=K).sum())
    df["iv"] = (df.close * df.vix / 100) ** 2 / TRADING_MIN * K
    df["bucket"] = (df.mins + 9 * 60 + 15) // 30 * 30
    # early-session inputs (09:20-09:44, before 30 bars exist): today's variance so far scaled to 30 bars,
    # the previous session's last-30-minute variance, and the opening gap
    k = g.cumcount()  # number of 1m changes so far today
    df["pv_sofar"] = df.r.pow(2).groupby(df.day).cumsum() * K / k.where(k > 0)
    last = df.groupby("day").agg(pv_last=("pv", "last"), c_last=("close", "last"), o_first=("open", "first"))
    last["pv_prev"] = last.pv_last.shift(1)
    last["gap"] = (last.o_first - last.c_last.shift(1)).abs()
    df = df.join(last[["pv_prev", "gap"]], on="day")
    if targets:
        df["fv"] = g.r.transform(lambda s: (s ** 2)[::-1].rolling(K, min_periods=K).sum()[::-1].shift(-1))
        df["fmove"] = g.close.shift(-K) - df.close
        hi = g.high.transform(lambda s: s[::-1].rolling(K, min_periods=K).max()[::-1].shift(-1))
        lo = g.low.transform(lambda s: s[::-1].rolling(K, min_periods=K).min()[::-1].shift(-1))
        df["frange"] = hi - lo
    return df


def rows(df: pd.DataFrame) -> pd.DataFrame:
    """Rows S4 fits and scores on: 09:30-15:00 decisions with positive past and future variance."""
    d = df[df.mins.between(15, 345) & df.fv.notna()]
    return d[(d.pv > 0) & (d.fv > 0)].copy()


EARLY_MINS = (5, 29)  # 09:20-09:44
EARLY_R2_MIN = 0.30   # switched on only if OOS R2 on the S4 split reaches this (fixed 8 Dec before fitting)


def early_rows(df: pd.DataFrame) -> pd.DataFrame:
    d = df[df.mins.between(*EARLY_MINS) & df.fv.notna()]
    return d[(d.pv_sofar > 0) & (d.fv > 0) & (d.pv_prev > 0) & d.gap.notna()].copy()


@dataclass
class Model:
    coef: list[float]
    tod: dict[int, float]
    bins: list[float]                    # forecast bin edges (log variance)
    table: dict[str, list[float]] = field(default_factory=dict)  # per bin: median range, P(range>=X)
    trained_on: str = ""
    kind: str = "main"  # main: 30 bars of history; early: 09:20-09:44 inputs

    def _X(self, d: pd.DataFrame) -> np.ndarray:
        tod_mean = float(np.mean(list(self.tod.values())))
        t = d.bucket.map({int(k): v for k, v in self.tod.items()}).fillna(tod_mean)
        if self.kind == "early":
            return np.c_[np.ones(len(d)), np.log(d.pv_sofar), np.log(d.pv_prev), np.log1p(d.gap),
                         np.log(d.iv), t]
        return np.c_[np.ones(len(d)), np.log(d.pv), np.log(d.iv), t]

    def predict(self, d: pd.DataFrame) -> np.ndarray:
        """Forecast log realised variance of the next 30 minutes."""
        return self._X(d) @ np.asarray(self.coef)

    def read(self, pred: np.ndarray | float) -> pd.DataFrame:
        """Forecast -> median 30-min range and P(range >= 20/30/40), from the training bins."""
        i = np.clip(np.searchsorted(self.bins, np.atleast_1d(pred)) - 1, 0, len(self.bins) - 2)
        return pd.DataFrame({k: np.asarray(v)[i] for k, v in self.table.items()})

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=1))

    @classmethod
    def load(cls, path: Path) -> "Model":
        m = json.loads(Path(path).read_text())
        m["tod"] = {int(k): v for k, v in m["tod"].items()}
        return cls(**m)


def fit(tr: pd.DataFrame, kind: str = "main") -> Model:
    tr = tr.assign(lfv=np.log(tr.fv))
    tod = tr.groupby("bucket").lfv.mean()
    m = Model(coef=[0, 0, 0, 0], tod={int(k): float(v) for k, v in tod.items()}, bins=[], kind=kind)
    m.coef = [float(x) for x in np.linalg.lstsq(m._X(tr), tr.lfv, rcond=None)[0]]
    p = m.predict(tr)
    edges = np.quantile(p, np.linspace(0, 1, NBINS + 1))
    edges[0], edges[-1] = -np.inf, np.inf
    b = np.clip(np.searchsorted(edges, p) - 1, 0, NBINS - 1)
    t = pd.DataFrame({"b": b, "frange": tr.frange.to_numpy()})
    m.bins = [float(x) for x in edges]
    m.table = {"range_med": t.groupby("b").frange.median().reindex(range(NBINS)).tolist()}
    for x in THRESH:
        m.table[f"p_ge_{x}"] = t.groupby("b").frange.apply(lambda s: (s >= x).mean()).reindex(range(NBINS)).tolist()
    m.trained_on = f"{tr.day.min().date()}..{tr.day.max().date()} ({tr.day.nunique()} sessions)"
    return m


def split(d: pd.DataFrame, frac: float = 2 / 3):
    days = sorted(d.day.unique())
    cut = days[int(len(days) * frac)]
    return d[d.day < cut], d[d.day >= cut]


def r2(model: Model, te: pd.DataFrame) -> float:
    y = np.log(te.fv)
    return float(1 - ((y - model.predict(te)) ** 2).sum() / ((y - y.mean()) ** 2).sum())


def quintile_table(model: Model, te: pd.DataFrame) -> pd.DataFrame:
    te = te.assign(pred=model.predict(te))
    te["q"] = pd.qcut(te.pred, 5, labels=False) + 1
    return te.groupby("q").agg(range_med=("frange", "median"), abs_move=("fmove", lambda x: x.abs().mean()),
                               p_ge_40=("frange", lambda x: (x >= 40).mean()))


def quintile_edges(pred_recent: np.ndarray) -> np.ndarray:
    """Quintile cut points of forecasts over a reference window (the last 20 sessions, live)."""
    return np.quantile(pred_recent, [0.2, 0.4, 0.6, 0.8])


def verdict(pred: float, edges: np.ndarray) -> tuple[int, str]:
    """Quintile against the reference window and the original (7 Dec) relative verdict."""
    q = int(np.searchsorted(edges, pred, side="right")) + 1
    return q, ("SKIP" if q in SKIP_QUINTILES else "OK")


def verdict_abs(p_ge_40: float) -> str:
    """The live verdict (8 Dec): absolute probability of a 40-point 30-min range."""
    return "SKIP" if p_ge_40 < SKIP_P40 else "OK"
