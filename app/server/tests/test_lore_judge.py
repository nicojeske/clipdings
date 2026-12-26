"""Judging new Lore Suggestions: accept with and without edits, both ways to dismiss, take back,
several at once, and two people judging the same one."""
import pytest

from conftest import new_lore, quoting, verdict

JUDGE = "/api/lore/judgements"
WORDS = {"text": "That's our running gag.", "origin": "brief", "compilation": "reel-7",
         "written_at": "2026-05-04T10:00:00+00:00"}


@pytest.fixture
def clips(lore_clip):
    return [lore_clip(f"c{n}", "well the lamp fell", night=n) for n in range(1, 4)]


@pytest.fixture
def gag(agent, clips):
    """A waiting gag on three Clips and a human's words."""
    return agent.sent(new_lore("gag", "The lamp", *(quoting(c, "the lamp") for c in clips), words=[WORDS],
                               spellings=["Lampe"], misheard=["Lambe"]))


def in_browser(client, *judgements):
    resp = client.post(JUDGE, json={"judgements": list(judgements)})
    assert resp.status_code == 200, resp.get_data(as_text=True)
    return resp.get_json()


def lore(client):
    return client.get("/api/library/group-lore").get_json()


def test_an_accepted_suggestion_is_an_entry(agent, gag, clips, person, admin_client):
    answer = in_browser(admin_client, verdict(gag, "accept"))
    [result] = answer["results"]
    assert result["ok"] is True and answer["waiting"] == 0
    [entry] = lore(admin_client)["entries"]
    assert {k: entry[k] for k in ("kind", "name", "explanation", "spellings", "misheard", "persons", "began")} == {
        "kind": "gag", "name": "The lamp", "explanation": "What it means.", "spellings": ["Lampe"],
        "misheard": ["Lambe"], "persons": [], "began": "suggestion"}
    assert [(c["video_id"], c["added_at"], c["citations"]) for c in entry["clips"]] == [
        (c, None, [{"time": 1.0, "quote": "the lamp", "source": "speech"}]) for c in clips]
    assert entry["words"] == [{**WORDS, "video_id": None}]
    assert entry["last_change"]["by"]["username"] == "admin"
    # kept as it was proposed, linked to the entry
    accepted = agent.suggestion(gag["id"])
    assert result["suggestion"] == accepted and result["entry"]["id"] == entry["id"]
    assert (accepted["state"], accepted["parts"], accepted["clips"]) == ("accepted", gag["parts"], gag["clips"])
    assert accepted["entry"] == {"id": entry["id"], "kind": "gag", "name": "The lamp", "deleted": False}
    assert accepted["judged"]["by"]["username"] == "admin" and accepted["judged"]["edited"] is False


def test_an_edited_accept_keeps_what_was_proposed(agent, gag, clips, person, admin_client):
    ana = person("Ana")["id"]
    [result] = agent.judge(verdict(gag, "accept", parts={"name": "Lamps", "person_ids": [ana], "misheard": []},
                                   without_clips=[clips[1]]))
    entry = result["entry"]
    assert (entry["name"], entry["misheard"], entry["spellings"]) == ("Lamps", [], ["Lampe"])
    assert [p["name"] for p in entry["persons"]] == ["Ana"]
    assert [c["video_id"] for c in entry["clips"]] == [clips[0], clips[2]]
    # a clip struck from a gag is remembered like one that was removed from it
    assert [c["video_id"] for c in entry["removed_clips"]] == [clips[1]]
    s = agent.suggestion(gag["id"])
    assert s["parts"] == gag["parts"] and s["judged"]["edited"] is True
    assert [c["struck"] for c in s["clips"]] == [False, True, False]


def test_an_admin_is_bound_only_by_the_form(agent, gag, clips):
    [refused] = agent.judge(verdict(gag, "accept", parts={"explanation": ""}))
    assert (refused["ok"], refused["code"]) == (False, "form") and "explanation" in refused["error"]
    assert agent.suggestion(gag["id"]) == gag
    [result] = agent.judge(verdict(gag, "accept", without_clips=clips))
    assert result["ok"] and result["entry"]["clips"] == []


@pytest.mark.parametrize("how", ["not_yet", "never"])
def test_a_dismissed_suggestion_is_no_lore_and_can_still_be_accepted(agent, gag, how, admin_client):
    [result] = agent.judge(verdict(gag, how))
    s = agent.suggestion(gag["id"])
    assert result["suggestion"] == s and result["entry"] is None
    assert s["state"] == how and s["judged"]["at"] and s["judged"]["by"]["username"] == "admin"
    assert lore(admin_client)["entries"] == []
    assert in_browser(admin_client, verdict(s, "accept"))["results"][0]["ok"]
    assert [e["name"] for e in lore(admin_client)["entries"]] == ["The lamp"]


@pytest.mark.parametrize("how", ["not_yet", "never"])
def test_a_dismissal_can_be_taken_back(agent, gag, how, admin_client):
    agent.judge(verdict(gag, how))
    assert admin_client.get("/api/lore/suggestions/count").get_json() == {"waiting": 0}
    answer = in_browser(admin_client, verdict(agent.suggestion(gag["id"]), "take_back"))
    assert answer["results"][0]["ok"] and answer["waiting"] == 1
    s = agent.suggestion(gag["id"])
    assert s["state"] == "waiting" and s["judged"] is None and s["came_back"] is None
    assert admin_client.get("/api/lore/suggestions/count").get_json() == {"waiting": 1}


def test_a_dismissal_can_be_changed_to_the_other_kind(agent, gag):
    agent.judge(verdict(gag, "not_yet"))
    assert agent.judge(verdict(agent.suggestion(gag["id"]), "never"))[0]["ok"]
    assert agent.suggestion(gag["id"])["state"] == "never"


@pytest.mark.parametrize("first", ["accept", "not_yet", "never"])
@pytest.mark.parametrize("second", ["accept", "not_yet", "never"])
def test_the_first_judgement_counts_and_the_second_learns_what_happened(agent, gag, admin_client, first, second):
    assert agent.judge(verdict(gag, first))[0]["ok"]
    before = agent.read()
    [told] = in_browser(admin_client, verdict(gag, second))["results"]
    assert (told["ok"], told["code"]) == (False, "judged") and "admin" in told["error"]
    assert told["suggestion"] == agent.suggestion(gag["id"])
    assert told["suggestion"]["state"] == {"accept": "accepted"}.get(first, first)
    assert agent.read() == before


def test_a_judgement_of_an_outdated_version_gets_the_newer_one(agent, gag, clips, admin_client):
    admin_client.delete(f"/api/video/delete/{clips[0]}")
    [told] = in_browser(admin_client, verdict(gag, "accept"))["results"]
    assert (told["ok"], told["code"]) == (False, "outdated")
    assert told["suggestion"] == agent.suggestion(gag["id"]) and len(told["suggestion"]["clips"]) == 2
    assert lore(admin_client)["entries"] == []
    assert agent.judge(verdict(told["suggestion"], "accept"))[0]["ok"]


def test_an_accepted_suggestion_is_not_judged_again(agent, gag):
    agent.judge(verdict(gag, "accept"))
    before = agent.read()
    for again in ("accept", "not_yet", "never", "take_back"):
        [told] = agent.judge(verdict(agent.suggestion(gag["id"]), again))
        assert told["code"] == "judged"
    assert agent.read() == before


def test_several_are_judged_each_on_its_own(agent, gag, lore_clip, admin_client):
    other = agent.sent(new_lore("word", "Flunk", quoting(lore_clip("a", "flunk", night=9), "flunk")))
    answer = in_browser(admin_client, verdict(gag, "accept", parts={"name": ""}), {"id": "nope", "verdict": "never"},
                        verdict(other, "accept"))
    assert [(r["id"], r["ok"], r.get("code")) for r in answer["results"]] == [
        (gag["id"], False, "form"), ("nope", False, "unknown"), (other["id"], True, None)]
    assert answer["waiting"] == 1
    assert [e["name"] for e in lore(admin_client)["entries"]] == ["Flunk"]


@pytest.mark.parametrize("wrong", [
    {"verdict": "maybe"}, {"version": None}, {"parts": "x"}, {"without_clips": "x"}, {"without_clips": ["nope"]},
    {"extra": 1}, {"verdict": "never", "parts": {"name": "x"}}, {"choose": {"name": "suggested"}},
])
def test_a_malformed_judgement_is_refused(agent, gag, wrong):
    [told] = agent.judge({**verdict(gag, "accept"), **wrong})
    assert (told["ok"], told["code"]) == (False, "form"), told
    assert agent.suggestion(gag["id"]) == gag


@pytest.mark.parametrize("body", [{}, {"judgements": {}}, {"judgements": ["x"]}, {"judgements": [{}] * 501}])
def test_a_body_that_judges_nothing_is_a_400(admin_client, body):
    assert admin_client.post(JUDGE, json=body).status_code == 400
