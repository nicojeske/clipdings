"""Clips with Tracks: recognising them, what a trim and every derived file keep, and the silent marks."""
import subprocess

import pytest

from conftest import MIGRATIONS, clip_context, mark_reviewed, run_enrichment
from test_library_video import set_info
from track_clips import NAMES, heard, save, streams_of, trim, wait_for_silent_marks

UNKNOWN = [{"name": n, "silent": None} for n in ("game", "mic", "voice", "other")]


def names(tracks):
    return [t["name"] for t in tracks]


def the_clip(client):
    videos = client.get("/api/videos?sort=updated_at desc").get_json()["videos"]
    assert len(videos) == 1
    return videos[0]["video_id"]


def upload(client, clip, url="/api/upload", headers=None):
    with clip.open("rb") as f:
        resp = client.post(url, data={"file": (f, clip.name)}, headers=headers, content_type="multipart/form-data")
    assert resp.status_code == 201, resp.get_data(as_text=True)


# --- recognising Tracks ------------------------------------------------------------------

def by_browser(app, admin_client, clip):
    upload(admin_client, clip)


def by_token(app, admin_client, clip):
    secret = admin_client.post("/api/account/upload-tokens", json={"name": "t"}).get_json()["token"]["secret"]
    upload(app.test_client(), clip, "/api/upload/token", {"Authorization": f"Bearer {secret}"})


def by_scanned_folder(app, admin_client, clip):
    from click.testing import CliRunner
    from fireshare.cli import cli
    folder = app.config["PATHS"]["video"] / "game"
    folder.mkdir(parents=True)
    (folder / clip.name).write_bytes(clip.read_bytes())
    result = CliRunner().invoke(cli, ["bulk-import"], catch_exceptions=False)
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize("arrive", [by_browser, by_token, by_scanned_folder])
def test_a_clip_with_tracks_is_recognised_however_it_arrives(app, admin_client, make_tracks_clip, arrive):
    arrive(app, admin_client, make_tracks_clip())
    tracks = clip_context(admin_client, the_clip(admin_client))["clip"]["tracks"]
    assert names(tracks) == ["game", "mic", "voice", "other"]


def details(client, vid):
    return client.get(f"/api/video/details/{vid}").get_json()


BROKEN = {
    "a missing stream": {"names": ("Mix", "Game", "Mic", "Voice")},
    "an extra stream": {"names": ("Mix", "Game", "Mic", "Voice", "Other", "More")},
    "another name": {"names": ("Mix", "Game", "Mic", "Friends", "Other")},
    "another spelling": {"names": ("mix", "game", "mic", "voice", "other")},
    "another order": {"names": ("Mix", "Mic", "Game", "Voice", "Other")},
    "another codec": {"codecs": {"voice": "libmp3lame"}},
    "another default": {"default": 1},
    "two defaults": {"default": (0, 1)},
}


@pytest.mark.parametrize("options", BROKEN.values(), ids=BROKEN)
def test_a_file_that_misses_the_contract_is_a_clip_without_tracks(app, admin_client, make_tracks_clip, options):
    clip = make_tracks_clip(**options)
    upload(admin_client, clip)
    vid = the_clip(admin_client)
    assert clip_context(admin_client, vid)["clip"]["tracks"] == []
    assert details(admin_client, vid)["tracks"] == []
    assert admin_client.get(f"/api/library/clips/{vid}/video?copy=source").data == clip.read_bytes()
    trim(admin_client, vid, 0.5, 1.5)
    assert len(heard(crop_of(app, vid))) == 1  # one sound, as ever


def test_an_ordinary_clip_has_an_empty_list(admin_client, upload_clip):
    vid = upload_clip("plain")
    assert clip_context(admin_client, vid)["clip"]["tracks"] == []
    assert details(admin_client, vid)["tracks"] == []


# --- a trim ------------------------------------------------------------------------------

def crop_of(app, vid):
    return app.config["PATHS"]["processed"] / "derived" / vid / f"{vid}-cropped.mp4"


@pytest.fixture
def tracks_clip(app, admin_client, make_tracks_clip):
    """tracks_clip(**options) -> video_id of an uploaded Clip with Tracks."""
    def make(**options):
        upload(admin_client, make_tracks_clip(**options))
        return the_clip(admin_client)
    return make


def test_a_trim_keeps_the_mix_and_all_tracks(app, admin_client, tracks_clip):
    vid = tracks_clip(duration=4.0)
    trim(admin_client, vid, 1.0, 3.0)
    crop = crop_of(app, vid)
    assert heard(crop) == ["mix", "game", "mic", "voice", "other"]
    audio = [s for s in streams_of(crop) if s["codec_type"] == "audio"]
    assert [s["tags"]["handler_name"] for s in audio] == list(NAMES)
    assert [s["disposition"]["default"] for s in audio] == [1, 0, 0, 0, 0]
    assert names(details(admin_client, vid)["tracks"]) == ["game", "mic", "voice", "other"]


def test_a_track_that_ended_before_the_cut_is_kept_as_silence(app, admin_client, tracks_clip):
    vid = tracks_clip(duration=6.0, lengths={"mic": 1.0})
    trim(admin_client, vid, 4.0, 5.5)
    crop = crop_of(app, vid)
    audio = [s["tags"]["handler_name"] for s in streams_of(crop) if s["codec_type"] == "audio"]
    assert audio == list(NAMES)
    assert heard(crop, start=0.1) == ["mix", "game", None, "voice", "other"]


# --- derived files and Enrichment inputs hold the Mix ------------------------------------

def derived_file(app, vid, name):
    return app.config["PATHS"]["processed"] / "derived" / vid / f"{vid}-{name}"


@pytest.fixture
def transcoding(monkeypatch, app):
    monkeypatch.setitem(app.config, "ENABLE_TRANSCODING", True)


@pytest.mark.parametrize("trimmed", [False, True], ids=["untrimmed", "trimmed"])
def test_transcodes_hold_the_mix(app, admin_client, tracks_clip, transcoding, trimmed):
    vid = tracks_clip(size="640x500")
    trim(admin_client, vid, *((0.5, 1.5) if trimmed else (None, None)))
    assert heard(derived_file(app, vid, "480p.mp4")) == ["mix"]


@pytest.mark.parametrize("trimmed", [False, True], ids=["untrimmed", "trimmed"])
def test_the_sdr_copy_holds_the_mix(app, admin_client, tracks_clip, trimmed):
    from fireshare import util
    if "zscale" not in util.ffmpeg_filters() or "tonemap" not in util.ffmpeg_filters():
        pytest.skip("this ffmpeg cannot tone map")
    vid = tracks_clip()
    set_info(app, vid, is_hdr=True)
    if trimmed:
        trim(admin_client, vid, 0.5, 1.5)
    save(admin_client, vid, tonemap="hable")
    assert details(admin_client, vid)["info"]["sdr_error"] is None
    assert heard(derived_file(app, vid, "sdr.mp4")) == ["mix"]


@pytest.mark.parametrize("trimmed", [False, True], ids=["untrimmed", "trimmed"])
def test_the_discord_preview_and_the_waveform_hold_the_mix(app, admin_client, tracks_clip, trimmed, tmp_path):
    from fireshare import discord_notify
    from fireshare.models import Video
    vid = tracks_clip()
    if trimmed:
        trim(admin_client, vid, 0.5, 1.5)
    with app.app_context():
        preview, _ = discord_notify.ensure_preview(Video.query.filter_by(video_id=vid).one(), {})
    assert heard(preview) == ["mix"]
    waveform = tmp_path / "waveform.mp3"
    waveform.write_bytes(admin_client.get(f"/api/video/audio?id={vid}").data)
    assert heard(waveform) == ["mix"]


def test_voices_and_gemini_hear_the_mix(app, admin_client, enrichment_keys, tracks_clip, scribe_client, embedder,
                                        gemini_client, monkeypatch):
    got = {}

    def spy(owner, method, name):
        original = getattr(owner, method)

        def spied(*args):
            got[name] = heard(next(a for a in args if str(a).endswith((".flac", ".wav", ".mp4"))))
            return original(*args)
        monkeypatch.setattr(owner, method, spied)

    scribe_client.on("voice").reply = {"words": []}  # no Crosstalk, which leaves no voice
    spy(embedder, "embed", "voices")
    spy(gemini_client, "complete", "gemini")
    vid = tracks_clip()
    run_enrichment(app)
    mark_reviewed(app, admin_client, vid)
    assert got == {"voices": ["mix"], "gemini": ["mix"]}
    steps = clip_context(admin_client, vid)["steps"]
    assert {name: s["status"] for name, s in steps.items()} == dict.fromkeys(steps, "done")


# --- silent marks ------------------------------------------------------------------------

def silent(tracks):
    return {t["name"]: t["silent"] for t in tracks}


@pytest.fixture
def before_the_update(app):
    """before_the_update(video_id): make the Clip one that was scanned by an older Fireshare."""
    def make(vid):
        from fireshare import db
        with app.app_context():
            db.session.execute(db.text("DELETE FROM track_peaks WHERE video_id = :v"), {"v": vid})
            db.session.commit()
    return make


@pytest.mark.parametrize("arrive", [by_browser, by_token, by_scanned_folder])
def test_silent_tracks_are_marked_after_the_scan_without_enrichment(app, admin_client, make_tracks_clip, arrive):
    arrive(app, admin_client, make_tracks_clip(levels={"voice": None}))
    vid = the_clip(admin_client)
    marks = {"game": False, "mic": False, "voice": True, "other": False}
    assert silent(clip_context(admin_client, vid)["clip"]["tracks"]) == marks
    assert silent(details(admin_client, vid)["tracks"]) == marks


def test_a_track_is_silent_when_it_never_gets_louder_than_about_minus_60_dbfs(admin_client, tracks_clip):
    vid = tracks_clip(duration=4.0, levels={"game": -66, "mic": -54}, lengths={"other": 0.3})
    assert silent(details(admin_client, vid)["tracks"]) == {"game": True, "mic": False, "voice": False, "other": False}


@pytest.mark.parametrize("read", [lambda c, vid: clip_context(c, vid)["clip"], details], ids=["context", "details"])
def test_a_clip_from_before_the_update_is_measured_when_it_is_first_read(admin_client, tracks_clip, before_the_update,
                                                                         read):
    vid = tracks_clip(levels={"other": None})
    before_the_update(vid)
    assert read(admin_client, vid)["tracks"] == UNKNOWN
    wait_for_silent_marks()
    assert silent(read(admin_client, vid)["tracks"]) == {"game": False, "mic": False, "voice": False, "other": True}


def test_the_marks_describe_the_original_of_a_trimmed_clip(admin_client, tracks_clip, before_the_update):
    vid = tracks_clip(duration=4.0, lengths={"mic": 0.5})
    before_the_update(vid)
    trim(admin_client, vid, 2.0, 3.0)
    details(admin_client, vid)
    wait_for_silent_marks()
    assert silent(details(admin_client, vid)["tracks"])["mic"] is False


def test_a_clip_whose_file_is_missing_stays_unknown(app, admin_client, tracks_clip, before_the_update):
    vid = tracks_clip()
    before_the_update(vid)
    file = next((app.config["PATHS"]["video"]).glob("**/*.mp4"))
    away = file.rename(file.with_suffix(".away"))
    assert details(admin_client, vid)["tracks"] == UNKNOWN
    wait_for_silent_marks()
    assert details(admin_client, vid)["tracks"] == UNKNOWN
    away.rename(file)


def rows(app, table="track_peaks"):
    from fireshare import db
    with app.app_context():
        return db.session.execute(db.text(f"SELECT count(*) FROM {table}")).scalar()


def test_the_marks_go_with_the_clip(app, admin_client, tracks_clip):
    vid = tracks_clip()
    assert rows(app) == 1
    assert admin_client.delete(f"/api/video/delete/{vid}").status_code == 200
    assert rows(app) == 0


def test_the_migration_runs_down_and_up(app, admin_client, tracks_clip):
    from flask_migrate import downgrade, upgrade
    vid = tracks_clip(levels={"game": None})
    with app.app_context():
        downgrade(directory=str(MIGRATIONS), revision="fork_017_lore_suggestions")
        upgrade(directory=str(MIGRATIONS))
    assert details(admin_client, vid)["tracks"] == UNKNOWN
    wait_for_silent_marks()
    assert silent(details(admin_client, vid)["tracks"])["game"] is True


# --- can Track files be made? ------------------------------------------------------------

def track_files_source(app, vid):
    from fireshare import tracks
    from fireshare.models import Video
    with app.app_context():
        return tracks.track_files_source(Video.query.filter_by(video_id=vid).one())


def test_track_files_come_from_the_file_that_plays(app, admin_client, tracks_clip):
    vid = tracks_clip()
    original = app.config["PATHS"]["processed"] / "video_links" / f"{vid}.mp4"
    assert track_files_source(app, vid) == original
    trim(admin_client, vid, 0.5, 1.5)
    assert track_files_source(app, vid) == crop_of(app, vid)
    trim(admin_client, vid, None, None)
    assert track_files_source(app, vid) == original


def test_a_clip_without_tracks_has_no_track_files(app, upload_clip):
    assert track_files_source(app, upload_clip("plain")) is None


def test_a_clip_trimmed_before_the_update_lists_its_tracks_but_has_no_track_files(app, admin_client, tracks_clip):
    vid = tracks_clip()
    trim(admin_client, vid, 0.5, 1.5)
    crop = crop_of(app, vid)
    crop.unlink()
    original = app.config["PATHS"]["processed"] / "video_links" / f"{vid}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.5", "-to", "1.5", "-i", str(original), "-c", "copy", str(crop)],
                   check=True)  # the cut an older Fireshare made
    assert heard(crop) == ["mix"]
    assert names(details(admin_client, vid)["tracks"]) == ["game", "mic", "voice", "other"]
    assert track_files_source(app, vid) is None
    trim(admin_client, vid, 0.5, 1.0)
    assert track_files_source(app, vid) == crop


def test_a_trim_that_is_saved_but_not_cut_yet_has_no_track_files(app, tracks_clip):
    vid = tracks_clip()
    set_info(app, vid, start_time=0.5)
    assert track_files_source(app, vid) is None


def test_a_crop_left_behind_by_a_removed_trim_has_no_track_files(app, admin_client, tracks_clip):
    vid = tracks_clip()
    trim(admin_client, vid, 0.5, 1.5)
    set_info(app, vid, has_crop=False, start_time=None, end_time=None)
    assert track_files_source(app, vid) is None


# --- before the scan has stored the streams ----------------------------------------------

def test_a_clip_whose_streams_are_not_stored_yet_is_read_from_its_file(app, admin_client, tracks_clip,
                                                                       before_the_update):
    from fireshare import tracks
    from fireshare.models import Video
    vid = tracks_clip(levels={"mic": None})
    before_the_update(vid)
    set_info(app, vid, info=None)
    assert names(clip_context(admin_client, vid)["clip"]["tracks"]) == ["game", "mic", "voice", "other"]
    wait_for_silent_marks()
    with app.app_context():
        assert tracks.silent_tracks(Video.query.filter_by(video_id=vid).one())["mic"] is True


def test_work_on_an_unreadable_clip_fails_instead_of_taking_it_for_one_without_tracks(app, tracks_clip):
    from fireshare import tracks
    from fireshare.models import Video
    vid = tracks_clip()
    set_info(app, vid, info=None)
    next((app.config["PATHS"]["video"]).glob("**/*.mp4")).unlink()
    with app.app_context(), pytest.raises(RuntimeError):
        tracks.silent_tracks(Video.query.filter_by(video_id=vid).one())
