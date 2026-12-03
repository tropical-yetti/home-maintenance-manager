from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/supplies", tags=["supplies"])


@router.get("", response_model=list[schemas.Supply])
def list_supplies(db: Session = Depends(get_db)):
    return db.query(models.Supply).order_by(models.Supply.name).all()


@router.post("", response_model=schemas.Supply, status_code=201)
def create_supply(payload: schemas.SupplyCreate, db: Session = Depends(get_db)):
    if payload.maintenance_item_id is not None:
        if db.get(models.MaintenancePlan, payload.maintenance_item_id) is None:
            raise HTTPException(status_code=404, detail="Maintenance plan not found")
    supply = models.Supply(**payload.model_dump())
    db.add(supply)
    db.commit()
    db.refresh(supply)
    return supply


@router.get("/{supply_id}", response_model=schemas.Supply)
def get_supply(supply_id: int, db: Session = Depends(get_db)):
    supply = db.get(models.Supply, supply_id)
    if supply is None:
        raise HTTPException(status_code=404, detail="Supply not found")
    return supply


@router.put("/{supply_id}", response_model=schemas.Supply)
def update_supply(supply_id: int, payload: schemas.SupplyUpdate, db: Session = Depends(get_db)):
    supply = db.get(models.Supply, supply_id)
    if supply is None:
        raise HTTPException(status_code=404, detail="Supply not found")
    if payload.maintenance_item_id is not None:
        if db.get(models.MaintenancePlan, payload.maintenance_item_id) is None:
            raise HTTPException(status_code=404, detail="Maintenance plan not found")
    for field, value in payload.model_dump().items():
        setattr(supply, field, value)
    db.commit()
    db.refresh(supply)
    return supply


@router.delete("/{supply_id}", status_code=204)
def delete_supply(supply_id: int, db: Session = Depends(get_db)):
    supply = db.get(models.Supply, supply_id)
    if supply is None:
        raise HTTPException(status_code=404, detail="Supply not found")
    db.delete(supply)
    db.commit()
