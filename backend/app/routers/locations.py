from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/locations", tags=["locations"])


def _validate_parent(payload, db: Session, location_id: int | None = None):
    if payload.parent_location_id is None:
        return
    if payload.parent_location_id == location_id:
        raise HTTPException(status_code=400, detail="A location cannot be its own parent")
    if db.get(models.Location, payload.parent_location_id) is None:
        raise HTTPException(status_code=404, detail="Parent location not found")


@router.get("", response_model=list[schemas.Location])
def list_locations(db: Session = Depends(get_db)):
    return db.query(models.Location).order_by(models.Location.name).all()


@router.post("", response_model=schemas.Location, status_code=201)
def create_location(payload: schemas.LocationCreate, db: Session = Depends(get_db)):
    _validate_parent(payload, db)
    location = models.Location(**payload.model_dump())
    db.add(location)
    db.commit()
    db.refresh(location)
    return location


@router.get("/{location_id}", response_model=schemas.Location)
def get_location(location_id: int, db: Session = Depends(get_db)):
    location = db.get(models.Location, location_id)
    if location is None:
        raise HTTPException(status_code=404, detail="Location not found")
    return location


@router.put("/{location_id}", response_model=schemas.Location)
def update_location(
    location_id: int, payload: schemas.LocationUpdate, db: Session = Depends(get_db)
):
    location = db.get(models.Location, location_id)
    if location is None:
        raise HTTPException(status_code=404, detail="Location not found")
    _validate_parent(payload, db, location_id=location_id)
    for field, value in payload.model_dump().items():
        setattr(location, field, value)
    db.commit()
    db.refresh(location)
    return location


@router.delete("/{location_id}", status_code=204)
def delete_location(location_id: int, db: Session = Depends(get_db)):
    location = db.get(models.Location, location_id)
    if location is None:
        raise HTTPException(status_code=404, detail="Location not found")
    db.delete(location)
    db.commit()
