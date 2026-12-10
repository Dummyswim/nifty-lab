"""`lab` command line."""
from __future__ import annotations

import argparse
import datetime as dt
import json


def main(argv: list[str] | None = None) -> None:
    from lab.data import ist_today
    ap = argparse.ArgumentParser(prog="lab")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot", help="export nifty_dev (read-only) to data/snapshots/<asof>/")
    s.add_argument("--asof", default=str(ist_today()), help="last IST session date included")
    f = sub.add_parser("fit-volfc", help="fit the movement forecast on all pre-seal VIX sessions -> models/volfc.json")
    f.add_argument("--snapshot", default=None)
    w = sub.add_parser("watch", help="live movement forecast + SKIP/OK each minute (read-only)")
    w.add_argument("--once", action="store_true", help="print the latest readout and exit")
    v = sub.add_parser("validate", help="walk-forward harness")
    v.add_argument("--baseline", action="store_true", help="freeze the price-only baseline (docs/results/baseline.md)")
    v.add_argument("--fit-live", action="store_true", help="fit the baseline on all pre-seal rows for the shadow readout")
    sc = sub.add_parser("score", help="score a session's watch log -> data/reports/<date>.md")
    sc.add_argument("--date", default=str(ist_today()), help="IST session date (default: today in IST)")
    vw = sub.add_parser("view", help="live readout in the browser, http://127.0.0.1:8765 (read-only)")
    vw.add_argument("--port", type=int, default=8765)
    vw.add_argument("--date", default=None, help="show a past IST session instead of today")
    vw.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)

    if a.cmd == "snapshot":
        from lab.data import snapshot
        out = snapshot(a.asof)
        print(out)
        print(json.dumps(json.loads((out / "manifest.json").read_text()), indent=2))
    elif a.cmd == "fit-volfc":
        from lab import data, volfc
        snap = a.snapshot or data.latest_snapshot()
        d = volfc.rows(volfc.frame(data.with_session_cols(data.load("nifty", snap)), data.load("vix", snap)))
        tr, te = volfc.split(d)
        print(f"S4 check: OOS R2 {volfc.r2(volfc.fit(tr), te):.3f} on the 2/3 split")
        m = volfc.fit(d)
        m.trained_on += f", snapshot {snap.name if hasattr(snap, 'name') else snap}"
        m.save(data.ROOT / "models" / "volfc.json")
        print("saved models/volfc.json:", m.trained_on, [round(c, 3) for c in m.coef])
    elif a.cmd == "validate":
        from lab import validate
        if a.fit_live:
            m = validate.fit_live()
            print("saved models/dir_%s.*" % m["name"], {k: v["last_day"] for k, v in m["sides"].items()})
        elif a.baseline:
            print(validate.run_baseline())
        else:
            ap.error("--baseline or --fit-live; hypothesis runs go through the ledger")
    elif a.cmd == "score":
        from lab import score
        print(score.run(a.date))
    elif a.cmd == "view":
        from lab import view
        view.serve(a.port, a.date, not a.no_browser)
    elif a.cmd == "watch":
        from lab import watch
        watch.run(once=a.once)


if __name__ == "__main__":
    main()
