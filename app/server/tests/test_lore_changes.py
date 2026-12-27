"""Suggested changes and removals of an entry: sending them, accepting them, and what happens when
somebody edits or deletes the entry by hand meanwhile."""
from datetime import datetime

import pytest

from conftest import lore_change, lore_more, lore_removal, quoting, verdict

ENTRIES = "/api/admin/group-lore/entries"
WORDS = {"text": "No, it's the other way round.", "origin": "caption"}


@pytest.fixture
def clip(lore_clip):
    return lore_clip("a", "the lamp fell on Bo")


@pytest.fixture
def entry(agent, add_lore):
    """A fact written by hand, as the agent reads it."""
    return agent.entry(add_lore("fact", "The lamp", explanation="It fell on Ana.", spellings=["Lampe"],
                                misheard=["Lambe"])["id"])


@pytest.fixture
def edit(admin_client, entry):
    """edit(**parts): somebody edits the entry by hand."""
    def _edit(**parts):
        resp = admin_client.put(f"{ENTRIES}/{entry['id']}", json=parts)
        assert resp.status_code == 200, resp.get_data(as_text=True)
        return resp.get_json()
    return _edit


def test_a_change_touches_only_its_own_parts(agent, entry, clip, edit):
    s = agent.sent(lore_change(entry, quoting(clip, "fell on Bo"), explanation="It fell on Bo.", spellings=["Lampe"]))
    assert (s["type"], s["entry"]["id"], s["reason"]) == ("change", entry["id"], "It is said otherwise now.")
    assert s["parts"] == {"explanation": "It fell on Bo."}  # the spellings are no change
    assert s["old"] == s["now"] == {"explanation": "It fell on Ana."} and s["choose"] == []
    edit(name="Lamps", spellings=["Lampe", "Lampen"])
    s = agent.suggestion(s["id"])
    assert s["choose"] == [] and s["entry"]["name"] == "Lamps"
    [result] = agent.judge(verdict(s, "accept"))
    now = agent.entry(entry["id"])
    assert result["entry"] == now
    assert (now["name"], now["explanation"], now["spellings"], now["began"]) == (
        "Lamps", "It fell on Bo.", ["Lampe", "Lampen"], "hand")
    assert [c["video_id"] for c in now["clips"]] == [clip]
    s = agent.suggestion(s["id"])
    assert s["state"] == "accepted" and s["parts"] == {"explanation": "It fell on Bo."}
    assert agent.judge(verdict(s, "accept"))[0]["code"] == "judged"
    # the only copy of the old text
    assert s["old"] == {"kind": "fact", "name": "Lamps", "explanation": "It fell on Ana.",
                        "spellings": ["Lampe", "Lampen"], "misheard": ["Lambe"], "person_ids": []}


def test_what_a_change_is_refused_for(agent, entry, clip, edit):
    good = quoting(clip, "the lamp")
    assert agent.refused(lore_change(entry, explanation="x"))["code"] == "no_evidence"
    assert agent.refused(lore_change(entry, good, name="The lamp"))["code"] == "no_change"
    assert agent.refused(lore_change(entry, good, misheard=["Lampe"]))["code"] == "form"
    assert agent.refused(lore_change(entry, good))["code"] == "form"
    assert agent.refused(lore_change({**entry, "id": "nope"}, good, name="x"))["code"] == "unknown"
    assert agent.refused({**lore_change(entry, good, name="x"), "entry_version": None})["code"] == "form"
    edit(name="Edited")
    answer = agent.refused(lore_change(entry, good, name="x"))
    assert answer["code"] == "outdated" and "edited" in answer["error"]
    assert agent.sent(lore_change(agent.entry(entry["id"]), good, name="x"))


def test_a_changed_gag_needs_no_three_nights(agent, add_lore, clip):
    gag = agent.entry(add_lore("gag", "Falling lamps", explanation="They fall.")["id"])
    s = agent.sent(lore_change(gag, quoting(clip, "the lamp"), explanation="They always fall."))
    assert agent.judge(verdict(s, "accept"))[0]["entry"]["clips"][0]["added_at"] is None


def test_an_entry_has_one_waiting_suggestion(agent, entry, clip, lore_clip):
    first = agent.sent(lore_change(entry, quoting(clip, "the lamp"), name="Lamps"))
    other = quoting(lore_clip("b", "the lamp"), "the lamp")
    for item in (lore_change(entry, other, explanation="Another."), lore_removal(entry, other)):
        answer = agent.refused(item)
        assert (answer["code"], answer["suggestion_id"]) == ("waiting", first["id"])
    agent.judge(verdict(first, "not_yet"))
    assert agent.sent(lore_change(entry, other, explanation="Another."))


@pytest.mark.parametrize("how", ["not_yet", "never"])
def test_the_same_change_does_not_come_back_as_a_new_one(agent, entry, clip, lore_clip, how):
    s = agent.sent(lore_change(entry, quoting(clip, "the lamp"), name="Lamps"))
    agent.judge(verdict(s, how))
    answer = agent.refused(lore_change(entry, quoting(lore_clip("b", "the lamp"), "the lamp"), name="Lamps"))
    assert (answer["code"], answer["suggestion_id"]) == (how, s["id"])
    assert '"Lamps"' in answer["error"]


@pytest.mark.parametrize("how", ["not_yet", "never"])
def test_a_removal_comes_back_as_a_new_one_only_on_another_ground(agent, entry, clip, lore_clip, add_lore, how):
    twin, other_twin = (add_lore("fact", name, explanation="The same.")["id"] for name in ("Twin", "Triplet"))
    other = quoting(lore_clip("b", "the lamp"), "the lamp")

    def dismissed(item):
        s = agent.sent(item)
        agent.judge(verdict(s, how))
        return s["id"]

    def refused_for(item):
        answer = agent.refused(item)
        assert answer["code"] == how
        return answer["suggestion_id"]

    # contradicted is one ground, whatever contradicts the entry
    contradicted = dismissed(lore_removal(entry, quoting(clip, "the lamp"), words=[WORDS]))
    for again in (lore_removal(entry, quoting(clip, "fell on Bo")), lore_removal(entry, other),
                  lore_removal(entry, words=[{**WORDS, "text": "It never fell."}])):
        assert refused_for(again) == contradicted
    # each entry that says the same is another one
    double = dismissed(lore_removal(entry, same_as=twin))
    assert refused_for(lore_removal(entry, other, same_as=twin)) == double
    assert refused_for(lore_removal(entry, other)) == contradicted
    assert agent.sent(lore_removal(entry, same_as=other_twin))


def test_a_not_yet_removal_returns_with_later_evidence_only(agent, entry, clip, lore_clip):
    s = agent.sent(lore_removal(entry, quoting(clip, "the lamp")))
    agent.judge(verdict(s, "not_yet"))
    s = agent.suggestion(s["id"])
    before, after = (quoting(lore_clip(t, "the lamp", reviewed=at), "the lamp") for t, at in (
        ("before", datetime(2020, 1, 1)), ("after", datetime(2100, 1, 1))))
    assert agent.refused(lore_removal(entry, before))["code"] == "not_yet"
    assert agent.refused(lore_more("return", s, before))["code"] == "no_new_evidence"
    assert agent.sent(lore_more("return", s, after))["came_back"]


def test_the_same_part_edited_meanwhile_demands_a_choice(agent, entry, clip, edit, admin_client):
    s = agent.sent(lore_change(entry, quoting(clip, "fell on Bo"), explanation="It fell on Bo.", name="Lamps"))
    edit(explanation="It fell on Cleo.")
    # what the admin saw before the edit is outdated
    [told] = agent.judge(verdict(s, "accept"))
    assert told["code"] == "outdated"
    s = told["suggestion"]
    assert s["choose"] == ["explanation"]
    assert (s["old"]["explanation"], s["now"]["explanation"], s["parts"]["explanation"]) == (
        "It fell on Ana.", "It fell on Cleo.", "It fell on Bo.")
    [told] = agent.judge(verdict(s, "accept"))
    assert (told["ok"], told["code"], told["parts"]) == (False, "choice_needed", ["explanation"])
    assert agent.entry(entry["id"])["explanation"] == "It fell on Cleo."
    assert agent.judge(verdict(s, "accept", choose={"name": "now"}))[0]["code"] == "choice_needed"
    assert agent.judge(verdict(s, "accept", choose={"explanation": "mine"}))[0]["code"] == "form"


@pytest.mark.parametrize("picked,text", [
    ({"choose": {"explanation": "now"}}, "It fell on Cleo."),
    ({"choose": {"explanation": "suggested"}}, "It fell on Bo."),
    ({"parts": {"explanation": "It fell on both."}}, "It fell on both."),
])
def test_the_admin_picks_one_of_the_two_texts(agent, entry, clip, edit, picked, text):
    s = agent.sent(lore_change(entry, quoting(clip, "fell on Bo"), explanation="It fell on Bo.", name="Lamps"))
    edit(explanation="It fell on Cleo.")
    [result] = agent.judge(verdict(agent.suggestion(s["id"]), "accept", **picked))
    assert result["ok"] and (result["entry"]["explanation"], result["entry"]["name"]) == (text, "Lamps")


def test_an_edit_that_covers_the_change_makes_it_disappear(agent, entry, clip, edit, admin_client):
    s = agent.sent(lore_change(entry, quoting(clip, "the lamp"), name="Lamps", spellings=["Lampe", "Lampen"],
                               misheard=[]))
    edit(name="Lamps")
    s = agent.suggestion(s["id"])
    assert s["state"] == "waiting" and s["choose"] == []
    edit(spellings=["Lampen", "Lampe", "Lampion"], misheard=["Lampn"])  # has all that was to be added, and more
    assert agent.read()["suggestions"] == []
    assert admin_client.get("/api/lore/suggestions/count").get_json() == {"waiting": 0}
    [told] = agent.judge(verdict(s, "accept"))
    assert (told["code"], told["suggestion"]) == ("gone", None) and "edited by hand" in told["error"]
    assert agent.entry(entry["id"])["spellings"] == ["Lampen", "Lampe", "Lampion"]
    assert agent.sent(lore_change(agent.entry(entry["id"]), quoting(clip, "the lamp"), explanation="New."))


def test_a_part_the_edit_has_already_is_left_as_edited(agent, entry, clip, edit):
    s = agent.sent(lore_change(entry, quoting(clip, "the lamp"), name="Lamps", spellings=["Lampe", "Lampen"]))
    edit(spellings=["Lampe", "Lampen", "Lampion"])
    [result] = agent.judge(verdict(agent.suggestion(s["id"]), "accept"))
    assert result["ok"] and result["entry"]["spellings"] == ["Lampe", "Lampen", "Lampion"]


def test_a_removal_needs_a_contradiction_or_the_entry_that_says_the_same(agent, entry, clip, add_lore):
    twin = add_lore("fact", "Twin", explanation="The same.")
    assert agent.refused(lore_removal(entry))["code"] == "no_evidence"
    assert agent.refused(lore_removal(entry, same_as="nope"))["code"] == "unknown"
    assert agent.refused(lore_removal(entry, same_as=entry["id"]))["code"] == "form"
    assert agent.refused({**lore_removal(entry, quoting(clip, "lamp")), "parts": {}})["code"] == "form"
    s = agent.sent(lore_removal(entry, same_as=twin["id"]))
    assert s["same_as"] == {"id": twin["id"], "kind": "fact", "name": "Twin", "deleted": False} and s["parts"] == {}
    agent.judge(verdict(s, "accept"))
    assert [e["name"] for e in agent.read()["entries"]] == ["Twin"]


@pytest.mark.parametrize("evidence", ["clip", "words"])
def test_an_accepted_removal_takes_the_entry_away_and_keeps_its_text(agent, entry, clip, evidence, admin_client):
    s = agent.sent(lore_removal(entry, quoting(clip, "fell on Bo")) if evidence == "clip"
                   else lore_removal(entry, words=[WORDS]))
    assert agent.judge(verdict(s, "accept", parts={"name": "x"}))[0]["code"] == "form"  # nothing to edit
    [result] = agent.judge(verdict(s, "accept"))
    assert result["ok"] and result["entry"] is None
    assert admin_client.get("/api/library/group-lore").get_json()["entries"] == []
    read = agent.read()
    assert read["entries"] == [] and read["deleted_entries"] == []  # nobody said "never"
    [s] = read["suggestions"]
    assert s["entry"] == {"id": entry["id"], "kind": "fact", "name": "The lamp", "deleted": True}
    assert s["old"]["explanation"] == "It fell on Ana." and s["old"]["spellings"] == ["Lampe"]
    assert agent.refused(lore_change(entry, quoting(clip, "the lamp"), name="x"))["code"] == "gone"
    assert agent.judge(verdict(s, "accept"))[0]["code"] == "judged"


def test_two_entries_that_name_each_other_do_not_both_go(agent, entry, add_lore):
    twin = agent.entry(add_lore("fact", "Twin", explanation="The same.")["id"])
    one, two = agent.sent(lore_removal(entry, same_as=twin["id"])), agent.sent(lore_removal(twin, same_as=entry["id"]))
    results = agent.judge(verdict(one, "accept"), verdict(two, "accept"))
    assert results[0]["ok"] and results[1]["code"] == "gone"
    assert [e["name"] for e in agent.read()["entries"]] == ["Twin"]


def test_an_entry_deleted_by_hand_counts_as_never_until_that_is_taken_back(agent, entry, clip, admin_client):
    waiting = agent.sent(lore_change(entry, quoting(clip, "the lamp"), name="Lamps"))
    assert admin_client.delete(f"{ENTRIES}/{entry['id']}").status_code == 204
    read = agent.read()
    assert read["entries"] == [] and read["suggestions"] == []
    [deleted] = read["deleted_entries"]
    assert (deleted["id"], deleted["name"], deleted["explanation"]) == (entry["id"], "The lamp", "It fell on Ana.")
    assert deleted["deleted"]["at"] and deleted["deleted"]["by"]["username"] == "admin"
    [told] = agent.judge(verdict(waiting, "accept"))
    assert told["code"] == "gone" and "deleted" in told["error"]
    for item in (lore_change(entry, quoting(clip, "the lamp"), name="x"), lore_removal(entry, quoting(clip, "lamp"))):
        assert agent.refused(item)["code"] == "never"
    assert admin_client.put(f"{ENTRIES}/{entry['id']}", json={"name": "x"}).status_code == 404

    [result] = agent.judge({"entry_id": entry["id"], "verdict": "take_back"})
    assert result["ok"] and result["entry"] == agent.entry(entry["id"]) == entry
    assert agent.read()["deleted_entries"] == []
    assert agent.suggestion(waiting["id"]) == waiting  # it waits again


def test_only_a_deletion_by_hand_can_be_taken_back(agent, entry, clip, admin_client):
    [told] = agent.judge({"entry_id": entry["id"], "verdict": "take_back"})
    assert (told["entry_id"], told["code"]) == (entry["id"], "not_deleted")
    s = agent.sent(lore_removal(entry, quoting(clip, "the lamp")))
    agent.judge(verdict(s, "accept"))
    [told] = agent.judge({"entry_id": entry["id"], "verdict": "take_back"})
    assert told["code"] == "not_deleted"
    assert agent.judge({"entry_id": "nope", "verdict": "take_back"})[0]["code"] == "unknown"
    assert agent.judge({"entry_id": entry["id"], "verdict": "accept"})[0]["code"] == "form"


def test_a_dismissed_change_can_not_wait_beside_another_one(agent, entry, clip, lore_clip):
    first = agent.sent(lore_change(entry, quoting(clip, "the lamp"), name="Lamps"))
    agent.judge(verdict(first, "never"))
    second = agent.sent(lore_change(entry, quoting(lore_clip("b", "the lamp"), "the lamp"), explanation="Another."))
    [told] = agent.judge(verdict(agent.suggestion(first["id"]), "take_back"))
    assert (told["code"], told["waiting_id"]) == ("other_waits", second["id"])
    # it can be accepted; the other one goes on waiting
    assert agent.judge(verdict(agent.suggestion(first["id"]), "accept"))[0]["ok"]
    assert agent.suggestion(second["id"])["state"] == "waiting"


def test_a_double_entry_goes_together_with_the_change_of_the_one_that_stays(agent, entry, clip, add_lore):
    twin = agent.entry(add_lore("fact", "Twin", explanation="The same.")["id"])
    adds, goes = agent.sent(lore_change(twin, quoting(clip, "the lamp"), explanation="The same, and it fell on Bo.")), \
        agent.sent(lore_removal(entry, same_as=twin["id"]))
    assert [r["ok"] for r in agent.judge(verdict(adds, "accept"), verdict(goes, "accept"))] == [True, True]
    assert [e["explanation"] for e in agent.read()["entries"]] == ["The same, and it fell on Bo."]


@pytest.mark.parametrize("parts,edited", [({}, False), ({"name": "The big lamp"}, True), ({"name": "The lamp"}, False)])
def test_an_edit_of_another_part_while_accepting_counts_as_an_edit(agent, add_lore, clip, parts, edited):
    entry = agent.entry(add_lore("fact", "The lamp", explanation="It fell on Ana.")["id"])
    s = agent.sent(lore_change(entry, quoting(clip, "fell on Bo"), explanation="It fell on Bo."))
    [result] = agent.judge(verdict(s, "accept", parts=parts))
    assert result["entry"]["explanation"] == "It fell on Bo." and result["entry"]["name"] == parts.get("name", "The lamp")
    assert result["suggestion"]["judged"]["edited"] is edited


def test_words_and_quotes_that_two_suggestions_cite_stand_once_and_stay_while_one_of_them_does(agent, entry, clip):
    said = {**WORDS, "compilation": "May reel", "written_at": "2026-05-09T18:00:00+00:00"}
    first = agent.sent(lore_change(entry, quoting(clip, "the lamp"), words=[said], name="Lamps"))
    [accepted] = agent.judge(verdict(first, "accept"))
    second = agent.sent(lore_change(accepted["entry"], quoting(clip, "the lamp"), words=[said, WORDS], misheard=["Lame"]))
    [result] = agent.judge(verdict(second, "accept", parts={"misheard": entry["misheard"]}))  # the text stays as it is
    without_link = {"video_id": None, "clip": None}
    alone = {"compilation": None, "written_at": None, **without_link}
    assert result["entry"]["words"] == [{**said, **without_link}, {**WORDS, **alone}]

    [undone] = agent.judge(verdict(accepted["suggestion"], "undo"))
    assert undone["ok"] and undone["entry"]["name"] == entry["name"]
    assert sorted(w["compilation"] or "" for w in undone["entry"]["words"]) == ["", "May reel"]
    assert undone["entry"]["clips"][0]["citations"] == result["entry"]["clips"][0]["citations"]


@pytest.mark.parametrize("second", ["accept", "take_back", "not_yet", "never"])
@pytest.mark.parametrize("first", ["not_yet", "never"])
def test_a_judgement_of_a_dismissed_one_whose_entry_was_edited_since_gets_the_newer_version(
        agent, entry, clip, edit, admin_client, first, second):
    s = agent.sent(lore_change(entry, quoting(clip, "fell on Bo"), explanation="It fell on Bo."))
    [seen] = agent.judge(verdict(s, first))
    edit(explanation="It fell on Cleo.")
    [told] = agent.judge(verdict(seen["suggestion"], second))
    assert (told["ok"], told["code"]) == (False, "outdated") and "newer" in told["error"]
    assert told["suggestion"] == agent.suggestion(s["id"]) and told["suggestion"]["choose"] == ["explanation"]
    assert agent.entry(entry["id"])["explanation"] == "It fell on Cleo."
    # one that somebody judged since was not edited, but judged
    agent.judge(verdict(told["suggestion"], "take_back"))
    assert agent.judge(verdict(told["suggestion"], second))[0]["code"] == "outdated"  # it waits by now
    agent.judge(verdict(agent.suggestion(s["id"]), "never"))
    assert agent.judge(verdict(told["suggestion"], second))[0]["code"] == "judged"
    # and one whose entry is gone is not shown again to be judged
    seen = agent.suggestion(s["id"])
    admin_client.delete(f"{ENTRIES}/{entry['id']}")
    if second in ("accept", "take_back"):
        assert agent.judge(verdict(seen, second))[0]["code"] == "gone"
