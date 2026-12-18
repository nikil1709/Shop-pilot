# ShopPilot AI API contract

Money fields ending in `_paise` are integers. 500000 paise equals INR 5,000. Quantities use whole units, dates use ISO 8601, IDs are strings, and `null` indicates an unknown value.

| Method and path | Request | Response |
| --- | --- | --- |
| `GET /api/health` | | `{ "status": "ok" }` |
| `GET /api/dashboard` | | `revenue_paise`, `gross_profit_paise`, `expenses_paise`, `low_stock_count`, `data_quality` |
| `GET /api/products` | | Array of Product records |
| `POST /api/products` | Product fields | Created Product |
| `PATCH /api/products/{id}` | Changed fields | Updated Product |
| `POST /api/sales` | `product_id`, `quantity` | `sale_id` and updated stock |
| `GET /api/finance/summary` | | `revenue_paise`, `cogs_paise`, `expenses_paise`, `net_profit_paise` |
| `POST /api/decision-lab` | `budget_paise`, `reserve_paise` | Decision with `plan_id` and `status` |
| `POST /api/actions/{id}/approve` | | `{ "status": "approved" }` |
| `POST /api/actions/{id}/reject` | | `{ "status": "rejected" }` |

Use HTTP 422 for invalid input, 404 for missing records, and 409 for stock conflicts. Agree on session and authentication headers, the dashboard's nested `data_quality` fields, and the sales response's updated-stock field before integrating.

## Products and snapshots

A Product contains `id`, `name`, `quantity`, `minimum_stock`, `cost_paise`, `selling_price_paise`, and `expiry_date`. A snapshot contains `products` (Product array), `sales_history` (entries with `product_id`, `date`, and `quantity`), and `expenses_paise`.

The backend builds the snapshot for the active shop or demo session and calls `app.agents.orchestrator.run_decision(snapshot, budget_paise, reserve_paise)`. The frontend sends budget and reserve only.

## Decision response

The agent returns `mode`, `budget_paise`, `reserve_paise`, `purchase_total_paise`, `cash_retained_paise`, `purchases`, `promotions`, `agent_trace`, and `warnings`. The backend adds `plan_id` and `status` when it persists the plan. New plans start as `pending`.

- Each purchase includes `product_id`, `quantity`, `unit_cost_paise`, `total_paise`, and `reason`.
- Each promotion includes `product_id`, `discount_percent`, `sale_price_paise`, `reason`, and `content`.
- Each trace entry has `agent` and `finding` strings. Warnings are strings.

Require `0 <= reserve_paise <= budget_paise`. Spendable cash equals budget minus reserve. Rank eligible products by urgency and estimated demand. Allocate whole units up to the calculated deficits and the spendable budget. The purchase total equals the sum of quantity times unit cost. Retained cash equals budget minus the purchase total.

Use minimum stock thresholds when sales history is unavailable. Skip purchases with unknown or nonpositive costs and report them. A promotion must cover cost and the target margin. Optional LLM explanations and copy leave numerical results intact. Approve and reject update status only. Purchases, payments, and stock updates are outside those actions.

See [examples.json](examples.json) for a fictional example.
