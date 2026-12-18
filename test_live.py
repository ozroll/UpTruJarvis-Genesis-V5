"""Windows local integration. Five actual subprocesses; fault gate only in test child."""
import asyncio, json, os, secrets, socket, subprocess, sys, tempfile, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uagents_core.identity import Identity
BASE=Path(__file__).resolve().parent
ROLES=("nova","orbit","ledger","sage")
def check(condition,reason):
    if not condition: raise AssertionError(reason)

def allocate_ports():
    sockets=[]
    try:
        for _ in range(5):
            s=socket.socket(); s.bind(("127.0.0.1",0)); sockets.append(s)
        return [s.getsockname()[1] for s in sockets]
    finally:
        for s in sockets:s.close()

def wait_ready(proc,port):
    end=time.monotonic()+40
    while time.monotonic()<end:
        if proc.poll() is not None: raise RuntimeError("Child exited before startup")
        try:
            with socket.create_connection(("127.0.0.1",port),timeout=.3):return
        except OSError: time.sleep(.1)
    raise TimeoutError("Child startup timed out")

def child():
    from jarvis import make_agent
    async def before(session,role):
        if session=="fault" and role=="orbit":
            Path("nova_complete.marker").touch()
            until=time.monotonic()+15
            while not Path("fault_released.marker").exists():
                if time.monotonic()>until:raise RuntimeError("Fault test barrier timeout")
                await asyncio.sleep(.05)
    make_agent(os.environ["GENESIS_SEED"],int(os.environ["GENESIS_PORT"]),json.loads(os.environ["GENESIS_PEERS"]),os.environ["GENESIS_LOCAL_TOKEN"],before_role=before).run()

def test():
    ports=dict(zip(("jarvis",)+ROLES,allocate_ports()))
    seeds={r:secrets.token_hex(32) for r in ports}
    addresses={r:Identity.from_seed(seed,0).address for r,seed in seeds.items()}
    check(len(set(addresses.values()))==5,"Addresses not distinct")
    peers={r:{"address":addresses[r],"port":ports[r]} for r in ROLES}
    token=secrets.token_hex(32)
    raw=(BASE/"manifest.csv").read_text(encoding="utf-8")
    expected=json.loads((BASE/"expected.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="genesis-v5-live-",ignore_cleanup_errors=True) as tmp:
        root=Path(tmp); children={}; handles=[]
        def start(role):
            env=os.environ.copy()
            env["GENESIS_SEED"]=seeds[role]
            if role=="jarvis":
                env.update(GENESIS_PORT=str(ports[role]),GENESIS_PEERS=json.dumps(peers),GENESIS_LOCAL_TOKEN=token)
                command=[sys.executable,str(BASE/"test_live.py"),"--coordinator-child"]
            else:
                env.pop("GENESIS_LOCAL_TOKEN",None); env.pop("GENESIS_PEERS",None)
                command=[sys.executable,str(BASE/"worker.py"),role,"--port",str(ports[role]),"--coordinator",addresses["jarvis"],"--coordinator-port",str(ports["jarvis"])]
            with open(root/(role+".log"),"a",encoding="utf-8") as log:
                proc=subprocess.Popen(command,cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT,close_fds=True)
            children[role]=proc
            return proc
        def send(session,text,key=token):
            body=json.dumps({"token":key,"session":session,"text":text}).encode()
            req=urllib.request.Request(f"http://127.0.0.1:{ports['jarvis']}/chat",data=body,headers={"Content-Type":"application/json"})
            try:
                with urllib.request.urlopen(req,timeout=40) as response:return json.load(response)
            except urllib.error.HTTPError as exc:
                raise RuntimeError(f"REST HTTP {exc.code}: {exc.read().decode(errors='replace')[:500]}") from exc
        def exact(response):
            check(response["status"]=="complete",str(response))
            check(response["report"]==expected,"Report differs from frozen oracle")
            check([x["role"] for x in response["trace"]]==list(ROLES),"Unexpected network trace")
            check(all(x["outcome"]=="reply" and x["sender"]==addresses[x["role"]] for x in response["trace"]),"Missing verified peer reply")
        try:
            for role in ports:start(role)
            for role in ports:wait_ready(children[role],ports[role])
            check(len({p.pid for p in children.values()})==5,"Not five independent processes")
            print("FIVE PROCESSES",json.dumps({r:{"pid":children[r].pid,"address":addresses[r]} for r in ports}),flush=True)
            denied=send("denied","reconcile","wrong")
            check(denied["status"]=="rejected" and denied["report"] is None,"Unauthorized request accepted")
            clarification=send("normal","Please reconcile these deliveries.\n"+raw)
            check(clarification["status"]=="clarify" and any("assessment date" in q for q in clarification["questions"]),"Missing date not clarified")
            report=send("normal","As of 17 December 2026")
            exact(report)
            check(any("R08.driver" in q for q in report["questions"]),"Missing field not clarified")
            print("NORMAL EXACT ORACLE | 4 signed peer replies | 14 cases | ZAR 5575.00 | 0 issued",flush=True)
            ambiguous=send("ambiguous","Please process a delivery as of 2026-12-17")
            check(ambiguous["status"]=="clarify" and ambiguous["report"] is None,"Ambiguous data guessed")
            with ThreadPoolExecutor(max_workers=1) as pool:
                future=pool.submit(send,"fault","Reconcile as of 2026-12-17\n"+raw)
                deadline=time.monotonic()+15
                while not (root/"nova_complete.marker").exists():
                    if future.done(): raise AssertionError("Fault job ended before gate: "+str(future.result()))
                    if time.monotonic()>deadline: raise TimeoutError("No verified Nova completion")
                    time.sleep(.05)
                # Actual own child process termination mid-job after Nova's network reply.
                dead=children["ledger"]; dead.terminate(); dead.wait(timeout=8)
                (root/"fault_released.marker").touch()
                degraded=future.result(timeout=35)
            check(degraded["status"]=="degraded" and degraded["report"] is None,str(degraded))
            check([x["role"] for x in degraded["trace"]]==["nova","orbit","ledger","ledger"],"Missing bounded retries")
            check("ledger" in degraded["message"],"Failed specialist not identified")
            print("MID-JOB LEDGER TERMINATED | 2 attempts | DEGRADED | NO REPORT",flush=True)
            start("ledger"); wait_ready(children["ledger"],ports["ledger"])
            exact(send("recovery","Reconcile as of 2026-12-17\n"+raw))
            print("LEDGER RESTART | exact oracle restored | 4 signed peer replies",flush=True)
            print("LIVE PHASE 3 GATE OK",flush=True)
        except BaseException:
            for handle in handles:handle.flush()
            for role in ports:
                p=root/(role+".log")
                if p.exists():print(role+" LOG TAIL:\n"+p.read_text(encoding="utf-8",errors="replace")[-3500:],flush=True)
            raise
        finally:
            for proc in children.values():
                if proc.poll() is None: proc.terminate()
            for proc in children.values():
                try:proc.wait(timeout=8)
                except subprocess.TimeoutExpired:proc.kill(); proc.wait(timeout=5)
            for log in handles:log.close()

if __name__=="__main__":
    if "--coordinator-child" in sys.argv:child()
    else:test()
