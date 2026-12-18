# ShopPilot AI — Backend & System Architecture

> **"Small Shop. Smart Workforce. Better Decisions."**

## 1. Purpose & Design Principles

ShopPilot AI is a multi-tenant, decision-support platform for small Indian retailers (kirana stores, grocery shops, stationery stores, clothing shops). Unlike passive CRUD inventory tools, ShopPilot AI combines:

1. **Transactional shop data** (batches, expiries, sales, expenses, budgets).
2. **Deterministic analytics & constrained optimization** (Pandas/NumPy + Google OR-Tools).
3. **Explainable multi-agent reasoning** (LangGraph + Adaption AI narration).
4. **Human-in-the-loop approval** (zero autonomous purchases or price mutations).

### Core Invariants

- **Never fabricate business numbers**: All metrics and recommendations cite verified database records or explicitly declare missing data/uncertainty.
- **Financial separation**: Revenue, accounting gross/net profit, cash reserve, and available procurement budget are tracked and computed separately. Accounting profit is never treated as spendable cash.
- **Deterministic budget enforcement**: Every procurement plan passes through a deterministic OR-Tools optimizer that guarantees `total_spend <= available_budget - min_cash_reserve`, integer pack/unit quantities, and MOQ rules.
- **Tenant isolation**: Every business entity carries `shop_id`, enforced via Supabase Auth JWT validation + `shop_members` authorization dependencies + PostgreSQL Row-Level Security (RLS) policies.
- **Approval gate**: AI agents only produce draft findings and `ActionPlan` proposals. Only explicit owner approval executes backend mutations.

---

## 2. Team Ownership & Repository Layout

Designed so **Backend**, **Frontend**, and **AI** teammates can work in parallel against versioned contracts (`docs/api-contract.md`).

```text
ShopPilot/
├── backend/                      # Backend Owner (FastAPI + SQLAlchemy + OR-Tools + LangGraph)
│   ├── app/
│   │   ├── main.py               # FastAPI app factory, CORS, exception handlers, /health
│   │   ├── core/
│   │   │   ├── config.py         # Pydantic BaseSettings from environment variables
│   │   │   ├── logging.py        # Structured JSON logging (secret-redacted)
│   │   │   ├── security.py       # Supabase JWT verification & shop-membership guard
│   │   │   └── database.py       # SQLAlchemy engine, session dependency, Base
│   │   ├── models/               # SQLAlchemy 2.0 ORM models (UUID PKs, NUMERIC money)
│   │   ├── schemas/              # Pydantic v2 request/response & agent contract DTOs
│   │   ├── repositories/         # Shop-scoped DB queries & transactional locks
│   │   ├── services/             # Business logic, FEFO stock deduction, finance, optimizer, approval, simulation
│   │   ├── agents/               # AI Teammate boundary: LangGraph graph, agent nodes, prompts, AdaptionService
│   │   └── api/
│   │       └── v1/               # Versioned HTTP routers (/api/v1/...)
│   ├── alembic/                  # Database migrations
│   ├── tests/
│   │   ├── unit/                 # Deterministic service, optimizer, and schema tests
│   │   └── integration/          # FastAPI HTTPX + test DB route & auth tests
│   ├── scripts/
│   │   └── seed_demo.py          # Explicit demo kirana shop seed script
│   ├── pyproject.toml            # Dependencies, Ruff, Pytest config
│   └── Dockerfile
├── frontend/                     # Frontend Teammate (Next.js App Router, Tailwind, shadcn/ui, Recharts)
├── docs/
│   ├── architecture.md           # This document
│   ├── api-contract.md           # Shared HTTP + Agent JSON contracts
│   └── backend-tasks.md          # Prioritized OxCode-ready backend task breakdown
├── .env.example                  # Root environment variable template
└── docker-compose.yml            # Multi-service orchestration (backend, frontend, postgres)
```

---

## 3. Backend Layered Architecture

```text
HTTP Request
   │
   ▼
[FastAPI Router (/api/v1)]        ── Auth & Shop Membership Check, Idempotency-Key Check, Pydantic Validation
   │
   ▼
[Service Layer]                   ── Business Rules, Financial Math, FEFO Logic, OR-Tools Optimizer, Approvals
   │
   ├──► [Repository Layer]        ── Shop-scoped SQLAlchemy queries, SELECT ... FOR UPDATE on stock/budget rows
   │         │
   │         ▼
   │    [PostgreSQL / Supabase]   ── UUID keys, NUMERIC(12,2), CHECK constraints, RLS policies
   │
   └──► [AI Workforce Layer]      ── LangGraph Workflow + AdaptionService (optional/pluggable LLM narration)
```

### Layer Responsibilities

| Layer | Responsibility | Forbidden |
|---|---|---|
| **API (`app/api/v1/`)** | Route definitions, HTTP status codes, auth dependencies, request parsing | Direct SQL queries, financial or stock calculations |
| **Schemas (`app/schemas/`)** | Input validation, output serialization, agent structured I/O contracts | Database sessions or business side effects |
| **Services (`app/services/`)** | Transactional workflows, FEFO batch consumption, gross profit, OR-Tools optimization, simulation | Raw HTTP request/response handling |
| **Repositories (`app/repositories/`)** | Parameterized, `shop_id`-scoped ORM queries and row locking | Business decisions or HTTP exceptions |
| **Agents (`app/agents/`)** | Snapshot analysis nodes, LangGraph orchestration, Adaption LLM narration, read-only Copilot | Direct database writes or bypassing optimizer constraints |

---

## 4. Database Schema Overview (18 Core Entities)

All tables use `UUID` primary keys, UTC timestamps (`created_at`, `updated_at`), `NUMERIC(12, 2)` for currency, and `NUMERIC(12, 3)` or `INTEGER` for quantities as appropriate. Every tenant-owned table includes `shop_id` indexed and constrained via foreign key to `shops.id`.

1. **Identity & Shop Setup**
   - `shops`: shop profile, type (kirana/grocery/stationery/clothing), currency (`INR`), locale.
   - `shop_members`: `(shop_id, user_id, role)` linking Supabase Auth user UUIDs to shops (`owner`, `manager`, `staff`).
2. **Catalog & Supply Chain**
   - `products`: SKU, name, category, unit, selling price, reorder threshold, target stock level, active flag.
   - `suppliers`: supplier contact info and lead-time metadata.
   - `supplier_prices`: `(shop_id, product_id, supplier_id)` with unit cost, minimum order quantity (MOQ), pack size, max stock limit.
3. **Batch Inventory & Movements**
   - `inventory_batches`: batch code, received quantity, remaining quantity (`>= 0`), unit cost, expiry date (`nullable`), received date.
   - `stock_movements`: immutable ledger (`purchase_in`, `sale_out`, `sale_reversal_in`, `adjustment`, `wastage`) with `idempotency_key` support.
4. **Sales & Finance**
   - `sales`: sale header, total revenue, total COGS, gross profit, status (`completed`, `reversed`), `idempotency_key`.
   - `sale_items`: product, batch allocation, quantity, unit selling price, unit cost price, line revenue, line COGS.
   - `expenses`: operating expenses (rent, utilities, wages, transport) separate from inventory COGS.
   - `budgets`: active procurement budget, minimum cash reserve, period dates, remaining allocated amount.
5. **AI Workforce, Optimization & Governance**
   - `agent_runs`: analysis run lifecycle (`pending`, `running`, `completed`, `partial_failure`, `failed`), input snapshot hash, error summary.
   - `agent_findings`: per-agent structured Pydantic output (evidence, reasoning summary, confidence/uncertainty, missing data).
   - `recommendations`: explainable item-level or category-level recommendations linked to `agent_runs`.
   - `action_plans`: unified plan produced after Central Manager + OR-Tools verification (`draft`, `pending_approval`, `approved`, `partially_approved`, `rejected`, `executed`).
   - `action_plan_items`: concrete line items (e.g., purchase quantity, unit price, supplier, priority reason, approval status).
   - `approval_events`: immutable audit log of owner decisions (`approved`, `rejected`, actor `user_id`, reason, timestamp).
   - `simulation_runs`: persisted non-mutating Decision Lab scenarios (input overrides + simulated output plan + comparison).

---

## 5. Multi-Agent & Deterministic Workflow (LangGraph)

```text
[1. Load Consistent Business Snapshot (PostgreSQL Read Transaction)]
        │
        ├──────────────────┬──────────────────┐
        ▼                  ▼                  ▼
[2a. Inventory Agent] [2b. Finance Agent] [2c. Demand Agent]   (Concurrent, reducer-safe state)
        │                  │                  │
        └──────────────────┴──────────────────┘
                           │
        ┌──────────────────┴──────────────────┐
        ▼                                     ▼
[3a. Procurement Agent]               [3b. Marketing Agent]    (Consume earlier findings)
        │                                     │
        └──────────────────┬──────────────────┘
                           ▼
[4. Central AI Manager (Synthesize Proposals & Conflicts)]
                           │
                           ▼
[5. Deterministic Rule Engine & OR-Tools Optimizer]            (Hard budget & reserve validation)
                           │
                           ▼
[6. Build Unified ActionPlan + Persist Drafts]
                           │
                           ▼
[7. AdaptionService Explanation Generation]                    (Verified numbers only; graceful fallback)
                           │
                           ▼
[8. Save for Owner Approval] ──► [9. Owner Approves via API] ──► [Controlled Backend Execution]
```

### Reliability Rules for LangGraph

- **State isolation**: Concurrent nodes return disjoint keys or append-only reducers (`Annotated[list, operator.add]`) so parallel updates never clobber sibling results.
- **Bounded execution**: Per-node timeouts and bounded retries; if one analytical agent fails or Adaption API times out, the run transitions to `partial_failure` (or uses deterministic fallback narratives) instead of crashing the whole workflow.
- **No LLM math**: The LLM never computes totals, profit, or optimal quantities. It narrates verified deterministic outputs.

---

## 6. Adaption AI Integration Strategy

`AdaptionService` (`app/agents/llm/adaption_service.py`) wraps the official `adaption` Python SDK (`from adaption import Adaption`, `client.responses.create(...)`) behind a provider protocol (`LLMExplanationProvider`):

- Reads `ADAPTION_API_KEY`, `ADAPTION_MODEL`, and `ADAPTION_TIMEOUT_SECONDS` from environment config.
- Validates structured responses with Pydantic.
- Supports English and Tamil explanations/Copilot answers.
- Falls back cleanly to a deterministic template explainer when `ADAPTION_API_KEY` is unset or the provider is unreachable, so core optimization, sales, finance, and tests remain 100% functional offline.

---

## 7. Security, Auth & Reliability Controls

- **Authentication**: Supabase Auth issues JWTs; FastAPI verifies token signatures/claims and maps `sub` -> `user_id`. Local development/testing can use a dependency override or explicitly flagged dev-auth mode (disabled in production).
- **Authorization**: Every `/shops/{shop_id}/...` endpoint checks `shop_members` membership and role before touching data. Cross-shop access returns `403 Forbidden` or `404 Not Found` consistently without leaking existence.
- **Idempotency**: Write endpoints (`POST /sales`, `POST /stock-movements`, `POST /expenses`, `POST /action-plans/{id}/approve`) accept `Idempotency-Key` and reject/replay duplicates safely.
- **Non-negativity & Concurrency**: Batch stock deductions lock relevant `inventory_batches` rows (`SELECT ... FOR UPDATE`) and enforce `remaining_quantity >= 0` at both service and DB constraint levels.
- **CORS & Secrets**: Explicit `CORS_ORIGINS` list from environment; no secrets logged or returned in API payloads.
