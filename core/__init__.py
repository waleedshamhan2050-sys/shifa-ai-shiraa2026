# -*- coding: utf-8 -*-
"""Shifa AI core package — Phase 1: OpenFDA/RxNorm client + local fallback.
Phase 2: lab analyzer + medical safety guard (Confidence & Risk Gate).
Phase 3: drug interaction engine + daily dosage card generator."""
from .dosage_card_generator import build_schedule, generate_dosage_card
from .drug_interaction_engine import (
    check_medications,
    normalize_drug,
    risk_band,
)
from .lab_analyzer import (
    analyze_dict,
    analyze_image,
    analyze_pdf,
    analyze_text,
    extract_from_text,
    extract_text_from_pdf,
    ocr_image,
)
from .openfda_client import (
    find_interactions,
    find_local_by_name,
    get_drug_info,
    get_drug_label,
    get_local_fallback,
    search_rxnorm,
)
from .safety_guard import (
    CONFIDENCE_THRESHOLD,
    DISCLAIMER,
    GATE_MESSAGE,
    check_decimal_error,
    gate_check,
)

__all__ = [
    "get_drug_info",
    "get_drug_label",
    "get_local_fallback",
    "find_interactions",
    "find_local_by_name",
    "search_rxnorm",
    "analyze_dict",
    "analyze_text",
    "analyze_pdf",
    "analyze_image",
    "ocr_image",
    "extract_from_text",
    "extract_text_from_pdf",
    "gate_check",
    "check_decimal_error",
    "CONFIDENCE_THRESHOLD",
    "DISCLAIMER",
    "GATE_MESSAGE",
    "normalize_drug",
    "check_medications",
    "risk_band",
    "build_schedule",
    "generate_dosage_card",
]
