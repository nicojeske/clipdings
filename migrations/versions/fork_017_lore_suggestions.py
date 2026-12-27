"""Lore Suggestions, and Lore Entries that can be brought back after their deletion

A downgrade drops all suggestions, and for good the entries that were deleted.

Revision ID: fork_017_lore_suggestions
Revises: fork_016_lore_entries
"""
from alembic import op
import sqlalchemy as sa

revision = 'fork_017_lore_suggestions'
down_revision = 'fork_016_lore_entries'
branch_labels = None
depends_on = None

ENTRY_TABLES = ('lore_words', 'lore_removed_clip', 'lore_clip', 'lore_entry_person')


def upgrade():
    with op.batch_alter_table('lore_entry') as batch:
        batch.add_column(sa.Column('deleted', sa.String(length=16), nullable=True))
        batch.add_column(sa.Column('deleted_at', sa.DateTime(), nullable=True))
        batch.add_column(sa.Column('deleted_by_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_lore_entry_deleted_by', 'user', ['deleted_by_id'], ['id'], ondelete='SET NULL')
    with op.batch_alter_table('lore_words') as batch:
        batch.add_column(sa.Column('suggestion_id', sa.String(length=32), nullable=True))
    op.create_table(
        'lore_suggestion',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('type', sa.String(length=16), nullable=False),
        sa.Column('state', sa.String(length=16), nullable=False),
        sa.Column('entry_id', sa.String(length=32), nullable=True),
        sa.Column('same_as_id', sa.String(length=32), nullable=True),
        sa.Column('parts', sa.JSON(), nullable=False),
        sa.Column('old', sa.JSON(), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('differs', sa.JSON(), nullable=False),
        sa.Column('sent_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_lore_suggestion_state', 'lore_suggestion', ['state'])
    op.create_index('ix_lore_suggestion_entry_id', 'lore_suggestion', ['entry_id'])
    op.create_table(
        'lore_suggestion_clip',
        sa.Column('suggestion_id', sa.String(length=32), nullable=False),
        sa.Column('video_id', sa.String(length=32), nullable=False),
        sa.Column('citations', sa.JSON(), nullable=False),
        sa.Column('new', sa.Boolean(), nullable=False),
        sa.Column('given', sa.JSON(), nullable=False),
        sa.Column('struck', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['suggestion_id'], ['lore_suggestion.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('suggestion_id', 'video_id'),
    )
    op.create_index('ix_lore_suggestion_clip_video_id', 'lore_suggestion_clip', ['video_id'])
    op.create_table(
        'lore_suggestion_words',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('suggestion_id', sa.String(length=32), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('origin', sa.String(length=16), nullable=False),
        sa.Column('compilation', sa.String(length=200), nullable=True),
        sa.Column('written_at', sa.DateTime(), nullable=True),
        sa.Column('video_id', sa.String(length=32), nullable=True),
        sa.Column('new', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['suggestion_id'], ['lore_suggestion.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_lore_suggestion_words_suggestion_id', 'lore_suggestion_words', ['suggestion_id'])
    op.create_index('ix_lore_suggestion_words_video_id', 'lore_suggestion_words', ['video_id'])
    op.create_table(
        'lore_judgement',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('suggestion_id', sa.String(length=32), nullable=False),
        sa.Column('verdict', sa.String(length=16), nullable=False),
        sa.Column('at', sa.DateTime(), nullable=False),
        sa.Column('by_id', sa.Integer(), nullable=True),
        sa.Column('edited', sa.Boolean(), nullable=False),
        sa.Column('entry_before', sa.JSON(), nullable=True),
        sa.Column('changed_at_before', sa.DateTime(), nullable=True),
        sa.Column('changed_by_before_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['suggestion_id'], ['lore_suggestion.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['by_id'], ['user.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['changed_by_before_id'], ['user.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_lore_judgement_suggestion_id', 'lore_judgement', ['suggestion_id'])
    op.create_table(
        'lore_run',
        sa.Column('id', sa.String(length=64), nullable=False),
        sa.Column('at', sa.DateTime(), nullable=False),
        sa.Column('digest', sa.String(length=64), nullable=False),
        sa.Column('answers', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade():
    for table in ('lore_run', 'lore_judgement', 'lore_suggestion_words', 'lore_suggestion_clip', 'lore_suggestion'):
        op.drop_table(table)
    for table in ENTRY_TABLES:
        op.execute(f'DELETE FROM {table} WHERE entry_id IN (SELECT id FROM lore_entry WHERE deleted IS NOT NULL)')
    op.execute('DELETE FROM lore_entry WHERE deleted IS NOT NULL')
    with op.batch_alter_table('lore_words') as batch:
        batch.drop_column('suggestion_id')
    with op.batch_alter_table('lore_entry') as batch:
        batch.drop_constraint('fk_lore_entry_deleted_by', type_='foreignkey')
        for column in ('deleted_by_id', 'deleted_at', 'deleted'):
            batch.drop_column(column)
