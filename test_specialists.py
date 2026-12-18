"""Exact fixture comparison and independent boundary checks. No mocks."""
import csv, io, json, unittest
from pathlib import Path
from decimal import Decimal
from specialists import *
BASE=Path(__file__).resolve().parent
RAW=(BASE/"manifest.csv").read_text(encoding="utf-8")
EXPECTED=json.loads((BASE/"expected.json").read_text(encoding="utf-8"))
ASOF=EXPECTED["as_of_date"]

class Specialists(unittest.TestCase):
    def setUp(self):
        self.m=nova(RAW,"csv")
        self.o=orbit(self.m,ASOF); self.l=ledger(self.m)
    def record(self,**updates):
        row=dict(next(csv.DictReader(io.StringIO(RAW))))
        row.update(updates)
        return nova(json.dumps([row]),"json")
    def report(self,m):
        return sage(m,orbit(m,ASOF),ledger(m),ASOF)
    def actual(self,role):
        finding_lists=defaultdict(list)
        if role=="nova":
            for case,rows in groups(self.m).items():
                finding_lists[case]=[f.model_dump() for r in rows for f in r.findings]
        else:
            for c in (self.o if role=="orbit" else self.l).cases:
                finding_lists[c.case_id]=[f.model_dump() for f in c.findings]
        return dict(finding_lists)
    def expected(self,role):
        return {c["case_id"]:[f for f in c["findings"] if f["agent"]==role] for c in EXPECTED["decisions"]}
    def test_nova_exact(self):
        self.assertEqual(self.actual("nova"),self.expected("nova"))
        self.assertEqual(len(self.m.rows),15)
        self.assertEqual(self.m.rows[0].manifest_amount,Decimal("1500"))
        self.assertEqual(self.m.rows[1].delivery_date,"2026-12-16")
        self.assertEqual(self.m.rows[4].trip_id,"T004")
    def test_orbit_exact(self):
        self.assertEqual(self.actual("orbit"),self.expected("orbit"))
    def test_ledger_exact(self):
        self.assertEqual(self.actual("ledger"),self.expected("ledger"))
        self.assertEqual({c.case_id:c.calculated_total for c in self.l.cases},{c["case_id"]:c["calculated_total"] for c in EXPECTED["decisions"]})
    def test_sage_full_oracle(self):
        self.assertEqual(sage(self.m,self.o,self.l,ASOF).model_dump(mode="json"),EXPECTED)
    def test_km_equality(self):
        r=self.report(self.record(odometer_km="130000"))
        self.assertEqual(r.decisions[0].decision,"BLOCK")
        self.assertEqual(r.decisions[0].findings[0].code,"SERVICE_KM_DUE")
    def test_both_thresholds(self):
        r=self.report(self.record(odometer_km="130000",service_due_date=ASOF))
        self.assertEqual([f.code for f in r.decisions[0].findings],["SERVICE_KM_DUE","SERVICE_DATE_DUE"])
    def test_future_due(self):
        self.assertEqual(self.report(self.record(odometer_km="129999",service_due_date="2026-12-18")).decisions[0].decision,"APPROVE")
    def test_invalid_numeric_and_enums(self):
        for field,value in [("quantity","-1"),("unit_rate","0"),("billed_amount","NaN"),("manifest_amount","1,00"),("pod_status","maybe"),("trip_log","yes"),("odometer_km","1.5"),("delivery_date","2026-02-30")]:
            with self.subTest(field=field):
                d=self.report(self.record(**{field:value})).decisions[0]
                self.assertEqual(d.decision,"NEEDS_REVIEW")
                self.assertTrue(d.findings)
                self.assertIsNone(d.calculated_total)
    def test_rounding_half_up(self):
        r=self.report(self.record(quantity="0.125",unit_rate="1.00",manifest_amount="0.13",billed_amount="0.13"))
        self.assertEqual(r.invoice_ready_total,"0.13")
        self.assertEqual(r.decisions[0].decision,"APPROVE")
    def test_both_amount_mismatches(self):
        r=self.report(self.record(manifest_amount="1499",billed_amount="1501"))
        self.assertEqual([f.code for f in r.decisions[0].findings],["MANIFEST_AMOUNT_MISMATCH","BILLED_AMOUNT_MISMATCH"])
    def test_review_does_not_hide_block(self):
        r=self.report(self.record(driver="",pod_status="missing"))
        self.assertEqual(r.decisions[0].decision,"BLOCK")
        self.assertEqual([f.agent for f in r.decisions[0].findings],["nova","orbit"])
    def test_tampered_and_missing_audit(self):
        altered=self.l.model_copy(deep=True)
        altered.cases[0].calculated_total="1.00"
        with self.assertRaises(ValueError): sage(self.m,self.o,altered,ASOF)
        altered=self.o.model_copy(deep=True); altered.cases.pop()
        with self.assertRaises(ValueError): sage(self.m,altered,self.l,ASOF)
    def test_malformed_row_retained(self):
        m=nova("source_id,trip_id,driver\nX,T1\nY,T2,Driver,unexpected\n","csv")
        self.assertEqual(len(m.rows),2)
        self.assertTrue(all(any(f.code=="MALFORMED_ROW" for f in r.findings) for r in m.rows))
        self.assertEqual(len(self.report(m).needs_review),2)
    def test_invalid_json(self):
        for raw in ('{"trip_id":"T1"}','[{"x":1,"x":2}]','[{"x":NaN}]'):
            with self.assertRaises(ValueError): nova(raw,"json")
    def test_keyed_text_and_ambiguity(self):
        row=dict(next(csv.DictReader(io.StringIO(RAW))))
        text="\n".join(f"{k}: {v}" for k,v in row.items())
        self.assertEqual(self.report(nova(text,"text")).invoice_ready_total,"1500.00")
        self.assertEqual(self.report(nova("A driver delivered something somewhere","text")).decisions[0].decision,"NEEDS_REVIEW")
    def test_duplicate_source_id_not_lost(self):
        row=dict(next(csv.DictReader(io.StringIO(RAW))))
        m=nova(json.dumps([row,row]),"json")
        self.assertEqual(len({r.source_id for r in m.rows}),2)
        self.assertEqual(self.report(m).decisions[0].decision,"BLOCK")
    def test_json_roundtrip(self):
        self.assertEqual(Manifest.model_validate_json(self.m.model_dump_json()),self.m)
if __name__=="__main__":unittest.main(verbosity=2)
