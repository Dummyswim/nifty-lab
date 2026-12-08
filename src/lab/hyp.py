"""Registered price-only tests (Gate B): H-B1, H-B2. Each checks the ledger first, writes
docs/results/<id>.md and appends one ledger line with its variant count.

Gate B trade rule (plan 7.4), checked in this order; the sealed holdout is opened only if all others pass:
net EV/trade > 0 at the cost, >= 100 trades, >= 60 % months positive, beats matched random (p < 0.05),
top-decile calibration error < 3 points, then positive on the sealed holdout.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from lab import data, features, labels, ledger, validate

A, S, D, H, COST = 20, 10, 10, 60, 5.5  # default exit, c30
SEED = 7


def flt_labels(n: pd.DataFrame) -> pd.DataFrame:
    lab = labels.floor_lock_trail(n, A=A, S=S, D=D, H=H)
    lab["out"] = np.where(lab.reached, 1, np.where(lab.pnl <= -S + 1e-9, -1, 0))
    return lab


def _dir_arrays(P: pd.DataFrame, k: str):
    w = P.pivot_table(index=["day", "i"], columns="side", values=[f"p_hit_{k}", "out"])
    hl, hs = w[("out", 1)] == 1, w[("out", -1)] == 1
    one = (hl ^ hs).to_numpy()
    score = (w[(f"p_hit_{k}", 1)] - w[(f"p_hit_{k}", -1)]).to_numpy()
    idx = w.index.to_frame(index=False)
    return idx[one].reset_index(drop=True), hl.to_numpy()[one].astype(int), score[one]


def direction_diff_ci(P_new: pd.DataFrame, P_base: pd.DataFrame, k: str, B: int = 1000) -> dict:
    """Direction AUC (new - base) on the same rows, with a day-blocked bootstrap 95 % CI."""
    i1, y1, s1 = _dir_arrays(P_new, k)
    i0, y0, s0 = _dir_arrays(P_base, k)
    m = i1.assign(j1=np.arange(len(i1))).merge(i0.assign(j0=np.arange(len(i0))), on=["day", "i"])
    j1, j0 = m.j1.to_numpy(), m.j0.to_numpy()
    y, a, b, days = y1[j1], s1[j1], s0[j0], m.day.to_numpy()
    assert (y == y0[j0]).all(), "new and base predictions must share outcomes (same rows, same label)"
    diff = roc_auc_score(y, a) - roc_auc_score(y, b)
    rng = np.random.default_rng(SEED)
    ud, inv = np.unique(days, return_inverse=True)
    groups = [np.where(inv == g)[0] for g in range(len(ud))]
    boots = []
    for _ in range(B):
        pick = np.concatenate([groups[g] for g in rng.integers(0, len(ud), len(ud))])
        if y[pick].min() == y[pick].max():
            continue
        boots.append(roc_auc_score(y[pick], a[pick]) - roc_auc_score(y[pick], b[pick]))
    lo, hi = np.quantile(boots, [0.025, 0.975])
    return {"new": roc_auc_score(y, a), "base": roc_auc_score(y, b), "diff": diff, "ci_lo": lo, "ci_hi": hi,
            "n": int(len(y)), "days": int(len(ud))}


def gate_b(P: pd.DataFrame, k: str) -> dict:
    tr = validate.simulate(P, f"ev_{k}", COST, H)
    r = validate.trade_report(tr)
    mr = validate.matched_random(P, tr, COST) if len(tr) else {"p_value": np.nan, "random_mean": np.nan}
    sk = validate.skill(P, k)
    cal_err = abs(sk["top_decile_pred"] - sk["top_decile_hit"]) * 100
    checks = {
        "net > 0": r.get("net_per_trade", -np.inf) > 0,
        ">= 100 trades": r["trades"] >= 100,
        ">= 60 % months +": r.get("months_positive", 0) >= 0.6,
        "beats random p < 0.05": bool(mr["p_value"] < 0.05),
        "top-decile calibration < 3 pts": cal_err < 3,
    }
    return {"trades": r, "random": mr, "skill": sk, "cal_err": cal_err, "checks": checks,
            "pre_holdout_pass": all(checks.values())}


def _fmt_gate(name: str, g: dict) -> list[str]:
    r = g["trades"]
    lines = [f"**{name}**: trades {r['trades']}"]
    if r["trades"]:
        lines[0] += (f", hit {r['hit']*100:.1f} %, net/trade {r['net_per_trade']:+.2f}, months + "
                     f"{r['months_positive']*100:.0f} %, matched random {g['random']['random_mean']:+.2f} "
                     f"(p {g['random']['p_value']:.2f})")
    lines[0] += f"; top-decile predicted {g['skill']['top_decile_pred']*100:.1f} % vs realised " \
                f"{g['skill']['top_decile_hit']*100:.1f} % (error {g['cal_err']:.1f} pts)"
    lines.append("")
    lines += [f"- {'PASS' if ok else 'fail'}: {c}" for c, ok in g["checks"].items()]
    lines.append(f"- {'not run' if not g['pre_holdout_pass'] else 'REQUIRED'}: positive on the sealed holdout "
                 f"(opened only if every check above passes)")
    return lines


def _write(hid: str, lines: list[str], verdict: str, variants: int, snap) -> str:
    path = data.ROOT / "docs" / "results" / f"{hid}.md"
    path.write_text("\n".join(lines) + "\n")
    ledger.record(hid, variants, f"docs/results/{hid}.md", verdict, snap.name, data._git_commit())
    return str(path)


def run_hb1(snap=None) -> str:
    h = ledger.require("H-B1", 2)
    snap = snap or data.latest_snapshot()
    n = data.with_session_cols(data.load("nifty", snap))
    feat = features.add_mtf(features.build(n))
    cols = features.FEATS + features.MTF
    sides = validate.dataset(feat, flt_labels(n), cols)
    P = validate.walk_forward(sides, cols, A, S, ev="means")
    P.to_parquet(data.DATA / "results" / "H-B1.parquet")
    base = pd.read_parquet(data.DATA / "results" / "baseline_FLT20S10H60.parquet")
    lines = [f"# H-B1 — {h['statement']}", "",
             f"Registered {h['registered']}; pass: {h['pass']}. Snapshot `{snap.name}`, commit `{data._git_commit()}`, "
             f"run {data.ist_today()} IST. **Variants: 2** (LightGBM, logistic); price-only budget 20 → see ledger. "
             f"Label: floor-lock-trail {A}/{S}/{D}/{H} min; cost {COST}; walk-forward 2024-09 → 2026-08 "
             f"({P.day.nunique()} sessions). Expected passes by luck at 5 %: 0.1.", "",
             "| Model | Direction AUC | Baseline | Δ | 95 % CI (day-blocked) | AUC (hit) | Magnitude AUC |",
             "|---|---|---|---|---|---|---|"]
    passed = False
    gates = {}
    for k, name in (("g", "LightGBM"), ("l", "Logistic")):
        dd = direction_diff_ci(P, base, k)
        sk, ds = validate.skill(P, k), validate.direction_split(P, k)
        lines.append(f"| {name} | {dd['new']:.3f} | {dd['base']:.3f} | {dd['diff']:+.3f} | "
                     f"{dd['ci_lo']:+.3f} … {dd['ci_hi']:+.3f} | {sk['auc']:.3f} | {ds['magnitude_auc']:.3f} |")
        gates[name] = gate_b(P, k)
        passed |= dd["new"] >= 0.54 and gates[name]["pre_holdout_pass"]
    lines += ["", "## Gate B trade rule", ""]
    for name, g in gates.items():
        lines += _fmt_gate(name, g) + [""]
    verdict = "pass" if passed else "fail"
    lines += [f"## Verdict: **{verdict.upper()}**", "",
              "Direction AUC must reach 0.54 and every Gate B check must pass." if not passed else
              "Passed pre-holdout checks: the sealed holdout test is next (logged in data/seal_log.jsonl)."]
    return _write("H-B1", lines, verdict, 2, snap)


def run_hb2(snap=None) -> str:
    h = ledger.require("H-B2", 2)
    snap = snap or data.latest_snapshot()
    n = data.with_session_cols(data.load("nifty", snap))
    v = data.load("vix", snap)
    feat = features.add_vix(features.build(n), v)
    lab = flt_labels(n)
    start = pd.Period("2026-03", "M")
    cols_new = features.FEATS + features.VIXF
    P_new = validate.walk_forward(validate.dataset(feat, lab, cols_new), cols_new, A, S, start=start, ev="means")
    P_base = validate.walk_forward(validate.dataset(feat, lab, features.FEATS), features.FEATS, A, S,
                                   start=start, ev="means")
    P_new.to_parquet(data.DATA / "results" / "H-B2.parquet")
    P_base.to_parquet(data.DATA / "results" / "H-B2_base.parquet")
    lines = [f"# H-B2 — {h['statement']}", "",
             f"Registered {h['registered']}; pass: {h['pass']}. Snapshot `{snap.name}`, commit `{data._git_commit()}`, "
             f"run {data.ist_today()} IST. **Variants: 2** (LightGBM, logistic). Rows: sessions with VIX "
             f"({feat.day.nunique()}); test months 2026-03 → 2026-08 ({P_new.day.nunique()} sessions), expanding "
             f"from 2025-11-27; baseline = same model on the 37 features, same rows. Label floor-lock-trail "
             f"{A}/{S}/{D}/{H}; cost {COST}.", "",
             "| Model | Direction AUC (+VIX) | Baseline (same rows) | Δ | 95 % CI (day-blocked) |", "|---|---|---|---|---|"]
    passed = False
    gates = {}
    for k, name in (("g", "LightGBM"), ("l", "Logistic")):
        dd = direction_diff_ci(P_new, P_base, k)
        lines.append(f"| {name} | {dd['new']:.3f} | {dd['base']:.3f} | {dd['diff']:+.3f} | "
                     f"{dd['ci_lo']:+.3f} … {dd['ci_hi']:+.3f} |")
        gates[name] = gate_b(P_new, k)
        passed |= dd["diff"] >= 0.02
    lines += ["", "Gate B trade rule on the +VIX model (informative; the registered pass is the AUC lift):", ""]
    for name, g in gates.items():
        lines += _fmt_gate(name, g) + [""]
    verdict = "pass" if passed else "fail"
    lines += [f"## Verdict: **{verdict.upper()}**", "",
              "Direction AUC lift must be ≥ +0.02 over the same-rows baseline." if not passed else
              "Lift ≥ +0.02: a candidate for Gate B only if its trade rule also passes."]
    return _write("H-B2", lines, verdict, 2, snap)


def run_hp1(snap=None, events_csv=None, variants: int = 1, note: str = "") -> str:
    """H-P1: long after a Balu 5m bar with high buy imbalance at a supply zone (events from the frozen
    engine, research/hp1/balu_events.py). Decision at the 5m bar's close, entry next 1m open, default exit."""
    h = ledger.require("H-P1", variants)
    snap = snap or data.latest_snapshot()
    n = data.with_session_cols(data.load("nifty", snap))
    ev = pd.read_csv(events_csv or data.DATA / "results" / "hp1_events.csv", parse_dates=["bar_start"])
    ev = ev[(ev.press_buy == 1) & (ev.loc_idx == 2)]
    ev["ts"] = ev.bar_start + pd.Timedelta(minutes=4)  # last 1m bar of the 5m bar = decision bar
    lab = flt_labels(n)
    lab = lab[lab.side == 1].merge(n[["ts", "mins"]], on="ts")
    e = lab.merge(ev[["ts", "fp_imb"]], on="ts")
    assert e.ts.max() < data.SEAL
    base_hit, base_pnl = lab.reached.mean(), lab.pnl.mean()
    # one position at a time per day, 60-min block
    trades, busy = [], {}
    for r in e.sort_values("ts").itertuples():
        if r.i <= busy.get(r.day, -1):
            continue
        trades.append(r)
        busy[r.day] = r.i + H
    tr = pd.DataFrame(trades)
    tr["net"] = tr.pnl - COST
    tr["out"] = np.where(tr.reached, 1, -1)
    tr["side"] = 1
    rep = validate.trade_report(tr)
    pool = lab.assign(slot=lab.mins // 30, side=1)
    mr = validate.matched_random(pool.assign(out=0), tr.assign(mins=tr.mins), COST, draws=1000, seed=SEED)
    rng = np.random.default_rng(SEED)
    grp = {k: g.reached.to_numpy() for k, g in pool.groupby(["day", "slot"])}
    need = tr.assign(slot=tr.mins // 30).groupby(["day", "slot"]).size()
    sims = np.zeros(1000)
    for k, m in need.items():
        sims += rng.choice(grp[k], size=(1000, m)).sum(axis=1)
    sims /= len(tr)
    p_hit = float((sims >= tr.reached.mean()).mean())
    # registered comparison: same 30-min slot on random pre-seal days (same-day picks leak the event's run-up)
    slot_pool = {k: (g.reached.to_numpy(), g.pnl.to_numpy()) for k, g in pool.groupby("slot")}
    need_s = tr.assign(slot=tr.mins // 30).groupby("slot").size()
    sh, sp = np.zeros(1000), np.zeros(1000)
    for k, m in need_s.items():
        rr, pp = slot_pool[k]
        j = rng.integers(0, len(rr), size=(1000, m))
        sh += rr[j].sum(axis=1)
        sp += pp[j].sum(axis=1)
    sh, sp = sh / len(tr), sp / len(tr) - COST
    p_tod_hit = float((sh >= tr.reached.mean()).mean())
    p_tod_net = float((sp >= tr.net.mean()).mean())
    checks = {"net > 0": rep["net_per_trade"] > 0, ">= 100 trades": rep["trades"] >= 100,
              ">= 60 % months +": rep["months_positive"] >= 0.6,
              "beats time-of-day-matched random p < 0.05": p_tod_net < 0.05}
    passed = all(checks.values())
    lines = [f"# H-P1 — {h['statement']}", "",
             f"Registered {h['registered']}; pass: {h['pass']}. Snapshot `{snap.name}`, commit `{data._git_commit()}`, "
             f"run {data.ist_today()} IST. **Variants: 1** (long after the event). Events: frozen `pine.balu_zone` v1 "
             f"on 5m, unchanged except `fp_at_zone_only=False`; event = press_buy (effort ≥ 1.3× its 20-bar average, "
             f"imbalance ≥ 0.50) on a bar located at a supply zone. Pre-seal sessions; decisions 09:30–14:44; "
             f"default exit floor {A} / stop {S} / trail {D} / {H} min; cost {COST}.", "",
             f"Events in the decision window: **{len(e)}** on {e.day.nunique()} sessions "
             f"({len(ev)} in all hours). Trades after one-at-a-time: **{len(tr)}**.", "",
             "| | Floor reached | Avg gross pts |", "|---|---|---|",
             f"| All long decisions (base) | {base_hit*100:.1f} % | {base_pnl:+.2f} |",
             f"| Event decisions | {e.reached.mean()*100:.1f} % | {e.pnl.mean():+.2f} |",
             f"| Trades | {tr.reached.mean()*100:.1f} % | {tr.pnl.mean():+.2f} |",
             f"| Time-of-day-matched random (same 30-min slot, random day) — registered | {sh.mean()*100:.1f} % "
             f"(p {p_tod_hit:.2f}) | {sp.mean() + COST:+.2f} (p {p_tod_net:.2f}) |",
             f"| Same-day, same-slot random (biased: includes the run-up that triggers the event) | "
             f"{sims.mean()*100:.1f} % (p {p_hit:.2f}) | {mr['random_mean'] + COST:+.2f} (p {mr['p_value']:.2f}) |", "",
             "## Gate B trade rule", "",
             f"Trades {rep['trades']}, net/trade {rep['net_per_trade']:+.2f}, months + {rep['months_positive']*100:.0f} %, "
             f"total without the best 3 days {rep['total_without_top3_days']:+.0f}.", ""]
    lines += [f"- {'PASS' if ok else 'fail'}: {c}" for c, ok in checks.items()]
    lines += ["- n/a: top-decile calibration (a rule, no probabilities)",
              f"- {'REQUIRED' if passed else 'not run'}: positive on the sealed holdout", "",
              f"## Verdict: **{'PASS' if passed else 'FAIL'}**"]
    if note:
        lines += ["", f"_Note: {note}_"]
    return _write("H-P1", lines, "pass" if passed else "fail", variants, snap)
