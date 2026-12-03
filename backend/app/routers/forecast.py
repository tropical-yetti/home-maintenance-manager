from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/forecast", tags=["forecast"])

DUE_SOON_WINDOW_DAYS = 15


def _status(next_due_at: date | None, today: date) -> str:
    if next_due_at is None:
        return "unscheduled"
    if next_due_at < today:
        return "overdue"
    if next_due_at <= today + timedelta(days=DUE_SOON_WINDOW_DAYS):
        return "due_soon"
    return "ok"


@router.get("", response_model=list[schemas.MaintenancePlanForecast])
def get_forecast(db: Session = Depends(get_db)):
    """Maintenance forecast for every maintenance plan, used to power due/overdue notifications."""
    today = date.today()
    plans = db.query(models.MaintenancePlan).all()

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
                status=_status(plan.next_due_at, today),
            )
        )

    results.sort(key=lambda r: (order[r.status], r.next_due_at or date.max))
    return results
