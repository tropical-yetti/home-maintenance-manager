from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/maintenance-plan-supplies", tags=["maintenance-plan-supplies"])


def _validate_refs(payload, db: Session):
    if db.get(models.MaintenancePlan, payload.maintenance_plan_id) is None:
        raise HTTPException(status_code=404, detail="Maintenance plan not found")
    if db.get(models.Supply, payload.supply_id) is None:
        raise HTTPException(status_code=404, detail="Supply not found")


@router.get("", response_model=list[schemas.MaintenancePlanSupply])
def list_maintenance_plan_supplies(
    maintenance_plan_id: int | None = None, db: Session = Depends(get_db)
):
    query = db.query(models.MaintenancePlanSupply)
    if maintenance_plan_id is not None:
        query = query.filter(
            models.MaintenancePlanSupply.maintenance_plan_id == maintenance_plan_id
        )
    return query.order_by(models.MaintenancePlanSupply.id).all()


@router.post("", response_model=schemas.MaintenancePlanSupply, status_code=201)
def create_maintenance_plan_supply(
    payload: schemas.MaintenancePlanSupplyCreate, db: Session = Depends(get_db)
):
    _validate_refs(payload, db)
    link = models.MaintenancePlanSupply(**payload.model_dump())
    db.add(link)
    db.commit()
    db.refresh(link)
    return link


@router.get("/{link_id}", response_model=schemas.MaintenancePlanSupply)
def get_maintenance_plan_supply(link_id: int, db: Session = Depends(get_db)):
    link = db.get(models.MaintenancePlanSupply, link_id)
    if link is None:
        raise HTTPException(status_code=404, detail="Maintenance plan supply link not found")
    return link


@router.put("/{link_id}", response_model=schemas.MaintenancePlanSupply)
def update_maintenance_plan_supply(
    link_id: int, payload: schemas.MaintenancePlanSupplyUpdate, db: Session = Depends(get_db)
):
    link = db.get(models.MaintenancePlanSupply, link_id)
    if link is None:
        raise HTTPException(status_code=404, detail="Maintenance plan supply link not found")
    link.default_quantity = payload.default_quantity
    db.commit()
    db.refresh(link)
    return link


@router.delete("/{link_id}", status_code=204)
def delete_maintenance_plan_supply(link_id: int, db: Session = Depends(get_db)):
    link = db.get(models.MaintenancePlanSupply, link_id)
    if link is None:
        raise HTTPException(status_code=404, detail="Maintenance plan supply link not found")
    db.delete(link)
    db.commit()
