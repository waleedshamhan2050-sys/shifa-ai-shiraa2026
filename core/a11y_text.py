# -*- coding: utf-8 -*-
"""Accessibility helpers for Shifa AI (HCI Phase 2 — elderly users).

Pure functions only (no Streamlit), so they are unit-testable:
  * speech text builders for the browser read-aloud widget
    (speechSynthesis, lang=ar-SA — zero server memory);
  * the WCAG AA contrast pairs actually used by the custom CSS in
    app.py, with a ratio calculator so a palette change that breaks
    AA fails a test instead of reaching an elderly user's phone.

Presentation only: nothing here changes medical content or the
safety gate.
"""

STATUS_WORD_AR = {
    "أخضر": "طبيعي",
    "أصفر": "يحتاج متابعة",
    "أحمر": "حرج، راجع الطبيب فورًا",
    "NEEDS_VERIFICATION": "يحتاج تأكيدًا",
}

SEVERITY_WORD_AR = {"High": "خطير", "Moderate": "متوسط"}


def lab_speech_text(report):
    """Arabic text read aloud for a lab report: summary, counts in
    words, each card's explanation + recommendation, flagged readings,
    and the disclaimer. Color is never the only carrier of meaning."""
    summary = report["summary"]
    counts = summary["counts"]
    parts = ["نتيجة فحص التحاليل."]
    parts.append(
        f"طبيعي: {counts.get('أخضر', 0)}. "
        f"يحتاج متابعة: {counts.get('أصفر', 0)}. "
        f"حرج: {counts.get('أحمر', 0)}."
    )
    if summary.get("text_ar"):
        parts.append(summary["text_ar"])
    for r in report.get("results", []):
        word = STATUS_WORD_AR.get(r["status"], r["status"])
        parts.append(f"{r['name_ar']}: {word}.")
        if r.get("explanation_ar"):
            parts.append(r["explanation_ar"])
        if r.get("recommendation_ar"):
            parts.append("التوصية: " + r["recommendation_ar"])
    for item in report.get("flagged", []):
        parts.append(
            f"قراءة تحتاج تأكيدًا: {item['name_ar']}. "
            "قارن الرقم بورقتك الأصلية، وإن اختلف أدخله يدويًا."
        )
    if report.get("disclaimer"):
        parts.append(report["disclaimer"])
    return " ".join(p.strip() for p in parts if p and p.strip())


def drug_speech_text(report):
    """Arabic text read aloud for a drug-interaction report."""
    band_word = STATUS_WORD_AR.get(report["risk_band"], report["risk_band"])
    parts = [
        f"نتيجة فحص الأدوية. درجة الخطورة {report['risk_score']} من 100، "
        f"وهي في النطاق: {band_word}."
    ]
    if report.get("summary_ar"):
        parts.append(report["summary_ar"])
    for dup in report.get("duplicates", []):
        parts.append("تكرار دوائي خفي. " + dup["message_ar"])
        if dup.get("advice_ar"):
            parts.append("التوصية: " + dup["advice_ar"])
    for inter in report.get("interactions", []):
        sev = SEVERITY_WORD_AR.get(inter["severity"], inter["severity"])
        parts.append(
            f"تداخل {sev} بين {inter['drug_a_ar']} و{inter['drug_b_ar']}."
        )
        if inter.get("effect_ar"):
            parts.append("الأثر: " + inter["effect_ar"])
        if inter.get("advice_ar"):
            parts.append("التوصية: " + inter["advice_ar"])
    if report.get("disclaimer"):
        parts.append(report["disclaimer"])
    return " ".join(p.strip() for p in parts if p and p.strip())


# ---------------------------------------------------------------------------
# WCAG AA contrast — every custom-CSS text/background pair in app.py.
# (label, foreground, background). All must stay >= 4.5:1.
# ---------------------------------------------------------------------------
CONTRAST_PAIRS = [
    ("body text on white", "#1A202C", "#FFFFFF"),
    ("headings on white", "#0D6E6E", "#FFFFFF"),
    ("button text on teal", "#FFFFFF", "#0D6E6E"),
    ("button hover text", "#FFFFFF", "#0A5656"),
    ("hero subtitle on gradient dark end", "#E6FFFA", "#0A5656"),
    ("hero subtitle on gradient mid", "#E6FFFA", "#0D6E6E"),
    ("hero subtitle on gradient light end", "#E6FFFA", "#0F766E"),
    ("hero title on gradient light end", "#FFFFFF", "#0F766E"),
    ("card text on green card", "#1A202C", "#F0FFF4"),
    ("card text on yellow card", "#1A202C", "#FFFFF0"),
    ("card text on red card", "#1A202C", "#FFF5F5"),
    ("card text on verify card", "#1A202C", "#FDF6E3"),
    ("green badge", "#22543D", "#C6F6D5"),
    ("yellow badge", "#744210", "#FEFCBF"),
    ("red badge", "#742A2A", "#FED7D7"),
    ("muted text on white", "#4A5568", "#FFFFFF"),
    ("gloss on green card", "#4A5568", "#F0FFF4"),
    ("gloss on yellow card", "#4A5568", "#FFFFF0"),
    ("gloss on red card", "#4A5568", "#FFF5F5"),
    ("footer on white", "#4A5568", "#FFFFFF"),
    ("slot head morning", "#FFFFFF", "#975A16"),
    ("slot head noon", "#FFFFFF", "#B45309"),
    ("slot head evening", "#FFFFFF", "#2B6CB0"),
    ("slot head bedtime", "#FFFFFF", "#2D3748"),
    ("gauge score green", "#276749", "#FFFFFF"),
    ("gauge score yellow", "#975A16", "#FFFFFF"),
    ("gauge score red", "#C53030", "#FFFFFF"),
    ("gate alert bold on red card", "#C53030", "#FFF5F5"),
]


def _relative_luminance(hex_color):
    h = hex_color.lstrip("#")
    channels = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]

    def linear(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(c) for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(foreground, background):
    """WCAG 2.x contrast ratio between two #RRGGBB colors."""
    l1 = _relative_luminance(foreground)
    l2 = _relative_luminance(background)
    if l1 < l2:
        l1, l2 = l2, l1
    return (l1 + 0.05) / (l2 + 0.05)
