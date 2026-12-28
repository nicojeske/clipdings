"""add correction.made_from: whether its words come from the Tracks

Corrections that exist already were made on a Transcript from the Mix, and stay so (NULL).

Revision ID: fork_021_correction_made_from
Revises: fork_020_recorder_choice
"""
from alembic import op
import sqlalchemy as sa

revision = 'fork_021_correction_made_from'
down_revision = 'fork_020_recorder_choice'
branch_labels = None
depends_on = None


def upgrade():
    columns = [c['name'] for c in sa.inspect(op.get_bind()).get_columns('correction')]
    if 'made_from' not in columns:
        op.add_column('correction', sa.Column('made_from', sa.String(length=16), nullable=True))


def downgrade():
    columns = [c['name'] for c in sa.inspect(op.get_bind()).get_columns('correction')]
    if 'made_from' in columns:
        with op.batch_alter_table('correction') as batch:
            batch.drop_column('made_from')
