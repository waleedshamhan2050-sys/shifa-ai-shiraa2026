# -*- coding: utf-8 -*-
"""Drug interaction engine for Shifa AI — Phase 3.

Three-step mechanism:
  1. Normalization: every trade name (Arabic/English) is mapped to the exact
     scientific name — first from the Phase 1 local database, then from a
     small clearly-labelled extension table (supplements + drugs outside the
     local 40), then by fuzzy matching (difflib, cutoff 0.8), then live via
     RxNorm. Unknown drugs are reported as unknown — never guessed.
  2. Pairwise check over all N*(N-1)/2 pairs against the local 35
     interactions plus a small supplementary table of standard-pharmacology
     pairs (labelled, NOT part of the Phase 1 JSON).
  3. Drug Risk Score 0-100 (W4 risk application) + duplicate-therapy and
     food/organ warnings.

Risk Score formula (documented, fixed):
    each HIGH interaction      +35
    each MODERATE interaction  +15
    each duplicated ingredient +30
    each food/organ warning    +10
    total capped at 100.
Bands:  0-19  أخضر (آمن) | 20-49 أصفر (يحتاج متابعة) | 50-100 أحمر (خطر).
"""
import difflib
import json
import re
from functools import lru_cache
from pathlib import Path

from . import openfda_client

DISCLAIMER = (
    "هذا التقرير للتوعية فقط وليس تشخيصًا طبيًا — "
    "راجع طبيبك أو الصيدلي قبل تغيير أي دواء."
)

SCORE_HIGH = 35
SCORE_MODERATE = 15
SCORE_DUPLICATE = 30
SCORE_WARNING = 10
FUZZY_CUTOFF = 0.8

DRUGS_PATH = Path(__file__).resolve().parent.parent / "data" / "drug_interactions_ar.json"

# ---------------------------------------------------------------------------
# Extension table — supplements and drugs NOT in the Phase 1 JSON (40 drugs).
# Clearly separated from the Phase 1 database; the Phase 1 file is never
# edited by this engine.
# ---------------------------------------------------------------------------
EXTENSION_DRUGS = {
    "vitamin_d": {
        "id": "vitamin_d",
        "name_en": "Vitamin D (Cholecalciferol)",
        "name_ar": "فيتامين د (كوليكالسيفيرول)",
        "brand_names": ["Vitamin D3", "Vidrop", "Osso-D"],
        "category_ar": "مكمل غذائي — فيتامين",
        "notes_ar": "يُؤخذ مع وجبة تحتوي دهونًا لامتصاص أفضل.",
    },
    "iron": {
        "id": "iron",
        "name_en": "Iron (Ferrous Sulfate)",
        "name_ar": "حديد (كبريتات الحديدوز)",
        "brand_names": ["Ferrous Sulfate", "Fero-Grad", "Ferrograd"],
        "category_ar": "مكمل غذائي — حديد",
        "notes_ar": "يُؤخذ على معدة فارغة أو بعيدًا عن الشاي والقهوة والكالسيوم.",
    },
    "calcium": {
        "id": "calcium",
        "name_en": "Calcium (Calcium Carbonate)",
        "name_ar": "كالسيوم (كربونات الكالسيوم)",
        "brand_names": ["Caltrate", "Oscal", "Calcium Carbonate"],
        "category_ar": "مكمل غذائي — كالسيوم",
        "notes_ar": "يقلل امتصاص الحديد والليفوثيروكسين؛ يُفصل عنهما بساعتين على الأقل.",
    },
    "sildenafil": {
        "id": "sildenafil",
        "name_en": "Sildenafil",
        "name_ar": "سيلدينافيل",
        "brand_names": ["Viagra", "Silden", "Revatio"],
        "category_ar": "منشط — مثبط PDE5",
        "notes_ar": "يُمنع تمامًا مع أدوية النترات.",
    },
    "nitroglycerin": {
        "id": "nitroglycerin",
        "name_en": "Nitroglycerin",
        "name_ar": "نيتروجليسرين",
        "brand_names": ["Nitrostat", "Nitrolingual", "Nitro-Dur"],
        "category_ar": "نيترات — موسع شرايين القلب",
        "notes_ar": "دواء قلب يُستخدم لألم الصدر؛ يُمنع مع السيلدينافيل.",
    },
    "isosorbide_dinitrate": {
        "id": "isosorbide_dinitrate",
        "name_en": "Isosorbide Dinitrate",
        "name_ar": "إيزوسوربيد ثنائي النترات",
        "brand_names": ["Isordil", "Dinitrate"],
        "category_ar": "نيترات — موسع شرايين القلب",
        "notes_ar": "يُمنع مع السيلدينافيل.",
    },
    "isosorbide_mononitrate": {
        "id": "isosorbide_mononitrate",
        "name_en": "Isosorbide Mononitrate",
        "name_ar": "إيزوسوربيد أحادي النترات",
        "brand_names": ["Imdur", "Mononitrate"],
        "category_ar": "نيترات — موسع شرايين القلب",
        "notes_ar": "يُمنع مع السيلدينافيل.",
    },
}

# Common Arabic transliterations of trade names (stored already normalized:
# أ/إ/آ -> ا, ة -> ه, ى -> ي, diacritics stripped).
ARABIC_ALIASES = {
    "بنادول": "paracetamol",
    "بانادول": "paracetamol",
    "ادول": "paracetamol",
    "بروفين": "ibuprofen",
    "ادفيل": "ibuprofen",
    "اسبرين": "aspirin",
    "وارفارين": "warfarin",
    "بلافيكس": "clopidogrel",
    "اوجمنتين": "amoxicillin_clavulanate",
    "جلوكوفاج": "metformin",
    "غلوكوفاج": "metformin",
    "كونكور": "bisoprolol",
    "ليبيتور": "atorvastatin",
    "نكسيوم": "esomeprazole",
    "لوسيك": "omeprazole",
    "زيثروماكس": "azithromycin",
    "سيبرو": "ciprofloxacin",
    "فولتارين": "diclofenac",
    "لازكس": "furosemide",
    "لانتوس": "insulin_glargine",
    "جانوفيا": "sitagliptin",
    "فينتولين": "salbutamol",
    "زيرتك": "cetirizine",
    "فلاجيل": "metronidazole",
    "ديفلوكان": "fluconazole",
    "زوكور": "simvastatin",
    "كريستور": "rosuvastatin",
    "زاريلتو": "rivaroxaban",
    "اليكويس": "apixaban",
    "ترامال": "tramadol",
    "فاليوم": "diazepam",
    "فياجرا": "sildenafil",
    "فيتامين د": "vitamin_d",
    "حديد": "iron",
    "كالسيوم": "calcium",
    "نيتروجليسرين": "nitroglycerin",
}

# Supplementary standard-pharmacology pairs (NOT in the Phase 1 JSON).
# Each entry is a real, well-established interaction:
#  - Sildenafil + any nitrate: absolute contraindication (severe hypotension).
#  - Warfarin + Omeprazole: omeprazole (CYP2C19 inhibitor) raises warfarin
#    levels/INR — the omeprazole label itself warns to monitor INR.
KNOWN_CRITICAL_PAIRS = [
    {
        "drug_a": "sildenafil",
        "drug_b": "nitroglycerin",
        "severity": "High",
        "mechanism_ar": "السيلدينافيل مع النترات يوسّعان الأوعية الدموية بقوة معًا، فيهبط الضغط هبوطًا شديدًا ومفاجئًا.",
        "effect_ar": "هبوط ضغط حاد قد يسبب إغماءً أو أزمة قلبية وقد يكون قاتلًا.",
        "advice_ar": "ممنوع الجمع نهائيًا — إن تناولت السيلدينافيل وأحسست بألم صدر، أخبر الطوارئ فورًا ولا تأخذ النترات.",
    },
    {
        "drug_a": "sildenafil",
        "drug_b": "isosorbide_dinitrate",
        "severity": "High",
        "mechanism_ar": "السيلدينافيل مع الإيزوسوربيد يوسّعان الأوعية الدموية بقوة معًا، فيهبط الضغط هبوطًا شديدًا ومفاجئًا.",
        "effect_ar": "هبوط ضغط حاد قد يسبب إغماءً أو أزمة قلبية وقد يكون قاتلًا.",
        "advice_ar": "ممنوع الجمع نهائيًا — أخبر طبيبك فورًا إن كنت تأخذ الدواءين معًا.",
    },
    {
        "drug_a": "sildenafil",
        "drug_b": "isosorbide_mononitrate",
        "severity": "High",
        "mechanism_ar": "السيلدينافيل مع الإيزوسوربيد يوسّعان الأوعية الدموية بقوة معًا، فيهبط الضغط هبوطًا شديدًا ومفاجئًا.",
        "effect_ar": "هبوط ضغط حاد قد يسبب إغماءً أو أزمة قلبية وقد يكون قاتلًا.",
        "advice_ar": "ممنوع الجمع نهائيًا — أخبر طبيبك فورًا إن كنت تأخذ الدواءين معًا.",
    },
    {
        "drug_a": "warfarin",
        "drug_b": "omeprazole",
        "severity": "Moderate",
        "mechanism_ar": "الأوميبرازول يبطئ تكسير الوارفارين في الكبد، فيرتفع مستواه في الدم ويزداد مفعوله المميع.",
        "effect_ar": "ارتفاع INR وزيادة خطر النزيف (نزيف اللثة والأنف والكدمات).",
        "advice_ar": "راقب INR مع طبيبك عند بدء الأوميبرازول أو إيقافه، ولا تغير الجرعة من نفسك.",
    },
]

# Patient-condition aliases (Arabic + English -> canonical key).
CONDITION_ALIASES = {
    "kidney": "kidney",
    "renal": "kidney",
    "kidney disease": "kidney",
    "قصور الكلى": "kidney",
    "قصور الكلي": "kidney",
    "الكلى": "kidney",
    "كلى": "kidney",
    "فشل كلوي": "kidney",
    "liver": "liver",
    "الكبد": "liver",
    "كبد": "liver",
    "tea": "tea",
    "شاي": "tea",
    "coffee": "coffee",
    "قهوه": "coffee",
    "قهوة": "coffee",
    "calcium": "calcium",
    "كالسيوم": "calcium",
}


# ---------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------
_ARABIC_NORM = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي"})


def _norm(text):
    """Normalize a name for matching: lowercase, collapse spaces, unify
    Arabic alef/teh/yeh forms, strip diacritics and punctuation."""
    if text is None:
        return ""
    s = str(text).strip().lower()
    s = s.translate(_ARABIC_NORM)
    s = re.sub(r"[\u064b-\u0652\u0670]", "", s)  # Arabic diacritics
    s = re.sub(r"[\s\-_]+", " ", s)
    return s.strip()


@lru_cache(maxsize=1)
def _load_local():
    with open(DRUGS_PATH, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _exact_map():
    """normalized key -> drug record (Phase 1 DB + extension table)."""
    mapping = {}
    for drug in list(_load_local()["drugs"]) + list(EXTENSION_DRUGS.values()):
        keys = [drug["id"], drug["name_en"], drug["name_ar"]]
        keys += list(drug.get("brand_names", []))
        for key in keys:
            if key:
                mapping.setdefault(_norm(key), drug)
    for alias, drug_id in ARABIC_ALIASES.items():
        mapping.setdefault(_norm(alias), _drug_by_id(drug_id))
    return mapping


def _drug_by_id(drug_id):
    for drug in _load_local()["drugs"]:
        if drug["id"] == drug_id:
            return drug
    return EXTENSION_DRUGS.get(drug_id)


def _fuzzy_match(needle):
    """Best difflib match over all known keys (Latin + Arabic), or None."""
    candidates = list(_exact_map().keys())
    matches = difflib.get_close_matches(needle, candidates, n=1, cutoff=FUZZY_CUTOFF)
    if not matches:
        return None
    return _exact_map()[matches[0]]


def normalize_drug(raw_name, allow_rxnorm=True):
    """Map one free-text drug name to its scientific record.

    Returns {input, generic_id, name_en, name_ar, source, origin} where
    source is "local" | "rxnorm" | "unknown". Unknown drugs are reported
    as unknown — never guessed.
    """
    raw = (raw_name or "").strip()
    needle = _norm(raw)
    result = {"input": raw, "generic_id": None, "name_en": None,
              "name_ar": None, "source": "unknown", "origin": None}
    if not needle:
        return result

    drug = _exact_map().get(needle)
    origin = "phase1_db" if drug and drug["id"] not in EXTENSION_DRUGS else "extension"
    if drug is None:
        drug = _fuzzy_match(needle)
        origin = "phase1_db" if drug and drug["id"] not in EXTENSION_DRUGS else "extension"
    if drug is not None:
        result.update({"generic_id": drug["id"], "name_en": drug["name_en"],
                       "name_ar": drug["name_ar"], "source": "local",
                       "origin": origin})
        return result

    if allow_rxnorm:
        try:
            rxcui = openfda_client.search_rxnorm(raw)
        except Exception:
            rxcui = None
        if rxcui:
            result.update({"generic_id": "rxnorm:" + str(rxcui),
                           "name_en": raw, "name_ar": raw,
                           "source": "rxnorm", "origin": "rxnorm"})
            return result
    return result


# ---------------------------------------------------------------------------
# Pairwise interaction check
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _interaction_lookup():
    """frozenset({drug_a, drug_b}) -> interaction record (both directions)."""
    lookup = {}
    for inter in _load_local()["interactions"]:
        key = frozenset((inter["drug_a"], inter["drug_b"]))
        lookup[key] = dict(inter, source="local_db")
    for inter in KNOWN_CRITICAL_PAIRS:
        key = frozenset((inter["drug_a"], inter["drug_b"]))
        lookup[key] = dict(inter, source="known_critical")
    return lookup


def _food_organ_warnings(generic_ids, conditions):
    """Food / organ rules (standard pharmacology).

    - Iron must be separated from tea, coffee and calcium.
    - Metformin needs a doctor review when the patient has kidney disease.
    """
    warnings = []
    conds = {_normalize_condition(c) for c in (conditions or [])}
    conds.discard(None)
    if "iron" in generic_ids and (
        conds & {"tea", "coffee", "calcium"} or "calcium" in generic_ids
    ):
        warnings.append({
            "type": "food",
            "title_ar": "افصل الحديد عن الشاي والقهوة والكالسيوم",
            "detail_ar": "الشاي والقهوة والكالسيوم تمنع امتصاص الحديد؛ خذ الحديد قبل الأكل بساعة أو بعده بساعتين، وبعيدًا عن الشاي والقهوة بساعتين على الأقل.",
            "drugs": ["iron"],
        })
    if "metformin" in generic_ids and "kidney" in conds:
        warnings.append({
            "type": "organ",
            "title_ar": "ميتفورمين مع قصور الكلى — راجع الطبيب",
            "detail_ar": "مع قصور الكلى قد يتراكم الميتفورمين ويسبب الحماض اللبني (حالة نادرة لكن خطيرة). راجع طبيبك لمراجعة الجرعة أو إيقاف الدواء مؤقتًا.",
            "drugs": ["metformin"],
        })
    return warnings


def _normalize_condition(condition):
    return CONDITION_ALIASES.get(_norm(condition))


def risk_band(score):
    """0-19 أخضر | 20-49 أصفر | 50-100 أحمر."""
    if score >= 50:
        return "أحمر"
    if score >= 20:
        return "أصفر"
    return "أخضر"


def check_medications(drugs, patient_conditions=None, allow_rxnorm=True):
    """Check a patient's drug list.

    drugs: list of trade/scientific names (Arabic or English).
    patient_conditions: optional list, e.g. ["kidney", "tea"].
    Returns {normalized, interactions, duplicates, warnings, risk_score,
    risk_band, summary_ar, disclaimer}.
    """
    normalized = [normalize_drug(d, allow_rxnorm=allow_rxnorm) for d in (drugs or [])]
    known = [n for n in normalized if n["source"] != "unknown"]
    unknown = [n for n in normalized if n["source"] == "unknown"]
    generic_ids = [n["generic_id"] for n in known]

    # --- pairwise interactions (N*(N-1)/2 pairs, both directions) ---
    interactions = []
    lookup = _interaction_lookup()
    seen_pairs = set()
    for i in range(len(generic_ids)):
        for j in range(i + 1, len(generic_ids)):
            a, b = generic_ids[i], generic_ids[j]
            if a == b:
                continue  # same ingredient -> duplicate check below
            key = frozenset((a, b))
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            record = lookup.get(key)
            if record:
                interactions.append({
                    "drug_a": a,
                    "drug_b": b,
                    "drug_a_ar": _drug_by_id(a)["name_ar"] if _drug_by_id(a) else a,
                    "drug_b_ar": _drug_by_id(b)["name_ar"] if _drug_by_id(b) else b,
                    "severity": record["severity"],
                    "severity_ar": "خطير" if record["severity"] == "High" else "متوسط",
                    "mechanism_ar": record["mechanism_ar"],
                    "effect_ar": record["effect_ar"],
                    "advice_ar": record["advice_ar"],
                    "source": record["source"],
                })

    # --- duplicate therapy: same active ingredient under different names ---
    duplicates = []
    by_generic = {}
    for n in known:
        by_generic.setdefault(n["generic_id"], []).append(n["input"])
    for generic_id, inputs in by_generic.items():
        if len(inputs) >= 2:
            drug = _drug_by_id(generic_id)
            name_en = drug["name_en"] if drug else generic_id
            duplicates.append({
                "generic_id": generic_id,
                "ingredient_en": name_en,
                "ingredient_ar": drug["name_ar"] if drug else generic_id,
                "inputs": inputs,
                "severity": "High",
                "message_ar": (
                    "تحذير: تكرار لنفس المادة الفعالة (%s) — خطر جرعة زائدة!"
                    % name_en
                ),
                "advice_ar": "لا تأخذ الدواءين معًا؛ اختر واحدًا فقط بالجرعة التي وصفها الطبيب، واسأل الصيدلي قبل إضافة أي مسكن آخر.",
            })

    # --- food / organ warnings ---
    warnings = _food_organ_warnings(set(generic_ids), patient_conditions)

    # --- risk score (formula documented in the module docstring) ---
    score = 0
    for inter in interactions:
        score += SCORE_HIGH if inter["severity"] == "High" else SCORE_MODERATE
    score += SCORE_DUPLICATE * len(duplicates)
    score += SCORE_WARNING * len(warnings)
    score = min(score, 100)
    band = risk_band(score)

    # --- Arabic summary ---
    n_high = sum(1 for i in interactions if i["severity"] == "High")
    n_mod = len(interactions) - n_high
    parts = ["فحصت %d أدوية." % len(drugs or [])]
    if unknown:
        parts.append("لم أتعرف على: %s." % "، ".join(u["input"] for u in unknown))
    if n_high:
        parts.append("وجدت %d تداخلًا خطيرًا." % n_high)
    if n_mod:
        parts.append("وجدت %d تداخلًا متوسطًا يحتاج مراقبة." % n_mod)
    if duplicates:
        parts.append("يوجد تكرار لنفس المادة الفعالة: %s."
                    % "، ".join(d["ingredient_ar"] for d in duplicates))
    if warnings:
        parts.append("يوجد %d تنبيه غذائي/عضوي." % len(warnings))
    if band == "أخضر":
        parts.append("النتيجة العامة: آمنة — لا تداخلات خطيرة.")
    elif band == "أصفر":
        parts.append("النتيجة العامة: تحتاج متابعة مع الطبيب أو الصيدلي.")
    else:
        parts.append("النتيجة العامة: خطر — راجع الطبيب فورًا ولا تغير أي دواء من نفسك.")
    summary_ar = " ".join(parts)

    return {
        "normalized": normalized,
        "unknown": unknown,
        "interactions": interactions,
        "duplicates": duplicates,
        "warnings": warnings,
        "risk_score": score,
        "risk_band": band,
        "summary_ar": summary_ar,
        "disclaimer": DISCLAIMER,
    }
