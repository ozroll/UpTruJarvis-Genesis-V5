# Phase 4 engineering and submission checkpoint — 18 December 2026 SAST

## Verified
- Five separately hosted Agentverse agents registered on Agentverse Basic; original V4 preserved. Each compiled and started. Public addresses are in addresses.json.
- Initial Nova UTF-8 BOM startup failure repaired. Hosted ACP session-control handling and persistent correlation repaired. Coordinator revision 4 running/compiled; Ledger revision 3 restored running/compiled after fault injection.
- Local Phase 4 ACP integration (six separate processes: 5 agents and one client) passed after the storage correction (17.43 s) and after the retry/status correction.
- Hosted complete ACP workflow returned 14 exact case/evidence decisions, four unique specialist reply IDs, R5,575 technically cleared, zero invoices issued. Initial successful hosted test completed in 29.79 s.
- Real ASI:One two-turn workflow: all 15 synthetic source rows pasted, the coordinator requested an assessment date, then all 14 expected decisions and findings appeared in the live conversation. See ASI_ONE_EVIDENCE.md. This run preceded the final retry/status correction; the latest revision's normal workflow was reverified using hosted ACP.
- Hosted outage/recovery test on revision 4: exit code 0, runtime 107.16 s. Ledger V5 stopped, two failed dispatch attempts observed; initial chat transport was unable to deliver the timeout notice. The user-facing follow-up “What happened to my reconciliation?” returned the stored explicit DEGRADED response. No report released. Ledger restarted; full repeat matched all 14 case decisions/evidence and four expected peer addresses. Raw observed responses saved in HOSTED_FAULT_RESULT.txt and HOSTED_RECOVERY_RESULT.txt. The latter passed verify_report_text.py.
- Final CLI usage: 6/8 registered, 6/8 hosted; 355/620,000 hosted messages; 25,671/2,000,000 hosted LLM tokens (unchanged from account verification); 2,544,624/5,000,000 bytes storage. No paid service activated or purchases made.

## Limitations and outstanding competition work
- Direct asynchronous degraded notice was rejected by the chat transport even with shorter retries. The status request is a validated fallback; do not claim immediate push notifications or full production fault tolerance. The user should follow up with “What happened to my reconciliation?” if a transport timeout occurs.
- Fictional demonstration, no live tracking, WhatsApp/Meta or ERP integration, authenticated POD validation, invoice issuance, real-world accounting/compliance certification, production concurrency/throughput or adversarial acceptance is claimed. Public demo must not receive real customer or driver information.
- Sanitized source and synthetic test evidence are included in this repository. A recorded 3–5 minute live demo, real peer feedback, measurable published improvement based on that feedback, and final submission approval remain outstanding. ASI:One direct profile works; search discovery ranking has not been tested.
- Agent profiles use required Innovation Lab and hackathon badges; Jarvis profile displayed both. The specialist code was deployed with the same specialist logic; the final adapter revisions were applied to Jarvis.
- No competition entry submitted. No secrets committed. Existing V4 and prior project folders remain untouched.

## Reproduce
Run `python test_acp_live.py` with installed free dependencies. For hosted output verification, `python verify_report_text.py HOSTED_RECOVERY_RESULT.txt` should report 14 exact case/evidence decisions and all four expected specialist addresses verified. Repeat the two-turn input in ASI:One with manifest.csv and “As of 17 December 2026”. Followup status after platform timeout: “What happened to my reconciliation?”.
