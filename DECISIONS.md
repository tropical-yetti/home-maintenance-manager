# Decision log

Lightweight record of the project's architectural/structural decisions — not
every detail, just the ones worth remembering the "why" behind. Newest entry
goes at the bottom. Each entry: what was decided, and the reasoning behind it
(including tradeoffs considered, if relevant). When a later decision reverses
or supersedes an earlier one, add a new entry — don't rewrite history.

## 2026-08-12 — Stack: FastAPI + SQLite backend, Docker Compose deploy

FastAPI + SQLAlchemy + SQLite for the backend, deployed via Docker Compose
(dev and prod variants). Chosen for a self-hosted single-instance home app
(target: Unraid's Docker Compose plugin, not Kubernetes) — no need for a
heavier DB server or orchestration.

## 2026-08-12 — Domain model shape

`Appliance` (name required, brand/model/description all optional),
`MaintenanceItem` (SKU optional, interval in months), `Supply`,
`ExtraordinaryMaintenance` (optionally references a replaced
`MaintenanceItem`). Brand/model/SKU are optional specifically so the same
model covers both branded appliances ("Vacuum cleaner" / "WAP Power Speed
2000") and generic items with no manufacturer reference (a rug, a curtain).

## 2026-08-12 — Python deps via uv; schema via Alembic migrations

`uv` instead of pip/poetry for the backend. Alembic migrations instead of
`Base.metadata.create_all()` on boot — needed for safe schema evolution once
there's real data, not just a throwaway dev DB.

## 2026-08-14 — Appliance manuals stored on disk, not in SQLite or S3

Uploaded PDF manuals live on the filesystem (`backend/data/uploads/`,
server-generated UUID filenames — never the user-supplied name) with only
the original filename tracked in the DB. Rejected DB BLOBs (SQLite
degrades with large blobs, harder to stream) and object storage like S3
(unnecessary infra for a single self-hosted instance). The uploads
directory already rides on the same Docker volume used for the SQLite file,
so no extra compose configuration was needed.

## 2026-08-14 — Frontend rewritten from React to Vue 3

Full swap, not a parallel/coexisting setup — React was removed entirely
once the Vue port was verified functionally equivalent (same CSS, same
behavior, including the trickier bits like sorting and the dependent
appliance → maintenance-item dropdown). Driven by the user's preference for
Vue's perceived maintainability over React's.

## 2026-08-14 — CORS and API-base: optimize for zero-config LAN access

Backend CORS allows any private-LAN origin (192.168.x.x, 10.x.x.x,
172.16-31.x.x, localhost) via a regex, on top of an explicit allow-list —
not a wildcard `*`. The frontend's API client defaults to the page's own
`window.location.hostname` on port 8000 instead of a hardcoded `localhost`.
Together, this means opening the app from a phone on the same home network
works with no manual configuration, without opening CORS to the public
internet.

## 2026-09-23 — Git history squashed before publishing to GitHub

Before the first push to GitHub, the repo's history was rewritten to a
single clean root commit starting at the Vue migration point — the earlier
React-era history was dropped rather than published. Repo created private
via `gh`.

## 2026-09-23 — Docker bind mounts need `:Z` for SELinux-enforcing hosts

`docker-compose.yml`'s dev bind mounts (`./backend:/app`, `./frontend:/app`)
carry the `:Z` SELinux relabel suffix. Without it, Podman on an
SELinux-enforcing host (Fedora/RHEL) can't execute `entrypoint.sh`
("Permission denied") even though Unix permissions look fine — the backend
then never starts, and the frontend's failed requests to it can look like a
CORS/network error instead of the real cause. The suffix is a no-op on
non-SELinux hosts (Docker Desktop, Ubuntu, Unraid), so it's safe to always
have.

## 2026-12-02 — CI added; pinned to Node 22 (not 20) for the frontend job

GitHub Actions, two independent jobs (backend: `uv sync --locked` +
`pytest`; frontend: `npm ci` + `vitest` + `build`). The frontend job
initially targeted Node 20 to match the Docker base image, but GitHub's
Node 20 runner hit a crash inside `undici` (unrelated to this project's
code) that doesn't reproduce on Node 22 — switched to 22, which is also
what's been used for all local verification throughout the project.

## 2026-12-02 — Frontend test stack: Vitest 2.1.9 + @vue/test-utils

Vitest pinned to the 2.x line (not latest 5.x) because 5.x requires Vite
6/7/8 as a peer dependency, and this project's Vite is pinned to `^5.4.8`
(see the deferred-upgrade entry below). 2.1.9 depends on `vite: ^5.0.0`,
matching what's already installed.

## 2026-12-02 — MaintenanceItem.quantity_in_stock auto-decrements on use

Resolves the open `quantity_in_stock` item below, for `MaintenanceItem`
specifically. Stock is consumed (−1) when a maintenance item's task is
performed — via `POST /maintenance-items/{id}/log-completion`, or via an
`ExtraordinaryMaintenance` that names it as the replaced item. Explicit
requirement: missing stock must never block registering the maintenance —
going negative is allowed and just means the part wasn't in stock and was
bought specifically for that activity, so there's no floor check at all.
Items that don't track stock (`quantity_in_stock IS NULL`) are left
untouched rather than turned into `-1`.

Editing or deleting an `ExtraordinaryMaintenance` record adjusts stock by
the *change* in which item it replaces (give back the old item's unit,
consume the new one's), rather than unconditionally decrementing again —
otherwise resaving an edit without changing the replaced item would
double-consume stock, and deleting the record would permanently lose a
unit. Plain `log-completion` calls don't need this since there's no
edit/delete path for them — each call is its own one-shot event, matching
how `last_performed_at` already behaves.

## 2026-12-02 — Appliance financial fields, ahead of future depreciation

`Appliance` gained three optional fields: `purchase_value` (`Numeric(10,2)`),
`purchase_date`, and `useful_life_years`. None are used for any calculation
yet — they exist purely to start capturing the data now, so that a future
depreciation feature (straight-line: `purchase_value / useful_life_years`,
adjusted for age since `purchase_date`) doesn't need a retroactive backfill
from users. All three are optional and independent (no cross-field
validation) since appliances already registered won't have this information
on hand, and a user may know only some of it (e.g. the purchase date but not
what it cost).

## 2026-12-02 — Phases in `PLAN.md` are milestones, not PRs; no pre-migration backup for now

Two process decisions for executing the CMMS/EAM roadmap in `PLAN.md`:

1. **A phase is a milestone, not a single PR.** Each phase should be broken
   into smaller, incremental PRs whenever that makes sense (e.g. SQLite
   hardening as its own PR, separate from the new CMMS models, separate
   from the data-migration script) — this is now the project's standing
   practice going forward, not a one-off for this plan.
2. **Dropped the "backup before migrating" step** originally listed under
   Fase 1. The app isn't in production yet, so there's no real data at
   risk from an irreversible migration. Revisit once there is.

The corollary of (1) is to resolve known technical gaps immediately as
small, self-contained PRs rather than deferring them and risking a
"foreseeable surprise" later mid-feature — e.g. the SQLite hardening PR
that followed this decision.

## 2026-12-02 — SQLite hardening: WAL, real FK enforcement, batch migrations

First slice of `PLAN.md`'s CMMS/EAM evolution (Fase 1), split out as its own
PR per the new standing practice of breaking phases into smaller PRs instead
of one per milestone. `database.py` now sets `PRAGMA journal_mode=WAL`,
`PRAGMA foreign_keys=ON`, and `PRAGMA busy_timeout=5000` on every new SQLite
connection; `alembic/env.py` runs with `render_as_batch=True` in both
online/offline modes, since SQLite can't do most `ALTER TABLE` operations
(dropping a column, adding a constrained FK) without rebuilding the table.

Turning on `foreign_keys=ON` is a real behavior change, not a no-op: SQLite
ignores declared FKs by default, so two call sites were silently leaving
dangling references — deleting a `MaintenanceItem` while a `Supply` still
pointed at it via `maintenance_item_id`, or while an
`ExtraordinaryMaintenance` still pointed at it via
`replaced_maintenance_item_id` (directly, or indirectly by deleting its
`Appliance`, which cascades to its `MaintenanceItem`s). Both would now fail
with an `IntegrityError` instead. Fixed by detaching those references
(setting the FK column to `NULL`) before the delete, in
`maintenance_items.detach_dangling_references`, reused from both
`delete_maintenance_item` and `delete_appliance` — `Supply` and
`ExtraordinaryMaintenance` rows are historical/standalone records and should
survive losing the item they used to reference.

Added `tests/test_migrations.py`, which runs `alembic upgrade head` as a
real subprocess against a throwaway SQLite file — the rest of the suite
builds its schema straight from the models (`conftest.py`), so nothing else
would have caught a broken migration chain.

## 2026-12-02 — `Location` and `ServiceProvider` landed standalone, ahead of `Asset`/`WorkOrder`

Second slice of `PLAN.md`'s Fase 1, again split into its own PR. Both
models, schemas, and CRUD routes (`/api/locations`, `/api/service-providers`)
are new and don't touch any existing table — no migration risk, since
nothing references them yet (that wiring — `Asset.location_id`,
`WorkOrder.provider_id` — lands with `Asset`/`WorkOrder` themselves).
`Location.parent_location_id` is self-referential (a room can nest under an
area, e.g. "Backyard" > "Shed") and uses `ondelete="SET NULL"` directly on
the FK, so SQLite itself detaches children when a parent location is
deleted — unlike the two pre-existing FKs fixed in the SQLite-hardening PR
above, there's no legacy data/constraint to migrate around here, so the
clean DB-level approach was the simpler choice for a brand-new table.

## 2026-12-02 — Appliance gains warranty/replacement/residual value, skipping the Asset rename for now

Third slice of `PLAN.md`'s Fase 1, again its own PR. Added
`warranty_expiry_date`, `replacement_value`, and `residual_value` (defaults
to `0.00`) to `Appliance`, wired into the existing Appliances form/table
like the earlier `purchase_value`/`purchase_date`/`useful_life_years`
addition. Each field is justified on its own by `PLAN.md`'s own cutoff rule
— `warranty_expiry_date` informs a repair-vs-claim-warranty decision,
`replacement_value`/`residual_value` feed the CAPEX monthly-reserve formula
(§4.2.A) — independent of the rest of the `Asset` model.

Deliberately *not* done in this slice, to keep it additive and low-risk:

- **No `category`/`status`/`parent_id` yet.** Adding a `category` field
  that's always `"appliance"` (since the UI still only knows how to create
  appliances) is plumbing with no visible use yet — exactly the kind of
  thing the plan's own cutoff rule says to skip until it does something.
- **No `Appliance` → `Asset` rename yet.** Renaming the table/model is
  cheap; renaming the public route (`/api/appliances`) is not, since it
  requires updating the frontend in the same PR to avoid breaking it —
  that's a combined backend+frontend change, not the backend-only slice
  this PR is. Planned as its own PR once there's an actual non-appliance
  category to justify it.
- **No `location_id` wiring.** `Location` (PR #3) isn't merged into `dev`
  yet; wiring it in now would make this PR depend on that one merging
  first, defeating the point of keeping PRs independent.
- **No `useful_life_months`.** The existing `useful_life_years` already
  works end-to-end (API + UI) and converting it to months only matters for
  the finer-grained (meter-based) maintenance intervals `PLAN.md` describes
  for `MaintenancePlan` — not needed for the CAPEX formula itself, which can
  just multiply by 12 at calculation time. Reconsider when `MaintenancePlan`
  lands.

## 2026-12-02 — Independent migrations from parallel PRs need an `alembic merge`

Merging PR #3 (`Location`/`ServiceProvider`) then PR #4 (Appliance CAPEX
fields) produced two Alembic heads: both branches generated their migration
against the same parent revision (`88b54092e4c8`) independently, so neither
knew about the other. `alembic upgrade head` then fails outright with
"Multiple head revisions are present." Fixed with a no-op merge migration
(`alembic merge <head1> <head2>`) joining both into a single head.

This is exactly what `tests/test_migrations.py` (added in the SQLite-
hardening PR) was for — it caught this immediately on `uv run pytest` after
resolving the merge conflict, before it ever reached `dev`. Expect this
same situation every time two PRs that each add a migration land close
together: run the test (or just `alembic heads`) after merging dev back in,
and add a merge migration if there's more than one head.

While verifying this chain, also hit "Ambiguous walk" from `alembic
downgrade -1` right after the merge point — a relative single step is
ambiguous once history has two parents to walk back through. Use the
explicit revision ID instead (e.g. `alembic downgrade ad8177e8014c`) when
downgrading at or after a merge revision.

## 2026-12-02 — `MaintenanceItem.estimated_cost` added

Added an optional `estimated_cost` (labor + parts, per occurrence) to
`MaintenanceItem` — the one missing input for `PLAN.md`'s `OPEX_prev`
budget projection (§4.2.A). Nullable: when unset, the eventual budget
calculation falls back to the historical average cost of past preventive
work orders for the item, or shows "no estimate" rather than guessing.
Not used in any calculation yet — this slice only adds the field, the
migration, and the form/table wiring in `MaintenanceItemsPage.vue`.

## 2026-12-02 — `Appliance` renamed to `Asset`, with category/status/location/parent

Fourth slice of `PLAN.md`'s Fase 1 — the rename deferred in the two entries
above. Unlike those, this one is deliberately *not* split further: the
table/model/schema/route/frontend rename is breaking either way
(`/api/appliances` → `/api/assets`, `AppliancesPage.vue` → `AssetsPage.vue`),
so there's no smaller independent slice to peel off it, and `Location`
(needed for `location_id`) was already merged. Did the rename and the four
classification/relationship fields together in one PR:

- `category` (`appliance`/`building`/`vehicle`/`it_equipment`/`other`,
  default `"appliance"`) and `status` (`active`/`in_maintenance`/`retired`,
  default `"active"`) — plain validated strings per §2.2, not a DB enum.
- `location_id` (FK → `locations.id`, nullable, `ondelete="SET NULL"`) —
  the wiring `Location` was waiting for.
- `parent_id` (FK → `assets.id`, nullable, `ondelete="SET NULL"`) — for
  sub-assets (a car's tire set, a house's exterior paint), validated against
  self-parenting the same way `Location.parent_location_id` is.
- `MaintenanceItem.appliance_id` and `ExtraordinaryMaintenance.appliance_id`
  renamed to `asset_id` to match, rather than leaving them pointing at the
  renamed table under their old name indefinitely.

Migration renames the table with `op.rename_table('appliances', 'assets')`
rather than dropping/recreating it, specifically to keep existing rows and
let SQLite's own FK-reference rewriting handle the dependent tables —
verified directly (not assumed): after the rename, `PRAGMA
foreign_key_list(maintenance_items)` showed the constraint already
retargeted to `assets`, with no extra step needed. `alembic check` against
the post-migration schema confirms it matches the models exactly.

Still deliberately deferred — no non-appliance category actually needs them
yet:

- **No `useful_life_months`, `current_meter`, `meter_unit`.** Same reasoning
  as before: these matter once `MaintenancePlan`'s meter-based intervals
  land, not for the CAPEX formula itself.
- **No `WorkOrder.provider_id` / `ServiceProvider` wiring.** Waits on
  `WorkOrder` unifying `ExtraordinaryMaintenance` and preventive completions.
- **No sub-asset ("parent") column in the Assets table.** `parent_id` is
  settable and shows correctly in the edit form, but the table itself only
  shows category/status/location — full sub-asset listings are `PLAN.md`
  Fase 2's "Asset Almanac" timeline, not this slice.

## 2026-12-02 — `MaintenanceItem` renamed to `MaintenancePlan`, fields deliberately *not* added yet

Fifth slice of `PLAN.md`'s Fase 1. Mechanical rename only this time, unlike
the `Asset` slice: table/model/schema/routes
(`/api/maintenance-items` → `/api/maintenance-plans`) and frontend
(`MaintenanceItemsPage.vue` → `MaintenancePlansPage.vue`), with no new
columns. Migration is a single `op.rename_table` call — no column changes
means no `batch_alter_table` needed at all. Verified the same way as the
`Asset` rename: `PRAGMA foreign_key_list` on `supplies` and
`extraordinary_maintenances` after the upgrade confirms both FKs retargeted
to `maintenance_plans` automatically, and `alembic check` confirms zero
drift from the models.

Deliberately *not* renamed in this slice, and not planned to be — both are
short-lived names already scheduled for removal by a future slice, so
renaming them now would just be thrown away:

- **`Supply.maintenance_item_id`** keeps its name (still pointing at the
  renamed `maintenance_plans` table). `PLAN.md` §3.5 removes this column
  outright in favor of the `MaintenancePlanSupply` join table — the very
  next slice this enables.
- **`ExtraordinaryMaintenance.replaced_maintenance_item_id`** keeps its name
  too. The whole `ExtraordinaryMaintenance` model, this field included, gets
  absorbed into `WorkOrder.maintenance_plan_id` once `WorkOrder` lands.

Also *not* added this slice, despite `PLAN.md` §3.3 listing them for
`MaintenancePlan` — none of them pass the plan's own cutoff rule yet on
their own:

- **`plan_type`** (`preventive`/`inspection`) — nothing in the UI or
  forecast logic would behave differently based on it yet; same "plumbing
  with no visible use" reasoning already applied to `Asset.category` before
  `Asset` existed to use it.
- **`interval_meter` / `last_performed_meter`** — meaningless until
  `Asset.current_meter` and `WorkOrder` exist to ever update them; adding
  the columns now would be inert.
- **`interval_months` staying required** (not made nullable) — `PLAN.md`
  marks it nullable because `interval_meter` can be the sole trigger
  instead, but since `interval_meter` isn't landing in this slice, there's
  no case yet where it should be null.

## 2026-12-03 — `Supply.maintenance_item_id` replaced by the `MaintenancePlanSupply` join table

Sixth slice of `PLAN.md`'s Fase 1, the one the previous slice's deliberate
non-rename was explicitly deferring. `Supply.maintenance_item_id` (a single
nullable FK, so a supply could suggest at most one plan) is removed outright,
replaced by a `maintenance_plan_supplies` join table (`maintenance_plan_id`,
`supply_id`, `default_quantity`, defaulting to 1) — supporting the real N:N
shape `PLAN.md` §3.5 describes: a supply can serve several plans, and a plan
usually suggests more than one supply. New standalone CRUD router at
`/api/maintenance-plan-supplies`, following the same "ship API-only first"
precedent as `Location`/`ServiceProvider` — no dedicated frontend UI for
managing the links yet.

Also added `Supply.unit_cost` (nullable `Numeric(10,2)`) in the same slice —
for valuing stock on hand and estimating replacement cost, the same
retrofit-friendly nullable pattern as `Asset.purchase_value`/
`replacement_value`.

Both new FKs on `maintenance_plan_supplies` use `ondelete="CASCADE"` at the
DB level (new table, no legacy-constraint complexity, and a link row has no
independent meaning once either side is gone) — the established pattern for
brand-new tables, as opposed to the manual-nullification pattern used for
pre-existing columns like `ExtraordinaryMaintenance.replaced_maintenance_item_id`.
One gotcha this surfaced: the DB-level `CASCADE` alone isn't enough —
`Supply.plan_links` also needed `passive_deletes=True` on the ORM
relationship, otherwise SQLAlchemy tries to null out `supply_id` (a NOT NULL
column) before issuing the delete, and fails. `MaintenancePlan.plan_supplies`
didn't need this fix since it already uses `cascade="all, delete-orphan"` at
the ORM level, which deletes children outright rather than nullifying them.

Migration autogenerated cleanly (table add + column add/drop all detected),
except the generated `drop_constraint(None, ...)` on the dropped FK and
`create_foreign_key(None, ...)` in the downgrade both needed explicit names —
`batch_alter_table` can't drop/add an unnamed constraint by `None`. Verified
with the usual throwaway-DB ritual (upgrade → `PRAGMA foreign_key_list` →
downgrade to `7cbfba69000e` → re-upgrade → `alembic check` on a separate
fresh DB, zero drift).

## 2026-12-03 — `ExtraordinaryMaintenance` and `log-completion` unified into `WorkOrder`

Seventh slice of `PLAN.md`'s Fase 1, and the largest-blast-radius one yet —
confirmed with the user before starting (see the scope question asked at
the time), since unlike every prior slice it deletes an entire
model/router/page, redesigns stock consumption, and changes the "log
maintenance" UX flow. Full unification in one PR, per `PLAN.md` §3.4/§3.5:

- **`WorkOrder`** (new) — `asset_id` (required), `maintenance_plan_id`
  (nullable — performing a work order against a plan resets that plan's
  cycle regardless of `work_type`), `provider_id` (nullable, `ondelete="SET
  NULL"` — finally wires up `ServiceProvider`, unused since it landed),
  `work_type` (`preventive`/`corrective`/`upgrade`), `performed_at`,
  `description` (required), `cost` (default `0.00`), `notes`.
- **`WorkOrderSupplyUsage`** (new) — replaces the old scalar
  `MaintenancePlan.quantity_in_stock -= 1` approach with real per-line
  `Supply.quantity_in_stock` consumption: a work order can use any number of
  supplies, in any quantity, not just what `MaintenancePlanSupply` suggests.
  Both FKs `ondelete="CASCADE"` (same new-table pattern as
  `MaintenancePlanSupply`); `Supply.usage_links` needed the same
  `passive_deletes=True` fix `plan_links` needed last slice.
- **Removed**: `ExtraordinaryMaintenance` (model, router,
  `ExtraordinaryMaintenancesPage.vue`), `MaintenancePlan.quantity_in_stock`,
  and the `/maintenance-plans/{id}/log-completion` endpoint. The
  `WorkOrdersPage.vue` + `/api/work-orders` CRUD replaces all three.
  `ForecastPage.vue`'s one-click "Log" button is unchanged from the user's
  perspective — it now POSTs a `WorkOrder` (`work_type=preventive`,
  `description` defaulted to the plan's own name) under the hood instead of
  hitting the old dedicated endpoint.
- **Update semantics simplified**: rather than porting the old
  diff-based "only consume/return the *change* in replaced item" logic
  line-by-line, `PUT /work-orders/{id}` fully reverses every existing
  `WorkOrderSupplyUsage` line's stock effect, then reapplies the new lines
  from scratch. Net effect is identical and it's simpler to reason about
  with a list of lines instead of one scalar.
- **New validation** (did not exist for `ExtraordinaryMaintenance`):
  `maintenance_plan_id` must belong to the same `asset_id` as the work
  order — rejects a clearly-invalid cross-asset reference that the old
  `_validate_refs` never checked.
- **Data migration** (one-way, by design — see `DECISIONS.md`'s
  "no pre-migration backup for now" stance): every existing
  `ExtraordinaryMaintenance` row becomes a `work_type='corrective'` work
  order (cost `0.00` — the field never existed before); every
  `MaintenancePlan` with a `last_performed_at` already set gets one
  retroactive `work_type='preventive'` work order (`description='Histórico
  migrado'`), per `PLAN.md`'s own prescribed backfill. This can create two
  history rows for what was really one event (a plan replaced by an
  extraordinary maintenance has both its real corrective entry *and* a
  synthetic preventive one) — acknowledged and accepted, not a bug.
  Downgrade is structural only, no data is reconstructed.
- **Still deferred** (same cutoff-rule reasoning as `plan_type`/
  `interval_meter` before): `WorkOrder.meter_at_execution` (needs
  `Asset.current_meter`, doesn't exist), `extends_life_months` (needs
  `Asset.useful_life_months`, doesn't exist — today's `useful_life_years`
  isn't it), and a receipt attachment (the existing `app/storage.py` is
  PDF-manual-specific; generalizing it is its own small decision, not worth
  bundling into an already-large slice).

## 2026-12-03 — Asset meter, `useful_life_months`, and meter fields on `MaintenancePlan`/`WorkOrder`

Eighth slice of `PLAN.md`'s Fase 1, picking up the three fields explicitly
deferred at the end of the `WorkOrder` slice above (`meter_at_execution`,
`extends_life_months`, plus their prerequisites):

- **`Asset.useful_life_years` renamed to `useful_life_months`** — per
  `PLAN.md` §3.2, so `WorkOrder.extends_life_months` can add to it directly
  without a years/months unit mismatch. Data migration is `months =
  years * 12` (exact, no rounding loss going forward); the downgrade
  (`years = months // 12`) is a deliberate, documented one-way lossy
  reversal for any value that isn't an exact multiple of 12 — same stance
  as the "no pre-migration backup for now" position elsewhere in this file.
- **`Asset.current_meter` / `meter_unit`** (new, both nullable) — an
  optional usage meter (odometer/hour-meter) for assets better tracked by
  usage than elapsed time (vehicles, generators). User-settable directly,
  and also advanced automatically by `WorkOrder.meter_at_execution` — but
  only forward, since it's a real-world reading that a backdated entry
  shouldn't be able to decrease.
- **`MaintenancePlan.interval_meter` / `last_performed_meter`** (new,
  nullable) — `interval_months` is now nullable too, with a Pydantic
  `model_validator` requiring at least one of the two intervals (a plan can
  be time-based, meter-based, or both). `next_due_at` is unchanged
  (time-based only) — see "still deferred" below.
- **`WorkOrder.meter_at_execution` / `extends_life_months`** (new, both
  nullable) — `meter_at_execution` updates `Asset.current_meter` and (if the
  work order is against a plan) `MaintenancePlan.last_performed_meter`,
  forward-only, same rule as above. `extends_life_months` only takes effect
  when `work_type="upgrade"`; unlike the latest-value fields above, it's a
  cumulative additive effect (like stock consumption), so it's reversed
  symmetrically on both update (reverse-old-then-reapply-new) and delete
  (reverse-only) — the same pattern `WorkOrderSupplyUsage` already
  established for stock.
- **Downgrade safety net**: making `interval_months` nullable means a
  meter-only plan can exist after the upgrade; the downgrade defaults any
  such row's `interval_months` to `0` before re-applying `NOT NULL`, so a
  meter-only plan created post-upgrade doesn't make the downgrade itself
  fail outright. Verified by seeding exactly that row in the migration
  ritual before downgrading.
- **Still deferred — the actual meter-aware `ForecastService` rewrite**
  (`PLAN.md` §4.1): the due-soon window change from 15 to 30 days,
  meter-based overdue/due-soon classification, `active`-status asset
  filtering, and `missing_supply` alerts. `PLAN.md`'s own text scopes this
  rewrite to Fase 2, so `forecast.py`'s `_status` logic and
  `DUE_SOON_WINDOW_DAYS` constant are untouched this slice — the new
  `interval_meter`/`last_performed_meter` fields are populated (write side)
  but not yet read by the forecast calculation.

## 2026-12-03 — `ForecastService` rewritten to be meter-aware (PLAN.md §4.1)

Ninth slice of `PLAN.md`'s Fase 1, picking up exactly what the previous
slice's "still deferred" note called out — this one is pure logic, no new
schema (`interval_meter`/`last_performed_meter`/`current_meter` all already
existed, just unused by the forecast calculation until now):

- **`MaintenancePlan.next_due_meter`** (new property, mirrors `next_due_at`):
  `last_performed_meter + interval_meter`, `None` if either input is
  missing.
- **`_status` rewritten** to evaluate time and meter criteria independently
  and let whichever is more critical win, per `PLAN.md` §4.1: `unscheduled`
  is now checked directly against `last_performed_at`/`last_performed_meter`
  both being empty (not derived from `next_due_at`, since a meter-only plan
  has no `next_due_at` at all even once it's been performed); `overdue` if
  either `today > next_due_at` or `current_meter > next_due_meter`;
  `due_soon` if either the date falls within the window or the meter
  remaining is `<= 10%` of `interval_meter`.
- **`DUE_SOON_WINDOW_DAYS` changed from 15 to 30** — the deliberate
  revision `PLAN.md` itself calls for, now applied.
- **Forecast now filters to `Asset.status == "active"`** (`PLAN.md`: "para
  cada `MaintenancePlan` pertencente a um ativo com `status == 'active'`"):
  a retired or in-maintenance asset's plans no longer appear in
  `/api/forecast` at all, not even as a non-urgent "ok" row.
- **Still deferred**: the `missing_supply` alert (checking
  `MaintenancePlanSupply.default_quantity` against `Supply.quantity_in_stock`)
  — it's a distinct additive concern (a new alert type layered on top of the
  existing due/overdue signal, not a change to it), so it's left for its own
  slice rather than bundled here.

## 2026-12-03 — `missing_supply` alert added to the forecast (PLAN.md §4.1.4)

Tenth slice, picking up the one thing explicitly deferred at the end of the
previous slice. No schema change — `MaintenancePlanSupply.default_quantity`
and `Supply.quantity_in_stock` both already existed, this just adds a
computed field reading them:

- **`MaintenancePlanForecast.missing_supplies`** (new, `list[MissingSupply]`,
  default `[]`) — for each supply a plan suggests via `MaintenancePlanSupply`,
  flagged if `Supply.quantity_in_stock < default_quantity`. A plan can have
  more than one simultaneously, per `PLAN.md`. Untracked supplies
  (`quantity_in_stock is None`) are never flagged — there's nothing to
  compare the suggested quantity against.
- **Deliberately independent of `status`**: this is a second, parallel
  alert, not a new `status` value — a plan that's `"ok"` by date/meter can
  still show up with a low-stock supply, and the UI (`ForecastPage.vue`)
  surfaces it as its own column plus its own notification-banner count,
  rather than folding it into the existing overdue/due-soon badge.

## 2026-12-03 — Lean CRUD screens for `Location` and `ServiceProvider`

Eleventh slice, and the first pure-frontend one in a while: `PLAN.md`'s
Fase 2 calls for "telas CRUD enxutas para Locations e ServiceProviders".
Both entities' backend (models, schemas, full `/api/locations` and
`/api/service-providers` CRUD, including `Location`'s self-referential
`parent_location_id` validation) already existed and was already covered by
`test_locations_and_providers.py` — this slice is UI only, no backend
changes at all.

- **`LocationsPage.vue`** (new) — mirrors `AssetsPage.vue`'s
  parent-candidate pattern (`parent_location_id`, excluding the location
  being edited from its own dropdown, same "can't be its own parent" UX).
- **`ServiceProvidersPage.vue`** (new) — a flat form/table, no self-reference
  to worry about (name, specialty, phone, email, notes).
- Both wired into `router/index.js` and `App.vue`'s nav. Both are still also
  pickable from their existing dropdown locations (Asset form for
  `Location`, Work Order form for `ServiceProvider`) — the new pages are an
  addition, not a replacement for that inline picking.
- No live-UI browser verification this slice (no browser automation tool
  available in this session, same disclosed limitation as the `WorkOrder`
  slice) — relied on the Vue test suite (which asserts the exact payload
  shape each form sends matches what the already-tested backend endpoints
  expect) plus a direct curl round-trip against both endpoints.

## 2026-12-03 — `WorkOrder` receipt attachment (PLAN.md §3.4)

Twelfth slice, picking up the one remaining piece from the `WorkOrder`
unification slice's original "still deferred" note: a receipt/invoice
attachment, now that there's a reason to generalize `app/storage.py` beyond
PDF-only asset manuals.

- **`app/storage.py` generalized**: the path-resolution helper (previously
  `manual_path`, PDF-manual-specific in name only) is now the shared
  `stored_file_path`, used by both manuals and receipts; new
  `save_receipt`/`delete_receipt` accept PDF *or* a camera photo (JPEG/PNG)
  — unlike a manual, a receipt is commonly a phone photo taken on the spot
  (PLAN.md §5.1's `capture="environment"` camera-capture UX), not a
  pre-existing PDF. `save_manual`/`delete_manual` untouched, same behavior
  as before.
- **`WorkOrder.receipt_filename`/`receipt_original_name`** (new, both
  nullable `String(255)`) — same split as `Asset`'s manual fields: only
  `receipt_original_name` is exposed in the API response, the
  server-generated `receipt_filename` is an internal implementation detail.
  No data migration (both start `NULL` for every existing row).
- **`POST`/`GET`/`DELETE /api/work-orders/{id}/receipt`** (new) — mirrors
  `Asset`'s manual upload/download/delete endpoints exactly (upload replaces
  and deletes the old file; delete endpoint nulls both fields and removes
  the file from disk; `disposition=inline|attachment` query param on
  download). `delete_work_order` also now cleans up the file from disk, same
  as `delete_asset` already does for manuals.
- **`WorkOrdersPage.vue`** gets the same upload-on-create pattern as
  `AssetsPage.vue`: a file can be selected before the work order exists yet,
  and is uploaded right after the create/update request succeeds (needs the
  new row's `id` first).
- No live-UI browser verification this slice (same disclosed limitation as
  the two prior frontend-touching slices) — relied on the backend test
  suite's full upload/download/replace/delete coverage (mirroring
  `test_asset_manuals.py`) plus a direct curl round-trip confirming
  byte-for-byte content on download.

## 2026-12-03 — Responsive navigation shell (PLAN.md §5.1/§5.2)

First Fase 2 slice. Scoped to the navigation shell only — not a per-page
grid/card retrofit — and picked over the other three Fase 2 candidates
(dynamic Asset form, WorkOrder as a bottom sheet, Asset "Almanaque") by
explicit user choice.

- **Three breakpoints, CSS-only**: desktop (>1024px) gets no override at
  all — PLAN.md §5.1 explicitly allows "barra superior completa" as a valid
  desktop option, and the existing top bar already is one. Tablet
  (768–1024px) gets a compact top bar plus a retractable drawer. Mobile
  (<768px) gets a fixed bottom nav bar instead of any top bar. Which of the
  three is visible is decided purely by `@media` queries in `style.css`;
  `App.vue` only tracks the drawer's own open/closed state (`drawerOpen`),
  not the viewport itself — no `window.innerWidth`/resize-listener logic.
- **Navigation-only scope, deliberately**: PLAN.md's mobile wording names a
  *navigation* pattern ("Barra Inferior Fixa"), while tablet/desktop mix in
  grid language; read narrowly, so each page's internal content (tables,
  forms) stays exactly as-is for now. Per-page layout work is left to the
  three other Fase 2 tasks, which already each touch their own page's
  structure.
- **All 7 existing nav items shown in the bottom bar**, not a reduced set.
  PLAN.md names only four conceptual mobile sections (Início/Alertas,
  Ativos, Estoque, Orçamento), which don't map 1:1 onto the app's current
  seven routes (no Budget page exists yet). Rather than inventing a "More"
  overflow menu nobody asked for, the bar is horizontally scrollable and
  shows everything, same as the full set in the old sub-640px layout it
  replaces.
- **No "+ OS" primary-action FAB** (PLAN.md §5.1 mentions one in the
  mobile bottom nav's thumb zone). Skipped for now: its only point is a
  quick-create shortcut into the WorkOrder flow, and that flow is itself
  getting redesigned as a bottom sheet in a separate, not-yet-built slice.
  A FAB that just navigates to `/work-orders` today would be redundant with
  the "Work Orders" link already in the bar.
- **Touch targets**: `@media (pointer: coarse) { .nav-link, button,
  .drawer-toggle { min-height/width: 44px } }` per PLAN.md §5.2, applied
  regardless of breakpoint since it's about input method, not screen size.
- No live-UI browser verification this slice (same disclosed limitation as
  prior frontend-only slices) — relied on `App.test.js`'s new coverage of
  the drawer's open/close/overlay/navigate-closes behavior and on each of
  the three nav containers independently rendering all 7 links, plus a
  manual read of the CSS against each breakpoint's rules.

## 2026-12-03 — Asset "Almanac" page (PLAN.md §5.1)

Second Fase 2 slice, picked over the other two remaining candidates
(dynamic Asset form, WorkOrder as a bottom sheet) by explicit user choice
— it was also the originally recommended one before the responsive shell
slice took priority.

- **Read-only aggregation page, not a new CRUD surface**: `/assets/:id/almanac`
  pulls together data that already exists elsewhere (the asset's own
  fields, its `work_orders`, its `children`) rather than introducing any
  new backend endpoint or editable state. Editing an asset or a work order
  still happens from `AssetsPage`/`WorkOrdersPage` exactly as before — this
  page is purely a per-asset "dashboard" view, matching how PLAN.md
  describes it as something to *exibir* (display), not to edit.
- **No new backend filter endpoints**: there's no `GET /api/work-orders?asset_id=`
  or `GET /api/assets?parent_id=`. The page fetches the full `/assets` and
  `/work-orders` lists and filters client-side, same pattern already used
  throughout the frontend (e.g. `WorkOrdersPage` resolving asset/plan/
  provider names from fully-loaded lists). Justified by the same reasoning
  as before: this is a household-scale dataset, not one that needs
  server-side filtering yet.
- **Cards on mobile, table on desktop/tablet for the timeline**, per
  PLAN.md's own wording for the Almanac specifically. Same CSS-only
  approach as the nav shell: both `.timeline-cards` and `.timeline-table`
  render unconditionally in the template, and `@media (max-width: 767px)`
  in `style.css` decides which is visible — no JS viewport detection.
- **Manuals get their own "Attachments" card; receipts stay inline in the
  timeline.** PLAN.md groups "sub-assets and manuals/receipts" together,
  but a manual lives on the `Asset` itself (asset-level, undated) while a
  receipt is intrinsically tied to one `WorkOrder` (an event, with a date).
  Splitting them this way — asset-level attachments separate from the
  dated history — reads more naturally than forcing both into one combined
  list, and avoids duplicating each receipt in two different places.
- **Sub-assets list links recursively to each child's own Almanac page**
  (`/assets/:childId/almanac`), reusing the same component — a `building`
  asset's sub-assets (e.g. "Roof", "Exterior paint") can each be drilled
  into from their parent's page, and a sub-asset's own page in turn links
  back up to its parent.
- First use of `vue-router`'s `useRoute()`/dynamic route params and of
  `<router-link>` outside `App.vue` in this codebase — `AssetsPage.vue`'s
  test needed a router plugin added to its `mount()` call (previously
  mounted with no router at all) to resolve the new "Almanac" link cleanly.
- No live-UI browser verification this slice (same disclosed limitation as
  every prior frontend-only slice) — relied on the new page's own test
  coverage (asset header, parent/child linking, manuals, timeline
  sorting/filtering/receipt-display, empty states) plus a manual read of
  the breakpoint CSS.

## 2026-12-03 — WorkOrder form as a bottom sheet/modal, with supply steppers (PLAN.md §5.1)

Third and final Fase 2 slice chosen by explicit user selection — the last
of the three remaining candidates, leaving only the dynamic Asset form
still open in the backlog.

- **Overlay, not an always-inline form**: `WorkOrdersPage`'s form used to
  sit permanently above the table. It's now only rendered while
  `showForm` is true, triggered by a new "+ New work order" button (next
  to the "Work orders" heading) or by clicking "Edit" on a row. This
  matches PLAN.md's wording for this item specifically ("Apresentar como
  Bottom Sheet / Tela Cheia... e Modal Centralizado"), unlike the other
  pages' forms, which stay inline (not called out by name in PLAN.md the
  way this one is).
- **CSS-only breakpoint, same approach as the nav shell and the Almanac
  timeline**: `.wo-sheet-overlay`/`.wo-sheet` render identically in the
  template regardless of viewport; `@media (max-width: 767px)` is what
  turns the centered modal into a bottom-anchored sheet (flush to the
  bottom edge, rounded top corners only, taller max-height). No JS
  viewport detection.
- **Three ways to close**: the sheet's own "✕", the existing "Cancel"
  button (now shown unconditionally, not just while editing — a "New
  work order" sheet needs a way to be dismissed too), and clicking the
  backdrop itself (`@click.stop` on the panel keeps clicks inside the
  sheet from bubbling up and closing it).
- **Supply quantity steppers** (`-`/`+` buttons flanking the number
  input, floored at 1) replace the bare number input per PLAN.md's
  explicit mention of "steppers -/+ para insumos" for this form — camera
  upload for the receipt field was already in place from the earlier
  receipt-attachment slice, so that part of PLAN.md's requirement needed
  no further work here.
- **The "+ OS" global FAB (mentioned in PLAN.md §5.1 under the mobile
  bottom nav) is still not built.** The nav-shell slice deferred it
  specifically until this bottom-sheet redesign existed; now that it
  does, building a *global* FAB (reachable from any page, not just
  `WorkOrdersPage`) would still need a way for `App.vue` to trigger
  `WorkOrdersPage`'s own `openNewForm` across routes — e.g. a shared
  store/event bus, or moving the sheet itself up into `App.vue`. That's
  a real scope increase on its own and still isn't needed to satisfy
  this slice's actual goal (the form's presentation style), so it's left
  as an explicitly separate, not-yet-scheduled piece of backlog rather
  than folded in here.
- Existing tests were adjusted for the new interaction model (opening the
  sheet before interacting with the form) rather than left to accidentally
  pass against stale assumptions; new tests cover open/close via all three
  affordances and the stepper's floor-at-1 behavior.
- No live-UI browser verification this slice (same disclosed limitation
  as every prior frontend-only slice) — relied on the updated/new test
  coverage plus a manual read of the breakpoint CSS.

## 2026-12-03 — Dynamic Asset form: additive, not exclusive, per category (PLAN.md §5.1)

Fourth and final Fase 2 slice — the last item from the original Fase 2
task list is now done.

- **PLAN.md's wording read as additive, by explicit user choice.** The
  literal text ("Marca/Modelo e Garantia para appliance/it_equipment;
  Odômetro para vehicle; Localização e Sub-ativos para building") could be
  read as exclusive per-category field sets. That reading conflicts with
  real usage already baked into this app: a `vehicle` asset obviously has
  a brand/model too (the Almanac slice's own tests already use "Toyota" /
  "Corolla" on a vehicle-category asset), and `location_id` is broadly
  useful for any asset regardless of category (e.g. an `appliance` living
  in "Laundry room"). Hiding fields that already hold — or could usefully
  hold — real data would be a user-facing regression, not a simplification.
  Flagged this tension explicitly and asked; the user chose the additive
  reading: brand/model, warranty, location, parent asset, and the
  financial fields stay available for *every* category, exactly as before.
- **The one field that's genuinely category-specific without being useful
  elsewhere: the meter/odometer pair** (`current_meter`/`meter_unit`).
  These are now hidden by default outside `category === "vehicle"`, with
  the label itself switching to "Odometer reading/unit" for vehicles (vs.
  the generic "Current meter reading/Meter unit" elsewhere) — the one
  piece of PLAN.md's wording that doesn't conflict with existing usage,
  since a meter reading on, say, a `building` asset is a real edge case,
  not the common case.
- **Never hides data that's already there**: `showMeterFields` is true
  whenever `category === "vehicle"` *or* either meter field is already
  non-empty — so editing an older asset from a non-vehicle category that
  already has a meter value set shows the fields immediately, same
  principle as the "additive" choice above applied to the one field that
  does get hidden.
- **"+ Track a meter reading" toggle** for the hidden-by-default case
  (non-vehicle, no existing value) — covers the legitimate edge case (e.g.
  a generator categorized as `other` with an hour meter) without making
  the field permanently invisible outside `vehicle`. Resets to hidden on
  form reset/entering edit mode on a different asset, same as the other
  per-asset form state.
- **No changes to `WorkOrdersPage` or the Almanac's meter display** — this
  slice only touches the Asset create/edit form itself (`AssetsPage.vue`).
- No live-UI browser verification this slice (same disclosed limitation
  as every prior frontend-only slice) — relied on the updated/new test
  coverage (default-hidden, shown for vehicle, toggle reveal, and the
  "never hide existing data" edit-mode case) plus a manual read of the
  component.

## 2026-12-03 — `GET /api/budget/summary` (PLAN.md §4.2.A)

First Fase 3 slice — backend-only, same "foundation before UI" order
already used for `ForecastService` back in Fase 1. The user picked this
over starting with the TCO/fadiga indicators, which remain independent
backlog for a later slice.

- **No `FinancialService` module** — same as `ForecastService`, the
  "service" named in PLAN.md is just a set of functions in
  `app/routers/budget.py` (`_asset_capex`, `_plan_effective_cost`, plus
  the query/aggregation in `get_budget_summary`), not a separate class or
  module layer. This project has never had a `services/` directory; this
  slice doesn't start one unilaterally.
- **"Sem estimativa" is a signal, not a silent zero**: an active asset
  missing `useful_life_months` or any usable value, and an active
  (time-cadenced) plan with neither `estimated_cost` nor preventive
  history, are both excluded from their respective sums *and* named in
  `assets_without_estimate`/`plans_without_estimate` — directly satisfying
  PLAN.md's completion criterion ("itens sem estimativa devidamente
  sinalizados"), with names rather than bare counts so a future UI slice
  doesn't need another endpoint just to say *which* items need attention.
- **Meter-only plans are excluded from `opex_prev` without being
  flagged.** A plan with no `interval_months` has no monthly cadence to
  amortize an estimate against — that's a structural non-applicability,
  not a data gap, so it doesn't belong in the "sem estimativa" list
  alongside plans that really are missing data.
- **`buffer_opex` and `opex_prev` are both scoped to active assets only**,
  same as `capex_mensal` and the existing `ForecastService` query. PLAN.md's
  formulas don't spell out an active-only filter for every term, but a
  retired/sold asset's historical corrective costs don't inform *future*
  budgeting, and the rest of this app already treats "active" as the
  implicit scope for anything forward-looking.
- **Rounding to cents happens once, at response assembly** (`_round`,
  `ROUND_HALF_UP`), applied to each category's three components and to the
  three grand totals independently — not by rounding every intermediate
  per-asset/per-plan contribution before summing, which would compound
  rounding error across many small items.
- **Tests use a before/after delta on the aggregate, not an absolute
  value.** `tests/conftest.py` builds one shared SQLite file for the whole
  test session (no per-test reset — confirmed by reading it before writing
  these tests), and this endpoint sums across *all* active assets/plans/
  work orders regardless of which test created them. Every
  `test_budget.py` test snapshots the summary immediately before creating
  its own data and asserts only the *difference*, which is correct
  regardless of execution order or what other test files have already
  inserted — the same shared-DB constraint the existing forecast tests
  work around differently (by looking up a specific item's `id` in a list
  response, which isn't available here since this endpoint returns one
  aggregate object, not a list).
- **No migration needed** — pure read-only aggregation over existing
  columns, no schema change.
- **No frontend yet.** The Budget page, the 12-month cash-flow forecast
  endpoint, and the history endpoint are separate, not-yet-scheduled Fase
  3 slices.

## 2026-12-03 — Per-asset TCO/fatigue indicators (PLAN.md §4.3)

Second Fase 3 slice, chosen over the forecast/history endpoints. Backend
computed properties plus a small frontend display, in both the Assets
table and the Asset Almanac — the user's own framing of this slice when
picking it.

- **Computed properties on the `Asset` model, exposed on the existing
  `schemas.Asset`** — not a separate endpoint or response schema. PLAN.md
  §2.4 names `monthly_capex_provision` specifically as its own worked
  example of this pattern (model `@property` + Pydantic
  `from_attributes=True`), and §4.3 itself says these are calculated "na
  ficha de cada Asset" — i.e. wherever an Asset already renders, not a
  dedicated analysis endpoint. This differs from `MaintenancePlanForecast`
  (where `next_due_at`/`next_due_meter` live on a *separate* schema used
  only by `/api/forecast`) — that precedent didn't apply here because
  there's no separate "Asset analysis" listing endpoint planned; the
  Assets table and Almanac both already consume plain `GET /api/assets`.
- **`monthly_capex_provision` now the single source of truth for the
  CAPEX term**: the budget summary slice's private `_asset_capex()`
  function was deleted and `app/routers/budget.py` now calls
  `asset.monthly_capex_provision` directly — exactly the "única fonte de
  verdade" §2.4 asks for, and the kind of iterative refactor across slices
  this project's practice already expects.
- **Deliberately *not* rounded at the property level** (unlike the other
  three — see below) — `monthly_capex_provision` feeds the budget
  summary's sum across every active asset, which rounds once at the end
  (see the previous slice's entry). Rounding here too would mean
  double-rounding before that sum, compounding error across many assets
  for no benefit (the raw Decimal is still precise to the cent once
  divided evenly, and the frontend already formats every money field with
  `.toFixed(2)` itself regardless of what the backend sends).
- **`tco`/`pct_life_used`/`fatigue_index` *are* rounded to 2 decimals in
  the property itself** — unlike `monthly_capex_provision`, none of these
  three feed into any further aggregation anywhere in this codebase, so
  there's no compounding-rounding concern, and rounding up front avoids a
  long repeating-decimal string in the JSON response. `replacement_alert`'s
  threshold checks run against this already-rounded `fatigue_index`/
  `pct_life_used` — a negligible precision trade-off (a value exactly on
  a rounding boundary could flip which side of 0.30/0.50/50% it lands on)
  accepted for simplicity in a household app, not a line financial
  statements get audited against.
- **Every "no data" case returns `None`, never a silently-assumed
  default** — `tco` is `None` without `purchase_value` (not "treat it as
  0"), `pct_life_used` is `None` without both `purchase_date` and
  `useful_life_months`, `fatigue_index` is `None` without a usable
  `V_base`. Same "don't mask missing data" philosophy as the budget
  summary's `assets_without_estimate` list, just expressed per-field
  instead of as a separate flagged-names list (there's no aggregate here
  to protect from being silently skewed).
- **`replacement_alert` reuses the existing `status-badge` CSS classes**
  (`status-due_soon` for "warning", `status-overdue` for "critical") on
  both the Assets table (a new compact "Alert" column) and the Almanac
  page's header card — no new badge styling introduced, same visual
  language as the forecast due/overdue badges.
- **Assets table gets only the compact badge, not the three raw
  numbers** — adding `tco`/`pct_life_used`/`fatigue_index` as three more
  columns to an already-dense table was judged not worth the clutter; the
  Almanac page (the asset's actual "ficha") is where the full numbers are
  shown, matching the missing-supply-alert precedent (ForecastPage got a
  compact flag/column too, not the full underlying data).
- **No migration** — pure computed properties over existing columns.
- No live-UI browser verification this slice (same disclosed limitation
  as every prior frontend-touching slice) — relied on the new backend
  test file (`test_asset_financial_indicators.py`, 15 tests covering each
  property's formula, fallback, and None cases) plus a manual curl
  round-trip confirming the exact math end to end, and the updated
  frontend test coverage for both display locations.

## 2026-12-03 — `GET /api/budget/forecast` (PLAN.md §4.2.B)

Third Fase 3 slice, chosen over the history endpoint and the Budget page
itself — backend-only, completing the financial "engine" before any UI for
it, same framing the user used when picking this slice.

- **Per-occurrence response, not just a monthly lump sum.** PLAN.md's own
  completion criterion for this endpoint is identifying months with a
  pile-up of due dates, which a single rounded total per month can't show
  on its own — each `BudgetForecastMonth.due` entry names its plan/asset
  and cost individually, with `total` as a convenience sum of that same
  list, not a separately-computed figure.
- **Bare list response (`list[BudgetForecastMonth]`)**, matching the
  pre-existing `/api/forecast` endpoint's convention rather than wrapping
  it in an envelope object — consistent with how this codebase already
  shapes list-of-projections endpoints.
- **Reuses `_plan_effective_cost` and `_round` from the budget-summary
  slice** rather than duplicating the three-tier estimate fallback — same
  "sem estimativa" semantics (`has_estimate: bool`) as `opex_prev`, just
  flagged per-occurrence here (each occurrence already names its own
  plan) instead of via a separate names list, since there's no single
  aggregate to protect from being silently skewed.
- **An overdue plan gets exactly one catch-up entry, clamped to the
  current month** (`occurrence = max(next_due_at, today)`), not one entry
  per missed historical interval. Performing a plan once resets its cycle
  regardless of how overdue it was — generating, say, five retroactive
  entries for a plan that's 15 months overdue on a 3-month cadence would
  overstate the actual expected disbursement.
- **Same exclusions as `opex_prev`, for the same reasons**: meter-only
  plans (no `interval_months`, so no calendar cadence to project) and
  plans with `next_due_at is None` (never performed) are excluded from
  the forecast entirely, not flagged — and the forecast is scoped to
  active assets only, same as every other budget endpoint.
- **`months` is bounded (`Query(12, ge=1, le=60)`)** — unbounded would let
  a caller request an arbitrarily long walk-forward loop per plan; 5 years
  comfortably covers any realistic planning horizon for a household app.
- **Tests filter by `maintenance_plan_id` across the full response**,
  immune to the shared-session-DB contamination that forced the
  budget-summary tests into a before/after delta strategy — each
  occurrence already names its own plan, same pattern the pre-existing
  `/api/forecast` tests already use, so no delta was needed here.
- **No migration** — pure read-only projection over existing columns.
- No frontend yet — the Budget page and the history endpoint remain
  separate, not-yet-scheduled Fase 3 slices.

## 2026-12-04 — `GET /api/budget/history` (PLAN.md §4.2)

Fourth and final backend Fase 3 slice, chosen over the Budget page itself —
same "engine before UI" ordering as the previous two slices. Only the
Budget page (frontend) remains for Fase 3.

- **`realized` includes *all* assets, not just active ones** — a
  deliberate asymmetry with every other budget endpoint in this router.
  `capex_mensal`/`opex_prev`/`buffer_opex`/the forecast are all
  forward-looking and scoped to active assets, but `realized` is a
  historical record of money actually spent; a retired asset's past
  work-order costs happened regardless of its current status and still
  belong in "what did we actually spend this period".
- **`estimated` uses *today's* recommended monthly rate, not a historical
  one.** This app has no snapshot of what the asset/plan roster looked
  like as of some past date, so reconstructing "what would the recommended
  budget have been back then" isn't possible without a schema change. The
  current rate (via `get_budget_summary`) scaled by the period's length is
  the best available proxy — accurate for recent/stable periods, less so
  for a period from years ago if the asset portfolio has changed a lot
  since. Documented here rather than silently assumed.
- **Period length uses a 30.44-day average month**
  (`(period_end - period_start).days + 1) / 30.44`), not a calendar month
  count — this lets `from`/`to` be any arbitrary date range (not
  necessarily month-aligned) and still scale the monthly rate
  proportionately, consistent with this app's general "approximate is
  fine, rounds happen once" philosophy for budget math.
- **`from`/`to` are required query params, no defaults.** Unlike
  `forecast`'s `months` (which has an obvious forward-looking default of
  12), there's no equally obvious default historical window — the caller
  picks the period being analyzed.
- **400 on `to < from`**, checked in the route handler (the one budget
  endpoint that validates its own query params beyond FastAPI's built-in
  `Query` constraints) — an inverted range has no sensible interpretation
  worth silently coercing.
- **Tests avoid the shared-session-DB contamination problem with a
  "quarantined" date range** (all of 1999) for `realized`-focused
  assertions, since no other test in the suite creates work orders dated
  that far in the past — simpler than either the before/after delta
  (`test_budget.py`) or per-id filtering (`test_budget_forecast.py`)
  strategies used elsewhere, and unique per-test categories isolate the
  `estimated` assertions (which necessarily reflect *today's* data, so
  can't use the quarantine trick) from other tests' categories.
- **No migration** — pure read-only aggregation over existing columns.
- No frontend yet — the Budget page remains the one open Fase 3 item.

## 2026-12-04 — Budget page (PLAN.md §4.2/§6), completing Fase 3

The last Fase 3 slice: a frontend page consuming the three backend
endpoints built across the previous four slices.

- **No chart library added.** PLAN.md §5.2 suggests Chart.js/ApexCharts as
  *examples* ("ex:"), not a requirement, and this project has never had a
  charting dependency. A single 12-bar column chart doesn't justify
  introducing one — it's built as plain HTML/CSS (flexbox bars, height set
  via inline `%`, no SVG/canvas), following the dataviz skill's form/color/
  interaction guidance directly rather than through a library: one hue
  (`--accent`, validated against the white surface via
  `validate_palette.js` — passes all checks), a direct label on only the
  tallest bar ("label selectively, never every point"), a hover/focus
  tooltip per bar (keyboard-reachable via `tabindex`, not mouse-only), and
  a plain-table fallback toggle so every value stays reachable without
  hovering at all (the accessibility floor the skill requires regardless
  of whether a charting library is used).
- **Tooltip shows which plans are due, not just the total.** PLAN.md's own
  stated purpose for the forecast endpoint is "identificando meses com
  acúmulo de vencimentos" — a bar's height alone shows *that* a month is
  expensive, not *why*; the tooltip (and the table-view fallback) names
  the actual asset/plan pairs behind that total, which is the whole point
  of building a per-occurrence endpoint instead of a bare monthly sum back
  in the forecast slice.
- **"Fundo de Reposição" = `capex_mensal`; "Fundo de Manutenção" =
  `opex_prev + buffer_opex` combined**, matching PLAN.md §4.2's own
  two-fund split literally (not three separate numbers) — the preventive/
  corrective-buffer breakdown is still shown as secondary text under the
  Maintenance fund tile, so no precision is lost, just de-emphasized
  relative to the two-fund headline.
- **"Sem estimativa" items get their own warning banner** (reusing the
  amber `--due-soon` color family via a new `.warning-banner`, modeled on
  the existing red `.error-banner`), listing `assets_without_estimate`/
  `plans_without_estimate` by name — directly satisfying Fase 3's
  completion criterion ("itens sem estimativa devidamente sinalizados na
  UI"), which no earlier slice's frontend work had surfaced yet since
  `budget/summary` had no UI consumer until now.
- **`budget/history` has no UI on this page.** PLAN.md §6's three Budget
  page bullets (recommended-contribution card, 12-month chart, per-asset
  TCO/fatigue indicators) don't mention it, and the per-asset indicators
  bullet was already satisfied by the Assets table/Almanac page back in
  the TCO/fatigue slice — re-showing them here would be duplication, not
  a gap. `history` stays API-only until a concrete UI need for it shows up.
- **No live-browser verification this slice** (same disclosed limitation
  as every prior frontend-touching slice — no Playwright or browser tool
  available in this environment) — relied on `npm run test` (10 new tests
  in `BudgetPage.test.js`, covering the fund split, by-category table, the
  warning banner, empty states, per-bar accessible labels, the
  single-max-bar direct label, and the table-view toggle) plus `npm run
  build` to confirm it compiles, and fixed `App.test.js`'s hardcoded
  nav-link count (7 → 8) for the new `/budget` entry.
- **No migration** — pure frontend slice, no schema change.

## 2026-12-04 — PWA support (PLAN.md §6, Fase 4)

First Fase 4 slice, chosen over the iCalendar feed, active notifications,
and the Annual Review Assistant — all independent. The user picked this
one first.

- **`vite-plugin-pwa` with the default `generateSW` strategy** — this
  project has no existing service-worker code to hand-write, and
  `generateSW` (workbox precaching the build's own output) is the
  zero-maintenance default: add/remove a static asset and the precache
  list regenerates itself on the next build, no manual manifest to keep
  in sync.
- **Only static assets are precached, deliberately excluding `/api/*`.**
  PLAN.md §6 itself scopes this task to "cache de assets estáticos", and a
  household maintenance/budget app showing a stale cached balance or an
  out-of-date forecast while silently appearing current would be worse
  than simply failing to load data offline. `workbox.globPatterns` is
  scoped to the build output's own file extensions
  (`js,css,html,svg,png,ico`); no `runtimeCaching` entries were added for
  the backend API (which also lives on a different origin/port in dev and
  typically in production too, so workbox's default same-origin precache
  wouldn't reach it anyway even unconfigured).
- **`registerType: "autoUpdate"`**, not `"prompt"` — this app has no "a
  new version is available, reload?" UI, and building one just for this
  wasn't judged worth it for a single-user household tool. Auto-update
  means a newly opened tab silently picks up the latest build, same
  practical effect as a normal (non-PWA) hard refresh already has today.
- **New icon**: a simple flat house glyph (white) on the existing
  `--accent` blue (`#2563eb`), generated from two small hand-written SVGs
  (`frontend/public/icon.svg` for standard/favicon/apple-touch-icon use,
  `icon-maskable.svg` with extra inset padding for Android's maskable
  safe zone) rasterized via Inkscape to the three PNG sizes a manifest
  needs (192, 512, and a maskable 512) plus a 180×180 `apple-touch-icon`.
  No design tool or new asset pipeline — this was a one-time generation
  step; regenerate the same way (edit the SVG, re-run Inkscape at the
  same sizes) if the icon ever needs to change.
- **`theme_color`/`background_color`/`apple-touch-icon` link added
  directly to `index.html`**, not left to the plugin's own HTML
  auto-injection for everything — the plugin injects the manifest link
  and registers the service worker automatically, but the
  `apple-touch-icon` link and `<meta name="theme-color">` tag were added
  explicitly so they're visible in source and work the same in `npm run
  dev` too (where the PWA plugin itself is inert by default).
- **New devDependency, not a runtime one** — `vite-plugin-pwa` (and the
  `workbox-build`/`workbox-sw` it uses internally) only run at build time
  to generate `sw.js`/`manifest.webmanifest`; nothing from the plugin
  itself ships inside the app's own bundle.
- **`npm audit` gained a few new moderate-severity entries** (via
  `workbox-build`'s own `glob`/`minimatch`, and `js-beautify`/
  `editorconfig` pulled in by `@vue/test-utils`'s existing `js-beautify`
  dependency, which this install's resolution bumped into range) — all
  build-time/dev tooling, never shipped to the browser, same threat model
  already accepted for the pre-existing deferred esbuild dev-server
  advisory. The pre-existing *critical* `tinypool` advisory (via
  `vitest@2.1.9`) was confirmed unchanged by this install (`git diff` on
  `package-lock.json` shows no `tinypool` entry touched) — not introduced
  by this slice, stays bucketed with the already-deferred Vite major
  upgrade.
- **No live-browser verification this slice either** (same disclosed
  limitation) — relied on `npm run build` (inspected the generated
  `manifest.webmanifest`, `dist/index.html`'s injected tags, and `sw.js`'s
  precache list directly to confirm no `/api/*` entries), `npm run dev`
  to confirm the dev server still serves normally with the plugin
  installed, and `npm run test` (138/138, unchanged — this slice touches
  no Vue components, only build config and static assets).
- **No migration** — frontend build tooling only.

## 2026-12-04 — iCalendar feed (PLAN.md §6, Fase 4)

Second Fase 4 slice, chosen over the Annual Review Assistant and Active
Notifications — the latter needs an external-channel decision (Telegram/
Discord/ntfy/e-mail) before it can even be scoped, so it was deliberately
left for later.

- **Hand-rolled ICS generation, no new dependency.** The feed only needs
  simple all-day `VEVENT`s with a handful of fields — not recurring rules,
  timezones, attendees, or any of the richer RFC 5545 surface a library
  like `icalendar` exists for. Escaping (`_ics_escape`) and line folding
  (`_fold_line`) are the two correctness-sensitive parts of the spec this
  endpoint actually touches, both implemented directly and covered by
  tests, rather than adding a dependency for a ~110-line file.
- **One occurrence per item, not a recurring `VEVENT` with an `RRULE`.**
  A `MaintenancePlan.next_due_at` shifts by exactly how early or late a
  `WorkOrder` was actually logged, not by a fixed cadence from a single
  anchor date — the same reasoning already applied to the budget
  forecast's overdue-clamping behavior. Since Google/Apple Calendar
  periodically re-poll a subscribed `.ics` URL, each refetch simply
  reflects today's current `next_due_at`/`warranty_expiry_date` rather
  than trying to predict a cadence that may not hold. UIDs are stable per
  plan/asset (`maintenance-plan-{id}`, `asset-warranty-{id}`) specifically
  so a refetch *updates* the same calendar entry instead of creating a
  duplicate.
- **Same exclusions as every other budget/forecast endpoint**: meter-only
  plans and plans never performed have no `next_due_at` and are excluded
  (not flagged — same structural-non-applicability reasoning as
  `opex_prev`); both plans and warranty dates are scoped to active assets
  only, consistent with every other forward-looking endpoint in this app.
- **No new authentication.** This app has never had any auth layer
  anywhere (self-hosted, LAN-only, single-household use, confirmed by
  grepping for auth-related code before writing this slice) — the feed is
  exactly as unauthenticated as every other endpoint, not a new gap
  introduced by this one.
- **Tests search the raw feed text for a specific `UID:` line** rather
  than using a delta or an id-filtered list response — this endpoint
  returns a flat text blob, not structured JSON, so there's no "look up my
  item by id" available the way `budget/forecast`'s tests do; searching
  for the exact stable `UID` string (which already encodes the item's own
  id) is equally immune to the shared-session-DB contamination problem,
  just adapted to a text format instead of JSON.
- **No migration** — pure read-only projection over existing columns.
- No frontend UI for this — subscribing is a one-time action done
  directly in the user's calendar app via the URL in the README, not
  something this app's own UI needs to surface.

## 2026-12-03 — Annual Review Assistant (PLAN.md §6, Fase 4)

Third Fase 4 slice, chosen over Active Notifications — the latter still
needs an external-channel decision (Telegram/Discord/ntfy/e-mail) and
credential storage before it can be scoped, so it stays deferred.

- **No backend changes at all.** The existing `GET /api/assets` and
  `PUT /api/assets/{id}` already expose and accept everything this slice
  needs (`replacement_value`, `useful_life_months`); this is a
  frontend-only batch-edit UI on top of them.
- **Every save sends the full asset payload, not a partial patch.**
  `routers/assets.py`'s `update_asset` does
  `for field, value in payload.model_dump().items(): setattr(asset, field, value)`
  against the complete `AssetUpdate` schema — there is no PATCH semantic.
  The page's `saveAll()` therefore spreads the currently-loaded asset
  object and overrides only the two edited fields, rather than sending a
  `{replacement_value, useful_life_months}`-only body that would silently
  null out every other column.
- **Saves run sequentially (`for...of` + `await`), not via `Promise.all`.**
  PLAN.md's own completion criterion for this feature is "sem conflitos de
  gravação no SQLite"; a once-a-year batch action has no latency pressure
  that would justify firing concurrent writes at the same SQLite file, so
  the lowest-risk option (one write at a time) was chosen outright instead
  of adding any new locking/retry logic.
- **Only active assets are shown, including ones with no
  `replacement_value`/`useful_life_months` set yet** — this is deliberately
  also the UI for filling in missing data for the first time, not just
  correcting existing values.
- **No automatic inflation-adjustment helper** (e.g. "bump every
  `replacement_value` by X%") — out of scope per PLAN.md's literal wording
  for this task, which describes a manual review/edit pass, not an
  automated repricing tool. Can be added later as a separate, explicitly
  opt-in action if ever requested.
- **Desktop/tablet grid vs. mobile sequential card reuses existing CSS
  verbatim** — `.review-table`/`.review-cards` mirror the
  `.timeline-table`/`.timeline-cards` breakpoint pattern byte-for-byte, and
  the mobile card itself reuses `.timeline-entry`/`.timeline-entry-header`
  directly rather than introducing new card styling.
- **No migration** — no schema change, pure frontend slice.
- **No live-browser verification this slice either** (same disclosed
  limitation) — relied on `npm run test` (148/148, including 10 new tests
  for this page) and `npm run build`. The PR description includes a manual
  validation roteiro so this can be clicked through directly.

## 2026-12-04 — Weekly Active Notifications, e-mail channel first (PLAN.md §6, Fase 4)

Final Fase 4 slice. PLAN.md names Telegram/Discord/ntfy or e-mail as
options for the webhook/notification channel; the user chose e-mail
(SMTP) for this slice, with Telegram explicitly planned as a second
channel later — so the design leaves a seam for that without building it
now.

- **In-process APScheduler, not a separate worker/cron process.** The
  app is a single self-hosted FastAPI process already (no existing
  task-queue/worker infra) — `BackgroundScheduler` running inside the
  same process via a `lifespan` handler in `main.py` is the simplest
  option that satisfies "Tarefa agendada semanal" without adding a new
  deployable component. A `NOTIFICATIONS_ENABLED=0` env var exists so a
  multi-worker deployment can disable the job on all but one worker, to
  avoid firing it N times.
- **Reuses `GET /api/forecast`'s logic directly** (`routers/forecast.py`'s
  `get_forecast(db)`, called as a plain function the same way
  `budget.py`'s `get_budget_history` already reuses `get_budget_summary`)
  rather than duplicating the overdue/due_soon/meter logic — the weekly
  e-mail and the in-app badge must never disagree about what counts as
  due.
- **Silent when there's nothing to report.** `build_weekly_summary_text`
  returns `None` when there are no overdue/due_soon plans and no missing
  supplies, and the job sends nothing in that case — a weekly "all clear"
  e-mail trains the user to ignore it, defeating the point of an active
  notification.
- **One small seam for the already-planned second channel, not a
  generic plugin system.** `_send_email` is the one channel implemented
  now; `send_weekly_notification` calls it directly. Adding Telegram
  later means adding a `_send_telegram` function (its own env-var gate,
  same "skip silently if unconfigured" shape) and calling it alongside
  `_send_email` — no abstract `NotificationChannel` interface/registry
  was built for a single current implementation, per the project's
  standing "don't build for hypothetical future requirements" practice;
  the user's stated plan to add Telegram is noted here so the shape stays
  consistent when that happens.
- **Credentials live in env vars only** (`SMTP_HOST`/`PORT`/`USERNAME`/
  `PASSWORD`/`FROM`/`TO`/`USE_TLS`), never in the database or a config
  file committed to the repo — same posture as every other
  secret-shaped setting in this app (`DATABASE_URL`, `CORS_ORIGINS`).
- **No new authentication/authorization** — this remains a self-hosted,
  single-household, no-auth app; the scheduled job runs with the same
  trust level as any other in-process code path, not a new privileged
  surface.
- **Pure functions over DB-coupled ones where it matters for testing.**
  `build_weekly_summary_text` takes a plain list of forecast items (no DB
  session) specifically so it can be unit-tested with hand-built
  fixtures, independent of the shared-session test database every other
  router test contends with (`QUARANTINE_START`-style tricks weren't
  needed here as a result). `_send_email` is tested by monkeypatching
  `smtplib.SMTP` — no real network call in the test suite.
- **No migration** — no schema change; this slice adds a new module
  (`app/notifications.py`), a dependency (`apscheduler`), and a
  `lifespan` handler in `main.py`.
- **Confirmed inert under pytest**: `tests/conftest.py` instantiates
  `TestClient(app)` without a `with` block everywhere in this suite,
  which per Starlette/FastAPI's `TestClient` never sends ASGI lifespan
  events unless used as a context manager — so the scheduler never
  starts during `pytest` regardless of `NOTIFICATIONS_ENABLED`, without
  needing any test-only flag to suppress it.
- **No live e-mail delivery verified this slice** — no SMTP server
  available to test against end-to-end. Verified instead via: the full
  automated test suite (`_send_email` tested via a mocked `smtplib.SMTP`,
  asserting `starttls`/`login`/`send_message` calls and the TLS-disabled
  path), and a manual throwaway-server boot (migrated DB,
  `uvicorn app.main:app`) confirming the app starts and shuts down
  cleanly with the scheduler enabled, and that `/api/health` and
  `/api/forecast` keep responding normally.

## 2026-12-04 — Fase 5 design system: port tokens, don't adopt Tailwind

The user had an external AI UI tool produce a candidate design system
("Meadow & Paper" — warm olive/amber palette, `Fraunces`/`Geologica`/
`Red Hat Mono` type, pill shapes) as static Tailwind-CDN HTML mockups
under `.ds/` (gitignored, not part of the repo — the mockups are
reference models only and will be deleted once their styles are ported
into the real Vue app).

- **Decision: do not add Tailwind CSS as a build dependency.** The
  mockups use Tailwind utility classes directly in markup, which would
  make porting them nearly copy-paste — but the app already has a
  working, small, single-file CSS-vars system
  (`frontend/src/style.css`) with named component classes
  (`.review-table`, `.budget-chart-bar`, `.stat-tile`, etc.) shared
  across pages. Adopting Tailwind means a second styling paradigm
  living alongside that system, plus a new build-pipeline dependency
  (PostCSS/content-scanning config) — for an app that has deliberately
  stayed dependency-light everywhere else in this project (hand-rolled
  iCalendar generation, no chart library for the Budget page, etc.).
  The DS's tokens (colors, type scale, spacing, radii, motion curves)
  get ported in as more CSS custom properties instead, and each DS
  component pattern (button, card, chip, input, drawer) gets translated
  into a named CSS class by hand — a bounded, one-time cost, not an
  ongoing one.
  - **Tradeoffs weighed:**
    - *Against adopting Tailwind* — no new build dependency; one
      styling paradigm instead of two; the existing CSS-var convention
      already gives most of a token system's consistency benefit; no
      risk of inheriting the mockups' production-unsafe Tailwind Play
      CDN usage into the real build.
    - *Cost of not adopting it* — translating ~5-6 DS component
      patterns from Tailwind utility markup into hand-written classes is
      extra upfront work (one-time); no structural guardrail against an
      off-scale spacing/color value creeping in later (relies on
      self-discipline, same as today); slightly slower iteration for
      one-off layout tweaks going forward (a new class/var vs. an
      inline utility).
  - On balance, judged not worth it for a small, single-maintainer,
    slowly-growing app that already has a working convention.
- **Two gaps found in the DS mockups must be preserved, adapted to the
  new visual style, not dropped:**
  - **No "overdue" status color appears anywhere in any of the 16
    mockup files** (confirmed by grep — the `error`/`error-container`
    tokens are declared in every file's Tailwind config but never
    actually applied to an element). Overdue-wins-over-everything-else
    is the app's core alerting behavior (`PLAN.md` §4.1) — this state
    needs its own deliberate visual treatment under the new palette,
    it wasn't handed over by the tool.
  - **The Budget page mock replaces the existing validated 12-month
    disbursement bar chart** (built with the dataviz skill: validated
    palette, hover tooltips, table-view fallback) **with a flat list of
    upcoming items.** The chart stays — it satisfies `PLAN.md` §4.2.B's
    own completion criterion — restyled to the new palette, not
    replaced by the simpler list.
- **Other mismatches noted at the time** (nav breakpoints, fonts, Assets
  layout) **were resolved in the Fase 5 roadmap decision below** — see
  that entry instead of treating this bullet as still open.

## 2026-12-04 — Fase 5 roadmap: nav, fonts, i18n library, export formats

Follow-up to the Tailwind decision above, made while writing the Fase 5
section of `PLAN.md` (§6). Resolves the mismatches that entry had left
open, plus two new library choices.

- **Navigation: unify mobile and tablet on hamburger + drawer.** Tablet
  (768-1024px) already has this pattern in `style.css`; mobile's bottom
  nav bar is replaced by the same drawer, under one navigation
  breakpoint (`max-width: 1024px`) instead of three separate nav
  containers. `768px` stays as the **content-layout** breakpoint it
  already is elsewhere in the file (`.timeline-table`/`.timeline-cards`,
  `.review-table`/`.review-cards`, the WorkOrder bottom sheet) — nav
  pattern and content layout are independent axes, not the same
  breakpoint doing double duty.
- **Fonts/icons: keep loading from Google Fonts CDN, don't self-host**
  (reverses the previous entry's "should self-host instead" note — the
  user explicitly chose to keep the CDN dependency as-is, same as the
  mockups). Consequence to document in the README alongside the
  existing PWA paragraph: the app now depends on
  `fonts.googleapis.com`/`fonts.gstatic.com` at runtime for its custom
  typography; without connectivity (e.g. the installed PWA opened
  offline with no prior browser HTTP cache of those font files), it
  falls back to the system font stack — layout and function are
  unaffected, only the typography looks generic. This is consistent
  with the already-existing decision not to let the service worker
  precache anything outside the local static build (no `runtimeCaching`
  for `/api/*` either) — third-party origins were never going to be
  precached regardless.
- **i18n library: `vue-i18n`**, not a hand-rolled dictionary + `Intl`.
  Chosen over hand-rolling because pluralization/interpolation rules are
  exactly the kind of "many subtle rules" problem this project has
  already decided not to reinvent elsewhere (same reasoning as adding
  `apscheduler` instead of a hand-written scheduler loop). `en-US` and
  `pt-BR` ship first; both have simple two-form pluralization, so this
  would have been tractable by hand too — the deciding factor was
  avoiding reinventing a well-solved problem, not necessity.
- **PDF export library: WeasyPrint**, not ReportLab. Chosen because the
  PDF report needs to look like the DS (`PLAN.md` §6 Fase 5) —
  WeasyPrint renders real HTML/CSS, so the report can reuse the same
  color/font tokens as the web UI directly, and stays easy to keep in
  sync if the DS changes later. Cost accepted: WeasyPrint needs native
  libraries (Pango, Cairo, GDK-Pixbuf) that `python:3.12-slim`
  (`backend/Dockerfile`'s base image) doesn't have — an `apt-get
  install` layer needs adding there, and the equivalent system packages
  need documenting in the README for anyone running the backend outside
  Docker. ReportLab (pure Python, no native deps) was the alternative,
  rejected because matching the DS's look by hand-coding drawing
  commands is more work and drifts out of sync with the web UI over
  time.
- **XLSX export: `openpyxl`** (new dependency, pure Python, no native
  libs) — hand-rolling the `.xlsx` zipped-XML format isn't reasonable,
  unlike the iCalendar feed's plain-text format. **CSV/zip export**: no
  new dependency — Python's stdlib `csv` and `zipfile` cover a one-file-
  per-section archive with no need for a library.
- **No migration, no code yet** — this and the Tailwind entry above are
  both documentation for the Fase 5 roadmap written into `PLAN.md`;
  implementation starts in a separate slice/PR.

## 2026-12-04 — Fase 5 Tarefa 1: port design tokens (colors, type, spacing, radii, motion)

First Fase 5 implementation slice. Scope deliberately kept to the token
layer plus the few global rules that automatically pick it up — not a
page-by-page visual rewrite (that's Tarefas 2-4).

- **Color values updated in place, same variable names.** Every existing
  component class already consumes `var(--accent)`, `var(--overdue)`,
  etc. by name — so updating only the `:root` values re-themes the whole
  app without touching a single component selector. `--accent` → DS
  `primary` (`#33450d`, olive); `--border` → DS `outline-variant`
  (`#c6c8b8`); `--muted` → DS `on-surface-variant` (`#45483c`); page
  background (`body`) → DS `surface` (`#fafaf5`, was `#f5f6f8`). Two new
  vars added for reuse: `--surface` and `--surface-container-low`
  (`#f4f4ef`, used for the nav-active pill background, replacing a
  hardcoded light-blue `#eff4ff` that would have clashed with the new
  olive accent).
- **`--overdue`/`--due-soon`/`--ok` are NOT a straight copy of the DS's
  own `error`/`warning`/`success` trio.** Ran that trio
  (`#BA1A1A,#B26306,#2E6F40`) through the dataviz skill's
  `validate_palette.js` — it **fails** both CVD separation (worst pair
  ΔE 5.3) and the normal-vision floor (worst pair ΔE 12.9, below the
  15 floor). The DS mockups never actually applied `error` or `warning`
  to anything (confirmed in the earlier Tailwind-decision entry), so
  this pairing was never battle-tested by the tool that produced it.
  Tried keeping the app's existing due-soon amber (`#d97706`) instead of
  the DS's own warning value, paired with the DS's error red (`#BA1A1A`,
  for `--overdue`) and success green (`#2E6F40`, for `--ok`) — that
  combination **passes every check** (CVD separation, normal-vision
  floor, lightness band, chroma floor, contrast). `--unscheduled` moved
  off its old literal duplicate of `--muted` to the DS's own `outline`
  (`#76786b`), since a status badge (white text on a colored background)
  and a plain muted-text color have different contrast needs even though
  they happened to share one value before.
  - Contrast spot-checks (white text on each status color, the
    use every status badge needs): overdue 6.46:1, ok 6.06:1,
    unscheduled 4.50:1 — all comfortably clear 3:1. Due-soon (unchanged
    amber) sits at 3.19:1, which was already true before this slice —
    not a regression, and left for the dedicated accessibility-review
    slice (Tarefa 8) to address holistically rather than patched
    piecemeal here.
- **Typography, spacing, radii, and motion are defined as new CSS
  variables but NOT yet retrofitted into every existing rule** — that's
  intentionally deferred to the page-by-page redesign slices (Tarefas 3
  and 4), to keep this slice reviewable as "swap the token layer," not
  "rewrite the whole stylesheet at once." The one global rule added:
  `h1, h2, h3 { font-family: var(--font-display); }` and
  `body { font-family: var(--font-body); }` — both apply automatically
  to markup that already exists, no template changes needed, and give an
  immediately visible confirmation that the slice did something besides
  color.
- **Fonts/icons confirmed via Google Fonts CDN, not self-hosted** (per
  the Fase 5 roadmap decision) — added to `index.html` with
  `rel="preconnect"` hints, matching the DS mockups' exact font query
  string (only the weights the DS actually specifies). The offline
  consequence is documented in `README.md` next to the existing PWA
  paragraph.
- **PWA icons regenerated** (`frontend/public/icon.svg`,
  `icon-maskable.svg`, and their rasterized PNGs) with the new accent
  color (`#2563eb` → `#33450d`) via the same Inkscape CLI rasterization
  used when the icons were first created — otherwise the home-screen
  icon would still be the old blue after every in-app surface turned
  olive. `vite.config.js`'s manifest `theme_color`/`background_color`
  and `index.html`'s `<meta name="theme-color">` updated to match, same
  as the precedent already noted when the icons were first created.
- **No live-browser visual verification** — no browser/screenshot tool
  available in this environment. Verified via: `npm run test` (148/148,
  unchanged, since no component logic was touched — only CSS variables
  and two SVG files), `npm run build` (inspected the built
  `manifest.webmanifest` and `dist/index.html` directly to confirm the
  new colors and font `<link>` tags landed correctly), and the
  `validate_palette.js` contrast/CVD checks above in lieu of an eyeball
  pass.
- **No migration** — frontend-only, no backend changes.

## 2026-12-05 — Fase 5 Tarefa 2: unify mobile/tablet nav on hamburger + drawer

Second Fase 5 slice, per the roadmap decision above. Collapses the nav
shell's three breakpoint-selected containers (`top-nav`/`drawer`/`bottom-nav`)
into two (`top-nav`/`drawer`).

- **One navigation breakpoint (`max-width: 1024px`), not two.** The
  previous tablet-only drawer rule (`768px`-`1024px`) and the mobile-only
  bottom-nav rule (`<768px`) are merged: anything narrower than 1024px now
  gets the hamburger + drawer that tablet already had. `.bottom-nav` is
  removed from both `App.vue` and `style.css` — there's no longer a third
  nav container to toggle between.
- **768px is now exclusively the content-layout breakpoint** it already
  was for the Almanac timeline (`.timeline-table`/`.timeline-cards`), the
  Annual Review grid (`.review-table`/`.review-cards`), and the WorkOrder
  bottom sheet — none of those rules were touched, since they select
  content layout, not which nav container is visible. Nav pattern and
  content layout are now visibly independent axes in the CSS, not two
  concerns sharing one breakpoint by coincidence.
- **The bottom nav's `padding-bottom` clearance hack on `.app-shell`**
  (reserving space so content never sat under the fixed bar) is removed
  along with it — the drawer is an overlay, not a layout participant, so
  no replacement spacing is needed.
- **`App.test.js`** updated: the "separate top/drawer/bottom nav
  containers" test now asserts `.bottom-nav` doesn't exist instead of
  asserting it has 9 links; the drawer open/close/navigate-closes tests
  were already container-agnostic (they only ever exercised `.drawer`)
  and needed no changes.
- **No live-browser visual verification**, same disclosed limitation as
  every prior frontend-only slice — verified via `npm run test` (148/148)
  and `npm run build`, plus a manual read of the merged breakpoint CSS.
- **No migration** — frontend-only, no backend changes.

## 2026-12-05 — Fase 5 Tarefa 3: redesign Assets as a card grid

Third Fase 5 slice. Replaces the Assets page's plain table with a card
grid (per the DS mockup's `assets.html`), plus category filter chips,
free-text search, and a sort control — all new, no prior equivalent on
this page.

- **Client-side only, no new endpoint.** Filtering/search/sort all run
  over the existing `GET /api/assets` response in a single computed
  property (`visibleAssets`) — no pagination, no query params, consistent
  with the dataset size this app targets (a household's own assets, not
  thousands of rows).
- **Create/edit form left untouched.** The DS mockup replaces it with a
  slide-over drawer with a simplified field set (name/brand/model/
  category/location, value/warranty/manuals behind a `<details>`) — but
  `PLAN.md`'s Tarefa 3 only asks for "grid de cards, chips de filtro,
  busca e ordenação" for the listing itself, not a form redesign. The
  existing form already covers more ground than the mock's (parent
  asset, meter/odometer fields, residual value, two manual slots) and
  adopting the drawer pattern would be a real scope increase with its own
  tradeoffs (a `<dialog>`-based slide-over vs. the always-visible card
  used for every other form in this app) — left as explicitly out of
  scope for this slice.
- **Category chips reuse the app's real five categories** (`appliance`,
  `building`, `vehicle`, `it_equipment`, `other`) — the DS mock's chips
  name a different, mockup-only category set (`appliance`, `hvac`,
  `electronics`, `outdoor`) that doesn't exist in this app's data model.
- **Status badge (header) vs. alert badge (body) are two different,
  independently-rendered `.status-badge` elements on the same card** —
  one for the asset's own lifecycle `status` field (active/in
  maintenance/retired, mapped to the existing ok/due_soon/unscheduled
  status colors) and one for the pre-existing, PLAN.md §4.3
  `replacement_alert` computed field (warning/critical). The alert badge
  additionally carries a dedicated `.alert-badge` class so tests (and any
  future styling) can target it unambiguously — `.status-badge` alone now
  matches two different things per card.
- **Sort defaults to name, ascending** — arbitrary but predictable;
  "% life used" and "replacement value" both read from fields that are
  frequently `null` (optional on every asset), and `null`s always sort
  last regardless of direction so an all-null sort key degrades to the
  original order rather than looking broken.
- **Existing tests were rewritten to look cards up by name** (a new
  `cardByName` test helper) instead of by table-row position — the sort
  control makes list order a dynamic, user-controlled thing now, so
  position-based assertions would have been accidentally coupled to
  whatever the current default sort happens to be. New tests cover the
  category chips, search, and sort+direction-toggle behavior.
- **No live-browser visual verification**, same disclosed limitation as
  every prior frontend-only slice — verified via `npm run test`
  (152/152) and `npm run build`, plus a manual read of the new grid CSS
  (including its own `1024px`/`767px` column-count breakpoints, unrelated
  to the nav breakpoint from the previous slice).
- **No migration** — frontend-only, no backend changes.

## 2026-12-05 — Fase 5 Tarefa 4 scope: full DS mockup parity, page by page

Before starting Tarefa 4 (the remaining 8 pages), the user chose "Total:
paridade com os mockups do DS" over two lighter options — each page
redesign should follow its DS mockup as closely as the app's real data
model allows, including replacing always-visible forms with slide-over
drawers where the mockup has one. This supersedes the lighter,
case-by-case approach used for Assets (Tarefa 3), whose form was
deliberately left as a visible card rather than converted to a drawer —
that decision predates this one and isn't retrofitted retroactively; a
drawer-ification of Assets' form (and any other now-inconsistent page)
is deferred to its own future slice if full cross-page consistency ends
up mattering, rather than reopening an already-merged PR.

## 2026-12-05 — Fase 5 Tarefa 4: redesign Forecast

First page redesign under the "full DS parity" scope above. Replaces the
plain table + inline notification banner with the DS mockup's page
header, 3-stat strip, filter chips, and card list — adapted wherever the
mockup's content doesn't correspond to real data.

- **Stat strip uses real, already-computed numbers**, not the mockup's
  invented ones. The mock shows "Due this month" / "Next 90 days" /
  "Estimated upkeep ($)" — none of which this app's forecast endpoint can
  back (no month-bucketed due dates, no upkeep-cost estimate). Reused the
  existing `overdueCount`/`dueSoonCount`/`missingSupplyCount` instead —
  the exact same three numbers the old inline banner already spelled
  out in a sentence, now as three cards.
- **Filter chips use the real `status` field**
  (overdue/due_soon/ok/unscheduled), not the mock's `seasonal`/`warranty`
  categories — this app has no such classification for maintenance
  plans.
- **Card icons are keyed by `status`, not by asset category.** The mock
  hand-picks an icon per specific appliance (a washer icon, a dishwasher
  icon); the forecast endpoint only returns `asset_name`, no category, so
  reusing Assets' per-category icon idea wasn't possible here without a
  new field. A status icon (warning/schedule/check_circle/event_busy) is
  grounded in data the endpoint actually returns.
- **No "Schedule checkup" drawer.** The mock's drawer creates an ad hoc
  maintenance task from the Forecast page itself — this app has no such
  capability; new maintenance items are created from the Maintenance
  Plans page, tied to an asset with a structured interval. Forecast never
  had a create form to begin with, so there's nothing to drawer-ify here
  (unlike, e.g., Maintenance Plans or Work Orders, which do have one and
  will get the drawer treatment in their own slices).
- **`.near-dot` and the whole `SortableHeader` component are now dead
  code, removed.** The near-dot (a small marker next to overdue/due-soon
  item names) is redundant with the new status badge and icon; the
  column-header click-to-sort UI has no columns left to click once the
  table became a card list, replaced by the same select+toggle sort
  control introduced for Assets (`.sort-control`/`.sort-direction-toggle`,
  reused verbatim). `SortableHeader.vue` had no other consumer, so it and
  its test were deleted outright rather than left orphaned.
- **Sort now defaults to "next due, ascending"** instead of the previous
  unsorted/natural API order — the most useful default for a forecast
  view (soonest first). Existing tests were rewritten to look cards up by
  maintenance item name (a `cardByName` helper, same pattern as Assets)
  instead of by position, since sorting makes list order dynamic now.
- **`.list-toolbar`/`.list-toolbar-controls`/`.chip-group`/`.filter-chip`/
  `.sort-control`/`.sort-direction-toggle`/`.sr-only` (built for Assets)
  were renamed from their Assets-specific names (`.asset-toolbar*`) to
  generic ones and reused as-is** — same toolbar shape, different data.
  New `.page-header`/`.stat-strip`/`.stat-card` primitives are generic
  too, meant for reuse by the remaining Tarefa 4 pages that have their
  own real summary numbers to show.
- **No live-browser visual verification**, same disclosed limitation as
  every prior frontend-only slice — verified via `npm run test`
  (148/148) and `npm run build`.
- **No migration** — frontend-only, no backend changes.

## 2026-12-05 — Fase 5 Tarefa 4: redesign Maintenance Plans

Second page redesign under the "full DS parity" scope. Unlike Forecast
(which had no create form to begin with), this page's always-visible
create/edit form is replaced with the DS mockup's slide-over drawer —
the scope difference the user's "Total" choice was specifically about.

- **No Active/Paused state — it doesn't exist in this app's data
  model.** The mock's filter chips and per-card "Pause"/"Resume" button
  assume a plan can be paused; `MaintenancePlan` has no such field (no
  migration was in scope for a redesign slice). Adapted to filter by
  **cadence type** instead (time-based / meter-based / missing a cost
  estimate) — real, already-stored fields — and dropped the pause/resume
  button entirely rather than fabricating a status that doesn't persist.
- **Stat strip uses real numbers**: total plan count, meter-based count,
  and "missing cost estimate" count (ties directly into the Budget
  page's documented estimate-fallback behavior) — replacing the mock's
  "active plans" / "paused" / "on-time rate" (the last of which isn't
  computable without a work-order-history analysis out of scope here).
- **Card subtitle adds the asset's location** (`asset · location`,
  matching the mock), which required loading `GET /api/locations` on
  this page for the first time — a new fetch, not a new feature; the
  same lookup pattern Assets already uses for its own list.
- **First page to get the new slide-over drawer**, not the existing
  `.wo-sheet` centered-modal/bottom-sheet pattern Work Orders already
  uses. New generic CSS: `.form-drawer-overlay`/`.form-drawer`
  (right-anchored, `translateX` in/out using the already-ported
  `--motion-surface-enter` token) `/.form-drawer-header`/
  `.form-drawer-close`/`.form-drawer-body`. Work Orders' own redesign
  slice will decide whether to convert its sheet to this drawer too, or
  keep its current pattern — not decided here.
- **`+ New plan` button moved into the page header** (next to the `h1`,
  matching the mock), replacing the old `.list-header` button placement
  convention Work Orders still uses. The list card keeps its own `<h2>`
  regardless — same "page h1 + card h2" double-heading already
  established by Forecast's redesign.
- **Existing tests rewritten** to open the drawer before interacting
  with the form (same adjustment Work Orders' own tests already needed
  when its sheet was introduced) and to look cards up by plan name
  (`cardByName` helper) instead of table-row position. New tests cover
  the cadence chips, sort+toggle, and the drawer's three close
  affordances (✕, Cancel, overlay click).
- **No live-browser visual verification**, same disclosed limitation as
  every prior frontend-only slice — verified via `npm run test`
  (151/151) and `npm run build`.
- **No migration** — frontend-only, no backend changes.

## 2026-12-05 — Fase 5 Tarefa 4: redesign Supplies

Third page redesign under the "full DS parity" scope. Reuses the
drawer-form pattern from Maintenance Plans verbatim, and the Assets grid
CSS classes (`.asset-grid`/`.asset-card`) as-is — this card's shape
(header with a status badge, body lines, a footer) happens to match
Assets' closely enough that no new card CSS was needed, unlike Forecast
and Maintenance Plans which each got their own.

- **"Low stock" has no stored threshold on `Supply` itself** — the DS
  mock's "Low or out of stock" status assumes a per-item reorder
  threshold, but the real low-stock concept in this app
  (`MaintenancePlanSupply.default_quantity`, used by the Forecast's
  `missing_supplies` alert) lives on the *link* between a supply and a
  plan, not on the supply — and a supply can be linked to several plans
  with different thresholds. Adapted to a status this page's own data
  can actually support: **Out of stock** (`quantity_in_stock === 0`,
  unambiguous), **In stock** (`> 0`), and **Untracked**
  (`quantity_in_stock IS NULL`, meaningfully different from "zero" — a
  supply nobody has started counting yet) — no new field, no migration.
- **"Linked to plans" is real, read via a new fetch, not written here.**
  `GET /api/maintenance-plan-supplies` (unfiltered) already exists but
  had zero frontend consumers (per the earlier decision to ship that
  join table "API-only first"). This page now reads it once to count
  distinct `supply_id`s — read-only, no UI for creating/editing those
  links is added, keeping that part of the earlier decision intact.
- **Quantity quick-adjust (+/- stepper on each card) is wired to the
  real `PUT /supplies/{id}` endpoint**, immediately persisting, floored
  at 0 — matching the mock's interaction closely because it's a genuine
  shortcut for an already-editable field, not a new capability. Disabled
  when `quantity_in_stock` is `null` (untracked) rather than silently
  turning "no data" into "zero".
- **New `.qty-stepper`/`.qty-value` CSS** — distinct from the existing
  `.stepper` (used in the Work Order form's supply-usage rows), which
  wraps an *editable* number input rather than a plain read-only value.
- **Existing tests rewritten** the same way as the previous two
  redesigns: drawer opened before interacting with the form, cards
  looked up by supply name. New tests cover the stock-status badges, the
  linked-to-plans count, the quantity stepper (including the zero
  floor), the stock filter chips, and the search box.
- **No live-browser visual verification**, same disclosed limitation as
  every prior frontend-only slice — verified via `npm run test`
  (156/156) and `npm run build`.
- **No migration** — frontend-only, no backend changes.

## 2026-12-05 — Fase 5 Tarefa 4: redesign Work Orders

Fourth page redesign under the "full DS parity" scope, and the one that
resolves the open question left by the Maintenance Plans entry above:
whether to convert Work Orders' existing centered-modal/bottom-sheet
(`.wo-sheet`) to the new right-side slide-over `.form-drawer`. The DS
mockup's own Work Orders drawer (`dialog#wo-drawer`) uses the exact same
right-anchored, full-height shape as the Maintenance Plans/Supplies
mockups — not a centered modal — so this page adopted `.form-drawer` too,
and `.wo-sheet*` (CSS and all) was deleted outright as dead code. All
existing form logic (asset-filtered plan dropdown, receipt upload/removal,
dynamic supply-usage rows, the `extends_life_months` field conditional on
`work_type === "upgrade"`) carried over unchanged, only re-skinned.
`.form-drawer`'s `max-width` was bumped from 420px to 480px to fit this
form's grouped `.form-grid` fields more comfortably — Maintenance
Plans/Supplies forms are single-column and unaffected by the wider cap.

- **No "Open/Scheduled/Completed" status — dropped, not substituted.**
  `WorkOrder` has no status field at all: it's an immutable record of
  work already performed on `performed_at` (see its model docstring —
  unifies what used to be ad-hoc repairs and routine-plan completions
  into one history). The mock's status badge and its "Open or scheduled"
  stat assume work orders can represent *future or in-progress* work,
  which this app's model has no concept of. Unlike the Supplies/Forecast
  precedent of substituting a real equivalent, here there simply isn't
  one — so the status badge and the "Open or scheduled" stat chip were
  dropped entirely rather than invented.
- **Stat strip adapted to what's real**: "Total work orders" (count),
  "Past 90 days" (count where `performed_at` is within the last 90 days
  of today — the closest real analogue to the mock's "Completed, past 90
  days"), and "Total spent" (sum of `cost`, real and exact, unlike the
  mock's flat `$355`).
- **Filter chips use the real `work_type` values**
  (preventive/corrective/upgrade), not the mock's
  (corrective/preventive/inspection) — this app has no `"inspection"`
  type and does have `"upgrade"` (CAPEX work that extends useful life).
- **Card title is the work order's `description`, not a fabricated short
  title.** The mock gives each work order a distinct short title ("Clear
  Dishwasher Drain Loop") separate from its detail line; this model has
  only one free-text `description` field, so it does double duty as the
  card's `<h3>`. A detail line below resolves asset name, the asset's
  location (via the same `assets`+`locations` join introduced for
  Maintenance Plans), linked plan name, provider name, and meter
  reading — whichever of those are actually set, never fabricated.
- **Receipt flag** (the mock's small "Receipt" pill) shown on a card only
  when `receipt_original_name` is set — real, pre-existing data, just
  newly surfaced in the card list (the old table had a similar link).
- **New `.wo-list`/`.wo-card` CSS** — a single-column horizontal card
  list like Forecast's, but with no leading icon circle (the work-type
  badge already carries that signal) and a trailing
  date/cost/receipt-flag cluster instead of Forecast's due-date pair.
- **Existing tests rewritten** the same way as the previous three
  redesigns: drawer opened via the page-header button, cards looked up
  by description text (`cardByName`) since sort can reorder them, Edit/
  Delete looked up per-card. New tests cover the stat strip, the
  work-type filter chips, and the free-text search; all prior coverage
  (asset-filtered plan dropdown, receipt upload/removal/display, the
  supply-usage stepper, the upgrade-only field, create/edit/delete,
  error handling) carried over unchanged in substance.
- **No live-browser visual verification**, same disclosed limitation as
  every prior frontend-only slice — verified via `npm run test`
  (159/159) and `npm run build`.
- **No migration** — frontend-only, no backend changes.

## 2026-12-05 — Fase 5 Tarefa 4: redesign Locations

Fifth page redesign under the "full DS parity" scope. Converts the
previous always-visible form + flat table into a page header with a
"+ Add location" button, a 3-stat strip, and a card grid (one card per
top-level zone), reusing `.asset-grid`'s 3/2/1-column responsive grid as
the container and the drawer-form pattern verbatim; only the card's own
header/body shape (`.location-card*`/`.location-list*`) is new, since it
holds a nested room list rather than a flat body/footer.

- **The mockup only ever shows two levels of nesting** (a top-level zone,
  then its direct-child rooms) — but `Location.parent_location_id` is a
  plain self-reference with no depth limit in this app's model, so a
  user could in principle nest a room inside a room. Rather than
  hard-coding two levels and silently dropping anything deeper, each
  zone card recursively flattens *every* descendant (`descendantsOf()`),
  indenting each by its depth, so the common (mockup-matching) shallow
  case renders identically and a deeper tree still shows everything.
- **"Assigned assets" / "% mapped" is computed, not the mockup's static
  copy.** The mock's third stat card hard-codes "100% mapped" as design
  copy, not bound to real data. This page fetches `GET /api/assets`
  (frontend-only, no new endpoint) and computes the real count of assets
  with a `location_id` set and the real percentage of all assets that
  represents — which may be well under 100%.
- **Per-room asset counts are real**, read the same way (`assets.filter
  (a => a.location_id === room.id).length`), shown even when zero (a
  room with no assets yet shows "0 asset(s)", not hidden).
- **No filter/search/sort toolbar** — unlike every other page in this
  Tarefa, the DS mockup has no chip/search/sort row for Locations, and a
  flat-list sort control doesn't map cleanly onto a hierarchical card
  grid. Not added.
- **Edit/Delete kept on every zone and room**, including nested ones —
  the mockup's card view only demonstrates creation, but this page still
  needs full CRUD on every location regardless of depth, matching the
  same "keep real capabilities the mock doesn't surface" precedent as
  Supplies' kept Edit/Delete alongside its new quick-stepper.
- **Existing tests rewritten**: zones looked up by name (`zoneCard`)
  rather than table-row position; new tests cover the recursive
  descendant flattening (including a 3-level nesting case) and the stat
  strip's real mapped percentage.
- **No live-browser visual verification**, same disclosed limitation as
  every prior frontend-only slice — verified via `npm run test`
  (161/161) and `npm run build`.
- **No migration** — frontend-only, no backend changes.

## 2026-12-05 — Fase 5 Tarefa 4: redesign Service Providers

Sixth page redesign under the "full DS parity" scope, and the simplest
so far: a page header with a "+ Add service provider" button, a
2-column card grid, and the right-side slide-over drawer. No new card
CSS — `ServiceProvider`'s fields (name, specialty, phone, email, notes)
map onto Maintenance Plans' `.plan-card` header/body/footer shape well
enough to reuse `.plan-grid`/`.plan-card*` verbatim, plus one small new
class (`.sp-contact`) to stack the phone/email pair beside the
Edit/Delete actions in the footer.

- **"N jobs"/"On call" badge is a real, computed count, not a stored
  field.** `ServiceProvider` has no job-count column; the mockup's badge
  is backed by this page's own `GET /api/work-orders` fetch, counting
  `work_orders` whose `provider_id` matches. Zero jobs shows "On call"
  (matching the mockup's own treatment for providers with none), one job
  shows the singular "1 job".
- **The mockup's description paragraph maps onto the real `notes`
  field** (e.g. "Services the Carrier Infinity system every spring and
  autumn." in the mock) — this app already had an equivalent free-text
  field with that exact purpose (the form's existing "Notes" label/
  placeholder), so nothing was invented; shown only when set, unlike the
  mock which always has one.
- **No stat strip, no filter/search/sort toolbar** — the mockup has
  neither for this page (unlike Forecast/Plans/Supplies/Work Orders,
  each of which has its own stat strip), so none was added, following
  the same "match what the mockup actually has" precedent set by
  Locations' missing toolbar.
- **Existing tests rewritten**: cards looked up by provider name
  (`cardByName`) rather than table-row position; drawer opened before
  interacting with the form. New test covers the real job-count badge
  (including the "On call" zero case).
- **No live-browser visual verification**, same disclosed limitation as
  every prior frontend-only slice — verified via `npm run test`
  (162/162) and `npm run build`.
- **No migration** — frontend-only, no backend changes.

## 2026-12-05 — Fase 5 Tarefa 4: redesign Budget

Seventh page redesign under the "full DS parity" scope, and the one
that puts into practice the exception already recorded in the
"Fase 5 design system" entry above: **the DS mockup replaces the
existing validated 12-month disbursement chart with a flat list of
upcoming items — that swap is not adopted.** The chart stays, restyled
onto the ported palette (its own CSS, `.budget-chart-*`, had been left
on pre-redesign hardcoded hex since the Tarefa 1 token port, same as the
rest of this page). Everything else in the mockup (page header, the
data-completeness notice, the 3-stat contribution row) is adopted.

- **`.warning-banner` restyled, not renamed** — the data-completeness
  notice reuses the existing component rather than a mockup-named
  equivalent (the mockup's own version uses a `secondary-container` warm
  color this project deliberately never ported — see the token-port
  decision's "NOT a straight copy" note). Restyled onto already-ported
  tokens instead: `var(--surface-container-low)` background,
  `var(--border)`, and `var(--due-soon)` for the heading (same "soft
  warning, not critical" severity as the forecast's due-soon state) —
  no new color tokens introduced.
- **`.stat-grid`/`.stat-tile*` replaced with `.stat-strip`/`.stat-card`**
  (the shared primitive every other Tarefa 4 page already uses) and
  deleted outright as dead code once its only consumer was gone.
- **CAPEX card's "across N assets" caption is computed, not stored.**
  `/budget/summary` has no asset-count field, so this page now also
  fetches `GET /api/assets` and derives the count the same way the
  backend itself defines "excluded for lack of an estimate": active
  assets minus the ones named in `assets_without_estimate`.
- **A new "By category" card heading** separates the by-category
  breakdown table (not in the mockup at all, but a real feature backing
  `PLAN.md` §4.2.A's own completion criterion, so kept — same
  "don't drop a real completion-criterion feature for a simpler
  mockup" precedent as the chart above) from the stat strip, which used
  to share one "Recommended monthly contribution" heading with it.
- **"$X est. total" next to the chart's heading is real** — the sum of
  all 12 forecasted months, matching the mockup's own header line for
  its (differently-shaped) disbursements section.
- **Existing tests kept passing without rewriting their assertions**
  (same label text throughout — "Replacement fund (CAPEX)",
  "Maintenance fund (OPEX + buffer)", etc.), just rescoped to look up
  values via the new `.stat-card`s; new tests cover the real CAPEX
  asset count and the "est. total" caption.
- **No live-browser visual verification**, same disclosed limitation as
  every prior frontend-only slice — verified via `npm run test`
  (164/164) and `npm run build`.
- **No migration** — frontend-only, no backend changes.

## 2026-12-05 — Fase 5 Tarefa 4: redesign Annual Review, closing out Tarefa 4

Eighth and final page redesign under the "full DS parity" scope — and
the one page in `PLAN.md` §6's Tarefa 4 list with **no DS mockup of its
own**: `.ds/` has exactly 16 files (8 pages × desktop/mobile), and
Annual Review isn't one of them, nor does it appear in any mockup's nav
bar. It was added in Fase 4, after the mockup set was generated, so
there was never a reference to match beyond what Tarefa 4's own wording
already says to build on: "sobre os tokens/componentes já portados."

- **Change is layout-only**: a `.page-header` (h1 + subtitle) now wraps
  the page, with the "Save changes (N)" button moved into it as the
  header's trailing action — the same convention every other
  redesigned page in this Tarefa uses for its primary action button.
  The inner `.card`'s own "Annual review" `<h2>` was removed as
  redundant once the page has a real `<h1>`.
- **The actual review mechanics are untouched**: the editable table on
  desktop/tablet, the sequential one-asset-at-a-time card on mobile,
  the full-payload `PUT` per changed asset, the sequential (not
  parallel) save order — none of it needed a mockup to validate, and
  none of it was touched.
- **No stat strip, no card grid, no drawer** — inventing any of those
  without a mockup to justify the specific shape would be fabricating
  DS intent, the same thing this Tarefa has avoided doing with *data*
  on every other page, just applied to *layout* this time.
- **Existing tests needed no changes** — the Save button kept its
  `button.primary` selector (still the only one on the page), and every
  other assertion was already scoped to `.review-table`/`.review-cards`
  rather than page chrome.
- **No live-browser visual verification**, same disclosed limitation as
  every prior frontend-only slice — verified via `npm run test`
  (164/164) and `npm run build`.
- **No migration** — frontend-only, no backend changes.

This closes out `PLAN.md` §6, Fase 5, Tarefa 4 (all eight remaining
pages redesigned, each its own PR against `dev`). Tarefa 5 (dark mode),
6 (i18n), 7 (data export), and 8 (accessibility review) remain, in that
order, per the roadmap decision above.

## 2026-12-05 — Fase 5: retrofit Assets to full DS mockup parity

Resolves the gap left open by the "Tarefa 4 scope" entry above, which
deliberately did *not* retrofit Assets when the "full DS parity" scope
was chosen. Raised by the user after Tarefa 4 closed: Assets was the one
page still visibly behind the rest. Assets' Tarefa 3 pass (done under the
earlier, lighter scope) had only added the card grid, category chips,
search, and sort — it never got the mockup's page header or 3-stat strip,
and its create/edit form stayed always-visible because `.form-drawer`
didn't exist yet. Done as one PR (drawer + page header + stat strip),
per the user's explicit choice, rather than three separate slices for
the same underlying gap.

- **Drawer**: same `showForm`/`openNewForm()`/`closeForm()` convention
  and `.form-drawer` markup as every other page; form fields, the
  dynamic meter-field logic, and manual upload/removal are unchanged.
  The Cancel button is now always shown (it closes the drawer), not only
  while editing.
- **Stat strip, all real and computed client-side from the existing
  `GET /api/assets`**, no new endpoint:
  - "Active assets … across N room(s)": `status === "active"` count, and
    the number of distinct non-null `location_id`s among them.
  - "Warranties expiring soon … within 90 days": active assets whose
    `warranty_expiry_date` falls between today and today + 90 days.
    Already-expired warranties are excluded — the mockup's caption says
    "within 90 days", and an expired warranty isn't "expiring soon".
  - "Tracked home value … replacement est.": sum of `replacement_value`
    over active assets, skipping (not zeroing) those without one — the
    budget already flags those separately as excluded for lack of an
    estimate.
- **Category chips untouched** — the mockup's illustrative categories
  (Appliances/HVAC/Electronics/Outdoor) don't match this app's real
  `category` values; Tarefa 3 already chose the real values, and that
  stays.
- **Tests**: create-path tests now open the drawer first (same
  `openNewAssetForm` helper as the other pages); the manual-removal test
  scopes its `button.danger` lookup to the drawer, since the card list's
  Delete button now precedes it in the DOM. New tests cover the drawer's
  three close affordances, click-inside-doesn't-close, and the stat
  strip (warranty dates generated relative to today so it stays
  deterministic).
- **No live-browser visual verification**, same disclosed limitation as
  every prior frontend-only slice — verified via `npm run test`
  (167/167) and `npm run build`.
- **No migration** — frontend-only, no backend changes.

## 2026-12-05 — Fase 5: redesign the Asset Almanac

Raised by the user after the Assets retrofit: the Almanac (plain h2
cards + table) looked incoherent next to the redesigned pages. Before
redesigning, we weighed three interaction models — separate page (as
is), side drawer, or modal:

- **Kept as a separate page.** Across the redesigned app, drawers are
  for *editing* one record and pages are for *viewing*; the Almanac is a
  read-heavy view with its own sub-navigation (parent ↔ sub-asset
  almanacs) and a long timeline, which doesn't fit a 480px drawer, and
  it's deep-linkable. A modal was the least coherent option — no page
  uses modals anymore.
- **Mockups as suggestions.** The user supplied `.ds/almanac.html` and
  `.ds/almanac_mobile.html` explicitly as design *suggestions*; as with
  every Tarefa 4 page, the layout was adopted and adapted to the real
  data model, never fabricating fields:
  - Hero: badges (category, status, "Warranty expiring soon" for active
    assets within 90 days, plus the replacement alert — kept though not
    in the mockup), name, description, and an attribute strip with Brand &
    model, Location (resolved via a new `/locations` fetch), Part of
    (parent link, when present), Warranty coverage, Total spent to date
    (sum of this asset's work-order costs — distinct from TCO, which also
    counts the purchase price), and TCO / Life used / Fatigue index only
    when the backend provides them.
  - Attachments / Sub-assets split (stacked on mobile). **Dropped**: the
    mockup's "Upload manual" and "Link sub-asset" buttons (both are
    already done from the asset's edit drawer, one click away via "Edit
    asset"), and the attachments' file size / upload date (not stored in
    the model). Sub-assets show "location · category" and a status badge,
    as in the mockup.
  - Timeline: filter chips use the real `work_type` values (Preventive /
    Corrective / Upgrade, with counts) rather than the mockup's
    illustrative "Repair". Desktop keeps the table (Date / Type /
    Description / Plan / Provider / Cost / Meter / Receipt); mobile cards
    follow the mockup's header / description / "provider · plan" /
    footer shape. `.timeline-entry` moved onto DS tokens, which also
    restyles Annual Review's mobile cards (they share the class).
- **Edit handoff via query params**, so actions stay in the drawer that
  owns them instead of duplicating forms: "Edit asset" →
  `/assets?edit=<id>`, "+ Log work order" → `/work-orders?asset=<id>`.
  Each page consumes the query once on load and drops it with
  `router.replace`, so a refresh or back-navigation doesn't reopen the
  drawer. An unknown `?edit=` id is ignored.
- **`src/utils/assetDisplay.js`**: status/category label helpers and the
  90-day warranty check moved out of `AssetsPage.vue` so the Almanac
  uses the exact same definitions. The now-unused `.plain-list` CSS was
  removed.
- **Tests**: Almanac tests updated for the new markup (badges, attribute
  strip, `.alert-badge` scoping) plus new ones for the handoff links,
  warranty badge, total spent, and timeline filter; `WorkOrdersPage`
  tests now mount with a router (required by the handoff) and cover
  `?asset=`; `AssetsPage` covers `?edit=` (matching and unknown id).
  176/176 passing, `npm run build` clean. No live-browser visual
  verification (same disclosed limitation as prior slices).
- **No migration** — frontend-only, no backend changes.

## 2026-12-06 — Fase 5: icon and card polish from the Stitch images

The user pointed out that icons visible in the Stitch-generated images
(e.g. Assets' trash-can Delete) were missing from the app. Root cause:
every Tarefa 4 slice was built from the `.ds/*.html` exports, and those
exports **don't match the rendered images** — `assets.html` has no
Almanac/Edit/Delete actions at all, so the text buttons were an
improvisation to fill that gap. Not related to the no-Tailwind decision:
icons come from the Material Symbols font, already loaded. The user then
added the desktop PNGs to `.ds/` and confirmed that, since Stitch has no
context on the app's features, the app's own adaptations stand; the
images guide the visual treatment.

- **Card actions, all list pages** (Assets, Plans, Supplies, Work Orders,
  Locations, Providers): "Edit" as an outlined pill + icon-only Delete
  (`delete`). Only the Assets image shows these actions; the same pattern
  is applied everywhere for consistency. Each icon-only button carries
  `aria-label`/`title` "Delete <name>" (description for work orders),
  which tests now use to find it.
- **Icons**: `add` on primary Add/New buttons, `close` on the drawer's
  close button, `check_circle` on Forecast's Log, `menu_book` on the
  Assets card's Almanac pill, `visibility`/`download` on the Almanac's
  attachments; the Almanac's back link is a pill. `button` is now
  `inline-flex` globally so icon+label align.
- **Assets card slimmed to the image's shape** (proposed, approved):
  model, warranty ("until <date>" in the due-soon color within 90 days,
  "Expired" once past), replacement value, and the replacement-alert
  badge (kept, as with "overdue"). An active asset expiring within 90
  days shows "Expiring soon" in place of its "Active" badge, as in the
  image. Purchase, meter, life-used and residual details moved off the
  card — they're on the Almanac. **Manuals**: per the user, the card
  keeps a manuals indicator, reduced to a document icon + "Manuals" + a
  count (0–2); the view/download links now live on the Almanac.
- **Work type badges** (Work Orders and Almanac timeline): "Corrective"
  in the due-soon color, Preventive/Upgrade neutral, capitalized — as in
  the images. Shared via `src/utils/workOrderDisplay.js`. The Almanac's
  receipt cell shows "PDF" (filename kept in `title`/`aria-label`).
- **Still not adopted**, unchanged from earlier slices because the data
  model doesn't back them: Upload manual / Link sub-asset buttons,
  attachment size/date, work-order Open/Scheduled status, plans'
  On-time rate and Pause/Resume, Forecast's "In stock" tag.
- **Tests**: 180/180, `npm run build` clean. No live-browser visual
  check (same disclosed limitation as earlier slices).

## Deferred / open

- **Depreciation calculation itself** is not implemented — only the
  `purchase_value`/`purchase_date`/`useful_life_months` fields that will
  eventually feed it (see entry above). No formula, no UI for it yet.

- **Vite major upgrade (5 → 8)**: would resolve a moderate/high `npm audit`
  advisory in esbuild's dev server (allows any site to read responses from
  a locally running `vite dev` — dev-only, not shipped to production).
  Deferred: it's a breaking multi-major jump, and the risk only applies
  while `npm run dev` is actively running. Revisit if upgrading Vite
  becomes necessary for another reason.
- **`Supply.quantity_in_stock` low-stock alerting is now partial, not
  absent** — the forecast's `missing_supplies` (see the 2026-12-03
  `missing_supply` entry above) only flags a supply when it's linked to a
  plan via `MaintenancePlanSupply` *and* stock has fallen below that link's
  `default_quantity`. A supply with no plan link at all, or one that's gone
  negative but is still `>= default_quantity` on every plan it's linked to,
  still has no alert. Not yet decided whether a standalone low-stock check
  (independent of any plan) is worth adding.
