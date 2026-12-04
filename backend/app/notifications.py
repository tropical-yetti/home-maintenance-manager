import logging
import os
import smtplib
from email.message import EmailMessage

from sqlalchemy.orm import Session

from . import schemas
from .routers.forecast import get_forecast

logger = logging.getLogger(__name__)


def build_weekly_summary_text(forecast: list[schemas.MaintenancePlanForecast]) -> str | None:
    """Plain-text weekly summary of overdue/due_soon plans and any missing supplies
    among them (PLAN.md §6, Fase 4). Returns None when there is nothing to report,
    so an "all clear" e-mail is never sent out weekly for no reason."""
    overdue = [f for f in forecast if f.status == "overdue"]
    due_soon = [f for f in forecast if f.status == "due_soon"]
    missing_supplies = [(f, supply) for f in forecast for supply in f.missing_supplies]

    if not overdue and not due_soon and not missing_supplies:
        return None

    lines = ["Home Maintenance Manager — weekly summary", ""]

    def _due_label(item: schemas.MaintenancePlanForecast) -> str:
        return item.next_due_at.isoformat() if item.next_due_at else "by meter reading"

    if overdue:
        lines.append(f"Overdue ({len(overdue)}):")
        lines += [f"  - {item.asset_name}: {item.name} (due {_due_label(item)})" for item in overdue]
        lines.append("")

    if due_soon:
        lines.append(f"Due soon ({len(due_soon)}):")
        lines += [f"  - {item.asset_name}: {item.name} (due {_due_label(item)})" for item in due_soon]
        lines.append("")

    if missing_supplies:
        lines.append(f"Supplies running low ({len(missing_supplies)}):")
        lines += [
            f"  - {supply.name} for {item.asset_name}: {item.name} "
            f"({supply.quantity_in_stock}/{supply.default_quantity} in stock)"
            for item, supply in missing_supplies
        ]
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _send_email(subject: str, body: str) -> bool:
    """Sends via SMTP using env vars. Returns False (without raising) when SMTP
    isn't configured, so a missing/future channel never breaks the weekly job —
    the same "configured independently, skipped if absent" shape a Telegram/
    Discord/ntfy channel would follow when added later."""
    host = os.environ.get("SMTP_HOST")
    to_addr = os.environ.get("SMTP_TO")
    if not host or not to_addr:
        logger.info("SMTP_HOST/SMTP_TO not set — skipping weekly e-mail notification.")
        return False

    port = int(os.environ.get("SMTP_PORT", "587"))
    username = os.environ.get("SMTP_USERNAME")
    password = os.environ.get("SMTP_PASSWORD")
    from_addr = os.environ.get("SMTP_FROM") or username or to_addr
    use_tls = os.environ.get("SMTP_USE_TLS", "1").lower() not in ("0", "false")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = from_addr
    message["To"] = to_addr
    message.set_content(body)

    with smtplib.SMTP(host, port, timeout=10) as server:
        if use_tls:
            server.starttls()
        if username and password:
            server.login(username, password)
        server.send_message(message)
    return True


def send_weekly_notification(db: Session) -> bool:
    """Entry point for the weekly scheduled job (PLAN.md §6, Fase 4). Returns True
    only if there was something to report AND at least one channel is configured
    and accepted it."""
    body = build_weekly_summary_text(get_forecast(db))
    if body is None:
        return False
    return _send_email("Home Maintenance Manager — weekly summary", body)
