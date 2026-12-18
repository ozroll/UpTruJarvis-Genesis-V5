# Windows verification — local Phase 3
Windows, Python 3.13. Phase 1: 6/6 passed, exit 0. Phase 2: 25/25 passed, exit 0 (same unchanged specialist and worker source). uagents 0.27.0; uagents-core 0.4.13; Pydantic 2.14.4.

First Phase 3 attempt: 5 processes started but REST HTTP 500; temporary log handle cleanup also failed. Diagnostic retry established SDK REST response validation failure for questions and trace (Pydantic v2 default Field objects passed into uAgents Model). Fixed by required lists and constructing explicit response fields. Closed parent log handles immediately after subprocess creation, enabled best-effort temp-directory cleanup. No oracle or specialist changes.

Final Windows run: observed output:
FIVE PROCESSES: Jarvis, Nova, Orbit, Ledger, Sage (distinct ephemeral addresses matched each peer response)
NORMAL EXACT ORACLE | 4 signed peer replies | 14 cases | ZAR 5575.00 | 0 issued
MID-JOB LEDGER TERMINATED | 2 attempts | DEGRADED | NO REPORT
LEDGER RESTART | exact oracle restored | 4 signed peer replies
LIVE PHASE 3 GATE OK
WINDOWS EXIT=0
Runtime 20.61s.

Checks also verified bad local token rejection, clarification for missing assessment date, natural-language date response, explicit missing driver evidence R08.driver, ambiguous narrative clarification, exact frozen output equality, sender and role correlation, and no invoice issuance. The harness ended its own worker processes; public registration was skipped because no endpoints were provided. The test barrier is in test_live.py only, not the production entry point.

No new paid services, API keys, customer outreach, data upload or competition submission. This report covers the local Phase 3 gate only; hosted verification is documented separately in PHASE4_STATUS.md.
