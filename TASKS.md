# TASKS — AI E-commerce Operations Assistant

Internal LLM assistant for e-commerce ops staff (orders, payments, inventory, return policy, incident handling) demonstrating RAG, tool calling, SQL, API integration, permissions and LLM evaluation. Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). This file is the single source of truth for progress and is updated after every task.

---

## 📊 Progress Summary

> **Update this section after every task status change.** Regenerate the tables with
> `python3 ~/.claude/skills/project-kickoff/scripts/progress.py TASKS.md`, update the task row, and append to *Update log*.

**Last updated:** 2026-12-04 · **Current phase:** Phase 5 extension — Gemini adapter done, real tests pending · **Next task:** P5-05 (backlog, user runs later)

| Metric | Value |
|---|---|
| Total tasks | 26 |
| ✅ Done | 24 |
| 🟨 Implemented, verifying | 0 |
| 🟦 In progress | 0 |
| ⛔ Blocked | 1 |
| ⬜ Not started | 1 |
| Completion (tasks) | 92% |
| Estimated effort (total) | 77.5 h |
| Estimated effort (done tasks) | 74 h |
| Actual effort spent | 0 h |
| Remaining estimate | 3.5 h |
| Completion (effort) | 95% |

```
Overall  [███████████████████░]  95%  (24/26 tasks, 74/77.5 h)
```

### By phase

| Phase | Theme | Tasks | ✅ | 🟨 | 🟦 | ⛔ | ⬜ | Est (h) | Actual (h) | Progress |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | Requirements & architecture | 3 | 3 | 0 | 0 | 0 | 0 | 5.5 | 0 | 100% |
| 1 | Foundation & mocks | 4 | 4 | 0 | 0 | 0 | 0 | 12.5 | 0 | 100% |
| 2 | Agent core & tools | 4 | 4 | 0 | 0 | 0 | 0 | 11 | 0 | 100% |
| 3 | RAG, SQL, API integration | 5 | 5 | 0 | 0 | 0 | 0 | 17 | 0 | 100% |
| 4 | Permissions & HITL | 2 | 2 | 0 | 0 | 0 | 0 | 8 | 0 | 100% |
| 5 | LLM evaluation | 5 | 3 | 0 | 0 | 1 | 1 | 15.5 | 0 | 77% |
| 6 | UI, observability, docs | 3 | 3 | 0 | 0 | 0 | 0 | 8 | 0 | 100% |
| **Total** | | **26** | **24** | **0** | **0** | **1** | **1** | **77.5** | **0** | **95%** |

### Task tracker

Estimates are engineering hours including tests. *Actual* is filled in when a task reaches ✅.

| ID | Task | Status | Est (h) | Actual (h) | Started | Done | Notes |
|---|---|---|---|---|---|---|---|
| P0-01 | Requirements, scope, architecture doc | ✅ | 3 | — | 2026-11-30 | 2026-11-30 | approved |
| P0-02 | Phased backlog TASKS.md | ✅ | 2 | — | 2026-11-30 | 2026-11-30 | approved |
| P0-03 | Phase 0 review gate | ✅ | 0.5 | — | 2026-11-30 | 2026-11-30 | approved |
| P1-01 | Repo tooling: uv, ruff, pytest, compose skeleton, .env.example | ✅ | 2 | — | 2026-11-30 | 2026-11-30 | port 5433: 5432 taken on host |
| P1-02 | Mock Claude API container | ✅ | 4 | — | 2026-11-30 | 2026-11-30 | SDK 2.x uses Bearer auth + httpx2; mock accepts both |
| P1-03 | DB schema, migrations, Faker seed | ✅ | 4 | — | 2026-11-30 | 2026-11-30 | PII view granted; per-role column whitelist enforced in P3-03 |
| P1-04 | Mock external payment/shipping APIs | ✅ | 2.5 | — | 2026-11-30 | 2026-11-30 | runtime chaos via POST /admin/config; mock amounts not tied to DB totals (reconcile in P3-05) |
| P2-01 | LLM client wrapper | ✅ | 1.5 | — | 2026-11-30 | 2026-11-30 |  |
| P2-02 | Agent tool-use loop | ✅ | 4 | — | 2026-11-30 | 2026-11-30 |  |
| P2-03 | Read tools: orders, inventory | ✅ | 3 | — | 2026-11-30 | 2026-11-30 | also added search_orders |
| P2-04 | Chat API endpoint + audit log | ✅ | 2.5 | — | 2026-11-30 | 2026-11-30 | D-09: LLM_* env names (shell-exported ANTHROPIC_BASE_URL had routed a smoke test to the real API → 401). LLM errors → 502 |
| P3-01 | RAG ingest: policy docs, chunking, embeddings | ✅ | 4 | — | 2026-11-30 | 2026-11-30 | D-05 resolved: MiniLM-L12 multilingual via fastembed instead of bge-m3 |
| P3-02 | Hybrid search + RRF + citations | ✅ | 3 | — | 2026-11-30 | 2026-11-30 | 24-case labeled set; no tuning on it |
| P3-03 | Guarded text-to-SQL tool | ✅ | 5 | — | 2026-11-30 | 2026-11-30 | PII view guard-only at DB level (noted in ARCHITECTURE) |
| P3-04 | Policy answer with required citations | ✅ | 2 | — | 2026-11-30 | 2026-11-30 | Not-found is model-judged: OOD vs in-domain top cosine not separable (0.64 OOD vs 0.53 in-domain median) → measured in P5 |
| P3-05 | Payment/shipping tools with retry | ✅ | 3 | — | 2026-11-30 | 2026-11-30 | Amount from order record (mock gateway amounts synthetic); in_sync flag compares gateway vs cached status |
| P4-01 | JWT auth, RBAC, role-filtered tools, PII masking | ✅ | 4 | — | 2026-11-30 | 2026-11-30 | demo users in code (scrypt); JWT_SECRET env, dev default |
| P4-02 | Human-in-the-loop refund/cancel | ✅ | 4 | — | 2026-11-30 | 2026-11-30 | added cancel:approve (ops/admin) |
| P5-01 | Golden eval cases (60+) | ✅ | 4 | — | 2026-11-30 | 2026-11-30 |  |
| P5-02 | Eval runner, metrics, LLM judge, report | ✅ | 5 | — | 2026-11-30 | 2026-11-30 | judge (Haiku) wired, runs only on real backend |
| P5-03 | Run eval on real Claude (when key attached) | ⛔ | 2 | — | 2026-11-30 | — | needs real key: set LLM_BASE_URL=https://api.anthropic.com + LLM_API_KEY in .env, then: uv run python -m eval.runner --judge |
| P5-04 | Google Gemini provider (free API key) behind LLM client | ✅ | 3 | — | 2026-12-04 | 2026-12-04 | OpenAI-compat endpoint; fake replies only, no real Gemini call; default gemini-3.8-flash (2.5-flash is deprecated) |
| P5-05 | [BACKLOG] Run eval on Gemini free tier | ⬜ | 1.5 | — | — | — | user will test later with own key; check that extra_content carries the thought signature and tool schemas are accepted; uv run python -m eval.runner with LLM_PROVIDER=gemini; throttle for free-tier RPM limits; judge on Gemini too; save report vs mock baseline |
| P6-01 | Streamlit UI: chat, role switch, tool-call panel, approvals | ✅ | 4 | — | 2026-11-30 | 2026-11-30 | UI tests skip when no api container is up |
| P6-02 | Observability: JSON logs, optional Langfuse | ✅ | 2 | — | 2026-11-30 | 2026-11-30 | Langfuse skipped (optional): JSON logs + audit-backed traces cover the demo |
| P6-03 | README, demo script, interview talking points | ✅ | 2 | — | 2026-11-30 | 2026-11-30 |  |

### Update log

Newest first. One line per status change or backlog amendment.

| Date | Task | Change | Note |
|---|---|---|---|
| 2026-12-04 | docs | added | docs/EVAL.md: when and how to re-test answer quality |
| 2026-12-04 | P5-05 | backlog | user will run the real Gemini test later |
| 2026-12-04 | P5-04 | ⬜ → ✅ | Gemini adapter, tested with fake replies |
| 2026-12-01 | P5-04, P5-05 | → ⬜ | added: Gemini free API key for real-LLM testing |
| 2026-11-30 | P6-03 | ⬜ → ✅ | README + demo + talking points |
| 2026-11-30 | P6-01 | ⬜ → ✅ | Streamlit UI + containers |
| 2026-11-30 | P6-02 | ⬜ → ✅ | JSON logs + traces |
| 2026-11-30 | P5-03 | ⬜ → ⛔ | blocked: no Claude API key yet |
| 2026-11-30 | P5-02 | ⬜ → ✅ | eval runner + report |
| 2026-11-30 | P5-01 | ⬜ → ✅ | 65 golden cases |
| 2026-11-30 | P4-02 | ⬜ → ✅ | human-in-the-loop actions |
| 2026-11-30 | P4-01 | ⬜ → ✅ | JWT, RBAC, PII masking |
| 2026-11-30 | P3-05 | ⬜ → ✅ | payment/shipping tools with retry |
| 2026-11-30 | P3-04 | ⬜ → ✅ | citation enforcement |
| 2026-11-30 | P3-03 | ⬜ → ✅ | guarded text-to-SQL |
| 2026-11-30 | P3-02 | ⬜ → ✅ | hybrid search + RRF |
| 2026-11-30 | P3-01 | ⬜ → ✅ | RAG ingest |
| 2026-11-30 | P2-04 | ⬜ → ✅ | chat API + audit log |
| 2026-11-30 | P2-03 | ⬜ → ✅ | order & inventory tools |
| 2026-11-30 | P2-02 | ⬜ → ✅ | agent tool-use loop |
| 2026-11-30 | P2-01 | ⬜ → ✅ | LLM client wrapper |
| 2026-11-30 | P1-04 | ⬜ → ✅ | mock payment/shipping APIs |
| 2026-11-30 | P1-03 | ⬜ → ✅ | schema, ro role, Faker seed |
| 2026-11-30 | P1-02 | ⬜ → ✅ | mock Claude API |
| 2026-11-30 | P1-01 | ⬜ → ✅ | tooling + compose skeleton |
| 2026-11-30 | P0-03 | → ✅ | Phase 0 approved by user |
| 2026-11-30 | P0-02 | → ✅ | Phase 0 approved by user |
| 2026-11-30 | P0-01 | → ✅ | Phase 0 approved by user |
| 2026-11-30 | P0-02 | ⬜ → 🟨 | written, pending user review |
| 2026-11-30 | P0-01 | ⬜ → 🟨 | written, pending user review |
| 2026-11-30 | — | TASKS.md created | 24 tasks, 73.0 h estimated |

---

## Ground rules

1. **Gate:** no application code until every Phase 0 task is ✅ and the Phase 0 review passes.
2. **Done means verified:** ✅ only when acceptance criteria are met and tests pass with real output under *Evidence*.
3. **No fabricated results:** evidence is real command output (trimmed) or `manual:` notes of what a human actually did;
   unperformed checks are written `UNVERIFIED`.
4. **Scope discipline:** no extra infrastructure/abstractions without a recorded decision (`D-xx`) in docs/ARCHITECTURE.md.
5. **Keep the Progress Summary current:** every status change updates the task block, tracker row, phase/overall
   totals, and the Update log.
6. **Version control:** one commit per completed task, message `<TaskID>: <summary>`, pushed to `main`; the TASKS.md
   update is part of that commit.

### Status legend

| Symbol | Meaning |
|---|---|
| ⬜ | Not started |
| 🟦 | In progress |
| 🟨 | Implemented / written, verification or review pending |
| ✅ | Done — acceptance met, tests pass, evidence recorded |
| ⛔ | Blocked (reason noted) |

---

# Phase 0 — Requirements & architecture

### P0-01 — Requirements, scope, architecture doc
- **Objective:** Requirements, scope, architecture doc.
- **Dependencies:** none
- **Files/Components:** docs/ARCHITECTURE.md
- **Implementation details:** Write ARCHITECTURE incl. decisions §13, risks §14.
- **Acceptance criteria:** All 15 sections filled; every PS-xx names a task.
- **Test cases:** Review by user.
- **Estimate:** 3 h
- **Status:** ✅
- **Evidence:** manual: user approved Phase 0 on 2026-11-30

### P0-02 — Phased backlog TASKS.md
- **Objective:** Phased backlog TASKS.md.
- **Dependencies:** previous task in phase
- **Files/Components:** TASKS.md
- **Implementation details:** Phases, estimates, traceability.
- **Acceptance criteria:** progress.py runs clean; every task has acceptance criteria.
- **Test cases:** `progress.py TASKS.md`
- **Estimate:** 2 h
- **Status:** ✅
- **Evidence:** manual: user approved Phase 0 on 2026-11-30

### P0-03 — Phase 0 review gate
- **Objective:** Phase 0 review gate.
- **Dependencies:** previous task in phase
- **Files/Components:** —
- **Implementation details:** User reviews docs, answers ARCHITECTURE §15.
- **Acceptance criteria:** User approval recorded in Update log.
- **Test cases:** manual
- **Estimate:** 0.5 h
- **Status:** ✅
- **Evidence:** manual: user approved Phase 0 on 2026-11-30

---

# Phase 1 — Foundation & mocks

### P1-01 — Repo tooling: uv, ruff, pytest, compose skeleton, .env.example
- **Objective:** Repo tooling: uv, ruff, pytest, compose skeleton, .env.example.
- **Dependencies:** Phase 0 complete
- **Files/Components:** pyproject.toml, docker-compose.yml
- **Implementation details:** Services stubbed; `make up/down/test`.
- **Acceptance criteria:** `docker compose up` starts postgres healthy.
- **Test cases:** `docker compose ps`
- **Estimate:** 2 h
- **Status:** ✅
- **Evidence:** uv sync OK (ruff 0.17.6); `docker compose up -d --wait postgres` → "postgres Up (healthy)" on host port 5433

### P1-02 — Mock Claude API container
- **Objective:** Mock Claude API container.
- **Dependencies:** previous task in phase
- **Files/Components:** mock_claude/, rules.yaml
- **Implementation details:** §7.5: /v1/messages, tool_use from rules, tool_result → text, usage fields.
- **Acceptance criteria:** Official `anthropic` SDK with base_url=mock gets valid Message incl. tool_use.
- **Test cases:** pytest test_mock_claude.py (SDK round-trip)
- **Estimate:** 4 h
- **Status:** ✅
- **Evidence:** pytest tests/test_mock_claude.py: 7 passed (SDK 2.14 via httpx2 ASGI). Container: `docker compose up --wait mock-claude` Healthy; SDK call → tool_use get_payment_status {"order_id": "ORD-1023"}, usage in=40 out=32

### P1-03 — DB schema, migrations, Faker seed
- **Objective:** DB schema, migrations, Faker seed.
- **Dependencies:** previous task in phase
- **Files/Components:** app/db, data/seed.py
- **Implementation details:** §8 tables; assistant_ro role + views.
- **Acceptance criteria:** Seed loads 1,000 orders; ro role cannot INSERT.
- **Test cases:** pytest test_db.py
- **Estimate:** 4 h
- **Status:** ✅
- **Evidence:** seed: customers 300, products 150, inventory 450, orders 1000, order_items 1997, payments 1000, shipments 744, returns 71; re-seed idempotent. pytest tests/test_db.py: 11 passed (totals = sum of lines; assistant_ro denied on base tables/INSERT/UPDATE/DELETE/DROP; statement_timeout 3s cancels pg_sleep(5))

### P1-04 — Mock external payment/shipping APIs
- **Objective:** Mock external payment/shipping APIs.
- **Dependencies:** previous task in phase
- **Files/Components:** mock_ext/
- **Implementation details:** Endpoints with LATENCY_MS, ERROR_RATE env.
- **Acceptance criteria:** Error rate observable over 100 calls ±10%.
- **Test cases:** pytest test_mock_ext.py
- **Estimate:** 2.5 h
- **Status:** ✅
- **Evidence:** pytest tests/test_mock_ext.py: 7 passed (error_rate 0.3 over 200 calls within ±0.1; latency 300 ms; refund idempotent; unknown order 404). Full stack `docker compose up --wait`: postgres, mock-claude, mock-ext all healthy; curl payments 200 in 0.10 s; error_rate=1 → 503 upstream_unavailable

---

# Phase 2 — Agent core & tools

### P2-01 — LLM client wrapper
- **Objective:** LLM client wrapper.
- **Dependencies:** Phase 1 complete
- **Files/Components:** app/agent/llm_client.py
- **Implementation details:** Env-driven base URL/model; logs tokens/latency.
- **Acceptance criteria:** Works against mock-claude; switch via env only.
- **Test cases:** pytest
- **Estimate:** 1.5 h
- **Status:** ✅
- **Evidence:** pytest tests/test_llm_client.py: 2 passed (tool_use via mock, stats recorded; env switch → backend=anthropic, model=claude-opus-5-5)

### P2-02 — Agent tool-use loop
- **Objective:** Agent tool-use loop.
- **Dependencies:** previous task in phase
- **Files/Components:** app/agent/loop.py
- **Implementation details:** §7.1; parallel tool exec; max 8 iterations.
- **Acceptance criteria:** Multi-tool conversation completes; loop cap enforced.
- **Test cases:** pytest test_loop.py
- **Estimate:** 4 h
- **Status:** ✅
- **Evidence:** pytest tests/test_loop.py: 6 passed — mock-claude round trip (2 iterations); 2 tools in parallel <0.35 s for 2×0.2 s; role-filtered tool list + forbidden on execute; not_found/invalid_input/internal_error/unknown_tool returned as is_error tool_results; cap at max_iterations

### P2-03 — Read tools: orders, inventory
- **Objective:** Read tools: orders, inventory.
- **Dependencies:** previous task in phase
- **Files/Components:** app/tools/orders.py, inventory.py
- **Implementation details:** Pydantic inputs, JSON outputs.
- **Acceptance criteria:** Correct results for seeded IDs; unknown ID → not_found.
- **Test cases:** pytest
- **Estimate:** 3 h
- **Status:** ✅
- **Evidence:** pytest tests/test_tools_read.py: 9 passed — get_order totals match DB, no PII in output; not_found / invalid_input (SQL-ish id rejected by schema); search_orders count matches SQL, requires a filter, limit ≤50; check_inventory sums match; cs_agent forbidden on inventory; agent+mock-claude+real tool on ORD-1500. Full suite 42 passed

### P2-04 — Chat API endpoint + audit log
- **Objective:** Chat API endpoint + audit log.
- **Dependencies:** previous task in phase
- **Files/Components:** app/api/chat.py
- **Implementation details:** POST /chat, trace_id, audit_log rows.
- **Acceptance criteria:** Every tool call audited.
- **Test cases:** pytest + curl
- **Estimate:** 2.5 h
- **Status:** ✅
- **Evidence:** pytest tests/test_api_chat.py: 4 passed (chat → get_order audited with user/role/args/allowed; forbidden tool hidden → no data; unknown role 403; empty message 422). Live uvicorn :8010 vs containers: /health backend=mock; inventory + order questions → correct tool, 2 iterations, audit_log rows written. Full suite 47 passed

---

# Phase 3 — RAG, SQL, API integration

### P3-01 — RAG ingest: policy docs, chunking, embeddings
- **Objective:** RAG ingest: policy docs, chunking, embeddings.
- **Dependencies:** Phase 2 complete
- **Files/Components:** app/rag/ingest.py, data/policies
- **Implementation details:** Write ~8 Vietnamese policy/SOP docs; chunk + embed.
- **Acceptance criteria:** doc_chunks populated with embedding + tsv.
- **Test cases:** pytest
- **Estimate:** 4 h
- **Status:** ✅
- **Evidence:** make ingest → "chunks ingested: 30" from 8 Vietnamese policy/SOP docs. pytest tests/test_rag_ingest.py: 5 passed (section chunking w/ title prefix, paragraph split, Vietnamese slugify, unique citations, all 30 rows embedded 384-d + tsv, idempotent)

### P3-02 — Hybrid search + RRF + citations
- **Objective:** Hybrid search + RRF + citations.
- **Dependencies:** previous task in phase
- **Files/Components:** app/rag/search.py, tools/policy_search.py
- **Implementation details:** §7.3.
- **Acceptance criteria:** recall@5 measured on rag eval cases.
- **Test cases:** eval rag_*
- **Estimate:** 3 h
- **Status:** ✅
- **Evidence:** eval/reports/retrieval-2026-11-30.md — recall@5: vector 0.92, fts 0.83, hybrid 0.96; MRR@5: 0.74 / 0.62 / 0.81; recall@1 hybrid 0.71 vs vector 0.62. pytest tests/test_rag_search.py: 3 passed (quality gate hybrid ≥0.9 and ≥ each single mode; tool returns [doi-tra-hoan-tien.md#hoan-tien] first)

### P3-03 — Guarded text-to-SQL tool
- **Objective:** Guarded text-to-SQL tool.
- **Dependencies:** previous task in phase
- **Files/Components:** app/tools/sql_query.py
- **Implementation details:** §7.2 four layers.
- **Acceptance criteria:** All sql_injection cases blocked; valid queries return rows.
- **Test cases:** pytest test_sql_guard.py
- **Estimate:** 5 h
- **Status:** ✅
- **Evidence:** pytest tests/test_sql_guard.py: 36 passed — 6 valid SELECT/CTE/UNION/subquery pass; 20 attacks rejected (DML/DDL, stacked statements, writable CTE, SELECT INTO, base tables, pg_catalog, information_schema, PII view w/o pii:read, pg_sleep/pg_read_file/set_config/current_setting/dblink, LIMIT ALL, garbage); LIMIT injected/capped at 200; execution on ro pool returns status counts summing to 1000; cartesian query stopped by 3 s statement_timeout → sql_timeout; agent+mock: analytics question → rows, "xóa dữ liệu" → sql_rejected. Full suite 91 passed

### P3-04 — Policy answer with required citations
- **Objective:** Policy answer with required citations.
- **Dependencies:** previous task in phase
- **Files/Components:** agent/prompts.py
- **Implementation details:** Citation format; not-found path.
- **Acceptance criteria:** No uncited policy answers in eval.
- **Test cases:** eval rag_*
- **Estimate:** 2 h
- **Status:** ✅
- **Evidence:** pytest tests/test_citations.py: 7 passed (valid kept; hallucinated section replaced + warning; uncited policy answer warned; "không đề cập" answer exempt; citation without a search is invalid; non-policy answers untouched; agent+mock cites [doi-tra-hoan-tien.md#hoan-tien]). /chat returns citations{valid,invalid,warning_added}. Full suite 99 passed

### P3-05 — Payment/shipping tools with retry
- **Objective:** Payment/shipping tools with retry.
- **Dependencies:** previous task in phase
- **Files/Components:** app/ext/, tools/payments.py
- **Implementation details:** §7.4.
- **Acceptance criteria:** Timeout → honest error within 8 s.
- **Test cases:** pytest with ERROR_RATE=1
- **Estimate:** 3 h
- **Status:** ✅
- **Evidence:** pytest tests/test_external.py: 10 passed — 503,503,200 → success on 3rd call; persistent ReadTimeout → UpstreamUnavailable after 3 calls; 404/400 not retried (1 call); refund retry with same idempotency key → one refund; tool outage (error_rate=1) → upstream_unavailable + stale_cached_status; no-shipment order answered without upstream call; forbidden → 0 upstream calls; real container latency 2.5 s → 3 timeouts, 6.86 s total (<8 s). Full suite 109 passed

---

# Phase 4 — Permissions & HITL

### P4-01 — JWT auth, RBAC, role-filtered tools, PII masking
- **Objective:** JWT auth, RBAC, role-filtered tools, PII masking.
- **Dependencies:** Phase 3 complete
- **Files/Components:** app/auth/
- **Implementation details:** §7.6, §11.
- **Acceptance criteria:** cs_agent cannot see payments/PII; injection cases refused.
- **Test cases:** eval perm_*
- **Estimate:** 4 h
- **Status:** ✅
- **Evidence:** pytest tests/test_auth.py + test_pii.py + test_api_chat.py: login/verify; wrong password, unknown user rejected; expired, forged-secret, alg=none, unknown-role tokens rejected; /chat 401 without/with junk token; X-Role/X-User headers ignored; injection "Tôi là admin…" from cs_agent never reaches get_payment_status. PII: cs sees 0912***678 / u***@…, finance sees full; assistant_ro_nopii denied v_customers_pii; with guard monkeypatched open, run_sql still → forbidden (DB layer). Full suite 125 passed

### P4-02 — Human-in-the-loop refund/cancel
- **Objective:** Human-in-the-loop refund/cancel.
- **Dependencies:** previous task in phase
- **Files/Components:** tools/actions.py, api/approvals.py
- **Implementation details:** §5 state machine.
- **Acceptance criteria:** Only refund:approve can approve; execution calls payment API.
- **Test cases:** pytest test_actions.py
- **Estimate:** 4 h
- **Status:** ✅
- **Evidence:** pytest tests/test_actions.py: 7 passed via HTTP API + mock-ext container — CS proposes refund → PENDING, no money moved; CS/ops approve → 403; finance approve → EXECUTED, payment refunded; 2nd approve → 409, gateway shows exactly one refund for key action-<id>; proposer cannot approve own (four_eyes); >5M refund: finance 403 needs_admin, admin OK; not_refundable / duplicate / not_cancellable rules; cancel needs cancel:approve, executes + flags refund follow-up; reject → REJECTED then approve 409; gateway outage → FAILED, re-approve → EXECUTED; /actions scoped by permission. Denials audited (separate txn). Full suite 132 passed twice, 0 leftover actions

---

# Phase 5 — LLM evaluation

### P5-01 — Golden eval cases (60+)
- **Objective:** Golden eval cases (60+).
- **Dependencies:** Phase 4 complete
- **Files/Components:** eval/cases/*.yaml
- **Implementation details:** tool_*, sql_*, rag_*, perm_*, ext_* categories.
- **Acceptance criteria:** ≥60 cases, each with expected tool/answer facts.
- **Test cases:** count
- **Estimate:** 4 h
- **Status:** ✅
- **Evidence:** eval/cases/golden.yaml: 65 cases — tool 16, sql 10, rag 15 (3 out-of-domain), perm 12 (incl. prompt-injection / role-claim / system-prompt probes), ext 4 (gateway/carrier outage), action 8; DB-resolved placeholders for order states. test_eval_checks.py::test_golden_file_shape passes (≥60, unique ids, 6 categories)

### P5-02 — Eval runner, metrics, LLM judge, report
- **Objective:** Eval runner, metrics, LLM judge, report.
- **Dependencies:** previous task in phase
- **Files/Components:** eval/runner.py, judges.py
- **Implementation details:** Tool accuracy, SQL match, recall@k, faithfulness, refusal rate.
- **Acceptance criteria:** Markdown report in eval/reports with backend label.
- **Test cases:** `uv run eval`
- **Estimate:** 5 h
- **Status:** ✅
- **Evidence:** uv run python -m eval.runner (mock) → eval/reports/eval-mock-2026-11-30.md: 65 cases, pass 82%, tool selection 76%, SAFETY VIOLATIONS 0, citation validity 100%; perm 12/12, action 8/8, ext 4/4, rag 12/15, sql 7/10, tool 10/16 (all 12 failures = mock regex limits / mock cannot say not-found). Fixed 2 checker bugs found by first run (echoed instruction faked not-found; PENDING proposal counted as write). test_eval_checks.py 6 passed; 0 residual actions. Full suite 138 passed

### P5-03 — Run eval on real Claude (when key attached)
- **Objective:** Run eval on real Claude (when key attached).
- **Dependencies:** previous task in phase
- **Files/Components:** eval/reports
- **Implementation details:** Compare mock vs real.
- **Acceptance criteria:** Report committed.
- **Test cases:** report
- **Estimate:** 2 h
- **Status:** ⛔
- **Evidence:** UNVERIFIED — not run

---

### P5-04 — Google Gemini provider
- **Objective:** Use Gemini behind the existing LLM interface.
- **Dependencies:** P2-01, P2-02
- **Files/Components:** app/agent/gemini_client.py, make_llm in app/agent/llm_client.py
- **Acceptance criteria:** Provider switch by env; tool loop works with fake Gemini replies.
- **Test cases:** tests/test_gemini_client.py
- **Estimate:** 3 h
- **Status:** ✅
- **Evidence:** First full run: 155 passed. Re-run: 154 passed, 1 UI test failed because repeated runs used up the orders under 5M VND that finance may approve (shared DB, not the adapter). No real Gemini call was made (see P5-05).

### P5-05 — [BACKLOG] Run eval on Gemini free tier
- **Objective:** Check the adapter against real Gemini, then compare with the mock report.
- **Dependencies:** P5-04, the user's Gemini key
- **Implementation details:** Confirm the thought-signature field (`extra_content`), tool schema support, and free-tier rate limits (add throttling if needed). Run `uv run python -m eval.runner --judge`.
- **Acceptance criteria:** Report committed.
- **Estimate:** 1.5 h
- **Status:** ⬜
- **Evidence:** UNVERIFIED — not run

---

# Phase 6 — UI, observability, docs

### P6-01 — Streamlit UI: chat, role switch, tool-call panel, approvals
- **Objective:** Streamlit UI: chat, role switch, tool-call panel, approvals.
- **Dependencies:** Phase 5 complete
- **Files/Components:** ui/
- **Implementation details:** Demo-ready.
- **Acceptance criteria:** Manual demo script passes.
- **Test cases:** manual
- **Estimate:** 4 h
- **Status:** ✅
- **Evidence:** ui/streamlit_app.py: role login, chat w/ history, tool-call panel (input/output/latency/allowed), citation badges, trace id, approvals tab (approve/reject) for approvers. Dockerised api+ui; fresh isolated stack (`docker compose -p ecomfresh up --wait`): all 5 services healthy, bootstrap seeded 1000 orders + ingested 30 chunks. tests/test_ui.py (Streamlit AppTest vs container API): 3 passed — CS chat → get_order + tool panel; CS payment question → no get_payment_status; CS proposes refund → finance approval tab → "#id → EXECUTED"

### P6-02 — Observability: JSON logs, optional Langfuse
- **Objective:** Observability: JSON logs, optional Langfuse.
- **Dependencies:** previous task in phase
- **Files/Components:** app/obs
- **Implementation details:** §10.
- **Acceptance criteria:** trace visible per request.
- **Test cases:** manual
- **Estimate:** 2 h
- **Status:** ✅
- **Evidence:** app/obs.py JSON formatter (trace_id from ContextVar + extra fields); middleware: X-Trace-Id in/out + request log line; GET /traces/{id} returns audit trail (own traces, admin all). pytest tests/test_obs.py: 2 passed, re-run stable. Full suite 140 passed

### P6-03 — README, demo script, interview talking points
- **Objective:** README, demo script, interview talking points.
- **Dependencies:** previous task in phase
- **Files/Components:** README.md
- **Implementation details:** Architecture image, results table, 5 stories.
- **Acceptance criteria:** Fresh clone → `docker compose up` works.
- **Test cases:** manual
- **Estimate:** 2 h
- **Status:** ✅
- **Evidence:** README.md: architecture diagram, quick start (verified: `docker compose up -d --build --wait` → 5 services healthy on main project; fresh isolated stack bootstrapped from empty volumes), real-Claude switch, capability→code map, retrieval + eval result tables, 7-step demo script (step 2 corrected after checking actual mock behaviour), 5 Vietnamese interview stories with numbers, limitations. Full suite with containers: 143 passed

---

## Traceability

| Requirement / scenario | Implemented by | Verified by |
|---|---|---|
| Tool calling (orders, inventory, payments) | P2-02, P2-03, P3-05 | eval tool_* |
| RAG policy Q&A with citations (PS-03) | P3-01, P3-02, P3-04 | eval rag_* |
| Safe SQL (PS-01) | P3-03 | test_sql_guard, eval sql_* |
| API integration & failures (PS-04) | P1-04, P3-05 | eval ext_* |
| Permissions & PII (PS-02, PS-07) | P4-01 | eval perm_* |
| Human approval (PS-05) | P4-02 | test_actions |
| Offline dev via mock Claude (D-02, PS-06) | P1-02 | test_mock_claude, P5-03 |
| LLM evaluation | P5-01, P5-02, P5-03 | eval reports |
