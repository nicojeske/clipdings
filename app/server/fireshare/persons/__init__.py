"""Persons: the people of the group, identified by a person tag and linked to a User.

Fork-only module. A Person's name is its tag's name. Deleting the tag deletes the
Person (ORM cascade); deleting the User keeps the Person and clears its user link
(SQLAlchemy's default for a non-cascaded relationship). SQLite foreign keys are not
enforced in this app, so the ORM relationships do the work, not the DB constraints.
"""
import re
from datetime import datetime

from sqlalchemy.orm import backref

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


class UploadRecorder(db.Model):
    """Whose Mic a Clip has, as its upload said. No row: the upload named nobody. A row without a
    Person: it named somebody who has been deleted since (the ORM clears `person_id`)."""
    __tablename__ = 'upload_recorder'

    video_id = db.Column(db.String(32), primary_key=True)
    person_id = db.Column(db.Integer, db.ForeignKey('person.id', ondelete='SET NULL'), nullable=True)

    person = db.relationship(Person, backref=backref('upload_recorders'))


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
        forget_upload_recorder(video_id)  # left by an earlier upload that was never indexed
    db.session.commit()


def forget_upload_recorder(video_id):
    """Stage the deletion of what the Clip's upload said; the caller commits."""
    UploadRecorder.query.filter_by(video_id=video_id).delete()


def recorder_for(video):
    """The Clip's Recorder (a Person), or None when unknown. Worked out when read, so an account
    linked to a Person later counts. With Tracks the Person its upload named comes first, and
    if that Person is gone the Recorder is unknown; otherwise it is the uploading account's."""
    named = db.session.get(UploadRecorder, video.video_id)
    if named is not None and tracks.has_tracks(video):
        return named.person
    if video.uploaded_by is None:
        return None
    return Person.query.filter_by(user_id=video.uploaded_by).first()


def candidate_persons(video):
    """The Clip's candidate Persons: its person tags plus its Recorder, deduped.

    Order: tagged Persons by name, then the Recorder when not already tagged.
    Used to restrict Speaker suggestions.
    """
    tagged = (Person.query.join(VideoTagLink, VideoTagLink.tag_id == Person.tag_id)
              .filter(VideoTagLink.video_id == video.video_id).all())
    people = sorted(tagged, key=lambda p: p.name)
    recorder = recorder_for(video)
    if recorder is not None and all(p.id != recorder.id for p in people):
        people.append(recorder)
    return people
