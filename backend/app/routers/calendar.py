from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db

router = APIRouter(prefix="/api/calendar", tags=["calendar"])

PRODID = "-//Home Maintenance Manager//PLAN.md section 6//EN"
UID_DOMAIN = "home-maintenance-manager.local"


def _ics_escape(text: str) -> str:
    """RFC 5545 §3.3.11: backslash, semicolon, comma, and newline are the four
    characters a TEXT value must escape."""
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _fold_line(line: str) -> str:
    """RFC 5545 §3.1: content lines SHOULD be folded at 75 octets, with each
    continuation line starting with a single space. Folds on UTF-8 byte boundaries,
    not characters — irrelevant for the short names this feed deals with today, but
    keeps a long asset/plan name correct too."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    chunks = [raw[i : i + 75].decode("utf-8", errors="ignore") for i in range(0, len(raw), 75)]
    return "\r\n ".join(chunks)


def _event(uid: str, dtstamp: str, due: date, summary: str, description: str | None = None) -> list[str]:
    lines = [
        "BEGIN:VEVENT",
        f"UID:{uid}@{UID_DOMAIN}",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART;VALUE=DATE:{due.strftime('%Y%m%d')}",
        f"SUMMARY:{_ics_escape(summary)}",
    ]
    if description:
        lines.append(f"DESCRIPTION:{_ics_escape(description)}")
    lines.append("END:VEVENT")
    return lines


def get_calendar_feed(db: Session) -> str:
    """PLAN.md §6's Fase 4 iCalendar feed: one all-day VEVENT per active,
    time-cadenced MaintenancePlan's current next_due_at, and one per active Asset's
    warranty_expiry_date. A single occurrence per item, not a recurring VEVENT with
    an RRULE — next_due_at itself shifts whenever a WorkOrder is logged (completions
    happen early or late in practice, not on a fixed cadence), so each refetch of
    this feed (Google/Apple Calendar periodically re-polls a subscribed .ics URL)
    simply reflects today's current due date rather than predicting a regular
    cadence that may not hold. UIDs are stable per plan/asset so a refetch updates
    the same calendar entry instead of duplicating it."""
    dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Home Maintenance",
    ]

    active_plans = (
        db.query(models.MaintenancePlan)
        .join(models.Asset)
        .filter(models.Asset.status == "active")
        .all()
    )
    for plan in active_plans:
        # Meter-only plans (no interval_months) and plans never performed have no
        # next_due_at — no date to put on a calendar, same exclusion as the budget
        # endpoints' opex_prev/forecast.
        if plan.next_due_at is None:
            continue
        lines += _event(
            uid=f"maintenance-plan-{plan.id}",
            dtstamp=dtstamp,
            due=plan.next_due_at,
            summary=f"Maintenance due: {plan.name} ({plan.asset.name})",
            description=plan.description,
        )

    active_assets_with_warranty = (
        db.query(models.Asset)
        .filter(models.Asset.status == "active", models.Asset.warranty_expiry_date.isnot(None))
        .all()
    )
    for asset in active_assets_with_warranty:
        lines += _event(
            uid=f"asset-warranty-{asset.id}",
            dtstamp=dtstamp,
            due=asset.warranty_expiry_date,
            summary=f"Warranty expires: {asset.name}",
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold_line(line) for line in lines) + "\r\n"


@router.get("/feed.ics")
def read_calendar_feed(db: Session = Depends(get_db)):
    return Response(content=get_calendar_feed(db), media_type="text/calendar; charset=utf-8")
