"""The Transcript of a Clip with Tracks: the Mic and the Voice Track transcribed apart, then merged."""
import pytest

from fireshare.enrichment.steps import scribe
from fireshare.models import VideoInfo
from conftest import clip_context, run_enrichment, scribe_reply
from test_library_video import set_info
from test_tracks import tracks_clip  # noqa: F401  (a fixture)
from track_clips import heard


def word(text, start, end, speaker=0, kind="word"):
    return {"text": text, "type": kind, "start": start, "end": end, "speaker_id": f"speaker_{speaker}"}


@pytest.fixture
def transcribed(app, enrichment_keys, scribe_client, tracks_clip):  # noqa: F811
    """transcribed(mic, voice, **clip options) -> video_id of a Clip with Tracks on which these
    words were said, transcribed."""
    def make(mic=(), voice=(), **options):
        scribe_client.on("mic").reply = {"words": list(mic)}
        scribe_client.on("voice").reply = {"words": list(voice)}
        vid = tracks_clip(**options)
        run_enrichment(app)
        return vid
    return make


def words_of(client, vid):
    return [(w["speaker"], w["text"], w["start"], w["end"]) for w in clip_context(client, vid)["transcript"]["words"]]


# --- the requests ------------------------------------------------------------------------

def test_mic_and_voice_are_each_heard_by_both_models_alone(admin_client, transcribed, scribe_client):
    vid = transcribed(mic=[word("Hallo", 0.1, 0.4)], voice=[word("Tach", 0.8, 1.1)])
    for calls in (scribe_client.calls, scribe_client.scribe_calls):
        assert [(c["heard"], c["diarize"], c["audio"]) for c in calls] == [
            ("mic", False, ("flac", 16000, 1)), ("voice", True, ("flac", 16000, 1))]
    assert words_of(admin_client, vid) == [("mic", "Hallo", 0.1, 0.4), ("speaker_1", "Tach", 0.8, 1.1)]


def test_a_clip_that_the_scan_is_not_done_with_is_heard_by_its_tracks_too(
        app, admin_client, enrichment_keys, tracks_clip, scribe_client):  # noqa: F811
    """The worker can start before the streams and the silent marks are stored."""
    from fireshare import db
    scribe_client.on("mic").reply = {"words": [word("Hallo", 0.1, 0.4)]}
    vid = tracks_clip(levels={"voice": None})
    set_info(app, vid, info=None)
    with app.app_context():
        db.session.execute(db.text("DELETE FROM track_peaks"))
        db.session.commit()
    run_enrichment(app)
    assert [c["heard"] for c in scribe_client.calls] == ["mic"]
    assert words_of(admin_client, vid) == [("mic", "Hallo", 0.1, 0.4)]


# --- one Transcript ----------------------------------------------------------------------

def turns_of(client, vid):
    return [(t["speaker"], t["start"], t["end"], t["text"]) for t in clip_context(client, vid)["transcript"]["turns"]]


def test_words_said_at_the_same_time_keep_their_true_times(admin_client, transcribed):
    vid = transcribed(mic=[word("Schau", 0.2, 0.6), word("da", 0.6, 1.0)],
                      voice=[word("Pass", 0.4, 0.7), word("auf", 0.7, 0.9)])
    assert words_of(admin_client, vid) == [("mic", "Schau", 0.2, 0.6), ("speaker_1", "Pass", 0.4, 0.7),
                                           ("mic", "da", 0.6, 1.0), ("speaker_1", "auf", 0.7, 0.9)]
    assert turns_of(admin_client, vid) == [("mic", 0.2, 1.0, "Schau da"), ("speaker_1", 0.4, 0.9, "Pass auf")]


def test_a_short_interjection_does_not_split_the_others_sentence(admin_client, transcribed):
    vid = transcribed(mic=[word("Geh", 0.1, 0.3), word("nach", 0.3, 0.6), word("links.", 1.0, 1.4)],
                      voice=[word("ja", 0.7, 0.9)])
    assert turns_of(admin_client, vid) == [("mic", 0.1, 1.4, "Geh nach links."), ("speaker_1", 0.7, 0.9, "ja")]


def test_the_friends_are_numbered_from_one_as_they_first_speak(admin_client, transcribed):
    vid = transcribed(mic=[word("Na", 0.1, 0.3, speaker=3)],
                      voice=[word("Hi", 0.4, 0.6, speaker=2), word("Moin", 0.8, 1.0, speaker=0),
                             word("so", 1.2, 1.4, speaker=2)])
    transcript = clip_context(admin_client, vid)["transcript"]
    assert [(w["speaker"], w["text"]) for w in transcript["words"]] == [
        ("mic", "Na"), ("speaker_1", "Hi"), ("speaker_2", "Moin"), ("speaker_1", "so")]
    assert [s["label"] for s in transcript["speakers"]] == ["mic", "speaker_1", "speaker_2"]


def laughs_of(client, vid):
    return [c for c in clip_context(client, vid)["audio_cues"] if c["source"] == "scribe"]


def test_a_laugh_on_both_sides_is_two_laughs_and_each_says_its_track(admin_client, transcribed):
    vid = transcribed(mic=[word("Ha", 0.1, 0.3), word("[lacht]", 1.0, 1.4, kind="audio_event")],
                      voice=[word("[lacht]", 0.9, 1.5, kind="audio_event")])
    laugh = {"source": "scribe", "kind": "laughter"}
    assert laughs_of(admin_client, vid) == [{"t": 0.9, "end": 1.5, "track": "voice", **laugh},
                                            {"t": 1.0, "end": 1.4, "track": "mic", **laugh}]


def test_a_word_is_unsure_by_what_the_second_model_heard_on_the_same_track(admin_client, transcribed, scribe_client):
    scribe_client.on("mic").scribe = scribe_reply({"words": [word("Hallo", 0.1, 0.4), word("Bongo", 0.5, 0.9)]})
    scribe_client.on("voice").scribe = scribe_reply({"words": [word("Mongo", 0.5, 0.9)]})
    vid = transcribed(mic=[word("Hallo", 0.1, 0.4), word("Mongo", 0.5, 0.9)],
                      voice=[word("Bongo", 0.5, 0.9), word("ja", 1.2, 1.4)])
    words = clip_context(admin_client, vid)["transcript"]["words"]
    assert {(w["speaker"], w["text"]) for w in words if w.get("unsure")} == {("mic", "Mongo"), ("speaker_1", "Bongo"), ("speaker_1", "ja")}


# --- silence -----------------------------------------------------------------------------

def test_words_and_laughs_invented_in_a_silent_stretch_are_dropped(admin_client, transcribed):
    vid = transcribed(duration=4.0, sounds={"mic": [(0.5, 1.5)], "voice": [(2.0, 3.0)]},
                      mic=[word("Hallo", 0.6, 1.2), word("Vielen", 2.2, 2.5), word("Dank", 2.5, 2.9)],
                      voice=[word("Untertitel", 0.3, 0.9), word("Tach", 2.2, 2.6),
                             word("[lacht]", 0.5, 1.2, kind="audio_event"),
                             word("[lacht]", 2.4, 2.9, kind="audio_event")])
    assert [(who, text) for who, text, *_ in words_of(admin_client, vid)] == [("mic", "Hallo"), ("speaker_1", "Tach")]
    assert [(c["t"], c["track"]) for c in laughs_of(admin_client, vid)] == [(2.4, "voice")]


def test_quiet_speech_just_above_the_limit_stays(admin_client, transcribed):
    vid = transcribed(levels={"voice": -57}, mic=[word("Hallo", 0.1, 0.4)], voice=[word("leise", 0.8, 1.2)])
    assert [text for _, text, *_ in words_of(admin_client, vid)] == ["Hallo", "leise"]


def test_a_track_that_starts_late_is_sent_with_the_silence_before_it(admin_client, transcribed, scribe_client,
                                                                     monkeypatch):
    """Without it every word on that Track would come too early."""
    sent, transcribe = {}, scribe_client.transcribe

    def listen(model, audio, *args, **options):
        sent[heard(audio)[0]] = heard(audio, 0, 0.5) + heard(audio, 1.1, 0.5)
        return transcribe(model, audio, *args, **options)
    monkeypatch.setattr(scribe_client, "transcribe", listen)
    vid = transcribed(starts={"voice": 1.0}, mic=[word("Hallo", 0.1, 0.4)],
                      voice=[word("erfunden", 0.2, 0.6), word("Tach", 1.4, 1.8)])
    assert sent == {"mic": ["mic", "mic"], "voice": [None, "voice"]}
    assert [text for _, text, *_ in words_of(admin_client, vid)] == ["Hallo", "Tach"]


def states(client, vid):
    c = clip_context(client, vid)
    return c["steps"]["scribe"]["status"], c["review"]["state"]


def test_words_after_the_end_of_a_shorter_track_are_dropped(admin_client, transcribed):
    vid = transcribed(duration=4.0, lengths={"voice": 1.0}, mic=[word("Hallo", 2.2, 2.6)],
                      voice=[word("Tach", 0.4, 0.8), word("Danke", 2.0, 2.4)])
    assert [(who, text) for who, text, *_ in words_of(admin_client, vid)] == [("speaker_1", "Tach"), ("mic", "Hallo")]
    assert states(admin_client, vid) == ("done", "awaiting_review")


@pytest.mark.parametrize("silent, other, label", [("mic", "voice", "speaker_1"), ("voice", "mic", "mic")])
def test_a_silent_track_is_not_sent(admin_client, transcribed, scribe_client, silent, other, label):
    vid = transcribed(levels={silent: None}, **{other: [word("Tach", 0.4, 0.8)], silent: [word("erfunden", 0.4, 0.8)]})
    assert [c["heard"] for c in scribe_client.calls + scribe_client.scribe_calls] == [other, other]
    assert words_of(admin_client, vid) == [(label, "Tach", 0.4, 0.8)]
    assert states(admin_client, vid) == ("done", "awaiting_review")


def test_two_silent_tracks_give_an_empty_transcript_and_no_review(admin_client, transcribed, scribe_client):
    vid = transcribed(levels={"mic": None, "voice": None}, mic=[word("erfunden", 0.4, 0.8)])
    assert (scribe_client.calls, scribe_client.scribe_calls) == ([], [])
    transcript = clip_context(admin_client, vid)["transcript"]
    assert (transcript["words"], transcript["turns"], transcript["speakers"]) == ([], [], [])
    assert states(admin_client, vid) == ("done", "skipped")


# --- failures ----------------------------------------------------------------------------

@pytest.mark.parametrize("track", ["mic", "voice"])
def test_the_main_model_failing_on_either_track_fails_the_step(admin_client, transcribed, scribe_client, track):
    scribe_client.on(track).error = "MAI is down"
    vid = transcribed(mic=[word("Hallo", 0.1, 0.4)], voice=[word("Tach", 0.8, 1.1)])
    c = clip_context(admin_client, vid)
    assert (c["steps"]["scribe"]["status"], c["steps"]["scribe"]["error"]) == ("failed", "MAI is down")
    assert c["transcript"] == {}
    assert sum(call["heard"] == track for call in scribe_client.calls) == 3  # retried
    assert "mix" not in {call["heard"] for call in scribe_client.calls}
    assert scribe_client.scribe_calls == []


@pytest.mark.parametrize("failed, warning", [
    (["mic"], "No laughter and no unsure words on the Mic Track: Scribe is down"),
    (["voice"], "No laughter and no unsure words on the Voice Track: Scribe is down"),
    (["mic", "voice"], "No laughter and no unsure words on the Mic Track: Scribe is down; "
                       "on the Voice Track: Scribe is down")])
def test_the_second_model_failing_on_a_track_keeps_its_words_and_names_it(admin_client, transcribed, scribe_client,
                                                                          failed, warning):
    for track in ("mic", "voice"):  # heard a laugh and none of the words
        scribe_client.on(track).scribe = scribe_reply({"words": [word("[lacht]", 1.2, 1.6, kind="audio_event")]})
    for track in failed:
        scribe_client.on(track).scribe_error = "Scribe is down"
    vid = transcribed(mic=[word("Hallo", 0.1, 0.4)], voice=[word("Tach", 0.8, 1.1)])
    c = clip_context(admin_client, vid)
    assert (c["steps"]["scribe"]["status"], c["steps"]["scribe"]["warning"]) == ("done", warning)
    works = {"mic", "voice"} - set(failed)
    unsure = {"mic" if w["speaker"] == "mic" else "voice" for w in c["transcript"]["words"] if w.get("unsure")}
    assert [w["text"] for w in c["transcript"]["words"]] == ["Hallo", "Tach"] and unsure == works
    assert {laugh["track"] for laugh in laughs_of(admin_client, vid)} == works
    assert "mix" not in {call["heard"] for call in scribe_client.scribe_calls}


# --- the language ------------------------------------------------------------------------

@pytest.mark.parametrize("mic, voice, language", [(1, 2, "eng"), (2, 1, "deu"), (1, 1, "deu"), (0, 1, "eng")])
def test_the_language_is_that_of_the_track_with_more_words(admin_client, transcribed, scribe_client,
                                                           mic, voice, language):
    said = {track: [word("so", 0.3 * i, 0.3 * i + 0.2) for i in range(count)]
            for track, count in (("mic", mic), ("voice", voice))}
    for track, name in (("mic", "deu"), ("voice", "eng")):
        scribe_client.on(track).scribe = {**scribe_reply({"words": said[track]}), "language": name}
    assert clip_context(admin_client, transcribed(**said))["transcript"]["language"] == language


def test_without_a_language_on_the_track_with_more_words_it_is_the_other_ones(admin_client, transcribed, scribe_client):
    scribe_client.on("mic").scribe_error = "Scribe is down"  # only that model tells the language
    vid = transcribed(mic=[word("so", 0.1, 0.3), word("so", 0.4, 0.6)], voice=[word("ja", 0.8, 1.0)])
    assert clip_context(admin_client, vid)["transcript"]["language"] == "deu"


# --- what the Transcript was made from ---------------------------------------------------

@pytest.fixture
def transcribed_from_the_mix(app, enrichment_keys, scribe_client, tracks_clip):  # noqa: F811
    """transcribed_from_the_mix(words, **clip options) -> video_id of a Clip with Tracks whose
    Transcript was made by a Fireshare that didn't know them."""
    def make(words, **options):
        scribe_client.on("mix").reply = {"words": list(words)}
        vid = tracks_clip(**options)
        with app.app_context():
            streams = VideoInfo.query.filter_by(video_id=vid).one().info
        set_info(app, vid, info=streams.replace('"Mic"', '"SoundHandler"'))
        run_enrichment(app)
        set_info(app, vid, info=streams)
        return vid
    return make


def rerun_scribe(app, client, vid):
    assert client.post("/api/admin/enrichment/rerun", json={"step": "scribe", "video_ids": [vid]}).status_code == 200
    run_enrichment(app)


def test_a_transcript_from_the_mix_stays_on_a_clip_with_tracks_until_it_is_transcribed_again(
        app, admin_client, transcribed_from_the_mix, scribe_client):
    vid = transcribed_from_the_mix([word("Hallo", 0.1, 0.4), word("Tach", 0.8, 1.1, speaker=1)])
    before = clip_context(admin_client, vid)
    assert [t["name"] for t in before["clip"]["tracks"]] == ["game", "mic", "voice", "other"]
    assert words_of(admin_client, vid) == [("speaker_0", "Hallo", 0.1, 0.4), ("speaker_1", "Tach", 0.8, 1.1)]
    assert before["transcript"]["made_from"] == "mix"
    # what is stored since before the update is still current
    assert {name: (before["steps"][name]["prompt_version"], before["steps"][name]["stale"])
            for name in ("scribe", "embed", "ebur128")} == dict.fromkeys(("scribe", "embed", "ebur128"), ("1", False))

    scribe_client.on("mic").reply = {"words": [word("Hallo", 0.1, 0.4)]}
    scribe_client.on("voice").reply = {"words": [word("Tach", 0.8, 1.1)]}
    rerun_scribe(app, admin_client, vid)
    assert words_of(admin_client, vid) == [("mic", "Hallo", 0.1, 0.4), ("speaker_1", "Tach", 0.8, 1.1)]
    assert clip_context(admin_client, vid)["transcript"]["made_from"] == "tracks"


def correct(client, vid, words):
    loaded = clip_context(client, vid)["transcript"]["transcription"]
    resp = client.put(f"/api/clips/{vid}/correction", json={
        "extends": None, "revision": None, "transcription": loaded, "persons": {}, "words": [
        {"speaker": speaker, "text": text, "start": start, "end": end} for speaker, text, start, end in words]})
    assert resp.status_code in (200, 201), resp.get_data(as_text=True)


@pytest.mark.parametrize("made_from", ["tracks", "mix"])
def test_a_correction_keeps_what_its_transcript_was_made_from(admin_client, transcribed, transcribed_from_the_mix,
                                                              made_from):
    said = [word("Hallo", 0.1, 0.4)]
    vid = transcribed(mic=said) if made_from == "tracks" else transcribed_from_the_mix(said)
    correct(admin_client, vid, [("speaker_1", "Hello", 0.1, 0.4)])
    transcript = clip_context(admin_client, vid)["transcript"]
    assert (transcript["words"][0]["text"], transcript["made_from"]) == ("Hello", made_from)


# --- stored replies ----------------------------------------------------------------------

def stored_track(words, scribe_words, levels):
    """One Track's part of a stored raw reply, as the step writes it."""
    return {"mai": {"text": "x", "words": words}, "levels": {"step": 0.5, "peaks": levels},
            "scribe": {"text": "x", "language": "deu", "words": scribe_words}}


STORED = {"tracks": {
    "mic": stored_track([{"word": "Geh", "start": 0.0, "end": 0.4}, {"word": "links.", "start": 1.0, "end": 1.4},
                         {"word": "Amen", "start": 3.0, "end": 3.4}],
                        [{"word": "geh", "start": 0.0, "end": 0.4, "confidence": 0.9},
                         {"word": "rechts", "start": 1.0, "end": 1.4, "confidence": 0.9}],
                        [-20.0, -20.0, -20.0, -91.0, -91.0, -91.0, -91.0, -91.0]),
    "voice": stored_track([{"word": "Amen", "start": 0.0, "end": 0.2, "speaker": 0},
                           {"word": "ja", "start": 1.6, "end": 1.9, "speaker": 1}],
                          [{"word": "ja", "start": 1.6, "end": 1.9, "confidence": 0.9},
                           {"word": "[lacht]", "start": 3.0, "end": 3.4, "type": "audio_event"}],
                          [-70.0, -91.0, -59.9, -30.0, -91.0, -91.0, -60.0, -91.0])}}


def test_the_stored_replies_of_both_tracks_become_one_transcript():
    words = [{"text": "Geh", "start": 0.0, "end": 0.4, "speaker": "mic"},
             {"text": "links.", "start": 1.0, "end": 1.4, "speaker": "mic", "unsure": True},
             {"text": "ja", "start": 1.6, "end": 1.9, "speaker": "speaker_1"}]  # another only said an invented word
    assert scribe.normalise(STORED) == {
        "language": "deu", "made_from": "tracks", "speakers": ["mic", "speaker_1"], "words": words,
        "turns": [{"speaker": "mic", "start": 0.0, "end": 1.4, "text": "Geh links."},
                  {"speaker": "speaker_1", "start": 1.6, "end": 1.9, "text": "ja"}],
        "laughter": [{"start": 3.0, "end": 3.4, "track": "voice"}]}


def test_stored_replies_without_a_silent_track_or_scribes_half():
    out = scribe.normalise({"tracks": {"mic": None, "voice": {
        **STORED["tracks"]["voice"], "scribe": None, "scribe_error": "Scribe is down"}}})
    assert ([w["text"] for w in out["words"]], out["scribe_errors"]) == (["ja"], {"voice": "Scribe is down"})
    empty = scribe.normalise({"tracks": {"mic": None, "voice": None}})
    assert (empty["words"], empty["laughter"], empty["language"], empty["made_from"]) == ([], [], None, "tracks")


def test_the_limit_and_the_room_around_a_word_can_change_for_stored_replies(monkeypatch):
    def texts():
        return [w["text"] for w in scribe.normalise(STORED)["words"]]
    monkeypatch.setattr(scribe, "SILENCE_ROOM_S", 2.0)
    assert texts() == ["Geh", "Amen", "links.", "ja", "Amen"]
    monkeypatch.setattr(scribe, "SILENCE_ROOM_S", 0.2)
    monkeypatch.setattr(scribe, "SILENCE_DBFS", -75.0)
    assert texts() == ["Geh", "Amen", "links.", "ja"]


def test_normalising_the_stored_replies_again_changes_nothing(app, admin_client, transcribed):
    from fireshare.enrichment import admin
    vid = transcribed(duration=4.0, sounds={"mic": [(0.5, 1.5)]}, levels={"voice": None},
                      mic=[word("Hallo", 0.6, 1.2), word("erfunden", 2.4, 2.9)])
    before = clip_context(admin_client, vid)["transcript"]
    with app.app_context():
        assert admin.renormalise_scribe() == 0
    assert clip_context(admin_client, vid)["transcript"] == before and len(before["words"]) == 1
