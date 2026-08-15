import os
import tempfile

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mktemp(suffix='.db')}")
os.environ.setdefault("UPLOADS_DIR", tempfile.mkdtemp(prefix="manuals-"))

from app import models  # noqa: E402,F401  registers models on Base.metadata
from app.database import Base, engine  # noqa: E402

# Tests build the schema directly from the models rather than running the
# Alembic migration chain, so they stay fast and isolated from migration state.
Base.metadata.create_all(bind=engine)
