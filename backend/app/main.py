import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import (
    assets,
    budget,
    calendar,
    forecast,
    locations,
    maintenance_plan_supplies,
    maintenance_plans,
    service_providers,
    supplies,
    work_orders,
)

# Schema is managed by Alembic migrations (see backend/alembic/), not created here.
# Run `uv run alembic upgrade head` before starting the app.

app = FastAPI(title="Home Maintenance Manager")

cors_origins = [
    origin.strip()
    for origin in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]

# Beyond the explicit CORS_ORIGINS list (for tunnels/public domains), also allow any
# origin on a private LAN address (localhost/127.0.0.1/192.168.x.x/10.x.x.x/172.16-31.x.x)
# on any port, so the app works out of the box when opened from another device on the
# same home network (e.g. a phone) without having to hardcode a specific IP that changes
# across networks/DHCP leases.
CORS_ORIGIN_REGEX = (
    r"^https?://"
    r"(localhost|127\.0\.0\.1"
    r"|192\.168\.\d{1,3}\.\d{1,3}"
    r"|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})"
    r"(:\d+)?$"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=os.environ.get("CORS_ORIGIN_REGEX", CORS_ORIGIN_REGEX),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(assets.router)
app.include_router(maintenance_plans.router)
app.include_router(maintenance_plan_supplies.router)
app.include_router(supplies.router)
app.include_router(forecast.router)
app.include_router(work_orders.router)
app.include_router(locations.router)
app.include_router(service_providers.router)
app.include_router(budget.router)
app.include_router(calendar.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}
