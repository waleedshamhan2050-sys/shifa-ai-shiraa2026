# -*- coding: utf-8 -*-
"""Lab analyzer — Phase 2 of «شِفاء AI».

Three input paths, one engine:
  1. dict input      -> analyze_dict(values, sex=...)
  2. text / lab PDF -> analyze_text(...) / analyze_pdf(path, ...)
  3. OCR image      -> analyze_image(path, ...) (via ocr_image)

Every reading passes through the safety gate (core.safety_guard) before
any interpretation: low-confidence readings and suspected decimal errors
are NEVER classified — they return NEEDS_VERIFICATION.

All user-facing output is in simple Arabic. Reference ranges are loaded
from data/lab_reference_ar.json (Phase 1) and never duplicated here.
"""
import re
import shutil

from .reference import load_lab_reference, resolve_test, sex_range
from .safety_guard import DISCLAIMER, GATE_MESSAGE, gate_check

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

STATUS_GREEN = "أخضر"
STATUS_YELLOW = "أصفر"
STATUS_RED = "أحمر"
STATUS_VERIFY = "NEEDS_VERIFICATION"

# ---------------------------------------------------------------------------
# Test-specific safe recommendations (no dosages, no prescriptions).
# Each entry: {"low": ..., "high": ...}; missing entries fall back to generic.
# ---------------------------------------------------------------------------
RECOMMENDATIONS = {
    "hemoglobin": {
        "low": "تناول أغذية غنية بالحديد مثل اللحوم والعدس والسبانخ مع فيتامين سي، وراجع طبيبك فقد تحتاج فحص مخزون الحديد.",
        "high": "اشرب كمية كافية من الماء وراجع طبيبك؛ ارتفاع الهيموغلوبين قد يرتبط بالجفاف أو التدخين.",
    },
    "ferritin": {
        "low": "انخفاض مخزون الحديد شائع؛ راجع طبيبك لتحديد السبب والعلاج المناسب، ولا تأخذ مكملات الحديد دون استشارة.",
        "high": "راجع طبيبك؛ ارتفاع مخزون الحديد يحتاج تقييمًا لمعرفة سببه.",
    },
    "vitamin_d": {
        "low": "تعرض للشمس يوميًا وقتًا قصيرًا، وتناول أغذية غنية بفيتامين د؛ اسأل طبيبك عن الحاجة لمكمل غذائي.",
        "high": "توقف عن أي مكمل فيتامين د وراجع طبيبك؛ الجرعات العالية قد تضر.",
    },
    "iron_serum": {
        "low": "راجع طبيبك؛ انخفاض الحديد في الدم غالبًا يحتاج فحص مخزون الحديد ومعرفة السبب.",
        "high": "راجع طبيبك لتقييم ارتفاع الحديد في الدم.",
    },
    "hba1c": {
        "high": "راجع طبيبك لمراجعة خطة علاج السكري والغذاء والنشاط البدني؛ لا تغير جرعة دوائك من نفسك.",
        "low": "أخبر طبيبك؛ انخفاض السكر التراكمي قد يرتبط بنوبات هبوط سكر متكررة.",
    },
    "fasting_glucose": {
        "high": "قلل السكريات والنشويات وراجع طبيبك قريبًا لمراجعة خطة علاج السكري؛ لا تغير جرعة دوائك من نفسك.",
        "low": "إذا شعرت بدوخة أو تعرق أو رعشة تناول شيئًا حلوًا فورًا وأخبر طبيبك.",
    },
    "ldl": {
        "high": "قلل الدهون المشبعة والمقليات، ومارس المشي يوميًا، وراجع طبيبك لمتابعة الدهون.",
    },
    "hdl": {
        "low": "مارس النشاط البدني بانتظام وقلل التدخين إن كنت مدخنًا؛ اسأل طبيبك عن طرق رفع الكوليسترول النافع.",
        "high": "ارتفاع الكوليسترول النافع غالبًا أمر جيد؛ راجع طبيبك فقط للتأكد.",
    },
    "triglycerides": {
        "high": "قلل السكريات والمشروبات المحلاة والكحول إن كنت تتناولها، وراجع طبيبك لمتابعة الدهون.",
    },
    "cholesterol_total": {
        "high": "قلل الدهون المشبعة والمقليات، ومارس المشي يوميًا، وراجع طبيبك لمتابعة الكوليسترول.",
    },
    "creatinine": {
        "high": "اشرب كمية كافية من الماء وراجع طبيبك قريبًا لتقييم وظائف الكلى؛ لا تأخذ مسكنات دون استشارة.",
    },
    "urea": {
        "high": "اشرب كمية كافية من الماء وراجع طبيبك لتقييم وظائف الكلى.",
    },
    "tsh": {
        "high": "راجع طبيبك؛ ارتفاع هذا الهرمون قد يعني خمول الغدة الدرقية ويحتاج متابعة.",
        "low": "راجع طبيبك؛ انخفاض هذا الهرمون قد يعني نشاط الغدة الدرقية ويحتاج متابعة.",
    },
    "wbc": {
        "high": "راجع طبيبك؛ ارتفاع كريات الدم البيضاء غالبًا يعني وجود التهاب أو عدوى.",
        "low": "راجع طبيبك؛ انخفاض كريات الدم البيضاء يضعف مقاومة الجسم للعدوى.",
    },
    "platelets": {
        "low": "راجع طبيبك؛ انخفاض الصفائح يزيد خطر النزيف والكدمات.",
        "high": "راجع طبيبك لتقييم ارتفاع الصفائح الدموية.",
    },
    "calcium": {
        "low": "تناول أغذية غنية بالكالسيوم مثل الحليب ومشتقاته، وراجع طبيبك.",
        "high": "راجع طبيبك؛ ارتفاع الكالسيوم يحتاج تقييمًا.",
    },
    "vitamin_b12": {
        "low": "راجع طبيبك؛ نقص فيتامين ب12 شائع وعلاجه بسيط لكنه يحتاج تشخيصًا.",
    },
    "alt": {
        "high": "راجع طبيبك لتقييم صحة الكبد؛ تجنب الكحول والأدوية غير الضرورية حتى المراجعة.",
    },
    "ast": {
        "high": "راجع طبيبك لتقييم صحة الكبد.",
    },
    "crp": {
        "high": "راجع طبيبك؛ ارتفاع هذا البروتين يدل على وجود التهاب في الجسم.",
    },
    "esr": {
        "high": "راجع طبيبك؛ ارتفاع سرعة الترسيب يدل غالبًا على التهاب أو عدوى.",
    },
    "sodium": {
        "low": "راجع طبيبك؛ انخفاض الصوديوم يحتاج تقييمًا ولا يُعالج بشرب الماء المالح من نفسك.",
        "high": "راجع طبيبك؛ ارتفاع الصوديوم يحتاج تقييمًا.",
    },
    "potassium": {
        "low": "راجع طبيبك؛ انخفاض البوتاسيوم قد يؤثر على القلب والعضلات.",
        "high": "راجع طبيبك فورًا؛ ارتفاع البوتاسيوم قد يؤثر على القلب.",
    },
}

GENERIC_RECOMMENDATION = {
    "low": "راجع طبيبك لمناقشة النتيجة، ولا تبدأ أي علاج أو مكمل من نفسك. كرر التحليل في الموعد الذي يحدده الطبيب.",
    "high": "راجع طبيبك لمناقشة النتيجة، ولا تبدأ أي علاج أو مكمل من نفسك. كرر التحليل في الموعد الذي يحدده الطبيب.",
    "normal": "لا حاجة لإجراء خاص — حافظ على نمط حياة صحي وأعد التحليل في الفحص الدوري القادم.",
    "critical": "راجع الطبيب فورًا أو توجه لأقرب طوارئ؛ هذه القيمة حرجة ولا تنتظر.",
}

SPECIFIC_QUESTIONS = {
    "hemoglobin": {
        "low": ["ما سبب انخفاض الهيموغلوبين عندي؟", "هل أحتاج فحص مخزون الحديد (فيريتين)؟", "هل أحتاج علاجًا أم يكفي تعديل الغذاء؟"],
    },
    "ferritin": {
        "low": ["ما سبب نقص مخزون الحديد عندي؟", "كم مدة العلاج التي أحتاجها؟", "متى أعيد فحص الفيريتين؟"],
    },
    "vitamin_d": {
        "low": ["كم جرعة فيتامين د التي تناسبني؟", "كم مدة العلاج؟", "متى أعيد التحليل؟"],
    },
    "hba1c": {
        "high": ["ما هدفي من السكر التراكمي؟", "هل أحتاج تعديل جرعة الدواء؟", "ما التغييرات الغذائية التي تنصحني بها؟"],
    },
    "fasting_glucose": {
        "high": ["هل هذا يعني أنني مصاب بالسكري؟", "ما الخطة الغذائية المناسبة لي؟", "متى أعيد قياس السكر؟"],
    },
    "ldl": {
        "high": ["ما هدفي من الكوليسترول الضار؟", "هل أحتاج دواءً أم يكفي تغيير نمط الحياة؟", "متى أعيد تحليل الدهون؟"],
    },
    "creatinine": {
        "high": ["هل وظائف الكلى عندي سليمة؟", "ما الأدوية التي يجب أن أتجنبها؟", "متى أعيد تحليل الكلى؟"],
    },
}


def _questions(test_id, name_ar, direction):
    specific = SPECIFIC_QUESTIONS.get(test_id, {}).get(direction)
    if specific:
        return specific
    if direction == "low":
        return [
            f"ما سبب انخفاض {name_ar} عندي؟",
            "هل أحتاج فحوصات إضافية؟",
            "هل أحتاج علاجًا أم يكفي تعديل الغذاء؟",
        ]
    if direction == "high":
        return [
            f"ما سبب ارتفاع {name_ar} عندي؟",
            "هل هذا الارتفاع خطير؟",
            "متى أعيد التحليل؟",
        ]
    return [
        f"هل نتيجة {name_ar} جيدة بالنسبة لعمري وحالتي؟",
        "متى أعيد هذا التحليل؟",
    ]


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------
def classify(test, value, sex=None):
    """Return (status, direction) for a value against the reference ranges."""
    low, high = sex_range(test, sex)
    if value <= float(test["critical_low"]):
        return STATUS_RED, "حرج منخفض"
    if value >= float(test["critical_high"]):
        return STATUS_RED, "حرج مرتفع"
    if value < low:
        return STATUS_YELLOW, "منخفض"
    if value > high:
        return STATUS_YELLOW, "مرتفع"
    return STATUS_GREEN, "طبيعي"


def _explanation(test, value, status, direction):
    name = test["name_ar"]
    unit = test["unit"]
    if direction == "طبيعي":
        return f"قيمة {name} طبيعية ({value:g} {unit})، وهذا مؤشر جيد."
    if direction == "منخفض":
        return "القيمة أقل من الطبيعي قليلًا. " + test["low_ar"]
    if direction == "مرتفع":
        return "القيمة أعلى من الطبيعي قليلًا. " + test["high_ar"]
    if direction == "حرج منخفض":
        return "القيمة منخفضة بشكل حرج وتحتاج مراجعة الطبيب فورًا. " + test["low_ar"]
    return "القيمة مرتفعة بشكل حرج وتحتاج مراجعة الطبيب فورًا. " + test["high_ar"]


def _recommendation(test_id, direction):
    if direction == "طبيعي":
        return GENERIC_RECOMMENDATION["normal"]
    if direction in ("حرج منخفض", "حرج مرتفع"):
        return GENERIC_RECOMMENDATION["critical"]
    key = "low" if direction == "منخفض" else "high"
    return RECOMMENDATIONS.get(test_id, {}).get(key, GENERIC_RECOMMENDATION[key])


def _build_result(test, value, sex=None, confidence=None, unit=None):
    low, high = sex_range(test, sex)
    status, direction = classify(test, value, sex=sex)
    return {
        "test_id": test["id"],
        "name_en": test["name_en"],
        "name_ar": test["name_ar"],
        "gloss_ar": test.get("gloss_ar", ""),
        "value": value,
        "unit": unit or test["unit"],
        "normal_range": {"low": low, "high": high},
        "status": status,
        "direction": direction,
        "explanation_ar": _explanation(test, value, status, direction),
        "recommendation_ar": _recommendation(test["id"], direction),
        "questions_ar": _questions(test["id"], test["name_ar"], direction),
        "confidence": confidence,
    }


# ---------------------------------------------------------------------------
# Smart linking between related tests (executive summary)
# ---------------------------------------------------------------------------
def _is_low(result):
    return result["direction"] in ("منخفض", "حرج منخفض")


def _is_high(result):
    return result["direction"] in ("مرتفع", "حرج مرتفع")


def _link_alerts(by_id):
    """Rule-based alerts connecting related tests."""
    alerts = []

    def worst(*tids):
        stats = [by_id[t]["status"] for t in tids if t in by_id]
        if STATUS_RED in stats:
            return STATUS_RED
        if STATUS_YELLOW in stats:
            return STATUS_YELLOW
        return STATUS_GREEN

    if "hemoglobin" in by_id and "ferritin" in by_id:
        if _is_low(by_id["hemoglobin"]) and _is_low(by_id["ferritin"]):
            alerts.append({
                "title_ar": "احتمال فقر دم بسبب نقص الحديد",
                "detail_ar": "الهيموغلوبين ومخزون الحديد منخفضان معًا، وهذا يشير غالبًا إلى فقر دم ناتج عن نقص الحديد. راجع طبيبك لتأكيد السبب ووضع خطة علاج.",
                "severity": worst("hemoglobin", "ferritin"),
                "tests": ["hemoglobin", "ferritin"],
            })
    if "hba1c" in by_id and "fasting_glucose" in by_id:
        if _is_high(by_id["hba1c"]) and _is_high(by_id["fasting_glucose"]):
            alerts.append({
                "title_ar": "تنبيه: ضبط السكري يحتاج متابعة",
                "detail_ar": "السكر التراكمي وسكر الدم الصائم مرتفعان معًا، ما يعني أن ضبط السكر غير كافٍ حاليًا. راجع طبيبك لمراجعة خطة العلاج والغذاء.",
                "severity": worst("hba1c", "fasting_glucose"),
                "tests": ["hba1c", "fasting_glucose"],
            })
    if all(t in by_id for t in ("ldl", "triglycerides", "hdl")):
        if _is_high(by_id["ldl"]) and _is_high(by_id["triglycerides"]) and _is_low(by_id["hdl"]):
            alerts.append({
                "title_ar": "تنبيه: خطر على صحة القلب والشرايين",
                "detail_ar": "الكوليسترول الضار والدهون الثلاثية مرتفعان والكوليسترول النافع منخفض — هذا المزيج يرفع خطر أمراض القلب. راجع طبيبك لمناقشة خطة لخفض الدهون.",
                "severity": worst("ldl", "triglycerides", "hdl"),
                "tests": ["ldl", "triglycerides", "hdl"],
            })
    if "creatinine" in by_id and "urea" in by_id:
        if _is_high(by_id["creatinine"]) and _is_high(by_id["urea"]):
            alerts.append({
                "title_ar": "تنبيه: وظائف الكلى تحتاج تقييمًا",
                "detail_ar": "الكرياتينين واليوريا مرتفعان معًا، ما قد يدل على ضعف في وظائف الكلى. راجع طبيبك قريبًا ولا تأخذ مسكنات دون استشارة.",
                "severity": worst("creatinine", "urea"),
                "tests": ["creatinine", "urea"],
            })
    if "vitamin_d" in by_id and "calcium" in by_id:
        if _is_low(by_id["vitamin_d"]) and _is_low(by_id["calcium"]):
            alerts.append({
                "title_ar": "تنبيه: صحة العظام",
                "detail_ar": "فيتامين د والكالسيوم منخفضان معًا، وهذا قد يؤثر على قوة العظام مع الوقت. راجع طبيبك لمناقشة المكملات والغذاء المناسب.",
                "severity": worst("vitamin_d", "calcium"),
                "tests": ["vitamin_d", "calcium"],
            })
    return alerts


def _summarize(results, alerts, flagged_count=0):
    counts = {
        STATUS_GREEN: sum(1 for r in results if r["status"] == STATUS_GREEN),
        STATUS_YELLOW: sum(1 for r in results if r["status"] == STATUS_YELLOW),
        STATUS_RED: sum(1 for r in results if r["status"] == STATUS_RED),
    }
    if counts[STATUS_RED]:
        overall = STATUS_RED
    elif counts[STATUS_YELLOW]:
        overall = STATUS_YELLOW
    else:
        overall = STATUS_GREEN
    total = len(results)
    if total == 0 and flagged_count:
        text = (
            f"تم استخراج {flagged_count} قراءات لكنها غير واضحة بما يكفي "
            f"لتفسيرها. {GATE_MESSAGE}"
        )
    elif total == 0:
        text = "لم يتم استخراج أي تحليل من المدخلات."
    elif overall == STATUS_GREEN:
        text = f"الخلاصة: جميع التحاليل ({total}) ضمن النطاق الطبيعي — لا توجد قيم تستدعي القلق، وحافظ على الفحص الدوري."
    else:
        parts = [f"الخلاصة: من أصل {total} تحاليل: {counts[STATUS_GREEN]} طبيعية، و{counts[STATUS_YELLOW]} تحتاج متابعة، و{counts[STATUS_RED]} حرجة."]
        if counts[STATUS_RED]:
            parts.append("هناك قيم حرجة تستدعي مراجعة الطبيب فورًا.")
        elif counts[STATUS_YELLOW]:
            parts.append("هناك قيم خارج النطاق تحتاج متابعة مع الطبيب.")
        if alerts:
            parts.append(" و".join(a["title_ar"] for a in alerts) + ".")
        text = " ".join(parts)
    if flagged_count and total > 0:
        text += f" ملاحظة: {flagged_count} قراءات تحتاج تأكيدًا قبل الاعتماد عليها."
    return {
        "overall_status": overall,
        "counts": counts,
        "alerts": alerts,
        "text_ar": text,
    }


# ---------------------------------------------------------------------------
# Core: analyze a dict of values
# ---------------------------------------------------------------------------
def analyze_dict(values, sex=None, confidences=None):
    """Analyze structured input: {test_key: numeric_value}.

    sex: "male" / "female" / None (union range + a note when None).
    confidences: optional {test_key: 0.0-1.0} — any value < 0.80 is
    routed through the safety gate and NOT interpreted.
    """
    reference = load_lab_reference()
    confidences = confidences or {}

    raw_items = []
    unmatched = []
    seen_ids = set()
    for key, value in (values or {}).items():
        test_id = resolve_test(key)
        if test_id is None:
            unmatched.append(str(key))
            continue
        if test_id in seen_ids:
            continue
        seen_ids.add(test_id)
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            unmatched.append(str(key))
            continue
        raw_items.append({
            "test_id": test_id,
            "value": numeric,
            "confidence": confidences.get(key, confidences.get(test_id)),
        })

    verdict = gate_check(raw_items, sex=sex)
    blocked_ids = {f["test_id"] for f in verdict["flagged_items"]}

    results = []
    flagged = []
    for item in raw_items:
        test = reference[item["test_id"]]
        if item["test_id"] in blocked_ids:
            flag = next(f for f in verdict["flagged_items"] if f["test_id"] == item["test_id"])
            flagged.append({
                "test_id": item["test_id"],
                "name_en": test["name_en"],
                "name_ar": test["name_ar"],
                "gloss_ar": test.get("gloss_ar", ""),
                "value": item["value"],
                "unit": test["unit"],
                "status": STATUS_VERIFY,
                "issue": flag["issue"],
                "suggested_value": flag.get("suggested_value"),
                "message_ar": flag["message_ar"],
                "confidence": item.get("confidence"),
            })
            continue
        results.append(_build_result(test, item["value"], sex=sex, confidence=item.get("confidence")))

    by_id = {r["test_id"]: r for r in results}
    alerts = _link_alerts(by_id)
    summary = _summarize(results, alerts, flagged_count=len(flagged))
    if flagged:
        summary["overall_status"] = STATUS_VERIFY

    sex_note = None
    if sex not in ("male", "female"):
        sex_note = "لم يُحدد جنس المريض — استُخدم النطاق المشترك للجنسين؛ النطاقات الخاصة بالجنس أدق."

    return {
        "patient": {"sex": sex or "غير محدد", "sex_note_ar": sex_note},
        "results": results,
        "flagged": flagged,
        "unmatched": unmatched,
        "summary": summary,
        "gate": verdict,
        "disclaimer": DISCLAIMER,
    }


# ---------------------------------------------------------------------------
# Text / PDF extraction
# ---------------------------------------------------------------------------
def _wrap_boundaries(token):
    """Add \\b only on the sides where the token edge is a word character
    (so tokens ending in '+' or ')' like 'Na+' still match)."""
    start = r"\b" if token[:1].isalnum() or token[:1] == "_" else ""
    end = r"\b" if token[-1:].isalnum() or token[-1:] == "_" else ""
    return start + token + end


def _test_alternatives(test):
    alts = {test["name_en"], test["name_ar"]}
    alts.update(test.get("abbreviations", []))
    head = test["name_en"].split("(")[0].strip()
    if head:
        alts.add(head)
    # longest first so "HbA1c" wins over "Hb", "LDL Cholesterol" over "LDL"
    ordered = sorted((a.strip() for a in alts if a and a.strip()), key=len, reverse=True)
    parts = []
    for alt in ordered:
        esc = re.escape(alt).replace(r"\ ", r"\s+")
        parts.append(_wrap_boundaries(esc))
    return "|".join(parts)


def _parse_number(raw):
    raw = raw.strip().replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return None


_NUMBER = r"(?P<value>-?\d+(?:[.,]\d+)?)"
_UNIT = r"(?:\s+(?![-+]?\d+[.,]\d)(?P<unit>[A-Za-zµμ%\/^³²\u0600-\u06FF][\wµμ%\/^³².\u0600-\u06FF-]{0,11}))?"


def extract_from_text(text):
    """Smart regex extraction of lab values from free text / PDF text.

    Two-pass with conflict resolution: every candidate match is collected,
    then overlapping candidates are resolved in favour of the LONGEST
    matched name — so "LDL Cholesterol 148" belongs to LDL (not to the
    bare "Cholesterol" test) and "HbA1c (Glycated Hemoglobin) 8.2" belongs
    to HbA1c (not to Hemoglobin). Arabic-Indic digits are normalized first.

    Returns {"values": {test_id: value}, "units": {test_id: unit},
    "raw_matches": [...]}.
    """
    text = (text or "").translate(ARABIC_DIGITS)
    reference = load_lab_reference()
    candidates = []

    for test_id, test in reference.items():
        pattern = re.compile(
            r"(?P<name>" + _test_alternatives(test) + r")"
            r"[^0-9\n]{0,15}?" + _NUMBER + _UNIT,
            re.IGNORECASE,
        )
        for match in pattern.finditer(text):
            value = _parse_number(match.group("value"))
            if value is None:
                continue
            candidates.append({
                "test_id": test_id,
                "name": match.group("name"),
                "name_len": len(match.group("name")),
                "value": value,
                "unit": match.group("unit"),
                "span": match.span(),
                "raw": match.group(0).strip(),
            })

    # longest name first, then earliest position; accept only if the span
    # does not overlap an already accepted match
    candidates.sort(key=lambda c: (-c["name_len"], c["span"][0]))
    values, units, raw_matches = {}, {}, {}
    taken_spans = []
    for cand in candidates:
        start, end = cand["span"]
        if any(start < taken_end and end > taken_start for taken_start, taken_end in taken_spans):
            continue
        taken_spans.append((start, end))
        if cand["test_id"] in values:
            continue
        values[cand["test_id"]] = cand["value"]
        if cand["unit"]:
            units[cand["test_id"]] = cand["unit"].strip()
        raw_matches[cand["test_id"]] = cand["raw"]

    return {"values": values, "units": units, "raw_matches": raw_matches}


def extract_text_from_pdf(path):
    """Extract text from a lab PDF — pdfplumber first, pypdf fallback.
    Imports are lazy so this module imports fine without either library."""
    try:
        import pdfplumber
    except ImportError:
        pdfplumber = None
    if pdfplumber is not None:
        try:
            pages = []
            with pdfplumber.open(str(path)) as pdf:
                for page in pdf.pages:
                    pages.append(page.extract_text() or "")
            return "\n".join(pages)
        except Exception:
            pass  # fall through to pypdf
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError(
            "لا يمكن قراءة ملف PDF — ثبّت pdfplumber أو pypdf "
            "(pip install pdfplumber pypdf)"
        )
    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def analyze_text(text, sex=None):
    """Analyze free text (e.g. pasted lab report) or extracted PDF text."""
    extracted = extract_from_text(text)
    report = analyze_dict(extracted["values"], sex=sex)
    # keep the unit actually printed in the report when we captured one
    for result in report["results"]:
        if result["test_id"] in extracted["units"]:
            result["unit"] = extracted["units"][result["test_id"]]
    report["extracted_raw"] = extracted["raw_matches"]
    return report


def analyze_pdf(path, sex=None):
    """Analyze a real lab PDF file."""
    return analyze_text(extract_text_from_pdf(path), sex=sex)


# ---------------------------------------------------------------------------
# OCR image path
# ---------------------------------------------------------------------------
_RAPIDOCR_ENGINE = None


def _ocr_rapidocr(path):
    """Pure-Python OCR fallback (RapidOCR / ONNX) for hosts without the
    tesseract binary — e.g. Render's native Python environment, where
    packages.txt is ignored and no apt packages are installed.

    Same contract as the Tesseract path: real per-line confidences are
    returned and the safety gate still blocks anything below 0.80.
    Returns None when RapidOCR itself is unavailable.
    """
    global _RAPIDOCR_ENGINE
    try:
        if _RAPIDOCR_ENGINE is None:
            import os

            # Render free tier has 512MB RAM: single-threaded ONNX and no
            # angle classifier keep peak RSS ~300MB instead of >512MB
            # (which OOM-killed the live app mid-OCR, 9 Dec 2026).
            os.environ.setdefault("OMP_NUM_THREADS", "1")
            from rapidocr_onnxruntime import RapidOCR

            _RAPIDOCR_ENGINE = RapidOCR(use_angle_cls=False)
    except Exception:
        return None
    try:
        # Downscale large photos before detection: same reading quality
        # on printed reports, far less memory.
        from PIL import Image
        import numpy as np

        image = Image.open(str(path)).convert("RGB")
        image.thumbnail((1100, 1100))
        result, _elapsed = _RAPIDOCR_ENGINE(np.asarray(image))
    except Exception:
        return None
    if not result:
        return {
            "status": STATUS_VERIFY,
            "ocr_confidence": 0.0,
            "text": None,
            "words": [],
            "reason_ar": "تعذرت قراءة الصورة.",
            "message_ar": GATE_MESSAGE,
        }
    import unicodedata

    # Group detected boxes into reading lines (top-to-bottom, then
    # left-to-right) so extract_from_text sees "Name value unit" rows.
    boxes = []
    for box, text, conf in result:
        text = unicodedata.normalize("NFKC", (text or "")).strip()
        if not text:
            continue
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        boxes.append({
            "x": min(xs), "y": sum(ys) / len(ys),
            "h": max(ys) - min(ys) or 1.0,
            "text": text, "confidence": float(conf),
        })
    boxes.sort(key=lambda b: (b["y"], b["x"]))
    lines = []
    for b in boxes:
        if lines and abs(b["y"] - lines[-1][0]["y"]) <= max(b["h"], lines[-1][0]["h"]) * 0.6:
            lines[-1].append(b)
        else:
            lines.append([b])
    words = []
    confs = []
    text_lines = []
    for line in lines:
        line.sort(key=lambda b: b["x"])
        text_lines.append(" ".join(b["text"] for b in line))
        for b in line:
            confs.append(b["confidence"])
            for word in b["text"].split():
                words.append({"text": word, "confidence": b["confidence"]})
    mean_conf = sum(confs) / len(confs) if confs else 0.0
    return {
        "status": "OK",
        "ocr_confidence": round(mean_conf, 3),
        "text": "\n".join(text_lines),
        "words": words,
        "reason_ar": f"تمت قراءة الصورة بثقة متوسطة {mean_conf:.0%}.",
        "message_ar": None,
    }


def ocr_image(path):
    """Read a lab/medicine image with Tesseract (free, local).

    Returns {"status": "OK"|"NEEDS_VERIFICATION", "ocr_confidence": 0-1,
    "text": str|None, "words": [{text, confidence}], "message_ar": ...}.
    When OCR is unavailable the reading is routed through the safety gate
    — it is NEVER guessed.
    """
    try:
        import pytesseract
        from PIL import Image
    except ImportError:
        fallback = _ocr_rapidocr(path)
        if fallback is not None:
            return fallback
        return {
            "status": STATUS_VERIFY,
            "ocr_confidence": 0.0,
            "text": None,
            "words": [],
            "reason_ar": "محرك قراءة الصور (OCR) غير متوفر على هذا الجهاز.",
            "message_ar": GATE_MESSAGE,
        }
    if shutil.which("tesseract") is None:
        # e.g. Render native env: no apt packages, packages.txt ignored.
        fallback = _ocr_rapidocr(path)
        if fallback is not None:
            return fallback
        return {
            "status": STATUS_VERIFY,
            "ocr_confidence": 0.0,
            "text": None,
            "words": [],
            "reason_ar": "برنامج Tesseract غير مثبّت على هذا الجهاز.",
            "message_ar": GATE_MESSAGE,
        }
    try:
        image = Image.open(str(path))
    except Exception as exc:
        return {
            "status": STATUS_VERIFY,
            "ocr_confidence": 0.0,
            "text": None,
            "words": [],
            "reason_ar": f"تعذر فتح الصورة: {exc}",
            "message_ar": GATE_MESSAGE,
        }
    for lang in ("eng+ara", "eng"):
        try:
            data = pytesseract.image_to_data(
                image, lang=lang, output_type=pytesseract.Output.DICT
            )
            text = pytesseract.image_to_string(image, lang=lang)
            break
        except Exception:
            if lang == "eng":
                return {
                    "status": STATUS_VERIFY,
                    "ocr_confidence": 0.0,
                    "text": None,
                    "words": [],
                    "reason_ar": "تعذرت قراءة الصورة.",
                    "message_ar": GATE_MESSAGE,
                }
            continue
    words = []
    confs = []
    for i, word in enumerate(data.get("text", [])):
        word = (word or "").strip()
        if not word:
            continue
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError, IndexError):
            conf = -1.0
        words.append({"text": word, "confidence": conf / 100.0 if conf >= 0 else None})
        if conf >= 0:
            confs.append(conf / 100.0)
    mean_conf = sum(confs) / len(confs) if confs else 0.0
    return {
        "status": "OK",
        "ocr_confidence": round(mean_conf, 3),
        "text": text,
        "words": words,
        "reason_ar": f"تمت قراءة الصورة بثقة متوسطة {mean_conf:.0%}.",
        "message_ar": None,
    }


def analyze_image(path, sex=None):
    """OCR a lab/medicine image, gate it, then interpret it.

    Per-word confidences are attached to the matching extracted values;
    any value below 0.80 blocks interpretation of that value.
    """
    ocr = ocr_image(path)
    if ocr["status"] != "OK":
        verdict = {
            "allowed": False,
            "status": STATUS_VERIFY,
            "reason_ar": ocr.get("reason_ar", "") + " " + GATE_MESSAGE,
            "flagged_items": [],
            "disclaimer": DISCLAIMER,
        }
        return {
            "patient": {"sex": sex or "غير محدد", "sex_note_ar": None},
            "results": [],
            "flagged": [],
            "unmatched": [],
            "summary": {
                "overall_status": STATUS_VERIFY,
                "counts": {STATUS_GREEN: 0, STATUS_YELLOW: 0, STATUS_RED: 0},
                "alerts": [],
                "text_ar": "تعذرت قراءة الصورة — " + GATE_MESSAGE,
            },
            "gate": verdict,
            "ocr": ocr,
            "disclaimer": DISCLAIMER,
        }

    extracted = extract_from_text(ocr["text"])
    word_conf = {}
    for word in ocr["words"]:
        if word["confidence"] is not None:
            word_conf.setdefault(word["text"], word["confidence"])
    confidences = {}
    for test_id, value in extracted["values"].items():
        key = f"{value:g}"
        alt = f"{value:.1f}"
        conf = word_conf.get(key, word_conf.get(alt, ocr["ocr_confidence"]))
        confidences[test_id] = conf

    report = analyze_dict(extracted["values"], sex=sex, confidences=confidences)
    report["ocr"] = ocr
    report["extracted_raw"] = extracted["raw_matches"]
    return report
