"""Judging Lore Suggestions: accept, dismiss, take back, undo.

A judgement names the version somebody saw. The first one counts: a later one changes nothing and
gets the suggestion as it is now. Writes are staged; the caller holds `lock_writes` and commits.
"""
from .. import db
from ..clock import iso, utcnow
from . import service, suggestions
from .models import (ACCEPT, ACCEPTED, CHANGE, COVERED, GAG, HAND, NEVER, NEW, NOT_YET, REMOVAL, RETURN, STATE_AFTER,
                     SUGGESTION, TAKE_BACK, UNDONE, WAITING, LoreSuggestion, RemovedLoreClip)
from .suggestions import Refused, as_set, record_judgement

UNDO = 'undo'
VERDICTS = (ACCEPT, NOT_YET, NEVER, TAKE_BACK, UNDO)
KEYS = {'id', 'version', 'verdict'}
EDIT_KEYS = {'parts', 'without_clips', 'choose'}  # only with ACCEPT
MAX_JUDGEMENTS = 500


def judge_all(raw, user):
    """The results of a list of judgements, each on its own. ValueError when it is no such list."""
    if not isinstance(raw, list) or not all(isinstance(j, dict) for j in raw) or len(raw) > MAX_JUDGEMENTS:
        raise ValueError(f'judgements must be a list of at most {MAX_JUDGEMENTS} objects.')
    return [_restore(judgement) if 'entry_id' in judgement else _result(judgement, user) for judgement in raw]


def _restore(raw):
    """Take the deletion of an entry by hand back -> {entry_id, ok, entry} or {entry_id, ok, code, error}."""
    entry = service.get_entry(raw['entry_id'], deleted=True) if isinstance(raw['entry_id'], str) else None
    if raw.get('verdict') != TAKE_BACK or set(raw) != {'entry_id', 'verdict'}:
        refused = Refused('form', 'With an entry_id the only verdict is take_back, and it needs nothing else.')
    elif entry is None:
        refused = Refused('unknown', 'There is no such entry.')
    elif entry.deleted != HAND:
        refused = Refused('not_deleted', 'This entry was not deleted by hand.')
    else:
        service.restore_entry(entry)
        return {'entry_id': entry.id, 'ok': True, 'entry': _entry_json(entry.id)}
    return {'entry_id': raw['entry_id'], **refused.json()}


def _result(raw, user):
    """{id, ok: True, suggestion, entry} or {id, ok: False, code, error, suggestion}: the suggestion
    as it is now, None when there is none, and the entry it made or changed."""
    suggestion = suggestions.get(raw.get('id'))
    try:
        if suggestion is None:
            raise Refused('unknown', 'There is no such suggestion, or it disappeared with its last clip.')
        _judge(suggestion, raw, user)
        db.session.flush()
        result = {'ok': True, 'entry': _entry_json(suggestion.entry_id)}
    except service.LoreError as e:
        result = Refused('form', str(e)).json()
    except Refused as e:
        result = e.json()
    there = suggestion is not None and suggestions.is_there(suggestion)
    return {'id': raw.get('id'), **result,
            'suggestion': suggestions.suggestions_json([suggestion])[0] if there else None}


def _entry_json(entry_id):
    entry = service.get_entry(entry_id)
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
    gone = suggestions.why_gone(suggestion)
    if gone and suggestion.state in (WAITING, COVERED):
        raise Refused('gone', gone)
    if verdict == UNDO:
        return _undo(suggestion, raw['version'], user)
    _must_be_current(suggestion, raw['version'], verdict, gone)
    if verdict == TAKE_BACK:
        _must_be_able_to_wait(suggestion)
    if verdict == ACCEPT:
        _accept(suggestion, raw, user)
    else:
        record_judgement(suggestion, verdict, user)


def _must_be_current(suggestion, version, verdict, gone):
    state, is_current = suggestion.state, version == suggestions.version_of(suggestion)
    if state == ACCEPTED or not (is_current or state == WAITING or suggestions.same_judgement(suggestion, version)):
        raise Refused('judged', _what_happened(suggestion))
    if gone and verdict in (ACCEPT, TAKE_BACK):
        raise Refused('gone', gone)
    if not is_current:
        raise Refused('outdated', 'The suggestion or its entry changed since. This is the newer version.')
    if state == STATE_AFTER[verdict]:
        raise Refused(WAITING, 'The suggestion waits already.') if state == WAITING \
            else Refused('judged', _what_happened(suggestion))


def _must_be_able_to_wait(suggestion):
    """A dismissed suggestion waits again only when it rests on something, and its entry is there,
    has no other one waiting, and doesn't say all of it by now."""
    if gone := suggestions.why_gone(suggestion):
        raise Refused('gone', gone)
    _must_rest_on_something(suggestion)
    _must_wait_alone(suggestion)
    if suggestion.type == CHANGE and not suggestions.open_parts(suggestion, service.get_entry(suggestion.entry_id)):
        raise Refused('gone', 'The entry says all of this by now.')


def _must_rest_on_something(suggestion):
    if suggestions.rests_on_nothing(suggestion):
        raise Refused('gone', "Its clips were deleted and it cites no human's words, so nothing is left to wait for "
                              'a judgement.')


def _must_wait_alone(suggestion):
    other = suggestions.waiting_on(suggestion.entry_id) if suggestion.type != NEW else None
    if other is not None:
        raise Refused('other_waits', 'Another suggestion waits for this entry. Judge that one first.',
                      waiting_id=other.id)


def _what_happened(suggestion):
    last = suggestions.last_judgement(suggestion)
    how = {ACCEPTED: 'accepted it', NOT_YET: 'dismissed it as "not yet"', NEVER: 'dismissed it as "never"'}
    return f"{last.by.name if last.by else 'Somebody'} {how[suggestion.state]} at {iso(last.at)}."


# ---- accepting ----

def _accept(suggestion, raw, user):
    parts, without, choose = raw.get('parts', {}), raw.get('without_clips', []), raw.get('choose', {})
    if not isinstance(parts, dict):
        raise Refused('form', 'parts must be an object.')
    if not isinstance(without, list) or not all(isinstance(v, str) for v in without) \
            or not set(without) <= {c.video_id for c in suggestion.clips}:
        raise Refused('form', 'without_clips must be a list of clips the suggestion cites.')
    if suggestion.type != CHANGE and choose or suggestion.type == REMOVAL and (parts or without):
        raise Refused('form', 'Only a change has texts to choose from, and a removal has nothing to edit.')
    if suggestion.type == NEW:
        entry = service.add_entry({**suggestion.parts, **parts}, user, SUGGESTION, suggestion.entry_id)
        suggestion.entry_id = entry.id
        before = {'changed_at_before': None}
    else:
        entry = service.get_entry(suggestion.entry_id)
        before = {'entry_before': service.parts_of(entry), 'changed_at_before': entry.changed_at,
                  'changed_by_before_id': entry.changed_by_id}
    if suggestion.type == CHANGE:
        service.edit_entry(entry, _picked(suggestion, entry, parts, choose), user)
    now = service.parts_of(entry)
    at = utcnow() if entry.changed_at == before['changed_at_before'] else entry.changed_at
    proposed = {**before.get('entry_before', {}), **suggestion.parts}
    edited = bool(without) or any(as_set(now[p]) != as_set(v) for p, v in proposed.items())
    if suggestion.type == REMOVAL:
        service.delete_entry(entry, user, SUGGESTION)
    else:
        _hand_over(suggestion, entry, set(without), user, at)
    record_judgement(suggestion, ACCEPT, user, at=at, edited=edited, **before)
    suggestions.entry_edited(entry, user)


def _picked(suggestion, entry, parts, choose):
    """The parts an accepted change writes: what it proposes, except where the entry has it already
    or the admin wants the text there is `now`, and over that what the admin wrote."""
    if not isinstance(choose, dict) or not set(choose) <= set(suggestion.parts) \
            or not all(c in ('now', 'suggested') for c in choose.values()):
        raise Refused('form', 'choose must say "now" or "suggested" for parts that the change changes.')
    open_to_choose = [p for p in suggestions.parts_to_choose(suggestion, entry) if p not in parts and p not in choose]
    if open_to_choose:
        raise Refused('choice_needed', f"The entry was edited since: {', '.join(open_to_choose)}. Choose the text "
                                       'there is now or the suggested one.', parts=open_to_choose)
    proposed = suggestions.open_parts(suggestion, entry)
    return {**{p: v for p, v in proposed.items() if choose.get(p) != 'now'}, **parts}


def _hand_over(suggestion, entry, without, user, at):
    """Give the entry what the suggestion rests on, except the Clips struck out: a gag remembers
    those like Clips an admin removed, unless it lists them anyway. (A new entry lists some only
    when it was accepted before, and there the admin's last word counts.)"""
    if suggestion.type == NEW:
        entry.clips = [c for c in entry.clips if c.video_id not in without]
    listed = {c.video_id for c in entry.clips}
    removed = {r.video_id for r in entry.removed_clips}
    for clip in suggestion.clips:
        clip.struck, clip.given = clip.video_id in without, []
        if clip.struck and entry.kind == GAG and clip.video_id not in listed | removed:
            entry.removed_clips.append(RemovedLoreClip(video_id=clip.video_id, removed_at=at, removed_by_id=user.id))
    _give(suggestion, entry)


def _give(suggestion, entry):
    """Give the entry the quotes and words of an accepted suggestion that it doesn't have yet."""
    removed = {r.video_id for r in entry.removed_clips}
    for clip in suggestion.clips:
        if not clip.struck and clip.video_id not in removed:
            clip.given = clip.given + service.add_clip(entry, clip.video_id, clip.citations)
    for words in suggestion.words:
        service.add_words(entry, words.fields(), suggestion.id)


# ---- undo ----

def _undo(suggestion, version, user):
    """Take the last judgement away again, with all it did to Group Lore."""
    if not suggestions.same_judgement(suggestion, version):
        if suggestion.state == WAITING:
            raise Refused('outdated', 'The suggestion waits again since. This is the newer version.')
        raise Refused('judged', _what_happened(suggestion))
    last = suggestions.last_judgement(suggestion)
    if last is None or last.verdict == RETURN:
        raise Refused('nothing_to_undo', 'Nobody judged this suggestion since the agent sent it.')
    state = STATE_AFTER[suggestion.judgements[-2].verdict] if len(suggestion.judgements) > 1 else WAITING
    if last.verdict == ACCEPT:
        entry = _entry_as_accepted(suggestion, last)
        covered = suggestions.covered_by_edit(entry, last.at)
        if state == WAITING:
            _must_rest_on_something(suggestion)
        if state == WAITING or covered:
            _must_wait_alone(covered or suggestion)
        _give_back(suggestion, entry, last, user)
        if covered:
            suggestions.uncover(covered)
    elif state == WAITING:
        _must_be_able_to_wait(suggestion)
    suggestion.judgements.remove(last)
    suggestions.enter(suggestion, state)


def _entry_as_accepted(suggestion, last):
    """The entry an accept made, changed or removed; Refused when somebody touched it since."""
    entry = service.get_entry(suggestion.entry_id, deleted=True)
    if entry is None:  # it was new itself, and that was undone
        by, what = None, 'deleted'
    elif entry.deleted != (SUGGESTION if suggestion.type == REMOVAL else None):
        by, what = entry.deleted_by, 'deleted'
    elif entry.changed_at not in (last.at, last.changed_at_before):
        by, what = entry.changed_by, 'edited'
    else:
        return entry
    raise Refused('entry_changed', f"{by.name if by else 'Somebody'} {what} the entry since. Undoing this would "
                                   'overwrite that.')


def _give_back(suggestion, entry, last, user):
    if suggestion.type == REMOVAL:
        service.restore_entry(entry)
    else:
        _take_out(suggestion, entry, last)
    if suggestion.type == NEW:
        service.delete_entry(entry, user, UNDONE)
    elif suggestion.type == CHANGE:
        service.write_parts(entry, last.entry_before, last.changed_at_before, last.changed_by_before_id)
    for clip in suggestion.clips:
        clip.given, clip.struck = [], False


def _take_out(suggestion, entry, last):
    """Take from the entry what the accept gave it. What others did to its Clips since stays, and
    so does what another accepted suggestion cites too."""
    for clip in suggestion.clips:
        service.take_citations(entry, clip.video_id, clip.given)
    entry.words = [w for w in entry.words if w.suggestion_id != suggestion.id]
    entry.removed_clips = [r for r in entry.removed_clips if r.removed_at != last.at]
    for other in LoreSuggestion.query.filter(LoreSuggestion.entry_id == entry.id, LoreSuggestion.id != suggestion.id,
                                             LoreSuggestion.state == ACCEPTED, LoreSuggestion.type != REMOVAL):
        _give(other, entry)
