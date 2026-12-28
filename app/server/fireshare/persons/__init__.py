"""Persons: the people of the group, identified by a person tag and linked to a User.

Fork-only module. A Person's name is its tag's name. Deleting the tag deletes the
Person (ORM cascade); deleting the User keeps the Person and clears its user link
(SQLAlchemy's default for a non-cascaded relationship). SQLite foreign keys are not
enforced in this app, so the ORM relationships do the work, not the DB constraints.
"""
import re
from datetime import datetime

from sqlalchemy.orm import backref, declared_attr

from .. import db, logger, tracks
from ..models import CustomTag, User, Video, VideoTagLink


class Person(db.Model):
    __tablename__ = 'person'

    id = db.Column(db.Integer, primary_key=True)
    tag_id = db.Column(db.Integer, db.ForeignKey('custom_tag.id', ondelete='CASCADE'),
                       nullable=False, unique=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='SET NULL'),
                        nullable=True, unique=True)
    created_at = db.Column(db.DateTime(), default=datetime.utcnow)

    tag = db.relationship(CustomTag, lazy='joined',
                          backref=backref('person', uselist=False, cascade='all, delete-orphan'))
    user = db.relationship(User, lazy='joined', backref=backref('person', uselist=False))

    @property
    def name(self):
        return self.tag.name

    def json(self):
        return {
            'id': self.id,
            'tag_id': self.tag_id,
            'name': self.name,
            'color': self.tag.color,
            'user_id': self.user_id,
            'username': self.user.username if self.user else None,
        }


class NamedRecorder:
    """Whose Mic a Clip has, as somebody said; at most one row per Clip and table. The ORM clears
    `person_id` when the Person is deleted."""
    video_id = db.Column(db.String(32), primary_key=True)

    @declared_attr
    def person_id(cls):
        return db.Column(db.Integer, db.ForeignKey('person.id', ondelete='SET NULL'), nullable=True)

    @declared_attr
    def person(cls):
        return db.relationship(Person, backref=backref(f'{cls.__tablename__}s'))


class UploadRecorder(NamedRecorder, db.Model):
    """Whose Mic a Clip has, as its upload said. No row: the upload named nobody. A row without a
    Person: it named somebody who has been deleted since."""
    __tablename__ = 'upload_recorder'


class RecorderChoice(NamedRecorder, db.Model):
    """Whose Mic a Clip with Tracks has, as a Reviewer said by naming the Mic's Speaker. No row: nobody
    did. A row without a Person: they said "nobody", or the Person has been deleted since."""
    __tablename__ = 'recorder_choice'


def person_tag_names():
    """Names of every person tag, sorted. Used as Scribe keyterms."""
    return sorted(p.name for p in Person.query.all())


def parse_recorder_id(value):
    """The upload's `recorder_id` -> int; None for empty. ValueError if it is no whole number."""
    value = (value or '').strip()
    if not value:
        return None
    if not re.fullmatch('-?[0-9]+', value):
        raise ValueError('recorder_id must be the numeric id of a Person.')
    return int(value)


def save_upload_recorder(video_id, person_id):
    """Keep the Person an accepted upload named (None: nobody). Called before the scan indexes the
    upload, so nothing reads the Clip without it. An unknown id counts as not sent."""
    person = None
    if person_id is not None:
        # SQLite can't look up a number of more than 64 bits
        person = db.session.get(Person, person_id) if abs(person_id) < 2 ** 63 else None
        if person is None:
            logger.warning(f"Upload {video_id}: recorder_id {person_id} is no known Person, ignored")
    if person is not None:
        db.session.merge(UploadRecorder(video_id=video_id, person_id=person.id))
    elif Video.query.filter_by(video_id=video_id).first() is None:
        UploadRecorder.query.filter_by(video_id=video_id).delete()  # left by an earlier upload that was never indexed
    db.session.commit()


def choose_recorder(video, person_id):
    """Stage a Reviewer's choice of who is on the Mic (None: nobody). Naming who the Recorder is
    anyway chooses nothing, so that the Recorder goes on following the upload or the account."""
    recorder = recorder_for(video)
    if person_id != (recorder.id if recorder else None):
        db.session.merge(RecorderChoice(video_id=video.video_id, person_id=person_id))


def recorder_was_chosen(video_id):
    """Whether a Reviewer said who is on the Mic."""
    return db.session.get(RecorderChoice, video_id) is not None


def forget_recorder_choice(video_id):
    """Stage the deletion of a Reviewer's choice; the caller commits."""
    RecorderChoice.query.filter_by(video_id=video_id).delete()


def forget_recorder(video_id):
    """Stage the deletion of everything said about a deleted Clip's Recorder; the caller commits."""
    for said_by in (UploadRecorder, RecorderChoice):
        said_by.query.filter_by(video_id=video_id).delete()


def recorder_for(video):
    """The Clip's Recorder (a Person), or None when unknown. Worked out when read, so an account
    linked to a Person later counts. With Tracks a Reviewer's choice comes first, then the Person
    its upload named, and if that Person is gone the Recorder is unknown; otherwise it is the
    uploading account's."""
    for said_by in (RecorderChoice, UploadRecorder):
        named = db.session.get(said_by, video.video_id)
        if named is not None and tracks.has_tracks(video):
            return named.person
    if video.uploaded_by is None:
        return None
    return Person.query.filter_by(user_id=video.uploaded_by).first()


def tagged_persons(video):
    """The Persons whose tag the Clip has, by name."""
    tagged = (Person.query.join(VideoTagLink, VideoTagLink.tag_id == Person.tag_id)
              .filter(VideoTagLink.video_id == video.video_id).all())
    return sorted(tagged, key=lambda p: p.name)


def candidate_persons(video):
    """The Clip's candidate Persons: its person tags plus its Recorder, deduped.

    Order: tagged Persons by name, then the Recorder when not already tagged.
    Used to restrict Speaker suggestions in a Transcript from the Mix.
    """
    people = tagged_persons(video)
    recorder = recorder_for(video)
    if recorder is not None and all(p.id != recorder.id for p in people):
        people.append(recorder)
    return people
