"""What Fireshare checks before it takes a new Lore Suggestion: one that is refused and one that
passes for each rule. `agent` sends everything as a trial first, which must answer the same."""
from datetime import datetime

import pytest

from conftest import new_lore, quoting

WORDS = {"text": "That's our running gag.", "origin": "brief", "written_at": "2026-05-04T10:00:00+02:00"}


@pytest.fixture
def nights(lore_clip):
    """Three Clips of three Gaming nights, in each of which somebody says "the lamp again"."""
    return [lore_clip(f"night {n}", "oh no the lamp again", night=n) for n in (1, 2, 3)]


@pytest.mark.parametrize("wrong,reason", [
    ({"parts": {"kind": "saying", "name": "x", "explanation": "x"}}, "kind"),
    ({"parts": {"kind": "fact", "name": "x"}}, "explanation"),
    ({"parts": {"kind": "word", "name": "x", "spellings": ["a"], "misheard": ["A"]}}, "misheard"),
    ({"parts": {"kind": "word", "name": "x", "person_ids": [99]}}, "Person"),
    ({"parts": None}, "parts"),
    ({"reason": " "}, "reason"),
    ({"clips": "x"}, "clips"),
    ({"clips": [{"video_id": "x"}]}, "citations"),
    ({"clips": [{"video_id": "x", "citations": []}]}, "citation"),
    ({"clips": [quoting("x", "q", source="hud")]}, "source"),
    ({"clips": [quoting("x", "q", time=-1)]}, "time"),
    ({"clips": [quoting("x", "")]}, "quote"),
    ({"words": [{"text": "x", "origin": "critic"}]}, "origin"),
    ({"words": [{"text": "x", "origin": "brief", "written_at": "2026-05-04"}]}, "written_at"),
    ({"words": [{"text": "x", "origin": "brief", "written_at": 5}]}, "written_at"),
    ({"citations": []}, "citations"),
    ({"type": "addition"}, "type"),
])
def test_a_wrong_form_is_refused_with_its_reason(agent, lore_clip, wrong, reason):
    good = new_lore("word", "Flunk", quoting(lore_clip("a", "the flunk"), "flunk"))
    answer = agent.refused({**good, **wrong})
    assert answer["code"] == "form" and reason in answer["error"]
    assert agent.sent(good)


@pytest.mark.parametrize("quote,time,found", [
    ("Hallo, mein KÖNIG!", None, 0.0),       # case, punctuation
    ("mein könig", 9, 8.0),                  # said twice: the one nearest to the time given
    ("mein könig", None, 1.0),
    ("hallo ... könig", None, None),         # words left out
    ("önig", None, None),                    # not a whole word
    ("!", None, None),
])
def test_a_quote_must_be_said_in_the_clip(agent, lore_clip, quote, time, found):
    clip = lore_clip("a", "hallo mein König das war nichts oder doch mein könig")
    item = new_lore("word", "x", quoting(clip, quote, time=time))
    if found is None:
        assert agent.refused(item)["dropped"] == [
            {"video_id": clip, "quote": quote, "source": "speech", "why": "not_in_clip"}]
    else:
        assert agent.sent(item)["clips"][0]["citations"] == [{"time": found, "quote": quote, "source": "speech"}]


def test_a_quote_is_found_under_crosstalk(agent, lore_clip):
    for quote, time in (("give me the lamp", 0), ("never ever", 1.5), ("give me never", 0), ("the lamp never", 2)):
        clip = lore_clip("a", {"speaker_0": [("give", 0), ("me", 1), ("the", 2), ("lamp", 3)],
                               "speaker_1": [("never", 1.5), ("ever", 2.5), ("again", 6)]})
        [cited] = agent.sent(new_lore("fact", quote, quoting(clip, quote)))["clips"]
        assert cited["citations"][0]["time"] == time


def test_a_corrected_clip_is_quoted_as_corrected(agent, lore_clip, admin_client):
    clip = lore_clip("a", "the funk")
    admin_client.put(f"/api/clips/{clip}/correction", json={"extends": None, "persons": {}, "words": [
        {"text": t, "start": i, "end": i + 0.4, "speaker": "speaker_0"} for i, t in enumerate(("the", "Flunk"))]})
    assert agent.refused(new_lore("word", "x", quoting(clip, "funk")))
    assert agent.sent(new_lore("word", "x", quoting(clip, "flunk")))


def test_a_quote_that_is_not_in_its_clip_is_dropped_alone(agent, lore_clip):
    good, bad = lore_clip("a", "the flunk is late"), lore_clip("b", "nothing here")
    item = new_lore("word", "Flunk", {"video_id": good, "citations": [
        {"quote": "the flunk", "source": "speech"}, {"quote": "the flunk", "source": "title"}]},
        quoting(bad, "the flunk"), quoting("0" * 32, "the flunk"))
    [answer] = agent.send(item)
    assert answer["ok"] and answer["dropped"] == [
        {"video_id": good, "quote": "the flunk", "source": "title", "why": "not_in_clip"},
        {"video_id": bad, "quote": "the flunk", "source": "speech", "why": "not_in_clip"},
        {"video_id": "0" * 32, "quote": "the flunk", "source": "speech", "why": "unknown_clip"}]
    [cited] = agent.suggestion(answer["suggestion_id"])["clips"]
    assert cited["video_id"] == good and len(cited["citations"]) == 1


def test_a_suggestion_must_rest_on_a_clip_or_a_humans_words(agent):
    assert agent.refused(new_lore("fact", "x"))["code"] == "no_evidence"
    s = agent.sent(new_lore("fact", "x", words=[WORDS]))
    assert s["clips"] == [] and s["nights"] == 0


def test_a_highlight_compilation_is_no_evidence(agent, lore_clip, app):
    from fireshare import compilation, db
    from fireshare.source_note import SourceNote
    reel, clip = lore_clip("a reel", "the flunk"), lore_clip("a", "the flunk")
    with app.app_context():
        db.session.add(SourceNote(video_id=reel, kind=compilation.KIND))
        db.session.commit()
    answer = agent.refused(new_lore("word", "Flunk", quoting(reel, "flunk")))
    assert (answer["code"], answer["dropped"][0]["why"]) == ("no_evidence", "compilation")
    [answer] = agent.send(new_lore("word", "Flunk", quoting(reel, "flunk"), quoting(clip, "flunk"),
                                   words=[{**WORDS, "video_id": reel}]))
    assert answer["ok"] and [d["video_id"] for d in answer["dropped"]] == [reel, reel]
    s = agent.suggestion(answer["suggestion_id"])
    assert [c["video_id"] for c in s["clips"]] == [clip] and s["words"][0]["video_id"] is None


def test_a_new_gag_needs_three_gaming_nights(agent, nights):
    cited = [quoting(clip, "the lamp again") for clip in nights]
    answer = agent.refused(new_lore("gag", "The lamp", *cited[:2]))
    assert (answer["code"], answer["nights"]) == ("nights", 2)
    assert agent.sent(new_lore("gag", "The lamp", *cited))["nights"] == 3


@pytest.mark.parametrize("kind", ["person", "fact", "word"])
def test_the_other_kinds_need_only_one_clip(agent, nights, kind):
    assert agent.sent(new_lore(kind, "x", quoting(nights[0], "the lamp again")))["nights"] == 1


def test_a_gag_on_a_humans_words_needs_no_nights(agent, nights):
    assert agent.sent(new_lore("gag", "The lamp", quoting(nights[0], "the lamp again"), words=[WORDS]))


def test_what_counts_as_one_gaming_night(agent, lore_clip):
    """A night runs into the next morning, in the group's own time (two hours ahead of UTC in May)."""
    late = [lore_clip("a", "lamp", datetime(2026, 5, 1, 18)), lore_clip("b", "lamp", datetime(2026, 5, 2, 3, 59)),
            lore_clip("c", "lamp", datetime(2026, 5, 2, 4, 1))]
    cited = [quoting(clip, "lamp") for clip in late]
    assert agent.refused(new_lore("gag", "x", *cited))["nights"] == 2
    unknown = lore_clip("d", "lamp", datetime(2026, 5, 9, 18), uploaded=True)  # its upload is all that is known
    assert agent.sent(new_lore("gag", "x", *cited, quoting(unknown, "lamp")))["nights"] == 3


def test_a_title_shows_a_gag_and_a_summary_does_not(agent, lore_clip):
    clips = [lore_clip("The Lamp!", night=n, summary="They joke about the lamp.") for n in (1, 2, 3)]
    answer = agent.refused(new_lore("gag", "The lamp", *(quoting(c, "the lamp", source="summary") for c in clips)))
    assert answer["code"] == "no_evidence" and {d["why"] for d in answer["dropped"]} == {"summary"}
    assert agent.sent(new_lore("fact", "Lamps", quoting(clips[0], "joke about", source="summary")))
    assert agent.sent(new_lore("gag", "The lamp", *(quoting(c, "the lamp", source="title") for c in clips)))


def test_what_is_missing_is_called_missing(agent, lore_clip, add_lore):
    clip = lore_clip("a", "the flunk")
    good = new_lore("word", "Flunk", quoting(clip, "flunk"))
    for value in ("", "  ", None):
        assert agent.refused({**good, "reason": value})["error"] == "reason is required."
    assert agent.refused({**good, "reason": 5})["error"] == "reason must be a text."
    nothing = "Nothing it cites holds: it needs a quote that is in its clip, or a human's words."
    for kind in ("word", "gag"):
        answer = agent.refused(new_lore(kind, "x", quoting(clip, "never said"), explanation="x"))
        assert (answer["code"], answer["error"]) == ("no_evidence", nothing)
