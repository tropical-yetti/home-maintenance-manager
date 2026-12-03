"""add asset meter and useful_life_months, plan and work order meter fields

Revision ID: 82eae343b5c9
Revises: b674901934fa
Create Date: 2026-12-03 09:06:12.614010

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '82eae343b5c9'
down_revision: Union[str, Sequence[str], None] = 'b674901934fa'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('assets', schema=None) as batch_op:
        batch_op.add_column(sa.Column('useful_life_months', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('current_meter', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('meter_unit', sa.String(length=20), nullable=True))

    # Data migration: years -> months, exact (no rounding loss going forward).
    op.execute(
        "UPDATE assets SET useful_life_months = useful_life_years * 12 "
        "WHERE useful_life_years IS NOT NULL"
    )

    with op.batch_alter_table('assets', schema=None) as batch_op:
        batch_op.drop_column('useful_life_years')

    with op.batch_alter_table('maintenance_plans', schema=None) as batch_op:
        batch_op.add_column(sa.Column('interval_meter', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('last_performed_meter', sa.Integer(), nullable=True))
        batch_op.alter_column('interval_months',
               existing_type=sa.INTEGER(),
               nullable=True)

    with op.batch_alter_table('work_orders', schema=None) as batch_op:
        batch_op.add_column(sa.Column('meter_at_execution', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('extends_life_months', sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema.

    useful_life_years <- useful_life_months / 12 uses integer division, so a value
    that isn't an exact multiple of 12 loses its remainder (e.g. 125 months -> 10
    years, not 10.4) — a deliberate, documented one-way lossy reversal, same stance as
    other migrations in this project (see DECISIONS.md's "no pre-migration backup for
    now"). Any maintenance_plans row created meter-only (interval_months left NULL)
    after the upgrade is defaulted to 0 before interval_months is made NOT NULL again,
    so the downgrade itself doesn't fail outright.
    """
    with op.batch_alter_table('work_orders', schema=None) as batch_op:
        batch_op.drop_column('extends_life_months')
        batch_op.drop_column('meter_at_execution')

    op.execute("UPDATE maintenance_plans SET interval_months = 0 WHERE interval_months IS NULL")
    with op.batch_alter_table('maintenance_plans', schema=None) as batch_op:
        batch_op.alter_column('interval_months',
               existing_type=sa.INTEGER(),
               nullable=False)
        batch_op.drop_column('last_performed_meter')
        batch_op.drop_column('interval_meter')

    with op.batch_alter_table('assets', schema=None) as batch_op:
        batch_op.add_column(sa.Column('useful_life_years', sa.INTEGER(), nullable=True))

    op.execute(
        "UPDATE assets SET useful_life_years = useful_life_months / 12 "
        "WHERE useful_life_months IS NOT NULL"
    )

    with op.batch_alter_table('assets', schema=None) as batch_op:
        batch_op.drop_column('meter_unit')
        batch_op.drop_column('current_meter')
        batch_op.drop_column('useful_life_months')
