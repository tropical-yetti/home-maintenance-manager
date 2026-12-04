from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from dateutil.relativedelta import relativedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/budget", tags=["budget"])

CENTS = Decimal("0.01")
AVG_MONTH_DAYS = Decimal("30.44")


def _round(value: Decimal) -> Decimal:
    return value.quantize(CENTS, rounding=ROUND_HALF_UP)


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
        contribution = asset.monthly_capex_provision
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


def get_budget_forecast(db: Session, months: int) -> list[schemas.BudgetForecastMonth]:
    """PLAN.md §4.2.B: projects, month by month, exactly when each active time-cadenced
    MaintenancePlan will next come due (and recur, within the window) and the expected
    disbursement in that specific month — so months with a pile-up of due dates stand
    out, rather than just a smoothed monthly average like opex_prev."""
    today = date.today()
    window_start = date(today.year, today.month, 1)
    window_months = [window_start + relativedelta(months=i) for i in range(months)]
    horizon_end = window_months[-1] + relativedelta(months=1) - relativedelta(days=1)

    buckets: dict[date, list[schemas.BudgetForecastPlanDue]] = {m: [] for m in window_months}

    active_plans = (
        db.query(models.MaintenancePlan)
        .join(models.Asset)
        .filter(models.Asset.status == "active")
        .all()
    )
    for plan in active_plans:
        # next_due_at is already None for a meter-only plan (no interval_months) or one
        # that's never been performed — same exclusions as opex_prev, neither has a
        # calendar cadence to project from yet.
        if plan.next_due_at is None:
            continue
        effective_cost, has_estimate = _plan_effective_cost(plan)
        # An overdue plan's single upcoming disbursement lands in the current month,
        # not one entry per missed interval — performing it once resets the cycle.
        occurrence = max(plan.next_due_at, today)
        while occurrence <= horizon_end:
            bucket = date(occurrence.year, occurrence.month, 1)
            buckets[bucket].append(
                schemas.BudgetForecastPlanDue(
                    maintenance_plan_id=plan.id,
                    plan_name=plan.name,
                    asset_name=plan.asset.name,
                    expected_cost=_round(effective_cost),
                    has_estimate=has_estimate,
                )
            )
            occurrence = occurrence + relativedelta(months=plan.interval_months)

    return [
        schemas.BudgetForecastMonth(
            month=month.strftime("%Y-%m"),
            total=_round(sum((due.expected_cost for due in buckets[month]), Decimal("0"))),
            due=buckets[month],
        )
        for month in window_months
    ]


def get_budget_history(db: Session, period_start: date, period_end: date) -> schemas.BudgetHistory:
    """PLAN.md §4.2's third view: Realizado vs. Estimado by category over an arbitrary
    past period. "Realizado" sums every WorkOrder's actual cost in the period, across
    *all* assets (including retired ones) — unlike the forward-looking budget
    endpoints, a retired asset's historical spend still happened and belongs in the
    record. "Estimado" scales *today's* recommended monthly rate (capex + opex +
    buffer, from get_budget_summary, active assets only) by the period's length —
    there's no stored snapshot of past asset/plan configuration to compute an
    estimate as of that time, so the current rate is used as the best available
    proxy (documented limitation, see DECISIONS.md)."""
    realized_by_category: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    work_orders_in_range = (
        db.query(models.WorkOrder)
        .join(models.Asset)
        .filter(
            models.WorkOrder.performed_at >= period_start,
            models.WorkOrder.performed_at <= period_end,
        )
        .all()
    )
    for work_order in work_orders_in_range:
        realized_by_category[work_order.asset.category] += work_order.cost

    summary = get_budget_summary(db)
    monthly_rate_by_category = {
        breakdown.category: breakdown.capex_mensal + breakdown.opex_prev + breakdown.buffer_opex
        for breakdown in summary.by_category
    }

    months = Decimal((period_end - period_start).days + 1) / AVG_MONTH_DAYS

    categories = sorted(set(realized_by_category) | set(monthly_rate_by_category))
    by_category = []
    for category in categories:
        realized = realized_by_category.get(category, Decimal("0"))
        estimated = monthly_rate_by_category.get(category, Decimal("0")) * months
        by_category.append(
            schemas.BudgetHistoryCategoryBreakdown(
                category=category,
                realized=_round(realized),
                estimated=_round(estimated),
                variance=_round(realized - estimated),
            )
        )

    total_realized = sum(realized_by_category.values(), Decimal("0"))
    total_estimated = sum(monthly_rate_by_category.values(), Decimal("0")) * months

    return schemas.BudgetHistory(
        period_start=period_start,
        period_end=period_end,
        months=_round(months),
        realized=_round(total_realized),
        estimated=_round(total_estimated),
        variance=_round(total_realized - total_estimated),
        by_category=by_category,
    )


@router.get("/summary", response_model=schemas.BudgetSummary)
def read_budget_summary(db: Session = Depends(get_db)):
    return get_budget_summary(db)


@router.get("/forecast", response_model=list[schemas.BudgetForecastMonth])
def read_budget_forecast(months: int = Query(12, ge=1, le=60), db: Session = Depends(get_db)):
    return get_budget_forecast(db, months)


@router.get("/history", response_model=schemas.BudgetHistory)
def read_budget_history(
    from_: date = Query(..., alias="from"),
    to: date = Query(...),
    db: Session = Depends(get_db),
):
    if to < from_:
        raise HTTPException(status_code=400, detail="'to' must not be before 'from'")
    return get_budget_history(db, from_, to)
