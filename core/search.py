# -*- coding: utf-8 -*-
"""Catalog search (global-standards follow-up, 9 Dec 2026).

Find a lab test or drug by Arabic or English name across the existing
documented data only — no new medical content. Arabic matching is
forgiving: diacritics/tatweel stripped, ة/ه and ي/ى and إ/ا folded,
so «هيموجلوبين» and «الهيموغلوبين» both find the test.
"""
import re

_DIACRITICS = re.compile(r"[ً-ٰٟـ]")


def normalize_ar(text):
    text = _DIACRITICS.sub("", str(text or "").strip().lower())
    text = text.replace("ة", "ه").replace("ى", "ي")
    text = re.sub(r"[إأآ]", "ا", text)
    return " ".join(text.split())


def _matches(query_norm, fields):
    return any(query_norm in normalize_ar(f) for f in fields if f)


def search_catalog(query, lab_reference, drugs, limit=12):
    """Return [{kind: lab|drug, id, name_ar, name_en, detail_ar}].

    lab_reference: {test_id: record} from load_lab_reference().
    drugs: list of drug records from data/drug_interactions_ar.json.
    Empty/short queries return [] (the UI prompts instead).
    """
    q = normalize_ar(query)
    if len(q) < 2:
        return []
    results = []
    for test_id, test in (lab_reference or {}).items():
        fields = [test.get("name_ar"), test.get("name_en"),
                  test.get("gloss_ar")] + list(test.get("abbreviations", []))
        if _matches(q, fields):
            results.append({
                "kind": "lab",
                "id": test_id,
                "name_ar": test["name_ar"],
                "name_en": test["name_en"],
                "detail_ar": test.get("gloss_ar", ""),
            })
    for drug in drugs or []:
        fields = [drug.get("name_ar"), drug.get("name_en"),
                  drug.get("category_ar")] + list(drug.get("brand_names", []))
        if _matches(q, fields):
            brands = "، ".join(drug.get("brand_names", []))
            detail = drug.get("category_ar", "")
            if brands:
                detail = f"{detail} — أسماء تجارية: {brands}" if detail else brands
            results.append({
                "kind": "drug",
                "id": drug["id"],
                "name_ar": drug["name_ar"],
                "name_en": drug["name_en"],
                "detail_ar": detail,
            })
    return results[:limit]
