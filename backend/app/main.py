import os
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import SessionLocal
from .notifications import send_weekly_notification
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

scheduler = BackgroundScheduler()


def _run_weekly_notification_job():
    db = SessionLocal()
    try:
        send_weekly_notification(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Disabled by default under pytest's TestClient (bare `TestClient(app)`, no `with`,
    # never sends ASGI lifespan events — see tests/conftest.py), so this never fires in
    # the test suite regardless of NOTIFICATIONS_ENABLED. Opt-out env var is for real
    # deployments running multiple app workers, to avoid scheduling the job N times.
    if os.environ.get("NOTIFICATIONS_ENABLED", "1").lower() not in ("0", "false"):
        scheduler.add_job(
            _run_weekly_notification_job,
            "cron",
            day_of_week=os.environ.get("NOTIFY_CRON_DAY_OF_WEEK", "mon"),
            hour=int(os.environ.get("NOTIFY_CRON_HOUR", "8")),
            minute=int(os.environ.get("NOTIFY_CRON_MINUTE", "0")),
        )
        scheduler.start()
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Home Maintenance Manager", lifespan=lifespan)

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
