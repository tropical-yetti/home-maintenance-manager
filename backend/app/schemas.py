from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, model_validator


# ---------- Asset ----------


class AssetBase(BaseModel):
    parent_id: int | None = None
    location_id: int | None = None
    category: str = "appliance"
    status: str = "active"
    name: str
    brand: str | None = None
    model: str | None = None
    description: str | None = None
    purchase_value: Decimal | None = None
    purchase_date: date | None = None
    useful_life_months: int | None = None
    warranty_expiry_date: date | None = None
    replacement_value: Decimal | None = None
    residual_value: Decimal = Decimal("0.00")
    current_meter: int | None = None
    meter_unit: str | None = None


class AssetCreate(AssetBase):
    pass


class AssetUpdate(AssetBase):
    pass


class Asset(AssetBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    # Original filenames only (for display / knowing a manual is attached); the
    # server-generated on-disk name is an implementation detail, never exposed.
    instruction_manual_original_name: str | None = None
    service_manual_original_name: str | None = None
    # Computed, not stored (PLAN.md §2.4/§4.3) — a single source of truth in
    # app/models.py rather than re-derived in the frontend or duplicated elsewhere.
    monthly_capex_provision: Decimal | None = None
    tco: Decimal | None = None
    pct_life_used: Decimal | None = None
    fatigue_index: Decimal | None = None
    replacement_alert: str | None = None  # "warning" | "critical" | None


# ---------- MaintenancePlan ----------


class MaintenancePlanBase(BaseModel):
    asset_id: int
    sku: str | None = None
    name: str
    description: str | None = None
    interval_months: int | None = None
    interval_meter: int | None = None
    estimated_cost: Decimal | None = None

    @model_validator(mode="after")
    def _require_at_least_one_interval(self):
        if self.interval_months is None and self.interval_meter is None:
            raise ValueError("At least one of interval_months or interval_meter is required")
        return self


class MaintenancePlanCreate(MaintenancePlanBase):
    pass


class MaintenancePlanUpdate(MaintenancePlanBase):
    pass


class MaintenancePlan(MaintenancePlanBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    last_performed_at: date | None
    last_performed_meter: int | None
    created_at: datetime


class MissingSupply(BaseModel):
    supply_id: int
    name: str
    quantity_in_stock: int
    default_quantity: int


class MaintenancePlanForecast(MaintenancePlan):
    asset_name: str
    next_due_at: date | None
    next_due_meter: int | None
    status: str  # "overdue" | "due_soon" | "ok" | "unscheduled"
    # Complementary alert (PLAN.md §4.1.4), independent of `status` — a plan can have
    # zero or more supplies suggested via MaintenancePlanSupply whose Supply.quantity_in_stock
    # has fallen below what's needed. Untracked supplies (quantity_in_stock is None) are
    # never flagged — there's nothing to compare against.
    missing_supplies: list[MissingSupply] = []


# ---------- Supply ----------


class SupplyBase(BaseModel):
    name: str
    sku: str | None = None
    description: str | None = None
    unit: str | None = None
    quantity_in_stock: int | None = None
    unit_cost: Decimal | None = None


class SupplyCreate(SupplyBase):
    pass


class SupplyUpdate(SupplyBase):
    pass


class Supply(SupplyBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime


# ---------- MaintenancePlanSupply ----------


class MaintenancePlanSupplyBase(BaseModel):
    maintenance_plan_id: int
    supply_id: int
    default_quantity: int = 1


class MaintenancePlanSupplyCreate(MaintenancePlanSupplyBase):
    pass


class MaintenancePlanSupplyUpdate(BaseModel):
    default_quantity: int = 1


class MaintenancePlanSupply(MaintenancePlanSupplyBase):
    model_config = ConfigDict(from_attributes=True)

    id: int


# ---------- WorkOrder ----------


class WorkOrderSupplyUsageBase(BaseModel):
    supply_id: int
    quantity_used: int


class WorkOrderSupplyUsageCreate(WorkOrderSupplyUsageBase):
    pass


class WorkOrderSupplyUsage(WorkOrderSupplyUsageBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    work_order_id: int


class WorkOrderBase(BaseModel):
    asset_id: int
    maintenance_plan_id: int | None = None
    provider_id: int | None = None
    work_type: str
    performed_at: date
    meter_at_execution: int | None = None
    description: str
    cost: Decimal = Decimal("0.00")
    extends_life_months: int | None = None
    notes: str | None = None


class WorkOrderCreate(WorkOrderBase):
    supply_usages: list[WorkOrderSupplyUsageCreate] = []


class WorkOrderUpdate(WorkOrderBase):
    supply_usages: list[WorkOrderSupplyUsageCreate] = []


class WorkOrder(WorkOrderBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    supply_usages: list[WorkOrderSupplyUsage] = []
    # Original filename only (for display / knowing a receipt is attached); the
    # server-generated on-disk name is an implementation detail, never exposed.
    receipt_original_name: str | None = None


# ---------- Location ----------


class LocationBase(BaseModel):
    name: str
    parent_location_id: int | None = None


class LocationCreate(LocationBase):
    pass


class LocationUpdate(LocationBase):
    pass


class Location(LocationBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime


# ---------- ServiceProvider ----------


class ServiceProviderBase(BaseModel):
    name: str
    specialty: str | None = None
    phone: str | None = None
    email: str | None = None
    notes: str | None = None


class ServiceProviderCreate(ServiceProviderBase):
    pass


class ServiceProviderUpdate(ServiceProviderBase):
    pass


class ServiceProvider(ServiceProviderBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime


# ---------- Budget ----------


class BudgetCategoryBreakdown(BaseModel):
    category: str
    capex_mensal: Decimal
    opex_prev: Decimal
    buffer_opex: Decimal
    total: Decimal


class BudgetSummary(BaseModel):
    capex_mensal: Decimal
    opex_prev: Decimal
    buffer_opex: Decimal
    total: Decimal
    by_category: list[BudgetCategoryBreakdown]
    # Names of active assets/plans excluded from an estimate for lack of data (PLAN.md
    # §4.2.A: "sem estimativa" must be signaled, not silently treated as zero cost).
    assets_without_estimate: list[str]
    plans_without_estimate: list[str]


class BudgetForecastPlanDue(BaseModel):
    maintenance_plan_id: int
    plan_name: str
    asset_name: str
    expected_cost: Decimal
    # False means expected_cost fell back to 0.00 for lack of an estimate (same
    # three-tier fallback as BudgetSummary.opex_prev) — flagged per-occurrence here
    # rather than in a separate names list, since each occurrence already names its
    # own plan.
    has_estimate: bool


class BudgetForecastMonth(BaseModel):
    month: str  # "YYYY-MM"
    total: Decimal
    due: list[BudgetForecastPlanDue]


class BudgetHistoryCategoryBreakdown(BaseModel):
    category: str
    realized: Decimal
    estimated: Decimal
    # realized - estimated: positive means the category spent more than the
    # recommended monthly rate would project for this period's length.
    variance: Decimal


class BudgetHistory(BaseModel):
    period_start: date
    period_end: date
    # Period length in average-length (30.44-day) months — how `estimated` scales
    # the current recommended monthly rate to this period, since there's no
    # historical snapshot of past asset/plan configuration to compute against.
    months: Decimal
    realized: Decimal
    estimated: Decimal
    variance: Decimal
    by_category: list[BudgetHistoryCategoryBreakdown]
