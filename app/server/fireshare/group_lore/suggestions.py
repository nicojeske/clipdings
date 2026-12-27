"""Lore Suggestions: their states and how they are read.

All functions need an app context. Writes are staged; the caller holds `lock_writes` and commits.
"""
import hashlib
import json

from sqlalchemy import cast
from sqlalchemy.orm import joinedload, selectinload

from .. import db
from ..clock import iso, utcnow
from ..models import Video
from ..persons import Person
from . import service
from .models import (ACCEPTED, CHANGE, COVERED, HAND, NEW, RETURN, STATE_AFTER, WAITING, LoreJudgement, LoreRun,
                     LoreSuggestion, LoreSuggestionClip, LoreSuggestionWords)


class Refused(Exception):
    """Something asked of a suggestion that can't be done: `code` for programs, the message for
    whoever sent it, `details` beside them in the answer."""

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code, self.details = code, details

    def json(self):
        return {'ok': False, 'code': self.code, 'error': str(self), **self.details}


# ---- what a change still changes ----

def as_set(value):
    return set(value) if isinstance(value, list) else value


def has_already(old, new, now):
    """Whether a part that is `now` has all of a change from `old` to `new`. A list has it when
    everything added is there and everything taken out is gone."""
    if isinstance(new, list):
        return set(new) - set(old) <= set(now) and not (set(old) - set(new)) & set(now)
    return new == now


def open_parts(suggestion, entry):
    """{part: proposed text} of a change that the entry doesn't have yet."""
    now = service.parts_of(entry)
    return {p: v for p, v in suggestion.parts.items() if not has_already(suggestion.old[p], v, now[p])}


def parts_to_choose(suggestion, entry):
    """The parts somebody edited since the change was suggested, so that there are two texts."""
    now = service.parts_of(entry)
    return [p for p in open_parts(suggestion, entry) if as_set(now[p]) != as_set(suggestion.old[p])]


# ---- states ----

def get(suggestion_id):
    return db.session.get(LoreSuggestion, suggestion_id) if isinstance(suggestion_id, str) else None


def last_judgement(suggestion):
    return suggestion.judgements[-1] if suggestion.judgements else None


def came_back_from(suggestion):
    """The "not yet" that a waiting suggestion came back from, None for one that never did."""
    returned = [i for i, j in enumerate(suggestion.judgements) if j.verdict == RETURN]
    return suggestion.judgements[returned[-1] - 1] if returned and suggestion.state == WAITING else None


def why_gone(suggestion):
    """Why a suggestion can neither wait nor be accepted, in words; None when it can."""
    if suggestion.state == COVERED:
        return 'The entry was edited by hand and already says all of this, so the suggestion disappeared.'
    if suggestion.type == NEW:
        return None
    entry = service.get_entry(suggestion.entry_id, deleted=True)
    if entry is None or entry.deleted:
        how = 'removed by accepting another suggestion' if entry is not None and entry.deleted != HAND else 'deleted'
        return f'The entry was {how}, so nothing is left to change or remove.'
    if suggestion.same_as_id and not suggestion.clips and not suggestion.words \
            and service.get_entry(suggestion.same_as_id) is None:
        return 'The entry that says the same is gone, and the suggestion rested on nothing else.'
    return None


def is_there(suggestion):
    """Whether anybody sees the suggestion: one that waited disappears when nothing is left of it."""
    return suggestion.state != COVERED and (suggestion.state != WAITING or why_gone(suggestion) is None)


def all_suggestions():
    """Every suggestion that is there, the oldest first."""
    rows = LoreSuggestion.query.options(*(selectinload(part) for part in (
        LoreSuggestion.clips, LoreSuggestion.words, LoreSuggestion.judgements)))
    return [s for s in rows.order_by(LoreSuggestion.sent_at, LoreSuggestion.id) if is_there(s)]


def waiting_on(entry_id):
    """The suggestion that waits for this entry, or None."""
    rows = LoreSuggestion.query.filter_by(entry_id=entry_id, state=WAITING).filter(LoreSuggestion.type != NEW)
    return next((s for s in rows if is_there(s)), None)


def count_waiting():
    return sum(is_there(s) for s in LoreSuggestion.query.filter_by(state=WAITING))


def rests_on_nothing(suggestion):
    return not (suggestion.clips or suggestion.words or suggestion.same_as_id)


def record_judgement(suggestion, verdict, user, at=None, **more):
    """Stage: this happened to the suggestion."""
    suggestion.judgements.append(LoreJudgement(verdict=verdict, at=at or utcnow(), by_id=user.id, **more))
    enter(suggestion, STATE_AFTER[verdict])


def enter(suggestion, state):
    """Stage: the suggestion (flushed) is in this state. The caller has refused a second one that
    would wait for an entry (`waiting_on`); one that waited and disappeared before stays away for
    good, so that it can't come back beside this one."""
    suggestion.state = state
    if state == WAITING and suggestion.type != NEW:
        for other in LoreSuggestion.query.filter(LoreSuggestion.entry_id == suggestion.entry_id,
                                                 LoreSuggestion.state == WAITING, LoreSuggestion.type != NEW,
                                                 LoreSuggestion.id != suggestion.id):
            db.session.delete(other)


def entry_edited(entry, user):
    """Stage: a waiting change disappears once the entry has all of it."""
    waiting = waiting_on(entry.id)
    if waiting is not None and waiting.type == CHANGE and not open_parts(waiting, entry):
        record_judgement(waiting, COVERED, user, at=entry.changed_at)


def covered_by_edit(entry, at):
    """The change that disappeared with the edit of the entry at that moment, or None."""
    covered = LoreSuggestion.query.filter_by(entry_id=entry.id, state=COVERED)
    return next((s for s in covered if last_judgement(s).at == at), None)


def uncover(suggestion):
    """Stage: a change that disappeared waits again, the edit that covered it being undone."""
    suggestion.judgements.pop()
    enter(suggestion, WAITING)


def forget_clip(video_id):
    """Stage: a deleted Clip's citations go with their quotes, in every state. A human's words
    about it stay, without the link. A suggestion that waits, or would again if the edit that
    covered it was undone, goes too when it rests on nothing else."""
    cited = [c.suggestion for c in LoreSuggestionClip.query.filter_by(video_id=video_id)]
    for suggestion in cited:
        suggestion.clips = [c for c in suggestion.clips if c.video_id != video_id]
        if suggestion.state in (WAITING, COVERED) and rests_on_nothing(suggestion):
            db.session.delete(suggestion)
    LoreSuggestionWords.query.filter_by(video_id=video_id).update({'video_id': None})
    for run in LoreRun.query.filter(cast(LoreRun.answers, db.Text).contains(video_id)):
        run.answers = [{**a, 'dropped': [d for d in a['dropped'] if d['video_id'] != video_id]} if 'dropped' in a else a
                       for a in run.answers]


# ---- reading ----

def _digest(value, length):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode('utf-8')).hexdigest()[:length]


def version_of(suggestion):
    """What a judgement names to say what the admin saw. It changes with everything that is judged,
    the text of the entry to change or remove included. The last 8 characters change only when
    somebody judges or the agent brings the suggestion back: that is all an undo depends on
    (`same_judgement`)."""
    seen = [suggestion.state, suggestion.parts, suggestion.old, suggestion.reason, suggestion.differs,
            sorted([c.video_id, c.citations, c.new] for c in suggestion.clips),
            [[w.json(), w.new] for w in suggestion.words]]
    if suggestion.state != ACCEPTED:
        entry = service.get_entry(suggestion.entry_id)
        seen += [service.parts_of(entry) if entry else None, service.get_entry(suggestion.same_as_id) is not None]
    last = last_judgement(suggestion)
    return _digest(seen, 12) + _digest([last.verdict, iso(last.at)] if last else None, 8)


def same_judgement(suggestion, version):
    return isinstance(version, str) and version[-8:] == version_of(suggestion)[-8:]


def _mention(user):
    return user.mention_json() if user else None


def kind_and_name(thing):
    """{kind, name} of an entry, or of what a suggestion proposes; None each when its entry is gone."""
    parts = thing.parts if isinstance(thing, LoreSuggestion) else {'kind': thing.kind, 'name': thing.name}
    entry = service.get_entry(thing.entry_id, deleted=True) if isinstance(thing, LoreSuggestion) else None
    return {k: parts.get(k) or (getattr(entry, k) if entry else None) for k in ('kind', 'name')}


def _entry_ref(entry_id):
    entry = service.get_entry(entry_id, deleted=True)
    return entry and {'id': entry.id, 'kind': entry.kind, 'name': entry.name, 'deleted': entry.deleted is not None}


def _other(other_id, why):
    """An entry or suggestion the agent says this one is not."""
    entry = service.get_entry(other_id, deleted=True)
    other = entry or get(other_id)
    return {'of': 'entry' if entry else 'suggestion', 'id': other_id,
            **(kind_and_name(other) if other else {'kind': None, 'name': None}), 'why': why}


def _clip_json(clip, video):
    return {**service.clip_info(clip.video_id, video, admin=True), 'citations': clip.citations, 'new': clip.new,
            'struck': clip.struck}


def suggestions_json(suggestions):
    """The suggestions as admins and their agents read them."""
    ids = {c.video_id for s in suggestions for c in s.clips}
    videos = {v.video_id: v for v in Video.query.filter(Video.video_id.in_(ids)).options(joinedload(Video.info))}
    return [_suggestion_json(s, videos) for s in suggestions]


def _suggestion_json(s, videos):
    judged = last_judgement(s) if s.state != WAITING else None
    dismissal = came_back_from(s)
    entry = service.get_entry(s.entry_id) if s.type == CHANGE and s.state != ACCEPTED else None
    clips = sorted((_clip_json(c, videos.get(c.video_id)) for c in s.clips),
                   key=lambda c: (c['recorded_at'] or c['uploaded_at'] or '', c['video_id']))
    now = service.parts_of(entry) if entry else {}
    return {
        'id': s.id, 'version': version_of(s), 'type': s.type, 'state': s.state,
        'entry': _entry_ref(s.entry_id) if s.type != NEW or s.state == ACCEPTED else None,
        'same_as': _entry_ref(s.same_as_id),
        'parts': s.parts,
        'old': (judged.entry_before or {}) if s.state == ACCEPTED else s.old,
        'now': {p: now[p] for p in s.parts if p in now},
        'choose': parts_to_choose(s, entry) if entry else [],
        'reason': s.reason,
        'differs_from': [_other(i, why) for i, why in s.differs.items()],
        'clips': clips, 'nights': len({c['night'] for c in clips} - {None}),
        'words': [{**w.json(), 'new': w.new} for w in s.words],
        'sent_at': iso(s.sent_at),
        'came_back': {'dismissed_at': iso(dismissal.at), 'dismissed_by': _mention(dismissal.by)} if dismissal else None,
        'judged': {'at': iso(judged.at), 'by': _mention(judged.by), 'edited': judged.edited} if judged else None,
    }


def persons_json():
    """The Persons that `person_ids` name."""
    return [{'id': p.id, 'name': p.name} for p in service.by_name(Person.query.all())]


def read_all():
    """{persons, suggestions, deleted_entries}: every suggestion that is there, and the entries
    deleted by hand, which count as "never"."""
    entries = service.all_entries()  # held, so that each is read once  # noqa: F841
    return {'persons': persons_json(), 'suggestions': suggestions_json(all_suggestions()),
            'deleted_entries': service.entries_json(service.all_entries(deleted=HAND), admin=True)}
