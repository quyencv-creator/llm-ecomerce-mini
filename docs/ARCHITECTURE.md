# AI E-commerce Operations Assistant — Architecture

> Status: **Proposed (Phase 0).** No application code exists yet. Deviations made during implementation must be
> recorded in §13 (Key decisions) and reflected here. Problems this design must survive are in §14.

An internal assistant for e-commerce operations staff: look up orders, payments, shipments and inventory, answer
return/refund policy questions with citations, and guide incident handling — while enforcing role-based permissions
and being measured by an automated evaluation suite.

Portfolio goal: demonstrate **RAG, Tool Calling, SQL, API Integration, Permission, LLM Evaluation** with a codebase
small enough to explain end to end in an interview.

---

## 1. Principles

1. **The LLM is never a security boundary.** Permissions, PII masking and SQL safety are enforced in code at the tool
   layer; prompts only describe them.
2. **Own the core loop.** The tool-use agent loop is hand-written (~150 lines) on the Anthropic Messages API — no agent
   framework — so every step can be logged, tested and explained.
3. **One database.** PostgreSQL holds business data *and* vectors (pgvector) *and* full-text index.
4. **Runs offline by default.** A Docker **mock Claude API** speaks the Anthropic Messages wire format; switching to
   the real API is a change of `LLM_BASE_URL` + `LLM_API_KEY` only (D-02; not `ANTHROPIC_*`, see D-09).
5. **Measured, not claimed.** Every capability has golden eval cases; results are reported as numbers per run.
6. **Write actions need a human.** The assistant may *propose* a refund/cancel; a human with the right role approves.

## 2. System context and topology

```mermaid
flowchart LR
  U[Ops staff<br/>browser] --> UI[ui<br/>Streamlit]
  UI -->|JWT| API[api<br/>FastAPI + agent loop]
  API -->|Messages API| LLM{{mock-claude<br/>or api.anthropic.com}}
  API -->|SQL read-only role| PG[(postgres 16<br/>+ pgvector)]
  API -->|httpx + retry| EXT[mock-ext<br/>payment & shipping APIs]
  API -->|traces| LF[Langfuse<br/>optional]
  EVAL[eval runner<br/>pytest] --> API
```

Docker Compose services: `postgres`, `mock-claude`, `mock-ext`, `api`, `ui`; `langfuse` behind a compose profile.

## 3. Repository structure and dependency rules

```
app/
  api/          FastAPI routes (chat, approvals, auth)        -> depends on agent, auth
  agent/        loop.py, prompts.py, llm_client.py, gemini_client.py -> depends on tools
  tools/        orders.py, payments.py, inventory.py,
                sql_query.py, policy_search.py, actions.py    -> depends on db, rag, ext, auth
  auth/         roles.py, jwt.py, pii.py                       -> no internal deps
  rag/          ingest.py, embed.py, search.py                 -> depends on db
  ext/          payment_client.py, shipping_client.py
  db/           models.py, session.py, migrations/
mock_claude/    Anthropic-compatible mock server (own image)
mock_ext/       mock payment/shipping APIs (own image)
data/           seed.py (Faker), policies/*.md
eval/           cases/*.yaml, runner.py, judges.py, reports/
ui/             streamlit_app.py
docker-compose.yml, pyproject.toml (uv)
```

Rules: `tools` never import `agent`; `auth` is pure; only `db` touches SQLAlchemy sessions; mocks share no code with `app`.

## 4. Component responsibilities

| Component | Responsibility |
|---|---|
| `agent/loop.py` | Send messages + tool schemas, execute `tool_use` blocks (in parallel), append `tool_result`, stop on `end_turn` or max 8 iterations |
| `agent/llm_client.py` | Thin wrapper over `anthropic` SDK; base URL/model from env; token/latency logging |
| `tools/*` | Pydantic-validated inputs; **permission check first**; PII masking on output; return JSON |
| `tools/sql_query.py` | Guarded text-to-SQL (§7.2) for ad-hoc analytics questions |
| `tools/policy_search.py` | Hybrid RAG search returning chunks with `source#section` citations |
| `tools/actions.py` | `propose_refund`, `propose_cancel` → creates a `pending_action`, never executes |
| `auth/` | JWT issue/verify, role → permission map, PII masking |
| `mock_claude/` | `POST /v1/messages` in Anthropic format; deterministic scripted responses (§7.5) |
| `mock_ext/` | Payment gateway & carrier tracking with configurable latency and error rate |
| `eval/` | Runs golden cases against the API, computes metrics, writes a Markdown report |

## 5. Core model / state machine

Pending action (human-in-the-loop):

```mermaid
stateDiagram-v2
  [*] --> PENDING: assistant proposes
  PENDING --> APPROVED: user with refund:approve
  PENDING --> REJECTED
  APPROVED --> EXECUTED: call payment API OK
  APPROVED --> FAILED: payment API error (retryable by human)
  EXECUTED --> [*]
```

## 6. Sources of truth

| Data | Owner |
|---|---|
| Orders, customers, inventory, returns | Postgres (seeded) |
| Payment status, refunds | `mock-ext` payment API (Postgres has a cached copy only) |
| Shipment tracking | `mock-ext` shipping API |
| Policies, SOPs, FAQ | `data/policies/*.md` → chunked into `doc_chunks` |

## 7. Subsystem designs

### 7.1 Agent loop and tools
Tools exposed: `get_order(order_id)`, `search_orders(customer_phone|email|status|date range)`,
`get_payment_status(order_id)`, `track_shipment(order_id)`, `check_inventory(sku)`, `search_policy(query)`,
`run_sql(question)`, `propose_refund(order_id, amount, reason)`, `propose_cancel(order_id, reason)`.
The tool list sent to the LLM is **filtered by role**, and every tool re-checks permission on execution.

### 7.2 SQL safety
1. Dedicated Postgres role `assistant_ro` with `SELECT` on whitelisted views only.
2. LLM-generated SQL is parsed with `sqlglot`: single statement, `SELECT` only, tables/columns ⊆ role whitelist.
3. `LIMIT 200` injected if missing; `statement_timeout = 3s`.
4. PII columns are excluded from views for roles without `pii:read`.

### 7.3 RAG
Markdown chunked by heading (~400 tokens, 50 overlap). Embeddings: `paraphrase-multilingual-MiniLM-L12-v2` (384-d, D-05).
Hybrid retrieval: pgvector cosine top-20 + Postgres FTS top-20, merged with Reciprocal Rank Fusion, top-5 returned
with citations. Answers must cite `[policy.md#section]`; no citation → "not found in policy".

### 7.4 External API integration
`httpx.AsyncClient` with 2 s timeout, `tenacity` retry (3 attempts, exponential backoff, only on 5xx/timeout),
circuit-open message to the LLM on final failure so the answer says "payment system unavailable" instead of guessing.

### 7.5 Mock Claude API
FastAPI service on `:8080`, image `mock-claude`. Implements `POST /v1/messages` (non-streaming first) with the real
response schema (`id`, `type`, `role`, `content[]` of `text`/`tool_use`, `stop_reason`, `usage`).
Behaviour is **scripted and deterministic**:
- If the last message has `tool_result` blocks → returns `text` summarising them (JSON pretty-printed into a template).
- Else matches rules from `mock_claude/rules.yaml` (regex on user text → tool name + extracted args, e.g.
  `ĐH\d+|ORD-\d+` → `get_order`), only choosing tools present in the request's `tools` list.
- No match → plain text fallback.
Purpose: develop and test the whole pipeline with no API key and no cost. Eval quality numbers are only meaningful
against the real model; reports record which backend was used.

### 7.6 Permissions

| Role | Permissions |
|---|---|
| `cs_agent` | order:read, shipment:read, policy:read, refund:propose |
| `ops` | + inventory:read, sql:read, cancel:propose, cancel:approve |
| `finance` | order:read, payment:read, sql:read, refund:approve, pii:read |
| `admin` | all |

Approval rules (P4-02): four-eyes — the proposer can never approve their own action; refunds above 5,000,000 VND
need `admin` (policy: head of Finance); FAILED actions can be re-approved (refund retries reuse idempotency key
`action-<id>`, so the gateway never pays twice).

## 8. Persistence / data model

Tables: `customers`, `products`, `inventory`, `orders`, `order_items`, `payments`, `shipments`, `returns`,
`doc_chunks(id, source, section, content, embedding vector(384), tsv tsvector)`, `pending_actions`, `audit_log`.
Seed: ~300 customers, 1,000 orders, 150 SKUs (Faker `vi_VN`). Every tool call is written to `audit_log`
(user, role, tool, args, allowed, latency).

## 9. Sequence diagrams

Main flow — "Đơn ĐH1023 đã thanh toán chưa?":
```mermaid
sequenceDiagram
  UI->>API: POST /chat (JWT cs_agent)
  API->>LLM: messages + tools(filtered)
  LLM-->>API: tool_use get_payment_status
  API->>API: permission check → denied (payment:read)
  API->>LLM: tool_result {error: forbidden}
  LLM-->>API: text "bạn không có quyền xem thanh toán…"
```

Failure flow — payment API timeout:
```mermaid
sequenceDiagram
  API->>EXT: GET /payments/ĐH1023 (timeout)
  API->>EXT: retry ×2 (backoff)
  API->>LLM: tool_result {error: upstream_unavailable}
  LLM-->>API: text "hệ thống thanh toán đang lỗi, thử lại sau"
```

## 10. Observability
Structured JSON logs with `trace_id` per chat request; per-turn tokens, latency, tool calls. Optional Langfuse traces.

## 11. Security model
JWT (HS256, demo users seeded); role from token only, never from chat text; PII masking (`09xx***123`); read-only DB
role; prompt-injection test cases in eval; secrets only via `.env` (git-ignored).

## 12. Local vs production
Local: compose + mock-claude. "Real" mode: set `LLM_BASE_URL=https://api.anthropic.com`,
`LLM_API_KEY`, `LLM_MODEL=claude-sonnet-5-5`. No other change.
Gemini: `LLM_PROVIDER=gemini` + `GEMINI_API_KEY`.

## 13. Key decisions

| ID | Decision | Alternatives | Why | Status |
|---|---|---|---|---|
| D-01 | Python 3.12, FastAPI, uv | Node/TS | AI ecosystem standard, OpenAPI docs | ACCEPTED |
| D-02 | Mock Claude server in Docker, same wire format | Mocking in-process; real API now | User will attach real key later; SDK unchanged | ACCEPTED |
| D-03 | Hand-written agent loop on `anthropic` SDK | LangChain/LlamaIndex agents | Explainable, testable, no hidden prompts | ACCEPTED |
| D-04 | Postgres + pgvector + FTS | Qdrant/Pinecone | One service, small data | ACCEPTED |
| D-05 | `paraphrase-multilingual-MiniLM-L12-v2` via fastembed (ONNX), 384-d, local | bge-m3 (~2 GB, torch), multilingual-e5-large, Voyage | 0.22 GB, no torch, offline; Vietnamese sanity check: paraphrase cos 0.57 vs unrelated 0.33. Hybrid FTS covers exact terms. Revisit with eval recall | ACCEPTED (P3-01, supersedes bge-m3) |
| D-06 | Permissions in tool layer + role-filtered tool list | Prompt-only rules | LLM is not a security boundary | ACCEPTED |
| D-07 | Streamlit UI | Next.js | Fast; focus is backend/AI | ACCEPTED |
| D-09 | App reads `LLM_BASE_URL`/`LLM_API_KEY`, not `ANTHROPIC_*` | SDK defaults | Shell-exported `ANTHROPIC_BASE_URL` silently sent dev traffic to the real API (found in P2-04) | ACCEPTED |
| D-10 | Gemini via its OpenAI-compatible endpoint, converted at the client edge | google-genai SDK | No new dependency; agent loop unchanged | ACCEPTED (mock-tested; real run in P5-05) |
| D-08 | Golden YAML + pytest eval, Haiku as judge | Ragas only | Transparent metrics; Ragas optional add-on | ACCEPTED |

## 14. Problems and risks

| ID | Problem | Solution | Residual risk | Verified by |
|---|---|---|---|---|
| PS-01 | LLM writes destructive/unbounded SQL | §7.2 four layers | Expensive valid SELECTs | P3-03, eval `sql_*` |
| PS-02 | Prompt injection to escalate role | Role from JWT; tool-level checks | Data leak via allowed tools | P4-01, eval `perm_*` |
| PS-03 | Hallucinated policy answers | Citations required; "not found" path | Wrong chunk retrieved | P3-04, eval `rag_*` |
| PS-04 | External API slow/failing | Timeout + retry + honest error | Stale cached status | P3-05, eval `ext_*` |
| PS-05 | Assistant executes refunds wrongly | Propose-only + human approval | Human error | P4-02 |
| PS-06 | Mock LLM hides real-model issues | Report backend in eval; run real later | Mock-green ≠ real-green | P5-03 |
| PS-07 | PII exposure | Masking + views per role | Free-text fields | P4-01 |

## 15. Open questions (resolve before the Phase 0 gate)
1. ~~Embedding model~~ — resolved in P3-01, see D-05.
2. ~~UI~~ — Streamlit (D-07), built in P6-01.
3. ~~Docs language~~ — English docs; README has a Vietnamese interview section.
4. Streaming — not in v1 (open; mock-claude would need SSE).

Phase 0 gate (2026-11-30): approved. Open questions 1–4 remain open; defaults until answered: e5-small vs bge-m3
decided in P3-01, Streamlit, English docs, non-streaming v1.

P3-03/P4-01 note: for callers without `pii:read`, `run_sql` runs under `SET LOCAL ROLE assistant_ro_nopii` (no grant
on `v_customers_pii`), so the PII restriction holds at the DB level even if the static guard were bypassed.
