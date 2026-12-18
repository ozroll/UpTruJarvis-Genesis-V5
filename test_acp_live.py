"""Six actual subprocesses; ASI-compatible ACP transport over signed loopback HTTP."""
import json, os, secrets, socket, subprocess, sys, tempfile, time
from pathlib import Path
from uagents import Agent, Context, Protocol
from uagents.resolver import RulesBasedResolver
from uagents_core.identity import Identity
from uagents_core.contrib.protocols.chat import ChatMessage, ChatAcknowledgement, TextContent, chat_protocol_spec
from hosted import coordinator, specialist, format_report
from specialists import Report
from test_live import wait_ready

BASE=Path(__file__).resolve().parent
ROLES=("jarvis","nova","orbit","ledger","sage","client")

def child(role):
    config=json.loads(os.environ["GENESIS_TEST_CONFIG"])
    addresses=config["addresses"]; ports=config["ports"]
    routes={a:f"http://127.0.0.1:{ports[r]}/submit" for r,a in addresses.items()}
    agent=Agent(name=role,seed=os.environ["GENESIS_SEED"],port=ports[role],host="127.0.0.1",
                endpoint=None,mailbox=False,proxy=False,resolve=RulesBasedResolver(routes),
                enable_agent_inspector=False,publish_agent_details=False,report_events=False,
                mark_inactive_on_shutdown=False,store_message_history=False)
    if role=="jarvis":
        coordinator({r:addresses[r] for r in ROLES[1:5]},agent)
    elif role!="client":
        specialist(role,addresses["jarvis"],agent)
    else:
        chat=Protocol(spec=chat_protocol_spec)
        step=[0]
        @agent.on_event("startup")
        async def send(ctx:Context):
            await ctx.send(addresses["jarvis"],ChatMessage(content=[TextContent(type="text",text="Please reconcile these fictional deliveries.\n"+(BASE/"manifest.csv").read_text())]))
        @chat.on_message(ChatAcknowledgement)
        async def ack(ctx:Context,sender:str,msg:ChatAcknowledgement):
            pass
        @chat.on_message(ChatMessage)
        async def receive(ctx:Context,sender:str,msg:ChatMessage):
            if sender!=addresses["jarvis"]:return
            await ctx.send(sender,ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))
            text="\n".join(x.text for x in msg.content if isinstance(x,TextContent))
            if step[0]==0:
                Path("clarification.txt").write_text(text,encoding="utf-8")
                step[0]=1
                await ctx.send(sender,ChatMessage(content=[TextContent(type="text",text="As of 17 December 2026")]))
            else:
                Path("report.txt").write_text(text,encoding="utf-8")
        agent.include(chat,publish_manifest=False)
    agent.run()

def test():
    sockets=[]
    for _ in ROLES:
        sock=socket.socket();sock.bind(("127.0.0.1",0));sockets.append(sock)
    ports=dict(zip(ROLES,[s.getsockname()[1] for s in sockets]))
    for s in sockets:s.close()
    seeds={r:secrets.token_hex(32) for r in ROLES}
    addresses={r:Identity.from_seed(s,0).address for r,s in seeds.items()}
    expected=Report.model_validate_json((BASE/"expected.json").read_text())
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        root=Path(temp);children={}
        try:
            for role in ROLES:
                env=os.environ.copy();env.update(GENESIS_SEED=seeds[role],GENESIS_TEST_CONFIG=json.dumps({"addresses":addresses,"ports":ports}))
                with open(root/(role+".log"),"w",encoding="utf-8") as f:
                    children[role]=subprocess.Popen([sys.executable,str(BASE/"test_acp_live.py"),role],cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT)
                wait_ready(children[role],ports[role])
            assert len({p.pid for p in children.values()})==6
            deadline=time.monotonic()+65
            while not (root/"report.txt").exists() and time.monotonic()<deadline:time.sleep(.2)
            clarification=(root/"clarification.txt").read_text(encoding="utf-8")
            assert "assessment date" in clarification,clarification
            actual=(root/"report.txt").read_text(encoding="utf-8")
            baseline=format_report(expected,[]).split("Verified specialist replies: ")[0]
            assert actual.startswith(baseline),actual
            for r in ROLES[1:5]:assert r+" ("+addresses[r] in actual,actual
            print("ACP SIGNED LOCAL NETWORK PASS | six processes | clarification | exact all-case report | four specialist addresses | ZAR 5575.00 | zero issued",flush=True)
        except BaseException:
            for role in children:
                print(role+" LOG: "+(root/(role+".log")).read_text(encoding="utf-8",errors="replace")[-2500:],flush=True)
            raise
        finally:
            for p in children.values():
                if p.poll() is None:p.terminate()
            for p in children.values():
                try:p.wait(timeout=8)
                except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)

if __name__=="__main__":
    if len(sys.argv)>1:child(sys.argv[1])
    else:test()
