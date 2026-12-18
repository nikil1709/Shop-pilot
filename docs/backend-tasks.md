# ShopPilot AI — Prioritized Backend Task List

Structured into small, independently testable work units suitable for **OxCode Plan & Agent modes**.

## Phase 1: Repository Inspection & Minimal Backend Foundation (Current)
- [x] **T1.1**: Inspect workspace, Python toolchain (`python3.14`, `uv`), and package availability.
- [x] **T1.2**: Document system architecture (`docs/architecture.md`) and shared API/Agent contracts (`docs/api-contract.md`).
- [x] **T1.3**: Scaffold minimal FastAPI app (`backend/app/main.py`, `core/config.py`, `api/v1/health.py`), `pyproject.toml`, and `.env.example`.
- [x] **T1.4**: Implement `/health` and `/api/v1/health` with unit/integration test and Ruff lint verification.

## Phase 2: Database Schema, Migrations & Auth Foundation (Completed)
- [x] **T2.1**: Configure SQLAlchemy 2.0 engine/session & Alembic migrations in `backend/alembic/`.
- [x] **T2.2**: Implement core tenant & catalog ORM models (`shops`, `shop_members`, `products`, `suppliers`, `supplier_prices`) with UUIDs and constraints.
- [x] **T2.3**: Implement inventory, sales, and finance ORM models (`inventory_batches`, `stock_movements`, `sales`, `sale_items`, `expenses`, `budgets`).
- [x] **T2.4**: Implement AI, approval, and simulation ORM models (`agent_runs`, `agent_findings`, `recommendations`, `action_plans`, `action_plan_items`, `approval_events`, `simulation_runs`).
- [x] **T2.5**: Implement Supabase JWT verification + `shop_members` tenant-isolation dependency + cross-shop access tests.

## Phase 3: Inventory & Sales Backend (Completed)
- [x] **T3.1**: Product, supplier, and supplier-price CRUD endpoints + Pydantic validation tests.
- [x] **T3.2**: Batch receipt and stock-movement service (non-negative stock constraints, expiry metadata, idempotency).
- [x] **T3.3**: Transactional FEFO sales creation, COGS & gross profit computation, duplicate request protection, and safe sale reversal.
- [x] **T3.4**: Inventory & expiry-aware query endpoints + daily/monthly sales summary endpoints.

## Phase 4: Finance, Budgets & Dashboard (Completed)
- [x] **T4.1**: Expense recording and budget/cash-reserve configuration endpoints.
- [x] **T4.2**: Finance summary service (strict separation of revenue, COGS, gross profit, operating expenses, net profit, cash reserve, spendable budget, financial warnings).
- [x] **T4.3**: Unified dashboard metrics endpoint.

## Phase 5: Agent Integration Contracts & Snapshot Loader (Completed)
- [x] **T5.1**: Define Pydantic v2 contracts (`BusinessSnapshot`, `AgentFindingContract`, `ProcurementOptimizationResult`, `ActionPlanDraft`, `CopilotResponse`).
- [x] **T5.2**: Implement consistent read-only `SnapshotService` loading shop, batch, sales history, finance, and supplier data.

## Phase 6: Deterministic Analytics & OR-Tools Optimizer (Completed)
- [x] **T6.1**: Implement Pandas/NumPy demand & expiry risk analytics (with explicit no-history forecasting fallback).
- [x] **T6.2**: Implement deterministic Google OR-Tools MILP procurement optimizer (budget cap, reserve preservation, integer pack quantities, MOQ, max stock, infeasibility explanations).
- [x] **T6.3**: Unit tests on demo scenario (Rice, Milk, Biscuits, Cooking oil with ₹5,000 budget & ₹500 reserve).

## Phase 7: LangGraph Multi-Agent Orchestration (Completed)
- [x] **T7.1**: Implement LangGraph state schema with reducer-safe concurrent channels.
- [x] **T7.2**: Implement Inventory, Finance, Demand (parallel), Procurement, Marketing, and Central Manager nodes with timeouts, retries, and partial-failure handling.
- [x] **T7.3**: Wire `POST /analyses` and `GET /analyses/{run_id}` persistence and state transitions.

## Phase 8: Adaption AI Inference & Read-Only Copilot (Completed)
- [x] **T8.1**: Implement `AdaptionService` wrapping `adaption` SDK (`ADAPTION_API_KEY`, model config, timeouts, fallback explainer).
- [x] **T8.2**: Implement read-only tool-based Business Copilot (`POST /copilot/ask`) supporting English & Tamil with verified DB citations.

## Phase 9: Recommendation Approval & Controlled Execution (Completed)
- [x] **T9.1**: Implement `GET /recommendations`, `GET /action-plans/{plan_id}`, `POST .../approve`, and `POST .../reject` with `approval_events` audit trail and idempotency.
- [x] **T9.2**: Ensure unapproved plans never mutate inventory/budgets; approved plans execute via controlled backend services.

## Phase 10: Business Decision Lab (Non-Mutating Simulator) (Completed)
- [x] **T10.1**: Implement `POST /simulations` and `GET /simulations` allowing budget, reserve, priority, supplier price, demand, and discount overrides without mutating live tables.

## Phase 11: Demo Seed & Comprehensive Test Verification (Completed)
- [x] **T11.1**: Implement `backend/scripts/seed_demo.py` with explicit demo kirana shop data (Rice, Milk expiry scenario, Biscuits overstock, Cooking oil, ₹5,000 budget, ₹500 reserve).
- [x] **T11.2**: Complete all required unit & integration tests (Section 12 checklist) and Bruno API collection.

## Phase 12: Deployment & Documentation (Completed)
- [x] **T12.1**: Add `backend/Dockerfile`, root `docker-compose.yml`, migration/seed commands, and deployment readiness checklist in `README.md`.
