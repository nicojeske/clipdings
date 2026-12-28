"""add track_peaks: how loud each Track of a Clip gets

Revision ID: fork_018_track_peaks
Revises: fork_017_lore_suggestions
"""
from alembic import op
import sqlalchemy as sa

revision = 'fork_018_track_peaks'
down_revision = 'fork_017_lore_suggestions'
branch_labels = None
depends_on = None


def upgrade():
    if 'track_peaks' not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            'track_peaks',
            sa.Column('video_id', sa.String(length=32), nullable=False),
            *(sa.Column(track, sa.Float(), nullable=False) for track in ('game', 'mic', 'voice', 'other')),
            sa.PrimaryKeyConstraint('video_id'),
        )


def downgrade():
    op.drop_table('track_peaks')
