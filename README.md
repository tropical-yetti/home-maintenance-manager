# Gerenciamento de Manutenção Residencial

## App (skeleton)

A minimal full-stack app for tracking assets (appliances, vehicles, and
other property), their recurring maintenance plans, supplies, maintenance
forecasts, and the work orders (scheduled or not) performed on them.

- `backend/` — FastAPI + SQLAlchemy + SQLite
- `frontend/` — Vue 3 (Vite)

See [`DECISIONS.md`](DECISIONS.md) for the reasoning behind the project's
architectural choices, and [`PLAN.md`](PLAN.md) for the in-progress roadmap
evolving this into a lightweight domestic CMMS/EAM (work orders, cost/budget
forecasting).

### Backend

Dependencies are managed with [uv](https://docs.astral.sh/uv/).

```bash
cd backend
uv sync                       # installs deps into backend/.venv (incl. dev deps)
uv run alembic upgrade head   # create/update the SQLite schema
uv run uvicorn app.main:app --reload --port 8000
uv run pytest                 # run the test suite
```

API docs: http://localhost:8000/docs. Override `DATABASE_URL` and
`CORS_ORIGINS` env vars as needed (see `docker-compose.yml` for examples).
CORS also allows any `localhost`/private-LAN origin (192.168.x.x, 10.x.x.x,
172.16-31.x.x) on any port out of the box — see "Accessing from other
devices" below.

Schema changes are managed with [Alembic](https://alembic.sqlalchemy.org/)
(`backend/alembic/`), not auto-created by the app. After changing a model in
`app/models.py`:

```bash
uv run alembic revision --autogenerate -m "describe the change"
uv run alembic upgrade head
```

Always read the generated migration before applying it — autogenerate is a
starting point, not a guarantee (it won't detect things like column renames
or data migrations on its own). The test suite creates its schema directly
from the models (see `tests/conftest.py`), independent of the migration
chain, so it stays fast.

`GET /api/budget/summary` (`PLAN.md` §4.2.A) returns the recommended
monthly contribution — replacement reserve (`capex_mensal`), preventive
maintenance (`opex_prev`), and a corrective-repair buffer (`buffer_opex`,
1/12 of the last 12 months' corrective costs) — broken down by asset
category. Active assets/plans lacking the data needed for an estimate
(no `useful_life_months`/value, or no `estimated_cost`/preventive history)
are excluded from the sum and named in `assets_without_estimate` /
`plans_without_estimate` instead of silently counting as zero. No frontend
yet — see `DECISIONS.md`.

`GET /api/budget/forecast?months=12` (`PLAN.md` §4.2.B) complements the
summary's smoothed monthly average with a month-by-month projection: for
each active, time-cadenced `MaintenancePlan`, it walks forward from its
`next_due_at` and places one entry per occurrence in the month it falls due
(recurring at `interval_months` until the window ends), so a month with a
pile-up of due dates is visible instead of averaged away. `months` defaults
to 12 (1-60 allowed). An already-overdue plan gets a single catch-up entry
in the current month, not one per missed interval — performing it once
resets its cycle regardless of how overdue it was. Meter-only plans and
plans never performed (no `next_due_at` yet) are excluded, same as the
summary's `opex_prev`.

`GET /api/budget/history?from=YYYY-MM-DD&to=YYYY-MM-DD` (`PLAN.md` §4.2)
compares Realizado vs. Estimado by category over an arbitrary past period:
`realized` sums every `WorkOrder.cost` in the range across *all* assets
(including retired ones — the spend already happened), while `estimated`
scales *today's* recommended monthly rate (same formula as the summary) by
the period's length in average-length months, since there's no historical
snapshot of past asset/plan configuration to compute against. `variance`
is `realized - estimated` per category and overall. Returns 400 if `to` is
before `from`.

Each `Asset` also exposes four computed financial indicators (`PLAN.md`
§4.3): `monthly_capex_provision` (the same replacement-reserve amount the
budget summary sums), `tco` (purchase value + all its own work orders'
costs), `pct_life_used` (% of `useful_life_months` elapsed since
`purchase_date`, can exceed 100), and `fatigue_index` (its own corrective
costs in the last 12 months over its replacement/purchase value).
`replacement_alert` is `"warning"` or `"critical"` when the asset looks
due for replacement — shown as a badge on the Assets page's cards and on
the Asset Almanac page.

The **Assets** page (`/assets`, `PLAN.md` §6, Fase 5) lists assets as a
card grid (replacing the previous plain table), with category filter
chips, a free-text search (name/brand/model/location), and a sort control
(name / category / replacement value / warranty expiry / % life used)
with its own ascending/descending toggle — all client-side over the same
`GET /api/assets` response, no new endpoint. A follow-up pass brought it to
the same full-mockup parity as the other redesigned pages: a page header
with a "+ Add asset" button, a 3-stat strip (active assets across N rooms /
warranties expiring within the next 90 days / tracked home value, the sum
of active assets' replacement values), and the create/edit form moved into
the same right-side slide-over drawer — the form's fields and behavior
(dynamic meter fields, manual uploads) are unchanged. Each card is a
summary: model, warranty ("until <date>", "Expired", or highlighted with
an "Expiring soon" badge within 90 days), replacement value, a manuals
count, and the replacement-alert badge; purchase, meter, life-used and
CAPEX details live on the asset's Almanac.

Across the list pages, card actions follow the DS mockups: an "Edit" pill
and an icon-only Delete (trash) button labelled "Delete <name>" for screen
readers and as a tooltip; primary "Add/New" buttons and the drawer's close
button use Material Symbols icons.

The **Forecast** page (`/`, `PLAN.md` §6, Fase 5) replaces its previous
table + inline notification banner with a 3-stat strip (overdue/due-soon/
low-stock-supply counts — the same numbers the old banner spelled out in
a sentence), status filter chips, a sort control (next due / asset / last
performed), and a card list — one card per maintenance item, each still
exposing the same log-completion date picker and button as before.

The **Maintenance Plans** page (`/maintenance-plans`, `PLAN.md` §6, Fase
5) replaces its previous always-visible form + table with a page header
and "+ New plan" button, a 3-stat strip (total plans / meter-based /
missing a cost estimate), cadence filter chips, a sort control, and a
2-column card grid. Creating/editing a plan now opens a right-side
slide-over drawer instead of an inline form — the first page in this
redesign to adopt that pattern; `.form-drawer`/`.form-drawer-overlay` are
meant for reuse by later page redesigns with their own forms.

The **Supplies** page (`/supplies`, `PLAN.md` §6, Fase 5) gets the same
drawer-form + card-grid treatment, with a 3-stat strip (tracked items /
out of stock / linked to plans — the last read from
`GET /api/maintenance-plan-supplies`, which otherwise has no frontend
consumer), stock-status filter chips (out of stock / in stock /
untracked), a free-text search, a sort control, and a quick +/- stepper
on each card that adjusts `quantity_in_stock` immediately via `PUT`
without opening the edit drawer.

The **Work Orders** page (`/work-orders`, `PLAN.md` §6, Fase 5) replaces its
previous always-visible form + table with a page header and "+ New work
order" button, a 3-stat strip (total work orders / past 90 days / total
spent), work-type filter chips (preventive/corrective/upgrade), a free-text
search, a sort control, and a single-column card list. Creating/editing now
opens the same right-side slide-over drawer introduced for Maintenance
Plans/Supplies — the mockup's own Work Orders drawer uses that same
right-anchored shape, replacing the previous centered-modal/bottom-sheet
pattern. Each card's title is the work order's description (this model has
no separate short-title field), with a detail line resolving asset,
location, plan, provider, and meter reading; a receipt flag shows when one's
attached. All existing form behavior (asset-filtered plan dropdown, receipt
upload/removal, dynamic supply-usage rows) is unchanged.

The **Locations** page (`/locations`, `PLAN.md` §6, Fase 5) replaces its
previous always-visible form + flat table with a page header and "+ Add
location" button, a 3-stat strip (top-level zones / rooms & spots /
assigned assets, the last with a real "% mapped" computed from
`GET /api/assets`, not the mockup's static figure), and a card grid — one
card per top-level zone, listing its nested rooms (and any deeper
descendants, flattened with indentation, since the data model allows more
nesting than the mockup shows) with a per-room asset count. Creating/
editing opens the same right-side slide-over drawer as the other
redesigned pages; the form itself (name, optional parent) is unchanged. No
filter/search/sort toolbar — the mockup doesn't have one for this page,
and a flat list control doesn't fit a hierarchical card layout.

The **Service Providers** page (`/service-providers`, `PLAN.md` §6, Fase
5) replaces its previous always-visible form + table with a page header
and "+ Add service provider" button, and a 2-column card grid (reusing
Maintenance Plans' card CSS as-is). Each card's badge shows a real job
count ("N jobs", or "On call" when there are none) computed from
`GET /api/work-orders`, not a stored field. No stat strip and no filter/
search/sort toolbar — the mockup has neither for this page. Creating/
editing opens the same right-side slide-over drawer as the other
redesigned pages; the form itself (name, specialty, phone, email, notes)
is unchanged.

`GET /api/calendar/feed.ics` (`PLAN.md` §6, Fase 4) is a subscribable
iCalendar feed: one all-day event per active, time-cadenced
`MaintenancePlan`'s current `next_due_at`, and one per active `Asset`'s
`warranty_expiry_date`. Point Google Calendar ("Other calendars → From
URL") or Apple Calendar ("File → New Calendar Subscription") at this URL
to get it on a phone/tablet calendar. Each item is a single occurrence
with a stable UID (not a recurring `RRULE`) — a plan's `next_due_at`
shifts with each logged `WorkOrder` rather than following a fixed
cadence, so a subsequent refetch just updates the same calendar entry to
the new date instead of duplicating it.

A weekly scheduled job (`PLAN.md` §6, Fase 4, via APScheduler, no new
infra process — it runs in-process inside the FastAPI app) e-mails a
summary of every `overdue`/`due_soon` maintenance plan and any supplies
running low, reusing the same `/api/forecast` logic that powers the
in-app badge. It's silent whenever there's nothing to report — no weekly
"all clear" e-mail. Configure it via env vars: `SMTP_HOST`, `SMTP_PORT`
(default `587`), `SMTP_USERNAME`/`SMTP_PASSWORD` (optional, skip if the
server doesn't require auth), `SMTP_FROM`, `SMTP_TO`, `SMTP_USE_TLS`
(default on). Nothing is sent if `SMTP_HOST`/`SMTP_TO` aren't set. The
schedule itself defaults to every Monday at 08:00 server time —
override with `NOTIFY_CRON_DAY_OF_WEEK`/`NOTIFY_CRON_HOUR`/
`NOTIFY_CRON_MINUTE`, or set `NOTIFICATIONS_ENABLED=0` to disable the job
entirely (e.g. when running more than one app worker, so the job doesn't
fire once per worker). E-mail is the only channel today; a Telegram bot
is planned as a second channel later (see `DECISIONS.md`).

### Frontend

Requires Node.js (18+).

```bash
cd frontend
npm install
npm run dev
npm run test   # run the test suite (Vitest + @vue/test-utils)
```

App: http://localhost:5173 (expects the backend running on port 8000). By
default the frontend talks to port 8000 on whatever host it was itself
loaded from — no config needed for `localhost` or a LAN IP. Set
`VITE_API_BASE_URL` only if the backend is reachable at a different
host/port than that (e.g. behind a reverse proxy or tunnel).

The production build (`npm run build`) is an installable PWA (`PLAN.md`
§6, via `vite-plugin-pwa`): a manifest + service worker precaching only
the built static assets (JS/CSS/HTML/icons), so the app shell installs
and opens offline, but `/api/*` calls are never cached — budget, forecast,
and work-order data always hit the network when it's available rather
than silently showing stale numbers. Disabled in `npm run dev`, same as
the plugin's own default.

The UI's typography (`Fraunces`/`Geologica`/`Red Hat Mono`) and icons
(Material Symbols) load from the Google Fonts CDN at runtime (`PLAN.md`
§6, Fase 5) — not self-hosted. This means a working internet connection
is required for the custom type to render; without one (e.g. the
installed PWA opened offline with no prior browser cache of those font
files), the browser falls back to its default system font stack. Layout
and functionality are unaffected either way — only the typography looks
generic instead of styled. The service worker's precache is scoped to
the app's own built assets only (see above), so these third-party font
requests are never part of the offline guarantee, consistent with
`/api/*` also never being cached.

The navigation shell adapts to a single breakpoint (`PLAN.md` §6, Fase 5): a
hamburger-triggered drawer on mobile and tablet alike (<1024px), and the
full top bar on desktop (>1024px). The 768px breakpoint used elsewhere in
the app (grids, cards vs. tables) is unrelated to navigation.

The **Budget** page (`/budget`, `PLAN.md` §4.2/§6, Fase 5) consumes
`budget/summary`, `budget/forecast`, and (new in the Fase 5 redesign)
`GET /api/assets`: a page header, a data-completeness notice naming any
asset/plan excluded for lack of an estimate, a 3-stat strip (total
monthly reserve / Replacement fund (CAPEX), captioned with a real count
of active assets contributing an estimate / Maintenance fund (OPEX +
buffer)), a by-category breakdown table, and the existing single-color
column chart of the next 12 months' projected disbursements — now
captioned with the real sum of all 12 months as "est. total", matching
the DS mockup's own header line. The DS mockup itself replaces this
chart with a flat list; it's kept (just restyled onto the ported
palette), per the standing decision in `DECISIONS.md` that this chart
(hover/focus tooltips, a validated palette, a "Show as table" toggle,
no new charting dependency) satisfies `PLAN.md` §4.2.B's own completion
criterion and isn't dropped for a simpler mockup. `budget/history` has
no UI consumption yet (see `DECISIONS.md`).

The **Annual Review** page (`/annual-review`, `PLAN.md` §6, Fase 4) is a
once-a-year batch-edit assistant for every active asset's
`replacement_value` and `useful_life_months` — the two fields the
budget/TCO/replacement-alert math depends on and that otherwise go stale.
It's an editable grid on desktop/tablet and a sequential one-asset-at-a-time
card (Previous/Next) on mobile, mirroring the Almanac's table/card
breakpoint pattern. Only rows you actually changed are sent on "Save
changes"; each save is a full `PUT /api/assets/{id}` (the endpoint
replaces the whole asset, so the current row's full data is sent with just
the two fields overridden) and saves run one at a time, not in parallel, to
avoid concurrent writers against the single SQLite file. No new backend
endpoints — it's a frontend-only slice on top of the existing
`GET/PUT /api/assets`. Its Fase 5 redesign (`PLAN.md` §6, Fase 5, Tarefa
4) is layout-only: a page header with the Save button moved into it,
matching the convention every other redesigned page uses — this page has
no DS mockup of its own (it was added after the 16-file mockup set was
generated), so there was nothing to match beyond the already-ported
tokens/components themselves. The table/card mechanics are unchanged.

The Asset form (`/assets`) shows the odometer/meter fields by default only
for category `vehicle` — other categories can still reveal them on demand
via a "+ Track a meter reading" button, and they're never hidden once
already set (e.g. editing an older asset from another category). Every
other field (brand/model, warranty, location, parent asset, financials)
stays available for every category — see `DECISIONS.md` for why this
reads PLAN.md §5.1's "campos contextuais" as additive rather than
exclusive per category.

The WorkOrder form (`/work-orders`) opens as an overlay rather than being
permanently inline on the page: a bottom sheet on mobile, a centered modal
on tablet/desktop (`PLAN.md` §5.1), triggered by "+ New work order" or by
editing an existing row. Supply quantities use a `-`/`+` stepper instead of
a bare number input.

Each asset has an "Almanac" page (`/assets/:id/almanac`, linked from each
asset card) with a hero summary (category/status/warranty/replacement
badges, brand & model, location, warranty coverage, total spent, and
TCO/life used/fatigue when available), its attached manuals and
sub-assets side by side, and a unified work order timeline filterable by
type (cards on mobile, table on desktop/tablet — `PLAN.md` §5.1). The page
itself is read-only: "Edit asset" opens the Assets page's drawer for that
asset (`/assets?edit=<id>`), and "+ Log work order" opens the Work Orders
drawer with the asset pre-selected (`/work-orders?asset=<id>`).

### Running with Docker

Requires Docker (or another Compose-compatible engine) and the Compose
plugin. Both Dockerfiles and `docker-compose.yml` were built and
smoke-tested with Podman during development.

On an SELinux-enforcing host (Fedora/RHEL/CentOS — common when using
`podman compose` instead of `dockerd`), the dev bind mounts need the `:Z`
suffix already present in `docker-compose.yml` — without it the backend
container fails at startup (`entrypoint.sh: Permission denied`) even though
Unix file permissions look correct, which then makes the frontend's failed
requests to it look like a CORS/network error in the browser. If you ever
see that, also check for stray `backend/**/__pycache__` directories created
by a container running as root on a previous run — they can block SELinux
from relabeling the mount on the next `up`; remove them with
`podman unshare rm -rf backend/**/__pycache__` (or plain `rm -rf` if they're
owned by your own user).

**Development** (hot-reload for both services, bind-mounts the source dirs):

```bash
docker compose up --build
```

- Backend: http://localhost:8000 (auto-reloads on `backend/app` changes)
- Frontend: http://localhost:5173 (Vite dev server, auto-reloads on `frontend/src` changes)

Run the backend test suite inside its container:

```bash
docker compose exec backend uv run pytest
```

**Production-style deploy** (frontend built to static assets and served by
nginx; backend runs without reload):

```bash
docker compose -f docker-compose.prod.yml up --build
```

- Backend: http://localhost:8000
- Frontend: http://localhost:8080

Both compose files persist the SQLite database in a named volume
(`backend_data`) so it survives container restarts. The backend container
runs `alembic upgrade head` automatically on startup (see
`backend/entrypoint.sh`) before serving requests, so the schema is always
up to date — you don't need to run migrations manually when using Docker.

### Accessing from other devices (phone, LAN)

Works out of the box — open `http://<your-machine's-LAN-IP>:5173` (dev) or
`:8080` (Docker prod) from a phone or other device on the same network. No
config needed. This relies on two things:

- The frontend's API client defaults to talking to port 8000 on whatever
  host the page itself was loaded from (`frontend/src/api/client.js`),
  instead of a hardcoded `localhost`.
- The backend's CORS policy allows any `localhost`/private-LAN origin on
  any port (`backend/app/main.py`), not just one hardcoded origin — since a
  LAN IP can change across networks/DHCP leases.

Running the dev servers directly (not via Docker) needs an explicit
`--host`/bind-all flag, since both dev servers default to `localhost`-only:
Vite already sets `host: true` in `vite.config.js`; for the backend add
`--host 0.0.0.0` — `uv run uvicorn app.main:app --reload --port 8000 --host 0.0.0.0`.

For anything beyond a home LAN — a tunnel (ngrok, Cloudflare Tunnel), a
public domain, a reverse proxy — set `CORS_ORIGINS` (backend, comma-separated
exact origins) and `VITE_API_BASE_URL` (frontend, rebuild required since it's
baked in at build time) explicitly instead of relying on the LAN defaults.

### Domain model

- **Asset** — name (required), brand/model (optional), free-text description
  (optional). Covers branded appliances ("Vacuum cleaner" / "WAP Power Speed
  2000"), generic items with no brand ("Rug"), and (per `category`) other
  kinds of property — vehicles, buildings, IT equipment. Also tracks
  `category` (`appliance`/`building`/`vehicle`/`it_equipment`/`other`,
  defaulting to `appliance`) and `status` (`active`/`in_maintenance`/
  `retired`, defaulting to `active`); an optional `location_id` (which
  `Location` it's in) and `parent_id` (for sub-assets, e.g. a car's tire
  set); purchase value, purchase date, and useful life in months; warranty
  expiry, replacement value, and residual value (`residual_value` defaulting
  to `0.00`). The CAPEX fields aren't used in any calculation yet, but are
  laid in ahead of `PLAN.md`'s CAPEX monthly-reserve forecast. Also tracks an
  optional usage meter — `current_meter` and `meter_unit` (e.g. `"km"`,
  `"hours"`) — for assets better tracked by odometer/hour-meter than by
  elapsed time (vehicles, generators); both nullable, most assets have no
  meter. User-settable directly, and also advanced automatically (forward
  only) by `WorkOrder.meter_at_execution`. This is the evolution of what used
  to be a dedicated `Appliance` model — renamed and generalized per
  `PLAN.md`, in place everywhere now (`/api/assets`, `AssetsPage.vue`,
  `asset_id` on the entities below).
- **Maintenance plan** — a recurring maintenance task for an asset: SKU
  (optional), name, description, and at least one of `interval_months` or
  `interval_meter` (enforced by a Pydantic validator — a plan can be
  time-based, meter-based, or both). Covers both part-specific tasks
  ("Filter replacement", SKU `ABC123`, 12 months) and generic tasks with no
  SKU ("Washing", 6 months), as well as meter-based tasks ("Oil change",
  every 10,000 km). Also tracks an optional estimated cost (labor + parts
  per occurrence) — the input `PLAN.md`'s `OPEX_prev` budget projection
  (§4.2.A) needs; not used in any calculation yet. `last_performed_at` and
  `last_performed_meter` are derived caches, updated from the most recent
  `WorkOrder` logged against the plan (any `work_type`). This is the
  evolution of what used to be a dedicated `MaintenanceItem`
  model — renamed per `PLAN.md` (`/api/maintenance-plans`,
  `MaintenancePlansPage.vue`), the same way `Appliance` became `Asset`.
  The forecast calculation itself is still purely time-based — meter-aware
  due/overdue classification is deferred to Fase 2, see `DECISIONS.md`.
- **Supply** — consumable/part catalog (insumos): name, SKU, description,
  unit, stock quantity, and an optional `unit_cost` (for valuing stock on
  hand and estimating replacement cost). Linked to the maintenance plans
  that suggest it via the `MaintenancePlanSupply` join table below (N:N — a
  supply can serve several plans, and a plan usually suggests more than
  one supply); no dedicated UI yet for managing the links themselves (API
  only, `/api/maintenance-plan-supplies`).
- **MaintenancePlanSupply** — join table between `MaintenancePlan` and
  `Supply`, with a `default_quantity` (how many of this supply to pre-fill
  when a work order is opened from the plan). Replaces the old direct
  `Supply.maintenance_item_id` FK.
- **WorkOrder** — a permanent record of one intervention performed on an
  asset: `work_type` (`preventive`/`corrective`/`upgrade`), date, required
  description, cost (defaulting to `0.00`), optional notes, an optional
  `maintenance_plan_id` (performing a work order against a plan resets that
  plan's cycle, regardless of `work_type`) and an optional `provider_id`
  (which `ServiceProvider` did the work). Also tracks an optional
  `meter_at_execution` (advances `Asset.current_meter` and the plan's
  `last_performed_meter`, but only forward — never decreased by a
  backdated entry) and `extends_life_months` (only applied when
  `work_type="upgrade"`: adds to `Asset.useful_life_months`, reversed
  symmetrically on update/delete since it's a cumulative additive effect,
  unlike the never-reverted latest-value fields above). Unifies what used to
  be two separate things: the old `ExtraordinaryMaintenance` model (ad-hoc
  repairs) and `MaintenancePlan`'s `log-completion` endpoint (routine
  preventive execution) — both are gone now, replaced by `/api/work-orders`
  and `WorkOrdersPage.vue`. Also supports an optional receipt attachment
  (PDF or a camera photo — `POST`/`GET`/`DELETE /api/work-orders/{id}/receipt`),
  mirroring `Asset`'s instruction/service manual upload pattern; only the
  original filename is exposed (`receipt_original_name`), the stored
  on-disk name is an implementation detail.
- **WorkOrderSupplyUsage** — which supplies a work order actually consumed,
  and how much; decrements `Supply.quantity_in_stock` (allowed to go
  negative — see `DECISIONS.md`). Not limited to what the plan suggests via
  `MaintenancePlanSupply`: a work order can use any supply, in any quantity.
- **Forecast** — computed per maintenance plan, from whichever of
  `last_performed_at + interval_months` (time) and `last_performed_meter +
  interval_meter` (meter/usage) applies; when a plan has both, whichever
  criterion is more critical wins (PLAN.md §4.1). Only plans on an `active`
  asset are included — a retired/in_maintenance asset's plans don't show up
  at all. Flags items as overdue / due soon (within 30 days, or within 10%
  of the meter interval) / ok / unscheduled (this is the "notify about
  preventive maintenance" surface — currently an in-app dashboard, no
  email/push yet). Its "Log" button now creates a `WorkOrder`
  (`work_type=preventive`) under the hood instead of hitting a dedicated
  completion endpoint. Each entry also carries an independent
  `missing_supplies` list (PLAN.md §4.1.4) — any supply the plan suggests
  via `MaintenancePlanSupply` whose `Supply.quantity_in_stock` has fallen
  below the suggested `default_quantity`; a plan can have more than one at
  once, and this is tracked separately from `status` (an otherwise-"ok"
  plan can still be flagged for a low-stock part).
- **Location** — a room/area of the property (optionally nested, e.g.
  "Backyard" > "Shed"). `Asset.location_id` references it; managed via its
  own lean CRUD screen (`LocationsPage.vue`, `/api/locations`), in addition
  to being pickable from the Asset form's dropdown.
- **Service provider** — a lean contact book entry for a contractor/
  technician (name, specialty, phone/email, notes). Referenced (optionally)
  by `WorkOrder.provider_id`; managed via its own lean CRUD screen
  (`ServiceProvidersPage.vue`, `/api/service-providers`), in addition to
  being pickable from the Work Order form's dropdown.

This model is the current, shipped state. [`PLAN.md`](PLAN.md) describes
where it's still headed — adding the budget-forecasting calculations
themselves — rolled out as a series of smaller PRs rather than a single
rewrite.

