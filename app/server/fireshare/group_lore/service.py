"""Lore Entries: their form, every write to them, and what readers get.

All functions need an app context. Writes are staged; the caller commits.
"""
import hashlib
import json
from datetime import datetime

from sqlalchemy.orm import joinedload, selectinload

from .. import db
from ..clock import gaming_night, iso, utcnow
from ..models import Video
from ..persons import Person
from .models import (GAG, HAND, KINDS, SUMMARY, TITLE, UNDONE, WORD, LoreClip, LoreEntry, LoreWords, RemovedLoreClip,
                     new_id)

MAX_NAME = 200
EMPTY = {'kind': None, 'name': '', 'explanation': '', 'spellings': [], 'misheard': [], 'person_ids': []}


class LoreError(ValueError):
    """An entry or a write to it that isn't allowed; the message says why."""


# ---- the form of an entry ----

def _spellings(value, part):
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise LoreError(f'{part} must be a list of texts.')
    return list(dict.fromkeys(text for v in value if (text := ' '.join(v.split()))))


def parse_parts(raw, current=None):
    """The parts in `raw` (dict) laid over `current` (all parts, default: empty ones), tidied and
    checked together. LoreError with the reason when the result is no entry."""
    unknown = sorted(set(raw) - set(EMPTY))
    if unknown:
        raise LoreError(f"Not a part of an entry that can be written: {', '.join(unknown)}.")
    parts = {**(current or EMPTY), **raw}
    if parts['kind'] not in KINDS:
        raise LoreError(f"kind must be one of {', '.join(KINDS)}.")
    if not isinstance(parts['name'], str) or not parts['name'].strip():
        raise LoreError('An entry needs a name.')
    name = ' '.join(parts['name'].split())
    if len(name) > MAX_NAME:
        raise LoreError(f'The name is limited to {MAX_NAME} characters.')
    if not isinstance(parts['explanation'], str):
        raise LoreError('explanation must be a text.')
    explanation = parts['explanation'].strip()
    if not explanation and parts['kind'] != WORD:
        raise LoreError('An entry needs an explanation, unless it is a word.')
    spellings, misheard = (_spellings(parts[k], k) for k in ('spellings', 'misheard'))
    right = {s.casefold() for s in spellings}
    both = [m for m in misheard if m.casefold() in right]
    if both:
        raise LoreError(f"A misheard spelling can't also be a spelling: {', '.join(both)}.")
    ids = parts['person_ids']
    if not isinstance(ids, list) or not all(type(i) is int for i in ids):
        raise LoreError('person_ids must be a list of Person ids.')
    unknown = set(ids) - {p.id for p in Person.query.all()}
    if unknown:
        raise LoreError(f"Person not found: {', '.join(map(str, sorted(unknown)))}.")
    return {'kind': parts['kind'], 'name': name, 'explanation': explanation,
            'spellings': spellings, 'misheard': misheard, 'person_ids': sorted(set(ids))}


def parts_of(entry):
    """An entry's parts in the shape `parse_parts` takes and gives."""
    return {'kind': entry.kind, 'name': entry.name, 'explanation': entry.explanation,
            'spellings': list(entry.spellings), 'misheard': list(entry.misheard),
            'person_ids': sorted(p.id for p in entry.persons)}


# ---- writing ----

def write_parts(entry, parts, changed_at, changed_by_id):
    """Stage: the entry has these parts, and somebody changed it last then."""
    for key in ('kind', 'name', 'explanation', 'spellings', 'misheard'):
        setattr(entry, key, parts[key])
    entry.persons = [p for p in Person.query.all() if p.id in parts['person_ids']]
    entry.changed_at, entry.changed_by_id = changed_at, changed_by_id


def add_entry(raw, user, began=HAND, entry_id=None):
    """Stage a new entry with the parts in `raw`; LoreError when its form is wrong. `entry_id`: of
    one that was UNDONE, which is back with the Clips that were added to it or removed from it."""
    parts = parse_parts(raw)
    entry = db.session.get(LoreEntry, entry_id) if entry_id else LoreEntry(id=new_id(), began=began)
    restore_entry(entry)
    write_parts(entry, parts, utcnow(), user.id)
    db.session.add(entry)
    db.session.flush()
    return entry


def edit_entry(entry, raw, user):
    """Stage a change of the parts in `raw`, the others stay; LoreError when the form is wrong.
    A change that changes nothing leaves who changed the entry last alone."""
    parts = parse_parts(raw, parts_of(entry))
    if parts != parts_of(entry):
        write_parts(entry, parts, utcnow(), user.id)
        db.session.flush()


def delete_entry(entry, user, how=HAND):
    """Stage the deletion of an entry: by hand, by accepting a suggestion, or UNDONE. Nobody reads it any
    more, but it stays stored with all that hangs on it, for `restore_entry`."""
    entry.deleted, entry.deleted_at, entry.deleted_by_id = how, utcnow(), user.id


def restore_entry(entry):
    """Stage: a deleted entry is back as it was."""
    entry.deleted = entry.deleted_at = entry.deleted_by_id = None


# ---- clips and human's words ----

def listed_clips(entry):
    """[(LoreClip, its citations)] of the Clips the entry lists. A gag lists every Clip known to
    show it, but never by a summary; the other kinds only the Clips that proved them. What a kind
    doesn't list stays stored, so nothing is lost when an admin tries another kind."""
    if entry.kind != GAG:
        return [(c, c.citations) for c in entry.clips if c.added_at is None]
    shown = [(c, [q for q in c.citations if q['source'] != SUMMARY]) for c in entry.clips]
    return [(c, citations) for c, citations in shown if citations]


def _listed(entry, video_id):
    return next((c for c, _ in listed_clips(entry) if c.video_id == video_id), None)


def add_clip(entry, video_id, citations, later=False):
    """Stage: the entry lists the Clip with `citations` ([{quote, source, time}], checked by the
    caller; a title has no time). One it lists already gets the citations it lacks. `later`: it
    joins an accepted entry, and is marked until an admin has looked. LoreError for a Clip an
    admin removed from the entry. Returns the citations it didn't have before."""
    if any(r.video_id == video_id for r in entry.removed_clips):
        raise LoreError('An admin removed this clip from the entry.')
    clip = next((c for c in entry.clips if c.video_id == video_id), None)
    if clip is None:
        clip = LoreClip(video_id=video_id, citations=[], added_at=utcnow() if later else None, unseen=later)
        entry.clips.append(clip)
    new = [{'time': None if c['source'] == TITLE else c.get('time'), 'quote': c['quote'], 'source': c['source']}
           for c in citations]
    added = [c for c in new if c not in clip.citations]
    clip.citations = clip.citations + added
    return added


def take_citations(entry, video_id, citations):
    """Stage: the entry loses these citations of the Clip, and the Clip once it has none left."""
    for clip in [c for c in entry.clips if c.video_id == video_id]:
        clip.citations = [c for c in clip.citations if c not in citations]
        if not clip.citations:
            entry.clips.remove(clip)


def add_words(entry, words, suggestion_id=None):
    """Stage: the entry rests on a human's words ({field: value}, see `HumanWords`), unless it does
    already."""
    if not any(w.are(words) for w in entry.words):
        entry.words.append(LoreWords(**words, suggestion_id=suggestion_id))


def remove_clip(entry, video_id, user):
    """Stage: the Clip doesn't show this gag and is never added to it again. False when the gag
    doesn't list it; LoreError for another kind, whose clips are its proof."""
    if entry.kind != GAG:
        raise LoreError('Only a gag collects clips, so only from a gag can one be removed.')
    clip = _listed(entry, video_id)
    if clip is None:
        return False
    entry.clips.remove(clip)
    entry.removed_clips.append(RemovedLoreClip(video_id=video_id, removed_at=utcnow(), removed_by_id=user.id))
    return True


def mark_seen(entry, video_ids=None):
    """Stage: an admin has looked at these Clips of the entry (None: at all of them)."""
    for clip in entry.clips:
        if video_ids is None or clip.video_id in video_ids:
            clip.unseen = False


def forget_clip(video_id):
    """Stage: a deleted Clip's citations go with their quotes. Its entries stay, and so do a
    human's words about it, without the link, and that an admin removed it from a gag."""
    LoreClip.query.filter_by(video_id=video_id).delete()
    LoreWords.query.filter_by(video_id=video_id).update({'video_id': None})


# ---- reading ----

def get_entry(entry_id, deleted=False):
    """The entry with this id, or None; one that was deleted only with `deleted`, one that was
    UNDONE never."""
    entry = db.session.get(LoreEntry, entry_id) if entry_id else None
    there = entry is not None and (entry.deleted is None or deleted and entry.deleted != UNDONE)
    return entry if there else None


def version_of(entry):
    """Changes with every part of the entry, so that a sender can name what it has read."""
    return hashlib.sha256(json.dumps(parts_of(entry), sort_keys=True).encode('utf-8')).hexdigest()[:16]


def _in_order(entries):
    return sorted(entries, key=lambda e: (KINDS.index(e.kind), e.name.casefold(), e.id))


def all_entries(deleted=None):
    """Every entry, by kind and name, in the order readers get them; or, with HAND or SUGGESTION,
    those deleted that way."""
    return _in_order(LoreEntry.query.filter(LoreEntry.deleted == deleted).options(
        *(selectinload(part) for part in (LoreEntry.persons, LoreEntry.clips, LoreEntry.words,
                                          LoreEntry.removed_clips, LoreEntry.changed_by))).all())


def night_of(video):
    """The Gaming night a Clip belongs to: by its recording, else its upload; None without either."""
    when = (video.recorded_at or video.created_at) if video else None
    return gaming_night(when) if when else None


def videos_by_id(video_ids):
    """{video_id: Video} of these Clips, with their info."""
    return {v.video_id: v for v in Video.query.filter(Video.video_id.in_(video_ids)).options(joinedload(Video.info))}


def clip_info(video_id, video, admin=False):
    """A listed Clip; `admin` adds `trim` and `night`, its Gaming night."""
    info = {'video_id': video_id, **_title(video),
            'recorded_at': iso(video.recorded_at) if video else None,
            'uploaded_at': iso(video.created_at) if video else None}
    if admin:
        night = night_of(video)
        info.update(trim=_trim(video), night=night.isoformat() if night else None)
    return info


def words_json(words, videos, admin=False):
    """A human's words; `admin` adds `clip`, the Clip they are about, from `videos` (`videos_by_id`)."""
    video = videos.get(words.video_id)
    clip = {'clip': clip_info(words.video_id, video, admin=True) if video else None} if admin else {}
    return {**words.json(), **clip}


def _trim(video):
    """{start, end} in seconds of what a trimmed Clip still plays (end None: to the end), None for
    a whole one. Citations keep the times of the whole Clip."""
    info = video.info if video else None
    return {'start': info.start_time or 0, 'end': info.end_time} if info and info.has_crop else None


def _title(video):
    return {'title': video.info.title if video and video.info else None}


def entries_json(entries, admin=False):
    """The entries as the library API gives them. `admin` adds what only an admin sees: `new`,
    `trim` and `night` on each clip, `clip` on a human's words, `removed_clips`, `version` and,
    for a deleted one, `deleted`."""
    ids = {c.video_id for e in entries for c in [*e.clips, *([*e.removed_clips, *e.words] if admin else [])]}
    videos = videos_by_id(ids)

    def when(pair):
        video = videos.get(pair[0].video_id)
        return (video.recorded_at or video.created_at or datetime.min, video.id) if video else (datetime.min, 0)

    out = []
    for e in entries:
        clips = []
        for clip, citations in sorted(listed_clips(e), key=when):
            clips.append({**clip_info(clip.video_id, videos.get(clip.video_id), admin), 'added_at': iso(clip.added_at),
                          'citations': citations})
            if admin:
                clips[-1]['new'] = clip.unseen
        entry = {
            'id': e.id, 'kind': e.kind, 'name': e.name, 'explanation': e.explanation,
            'spellings': e.spellings, 'misheard': e.misheard,
            'persons': [{'id': p.id, 'name': p.name} for p in by_name(e.persons)],
            'clips': clips,
            'words': [words_json(w, videos, admin) for w in e.words],
            'began': e.began,
            'last_change': {'at': iso(e.changed_at), 'by': e.changed_by.mention_json() if e.changed_by else None},
        }
        if admin:
            entry['removed_clips'] = [
                {'video_id': r.video_id, **_title(videos.get(r.video_id)), 'removed_at': iso(r.removed_at),
                 'removed_by': r.removed_by.mention_json() if r.removed_by else None} for r in e.removed_clips]
            entry['version'] = version_of(e)
            if e.deleted:
                entry['deleted'] = {'at': iso(e.deleted_at),
                                    'by': e.deleted_by.mention_json() if e.deleted_by else None}
        out.append(entry)
    return out


def entries_of_clip(video_id):
    """The entries that list the Clip, by kind and name."""
    entries = LoreEntry.query.join(LoreClip).filter(LoreClip.video_id == video_id,
                                                    LoreEntry.deleted.is_(None)).all()
    return [e for e in _in_order(entries) if _listed(e, video_id)]


def context_section(video):
    """Clip Context `lore`: the entries that list the Clip, without their explanations. `times`
    are the seconds of its quotes; empty when only the title shows the entry."""
    out = []
    for e in entries_of_clip(video.video_id):
        [citations] = [q for clip, q in listed_clips(e) if clip.video_id == video.video_id]
        out.append({'id': e.id, 'kind': e.kind, 'name': e.name,
                    'times': sorted({c['time'] for c in citations if c['time'] is not None})})
    return out


def by_name(persons):
    return sorted(persons, key=lambda p: (p.name.casefold(), p.id))


# ---- what is generated from the entries ----

HEADINGS = {'person': 'Names', 'fact': 'Facts', 'gag': 'Gags', 'word': 'Words'}


def _quoted(texts):
    return ', '.join(f'"{t}"' for t in texts)


def _note_line(entry):
    # Further lines of an explanation are indented, so that they stay part of the list item.
    text = ': ' + entry.explanation.replace('\n', '\n  ') if entry.explanation else ''
    spelled = [f'{label}: {_quoted(texts)}' for label, texts in
               (('spellings', entry.spellings), ('often misheard as', entry.misheard)) if texts]
    return f"- **{entry.name}**{text}" + (f" ({'; '.join(spelled)})" if spelled else '')


def _note(entries):
    """The note as Markdown: one group per Person, then one per set of several Persons, then the
    entries without a Person. Every entry stands once."""
    groups = {}
    for entry in entries:
        groups.setdefault(tuple((p.name, p.id) for p in by_name(entry.persons)), []).append(entry)

    def place(persons):
        return (not persons, len(persons) > 1, [(name.casefold(), i) for name, i in persons])

    parts = []
    for persons in sorted(groups, key=place):
        parts.append('## ' + (', '.join(name for name, _ in persons) or 'The group and others'))
        for kind in KINDS:
            lines = [_note_line(e) for e in groups[persons] if e.kind == kind]
            if lines:
                parts.append('\n'.join([f'{HEADINGS[kind]}:', *lines]))
    return '\n\n'.join(parts) + '\n' if parts else ''


def _terms(entries):
    """The Lore Terms. Never a gag's spellings: speech recognition would be told to expect them,
    and so the gag could prove itself."""
    return list(dict.fromkeys(s for e in entries if e.kind != GAG for s in e.spellings))


def get_group_lore(entries=None):
    """What readers get of `entries` (default: all): {'note', 'terms' (list), 'hash'}; empty
    values when there is no entry. The hash covers note and terms only."""
    entries = all_entries() if entries is None else entries
    if not entries:
        return {'note': '', 'terms': [], 'hash': ''}
    note, terms = _note(entries), _terms(entries)
    payload = json.dumps({'note': note, 'terms': terms}, sort_keys=True, ensure_ascii=False)
    return {'note': note, 'terms': terms, 'hash': hashlib.sha256(payload.encode('utf-8')).hexdigest()}


def lore_json(admin=False):
    """Group Lore as the library API gives it: {note, terms, hash, entries}; `admin` as in
    `entries_json`."""
    entries = all_entries()
    return {**get_group_lore(entries), 'entries': entries_json(entries, admin)}
