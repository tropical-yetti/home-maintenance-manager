"""rename appliance to asset, add category status parent and location

Revision ID: f37b6b9f3ae0
Revises: 3d9bd3997647
Create Date: 2026-12-02 23:28:59.743376

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f37b6b9f3ae0'
down_revision: Union[str, Sequence[str], None] = '3d9bd3997647'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.rename_table('appliances', 'assets')
    with op.batch_alter_table('assets', schema=None) as batch_op:
        batch_op.add_column(sa.Column('parent_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('location_id', sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column('category', sa.String(length=40), nullable=False, server_default='appliance')
        )
        batch_op.add_column(
            sa.Column('status', sa.String(length=40), nullable=False, server_default='active')
        )
        batch_op.create_foreign_key(
            'fk_assets_parent_id_assets', 'assets', ['parent_id'], ['id'], ondelete='SET NULL'
        )
        batch_op.create_foreign_key(
            'fk_assets_location_id_locations',
            'locations',
            ['location_id'],
            ['id'],
            ondelete='SET NULL',
        )

    with op.batch_alter_table('maintenance_items', schema=None) as batch_op:
        batch_op.alter_column(
            'appliance_id', new_column_name='asset_id', existing_type=sa.Integer()
        )

    with op.batch_alter_table('extraordinary_maintenances', schema=None) as batch_op:
        batch_op.alter_column(
            'appliance_id', new_column_name='asset_id', existing_type=sa.Integer()
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('extraordinary_maintenances', schema=None) as batch_op:
        batch_op.alter_column(
            'asset_id', new_column_name='appliance_id', existing_type=sa.Integer()
        )

    with op.batch_alter_table('maintenance_items', schema=None) as batch_op:
        batch_op.alter_column(
            'asset_id', new_column_name='appliance_id', existing_type=sa.Integer()
        )

    with op.batch_alter_table('assets', schema=None) as batch_op:
        batch_op.drop_constraint('fk_assets_location_id_locations', type_='foreignkey')
        batch_op.drop_constraint('fk_assets_parent_id_assets', type_='foreignkey')
        batch_op.drop_column('status')
        batch_op.drop_column('category')
        batch_op.drop_column('location_id')
        batch_op.drop_column('parent_id')
    op.rename_table('assets', 'appliances')
