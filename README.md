![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

# UpTruJarvis Genesis V5 — AI Logistics Operations Team
A fictional-data logistics operations pilot. Five independent Fetch.ai uAgents reconcile delivery manifests, maintenance exceptions and billing discrepancies before human approval. Verified both locally on Windows and as five hosted Agentverse agents. No paid model inference, external messages, invoice issuance or competition submission.

## Reproduce
Extract into a new directory (do not overwrite your working V4 or Phase 2). Python 3.13 is the verified Windows runtime.

```powershell
py -3.13 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe verify_phase1.py
& .\.venv\Scripts\python.exe -m unittest -v test_specialists test_protocol test_worker
& .\.venv\Scripts\python.exe -u test_live.py
```

Expected: 6 fixture tests, 25 specialist/protocol/Agent construction tests, LIVE PHASE 3 GATE OK. The integration harness launches and cleans up exactly its own child processes; it uses isolated temporary runtime directories and synthetic manifests. Fault injection pauses only the test coordinator after Nova's verified reply, terminates the Ledger subprocess, releases the pause, then checks the real retry failure and startup recovery. The production Jarvis entrypoint has no test pause.

## Actual conversational workflow
The loopback /chat endpoint accepts JSON with token (private random local token), session (opaque local session name), and text (normal conversational input plus manifest). The harness supplies its own ephemeral token; do not expose the port. Example user text: "Please reconcile these deliveries." followed by manifest.csv content; Jarvis asks for the assessment date, then "As of 17 December 2026" completes the full network workflow. The raw manifest can be CSV, JSON array, or labelled field text. Unstructured ambiguous narrative is not guessed. Missing source fields are identified with evidence references; submit a corrected manifest and assessment date to rerun. Nova's findings remain in the report; no record is silently dropped from the frozen fixture. Approval is technical clearance pending director decision, and no invoice is issued. POD received is a manifest status, not authenticated evidence.

## Configuration
jarvis.py --port uses GENESIS_SEED, GENESIS_PEERS (JSON role-to-address and port), GENESIS_LOCAL_TOKEN injected at runtime; worker.py ROLE --port PORT --coordinator ADDRESS --coordinator-port PORT takes its own GENESIS_SEED. test_live.py demonstrates safe isolated provisioning; these inputs are not committed. Use distinct private random seeds for each real process. The test's ephemeral identities are not live public addresses.

## Limits
This is a synthetic-data demonstration with local and live hosted verification. No claim that arbitrary narrative parsing, real POD authenticity, real accounting compliance, production throughput, data privacy compliance or crash-safe approvals beyond tested cases is verified. Authentic peer feedback and the final recorded video remain outstanding. No submission without director approval.

## Phase 4: hosted ACP adapter (local and live verified)
Run from the Phase 4 directory with the Phase 3 dependencies:
`python test_acp_live.py`

Expected: ACP SIGNED LOCAL NETWORK PASS, six processes, clarification, exact all-case report, four specialist addresses, ZAR 5575.00, zero issued. This local command alone is not evidence of cloud deployment; see ASI_ONE_EVIDENCE.md for the observed live result. The hosted adapter uses an event-driven pipeline with two bounded attempts, no model API or private credentials.

The five actual hosted addresses are recorded in addresses.json. For generating credential-free runtime entry points, run `python build_hosted.py addresses.json deploy`. Each generated deployment folder has an agent.py, shared code, and a guide. These five public addresses were verified during live hosted tests. Inspect each runtime's startup logs and ACP manifest. Deployment requires an authenticated Agentverse account with enough included capacity. Do not purchase upgrades.

## Live trial
Open https://asi1.ai/ai/agent1qdejyfgwfuhmqgtg0j77x0dejsxwtrx2xeyjlcuksztdaug0mkn7ufhuypf and paste the fictional manifest. Supply the assessment date when asked. Do not use real customer or driver details in the public demo.

### Hosted fault check (authorized owner only)
Temporarily stop only Genesis V5 Ledger, submit the fictional CSV to Jarvis, wait for its degraded response, and query “What happened to my reconciliation?” if the transport itself timed out. Jarvis should identify Ledger, refuse to release a report and use no more than two attempts. Always restart Ledger in a finally block and verify running/compiled. Reconcile the same fixture again and compare each of the 14 decision lines against expected.json. Do not stop other users’ agents or any previous versions. The revised timeout is 10 seconds per specialist attempt plus the platform scheduling interval; successful communication may take longer depending on network load. This is a demo, not a production uptime commitment.
