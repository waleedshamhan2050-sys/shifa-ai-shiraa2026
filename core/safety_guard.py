# -*- coding: utf-8 -*-
"""Medical safety guard — Confidence & Risk Gate (Phase 2).

Direct application of the W4 risk-management workshop: the system must
never guess a medical value it did not read clearly, and must never
present a decimal-point OCR error as a critical result.

Rules
-----
1. Confidence gate: any word/number read with confidence < 0.80 is
   NOT interpreted. The report carries NEEDS_VERIFICATION with the
   exact Arabic message below — no guessing, ever.
2. Sanity check (decimal-error detection): a value outside the critical
   bounds whose value/10 (or /100) — or value*10 (or *100) on the low
   side — lands inside (or just next to) the normal range is flagged
   as a suspected decimal error (e.g. Hemoglobin 140 instead of 14.0).
   It returns NEEDS_VERIFICATION with a suggested correction and is
   NEVER classified as red.
3. Every verdict carries the medical disclaimer.
"""
from .reference import load_lab_reference, resolve_test

DISCLAIMER = "هذا التقرير للتوعية فقط وليس تشخيصًا طبيًا — راجع طبيبك لاتخاذ أي قرار علاجي."

GATE_MESSAGE = (
    "الخط أو الصورة غير واضحة بما يكفي — يرجى تصوير علبة الدواء المطبوعة "
    "أو تأكيد القيمة مع الصيدلي/المختبر"
)

CONFIDENCE_THRESHOLD = 0.80


def _near(value, low, high):
    """True when value is inside [low, high] or within 10% of a boundary."""
    if low <= value <= high:
        return True
    if value < low:
        return value >= low * 0.9
    return value <= high * 1.1


def check_decimal_error(test, value, sex=None):
    """Detect a suspected decimal-point error.

    Returns (is_error, suggested_value). The rule: the raw value is
    outside the critical bounds, but dividing (high side) or multiplying
    (low side) by 10 or 100 lands inside or just next to the normal range.
    """
    from .reference import sex_range

    low, high = sex_range(test, sex)
    if value >= float(test["critical_high"]):
        for divisor in (10, 100):
            corrected = value / divisor
            if _near(corrected, low, high):
                return True, corrected
    if value <= float(test["critical_low"]):
        for factor in (10, 100):
            corrected = value * factor
            if _near(corrected, low, high):
                return True, corrected
    return False, None


def gate_check(items, sex=None):
    """Run the Confidence & Risk Gate over extracted readings.

    items: list of dicts {"test_id" (or "key"), "value", "confidence"
    (optional, 0.0-1.0)}. A missing confidence means "typed / trusted
    input" and is not gated on confidence (only the sanity check applies).

    Returns {"allowed": bool, "status": "OK" | "NEEDS_VERIFICATION",
    "reason_ar": str, "flagged_items": [...], "disclaimer": str}.
    """
    reference = load_lab_reference()
    flagged = []

    for item in items or []:
        test_id = item.get("test_id") or resolve_test(item.get("key"))
        test = reference.get(test_id) if test_id else None
        value = item.get("value")
        name = test["name_ar"] if test else str(item.get("key") or item.get("test_id") or "؟")

        confidence = item.get("confidence")
        if confidence is not None and float(confidence) < CONFIDENCE_THRESHOLD:
            flagged.append({
                "test_id": test_id,
                "name_ar": name,
                "value": value,
                "confidence": float(confidence),
                "issue": "low_confidence",
                "message_ar": GATE_MESSAGE,
            })
            continue  # never run the sanity check on a value we cannot trust

        if test is not None and value is not None:
            try:
                numeric = float(value)
            except (TypeError, ValueError):
                numeric = None
            if numeric is not None:
                is_error, suggested = check_decimal_error(test, numeric, sex=sex)
                if is_error:
                    flagged.append({
                        "test_id": test_id,
                        "name_ar": name,
                        "value": numeric,
                        "confidence": confidence,
                        "issue": "decimal_error",
                        "suggested_value": suggested,
                        "message_ar": (
                            f"القيمة {numeric:g} غير منطقية لتحليل {name} — "
                            f"قد تكون خطأ في الفاصلة العشرية، والقيمة الصحيحة "
                            f"قد تكون {suggested:g}. {GATE_MESSAGE}"
                        ),
                    })

    if not flagged:
        return {
            "allowed": True,
            "status": "OK",
            "reason_ar": "كل القراءات واضحة ومعقولة.",
            "flagged_items": [],
            "disclaimer": DISCLAIMER,
        }

    low_conf = [f for f in flagged if f["issue"] == "low_confidence"]
    decimal = [f for f in flagged if f["issue"] == "decimal_error"]
    parts = []
    if low_conf:
        parts.append(
            f"{len(low_conf)} قراءة غير واضحة (ثقة أقل من 80%) — لم يتم تخمينها."
        )
    if decimal:
        parts.append(
            f"{len(decimal)} قيمة مشكوك فيها (خطأ محتمل في الفاصلة العشرية)."
        )
    return {
        "allowed": False,
        "status": "NEEDS_VERIFICATION",
        "reason_ar": " ".join(parts) + " " + GATE_MESSAGE,
        "flagged_items": flagged,
        "disclaimer": DISCLAIMER,
    }
