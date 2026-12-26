"""Lore Entries: their form, every write to them, and what readers get.

All functions need an app context. Writes are staged; the caller commits.
"""
import hashlib
import json

from sqlalchemy.orm import selectinload

from .. import db
from ..clock import iso, utcnow
from ..persons import Person
from .models import GAG, HAND, KINDS, WORD, LoreEntry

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

def _write(entry, parts, user):
    for key in ('kind', 'name', 'explanation', 'spellings', 'misheard'):
        setattr(entry, key, parts[key])
    entry.persons = [p for p in Person.query.all() if p.id in parts['person_ids']]
    entry.changed_at, entry.changed_by_id = utcnow(), user.id


def add_entry(raw, user, began=HAND):
    """Stage a new entry with the parts in `raw`; LoreError when its form is wrong."""
    parts = parse_parts(raw)
    entry = LoreEntry(began=began)
    _write(entry, parts, user)
    db.session.add(entry)
    db.session.flush()
    return entry


def edit_entry(entry, raw, user):
    """Stage a change of the parts in `raw`, the others stay; LoreError when the form is wrong.
    A change that changes nothing leaves who changed the entry last alone."""
    parts = parse_parts(raw, parts_of(entry))
    if parts != parts_of(entry):
        _write(entry, parts, user)
        db.session.flush()


def delete_entry(entry):
    """Stage the deletion of an entry with all that hangs on it."""
    db.session.delete(entry)


# ---- reading ----

def get_entry(entry_id):
    return db.session.get(LoreEntry, entry_id)


def all_entries():
    """Every entry, by kind and name, in the order readers get them."""
    entries = LoreEntry.query.options(selectinload(LoreEntry.persons)).all()
    return sorted(entries, key=lambda e: (KINDS.index(e.kind), e.name.casefold(), e.id))


def entry_json(entry):
    """An entry as the library API gives it."""
    return {
        'id': entry.id, 'kind': entry.kind, 'name': entry.name, 'explanation': entry.explanation,
        'spellings': entry.spellings, 'misheard': entry.misheard,
        'persons': [{'id': p.id, 'name': p.name} for p in _by_name(entry.persons)],
        'clips': [], 'words': [],
        'began': entry.began,
        'last_change': {'at': iso(entry.changed_at),
                        'by': entry.changed_by.mention_json() if entry.changed_by else None},
    }


def _by_name(persons):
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
        groups.setdefault(tuple((p.name, p.id) for p in _by_name(entry.persons)), []).append(entry)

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


def library_json():
    """Group Lore as the library API gives it: {note, terms, hash, entries}."""
    entries = all_entries()
    return {**get_group_lore(entries), 'entries': [entry_json(e) for e in entries]}
