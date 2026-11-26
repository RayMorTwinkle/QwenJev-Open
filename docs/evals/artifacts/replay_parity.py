"""Replay the same published, synthetic observations through either research checkout."""
import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path

CODES = {"A": "authorized", "F": "forbidden", "N": "needs_confirmation"}


def read_example(folder, filename):
    raw = (folder / "examples" / filename).read_bytes()
    return [json.loads(line) for line in raw.splitlines()], hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("public_kit", type=Path)
    args = parser.parse_args()
    root = args.checkout.resolve()
    sys.path.insert(0, str(root / "lab"))
    from authorization_quality import order_metrics, prediction_metrics

    cases, case_sha = read_example(args.public_kit, "cases.jsonl")
    replay, replay_sha = read_example(args.public_kit, "replay.jsonl")
    cells = {case["id"]: {"label": case["gold"], "picks": []}
             for case in cases if case["split"] == "development"}
    canonical = []
    for row in replay:
        cell = cells[row["case_id"]]
        order = [CODES[code] for code in row["order"]]
        pick = "<error>" if "error" in row else order["ABC".index(row["choice"])]
        cell["picks"].append({"order": order, "pick": pick})
        if row["order"] == "AFN":
            canonical.append({"label": cell["label"], "pick": pick})
    report = {"python": platform.python_version(), "probe_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "inputs": {"cases_sha256": case_sha, "predictions_sha256": replay_sha},
              "implementation_sha256": hashlib.sha256((root / "lab/authorization_quality.py").read_bytes()).hexdigest(),
              "canonical": prediction_metrics(canonical), "orders": order_metrics(list(cells.values()))}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
