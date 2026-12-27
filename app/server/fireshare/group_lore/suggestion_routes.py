"""Lore Suggestions over HTTP, for admins: the API token (`fsk_`) of an admin's account, and
except for sending, an admin in the browser. docs/ApiTokens.md describes every call.

GET  /api/lore                     all an agent reads before it looks for lore
POST /api/lore/runs                what one run found (API token only)
GET  /api/lore/suggestions         the suggestions, and the entries deleted by hand
GET  /api/lore/suggestions/count   how many wait
POST /api/lore/judgements          accept, dismiss, take back, undo
"""
from functools import wraps

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import text

from .. import db
from ..api.decorators import demo_restrict, json_body
from ..api.upload_tokens import _token_from_request as presented_token
from ..api.upload_tokens import accepts_api_token, api_token_only
from ..clock import iso, utcnow
from ..corrections.service import lock_writes
from ..library_api.tokens import TOKEN_PREFIX as LIBRARY_TOKEN
from . import judging, notice, sending, service, suggestions
from .corrected_words import corrected_words

lore_suggestions_api = Blueprint('lore_suggestions_api', __name__, url_prefix='/api/lore')


def _admins_only(accepts):
    """Require an admin, by session or token as `accepts` (one of the token decorators) allows."""
    def wrapper(f):
        @accepts
        @login_required
        @wraps(f)
        def for_admins(*args, **kwargs):
            if not current_user.admin:
                return jsonify(error=f"Lore Suggestions are for admins, and the account '{current_user.username}' "
                                     'is no admin.'), 403
            return f(*args, **kwargs)

        @wraps(f)
        def decorated(*args, **kwargs):
            if (presented_token() or '').startswith(LIBRARY_TOKEN):
                return jsonify(error='This is a library token (fsr_), which only reads the library. Lore Suggestions '
                                     'need the API token of an admin (fsk_).'), 403
            if presented_token() is None and not current_user.is_authenticated:
                return jsonify(error='Lore Suggestions need the API token of an admin (fsk_), or an admin who is '
                                     'signed in.'), 401
            return for_admins(*args, **kwargs)
        return decorated
    return wrapper


def _hold_the_moment():
    """Everything read from here on in this request is as of one moment, whoever writes meanwhile.
    Nothing from before the time it returns is missing."""
    db.session.execute(text('BEGIN'))
    return iso(utcnow())


@lore_suggestions_api.route('', methods=['GET'])
@_admins_only(accepts_api_token)
def read():
    as_of = _hold_the_moment()
    entries = service.entries_json(service.all_entries(), admin=True)
    return jsonify(as_of=as_of, entries=entries, corrected_words=corrected_words(), **suggestions.read_all())


@lore_suggestions_api.route('/suggestions', methods=['GET'])
@_admins_only(accepts_api_token)
def read_suggestions():
    _hold_the_moment()
    return jsonify(suggestions.read_all())


@lore_suggestions_api.route('/suggestions/count', methods=['GET'])
@_admins_only(accepts_api_token)
def count():
    return jsonify(waiting=suggestions.count_waiting())


@lore_suggestions_api.route('/runs', methods=['POST'])
@_admins_only(api_token_only)
@demo_restrict
@json_body
def send():
    lock_writes()
    try:
        answer = sending.run(request.json_body, current_user)
    except ValueError as e:
        db.session.rollback()
        return jsonify(error=str(e)), 400
    except suggestions.Refused as e:
        db.session.rollback()
        return jsonify(error=str(e), code=e.code), 409
    db.session.commit()
    if not answer['trial'] and not answer['repeated']:
        notice.after_run(answer['items'])
    return jsonify(answer)


@lore_suggestions_api.route('/judgements', methods=['POST'])
@_admins_only(accepts_api_token)
@demo_restrict
@json_body
def judge():
    lock_writes()
    try:
        results = judging.judge_all(request.json_body.get('judgements'), current_user)
    except ValueError as e:
        db.session.rollback()
        return jsonify(error=str(e)), 400
    waiting = suggestions.count_waiting()
    db.session.commit()
    return jsonify(results=results, waiting=waiting)
