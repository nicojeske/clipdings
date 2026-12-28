"""add recorder_choice: the Person a Reviewer named as the one on the Mic

Revision ID: fork_020_recorder_choice
Revises: fork_019_upload_recorder
"""
from alembic import op
import sqlalchemy as sa

revision = 'fork_020_recorder_choice'
down_revision = 'fork_019_upload_recorder'
branch_labels = None
depends_on = None


def upgrade():
    if 'recorder_choice' not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            'recorder_choice',
            sa.Column('video_id', sa.String(length=32), nullable=False),
            sa.Column('person_id', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['person_id'], ['person.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('video_id'),
        )


def downgrade():
    op.drop_table('recorder_choice')
