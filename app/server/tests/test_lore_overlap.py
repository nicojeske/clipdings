"""An overlap the sender didn't explain: a shared spelling, or half of the clips, with an entry
or a suggestion it didn't name."""
import pytest

from conftest import new_lore, quoting


@pytest.fixture
def clips(lore_clip):
    return [lore_clip(f"c{n}", "well the lamp fell", night=n) for n in range(1, 6)]


def fact(name, *clips, **more):
    return new_lore("fact", name, *(quoting(c, "the lamp") for c in clips), **more)


def test_a_shared_spelling_must_be_explained(agent, add_lore, clips):
    entry = add_lore("word", "Flunk", spellings=["Flunk", "Flunker"])
    find = fact("Another", clips[0], spellings=["flunk"])
    answer = agent.refused(find)
    assert answer["code"] == "overlap"
    assert answer["overlaps"] == [{"of": "entry", "id": entry["id"], "kind": "word", "name": "Flunk", "state": "entry",
                                   "spellings": ["flunk"], "clips": []}]
    s = agent.sent({**find, "differs_from": {entry["id"]: "That one is a car."}})
    assert s["differs_from"] == [{"of": "entry", "id": entry["id"], "kind": "word", "name": "Flunk",
                                  "why": "That one is a car."}]


def test_a_misheard_spelling_is_no_overlap(agent, add_lore, clips):
    add_lore("word", "Flunk", spellings=["Flunk"], misheard=["Funk"])
    assert agent.sent(fact("Another", clips[0], spellings=["Funk"], misheard=["Flunk"]))


def test_half_of_the_clips_must_be_explained(agent, clips):
    first = agent.sent(fact("First", *clips[:2]))
    assert agent.sent(fact("A third of them", *clips[1:4]))
    answer = agent.refused(fact("Half of them", clips[0], clips[4]))
    [overlap] = answer["overlaps"]
    assert (overlap["of"], overlap["id"], overlap["state"], overlap["clips"]) == (
        "suggestion", first["id"], "waiting", [clips[0]])
    assert agent.sent(fact("Half of them", clips[0], clips[4], differs_from={first["id"]: "It is about Bo."}))


@pytest.mark.parametrize("verdict", ["not_yet", "never"])
def test_a_dismissed_suggestion_counts_too(agent, clips, verdict):
    s = agent.sent(fact("First", clips[0], spellings=["Lampe"]))
    agent.judge({"id": s["id"], "version": s["version"], "verdict": verdict})
    [overlap] = agent.refused(fact("Again", clips[1], spellings=["Lampe"]))["overlaps"]
    assert (overlap["id"], overlap["state"]) == (s["id"], verdict)


def test_an_entry_deleted_by_hand_counts_too(agent, add_lore, clips, admin_client):
    entry = add_lore("word", "Flunk", spellings=["Flunk"])
    admin_client.delete(f"/api/admin/group-lore/entries/{entry['id']}")
    [overlap] = agent.refused(fact("Again", clips[0], spellings=["Flunk"]))["overlaps"]
    assert (overlap["id"], overlap["state"]) == (entry["id"], "never")


def test_two_of_one_send_name_each_other_by_their_ref(agent, clips):
    one, two = fact("One", clips[0], spellings=["Lampe"]), fact("Two", clips[1], spellings=["Lampe"])
    first, second = agent.send({**one, "ref": "a"}, {**two, "ref": "b"})
    assert (first["ok"], first["ref"], second["code"], second["ref"]) == (True, "a", "overlap", "b")
    assert second["overlaps"][0]["ref"] == "a"


@pytest.mark.parametrize("who_explains", ["the later one", "the earlier one"])
def test_an_explanation_by_ref_counts_for_both(agent, clips, who_explains):
    one = {**fact("One", clips[0], spellings=["Lampe"]), "ref": "a"}
    two = {**fact("Two", clips[1], spellings=["Lampe"]), "ref": "b"}
    if who_explains == "the later one":
        two["differs_from"] = {"a": "One is a person."}
    else:
        one["differs_from"] = {"b": "One is a person."}
    first, second = agent.send(one, two)
    assert first["ok"] and second["ok"], second
    [shown] = agent.suggestion(second["suggestion_id"])["differs_from"]
    assert (shown["id"], shown["name"], shown["why"]) == (first["suggestion_id"], "One", "One is a person.")


@pytest.mark.parametrize("differs", ["x", {"nope": "why"}, {"nope": ""}, {"nope": None}])
def test_a_wrong_explanation_is_refused(agent, clips, differs):
    answer = agent.refused(fact("One", clips[0], differs_from=differs))
    assert answer["code"] == "form" and "differs_from" in answer["error"]


def test_the_answer_says_what_can_be_done_with_what_is_there(agent, add_lore, clips):
    def said_beside(name, how):
        s = agent.sent(fact(name, spellings=[name], words=[{"text": name, "origin": "brief"}]))
        if how:
            agent.judge({"id": s["id"], "version": s["version"], "verdict": how})

    add_lore("word", "Entry", spellings=["Entry"])
    for name, how in (("Waits", None), ("Later", "not_yet"), ("Gone", "never")):
        said_beside(name, how)

    def advice(*spellings):
        return agent.refused(fact("Another", clips[0], spellings=[*spellings]))["error"].split("Is it the same? ")[1]

    otherwise = " If not, say in differs_from why."
    assert advice("Entry") == 'Then change "Entry".' + otherwise
    assert advice("Waits") == 'Then extend "Waits".' + otherwise
    assert advice("Later") == 'Then return "Later" once there is new evidence.' + otherwise
    assert advice("Gone") == 'Then drop it, like "Gone".' + otherwise
    assert advice("Gone", "Waits", "Entry") == 'Then change "Entry", or extend "Waits", or drop it, like "Gone".' + otherwise
