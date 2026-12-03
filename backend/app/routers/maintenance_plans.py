from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/maintenance-plans", tags=["maintenance-plans"])


def detach_dangling_references(plan_id: int, db: Session):
    """Before a MaintenancePlan is deleted (directly, or via its asset cascading),
    null out any Supply/ExtraordinaryMaintenance rows still pointing to it. Both are
    historical/standalone records and should survive losing the plan they referenced —
    and with PRAGMA foreign_keys=ON, leaving a dangling reference would make the delete
    fail outright instead of just going unnoticed."""
    db.query(models.Supply).filter(models.Supply.maintenance_item_id == plan_id).update(
        {"maintenance_item_id": None}
    )
    db.query(models.ExtraordinaryMaintenance).filter(
        models.ExtraordinaryMaintenance.replaced_maintenance_item_id == plan_id
    ).update({"replaced_maintenance_item_id": None})


@router.get("", response_model=list[schemas.MaintenancePlan])
def list_maintenance_plans(asset_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(models.MaintenancePlan)
    if asset_id is not None:
        query = query.filter(models.MaintenancePlan.asset_id == asset_id)
    return query.order_by(models.MaintenancePlan.name).all()


@router.post("", response_model=schemas.MaintenancePlan, status_code=201)
def create_maintenance_plan(
    payload: schemas.MaintenancePlanCreate, db: Session = Depends(get_db)
):
    if db.get(models.Asset, payload.asset_id) is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    plan = models.MaintenancePlan(**payload.model_dump())
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


@router.get("/{plan_id}", response_model=schemas.MaintenancePlan)
def get_maintenance_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = db.get(models.MaintenancePlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Maintenance plan not found")
    return plan


@router.put("/{plan_id}", response_model=schemas.MaintenancePlan)
def update_maintenance_plan(
    plan_id: int, payload: schemas.MaintenancePlanUpdate, db: Session = Depends(get_db)
):
    plan = db.get(models.MaintenancePlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Maintenance plan not found")
    if db.get(models.Asset, payload.asset_id) is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    for field, value in payload.model_dump().items():
        setattr(plan, field, value)
    db.commit()
    db.refresh(plan)
    return plan


@router.delete("/{plan_id}", status_code=204)
def delete_maintenance_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = db.get(models.MaintenancePlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Maintenance plan not found")
    detach_dangling_references(plan_id, db)
    db.delete(plan)
    db.commit()


@router.post("/{plan_id}/log-completion", response_model=schemas.MaintenancePlan)
def log_completion(
    plan_id: int, payload: schemas.MaintenanceCompletion, db: Session = Depends(get_db)
):
    """Record that this maintenance plan's task was just performed, resetting its forecast."""
    plan = db.get(models.MaintenancePlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Maintenance plan not found")
    plan.last_performed_at = payload.performed_at
    # Consumes one unit of whatever's being tracked (e.g. a spare filter). Allowed to go
    # negative/below zero: that just means it wasn't in stock and was bought specifically
    # for this maintenance — it must never block logging the maintenance itself. Plans not
    # tracking stock at all (quantity_in_stock is None) are left untouched.
    if plan.quantity_in_stock is not None:
        plan.quantity_in_stock -= 1
    db.commit()
    db.refresh(plan)
    return plan
