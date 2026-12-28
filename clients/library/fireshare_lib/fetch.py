"""`fetch`, `fetch_tracks` and `cache prune`: files of Clips cached under ~/.cache/fireshare-lib/videos.

A cached file `<id>-<copy>.mp4` or `<id>-<track>.m4a` has a sidecar `.json` of the same name
(etag, size). Each fetch asks the server with HEAD first; the file is re-downloaded only when ETag or size differ.
The trim offset always comes from the response for the file actually on disk: the GET that
downloaded it, or the HEAD that confirmed the cached copy is still current.
"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import load_settings
from .errors import FireshareLibError, NotFoundError
from .http import Client

OFFSET_HEADER = "X-Fireshare-Trim-Offset"
COPIES = ("preview", "source")
TRACKS = ("game", "mic", "voice", "other")  # in the order of the file
MAX_PARALLEL = 4


def cache_root() -> Path:
    return Path.home() / ".cache" / "fireshare-lib" / "videos"


def _offset(resp):
    raw = resp.headers.get(OFFSET_HEADER, "0")
    try:
        value = float(raw)
    except ValueError:
        raise FireshareLibError(f"Server sent a bad {OFFSET_HEADER}: {raw!r}")
    return int(value) if value.is_integer() else value


def _fetch_file(client: Client, api: str, params, name: str, suffix: str) -> dict:
    """Bring one file of the server into the cache as `<name><suffix>`, unless it is there already."""
    root = cache_root()
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{name}{suffix}"
    meta_path = root / f"{name}.json"

    try:
        head = client.request(api, params=params, method="HEAD")
    except NotFoundError:
        # An answer to HEAD has no body: the GET below gets the same 404 with the server's reason.
        head = None
    if head is not None:
        etag, size = head.headers.get("ETag"), head.headers.get("Content-Length")
        if path.exists() and meta_path.exists() and etag and size:
            try:
                meta = json.loads(meta_path.read_text())
            except ValueError:
                meta = {}
            if meta.get("etag") == etag and meta.get("size") == int(size) \
                    and path.stat().st_size == int(size):
                return {"path": str(path), "trim_offset": _offset(head), "downloaded": False}

    tmp = root / f".{name}.{os.getpid()}.part"
    resp = client.request(api, params=params, stream=True)
    try:
        with open(tmp, "wb") as f:
            for chunk in resp.iter_content(1 << 20):
                f.write(chunk)
    finally:
        resp.close()
    # Validators and offset come from the GET itself: the file may have changed since the HEAD.
    meta = {"etag": resp.headers.get("ETag"), "size": tmp.stat().st_size}
    os.replace(tmp, path)
    meta_path.write_text(json.dumps(meta))
    return {"path": str(path), "trim_offset": _offset(resp), "downloaded": True}


def _fetch_one(client: Client, video_id: str, copy: str) -> dict:
    return {"id": video_id, "copy": copy,
            **_fetch_file(client, f"/clips/{video_id}/video", {"copy": copy}, f"{video_id}-{copy}", ".mp4")}


def _fetch_track(client: Client, video_id: str, track: str) -> dict:
    try:
        file = _fetch_file(client, f"/clips/{video_id}/tracks/{track}", None, f"{video_id}-{track}", ".m4a")
    except NotFoundError as e:
        # A Fireshare that doesn't know Tracks has no such route; its Clip Context has no `tracks`.
        if "tracks" not in client.get_json(f"/clips/{video_id}/context")["clip"]:
            raise NotFoundError("This Fireshare server doesn't know Tracks yet. Update the server.") from e
        raise NotFoundError(f"{video_id}: {e}") from e
    return {"id": video_id, "track": track, **file}


def _parallel(function, items) -> list:
    with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(items))) as pool:
        return list(pool.map(lambda item: function(*item), items))


def fetch(ids, copy: str = "preview", client: Client | None = None) -> list:
    """Download Clips in parallel into the cache; returns `[{id, copy, path, trim_offset, downloaded}]`.

    `trim_offset` is the source second at which the file's time 0 sits (map source time t to
    file time `t - trim_offset`). Results keep the order of `ids`.
    """
    if copy not in COPIES:
        raise FireshareLibError(f'copy must be one of {", ".join(COPIES)}')
    ids = list(dict.fromkeys(ids))
    if not ids:
        return []
    client = client or Client(load_settings())
    return _parallel(_fetch_one, [(client, i, copy) for i in ids])


def fetch_tracks(ids, tracks=None, client: Client | None = None) -> list:
    """Download the sound of the Clips' Tracks into the cache, one .m4a per Track; returns
    `[{id, track, path, trim_offset, downloaded}]`, Clip by Clip in the order of `ids`.

    `tracks`: some of `TRACKS`, all four by default; silent ones are delivered too. `trim_offset`
    is that of `fetch`: the source second at which the file's time 0 sits. NotFoundError with the
    server's reason for a Clip whose Tracks can't be had: it has none, or it was trimmed before
    Fireshare kept them (its video with `copy="source"` still holds them then).
    """
    tracks = TRACKS if tracks is None else list(dict.fromkeys(tracks))
    if unknown := [t for t in tracks if t not in TRACKS]:
        raise FireshareLibError(f'unknown Track {unknown[0]!r}: must be one of {", ".join(TRACKS)}')
    wanted = [(i, t) for i in dict.fromkeys(ids) for t in tracks]
    if not wanted:
        return []
    client = client or Client(load_settings())
    return _parallel(_fetch_track, [(client, i, t) for i, t in wanted])


def cache_prune() -> dict:
    """Delete every cached video and Track file; returns `{removed, path}` (removed counts both)."""
    root = cache_root()
    removed = 0
    if root.is_dir():
        for p in root.iterdir():
            if p.is_file():
                if p.suffix in (".mp4", ".m4a"):
                    removed += 1
                p.unlink()
    return {"removed": removed, "path": str(root)}
