# -*- coding: utf-8 -*-
"""Shared loader for the Phase 1 medical reference database.

Single source of truth: ``data/lab_reference_ar.json``. The analyzer and the
safety guard both read the ranges from here — ranges are never duplicated
in code, so a correction in the JSON flows everywhere automatically.
"""
import json
from functools import lru_cache
from pathlib import Path

REF_PATH = Path(__file__).resolve().parent.parent / "data" / "lab_reference_ar.json"


@lru_cache(maxsize=1)
def load_lab_reference():
    """Return {test_id: test_record} for all 30 reference lab tests."""
    with open(REF_PATH, encoding="utf-8") as f:
        data = json.load(f)
    tests = data["tests"] if isinstance(data, dict) else data
    return {t["id"]: t for t in tests}


def _norm(key):
    return " ".join(str(key).strip().lower().split())


@lru_cache(maxsize=1)
def alias_map():
    """Map every known spelling of a test (id, English name, Arabic name,
    every abbreviation) to its test id."""
    mapping = {}
    for tid, test in load_lab_reference().items():
        keys = [tid, test["name_en"], test["name_ar"]]
        keys += list(test.get("abbreviations", []))
        # also the head of the English name before any parenthesis,
        # e.g. "HbA1c" from "HbA1c (Glycated Hemoglobin)".
        head = test["name_en"].split("(")[0].strip()
        if head:
            keys.append(head)
        for key in keys:
            if key:
                mapping.setdefault(_norm(key), tid)
    return mapping


def resolve_test(key):
    """Resolve a dict key / free-text name to a test id, or None."""
    if key is None:
        return None
    return alias_map().get(_norm(key))


def sex_range(test, sex):
    """Return (low, high) for the given sex, or the union range when sex
    is unknown/None (min of both lows, max of both highs)."""
    nr = test["normal_range"]
    if sex in ("male", "female"):
        r = nr[sex]
        return float(r["low"]), float(r["high"])
    low = min(float(nr["male"]["low"]), float(nr["female"]["low"]))
    high = max(float(nr["male"]["high"]), float(nr["female"]["high"]))
    return low, high
