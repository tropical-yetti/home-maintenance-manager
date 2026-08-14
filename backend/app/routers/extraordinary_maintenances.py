from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/extraordinary-maintenances", tags=["extraordinary-maintenances"])


def _validate_refs(payload, db: Session):
    if db.get(models.Appliance, payload.appliance_id) is None:
        raise HTTPException(status_code=404, detail="Appliance not found")
    if payload.replaced_maintenance_item_id is not None:
        if db.get(models.MaintenanceItem, payload.replaced_maintenance_item_id) is None:
            raise HTTPException(status_code=404, detail="Maintenance item not found")


def _sync_replaced_item_cycle(entry: models.ExtraordinaryMaintenance, db: Session):
    """An extraordinary maintenance that replaces a maintenance item counts as
    performing that maintenance: it resets the item's cycle (last/next due),
    same as logging a regular completion, even if done ahead of schedule."""
    if entry.replaced_maintenance_item_id is None:
        return
    item = db.get(models.MaintenanceItem, entry.replaced_maintenance_item_id)
    item.last_performed_at = entry.performed_at
    db.commit()


@router.get("", response_model=list[schemas.ExtraordinaryMaintenance])
def list_extraordinary_maintenances(appliance_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(models.ExtraordinaryMaintenance)
    if appliance_id is not None:
        query = query.filter(models.ExtraordinaryMaintenance.appliance_id == appliance_id)
    return query.order_by(models.ExtraordinaryMaintenance.performed_at.desc()).all()


@router.post("", response_model=schemas.ExtraordinaryMaintenance, status_code=201)
def create_extraordinary_maintenance(
    payload: schemas.ExtraordinaryMaintenanceCreate, db: Session = Depends(get_db)
):
    _validate_refs(payload, db)
    entry = models.ExtraordinaryMaintenance(**payload.model_dump())
    db.add(entry)
    db.commit()
    db.refresh(entry)
    _sync_replaced_item_cycle(entry, db)
    return entry


@router.get("/{entry_id}", response_model=schemas.ExtraordinaryMaintenance)
def get_extraordinary_maintenance(entry_id: int, db: Session = Depends(get_db)):
    entry = db.get(models.ExtraordinaryMaintenance, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Extraordinary maintenance not found")
    return entry


@router.put("/{entry_id}", response_model=schemas.ExtraordinaryMaintenance)
def update_extraordinary_maintenance(
    entry_id: int, payload: schemas.ExtraordinaryMaintenanceUpdate, db: Session = Depends(get_db)
):
    entry = db.get(models.ExtraordinaryMaintenance, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Extraordinary maintenance not found")
    _validate_refs(payload, db)
    for field, value in payload.model_dump().items():
        setattr(entry, field, value)
    db.commit()
    db.refresh(entry)
    _sync_replaced_item_cycle(entry, db)
    return entry


@router.delete("/{entry_id}", status_code=204)
def delete_extraordinary_maintenance(entry_id: int, db: Session = Depends(get_db)):
    entry = db.get(models.ExtraordinaryMaintenance, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Extraordinary maintenance not found")
    db.delete(entry)
    db.commit()
