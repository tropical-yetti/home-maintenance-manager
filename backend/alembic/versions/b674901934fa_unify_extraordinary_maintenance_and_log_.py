"""unify extraordinary maintenance and log completion into work orders

Revision ID: b674901934fa
Revises: 982bb11eea5a
Create Date: 2026-12-03 00:26:48.525259

"""
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b674901934fa'
down_revision: Union[str, Sequence[str], None] = '982bb11eea5a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('work_orders',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('asset_id', sa.Integer(), nullable=False),
    sa.Column('maintenance_plan_id', sa.Integer(), nullable=True),
    sa.Column('provider_id', sa.Integer(), nullable=True),
    sa.Column('work_type', sa.String(length=40), nullable=False),
    sa.Column('performed_at', sa.Date(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('cost', sa.Numeric(precision=10, scale=2), server_default='0.00', nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['asset_id'], ['assets.id'], ),
    sa.ForeignKeyConstraint(['maintenance_plan_id'], ['maintenance_plans.id'], ),
    sa.ForeignKeyConstraint(['provider_id'], ['service_providers.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('work_order_supply_usages',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('work_order_id', sa.Integer(), nullable=False),
    sa.Column('supply_id', sa.Integer(), nullable=False),
    sa.Column('quantity_used', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['supply_id'], ['supplies.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['work_order_id'], ['work_orders.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )

    # Data migration, before dropping the old table/column — best-effort historical
    # backfill, not a lossless reconstruction (PLAN.md's own prescribed approach):
    #
    # 1. Every existing ExtraordinaryMaintenance row becomes a 'corrective' WorkOrder
    #    (ExtraordinaryMaintenance never tracked work_type/cost, so these are always
    #    corrective with cost=0.00 — the closest honest default).
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S.%f")
    op.execute(
        """
        INSERT INTO work_orders
            (asset_id, maintenance_plan_id, provider_id, work_type, performed_at,
             description, cost, notes, created_at)
        SELECT asset_id, replaced_maintenance_item_id, NULL, 'corrective', performed_at,
               description, 0.00, notes, created_at
        FROM extraordinary_maintenances
        """
    )
    # 2. Every MaintenancePlan that already has last_performed_at gets one retroactive
    #    'preventive' WorkOrder, so the forecast's timeline isn't left with an
    #    unexplained last_performed_at pointing at no history row.
    op.execute(
        f"""
        INSERT INTO work_orders
            (asset_id, maintenance_plan_id, provider_id, work_type, performed_at,
             description, cost, notes, created_at)
        SELECT asset_id, id, NULL, 'preventive', last_performed_at,
               'Histórico migrado', 0.00, NULL, '{now}'
        FROM maintenance_plans
        WHERE last_performed_at IS NOT NULL
        """
    )

    op.drop_table('extraordinary_maintenances')
    with op.batch_alter_table('maintenance_plans', schema=None) as batch_op:
        batch_op.drop_column('quantity_in_stock')


def downgrade() -> None:
    """Downgrade schema.

    Structural only — intentionally does not attempt to reconstruct
    ExtraordinaryMaintenance rows or MaintenancePlan.quantity_in_stock values from
    work_orders: the merge is lossy by design (work_type/cost/supply usage have no
    equivalent in the old shape), consistent with this project's "no pre-migration
    backup for now" stance (see DECISIONS.md).
    """
    with op.batch_alter_table('maintenance_plans', schema=None) as batch_op:
        batch_op.add_column(sa.Column('quantity_in_stock', sa.INTEGER(), nullable=True))

    op.create_table('extraordinary_maintenances',
    sa.Column('id', sa.INTEGER(), nullable=False),
    sa.Column('asset_id', sa.INTEGER(), nullable=False),
    sa.Column('performed_at', sa.DATE(), nullable=False),
    sa.Column('description', sa.TEXT(), nullable=False),
    sa.Column('replaced_maintenance_item_id', sa.INTEGER(), nullable=True),
    sa.Column('notes', sa.TEXT(), nullable=True),
    sa.Column('created_at', sa.DATETIME(), nullable=False),
    sa.ForeignKeyConstraint(['asset_id'], ['assets.id'], ),
    sa.ForeignKeyConstraint(['replaced_maintenance_item_id'], ['maintenance_plans.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.drop_table('work_order_supply_usages')
    op.drop_table('work_orders')
