"""scheduled imports"""
import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'import_schedules',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('project_id', sa.String(36), sa.ForeignKey('channels.id'), nullable=False),
        sa.Column('connection_id', sa.String(36), sa.ForeignKey('s3_connections.id'), nullable=False),
        sa.Column('created_by', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('recipe_id', sa.String(36), sa.ForeignKey('recipes.id'), nullable=True),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('folder', sa.Text(), nullable=False),
        sa.Column('name_contains', sa.Text(), nullable=False),
        sa.Column('every_minutes', sa.Integer(), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('error', sa.Text(), nullable=False),
        sa.Column('last_run_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('next_run_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        'imported_files',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('connection_id', sa.String(36), sa.ForeignKey('s3_connections.id'), nullable=False),
        sa.Column('schedule_id', sa.String(36), sa.ForeignKey('import_schedules.id', ondelete='SET NULL'), nullable=True),
        sa.Column('dataset_id', sa.String(36), sa.ForeignKey('peer_data.id'), nullable=True),
        sa.Column('recipe_id', sa.String(36), sa.ForeignKey('recipes.id'), nullable=True),
        sa.Column('key', sa.Text(), nullable=False),
        sa.Column('etag', sa.Text(), nullable=False),
        sa.Column('status', sa.Text(), nullable=False),
        sa.Column('error', sa.Text(), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('connection_id', 'key', 'etag'),
    )
    for table, columns in (('import_schedules', ('project_id', 'connection_id', 'created_by', 'recipe_id')), ('imported_files', ('connection_id', 'schedule_id', 'dataset_id', 'recipe_id'))):
        for c in columns:
            op.create_index(f'ix_{table}_{c}', table, [c])


def downgrade():
    op.drop_table('imported_files')
    op.drop_table('import_schedules')
