"""An admin's editing of Group Lore, in the browser only: a session, never a token.

GET    /api/admin/group-lore               -> {note, terms, hash, entries: [entry]}
POST   /api/admin/group-lore/entries       parts -> 201 entry
PUT    /api/admin/group-lore/entries/<id>  the parts to change, the others stay -> 200 entry
DELETE /api/admin/group-lore/entries/<id>  -> 204

Parts: {kind: person|fact|gag|word, name, explanation, spellings: [text], misheard: [text],
person_ids: [int]}. 400 {error} says what is wrong with them, 404 {error} for an unknown entry.
"""
from flask import Blueprint, jsonify, request
from flask_login import current_user

from .. import db
from ..api.decorators import demo_restrict, json_body, strict_admin_required
from ..corrections.service import lock_writes
from . import service

group_lore_admin = Blueprint('group_lore_admin', __name__, url_prefix='/api/admin/group-lore')


@group_lore_admin.errorhandler(service.LoreError)
def _refused(e):
    db.session.rollback()
    return jsonify(error=str(e)), 400


def _not_found(what='Lore Entry'):
    db.session.rollback()
    return jsonify(error=f'{what} not found.'), 404


@group_lore_admin.route('', methods=['GET'])
@strict_admin_required
def get_group_lore():
    return jsonify(service.library_json())


@group_lore_admin.route('/entries', methods=['POST'])
@strict_admin_required
@demo_restrict
@json_body
def add_entry():
    entry = service.add_entry(request.json_body, current_user)
    db.session.commit()
    return jsonify(service.entry_json(entry)), 201


@group_lore_admin.route('/entries/<entry_id>', methods=['PUT'])
@strict_admin_required
@demo_restrict
@json_body
def edit_entry(entry_id):
    lock_writes()
    entry = service.get_entry(entry_id)
    if entry is None:
        return _not_found()
    service.edit_entry(entry, request.json_body, current_user)
    db.session.commit()
    return jsonify(service.entry_json(entry))


@group_lore_admin.route('/entries/<entry_id>', methods=['DELETE'])
@strict_admin_required
@demo_restrict
def delete_entry(entry_id):
    lock_writes()
    entry = service.get_entry(entry_id)
    if entry is None:
        return _not_found()
    service.delete_entry(entry)
    db.session.commit()
    return '', 204
