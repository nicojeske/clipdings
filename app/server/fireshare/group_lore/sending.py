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
from .models import (GAG, NEW, ORIGINS, SOURCES, SPEECH, SUMMARY, LoreRun, LoreSuggestion, LoreSuggestionClip,
                     LoreSuggestionWords)
from .suggestions import Refused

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

    def __init__(self, item, library, gag):
        self.library, self.gag = library, gag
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
        return 'compilation' if video_id in self.library.compilations else None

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

    def __init__(self):
        self.library = Library()

    def take(self, item):
        """The answer to one item: {ok: True, type, suggestion_id, dropped, ...}, or why it is refused."""
        try:
            handler = {NEW: self._new}.get(item.get('type'))
            if handler is None:
                raise _form('type must be one of new.')
            return {'ok': True, 'type': item['type'], **handler(item)}
        except service.LoreError as e:
            return _form(str(e)).json()
        except Refused as e:
            return e.json()

    def _new(self, item):
        _only(item, ('type', 'parts', 'reason', 'clips', 'words'), 'a new suggestion')
        if not isinstance(item.get('parts'), dict):
            raise _form('parts must be an object.')
        parts = service.parse_parts(item['parts'])
        reason = _text(item.get('reason'), 'reason')
        evidence = Evidence(item, self.library, parts['kind'] == GAG)
        evidence.must_hold()
        if parts['kind'] == GAG:
            evidence.must_show_nights(set(evidence.clips), evidence.words)
        suggestion = LoreSuggestion(type=NEW, parts=parts, old={}, reason=reason, differs={}, sent_at=utcnow())
        db.session.add(suggestion)
        self._cite(suggestion, evidence)
        db.session.flush()
        return {'suggestion_id': suggestion.id, 'dropped': evidence.dropped}

    def _cite(self, suggestion, evidence):
        for video_id, citations in evidence.clips.items():
            suggestion.clips.append(LoreSuggestionClip(video_id=video_id, citations=_in_order(citations)))
        for words in evidence.words:
            suggestion.words.append(LoreSuggestionWords(**words))


def _in_order(citations):
    """Speech by time, then titles, then summaries."""
    return sorted(citations, key=lambda c: ((SPEECH, 'title', SUMMARY).index(c['source']), c['time'] or 0))


def run(raw, trial):
    """Check and stage the items of a send -> {run, trial, repeated, items: [answer]}. A run that
    was stored before is only answered again. ValueError for a body that is no send."""
    items, number = raw.get('items'), raw.get('run')
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items) or len(items) > MAX_ITEMS:
        raise ValueError(f'items must be a list of at most {MAX_ITEMS} objects.')
    if not trial and not (isinstance(number, str) and 0 < len(number) <= MAX_RUN):
        raise ValueError(f'run must be a text of at most {MAX_RUN} characters that names this send.')
    send = Send()
    answers = [send.take(item) for item in items]
    if trial:
        db.session.rollback()
        answers = [{**a, 'suggestion_id': None} if a['ok'] and a['type'] == NEW else a for a in answers]
    else:
        digest = hashlib.sha256(json.dumps(items, sort_keys=True).encode('utf-8')).hexdigest()
        db.session.add(LoreRun(id=number, digest=digest, answers=answers))
    return {'run': number, 'trial': trial, 'repeated': False, 'items': answers}
