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
from .maintenance_plans import detach_dangling_references

router = APIRouter(prefix="/api/assets", tags=["assets"])


class ManualType(str, Enum):
    instruction = "instruction"
    service = "service"


def _validate_refs(payload, db: Session, asset_id: int | None = None):
    if payload.parent_id is not None:
        if payload.parent_id == asset_id:
            raise HTTPException(status_code=400, detail="An asset cannot be its own parent")
        if db.get(models.Asset, payload.parent_id) is None:
            raise HTTPException(status_code=404, detail="Parent asset not found")
    if payload.location_id is not None:
        if db.get(models.Location, payload.location_id) is None:
            raise HTTPException(status_code=404, detail="Location not found")


@router.get("", response_model=list[schemas.Asset])
def list_assets(db: Session = Depends(get_db)):
    return db.query(models.Asset).order_by(models.Asset.name).all()


@router.post("", response_model=schemas.Asset, status_code=201)
def create_asset(payload: schemas.AssetCreate, db: Session = Depends(get_db)):
    _validate_refs(payload, db)
    asset = models.Asset(**payload.model_dump())
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


@router.get("/{asset_id}", response_model=schemas.Asset)
def get_asset(asset_id: int, db: Session = Depends(get_db)):
    asset = db.get(models.Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    return asset


@router.put("/{asset_id}", response_model=schemas.Asset)
def update_asset(asset_id: int, payload: schemas.AssetUpdate, db: Session = Depends(get_db)):
    asset = db.get(models.Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    _validate_refs(payload, db, asset_id=asset_id)
    for field, value in payload.model_dump().items():
        setattr(asset, field, value)
    db.commit()
    db.refresh(asset)
    return asset


@router.delete("/{asset_id}", status_code=204)
def delete_asset(asset_id: int, db: Session = Depends(get_db)):
    asset = db.get(models.Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    # Deleting the asset cascades to its own maintenance items (ORM-level
    # cascade="all, delete-orphan"), but a Supply or another asset's
    # ExtraordinaryMaintenance can still reference one of those items — detach those
    # references first so the cascade doesn't fail under PRAGMA foreign_keys=ON.
    for plan in asset.maintenance_plans:
        detach_dangling_references(plan.id, db)
    if asset.instruction_manual_filename:
        delete_manual(asset.instruction_manual_filename)
    if asset.service_manual_filename:
        delete_manual(asset.service_manual_filename)
    db.delete(asset)
    db.commit()


@router.post("/{asset_id}/manuals/{manual_type}", response_model=schemas.Asset)
async def upload_manual(
    asset_id: int,
    manual_type: ManualType,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    asset = db.get(models.Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    if file.content_type != ALLOWED_MANUAL_CONTENT_TYPE:
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")

    contents = await file.read()
    if len(contents) > MAX_MANUAL_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File too large (max 20MB)")

    filename_field = f"{manual_type.value}_manual_filename"
    original_name_field = f"{manual_type.value}_manual_original_name"

    old_stored_name = getattr(asset, filename_field)
    if old_stored_name:
        delete_manual(old_stored_name)

    setattr(asset, filename_field, save_manual(contents))
    setattr(asset, original_name_field, file.filename)
    db.commit()
    db.refresh(asset)
    return asset


@router.get("/{asset_id}/manuals/{manual_type}")
def download_manual(
    asset_id: int,
    manual_type: ManualType,
    disposition: Literal["inline", "attachment"] = "inline",
    db: Session = Depends(get_db),
):
    asset = db.get(models.Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    stored_name = getattr(asset, f"{manual_type.value}_manual_filename")
    if not stored_name:
        raise HTTPException(status_code=404, detail="No manual uploaded")

    original_name = getattr(asset, f"{manual_type.value}_manual_original_name")
    return FileResponse(
        manual_path(stored_name),
        filename=original_name,
        media_type="application/pdf",
        content_disposition_type=disposition,
    )


@router.delete("/{asset_id}/manuals/{manual_type}", response_model=schemas.Asset)
def remove_manual(asset_id: int, manual_type: ManualType, db: Session = Depends(get_db)):
    asset = db.get(models.Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    filename_field = f"{manual_type.value}_manual_filename"
    original_name_field = f"{manual_type.value}_manual_original_name"

    stored_name = getattr(asset, filename_field)
    if stored_name:
        delete_manual(stored_name)

    setattr(asset, filename_field, None)
    setattr(asset, original_name_field, None)
    db.commit()
    db.refresh(asset)
    return asset
