# ShopPilot AI — Multi-Agent AI Workforce for Local Shops

> **"Small Shop. Smart Workforce. Better Decisions."**

ShopPilot AI is a multi-tenant business intelligence and decision-support platform for small Indian retailers (kirana stores, grocery shops, stationery stores, and clothing shops). It combines transactional batch/expiry inventory & sales accounting, deterministic Google OR-Tools budget optimization, LangGraph multi-agent reasoning, and optional Adaption AI narration behind strict owner approval gates.

---

## Live customer, finance and inventory reviews

Follow [the Qwen setup guide](docs/live-ai.md) to run all three trained agents with
Copilot and action plans. The Windows template is [.env.demo.example](.env.demo.example).
Enter credentials only in your private copy.

## Architecture & Contracts

- [System Architecture](docs/architecture.md)
- [Shared API & Agent Contracts (`/api/v1`)](docs/api-contract.md)
- [Backend Task Breakdown](docs/backend-tasks.md)
- [Bruno API Collection](bruno/)

---

## Project Layout

```text
ShopPilot/
├── backend/                  # FastAPI + SQLAlchemy 2.0 + Alembic + LangGraph + OR-Tools + Adaption SDK
│   ├── app/
│   │   ├── api/v1/           # Versioned HTTP routers (/health, /shops, /products, /inventory, /sales, /finance, /analyses, /action-plans, /simulations, /copilot)
│   │   ├── agents/           # LangGraph DAG, 6 analytical agents, bounded retries/timeouts, fallback provider
│   │   ├── core/             # Config, logging, SQLAlchemy engine/session, Supabase JWT & shop isolation
│   │   ├── models/           # All 18 UUID-keyed, shop-scoped SQLAlchemy models
│   │   ├── repositories/     # Shop-scoped DB queries & row locks
│   │   ├── schemas/          # Pydantic v2 HTTP & agent I/O contracts
│   │   └── services/         # FEFO sales, finance separation, snapshot, analytics, OR-Tools, approvals, Decision Lab, Adaption, Copilot
│   ├── alembic/              # Database migrations
│   ├── scripts/              # Demo kirana seed script & optional Supabase RLS policies
│   ├── tests/                # Unit & integration test suite
│   ├── pyproject.toml
│   └── Dockerfile
├── bruno/                    # Bruno API request collection
├── docs/                     # Architecture, API contracts, and task checklist
├── .env.example              # Environment variable template
└── docker-compose.yml        # PostgreSQL + Backend service orchestration
```

---

## Environment Variables

Copy `.env.example` to `.env` and configure values as needed (never commit `.env`):

| Variable | Purpose |
|---|---|
| `ENVIRONMENT` | `development`, `test`, or `production` (`AUTH_DEV_BYPASS` is rejected in `production`) |
| `CORS_ORIGINS` | Comma-separated allowed frontend URLs (must be set to your production frontend origin when deployed) |
| `DATABASE_URL` | PostgreSQL / Supabase connection string (`postgresql+psycopg://...`) |
| `SUPABASE_URL` | Supabase project URL (used for JWKS verification if asymmetric JWTs are enabled) |
| `SUPABASE_ANON_KEY` | Supabase anon key |
| `SUPABASE_JWT_SECRET` | Supabase JWT secret for verifying `Authorization: Bearer <token>` |
| `SUPABASE_JWT_AUDIENCE` | Expected JWT `aud` claim (default `authenticated`) |
| `AUTH_DEV_BYPASS` | `false` by default; enables `X-Dev-User-Id` only in non-production environments |
| `ADAPTION_API_KEY` | Optional Adaption AI API key (blank uses deterministic offline narration & Copilot fallback) |
| `ADAPTION_MODEL` | Adaption model identifier (default `qwen3.5-397b`) |
| `ADAPTION_TIMEOUT_SECONDS` | Adaption request timeout in seconds (default `20`) |
| `AGENT_TIMEOUT_SECONDS` | Per-agent execution timeout in LangGraph (default `15`) |
| `AGENT_MAX_RETRIES` | Bounded retries per LangGraph agent node (default `2`) |

---

## Local Backend Setup

From `backend/`:

```powershell
# 1. Create virtual environment and install dependencies
uv venv .venv --python 3.14
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"

# 2. Apply database migrations (requires DATABASE_URL in .env)
.\.venv\Scripts\alembic.exe upgrade head

# 3. Seed the Section 11 demo kirana shop (Rice, Milk expiry, Biscuits overstock, Cooking oil, ₹5,000 budget, ₹500 reserve)
.\.venv\Scripts\python.exe -m scripts.seed_demo

# 4. Run the FastAPI server
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs are available at `/docs` and `/api/v1/openapi.json`.
Health checks are exposed at `GET /health` and `GET /api/v1/health`.

---

## Quality Checks & Tests

Run from `backend/`:

```powershell
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\ruff.exe format --check app tests
.\.venv\Scripts\pytest.exe -v
```

---

## Docker Compose (Separate Backend + Database Services)

```powershell
docker compose up --build
```

The backend container automatically runs `alembic upgrade head` on startup and binds `0.0.0.0:${PORT:-8000}`. Deploy the Next.js frontend as a separate service pointing `NEXT_PUBLIC_API_BASE_URL` to your deployed backend URL and adding the frontend origin to `CORS_ORIGINS`.

---

## Deployment Readiness Checklist

- [ ] Set `ENVIRONMENT=production` and `AUTH_DEV_BYPASS=false`.
- [ ] Configure `DATABASE_URL` to your managed PostgreSQL / Supabase instance and run `alembic upgrade head`.
- [ ] (Supabase) Apply `backend/scripts/supabase_rls.sql` after migrations to enable PostgreSQL Row-Level Security.
- [ ] Set `SUPABASE_JWT_SECRET` (and `SUPABASE_URL` if using asymmetric JWKS) from your Supabase project settings.
- [ ] Set `CORS_ORIGINS` strictly to your deployed frontend origin(s) — never `*` in production.
- [ ] Optionally set `ADAPTION_API_KEY` and `ADAPTION_MODEL` for Adaption AI narration & Copilot responses.
- [ ] Verify `/health` returns `200 OK` with `"database": "configured"`.
- [ ] Never expose backend secrets or `ADAPTION_API_KEY` in frontend environment variables.

## Marketing Agent

See [the Marketing Agent guide](docs/marketing_agent.md) for the local demo, versioned API, dataset audit, and optional model training.

## Security settings

Production requires real Supabase JWT settings and rejects development authentication, debug logging, and SQL echo. API documentation is available in development. Use exact origins in `CORS_ORIGINS`, such as `https://shop.example`, when accessing the API from another origin.

`WRITE_REQUESTS_PER_MINUTE` defaults to 120 authenticated submissions per user per backend worker. A limited request receives HTTP 429 with `Retry-After`. Use a shared ingress limiter for a deployment-wide limit across multiple workers or to throttle unauthenticated traffic.
