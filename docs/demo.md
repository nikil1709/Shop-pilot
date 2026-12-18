# ShopPilot AI frontend

Run `npm ci` and `npm run dev` from `frontend/`, then open the URL Vite prints. The default is a self-contained fictional workspace. Data changes are session-local and reset on the next day or when the browser session ends. It works without backend credentials.

## Connect the FastAPI backend

Use the backend implementation on `feat/backend`. In local development, start FastAPI on port 8000 with a disposable SQLite database. Use the backend’s Alembic migration and `python -m scripts.seed_demo` from `backend/`. Enable its development identity only for local testing.

Copy `frontend/.env.example` to `frontend/.env.local` and enable the local API base, proxy target, and seed identity entries. Restart Vite. The top bar shows **Live mode** and the workspace picker uses the memberships returned by `/api/v1/shops`. The dev identity is stripped from production builds.

For a deployed backend, configure `VITE_API_BASE_URL` with its full HTTPS URL through `/api/v1`, plus the Supabase project URL and public publishable key. Build with `npm run build` and serve `frontend/dist` using your static host. Add the frontend origin to the backend’s CORS configuration. Backend database credentials and authorization secrets belong in the backend environment. The hash routes work under a static host’s subpath without rewrite rules.

## Demo sequence

1. Open Overview and identify a low-stock product.
2. In Inventory, find the product by SKU. Record a small sale from Sales and return to Inventory to see sellable stock decrease.
3. In Decision Lab, run a ₹5,000 budget with a ₹500 reserve. Lower the budget and compare the purchase quantities, retained cash, and stockout risks.
4. Open Action plans and run the shop analysis using the saved shop budget. Review agent findings, conflicts, data warnings, and any margin-checked promotion.
5. Review the confirmation before approval. In the fictional demo it records status for the session. In the API-connected shop, the existing backend executes eligible purchase lines and updates stock and budget records. Use a disposable seeded shop to demonstrate the live approval flow.

Run `npm test` and `npm run build` from `frontend/` before reviewing or releasing the frontend.
