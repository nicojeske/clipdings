"""Gemini on a Clip with Tracks: it is told who is who, and runs again when that changes. For every other
Transcript nothing changes. Everything goes through HTTP and the runner with the fake client."""
import threading
from pathlib import Path

import pytest

from conftest import TWO, clip_context, confirm_speaker, mark_reviewed, run_enrichment, scribe_reply, teach
from fireshare.enrichment.steps import gemini
from test_mic_speaker import PERSONS, ana, ben, link, recorded, save  # noqa: F401  (some are fixtures)
from test_track_transcripts import rerun_scribe, transcribed_from_the_mix, word  # noqa: F401  (a fixture)
from test_tracks import tracks_clip  # noqa: F401  (a fixture)

REVIEWED = "/api/clips/{}/reviewed"


def laugh(start, end):
    return word("[lacht]", start, end, kind="audio_event")


# --- a Transcript from the Mix: as before the Tracks ---------------------------------------

# What the Fireshare before the Tracks (9e3b1c1d) sent and stored for the Clip below, made by running it.
OLD_PROMPT = (Path(__file__).parent / "fixtures" / "gemini_prompt_mix.txt").read_text()
OLD_STEP = {"prompt_version": "3", "stale": False,
            "transcript_hash": "6b02e27fd71d40dfcad6d80eb29a3ca70b1bb865c578acc51272f665513d8ac9"}


@pytest.fixture(params=["a Clip without Tracks", "a Clip with Tracks, transcribed from the Mix"])
def old_clip(request, app, admin_client, enriched, transcribed_from_the_mix, scribe_client, gemini_client,  # noqa: F811
             add_lore, ana):  # noqa: F811
    """The video_id of a reviewed Clip whose Transcript is from the Mix, with a named Speaker, a laugh, an
    unsure word and Group Lore."""
    said = [word("Geh", 0.1, 0.3), word("Mongo.", 0.3, 0.5), laugh(0.5, 0.6), word("Tach", 0.6, 0.9, speaker=1)]
    heard = scribe_reply({"words": [{**w, "text": w["text"].replace("Mongo", "Bongo")} for w in said]})
    add_lore("fact", "Chaos", explanation="Ana ist der Chaot", spellings=["Kasten"])
    if "without" in request.param:
        scribe_client.scribe = heard
        vid = enriched("old", said, {})
    else:
        scribe_client.on("mix").scribe = heard
        vid = transcribed_from_the_mix(said, name="old.mp4", duration=1.0)
    assert confirm_speaker(admin_client, vid, "speaker_0", ana["id"]).status_code == 200
    mark_reviewed(app, admin_client, vid)
    return vid


def gemini_step(client, vid):
    return clip_context(client, vid)["steps"]["gemini"]


def test_a_transcript_from_the_mix_is_read_with_the_old_prompt(admin_client, old_clip, gemini_client):
    assert [c["prompt"] for c in gemini_client.calls] == [OLD_PROMPT]
    step = gemini_step(admin_client, old_clip)
    assert {k: step[k] for k in OLD_STEP} == OLD_STEP


def test_other_persons_change_nothing_for_a_transcript_from_the_mix(app, admin_client, old_clip, gemini_client, ben):  # noqa: F811
    confirm_speaker(admin_client, old_clip, "speaker_0", ben["id"])
    link(admin_client, ben)
    mark_reviewed(app, admin_client, old_clip)
    assert len(gemini_client.calls) == 1


# --- a Transcript from the Tracks: who is who, and who laughs --------------------------------

VOICE = [word("Tach", 1.0, 1.3), word("ja", 1.4, 1.6, speaker=1)]


def told(gemini_client):
    """The lines of the last prompt, and the names in it as {label: name}."""
    lines = gemini_client.calls[-1]["prompt"].splitlines()
    return lines, dict(line[2:].split(": ") for line in lines if line.startswith(("- mic: ", "- speaker_")))


def test_gemini_is_told_the_recorder_and_the_confirmed_friends(app, admin_client, recorded, gemini_client, ana, ben):  # noqa: F811
    vid = recorded(by=ana, voice=VOICE)
    confirm_speaker(admin_client, vid, "speaker_2", ben["id"])
    mark_reviewed(app, admin_client, vid)
    lines, names = told(gemini_client)
    assert names == {"mic": "ana", "speaker_2": "ben"}
    assert ["[0.1s] mic: Hallo zusammen", "[1.0s] speaker_1: Tach", "[1.4s] speaker_2: ja"] == [
        line for line in lines if line.startswith("[")]
    assert any("mic is the person whose screen is shown" in line for line in lines)
    assert "anonymous" not in gemini_client.calls[-1]["prompt"]


def test_each_laugh_stands_in_the_prompt_with_its_time_and_side(app, admin_client, recorded, gemini_client):  # noqa: F811
    vid = recorded(mic=[word("Hallo", 0.1, 0.4), laugh(1.0, 1.4)], voice=[laugh(0.9, 1.5), word("Tach", 1.6, 1.8)])
    mark_reviewed(app, admin_client, vid)
    lines, _ = told(gemini_client)
    assert [line for line in lines if "laugh" in line and line.startswith("[")] == [
        "[0.9s] laughter in the voice chat", "[1.0s] laughter from mic"]


def test_a_suggested_name_is_never_told(app, admin_client, enriched, recorded, embedder, gemini_client, ben):  # noqa: F811
    teach(admin_client, enriched("voice", TWO, {"speaker_0": [1, 0, 0, 0]}), "speaker_0", ben["id"])
    embedder.vectors = {"mic": [1, 0, 0, 0], "speaker_1": [1, 0, 0, 0]}
    vid = recorded()
    assert {s["name"] for s in clip_context(admin_client, vid)["transcript"]["speakers"]} == {"ben"}
    mark_reviewed(app, admin_client, vid)
    assert "[1.0s] speaker_1: Tach auch" in told(gemini_client)[0]
    assert "ben" not in gemini_client.calls[-1]["prompt"]


def test_the_recorder_is_told_with_a_silent_mic_too(app, admin_client, recorded, gemini_client, ana):  # noqa: F811
    mark_reviewed(app, admin_client, recorded(by=ana, levels={"mic": None}))
    lines, names = told(gemini_client)
    assert names == {"mic": "ana"} and "[1.0s] speaker_1: Tach auch" in lines


def test_names_given_in_a_correction_are_told_with_its_words(app, admin_client, recorded, gemini_client, ana, ben):  # noqa: F811
    vid = recorded(by=ana, voice=VOICE)
    save(admin_client, vid, lambda w: {**w, "text": w["text"].upper()}, speaker_2=ben["id"], speaker_7=ana["id"])
    mark_reviewed(app, admin_client, vid)
    lines, names = told(gemini_client)
    assert names == {"mic": "ana", "speaker_2": "ben"}  # nobody hears speaker_7
    assert "[1.4s] speaker_2: JA" in lines


# --- when it runs again ----------------------------------------------------------------------

def runs_after_mark_reviewed(app, client, gemini_client, vid):
    """How many more runs marking the Clip reviewed leads to, twice in a row."""
    counts = [len(gemini_client.calls)]
    for _ in range(2):
        mark_reviewed(app, client, vid)
        counts.append(len(gemini_client.calls))
    return counts[1] - counts[0], counts[2] - counts[1]


def confirmed(client, vid, label):
    """The id of the Person a Speaker is confirmed as."""
    return next(s["person_id"] for s in clip_context(client, vid)["transcript"]["speakers"] if s["label"] == label)


@pytest.fixture(params=["without a Correction", "with a Correction"])
def read_by_gemini(request, app, admin_client, recorded, gemini_client, ana, ben):  # noqa: F811
    """A reviewed Clip that Gemini has read: ana is on the Mic, ben is speaker_1, speaker_2 is unnamed."""
    vid = recorded(by=ana, voice=VOICE)
    if request.param == "with a Correction":
        save(admin_client, vid)
    confirm_speaker(admin_client, vid, "speaker_1", ben["id"])
    mark_reviewed(app, admin_client, vid)
    assert told(gemini_client)[1] == {"mic": "ana", "speaker_1": "ben"}
    return vid


@pytest.mark.parametrize("label, others, known", [
    ("mic", "cleo", {"mic": "cleo", "speaker_1": "ben"}), ("mic", None, {"speaker_1": "ben"}),
    ("speaker_1", "cleo", {"mic": "ana", "speaker_1": "cleo"}), ("speaker_1", None, {"mic": "ana"}),
    ("speaker_2", "cleo", {"mic": "ana", "speaker_1": "ben", "speaker_2": "cleo"})])
def test_a_changed_person_makes_gemini_run_once_more_at_mark_reviewed(app, admin_client, read_by_gemini, gemini_client,
                                                                      person, label, others, known):
    confirm_speaker(admin_client, read_by_gemini, label, others and person(others)["id"])
    run_enrichment(app)
    assert len(gemini_client.calls) == 1  # not before
    assert runs_after_mark_reviewed(app, admin_client, gemini_client, read_by_gemini) == (1, 0)
    assert told(gemini_client)[1] == known


def test_nothing_changed_or_changed_and_put_back_does_not_run_gemini(app, admin_client, read_by_gemini, gemini_client,
                                                                     ana, person):  # noqa: F811
    assert runs_after_mark_reviewed(app, admin_client, gemini_client, read_by_gemini) == (0, 0)
    save(admin_client, read_by_gemini, speaker_1=confirmed(admin_client, read_by_gemini, "speaker_1"))
    assert runs_after_mark_reviewed(app, admin_client, gemini_client, read_by_gemini) == (0, 0)
    for who in (person("cleo"), ana):
        confirm_speaker(admin_client, read_by_gemini, "mic", who["id"])
    assert runs_after_mark_reviewed(app, admin_client, gemini_client, read_by_gemini) == (0, 0)


def test_a_renamed_person_does_not_run_gemini(app, admin_client, read_by_gemini, gemini_client, ana, ben):  # noqa: F811
    for who, name in ((ana, "anna"), (ben, "benno")):
        assert admin_client.put(f"/api/tags/{who['tag']}", json={"name": name}).status_code == 200
    assert {s["name"] for s in clip_context(admin_client, read_by_gemini)["transcript"]["speakers"]} >= {"anna", "benno"}
    assert runs_after_mark_reviewed(app, admin_client, gemini_client, read_by_gemini) == (0, 0)


def test_a_deleted_person_makes_gemini_run_once_more(app, admin_client, read_by_gemini, gemini_client, ben):  # noqa: F811
    assert admin_client.delete(f"{PERSONS}/{ben['tag']}").status_code in (200, 204)
    assert runs_after_mark_reviewed(app, admin_client, gemini_client, read_by_gemini) == (1, 0)
    assert told(gemini_client)[1] == {"mic": "ana"}


@pytest.mark.parametrize("silent", [["mic"], ["mic", "voice"]])
def test_a_changed_recorder_counts_with_a_silent_mic(app, admin_client, recorded, gemini_client, ana, silent):  # noqa: F811
    vid = recorded(levels=dict.fromkeys(silent))
    mark_reviewed(app, admin_client, vid)
    assert told(gemini_client)[1] == {}
    link(admin_client, ana)
    assert runs_after_mark_reviewed(app, admin_client, gemini_client, vid) == (1, 0)
    assert told(gemini_client)[1] == {"mic": "ana"}


@pytest.mark.parametrize("change", ["the Mic", "a friend", "the account"])
@pytest.mark.parametrize("corrected", [False, True])
def test_a_person_changed_while_gemini_runs_leads_to_one_more_run(app, admin_client, recorded, gemini_client, ana, ben,  # noqa: F811
                                                                  person, change, corrected):
    cleo = person("cleo")
    vid = recorded(voice=VOICE)
    if corrected:
        save(admin_client, vid)
    if change == "the account":
        link(admin_client, ana)
    else:
        confirm_speaker(admin_client, vid, "mic", ana["id"])
    confirm_speaker(admin_client, vid, "speaker_1", ben["id"])
    complete = gemini_client.complete

    def change_and_review():
        if change == "the account":
            link(admin_client, cleo)  # the Clip stays reviewed
        else:
            confirm_speaker(admin_client, vid, "mic" if change == "the Mic" else "speaker_1", cleo["id"])
            assert admin_client.put(REVIEWED.format(vid)).status_code == 200

    def complete_meanwhile(*args):
        gemini_client.complete = complete  # the first run only
        meanwhile = threading.Thread(target=change_and_review)
        meanwhile.start()
        meanwhile.join()
        return complete(*args)

    gemini_client.complete = complete_meanwhile
    mark_reviewed(app, admin_client, vid)
    assert len(gemini_client.calls) == 2
    assert told(gemini_client)[1] == ({"mic": "ana", "speaker_1": "cleo"} if change == "a friend"
                                      else {"mic": "cleo", "speaker_1": "ben"})
    assert gemini_step(admin_client, vid)["status"] == "done"
    assert runs_after_mark_reviewed(app, admin_client, gemini_client, vid) == (0, 0)


# --- which prompt a step was made with -------------------------------------------------------

def stale_steps(client):
    return {s["step"]: s["stale"] for s in client.get("/api/admin/enrichment").get_json()["steps"]}["gemini"]


def test_both_prompts_are_current_and_each_goes_stale_alone(app, admin_client, recorded, monkeypatch):  # noqa: F811
    vid = recorded()
    mark_reviewed(app, admin_client, vid)
    step = gemini_step(admin_client, vid)
    assert step["prompt_version"] != OLD_STEP["prompt_version"] and step["stale"] is False
    monkeypatch.setattr(gemini.ADAPTER, "prompt_version", "4")  # a new prompt for the Mix
    assert gemini_step(admin_client, vid)["stale"] is False and stale_steps(admin_client) == 0
    monkeypatch.setattr(gemini.ADAPTER, "tracks_prompt_version", "tracks-2")
    assert gemini_step(admin_client, vid)["stale"] is True and stale_steps(admin_client) == 1


def test_a_new_prompt_for_the_tracks_leaves_a_transcript_from_the_mix_alone(admin_client, old_clip, monkeypatch):
    monkeypatch.setattr(gemini.ADAPTER, "tracks_prompt_version", "tracks-2")
    assert gemini_step(admin_client, old_clip)["stale"] is False and stale_steps(admin_client) == 0
    monkeypatch.setattr(gemini.ADAPTER, "prompt_version", "4")
    assert gemini_step(admin_client, old_clip)["stale"] is True and stale_steps(admin_client) == 1


def test_a_failed_run_says_which_prompt_it_used(app, admin_client, recorded, gemini_client):  # noqa: F811
    vid = recorded()
    gemini_client.error = "Gemini is down"
    mark_reviewed(app, admin_client, vid)
    step = gemini_step(admin_client, vid)
    assert (step["status"], step["prompt_version"]) == ("failed", gemini.ADAPTER.tracks_prompt_version)


def test_transcribing_an_old_clip_again_moves_it_to_the_new_prompt(app, admin_client, transcribed_from_the_mix,  # noqa: F811
                                                                   scribe_client, gemini_client):
    vid = transcribed_from_the_mix([word("Geh", 0.1, 0.3)])
    mark_reviewed(app, admin_client, vid)
    assert gemini_step(admin_client, vid)["prompt_version"] == OLD_STEP["prompt_version"]
    scribe_client.on("mic").reply = {"words": [word("Geh", 0.1, 0.3)]}
    rerun_scribe(app, admin_client, vid)
    assert "mic is the person whose screen is shown" in gemini_client.calls[-1]["prompt"]
    step = gemini_step(admin_client, vid)
    assert (step["prompt_version"], step["stale"]) == (gemini.ADAPTER.tracks_prompt_version, False)
