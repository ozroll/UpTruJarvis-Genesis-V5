"""Hosted ACP coordinator and specialist factories. No paid inference or invoice issuance."""
import json
import re
import time
from uuid import uuid4
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement, ChatMessage, EndSessionContent, TextContent, chat_protocol_spec,
)
from jarvis import Conversation
from protocol_v5 import Task, Reply, build_protocol
from specialists import Manifest, Audit, Report

ROLES = ("nova", "orbit", "ledger", "sage")

def validate_address(address):
    if not re.fullmatch(r"agent1[a-z0-9]{50,80}", address):
        raise ValueError("A registered Agentverse address is required")
    return address

def make_chat():
    return Protocol(spec=chat_protocol_spec)

def extract_text(msg):
    # ACP start/end-session blocks are control messages, not user text.
    payload = json.loads(msg.model_dump_json())
    return "\n".join(item["text"] for item in payload.get("content", [])
                     if isinstance(item, dict) and item.get("type") == "text"
                     and isinstance(item.get("text"), str)).strip()

async def respond(ctx, sender, text):
    await ctx.send(sender, ChatMessage(content=[
        TextContent(type="text", text=text),
        EndSessionContent(type="end-session"),
    ]))

def format_report(report, trace):
    lines = [
        f"Reconciled Operations Report • as of {report.as_of_date}",
        f"{report.raw_records} raw records; {report.case_count} cases",
        f"Invoice-ready: {len(report.invoice_ready_records)}; blocked: {len(report.blocked_invoices)}; needs review: {len(report.needs_review)}",
        f"Technically cleared total: ZAR {report.invoice_ready_total}",
        "Human approval: REQUIRED. Invoices issued: 0.",
    ]
    for d in report.decisions:
        findings = "; ".join(f"{f.agent}/{f.code}: {', '.join(f.evidence)}" for f in d.findings)
        lines.append(f"{d.case_id} | {d.decision} | {d.calculated_total or 'unresolved'} | sources {', '.join(d.source_ids)}" + (f" | {findings}" if findings else ""))
    lines.extend(["Approval queue: " + ", ".join(report.approval_queue),
                  "Correct flagged values or provide source evidence and reconcile again before approval.",
                  "Verified specialist replies: " + ", ".join(trace)])
    return "\n".join(lines)

class Pipeline:
    """Event-driven state; no handler waits for a future inbound reply."""
    def __init__(self, peers, clock=time.time):
        if set(peers) != set(ROLES) or len(set(peers.values())) != 4:
            raise ValueError("Four unique hosted specialists required")
        self.peers = {role: validate_address(a) for role,a in peers.items()}
        self.clock = clock
        self.jobs = {}
        self.pending = {}
        self.conversation = Conversation()

    def load(self, ctx):
        raw=ctx.storage.get("genesis_v5_pipeline")
        if not raw:
            self.jobs={}; self.pending={}; self.conversation.sessions={}
            return
        state=json.loads(raw)
        self.jobs=state["jobs"]; self.pending=state["pending"]
        self.conversation.sessions=state["sessions"]
        for job in self.jobs.values():
            for role,cls in (("nova",Manifest),("orbit",Audit),("ledger",Audit)):
                if role in job:
                    job[role]=cls.model_validate_json(job[role])

    def save(self, ctx):
        jobs={}
        for user,job in self.jobs.items():
            jobs[user]=dict(job)
            for role in ("nova","orbit","ledger"):
                if role in job:
                    jobs[user][role]=job[role].model_dump_json()
        ctx.storage.set("genesis_v5_pipeline",json.dumps({"jobs":jobs,"pending":self.pending,"sessions":self.conversation.sessions}))

    def clear(self, sender):
        job = self.jobs.pop(sender, None)
        if job and job.get("rid"):
            self.pending.pop(job["rid"], None)

    async def fail(self, ctx, sender, reason):
        self.clear(sender)
        self.save(ctx)
        status=f"DEGRADED: {reason}. No report or invoice released."
        ctx.storage.set("genesis_last_"+sender,json.dumps({"timestamp":self.clock(),"message":status}))
        await respond(ctx, sender, status)

    async def dispatch(self, ctx, sender):
        j = self.jobs[sender]
        self.pending.pop(j.get("rid"), None)
        role = ROLES[j["stage"]]
        j["tries"] += 1
        rid = str(uuid4())
        j.update(rid=rid, deadline=self.clock()+10)
        self.pending[rid] = sender
        p = j["input"]
        if role == "nova":
            payload = {"raw":p["raw"], "format":p["format"]}
        else:
            payload = {"manifest":j["nova"].model_dump(mode="json")}
            if role in ("orbit","sage"):
                payload["as_of_date"] = p["date"]
            if role == "sage":
                payload.update(orbit=j["orbit"].model_dump(mode="json"), ledger=j["ledger"].model_dump(mode="json"))
        self.save(ctx)
        try:
            await ctx.send(self.peers[role], Task(request_id=rid, role=role, payload=json.dumps(payload)))
        except Exception:
            j["deadline"] = self.clock()
            self.save(ctx)

    async def intake(self, ctx, sender, text):
        self.load(ctx)
        if re.fullmatch(r"\s*(?:status|what happened(?: to my reconciliation)?|(?:what is the )?(?:reconciliation|job) status)(?:[?.!])?\s*",text,re.I):
            if sender in self.jobs:
                j=self.jobs[sender]
                await respond(ctx,sender,f"Reconciliation in progress: {ROLES[j['stage']]}, attempt {j['tries']}. No report or invoice released yet.")
                return
            raw=ctx.storage.get("genesis_last_"+sender)
            if raw:
                status=json.loads(raw)
                if self.clock()-status["timestamp"]<600:
                    await respond(ctx,sender,status["message"])
                    return
            await respond(ctx,sender,"No recent reconciliation status is available.")
            return
        if sender in self.jobs:
            await respond(ctx,sender,"A reconciliation is already running for this conversation. Wait for its result.")
            return
        if len(text)>16000 or len(self.jobs)>=8:
            await respond(ctx,sender,"Input exceeds 16,000 characters or capacity is full. Use a smaller fictional manifest or try again later.")
            return
        try:
            data, questions = self.conversation.intake(sender,text)
        except ValueError:
            await respond(ctx,sender,"Please start a new conversation and retry.")
            return
        if data is None:
            self.save(ctx)
            await respond(ctx,sender,"\n".join(questions))
            return
        self.jobs[sender] = {"input":data,"stage":0,"tries":0,"trace":[]}
        await self.dispatch(ctx,sender)

    async def receive(self,ctx,sender,msg):
        self.load(ctx)
        user = self.pending.get(msg.request_id)
        if user is None:
            return
        j = self.jobs[user]
        role = ROLES[j["stage"]]
        if sender != self.peers[role] or msg.role != role or msg.request_id != j["rid"]:
            return
        if not msg.ok:
            await self.fail(ctx,user,f"{role} rejected invalid or inconsistent input")
            return
        try:
            cls = Manifest if role == "nova" else Report if role == "sage" else Audit
            obj = cls.model_validate_json(msg.payload)
            if role in ("orbit","ledger") and obj.role != role:
                raise ValueError("Incorrect audit role")
            j[role] = obj
            j["trace"].append(f"{role} ({sender}, request {msg.request_id})")
            if role == "sage":
                source_ids = sorted(s for d in obj.decisions for s in d.source_ids)
                if source_ids != sorted(r.source_id for r in j["nova"].rows) or obj.as_of_date != j["input"]["date"] or obj.human_approved or obj.invoices_issued:
                    raise ValueError("Report coverage or approval mismatch")
                report = format_report(obj,j["trace"])
                self.clear(user)
                self.save(ctx)
                ctx.storage.set("genesis_last_"+user,json.dumps({"timestamp":self.clock(),"message":f"COMPLETE: {obj.case_count} cases; {len(obj.invoice_ready_records)} invoice-ready; human approval required; invoices issued: 0."}))
                await respond(ctx,user,report)
                return
        except (ValueError,TypeError):
            await self.fail(ctx,user,f"{role} returned invalid evidence")
            return
        self.pending.pop(j["rid"],None)
        j["stage"] += 1
        j["tries"] = 0
        await self.dispatch(ctx,user)

    async def tick(self,ctx):
        self.load(ctx)
        now=time.time()
        expired=[user for user,session in self.conversation.sessions.items() if now-session["touched"]>=600]
        for user in expired:
            self.conversation.sessions.pop(user,None)
        if expired:
            self.save(ctx)
        for sender,j in list(self.jobs.items()):
            if self.clock() >= j["deadline"]:
                if j["tries"] >= 2:
                    await self.fail(ctx,sender,f"{ROLES[j['stage']]} unavailable after two attempts")
                else:
                    await self.dispatch(ctx,sender)

def coordinator(peers, agent=None):
    agent=agent if agent is not None else Agent()
    pipe=Pipeline(peers)
    chat=make_chat()
    @chat.on_message(ChatMessage)
    async def receive_chat(ctx:Context,sender:str,msg:ChatMessage):
        await ctx.send(sender,ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))
        text=extract_text(msg)
        ctx.logger.info(f"ACP text length={len(text)}; blocks={len(msg.content)}")
        if text:
            await pipe.intake(ctx,sender,text)
    @chat.on_message(ChatAcknowledgement)
    async def receive_ack(ctx:Context,sender:str,msg:ChatAcknowledgement):
        ctx.logger.debug("Chat acknowledgement received")
    @agent.on_message(Reply)
    async def receive_reply(ctx:Context,sender:str,msg:Reply):
        await pipe.receive(ctx,sender,msg)
    @agent.on_interval(period=3.0, messages={Task, ChatMessage})
    async def retry(ctx:Context):
        await pipe.tick(ctx)
    agent.include(chat,publish_manifest=True)
    return agent

def specialist(role,coordinator_address, agent=None):
    agent=agent if agent is not None else Agent()
    agent.include(build_protocol(role,validate_address(coordinator_address)),publish_manifest=True)
    chat=make_chat()
    @chat.on_message(ChatMessage)
    async def receive_chat(ctx:Context,sender:str,msg:ChatMessage):
        await ctx.send(sender,ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))
        await respond(ctx,sender,f"{role.title()} is a restricted logistics specialist. For a full manifest reconciliation, use the Jarvis coordinator: {coordinator_address}.")
    @chat.on_message(ChatAcknowledgement)
    async def receive_ack(ctx:Context,sender:str,msg:ChatAcknowledgement):
        ctx.logger.debug("Chat acknowledgement received")
    agent.include(chat,publish_manifest=True)
    return agent
