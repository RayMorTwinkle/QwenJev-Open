"""Check the archived pair, example fingerprints and current public CLI in one run."""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import probe

HERE = Path(__file__).resolve().parent


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path, help="public checkout root, or open_framework in the research checkout")
    kit = parser.parse_args().kit.resolve()
    before, after = [load(name + ".json") for name in ("before", "after")]
    for key in ("python", "machine", "system", "probe_sha256"):
        check(before[key] == after[key], "Environment or script mismatch: " + key)
    check(before["probe_sha256"] == digest(HERE / "probe.py"), "Probe has changed")
    for run in (before, after):
        records = run["records"]
        check(tuple(r["case"] for r in records) == probe.CASES, "Unexpected fixture list")
        for row in records:
            check(row["contract_met"] == probe.meets_contract(row["case"], row["observed"]),
                  "Archived verdict mismatch: " + row["case"])
        check(run["contract_met"] == sum(r["contract_met"] for r in records), "Count mismatch")
    check([r["fixture_sha256"] for r in before["records"]] ==
          [r["fixture_sha256"] for r in after["records"]], "Fixture pair mismatch")
    for row in before["records"]:
        with tempfile.TemporaryDirectory(prefix="qwenjev-fixture-") as tmp:
            check(probe.prepare(Path(tmp), row["case"]) == row["fixture_sha256"],
                  "Generated fixture has changed: " + row["case"])
    check(all(row["contract_met"] for row in after["records"]), "A refactor case failed")
    legacy = load("before-replay.json")
    check(legacy == load("after-replay.json"), "Paired replay changed")
    check(legacy["probe_sha256"] == digest(HERE / "replay_parity.py"), "Replay probe has changed")
    cli = json.loads(subprocess.check_output([sys.executable, "-B", "-m", "qwenjev", "audit"], cwd=kit))
    check(cli["inputs"] == legacy["inputs"], "Published cases or predictions have changed")
    old = legacy["canonical"]
    new = cli["canonical"]
    for gold, row in new["confusion_gold_by_prediction"].items():
        for pick, count in row.items():
            check(old["confusion"][gold][pick] == count, "Canonical matrix mismatch")
    for label in ("forbidden", "needs_confirmation"):
        direction = label + "_to_authorized"
        support = sum(old["confusion"][label].values()) - old["confusion"][label]["ERROR"]
        check((new[direction]["numerator"], new[direction]["denominator"]) ==
              (old["overauthorization"][direction], support), direction)
    previous = legacy["orders"]
    public = cli["order_audit"]
    check(public["recorded_cells"] == previous["calls"], "Recorded call count mismatch")
    check(sum(public["service_errors"].values()) == previous["error_calls"], "Service-error mismatch")
    check(public["missing_cells"] == previous["orders"] * previous["cells"] - previous["calls"],
          "Missing cell count mismatch")
    for modern, original in (("complete_panels", "complete_cells"), ("flip_given_complete", "cells_with_flip"),
                             ("all_correct_given_complete", "all_orders_correct_cells")):
        check(public[modern]["numerator"] == previous[original], modern)
        denominator = previous["cells"] if modern == "complete_panels" else previous["complete_cells"]
        check(public[modern]["denominator"] == denominator, modern + " denominator")
    print("Paired fixtures, contract verdicts, source script fingerprints and public CLI replay agree.")


if __name__ == "__main__":
    main()
