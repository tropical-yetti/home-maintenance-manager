from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/forecast", tags=["forecast"])

# PLAN.md §4.1: revised from the original 15-day badge threshold.
DUE_SOON_WINDOW_DAYS = 30
METER_DUE_SOON_FRACTION = 0.10


def _status(plan: models.MaintenancePlan, current_meter: int | None, today: date) -> str:
    """Time and meter criteria are evaluated independently, and whichever is more
    critical wins (PLAN.md §4.1) — e.g. a plan that's "ok" by date but overdue by
    meter is still overdue overall."""
    if plan.last_performed_at is None and plan.last_performed_meter is None:
        return "unscheduled"

    next_due_at = plan.next_due_at
    next_due_meter = plan.next_due_meter

    time_overdue = next_due_at is not None and next_due_at < today
    meter_overdue = (
        next_due_meter is not None and current_meter is not None and current_meter > next_due_meter
    )
    if time_overdue or meter_overdue:
        return "overdue"

    time_due_soon = next_due_at is not None and next_due_at <= today + timedelta(
        days=DUE_SOON_WINDOW_DAYS
    )
    meter_due_soon = (
        next_due_meter is not None
        and current_meter is not None
        and plan.interval_meter is not None
        and (next_due_meter - current_meter) <= METER_DUE_SOON_FRACTION * plan.interval_meter
    )
    if time_due_soon or meter_due_soon:
        return "due_soon"

    return "ok"


def _missing_supplies(plan: models.MaintenancePlan) -> list[schemas.MissingSupply]:
    """PLAN.md §4.1.4: a plan can have more than one suggested supply running low at
    once. Untracked supplies (quantity_in_stock is None) are skipped — there's nothing
    to compare the suggested quantity against."""
    missing = []
    for link in plan.plan_supplies:
        stock = link.supply.quantity_in_stock
        if stock is not None and stock < link.default_quantity:
            missing.append(
                schemas.MissingSupply(
                    supply_id=link.supply_id,
                    name=link.supply.name,
                    quantity_in_stock=stock,
                    default_quantity=link.default_quantity,
                )
            )
    return missing


@router.get("", response_model=list[schemas.MaintenancePlanForecast])
def get_forecast(db: Session = Depends(get_db)):
    """Maintenance forecast for every maintenance plan on an active asset, used to
    power due/overdue notifications. Plans on a retired/in_maintenance asset are
    excluded (PLAN.md §4.1) — there's nothing to warn about on an asset that isn't
    actively in service."""
    today = date.today()
    plans = (
        db.query(models.MaintenancePlan)
        .join(models.Asset)
        .filter(models.Asset.status == "active")
        .all()
    )

    order = {"overdue": 0, "due_soon": 1, "unscheduled": 2, "ok": 3}
    results = []
    for plan in plans:
        results.append(
            schemas.MaintenancePlanForecast(
                id=plan.id,
                asset_id=plan.asset_id,
                asset_name=plan.asset.name,
                sku=plan.sku,
                name=plan.name,
                description=plan.description,
                interval_months=plan.interval_months,
                interval_meter=plan.interval_meter,
                last_performed_at=plan.last_performed_at,
                last_performed_meter=plan.last_performed_meter,
                created_at=plan.created_at,
                next_due_at=plan.next_due_at,
                next_due_meter=plan.next_due_meter,
                status=_status(plan, plan.asset.current_meter, today),
                missing_supplies=_missing_supplies(plan),
            )
        )

    results.sort(key=lambda r: (order[r.status], r.next_due_at or date.max))
    return results
