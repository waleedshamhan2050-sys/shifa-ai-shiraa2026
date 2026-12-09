# -*- coding: utf-8 -*-
"""HCI Phase 3 (9 Dec 2026): start screen, upload wizard, photo guide."""
import pathlib
import unittest

from core.lab_analyzer import analyze_dict
from core.wizard import (
    UNCERTAIN_MESSAGE_AR,
    build_review_rows,
    confirm_review,
    wizard_step,
)

APP_SOURCE = pathlib.Path("app.py").read_text(encoding="utf-8")

VALUES = {"hemoglobin": 10.2, "fasting_glucose": 142}
CONFS = {"hemoglobin": 0.95, "fasting_glucose": 0.60}


class TestStartScreen(unittest.TestCase):
    def test_one_question_three_big_choices(self):
        self.assertIn("ماذا تريد أن تفعل؟", APP_SOURCE)
        for label in ["🧪 أفسّر تحليلي", "💊 أفحص أدويتي", "🗓️ أنظّم جرعاتي"]:
            self.assertIn(label, APP_SOURCE)

    def test_tabs_remain_and_choice_opens_tab(self):
        self.assertIn("st.tabs([", APP_SOURCE)
        self.assertIn('key="start_lab"', APP_SOURCE)
        self.assertIn("goto_tab", APP_SOURCE)

    def test_start_buttons_big_and_senior_bigger(self):
        self.assertIn(".st-key-start_screen .stButton > button", APP_SOURCE)
        self.assertIn("min-height: 76px", APP_SOURCE)
        self.assertIn("min-height: 88px !important", APP_SOURCE)


class TestWizardLogic(unittest.TestCase):
    def test_rows_flag_uncertain_below_gate(self):
        rows = build_review_rows(VALUES, CONFS)
        by_id = {r["test_id"]: r for r in rows}
        self.assertFalse(by_id["hemoglobin"]["uncertain"])
        self.assertTrue(by_id["fasting_glucose"]["uncertain"])
        self.assertEqual(by_id["hemoglobin"]["name_ar"], "الهيموغلوبين")
        self.assertTrue(by_id["hemoglobin"]["unit"])

    def test_unknown_test_skipped_and_no_confidence_is_certain(self):
        rows = build_review_rows({"not_a_test": 1, "hemoglobin": 10.2})
        self.assertEqual([r["test_id"] for r in rows], ["hemoglobin"])
        self.assertFalse(rows[0]["uncertain"])

    def test_unconfirmed_uncertain_keeps_confidence_for_gate(self):
        rows = build_review_rows(VALUES, CONFS)
        values, confs = confirm_review(rows, dict(VALUES))
        self.assertEqual(values["fasting_glucose"], 142)
        self.assertEqual(confs["fasting_glucose"], 0.60)

    def test_ticked_confirmation_becomes_manual_entry(self):
        rows = build_review_rows(VALUES, CONFS)
        _, confs = confirm_review(
            rows, dict(VALUES), confirmed_ids={"fasting_glucose"}
        )
        self.assertNotIn("fasting_glucose", confs)

    def test_correction_is_confirmation(self):
        rows = build_review_rows(VALUES, CONFS)
        values, confs = confirm_review(
            rows, {"hemoglobin": 10.2, "fasting_glucose": 140}
        )
        self.assertEqual(values["fasting_glucose"], 140)
        self.assertNotIn("fasting_glucose", confs)

    def test_excluded_rows_dropped(self):
        rows = build_review_rows(VALUES, CONFS)
        values, _ = confirm_review(rows, {}, excluded_ids={"fasting_glucose"})
        self.assertNotIn("fasting_glucose", values)

    def test_gate_still_flags_unconfirmed_end_to_end(self):
        rows = build_review_rows(VALUES, CONFS)
        values, confs = confirm_review(rows, dict(VALUES))
        report = analyze_dict(values, sex="female", confidences=confs)
        flagged_ids = [f["test_id"] for f in report["flagged"]]
        self.assertIn("fasting_glucose", flagged_ids)
        result_ids = [r["test_id"] for r in report["results"]]
        self.assertIn("hemoglobin", result_ids)

    def test_confirmed_value_interpreted_end_to_end(self):
        rows = build_review_rows(VALUES, CONFS)
        values, confs = confirm_review(
            rows, dict(VALUES), confirmed_ids={"fasting_glucose"}
        )
        report = analyze_dict(values, sex="female", confidences=confs)
        self.assertEqual(report["flagged"], [])
        self.assertIn(
            "fasting_glucose", [r["test_id"] for r in report["results"]]
        )

    def test_wizard_step_states(self):
        self.assertEqual(wizard_step(False, False), 1)
        self.assertEqual(wizard_step(True, False), 2)
        self.assertEqual(wizard_step(False, True), 4)


class TestWizardUiSource(unittest.TestCase):
    def test_step_indicator_labels(self):
        for label in ["١ 📷 صوّر أو ارفع", "٢ 👀 راجع الأرقام",
                      "٣ ✅ أكّد", "٤ 📋 النتيجة"]:
            self.assertIn(label, APP_SOURCE)

    def test_review_table_editable_with_confirm_and_cancel(self):
        self.assertIn("راجع الأرقام المقروءة من ورقتك", APP_SOURCE)
        self.assertIn("✅ تأكيد وفسّر", APP_SOURCE)
        self.assertIn("↩️ إلغاء والعودة", APP_SOURCE)
        self.assertIn("UNCERTAIN_MESSAGE_AR", APP_SOURCE)
        self.assertEqual(
            UNCERTAIN_MESSAGE_AR, "قراءة غير مؤكدة — راجعها من الورقة"
        )
        self.assertIn('key=f"wiz_val_{tid}"', APP_SOURCE)
        self.assertIn('key="wizard_confirm"', APP_SOURCE)
        self.assertIn('key="wizard_cancel"', APP_SOURCE)

    def test_photo_guide_good_vs_bad(self):
        self.assertIn("✅ صورة جيدة", APP_SOURCE)
        self.assertIn("❌ صورة سيئة", APP_SOURCE)
        self.assertIn("إضاءة جيدة", APP_SOURCE)
        self.assertIn("بدون ظل", APP_SOURCE)

    def test_manual_and_samples_unchanged(self):
        for key in ['key="lab_s1"', 'key="lab_s2"', 'key="lab_s3"',
                    'key="manual_run"', 'key="lab_upload"',
                    'key="lab_run_upload"']:
            self.assertIn(key, APP_SOURCE)


if __name__ == "__main__":
    unittest.main()
