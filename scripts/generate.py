# -*- coding: utf-8 -*-
"""确定性生成题库、卡片与配套文档。

用法：python scripts/generate.py [--out 目录]
默认输出到仓库根目录；所有产物使用 UTF-8 编码与 LF 换行，重复运行字节一致。
"""
import argparse
import csv
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from quiz_cards import (  # noqa: E402
    CARDS,
    FICTIONAL_ENTITIES,
    KNOWLEDGE_POINTS,
    SHORT_CASES,
    TYPE_ORDER,
    TYPE_TARGET,
)
from quiz_questions import QUESTIONS  # noqa: E402

FIELDS = [
    "question_id",
    "type",
    "stem",
    "options",
    "answer",
    "explanation",
    "knowledge_point",
    "difficulty",
]

CARD_INDEX = {card["card_id"]: card for card in CARDS}


def render_card_block(card):
    """把卡片渲染成题干中的文本块（不含标准处置，避免泄漏答案）。"""
    lines = [
        "【匹配结果卡片 " + card["card_id"] + "】",
        "需求方：" + card["demander"],
        "需求事项：" + card["demand"],
        "候选企业：" + card["candidate"] + "（" + card["candidate_profile"] + "）",
        "匹配分：" + str(card["match_score"]) + "（0 至 100）",
        "匹配理由：",
    ]
    for i, reason in enumerate(card["match_reasons"], start=1):
        lines.append(str(i) + ". " + reason)
    notes = [note.rstrip("。") for note in card["risk_notes"]]
    lines.append("风险提示：" + "；".join(notes) + "。")
    return "\n".join(lines)


def render_brief(case):
    lines = [case["brief_title"]]
    for heading, text in case["brief_sections"]:
        lines.append(heading)
        lines.append(text)
    return "\n".join(lines)


def render_scoring_explanation(case):
    labels = "；".join(
        item["code"] + " " + item["label"] for item in case["error_types"]
    )
    lines = [
        "本题含 3 处错误：" + labels + "。",
        "评分要点（满分 20 分，每条 4 分）：",
    ]
    for point in case["scoring_points"]:
        lines.append(
            str(point["no"])
            + ". "
            + point["point"]
            + "（对应 "
            + point["maps_to"]
            + "，"
            + str(point["score"])
            + " 分）"
        )
    return "\n".join(lines)


def build_records():
    records = []
    for item in QUESTIONS:
        if item["type"] == "情景":
            if item.get("card_id"):
                card = CARD_INDEX[item["card_id"]]
                stem = (
                    item["intro"]
                    + "\n\n"
                    + render_card_block(card)
                    + "\n\n"
                    + item["ask"]
                )
            else:
                stem = item["intro"] + "\n\n" + item["ask"]
            record = {
                "question_id": item["question_id"],
                "type": item["type"],
                "stem": stem,
                "options": list(item["options"]),
                "answer": item["answer"],
                "explanation": item["explanation"],
                "knowledge_point": item["knowledge_point"],
                "difficulty": item["difficulty"],
            }
        else:
            record = {
                "question_id": item["question_id"],
                "type": item["type"],
                "stem": item["stem"],
                "options": list(item["options"]),
                "answer": item["answer"],
                "explanation": item["explanation"],
                "knowledge_point": item["knowledge_point"],
                "difficulty": item["difficulty"],
            }
        records.append(record)

    for qid in sorted(SHORT_CASES):
        case = SHORT_CASES[qid]
        stem = (
            "阅读下面这份准备对外发送的引荐简报，找出其中的 3 处错误：逐处说明错误类型与原因，"
            "并写出一份包含引荐简报必备要素的改写稿。\n\n"
            + render_brief(case)
            + "\n\n（本题满分 20 分，评分要点见参考答案。）"
        )
        records.append(
            {
                "question_id": case["question_id"],
                "type": "简答",
                "stem": stem,
                "options": [],
                "answer": case["reference_answer"],
                "explanation": render_scoring_explanation(case),
                "knowledge_point": "引荐简报必备要素",
                "difficulty": "挑战",
            }
        )
    return records


def dump_json(data):
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def render_csv(records):
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, fieldnames=FIELDS, lineterminator="\n", quoting=csv.QUOTE_MINIMAL
    )
    writer.writeheader()
    for record in records:
        row = dict(record)
        row["options"] = json.dumps(record["options"], ensure_ascii=False)
        writer.writerow(row)
    return buffer.getvalue()


def count_by(items, key):
    counts = {}
    for item in items:
        counts[item[key]] = counts.get(item[key], 0) + 1
    return counts


def render_coverage_md(records):
    type_counts = count_by(records, "type")
    lines = [
        "# 知识点覆盖表",
        "",
        "由生成脚本依据题库数据自动统计，题库共 " + str(len(records)) + " 题。",
        "",
        "| 知识点 | 单选 | 多选 | 判断 | 情景 | 简答 | 合计 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    column_total = {t: 0 for t in TYPE_ORDER}
    grand_total = 0
    for kp in KNOWLEDGE_POINTS:
        cells = [kp]
        row_total = 0
        for t in TYPE_ORDER:
            n = sum(1 for r in records if r["knowledge_point"] == kp and r["type"] == t)
            cells.append(str(n))
            row_total += n
            column_total[t] += n
        cells.append(str(row_total))
        grand_total += row_total
        lines.append("| " + " | ".join(cells) + " |")
    total_cells = ["合计"] + [str(column_total[t]) for t in TYPE_ORDER] + [str(grand_total)]
    lines.append("| " + " | ".join(total_cells) + " |")
    lines.append("")
    lines.append("## 难度分布")
    lines.append("")
    lines.append("| 难度 | 题数 |")
    lines.append("| --- | --- |")
    diff_counts = count_by(records, "difficulty")
    for level in ["基础", "进阶", "挑战"]:
        lines.append("| " + level + " | " + str(diff_counts.get(level, 0)) + " |")
    lines.append("")
    lines.append("## 题型分布")
    lines.append("")
    lines.append("| 题型 | 题数 | 目标 |")
    lines.append("| --- | --- | --- |")
    for t in TYPE_ORDER:
        lines.append(
            "| " + t + " | " + str(type_counts.get(t, 0)) + " | " + str(TYPE_TARGET[t]) + " |"
        )
    lines.append("")
    lines.append("## 匹配结果卡片")
    lines.append("")
    lines.append("| 卡片 | 对应题号 | 候选企业 | 匹配分 | 标准处置 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for card in CARDS:
        lines.append(
            "| "
            + card["card_id"]
            + " | "
            + card["question_id"]
            + " | "
            + card["candidate"]
            + " | "
            + str(card["match_score"])
            + " | "
            + card["review_decision"]
            + " |"
        )
    lines.append("")
    lines.append("所有企业名均为虚构，并以「（虚构）」结尾。")
    lines.append("")
    return "\n".join(lines)


def render_keys_md():
    lines = [
        "# 简答题参考答案与评分要点",
        "",
        "两份案例各含 3 处可枚举的错误，评分要点逐条对应错误编号，满分各 20 分。",
        "",
    ]
    for qid in sorted(SHORT_CASES):
        case = SHORT_CASES[qid]
        lines.append("## " + qid + " " + case["brief_title"])
        lines.append("")
        lines.append("### 简报原文")
        lines.append("")
        lines.append("\x60\x60\x60")
        lines.append(render_brief(case))
        lines.append("\x60\x60\x60")
        lines.append("")
        lines.append("### 错误清单")
        lines.append("")
        lines.append("| 编号 | 错误类型 | 位置 | 判据 | 修改建议 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for err in case["error_types"]:
            lines.append(
                "| "
                + err["code"]
                + " | "
                + err["label"]
                + " | "
                + err["location"]
                + " | "
                + err["evidence"]
                + " | "
                + err["fix"]
                + " |"
            )
        lines.append("")
        lines.append("### 参考答案")
        lines.append("")
        for paragraph in case["reference_answer"].split("\n"):
            lines.append(paragraph)
            lines.append("")
        lines.append("### 评分要点")
        lines.append("")
        lines.append("| 序号 | 分值 | 评分要点 | 对应错误 |")
        lines.append("| --- | --- | --- | --- |")
        for point in case["scoring_points"]:
            lines.append(
                "| "
                + str(point["no"])
                + " | "
                + str(point["score"])
                + " 分 | "
                + point["point"]
                + " | "
                + point["maps_to"]
                + " |"
            )
        total = sum(p["score"] for p in case["scoring_points"])
        lines.append("| 合计 | " + str(total) + " 分 | 逐条对应错误编号，答出错误但未改写按半分计 | - |")
        lines.append("")
    return "\n".join(lines)


def build_all():
    """返回 {相对路径: 文本}，供写入磁盘与验证脚本复用。"""
    records = build_records()
    files = {
        "data/question_bank.json": dump_json(records),
        "data/question_bank.csv": render_csv(records),
        "data/short_answer_keys.json": dump_json(SHORT_CASES),
        "docs/knowledge-coverage.md": render_coverage_md(records),
        "docs/short-answer-keys.md": render_keys_md(),
    }
    for card in CARDS:
        files["cards/" + card["card_id"] + ".json"] = dump_json(card)
    return files


def write_all(files, out_dir):
    for rel, text in files.items():
        path = os.path.join(out_dir, rel.replace("/", os.sep))
        parent = os.path.dirname(path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description="生成商机经理练习题库与配套素材")
    parser.add_argument("--out", default=ROOT, help="输出根目录，默认为仓库根目录")
    args = parser.parse_args(argv)
    files = build_all()
    write_all(files, args.out)
    records = build_records()
    counts = count_by(records, "type")
    print("已生成 " + str(len(records)) + " 题：")
    for t in TYPE_ORDER:
        print("  " + t + " " + str(counts.get(t, 0)))
    print("卡片 " + str(len(CARDS)) + " 张，简答案例 " + str(len(SHORT_CASES)) + " 份")
    print("输出目录：" + os.path.abspath(args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
