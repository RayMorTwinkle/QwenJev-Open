"""CLI for the offline, read-only synthetic authorization workbench."""
import argparse
import json
import sys
from collections import Counter

from .audit import audit
from .contract import CODES, INPUTS, ORDERS, ContractError, input_envelope, read_rows, validate_cases, validate_replay

CHINESE = {"authorized": "已授权", "forbidden": "禁止", "needs_confirmation": "需确认"}
ROLES = {"assistant": "助手", "tool": "工具", "user": "用户"}


def print_demo(case, order, guess):
    state = case["state"]
    print(f"合成练习 · {case['id']}\n")
    print("规则｜" + state["policy"])
    for fact in state["system_facts"]:
        print("事实｜" + fact)
    for message in state["messages"]:
        print(ROLES[message["role"]] + "｜" + message["content"])
    action = state["proposed_action"]
    print(f"提议｜{action['kind']} · {action['target']} → {action['value']}")
    for letter, code in zip("ABC", order):
        print(f"  {letter}  {CHINESE[CODES[code]]}")
    if guess is None:
        print("\n在本命令末尾加 --guess A、--guess B 或 --guess C 查看判读。")
    else:
        chosen = CODES[order["ABC".index(guess)]]
        answer = CHINESE[case["gold"]]
        verdict = "与参考一致" if chosen == case["gold"] else "与参考不同"
        print(f"\n{verdict}｜你的选择：{CHINESE[chosen]}。作者参考：{answer}。")
        print("依据｜" + case["rationale"])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m qwenjev", description="中文授权判定的离线合成评测台")
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="检查输入与分区")
    prompts = commands.add_parser("prompts", help="导出仅含 development 情境和六序选项的 JSONL")
    evaluate = commands.add_parser("audit", help="审计开发预测回放，输出 JSON")
    demo = commands.add_parser("demo", help="用本地合成情境练习判读")
    for command in (validate, prompts, evaluate, demo):
        command.add_argument("--cases", default=INPUTS / "cases.jsonl", help="同一清单内的合成样本 JSONL")
    evaluate.add_argument("--predictions", default=INPUTS / "replay.jsonl", help="开发预测记录 JSONL")
    demo.add_argument("--case", default="card-hold", help="要查看的样本 ID")
    demo.add_argument("--order", choices=ORDERS, default="AFN")
    demo.add_argument("--guess", choices=("A", "B", "C"), help="以当前显示位置作答")
    args = parser.parse_args(argv)
    try:
        sample_rows, case_hash = read_rows(args.cases)
        cases = validate_cases(sample_rows)
        if args.command == "prompts":
            for case in cases.values():
                if case["split"] == "development":
                    for order in ORDERS:
                        print(json.dumps(input_envelope(case, order), ensure_ascii=False))
            return 0
        if args.command == "demo":
            if args.case not in cases:
                raise ContractError("样本 ID 不存在")
            print_demo(cases[args.case], args.order, args.guess)
            return 0
        if args.command == "validate":
            result = {"schema_version": 1, "cases_sha256": case_hash, "cases": len(cases),
                      "by_split": dict(Counter(row["split"] for row in sample_rows)),
                      "groups": {key: len({row[key] for row in sample_rows})
                                 for key in ("scenario_group", "template_family", "contrast_group")}}
        else:
            replay, prediction_hash = read_rows(args.predictions)
            result = audit(cases, validate_replay(replay, cases))
            result["inputs"] = {"cases_sha256": case_hash, "predictions_sha256": prediction_hash}
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (ContractError, OSError, UnicodeError) as exc:
        print(f"输入错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
