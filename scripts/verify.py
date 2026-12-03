# -*- coding: utf-8 -*-
"""交付验收脚本：把每条验收标准变成可执行断言。

用法：python scripts/verify.py
逐条打印 ACn PASS/FAIL，末尾打印 SUMMARY passed=N failed=M；存在 FAIL 时退出码为 1。
"""
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from generate import FIELDS, build_all, build_records  # noqa: E402
from quiz_cards import (  # noqa: E402
    CARDS,
    FICTIONAL_ENTITIES,
    KNOWLEDGE_POINTS,
    REAL_COMPANY_BLOCKLIST,
    SHORT_CASES,
    TYPE_ORDER,
    TYPE_TARGET,
)

BANK_JSON = os.path.join(ROOT, "data", "question_bank.json")
BANK_CSV = os.path.join(ROOT, "data", "question_bank.csv")
KEYS_JSON = os.path.join(ROOT, "data", "short_answer_keys.json")
COVERAGE_MD = os.path.join(ROOT, "docs", "knowledge-coverage.md")
CARDS_DIR = os.path.join(ROOT, "cards")

LETTERS = "ABCDEF"


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def load_records():
    with open(BANK_JSON, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, list):
        raise AssertionError("题库 JSON 顶层应为数组，实际为 " + type(data).__name__)
    return data


def load_cards():
    cards = []
    for card in CARDS:
        path = os.path.join(CARDS_DIR, card["card_id"] + ".json")
        if not os.path.isfile(path):
            raise AssertionError("缺少卡片文件 " + path)
        with open(path, "r", encoding="utf-8") as handle:
            cards.append(json.load(handle))
    return cards


def option_body(option):
    return re.sub(r"^[A-F][.、]\s*", "", option).strip()


def records_by_id(records):
    return {record["question_id"]: record for record in records}


def check_ac1(records):
    if len(records) != 32:
        raise AssertionError("总题数应为 32，实际 " + str(len(records)))
    counts = {}
    for record in records:
        counts[record["type"]] = counts.get(record["type"], 0) + 1
    unknown = [t for t in counts if t not in TYPE_ORDER]
    if unknown:
        raise AssertionError("出现未定义题型：" + "、".join(unknown))
    for kind in TYPE_ORDER:
        got = counts.get(kind, 0)
        want = TYPE_TARGET[kind]
        if got != want:
            raise AssertionError("题型 " + kind + " 应为 " + str(want) + " 道，实际 " + str(got))
    return "总题数 32；" + "、".join(
        kind + " " + str(counts[kind]) for kind in TYPE_ORDER
    )


def check_ac2(records):
    index = records_by_id(records)
    cards = load_cards()
    match_records = [r for r in records if r["knowledge_point"] == "匹配候选复核"]
    if len(match_records) < 6:
        raise AssertionError("匹配复核类题目应不少于 6 道，实际 " + str(len(match_records)))
    if len(cards) != len(match_records):
        raise AssertionError(
            "卡片数应等于匹配复核类题目数：卡片 "
            + str(len(cards))
            + " 张，题目 "
            + str(len(match_records))
            + " 道"
        )
    card_qids = [card.get("question_id") for card in cards]
    if len(set(card_qids)) != len(card_qids):
        raise AssertionError("存在多张卡片指向同一题号")
    if set(card_qids) != set(r["question_id"] for r in match_records):
        raise AssertionError("卡片题号集合与匹配复核类题目集合不一致")

    type_counts = {}
    for card in cards:
        cid = card.get("card_id")
        for field in ("candidate", "match_score", "match_reasons", "risk_notes", "review_decision"):
            if field not in card:
                raise AssertionError(cid + " 缺少字段 " + field)
        if not card["candidate"].endswith("（虚构）"):
            raise AssertionError(cid + " 候选企业未标注虚构：" + card["candidate"])
        score = card["match_score"]
        if not isinstance(score, int) or score < 0 or score > 100:
            raise AssertionError(cid + " 匹配分应为 0 至 100 的整数，实际 " + repr(score))
        reasons = card["match_reasons"]
        if len(reasons) != 3:
            raise AssertionError(cid + " 应有 3 条匹配理由，实际 " + str(len(reasons)))
        for reason in reasons:
            if len(reason.strip()) < 10:
                raise AssertionError(cid + " 存在过短或为空的匹配理由")
        if not card["risk_notes"] or not all(n.strip() for n in card["risk_notes"]):
            raise AssertionError(cid + " 风险提示为空")
        if card["review_decision"] not in ("采纳", "不采纳", "暂缓"):
            raise AssertionError(cid + " 标准处置取值非法：" + card["review_decision"])

        qid = card.get("question_id")
        record = index.get(qid)
        if record is None:
            raise AssertionError(cid + " 指向的题号不存在：" + str(qid))
        if record["knowledge_point"] != "匹配候选复核":
            raise AssertionError(qid + " 应属于匹配候选复核知识点")
        stem = record["stem"]
        if cid not in stem:
            raise AssertionError(qid + " 题干未标注卡片编号 " + cid)
        if card["candidate"] not in stem:
            raise AssertionError(qid + " 题干未包含卡片候选企业")
        if str(score) not in stem:
            raise AssertionError(qid + " 题干未包含卡片匹配分")
        for reason in reasons:
            if reason not in stem:
                raise AssertionError(qid + " 题干与卡片匹配理由不一致")
        for note in card["risk_notes"]:
            if note.rstrip("。") not in stem:
                raise AssertionError(qid + " 题干与卡片风险提示不一致")
        tail = stem.strip()
        if not (tail.endswith("？") or tail.endswith("？（多选）")):
            raise AssertionError(qid + " 题干缺少设问")

        decision = card["review_decision"]
        if decision not in record["explanation"]:
            raise AssertionError(qid + " 解析未说明标准处置 " + decision)
        answer = record["answer"]
        options = record["options"]
        if record["type"] in ("单选", "情景"):
            if answer not in LETTERS[: len(options)]:
                raise AssertionError(qid + " 答案字母越界：" + answer)
            chosen = option_body(options[LETTERS.index(answer)])
            if not chosen.startswith(decision):
                raise AssertionError(
                    qid + " 正确答案未体现卡片标准处置 " + decision + "：" + chosen
                )
        elif record["type"] == "多选":
            if len(answer) < 2 or list(answer) != sorted(set(answer)):
                raise AssertionError(qid + " 多选答案应为升序不重复字母")
            if any(ch not in LETTERS[: len(options)] for ch in answer):
                raise AssertionError(qid + " 多选答案越界")
            bodies = [option_body(options[LETTERS.index(ch)]) for ch in answer]
            if not any(body.startswith(decision) for body in bodies):
                raise AssertionError(qid + " 正确选项中未体现卡片标准处置 " + decision)
        elif record["type"] == "判断":
            expected = "正确" if decision == "采纳" else "错误"
            if answer != expected:
                raise AssertionError(
                    qid + " 判断题答案与卡片标准处置 " + decision + " 不一致：" + answer
                )
        else:
            raise AssertionError(qid + " 卡片题不应为 " + record["type"])
        type_counts[record["type"]] = type_counts.get(record["type"], 0) + 1

    breakdown = "、".join(
        kind + " " + str(type_counts[kind]) for kind in TYPE_ORDER if kind in type_counts
    )
    return (
        "匹配复核类题目 "
        + str(len(match_records))
        + " 道（"
        + breakdown
        + "）与卡片 "
        + str(len(cards))
        + " 张按题号一对一：每题题干均含卡片编号、候选企业、0 至 100 匹配分、3 条理由与风险提示，答案与解析与卡片标准处置一致"
    )


def check_ac3(records):
    index = records_by_id(records)
    shorts = [r for r in records if r["type"] == "简答"]
    if len(shorts) != 2:
        raise AssertionError("简答题应为 2 道，实际 " + str(len(shorts)))
    details = []
    for qid in sorted(SHORT_CASES):
        case = SHORT_CASES[qid]
        record = index.get(qid)
        if record is None or record["type"] != "简答":
            raise AssertionError("缺少简答题 " + qid)
        errors = case["error_types"]
        if len(errors) != 3:
            raise AssertionError(qid + " 应有 3 处错误，实际 " + str(len(errors)))
        codes = [e["code"] for e in errors]
        if len(set(codes)) != 3:
            raise AssertionError(qid + " 错误编号重复")
        for err in errors:
            for field in ("code", "label", "location", "evidence", "fix"):
                if not str(err.get(field, "")).strip():
                    raise AssertionError(qid + " " + err["code"] + " 缺少 " + field)
        points = case["scoring_points"]
        if len(points) < 3:
            raise AssertionError(qid + " 评分要点应不少于 3 条，实际 " + str(len(points)))
        covered = set()
        for point in points:
            if point["maps_to"] not in codes:
                raise AssertionError(qid + " 评分要点映射到未知错误 " + point["maps_to"])
            covered.add(point["maps_to"])
        if covered != set(codes):
            raise AssertionError(qid + " 评分要点未覆盖全部错误类型")
        if sum(p["score"] for p in points) != 20:
            raise AssertionError(qid + " 评分要点总分应为 20")
        if record["answer"] != case["reference_answer"]:
            raise AssertionError(qid + " 题库答案与参考答案不一致")
        if "评分要点" not in record["explanation"]:
            raise AssertionError(qid + " 解析缺少评分要点")
        stem = record["stem"]
        if case["brief_title"] not in stem:
            raise AssertionError(qid + " 题干缺少简报标题")
        for heading, text in case["brief_sections"]:
            if heading not in stem or text not in stem:
                raise AssertionError(qid + " 题干缺少简报段落：" + heading)
        if "3 处错误" not in stem:
            raise AssertionError(qid + " 设问未要求找出 3 处错误")
        details.append(
            qid
            + "：3 处错误（"
            + "、".join(codes)
            + "），"
            + str(len(points))
            + " 条评分要点，满分 20 分"
        )
    return "；".join(details) + "；参考答案与题库答案逐字一致"


def check_ac4(records):
    if not os.path.isfile(BANK_JSON) or not os.path.isfile(BANK_CSV):
        raise AssertionError("缺少 question_bank.json 或 question_bank.csv")
    try:
        data = json.loads(read_text(BANK_JSON))
    except json.JSONDecodeError as exc:
        raise AssertionError("题库 JSON 无法解析：" + str(exc))
    if len(data) != 32:
        raise AssertionError("JSON 题数应为 32，实际 " + str(len(data)))
    empty = [r["question_id"] for r in data if not str(r.get("explanation", "")).strip()]
    if empty:
        raise AssertionError("以下题目 explanation 为空：" + "、".join(empty))
    short_exp = [r["question_id"] for r in data if len(r["explanation"].strip()) < 20]
    if short_exp:
        raise AssertionError("以下题目 explanation 过短：" + "、".join(short_exp))

    with open(BANK_CSV, "r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames
        rows = list(reader)
    if header != FIELDS:
        raise AssertionError("CSV 表头不符：期望 " + str(FIELDS) + "，实际 " + str(header))
    if len(rows) != 32:
        raise AssertionError("CSV 行数应为 32，实际 " + str(len(rows)))
    for pos, row in enumerate(rows):
        record = data[pos]
        if row["question_id"] != record["question_id"]:
            raise AssertionError("CSV 第 " + str(pos + 2) + " 行题号与 JSON 不一致")
        for field in FIELDS:
            if field == "options":
                continue
            if row[field] != record[field]:
                raise AssertionError(
                    record["question_id"] + " 字段 " + field + " 在 CSV 与 JSON 中不一致"
                )
        if json.loads(row["options"]) != record["options"]:
            raise AssertionError(record["question_id"] + " options 在 CSV 与 JSON 中不一致")
    with open(KEYS_JSON, "r", encoding="utf-8") as handle:
        keys = json.load(handle)
    if len(keys) != 2:
        raise AssertionError("参考答案 JSON 应含 2 道简答题，实际 " + str(len(keys)))
    return "JSON 可解析且 32 题 explanation 均非空；CSV 32 行与 JSON 逐字段一致（options 反序列化后比对）；参考答案 JSON 含 2 道简答"


def check_ac5(records):
    if not os.path.isfile(COVERAGE_MD):
        raise AssertionError("缺少 docs/knowledge-coverage.md")
    text = read_text(COVERAGE_MD)
    rows = {}
    total = None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if cells[0] in KNOWLEDGE_POINTS:
            rows[cells[0]] = cells[1:]
        elif cells[0] == "合计":
            total = cells[1:]
    missing = [kp for kp in KNOWLEDGE_POINTS if kp not in rows]
    if missing:
        raise AssertionError("覆盖表缺少知识点：" + "、".join(missing))
    for kp in KNOWLEDGE_POINTS:
        cells = rows[kp]
        if len(cells) != 6:
            raise AssertionError(kp + " 行应为 5 个题型列加合计")
        expected = [
            sum(1 for r in records if r["knowledge_point"] == kp and r["type"] == t)
            for t in TYPE_ORDER
        ]
        got = [int(c) for c in cells[:5]]
        if got != expected:
            raise AssertionError(
                kp + " 题数与题库不符：覆盖表 " + str(got) + "，实际 " + str(expected)
            )
        if int(cells[5]) != sum(expected) or sum(expected) == 0:
            raise AssertionError(kp + " 合计列有误")
    if total is None:
        raise AssertionError("覆盖表缺少合计行")
    type_totals = [sum(1 for r in records if r["type"] == t) for t in TYPE_ORDER]
    if [int(c) for c in total[:5]] != type_totals or int(total[5]) != 32:
        raise AssertionError("覆盖表合计行与题库不符：" + str(total))
    return "7 个知识点全覆盖，覆盖表逐格数字与题库一致，合计 32 题"


def check_ac6(records):
    ids = [r["question_id"] for r in records]
    if ids != ["Q%02d" % i for i in range(1, 33)]:
        raise AssertionError("题号应为 Q01 至 Q32 且有序，实际 " + str(ids[:5]) + " ...")
    for record in records:
        if set(record.keys()) != set(FIELDS):
            raise AssertionError(record["question_id"] + " 字段集合不符：" + str(sorted(record.keys())))
        if record["type"] not in TYPE_ORDER:
            raise AssertionError(record["question_id"] + " 题型非法")
        if record["knowledge_point"] not in KNOWLEDGE_POINTS:
            raise AssertionError(record["question_id"] + " 知识点非法")
        if record["difficulty"] not in ("基础", "进阶", "挑战"):
            raise AssertionError(record["question_id"] + " 难度非法")
        options = record["options"]
        answer = record["answer"]
        if record["type"] in ("单选", "情景"):
            if len(options) != 4:
                raise AssertionError(record["question_id"] + " 选项应为 4 项")
            for i, option in enumerate(options):
                if not option.startswith(LETTERS[i] + "."):
                    raise AssertionError(record["question_id"] + " 选项编号不连续")
            if answer not in LETTERS[:4]:
                raise AssertionError(record["question_id"] + " 单选答案非法：" + answer)
        elif record["type"] == "多选":
            if len(options) < 5:
                raise AssertionError(record["question_id"] + " 多选项应不少于 5 项")
            for i, option in enumerate(options):
                if not option.startswith(LETTERS[i] + "."):
                    raise AssertionError(record["question_id"] + " 选项编号不连续")
            if len(answer) < 2 or list(answer) != sorted(set(answer)):
                raise AssertionError(record["question_id"] + " 多选答案应为升序不重复字母")
            if any(ch not in LETTERS[: len(options)] for ch in answer):
                raise AssertionError(record["question_id"] + " 多选答案越界")
        elif record["type"] == "判断":
            if options != ["正确", "错误"]:
                raise AssertionError(record["question_id"] + " 判断题选项应为 正确/错误")
            if answer not in options:
                raise AssertionError(record["question_id"] + " 判断答案非法")
        else:
            if options:
                raise AssertionError(record["question_id"] + " 简答题不应有选项")
            if len(answer) < 100:
                raise AssertionError(record["question_id"] + " 简答参考答案过短")
        if len(record["stem"].strip()) < 20:
            raise AssertionError(record["question_id"] + " 题干过短")
        if record["stem"] != record["stem"].strip():
            raise AssertionError(record["question_id"] + " 题干存在首尾空白")
    return "32 题字段集合一致、题号连续、选项与答案格式合法（单选/情景 4 项、多选 ≥5 项、判断 2 项）"


def check_ac7(records):
    files = build_all()
    chunks = [read_text(BANK_JSON), read_text(BANK_CSV), read_text(KEYS_JSON), read_text(COVERAGE_MD)]
    for card in CARDS:
        chunks.append(read_text(os.path.join(CARDS_DIR, card["card_id"] + ".json")))
    text = "\n".join(chunks)

    for entity in FICTIONAL_ENTITIES:
        if not entity.endswith("（虚构）"):
            raise AssertionError("实体未标注虚构：" + entity)
        if entity not in text:
            raise AssertionError("虚构实体未出现在交付物中：" + entity)

    lowered = text.lower()
    for name in REAL_COMPANY_BLOCKLIST:
        if name.lower() in lowered:
            raise AssertionError("出现真实企业名：" + name)

    stripped = text
    for entity in sorted(FICTIONAL_ENTITIES, key=len, reverse=True):
        stripped = stripped.replace(entity, "")
    residual = re.findall(r"[\u4e00-\u9fa5A-Za-z]{2,12}(?:有限公司|股份有限公司)", stripped)
    if residual:
        raise AssertionError("存在未标注虚构的公司名：" + "、".join(sorted(set(residual))[:5]))

    phones = re.findall(r"(?<![0-9])1[3-9][0-9]{9}(?![0-9])", text)
    if phones:
        raise AssertionError("出现疑似手机号：" + str(phones[:3]))
    ips = re.findall(r"(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9.])", text)
    if ips:
        raise AssertionError("出现疑似 IP 地址：" + str(ips[:3]))
    emails = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+", text)
    if emails:
        raise AssertionError("出现疑似邮箱：" + str(emails[:3]))
    if len(files) != 15:
        raise AssertionError("产物数量应为 15 个，实际 " + str(len(files)))
    return (
        str(len(FICTIONAL_ENTITIES))
        + " 个虚构实体均带「（虚构）」后缀；真实企业名黑名单 0 命中；残留公司名 0 处、手机号与 IP 与邮箱 0 命中"
    )


def check_ac8(records):
    first = build_all()
    second = build_all()
    if first != second:
        raise AssertionError("两次生成结果不一致，生成过程不确定")
    for rel, text in first.items():
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            raise AssertionError("缺少产物文件 " + rel)
        disk = read_text(path)
        if disk != text:
            raise AssertionError("产物与生成脚本输出不一致：" + rel)
    collected = set()
    for base in ("data", "cards", "docs"):
        base_dir = os.path.join(ROOT, base)
        for name in sorted(os.listdir(base_dir)):
            full = os.path.join(base_dir, name)
            if os.path.isfile(full):
                collected.add(base + "/" + name)
    if collected != set(first.keys()):
        raise AssertionError(
            "产物目录存在生成脚本未覆盖的文件：" + str(sorted(collected - set(first.keys())))
        )
    total_chars = sum(len(text) for text in first.values())
    return (
        str(len(first))
        + " 个产物由 scripts/generate.py 重新生成后逐字节一致（合计 "
        + str(total_chars)
        + " 字符），两次生成结果相同"
    )


def main():
    checks = [
        ("AC1", "题目总数为 32 且题型数量为 单选 10、多选 8、判断 4、情景 8、简答 2", check_ac1),
        ("AC2", "匹配候选复核类题目不少于 6 道，每题附虚构匹配结果卡片", check_ac2),
        ("AC3", "2 道简答题各附参考答案与不少于 3 条评分要点", check_ac3),
        ("AC4", "JSON 可被标准解析器解析，每题 explanation 非空，CSV 与 JSON 同源一致", check_ac4),
        ("AC5", "知识点覆盖表存在且逐格数字与题库一致", check_ac5),
        ("AC6", "每题 8 个字段完整，题号连续，选项与答案格式合法", check_ac6),
        ("AC7", "企业名全部虚构，无真实企业名、手机号、IP、邮箱", check_ac7),
        ("AC8", "产物可由生成脚本确定性复现", check_ac8),
    ]
    try:
        records = build_records()
    except Exception as exc:  # noqa: BLE001
        print("AC1 FAIL 无法从数据源构建题库：" + str(exc))
        print("SUMMARY passed=0 failed=8")
        return 1

    passed = 0
    failed = 0
    for code, title, func in checks:
        try:
            detail = func(records)
        except AssertionError as exc:
            failed += 1
            print(code + " FAIL " + title + " :: " + str(exc))
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(code + " FAIL " + title + " :: 未预期异常 " + type(exc).__name__ + ": " + str(exc))
        else:
            passed += 1
            print(code + " PASS " + title + " :: " + detail)
    print("SUMMARY passed=" + str(passed) + " failed=" + str(failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
