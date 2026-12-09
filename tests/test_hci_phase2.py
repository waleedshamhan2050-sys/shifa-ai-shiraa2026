# -*- coding: utf-8 -*-
"""HCI Phase 2 tests (accessibility & elderly users, 9 Dec 2026).

Verifies, without a browser:
  * every custom-CSS text/background pair meets WCAG AA >= 4.5:1,
    and the audited hex values are the ones actually in app.py;
  * touch targets >= 44px are declared in the CSS;
  * the large-font toggle + scaling CSS exist and are wired;
  * read-aloud speech text carries meaning in words (never color
    alone) for lab and drug reports, including flagged readings;
  * no icon-only control remains (the dosage delete button has text).
"""
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.a11y_text import (
    CONTRAST_PAIRS,
    contrast_ratio,
    drug_speech_text,
    lab_speech_text,
)

APP_SOURCE = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")


class TestContrastAA(unittest.TestCase):
    def test_all_pairs_meet_wcag_aa(self):
        for label, fg, bg in CONTRAST_PAIRS:
            with self.subTest(pair=label):
                self.assertGreaterEqual(
                    contrast_ratio(fg, bg), 4.5,
                    f"{label}: {fg} on {bg} = {contrast_ratio(fg, bg):.2f}:1",
                )

    def test_audited_colors_are_the_ones_in_app_css(self):
        # Every audited hex must appear in app.py, so the audit cannot
        # drift away from the shipped palette unnoticed.
        for label, fg, bg in CONTRAST_PAIRS:
            with self.subTest(pair=label):
                self.assertIn(fg, APP_SOURCE, f"{label} fg {fg} not in app.py")
                self.assertIn(bg, APP_SOURCE, f"{label} bg {bg} not in app.py")

    def test_ratio_calculator_sanity(self):
        self.assertAlmostEqual(contrast_ratio("#000000", "#FFFFFF"), 21.0, places=1)
        self.assertAlmostEqual(contrast_ratio("#FFFFFF", "#FFFFFF"), 1.0, places=5)


class TestTouchTargetsAndLargeFont(unittest.TestCase):
    def test_touch_targets_at_least_44px(self):
        for needle in [
            ".stButton > button, .stDownloadButton > button {\n    min-height: 48px",
            '[data-testid="stTabs"] button[role="tab"] {\n    min-height: 48px',
            '[data-testid="stFileUploaderDropzone"] { min-height: 76px; }',
            '[data-testid="stExpander"] summary { min-height: 48px; }',
        ]:
            self.assertIn(needle, APP_SOURCE)

    def test_large_font_toggle_wired(self):
        self.assertIn("وضع كبار السن", APP_SOURCE)
        self.assertIn('key="big_font"', APP_SOURCE)
        self.assertIn("SENIOR_CSS", APP_SOURCE)
        # Scaling covers base text, headings, cards, badges, buttons.
        for needle in ["html { font-size: 125%; }", ".card, .card p",
                       ".badge {", "min-height: 56px"]:
            self.assertIn(needle, APP_SOURCE)


class TestIconPlusText(unittest.TestCase):
    def test_delete_button_has_text_not_icon_only(self):
        self.assertIn('"🗑️ حذف"', APP_SOURCE)
        self.assertNotIn('button("🗑️"', APP_SOURCE)

    def test_status_badges_pair_color_with_word(self):
        for word in ["طبيعي", "يحتاج متابعة", "حرج — راجع الطبيب فورًا",
                     "يحتاج تأكيدًا"]:
            self.assertIn(word, APP_SOURCE)


LAB_REPORT = {
    "summary": {
        "overall_status": "أصفر",
        "counts": {"أخضر": 1, "أصفر": 1, "أحمر": 0},
        "text_ar": "بعض القيم تحتاج متابعة.",
        "alerts": [],
    },
    "results": [
        {
            "name_ar": "فيتامين ب12", "status": "أخضر",
            "explanation_ar": "قيمة طبيعية.", "recommendation_ar": "حافظ على نمطك.",
        },
        {
            "name_ar": "الهيموغلوبين", "status": "أصفر",
            "explanation_ar": "منخفض قليلًا.", "recommendation_ar": "راجع طبيبك.",
        },
    ],
    "flagged": [{"name_ar": "سكر الدم الصائم", "value": 142, "unit": "mg/dL"}],
    "disclaimer": "هذا التقرير للتوعية فقط.",
}

DRUG_REPORT = {
    "risk_score": 50,
    "risk_band": "أحمر",
    "summary_ar": "وجدنا تداخلًا خطيرًا.",
    "duplicates": [{
        "message_ar": "بنادول وأدول نفس المادة.",
        "advice_ar": "استخدم واحدًا منهما فقط.",
    }],
    "interactions": [{
        "drug_a_ar": "وارفارين", "drug_b_ar": "أسبرين", "severity": "High",
        "effect_ar": "خطر نزيف.", "advice_ar": "راجع الطبيب فورًا.",
    }],
    "disclaimer": "هذا التقرير للتوعية فقط.",
}


class TestReadAloudText(unittest.TestCase):
    def test_lab_speech_carries_words_not_color(self):
        text = lab_speech_text(LAB_REPORT)
        self.assertIn("طبيعي: 1", text)
        self.assertIn("فيتامين ب12: طبيعي", text)
        self.assertIn("الهيموغلوبين: يحتاج متابعة", text)
        self.assertIn("التوصية: راجع طبيبك", text)
        self.assertIn("قراءة تحتاج تأكيدًا: سكر الدم الصائم", text)
        self.assertTrue(text.endswith("هذا التقرير للتوعية فقط."))

    def test_drug_speech_carries_words_not_color(self):
        text = drug_speech_text(DRUG_REPORT)
        self.assertIn("درجة الخطورة 50 من 100", text)
        self.assertIn("حرج", text)
        self.assertIn("تكرار دوائي خفي", text)
        self.assertIn("تداخل خطير بين وارفارين وأسبرين", text)
        self.assertTrue(text.endswith("هذا التقرير للتوعية فقط."))

    def test_read_aloud_widget_uses_browser_speech(self):
        self.assertIn("speechSynthesis", APP_SOURCE)
        self.assertIn("ar-SA", APP_SOURCE)
        self.assertIn("🔊 استمع للنتيجة", APP_SOURCE)
        self.assertIn("⏹️ إيقاف القراءة", APP_SOURCE)
        self.assertIn("القراءة الصوتية غير متوفرة في هذا المتصفح", APP_SOURCE)


if __name__ == "__main__":
    unittest.main()
