"""Track files for the player: `GET /api/video/<video_id>/tracks/<game|mic|voice|other>`, the sound of one
Track of the file that plays as "Source". Fork-only module.

Whoever may watch the Clip may hear it. This is the only way to a Track file for a browser: nginx doesn't
serve them, because it can't tell whether one is still current.
"""
from flask import Blueprint, Response
from flask_login import current_user

from . import track_files
from .api.video import _is_session_unlocked
from .models import VideoInfo

player_tracks = Blueprint('player_tracks', __name__)


@player_tracks.route('/api/video/<video_id>/tracks/<track>')
def get_track_file(video_id, track):
    if not current_user.is_authenticated:
        video_info = VideoInfo.query.filter_by(video_id=video_id).first()
        if video_info and video_info.password_hash and not _is_session_unlocked(video_id):
            return Response(status=403, response="Password required")
    return track_files.respond(video_id, track)[0]


@player_tracks.after_request
def can_be_read_in_parts(response):
    """As `api.misc` says it for every other file of the player."""
    response.headers['Accept-Ranges'] = 'bytes'
    return response
