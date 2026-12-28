"""Correction logic: the effective Transcript every reader uses, save and revert.

All functions need an app context.
"""
import hashlib
import json
import math

from sqlalchemy import text

from .. import db
from ..clock import iso, utcnow
from ..enrichment.models import DONE, EnrichmentStep
from ..enrichment.steps.scribe import group_turns
from ..persons import Person, forget_recorder_choice
from ..review import service as review
from ..speakers import FROM_TRACKS, MIC_SPEAKER, made_from_tracks
from . import Correction, new_id

MAX_LABEL = 64  # the Speaker label column's length


class CorrectionReset(Exception):
    """The save extends a Correction that no longer exists (reverted, or replaced since)."""


class CorrectionOutdated(Exception):
    """The save states a base that is no longer the current state: somebody saved (or named a
    Speaker) since. `current` is the current Correction's `meta`, `saved_by_id` the account
    that saved it."""

    def __init__(self, current, saved_by_id):
        super().__init__()
        self.current = current
        self.saved_by_id = saved_by_id


class TranscriptOutdated(Exception):
    """The save starts a Correction with the words of an older transcription: the Clip has been
    transcribed again since they were loaded."""


ANY_REVISION = object()  # a save that does not state the revision it is based on
ANY_TRANSCRIPTION = object()  # one that does not state the transcription its words are from


def lock_writes():
    """Take SQLite's write lock until the next commit or rollback, so that what is read from
    here on is still true when it is written, whichever server processes save at the same
    moment. Waits for another writer (busy_timeout). Nothing may be staged yet: what the
    session has loaded is read again."""
    db.session.execute(text('BEGIN IMMEDIATE'))
    db.session.expire_all()


def get(video_id):
    return Correction.query.filter_by(video_id=video_id).first()


def saved(correction):
    """{saved_by, saved_at} of a Correction's last save; both None for none."""
    if correction is None:
        return {'saved_by': None, 'saved_at': None}
    return {'saved_by': correction.saved_by.mention_json() if correction.saved_by else None,
            'saved_at': iso(correction.saved_at)}


def meta(correction):
    """{id, revision, created_at, saved_by, saved_at} of a Correction, None for none."""
    if correction is None:
        return None
    return {'id': correction.id, 'revision': correction.revision, 'created_at': iso(correction.created_at),
            **saved(correction)}


def _commit(correction):
    """Commit a save and return its `meta`, read while the write lock is still held: read
    afterwards it could be the revision of the next save, by somebody else."""
    db.session.flush()
    db.session.refresh(correction)
    stored = meta(correction)
    db.session.commit()
    return stored


def _labels(correction):
    return sorted({w['speaker'] for w in correction.words} | set(correction.persons or {}))


def _transcribed(video_id):
    """(the scribe step's row, its output): None and {} before its first run. The output of the last run
    is kept while the step is pending or running again."""
    row = EnrichmentStep.query.filter_by(video_id=video_id, step='scribe').first()
    return row, (row.output or {}) if row else {}


def fingerprint(transcript):
    """Names a transcribed Transcript by its words and what they were made from; None without words."""
    if 'words' not in (transcript or {}):
        return None
    words = [[w['text'], w['start'], w['end'], w['speaker']] for w in transcript['words']]
    return hashlib.sha256(json.dumps([transcript.get('made_from'), words]).encode()).hexdigest()[:16]


def _is_what_was_loaded(transcription, row, out):
    """Whether words loaded as `transcription` are those of the scribe step's last run. None: the Clip had no
    Transcript to load, which is so before the first run and while the step runs again."""
    if transcription is None:
        return row is None or row.status != DONE or 'words' not in out
    return transcription == fingerprint(out)


def _made_from(out, words, persons):
    """What the words of a save were made from that doesn't state it, when the Clip's transcribed
    Transcript is `out`. By their Speakers, as the words themselves can be the same in both: only a
    Transcript from the Tracks has a `mic`. If it is silent there, the friends' labels have to be known.
    In doubt it is the Mix (None), where the labels promise nothing."""
    if not made_from_tracks(out):
        return None
    labels = {w['speaker'] for w in words} | set(persons)
    known = set(out['speakers'])
    return FROM_TRACKS if MIC_SPEAKER in labels or (MIC_SPEAKER not in known and labels <= known) else None


def effective_transcript(video_id):
    """The Transcript of a Clip, in the shape of the scribe step's output ({language,
    speakers, turns, words, laughter, made_from}): the Correction's words if one exists, whatever
    the scribe step's status, else the done scribe output; None when there is neither. Turns are
    rebuilt from the words; what it was made from (`made_from_tracks`) goes with the words, language and
    laughter always follow the scribe step."""
    correction = get(video_id)
    row, out = _transcribed(video_id)
    if correction is None:
        return out if row is not None and row.status == DONE and 'words' in out else None
    words = sorted(correction.words, key=lambda w: w['start'])
    return {'language': out.get('language'), 'speakers': _labels(correction),
            'turns': group_turns(words), 'words': words, 'laughter': out.get('laughter', []),
            'made_from': correction.made_from}


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _label(v):
    return isinstance(v, str) and 0 < len(v) <= MAX_LABEL


def parse_words(raw):
    """A save's word list -> stored words (text, start, end, speaker, and logprob or unsure if given).
    ValueError on anything that is not such a list."""
    if not isinstance(raw, list):
        raise ValueError('words must be a list')
    words = []
    for w in raw:
        if not isinstance(w, dict) or not isinstance(w.get('text'), str) or not _label(w.get('speaker')) \
                or not _number(w.get('start')) or not _number(w.get('end')):
            raise ValueError('each word needs text, start, end and speaker')
        if w['start'] < 0 or w['end'] < w['start']:
            raise ValueError('a word must not end before it starts')
        word = {'text': w['text'], 'start': w['start'], 'end': w['end'], 'speaker': w['speaker']}
        if 'logprob' in w:
            if not _number(w['logprob']):
                raise ValueError('logprob must be a number')
            word['logprob'] = w['logprob']
        if w.get('unsure') is True:
            word['unsure'] = True
        words.append(word)
    words = sorted(words, key=lambda w: (w['start'], w['end']))
    _check_no_self_overlap(words)
    return words


def _check_no_self_overlap(words):
    """ValueError when a Speaker's words overlap (Crosstalk is between Speakers only).
    `words` is sorted by (start, end), so zero-length words at one start pass in any order."""
    ends = {}
    for w in words:
        if w['start'] < ends.get(w['speaker'], 0):
            raise ValueError(f"{w['speaker']} speaks over their own words at {w['start']:g} s")
        ends[w['speaker']] = max(w['end'], ends.get(w['speaker'], 0))


def parse_persons(raw):
    """A save's {label: person id or None}. ValueError on bad labels or unknown Persons."""
    if not isinstance(raw, dict):
        raise ValueError('persons must be an object')
    ids = set()
    for label, pid in raw.items():
        if not _label(label):
            raise ValueError('bad Speaker label')
        if pid is not None:
            if not isinstance(pid, int) or isinstance(pid, bool):
                raise ValueError('person ids must be integers or null')
            ids.add(pid)
    known = {i for (i,) in db.session.query(Person.id).filter(Person.id.in_(ids))} if ids else set()
    if ids - known:
        raise ValueError('Person not found')
    return dict(raw)


def _outdated(correction):
    """Release the write lock and return the refusal for a save or revert based on something
    older than `correction`."""
    refusal = CorrectionOutdated(meta(correction), correction and correction.saved_by_id)
    db.session.rollback()
    return refusal


def save(video_id, words, persons, extends, user, revision=ANY_REVISION, transcription=ANY_TRANSCRIPTION):
    """Store a whole save. `extends` None starts a Correction (or, when one exists already,
    overwrites it: last write wins); an id overwrites that Correction and raises
    CorrectionReset, storing nothing, when it no longer exists. `revision` is the one the save
    is based on, None for no Correction; when that is not the current state it raises
    CorrectionOutdated, storing nothing. A reviewed or skipped Clip goes back to awaiting
    review.

    With `extends` None the words are those of a transcribed Transcript, and `transcription` says which
    one (its `fingerprint`; None for no Transcript). When the Clip has been transcribed again since, it
    raises TranscriptOutdated, storing nothing. A save that doesn't say it is always stored, and its
    words tell whether they are from the Tracks or the Mix (`_made_from`).

    A save that starts the Correction takes over, from the Speaker rows, the Person of every
    Speaker with words that `persons` says nothing about: the saver may not have seen a name given
    since it loaded the Clip. A label mapped to None stays unnamed. Returns (the Correction's
    meta, created, the Persons taken over as {label: person id}).

    What `persons` says about the Mic's Speaker corrects the Clip's Recorder and isn't kept in the
    Correction. Left out, it says nothing in any save: the Speaker stays the Recorder."""
    from ..speakers.service import follow_transcript, name_mic, persons_of_rows, recorder_on_the_mic
    lock_writes()
    correction = get(video_id)
    if extends is not None and (correction is None or correction.id != extends):
        db.session.rollback()
        raise CorrectionReset()
    if revision is not ANY_REVISION and revision != (correction.revision if correction else None):
        raise _outdated(correction)
    row, out = _transcribed(video_id)
    shown = made_from = correction.made_from if correction else out.get('made_from')
    if extends is None:
        if transcription is ANY_TRANSCRIPTION:
            made_from = _made_from(out, words, persons)
        elif _is_what_was_loaded(transcription, row, out):
            made_from = out.get('made_from') if transcription else None
        else:
            db.session.rollback()
            raise TranscriptOutdated()
    created = correction is None
    now = utcnow()
    kept = {}
    if created:
        if made_from == shown:  # else the same label is somebody else there
            unnamed = {w['speaker'] for w in words} - set(persons)
            kept = {label: pid for label, pid in persons_of_rows(video_id).items() if label in unnamed}
        persons = {**persons, **kept}
        correction = Correction(id=new_id(), video_id=video_id, revision=1, created_at=now)
        db.session.add(correction)
    else:
        correction.revision += 1
    correction.made_from = made_from
    for mic in persons.keys() & recorder_on_the_mic(video_id):
        name_mic(video_id, persons[mic])
        persons = {**persons, mic: None}  # the label stays, also without words
    correction.words, correction.persons = words, persons
    correction.saved_by_id, correction.saved_at = user.id, now
    if made_from != shown:
        follow_transcript(video_id, effective_transcript(video_id))
    review.edited(video_id, user)
    return _commit(correction), created, kept


def name_speaker(correction, label, person, user):
    """Set (or clear, with None) the Person of `label` in a Correction, as a save: records
    who and when, raises the revision, and a reviewed or skipped Clip goes back to awaiting
    review. Never refused as outdated: it changes one label only. The caller read `correction`
    under `lock_writes`. Returns the Correction's meta, or None, storing nothing, when it has
    no such label."""
    from ..speakers.service import name_mic, recorder_on_the_mic
    if label not in _labels(correction):
        return None
    person_id = person.id if person else None
    if label in recorder_on_the_mic(correction.video_id):
        name_mic(correction.video_id, person_id)
    else:
        correction.persons = {**(correction.persons or {}), label: person_id}
    correction.revision += 1
    correction.saved_by_id, correction.saved_at = user.id, utcnow()
    review.edited(correction.video_id, user)
    return _commit(correction)


def revert(video_id, user, extends=None, revision=ANY_REVISION):
    """Revert to Scribe: delete the Clip's Correction (if any), a Reviewer's choice of its Recorder
    and the Clip's voice samples; a reviewed or skipped Clip goes back to awaiting review. A
    revert that states the revision it is based on (None for no Correction), and optionally the
    Correction's id in `extends`,
    raises CorrectionOutdated, deleting nothing, when the Correction there is now is another
    one or has another revision. With no Correction left there is nothing to protect."""
    from ..speakers.service import delete_samples_for_video, follow_transcript
    lock_writes()
    correction = get(video_id)
    if revision is not ANY_REVISION and correction is not None \
            and (revision != correction.revision or extends not in (None, correction.id)):
        raise _outdated(correction)
    made_from = correction and correction.made_from
    delete_for_video(video_id)
    forget_recorder_choice(video_id)
    delete_samples_for_video(video_id)
    transcribed = effective_transcript(video_id)  # None while the step runs again, which does the same
    if correction is not None and transcribed and transcribed.get('made_from') != made_from:
        follow_transcript(video_id, transcribed)
    review.edited(video_id, user)
    db.session.commit()


def delete_for_video(video_id):
    """Stage the delete of a Clip's Correction; the caller commits."""
    Correction.query.filter_by(video_id=video_id).delete()
