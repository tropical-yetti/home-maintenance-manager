from enum import Enum
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..storage import (
    ALLOWED_MANUAL_CONTENT_TYPE,
    MAX_MANUAL_SIZE_BYTES,
    delete_manual,
    manual_path,
    save_manual,
)
from .maintenance_items import detach_dangling_references

router = APIRouter(prefix="/api/appliances", tags=["appliances"])


class ManualType(str, Enum):
    instruction = "instruction"
    service = "service"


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
    # Deleting the appliance cascades to its own maintenance items (ORM-level
    # cascade="all, delete-orphan"), but a Supply or another appliance's
    # ExtraordinaryMaintenance can still reference one of those items — detach those
    # references first so the cascade doesn't fail under PRAGMA foreign_keys=ON.
    for item in appliance.maintenance_items:
        detach_dangling_references(item.id, db)
    if appliance.instruction_manual_filename:
        delete_manual(appliance.instruction_manual_filename)
    if appliance.service_manual_filename:
        delete_manual(appliance.service_manual_filename)
    db.delete(appliance)
    db.commit()


@router.post("/{appliance_id}/manuals/{manual_type}", response_model=schemas.Appliance)
async def upload_manual(
    appliance_id: int,
    manual_type: ManualType,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    appliance = db.get(models.Appliance, appliance_id)
    if appliance is None:
        raise HTTPException(status_code=404, detail="Appliance not found")
    if file.content_type != ALLOWED_MANUAL_CONTENT_TYPE:
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")

    contents = await file.read()
    if len(contents) > MAX_MANUAL_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File too large (max 20MB)")

    filename_field = f"{manual_type.value}_manual_filename"
    original_name_field = f"{manual_type.value}_manual_original_name"

    old_stored_name = getattr(appliance, filename_field)
    if old_stored_name:
        delete_manual(old_stored_name)

    setattr(appliance, filename_field, save_manual(contents))
    setattr(appliance, original_name_field, file.filename)
    db.commit()
    db.refresh(appliance)
    return appliance


@router.get("/{appliance_id}/manuals/{manual_type}")
def download_manual(
    appliance_id: int,
    manual_type: ManualType,
    disposition: Literal["inline", "attachment"] = "inline",
    db: Session = Depends(get_db),
):
    appliance = db.get(models.Appliance, appliance_id)
    if appliance is None:
        raise HTTPException(status_code=404, detail="Appliance not found")

    stored_name = getattr(appliance, f"{manual_type.value}_manual_filename")
    if not stored_name:
        raise HTTPException(status_code=404, detail="No manual uploaded")

    original_name = getattr(appliance, f"{manual_type.value}_manual_original_name")
    return FileResponse(
        manual_path(stored_name),
        filename=original_name,
        media_type="application/pdf",
        content_disposition_type=disposition,
    )


@router.delete("/{appliance_id}/manuals/{manual_type}", response_model=schemas.Appliance)
def remove_manual(appliance_id: int, manual_type: ManualType, db: Session = Depends(get_db)):
    appliance = db.get(models.Appliance, appliance_id)
    if appliance is None:
        raise HTTPException(status_code=404, detail="Appliance not found")

    filename_field = f"{manual_type.value}_manual_filename"
    original_name_field = f"{manual_type.value}_manual_original_name"

    stored_name = getattr(appliance, filename_field)
    if stored_name:
        delete_manual(stored_name)

    setattr(appliance, filename_field, None)
    setattr(appliance, original_name_field, None)
    db.commit()
    db.refresh(appliance)
    return appliance
