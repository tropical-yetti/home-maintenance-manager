from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..storage import (
    ALLOWED_RECEIPT_CONTENT_TYPES,
    MAX_RECEIPT_SIZE_BYTES,
    delete_receipt,
    save_receipt,
    stored_file_path,
)

router = APIRouter(prefix="/api/work-orders", tags=["work-orders"])


def _validate_refs(payload, db: Session):
    if db.get(models.Asset, payload.asset_id) is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    if payload.maintenance_plan_id is not None:
        plan = db.get(models.MaintenancePlan, payload.maintenance_plan_id)
        if plan is None:
            raise HTTPException(status_code=404, detail="Maintenance plan not found")
        if plan.asset_id != payload.asset_id:
            raise HTTPException(
                status_code=400, detail="Maintenance plan does not belong to this asset"
            )
    if payload.provider_id is not None:
        if db.get(models.ServiceProvider, payload.provider_id) is None:
            raise HTTPException(status_code=404, detail="Service provider not found")
    for usage in payload.supply_usages:
        if db.get(models.Supply, usage.supply_id) is None:
            raise HTTPException(status_code=404, detail="Supply not found")


def _adjust_stock(supply_id: int, delta: int, db: Session):
    """delta negative consumes stock (allowed to go negative — it just means the part
    wasn't in stock and was bought specifically for this), positive gives it back.
    No-op for supplies that don't track stock at all (quantity_in_stock is None)."""
    supply = db.get(models.Supply, supply_id)
    if supply is not None and supply.quantity_in_stock is not None:
        supply.quantity_in_stock += delta


def _apply_plan_and_meter_effects(work_order: models.WorkOrder, db: Session):
    """Performing a work order against a plan resets that plan's cycle, regardless of
    work_type — a corrective repair or upgrade counts as performing the maintenance too,
    same as a routine preventive completion, even if done ahead of schedule.
    meter_at_execution (if set) also advances Asset.current_meter, but only forward —
    it's a real-world reading, never decreased by an earlier-dated entry."""
    if work_order.maintenance_plan_id is not None:
        plan = db.get(models.MaintenancePlan, work_order.maintenance_plan_id)
        plan.last_performed_at = work_order.performed_at
        if work_order.meter_at_execution is not None:
            plan.last_performed_meter = work_order.meter_at_execution
    if work_order.meter_at_execution is not None:
        asset = db.get(models.Asset, work_order.asset_id)
        if asset.current_meter is None or work_order.meter_at_execution > asset.current_meter:
            asset.current_meter = work_order.meter_at_execution


def _adjust_life_extension(work_order: models.WorkOrder, db: Session, sign: int):
    """Only takes effect for work_type="upgrade" work orders with extends_life_months
    set (PLAN.md §3.4). sign=+1 applies it, sign=-1 reverses it — used symmetrically on
    create/delete and update (reverse the old value, then reapply the new one), same
    pattern as _adjust_stock below."""
    if work_order.work_type != "upgrade" or not work_order.extends_life_months:
        return
    asset = db.get(models.Asset, work_order.asset_id)
    asset.useful_life_months = (
        asset.useful_life_months or 0
    ) + sign * work_order.extends_life_months


@router.get("", response_model=list[schemas.WorkOrder])
def list_work_orders(
    asset_id: int | None = None,
    maintenance_plan_id: int | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(models.WorkOrder)
    if asset_id is not None:
        query = query.filter(models.WorkOrder.asset_id == asset_id)
    if maintenance_plan_id is not None:
        query = query.filter(models.WorkOrder.maintenance_plan_id == maintenance_plan_id)
    return query.order_by(models.WorkOrder.performed_at.desc()).all()


@router.post("", response_model=schemas.WorkOrder, status_code=201)
def create_work_order(payload: schemas.WorkOrderCreate, db: Session = Depends(get_db)):
    _validate_refs(payload, db)
    data = payload.model_dump(exclude={"supply_usages"})
    work_order = models.WorkOrder(**data)
    work_order.supply_usages = [
        models.WorkOrderSupplyUsage(supply_id=u.supply_id, quantity_used=u.quantity_used)
        for u in payload.supply_usages
    ]
    db.add(work_order)
    db.commit()
    db.refresh(work_order)

    for usage in work_order.supply_usages:
        _adjust_stock(usage.supply_id, -usage.quantity_used, db)
    _apply_plan_and_meter_effects(work_order, db)
    _adjust_life_extension(work_order, db, sign=1)
    db.commit()
    db.refresh(work_order)
    return work_order


@router.get("/{work_order_id}", response_model=schemas.WorkOrder)
def get_work_order(work_order_id: int, db: Session = Depends(get_db)):
    work_order = db.get(models.WorkOrder, work_order_id)
    if work_order is None:
        raise HTTPException(status_code=404, detail="Work order not found")
    return work_order


@router.put("/{work_order_id}", response_model=schemas.WorkOrder)
def update_work_order(
    work_order_id: int, payload: schemas.WorkOrderUpdate, db: Session = Depends(get_db)
):
    work_order = db.get(models.WorkOrder, work_order_id)
    if work_order is None:
        raise HTTPException(status_code=404, detail="Work order not found")
    _validate_refs(payload, db)

    # Reverse this work order's current effect on supply stock before applying the
    # edited values — simpler and just as correct as diffing line-by-line, since the
    # net result of "give back everything, then consume the new amounts" is identical.
    for usage in work_order.supply_usages:
        _adjust_stock(usage.supply_id, usage.quantity_used, db)
    _adjust_life_extension(work_order, db, sign=-1)

    data = payload.model_dump(exclude={"supply_usages"})
    for field, value in data.items():
        setattr(work_order, field, value)
    work_order.supply_usages = [
        models.WorkOrderSupplyUsage(supply_id=u.supply_id, quantity_used=u.quantity_used)
        for u in payload.supply_usages
    ]
    db.commit()
    db.refresh(work_order)

    for usage in work_order.supply_usages:
        _adjust_stock(usage.supply_id, -usage.quantity_used, db)
    _apply_plan_and_meter_effects(work_order, db)
    _adjust_life_extension(work_order, db, sign=1)
    db.commit()
    db.refresh(work_order)
    return work_order


@router.delete("/{work_order_id}", status_code=204)
def delete_work_order(work_order_id: int, db: Session = Depends(get_db)):
    work_order = db.get(models.WorkOrder, work_order_id)
    if work_order is None:
        raise HTTPException(status_code=404, detail="Work order not found")
    for usage in work_order.supply_usages:
        _adjust_stock(usage.supply_id, usage.quantity_used, db)
    _adjust_life_extension(work_order, db, sign=-1)
    if work_order.receipt_filename:
        delete_receipt(work_order.receipt_filename)
    db.delete(work_order)
    db.commit()


@router.post("/{work_order_id}/receipt", response_model=schemas.WorkOrder)
async def upload_receipt(
    work_order_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)
):
    work_order = db.get(models.WorkOrder, work_order_id)
    if work_order is None:
        raise HTTPException(status_code=404, detail="Work order not found")
    if file.content_type not in ALLOWED_RECEIPT_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Only PDF, JPEG, or PNG files are allowed")

    contents = await file.read()
    if len(contents) > MAX_RECEIPT_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File too large (max 20MB)")

    if work_order.receipt_filename:
        delete_receipt(work_order.receipt_filename)

    work_order.receipt_filename = save_receipt(contents, file.content_type)
    work_order.receipt_original_name = file.filename
    db.commit()
    db.refresh(work_order)
    return work_order


@router.get("/{work_order_id}/receipt")
def download_receipt(
    work_order_id: int,
    disposition: Literal["inline", "attachment"] = "inline",
    db: Session = Depends(get_db),
):
    work_order = db.get(models.WorkOrder, work_order_id)
    if work_order is None:
        raise HTTPException(status_code=404, detail="Work order not found")
    if not work_order.receipt_filename:
        raise HTTPException(status_code=404, detail="No receipt uploaded")

    extension = work_order.receipt_filename.rsplit(".", 1)[-1]
    media_type = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}[extension]
    return FileResponse(
        stored_file_path(work_order.receipt_filename),
        filename=work_order.receipt_original_name,
        media_type=media_type,
        content_disposition_type=disposition,
    )


@router.delete("/{work_order_id}/receipt", response_model=schemas.WorkOrder)
def remove_receipt(work_order_id: int, db: Session = Depends(get_db)):
    work_order = db.get(models.WorkOrder, work_order_id)
    if work_order is None:
        raise HTTPException(status_code=404, detail="Work order not found")

    if work_order.receipt_filename:
        delete_receipt(work_order.receipt_filename)

    work_order.receipt_filename = None
    work_order.receipt_original_name = None
    db.commit()
    db.refresh(work_order)
    return work_order
