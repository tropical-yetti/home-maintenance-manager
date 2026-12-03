from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/maintenance-plans", tags=["maintenance-plans"])


def detach_dangling_references(plan_id: int, db: Session):
    """Before a MaintenancePlan is deleted (directly, or via its asset cascading), null
    out any WorkOrder rows still pointing to it — it's a permanent historical record and
    should survive losing the plan it referenced, and with PRAGMA foreign_keys=ON,
    leaving a dangling reference would make the delete fail outright instead of just
    going unnoticed. (MaintenancePlanSupply rows need no such handling: their FK is
    ondelete="CASCADE", so the database removes them on its own.)"""
    db.query(models.WorkOrder).filter(models.WorkOrder.maintenance_plan_id == plan_id).update(
        {"maintenance_plan_id": None}
    )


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
