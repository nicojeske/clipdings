"""ebur128: local ffmpeg loudness analysis -> time-coded loudness jumps.

The jumps are those of the Mix. On a Clip with Tracks each also says which `track` caused it."""
import re
import subprocess

from ...tracks import MIX, ON_THE_CLIPS_TIME, TRACKS, file_has_tracks, sound_args
from ..providers import Adapter
from ..registry import register_step

JUMP_LU = 8.0       # change in mean momentary loudness that counts as a jump
WINDOW_S = 1.0      # mean taken this long before and after a point
CLUSTER_GAP_S = 0.5  # hits closer than this are one jump
FLOOR_LU = -70.0    # ffmpeg reports -120 for digital silence
CAUSE_SHARE = 0.01  # a Track that changed less than this share of the biggest change is no cause

_LINE = re.compile(r't:\s*([\d.]+)\s.*?\bM:\s*(-?[\d.]+|-inf|nan)')


def parse_momentary(raw):
    """[(t, M)] from ffmpeg's ebur128 log; malformed lines are skipped."""
    out = []
    for line in (raw or '').splitlines():
        m = _LINE.search(line)
        if not m:
            continue
        try:
            t, loud = float(m.group(1)), float(m.group(2))
        except ValueError:
            continue
        if loud != loud:
            continue
        out.append((t, max(loud, FLOOR_LU)))
    return out


def _around(pts, t):
    """The readings in the WINDOW_S before and after t."""
    return [v for tt, v in pts if t - WINDOW_S <= tt < t], [v for tt, v in pts if t <= tt < t + WINDOW_S]


def _cause(t, delta, mix, tracks):
    """The Track that caused the jump at t: the one whose energy changed most in the jump's direction.
    Energy and not LU, because on a Track that was silent any sound is a huge step in LU. When no
    Track's energy went that way (a bang, then something steady: louder on average, with less energy),
    the one that changed most at all."""
    n_before, n_after = map(len, _around(mix, t))  # a Track may have no readings where it has no sound
    changes = {}
    for track, pts in tracks.items():
        before, after = (sum(10 ** (v / 10) for v in part) for part in _around(pts, t))
        changes[track] = (after / n_after - before / n_before) * (1 if delta > 0 else -1)
    cause, biggest = max(changes, key=changes.get), max(changes, key=lambda track: abs(changes[track]))
    return cause if changes[cause] > CAUSE_SHARE * abs(changes[biggest]) else biggest


def normalise(raw, tracks=None):
    """Loudness jumps: points where mean loudness over the next WINDOW_S differs from the
    previous WINDOW_S by >= JUMP_LU. Neighbouring hits are one jump, placed at the peak.
    `tracks`: {track: its log} on a Clip with Tracks; each jump then gets its `track`."""
    pts = parse_momentary(raw)
    tracks = {track: parse_momentary(log) for track, log in (tracks or {}).items()}
    hits = []
    for t, _ in pts:
        before, after = _around(pts, t)
        if not before or not after:
            continue
        delta = sum(after) / len(after) - sum(before) / len(before)
        if abs(delta) >= JUMP_LU:
            hits.append((t, delta))
    jumps, cluster = [], []
    for hit in hits + [None]:
        if cluster and (hit is None or hit[0] - cluster[-1][0] > CLUSTER_GAP_S):
            t, delta = max(cluster, key=lambda h: abs(h[1]))
            jumps.append({'t': round(t, 2), 'direction': 'up' if delta > 0 else 'down',
                          'delta_lu': round(delta, 1),
                          **({'track': _cause(t, delta, pts, tracks)} if tracks else {})})
            cluster = []
        if hit is not None:
            cluster.append(hit)
    return {'jumps': jumps}


def _measure(media_path, track=MIX):
    """ffmpeg's ebur128 log of the Mix or one Track."""
    meter = 'ebur128' if track == MIX else f'{ON_THE_CLIPS_TIME},ebur128'
    proc = subprocess.run(
        ['ffmpeg', '-nostats', '-hide_banner', '-i', str(media_path), *sound_args(media_path, track), '-vn',
         '-af', meter, '-f', 'null', '-'],
        capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f'ffmpeg ebur128 failed: {proc.stderr[-300:]}')
    return proc.stderr


class FfmpegEbur128(Adapter):
    provider = 'ffmpeg'
    model = 'ebur128'
    prompt_version = '1'

    def run(self, inp):
        raw = _measure(inp.media_path)
        output = normalise(raw)
        if output['jumps'] and file_has_tracks(inp.media_path):
            output = normalise(raw, {track: _measure(inp.media_path, track) for track in TRACKS})
        return raw, output


register_step('ebur128', prerequisites=(), adapter=FfmpegEbur128())
