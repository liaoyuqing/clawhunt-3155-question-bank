# -*- coding: utf-8 -*-
"""题库交付物的自动化测试（pytest）。

运行：python -m pytest -q
"""
import csv
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from generate import FIELDS, build_all  # noqa: E402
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


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv():
    with open(BANK_CSV, "r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return reader.fieldnames, list(reader)


@pytest.fixture(scope="module")
def records():
    return load_json(BANK_JSON)


def test_question_total_and_type_counts(records):
    assert len(records) == 32
    counts = {}
    for record in records:
        counts[record["type"]] = counts.get(record["type"], 0) + 1
    assert counts == TYPE_TARGET
    assert set(counts) <= set(TYPE_ORDER)


def test_question_ids_are_sequential(records):
    assert [r["question_id"] for r in records] == ["Q%02d" % i for i in range(1, 33)]


def test_every_record_has_all_fields(records):
    for record in records:
        assert set(record.keys()) == set(FIELDS), record["question_id"]


def test_explanations_are_not_empty(records):
    for record in records:
        assert isinstance(record["explanation"], str)
        assert len(record["explanation"].strip()) >= 20, record["question_id"]


def test_answer_format(records):
    for record in records:
        options = record["options"]
        answer = record["answer"]
        if record["type"] in ("单选", "情景"):
            assert len(options) == 4
            assert answer in "ABCD"
            assert options["ABCD".index(answer)].startswith(answer + ".")
        elif record["type"] == "多选":
            assert len(options) >= 5
            assert len(answer) >= 2
            assert list(answer) == sorted(set(answer))
            assert all(ch in "ABCDEF"[: len(options)] for ch in answer)
        elif record["type"] == "判断":
            assert options == ["正确", "错误"]
            assert answer in options


def test_csv_is_same_source_as_json(records):
    header, rows = load_csv()
    assert header == FIELDS
    assert len(rows) == len(records)
    for row, record in zip(rows, records):
        assert row["question_id"] == record["question_id"]
        for field in FIELDS:
            if field == "options":
                continue
            assert row[field] == record[field]
        assert json.loads(row["options"]) == record["options"]


def test_every_review_question_has_a_card(records):
    index = {r["question_id"]: r for r in records}
    review = [r for r in records if r["knowledge_point"] == "匹配候选复核"]
    assert len(review) >= 6
    assert len(CARDS) == len(review)
    assert {c["question_id"] for c in CARDS} == {r["question_id"] for r in review}
    for card in CARDS:
        path = os.path.join(ROOT, "cards", card["card_id"] + ".json")
        assert os.path.isfile(path)
        saved = load_json(path)
        assert saved["card_id"] == card["card_id"]
        assert saved["candidate"].endswith("（虚构）")
        assert 0 <= saved["match_score"] <= 100
        assert len(saved["match_reasons"]) == 3
        assert saved["risk_notes"]

        record = index[saved["question_id"]]
        assert record["knowledge_point"] == "匹配候选复核"
        assert saved["card_id"] in record["stem"]
        assert saved["candidate"] in record["stem"]
        assert str(saved["match_score"]) in record["stem"]
        for reason in saved["match_reasons"]:
            assert reason in record["stem"]
        for note in saved["risk_notes"]:
            assert note.rstrip("。") in record["stem"]

        decision = saved["review_decision"]
        assert decision in record["explanation"]
        if record["type"] in ("单选", "情景"):
            chosen = record["options"]["ABCD".index(record["answer"])]
            body = re.sub(r"^[A-D][.、]\s*", "", chosen)
            assert body.startswith(decision)
        elif record["type"] == "多选":
            bodies = [
                re.sub(r"^[A-F][.、]\s*", "", record["options"]["ABCDEF".index(ch)])
                for ch in record["answer"]
            ]
            assert any(body.startswith(decision) for body in bodies)
        else:
            assert record["type"] == "判断"
            assert record["answer"] == ("正确" if decision == "采纳" else "错误")


def test_short_answer_cases(records):
    index = {r["question_id"]: r for r in records}
    shorts = [r for r in records if r["type"] == "简答"]
    assert len(shorts) == 2
    assert set(SHORT_CASES) == {r["question_id"] for r in shorts}
    for qid, case in SHORT_CASES.items():
        codes = [e["code"] for e in case["error_types"]]
        assert len(codes) == 3
        assert len(set(codes)) == 3
        for err in case["error_types"]:
            assert err["label"] and err["location"] and err["evidence"] and err["fix"]
        points = case["scoring_points"]
        assert len(points) >= 3
        assert sum(p["score"] for p in points) == 20
        assert {p["maps_to"] for p in points} == set(codes)
        record = index[qid]
        assert record["answer"] == case["reference_answer"]
        assert "评分要点" in record["explanation"]
        assert "3 处错误" in record["stem"]
        for heading, text in case["brief_sections"]:
            assert heading in record["stem"]
            assert text in record["stem"]


def test_knowledge_coverage_table(records):
    with open(COVERAGE_MD, "r", encoding="utf-8") as handle:
        text = handle.read()
    rows = {}
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if cells[0] in KNOWLEDGE_POINTS:
            rows[cells[0]] = cells[1:]
    assert set(rows) == set(KNOWLEDGE_POINTS)
    for kp, cells in rows.items():
        expected = [
            sum(1 for r in records if r["knowledge_point"] == kp and r["type"] == t)
            for t in TYPE_ORDER
        ]
        assert [int(c) for c in cells[:5]] == expected
        assert int(cells[5]) == sum(expected)


def test_all_entities_are_fictional():
    chunks = []
    for path in (BANK_JSON, BANK_CSV, KEYS_JSON, COVERAGE_MD):
        with open(path, "r", encoding="utf-8") as handle:
            chunks.append(handle.read())
    for card in CARDS:
        with open(os.path.join(ROOT, "cards", card["card_id"] + ".json"), "r", encoding="utf-8") as handle:
            chunks.append(handle.read())
    text = "\n".join(chunks)

    for entity in FICTIONAL_ENTITIES:
        assert entity.endswith("（虚构）")
        assert entity in text
    lowered = text.lower()
    for name in REAL_COMPANY_BLOCKLIST:
        assert name.lower() not in lowered, name

    stripped = text
    for entity in sorted(FICTIONAL_ENTITIES, key=len, reverse=True):
        stripped = stripped.replace(entity, "")
    assert re.findall(r"[\u4e00-\u9fa5A-Za-z]{2,12}(?:有限公司|股份有限公司)", stripped) == []
    assert re.findall(r"(?<![0-9])1[3-9][0-9]{9}(?![0-9])", text) == []
    assert re.findall(r"(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9.])", text) == []
    assert re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+", text) == []


def test_generator_is_deterministic():
    assert build_all() == build_all()


def test_artifacts_match_generator():
    for rel, text in build_all().items():
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        with open(path, "r", encoding="utf-8") as handle:
            assert handle.read() == text, rel


def test_verify_script_exit_code():
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        [sys.executable, os.path.join(ROOT, "scripts", "verify.py")],
        cwd=ROOT,
        capture_output=True,
        env=env,
    )
    output = result.stdout.decode("utf-8")
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert "SUMMARY passed=8 failed=0" in output
