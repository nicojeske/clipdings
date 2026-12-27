"""One send of a lore agent: its items checked and stored, each on its own.

An item is refused with a `Refused` before it has staged anything, so the others don't notice.
"""
import hashlib
import json
from datetime import datetime

from .. import db
from ..clock import as_utc, utcnow
from . import service, suggestions
from .evidence import Library, nights_of, reviewed_at
from .models import (ACCEPTED, CHANGE, CLIPS, EXTEND, GAG, HAND, NEVER, NEW, NOT_YET, ORIGINS, REMOVAL, RETURN, SOURCES,
                     SUMMARY, WAITING, HumanWords, LoreEntry, LoreRun, LoreSuggestion, LoreSuggestionClip,
                     LoreSuggestionWords)
from .suggestions import Refused, as_set

ENTRY = 'entry'  # the state of an overlap that is one
TO_DO_WITH = {ENTRY: 'change {}', WAITING: 'extend {}', NOT_YET: 'return {} once there is new evidence',
              NEVER: 'drop it, like {}'}  # when an item says the same as something in that state
GAG_NIGHTS = 3
MAX_ITEMS = 500
MAX_RUN = 64


def _form(message):
    return Refused('form', message)


def _text(value, name):
    if value is None or isinstance(value, str) and not value.strip():
        raise _form(f'{name} is required.')
    if not isinstance(value, str):
        raise _form(f'{name} must be a text.')
    return value.strip()


def _names(overlaps):
    return ', '.join(f'"{o["name"]}"' for o in overlaps)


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

    def later_than(self, moment):
        """(the Clips reviewed or skipped after `moment`, the words written after it)."""
        clips = {v for v in self.clips if (at := reviewed_at(v)) is not None and at > moment}
        return clips, [w for w in self.words if w['written_at'] is not None and w['written_at'] > moment]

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
        _only(raw, HumanWords.FIELDS, "a human's words")
        words = {**dict.fromkeys(HumanWords.FIELDS), 'text': _text(raw.get('text'), 'text'),
                 'origin': raw.get('origin')}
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
        if moment.tzinfo is not None:
            return as_utc(moment).replace(tzinfo=None)
    except (TypeError, ValueError, OverflowError):
        pass
    raise _form('written_at must be an ISO time with a UTC offset.')


class Send:
    """The items of one run, checked and staged in the order they came."""

    def __init__(self, items, user):
        self.library, self.user = Library(), user
        # Only this send changes them from here on, and it changes these very objects.
        self.entries = [(e, ENTRY) for e in service.all_entries()] \
            + [(e, NEVER) for e in service.all_entries(deleted=HAND)]
        self.suggestions = suggestions.all_suggestions()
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
            handlers = {NEW: self._new, CHANGE: self._change, REMOVAL: self._removal, EXTEND: self._extend,
                        RETURN: self._return, CLIPS: self._clips}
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
        self._must_be_another(NEW, None, lambda s: _same_parts(s.parts, parts))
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
        _only(item, ('type', 'entry_id', 'entry_version', 'parts', 'reason', 'clips', 'words', 'differs_from'),
              'a change')
        entry = self._entry_to_judge(item)
        now = service.parts_of(entry)
        parts, whole = _changed_parts(_parts(item), now)
        self._must_be_another(CHANGE, entry.id, lambda s: _same_parts(s.parts, parts))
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
        reason, same_as = _text(item.get('reason'), 'reason'), item.get('same_as')
        if same_as is not None:
            if same_as == entry.id:
                raise _form('same_as must be another entry than the one to remove.')
            if not isinstance(same_as, str) or service.get_entry(same_as) is None:
                raise Refused('unknown', 'same_as must be the id of the entry that says the same.')
        evidence = Evidence(item, self.library)
        if same_as is None:
            evidence.must_hold()
        self._must_be_another(REMOVAL, entry.id, lambda s: _same_ground(s, same_as))
        return self._add(LoreSuggestion(type=REMOVAL, entry_id=entry.id, same_as_id=same_as, parts={}, old={},
                                        reason=reason, differs={}, sent_at=utcnow()), evidence, ref, {})

    def _extend(self, item, ref):
        return self._more(item, ref, WAITING)

    def _return(self, item, ref):
        return self._more(item, ref, NOT_YET)

    def _more(self, item, ref, state):
        """More for a suggestion in `state`: a waiting one is extended, a "not yet" waits again."""
        _only(item, ('type', 'suggestion_id', 'version', 'parts', 'reason', 'clips', 'words', 'differs_from'),
              'more for a suggestion')
        s, entry = self._suggestion_as_read(item, state)
        parts, old, kind = self._better_parts(s, entry, item)
        reason = _text(item.get('reason', s.reason), 'reason')
        evidence = Evidence(item, self.library, kind == GAG, _removed_from(entry) if entry else ())
        cited = {c.video_id: c.citations for c in s.clips}
        more = any(c not in cited.get(v, ()) for v, cs in evidence.clips.items() for c in cs) \
            or any(not _said_already(s, w) for w in evidence.words)
        dismissal = suggestions.last_judgement(s) if state == NOT_YET else suggestions.came_back_from(s)
        later = evidence.later_than(dismissal.at) if dismissal else (set(), [])
        if state == NOT_YET and not any(later):
            raise Refused('no_new_evidence', 'A "not yet" returns only with a clip that was reviewed or skipped after '
                                             'the dismissal, or with words written after it.', dropped=evidence.dropped)
        if state == WAITING and not more and (parts, reason) == (s.parts, s.reason):
            raise Refused('no_change', 'This adds nothing to the suggestion.', dropped=evidence.dropped)
        self._must_not_become(s, parts)
        shown_in = {v for v, cs in cited.items() if any(c['source'] != SUMMARY for c in cs)} | set(evidence.clips)
        if s.type == NEW and kind == GAG:
            evidence.must_show_nights(shown_in, [*s.words, *evidence.words])
        differs, ahead = self._differs(item, ref)
        differs = {**s.differs, **differs}
        if s.type != REMOVAL:
            self._must_differ(_added(parts, old), {*cited, *evidence.clips}, {*differs, s.entry_id}, evidence, own=s)

        s.parts, s.old, s.reason, s.differs = parts, old, reason, differs
        if state == NOT_YET:
            for cited_before in (*s.clips, *s.words):
                cited_before.new = False
            suggestions.record_judgement(s, RETURN, self.user)
        self._cite(s, evidence, *later)
        db.session.flush()
        self._taken(s, ref, ahead)
        return {'suggestion_id': s.id, 'dropped': evidence.dropped}

    def _suggestion_as_read(self, item, state):
        """(the suggestion an item adds to, the entry it changes or removes or None); Refused when
        it isn't in `state` any more, or not as the sender read it."""
        s = suggestions.get(item.get('suggestion_id'))
        if s is None:
            raise Refused('unknown', 'There is no such suggestion.')
        entry = self._entry({'entry_id': s.entry_id}) if s.type != NEW and s.state != ACCEPTED else None
        gone = suggestions.why_gone(s)
        if gone:
            raise Refused('gone', gone)
        if s.state != state:
            raise Refused(s.state, {
                WAITING: 'It waits still: extend it.',
                NOT_YET: 'It was dismissed as "not yet": return it once there is new evidence.',
                NEVER: 'It was dismissed as "never" and stays away.',
                ACCEPTED: 'It was accepted: suggest a change of its entry, or add clips to its gag.'}[s.state])
        if not isinstance(item.get('version'), str):
            raise _form('version must be the version of the suggestion that was read.')
        if item['version'] != suggestions.version_of(s):
            raise Refused('outdated', 'The suggestion or its entry changed since it was read.')
        waiting = suggestions.waiting_on(entry.id) if entry else None
        if waiting not in (None, s):
            raise Refused(WAITING, 'Another suggestion waits for this entry, and an entry has one at most.',
                          suggestion_id=waiting.id)
        return s, entry

    def _better_parts(self, s, entry, item):
        """(parts, old, the kind the entry would have) of a suggestion with the parts of an item."""
        if s.type == REMOVAL:
            if 'parts' in item:
                raise _form('A removal has no parts.')
            return s.parts, s.old, None
        raw = _parts(item) if 'parts' in item else {}
        if s.type == NEW:
            parts = service.parse_parts(raw, s.parts)
            return parts, s.old, parts['kind']
        now = service.parts_of(entry)
        parts, whole = _changed_parts({**s.parts, **raw}, now)
        # New text was written on what the entry says now. The text of before may still stand
        # against a hand edit, and then the admin has to choose.
        old = {p: now[p] if p not in s.parts or as_set(v) != as_set(s.parts[p]) else s.old[p] for p, v in parts.items()}
        return parts, old, whole['kind']

    def _clips(self, item, ref):
        """Clips that show an accepted gag join it at once, without an OK."""
        _only(item, ('type', 'entry_id', 'clips'), 'clips for a gag')
        if suggestions.get(item.get('entry_id')):
            raise Refused('unknown', 'This is a suggestion, not an entry: extend or return it with the clips.')
        entry = self._entry(item)
        if entry.kind != GAG:
            raise Refused('no_gag', 'Only a gag collects clips. Suggest a change of this entry.')
        evidence = Evidence(item, self.library, True, _removed_from(entry))
        evidence.must_hold()
        listed = {c.video_id for c, _ in service.listed_clips(entry)}
        if not [v for v, citations in evidence.clips.items() if service.add_clip(entry, v, citations, later=True)]:
            raise Refused('no_change', 'The gag lists these clips already.', dropped=evidence.dropped)
        db.session.flush()
        return {'entry_id': entry.id, 'added': sorted(set(evidence.clips) - listed), 'dropped': evidence.dropped}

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

    def _must_be_another(self, type, entry_id, same, own=None, but=None):
        """Refuse what was dismissed before: a suggestion of the same type, for the same entry, of
        which `same(suggestion)` is true. For a new entry also one that waits or was accepted. `own`:
        the one an item adds to; `but`: a state in which another one is no reason."""
        repeats = [s for s in self.suggestions if s is not own and s.type == type and entry_id in (None, s.entry_id)
                   and same(s)]
        for state in (NEVER, NOT_YET, *((WAITING, ACCEPTED) if type == NEW else ())):
            for s in repeats:
                if s.state == state != but:
                    _refuse_repeat(s)

    def _must_not_become(self, s, parts):
        """Refuse more for a suggestion that makes it repeat another one. One that returns must not
        do so even with the parts it had, except of another "not yet": one of the two may return."""
        changed = not _same_parts(parts, s.parts)
        if changed or s.state == NOT_YET:
            def same(other):
                return _same_ground(other, s.same_as_id) if s.type == REMOVAL else _same_parts(other.parts, parts)
            self._must_be_another(s.type, s.entry_id if s.type != NEW else None, same, s, None if changed else NOT_YET)

    def _add(self, suggestion, evidence, ref, ahead):
        db.session.add(suggestion)
        self._cite(suggestion, evidence)
        db.session.flush()
        suggestions.enter(suggestion, WAITING)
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
        # A suggestion that was named may have become an entry since.
        named = {*named, *(s.entry_id for s in map(suggestions.get, named) if s is not None and s.type == NEW)}
        overlaps = []
        for other, state in [*self.entries, *((s, s.state) for s in self.suggestions
                                                  if s.type != REMOVAL and s.state != ACCEPTED)]:
            is_entry = isinstance(other, LoreEntry)
            if other.id in named or other is own or (own is not None and not is_entry and own.id in other.differs):
                continue
            shared = [ours[s.casefold()] for s in _spellings_of(other, is_entry) if s.casefold() in ours]
            clips = video_ids & {c.video_id for c in ([c for c, _ in service.listed_clips(other)] if is_entry
                                                      else other.clips)}
            if shared or (clips and 2 * len(clips) >= len(video_ids)):
                overlaps.append(self._overlap(other, is_entry, state, shared, clips))
        if overlaps:
            named = {state: _names([o for o in overlaps if o['state'] == state]) for state in TO_DO_WITH}
            to_do = ', or '.join(TO_DO_WITH[state].format(names) for state, names in named.items() if names)
            raise Refused('overlap', f'It shares a spelling or half of its clips with {_names(overlaps)}. Is it the '
                                     f'same? Then {to_do}. If not, say in differs_from why.',
                          overlaps=overlaps, dropped=evidence.dropped)

    def _overlap(self, other, is_entry, state, spellings, clips):
        found = {'of': 'entry' if is_entry else 'suggestion', 'id': other.id, **suggestions.kind_and_name(other),
                 'state': state, 'spellings': spellings, 'clips': sorted(clips)}
        if other.id in self.sent:
            found['ref'] = next((r for r, i in self.refs.items() if i == other.id), None)
        return found

    def _cite(self, suggestion, evidence, later_clips=(), later_words=()):
        """Stage the evidence beside what the suggestion cites already; `later_...`: what is new
        evidence for one that came back."""
        for video_id, citations in evidence.clips.items():
            clip = next((c for c in suggestion.clips if c.video_id == video_id), None)
            if clip is None:
                clip = LoreSuggestionClip(video_id=video_id, citations=[], new=False)
                suggestion.clips.append(clip)
            clip.citations = _in_order(clip.citations + [c for c in citations if c not in clip.citations])
            clip.new = clip.new or video_id in later_clips
        for words in evidence.words:
            said = _said_already(suggestion, words)
            if said is None:
                said = LoreSuggestionWords(**words, new=False)
                suggestion.words.append(said)
            said.new = said.new or words in later_words


def _parts(item):
    if not isinstance(item.get('parts'), dict) or not item['parts']:
        raise _form('parts must be an object with the parts of an entry.')
    return item['parts']


def _changed_parts(raw, now):
    """(the parts in `raw` that change an entry which is `now`, all parts it would have then)."""
    whole = service.parse_parts(raw, now)
    parts = {p: whole[p] for p in raw if as_set(whole[p]) != as_set(now[p])}
    if not parts:
        raise Refused('no_change', 'The entry says all of this already.')
    return parts, whole


def _same_parts(one, other):
    return {p: as_set(v) for p, v in one.items()} == {p: as_set(v) for p, v in other.items()}


def _same_ground(removal, same_as):
    """Whether `removal` had this reason to remove its entry: the same other entry that says it too,
    or (None) that it is contradicted, by whatever."""
    return removal.same_as_id == same_as


def _refuse_repeat(s):
    """Refuse an item that only repeats the suggestion `s`, unless the entry it became was removed
    by accepting another one."""
    name = suggestions.kind_and_name(s)['name']
    if s.state == NEVER:
        raise Refused(NEVER, f'"{name}" was dismissed as "never" and stays away.', suggestion_id=s.id)
    if s.state == NOT_YET:
        raise Refused(NOT_YET, f'"{name}" was dismissed as "not yet". Return that suggestion once there is new '
                               'evidence.', suggestion_id=s.id)
    if s.state == WAITING:
        raise Refused(WAITING, f'"{name}" waits already with the same parts. Extend that suggestion if you have more '
                               'evidence.', suggestion_id=s.id)
    entry = service.get_entry(s.entry_id, deleted=True)
    if entry is not None and entry.deleted is None:
        raise Refused(ACCEPTED, f'This was accepted and is the entry "{entry.name}". Suggest a change of it if you '
                                'have more.', suggestion_id=s.id, entry_id=entry.id)
    if entry is not None and entry.deleted == HAND:
        raise Refused(NEVER, f'This was accepted, but an admin deleted the entry "{entry.name}" since, which counts as '
                             '"never".', suggestion_id=s.id, entry_id=entry.id)


def _removed_from(entry):
    """The Clips that must not come back to this entry, because an admin removed them from the gag."""
    return {r.video_id for r in entry.removed_clips}


def _spellings_of(other, is_entry):
    """The spellings of an entry or a new suggestion, or those a change adds."""
    return other.spellings if is_entry else _added(other.parts, other.old)


def _added(parts, old):
    before = {s.casefold() for s in old.get('spellings', ())}
    return [s for s in parts.get('spellings', ()) if s.casefold() not in before]


def _said_already(suggestion, words):
    """The row of these words of a human, when the suggestion has them; else None."""
    return next((w for w in suggestion.words if w.are(words)), None)


def _in_order(citations):
    """Speech by time, then titles, then summaries."""
    return sorted(citations, key=lambda c: (SOURCES.index(c['source']), c['time'] or 0))


def _without(ids, answer):
    """An answer of a trial: a suggestion that only the trial made has no id."""
    out = {k: None if isinstance(v, str) and v in ids else v for k, v in answer.items()}
    if 'overlaps' in out:
        out['overlaps'] = [_without(ids, o) for o in out['overlaps']]
    return out


def run(raw, user):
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
    send = Send(items, user)
    answers = [send.take(item) for item in items]
    if trial:
        db.session.rollback()
        answers = [_without(send.sent, a) for a in answers]
    else:
        db.session.add(LoreRun(id=number, digest=digest, answers=answers))
    return {'run': number, 'trial': trial, 'repeated': False, 'items': answers}
