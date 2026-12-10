"""Pre-registration ledger: no test runs unless hypotheses.yml registers it, its date has come and
budget remains. Results are appended to docs/results/ledger.jsonl with the variant count."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import yaml

from lab.data import ist_today

ROOT = Path(__file__).resolve().parents[2]
HYP = ROOT / "hypotheses.yml"
LEDGER = ROOT / "docs" / "results" / "ledger.jsonl"


class NotRegistered(RuntimeError):
    pass


def registry(path: Path = HYP) -> dict:
    return yaml.safe_load(path.read_text())


def entries(ledger: Path = LEDGER) -> list[dict]:
    if not ledger.exists():
        return []
    return [json.loads(x) for x in ledger.read_text().splitlines() if x.strip()]


def _hyp(reg: dict, hid: str) -> dict:
    for h in reg["hypotheses"]:
        if h["id"] == hid:
            return h
    raise NotRegistered(f"{hid} is not in hypotheses.yml: register it before testing")


def require(hid: str, variants: int = 1, today: dt.date | None = None,
            path: Path = HYP, ledger: Path = LEDGER, look: str = "final", sessions: int | None = None) -> dict:
    """Raise unless `hid` may run `variants` more variants today. Returns the hypothesis.

    Gate C entries with `looks` (hypotheses.yml header): look="interim" needs `sessions` >= its session count,
    at most once; look="final" also needs `sessions` >= the final count, and no earlier futility stop."""
    reg = registry(path)
    h = _hyp(reg, hid)
    today = today or ist_today()
    looks = h.get("looks") or {}
    if look not in ("interim", "final") or (look == "interim" and "interim" not in looks):
        raise NotRegistered(f"{hid}: look '{look}' is not registered")
    if looks:
        if sessions is None or sessions < looks[look]["sessions"]:
            raise NotRegistered(f"{hid}: {look} look needs {looks[look]['sessions']} sessions, have {sessions}")
        done = [e for e in entries(ledger) if e["id"] == hid]
        if any(e.get("look") == look for e in done):
            raise NotRegistered(f"{hid}: {look} look already run")
        if look == "final" and any(e.get("look") == "interim" and e["verdict"] in ("pass", "futility") for e in done):
            raise NotRegistered(f"{hid}: stopped at the interim look")
    if look == "final":
        early = h.get("earliest_test")
        if early is None:
            raise NotRegistered(f"{hid} has no test date (runs only with a candidate)")
        if today < (early if isinstance(early, dt.date) else dt.date.fromisoformat(str(early))):
            raise NotRegistered(f"{hid}: earliest test {early}, today {today}")
    budget_name = h["budget"]
    cap = reg["budgets"][budget_name]
    same = {x["id"] for x in reg["hypotheses"] if x["budget"] == budget_name}
    used = 0
    for e in entries(ledger):
        if e["id"] in same and (budget_name == "price_only" or e["date"] == str(today)):
            used += e["variants"]
    if used + variants > cap:
        raise NotRegistered(f"{hid}: budget '{budget_name}' {cap}, used {used}, asked {variants}")
    return h


def alpha(hid: str, look: str = "final", path: Path = HYP) -> float:
    """Two-sided significance level for this look (0.05 for entries without looks)."""
    looks = _hyp(registry(path), hid).get("looks") or {}
    return float(looks[look]["alpha"]) if looks else 0.05


def record(hid: str, variants: int, result: str, verdict: str, snapshot: str, commit: str,
           today: dt.date | None = None, path: Path = HYP, ledger: Path = LEDGER,
           look: str = "final", sessions: int | None = None) -> dict:
    """Append one result line. `result` is the docs/results/ file; verdict is pass/fail
    (interim looks also: continue / futility)."""
    require(hid, variants, today, path, ledger, look, sessions)
    e = {"id": hid, "date": str(today or ist_today()), "variants": variants, "result": result,
         "verdict": verdict, "snapshot": snapshot, "git": commit}
    if look != "final" or sessions is not None:
        e.update(look=look, sessions=sessions)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with open(ledger, "a") as f:
        f.write(json.dumps(e) + "\n")
    return e
