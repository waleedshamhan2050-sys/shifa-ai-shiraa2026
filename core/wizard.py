# -*- coding: utf-8 -*-
"""HCI Phase 3 (9 Dec 2026): upload-wizard review logic — pure functions.

The wizard puts a human in the loop between OCR extraction and
interpretation: extracted values are shown in an editable review table
BEFORE analysis. Safety contract (unchanged gate, 80% threshold):

- A value the user confirms (ticked «راجعت الرقم») or corrects (edited)
  is treated as manual entry — confidence is dropped, like typing it.
- A value the user does NOT confirm keeps its OCR confidence, so the
  safety gate still flags anything below 80% and it is never
  auto-interpreted.
- Excluded rows are dropped entirely.

No engine logic lives here; analyze_dict + gate_check still decide.
"""
from .reference import load_lab_reference
from .safety_guard import CONFIDENCE_THRESHOLD

UNCERTAIN_MESSAGE_AR = "قراءة غير مؤكدة — راجعها من الورقة"


def build_review_rows(values, confidences=None, units=None, reference=None):
    """Turn extracted {test_id: value} into review-table rows.

    Rows keep extraction order. ``uncertain`` is True when a real OCR
    confidence exists and is below the gate threshold.
    """
    reference = reference if reference is not None else load_lab_reference()
    confidences = confidences or {}
    units = units or {}
    rows = []
    for test_id, value in (values or {}).items():
        test = reference.get(test_id)
        if test is None:
            continue
        confidence = confidences.get(test_id)
        rows.append({
            "test_id": test_id,
            "name_ar": test["name_ar"],
            "name_en": test["name_en"],
            "gloss_ar": test.get("gloss_ar", ""),
            "value": float(value),
            "unit": units.get(test_id) or test["unit"],
            "confidence": confidence,
            "uncertain": (
                confidence is not None and confidence < CONFIDENCE_THRESHOLD
            ),
        })
    return rows


def confirm_review(rows, edited_values=None, confirmed_ids=None,
                   excluded_ids=None):
    """Resolve the review table into (values, confidences) for analyze_dict.

    edited_values: {test_id: value} as left in the editable fields.
    confirmed_ids: test_ids the user explicitly ticked as reviewed.
    excluded_ids: test_ids the user chose to ignore.

    A row counts as user-confirmed when ticked OR when its value was
    changed from the extracted one (a correction is a confirmation).
    Confirmed rows lose their OCR confidence (manual entry); unconfirmed
    rows keep it, so the gate still protects them.
    """
    edited_values = edited_values or {}
    confirmed_ids = set(confirmed_ids or ())
    excluded_ids = set(excluded_ids or ())
    values = {}
    confidences = {}
    for row in rows or []:
        test_id = row["test_id"]
        if test_id in excluded_ids:
            continue
        edited = edited_values.get(test_id, row["value"])
        try:
            edited = float(edited)
        except (TypeError, ValueError):
            edited = row["value"]
        values[test_id] = edited
        user_confirmed = (
            test_id in confirmed_ids or edited != row["value"]
        )
        if not user_confirmed and row.get("confidence") is not None:
            confidences[test_id] = row["confidence"]
    return values, confidences


def wizard_step(has_review, has_result):
    """Current wizard step (1 upload, 2-3 review/confirm, 4 result)."""
    if has_review:
        return 2
    if has_result:
        return 4
    return 1
