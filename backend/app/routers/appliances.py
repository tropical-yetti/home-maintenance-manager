from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/appliances", tags=["appliances"])


@router.get("", response_model=list[schemas.Appliance])
def list_appliances(db: Session = Depends(get_db)):
    return db.query(models.Appliance).order_by(models.Appliance.name).all()


@router.post("", response_model=schemas.Appliance, status_code=201)
def create_appliance(payload: schemas.ApplianceCreate, db: Session = Depends(get_db)):
    appliance = models.Appliance(**payload.model_dump())
    db.add(appliance)
    db.commit()
    db.refresh(appliance)
    return appliance


@router.get("/{appliance_id}", response_model=schemas.Appliance)
def get_appliance(appliance_id: int, db: Session = Depends(get_db)):
    appliance = db.get(models.Appliance, appliance_id)
    if appliance is None:
        raise HTTPException(status_code=404, detail="Appliance not found")
    return appliance


@router.put("/{appliance_id}", response_model=schemas.Appliance)
def update_appliance(
    appliance_id: int, payload: schemas.ApplianceUpdate, db: Session = Depends(get_db)
):
    appliance = db.get(models.Appliance, appliance_id)
    if appliance is None:
        raise HTTPException(status_code=404, detail="Appliance not found")
    for field, value in payload.model_dump().items():
        setattr(appliance, field, value)
    db.commit()
    db.refresh(appliance)
    return appliance


@router.delete("/{appliance_id}", status_code=204)
def delete_appliance(appliance_id: int, db: Session = Depends(get_db)):
    appliance = db.get(models.Appliance, appliance_id)
    if appliance is None:
        raise HTTPException(status_code=404, detail="Appliance not found")
    db.delete(appliance)
    db.commit()
