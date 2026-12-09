# -*- coding: utf-8 -*-
"""Owner HCI spec (9 Dec 2026): senior mode, read-aloud everywhere,
gradient risk bar, duplicate badge, print CSS, WhatsApp label, trust strip."""
import pathlib
import unittest

from core.a11y_text import (
    SENIOR_CONTRAST_PAIRS,
    contrast_ratio,
    dosage_speech_text,
)

APP_SOURCE = pathlib.Path("app.py").read_text(encoding="utf-8")
TRUST = "أداة توعية مبنية على قواعد طبية موثّقة — لا نحفظ تقاريرك، والقرار دائماً للطبيب"


class TestSeniorMode(unittest.TestCase):
    def test_toggle_named_and_localstorage_only(self):
        self.assertIn("👴 وضع كبار السن", APP_SOURCE)
        self.assertIn("localStorage", APP_SOURCE)
        self.assertIn("shifa_senior_mode", APP_SOURCE)

    def test_senior_sizes(self):
        self.assertIn("font-size: 20px !important", APP_SOURCE)
        self.assertIn("min-height: 56px !important", APP_SOURCE)

    def test_senior_contrast_aaa(self):
        for label, fg, bg in SENIOR_CONTRAST_PAIRS:
            self.assertGreaterEqual(contrast_ratio(fg, bg), 7.0, label)
            self.assertIn(fg, APP_SOURCE, label)


class TestReadAloudEverywhere(unittest.TestCase):
    def test_three_widgets(self):
        for key in ['"lab"', '"drug"', '"dosage"']:
            self.assertIn(f"read_aloud_widget(", APP_SOURCE)
        self.assertIn("dosage_speech_text(", APP_SOURCE)
        self.assertIn("🔊 استمع للنتيجة", APP_SOURCE)
        self.assertIn("⏹️ إيقاف القراءة", APP_SOURCE)
        # Hidden gracefully when speechSynthesis is unsupported.
        self.assertIn("style.display = 'none'", APP_SOURCE)

    def test_dosage_speech_text(self):
        schedule = {"morning": [{"drug_ar": "جلوكوفاج", "dose": "500 ملغ",
                                 "note": "بعد الأكل"}]}
        text = dosage_speech_text(schedule, "الحاج محمد")
        self.assertIn("الصباح: جلوكوفاج", text)
        self.assertIn("قبل النوم: لا أدوية", text)
        self.assertIn(TRUST, text)


class TestVisualHierarchy(unittest.TestCase):
    def test_gradient_risk_bar_with_severity(self):
        self.assertIn("gauge-fill", APP_SOURCE)
        self.assertIn("خطورة عالية", APP_SOURCE)
        self.assertIn('role="progressbar"', APP_SOURCE)

    def test_duplicate_distinct_badge(self):
        self.assertIn("dup-badge", APP_SOURCE)
        self.assertIn("التكرار الخفي لنفس المادة الفعالة", APP_SOURCE)

    def test_summary_strip_and_gate_button(self):
        for word in ["طبيعي:", "يحتاج متابعة:", "حرج:"]:
            self.assertIn(word, APP_SOURCE)
        self.assertIn("أدخل القيم يدويًا بدلًا من الصورة", APP_SOURCE)

    def test_print_css_and_whatsapp_label(self):
        self.assertIn("@media print", APP_SOURCE)
        self.assertIn(".dosage-print", APP_SOURCE)
        self.assertIn("إرسال جدول الجرعات عبر واتساب", APP_SOURCE)
        self.assertIn("https://wa.me/?text=", APP_SOURCE)


class TestTrustStrip(unittest.TestCase):
    def test_exact_trust_line_everywhere(self):
        self.assertIn(TRUST, APP_SOURCE)
        # Footer + lab + drug + dosage render paths.
        self.assertGreaterEqual(APP_SOURCE.count("TRUST_HTML"), 4)
        self.assertIn("TRUST_LINE", APP_SOURCE)


if __name__ == "__main__":
    unittest.main()
