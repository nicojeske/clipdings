"""Generated clips with Tracks, and which Track's tone a file holds.

Every audio stream plays a tone of its own, so a crop, a Track file, a voice sample or a speech
request shows where its sound came from:

    clip = make_tracks_clip("a.mp4", levels={"voice": None})   # fixture; a silent Voice Track
    heard(clip) == ["mix", "game", "mic", None, "other"]       # one entry per audio stream
"""
import json
import math
import struct
import subprocess
import threading

# The contract's stream names in the file's order, and the tone (Hz) of each stream. None is a
# multiple of another, so that no tone is mistaken for another one's overtone.
NAMES = ("Mix", "Game", "Mic", "Voice", "Other")
TONES = {"mix": 440, "game": 700, "mic": 1000, "voice": 1700, "other": 2300}

LEVEL = -18.0       # dBFS, the peak of every tone unless `levels` says otherwise
SILENT_BELOW = -80  # dBFS; what `heard` takes for silence, far below any tone made here
_RATE = 8000
HDR10 = ["-x264-params", "colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc"]


def write_tracks_clip(path, duration=2.0, color="red", size="160x120", levels=None, lengths=None, starts=None,
                      sounds=None, names=NAMES, codecs=None, default=0, hdr=False):
    """Write a small mp4 with one audio stream per entry of `names`, in that order. By default it has Tracks.

    `levels`: {track: peak in dBFS, None for digital silence}; `lengths`: {track: seconds} for a
    Track that ends early; `starts`: {track: seconds} for one that starts late; `sounds`: {track:
    [(start, end)]} for one that is silent outside these seconds, or [(start, end, peak in dBFS)]
    for one that changes its level; `codecs`: {track: ffmpeg encoder}
    (AAC otherwise); `default`: the positions of the streams marked default (an int or several). A
    name that is no Track's plays the tone of its position. `hdr`: tag the picture as HDR10. Vary
    `color` so that two clips differ in bytes.
    """
    levels, lengths, starts, sounds, codecs = (given or {} for given in (levels, lengths, starts, sounds, codecs))
    defaults = {default} if isinstance(default, int) else set(default)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s={size}:r=15:d={duration}"]
    maps, options = ["-map", "0:v"], []
    for i, name in enumerate(names):
        track = name.lower()
        tone = TONES.get(track) or list(TONES.values())[i % len(TONES)]
        level, length = levels.get(track, LEVEL), lengths.get(track, duration)
        loud = "+".join(f"{_amplitude(*(peak or [level]))}*between(t\\,{start}\\,{end})"
                        for start, end, *peak in sounds.get(track, [(0, duration)])) or "0"
        cmd += ["-itsoffset", str(starts.get(track, 0)), "-f", "lavfi", "-i",
                f"aevalsrc=sin(2*PI*{tone}*t)*({loud}):s=44100:d={length}"]
        maps += ["-map", f"{i + 1}:a"]
        options += [f"-c:a:{i}", codecs.get(track, "aac"), f"-metadata:s:a:{i}", f"handler_name={name}",
                    f"-disposition:a:{i}", "default" if i in defaults else "0"]
    subprocess.run([*cmd, *maps, "-c:v", "libx264", "-g", "15", "-pix_fmt", "yuv420p", *(HDR10 if hdr else []),
                    *options, str(path)], check=True)
    return path


def _amplitude(peak):
    return 0 if peak is None else 10 ** (peak / 20)


def heard(path, start=None, length=None):
    """The name of the tone in each audio stream of a file, None for a silent one, optionally only
    in `length` seconds from `start`. For a file with one sound: `heard(path) == ["mix"]`."""
    count = sum(s["codec_type"] == "audio" for s in streams_of(path))
    return [_tone(_samples(path, i, start, length)) for i in range(count)]


def _samples(path, stream, start, length):
    cut = [*(["-ss", str(start)] if start is not None else []), *(["-t", str(length)] if length is not None else [])]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), *cut, "-map", f"0:a:{stream}", "-ac", "1",
                          "-ar", str(_RATE), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return struct.unpack(f"<{len(raw) // 4}f", raw)


def _tone(samples):
    samples = samples[:4 * _RATE]
    if not samples or max(map(abs, samples)) < 10 ** (SILENT_BELOW / 20):
        return None
    return max(TONES, key=lambda name: _strength(samples, TONES[name]))


def _strength(samples, freq):
    """How much of one frequency there is (Goertzel)."""
    k = 2 * math.cos(2 * math.pi * freq / _RATE)
    a = b = 0.0
    for x in samples:
        a, b = x + k * a - b, a
    return a * a + b * b - k * a * b


def streams_of(path):
    """ffprobe's streams of a file."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream", "-of", "json", str(path)],
                         capture_output=True, check=True).stdout
    return json.loads(out)["streams"]


def save(client, video_id, **fields):
    """Save the Clip's details and wait until the files that this makes are there."""
    before = set(threading.enumerate())
    resp = client.put(f"/api/video/details/{video_id}", json=fields)
    assert resp.status_code == 201, resp.get_data(as_text=True)
    for thread in set(threading.enumerate()) - before:
        thread.join(60)


def trim(client, video_id, start, end):
    """Save a trim (None, None removes it) and wait until the Clip's files are made again."""
    save(client, video_id, start_time=start, end_time=end)


def wait_for_silent_marks():
    """Wait for the background measuring that reading a Clip without silent marks started."""
    for thread in threading.enumerate():
        if thread.name == "track-peaks":
            thread.join(60)
