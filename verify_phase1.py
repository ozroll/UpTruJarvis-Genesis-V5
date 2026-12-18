"""Fixture-only gate. Does not import or run any agents."""
import csv
import hashlib
import io
import json
import unittest
from decimal import Decimal
from pathlib import Path

BASE = Path(__file__).resolve().parent
LOCKED = {
    "manifest.csv": "762caa3a027e4905a5b285764b430aa4b90f98e0fca91548f46c5b4ac0c305c6",
    "expected.json": "dd13dc9aa2e00fa01e304ef69c86efd3b20e9269668ab8ad5d66978646177170",
    "contract.md": "7e246a2a8c2383e4cb48c5b6b1feae5c7417b4f578f0c5fa0dd4baa27c8746d7",
}

def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

class FixtureGate(unittest.TestCase):
    def setUp(self):
        self.csv_text = (BASE / "manifest.csv").read_text(encoding="utf-8")
        self.rows = list(csv.DictReader(io.StringIO(self.csv_text)))
        self.oracle = json.loads((BASE / "expected.json").read_text(encoding="utf-8"))
        self.cases = self.oracle["decisions"]
        self.sources = {r["source_id"]: r for r in self.rows}
        self.by_case = {c["case_id"]: c for c in self.cases}

    def test_01_frozen_hashes(self):
        for name, expected_hash in LOCKED.items():
            with self.subTest(name=name):
                self.assertEqual(digest((BASE / name).read_text(encoding="utf-8")), expected_hash)

    def test_02_mutation_detected(self):
        self.assertNotEqual(digest(self.csv_text.replace("150050", "149950")), LOCKED["manifest.csv"])
        self.assertNotEqual(digest((BASE/"expected.json").read_text(encoding="utf-8").replace('"5575.00"', '"5576.00"')), LOCKED["expected.json"])

    def test_03_raw_record_coverage(self):
        self.assertEqual(len(self.rows), 15)
        self.assertEqual(set(self.sources), {f"R{i:02}" for i in range(1,16)})
        self.assertTrue(all(None not in row and None not in row.values() for row in self.rows))
        covered = [sid for c in self.cases for sid in c["source_ids"]]
        self.assertCountEqual(covered, list(self.sources))
        self.assertEqual(len(self.cases), 14)
        self.assertEqual(len(self.by_case), 14)
        self.assertEqual(self.by_case["T004"]["source_ids"], ["R04", "R05"])
        self.assertEqual(self.by_case["UNIDENTIFIED:R15"]["source_ids"], ["R15"])
        self.assertEqual(self.oracle["raw_records"], 15)
        self.assertEqual(self.oracle["case_count"], 14)

    def test_04_decision_sets(self):
        expected = {
            "APPROVE": ["T001","T002","T013"],
            "BLOCK": ["T003","T004","T005","T006","T009","T010","T011","T012"],
            "NEEDS_REVIEW": ["T007","T008","UNIDENTIFIED:R15"],
        }
        for decision, case_ids in expected.items():
            self.assertEqual([c["case_id"] for c in self.cases if c["decision"] == decision], case_ids)
        for key, decision in [("invoice_ready_records","APPROVE"),("approval_queue","APPROVE"),("blocked_invoices","BLOCK"),("needs_review","NEEDS_REVIEW")]:
            self.assertEqual(self.oracle[key], expected[decision])
        self.assertIs(self.oracle["human_approved"], False)
        self.assertEqual(self.oracle["invoices_issued"], 0)

    def test_05_evidence_references(self):
        for case in self.cases:
            self.assertEqual(not case["findings"], case["decision"] == "APPROVE")
            for finding in case["findings"]:
                self.assertIn(finding["agent"], ("nova","orbit","ledger"))
                self.assertTrue(finding["evidence"])
                for ref in finding["evidence"]:
                    if ref == "as_of_date":
                        self.assertEqual(self.oracle[ref],"2026-12-17")
                    else:
                        source, field = ref.split(".",1)
                        self.assertIn(source, self.sources)
                        self.assertIn(field, self.sources[source])
        self.assertEqual(sum(len(c["findings"]) for c in self.cases), 13)

    def test_06_clearance_total(self):
        # Independently check the three manually designated safe rows.
        expected = {"T001": ("R01","1500.00"),"T002": ("R02","2200.00"),"T013": ("R14","1875.00")}
        amounts = []
        for case_id, (source, amount) in expected.items():
            row = self.sources[source]
            value = Decimal(row["quantity"]) * Decimal(row["unit_rate"])
            self.assertEqual(value, Decimal(amount))
            self.assertEqual(self.by_case[case_id]["calculated_total"], amount)
            amounts.append(value)
        self.assertEqual(sum(amounts), Decimal("5575.00"))
        self.assertEqual(self.oracle["invoice_ready_total"], "5575.00")

if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(FixtureGate))
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("FIXTURE GATE OK | 15 rows | 14 cases | 3 APPROVE | 8 BLOCK | 3 NEEDS_REVIEW | ZAR 5575.00 | 0 issued")
    print("Agent implementation and network tests: NOT RUN.")
