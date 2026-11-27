# Safarnama

Discover places in India, plan a trip day by day with the people you travel with, and keep stays, bookings, expenses and documents together.

Flask · SQLAlchemy (SQLite by default) · server-rendered Jinja templates · Razorpay · Google Gemini (AI drafts) · Open-Meteo (weather) · Mapbox via Leaflet (maps).
Design system: [`docs/design.md`](docs/design.md); its implementation is `static/css/app.css` (tokens at the top) and the macros in `templates/_ui.html`.

## Run it

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env   (all settings are optional locally)
python app.py                     # http://127.0.0.1:6001
```

Start-up creates or upgrades the database in `instance/` and, in development, loads sample destinations, places and stays (every sample row is labelled “Sample data” in the UI).

Without e-mail settings, the 6-digit sign-in code is shown on the code screen (development only, controlled by `SHOW_DEV_OTP`).

Useful commands:

```bash
flask --app app init-db               # create/upgrade tables (+ sample data in development)
flask --app app make-admin EMAIL      # give an existing account the administrator role
python -m pytest                      # test suite
python scripts/build_icons.py PATH    # rebuild static/icons.svg from lucide-static/icons
```

## What works, and what needs credentials

| Area | Status |
|---|---|
| Accounts | Sign-up, e-mail code verification and sign-in (codes expire in 10 min, 5 attempts), sign-out, profile and travel preferences, suspended accounts blocked. Sending codes by e-mail needs `MAIL_*`. |
| Discovery | Destinations, destination guides with places, best-time guidance and a 7-day forecast, saved destinations and places. |
| Trip planner | Create (3 steps), edit, delete; day-by-day itinerary with add/edit/remove, drag-and-drop **and** keyboard move buttons, moving between days, times, notes, estimated vs confirmed costs, budget bar. All changes persist. Shortening a trip moves items from removed days to the new last day. |
| Place search + map | Search and filters work on the database. Map view needs `MAPBOX_TOKEN`; without it the page says so and the list still works. |
| Stays and bookings | Filters (destination, type, guests, price, cancellation policy, facility), room quotes with tax, bookings linked to trips, status flow `Pending → Confirmed → Refund requested → Refund processing → Refunded` (or `Cancelled`). Inventory is development sample data until operators or a provider add real listings. |
| Payments and refunds | Razorpay Checkout, server-side order creation, signature verification, verified and idempotent webhooks, refund policy calculation, admin-initiated refunds. **Needs `RAZORPAY_*` keys**; without them bookings stay pending and the page says payment is not set up. |
| AI itinerary drafts | Free-text parsing, guided form, draft review where every item is editable, removable and movable, refine and redraft, accept into a normal trip. **Needs `GEMINI_API_KEY`** (Gemini has a free tier); otherwise an unavailable state is shown. |
| Group trips | Invitations by e-mail or copyable link (pending/accepted/declined), owner/editor/viewer roles enforced on the server, proposals with votes, shared expenses split to the paisa, balances, settle-up plan, recorded repayments (a record only, no money moves). |
| Weather | Open-Meteo forecast (no key). Rain-heavy trip days are flagged; the itinerary is never changed automatically. |
| Packing and documents | Per-trip checklist with categories, progress and editable starter suggestions. Private document vault (PDF/JPG/PNG/WebP, 10 MB, type checked by file content) visible only to the uploader. |
| Operators | Apply → admin approval → create packages (draft → submitted → published / rejected, paused), see bookings on their own packages only. |
| Reviews | Destination reviews by any signed-in user; stay/package reviews only after a paid booking, shown as “Verified booking”. Up to 4 photos, reporting, admin moderation. |
| Admin | Analytics from real data with date ranges, users and operator approvals, package review, bookings and refunds, destinations (including real photos and map coordinates), reviews. |
| Flights | Existing `flight_service.py` adapter. `FLIGHT_PROVIDER=demo` uses fictional sample schedules, labelled as such. Train, bus and cab search have no provider and say so. |

## Data and schema

Money added in this version is stored as integer paise. Schema changes follow the project's original approach in [`safarnama/schema.py`](safarnama/schema.py): create missing tables, add missing columns, then run numbered data migrations once (recorded in `schema_migrations`). An existing database from the earlier version upgrades in place (tested). New tables: trips, trip_members, itinerary_items, proposals, votes, expenses, expense_shares, settlements, packing_items, trip_documents, itinerary_drafts, places, saved_places, stays, room_options, packages, payment_events, review_photos, notifications.

## Security notes

CSRF tokens on every form and AJAX request; role and trip-membership checks on every protected route (non-members get 404); private files served only through authorised routes with `no-store`; uploads validated by content; security headers; open-redirect protection on sign-in; production refuses weak `SECRET_KEY`, on-screen codes or sample data.

## Project layout

```
app.py                     entry point
safarnama/                application package (config, models, schema, security, services/, views/)
templates/                 Jinja templates (_ui.html holds shared UI macros)
static/css/app.css         design tokens and components
static/icons.svg           Lucide icon sprite (ISC licence)
flight_service.py          flight provider adapter
tests/                     pytest suite
```
