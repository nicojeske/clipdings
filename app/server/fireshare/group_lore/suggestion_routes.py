"""Lore Suggestions over HTTP, for admins: the API token (`fsk_`) of an admin's account, and
except for sending, an admin in the browser. docs/ApiTokens.md describes every call.

GET  /api/lore             all an agent reads before it looks for lore
POST /api/lore/runs        what one run found (API token only)
"""
from functools import wraps

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from .. import db
from ..api.decorators import demo_restrict, json_body
from ..api.upload_tokens import accepts_api_token, api_token_only
from ..corrections.service import lock_writes
from . import sending, service, suggestions

lore_suggestions_api = Blueprint('lore_suggestions_api', __name__, url_prefix='/api/lore')


def _admins_only(accepts):
    """Require an admin, by session or token as `accepts` (one of the token decorators) allows."""
    def wrapper(f):
        @accepts
        @login_required
        @wraps(f)
        def decorated(*args, **kwargs):
            if not current_user.admin:
                return jsonify(error=f"Lore Suggestions are for admins, and the account '{current_user.username}' "
                                     'is none.'), 403
            return f(*args, **kwargs)
        return decorated
    return wrapper


@lore_suggestions_api.route('', methods=['GET'])
@_admins_only(accepts_api_token)
def read():
    return jsonify(entries=service.entries_json(service.all_entries(), admin=True), **suggestions.read_all())


@lore_suggestions_api.route('/runs', methods=['POST'])
@_admins_only(api_token_only)
@demo_restrict
@json_body
def send():
    trial = request.json_body.get('trial', False)
    lock_writes()
    try:
        answer = sending.run(request.json_body, trial)
    except ValueError as e:
        db.session.rollback()
        return jsonify(error=str(e)), 400
    db.session.commit()
    return jsonify(answer)
