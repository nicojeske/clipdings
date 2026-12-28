"""What a Correction was made from: the Tracks or the Mix. A Clip can be transcribed again while an
editor is open with the old Transcript, so the scribe step doesn't know it. Everything goes through HTTP
and the runner; only the models are faked."""
import pytest

from conftest import clip_context, confirm_speaker, mark_reviewed, run_enrichment, speakers_of
from test_corrections import CORRECTION
from test_mic_speaker import recorded  # noqa: F401  (a fixture)
from test_track_sources import voices  # noqa: F401  (a fixture)
from test_track_transcripts import (  # noqa: F401  (fixtures)
    rerun_scribe, transcribed, transcribed_from_the_mix, word, words_of)
from test_tracks import tracks_clip  # noqa: F401  (a fixture)

MIX_WORDS = [word("Hallo", 0.1, 0.4), word("Tach", 0.8, 1.1, speaker=1)]


@pytest.fixture
def on_the_mix(transcribed_from_the_mix):  # noqa: F811
    """A Clip with Tracks, transcribed before the update."""
    return transcribed_from_the_mix(MIX_WORDS)


@pytest.fixture
def from_the_tracks(app, admin_client, scribe_client):
    """from_the_tracks(vid): the Clip is transcribed again, from its Tracks now, with the same words."""
    def again(vid):
        scribe_client.on("mic").reply = {"words": [word("Hallo", 0.1, 0.4)]}
        scribe_client.on("voice").reply = {"words": [word("Tach", 0.8, 1.1)]}
        rerun_scribe(app, admin_client, vid)
    return again


def transcript(client, vid):
    return clip_context(client, vid)["transcript"]


def start(client, vid, seen, **stated):
    """An editor that loaded the automatic Transcript `seen` saves its words."""
    return client.put(CORRECTION.format(vid), json={
        "extends": None, "revision": None, "persons": {}, "words": seen["words"], **stated})


def test_a_save_made_on_an_older_transcription_is_refused(admin_client, on_the_mix, from_the_tracks):
    seen = transcript(admin_client, on_the_mix)
    from_the_tracks(on_the_mix)
    resp = start(admin_client, on_the_mix, seen, transcription=seen["transcription"])
    assert (resp.status_code, resp.get_json()["code"]) == (409, "transcript_outdated")
    now = transcript(admin_client, on_the_mix)
    assert (now["correction"], now["made_from"]) == (None, "tracks")
    assert start(admin_client, on_the_mix, now, transcription=now["transcription"]).status_code == 201


def test_a_client_that_doesnt_say_what_it_loaded_never_passes_the_mix_off_as_the_tracks(
        app, admin_client, on_the_mix, from_the_tracks, voices, gemini_client, person):  # noqa: F811
    seen = transcript(admin_client, on_the_mix)
    from_the_tracks(on_the_mix)
    confirm_speaker(admin_client, on_the_mix, "speaker_1", person("ben")["id"])  # the Voice Track's
    resp = start(admin_client, on_the_mix, seen)
    assert resp.status_code == 201 and "kept_persons" not in resp.get_json()
    now = transcript(admin_client, on_the_mix)
    assert (now["made_from"], words_of(admin_client, on_the_mix)) == (
        "mix", [("speaker_0", "Hallo", 0.1, 0.4), ("speaker_1", "Tach", 0.8, 1.1)])
    voices.clear()
    mark_reviewed(app, admin_client, on_the_mix)
    assert voices == {"speaker_0": [(0.1, 0.4, "mix")], "speaker_1": [(0.8, 1.1, "mix")]}
    assert "Who is who" not in gemini_client.calls[-1]["prompt"]


@pytest.mark.parametrize("transcription", ["stated", "not stated"])
def test_a_save_while_the_clip_is_transcribed_again_stays_from_the_mix(
        app, admin_client, on_the_mix, from_the_tracks, scribe_client, monkeypatch, transcription):
    seen = transcript(admin_client, on_the_mix)
    stated = {"transcription": seen["transcription"]} if transcription == "stated" else {}
    answers, transcribe = [], scribe_client.transcribe

    def save_first(*args, **options):
        if not answers:
            answers.append(start(admin_client, on_the_mix, seen, **stated))
        return transcribe(*args, **options)
    monkeypatch.setattr(scribe_client, "transcribe", save_first)
    from_the_tracks(on_the_mix)
    assert [resp.status_code for resp in answers] == [201]
    now = transcript(admin_client, on_the_mix)
    assert (now["made_from"], [s["label"] for s in now["speakers"]]) == ("mix", ["speaker_0", "speaker_1"])


@pytest.mark.parametrize("options, mic, voice, label", [
    ({}, [word("Hallo", 0.1, 0.4)], [word("Tach", 0.8, 1.1)], "mic"),
    ({"levels": {"mic": None}}, [], [word("Tach", 0.8, 1.1)], "speaker_1")], ids=["mic heard", "mic silent"])
def test_a_client_that_doesnt_say_what_it_loaded_can_correct_a_transcript_from_the_tracks(
        admin_client, transcribed, options, mic, voice, label):  # noqa: F811
    vid = transcribed(mic=mic, voice=voice, **options)
    seen = transcript(admin_client, vid)
    seen["words"][0]["text"] = "Hey"
    assert start(admin_client, vid, seen).status_code == 201
    now = transcript(admin_client, vid)
    assert (now["made_from"], now["words"][0]["text"], now["words"][0]["speaker"]) == ("tracks", "Hey", label)


def test_reverting_a_correction_of_an_older_transcription_doesnt_mix_up_the_speakers(
        app, admin_client, on_the_mix, from_the_tracks, person):
    """In the Mix speaker_1 is Ben; after the revert the Voice Track's speaker_1 has to be who says his words."""
    ana, ben = person("ana"), person("ben")
    seen = transcript(admin_client, on_the_mix)
    from_the_tracks(on_the_mix)
    seen["words"][0]["speaker"], seen["words"][1]["speaker"] = "speaker_1", "speaker_0"
    start(admin_client, on_the_mix, seen, persons={"speaker_1": ana["id"], "speaker_0": ben["id"]})
    mark_reviewed(app, admin_client, on_the_mix)
    assert admin_client.delete(CORRECTION.format(on_the_mix)).status_code == 204
    assert {label: s["name"] for label, s in speakers_of(admin_client, on_the_mix).items()} == {
        "mic": None, "speaker_1": "ben"}
    run_enrichment(app)
    assert {label: (s["name"], s["has_voice"]) for label, s in speakers_of(admin_client, on_the_mix).items()} == {
        "mic": (None, True), "speaker_1": ("ben", True)}


def test_no_voice_of_the_new_transcription_is_suggested_for_a_speaker_of_the_old_one(
        app, admin_client, on_the_mix, from_the_tracks, embedder, person):
    from fireshare.speakers import service
    ben = person("ben")
    embedder.vectors = {"mic": [1, 0, 0, 0], "speaker_1": [0, 1, 0, 0]}
    with app.app_context():
        from fireshare import db
        service.add_sample(ben["id"], [0, 1, 0, 0], origin="seed")
        db.session.commit()
    seen = transcript(admin_client, on_the_mix)
    from_the_tracks(on_the_mix)
    assert speakers_of(admin_client, on_the_mix)["speaker_1"]["name"] == "ben"
    start(admin_client, on_the_mix, seen)
    assert {s["status"] for s in speakers_of(admin_client, on_the_mix).values()} == {"anonymous"}


def test_a_correction_of_the_tracks_stays_one_when_the_clip_is_later_heard_by_its_mix(
        app, admin_client, on_the_mix, from_the_tracks, scribe_client, voices, gemini_client, monkeypatch):  # noqa: F811
    from fireshare import tracks
    from fireshare.enrichment.steps import scribe
    from_the_tracks(on_the_mix)
    seen = transcript(admin_client, on_the_mix)
    laugh = word("[lacht]", 1.2, 1.5, kind="audio_event")
    scribe_client.on("mix").reply = {"words": [*MIX_WORDS, laugh]}
    monkeypatch.setattr(scribe, "silent_tracks", lambda video: {})

    transcribe, saved = scribe_client.transcribe, []

    def save_first(*args, **options):
        if not saved:
            saved.append(start(admin_client, on_the_mix, seen, transcription=seen["transcription"]).status_code)
        return transcribe(*args, **options)
    monkeypatch.setattr(scribe_client, "transcribe", save_first)
    rerun_scribe(app, admin_client, on_the_mix)
    assert saved == [201]
    assert transcript(admin_client, on_the_mix)["made_from"] == "tracks"
    voices.clear()
    mark_reviewed(app, admin_client, on_the_mix)
    assert voices == {"mic": [(0.1, 0.4, "mix")], "speaker_1": [(0.8, 1.1, "mix")]}
    assert "[1.2s] laughter\n" in gemini_client.calls[-1]["prompt"]


def test_words_written_while_there_was_no_transcript_dont_replace_the_one_that_came_since(
        app, admin_client, on_the_mix, from_the_tracks):
    assert admin_client.post("/api/admin/enrichment/rerun",
                             json={"step": "scribe", "video_ids": [on_the_mix]}).status_code == 200
    assert transcript(admin_client, on_the_mix) == {}  # what an editor opened now would show
    own = {"words": [{"text": "Test", "start": 0.0, "end": 0.5, "speaker": "speaker_0"}]}
    from_the_tracks(on_the_mix)
    assert start(admin_client, on_the_mix, own, transcription=None).status_code == 409
    assert transcript(admin_client, on_the_mix)["correction"] is None


def test_corrections_from_before_the_update_are_from_the_mix(app, admin_client, on_the_mix, from_the_tracks):
    from flask_migrate import downgrade, upgrade
    from test_tracks import MIGRATIONS
    from_the_tracks(on_the_mix)
    now = transcript(admin_client, on_the_mix)
    assert start(admin_client, on_the_mix, now, transcription=now["transcription"]).status_code == 201
    assert transcript(admin_client, on_the_mix)["made_from"] == "tracks"
    with app.app_context():
        downgrade(directory=str(MIGRATIONS), revision="fork_020_recorder_choice")
        upgrade(directory=str(MIGRATIONS))
    assert transcript(admin_client, on_the_mix)["made_from"] == "mix"
