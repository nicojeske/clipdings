"""Tables of Group Lore: the entries, the suggestions, and the runs that sent them.

Ids of entries and suggestions are random hex, never used twice (SQLite may reuse an integer
key), so a link to one stays true. SQLite foreign keys are not enforced here: a deleted Person or
User is unlinked by the ORM relationships (person ids inside JSON by `_forget_person`), a deleted
Clip by `service.forget_clip`.
"""
import uuid

from sqlalchemy import event, select, update
from sqlalchemy.orm import backref

from .. import db
from ..clock import iso, utcnow
from ..models import User
from ..persons import Person

PERSON, FACT, GAG, WORD = KINDS = ('person', 'fact', 'gag', 'word')  # in the order readers get them
SPEECH, TITLE, SUMMARY = SOURCES = ('speech', 'title', 'summary')  # where a citation's quote is from
HAND, SUGGESTION = 'hand', 'suggestion'  # how an entry began, and how it was deleted
UNDONE = 'undone'  # `deleted` of an entry whose accept was undone, as if it had never been there
BRIEF, REVIEW_NOTE, CAPTION = ORIGINS = ('brief', 'review_note', 'caption')  # where a human's words are from

NEW, CHANGE, REMOVAL = 'new', 'change', 'removal'  # what a suggestion proposes
EXTEND, CLIPS = 'extend', 'clips'  # further items of a run, beside RETURN: more for one that waits, Clips for a gag
# States of a suggestion. COVERED: a hand edit already said all of it, so it disappeared.
WAITING, ACCEPTED, NOT_YET, NEVER, COVERED = 'waiting', 'accepted', 'not_yet', 'never', 'covered'
# What can happen to a suggestion -> its state afterwards.
ACCEPT, TAKE_BACK, RETURN = 'accept', 'take_back', 'return'
STATE_AFTER = {ACCEPT: ACCEPTED, NOT_YET: NOT_YET, NEVER: NEVER, TAKE_BACK: WAITING, RETURN: WAITING, COVERED: COVERED}


def new_id():
    return uuid.uuid4().hex


entry_person = db.Table(
    'lore_entry_person',
    db.Column('entry_id', db.String(32), db.ForeignKey('lore_entry.id', ondelete='CASCADE'), primary_key=True),
    db.Column('person_id', db.Integer, db.ForeignKey('person.id', ondelete='CASCADE'), primary_key=True, index=True))


class LoreEntry(db.Model):
    """A deleted entry keeps its row with all that hangs on it (`deleted`: by HAND, by accepting a
    SUGGESTION, or UNDONE), so it can be brought back; readers never see it (`service.get_entry`)."""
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

    deleted = db.Column(db.String(16), nullable=True)  # None | HAND | SUGGESTION | UNDONE
    deleted_at = db.Column(db.DateTime, nullable=True)
    deleted_by_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='SET NULL'), nullable=True)

    changed_by = db.relationship(User, foreign_keys=[changed_by_id], backref=backref('lore_entries_changed'))
    deleted_by = db.relationship(User, foreign_keys=[deleted_by_id], backref=backref('lore_entries_deleted'))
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


class HumanWords:
    """A human's words and where they come from."""
    FIELDS = ('text', 'origin', 'compilation', 'written_at', 'video_id')

    text = db.Column(db.Text, nullable=False)
    origin = db.Column(db.String(16), nullable=False)  # brief | review_note | caption
    compilation = db.Column(db.String(200), nullable=True)  # which Highlight Compilation they were written for
    written_at = db.Column(db.DateTime, nullable=True)  # naive UTC
    video_id = db.Column(db.String(32), nullable=True, index=True)  # the Clip they are about

    def fields(self):
        return {f: getattr(self, f) for f in self.FIELDS}

    def json(self):
        return {**self.fields(), 'written_at': iso(self.written_at)}

    def are(self, words):
        """Whether `words` (fields) are these, whatever Clip they are linked to: a link can be gone."""
        return {**self.fields(), 'video_id': None} == {**words, 'video_id': None}


class LoreWords(HumanWords, db.Model):
    """Words an entry rests on."""
    __tablename__ = 'lore_words'

    id = db.Column(db.Integer, primary_key=True)
    entry_id = db.Column(db.String(32), db.ForeignKey('lore_entry.id', ondelete='CASCADE'), nullable=False, index=True)
    suggestion_id = db.Column(db.String(32), nullable=True)  # the accepted suggestion that brought them


class LoreSuggestion(db.Model):
    """A proposal to add, change or remove one entry, as the agent sent and extended it. Judging
    never changes what it proposes. `state` is always STATE_AFTER the last of `judgements`."""
    __tablename__ = 'lore_suggestion'

    id = db.Column(db.String(32), primary_key=True, default=new_id)
    type = db.Column(db.String(16), nullable=False)  # NEW | CHANGE | REMOVAL
    state = db.Column(db.String(16), nullable=False, default=WAITING, index=True)
    # The entry it changes or removes; for a new one the entry it became, kept when that is
    # undone, so that accepting it again brings that one back.
    entry_id = db.Column(db.String(32), nullable=True, index=True)
    same_as_id = db.Column(db.String(32), nullable=True)  # a removal: the entry that says the same
    parts = db.Column(db.JSON, nullable=False, default=dict)  # all of a new entry, or those a change changes
    old = db.Column(db.JSON, nullable=False, default=dict)  # those parts of the entry when the agent read them
    reason = db.Column(db.Text, nullable=False)
    differs = db.Column(db.JSON, nullable=False, default=dict)  # {id of an entry or suggestion: why it is another}
    sent_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    clips = db.relationship('LoreSuggestionClip', cascade='all, delete-orphan', backref='suggestion')
    words = db.relationship('LoreSuggestionWords', cascade='all, delete-orphan', order_by='LoreSuggestionWords.id',
                            backref='suggestion')
    judgements = db.relationship('LoreJudgement', cascade='all, delete-orphan', order_by='LoreJudgement.id',
                                 backref='suggestion')


class LoreSuggestionClip(db.Model):
    """A Clip a suggestion cites, with its citations as in LoreClip."""
    __tablename__ = 'lore_suggestion_clip'

    suggestion_id = db.Column(db.String(32), db.ForeignKey('lore_suggestion.id', ondelete='CASCADE'), primary_key=True)
    video_id = db.Column(db.String(32), primary_key=True, index=True)
    citations = db.Column(db.JSON, nullable=False, default=list)
    new = db.Column(db.Boolean, nullable=False, default=False)  # evidence later than the "not yet" it came back from
    given = db.Column(db.JSON, nullable=False, default=list)  # accepted: the citations the entry got from it
    struck = db.Column(db.Boolean, nullable=False, default=False)  # accepted without this Clip


class LoreSuggestionWords(HumanWords, db.Model):
    """Words a suggestion rests on."""
    __tablename__ = 'lore_suggestion_words'

    id = db.Column(db.Integer, primary_key=True)
    suggestion_id = db.Column(db.String(32), db.ForeignKey('lore_suggestion.id', ondelete='CASCADE'), nullable=False,
                              index=True)
    new = db.Column(db.Boolean, nullable=False, default=False)


class LoreJudgement(db.Model):
    """What happened to a suggestion, oldest first; an undo takes the last one away again. An
    accepted change or removal keeps here the entry's text from before, the only copy of it."""
    __tablename__ = 'lore_judgement'

    id = db.Column(db.Integer, primary_key=True)
    suggestion_id = db.Column(db.String(32), db.ForeignKey('lore_suggestion.id', ondelete='CASCADE'), nullable=False,
                              index=True)
    verdict = db.Column(db.String(16), nullable=False)  # a key of STATE_AFTER
    at = db.Column(db.DateTime, nullable=False)
    by_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='SET NULL'), nullable=True)
    edited = db.Column(db.Boolean, nullable=False, default=False)  # accepted, but not just as proposed
    entry_before = db.Column(db.JSON, nullable=True)  # all parts
    changed_at_before = db.Column(db.DateTime, nullable=True)
    changed_by_before_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='SET NULL'), nullable=True)

    by = db.relationship(User, foreign_keys=[by_id], backref=backref('lore_judgements'))
    changed_by_before = db.relationship(User, foreign_keys=[changed_by_before_id],
                                        backref=backref('lore_changes_judged_over'))


class LoreRun(db.Model):
    """One send of an agent, so that the same one sent again is only answered again."""
    __tablename__ = 'lore_run'

    id = db.Column(db.String(64), primary_key=True)  # the run number, the sender's
    at = db.Column(db.DateTime, nullable=False, default=utcnow)
    digest = db.Column(db.String(64), nullable=False)  # of its items
    answers = db.Column(db.JSON, nullable=False)  # one per item, as they were given


@event.listens_for(Person, 'before_delete')
def _forget_person(mapper, connection, person):
    """Take a deleted Person out of the parts kept as JSON: SQLite may give its id to another one."""
    for model, columns in ((LoreSuggestion, ('parts', 'old')), (LoreJudgement, ('entry_before',))):
        table = model.__table__
        for row in connection.execute(select(table.c.id, *(table.c[c] for c in columns))).mappings().all():
            changed = {c: {**row[c], 'person_ids': [i for i in row[c]['person_ids'] if i != person.id]}
                       for c in columns if person.id in (row[c] or {}).get('person_ids', ())}
            if changed:
                connection.execute(update(table).where(table.c.id == row['id']).values(**changed))
