# -*- coding: utf-8 -*-
"""Phase 2 tests — lab interpretation engine + medical safety guard.

Covers: green/yellow/red classification, sex-specific ranges, smart
linking between related tests, decimal-error detection, the Confidence
Gate (0.79 blocks / 0.80 allows), PDF round-trip extraction, OCR image
path, dict input, disclaimer on every report, and the low-clarity
sample end-to-end.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from core.lab_analyzer import (  # noqa: E402
    analyze_dict,
    analyze_image,
    analyze_pdf,
    extract_from_text,
    extract_text_from_pdf,
    ocr_image,
)
from core.safety_guard import (  # noqa: E402
    DISCLAIMER,
    GATE_MESSAGE,
    check_decimal_error,
    gate_check,
)
from core.reference import load_lab_reference  # noqa: E402

SAMPLES = BASE / "data" / "sample_labs"


def result_by_id(report, test_id):
    for result in report["results"]:
        if result["test_id"] == test_id:
            return result
    return None


class TestClassification(unittest.TestCase):
    def test_green_normal_hba1c(self):
        report = analyze_dict({"hba1c": 5.2}, sex="male")
        result = result_by_id(report, "hba1c")
        self.assertEqual(result["status"], "أخضر")
        self.assertEqual(result["direction"], "طبيعي")

    def test_yellow_slightly_high_ldl(self):
        report = analyze_dict({"ldl": 130}, sex="male")
        result = result_by_id(report, "ldl")
        self.assertEqual(result["status"], "أصفر")
        self.assertEqual(result["direction"], "مرتفع")

    def test_red_critical_low_hemoglobin(self):
        report = analyze_dict({"hemoglobin": 6.5}, sex="female")
        result = result_by_id(report, "hemoglobin")
        self.assertEqual(result["status"], "أحمر")
        self.assertEqual(result["direction"], "حرج منخفض")

    def test_red_critical_high_glucose(self):
        report = analyze_dict({"fasting_glucose": 450}, sex="male")
        result = result_by_id(report, "fasting_glucose")
        self.assertEqual(result["status"], "أحمر")
        self.assertEqual(result["direction"], "حرج مرتفع")

    def test_yellow_low_just_below_range(self):
        report = analyze_dict({"vitamin_d": 25}, sex="female")
        result = result_by_id(report, "vitamin_d")
        self.assertEqual(result["status"], "أصفر")
        self.assertEqual(result["direction"], "منخفض")


class TestSexRanges(unittest.TestCase):
    def test_hemoglobin_13_female_green_male_yellow(self):
        female = analyze_dict({"hemoglobin": 13.0}, sex="female")
        male = analyze_dict({"hemoglobin": 13.0}, sex="male")
        self.assertEqual(result_by_id(female, "hemoglobin")["status"], "أخضر")
        self.assertEqual(result_by_id(male, "hemoglobin")["status"], "أصفر")
        self.assertEqual(result_by_id(male, "hemoglobin")["direction"], "منخفض")

    def test_ferritin_sex_ranges_differ(self):
        # Ferritin 20 is low for a man (30-400) but normal for a woman (15-150)
        male = analyze_dict({"ferritin": 20}, sex="male")
        female = analyze_dict({"ferritin": 20}, sex="female")
        self.assertEqual(result_by_id(male, "ferritin")["status"], "أصفر")
        self.assertEqual(result_by_id(female, "ferritin")["status"], "أخضر")

    def test_no_sex_uses_union_range_and_notes_it(self):
        # Hemoglobin 13.0 is inside the union range (12.0-17.5)
        report = analyze_dict({"hemoglobin": 13.0}, sex=None)
        result = result_by_id(report, "hemoglobin")
        self.assertEqual(result["status"], "أخضر")
        self.assertEqual(result["normal_range"], {"low": 12.0, "high": 17.5})
        self.assertIsNotNone(report["patient"]["sex_note_ar"])


class TestSmartLinking(unittest.TestCase):
    def test_iron_deficiency_alert(self):
        report = analyze_dict({"hemoglobin": 10.8, "ferritin": 9}, sex="female")
        titles = [a["title_ar"] for a in report["summary"]["alerts"]]
        self.assertIn("احتمال فقر دم بسبب نقص الحديد", titles)

    def test_no_iron_alert_when_only_one_low(self):
        report = analyze_dict({"hemoglobin": 10.8, "ferritin": 120}, sex="female")
        titles = [a["title_ar"] for a in report["summary"]["alerts"]]
        self.assertNotIn("احتمال فقر دم بسبب نقص الحديد", titles)

    def test_diabetes_control_alert(self):
        report = analyze_dict({"hba1c": 8.2, "fasting_glucose": 168}, sex="male")
        titles = [a["title_ar"] for a in report["summary"]["alerts"]]
        self.assertIn("تنبيه: ضبط السكري يحتاج متابعة", titles)

    def test_lipid_cardiovascular_alert(self):
        report = analyze_dict(
            {"ldl": 148, "triglycerides": 260, "hdl": 35}, sex="male"
        )
        titles = [a["title_ar"] for a in report["summary"]["alerts"]]
        self.assertIn("تنبيه: خطر على صحة القلب والشرايين", titles)

    def test_kidney_alert(self):
        report = analyze_dict({"creatinine": 2.1, "urea": 70}, sex="male")
        titles = [a["title_ar"] for a in report["summary"]["alerts"]]
        self.assertIn("تنبيه: وظائف الكلى تحتاج تقييمًا", titles)

    def test_bone_health_alert(self):
        report = analyze_dict({"vitamin_d": 14, "calcium": 7.9}, sex="female")
        titles = [a["title_ar"] for a in report["summary"]["alerts"]]
        self.assertIn("تنبيه: صحة العظام", titles)

    def test_overall_status_is_worst_color(self):
        report = analyze_dict({"hba1c": 5.2, "ldl": 130, "hemoglobin": 6.5}, sex="male")
        self.assertEqual(report["summary"]["overall_status"], "أحمر")
        self.assertEqual(report["summary"]["counts"]["أخضر"], 1)
        self.assertEqual(report["summary"]["counts"]["أصفر"], 1)
        self.assertEqual(report["summary"]["counts"]["أحمر"], 1)


class TestDecimalError(unittest.TestCase):
    def test_hemoglobin_140_flagged_not_red(self):
        report = analyze_dict({"hemoglobin": 140}, sex="male")
        self.assertEqual(result_by_id(report, "hemoglobin"), None)
        flagged = [f for f in report["flagged"] if f["test_id"] == "hemoglobin"]
        self.assertEqual(len(flagged), 1)
        self.assertEqual(flagged[0]["issue"], "decimal_error")
        self.assertEqual(flagged[0]["suggested_value"], 14.0)
        self.assertEqual(report["summary"]["overall_status"], "NEEDS_VERIFICATION")

    def test_decimal_error_direct(self):
        test = load_lab_reference()["hemoglobin"]
        is_error, suggested = check_decimal_error(test, 140, sex="male")
        self.assertTrue(is_error)
        self.assertEqual(suggested, 14.0)

    def test_genuine_critical_value_not_flagged(self):
        # Fasting glucose 450 is genuinely critical: 450/10=45 is not
        # inside or near the normal range (70-99)
        report = analyze_dict({"fasting_glucose": 450}, sex="male")
        self.assertEqual(result_by_id(report, "fasting_glucose")["status"], "أحمر")
        self.assertEqual(report["flagged"], [])

    def test_low_side_decimal_error(self):
        # Hemoglobin 1.4 is almost certainly 14.0 with a misplaced point
        report = analyze_dict({"hemoglobin": 1.4}, sex="male")
        flagged = [f for f in report["flagged"] if f["test_id"] == "hemoglobin"]
        self.assertEqual(len(flagged), 1)
        self.assertEqual(flagged[0]["suggested_value"], 14.0)


class TestConfidenceGate(unittest.TestCase):
    def test_confidence_079_blocks_with_exact_message(self):
        verdict = gate_check(
            [{"test_id": "hemoglobin", "value": 13.2, "confidence": 0.79}]
        )
        self.assertFalse(verdict["allowed"])
        self.assertEqual(verdict["status"], "NEEDS_VERIFICATION")
        self.assertIn(GATE_MESSAGE, verdict["reason_ar"])
        self.assertEqual(
            verdict["flagged_items"][0]["message_ar"], GATE_MESSAGE
        )

    def test_confidence_080_allowed(self):
        verdict = gate_check(
            [{"test_id": "hemoglobin", "value": 13.2, "confidence": 0.80}]
        )
        self.assertTrue(verdict["allowed"])
        self.assertEqual(verdict["status"], "OK")

    def test_gate_blocks_low_confidence_in_analyzer(self):
        report = analyze_dict(
            {"hemoglobin": 13.2, "ferritin": 22},
            sex="female",
            confidences={"hemoglobin": 0.45, "ferritin": 0.90},
        )
        # low-confidence hemoglobin is NOT classified
        self.assertIsNone(result_by_id(report, "hemoglobin"))
        # high-confidence ferritin IS classified
        self.assertIsNotNone(result_by_id(report, "ferritin"))
        self.assertEqual(report["summary"]["overall_status"], "NEEDS_VERIFICATION")
        flagged = [f for f in report["flagged"] if f["test_id"] == "hemoglobin"]
        self.assertEqual(flagged[0]["message_ar"], GATE_MESSAGE)

    def test_trusted_dict_input_not_gated_on_confidence(self):
        verdict = gate_check([{"test_id": "hemoglobin", "value": 14.0}])
        self.assertTrue(verdict["allowed"])


class TestPdfRoundTrip(unittest.TestCase):
    def test_sample1_pdf_values_recovered(self):
        text = extract_text_from_pdf(SAMPLES / "sample1_anemia_vitd.pdf")
        extracted = extract_from_text(text)
        expected = {
            "hemoglobin": 10.8,
            "wbc": 6.2,
            "platelets": 280.0,
            "rbc": 3.9,
            "ferritin": 9.0,
            "vitamin_d": 14.0,
            "iron_serum": 45.0,
            "vitamin_b12": 320.0,
        }
        self.assertEqual(extracted["values"], expected)

    def test_sample2_pdf_values_recovered(self):
        text = extract_text_from_pdf(SAMPLES / "sample2_diabetes_lipids.pdf")
        extracted = extract_from_text(text)
        expected = {
            "hba1c": 8.2,
            "fasting_glucose": 168.0,
            "cholesterol_total": 235.0,
            "ldl": 148.0,
            "hdl": 35.0,
            "triglycerides": 260.0,
            "creatinine": 1.0,
            "alt": 32.0,
        }
        self.assertEqual(extracted["values"], expected)

    def test_analyze_pdf_sample1(self):
        report = analyze_pdf(SAMPLES / "sample1_anemia_vitd.pdf", sex="female")
        self.assertEqual(report["summary"]["overall_status"], "أصفر")
        self.assertEqual(report["summary"]["counts"]["أخضر"], 3)
        self.assertEqual(report["summary"]["counts"]["أصفر"], 5)
        titles = [a["title_ar"] for a in report["summary"]["alerts"]]
        self.assertIn("احتمال فقر دم بسبب نقص الحديد", titles)

    def test_analyze_pdf_sample2(self):
        report = analyze_pdf(SAMPLES / "sample2_diabetes_lipids.pdf", sex="male")
        self.assertEqual(report["summary"]["overall_status"], "أصفر")
        titles = [a["title_ar"] for a in report["summary"]["alerts"]]
        self.assertIn("تنبيه: ضبط السكري يحتاج متابعة", titles)
        self.assertIn("تنبيه: خطر على صحة القلب والشرايين", titles)

    def test_text_extraction_conflict_resolution(self):
        # LDL row must not be stolen by the bare "Cholesterol" test, and
        # HbA1c must not be read as Hemoglobin
        text = "LDL Cholesterol 148 mg/dL\nTotal Cholesterol 235 mg/dL\nHbA1c 8.2 %"
        extracted = extract_from_text(text)
        self.assertEqual(extracted["values"].get("ldl"), 148.0)
        self.assertEqual(extracted["values"].get("cholesterol_total"), 235.0)
        self.assertEqual(extracted["values"].get("hba1c"), 8.2)
        self.assertNotIn("hemoglobin", extracted["values"])

    def test_sample3_pdf_has_no_text_layer(self):
        text = extract_text_from_pdf(SAMPLES / "sample3_low_clarity.pdf")
        self.assertEqual(text.strip(), "")


class TestOcrPath(unittest.TestCase):
    def _make_lab_image(self, text):
        from PIL import Image, ImageDraw, ImageFont
        image = Image.new("RGB", (1100, 220), "white")
        draw = ImageDraw.Draw(image)
        try:
            font = ImageFont.truetype(
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 48
            )
        except (OSError, IOError):
            font = ImageFont.load_default()
        draw.text((30, 80), text, fill="black", font=font)
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        image.save(tmp.name)
        return tmp.name

    def test_ocr_reads_printed_lab_line(self):
        path = self._make_lab_image("Hemoglobin 14.0 g/dL")
        ocr = ocr_image(path)
        self.assertEqual(ocr["status"], "OK")
        self.assertGreater(ocr["ocr_confidence"], 0.5)
        self.assertIn("Hemoglobin", ocr["text"])
        report = analyze_image(path, sex="male")
        result = result_by_id(report, "hemoglobin")
        self.assertIsNotNone(result)
        self.assertEqual(result["status"], "أخضر")

    def test_ocr_missing_file_never_guesses(self):
        ocr = ocr_image("/nonexistent/path/report.png")
        self.assertEqual(ocr["status"], "NEEDS_VERIFICATION")
        self.assertEqual(ocr["ocr_confidence"], 0.0)


class TestReportShape(unittest.TestCase):
    def test_disclaimer_in_every_report(self):
        for report in (
            analyze_dict({"hba1c": 5.2}, sex="male"),
            analyze_dict({"hemoglobin": 140}, sex="male"),
            analyze_pdf(SAMPLES / "sample1_anemia_vitd.pdf", sex="female"),
        ):
            self.assertEqual(report["disclaimer"], DISCLAIMER)
            self.assertIn("ليس تشخيصًا طبيًا", report["disclaimer"])

    def test_result_object_has_all_arabic_fields(self):
        report = analyze_dict({"hemoglobin": 10.8}, sex="female")
        result = result_by_id(report, "hemoglobin")
        for field in (
            "name_ar", "value", "unit", "normal_range", "status",
            "direction", "explanation_ar", "recommendation_ar", "questions_ar",
        ):
            self.assertIn(field, result)
        self.assertEqual(result["name_ar"], "الهيموغلوبين")
        self.assertTrue(result["explanation_ar"])
        self.assertTrue(result["recommendation_ar"])
        self.assertGreaterEqual(len(result["questions_ar"]), 2)
        self.assertNotIn("hemoglobin", result["explanation_ar"].lower())

    def test_unknown_keys_reported_not_dropped_silently(self):
        report = analyze_dict({"hemoglobin": 14.0, "mystery_test": 5}, sex="male")
        self.assertIn("mystery_test", report["unmatched"])
        self.assertIsNotNone(result_by_id(report, "hemoglobin"))

    def test_dict_input_accepts_abbreviations(self):
        report = analyze_dict({"Hb": 11.2, "Ferritin": 9}, sex="female")
        self.assertIsNotNone(result_by_id(report, "hemoglobin"))
        self.assertIsNotNone(result_by_id(report, "ferritin"))


class TestSample3EndToEnd(unittest.TestCase):
    def test_sample3_triggers_gate_end_to_end(self):
        sample = json.loads((SAMPLES / "sample3_low_clarity.json").read_text(encoding="utf-8"))
        report = analyze_dict(
            sample["tests"], sex=sample["patient"]["sex"],
            confidences=sample["confidences"],
        )
        self.assertEqual(report["summary"]["overall_status"], "NEEDS_VERIFICATION")
        self.assertEqual(report["results"], [])
        self.assertEqual(len(report["flagged"]), 4)
        for flagged in report["flagged"]:
            self.assertEqual(flagged["message_ar"], GATE_MESSAGE)
        self.assertFalse(report["gate"]["allowed"])


if __name__ == "__main__":
    unittest.main()
