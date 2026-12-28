"""Track files for the library API: `GET /api/library/clips/<id>/tracks/<game|mic|voice|other>`.

The same file the player gets, made on first use, with the trim offset header of the video route:
it is cut from the crop of a trimmed Clip, so its time 0 is source second `start_time`, else 0.
404 with the reason when there is none. Passwords are ignored; auth is the before_request gate.
"""
from .. import track_files
from . import library_api
from .video_download import OFFSET_HEADER, _fmt


@library_api.route('/clips/<video_id>/tracks/<track>')
def clip_track(video_id, track):
    resp, offset = track_files.respond(video_id, track)
    if offset is not None:
        resp.headers[OFFSET_HEADER] = _fmt(offset)
        resp.headers['Access-Control-Expose-Headers'] = OFFSET_HEADER
    return resp
