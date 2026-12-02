from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/service-providers", tags=["service-providers"])


@router.get("", response_model=list[schemas.ServiceProvider])
def list_service_providers(db: Session = Depends(get_db)):
    return db.query(models.ServiceProvider).order_by(models.ServiceProvider.name).all()


@router.post("", response_model=schemas.ServiceProvider, status_code=201)
def create_service_provider(
    payload: schemas.ServiceProviderCreate, db: Session = Depends(get_db)
):
    provider = models.ServiceProvider(**payload.model_dump())
    db.add(provider)
    db.commit()
    db.refresh(provider)
    return provider


@router.get("/{provider_id}", response_model=schemas.ServiceProvider)
def get_service_provider(provider_id: int, db: Session = Depends(get_db)):
    provider = db.get(models.ServiceProvider, provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="Service provider not found")
    return provider


@router.put("/{provider_id}", response_model=schemas.ServiceProvider)
def update_service_provider(
    provider_id: int, payload: schemas.ServiceProviderUpdate, db: Session = Depends(get_db)
):
    provider = db.get(models.ServiceProvider, provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="Service provider not found")
    for field, value in payload.model_dump().items():
        setattr(provider, field, value)
    db.commit()
    db.refresh(provider)
    return provider


@router.delete("/{provider_id}", status_code=204)
def delete_service_provider(provider_id: int, db: Session = Depends(get_db)):
    provider = db.get(models.ServiceProvider, provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="Service provider not found")
    db.delete(provider)
    db.commit()
