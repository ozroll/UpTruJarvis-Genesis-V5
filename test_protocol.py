"""Real uAgents protocol registration and typed request execution; transport is Phase 3."""
import json, unittest
from uuid import uuid4
from pathlib import Path
from uagents import Protocol
from protocol_v5 import Task, execute, build_protocol
from specialists import Manifest, Audit, Report
BASE=Path(__file__).resolve().parent

class ProtocolTests(unittest.TestCase):
    def task(self,role,payload):
        return Task(request_id=str(uuid4()),role=role,payload=json.dumps(payload))
    def test_actual_protocol_objects(self):
        # Address format only for this registration test; no messages are sent.
        from uagents_core.identity import Identity
        import secrets
        sender=Identity.from_seed(secrets.token_hex(32),0).address
        for role in ("nova","orbit","ledger","sage"):
            self.assertIsInstance(build_protocol(role,sender),Protocol)
    def test_wire_pipeline(self):
        m=execute("nova",self.task("nova",{"raw":(BASE/"manifest.csv").read_text(),"format":"csv"}))
        manifest=m.model_dump(mode="json")
        o=execute("orbit",self.task("orbit",{"manifest":manifest,"as_of_date":"2026-12-17"}))
        l=execute("ledger",self.task("ledger",{"manifest":manifest}))
        report=execute("sage",self.task("sage",{"manifest":manifest,"orbit":o.model_dump(mode="json"),"ledger":l.model_dump(mode="json"),"as_of_date":"2026-12-17"}))
        self.assertEqual(report.model_dump(mode="json"),json.loads((BASE/"expected.json").read_text()))
    def test_wrong_role(self):
        with self.assertRaises(ValueError): execute("orbit",self.task("nova",{"raw":"x","format":"text"}))
    def test_invalid_schema(self):
        with self.assertRaises(ValueError): execute("nova",self.task("nova",{"raw":"x","format":"text","unexpected":True}))
    def test_invalid_manifest_on_wire(self):
        m=execute("nova",self.task("nova",{"raw":(BASE/"manifest.csv").read_text(),"format":"csv"})).model_dump(mode="json")
        m["rows"][0]["quantity"]="-1"
        with self.assertRaises(ValueError): execute("ledger",self.task("ledger",{"manifest":m}))
    def test_invalid_request_id(self):
        with self.assertRaises(ValueError): execute("nova",Task(request_id="not valid",role="nova",payload='{"raw":"x","format":"text"}'))
if __name__=="__main__":unittest.main(verbosity=2)
