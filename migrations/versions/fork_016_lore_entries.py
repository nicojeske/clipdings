"""Lore Entries replace the note and terms of Group Lore

The old table is dropped with what is in it: nobody ever wrote a note or terms. A downgrade
brings the empty table back and drops all entries.

Revision ID: fork_016_lore_entries
Revises: fork_015_reviewing
"""
from alembic import op
import sqlalchemy as sa

revision = 'fork_016_lore_entries'
down_revision = 'fork_015_reviewing'
branch_labels = None
depends_on = None


def upgrade():
    op.drop_table('group_lore')
    op.create_table(
        'lore_entry',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('kind', sa.String(length=16), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('explanation', sa.Text(), nullable=False),
        sa.Column('spellings', sa.JSON(), nullable=False),
        sa.Column('misheard', sa.JSON(), nullable=False),
        sa.Column('began', sa.String(length=16), nullable=False),
        sa.Column('changed_at', sa.DateTime(), nullable=False),
        sa.Column('changed_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['changed_by_id'], ['user.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'lore_entry_person',
        sa.Column('entry_id', sa.String(length=32), nullable=False),
        sa.Column('person_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['entry_id'], ['lore_entry.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['person_id'], ['person.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('entry_id', 'person_id'),
    )
    op.create_index('ix_lore_entry_person_person_id', 'lore_entry_person', ['person_id'])
    op.create_table(
        'lore_clip',
        sa.Column('entry_id', sa.String(length=32), nullable=False),
        sa.Column('video_id', sa.String(length=32), nullable=False),
        sa.Column('citations', sa.JSON(), nullable=False),
        sa.Column('added_at', sa.DateTime(), nullable=True),
        sa.Column('unseen', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['entry_id'], ['lore_entry.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('entry_id', 'video_id'),
    )
    op.create_index('ix_lore_clip_video_id', 'lore_clip', ['video_id'])
    op.create_table(
        'lore_removed_clip',
        sa.Column('entry_id', sa.String(length=32), nullable=False),
        sa.Column('video_id', sa.String(length=32), nullable=False),
        sa.Column('removed_at', sa.DateTime(), nullable=False),
        sa.Column('removed_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['entry_id'], ['lore_entry.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['removed_by_id'], ['user.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('entry_id', 'video_id'),
    )
    op.create_table(
        'lore_words',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('entry_id', sa.String(length=32), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('origin', sa.String(length=16), nullable=False),
        sa.Column('compilation', sa.String(length=200), nullable=True),
        sa.Column('written_at', sa.DateTime(), nullable=True),
        sa.Column('video_id', sa.String(length=32), nullable=True),
        sa.ForeignKeyConstraint(['entry_id'], ['lore_entry.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_lore_words_entry_id', 'lore_words', ['entry_id'])
    op.create_index('ix_lore_words_video_id', 'lore_words', ['video_id'])


def downgrade():
    for table in ('lore_words', 'lore_removed_clip', 'lore_clip', 'lore_entry_person', 'lore_entry'):
        op.drop_table(table)
    op.create_table(
        'group_lore',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('note', sa.Text(), nullable=False, server_default=''),
        sa.Column('terms', sa.Text(), nullable=False, server_default=''),
        sa.Column('hash', sa.String(length=64), nullable=False, server_default=''),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.Column('updated_by', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['updated_by'], ['user.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
