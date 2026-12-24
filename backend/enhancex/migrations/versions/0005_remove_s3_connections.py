"""removed S3 connections"""
import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('s3_connections', sa.Column('removed_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('s3_connections', 'removed_at')
