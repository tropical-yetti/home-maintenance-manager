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


@router.get("", response_model=list[schemas.MaintenanceItemForecast])
def get_forecast(db: Session = Depends(get_db)):
    """Maintenance forecast for every maintenance item, used to power due/overdue notifications."""
    today = date.today()
    items = db.query(models.MaintenanceItem).all()

    order = {"overdue": 0, "due_soon": 1, "unscheduled": 2, "ok": 3}
    results = []
    for item in items:
        results.append(
            schemas.MaintenanceItemForecast(
                id=item.id,
                appliance_id=item.appliance_id,
                appliance_name=item.appliance.name,
                sku=item.sku,
                name=item.name,
                description=item.description,
                interval_months=item.interval_months,
                last_performed_at=item.last_performed_at,
                created_at=item.created_at,
                next_due_at=item.next_due_at,
                status=_status(item.next_due_at, today),
            )
        )

    results.sort(key=lambda r: (order[r.status], r.next_due_at or date.max))
    return results
