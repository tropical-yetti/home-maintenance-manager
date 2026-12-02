from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/maintenance-items", tags=["maintenance-items"])


def detach_dangling_references(item_id: int, db: Session):
    """Before a MaintenanceItem is deleted (directly, or via its appliance cascading),
    null out any Supply/ExtraordinaryMaintenance rows still pointing to it. Both are
    historical/standalone records and should survive losing the item they referenced —
    and with PRAGMA foreign_keys=ON, leaving a dangling reference would make the delete
    fail outright instead of just going unnoticed."""
    db.query(models.Supply).filter(models.Supply.maintenance_item_id == item_id).update(
        {"maintenance_item_id": None}
    )
    db.query(models.ExtraordinaryMaintenance).filter(
        models.ExtraordinaryMaintenance.replaced_maintenance_item_id == item_id
    ).update({"replaced_maintenance_item_id": None})


@router.get("", response_model=list[schemas.MaintenanceItem])
def list_maintenance_items(appliance_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(models.MaintenanceItem)
    if appliance_id is not None:
        query = query.filter(models.MaintenanceItem.appliance_id == appliance_id)
    return query.order_by(models.MaintenanceItem.name).all()


@router.post("", response_model=schemas.MaintenanceItem, status_code=201)
def create_maintenance_item(
    payload: schemas.MaintenanceItemCreate, db: Session = Depends(get_db)
):
    if db.get(models.Appliance, payload.appliance_id) is None:
        raise HTTPException(status_code=404, detail="Appliance not found")
    item = models.MaintenanceItem(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/{item_id}", response_model=schemas.MaintenanceItem)
def get_maintenance_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(models.MaintenanceItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Maintenance item not found")
    return item


@router.put("/{item_id}", response_model=schemas.MaintenanceItem)
def update_maintenance_item(
    item_id: int, payload: schemas.MaintenanceItemUpdate, db: Session = Depends(get_db)
):
    item = db.get(models.MaintenanceItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Maintenance item not found")
    if db.get(models.Appliance, payload.appliance_id) is None:
        raise HTTPException(status_code=404, detail="Appliance not found")
    for field, value in payload.model_dump().items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=204)
def delete_maintenance_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(models.MaintenanceItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Maintenance item not found")
    detach_dangling_references(item_id, db)
    db.delete(item)
    db.commit()


@router.post("/{item_id}/log-completion", response_model=schemas.MaintenanceItem)
def log_completion(
    item_id: int, payload: schemas.MaintenanceCompletion, db: Session = Depends(get_db)
):
    """Record that this maintenance item's task was just performed, resetting its forecast."""
    item = db.get(models.MaintenanceItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Maintenance item not found")
    item.last_performed_at = payload.performed_at
    # Consumes one unit of whatever's being tracked (e.g. a spare filter). Allowed to go
    # negative/below zero: that just means it wasn't in stock and was bought specifically
    # for this maintenance — it must never block logging the maintenance itself. Items not
    # tracking stock at all (quantity_in_stock is None) are left untouched.
    if item.quantity_in_stock is not None:
        item.quantity_in_stock -= 1
    db.commit()
    db.refresh(item)
    return item
