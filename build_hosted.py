"""Build credential-free agentverse entry points from real, registered addresses."""
import argparse
import json
from pathlib import Path
from shutil import copyfile

ROLES=("jarvis","nova","orbit","ledger","sage")
BASE=Path(__file__).resolve().parent

def build(addresses_path,output):
    import re
    addresses=json.loads(addresses_path.read_text(encoding="utf-8"))
    if set(addresses) != set(ROLES) or len(set(addresses.values()))!=5 or not all(re.fullmatch(r"agent1[a-z0-9]{50,80}",a) for a in addresses.values()):
        raise ValueError("Five distinct registered addresses required")
    specialist_files=("specialists.py","protocol_v5.py","jarvis.py","hosted.py")
    for role in ROLES:
        dst=output/role
        dst.mkdir(parents=True,exist_ok=True)
        for name in specialist_files:
            copyfile(BASE/name,dst/name)
        if role=="jarvis":
            entry="from hosted import coordinator\nagent = coordinator("+repr({r:addresses[r] for r in ROLES[1:]})+")\n"
        else:
            entry="from hosted import specialist\nagent = specialist("+repr(role)+", "+repr(addresses["jarvis"])+")\n"
        (dst/"agent.py").write_text(entry,encoding="utf-8")
        (dst/"README.md").write_text(
            "![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)\n"
            "![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)\n\n"
            f"# UpTruJarvis Genesis V5 — {role.title()}\n\n"
            "Fictional logistics data only. All outputs are draft-only and require a human approval. "
            "No paid model, payments, external client messages, or invoice issuance.\n\n"
            f"Coordinator: {addresses['jarvis']}\n",encoding="utf-8")
    return output

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("addresses",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    build(a.addresses,a.output)
