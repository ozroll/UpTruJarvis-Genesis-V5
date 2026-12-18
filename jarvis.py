"""Local conversational coordinator: real uAgent replies, no specialist fallback."""
import argparse, asyncio, hmac, json, os, re, time
from datetime import datetime
from typing import Literal, Any
from uuid import uuid4
from uagents import Agent, Context, Model
from uagents.resolver import RulesBasedResolver
from specialists import Manifest, Audit, Report, normalize_date, FIELDS
from protocol_v5 import Task, Reply

ROLES=("nova","orbit","ledger","sage")
class ChatRequest(Model):
    token: str
    session: str
    text: str
class ChatResponse(Model):
    status: Literal["clarify","complete","degraded","rejected"]
    message: str
    questions: list[str]
    report: dict[str,Any] | None
    trace: list[dict[str,Any]]

def response(status,message,questions=None,report=None,trace=None):
    return ChatResponse(status=status,message=message,questions=questions if questions is not None else [],report=report,trace=trace if trace is not None else [])

def detect(text):
    """Extract only explicit supported manifest data; unstructured guesses are forbidden."""
    s=text.strip().lstrip("\ufeff")
    lines=s.splitlines()
    for i,line in enumerate(lines):
        fields={x.strip().lower() for x in line.split(",")}
        if len(fields & set(FIELDS))>=2 and "trip_id" in fields:
            return "\n".join(lines[:i]),"\n".join(lines[i:]),"csv"
        if line.lstrip().startswith("["):
            return "\n".join(lines[:i]),"\n".join(lines[i:]),"json"
        label=line.partition(":")[0].strip().lower().replace(" ","_")
        if label in set(FIELDS)|{"source_id"} and ":" in line:
            return "\n".join(lines[:i]),"\n".join(lines[i:]),"text"
    return s,None,None

def date_from_instruction(text):
    # Dates must be explicitly stated in non-manifest conversation text.
    matches=re.findall(r"\bas\s+of\s+(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4}|\d{1,2}\s+[A-Za-z]+\s+\d{4})\b",text,re.I)
    if not matches and re.fullmatch(r"\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4}|\d{1,2}\s+[A-Za-z]+\s+\d{4}",text.strip()):
        matches=[text.strip()]
    if not matches: return None
    values=[]
    for x in matches:
        try:
            values.append(normalize_date(x))
        except ValueError:
            values.append(datetime.strptime(x,"%d %B %Y").date().isoformat())
    if len(set(values))!=1: raise ValueError("Conflicting assessment dates")
    return values[0]

class Conversation:
    def __init__(self):
        self.sessions={}
    def intake(self,session,text):
        now=time.time()
        self.sessions={k:v for k,v in self.sessions.items() if now-v["touched"]<600}
        if session not in self.sessions and len(self.sessions)>=32:
            raise ValueError("Too many active sessions")
        state=self.sessions.setdefault(session,{"date":None,"raw":None,"format":None,"touched":now})
        state["touched"]=now
        instruction,raw,fmt=detect(text)
        if re.search(r"\b(?:send|issue|pay|submit|publish)\b.{0,30}\b(?:invoice|payment|entry)\b",instruction,re.I):
            return None,["I can reconcile records for human review, not issue or send invoices."]
        try: explicit=date_from_instruction(instruction)
        except ValueError:
            return None,["Provide one valid assessment date (for example, as of 2026-12-17)."]
        if explicit: state["date"]=explicit
        if raw is not None: state.update(raw=raw,format=fmt)
        questions=[]
        if state["date"] is None: questions.append("What assessment date should I use for maintenance checks?")
        if state["raw"] is None: questions.append("Paste the delivery manifest as CSV, a JSON array, or labelled trip fields. Include trip ID, driver, POD, billing and maintenance fields.")
        if questions: return None,questions
        # Each completed request consumes the supplied data; no stale manifest reused on unrelated turns.
        ready=dict(state)
        self.sessions.pop(session,None)
        return ready,[]

class SpecialistFailure(Exception):
    pass

def make_agent(seed,port,peers,token,*,before_role=None):
    if len(seed)<32 or len(token)<32: raise ValueError("Random private seed and local session token required")
    if set(peers)!=set(ROLES): raise ValueError("Exactly four configured specialists required")
    addresses=[p["address"] for p in peers.values()]
    ports=[p["port"] for p in peers.values()]
    if len(set(addresses))!=4 or len(set(ports+[port]))!=5: raise ValueError("Unique worker addresses and ports required")
    if any(not re.fullmatch(r"agent1[a-z0-9]{50,80}",a) for a in addresses) or any(not 1024<=p<=65535 for p in ports+[port]): raise ValueError("Invalid local peer")
    agent=Agent(name="genesis-v5-jarvis",seed=seed,port=port,host="127.0.0.1",
                endpoint=None,mailbox=False,proxy=False,
                resolve=RulesBasedResolver({p["address"]:f"http://127.0.0.1:{p['port']}/submit" for p in peers.values()}),
                enable_agent_inspector=False,publish_agent_details=False,report_events=False,log_level="INFO",
                mark_inactive_on_shutdown=False,store_message_history=False)
    pending={}; conversation=Conversation(); lock=asyncio.Lock()

    @agent.on_message(model=Reply)
    async def receive(ctx:Context,sender:str,msg:Reply):
        entry=pending.get(msg.request_id)
        if entry is None: return
        expected,role,future=entry
        if sender!=expected or msg.role!=role or future.done(): return
        future.set_result((sender,msg))

    async def call(ctx,role,payload,trace):
        address=peers[role]["address"]
        for attempt in range(1,3):
            rid=str(uuid4()); future=asyncio.get_running_loop().create_future()
            pending[rid]=(address,role,future)
            start=time.monotonic()
            record={"role":role,"attempt":attempt,"request_id":rid,"expected_sender":address}
            try:
                await asyncio.wait_for(ctx.send(address,Task(request_id=rid,role=role,payload=json.dumps(payload)),timeout=2),timeout=3)
                sender,reply=await asyncio.wait_for(future,timeout=3)
                record.update(sender=sender,outcome="reply" if reply.ok else "rejected")
                if not reply.ok: raise SpecialistFailure(role+" rejected the input. Provide corrected records.")
                cls=Manifest if role=="nova" else (Report if role=="sage" else Audit)
                result=cls.model_validate_json(reply.payload)
                if role in ("orbit","ledger") and result.role!=role: raise ValueError("Wrong audit role")
                return result
            except SpecialistFailure:
                raise
            except (asyncio.TimeoutError,ValueError,OSError,TypeError) as exc:
                record["outcome"]="timeout" if isinstance(exc,asyncio.TimeoutError) else "invalid_or_unavailable"
            finally:
                record["milliseconds"]=round((time.monotonic()-start)*1000)
                trace.append(record); pending.pop(rid,None)
                if not future.done(): future.cancel()
        raise SpecialistFailure(role+" unavailable or invalid after 2 attempts. No report released.")

    @agent.on_rest_post("/chat",ChatRequest,ChatResponse)
    async def chat(ctx:Context,request:ChatRequest):
        if not hmac.compare_digest(request.token,token): return response(status="rejected",message="Unauthorized local session.")
        if len(request.text)>1_000_000: return response(status="rejected",message="Manifest exceeds supported size.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",request.session): return response(status="rejected",message="Invalid session.")
        async with lock:
            try: state,questions=conversation.intake(request.session,request.text)
            except ValueError: return response(status="clarify",message="Please start a new local session.",questions=["Try again later."])
            if state is None: return response(status="clarify",message="I need clarification before releasing an operations report.",questions=questions)
            trace=[]
            try:
                m=await call(ctx,"nova",{"raw":state["raw"],"format":state["format"]},trace)
                manifest=m.model_dump(mode="json")
                if before_role is not None: await before_role(request.session,"orbit")
                o=await call(ctx,"orbit",{"manifest":manifest,"as_of_date":state["date"]},trace)
                l=await call(ctx,"ledger",{"manifest":manifest},trace)
                r=await call(ctx,"sage",{"manifest":manifest,"orbit":o.model_dump(mode="json"),"ledger":l.model_dump(mode="json"),"as_of_date":state["date"]},trace)
                # Verify coverage without recomputing specialist findings inside Jarvis.
                sources=[sid for d in r.decisions for sid in d.source_ids]
                if sorted(sources)!=sorted(row.source_id for row in m.rows) or r.as_of_date!=state["date"] or r.human_approved or r.invoices_issued:
                    raise SpecialistFailure("Sage returned inconsistent coverage; no report released.")
                qs=[f"{f.code}: please supply corrected values or evidence for {', '.join(f.evidence)}." for d in r.decisions for f in d.findings if f.agent=="nova"]
                if qs: qs.append("Paste a corrected manifest with its assessment date to rerun reconciliation. No missing data was guessed.")
                return response(status="complete",message="Reconciled operations report. Technical clearance only; human approval is still required.",questions=qs,report=r.model_dump(mode="json"),trace=trace)
            except SpecialistFailure as exc:
                return response(status="degraded",message=str(exc),report=None,trace=trace)
            except Exception:
                return response(status="degraded",message="Execution interrupted; no report or invoice released.",report=None,trace=trace)
    return agent

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--port",required=True,type=int)
    args=parser.parse_args()
    make_agent(os.environ["GENESIS_SEED"],args.port,json.loads(os.environ["GENESIS_PEERS"]),os.environ["GENESIS_LOCAL_TOKEN"]).run()
if __name__=="__main__":main()
