"""Track files: one sound file per Track, for the player and for the library API."""
import os
import shutil
import subprocess
import threading
import time

import pytest
from werkzeug.security import generate_password_hash

from conftest import bearer, clip_context
from test_library_video import set_info
from test_tracks import crop_of, tracks_clip  # noqa: F401  (fixture)
from track_clips import heard, trim, write_tracks_clip

TRACKS = ("game", "mic", "voice", "other")


@pytest.fixture
def sound(tmp_path):
    """sound(response) -> the tones of the file it delivers."""
    def _sound(resp):
        assert resp.status_code == 200, resp.get_data(as_text=True)
        path = tmp_path / "answer.m4a"
        path.write_bytes(resp.data)
        return heard(path)
    return _sound


def held_back(tmp_path, monkeypatch, outputs):
    """Making files like `outputs` waits: `wait_for(n)` until n are being made, `go()` lets them (and all
    later ones) finish. An `ffmpeg` in front of the real one, which holds back only those."""
    folder = tmp_path / "slow"
    folder.mkdir()
    script = folder / "ffmpeg"
    script.write_text(f"""#!/bin/sh
for last; do :; done
case "$last" in {outputs})
  touch "{folder}/started.$$"
  while [ ! -e "{folder}/go" ]; do sleep 0.02; done;;
esac
exec {shutil.which("ffmpeg")} "$@"
""")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")

    class Maker:
        def wait_for(self, count):
            deadline = time.monotonic() + 20
            while len(list(folder.glob("started.*"))) < count:
                assert time.monotonic() < deadline, "nothing is being made"
                time.sleep(0.02)

        def go(self):
            (folder / "go").touch()

    return Maker()


@pytest.fixture
def slow_maker(tmp_path, monkeypatch):
    """Making a Track file waits, see `held_back`."""
    maker = held_back(tmp_path, monkeypatch, "*.m4a")
    yield maker
    maker.go()


@pytest.fixture
def slow_crop(tmp_path, monkeypatch):
    """Cutting a trim waits, see `held_back`."""
    maker = held_back(tmp_path, monkeypatch, "*-cropped.tmp.mp4")
    yield maker
    maker.go()


class Asked(threading.Thread):
    """A request on a thread of its own; `answer()` waits for its response."""

    def __init__(self, app, url):
        super().__init__(daemon=True)
        self.client, self.url, self.response = app.test_client(), url, None
        self.start()

    def run(self):
        self.response = self.client.get(self.url)

    def answer(self):
        self.join(30)
        assert self.response is not None, "no answer"
        return self.response


def track_files(app, vid):
    folder = app.config["PATHS"]["processed"] / "derived" / vid
    return sorted(p.name for p in folder.glob("*.m4a*"))


def length(app, resp, tmp_path):
    """Seconds of sound in a delivered Track file."""
    from fireshare import util
    path = tmp_path / "length.m4a"
    path.write_bytes(resp.data)
    return util.get_video_duration(path)


def player_url(vid, track="mic"):
    return f"/api/video/{vid}/tracks/{track}"


def library_url(vid, track="mic"):
    return f"/api/library/clips/{vid}/tracks/{track}"


def cut_like_an_older_fireshare(app, vid, start, end):
    """Replace the crop by one with only the Mix, as a Clip has that was trimmed before the update."""
    original = app.config["PATHS"]["processed"] / "video_links" / f"{vid}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-to", str(end), "-i", str(original),
                    "-c", "copy", str(crop_of(app, vid))], check=True)


# --- the player's route ------------------------------------------------------------------

def test_each_track_file_holds_its_own_track(admin_client, tracks_clip, sound):
    vid = tracks_clip()
    assert [sound(admin_client.get(player_url(vid, t))) for t in TRACKS] == [[t] for t in TRACKS]
    trim(admin_client, vid, 0.5, 1.5)
    assert [sound(admin_client.get(player_url(vid, t))) for t in TRACKS] == [[t] for t in TRACKS]


def test_a_track_file_always_belongs_to_the_trim_of_now(app, admin_client, tracks_clip, tmp_path):
    vid = tracks_clip(duration=6.0)
    seconds = lambda: length(app, admin_client.get(player_url(vid)), tmp_path)  # noqa: E731
    assert seconds() == pytest.approx(6, abs=0.1)
    trim(admin_client, vid, 1.0, 5.0)
    assert track_files(app, vid) == []  # the old one is gone before anybody asks again
    assert seconds() == pytest.approx(4, abs=0.1)
    trim(admin_client, vid, 1.0, 3.0)
    assert track_files(app, vid) == []
    assert seconds() == pytest.approx(2, abs=0.1)
    trim(admin_client, vid, None, None)
    assert track_files(app, vid) == []
    assert seconds() == pytest.approx(6, abs=0.1)


@pytest.mark.parametrize("before,after,seconds", [
    ((None, None), (1.0, 5.0), 4), ((1.0, 5.0), (1.0, 3.0), 2), ((1.0, 5.0), (None, None), 6)],
    ids=["a new trim", "another trim", "no trim any more"])
def test_a_trim_that_changes_while_a_track_file_is_made(app, admin_client, tracks_clip, slow_maker, tmp_path,
                                                        before, after, seconds):
    vid = tracks_clip(duration=6.0)
    trim(admin_client, vid, *before)
    asked = Asked(app, player_url(vid))
    slow_maker.wait_for(1)
    trim(admin_client, vid, *after)
    slow_maker.go()
    assert length(app, asked.answer(), tmp_path) == pytest.approx(seconds, abs=0.1)
    assert len(track_files(app, vid)) == 1  # nothing is left of the old one


def test_a_clip_deleted_while_a_track_file_is_made_leaves_nothing(app, admin_client, tracks_clip, slow_maker):
    vid = tracks_clip()
    asked = Asked(app, player_url(vid))
    slow_maker.wait_for(1)
    assert admin_client.delete(f"/api/video/delete/{vid}").status_code == 200
    slow_maker.go()
    assert asked.answer().status_code == 404
    assert not (app.config["PATHS"]["processed"] / "derived" / vid).exists()


def test_two_first_requests_at_once_both_get_a_whole_file(app, tracks_clip, slow_maker, sound):
    vid = tracks_clip()
    both = [Asked(app, player_url(vid)) for _ in range(2)]
    slow_maker.wait_for(2)
    slow_maker.go()
    assert [sound(asked.answer()) for asked in both] == [["mic"], ["mic"]]
    assert len(track_files(app, vid)) == 1


def test_a_trim_just_saved_never_gets_a_track_file_of_the_old_crop(app, admin_client, tracks_clip, monkeypatch):
    """The moment between saving the new times and deleting the old crop."""
    from fireshare.api import video as video_routes
    vid = tracks_clip(duration=4.0)
    trim(admin_client, vid, 1.0, 3.0)
    answers, reset = [], video_routes._reset_derived_videos

    def ask_first(*args, **kwargs):
        if not answers:
            answers.append(Asked(app, player_url(vid)).answer())
        reset(*args, **kwargs)

    monkeypatch.setattr(video_routes, "_reset_derived_videos", ask_first)
    trim(admin_client, vid, 2.0, 3.0)
    assert [a.status_code for a in answers] == [404]


@pytest.mark.parametrize("trims", [[(1.0, 5.0)], [(1.0, 5.0), (1.0, 3.0)]], ids=["one trim", "a second trim"])
def test_a_tone_map_change_while_a_trim_is_cut_leaves_a_clip_with_track_files_of_the_last_trim(
        app, admin_client, tracks_clip, slow_crop, tmp_path, trims):
    vid = tracks_clip(duration=6.0)
    set_info(app, vid, is_hdr=True)
    before = set(threading.enumerate())
    for start, end in trims:
        assert admin_client.put(f"/api/video/details/{vid}", json={"start_time": start, "end_time": end}).status_code == 201
        slow_crop.wait_for(1)
    assert admin_client.put(f"/api/video/details/{vid}", json={"tonemap": "hable"}).status_code == 201
    slow_crop.go()
    for thread in set(threading.enumerate()) - before:
        thread.join(60)
    resp = admin_client.get(player_url(vid))
    assert resp.status_code == 200, resp.get_data(as_text=True)
    start, end = trims[-1]
    assert length(app, resp, tmp_path) == pytest.approx(end - start, abs=0.1)
    from fireshare import util
    assert util.get_video_duration(crop_of(app, vid)) == pytest.approx(end - start, abs=0.5)  # a stream copy of older ffmpeg runs 0.33 s over


def test_a_trim_that_is_not_cut_yet_gets_no_track_file(app, admin_client, tracks_clip):
    vid = tracks_clip()
    set_info(app, vid, start_time=0.5)
    for url in (player_url(vid), library_url(vid)):
        resp = admin_client.get(url)
        assert resp.status_code == 404 and "not ready" in resp.get_json()["error"]
    assert track_files(app, vid) == []


@pytest.mark.parametrize("remove", ["delete", "bulk-delete", "reset", "bulk-remove-crop"])
def test_track_files_go_with_the_clip_and_with_the_trim(app, admin_client, tracks_clip, remove):
    vid = tracks_clip()
    trim(admin_client, vid, 0.5, 1.5)
    for track in TRACKS:
        assert admin_client.get(player_url(vid, track)).status_code == 200
    assert len(track_files(app, vid)) == 4
    if remove == "delete":
        resp = admin_client.delete(f"/api/video/delete/{vid}")
    elif remove == "reset":
        resp = admin_client.post("/api/admin/reset-database", json={"videos": True})
    else:
        resp = admin_client.post(f"/api/admin/files/{remove}", json={"video_ids": [vid]})
    assert resp.status_code == 200, resp.get_data(as_text=True)
    assert track_files(app, vid) == []


def test_a_clip_whose_file_was_replaced_gets_new_track_files(app, admin_client, tracks_clip, tmp_path):
    vid = tracks_clip(duration=2.0)
    before = admin_client.get(player_url(vid)).headers["ETag"]
    original = (app.config["PATHS"]["processed"] / "video_links" / f"{vid}.mp4").resolve()
    write_tracks_clip(original, duration=3.0)
    resp = admin_client.get(player_url(vid))
    assert resp.headers["ETag"] != before
    assert length(app, resp, tmp_path) == pytest.approx(3, abs=0.1)
    assert len(track_files(app, vid)) == 1


def test_a_track_that_ended_before_the_cut_is_still_delivered(admin_client, tracks_clip):
    vid = tracks_clip(duration=4.0, lengths={"mic": 1.0})
    trim(admin_client, vid, 2.0, 4.0)
    assert admin_client.get(player_url(vid)).status_code == 200


def test_the_answer_is_a_file_a_browser_can_seek_in_and_has_to_revalidate(client, tracks_clip):
    vid = tracks_clip()
    head = client.head(player_url(vid))
    whole = client.get(player_url(vid))
    assert head.status_code == 200 and head.headers["Content-Length"] == str(len(whole.data))
    assert whole.mimetype == "audio/mp4"
    assert whole.headers["Cache-Control"] == "no-cache" and whole.headers["Accept-Ranges"] == "bytes"
    part = client.get(player_url(vid), headers={"Range": "bytes=10-19"})
    assert part.status_code == 206 and part.data == whole.data[10:20]
    again = client.get(player_url(vid), headers={"If-None-Match": whole.headers["ETag"]})
    assert again.status_code == 304


def test_the_media_password_guards_the_track_files(app, client, user_client, tracks_clip):
    vid = tracks_clip()
    assert client.get(player_url(vid)).status_code == 200  # whoever may watch it, signed in or not
    set_info(app, vid, password_hash=generate_password_hash("pw"))
    assert client.get(player_url(vid)).status_code == 403
    assert client.head(player_url(vid)).status_code == 403
    assert user_client.get(player_url(vid)).status_code == 200  # accounts don't need it, as for the video
    assert client.post(f"/api/video/{vid}/unlock", json={"password": "pw"}).status_code == 200
    assert client.get(player_url(vid)).status_code == 200


def test_a_clip_without_tracks_and_an_unknown_one_say_why(client, upload_clip):
    assert "no Tracks" in client.get(player_url(upload_clip("plain"))).get_json()["error"]
    for url in (player_url("nope"), player_url("nope", "mix")):
        assert client.get(url).status_code == 404


def test_the_details_say_whether_track_files_can_be_made(app, admin_client, client, tracks_clip, upload_clip):
    def can(vid):
        return client.get(f"/api/video/details/{vid}").get_json()["track_files"]
    vid = tracks_clip()
    assert can(vid) is True
    set_info(app, vid, start_time=0.5)
    assert can(vid) is False
    trim(admin_client, vid, 0.5, 1.5)
    assert can(vid) is True
    cut_like_an_older_fireshare(app, vid, 0.5, 1.5)
    assert can(vid) is False
    assert can(upload_clip("plain")) is False


# --- the library API ---------------------------------------------------------------------

OFFSET = "X-Fireshare-Trim-Offset"


def test_the_library_delivers_the_same_file_with_the_trim_offset(admin_client, client, mint, tracks_clip, sound):
    vid, headers = tracks_clip(duration=4.0, levels={"voice": None}), bearer(mint()["secret"])
    for track, tone in zip(TRACKS, ["game", "mic", None, "other"]):  # a silent Track is served too
        resp = client.get(library_url(vid, track), headers=headers)
        assert sound(resp) == [tone]
        assert resp.headers[OFFSET] == "0" and resp.headers["Cache-Control"] == "no-cache"
    trim(admin_client, vid, 1.5, 3.0)
    head = client.head(library_url(vid), headers=headers)
    whole = client.get(library_url(vid), headers=headers)
    part = client.get(library_url(vid), headers={**headers, "Range": "bytes=10-19"})
    assert [r.headers[OFFSET] for r in (head, whole, part)] == ["1.5"] * 3
    assert sound(whole) == ["mic"] and whole.mimetype == "audio/mp4"
    assert head.headers["ETag"] == whole.headers["ETag"]
    assert head.headers["Content-Length"] == str(len(whole.data))
    assert part.status_code == 206 and part.data == whole.data[10:20]
    assert client.get(player_url(vid)).data == whole.data
    trim(admin_client, vid, None, 2.0)
    assert client.get(library_url(vid), headers=headers).headers[OFFSET] == "0"


def test_the_library_names_the_reason_for_a_404(app, admin_client, tracks_clip, upload_clip):
    def reason(vid, track="mic"):
        resp = admin_client.get(library_url(vid, track))
        assert resp.status_code == 404 and OFFSET not in resp.headers
        return resp.get_json()["error"]
    vid = tracks_clip()
    assert "Unknown Track" in reason(vid, "mix")
    trim(admin_client, vid, 0.5, 1.5)
    cut_like_an_older_fireshare(app, vid, 0.5, 1.5)
    assert "only the Mix" in reason(vid)
    assert [t["name"] for t in clip_context(admin_client, vid)["clip"]["tracks"]] == list(TRACKS)
    assert "no Tracks" in reason(upload_clip("plain"))
    assert reason("nope") == "Clip not found"


def test_a_clip_trimmed_before_the_update_delivers_its_tracks_after_a_new_trim(app, admin_client, tracks_clip, sound):
    vid = tracks_clip()
    trim(admin_client, vid, 0.5, 1.5)
    cut_like_an_older_fireshare(app, vid, 0.5, 1.5)
    assert admin_client.get(player_url(vid)).status_code == 404
    trim(admin_client, vid, 0.5, 1.5)
    assert sound(admin_client.get(player_url(vid))) == ["mic"]


def test_only_a_library_token_or_an_admin_gets_them_and_the_media_password_doesnt_matter(
        app, client, user_client, mint, tracks_clip):
    vid = tracks_clip()
    set_info(app, vid, password_hash=generate_password_hash("pw"))
    assert client.get(library_url(vid)).status_code == 401
    assert user_client.get(library_url(vid)).status_code == 403
    token = bearer(mint()["secret"])
    for version in ("0.1.0", "0.4.0"):
        assert client.get(library_url(vid), headers={**token, "X-Fireshare-Client-Version": version}).status_code == 200
