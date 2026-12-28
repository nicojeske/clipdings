"""fireshare-lib fetch_tracks against the real app (seam 3)."""
import json
import time

import pytest

import fireshare_lib
from fireshare_lib import cli
from fireshare_lib.http import Client
from track_clips import heard, trim

TRACKS = ["game", "mic", "voice", "other"]


def cache_dir(home):
    return home / ".cache" / "fireshare-lib" / "videos"


@pytest.fixture
def tracks_clip(admin_client, make_tracks_clip):
    """tracks_clip(**options) -> video_id of an uploaded Clip with Tracks."""
    def make(name="tracks", **options):
        with make_tracks_clip(f"{name}.mp4", **options).open("rb") as f:
            assert admin_client.post("/api/upload", data={"file": (f, f"{name}.mp4")},
                                     content_type="multipart/form-data").status_code == 201
        videos = admin_client.get("/api/videos?sort=updated_at desc").get_json()["videos"]
        return next(v["video_id"] for v in videos if v["info"]["title"] == name)
    return make


def test_the_tracks_of_several_clips_are_fetched_into_the_cache(credentials, tracks_clip, isolated_home, capsys):
    ids = [tracks_clip("a", levels={"voice": None}), tracks_clip("b", color="blue")]
    assert cli.main(["fetch-tracks", *ids]) == 0
    out = json.loads(capsys.readouterr().out)
    assert [(r["id"], r["track"]) for r in out] == [(i, t) for i in ids for t in TRACKS]
    assert [heard(r["path"]) for r in out[:4]] == [["game"], ["mic"], [None], ["other"]]
    for r in out:
        assert r["path"] == str(cache_dir(isolated_home) / f"{r['id']}-{r['track']}.m4a")
        assert r["trim_offset"] == 0 and r["downloaded"] is True


def test_one_track_can_be_asked_for(credentials, tracks_clip, isolated_home, capsys):
    vid = tracks_clip()
    assert cli.main(["fetch-tracks", vid, "--track", "mic"]) == 0
    assert [r["track"] for r in json.loads(capsys.readouterr().out)] == ["mic"]
    assert [p.name for p in cache_dir(isolated_home).glob("*.m4a")] == [f"{vid}-mic.m4a"]
    with pytest.raises(fireshare_lib.FireshareLibError, match="mix"):
        fireshare_lib.fetch_tracks([vid], tracks=["mix"])


def test_the_second_time_they_come_from_the_cache_until_the_trim_changes(credentials, admin_client, tracks_clip):
    vid = tracks_clip(duration=4.0)
    first = fireshare_lib.fetch_tracks([vid])
    second = fireshare_lib.fetch_tracks([vid])
    assert [r["downloaded"] for r in second] == [False] * 4
    assert [r["path"] for r in second] == [r["path"] for r in first]
    trim(admin_client, vid, 1.5, 3.0)
    for downloaded in (True, False):  # the offset belongs to the file on disk, cached or not
        assert {(r["downloaded"], r["trim_offset"]) for r in fireshare_lib.fetch_tracks([vid])} == {(downloaded, 1.5)}


def test_the_first_request_is_answered_while_the_clip_is_being_transcoded(server_url, token, tracks_clip):
    from fireshare import util
    from fireshare_lib.config import Settings
    vid = tracks_clip()
    with util.video_lock(vid):  # held through a crop and all its transcodes
        started = time.monotonic()
        client = Client(Settings(url=server_url, token=token), timeout=10)
        assert len(fireshare_lib.fetch_tracks([vid], client=client)) == 4
    assert time.monotonic() - started < 10


def test_videos_and_track_files_are_pruned_and_counted(credentials, tracks_clip, isolated_home):
    vid = tracks_clip()
    fireshare_lib.fetch([vid], copy="source")
    fireshare_lib.fetch_tracks([vid])
    assert fireshare_lib.cache_prune()["removed"] == 5
    assert not list(cache_dir(isolated_home).iterdir())


def test_a_clip_without_tracks_fails_with_the_servers_reason(credentials, upload, capsys):
    vid = upload("plain")
    assert cli.main(["fetch-tracks", vid]) == 1
    err = capsys.readouterr().err
    assert vid in err and "no Tracks" in err
    assert cli.main(["fetch-tracks", "nope"]) == 1
    assert "not found" in capsys.readouterr().err


def test_an_older_fireshare_is_named_as_the_reason(app, credentials, upload):
    """Before the update there was neither the route nor `clip.tracks`."""
    from fireshare.library_api import context
    vid = upload("plain")
    assemble = context.clip_section
    app.view_functions["library_api.clip_track"] = lambda **_: ("<h1>Not Found</h1>", 404)
    context.SECTIONS["clip"] = lambda *a, **k: {k2: v for k2, v in assemble(*a, **k).items() if k2 != "tracks"}
    try:
        with pytest.raises(fireshare_lib.NotFoundError, match="Update the server"):
            fireshare_lib.fetch_tracks([vid])
    finally:
        context.SECTIONS["clip"] = assemble
