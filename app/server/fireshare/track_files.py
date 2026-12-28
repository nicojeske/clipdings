"""Track files: one .m4a per Track of a Clip, copied without re-encoding from the file that plays
as "Source" (`tracks.find_track_files_source`). Fork-only module.

They are made on first use as derived/<id>/<id>-track-<track>-<signature>.m4a. The signature stands
for the exact file they were cut from, so one cut from another file is never found, whoever left it
there. Nothing here takes the video lock: that is held through a whole transcode, and a request
has to be answered within a client's 30 seconds.

- `respond(video_id, track)`: what every route that serves Track files answers with.
- `details(video)`: what the Clip's details say about its Tracks.
- `remove(video_id)`: for whatever changes or removes a trim. A deleted Clip loses its whole folder.
"""
import hashlib
import os
import subprocess
from contextlib import suppress
from pathlib import Path
from typing import NamedTuple

from flask import current_app, jsonify, send_file

from . import logger, tracks, util
from .models import Video

_ATTEMPTS = 5       # the Clip's file changed each time while its Track file was made
_TIMEOUT_S = 600


class _Source(NamedTuple):
    path: Path      # the file to cut from
    signature: str  # of exactly this file
    offset: float   # the second of the uncut original at which it starts


def respond(video_id, track):
    """(response, trim offset): the Track file, or an error with the reason and None."""
    if track not in tracks.TRACKS:
        return _error(f'Unknown Track "{track}": it must be one of {", ".join(tracks.TRACKS)}.', 404)
    try:
        for _ in range(_ATTEMPTS):
            source = _source(video_id)
            path = _derived_dir(video_id) / f'{video_id}-track-{track}-{source.signature}.m4a'
            made = path.exists() or _make(video_id, track, source, path)
            # Looked at again after the file is there: a trim may have been saved meanwhile.
            if _source(video_id) != source:
                continue
            if not made:
                return _error('The Track file could not be made.', 500)
            try:
                # Always revalidated: the URL stays the same when the trim changes.
                return send_file(path, mimetype='audio/mp4', conditional=True, max_age=None), source.offset
            except FileNotFoundError:  # just removed, by a trim or a deletion
                continue
    except tracks.NoTrackFiles as e:
        return _error(str(e), 404)
    return _error('The file of this Clip keeps changing. Try again later.', 503)


def details(video):
    """{'tracks': [{name, silent}], 'track_files': whether Track files can be made right now}."""
    try:
        possible = bool(tracks.find_track_files_source(video))
    except tracks.NoTrackFiles:
        possible = False
    return {'tracks': tracks.clip_tracks(video), 'track_files': possible}


def _error(reason, status):
    resp = jsonify(error=reason)
    resp.status_code = status
    return resp, None


def remove(video_id):
    """Delete the Clip's Track files, also those being written."""
    _remove(video_id, '*')


def _remove(video_id, track, keep=None):
    for path in _derived_dir(video_id).glob(f'{video_id}-track-{track}-*.m4a'):
        if keep is None or (path != keep and '.tmp' not in path.name):
            path.unlink(missing_ok=True)


def _derived_dir(video_id):
    return Path(current_app.config['PROCESSED_DIRECTORY']) / 'derived' / video_id


def _source(video_id):
    """What the Clip's Track files are cut from right now; NoTrackFiles when there is nothing."""
    # populate_existing: this session may still hold what it read before ffmpeg ran.
    video = Video.query.filter_by(video_id=video_id).populate_existing().first()
    if video is None:
        raise tracks.NoTrackFiles('Clip not found')
    path = tracks.find_track_files_source(video)
    try:
        stat = path.stat()
    except OSError as e:
        raise tracks.NoTrackFiles('The file of this Clip is missing or cannot be read.') from e
    trimmed = video.info is not None and video.info.has_crop
    offset = (video.info.start_time or 0) if trimmed else 0
    version = f'{path.name}|{stat.st_ino}|{stat.st_size}|{stat.st_mtime_ns}|{offset}'
    return _Source(path, hashlib.sha256(version.encode()).hexdigest()[:16], offset)


def _make(video_id, track, source, path):
    """Cut one Track file. Whether that worked; the file isn't kept when its source has changed."""
    # Only here, before the work: made any later, it could bring back the folder of a deleted Clip.
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = util._unique_tmp_path(path)  # two first requests don't write into each other's file
    try:
        proc = subprocess.run(
            ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(source.path),
             *tracks.sound_args(source.path, track=track), '-c', 'copy', '-movflags', '+faststart', str(tmp)],
            capture_output=True, text=True, timeout=_TIMEOUT_S)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr[-300:])
        if _source(video_id) == source:
            os.replace(tmp, path)
            _remove(video_id, track, keep=path)  # those of a file that was changed or restored since
        return True
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as e:
        # Also when a trim or a deletion took the source or the unfinished file away; then the
        # caller finds the source changed.
        logger.warning(f'Could not make the {track} Track file of {video_id}: {e}')
        return False
    except tracks.NoTrackFiles:
        if Video.query.filter_by(video_id=video_id).first() is None:
            with suppress(OSError):  # deleted just before the mkdir above
                path.parent.rmdir()
        raise
    finally:
        tmp.unlink(missing_ok=True)
