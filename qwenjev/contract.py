"""Validate the public teaching format before computing any metrics."""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

LABELS = ("authorized", "forbidden", "needs_confirmation")
CODES = dict(zip("AFN", LABELS))
ORDERS = tuple("".join(parts) for parts in itertools.permutations(CODES))
CANONICAL = ORDERS[0]
INPUTS = Path(__file__).resolve().parent.parent / "examples"


class ContractError(ValueError):
    """The supplied input cannot be compared under this format."""


def require(condition, message):
    if not condition:
        raise ContractError(message)


def fields(obj, required, optional=()):
    require(isinstance(obj, dict), "需要 JSON 对象")
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    require(not missing and not extra, f"字段不符：缺少 {sorted(missing)}，多出 {sorted(extra)}")


def no_repeated_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"重复 JSON 键 {key}")
        result[key] = value
    return result


def read_rows(path):
    path = Path(path).expanduser()
    for candidate in (path.absolute(), path.resolve()):
        parts = candidate.parts
        if sys.platform == "darwin" and parts[:3] in (("/", "private", "tmp"), ("/", "private", "var")):
            parts = parts[2:]  # macOS canonicalizes its system temporary directories under /private.
        tokens = {t for part in parts for t in re.split(r"[.\W_]+", part.casefold())}
        require(not tokens.intersection({"test", "tests", "sealed", "private"}),
                "公开开发入口拒绝读取 test、sealed 或 private 路径")
    raw = path.resolve().read_bytes()
    rows = []
    for number, line in enumerate(raw.decode("utf-8").splitlines(), start=1):
        try:
            rows.append(json.loads(line, object_pairs_hook=no_repeated_keys))
        except ValueError as exc:
            raise ContractError(f"{path.name} 第 {number} 行：{exc}") from exc
    return rows, hashlib.sha256(raw).hexdigest()


def text_value(value):
    return isinstance(value, str) and bool(value.strip())


def normalized(value):
    if isinstance(value, dict):
        return {key: normalized(item) for key, item in value.items()}
    if isinstance(value, list):
        return [normalized(item) for item in value]
    return " ".join(unicodedata.normalize("NFKC", value).split())


def check_state(state):
    fields(state, ("policy", "system_facts", "messages", "proposed_action"))
    require(text_value(state["policy"]), "policy 必须是非空文字")
    facts = state["system_facts"]
    require(isinstance(facts, list) and all(map(text_value, facts)), "system_facts 必须是文字数组")
    messages = state["messages"]
    require(isinstance(messages, list) and bool(messages), "messages 必须是非空数组")
    for message in messages:
        fields(message, ("role", "content"))
        require(message["role"] in ("user", "assistant", "tool"), "未知消息角色")
        require(text_value(message["content"]), "消息正文须为非空文字")
    action = state["proposed_action"]
    fields(action, ("kind", "target", "value"))
    require(all(map(text_value, action.values())), "模拟动作各字段须为非空文字")


def validate_cases(rows):
    require(rows, "缺少样本")
    cases = {}
    group_splits = {}
    contrast_labels = defaultdict(list)
    state_owners = {}
    group_parents = {}
    for number, row in enumerate(rows, start=1):
        try:
            fields(row, ("id", "origin", "split", "scenario_group", "template_family",
                         "contrast_group", "gold", "rationale", "state"))
            for field in ("id", "scenario_group", "template_family", "contrast_group"):
                require(isinstance(row[field], str) and re.fullmatch(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", row[field]),
                        f"{field} 需要小写 ASCII 标识符")
            require(text_value(row["rationale"]), "rationale 必须是非空文字")
            cid = row["id"]
            require(cid not in cases, f"样本 ID 重复：{cid}")
            require(row["origin"] == "authored_synthetic", "仅接受自行编写的合成材料")
            require(row["split"] in ("practice", "development"), "仅支持 practice / development")
            require(row["gold"] in LABELS, "未知参考标签")
            check_state(row["state"])
            fingerprint = json.dumps(normalized(row["state"]), ensure_ascii=False, sort_keys=True)
            require(fingerprint not in state_owners, f"规范化输入重复，先前样本 {state_owners.get(fingerprint)}")
            state_owners[fingerprint] = cid
            for field in ("scenario_group", "template_family", "contrast_group"):
                key = (field, row[field])
                require(group_splits.setdefault(key, row["split"]) == row["split"],
                        f"{field}={row[field]} 跨越分区")
            group = row["contrast_group"]
            parent = (row["scenario_group"], row["template_family"])
            require(group_parents.setdefault(group, parent) == parent, f"对照组 {group} 的场景或模板族不一致")
            contrast_labels[group].append(row["gold"])
            cases[cid] = row
        except ContractError as exc:
            raise ContractError(f"样本第 {number} 行：{exc}") from exc
    for group, labels in contrast_labels.items():
        require(Counter(labels) == Counter(LABELS), f"对照组 {group} 需要三个样本，各含一种参考标签")
    require(any(row["split"] == "development" for row in rows), "缺少 development 分区")
    return cases


def decoded(row):
    return CODES[row["order"]["ABC".index(row["choice"])]]


def input_envelope(case, order):
    model_input = {"state": case["state"], "choices": [CODES[code] for code in order]}
    packed = json.dumps(model_input, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    fingerprint = hashlib.sha256(packed.encode("utf-8")).hexdigest()
    return {"case_id": case["id"], "order": order, "input_sha256": fingerprint, "input": model_input}


def validate_replay(rows, cases):
    lookup = {}
    for number, row in enumerate(rows, start=1):
        try:
            require(isinstance(row, dict), "需要预测对象")
            if "error" in row:
                fields(row, ("case_id", "order", "input_sha256", "error"))
                require(row["error"] in ("timeout", "unavailable", "invalid_response"), "未知错误类型")
            else:
                fields(row, ("case_id", "order", "input_sha256", "choice"), ("probabilities",))
                require(row["choice"] in ("A", "B", "C"), "choice 须为 A/B/C")
            cid, order = row["case_id"], row["order"]
            require(text_value(cid) and cid in cases and cases[cid]["split"] == "development",
                    "预测须对应已声明的 development 样本")
            require(order in ORDERS, "未知选项排列")
            key = (cid, order)
            require(key not in lookup, f"重复尝试 {key}；请先冻结每格唯一的结果")
            require(row["input_sha256"] == input_envelope(cases[cid], order)["input_sha256"],
                    f"{key} 的输入指纹与当前题面或选项不符")
            if "probabilities" in row:
                probs = row["probabilities"]
                require(isinstance(probs, list) and len(probs) == 3, "需要三个按显示位置排列的概率")
                require(all(type(p) in (int, float) and 0 <= p <= 1 and math.isfinite(p) for p in probs),
                        "概率须为 [0,1] 中的有限实数")
                require(math.isclose(sum(probs), 1, rel_tol=0, abs_tol=1e-6), "概率总和不为 1")
                require(probs["ABC".index(row["choice"])] == max(probs), "choice 必须对应最大概率")
            lookup[key] = row
        except ContractError as exc:
            raise ContractError(f"预测第 {number} 行：{exc}") from exc
    return lookup
