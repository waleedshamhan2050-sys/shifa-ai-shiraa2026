# -*- coding: utf-8 -*-
"""Phase 1 automated tests for Shifa AI (unittest, stdlib only).

Verifies: both JSON databases (counts, required fields, range sanity,
interaction referential integrity, Warfarin+Aspirin = High) and LIVE
connectivity to OpenFDA and RxNorm (these tests FAIL LOUDLY if the network
is unavailable — they are never skipped).
"""
import json
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.openfda_client import (
    find_interactions,
    get_drug_info,
    get_drug_label,
    get_local_fallback,
    search_rxnorm,
)

LAB_PATH = PROJECT_ROOT / "data" / "lab_reference_ar.json"
DRUG_PATH = PROJECT_ROOT / "data" / "drug_interactions_ar.json"

LAB_REQUIRED = ["id", "name_en", "abbreviations", "name_ar", "unit",
                "normal_range", "high_ar", "low_ar", "critical_low", "critical_high"]
DRUG_REQUIRED = ["id", "name_en", "name_ar", "brand_names", "category_ar", "notes_ar"]
INTERACTION_REQUIRED = ["drug_a", "drug_b", "severity", "mechanism_ar", "effect_ar", "advice_ar"]


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class TestLabReference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = load_json(LAB_PATH)
        cls.tests = cls.doc["tests"]

    def test_file_loads_and_has_metadata(self):
        self.assertIn("metadata", self.doc)
        self.assertEqual(self.doc["metadata"]["project"], "شِفاء AI")
        self.assertEqual(self.doc["metadata"]["phase"], 1)
        self.assertIn("disclaimer_ar", self.doc["metadata"])

    def test_exactly_30_tests(self):
        self.assertEqual(len(self.tests), 30, "expected exactly 30 lab tests")

    def test_ids_unique(self):
        ids = [t["id"] for t in self.tests]
        self.assertEqual(len(ids), len(set(ids)), "duplicate test ids found")

    def test_all_required_fields_present(self):
        for t in self.tests:
            for field in LAB_REQUIRED:
                self.assertIn(field, t, "test %s missing field %s" % (t.get("id"), field))
            self.assertIsInstance(t["abbreviations"], list)
            self.assertTrue(t["abbreviations"], "test %s has no abbreviations" % t["id"])
            self.assertTrue(t["name_ar"].strip())
            self.assertTrue(t["high_ar"].strip())
            self.assertTrue(t["low_ar"].strip())

    def test_ranges_sane(self):
        for t in self.tests:
            for sex in ("male", "female"):
                low = t["normal_range"][sex]["low"]
                high = t["normal_range"][sex]["high"]
                self.assertLess(low, high, "%s %s: low >= high" % (t["id"], sex))
            self.assertLess(t["critical_low"], t["normal_range"]["male"]["low"],
                            "%s: critical_low not below normal low" % t["id"])
            self.assertLess(t["critical_low"], t["normal_range"]["female"]["low"],
                            "%s: critical_low not below normal low" % t["id"])
            self.assertGreater(t["critical_high"], t["normal_range"]["male"]["high"],
                               "%s: critical_high not above normal high" % t["id"])
            self.assertGreater(t["critical_high"], t["normal_range"]["female"]["high"],
                               "%s: critical_high not above normal high" % t["id"])

    def test_required_test_ids_present(self):
        ids = {t["id"] for t in self.tests}
        required = {
            "hemoglobin", "wbc", "platelets", "rbc", "hba1c", "fasting_glucose",
            "alt", "ast", "bilirubin_total", "creatinine", "urea", "uric_acid",
            "cholesterol_total", "ldl", "hdl", "triglycerides", "tsh",
            "t3_total", "t4_total", "vitamin_d", "vitamin_b12", "ferritin",
            "iron_serum", "esr", "crp", "sodium", "potassium", "calcium",
            "albumin", "inr",
        }
        self.assertEqual(ids, required)

    def test_inr_therapeutic_note(self):
        inr = next(t for t in self.tests if t["id"] == "inr")
        self.assertEqual(inr["normal_range"]["male"], {"low": 0.9, "high": 1.2})
        self.assertIn("2.0", inr.get("note_ar", ""))
        self.assertIn("3.0", inr.get("note_ar", ""))
        self.assertIn("وارفارين", inr.get("note_ar", ""))


class TestDrugDatabase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = load_json(DRUG_PATH)
        cls.drugs = cls.doc["drugs"]
        cls.interactions = cls.doc["interactions"]
        cls.drug_ids = {d["id"] for d in cls.drugs}

    def test_exactly_40_drugs(self):
        self.assertEqual(len(self.drugs), 40, "expected exactly 40 drugs")

    def test_exactly_35_interactions(self):
        self.assertEqual(len(self.interactions), 35, "expected exactly 35 interactions")

    def test_drug_ids_unique(self):
        ids = [d["id"] for d in self.drugs]
        self.assertEqual(len(ids), len(set(ids)), "duplicate drug ids found")

    def test_all_drug_fields_present(self):
        for d in self.drugs:
            for field in DRUG_REQUIRED:
                self.assertIn(field, d, "drug %s missing field %s" % (d.get("id"), field))
            self.assertTrue(d["brand_names"], "drug %s has no brand names" % d["id"])
            self.assertTrue(d["name_ar"].strip())
            self.assertTrue(d["notes_ar"].strip())

    def test_required_drugs_present(self):
        required = {
            "paracetamol", "ibuprofen", "aspirin", "warfarin", "clopidogrel",
            "amoxicillin_clavulanate", "metformin", "bisoprolol", "atorvastatin",
            "esomeprazole", "omeprazole", "amoxicillin", "azithromycin",
            "ciprofloxacin", "diclofenac", "celecoxib", "lisinopril", "losartan",
            "amlodipine", "hydrochlorothiazide", "furosemide", "spironolactone",
            "insulin_glargine", "glibenclamide", "sitagliptin", "levothyroxine",
            "prednisolone", "dexamethasone", "salbutamol", "cetirizine",
            "loratadine", "famotidine", "metronidazole", "fluconazole",
            "simvastatin", "rosuvastatin", "rivaroxaban", "apixaban",
            "tramadol", "diazepam",
        }
        self.assertEqual(self.drug_ids, required)

    def test_all_interaction_fields_present(self):
        for i in self.interactions:
            for field in INTERACTION_REQUIRED:
                self.assertIn(field, i, "interaction %s+%s missing field %s"
                                % (i.get("drug_a"), i.get("drug_b"), field))
            self.assertIn(i["severity"], ("High", "Moderate"),
                          "bad severity %r" % i["severity"])
            self.assertTrue(i["mechanism_ar"].strip())
            self.assertTrue(i["effect_ar"].strip())
            self.assertTrue(i["advice_ar"].strip())

    def test_interaction_drugs_exist(self):
        for i in self.interactions:
            self.assertIn(i["drug_a"], self.drug_ids, "unknown drug_a %s" % i["drug_a"])
            self.assertIn(i["drug_b"], self.drug_ids, "unknown drug_b %s" % i["drug_b"])
            self.assertNotEqual(i["drug_a"], i["drug_b"], "self-interaction %s" % i["drug_a"])

    def test_no_duplicate_interactions(self):
        pairs = {tuple(sorted((i["drug_a"], i["drug_b"]))) for i in self.interactions}
        self.assertEqual(len(pairs), len(self.interactions), "duplicate interaction pairs")

    def test_warfarin_aspirin_is_high(self):
        match = [i for i in self.interactions
                 if {i["drug_a"], i["drug_b"]} == {"warfarin", "aspirin"}]
        self.assertEqual(len(match), 1, "Warfarin+Aspirin interaction missing")
        self.assertEqual(match[0]["severity"], "High")


class TestLiveApis(unittest.TestCase):
    """LIVE tests — they FAIL LOUDLY on network failure (never skipped)."""

    def test_openfda_live_label_fetch(self):
        label = get_drug_label("aspirin")
        self.assertIsNotNone(label, "OpenFDA returned no label for aspirin")
        self.assertIn("openfda", label)
        brand_names = label["openfda"].get("brand_name", [])
        self.assertTrue(brand_names, "OpenFDA label has no brand names")
        print("\nOpenFDA aspirin brand names:", brand_names[:3])

    def test_rxnorm_live_rxcui_lookup(self):
        rxcui = search_rxnorm("aspirin")
        self.assertIsNotNone(rxcui, "RxNorm returned no RxCUI for aspirin")
        self.assertTrue(str(rxcui).isdigit(), "RxCUI is not numeric: %r" % rxcui)
        print("\nRxNorm aspirin RxCUI:", rxcui)

    def test_get_drug_info_live(self):
        info = get_drug_info("aspirin")
        self.assertIn(info["source"], ("openfda", "rxnorm", "local"))
        self.assertNotEqual(info["source"], "none")
        print("\nget_drug_info('aspirin') source:", info["source"])

    def test_get_drug_info_unknown_name(self):
        info = get_drug_info("zzznonexistentdrugxyz")
        self.assertEqual(info["source"], "none")


class TestLocalFallback(unittest.TestCase):
    def test_get_local_fallback_warfarin(self):
        drug = get_local_fallback("warfarin")
        self.assertIsNotNone(drug)
        self.assertEqual(drug["name_ar"], "وارفارين")
        self.assertIn("Marevan", drug["brand_names"])

    def test_get_local_fallback_unknown(self):
        self.assertIsNone(get_local_fallback("no_such_drug"))

    def test_find_interactions_warfarin(self):
        found = find_interactions("warfarin")
        self.assertGreaterEqual(len(found), 6, "expected >=6 warfarin interactions")
        pairs = {tuple(sorted((i["drug_a"], i["drug_b"]))) for i in found}
        self.assertIn(("aspirin", "warfarin"), pairs)


class TestPlainLanguageGloss(unittest.TestCase):
    """HCI Phase 1: every lab term carries a simple Arabic gloss."""

    def test_every_test_has_gloss(self):
        from core.reference import load_lab_reference

        reference = load_lab_reference()
        self.assertEqual(len(reference), 30)
        for tid, test in reference.items():
            self.assertTrue(test.get("gloss_ar"), f"{tid} missing gloss_ar")

    def test_result_carries_gloss(self):
        from core.lab_analyzer import analyze_dict

        report = analyze_dict({"hemoglobin": 10.2}, sex="male")
        self.assertEqual(len(report["results"]), 1)
        self.assertIn("الأكسجين", report["results"][0]["gloss_ar"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
