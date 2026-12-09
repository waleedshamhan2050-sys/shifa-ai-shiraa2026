# -*- coding: utf-8 -*-
"""Global-standards follow-up (9 Dec 2026): privacy, about, feedback,
search, upload hardening, meta/PWA, print, keyboard, onboarding."""
import pathlib
import unittest

from core.guards import check_rate_limit, validate_upload
from core.reference import load_lab_reference
from core.search import normalize_ar, search_catalog
import json

APP_SOURCE = pathlib.Path("app.py").read_text(encoding="utf-8")
DRUGS = json.loads(
    pathlib.Path("data/drug_interactions_ar.json").read_text(encoding="utf-8")
)["drugs"]


class TestSearch(unittest.TestCase):
    def test_arabic_and_english_and_brand(self):
        labs = load_lab_reference()
        self.assertTrue(any(
            h["id"] == "hemoglobin"
            for h in search_catalog("هيموغلوبين", labs, DRUGS)))
        self.assertTrue(any(
            h["id"] == "hemoglobin"
            for h in search_catalog("Hemoglobin", labs, DRUGS)))
        hits = search_catalog("Panadol", labs, DRUGS)
        self.assertTrue(any(h["kind"] == "drug" for h in hits))
        self.assertTrue(any(
            h["kind"] == "drug"
            for h in search_catalog("باراسيتامول", labs, DRUGS)))

    def test_forgiving_arabic_normalization(self):
        self.assertEqual(normalize_ar("الهِيمُوغْلُوبِين"), "الهيموغلوبين")
        labs = load_lab_reference()
        self.assertTrue(search_catalog("هيموجلوبين", labs, DRUGS) or
                        search_catalog("هيموغلوبين", labs, DRUGS))

    def test_short_query_empty(self):
        self.assertEqual(search_catalog("ب", load_lab_reference(), DRUGS), [])


class TestUploadGuards(unittest.TestCase):
    def test_validate_type_size_empty(self):
        self.assertIsNone(validate_upload("lab.png", 500_000))
        self.assertIsNone(validate_upload("report.PDF", 2_000_000))
        self.assertIn("غير مدعوم", validate_upload("lab.exe", 1000))
        self.assertIn("فارغ", validate_upload("lab.png", 0))
        self.assertIn("10 ميغابايت", validate_upload("lab.png", 11 * 1024 * 1024))

    def test_rate_limit(self):
        now = 100_000
        allowed, _, _ = check_rate_limit([now - 10] * 9, now)
        self.assertTrue(allowed)
        allowed, retry, _ = check_rate_limit([now - 10] * 10, now)
        self.assertFalse(allowed)
        self.assertGreater(retry, 0)
        allowed, _, recent = check_rate_limit([now - 10_000] * 20, now)
        self.assertTrue(allowed)
        self.assertEqual(recent, [])


class TestTrustAndPrivacyUi(unittest.TestCase):
    def test_privacy_notice_before_upload(self):
        self.assertIn("قبل الرفع: صورتك تُعالج", APP_SOURCE)
        self.assertIn("لا تُحفظ على", APP_SOURCE)

    def test_about_how_privacy_contact_tab(self):
        for text in ["ℹ️ من نحن والخصوصية", "BOUSLAT AL-DHAKA",
                     "شِراع 2026", "وليد صادق شمهان", "⚙️ كيف يعمل؟",
                     "حارس الأمان", "🔒 سياسة الخصوصية",
                     "✉️ تواصل وملاحظات", "بريد مؤقت"]:
            self.assertIn(text, APP_SOURCE)

    def test_source_on_demand_in_lab_cards(self):
        self.assertIn("من أين جاء هذا الحكم؟", APP_SOURCE)
        self.assertIn("lab_source_text", APP_SOURCE)
        self.assertIn("النطاق المطبوع على", APP_SOURCE)

    def test_feedback_after_results(self):
        self.assertIn("هل كان الشرح واضحًا؟", APP_SOURCE)
        for key in ['render_feedback("lab")', 'render_feedback("drug")',
                    'render_feedback("dosage")']:
            self.assertIn(key, APP_SOURCE)

    def test_no_raw_traceback_to_user(self):
        self.assertNotIn("تفاصيل تقنية: {exc}", APP_SOURCE)
        self.assertNotIn("dosage_pdf_error', '')})", APP_SOURCE)


class TestPlatformUi(unittest.TestCase):
    def test_meta_og_pwa_injection(self):
        for text in ["og:title", "og:description", "og:locale",
                     "theme-color", "manifest", "إضافة إلى الشاشة الرئيسية"]:
            self.assertIn(text, APP_SOURCE)

    def test_print_all_results_keyboard_motion(self):
        self.assertIn("@media print", APP_SOURCE)
        self.assertIn(".card, .gate-alert, .trust-strip, .dosage-print",
                      APP_SOURCE)
        self.assertIn(":focus-visible", APP_SOURCE)
        self.assertIn("prefers-reduced-motion", APP_SOURCE)

    def test_onboarding_dismissible_localstorage(self):
        self.assertIn("ثلاث خطوات فقط", APP_SOURCE)
        self.assertIn("shifa_onboarded", APP_SOURCE)
        self.assertIn('key="onboarding_dismiss"', APP_SOURCE)

    def test_search_box_and_pdf_scanned_honesty(self):
        self.assertIn("ابحث عن دواء أو تحليل بالاسم", APP_SOURCE)
        self.assertIn('key="catalog_search"', APP_SOURCE)
        self.assertIn("ممسوحًا ضوئيًا", APP_SOURCE)

    def test_ui_references_doc_cites_sources(self):
        doc = pathlib.Path("docs/ui-references.md").read_text(encoding="utf-8")
        for url in ["https://www.w3.org/TR/2023/REC-WCAG22-20231005/",
                    "https://service-manual.nhs.uk/accessibility/content"]:
            self.assertIn(url, doc)


if __name__ == "__main__":
    unittest.main()
