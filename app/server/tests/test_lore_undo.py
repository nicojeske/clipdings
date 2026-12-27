"""Undo of a judgement brings back the state before, of the suggestion and of Group Lore."""
from datetime import datetime, timedelta, timezone

import pytest

from conftest import lore_change, lore_more, lore_removal, new_lore, quoting, verdict

ENTRIES = "/api/admin/group-lore/entries"
WORDS = {"text": "No, it's the other way round.", "origin": "caption"}


@pytest.fixture
def clip(lore_clip):
    return lore_clip("a", "the lamp fell on Bo")


@pytest.fixture
def entry(agent, add_lore):
    return agent.entry(add_lore("fact", "The lamp", explanation="It fell on Ana.", spellings=["Lampe"])["id"])


@pytest.fixture
def gag(agent, add_lore, cite, clip):
    """An accepted gag that lists `clip` with one quote."""
    made = add_lore("gag", "The lamp", explanation="Somebody always hits the lamp.")
    cite(made, clip, "the lamp", 1.0)
    return agent.entry(made["id"])


def undo(agent, suggestion_id):
    [result] = agent.judge(verdict(agent.suggestion(suggestion_id), "undo"))
    return result


def test_undoing_an_accepted_new_entry_takes_it_away_without_a_never(agent, clip, admin_client):
    before = agent.read()
    s = agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp"), words=[WORDS], spellings=["Lampe"]))
    waiting = agent.read()
    [accepted] = agent.judge(verdict(s, "accept", parts={"name": "Lamps"}))
    result = undo(agent, s["id"])
    assert result["ok"] and result["entry"] is None and result["suggestion"] == s
    assert agent.read() == waiting and waiting["entries"] == before["entries"] == waiting["deleted_entries"] == []
    # accepted again, links to the entry hold
    [again] = agent.judge(verdict(s, "accept"))
    assert again["entry"]["id"] == accepted["entry"]["id"] and again["entry"]["name"] == "Lamp"
    assert len(again["entry"]["clips"]) == len(again["entry"]["words"]) == 1


def test_a_clip_struck_out_is_back_after_the_undo(agent, lore_clip):
    clips = [lore_clip(f"c{n}", "the lamp", night=n) for n in (1, 2, 3)]
    s = agent.sent(new_lore("gag", "The lamp", *(quoting(c, "the lamp") for c in clips)))
    for _ in range(2):
        [accepted] = agent.judge(verdict(s, "accept", without_clips=clips[:1]))
        assert [c["struck"] for c in accepted["suggestion"]["clips"]] == [True, False, False]
        assert [c["video_id"] for c in accepted["entry"]["removed_clips"]] == clips[:1]
        assert undo(agent, s["id"])["suggestion"] == s
    assert len(agent.judge(verdict(s, "accept"))[0]["entry"]["clips"]) == 3


def test_an_undone_entry_accepted_again_remembers_what_happened_to_its_clips(agent, lore_clip, admin_client):
    wrong, good, more, joined = (lore_clip(t, "the lamp fell", night=n) for n, t in enumerate("abcd", 1))
    s = agent.sent(new_lore("gag", "The lamp", *(quoting(c, "the lamp") for c in (wrong, good, more))))
    [accepted] = agent.judge(verdict(s, "accept"))
    entry_id = accepted["entry"]["id"]
    assert admin_client.delete(f"{ENTRIES}/{entry_id}/clips/{wrong}").status_code == 200
    joins = {"type": "clips", "entry_id": entry_id, "clips": [quoting(joined, "the lamp")]}
    assert agent.send(joins)[0]["added"] == [joined]
    before = agent.entry(entry_id)

    result = undo(agent, s["id"])
    assert result["entry"] is None and result["suggestion"] == s
    read = agent.read()
    assert read["entries"] == read["deleted_entries"] == []
    assert agent.refused(joins)["code"] == "unknown"  # there is no such entry for now

    [again] = agent.judge(verdict(s, "accept"))
    assert {k: again["entry"][k] for k in ("id", "clips", "removed_clips")} == {
        k: before[k] for k in ("id", "clips", "removed_clips")}
    [answer] = agent.send({**joins, "clips": [quoting(wrong, "the lamp")]})
    assert answer["ok"] is False and answer["dropped"][0]["why"] == "removed"


def test_a_clip_left_out_of_an_undone_entry_stays_out_though_it_had_joined_it(agent, clip, lore_clip):
    joined = lore_clip("b", "the lamp", night=2)
    s = agent.sent(new_lore("gag", "The lamp", quoting(clip, "the lamp"), words=[WORDS]))
    entry = agent.judge(verdict(s, "accept"))[0]["entry"]
    agent.send({"type": "clips", "entry_id": entry["id"], "clips": [quoting(joined, "the lamp")]})
    undo(agent, s["id"])
    s = agent.sent(lore_more("extend", s, quoting(joined, "the lamp")))
    [accepted] = agent.judge(verdict(s, "accept", without_clips=[joined]))
    assert [c["video_id"] for c in accepted["entry"]["clips"]] == [clip]
    assert [c["video_id"] for c in accepted["entry"]["removed_clips"]] == [joined]


def test_undoing_an_accepted_change_brings_the_old_text_back(agent, entry, clip):
    s = agent.sent(lore_change(entry, quoting(clip, "fell on Bo"), words=[WORDS], explanation="It fell on Bo.",
                               name="Lamps"))
    waiting = agent.read()
    assert agent.judge(verdict(s, "accept"))[0]["entry"] != entry
    result = undo(agent, s["id"])
    assert result["ok"] and result["entry"] == entry and result["suggestion"] == s
    assert agent.read() == waiting


def test_undoing_an_accepted_removal_brings_the_entry_back(agent, gag, clip, admin_client):
    s = agent.sent(lore_removal(gag, words=[WORDS]))
    waiting = agent.read()
    agent.judge(verdict(s, "accept"))
    assert agent.entry(gag["id"]) is None
    result = undo(agent, s["id"])
    assert result["ok"] and result["entry"] == gag
    assert agent.read() == waiting
    assert [e["id"] for e in admin_client.get("/api/library/group-lore").get_json()["entries"]] == [gag["id"]]


def test_undoing_the_change_of_a_gag_leaves_what_others_did_to_its_clips(agent, gag, clip, lore_clip, admin_client):
    struck, given, joined = (lore_clip(t, "the lamp") for t in ("struck", "given", "joined"))
    s = agent.sent(lore_change(gag, quoting(clip, "fell on Bo"), quoting(struck, "the lamp"), quoting(given, "the lamp"),
                               name="Lamps"))
    [result] = agent.judge(verdict(s, "accept", without_clips=[struck]))
    assert [c["video_id"] for c in result["entry"]["removed_clips"]] == [struck]
    agent.send({"type": "clips", "entry_id": gag["id"], "clips": [quoting(joined, "the lamp")]})
    now = undo(agent, s["id"])["entry"]
    assert {c["video_id"]: [q["quote"] for q in c["citations"]] for c in now["clips"]} == {
        clip: ["the lamp"], joined: ["the lamp"]}
    assert now["removed_clips"] == [] and now["name"] == "The lamp"


@pytest.mark.parametrize("how", ["not_yet", "never"])
def test_undoing_a_dismissal_and_undoing_a_take_back(agent, clip, how):
    s = agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp")))
    agent.judge(verdict(s, how))
    dismissed = agent.suggestion(s["id"])
    agent.judge(verdict(dismissed, "take_back"))
    assert undo(agent, s["id"])["suggestion"] == dismissed  # with who and when
    assert undo(agent, s["id"])["suggestion"] == s


def test_undoing_the_accept_of_a_dismissed_one_dismisses_it_again(agent, clip):
    s = agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp")))
    agent.judge(verdict(s, "never"))
    dismissed = agent.suggestion(s["id"])
    agent.judge(verdict(dismissed, "accept"))
    assert undo(agent, s["id"])["suggestion"] == dismissed
    assert agent.read()["entries"] == []


def test_several_are_undone_at_once(agent, lore_clip):
    sent = [agent.sent(new_lore("word", f"w{n}", quoting(lore_clip(f"c{n}", "the lamp"), "the lamp"))) for n in range(3)]
    before = agent.read()
    results = agent.judge(*(verdict(s, v) for s, v in zip(sent, ("accept", "not_yet", "never"))))
    undone = agent.judge(*(verdict(r["suggestion"], "undo") for r in results))
    assert [r["suggestion"] for r in undone] == sent and agent.read() == before


def test_an_undo_overwrites_no_later_edit(agent, entry, clip, admin_client):
    s = agent.sent(lore_change(entry, quoting(clip, "fell on Bo"), explanation="It fell on Bo."))
    agent.judge(verdict(s, "accept"))
    accepted = agent.suggestion(s["id"])
    admin_client.put(f"{ENTRIES}/{entry['id']}", json={"name": "By hand"})
    [told] = agent.judge(verdict(accepted, "undo"))
    assert (told["ok"], told["code"]) == (False, "entry_changed")
    assert agent.entry(entry["id"])["name"] == "By hand" and agent.suggestion(s["id"])["state"] == "accepted"


def test_a_new_entry_deleted_by_hand_is_not_undone(agent, clip, admin_client):
    s = agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp")))
    [accepted] = agent.judge(verdict(s, "accept"))
    admin_client.delete(f"{ENTRIES}/{accepted['entry']['id']}")
    [told] = agent.judge(verdict(accepted["suggestion"], "undo"))
    assert told["code"] == "entry_changed"
    agent.judge({"entry_id": accepted["entry"]["id"], "verdict": "take_back"})
    assert undo(agent, s["id"])["ok"]


def test_two_changes_are_undone_last_first(agent, entry, clip, lore_clip):
    first = agent.sent(lore_change(entry, quoting(clip, "the lamp"), explanation="One."))
    agent.judge(verdict(first, "accept"))
    second = agent.sent(lore_change(agent.entry(entry["id"]), quoting(lore_clip("b", "the lamp"), "the lamp"),
                                    explanation="Two."))
    agent.judge(verdict(second, "accept"))
    [told] = agent.judge(verdict(agent.suggestion(first["id"]), "undo"))
    assert told["code"] == "entry_changed"
    assert undo(agent, second["id"])["entry"]["explanation"] == "One."
    [told] = agent.judge(verdict(agent.suggestion(first["id"]), "undo"))
    assert (told["code"], told["waiting_id"]) == ("other_waits", second["id"])  # an entry has one at most
    agent.judge(verdict(agent.suggestion(second["id"]), "never"))
    assert undo(agent, first["id"])["entry"] == entry


def test_an_undo_brings_back_what_the_accept_had_covered(agent, entry, clip, lore_clip):
    first = agent.sent(lore_change(entry, quoting(clip, "the lamp"), name="Lamps", explanation="One."))
    agent.judge(verdict(first, "not_yet"))
    second = agent.sent(lore_change(entry, quoting(lore_clip("b", "the lamp"), "the lamp"), name="Lamps"))
    agent.judge(verdict(agent.suggestion(first["id"]), "accept"))
    assert agent.suggestion(second["id"]) is None
    assert undo(agent, first["id"])["suggestion"]["state"] == "not_yet"
    assert agent.suggestion(second["id"]) == second


def test_what_an_undo_brings_back_does_not_wait_beside_another_one(agent, entry, clip, lore_clip):
    other = quoting(lore_clip("b", "the lamp"), "the lamp")
    first = agent.sent(lore_change(entry, quoting(clip, "the lamp"), name="Lamps", explanation="One."))
    agent.judge(verdict(first, "not_yet"))
    covered = agent.sent(lore_change(entry, other, name="Lamps"))
    [accepted] = agent.judge(verdict(agent.suggestion(first["id"]), "accept"))
    third = agent.sent(lore_change(accepted["entry"], other, explanation="Three."))
    before = agent.read()
    [told] = agent.judge(verdict(accepted["suggestion"], "undo"))
    assert (told["code"], told["waiting_id"]) == ("other_waits", third["id"]) and agent.read() == before
    agent.judge(verdict(third, "never"))
    assert undo(agent, first["id"])["ok"]
    assert [s["id"] for s in agent.read()["suggestions"] if s["state"] == "waiting"] == [covered["id"]]


@pytest.mark.parametrize("entry_deleted_too", [False, True])
def test_a_removal_that_lost_its_ground_does_not_wait_beside_a_later_one_once_it_is_back(
        agent, entry, clip, add_lore, admin_client, entry_deleted_too):
    twin = add_lore("fact", "Twin", explanation="The same.")
    removal = agent.sent(lore_removal(entry, same_as=twin["id"]))
    admin_client.delete(f"{ENTRIES}/{twin['id']}")
    assert agent.suggestion(removal["id"]) is None
    later = agent.sent(lore_change(entry, quoting(clip, "the lamp"), name="Lamps"))
    deleted = [twin["id"]]
    if entry_deleted_too:
        admin_client.delete(f"{ENTRIES}/{entry['id']}")
        deleted.append(entry["id"])
    for entry_id in deleted:
        assert agent.judge({"entry_id": entry_id, "verdict": "take_back"})[0]["ok"]
    assert [s["id"] for s in agent.read()["suggestions"]] == [later["id"]]


def test_a_removal_that_lost_its_ground_waits_again_when_nothing_else_does(agent, entry, add_lore, admin_client):
    twin = add_lore("fact", "Twin", explanation="The same.")
    removal = agent.sent(lore_removal(entry, same_as=twin["id"]))
    admin_client.delete(f"{ENTRIES}/{twin['id']}")
    agent.judge({"entry_id": twin["id"], "verdict": "take_back"})
    assert agent.suggestion(removal["id"]) == removal


def test_a_change_covered_by_accepting_a_new_entry_waits_again_after_the_undo(agent, clip, lore_clip):
    new = agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp"), explanation="One."))
    entry = agent.judge(verdict(new, "accept"))[0]["entry"]
    change = agent.sent(lore_change(entry, quoting(lore_clip("b", "the lamp"), "the lamp"), explanation="Two."))
    undo(agent, new["id"])
    assert agent.suggestion(change["id"]) is None  # there is no entry to change
    agent.judge(verdict(new, "accept", parts={"explanation": "Two."}))
    assert agent.suggestion(change["id"]) is None  # it says so already
    undo(agent, new["id"])
    agent.judge(verdict(new, "accept"))
    assert agent.suggestion(change["id"])["parts"] == {"explanation": "Two."}


def test_undoing_a_new_entry_leaves_the_change_that_waits_for_it(agent, clip, lore_clip):
    new = agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp"), explanation="One."))
    entry = agent.judge(verdict(new, "accept"))[0]["entry"]
    other = quoting(lore_clip("b", "the lamp"), "the lamp")
    agent.sent(lore_change(entry, other, explanation="Two."))
    undo(agent, new["id"])
    [accepted] = agent.judge(verdict(new, "accept", parts={"explanation": "Two."}))  # covers that change
    later = agent.sent(lore_change(accepted["entry"], other, name="Lamps"))
    [told] = agent.judge(verdict(accepted["suggestion"], "undo"))
    assert (told["code"], told["waiting_id"]) == ("other_waits", later["id"])
    assert agent.suggestion(later["id"]) == later


def test_a_judgement_of_somebody_else_is_not_undone(agent, clip):
    s = agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp")))
    [mine] = agent.judge(verdict(s, "never"))
    agent.judge(verdict(mine["suggestion"], "not_yet"))  # another admin, a moment later
    [told] = agent.judge(verdict(mine["suggestion"], "undo"))
    assert told["code"] == "judged" and told["suggestion"]["state"] == "not_yet"


def test_what_the_agent_brought_back_is_not_undone(agent, clip, lore_clip):
    s = agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp")))
    [dismissed] = agent.judge(verdict(s, "not_yet"))
    reviewed = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=1)
    agent.sent(lore_more("return", dismissed["suggestion"], quoting(lore_clip("b", "lamp", reviewed=reviewed), "lamp")))
    [told] = agent.judge(verdict(dismissed["suggestion"], "undo"))
    assert told["code"] == "outdated" and told["suggestion"]["came_back"]
    [told] = agent.judge(verdict(told["suggestion"], "undo"))
    assert told["code"] == "nothing_to_undo"


def test_a_suggestion_nobody_judged_has_nothing_to_undo(agent, clip):
    s = agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp")))
    assert undo(agent, s["id"])["code"] == "nothing_to_undo"
    assert agent.judge({**verdict(s, "undo"), "parts": {}})[0]["code"] == "form"


def test_undo_of_a_dismissal_whose_entry_was_edited_meanwhile(agent, entry, clip, admin_client):
    s = agent.sent(lore_change(entry, quoting(clip, "the lamp"), explanation="One."))
    [dismissed] = agent.judge(verdict(s, "never"))
    admin_client.put(f"{ENTRIES}/{entry['id']}", json={"explanation": "By hand."})
    [result] = agent.judge(verdict(dismissed["suggestion"], "undo"))  # it overwrites nothing, so it is done
    assert result["ok"] and result["suggestion"]["choose"] == ["explanation"]


def test_a_change_whose_new_entry_was_undone_can_not_be_undone(agent, clip, lore_clip, admin_client):
    new = agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp"), explanation="One."))
    entry = agent.judge(verdict(new, "accept"))[0]["entry"]
    change = agent.sent(lore_change(entry, quoting(lore_clip("b", "the lamp"), "the lamp"), explanation="Two."))
    assert agent.judge(verdict(change, "accept", choose={"explanation": "now"}))[0]["ok"]  # only its clip
    assert undo(agent, new["id"])["ok"]
    [told] = agent.judge(verdict(agent.suggestion(change["id"]), "undo"))
    assert told["code"] == "entry_changed" and "deleted" in told["error"]
