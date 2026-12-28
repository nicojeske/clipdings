"""The Tracks of a Clip: which file has them, which of its audio streams is which, which are silent.

Fork-only module and the only place that knows the rule (ADR 0003): a file has Tracks when it holds
exactly five AAC audio streams named Mix, Game, Mic, Voice and Other in this order, with the Mix as
the only default one. Every other file is a Clip without Tracks, whatever streams it has.

About a file, for ffmpeg commands:
- `listen_args(path, track)`: the options for work that listens to the Mix or one Track, on the Clip's time.
- `sound_args(path)`: the options that only pick the Mix, or one Track with `track=`.
- `copy_args(path)`: the options that make a stream copy keep the Mix and all Tracks.
- `file_has_tracks(path)`, `levels(path, track)` (how loud a Track is, moment by moment).

About a Clip:
- `has_tracks(video)`, `clip_tracks(video)` (what Clip Context and the Clip's details list),
  `silent_tracks(video)` (measured now if it isn't yet), `find_track_files_source(video)`.

The Track files themselves are made and served by `track_files`.
"""
import json
import re
import subprocess
import threading
import time
from functools import lru_cache
from pathlib import Path

import sqlalchemy as sa
from flask import current_app
from sqlalchemy.dialects.sqlite import insert

from . import db, logger, util
from .models import Video

MIX = 'mix'
TRACKS = ('game', 'mic', 'voice', 'other')  # in the file's order, after the Mix
_STREAM_NAMES = ['Mix', 'Game', 'Mic', 'Voice', 'Other']

# A Track is silent when it never gets louder than this. A guess: no recording to measure existed.
# The peaks are stored and not the marks, so a change counts at once, also for measured Clips.
SILENCE_DBFS = -60.0
_NO_SOUND = -91.0  # what ffmpeg's volumedetect says of digital silence
LEVEL_STEP_S = 0.05  # how finely `levels` looks
# Audio filter: the sound starts at the file's second 0 and has no holes. Without it ffmpeg leaves
# out the silence before a Track that starts late, and everything on it moves forward.
_ON_THE_CLIPS_TIME = 'aresample=async=1:first_pts=0'

_THREAD = 'track-peaks'
_RETRY_S = 600  # before the background measures a Clip again that failed


class TrackPeaks(db.Model):
    """The loudest sample of each Track over the whole original file, in dBFS."""
    __tablename__ = 'track_peaks'

    video_id = db.Column(db.String(32), primary_key=True)
    game = db.Column(db.Float, nullable=False)
    mic = db.Column(db.Float, nullable=False)
    voice = db.Column(db.Float, nullable=False)
    other = db.Column(db.Float, nullable=False)

    def silent(self):
        return {name: getattr(self, name) < SILENCE_DBFS for name in TRACKS}


def _follow_the_contract(streams):
    """Whether these ffprobe streams, as the scan stores them, are those of a file with Tracks."""
    audio = [s for s in streams or [] if s.get('codec_type') == 'audio']
    return ([(s.get('tags') or {}).get('handler_name') for s in audio] == _STREAM_NAMES
            and all(s.get('codec_name') == 'aac' for s in audio)
            and [(s.get('disposition') or {}).get('default') for s in audio] == [1, 0, 0, 0, 0])


# --- files -------------------------------------------------------------------------------

def file_has_tracks(path, must_read=False):
    """Whether this very file has Tracks. A trimmed Clip's file may have lost them. A file that can't be
    read has none, or is a RuntimeError with `must_read`."""
    try:
        try:
            stat = Path(path).stat()
        except OSError as e:
            raise RuntimeError(f'cannot read {path}: {e}') from e
        return _probe(str(path), stat.st_ino, stat.st_size, stat.st_mtime_ns)
    except RuntimeError:
        if must_read:
            raise
        return False


@lru_cache(maxsize=1024)
def _probe(path, *_version):
    streams = util.get_media_info(path)
    if streams is None:  # raised, so that it isn't kept as the answer
        raise RuntimeError(f'ffprobe could not read {path}')
    return _follow_the_contract(streams)


def copy_args(path):
    """ffmpeg output options with which a stream copy of the file keeps the Mix and all Tracks,
    with names and default mark; none for any other file, where ffmpeg goes on choosing itself."""
    return ['-map', '0:V:0', '-map', '0:a'] if file_has_tracks(path) else []


def sound_args(path, track=MIX, video=False):
    """ffmpeg output options that pick the sound to take from the file (its only input): the Mix,
    or one of TRACKS. `video`: the picture is wanted too.

    The Mix of a file without Tracks needs no option: ffmpeg goes on choosing itself. Asking such
    a file for a Track is a ValueError."""
    if not file_has_tracks(path):
        if track != MIX:
            raise ValueError(f'{Path(path).name} has no {track} Track')
        return []
    stream = (MIX, *TRACKS).index(track)
    return [*(['-map', '0:V:0'] if video else []), '-map', f'0:a:{stream}']


def listen_args(path, track=MIX, *filters):
    """ffmpeg output options for work that listens to the file's Mix or one Track and needs its times:
    only this sound, a Track from the file's second 0 on, through the audio `filters`."""
    filters = filters if track == MIX else (_ON_THE_CLIPS_TIME, *filters)
    return [*sound_args(path, track), '-vn', *(['-af', ','.join(filters)] if filters else [])]


def levels(path, track):
    """{'step': seconds, 'peaks': [the Track's peak in dBFS in each step from the file's second 0 on]}.
    The list ends where the Track does."""
    rate = 48000
    meter = (f'aresample={rate},asetnsamples=n={round(rate * LEVEL_STEP_S)}:p=0,'
             'astats=metadata=1:reset=1:measure_perchannel=none:measure_overall=Peak_level,'
             'ametadata=mode=print:key=lavfi.astats.Overall.Peak_level:file=-')
    proc = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(path), *listen_args(path, track, meter),
                           '-f', 'null', '-'], capture_output=True, text=True, timeout=1800)
    if proc.returncode != 0:
        raise RuntimeError(f'ffmpeg could not measure the {track} Track: {proc.stderr[-300:]}')
    return {'step': LEVEL_STEP_S, 'peaks': [max(_NO_SOUND, round(float(peak), 1))
                                            for peak in re.findall(r'Peak_level=(\S+)', proc.stdout)]}


# --- Clips -------------------------------------------------------------------------------

def _original(video):
    return Path(current_app.config['PROCESSED_DIRECTORY']) / 'video_links' / f'{video.video_id}{video.extension}'


def has_tracks(video, must_read=False):
    """Whether the Clip's original file has Tracks. A trim never changes the answer. `must_read` as for
    `file_has_tracks`."""
    stored = video.info.info if video.info else None
    if stored:
        return _follow_the_contract(json.loads(stored))
    # The Enrichment worker can get here before the scan has stored the streams.
    return file_has_tracks(_original(video), must_read)


def clip_tracks(video):
    """[{name, silent}] of the Clip's four Tracks in the file's order; [] for a Clip without Tracks.
    `silent` is None until it is measured; reading a Clip where it isn't starts that in the background."""
    if not has_tracks(video):
        return []
    peaks = db.session.get(TrackPeaks, video.video_id)
    if peaks is None:
        _measure_soon(video.video_id)
    silent = peaks.silent() if peaks else {}
    return [{'name': name, 'silent': silent.get(name)} for name in TRACKS]


def silent_tracks(video):
    """{track: whether it is silent} of the Clip's four Tracks; {} for a Clip without Tracks. For
    work that depends on it: measures now if nobody has yet, which commits the session, and raises
    RuntimeError when the file can't be read, instead of taking the Clip for one without Tracks."""
    if not has_tracks(video, must_read=True):
        return {}
    video_id = video.video_id
    peaks = db.session.get(TrackPeaks, video_id)
    if peaks is None:
        peaks = TrackPeaks(video_id=video_id, **_measure(_original(video)))
        _store(peaks)
    return peaks.silent()


class NoTrackFiles(Exception):
    """No Track files can be made of a Clip; the text is the reason, for people."""


def find_track_files_source(video):
    """The file to cut the Clip's Track files from: the one that plays as "Source", which is the
    crop of a trimmed Clip, else the original. NoTrackFiles when there is none: the Clip has no
    Tracks, its crop holds only the Mix (it was trimmed by an older Fireshare), or a trim is set
    and its crop isn't finished. Never the uncut original of a trimmed Clip."""
    if not has_tracks(video):
        raise NoTrackFiles('This Clip has no Tracks.')
    info, path = video.info, _original(video)
    crop = (Path(current_app.config['PROCESSED_DIRECTORY']) / 'derived' / video.video_id
            / f'{video.video_id}-cropped.mp4')
    # Any sign of a trim counts: `has_crop` comes only once the crop is cut, and a crop that
    # nobody wants any more can be left behind without it.
    if crop.exists() or (info and (info.has_crop or info.start_time is not None or info.end_time is not None)):
        if not (info and info.has_crop):
            raise NoTrackFiles('The trimmed file of this Clip is not ready.')
        path = crop
    try:
        if file_has_tracks(path, must_read=True):
            return path
    except RuntimeError as e:
        raise NoTrackFiles('The file of this Clip is missing or cannot be read.') from e
    raise NoTrackFiles('The trimmed file of this Clip holds only the Mix, because it was made before Fireshare '
                       'kept Tracks. Trim the Clip again to get its Tracks; its uncut source still has them.')


def forget(video_id):
    """Stage the deletion of a Clip's silent marks; the caller commits."""
    TrackPeaks.query.filter_by(video_id=video_id).delete()


# --- measuring ---------------------------------------------------------------------------

def _measure(path):
    """{track: peak in dBFS} over a whole file with Tracks."""
    graph = ';'.join(f'[0:a:{i}]volumedetect[{name}]' for i, name in enumerate(TRACKS, 1))
    outputs = [arg for name in TRACKS for arg in ('-map', f'[{name}]', '-f', 'null', '-')]
    proc = subprocess.run(['ffmpeg', '-nostdin', '-nostats', '-hide_banner', '-i', str(path),
                           '-filter_complex', graph, *outputs], capture_output=True, text=True, timeout=1800)
    if proc.returncode != 0:
        raise RuntimeError(f'ffmpeg could not measure the Tracks: {proc.stderr[-300:]}')
    peaks = dict.fromkeys(TRACKS, _NO_SOUND)  # a Track without a single sample has no line
    for i, peak in re.findall(r'Parsed_volumedetect_(\d+) .*?max_volume: (-?[\d.]+) dB', proc.stderr):
        name = TRACKS[int(i)]
        peaks[name] = max(float(peak), peaks[name])
    return peaks


def _store(peaks):
    """Keep a Clip's peaks, unless it was deleted while they were measured or somebody was faster."""
    columns = ('video_id', *TRACKS)
    values = sa.select(*(sa.literal(getattr(peaks, c)) for c in columns)).where(
        sa.exists().where(Video.video_id == peaks.video_id))
    db.session.execute(insert(TrackPeaks).from_select(columns, values).on_conflict_do_nothing())
    db.session.commit()


_lock = threading.Lock()
_waiting = []  # video ids; the first one is being measured
_failed = {}   # video id -> when, on the monotonic clock


def _measure_soon(video_id):
    """Measure a Clip on this process's one measuring thread."""
    app = current_app._get_current_object()
    with _lock:
        if video_id in _waiting or time.monotonic() - _failed.get(video_id, float('-inf')) < _RETRY_S:
            return
        _waiting.append(video_id)
        if len(_waiting) > 1:
            return
        try:
            threading.Thread(target=_work, args=(app,), daemon=True, name=_THREAD).start()
        except RuntimeError:  # the process is ending
            _waiting.clear()


def _work(app):
    while True:
        video_id, failed = _waiting[0], False
        try:
            with app.app_context():
                video = Video.query.filter_by(video_id=video_id).first()
                if video is not None:
                    silent_tracks(video)
        except Exception as e:
            failed = True
            logger.warning(f'Could not find out which Tracks of {video_id} are silent: {e}')
        with _lock:
            _waiting.pop(0)
            _failed.pop(video_id, None)
            if failed:
                _failed[video_id] = time.monotonic()
            if not _waiting:
                return
