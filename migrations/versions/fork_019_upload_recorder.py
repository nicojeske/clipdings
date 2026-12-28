"""add upload_recorder: the Person an upload named as the one on the Mic

Revision ID: fork_019_upload_recorder
Revises: fork_018_track_peaks
"""
from alembic import op
import sqlalchemy as sa

revision = 'fork_019_upload_recorder'
down_revision = 'fork_018_track_peaks'
branch_labels = None
depends_on = None


def upgrade():
    if 'upload_recorder' not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            'upload_recorder',
            sa.Column('video_id', sa.String(length=32), nullable=False),
            sa.Column('person_id', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['person_id'], ['person.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('video_id'),
        )


def downgrade():
    op.drop_table('upload_recorder')
