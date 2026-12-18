"""Real Fetch.ai specialist request/reply protocol. No cloud calls or fallback output."""
import json
from typing import Literal
from uuid import UUID
from pydantic import Field
from specialists import Strict, Manifest, Audit, nova, orbit, ledger, sage
from uagents import Model, Protocol, Context

Role = Literal["nova","orbit","ledger","sage"]
class Task(Model):
    request_id: str
    role: Role
    payload: str

class Reply(Model):
    request_id: str
    role: Role
    ok: bool
    payload: str

class NovaInput(Strict):
    raw: str = Field(min_length=1,max_length=1_000_000)
    format: Literal["csv","json","text"]

class OrbitInput(Strict):
    manifest: Manifest
    as_of_date: str

class LedgerInput(Strict):
    manifest: Manifest

class SageInput(Strict):
    manifest: Manifest
    orbit: Audit
    ledger: Audit
    as_of_date: str

def execute(role,task):
    if task.role != role or len(task.payload)>2_000_000:
        raise ValueError("Wrong role or oversized message")
    UUID(task.request_id)
    if role=="nova":
        p=NovaInput.model_validate_json(task.payload)
        return nova(p.raw,p.format)
    if role=="orbit":
        p=OrbitInput.model_validate_json(task.payload)
        return orbit(p.manifest,p.as_of_date)
    if role=="ledger":
        p=LedgerInput.model_validate_json(task.payload)
        return ledger(p.manifest)
    if role=="sage":
        p=SageInput.model_validate_json(task.payload)
        return sage(p.manifest,p.orbit,p.ledger,p.as_of_date)
    raise ValueError("Unknown specialist")

def build_protocol(role:Role,allowed_sender:str):
    if not allowed_sender.startswith("agent1") or len(allowed_sender)<50:
        raise ValueError("Explicit coordinator address required")
    protocol=Protocol(name="genesis-v5-"+role,version="5.0.0")
    @protocol.on_message(model=Task,replies={Reply})
    async def receive(ctx:Context,sender:str,msg:Task):
        if sender!=allowed_sender:
            return
        try:
            result=execute(role,msg)
            response=Reply(request_id=msg.request_id,role=role,ok=True,payload=result.model_dump_json())
        except (ValueError,ArithmeticError,TypeError):
            response=Reply(request_id=msg.request_id,role=role,ok=False,payload=json.dumps({"error":"INVALID_OR_INCONSISTENT_INPUT"}))
        await ctx.send(sender,response)
    return protocol
