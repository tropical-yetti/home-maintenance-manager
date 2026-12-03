"""merge location/service_provider and appliance capex field heads

Revision ID: ad8177e8014c
Revises: 4c3c608ba71d, 85ae9e4b5aec
Create Date: 2026-12-02 21:27:04.690203

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ad8177e8014c'
down_revision: Union[str, Sequence[str], None] = ('4c3c608ba71d', '85ae9e4b5aec')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
