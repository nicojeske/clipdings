"""Tables of Group Lore.

Ids of entries are random hex, never used twice (SQLite may reuse an integer key), so a link to
an entry stays true, also when a deleted one is brought back under its old id. SQLite foreign
keys are not enforced here: a deleted Person or User is unlinked by the ORM relationships, a
deleted Clip by `service.forget_clip`.
"""
import uuid

from sqlalchemy.orm import backref

from .. import db
from ..clock import utcnow
from ..models import User
from ..persons import Person

PERSON, FACT, GAG, WORD = KINDS = ('person', 'fact', 'gag', 'word')  # in the order readers get them
SPEECH, TITLE, SUMMARY = SOURCES = ('speech', 'title', 'summary')  # where a citation's quote is from
HAND, SUGGESTION = 'hand', 'suggestion'  # how an entry began


def new_id():
    return uuid.uuid4().hex


entry_person = db.Table(
    'lore_entry_person',
    db.Column('entry_id', db.String(32), db.ForeignKey('lore_entry.id', ondelete='CASCADE'), primary_key=True),
    db.Column('person_id', db.Integer, db.ForeignKey('person.id', ondelete='CASCADE'), primary_key=True, index=True))


class LoreEntry(db.Model):
    __tablename__ = 'lore_entry'

    id = db.Column(db.String(32), primary_key=True, default=new_id)
    kind = db.Column(db.String(16), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    explanation = db.Column(db.Text, nullable=False, default='')
    spellings = db.Column(db.JSON, nullable=False, default=list)
    misheard = db.Column(db.JSON, nullable=False, default=list)
    began = db.Column(db.String(16), nullable=False, default=HAND)  # HAND | SUGGESTION
    changed_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    changed_by_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='SET NULL'), nullable=True)

    changed_by = db.relationship(User, backref=backref('lore_entries_changed'))
    persons = db.relationship(Person, secondary=entry_person, backref=backref('lore_entries'))
    clips = db.relationship('LoreClip', cascade='all, delete-orphan', backref='entry')
    removed_clips = db.relationship('RemovedLoreClip', cascade='all, delete-orphan',
                                    order_by='RemovedLoreClip.removed_at', backref='entry')
    words = db.relationship('LoreWords', cascade='all, delete-orphan', order_by='LoreWords.id', backref='entry')


class LoreClip(db.Model):
    """A Clip an entry lists, with its citations [{time: seconds | None, quote, source}]."""
    __tablename__ = 'lore_clip'

    entry_id = db.Column(db.String(32), db.ForeignKey('lore_entry.id', ondelete='CASCADE'), primary_key=True)
    video_id = db.Column(db.String(32), primary_key=True, index=True)
    citations = db.Column(db.JSON, nullable=False, default=list)
    added_at = db.Column(db.DateTime, nullable=True)  # None: there when the entry was accepted
    unseen = db.Column(db.Boolean, nullable=False, default=False)  # no admin has looked since it was added


class RemovedLoreClip(db.Model):
    """A Clip an admin removed from a gag: it is never added to that gag again. The row outlives
    the Clip, because one deleted and uploaded again has the same id."""
    __tablename__ = 'lore_removed_clip'

    entry_id = db.Column(db.String(32), db.ForeignKey('lore_entry.id', ondelete='CASCADE'), primary_key=True)
    video_id = db.Column(db.String(32), primary_key=True)
    removed_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    removed_by_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='SET NULL'), nullable=True)

    removed_by = db.relationship(User, backref=backref('lore_clips_removed'))


class LoreWords(db.Model):
    """A human's words an entry rests on, and where they come from."""
    __tablename__ = 'lore_words'

    id = db.Column(db.Integer, primary_key=True)
    entry_id = db.Column(db.String(32), db.ForeignKey('lore_entry.id', ondelete='CASCADE'), nullable=False, index=True)
    text = db.Column(db.Text, nullable=False)
    origin = db.Column(db.String(16), nullable=False)  # brief | review_note | caption
    compilation = db.Column(db.String(200), nullable=True)  # which Highlight Compilation they were written for
    written_at = db.Column(db.DateTime, nullable=True)  # naive UTC
    video_id = db.Column(db.String(32), nullable=True, index=True)  # the Clip they are about
