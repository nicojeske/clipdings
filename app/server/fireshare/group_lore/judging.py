"""Judging Lore Suggestions: accept, dismiss, take back, undo.

A judgement names the version somebody saw. The first one counts: a later one changes nothing and
gets the suggestion as it is now. Writes are staged; the caller holds `lock_writes` and commits.
"""
from .. import db
from ..clock import iso, utcnow
from . import service, suggestions
from .models import (ACCEPT, ACCEPTED, GAG, NEVER, NOT_YET, STATE_AFTER, SUGGESTION, TAKE_BACK, WAITING, LoreJudgement,
                     RemovedLoreClip)
from .suggestions import Refused

VERDICTS = (ACCEPT, NOT_YET, NEVER, TAKE_BACK)
KEYS = {'id', 'version', 'verdict'}
EDIT_KEYS = {'parts', 'without_clips'}  # only with ACCEPT
MAX_JUDGEMENTS = 500


def judge_all(raw, user):
    """The results of a list of judgements, each on its own. ValueError when it is no such list."""
    if not isinstance(raw, list) or not all(isinstance(j, dict) for j in raw) or len(raw) > MAX_JUDGEMENTS:
        raise ValueError(f'judgements must be a list of at most {MAX_JUDGEMENTS} objects.')
    return [_result(judgement, user) for judgement in raw]


def _result(raw, user):
    """{id, ok: True, suggestion, entry} or {id, ok: False, code, error, suggestion}: the suggestion
    as it is now, None when there is none, and the entry it made or changed."""
    suggestion = suggestions.get(raw.get('id'))
    try:
        if suggestion is None:
            raise Refused('unknown', 'There is no such suggestion, or it disappeared with its last clip.')
        _judge(suggestion, raw, user)
        db.session.flush()
        result = {'ok': True, 'entry': _entry_json(suggestion)}
    except service.LoreError as e:
        result = Refused('form', str(e)).json()
    except Refused as e:
        result = e.json()
    there = suggestion is not None and suggestions.is_there(suggestion)
    return {'id': raw.get('id'), **result,
            'suggestion': suggestions.suggestions_json([suggestion])[0] if there else None}


def _entry_json(suggestion):
    entry = service.get_entry(suggestion.entry_id)
    return service.entries_json([entry], admin=True)[0] if entry else None


def _judge(suggestion, raw, user):
    verdict = raw.get('verdict')
    if verdict not in VERDICTS:
        raise Refused('form', f"verdict must be one of {', '.join(VERDICTS)}.")
    unknown = sorted(set(raw) - KEYS - (EDIT_KEYS if verdict == ACCEPT else set()))
    if unknown:
        raise Refused('form', f"Not a part of this judgement: {', '.join(unknown)}.")
    if not isinstance(raw.get('version'), str):
        raise Refused('form', 'version must be the version of the suggestion that was judged.')
    _must_be_current(suggestion, raw['version'], verdict)
    if verdict == ACCEPT:
        _accept(suggestion, raw, user)
    else:
        note(suggestion, verdict, user)


def _must_be_current(suggestion, version, verdict):
    state = suggestion.state
    if version != suggestions.version_of(suggestion) and state == WAITING:
        raise Refused('outdated', 'The suggestion changed since. This is the newer version.')
    if state == ACCEPTED or version != suggestions.version_of(suggestion):
        raise Refused('judged', _what_happened(suggestion))
    if state == STATE_AFTER[verdict]:
        raise Refused('judged', 'The suggestion waits already.' if state == WAITING else _what_happened(suggestion))


def _what_happened(suggestion):
    last = suggestions.last_judgement(suggestion)
    how = {ACCEPTED: 'accepted it', NOT_YET: 'dismissed it as "not yet"', NEVER: 'dismissed it as "never"'}
    return f"{last.by.name if last.by else 'Somebody'} {how[suggestion.state]} at {iso(last.at)}."


def note(suggestion, verdict, user, at=None, **more):
    """Stage: this happened to the suggestion."""
    suggestion.judgements.append(LoreJudgement(verdict=verdict, at=at or utcnow(), by_id=user.id, **more))
    suggestion.state = STATE_AFTER[verdict]


# ---- accepting ----

def _accept(suggestion, raw, user):
    parts, without = raw.get('parts', {}), raw.get('without_clips', [])
    if not isinstance(parts, dict):
        raise Refused('form', 'parts must be an object.')
    cited = {c.video_id for c in suggestion.clips}
    if not isinstance(without, list) or not all(isinstance(v, str) for v in without) or not set(without) <= cited:
        raise Refused('form', 'without_clips must be a list of clips the suggestion cites.')
    proposed = suggestion.parts
    entry = service.add_entry({**proposed, **parts}, user, began=SUGGESTION, entry_id=suggestion.entry_id)
    suggestion.entry_id = entry.id
    _hand_over(suggestion, entry, set(without), user)
    edited = bool(without) or any(service.parts_of(entry)[p] != v for p, v in proposed.items())
    note(suggestion, ACCEPT, user, edited=edited)


def _hand_over(suggestion, entry, without, user):
    """Give the entry what the suggestion rests on, except the Clips struck out: a gag remembers
    those like Clips an admin removed."""
    for clip in suggestion.clips:
        clip.struck = clip.video_id in without
        if not clip.struck:
            service.add_clip(entry, clip.video_id, clip.citations)
        elif entry.kind == GAG:
            entry.removed_clips.append(RemovedLoreClip(video_id=clip.video_id, removed_at=utcnow(),
                                                       removed_by_id=user.id))
    for w in suggestion.words:
        service.add_words(entry, w.text, w.origin, w.compilation, w.written_at, w.video_id)
