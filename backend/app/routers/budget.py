from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from dateutil.relativedelta import relativedelta
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/budget", tags=["budget"])

CENTS = Decimal("0.01")


def _round(value: Decimal) -> Decimal:
    return value.quantize(CENTS, rounding=ROUND_HALF_UP)


def _asset_capex(asset: models.Asset) -> Decimal | None:
    """PLAN.md §4.2.A.1: max(0, V_base - residual) / useful_life_months. None (rather
    than silently 0) when there isn't enough data to amortize — the caller flags these
    separately so the summary signals "sem estimativa" instead of masking the gap."""
    base_value = asset.replacement_value if asset.replacement_value is not None else asset.purchase_value
    if base_value is None or not asset.useful_life_months:
        return None
    return max(Decimal("0"), base_value - asset.residual_value) / asset.useful_life_months


def _plan_effective_cost(plan: models.MaintenancePlan) -> tuple[Decimal, bool]:
    """PLAN.md §4.2.A.2's three-tier fallback. The bool is True once a real estimate was
    found (either the plan's own estimate or preventive history) — False means the 0.00
    fallback was used and the caller should flag the plan as "sem estimativa"."""
    if plan.estimated_cost is not None:
        return plan.estimated_cost, True
    preventive_costs = [wo.cost for wo in plan.work_orders if wo.work_type == "preventive"]
    if preventive_costs:
        return sum(preventive_costs) / len(preventive_costs), True
    return Decimal("0.00"), False


def get_budget_summary(db: Session) -> schemas.BudgetSummary:
    today = date.today()
    one_year_ago = today - relativedelta(months=12)

    capex_by_category: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    opex_by_category: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    buffer_by_category: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    assets_without_estimate: list[str] = []
    plans_without_estimate: list[str] = []

    active_assets = db.query(models.Asset).filter(models.Asset.status == "active").all()
    for asset in active_assets:
        contribution = _asset_capex(asset)
        if contribution is None:
            assets_without_estimate.append(asset.name)
            continue
        capex_by_category[asset.category] += contribution

    active_plans = (
        db.query(models.MaintenancePlan)
        .join(models.Asset)
        .filter(models.Asset.status == "active")
        .all()
    )
    for plan in active_plans:
        # A meter-only plan (no interval_months) has no monthly cadence to amortize
        # against — excluded from OPEX_prev entirely, not flagged as "sem estimativa"
        # (it's not a data gap, just a different kind of plan).
        if not plan.interval_months:
            continue
        effective_cost, has_estimate = _plan_effective_cost(plan)
        if not has_estimate:
            plans_without_estimate.append(plan.name)
        opex_by_category[plan.asset.category] += effective_cost / plan.interval_months

    corrective_work_orders = (
        db.query(models.WorkOrder)
        .join(models.Asset)
        .filter(
            models.WorkOrder.work_type == "corrective",
            models.WorkOrder.performed_at >= one_year_ago,
            models.Asset.status == "active",
        )
        .all()
    )
    for work_order in corrective_work_orders:
        buffer_by_category[work_order.asset.category] += work_order.cost / 12

    categories = sorted(set(capex_by_category) | set(opex_by_category) | set(buffer_by_category))
    by_category = []
    for category in categories:
        capex = capex_by_category[category]
        opex = opex_by_category[category]
        buffer_opex = buffer_by_category[category]
        by_category.append(
            schemas.BudgetCategoryBreakdown(
                category=category,
                capex_mensal=_round(capex),
                opex_prev=_round(opex),
                buffer_opex=_round(buffer_opex),
                total=_round(capex + opex + buffer_opex),
            )
        )

    total_capex = sum(capex_by_category.values(), Decimal("0"))
    total_opex = sum(opex_by_category.values(), Decimal("0"))
    total_buffer = sum(buffer_by_category.values(), Decimal("0"))

    return schemas.BudgetSummary(
        capex_mensal=_round(total_capex),
        opex_prev=_round(total_opex),
        buffer_opex=_round(total_buffer),
        total=_round(total_capex + total_opex + total_buffer),
        by_category=by_category,
        assets_without_estimate=assets_without_estimate,
        plans_without_estimate=plans_without_estimate,
    )


@router.get("/summary", response_model=schemas.BudgetSummary)
def read_budget_summary(db: Session = Depends(get_db)):
    return get_budget_summary(db)
