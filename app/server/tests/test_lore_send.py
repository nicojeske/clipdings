"""Sending Lore Suggestions: what a send stores, a trial, a run sent twice, and who may send."""
import pytest

from conftest import bearer, new_lore, quoting

SEND = "/api/lore/runs"
READ = "/api/lore"
WORDS = {"text": "We say that every time.", "origin": "review_note", "compilation": "reel-7",
         "written_at": "2026-05-04T10:00:00+02:00"}


def test_a_new_suggestion_waits_with_all_it_rests_on(agent, person, lore_clip, admin_client):
    ana = person("Ana")["id"]
    clip = lore_clip("At the lake", "so today the Flunk is late again", summary="Ana waits for the flunk.")
    item = new_lore("word", "Flunk", {"video_id": clip, "citations": [
        {"quote": "the flunk is late", "source": "speech"}, {"quote": "at the lake", "source": "title"},
        {"quote": "waits for the flunk", "source": "summary"}]}, words=[{**WORDS, "video_id": clip}],
        spellings=[" Flunk "], misheard=["Funk"], person_ids=[ana])
    [answer] = agent.send(item)
    assert answer["ok"] is True and answer["type"] == "new" and answer["dropped"] == []
    [s] = agent.read()["suggestions"]
    assert s["id"] == answer["suggestion_id"]
    assert (s["type"], s["state"], s["reason"]) == ("new", "waiting", "It keeps coming up.")
    assert s["parts"] == {"kind": "word", "name": "Flunk", "explanation": "What it means.", "spellings": ["Flunk"],
                          "misheard": ["Funk"], "person_ids": [ana]}
    [cited] = s["clips"]
    assert (cited["video_id"], cited["title"], cited["night"]) == (clip, "At the lake", "2026-05-01")
    assert cited["citations"] == [
        {"time": 2.0, "quote": "the flunk is late", "source": "speech"},
        {"time": None, "quote": "at the lake", "source": "title"},
        {"time": None, "quote": "waits for the flunk", "source": "summary"}]
    assert s["nights"] == 1
    assert s["words"] == [{"text": "We say that every time.", "origin": "review_note", "compilation": "reel-7",
                           "written_at": "2026-05-04T08:00:00+00:00", "video_id": clip, "new": False}]
    assert s["sent_at"].endswith("+00:00") and s["judged"] is None and s["came_back"] is None
    # nothing enters Group Lore without an admin's OK
    lore = admin_client.get("/api/library/group-lore").get_json()
    assert lore["entries"] == [] and lore["note"] == ""
