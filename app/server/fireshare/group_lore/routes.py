"""An admin's editing of Group Lore, in the browser only: a session, never a token.

GET    /api/admin/group-lore               -> {note, terms, hash, entries: [entry]}
GET    /api/admin/group-lore/entries?video_id=<id>  the entries that list this clip -> {entries: [entry]}
POST   /api/admin/group-lore/entries       parts -> 201 entry
PUT    /api/admin/group-lore/entries/<id>  the parts to change, the others stay -> 200 entry.
       {version?}: that of the entry the edit was written on. When the entry changed since, nothing
       is written -> 409 {error, code: outdated, entry: as it is now}.
DELETE /api/admin/group-lore/entries/<id>  -> 204

DELETE /api/admin/group-lore/entries/<id>/clips/<video_id>
       The clip doesn't show this gag, and is never added to it again -> 200 entry. 400 for an
       entry that is no gag, 404 when the gag doesn't list the clip.
PUT    /api/admin/group-lore/entries/<id>/clips/seen   {video_ids?: [id]}
       An admin has looked at these clips (left out: at all of the entry's) -> 200 entry. Send
       the ones that were shown: another may have joined meanwhile.

POST   /api/admin/group-lore/test-webhook  {webhook_url}: a sample of the Discord message about new
       Lore Suggestions, to this address -> {message}, 500 {error} when Discord didn't take it.

An entry is {id, kind, name, explanation, spellings, misheard, persons: [{id, name}], clips, words,
began: hand|suggestion, last_change: {at, by}, removed_clips}:
- clips, oldest first: {video_id, title, recorded_at, uploaded_at, night, added_at, new, trim,
  citations: [{time: seconds|null, quote, source: speech|title|summary}]}. `added_at` null: it was
  there when the entry was accepted, else the agent added it then; `new`: no admin has looked yet.
  `trim` {start, end|null}: what a trimmed clip still plays, else null; citations keep the times
  of the whole clip.
  `night`: the date of its Gaming night, which lasts until 6 am.
- words, a human's: {text, origin: brief|review_note|caption, compilation, written_at, video_id, clip}.
  `clip`: the one they are about as in `clips`, without what a citation adds, or null.
- removed_clips: {video_id, title, removed_at, removed_by}.
- version: changes with every part of the entry; an agent names it when it suggests a change.
The library API gives the same entries without `night`, `new`, `trim`, `clip`, `removed_clips` and `version`.

An edit that covers a waiting Lore Suggestion makes it disappear, and so does a deletion. The
deletion is kept as a "never": /api/lore lists the entry and can take it back.

Parts to write: {kind: person|fact|gag|word, name, explanation, spellings: [text], misheard: [text],
person_ids: [int]}. 400 {error} says what is wrong with them, 404 {error} for an unknown entry. For
one that is gone the 404 has a `code` too: `deleted` by hand, so that it can be taken back, or
`removed` by accepting a suggestion.
"""
from flask import Blueprint, jsonify, request
from flask_login import current_user

from .. import db
from ..api.decorators import demo_restrict, json_body, strict_admin_required
from ..corrections.service import lock_writes
from . import notice, service, suggestions
from .models import HAND

group_lore_admin = Blueprint('group_lore_admin', __name__, url_prefix='/api/admin/group-lore')


@group_lore_admin.errorhandler(service.LoreError)
def _refused(e):
    db.session.rollback()
    return jsonify(error=str(e)), 400


def _entry_json(entry):
    return jsonify(service.entries_json([entry], admin=True)[0])


def _not_found(what='Lore Entry', entry_id=None):
    db.session.rollback()
    gone = service.get_entry(entry_id, deleted=True)
    if gone is None:
        return jsonify(error=f'{what} not found.'), 404
    who = gone.deleted_by.name if gone.deleted_by else 'Somebody'
    if gone.deleted == HAND:
        return jsonify(error=f'{who} deleted this entry meanwhile. It can be taken back under Dismissed.',
                       code='deleted'), 404
    return jsonify(error=f'{who} removed this entry meanwhile, by accepting a suggestion.', code='removed'), 404


@group_lore_admin.route('', methods=['GET'])
@strict_admin_required
def get_group_lore():
    return jsonify(service.lore_json(admin=True))


@group_lore_admin.route('/entries', methods=['GET'])
@strict_admin_required
def get_entries_of_clip():
    video_id = request.args.get('video_id')
    if not video_id:
        raise service.LoreError('video_id says of which clip.')
    return jsonify(entries=service.entries_json(service.entries_of_clip(video_id), admin=True))


@group_lore_admin.route('/entries', methods=['POST'])
@strict_admin_required
@demo_restrict
@json_body
def add_entry():
    entry = service.add_entry(request.json_body, current_user)
    db.session.commit()
    return _entry_json(entry), 201


@group_lore_admin.route('/entries/<entry_id>', methods=['PUT'])
@strict_admin_required
@demo_restrict
@json_body
def edit_entry(entry_id):
    lock_writes()
    entry = service.get_entry(entry_id)
    if entry is None:
        return _not_found(entry_id=entry_id)
    parts = dict(request.json_body)
    version = parts.pop('version', None)
    if version is not None and version != service.version_of(entry):
        db.session.rollback()
        return jsonify(error='The entry was changed since it was read.', code='outdated',
                       entry=service.entries_json([entry], admin=True)[0]), 409
    service.edit_entry(entry, parts, current_user)
    suggestions.entry_edited(entry, current_user)
    db.session.commit()
    return _entry_json(entry)


@group_lore_admin.route('/entries/<entry_id>', methods=['DELETE'])
@strict_admin_required
@demo_restrict
def delete_entry(entry_id):
    lock_writes()
    entry = service.get_entry(entry_id)
    if entry is None:
        return _not_found(entry_id=entry_id)
    service.delete_entry(entry, current_user)
    db.session.commit()
    return '', 204


@group_lore_admin.route('/entries/<entry_id>/clips/<video_id>', methods=['DELETE'])
@strict_admin_required
@demo_restrict
def remove_clip(entry_id, video_id):
    lock_writes()
    entry = service.get_entry(entry_id)
    if entry is None:
        return _not_found(entry_id=entry_id)
    if not service.remove_clip(entry, video_id, current_user):
        return _not_found('Clip of this entry')
    db.session.commit()
    return _entry_json(entry)


@group_lore_admin.route('/entries/<entry_id>/clips/seen', methods=['PUT'])
@strict_admin_required
@demo_restrict
@json_body
def mark_clips_seen(entry_id):
    video_ids = request.json_body.get('video_ids')
    if video_ids is not None and not (isinstance(video_ids, list) and all(isinstance(i, str) for i in video_ids)):
        raise service.LoreError('video_ids must be a list of clip ids.')
    lock_writes()
    entry = service.get_entry(entry_id)
    if entry is None:
        return _not_found(entry_id=entry_id)
    service.mark_seen(entry, video_ids)
    db.session.commit()
    return _entry_json(entry)


@group_lore_admin.route('/test-webhook', methods=['POST'])
@strict_admin_required
@demo_restrict
@json_body
def test_webhook():
    url = request.json_body.get('webhook_url')
    if not isinstance(url, str) or not url.strip():
        return jsonify(error='Enter the webhook URL first.'), 400
    result = notice.send_test(url.strip())
    if result['status'] != 'success':
        return jsonify(error=result['message']), 500
    return jsonify(message='Test message sent.')
