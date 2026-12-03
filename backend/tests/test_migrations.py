import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def test_migration_chain_runs_cleanly_from_scratch():
    """Regression check for the migration chain itself (schema + render_as_batch),
    independent of the app's own test database (conftest.py builds that one straight
    from the models, bypassing Alembic entirely, so it can't catch a broken migration)."""
    db_path = tempfile.mktemp(suffix=".db")
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path}"}
    try:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=BACKEND_DIR,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, result.stderr

        conn = sqlite3.connect(db_path)
        tables = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        conn.close()
        assert {
            "assets",
            "maintenance_plans",
            "supplies",
            "maintenance_plan_supplies",
            "work_orders",
            "work_order_supply_usages",
        } <= (tables)
    finally:
        Path(db_path).unlink(missing_ok=True)
