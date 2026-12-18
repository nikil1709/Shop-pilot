# Hosted ShopPilot

The Next.js frontend calls the FastAPI backend. FastAPI verifies Supabase access tokens and uses PostgreSQL for shop data. Browser requests do not need direct access to the shop database.

On Vercel, public workspace links open the fictional demo by default. The demo runs in the browser and stores changes in the current browser session. To enable the hosted workspace once the backend and database are ready, set `SHOPPILOT_LIVE_WORKSPACE=true` on the frontend and redeploy.

## Supabase

Create or select a Supabase project. Enable email authentication and keep email confirmation enabled. Set the Site URL to the frontend domain and allow its `/settings` URL for email confirmation redirects. Disable the Supabase Data API if this project is dedicated to ShopPilot, or keep ShopPilot's tables out of its exposed schemas.

Connect the Supabase Marketplace resource to the backend project only. Its server-side `POSTGRES_URL` is accepted automatically. If configuring a connection manually, use `DATABASE_URL` with the Supabase pooler connection string, a URL-encoded password, and `sslmode=require`. From `backend`, run `alembic upgrade head` once against the target database before serving traffic. The PostgreSQL migrations enable row-level security on ShopPilot tables so browser clients use FastAPI for shop operations. Register your real shop after signing in.

## Backend project

Import this repository as a separate Vercel FastAPI project with root directory `backend`. The entry point is `server.py`. Set these server-side environment variables in Production.

| Setting | Value |
| --- | --- |
| `DATABASE_URL` | Supabase pooler connection with TLS |
| `SUPABASE_URL` | HTTPS Supabase project origin |
| `ENVIRONMENT` | `production` |
| `AUTH_DEV_BYPASS` | `false` |
| `SUPABASE_JWT_AUDIENCE` | `authenticated` |
| `SHOPPILOT_MIGRATE_ON_BUILD` | `true` to apply Alembic migrations in production builds |

Use Supabase asymmetric JWT signing so FastAPI can verify tokens using the project's JWKS endpoint. A legacy HS256 project also needs its JWT signing secret in backend-only `SUPABASE_JWT_SECRET`. Optional model keys belong in the backend environment after rotation if previously exposed.

## Existing frontend project

In the existing `shoppilot-ai-main` project, set these variables for Production and redeploy the `frontend` root.

| Setting | Value |
| --- | --- |
| `BACKEND_INTERNAL_URL` | HTTPS origin of the deployed FastAPI project |
| `NEXT_PUBLIC_SUPABASE_URL` | HTTPS Supabase project origin |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Supabase publishable key |

Open `/settings` to create or sign into an account and register a shop. Confirm that `/api/marketing/health` returns `200`, that an anonymous `/api/v1/shops` request returns `401`, and that a signed-in user can create and retrieve their own shop after a reload. A second account should see its own shops only.
