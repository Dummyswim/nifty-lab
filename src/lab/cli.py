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
    a = ap.parse_args(argv)

    if a.cmd == "snapshot":
        from lab.data import snapshot
        out = snapshot(a.asof)
        print(out)
        print(json.dumps(json.loads((out / "manifest.json").read_text()), indent=2))


if __name__ == "__main__":
    main()
