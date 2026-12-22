"""quality rules"""
import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('channels', sa.Column('quality_rules', sa.JSON(), nullable=False, server_default='{}'))
    op.alter_column('channels', 'quality_rules', server_default=None)


def downgrade():
    op.drop_column('channels', 'quality_rules')
