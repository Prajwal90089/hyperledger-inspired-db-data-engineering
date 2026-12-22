"""practice workspaces"""
import sqlalchemy as sa
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('work_sessions', sa.Column('sample', sa.Text(), nullable=True))
    op.alter_column('work_sessions', 'dataset_id', existing_type=sa.String(length=36), nullable=True)
    op.create_check_constraint('ck_work_sessions_one_source', 'work_sessions', '(dataset_id IS NULL) <> (sample IS NULL)')


def downgrade():
    op.drop_constraint('ck_work_sessions_one_source', 'work_sessions')
    op.execute('DELETE FROM work_sessions WHERE dataset_id IS NULL')
    op.alter_column('work_sessions', 'dataset_id', existing_type=sa.String(length=36), nullable=False)
    op.drop_column('work_sessions', 'sample')
