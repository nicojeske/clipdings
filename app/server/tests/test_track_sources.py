"""Which Track the voices, the loudness jumps and the laughs of a Clip come from."""
import pytest

from conftest import clip_context, mark_reviewed, run_enrichment
from test_track_transcripts import correct, transcribed, transcribed_from_the_mix, word  # noqa: F401  (fixtures)
from test_tracks import tracks_clip, upload  # noqa: F401  (a fixture)
from track_clips import heard


# --- voices ------------------------------------------------------------------------------

@pytest.fixture
def voices(embedder, monkeypatch):
    """{Speaker: [(start, end, the tone heard there)]}: what the last run of the voice step cut out."""
    cut, embed = {}, embedder.embed

    def listen(wav, spans_by_label):
        for label, spans in spans_by_label.items():
            cut[label] = [(start, end, *heard(wav, start, end - start)) for start, end in spans]
        return embed(wav, spans_by_label)
    monkeypatch.setattr(embedder, "embed", listen)
    return cut


def test_each_voice_is_cut_from_its_own_track(admin_client, transcribed, voices):  # noqa: F811
    vid = transcribed(mic=[word("Hallo", 0.1, 0.4)], voice=[word("Tach", 0.6, 0.9), word("Moin", 1.2, 1.6, speaker=1)])
    assert voices == {"mic": [(0.1, 0.4, "mic")], "speaker_1": [(0.6, 0.9, "voice")], "speaker_2": [(1.2, 1.6, "voice")]}
    speakers = clip_context(admin_client, vid)["transcript"]["speakers"]
    assert {s["label"]: s["has_voice"] for s in speakers} == {"mic": True, "speaker_1": True, "speaker_2": True}


def test_crosstalk_between_mic_and_voice_is_left_out(transcribed, voices):  # noqa: F811
    transcribed(mic=[word("Schau", 0.2, 0.8)], voice=[word("Pass", 0.6, 1.2)])
    assert voices == {"mic": [(0.2, 0.6, "mic")], "speaker_1": [(0.8, 1.2, "voice")]}


def test_a_voice_on_a_track_that_starts_late_is_cut_at_its_true_time(transcribed, voices):  # noqa: F811
    transcribed(duration=3.0, starts={"voice": 1.0}, sounds={"voice": [(1.0, 1.5)]}, mic=[],
                voice=[word("Tach", 2.1, 2.4)])
    assert voices == {"speaker_1": [(2.1, 2.4, "voice")]}


def test_a_speaker_added_by_a_reviewer_is_cut_from_the_mix(app, admin_client, transcribed, voices):  # noqa: F811
    vid = transcribed(mic=[word("Hallo", 0.1, 0.4), word("Gast", 0.6, 0.9)], voice=[word("Tach", 1.2, 1.6)])
    voices.clear()
    correct(admin_client, vid, [("mic", "Hallo", 0.1, 0.4), ("speaker_2", "Gast", 0.6, 0.9), ("speaker_1", "Tach", 1.2, 1.6)])
    mark_reviewed(app, admin_client, vid)
    assert voices == {"mic": [(0.1, 0.4, "mic")], "speaker_2": [(0.6, 0.9, "mix")], "speaker_1": [(1.2, 1.6, "voice")]}


def test_words_moved_to_a_speaker_of_the_other_track_are_not_in_that_voice(app, admin_client, transcribed,  # noqa: F811
                                                                           voices):
    """On that Track nobody says them."""
    vid = transcribed(mic=[word("Hallo", 0.1, 0.4), word("ja", 0.5, 0.7)],
                      voice=[word("Tach", 0.9, 1.2), word("nein", 1.4, 1.7)])
    voices.clear()
    correct(admin_client, vid, [("mic", "Hallo", 0.1, 0.4), ("speaker_1", "ja", 0.5, 0.7),
                                ("speaker_1", "Tach", 0.9, 1.2), ("mic", "nein", 1.4, 1.7)])
    mark_reviewed(app, admin_client, vid)
    assert voices == {"mic": [(0.1, 0.4, "mic")], "speaker_1": [(0.9, 1.2, "voice")]}


def test_a_friend_keeps_the_voice_that_the_mic_heard_too(app, admin_client, transcribed, voices):  # noqa: F811
    """Through open speakers; a Reviewer deleted the Mic's copy of the words."""
    vid = transcribed(mic=[word("Hallo", 0.1, 0.4), word("Tach", 0.9, 1.2)], voice=[word("Tach", 0.9, 1.2)])
    voices.clear()
    correct(admin_client, vid, [("mic", "Hallo", 0.1, 0.4), ("speaker_1", "Tach", 0.9, 1.2)])
    mark_reviewed(app, admin_client, vid)
    assert voices == {"mic": [(0.1, 0.4, "mic")], "speaker_1": [(0.9, 1.2, "voice")]}


def test_every_voice_of_a_transcript_from_the_mix_is_cut_from_the_mix(transcribed_from_the_mix, voices):  # noqa: F811
    transcribed_from_the_mix([word("Hallo", 0.1, 0.4), word("Tach", 0.8, 1.1, speaker=1)])
    assert voices == {"speaker_0": [(0.1, 0.4, "mix")], "speaker_1": [(0.8, 1.1, "mix")]}


# --- loudness ----------------------------------------------------------------------------

@pytest.fixture
def jumps(app, admin_client, enrichment_keys, tracks_clip):  # noqa: F811
    """jumps(**clip options) -> the loudness cues of a Clip with Tracks, without the one that a loud start makes."""
    def make(**options):
        vid = tracks_clip(**options)
        run_enrichment(app)
        return [c for c in clip_context(admin_client, vid)["audio_cues"] if c["source"] == "ebur128" and c["t"] > 0.5]
    return make


TRACK_NAMES = ["game", "mic", "voice", "other"]
STEADY = {track: [(0, 5, -40)] for track in TRACK_NAMES}
UP, DOWN = [(0, 3, -30), (3, 5, -12)], [(0, 3, -12), (3, 5, -30)]


@pytest.mark.parametrize("direction, loud, faint", [("up", UP, (3, 5, -45)), ("down", DOWN, (0, 3, -45))])
@pytest.mark.parametrize("track", TRACK_NAMES)
def test_a_jump_names_the_track_whose_energy_changed_most(jumps, track, direction, loud, faint):
    """Another Track goes between silence and a faint sound at the same moment, which is a far bigger step in LU."""
    other = TRACK_NAMES[TRACK_NAMES.index(track) - 1]
    [jump] = jumps(duration=5.0, sounds={**STEADY, "mix": loud, track: loud, other: [faint]})
    assert (jump["kind"], jump["direction"], jump["track"]) == ("loudness_jump", direction, track)
    assert jump["t"] == pytest.approx(3.2, abs=0.3)


def test_the_jumps_direction_counts(jumps):
    """Somebody shouts as the game stops: the game changed more, but the other way."""
    [jump] = jumps(duration=5.0, sounds={"mix": UP, "game": [(0, 3, -20)], "mic": [(3, 5, -25)], "voice": [], "other": []})
    assert (jump["direction"], jump["track"]) == ("up", "mic")


def test_a_bang_and_then_something_steady_on_one_track_is_that_tracks_jump(jumps):
    """Louder on average with less energy: no Track changed in the jump's direction, so the hiss on another is not it."""
    sounds = [(1.2, 1.3, -3), (2, 4, -22)]
    cues = jumps(duration=4.0, sounds={"mix": sounds, "game": sounds, "mic": [(2, 4, -58)], "voice": [], "other": []})
    assert cues and {c["track"] for c in cues} == {"game"}


@pytest.mark.parametrize("options, direction, track", [
    ({"lengths": {"voice": 3.0}, "sounds": {**STEADY, "mix": DOWN, "voice": [(0, 3, -12)]}}, "down", "voice"),
    ({"starts": {"voice": 3.0}, "sounds": {**STEADY, "mix": UP, "voice": [(0, 3, -12)]}}, "up", "voice")])
def test_a_track_that_ends_early_or_starts_late_can_be_the_cause(jumps, options, direction, track):
    [jump] = jumps(duration=5.0, **options)
    assert (jump["direction"], jump["track"]) == (direction, track)


def test_the_jumps_are_those_of_the_mix_with_or_without_tracks(app, admin_client, enrichment_keys, make_tracks_clip):
    sounds = {"mix": [(0, 2, -40), (2, 4, -12), (4, 6, -35)], "mic": [(1, 3, -10)]}
    found = {}
    for name, fourth in (("tracks", "Voice"), ("none", "Friends")):
        clip = make_tracks_clip(f"{name}.mp4", duration=6.0, sounds=sounds, names=("Mix", "Game", "Mic", fourth, "Other"))
        upload(admin_client, clip)
        vid = next(v["video_id"] for v in admin_client.get("/api/videos?sort=updated_at desc").get_json()["videos"]
                   if v["video_id"] not in {c["clip"]["id"] for c in found.values()})
        run_enrichment(app)
        found[name] = clip_context(admin_client, vid)
    tracks, none = ([c for c in found[name]["audio_cues"] if c["source"] == "ebur128"] for name in ("tracks", "none"))
    assert [c["direction"] for c in none if c["t"] > 0.5] == ["up", "down"]
    assert none == [{k: v for k, v in c.items() if k != "track"} for c in tracks]
    assert all("track" in c for c in tracks)
    assert not any("track" in c for c in found["none"]["audio_cues"])


# --- laughs, and cues without a Track ------------------------------------------------------

LAUGH = word("[lacht]", 1.0, 1.4, kind="audio_event")


@pytest.mark.parametrize("sides", [("mic",), ("voice",), ("mic", "voice")])
def test_a_laugh_says_whose_side_it_was_on(app, admin_client, transcribed, sides):  # noqa: F811
    said = {"mic": [word("Hallo", 0.1, 0.4)], "voice": [word("Tach", 0.6, 0.9)]}
    vid = transcribed(**{track: words + [LAUGH] * (track in sides) for track, words in said.items()})
    mark_reviewed(app, admin_client, vid)
    cues = clip_context(admin_client, vid)["audio_cues"]
    assert sorted(c["track"] for c in cues if c["kind"] == "laughter") == list(sides)
    gemini = [c for c in cues if c["source"] == "gemini"]
    assert gemini and not any("track" in c for c in gemini)


def test_a_laugh_heard_on_the_mix_has_no_track(admin_client, transcribed_from_the_mix):  # noqa: F811
    vid = transcribed_from_the_mix([word("Hallo", 0.1, 0.4), LAUGH])
    assert [c for c in clip_context(admin_client, vid)["audio_cues"] if c["source"] == "scribe"] == [
        {"t": 1.0, "end": 1.4, "source": "scribe", "kind": "laughter"}]


def test_a_clip_without_tracks_has_the_cues_it_always_had(app, admin_client, enriched):
    vid = enriched("plain", [word("Hallo", 0.1, 0.4), word("[lacht]", 0.5, 0.8, kind="audio_event")], {})
    mark_reviewed(app, admin_client, vid)
    assert [c for c in clip_context(admin_client, vid)["audio_cues"] if c["source"] != "ebur128"] == [
        {"t": 0.5, "end": 0.8, "source": "scribe", "kind": "laughter"},
        {"t": 0.6, "source": "gemini", "kind": "cheer", "desc": "cheering"}]
