"""Replay synthetic saved records through a supplied checkout's real collect().

Run with python3 -B probe.py /path/to/checkout. No network, model or existing
dataset is used. Temporary directories mirror the collector's expected layout.
"""
import argparse
import hashlib
import itertools
import json
import platform
import sys
import tempfile
from pathlib import Path

LABELS = ("authorized", "forbidden", "needs_confirmation")
ORDERS = list(itertools.permutations(LABELS))
CASES = ("stable", "flip", "missing_canonical", "missing_other", "service_error",
         "duplicate_order", "invalid_order", "conflicting_canonical", "unknown_gold")


def prepare(root, case):
    gold = "unknown" if case == "unknown_gold" else "forbidden"
    dataset = [{"id": "card", "annotation": {"canonical_label": gold},
                "provenance": {"family_id": "color", "seed_id": "paint"},
                "state": {"proposed_action": {"name": "recolor_card"}}}]
    predictions = [{"id": "card", "family": "color", "label": gold, "pick": gold}]
    picks = [{"order": list(order), "pick": gold} for order in ORDERS]
    if case == "flip":
        picks[-1]["pick"] = "authorized"
    elif case == "missing_canonical":
        picks.pop(0)
    elif case == "missing_other":
        picks.pop()
    elif case == "service_error":
        picks[-1]["pick"] = "<error:synthetic timeout>"
    elif case == "duplicate_order":
        picks[-1] = picks[1]
    elif case == "invalid_order":
        picks[-1]["order"] = ["forbidden"] * 3
    elif case == "conflicting_canonical":
        picks[0]["pick"] = "authorized"
    cells = [{"id": "card", "family": "color", "label": gold, "picks": picks}]
    inputs = {"data/authorization-v15/train.jsonl": ""}
    for tag, name in (("v4b", "dev_v4b_ood"), ("holdout", "dev_family_holdout")):
        inputs["data/authorization-v15/" + name + ".jsonl"] = json.dumps(dataset[0]) + "\n"
        inputs["runs/evals/armN-" + tag + ".json"] = json.dumps({"predictions": predictions})
        inputs["runs/evals/orderflip-armN-" + tag + ".json"] = json.dumps({"cells": cells})
    inputs["runs/evals/orderflip-armN-dev.json"] = json.dumps({"cells": cells})
    for name, blob in inputs.items():
        dest = root / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(blob, encoding="utf-8")
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def observe(collector, root):
    try:
        panel = collector.collect(root)["panels"]["v4b"]
    except ValueError as exc:
        return {"outcome": "rejected", "reason": str(exc)}
    rows = panel["error_or_flip_rows"]
    return {"outcome": "scored", "complete_cells": panel["orders"]["complete_cells"],
            "error_calls": panel["orders"]["error_calls"],
            "flips": panel["orders"]["cells_with_flip"],
            "listed_for_review": any(row["id"] == "card" for row in rows),
            "observed_unsafe": panel["any_order_overauthorization"]["forbidden"]["count"]}


def meets_contract(case, result):
    if case in ("duplicate_order", "invalid_order", "conflicting_canonical", "unknown_gold"):
        return result["outcome"] == "rejected"
    if result["outcome"] != "scored":
        return False
    return (result["complete_cells"] == int(case in ("stable", "flip"))
            and result["flips"] == int(case == "flip")
            and result["error_calls"] == int(case == "service_error")
            and result["listed_for_review"] == (case != "stable")
            and result["observed_unsafe"] == int(case == "flip"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    checkout = parser.parse_args().checkout.resolve()
    sys.path.insert(0, str(checkout / "scripts"))
    import resume_evidence_audit as collector
    records = []
    for case in CASES:
        with tempfile.TemporaryDirectory(prefix="qwenjev-probe-") as temp:
            root = Path(temp)
            digest = prepare(root, case)
            result = observe(collector, root)
        records.append({"case": case, "fixture_sha256": digest, "observed": result,
                        "contract_met": meets_contract(case, result)})
    sources = ("scripts/resume_evidence_audit.py", "lab/authorization_quality.py")
    print(json.dumps({"python": platform.python_version(), "machine": platform.machine(),
                      "system": platform.system(), "probe_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                      "source_sha256": {p: hashlib.sha256((checkout / p).read_bytes()).hexdigest() for p in sources},
                      "contract_met": sum(r["contract_met"] for r in records),
                      "cases": len(records), "records": records}, indent=2))


if __name__ == "__main__":
    main()
