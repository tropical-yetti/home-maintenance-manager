from datetime import date, datetime
from unittest.mock import MagicMock

from app import notifications, schemas


def _forecast_item(**overrides):
    defaults = dict(
        id=1,
        asset_id=1,
        asset_name="Fridge",
        sku=None,
        name="Filter replacement",
        description=None,
        interval_months=6,
        interval_meter=None,
        estimated_cost=None,
        last_performed_at=None,
        last_performed_meter=None,
        created_at=datetime(2026, 1, 1),
        next_due_at=date(2026, 1, 1),
        next_due_meter=None,
        status="ok",
        missing_supplies=[],
    )
    defaults.update(overrides)
    return schemas.MaintenancePlanForecast(**defaults)


def _missing_supply(**overrides):
    defaults = dict(supply_id=1, name="Filter cartridge", quantity_in_stock=1, default_quantity=3)
    defaults.update(overrides)
    return schemas.MissingSupply(**defaults)


class TestBuildWeeklySummaryText:
    def test_returns_none_when_nothing_to_report(self):
        forecast = [_forecast_item(status="ok"), _forecast_item(status="unscheduled")]

        assert notifications.build_weekly_summary_text(forecast) is None

    def test_includes_overdue_items_with_asset_and_plan_name(self):
        forecast = [
            _forecast_item(
                status="overdue", asset_name="Fridge", name="Filter replacement", next_due_at=date(2026, 1, 1)
            )
        ]

        text = notifications.build_weekly_summary_text(forecast)

        assert "Overdue (1):" in text
        assert "Fridge: Filter replacement (due 2026-01-01)" in text

    def test_includes_due_soon_items(self):
        forecast = [_forecast_item(status="due_soon", asset_name="Car", name="Oil change")]

        text = notifications.build_weekly_summary_text(forecast)

        assert "Due soon (1):" in text
        assert "Car: Oil change" in text

    def test_meter_based_item_with_no_next_due_at_shows_by_meter_reading(self):
        forecast = [_forecast_item(status="overdue", next_due_at=None)]

        text = notifications.build_weekly_summary_text(forecast)

        assert "(due by meter reading)" in text

    def test_includes_missing_supplies_for_any_status(self):
        forecast = [
            _forecast_item(
                status="ok",
                asset_name="Fridge",
                name="Filter replacement",
                missing_supplies=[_missing_supply(name="Filter cartridge", quantity_in_stock=1, default_quantity=3)],
            )
        ]

        text = notifications.build_weekly_summary_text(forecast)

        assert "Supplies running low (1):" in text
        assert "Filter cartridge for Fridge: Filter replacement (1/3 in stock)" in text

    def test_combines_all_three_sections(self):
        forecast = [
            _forecast_item(status="overdue"),
            _forecast_item(status="due_soon"),
            _forecast_item(status="ok", missing_supplies=[_missing_supply()]),
        ]

        text = notifications.build_weekly_summary_text(forecast)

        assert "Overdue (1):" in text
        assert "Due soon (1):" in text
        assert "Supplies running low (1):" in text


class TestSendEmail:
    def test_skips_when_smtp_not_configured(self, monkeypatch):
        monkeypatch.delenv("SMTP_HOST", raising=False)
        monkeypatch.delenv("SMTP_TO", raising=False)

        assert notifications._send_email("Subject", "Body") is False

    def test_sends_via_smtp_with_starttls_and_login(self, monkeypatch):
        monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
        monkeypatch.setenv("SMTP_PORT", "587")
        monkeypatch.setenv("SMTP_TO", "owner@example.com")
        monkeypatch.setenv("SMTP_USERNAME", "bot@example.com")
        monkeypatch.setenv("SMTP_PASSWORD", "secret")

        fake_server = MagicMock()
        fake_smtp_cls = MagicMock()
        fake_smtp_cls.return_value.__enter__.return_value = fake_server
        monkeypatch.setattr(notifications.smtplib, "SMTP", fake_smtp_cls)

        result = notifications._send_email("Subject", "Body")

        assert result is True
        fake_smtp_cls.assert_called_once_with("smtp.example.com", 587, timeout=10)
        fake_server.starttls.assert_called_once()
        fake_server.login.assert_called_once_with("bot@example.com", "secret")
        fake_server.send_message.assert_called_once()
        sent_message = fake_server.send_message.call_args[0][0]
        assert sent_message["To"] == "owner@example.com"
        assert sent_message["Subject"] == "Subject"

    def test_skips_starttls_when_disabled(self, monkeypatch):
        monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
        monkeypatch.setenv("SMTP_TO", "owner@example.com")
        monkeypatch.setenv("SMTP_USE_TLS", "0")
        monkeypatch.delenv("SMTP_USERNAME", raising=False)
        monkeypatch.delenv("SMTP_PASSWORD", raising=False)

        fake_server = MagicMock()
        fake_smtp_cls = MagicMock()
        fake_smtp_cls.return_value.__enter__.return_value = fake_server
        monkeypatch.setattr(notifications.smtplib, "SMTP", fake_smtp_cls)

        notifications._send_email("Subject", "Body")

        fake_server.starttls.assert_not_called()
        fake_server.login.assert_not_called()


class TestSendWeeklyNotification:
    def test_returns_false_and_skips_email_when_nothing_to_report(self, monkeypatch):
        monkeypatch.setattr(notifications, "get_forecast", lambda db: [_forecast_item(status="ok")])
        send_email_mock = MagicMock()
        monkeypatch.setattr(notifications, "_send_email", send_email_mock)

        assert notifications.send_weekly_notification(db=None) is False
        send_email_mock.assert_not_called()

    def test_sends_email_when_there_is_something_to_report(self, monkeypatch):
        monkeypatch.setattr(notifications, "get_forecast", lambda db: [_forecast_item(status="overdue")])
        send_email_mock = MagicMock(return_value=True)
        monkeypatch.setattr(notifications, "_send_email", send_email_mock)

        assert notifications.send_weekly_notification(db=None) is True
        send_email_mock.assert_called_once()
        subject, body = send_email_mock.call_args[0]
        assert "weekly summary" in subject
        assert "Overdue (1):" in body
