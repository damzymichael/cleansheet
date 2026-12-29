"""add unit_price to entry_items

Revision ID: 3f1c9a7d52be
Revises: 70a070190f5a
Create Date: 2026-12-29 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3f1c9a7d52be'
down_revision: Union[str, Sequence[str], None] = '70a070190f5a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('entry_items', sa.Column('unit_price', sa.Integer(), nullable=True))
    # Existing entries never recorded a price, so lock in what they show today
    op.execute("""
        UPDATE entry_items AS ei
        SET unit_price =
            CASE WHEN ei.wash THEN i.wash_price ELSE 0 END
            + CASE WHEN ei.iron THEN i.iron_price ELSE 0 END
            + CASE WHEN ei.starch THEN i.starch_price ELSE 0 END
        FROM items AS i
        WHERE i.id = ei.item_id
    """)
    op.alter_column('entry_items', 'unit_price', nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('entry_items', 'unit_price')
