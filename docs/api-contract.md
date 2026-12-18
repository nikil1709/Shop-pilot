# ShopPilot AI — Shared API & Agent Contracts (`/api/v1`)

This document defines the shared integration boundary between **Backend**, **Frontend**, and **AI** teammates.

- **Base URL**: `/api/v1` (except root liveness `/health`)
- **Content-Type**: `application/json`
- **Monetary format**: Decimal strings or numbers serialized consistently to 2 decimal places (`"1250.00"`), currency `INR`.
- **Timestamps**: ISO-8601 UTC (`2026-12-12T14:22:00Z`).
- **Authentication**: `Authorization: Bearer <supabase_access_token>` on all `/api/v1/*` business routes.
- **Idempotency**: `Idempotency-Key: <unique-client-uuid>` supported on mutating `POST` routes (`sales`, `stock-movements`, `expenses`, `approve`).

---

## 1. Standard Error & Pagination Envelopes

### Error Response
```json
{
  "code": "INSUFFICIENT_STOCK",
  "detail": "Requested 10 units of Milk, but only 3 units remain across active batches.",
  "meta": {
    "product_id": "uuid",
    "available_quantity": 3,
    "requested_quantity": 10
  }
}
```

Standard HTTP codes:
- `200 OK` / `201 Created` / `202 Accepted`
- `400 Bad Request` / `422 Unprocessable Entity` (validation or domain invariant violation)
- `401 Unauthorized` (missing/invalid token)
- `403 Forbidden` (not a member of `shop_id` or insufficient role)
- `404 Not Found` (resource does not exist in `shop_id`)
- `409 Conflict` (idempotency mismatch, already reversed, or already approved/rejected)

### Paginated List Response
```json
{
  "items": [],
  "total": 42,
  "limit": 20,
  "offset": 0
}
```

---

## 2. Health & System

### `GET /health` and `GET /api/v1/health` (Implemented in Phase 1)
Unauthenticated liveness/readiness endpoint for Docker, deployment probes, and teammates.

Response `200 OK`:
```json
{
  "status": "ok",
  "service": "shoppilot-backend",
  "version": "0.1.0",
  "environment": "development",
  "checks": {
    "api": "up",
    "database": "not_configured",
    "adaption_ai": "not_configured"
  },
  "timestamp": "2026-12-12T14:22:00Z"
}
```

---

## 3. Shops & Members (Phase 2+)

| Method | Path | Purpose | Status |
|---|---|---|---|
| `POST` | `/api/v1/shops` | Register a new shop and assign current user as `owner` | `201` |
| `GET` | `/api/v1/shops` | List shops the authenticated user belongs to | `200` |
| `GET` | `/api/v1/shops/{shop_id}` | Get shop profile | `200` |
| `PATCH` | `/api/v1/shops/{shop_id}` | Update shop profile (`owner`/`manager`) | `200` |

---

## 4. Products, Suppliers & Inventory (Phase 3)

| Method | Path | Purpose | Status |
|---|---|---|---|
| `POST` | `/api/v1/shops/{shop_id}/products` | Create product with selling price, reorder threshold, target stock | `201` |
| `GET` | `/api/v1/shops/{shop_id}/products` | List/filter products with aggregated current stock | `200` |
| `GET` | `/api/v1/shops/{shop_id}/products/{product_id}` | Get product details + active batches | `200` |
| `PATCH` | `/api/v1/shops/{shop_id}/products/{product_id}` | Update product metadata/thresholds/prices | `200` |
| `DELETE` | `/api/v1/shops/{shop_id}/products/{product_id}` | Soft-deactivate product | `200` |
| `POST` | `/api/v1/shops/{shop_id}/suppliers` | Create supplier | `201` |
| `GET` | `/api/v1/shops/{shop_id}/suppliers` | List suppliers | `200` |
| `PUT` | `/api/v1/shops/{shop_id}/supplier-prices` | Upsert `(product_id, supplier_id)` unit cost, MOQ, pack size, max stock | `200` |
| `GET` | `/api/v1/shops/{shop_id}/inventory` | Current stock view per product + near-expiry batches (`expiring_within_days`) | `200` |
| `POST` | `/api/v1/shops/{shop_id}/inventory/batches` | Receive stock batch (creates `inventory_batches` + `purchase_in` movement) | `201` |
| `POST` | `/api/v1/shops/{shop_id}/stock-movements` | Record adjustment/wastage/receipt movement (non-negative stock enforced) | `201` |
| `GET` | `/api/v1/shops/{shop_id}/stock-movements` | Query movement ledger | `200` |

---

## 5. Sales Management (Phase 3)

| Method | Path | Purpose | Status |
|---|---|---|---|
| `POST` | `/api/v1/shops/{shop_id}/sales` | Create sale; FEFO batch stock deduction + gross profit calculation; requires/supports `Idempotency-Key` | `201` |
| `GET` | `/api/v1/shops/{shop_id}/sales` | List sales with date filters | `200` |
| `GET` | `/api/v1/shops/{shop_id}/sales/{sale_id}` | Get sale with line items and batch cost breakdown | `200` |
| `POST` | `/api/v1/shops/{shop_id}/sales/{sale_id}/reverse` | Safely reverse completed sale and restore batch stock | `200` |
| `GET` | `/api/v1/shops/{shop_id}/sales/summary` | Daily and monthly sales, COGS, and gross profit summary | `200` |

### `POST /api/v1/shops/{shop_id}/sales` Request Example
```json
{
  "items": [
    { "product_id": "uuid", "quantity": 2 }
  ],
  "payment_method": "cash",
  "notes": "Morning counter sale"
}
```

---

## 6. Finance, Budgets & Dashboard (Phase 4)

| Method | Path | Purpose | Status |
|---|---|---|---|
| `POST` | `/api/v1/shops/{shop_id}/expenses` | Record operating expense | `201` |
| `GET` | `/api/v1/shops/{shop_id}/expenses` | List expenses | `200` |
| `PUT` | `/api/v1/shops/{shop_id}/budget` | Configure procurement budget and minimum cash reserve | `200` |
| `GET` | `/api/v1/shops/{shop_id}/finance/summary` | Revenue, COGS, gross profit, expenses, estimated net profit, cash reserve, spendable budget, warnings | `200` |
| `GET` | `/api/v1/shops/{shop_id}/dashboard` | Unified KPIs, low-stock alerts, near-expiry alerts, recent sales, active recommendations | `200` |

### `GET /api/v1/shops/{shop_id}/finance/summary` Response Shape
```json
{
  "period_start": "2026-12-01",
  "period_end": "2026-12-12",
  "revenue": "18450.00",
  "cogs": "13200.00",
  "gross_profit": "5250.00",
  "operating_expenses": "1800.00",
  "estimated_net_profit": "3450.00",
  "total_budget": "5000.00",
  "minimum_cash_reserve": "500.00",
  "spendable_procurement_budget": "4500.00",
  "allocated_budget": "0.00",
  "warnings": [
    "Milk batch #B-102 (3 units) expires within 2 days."
  ]
}
```

---

## 7. Multi-Agent Analysis, Recommendations & Approvals (Phases 5–9)

| Method | Path | Purpose | Status |
|---|---|---|---|
| `POST` | `/api/v1/shops/{shop_id}/analyses` | Start LangGraph multi-agent analysis run on consistent snapshot | `202` |
| `GET` | `/api/v1/shops/{shop_id}/analyses/{run_id}` | Poll/fetch run status, per-agent findings, optimizer output, and generated `ActionPlan` | `200` |
| `GET` | `/api/v1/shops/{shop_id}/recommendations` | List explainable recommendations (agent, action, rationale, evidence, uncertainty, approval_required) | `200` |
| `GET` | `/api/v1/shops/{shop_id}/action-plans/{plan_id}` | Get full action plan and line items | `200` |
| `POST` | `/api/v1/shops/{shop_id}/action-plans/{plan_id}/approve` | Approve entire plan or selected item IDs; executes controlled backend operations | `200` |
| `POST` | `/api/v1/shops/{shop_id}/action-plans/{plan_id}/reject` | Reject plan with owner reason (audit logged) | `200` |

---

## 8. Business Decision Lab & Copilot (Phases 8 & 10)

| Method | Path | Purpose | Status |
|---|---|---|---|
| `POST` | `/api/v1/shops/{shop_id}/simulations` | Non-mutating what-if simulation (budget, reserve, priority overrides, supplier price overrides, demand multiplier, discount %) | `200` |
| `GET` | `/api/v1/shops/{shop_id}/simulations` | List saved simulation runs | `200` |
| `POST` | `/api/v1/shops/{shop_id}/copilot/ask` | Read-only business Q&A in English or Tamil (`language`: `"en"` \| `"ta"` \| `"auto"`) | `200` |

---

## 9. AI Teammate Integration Contracts (Python / Pydantic)

All agent nodes exchange strongly typed Pydantic v2 models defined in `backend/app/schemas/agents.py`:

1. **`BusinessSnapshot`**: Immutable read-only snapshot loaded from PostgreSQL (`shop`, `products`, `batches`, `sales_history_summary`, `finance_summary`, `supplier_options`).
2. **`AgentFindingContract`**:
   - `agent_name`: `"inventory" | "finance" | "demand" | "marketing" | "procurement" | "central_manager"`
   - `status`: `"ok" | "partial" | "failed"`
   - `summary`: concise business summary (no private chain-of-thought)
   - `signals`: structured list of typed observations
   - `evidence`: database record IDs and exact observed values
   - `confidence`: float `[0.0, 1.0]`
   - `uncertainty_notes`: list of strings
   - `missing_data`: list of missing inputs (e.g., `"insufficient_sales_history_for_rice"`)
3. **`ProcurementOptimizationRequest` & `ProcurementOptimizationResult`**:
   - Input: `spendable_budget`, `minimum_cash_reserve`, `items` (shortage, demand priority, unit cost, MOQ, pack size, max stock).
   - Output: `feasible`, `recommended_items` (integer quantities, line costs), `total_spend`, `remaining_cash`, `unresolved_shortages`, `prioritization_reasons`, `infeasibility_reason`.
4. **`CopilotResponse`**:
   - `answer`: concise English or Tamil answer
   - `language`: `"en" | "ta"`
   - `facts_used`: verified database facts/figures referenced
   - `uncertainty_notes`: missing data or caveats
   - `read_only`: `true`
