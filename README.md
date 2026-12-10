# STARLY — Telegram Stars & Gifts Marketplace

Status: **Stages 1-4, 5A and the admin dashboard complete.** The platform is NOT yet automated end to end: no real supplier, Payme or Click is connected (see "Integrations still required"). Until then Stars/Gift/Premium orders wait in Manual Processing and deposits are approved by an admin.

## Stages
1. Scaffold, config, deps, Docker  (done)
2. Auth, wallet ledger, cards, deposits, settings API (done; admin UI pending)
3. Bot + Web App wired to the API (done: top-up flow end to end; product sections are placeholders)
4. Stars / Gifts / Premium flows, orders, SupplierService (done; no real supplier is connected)
5. Leaderboard, channel announcements, notifications, support
6. Tests and bug fixing
7. Windows 11 + VPS/HTTPS deployment guide

## Run (dev, SQLite)
```powershell
cd backend
python -m venv venv; .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DJANGO_DEBUG="1"
python manage.py check
python manage.py runserver
```

## Design rules (enforced from Stage 2)
- Money = integer UZS only. Immutable ledger, atomic + row-locked balance changes.
- Orders are Completed only after verified supplier confirmation; otherwise Manual Processing.
- No Telegram sessions/passwords/login codes. initData validated server-side.

## Tests
```powershell
cd backend
pip install -r requirements.txt
python -m pytest
```
Uses SQLite in memory (`config.settings_test`). Concurrency (row locks) is NOT exercised there; see Stage 6 Postgres test.

## Run locally (Stage 3)
Three terminals, from the project root, with `.env` filled (copy `.env.example`; `BOT_API_SECRET` must match for backend and bot):
```powershell
# 1) backend  (DJANGO_DEBUG=1 for local dev)
cd backend; $env:DJANGO_DEBUG="1"; python manage.py migrate; python manage.py runserver
# 2) bot      (python-dotenv reads .env from the project root)
pip install -r bot/requirements.txt; python -m bot.main
# 3) Mini App (must be served over HTTPS for Telegram, e.g. a tunnel to localhost:3000)
cd frontend; npm install; npm run dev
```
The Mini App only works inside Telegram (it authenticates with signed `initData`; there is no fake login).
Set the Web App URL in BotFather (`/setmenubutton` or `/newapp`) and `WEBAPP_URL` in `.env`.
Create the first card in the Mini App: Profil → Admin panel → Kartalar (visible only to the Telegram account whose ID is `ADMIN_TELEGRAM_ID`).

## Not yet verified
- Bot handlers were not run against real Telegram (no bot token available). Pure logic, API client and keyboards are unit-tested, and the bot-to-backend contract was exercised live against a running Django server.
- Mini App compiles and builds (`next build`); it has not been tested inside the Telegram client.
- Admin approval from the bot notifies the user; approvals made elsewhere (API/Django admin) do not notify until the Stage 5 notification service.

## Stage 4: orders, supplier, notifications
- **Order engine** (`apps/orders/services.py`): debit == reservation, atomic with order creation; idempotency key per user; refund exactly once; `COMPLETED` only after a supplier reports `delivered` with its own `order_id`, or an admin confirms a manual fulfilment with a reference.
- **No supplier configured => Manual Processing.** Admin sees `manual_processing` orders at `GET /api/admin/orders/?status=manual_processing`, then `POST .../complete/ {reference}`, `.../fail/ {reason}` (refunds) or `.../requeue/`. Admins cannot complete/fail an order that is still `processing` (a supplier call may be in flight).
- **Supplier**: `apps/suppliers/registry.py` maps a supplier `kind` to a real adapter. None exist yet. Ambiguous attempts (timeout) are checked before re-submitting.
- **Premium** is an order (`POST /api/premium/orders/ {months}`): it charges the wallet, goes through the same supplier/refund engine, and without a supplier waits in Manual Processing.
- **Notifications** use an outbox table with retry/backoff, so a Telegram outage never loses or blocks business logic.
- **Celery**: run `celery -A config worker -l info` and `celery -A config beat -l info` (the sweeper re-drives stuck orders every minute). Without a worker, orders simply wait in `processing`.
- **Recipient check**: the Bot API cannot look up ordinary users by @username, so most recipients show as *unverified* and the customer must tick a confirmation. No profile photo is shown.

## Stage 5A: foundations
- No self-invented supplier protocol remains. `SupplierService` (abstract) has `submit`, `check`, optional `parse_callback` (verify a webhook signature, else raise `SupplierAuthError`) and `get_balance`.
- Supplier webhooks: `POST /api/suppliers/<slug>/callback/`. Verified by the adapter, idempotent, can never change a final order; a "delivered" report for an order parked in Manual Processing alerts the admin instead of refunding.
- Low supplier balance alert (setting `supplier_low_balance`, checked every 15 min by beat).
- Prices live only in the database: seeded once by migration `dashboard.0003_seed_settings`, editable afterwards; a missing price is a clear error, never a code default. The 1-month Premium price is intentionally unseeded.
- Logs redact bot tokens, card numbers and bearer tokens. `docker-compose.yml` now has a `beat` service.
- **PostgreSQL**: run the whole suite on it with `TEST_DATABASE_URL=postgres://user:pass@host/db python -m pytest` (needs `psycopg`). Doing so exposed a bug SQLite could not: `select_for_update` + `select_related` on a nullable FK crashes on PostgreSQL; fixed with `of=("self",)`.

## Admin dashboard
Lives inside the Mini App at `/admin` (Profil → «Admin panel»), authenticated by the same signed Telegram `initData`: no separate password or login page. The UI hides sections, but every endpoint enforces the role itself.

| Role | Can do |
|---|---|
| Staff (moderator) | Statistics, users (read), deposits (view receipt, approve, reject), orders (complete manual, refund, requeue) |
| Superadmin (`ADMIN_TELEGRAM_ID`) | All of the above + prices/limits, Stars packages, gift catalog, cards, suppliers, block/unblock, grant/revoke staff, balance adjustments, audit log |

New endpoints: `GET /api/admin/stats/?days=N`, `GET /api/admin/users/?q=&role=`, `GET /api/admin/users/<id>/`,
`POST /api/admin/users/<id>/block/ {blocked}`, `.../staff/ {is_staff}`, `.../adjust/ {amount, reason, idempotency_key}`,
`GET|POST /api/admin/suppliers/`, `PATCH /api/admin/suppliers/<id>/`, `GET /api/admin/suppliers/<id>/balance/`, `GET /api/admin/audit-log/?action=`.
Admin order/deposit lists are now paginated (`{count, results}`, `limit`/`offset`) and filterable (`status`, `kind`, `q`, `user`).

- Balance adjustments are ledger entries of type `adjustment` (atomic, idempotent, never below zero) and are audited.
- Supplier rows can only use `manual` or a kind with a real adapter registered in `apps/suppliers/registry.py`; a fake kind is refused (400).
- Neither the superadmin nor oneself can be blocked or demoted from the API.
- "Savdo" (sales) is what customers paid for completed orders. It is not profit: supplier cost is not recorded yet.

Fixed while testing live: Next.js stripped the trailing slash from `/api/.../` (308) so in dev every Mini App call through the proxy failed (`next.config.mjs`);
and with Redis down, enqueueing a notification blocked a request ~30 s on Celery result-backend retries (now: no result backend, publish fails fast, sweepers re-drive).

## Integrations still required (nothing below is simulated)
| Need | What I need from you |
|---|---|
| Stars delivery | A supplier name, its API documentation, sandbox and credentials. No Bot API method buys Stars for another user. |
| Gifts / Premium | Either a supplier (as above), or approval to use Telegram's `sendGift` / `giftPremiumSubscription`, paid from the bot's own Stars balance and addressed by numeric `user_id` (not `@username`). Exact `giftPremiumSubscription` parameters still to be verified against the official docs. |
| Click | Merchant onboarding: `service_id`, `merchant_id`, secret key, public HTTPS callback URL (Prepare/Complete, MD5 `sign_string`). |
| Payme | Merchant ID + key, official Payme docs (my notes came from a third-party SDK guide), public HTTPS endpoint. |
| Domain / HTTPS / VPS | Required by Click, Payme and Telegram Mini Apps. |

## Not verified yet
- Real Telegram (bot handlers, Mini App inside Telegram, outbox delivery), Celery workers and Redis in operation, the Docker images, and any real supplier or payment provider.
- Not built: leaderboard, channel announcements, support tickets, admin dashboard UI, referrals/discounts, card-number encryption, login protection.
