"""Standalone local uAgent specialist (one process per invocation).
No registration: endpoint=None. All traffic is restricted to loopback.
"""
import argparse
import os
import re
from uagents import Agent
from uagents.resolver import RulesBasedResolver
from protocol_v5 import build_protocol

def build_worker(role,seed,port,coordinator,coordinator_port,loop=None):
    if role not in ("nova","orbit","ledger","sage"):
        raise ValueError("Unknown specialist")
    if not seed or len(seed)<32:
        raise ValueError("Supply a private random seed via environment")
    if not (1024<=port<=65535 and 1024<=coordinator_port<=65535 and port!=coordinator_port):
        raise ValueError("Use distinct unprivileged local ports")
    if not re.fullmatch(r"agent1[a-z0-9]{50,80}",coordinator):
        raise ValueError("Invalid coordinator address")
    resolver=RulesBasedResolver({coordinator:f"http://127.0.0.1:{coordinator_port}/submit"})
    agent=Agent(name="genesis-v5-"+role,seed=seed,port=port,host="127.0.0.1",
                endpoint=None,mailbox=False,proxy=False,resolve=resolver,loop=loop,
                enable_agent_inspector=False,publish_agent_details=False,
                report_events=False,mark_inactive_on_shutdown=False,store_message_history=False)
    agent.include(build_protocol(role,coordinator),publish_manifest=False)
    return agent

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("role",choices=("nova","orbit","ledger","sage"))
    parser.add_argument("--port",required=True,type=int)
    parser.add_argument("--coordinator",required=True)
    parser.add_argument("--coordinator-port",required=True,type=int)
    args=parser.parse_args()
    agent=build_worker(args.role,os.environ.get("GENESIS_SEED",""),args.port,args.coordinator,args.coordinator_port)
    agent.run()

if __name__=="__main__":main()
