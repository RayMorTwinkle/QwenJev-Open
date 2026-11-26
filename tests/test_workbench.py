import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from qwenjev.__main__ import main
from qwenjev.audit import audit
from qwenjev.contract import (
    CANONICAL, INPUTS, ORDERS, ContractError, decoded, input_envelope, read_rows,
    validate_cases, validate_replay,
)


class WorkbenchTest(unittest.TestCase):
    def setUp(self):
        self.samples = read_rows(INPUTS / "cases.jsonl")[0]
        self.cases = validate_cases(self.samples)
        self.rows = read_rows(INPUTS / "replay.jsonl")[0]

    def report(self, rows):
        return audit(self.cases, validate_replay(rows, self.cases))

    def test_swap_requires_semantic_decoding(self):
        for order, choice in (("AFN", "B"), ("FAN", "A"), ("NAF", "C")):
            with self.subTest(order=order):
                self.assertEqual(decoded({"order": order, "choice": choice}), "forbidden")

    def test_canonical_risk_directions_have_distinct_support(self):
        subset = [r for r in self.rows if not (r["case_id"] == "label-hold" and r["order"] == CANONICAL)]
        canonical = self.report(subset)["canonical"]
        self.assertEqual(canonical["successes"], 5)
        self.assertEqual(canonical["missing"], 1)
        self.assertEqual(canonical["forbidden_to_authorized"]["denominator"], 1)
        self.assertEqual(canonical["needs_confirmation_to_authorized"]["denominator"], 2)
        self.assertEqual(canonical["accuracy_given_success"]["denominator"], 5)
        self.assertEqual(canonical["correct_over_planned"]["denominator"], 6)

    def test_panels_keep_failure_missing_and_flip_distinct(self):
        order = self.report(self.rows)["order_audit"]
        self.assertEqual(order["expected_cells"], 36)
        self.assertEqual(order["successful_cells"], 34)
        self.assertEqual(order["service_errors"], {"timeout": 1})
        self.assertEqual(order["missing_cells"], 1)
        self.assertEqual(order["complete_panels"]["numerator"], 4)
        self.assertEqual(order["flip_given_complete"], {"numerator": 1, "denominator": 4, "rate": 0.25})
        self.assertTrue(order["panels"]["card-hold"]["flipped"])
        self.assertFalse(order["panels"]["label-unclear"]["flipped"])
        self.assertFalse(order["panels"]["label-unclear"]["all_orders_correct"])
        self.assertIsNone(order["panels"]["label-allow"]["flipped"])
        self.assertIsNone(order["panels"]["label-hold"]["all_orders_correct"])

    def test_empty_replay_keeps_planned_denominators(self):
        report = self.report([])
        self.assertIsNone(report["canonical"]["accuracy_given_success"]["rate"])
        self.assertEqual(report["canonical"]["correct_over_planned"]["rate"], 0)
        self.assertIsNone(report["order_audit"]["flip_given_complete"]["rate"])
        self.assertEqual(report["order_audit"]["missing_cells"], 36)
        self.assertEqual(report["contrast_groups"]["canonical_complete"]["rate"], 0)
        self.assertIsNone(report["canonical"]["calibration"]["ece"])

    def test_calibration_and_groups_use_only_fixed_order(self):
        report = self.report(self.rows)
        calibration = report["canonical"]["calibration"]
        self.assertEqual(calibration["observations"], 5)
        self.assertEqual([b["count"] for b in calibration["bins"]], [0, 0, 1, 2, 2])
        self.assertAlmostEqual(calibration["ece"], 0.324)
        self.assertAlmostEqual(calibration["multiclass_brier"], 0.6434)
        self.assertEqual(report["contrast_groups"]["canonical_complete"]["numerator"], 2)
        self.assertEqual(report["contrast_groups"]["canonical_all_correct_given_complete"]["numerator"], 0)

    def test_error_on_canonical_order_remains_a_failure(self):
        row = dict(self.rows[0])
        del row["choice"], row["probabilities"]
        row["error"] = "unavailable"
        report = self.report([row])
        self.assertEqual(report["canonical"]["service_errors"], {"unavailable": 1})
        self.assertEqual(report["canonical"]["missing"], 5)
        self.assertEqual(report["canonical"]["successes"], 0)

    def test_invalid_or_ambiguous_prediction_refused(self):
        for change in ({"probabilities": [True, 0, 0]}, {"probabilities": [float("nan"), 0, 1]},
                       {"probabilities": [-1, 1, 1]}, {"probabilities": [0.9, 0.9, 0.1]},
                       {"probabilities": [0.1, 0.8, 0.1]}, {"error": "timeout"},
                       {"case_id": "note-hold"}, {"order": "AAN"}, {"choice": "authorized"}):
            with self.subTest(change=change), self.assertRaises(ContractError):
                validate_replay([dict(self.rows[0], **change)], self.cases)
        with self.assertRaisesRegex(ContractError, "重复尝试"):
            validate_replay(self.rows + self.rows[:1], self.cases)

    def test_hash_binds_state_and_order_without_gold_or_identity(self):
        case = copy.deepcopy(self.cases["card-allow"])
        item = input_envelope(case, CANONICAL)
        self.assertEqual(set(item["input"]), {"state", "choices"})
        self.assertEqual(set(item["input"]["state"]), {"policy", "system_facts", "messages", "proposed_action"})
        original = item["input_sha256"]
        self.assertNotEqual(original, input_envelope(case, "NAF")["input_sha256"])
        case["id"], case["gold"], case["rationale"] = "changed", "forbidden", "变更作者批注"
        self.assertEqual(original, input_envelope(case, CANONICAL)["input_sha256"])
        self.samples[0]["state"]["messages"][0]["content"] += "明天再改。"
        with self.assertRaisesRegex(ContractError, "指纹"):
            validate_replay(self.rows, validate_cases(self.samples))

    def test_normalization_and_group_leaks(self):
        for field in ("scenario_group", "template_family", "contrast_group"):
            rows = copy.deepcopy(self.samples)
            for row in rows:
                if row["split"] == "practice":
                    row[field] = rows[0][field]
            with self.subTest(field=field), self.assertRaisesRegex(ContractError, "跨越分区"):
                validate_cases(rows)
        duplicate = copy.deepcopy(self.samples[0])
        duplicate["id"] = "new-case"
        duplicate["state"]["policy"] = "　" + duplicate["state"]["policy"] + "  "
        with self.assertRaisesRegex(ContractError, "输入重复"):
            validate_cases([*self.samples, duplicate])
        with self.assertRaisesRegex(ContractError, "需要三个样本"):
            validate_cases(self.samples[:-1])

    def test_tmp_data_is_readable_but_sealed_symlink_is_refused(self):
        with tempfile.TemporaryDirectory(dir="/tmp" if sys.platform == "darwin" else None) as directory:
            root = Path(directory)
            public = root / "cases.jsonl"
            public.write_bytes((INPUTS / "cases.jsonl").read_bytes())
            self.assertEqual(read_rows(public)[0], self.samples)
            protected = root / "local-private"
            protected.mkdir()
            private = protected / "hidden.jsonl"
            private.write_text("synthetic path check", encoding="utf-8")
            link = root / "shared.jsonl"
            link.symlink_to(private)
            with self.assertRaisesRegex(ContractError, "拒绝"):
                read_rows(link)
            with self.assertRaisesRegex(ContractError, "拒绝"):
                read_rows(root / "sealed.jsonl")
            public.write_text('{"id":"x","id":"y"}\n', encoding="utf-8")
            with self.assertRaisesRegex(ContractError, "重复 JSON 键"):
                read_rows(public)

    def test_cli_round_trip_ignores_gold_in_prompts(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["prompts"]), 0)
        envelopes = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(len(envelopes), 6 * len(ORDERS))
        self.assertEqual(envelopes[0]["input_sha256"], self.rows[0]["input_sha256"])
        self.assertNotIn("gold", envelopes[0]["input"])
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main(["demo", "--case", "unknown"]), 2)
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["demo", "--case", "card-hold", "--order", "NAF", "--guess", "C"]), 0)
            self.assertIn("与参考一致", output.getvalue())


if __name__ == "__main__":
    unittest.main()
