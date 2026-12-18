"""Compare a saved synthetic reconciliation response with the frozen oracle."""
import argparse,json
from pathlib import Path
BASE=Path(__file__).resolve().parent
def verify(text):
    expected=json.loads((BASE/"expected.json").read_text(encoding="utf-8"))
    for line in ("15 raw records; 14 cases","Invoice-ready: 3; blocked: 8; needs review: 3","Technically cleared total: ZAR 5575.00","Human approval: REQUIRED. Invoices issued: 0."):
        assert line in text,line
    for case in expected["decisions"]:
        findings="; ".join(f"{f['agent']}/{f['code']}: {', '.join(f['evidence'])}" for f in case["findings"])
        line=f"{case['case_id']} | {case['decision']} | {case['calculated_total'] or 'unresolved'} | sources {', '.join(case['source_ids'])}" + (f" | {findings}" if findings else "")
        assert line in text,line
    addresses=json.loads((BASE/"addresses.json").read_text())
    for role in ("nova","orbit","ledger","sage"):
        assert role+" ("+addresses[role]+", request " in text,role
    print("14 exact case/evidence decisions and all four expected specialist addresses verified")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("response",type=Path)
    args=p.parse_args()
    verify(args.response.read_text(encoding="utf-8"))
