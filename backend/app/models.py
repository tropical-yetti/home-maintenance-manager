from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from dateutil.relativedelta import relativedelta
from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _round2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # parent_id covers sub-assets (e.g. Car -> Set of tires; House -> Exterior paint).
    # location_id is optional and standalone-safe: Location (see below) has existed
    # since before Asset, so this can be nullable and wired up incrementally.
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("assets.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL"), nullable=True
    )
    # Plain validated strings rather than a native DB enum (see PLAN.md §2.2): adding a
    # new category/status later is then just a Pydantic Literal change, no migration.
    category: Mapped[str] = mapped_column(String(40), nullable=False, server_default="appliance")
    status: Mapped[str] = mapped_column(String(40), nullable=False, server_default="active")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Uploaded PDFs live on disk (see app/storage.py); these columns only track the
    # server-generated on-disk filename and the original filename for display/download.
    instruction_manual_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    instruction_manual_original_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    service_manual_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    service_manual_original_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # For future depreciation calculations (straight-line: purchase_value / useful_life_months,
    # adjusted for age since purchase_date). All optional since this is retrofitted onto
    # assets that may already be registered without this information on hand.
    purchase_value: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # In months, not years (PLAN.md §3.2) — WorkOrder.extends_life_months (an "upgrade"
    # work order that extends the asset's life) can then just add to this directly,
    # without a years/months unit mismatch.
    useful_life_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # warranty_expiry_date: lets a repair decision check "is this still covered?" before
    # spending anything. replacement_value/residual_value feed PLAN.md's CAPEX monthly
    # reserve formula (§4.2.A) directly; replacement_value is nullable (falls back to
    # purchase_value when estimating current replacement cost), residual_value defaults
    # to 0.00 (most household items are worth nothing at the end of their useful life).
    warranty_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    replacement_value: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    residual_value: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, server_default="0.00"
    )
    # Optional usage meter (PLAN.md §3.2) — vehicles/generators/etc. that are better
    # tracked by odometer/hour-meter than by elapsed time. Both nullable: most assets
    # have no meter at all. User-settable directly (e.g. the odometer reading when
    # first registering a car), and also advanced automatically by
    # WorkOrder.meter_at_execution — but only forward, see routers/work_orders.py.
    current_meter: Mapped[int | None] = mapped_column(Integer, nullable=True)
    meter_unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    parent: Mapped["Asset | None"] = relationship(back_populates="children", remote_side=[id])
    children: Mapped[list["Asset"]] = relationship(back_populates="parent")
    location: Mapped["Location | None"] = relationship()
    maintenance_plans: Mapped[list["MaintenancePlan"]] = relationship(
        back_populates="asset", cascade="all, delete-orphan"
    )
    work_orders: Mapped[list["WorkOrder"]] = relationship(
        back_populates="asset", cascade="all, delete-orphan"
    )

    @property
    def _base_value(self) -> Decimal | None:
        """PLAN.md §4.2.A.1/§4.3's shared "V_base": replacement_value, falling back to
        purchase_value when the former isn't set."""
        return self.replacement_value if self.replacement_value is not None else self.purchase_value

    @property
    def monthly_capex_provision(self) -> Decimal | None:
        """PLAN.md §2.4's own named example, §4.2.A.1's formula: max(0, V_base -
        residual) / useful_life_months. None when there isn't enough data to amortize —
        callers (e.g. the budget summary) flag these separately rather than treating
        them as a silent 0. Deliberately *not* rounded here: the budget summary sums
        this across every active asset and rounds once at the end, to avoid compounding
        rounding error across many small contributions (see DECISIONS.md)."""
        if self._base_value is None or not self.useful_life_months:
            return None
        return max(Decimal("0"), self._base_value - self.residual_value) / self.useful_life_months

    @property
    def tco(self) -> Decimal | None:
        """PLAN.md §4.3: Total Cost of Ownership = purchase_value + this asset's own
        WorkOrder costs. None (not "purchase_value assumed 0") when purchase_value isn't
        set — an incomplete TCO shouldn't masquerade as a complete, low one."""
        if self.purchase_value is None:
            return None
        return _round2(self.purchase_value + sum((wo.cost for wo in self.work_orders), Decimal("0")))

    @property
    def pct_life_used(self) -> Decimal | None:
        """PLAN.md §4.3: P_vida = months since purchase_date / useful_life_months * 100.
        Can exceed 100 for an asset past its expected life — that's intended, not a bug."""
        if self.purchase_date is None or not self.useful_life_months:
            return None
        elapsed = relativedelta(date.today(), self.purchase_date)
        months_elapsed = elapsed.years * 12 + elapsed.months
        return _round2(Decimal(months_elapsed) / self.useful_life_months * 100)

    @property
    def fatigue_index(self) -> Decimal | None:
        """PLAN.md §4.3: I_fadiga = sum of this asset's corrective WorkOrder costs in the
        last 12 months / V_base."""
        if not self._base_value:
            return None
        one_year_ago = date.today() - relativedelta(months=12)
        recent_corrective = sum(
            (
                wo.cost
                for wo in self.work_orders
                if wo.work_type == "corrective" and wo.performed_at >= one_year_ago
            ),
            Decimal("0"),
        )
        return _round2(recent_corrective / self._base_value)

    @property
    def replacement_alert(self) -> str | None:
        """PLAN.md §4.3: the two conditions are independent on purpose, so a still-new
        asset with high corrective fatigue (a "lemon") is still flagged even though it
        hasn't reached 50% of its useful life."""
        fatigue = self.fatigue_index
        if fatigue is not None and fatigue >= Decimal("0.50"):
            return "critical"
        life_pct = self.pct_life_used
        if life_pct is not None and life_pct >= 50 and fatigue is not None and fatigue >= Decimal("0.30"):
            return "warning"
        return None


class MaintenancePlan(Base):
    """A recurring maintenance task defined for an asset (e.g. 'Filter replacement' every 12 months)."""

    __tablename__ = "maintenance_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), nullable=False)
    sku: Mapped[str | None] = mapped_column(String(80), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Nullable: a plan can be triggered by time, by meter, or both — see
    # schemas.MaintenancePlanBase for the "at least one of the two" validation.
    interval_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    interval_meter: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Derived/cache, updated from the most recent linked WorkOrder (any work_type —
    # a corrective repair or upgrade against this plan resets its cycle too, same as a
    # routine preventive completion). quantity_in_stock was removed here: suggested
    # supplies (and their quantities) now live on MaintenancePlanSupply, and actual
    # stock consumption is tracked per-Supply via WorkOrderSupplyUsage.
    last_performed_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_performed_meter: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Expected total cost (labor + parts) of one occurrence of this task, feeding
    # PLAN.md's OPEX_prev budget projection (§4.2.A). Nullable: when unset, the
    # eventual budget calculation falls back to the historical average cost of past
    # preventive WorkOrders for this item, or shows "no estimate" rather than guessing.
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    asset: Mapped["Asset"] = relationship(back_populates="maintenance_plans")
    plan_supplies: Mapped[list["MaintenancePlanSupply"]] = relationship(
        back_populates="maintenance_plan", cascade="all, delete-orphan"
    )
    # No cascade: a WorkOrder is a permanent historical record that must survive losing
    # the plan it was logged against (see detach_dangling_references in
    # routers/maintenance_plans.py), same as ExtraordinaryMaintenance before it.
    work_orders: Mapped[list["WorkOrder"]] = relationship(back_populates="maintenance_plan")

    @property
    def next_due_at(self) -> date | None:
        if self.last_performed_at is None or self.interval_months is None:
            return None
        return self.last_performed_at + relativedelta(months=self.interval_months)

    @property
    def next_due_meter(self) -> int | None:
        if self.last_performed_meter is None or self.interval_meter is None:
            return None
        return self.last_performed_meter + self.interval_meter


class Supply(Base):
    """A consumable/part (insumo) used for maintenance. Linked to the maintenance plans
    that suggest it via the MaintenancePlanSupply join table (N:N — the same supply can
    serve several plans, and a plan commonly suggests more than one supply)."""

    __tablename__ = "supplies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sku: Mapped[str | None] = mapped_column(String(80), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    quantity_in_stock: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # For valuing stock on hand and estimating replacement cost. Nullable like the other
    # cost fields in this app: retrofitted onto supplies that may already exist without
    # this information on hand.
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # passive_deletes=True: supply_id is NOT NULL, so without this SQLAlchemy would try
    # to null it out on delete (the default ORM disassociation behavior) and fail —
    # instead, let the DB's ondelete="CASCADE" on MaintenancePlanSupply.supply_id do it.
    plan_links: Mapped[list["MaintenancePlanSupply"]] = relationship(
        back_populates="supply", passive_deletes=True
    )
    usage_links: Mapped[list["WorkOrderSupplyUsage"]] = relationship(
        back_populates="supply", passive_deletes=True
    )


class MaintenancePlanSupply(Base):
    """Join table: which supplies a maintenance plan suggests, and how many of each
    (default_quantity) to pre-fill when a work order is opened from that plan. Replaces
    the old direct Supply.maintenance_item_id FK — a supply can serve several plans, and
    a plan usually suggests more than one supply."""

    __tablename__ = "maintenance_plan_supplies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    maintenance_plan_id: Mapped[int] = mapped_column(
        ForeignKey("maintenance_plans.id", ondelete="CASCADE"), nullable=False
    )
    supply_id: Mapped[int] = mapped_column(
        ForeignKey("supplies.id", ondelete="CASCADE"), nullable=False
    )
    default_quantity: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")

    maintenance_plan: Mapped["MaintenancePlan"] = relationship(back_populates="plan_supplies")
    supply: Mapped["Supply"] = relationship(back_populates="plan_links")


class WorkOrder(Base):
    """A permanent, immutable record of one intervention performed on an asset — unifies
    what used to be ExtraordinaryMaintenance (ad-hoc repairs) and MaintenancePlan
    log-completion (routine preventive execution) into a single history."""

    __tablename__ = "work_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), nullable=False)
    # Nullable: a corrective/upgrade work order doesn't have to be against a plan.
    # When set, performing this work order resets that plan's cycle (last/next due).
    maintenance_plan_id: Mapped[int | None] = mapped_column(
        ForeignKey("maintenance_plans.id"), nullable=True
    )
    provider_id: Mapped[int | None] = mapped_column(
        ForeignKey("service_providers.id", ondelete="SET NULL"), nullable=True
    )
    # "preventive" (scheduled plan execution), "corrective" (unscheduled repair),
    # "upgrade" (extends life/value — CAPEX). Plain validated string, not a DB enum —
    # see PLAN.md §2.2.
    work_type: Mapped[str] = mapped_column(String(40), nullable=False)
    performed_at: Mapped[date] = mapped_column(Date, nullable=False)
    # Nullable — most work orders aren't against a metered asset. When set, updates
    # MaintenancePlan.last_performed_meter (if maintenance_plan_id is set) and
    # Asset.current_meter, but only forward (see routers/work_orders.py).
    meter_at_execution: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    cost: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, server_default="0.00")
    # Only meaningful (and only applied — see routers/work_orders.py) when
    # work_type="upgrade": adds to Asset.useful_life_months.
    extends_life_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Uploaded receipt/invoice (PDF or a camera photo — see app/storage.py); only the
    # server-generated on-disk filename and the original filename for display/download.
    receipt_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    receipt_original_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    asset: Mapped["Asset"] = relationship(back_populates="work_orders")
    maintenance_plan: Mapped["MaintenancePlan | None"] = relationship(
        back_populates="work_orders"
    )
    provider: Mapped["ServiceProvider | None"] = relationship()
    supply_usages: Mapped[list["WorkOrderSupplyUsage"]] = relationship(
        back_populates="work_order", cascade="all, delete-orphan"
    )


class WorkOrderSupplyUsage(Base):
    """One supply actually consumed by a WorkOrder, and how much — not limited to what
    the plan suggests via MaintenancePlanSupply: a work order can use any supply, in any
    quantity, covering repairs that reach beyond the originally scheduled parts."""

    __tablename__ = "work_order_supply_usages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    work_order_id: Mapped[int] = mapped_column(
        ForeignKey("work_orders.id", ondelete="CASCADE"), nullable=False
    )
    supply_id: Mapped[int] = mapped_column(
        ForeignKey("supplies.id", ondelete="CASCADE"), nullable=False
    )
    quantity_used: Mapped[int] = mapped_column(Integer, nullable=False)

    work_order: Mapped["WorkOrder"] = relationship(back_populates="supply_usages")
    supply: Mapped["Supply"] = relationship(back_populates="usage_links")


class Location(Base):
    """A room or area of the property (e.g. 'Kitchen', 'Garage'), for organizing assets
    physically. Asset.location_id references this."""

    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    parent_location_id: Mapped[int | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    parent: Mapped["Location | None"] = relationship(
        back_populates="children", remote_side=[id]
    )
    children: Mapped[list["Location"]] = relationship(back_populates="parent")


class ServiceProvider(Base):
    """A contractor/technician (plumber, electrician, appliance repair) — a lean contact
    book, not a vendor-management module. Referenced (optionally) by WorkOrder.provider_id."""

    __tablename__ = "service_providers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    specialty: Mapped[str | None] = mapped_column(String(100), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
