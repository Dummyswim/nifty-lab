"""`lab` command line."""
from __future__ import annotations

import argparse
import datetime as dt
import json


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="lab")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot", help="export nifty_dev (read-only) to data/snapshots/<asof>/")
    s.add_argument("--asof", default=str(dt.date.today()), help="last IST session date included")
    f = sub.add_parser("fit-volfc", help="fit the movement forecast on all pre-seal VIX sessions -> models/volfc.json")
    f.add_argument("--snapshot", default=None)
    w = sub.add_parser("watch", help="live movement forecast + SKIP/OK each minute (read-only)")
    w.add_argument("--once", action="store_true", help="print the latest readout and exit")
    v = sub.add_parser("validate", help="walk-forward harness")
    v.add_argument("--baseline", action="store_true", help="freeze the price-only baseline (docs/results/baseline.md)")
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
        if not a.baseline:
            ap.error("only --baseline for now; hypothesis runs go through the ledger")
        print(validate.run_baseline())
    elif a.cmd == "watch":
        from lab import watch
        watch.run(once=a.once)


if __name__ == "__main__":
    main()
