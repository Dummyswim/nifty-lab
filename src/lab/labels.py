"""Trade labels on NIFTY 1m bars, in index points.

Decision at the close of bar i (09:30..14:44, i.e. mins 15..329), entry at the open of bar i+1.
On every bar the stop is checked first (on the bar's adverse extreme); a bar that opens through the
stop fills at its open. Then the favourable extreme updates the target / MFE; a new trailing-stop level
applies from the next bar. Trades still open at the horizon or the session's last bar exit at that close.

`floor_lock_trail` is the default exit (plan section 6); `triple_barrier` is kept for comparison with S1/S2.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from lab.data import sessions

DEC_FIRST, DEC_LAST = 15, 329  # minutes after 09:15: 09:30 .. 14:44


def decisions(mins: np.ndarray, n: int) -> np.ndarray:
    dec = np.where((mins >= DEC_FIRST) & (mins <= DEC_LAST))[0]
    return dec[dec + 1 < n]


def _arrays(g: pd.DataFrame):
    return tuple(g[k].to_numpy(float) for k in ("open", "high", "low", "close", "mins"))


def _walk(o, h, l, c, e, side, H, step):
    """Shared bar loop. `step(k, alive, fav, adv, opn, state)` resolves exits on bar k."""
    n = len(o)
    entry = o[e]
    st = {"done": np.zeros(len(e), bool), "pnl": np.zeros(len(e)), "held": np.zeros(len(e)),
          "out": np.zeros(len(e), int), "mfe": np.zeros(len(e)), "mae": np.zeros(len(e))}
    for k in range(H):
        j = e + k
        alive = (~st["done"]) & (j < n)
        if not alive.any():
            break
        jj = np.minimum(j, n - 1)
        fav = (h[jj] - entry) if side > 0 else (entry - l[jj])
        adv = (l[jj] - entry) if side > 0 else (entry - h[jj])  # signed, negative = against
        opn = (o[jj] - entry) * side
        alive = step(k, alive, fav, adv, opn, st)
        st["mfe"] = np.where(alive, np.maximum(st["mfe"], fav), st["mfe"])
        st["mae"] = np.where(alive, np.maximum(st["mae"], -adv), st["mae"])
        last = alive & ((k == H - 1) | (j == n - 1))
        st["pnl"][last] = ((c[jj] - entry) * side)[last]
        st["held"][last] = k + 1
        st["done"] |= last
    return st


def _exit(st, mask, pnl, k, out):
    st["pnl"][mask] = pnl[mask] if np.ndim(pnl) else pnl
    st["held"][mask] = k + 1
    st["out"][mask] = out
    st["done"] |= mask


def triple_barrier_day(g: pd.DataFrame, T: float, S: float, H: int, side: int) -> pd.DataFrame:
    o, h, l, c, m = _arrays(g)
    dec = decisions(m, len(o))
    e = dec + 1

    def step(k, alive, fav, adv, opn, st):
        stop = alive & (adv <= -S)
        _exit(st, stop, np.minimum(-S, opn), k, -1)
        alive = alive & ~stop
        st["mae"] = np.where(stop, np.maximum(st["mae"], -adv), st["mae"])
        tgt = alive & (fav >= T)
        _exit(st, tgt, T, k, 1)
        st["mfe"] = np.where(tgt, np.maximum(st["mfe"], fav), st["mfe"])
        return alive & ~tgt

    st = _walk(o, h, l, c, e, side, H, step)
    return pd.DataFrame({"i": dec, "side": side, "out": st["out"], "pnl": st["pnl"], "held": st["held"]})


def floor_lock_trail_day(g: pd.DataFrame, A: float, S: float, D: float, H: int, side: int,
                         mode: str = "lock") -> pd.DataFrame:
    """mode: lock (default exit: at +A the stop jumps to +A, then trails D behind the best price),
    trail (trail D after +A, may give back below A), fixed (exit at +A)."""
    o, h, l, c, m = _arrays(g)
    dec = decisions(m, len(o))
    e = dec + 1
    stop = np.full(len(e), -float(S))
    reached = np.zeros(len(e), bool)

    def step(k, alive, fav, adv, opn, st):
        nonlocal stop, reached
        hit = alive & (adv <= stop)
        _exit(st, hit, np.minimum(stop, opn), k, np.where(reached, 1, -1)[hit] if hit.any() else -1)
        alive = alive & ~hit
        if mode == "fixed":
            tg = alive & (fav >= A)
            _exit(st, tg, A, k, 1)
            reached |= tg
            alive = alive & ~tg
        mfe = np.where(alive, np.maximum(st["mfe"], fav), st["mfe"])
        reached |= alive & (mfe >= A)
        if mode == "lock":
            stop = np.where(reached, np.maximum(A, mfe - D), stop)
        elif mode == "trail":
            stop = np.where(reached, np.maximum(stop, mfe - D), stop)
        return alive

    st = _walk(o, h, l, c, e, side, H, step)
    return pd.DataFrame({"i": dec, "side": side, "reached": reached, "pnl": st["pnl"], "held": st["held"]})


def label(df: pd.DataFrame, fn, sides=(1, -1), **kw) -> pd.DataFrame:
    """Apply a *_day labeller to every full session of `df` (needs day/mins columns)."""
    out = []
    for d, g in sessions(df):
        for side in sides:
            r = fn(g, side=side, **kw)
            r.insert(0, "day", d)
            r["ts"] = g["ts"].to_numpy()[r["i"].to_numpy()]
            out.append(r)
    return pd.concat(out, ignore_index=True)


def triple_barrier(df, T, S, H, sides=(1, -1)):
    return label(df, triple_barrier_day, sides, T=T, S=S, H=H)


def floor_lock_trail(df, A=20, S=10, D=10, H=60, mode="lock", sides=(1, -1)):
    return label(df, floor_lock_trail_day, sides, A=A, S=S, D=D, H=H, mode=mode)
