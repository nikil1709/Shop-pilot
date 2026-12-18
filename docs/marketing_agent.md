# Marketing AI Agent

Marketing Studio combines observed campaign performance, budget and inventory checks, strategy simulation, and statistical forecasting. Each decision with a recommended campaign is a version 1.0 handoff to the Final Decision Maker with pending human approval.

## Local demo on Windows

Use Python 3.12 or 3.13 and Node.js 22. Run these commands in PowerShell from the ShopPilot-AI directory. Reuse your existing virtual environment if it has the backend dependencies.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.\backend[dev]'
Set-Location backend
$env:DATABASE_URL = 'sqlite:///./marketing-demo.db'
$env:ENVIRONMENT = 'development'
$env:AUTH_DEV_BYPASS = 'true'
..\.venv\Scripts\python.exe training/marketing/preprocess.py "$env:USERPROFILE\Downloads\indian_retail_marketing_management.zip" ../.venv/marketing-data
$env:MARKETING_RETRIEVAL_TRAIN_JSONL = (Resolve-Path '../.venv/marketing-data/train.jsonl').Path
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m scripts.seed_demo
..\.venv\Scripts\python.exe -m scripts.seed_marketing_demo
..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

In a second terminal, from ShopPilot-AI, run:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open [Marketing Studio](http://localhost:3000/marketing) or [API documentation](http://localhost:8000/docs). Select the seeded shop. Run the default campaign simulation and then set the budget to ₹0 to demonstrate the finance guardrail. Enter `7, 10, 13, 16, 19, 22, 25, 28` in the forecast form for an example time series. Campaigns seeded by the demo script are explicitly fictional. The earlier clearance workflow remains accessible on the same page.

## API and integration

The API uses existing ShopPilot JWT and shop membership checks. In local development only, the seeded identity can send `X-Dev-User-Id: 11111111-1111-4111-8111-111111111111`. All operations except liveness accept either `/api/marketing/ACTION?shop_id=UUID` or `/api/marketing/shops/UUID/ACTION`.

| Method | Action | Input and result |
| --- | --- | --- |
| POST | analyze | Campaign observations to calculated KPIs and findings |
| POST | recommend, optimize-budget, agent-decision | Version 1.0 request to a DecisionPacket with comparable candidates and the selected allocation |
| POST | compare-strategies | The same inputs, ranked as mutually exclusive strategies |
| POST | forecast | Equally spaced historical series to a statistical forecast and validation error |
| POST | evaluate-discount | Product, offer, and baseline to profitability, stock and margin checks |
| POST | ask | Owner question and typed evidence to the applicable analysis tool |
| PUT | campaigns/{campaign_id} | Owner or manager import of validated campaign observations at a shop-scoped UUID |
| GET | campaigns | Up to 100 recently updated observations with metrics |
| GET | metrics | Aggregate metrics, with unknown values reported as null |
| GET | health | Unauthenticated service liveness at /api/marketing/health |

Send integer paise for request prices, expenses and historical financial metrics. The agent packet also accepts exact INR amounts for the finance budget and product prices. Supply whole sellable units. The decision packet's INR fields follow the requested handoff format. Use server-provided identifiers and match the signed-in shop when sending `business_id`.

Finance supplies the earmarked marketing budget and minimum contribution margin. Procurement cash is a separate field in ShopPilot. Inventory supplies available stock, reserves, buffers, cost, and expiry. Pass `use_shop_inventory=true` to a recommendation endpoint to use the verified ShopPilot inventory snapshot. Its adapter excludes batches expiring within the campaign horizon and uses the highest observed eligible batch cost. Customer Behaviour supplies baseline demand, horizon, confidence and any upper demand estimate or aggregate channel preferences. The initiating service supplies candidate scenarios or at least six comparable historical incremental-order observations per candidate. The historical period must match the decision horizon. Comparisons identify whether the order inputs are a simulation or a statistical forecast. The Final Decision Maker consumes the returned packet as an advisory result. Building a packet does not create an approved action or send messages. The existing LangGraph action-plan workflow and the new scenario handoff have separate entry points.

### Calculation conventions

- ROI uses incremental net contribution divided by spend. ROAS uses attributed revenue divided by spend. Supply incremental revenue directly or provide exposed-group revenue and a comparable baseline. Incremental variable cost is required for historical net contribution.
- CTR uses clicks and impressions. Conversion uses orders and clicks. CAC uses new customers, CPA uses acquisitions, and retention uses comparable cohort counts. Zero or unknown denominators produce null.
- Promotions compare the offer against full-price baseline contribution and account for offer redemptions by existing buyers. For combos, `paid_units` counts paid items of a single stocked SKU. `free_units` represents BOGO-style offers, and `reward_cost_paise` represents a per-order loyalty reward.
- The exact allocation maximises conservative contribution across up to 18 indivisible proposals. It enforces shared budget and stock using the optimistic demand scenario and protects baseline demand and reserves. Market response curves, multi-SKU bundles, audience overlap and execution are outside this version.
- Forecasts select moving average, weighted moving average, exponential smoothing, linear or seasonal-naive models with rolling validation. The forecast range uses empirical errors. Enter observed time-series values of the relevant metric and keep the time step fixed. Festival labels provide context. Uplift must come from supplied evidence.

## Dataset and optional model

Preprocessing validates the archive and original splits, excludes conflicting/repeated inputs, holds out entire scenario families, and keeps original validation and test records out of training. The packaged data contained 904 training, 48 validation and 48 test records. The clean splits contain 573, 7 and 8 respectively. The audit found 52 records with duplicate prompts and 13 template signatures shared between at least two original splits. Outputs stay under the ignored local destination. The small holdouts are suitable for smoke tests and require broader evaluation before deployment.

The default demo can run with train-only retrieval. It retrieves relevant synthetic example references and gives general guidance without adopting example figures as business facts. Without a dataset path the service uses deterministic explanations. Optionally set the `MARKETING_MODEL_*` variables in the environment or `.env` to enable qualitative commentary from a local or hosted OpenAI-compatible endpoint. The provider gets category labels and general guidance only. It cannot change financial values, decision status or approval requirements.

Fine-tuning requires a separately downloaded, trusted instruction model with safetensors and a chat template. These scripts use local weights and perform hardware and storage prechecks before fitting. No model was downloaded or trained for this delivery.

```powershell
# From backend with your virtual environment active
python -m pip install -r training/marketing/requirements.txt
python training/marketing/train.py C:/models/base ../.venv/marketing-data ../.venv/marketing-model
python training/marketing/evaluate.py C:/models/base ../.venv/marketing-data/test.jsonl --adapter ../.venv/marketing-model/adapter
python training/marketing/inference.py C:/models/base path/to/chat-messages.json --adapter ../.venv/marketing-model/adapter
python -m pytest
```

Evaluation reports structured validity, numerical agreement, missing-information handling, checkable budget and inventory compliance, and recipient/category/approval agreement. Keyword overlap, unsupported numerical keys and uncertainty mentions are proxies. Independent, hand-authored business checks in `backend/tests/test_agents_marketing.py` verify arithmetic, forecasting, constraints, inference-provider wiring, retrieval, and authenticated API behavior.

## Deployment

Use the existing PostgreSQL and Supabase configuration and run `alembic upgrade head` at deployment. Set `ENVIRONMENT=production`, configure JWT verification and use `AUTH_DEV_BYPASS=false`. Deploy the backend with the existing Dockerfile or run Uvicorn from backend. Use `npm run build` and `npm start` for the Next.js frontend. Set `BACKEND_INTERNAL_URL` to the deployed backend address when Next.js proxies API calls. Configure a read-only mount and a container-visible path if you enable retrieval inside Docker. Run both automated tests and authenticated endpoint smoke checks using your deployment's settings before serving actual campaigns.
