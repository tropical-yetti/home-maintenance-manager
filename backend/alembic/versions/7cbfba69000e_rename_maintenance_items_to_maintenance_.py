"""rename maintenance_items to maintenance_plans

Revision ID: 7cbfba69000e
Revises: f37b6b9f3ae0
Create Date: 2026-12-02 23:56:47.350938

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7cbfba69000e'
down_revision: Union[str, Sequence[str], None] = 'f37b6b9f3ae0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.rename_table('maintenance_items', 'maintenance_plans')


def downgrade() -> None:
    """Downgrade schema."""
    op.rename_table('maintenance_plans', 'maintenance_items')
