"""add deleted_at to items

Revision ID: a84e6b10c3d7
Revises: 3f1c9a7d52be
Create Date: 2026-12-29 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a84e6b10c3d7'
down_revision: Union[str, Sequence[str], None] = '3f1c9a7d52be'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('items', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))
    # Item names only need to be unique among items that are not deleted
    op.drop_constraint('uq_business_item_name', 'items', type_='unique')
    op.create_index(
        'uq_business_item_name', 'items', ['business_id', 'name'],
        unique=True, postgresql_where=sa.text('deleted_at IS NULL'),
    )


def downgrade() -> None:
    """Downgrade schema.

    Deleted items become visible again. This fails, changing nothing, if a
    deleted item shares its name with another item: rename one of them first.
    """
    op.drop_index('uq_business_item_name', table_name='items')
    op.create_unique_constraint('uq_business_item_name', 'items', ['business_id', 'name'])
    op.drop_column('items', 'deleted_at')
