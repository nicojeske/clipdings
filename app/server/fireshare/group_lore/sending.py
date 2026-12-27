"""One send of a lore agent: its items checked and stored, each on its own.

An item is refused with a `Refused` before it has staged anything, so the others don't notice.
"""
import hashlib
import json
from datetime import datetime

from .. import db
from ..clock import as_utc, utcnow
from . import service, suggestions
from .evidence import Library, nights_of
from .models import (ACCEPTED, CHANGE, GAG, HAND, NEVER, NEW, NOT_YET, ORIGINS, REMOVAL, SOURCES, SPEECH, SUMMARY,
                     WAITING, LoreEntry, LoreRun, LoreSuggestion, LoreSuggestionClip, LoreSuggestionWords)
from .suggestions import Refused, as_set

GAG_NIGHTS = 3
MAX_ITEMS = 500
MAX_RUN = 64


def _form(message):
    return Refused('form', message)


def _text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise _form(f'{name} must be a text.')
    return value.strip()


def _list(value, name):
    if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
        raise _form(f'{name} must be a list of objects.')
    return value


def _only(raw, allowed, what):
    unknown = sorted(set(raw) - set(allowed))
    if unknown:
        raise _form(f"Not a part of {what}: {', '.join(unknown)}.")


class Evidence:
    """The Clips and human's words of one item that hold; `dropped` names what doesn't."""

    def __init__(self, item, library, gag=False, removed=()):
        """`gag`: only speech and titles show it. `removed`: Clips an admin removed from it."""
        self.library, self.gag, self.removed = library, gag, removed
        self.clips, self.words, self.dropped = {}, [], []
        for raw in _list(item.get('clips', []), 'clips'):
            self._clip(raw)
        for raw in _list(item.get('words', []), 'words'):
            self._words(raw)

    def _clip(self, raw):
        _only(raw, ('video_id', 'citations'), 'a cited clip')
        video_id = _text(raw.get('video_id'), 'video_id')
        citations = _list(raw.get('citations'), 'citations')
        if not citations:
            raise _form('A cited clip needs a citation.')
        why = self._no_evidence(video_id)
        for citation in citations:
            _only(citation, ('quote', 'source', 'time'), 'a citation')
            quote, source, time = _text(citation.get('quote'), 'quote'), citation.get('source'), citation.get('time')
            if source not in SOURCES:
                raise _form(f"source must be one of {', '.join(SOURCES)}.")
            if time is not None and (type(time) not in (int, float) or not 0 <= time < float('inf')):
                raise _form('time must be a second of the clip, or null.')
            found = None
            reason = why or ('summary' if self.gag and source == SUMMARY else None)
            if reason is None:
                found = self.library.find(video_id, source, quote, time)
                reason = None if found else 'not_in_clip'
            if found is None:
                self.dropped.append({'video_id': video_id, 'quote': quote, 'source': source, 'why': reason})
            elif found not in self.clips.setdefault(video_id, []):
                self.clips[video_id].append(found)

    def must_hold(self):
        if not self.clips and not self.words:
            raise Refused('no_evidence', "Nothing it cites holds: it needs a quote that is in its clip, or a human's "
                                         'words.', dropped=self.dropped)

    def must_show_nights(self, video_ids, words):
        """A suggested gag rests on Clips of three Gaming nights, or on a human's words."""
        nights = len(nights_of(video_ids))
        if nights < GAG_NIGHTS and not words:
            raise Refused('nights', f'A gag needs clips from {GAG_NIGHTS} Gaming nights by speech or title, or a '
                                    f"human's words that call it one. These are from {nights}.",
                          nights=nights, dropped=self.dropped)

    def _no_evidence(self, video_id):
        if self.library.video(video_id) is None:
            return 'unknown_clip'
        if video_id in self.library.compilations:
            return 'compilation'
        return 'removed' if video_id in self.removed else None

    def _words(self, raw):
        _only(raw, ('text', 'origin', 'compilation', 'written_at', 'video_id'), "a human's words")
        words = {'text': _text(raw.get('text'), 'text'), 'origin': raw.get('origin'), 'compilation': None,
                 'written_at': None, 'video_id': None}
        if words['origin'] not in ORIGINS:
            raise _form(f"origin must be one of {', '.join(ORIGINS)}.")
        if raw.get('compilation') is not None:
            words['compilation'] = _text(raw['compilation'], 'compilation')[:200]
        if raw.get('written_at') is not None:
            words['written_at'] = _moment(raw['written_at'])
        if raw.get('video_id') is not None:
            video_id = _text(raw['video_id'], 'video_id')
            why = self._no_evidence(video_id)
            if why:  # the words hold without the link
                self.dropped.append({'video_id': video_id, 'quote': None, 'source': None, 'why': why})
            else:
                words['video_id'] = video_id
        self.words.append(words)


def _moment(value):
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        moment = None
    if moment is None or moment.tzinfo is None:
        raise _form('written_at must be an ISO time with a UTC offset.')
    return as_utc(moment).replace(tzinfo=None)


class Send:
    """The items of one run, checked and staged in the order they came."""

    def __init__(self, items):
        self.library = Library()
        # Only this send changes them from here on, and it changes these very objects.
        self.entries = [(e, 'entry') for e in service.all_entries()] \
            + [(e, NEVER) for e in service.all_entries(deleted=HAND)]
        self.suggestions = [s for s in suggestions.all_suggestions() if s.state != ACCEPTED]
        self.refs = {i['ref']: None for i in items if isinstance(i.get('ref'), str)}  # -> the suggestion it became
        self.sent = set()  # ids of the suggestions that are new in this send
        self.named_ahead = {}  # {ref: {id of an earlier item that names it: why they differ}}

    def take(self, item):
        """The answer to one item: {ok: True, type, suggestion_id, dropped, ...}, or why it is refused."""
        ref = {'ref': item['ref']} if 'ref' in item else {}
        return {**self._take({k: v for k, v in item.items() if k != 'ref'}, item.get('ref')), **ref}

    def _take(self, item, ref):
        try:
            if ref is not None and (not isinstance(ref, str) or self.refs.get(ref)):
                raise _form('ref must be a text that no other item of the send has.')
            handlers = {NEW: self._new, CHANGE: self._change, REMOVAL: self._removal}
            handler = handlers.get(item['type']) if isinstance(item.get('type'), str) else None
            if handler is None:
                raise _form(f"type must be one of {', '.join(handlers)}.")
            return {'ok': True, 'type': item['type'], **handler(item, ref)}
        except service.LoreError as e:
            return _form(str(e)).json()
        except Refused as e:
            return e.json()

    def _new(self, item, ref):
        _only(item, ('type', 'parts', 'reason', 'clips', 'words', 'differs_from'), 'a new suggestion')
        parts = service.parse_parts(_parts(item))
        reason = _text(item.get('reason'), 'reason')
        evidence = Evidence(item, self.library, parts['kind'] == GAG)
        evidence.must_hold()
        if parts['kind'] == GAG:
            evidence.must_show_nights(set(evidence.clips), evidence.words)
        differs, ahead = self._differs(item, ref)
        self._must_differ(parts['spellings'], set(evidence.clips), differs, evidence)
        suggestion = LoreSuggestion(type=NEW, parts=parts, old={}, reason=reason, differs=differs, sent_at=utcnow())
        return self._add(suggestion, evidence, ref, ahead)

    def _change(self, item, ref):
        _only(item, ('type', 'entry_id', 'entry_version', 'parts', 'reason', 'clips', 'words', 'differs_from'), 'a change')
        entry = self._entry_to_judge(item)
        now = service.parts_of(entry)
        parts, whole = changed_parts(_parts(item), now)
        self._must_be_another(entry, CHANGE, parts)
        reason = _text(item.get('reason'), 'reason')
        evidence = Evidence(item, self.library, whole['kind'] == GAG, _removed_from(entry))
        evidence.must_hold()
        differs, ahead = self._differs(item, ref)
        suggestion = LoreSuggestion(type=CHANGE, entry_id=entry.id, parts=parts, old={p: now[p] for p in parts},
                                    reason=reason, differs=differs, sent_at=utcnow())
        self._must_differ(_spellings_of(suggestion, False), set(evidence.clips), {*differs, entry.id}, evidence)
        return self._add(suggestion, evidence, ref, ahead)

    def _removal(self, item, ref):
        _only(item, ('type', 'entry_id', 'entry_version', 'reason', 'same_as', 'clips', 'words'), 'a removal')
        entry = self._entry_to_judge(item)
        self._must_be_another(entry, REMOVAL, {})
        reason, same_as = _text(item.get('reason'), 'reason'), item.get('same_as')
        if same_as is not None:
            if same_as == entry.id:
                raise _form('same_as must be another entry than the one to remove.')
            if not isinstance(same_as, str) or service.get_entry(same_as) is None:
                raise Refused('unknown', 'same_as must be the id of the entry that says the same.')
        evidence = Evidence(item, self.library)
        if same_as is None:
            evidence.must_hold()
        return self._add(LoreSuggestion(type=REMOVAL, entry_id=entry.id, same_as_id=same_as, parts={}, old={},
                                        reason=reason, differs={}, sent_at=utcnow()), evidence, ref, {})

    def _entry(self, item):
        """The entry an item is about; Refused when it is gone."""
        entry = service.get_entry(_text(item.get('entry_id'), 'entry_id'), deleted=True)
        if entry is None:
            raise Refused('unknown', 'There is no such entry.')
        if entry.deleted == HAND:
            raise Refused(NEVER, 'An admin deleted this entry, which counts as "never".')
        if entry.deleted:
            raise Refused('gone', 'This entry was removed by accepting a suggestion.')
        return entry

    def _entry_to_judge(self, item):
        """The entry to change or remove, as the sender read it and with no suggestion waiting."""
        entry = self._entry(item)
        waiting = suggestions.waiting_on(entry.id)
        if waiting:
            raise Refused(WAITING, 'A suggestion waits for this entry already, and an entry has one at most. Extend it '
                                   'if yours belongs to it.', suggestion_id=waiting.id)
        if not isinstance(item.get('entry_version'), str):
            raise _form('entry_version must be the version of the entry that was read.')
        if item['entry_version'] != service.version_of(entry):
            raise Refused('outdated', 'The entry was edited since it was read.')
        return entry

    def _must_be_another(self, entry, kind, parts):
        """Refuse the very change that was dismissed before, or a second removal of an entry."""
        for s in self.suggestions:
            if s.entry_id == entry.id and s.type == kind and s.state in (NOT_YET, NEVER) and _same_parts(s.parts, parts):
                raise Refused(s.state, 'This was dismissed as "never".' if s.state == NEVER else
                              'This was dismissed as "not yet". Return that suggestion once there is new evidence.',
                              suggestion_id=s.id)

    def _add(self, suggestion, evidence, ref, ahead):
        db.session.add(suggestion)
        self._cite(suggestion, evidence)
        db.session.flush()
        self.suggestions.append(suggestion)
        self.sent.add(suggestion.id)
        self._taken(suggestion, ref, ahead)
        return {'suggestion_id': suggestion.id, 'dropped': evidence.dropped}

    # ---- overlaps ----

    def _differs(self, item, ref=None):
        """`differs_from` of an item as ({id: why}, {ref of another item: why})."""
        raw = item.get('differs_from', {})
        if not isinstance(raw, dict) or not all(isinstance(why, str) and why.strip() for why in raw.values()):
            raise _form('differs_from must give, for the id of each entry or suggestion, why it is another one.')
        differs, ahead = dict(self.named_ahead.get(ref, {})), {}
        for other, why in raw.items():
            if other in self.refs:
                if self.refs[other]:
                    differs[self.refs[other]] = why.strip()
                else:
                    ahead[other] = why.strip()
            elif service.get_entry(other, deleted=True) or suggestions.get(other):
                differs[other] = why.strip()
            else:
                raise _form(f'differs_from names {other}, which is no entry, suggestion or ref of this send.')
        return differs, ahead

    def _taken(self, suggestion, ref, ahead):
        """Let the items to come name this one, and be named by it."""
        if ref is not None:
            self.refs[ref] = suggestion.id
        for other, why in ahead.items():
            self.named_ahead.setdefault(other, {})[suggestion.id] = why

    def _must_differ(self, spellings, video_ids, named, evidence, own=None):
        """Refuse an item that shares a spelling, or half of its clips, with an entry or suggestion
        it neither names nor belongs to. `own`: the suggestion it extends."""
        ours = {s.casefold(): s for s in spellings}
        overlaps = []
        for other, state in [*self.entries, *((s, s.state) for s in self.suggestions if s.type != REMOVAL)]:
            is_entry = isinstance(other, LoreEntry)
            if self._is_named(other, is_entry, named, own):
                continue
            shared = [ours[s.casefold()] for s in _spellings_of(other, is_entry) if s.casefold() in ours]
            clips = video_ids & {c.video_id for c in ([c for c, _ in service.listed_clips(other)] if is_entry
                                                      else other.clips)}
            if shared or (clips and 2 * len(clips) >= len(video_ids)):
                overlaps.append(self._overlap(other, is_entry, state, shared, clips))
        if overlaps:
            names = ', '.join(f'"{o["name"]}"' for o in overlaps)
            raise Refused('overlap', f'It shares a spelling or half of its clips with {names}. Is it the same? Then '
                                     'extend or change that one. If not, say in differs_from why.',
                          overlaps=overlaps, dropped=evidence.dropped)

    def _is_named(self, other, is_entry, named, own):
        if is_entry:
            # A suggestion named earlier may have become this entry since.
            return other.id in named or any(s and s.type == NEW and s.entry_id == other.id
                                            for s in map(suggestions.get, named))
        if other.id in named or other is own:
            return True
        return own is not None and own.id in other.differs

    def _overlap(self, other, is_entry, state, spellings, clips):
        found = {'of': 'entry' if is_entry else 'suggestion', 'id': other.id, **suggestions.kind_and_name(other),
                 'state': state, 'spellings': spellings, 'clips': sorted(clips)}
        if other.id in self.sent:
            found['ref'] = next((r for r, i in self.refs.items() if i == other.id), None)
        return found

    def _cite(self, suggestion, evidence):
        for video_id, citations in evidence.clips.items():
            suggestion.clips.append(LoreSuggestionClip(video_id=video_id, citations=_in_order(citations)))
        for words in evidence.words:
            suggestion.words.append(LoreSuggestionWords(**words))


def _parts(item):
    if not isinstance(item.get('parts'), dict) or not item['parts']:
        raise _form('parts must be an object with the parts of an entry.')
    return item['parts']


def changed_parts(raw, now):
    """(the parts in `raw` that change an entry which is `now`, all parts it would have then)."""
    whole = service.parse_parts(raw, now)
    parts = {p: whole[p] for p in raw if as_set(whole[p]) != as_set(now[p])}
    if not parts:
        raise Refused('no_change', 'The entry says all of this already.')
    return parts, whole


def _same_parts(one, other):
    return {p: as_set(v) for p, v in one.items()} == {p: as_set(v) for p, v in other.items()}


def _removed_from(entry):
    """The Clips that must not come back to this entry, because an admin removed them from the gag."""
    return {r.video_id for r in entry.removed_clips}


def _spellings_of(other, is_entry):
    """The spellings of an entry or a new suggestion, or those a change adds."""
    if is_entry:
        return other.spellings
    before = {s.casefold() for s in other.old.get('spellings', ())}
    return [s for s in other.parts.get('spellings', ()) if s.casefold() not in before]


def _in_order(citations):
    """Speech by time, then titles, then summaries."""
    return sorted(citations, key=lambda c: ((SPEECH, 'title', SUMMARY).index(c['source']), c['time'] or 0))


def _without(ids, answer):
    """An answer of a trial: a suggestion that only the trial made has no id."""
    out = {k: None if isinstance(v, str) and v in ids else v for k, v in answer.items()}
    if 'overlaps' in out:
        out['overlaps'] = [_without(ids, o) for o in out['overlaps']]
    return out


def run(raw):
    """Check and stage the items of a send -> {run, trial, repeated, items: [answer]}. A trial
    stages nothing, and a run that was stored before is only answered again. `Refused` when that
    was another send under the same number, ValueError for a body that is no send."""
    if unknown := sorted(set(raw) - {'items', 'run', 'trial'}):
        raise ValueError(f"Not a part of a send: {', '.join(unknown)}.")
    items, number, trial = raw.get('items'), raw.get('run'), raw.get('trial', False)
    if type(trial) is not bool:
        raise ValueError('trial must be true or false.')
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items) or len(items) > MAX_ITEMS:
        raise ValueError(f'items must be a list of at most {MAX_ITEMS} objects.')
    if not trial and not (isinstance(number, str) and 0 < len(number) <= MAX_RUN):
        raise ValueError(f'run must be a text of at most {MAX_RUN} characters that names this send.')
    digest = hashlib.sha256(json.dumps(items, sort_keys=True).encode('utf-8')).hexdigest()
    before = None if trial else db.session.get(LoreRun, number)
    if before is not None:
        if before.digest != digest:
            raise Refused('run_used', f'Run {number} was sent before with other items.')
        return {'run': number, 'trial': False, 'repeated': True, 'items': before.answers}
    send = Send(items)
    answers = [send.take(item) for item in items]
    if trial:
        db.session.rollback()
        answers = [_without(send.sent, a) for a in answers]
    else:
        db.session.add(LoreRun(id=number, digest=digest, answers=answers))
    return {'run': number, 'trial': trial, 'repeated': False, 'items': answers}
