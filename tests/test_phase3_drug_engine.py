# -*- coding: utf-8 -*-
"""Phase 3 tests — drug interaction engine + dosage card generator.

Covers: Arabic/English normalization, fuzzy typo tolerance, HIGH and
MODERATE interactions, the Sildenafil+Nitrates critical rule, hidden
duplicate-therapy detection, risk-score bands, dosage-card PDF generation
(valid PDF bytes) and the WhatsApp summary text, unknown-drug handling
(never guessed), and the disclaimer on every engine report.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from core.dosage_card_generator import (  # noqa: E402
    build_schedule,
    generate_dosage_card,
)
from core.drug_interaction_engine import (  # noqa: E402
    DISCLAIMER,
    check_medications,
    normalize_drug,
)

SCENARIOS = json.loads(
    (BASE / "data" / "sample_prescriptions.json").read_text(encoding="utf-8")
)["scenarios"]
RESULTS = json.loads(
    (BASE / "data" / "sample_prescriptions_results.json").read_text(encoding="utf-8")
)


def scenario(scenario_id):
    return next(s for s in SCENARIOS if s["scenario_id"] == scenario_id)


class TestNormalization(unittest.TestCase):
    def test_arabic_trade_names(self):
        self.assertEqual(normalize_drug("بنادول")["generic_id"], "paracetamol")
        self.assertEqual(normalize_drug("كونكور")["generic_id"], "bisoprolol")
        self.assertEqual(normalize_drug("وارفارين")["generic_id"], "warfarin")
        self.assertEqual(normalize_drug("أسبرين")["generic_id"], "aspirin")
        self.assertEqual(normalize_drug("أدول")["generic_id"], "paracetamol")
        self.assertEqual(normalize_drug("بروفين")["generic_id"], "ibuprofen")

    def test_english_trade_and_generic(self):
        self.assertEqual(normalize_drug("Glucophage")["generic_id"], "metformin")
        self.assertEqual(normalize_drug("Panadol")["generic_id"], "paracetamol")
        self.assertEqual(normalize_drug("metformin")["generic_id"], "metformin")
        self.assertEqual(normalize_drug("Warfarin")["generic_id"], "warfarin")

    def test_arabic_generic_names(self):
        self.assertEqual(normalize_drug("باراسيتامول")["generic_id"], "paracetamol")
        self.assertEqual(normalize_drug("ميتفورمين")["generic_id"], "metformin")

    def test_fuzzy_typo(self):
        self.assertEqual(normalize_drug("Panadoll")["generic_id"], "paracetamol")
        self.assertEqual(normalize_drug("Brufin")["generic_id"], "ibuprofen")

    def test_supplement_extension(self):
        self.assertEqual(normalize_drug("Vitamin D")["generic_id"], "vitamin_d")
        self.assertEqual(normalize_drug("Iron")["generic_id"], "iron")
        self.assertEqual(normalize_drug("فيتامين د")["generic_id"], "vitamin_d")

    def test_unknown_never_guessed(self):
        result = normalize_drug("Zzznonexistentdrugxyz")
        self.assertEqual(result["source"], "unknown")
        self.assertIsNone(result["generic_id"])


class TestInteractions(unittest.TestCase):
    def test_high_warfarin_aspirin(self):
        report = check_medications(["Warfarin", "Aspirin"])
        highs = [i for i in report["interactions"] if i["severity"] == "High"]
        self.assertTrue(any(
            {i["drug_a"], i["drug_b"]} == {"warfarin", "aspirin"} for i in highs
        ))
        self.assertIn("نزيف", highs[0]["effect_ar"])

    def test_high_sildenafil_nitrates(self):
        report = check_medications(["Sildenafil", "Nitroglycerin"])
        highs = [i for i in report["interactions"] if i["severity"] == "High"]
        self.assertEqual(len(highs), 1)
        self.assertEqual(
            {highs[0]["drug_a"], highs[0]["drug_b"]},
            {"sildenafil", "nitroglycerin"},
        )

    def test_high_sildenafil_isordil(self):
        report = check_medications(["Viagra", "Isordil"])
        self.assertTrue(any(i["severity"] == "High" for i in report["interactions"]))

    def test_moderate_aspirin_ibuprofen(self):
        report = check_medications(["Aspirin", "Ibuprofen"])
        mods = [i for i in report["interactions"] if i["severity"] == "Moderate"]
        self.assertTrue(any(
            {i["drug_a"], i["drug_b"]} == {"aspirin", "ibuprofen"} for i in mods
        ))

    def test_no_interaction_for_safe_pair(self):
        report = check_medications(["Paracetamol", "Vitamin D"])
        self.assertEqual(report["interactions"], [])
        self.assertEqual(report["risk_score"], 0)
        self.assertEqual(report["risk_band"], "أخضر")

    def test_arabic_input_end_to_end(self):
        report = check_medications(["وارفارين", "أسبرين"])
        self.assertTrue(any(i["severity"] == "High" for i in report["interactions"]))


class TestDuplicatesAndWarnings(unittest.TestCase):
    def test_hidden_duplicate_panadol_adol(self):
        report = check_medications(["Panadol", "Adol"])
        self.assertEqual(len(report["duplicates"]), 1)
        dup = report["duplicates"][0]
        self.assertEqual(dup["ingredient_en"], "Paracetamol")
        self.assertIn("Paracetamol", dup["message_ar"])
        self.assertIn("جرعة زائدة", dup["message_ar"])

    def test_brufen_not_duplicate_of_panadol(self):
        report = check_medications(["Panadol", "Brufen"])
        self.assertEqual(report["duplicates"], [])

    def test_iron_tea_warning(self):
        report = check_medications(["Iron"], patient_conditions=["tea"])
        self.assertEqual(len(report["warnings"]), 1)
        self.assertIn("الشاي", report["warnings"][0]["title_ar"])

    def test_metformin_kidney_warning(self):
        report = check_medications(["Glucophage"], patient_conditions=["kidney"])
        self.assertEqual(len(report["warnings"]), 1)
        self.assertIn("الكلى", report["warnings"][0]["title_ar"])

    def test_no_warning_without_trigger(self):
        report = check_medications(["Iron"])
        self.assertEqual(report["warnings"], [])


class TestRiskScore(unittest.TestCase):
    def test_scenario1_red(self):
        report = RESULTS["scenario1_heart_danger"]["report"]
        self.assertEqual(report["risk_score"], 50)
        self.assertEqual(report["risk_band"], "أحمر")
        self.assertTrue(any(i["severity"] == "High" for i in report["interactions"]))

    def test_scenario2_duplicate_yellow(self):
        report = RESULTS["scenario2_hidden_duplicate"]["report"]
        self.assertEqual(report["risk_score"], 30)
        self.assertEqual(report["risk_band"], "أصفر")
        self.assertEqual(len(report["duplicates"]), 1)
        self.assertEqual(report["duplicates"][0]["ingredient_en"], "Paracetamol")

    def test_scenario3_green(self):
        report = RESULTS["scenario3_safe_diabetes"]["report"]
        self.assertEqual(report["risk_score"], 10)
        self.assertEqual(report["risk_band"], "أخضر")
        self.assertTrue(any(w["type"] == "food" for w in report["warnings"]))

    def test_score_bands(self):
        self.assertEqual(check_medications(["Paracetamol"])["risk_band"], "أخضر")
        self.assertEqual(check_medications(["Panadol", "Adol"])["risk_band"], "أصفر")

    def test_disclaimer_everywhere(self):
        for report in (
            check_medications(["Warfarin", "Aspirin"]),
            check_medications(["Paracetamol"]),
            check_medications(["Zzznonexistentdrugxyz"]),
        ):
            self.assertEqual(report["disclaimer"], DISCLAIMER)
            self.assertIn("ليس تشخيصًا", report["disclaimer"])

    def test_unknown_drug_reported(self):
        report = check_medications(["Zzznonexistentdrugxyz"])
        self.assertEqual(len(report["unknown"]), 1)
        self.assertEqual(report["unknown"][0]["input"], "Zzznonexistentdrugxyz")
        self.assertEqual(report["interactions"], [])


class TestDosageCard(unittest.TestCase):
    def setUp(self):
        self.sc3 = scenario("scenario3_safe_diabetes")
        self.report3 = RESULTS["scenario3_safe_diabetes"]["report"]

    def test_schedule_grouping(self):
        schedule = build_schedule(self.sc3["medications"])
        morning = [i["drug_ar"] for i in schedule["morning"]]
        evening = [i["drug_ar"] for i in schedule["evening"]]
        self.assertIn("ميتفورمين", morning)
        self.assertIn("فيتامين د (كوليكالسيفيرول)", morning)
        self.assertIn("ميتفورمين", evening)
        self.assertIn("حديد (كبريتات الحديدوز)", evening)

    def test_pdf_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = str(Path(tmp) / "card.pdf")
            result = generate_dosage_card(
                self.sc3["patient"]["name"],
                self.sc3["medications"],
                warnings=self.report3["warnings"],
                out_pdf_path=out,
            )
            data = Path(out).read_bytes()
            self.assertTrue(data.startswith(b"%PDF"))
            self.assertGreater(len(data), 1000)
            self.assertEqual(result["pdf_path"], out)

    def test_whatsapp_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = generate_dosage_card(
                self.sc3["patient"]["name"],
                self.sc3["medications"],
                warnings=self.report3["warnings"],
                out_pdf_path=str(Path(tmp) / "card.pdf"),
            )
            text = result["whatsapp_summary_text"]
            self.assertIn("ميتفورمين", text)
            self.assertIn("الصباح", text)
            self.assertIn("المساء", text)
            self.assertIn("الشاي", text)
            self.assertIn("شِفاء AI", text)

    def test_sample3_card_file_exists(self):
        card_path = BASE / "data" / "sample3_dosage_card.pdf"
        self.assertTrue(card_path.exists())
        self.assertTrue(card_path.read_bytes().startswith(b"%PDF"))
        self.assertGreater(card_path.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
