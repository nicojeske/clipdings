"""A later run adds to a waiting Lore Suggestion, or brings one back that was dismissed as "not yet"."""
from datetime import datetime, timedelta, timezone

import pytest

from conftest import lore_change, lore_more, lore_removal, new_lore, quoting, verdict

WORDS = {"text": "That's what we call it.", "origin": "brief"}
ENTRIES = "/api/admin/group-lore/entries"


@pytest.fixture
def clip(lore_clip):
    return lore_clip("first", "the flunk is late")


@pytest.fixture
def word(agent, clip):
    return agent.sent(new_lore("word", "Flunk", quoting(clip, "the flunk"), spellings=["Flunk"]))


def ago(**delta):
    """A moment before (or, negative, after) now, as the database keeps it."""
    return datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(**delta)


def test_a_waiting_suggestion_is_extended(agent, word, clip, lore_clip):
    later = lore_clip("later", "flunk again", night=2)
    [answer] = agent.send(lore_more("extend", word, quoting(clip, "is late"), quoting(later, "flunk again"),
                                    quoting(later, "nope"), parts={"explanation": "A slow car.", "misheard": ["Funk"]},
                                    reason="Two nights by now.", words=[WORDS]))
    assert answer["ok"] and answer["suggestion_id"] == word["id"]
    assert [d["quote"] for d in answer["dropped"]] == ["nope"]
    s = agent.suggestion(word["id"])
    assert s["parts"] == {**word["parts"], "explanation": "A slow car.", "misheard": ["Funk"]}
    assert s["reason"] == "Two nights by now." and s["nights"] == 2 and s["words"][0]["text"] == WORDS["text"]
    assert [[q["quote"] for q in c["citations"]] for c in s["clips"]] == [["the flunk", "is late"], ["flunk again"]]
    assert s["state"] == "waiting" and s["came_back"] is None and not any(c["new"] for c in s["clips"])
    assert len(agent.read()["suggestions"]) == 1
    # an admin who had it open sees the new version first
    [told] = agent.judge(verdict(word, "accept"))
    assert told["code"] == "outdated" and told["suggestion"] == s


def test_what_an_extension_is_refused_for(agent, word, clip, lore_clip):
    more = quoting(lore_clip("later", "flunk again"), "flunk")
    assert agent.refused(lore_more("extend", word))["code"] == "no_change"
    assert agent.refused(lore_more("extend", word, quoting(clip, "the flunk"), parts={"name": "Flunk"}))["code"] == "no_change"
    assert agent.refused(lore_more("extend", word, quoting(clip, "nope")))["dropped"][0]["why"] == "not_in_clip"
    assert agent.refused(lore_more("extend", word, more, parts={"kind": "x"}))["code"] == "form"
    assert agent.refused({**lore_more("extend", word, more), "suggestion_id": "nope"})["code"] == "unknown"
    assert agent.refused({**lore_more("extend", word, more), "version": "old"})["code"] == "outdated"
    assert agent.refused({**lore_more("extend", word, more), "version": None})["code"] == "form"
    assert agent.refused(lore_more("return", word, more))["code"] == "waiting"
    assert agent.refused(lore_more("extend", word, more, parts={"kind": "gag"}))["code"] == "nights"
    assert agent.sent(lore_more("extend", word, more))


@pytest.mark.parametrize("how,code", [("accept", "accepted"), ("not_yet", "not_yet"), ("never", "never")])
def test_a_judged_suggestion_is_not_extended(agent, word, lore_clip, how, code):
    agent.judge(verdict(word, how))
    word = agent.suggestion(word["id"])
    more = quoting(lore_clip("later", "flunk again", reviewed=ago(hours=-1)), "flunk")
    assert agent.refused(lore_more("extend", word, more))["code"] == code
    if how != "not_yet":
        assert agent.refused(lore_more("return", word, more))["code"] == code


def test_an_extension_explains_a_new_overlap_only(agent, word, add_lore, lore_clip):
    entry = add_lore("person", "Flo", explanation="Called so.", spellings=["Flunki"])
    more = lore_more("extend", word, quoting(lore_clip("later", "flunk again"), "flunk"),
                     parts={"spellings": ["Flunk", "Flunki"]})
    assert agent.refused(more)["overlaps"][0]["id"] == entry["id"]
    s = agent.sent({**more, "differs_from": {entry["id"]: "He is a person."}})
    assert s["differs_from"][0]["why"] == "He is a person."
    assert agent.sent(lore_more("extend", s, words=[WORDS]))["differs_from"] == s["differs_from"]


def test_a_change_is_extended(agent, add_lore, clip, admin_client):
    entry = agent.entry(add_lore("fact", "The lamp", explanation="Old.")["id"])
    s = agent.sent(lore_change(entry, quoting(clip, "the flunk"), explanation="New."))
    admin_client.put(f"{ENTRIES}/{entry['id']}", json={"explanation": "By hand."})
    assert agent.refused(lore_more("extend", s, words=[WORDS]))["code"] == "outdated"
    s = agent.sent(lore_more("extend", agent.suggestion(s["id"]), parts={"name": "Lamps"}))
    assert s["parts"] == {"explanation": "New.", "name": "Lamps"}
    assert s["choose"] == ["explanation"]  # the agent didn't say more to it
    # new text for that part was written on what the entry says now
    s = agent.sent(lore_more("extend", s, parts={"explanation": "Newer."}))
    assert s["choose"] == [] and s["old"] == {"explanation": "By hand.", "name": "The lamp"}


@pytest.mark.parametrize("reviewed", ["after", "before", "never"])
def test_a_not_yet_returns_only_with_a_clip_reviewed_after_the_dismissal(agent, word, clip, lore_clip, admin_client, reviewed):
    agent.judge(verdict(word, "not_yet"))
    word = agent.suggestion(word["id"])
    when = {"after": ago(minutes=-1), "before": ago(days=1), "never": None}[reviewed]
    found = lore_clip("later", "flunk again", night=2, reviewed=when)
    item = lore_more("return", word, quoting(found, "flunk again"), parts={"explanation": "A slow car."})
    if reviewed != "after":
        assert agent.refused(item)["code"] == "no_new_evidence"
        assert agent.suggestion(word["id"]) == word
        return
    [answer] = agent.send(item)
    s = agent.suggestion(word["id"])
    assert answer["ok"] and s["state"] == "waiting" and s["judged"] is None
    assert s["came_back"] == {"dismissed_at": word["judged"]["at"], "dismissed_by": word["judged"]["by"]}
    assert {c["video_id"]: c["new"] for c in s["clips"]} == {clip: False, found: True}
    assert s["parts"]["explanation"] == "A slow car."
    assert admin_client.get("/api/lore/suggestions/count").get_json() == {"waiting": 1}


def test_a_clip_skipped_after_the_dismissal_counts_and_so_does_one_cited_before(agent, word, clip, admin_client):
    agent.judge(verdict(word, "not_yet"))
    word = agent.suggestion(word["id"])
    item = lore_more("return", word, quoting(clip, "the flunk"))
    assert agent.refused(item)["code"] == "no_new_evidence"
    assert admin_client.put(f"/api/clips/{clip}/skipped").status_code == 200
    assert agent.sent(item)["clips"][0]["new"] is True


def test_a_clip_awaiting_review_again_is_no_new_evidence(agent, word, clip, admin_client):
    agent.judge(verdict(word, "not_yet"))
    admin_client.put(f"/api/clips/{clip}/reviewed")
    admin_client.delete(f"/api/clips/{clip}/reviewed")
    assert agent.refused(lore_more("return", agent.suggestion(word["id"]), quoting(clip, "the flunk")))[
        "code"] == "no_new_evidence"


@pytest.mark.parametrize("written,taken", [("2020-01-01T00:00:00+00:00", False), ("2100-01-01T00:00:00+00:00", True),
                                           (None, False)])
def test_words_written_after_the_dismissal_are_new_evidence(agent, word, written, taken):
    agent.judge(verdict(word, "not_yet"))
    item = lore_more("return", agent.suggestion(word["id"]), words=[{**WORDS, "written_at": written}])
    if taken:
        assert agent.sent(item)["words"][0]["new"] is True
    else:
        assert agent.refused(item)["code"] == "no_new_evidence"


def test_one_that_came_back_can_be_dismissed_and_come_back_again(agent, word, lore_clip):
    seen = []
    for n in (1, 2):
        agent.judge(verdict(agent.suggestion(word["id"]), "not_yet"))
        word = agent.suggestion(word["id"])
        assert word["came_back"] is None
        found = lore_clip(f"later {n}", f"flunk again {n}", night=n + 1, reviewed=ago(minutes=-n))
        s = agent.sent(lore_more("return", word, quoting(found, "flunk again")))
        assert s["came_back"]["dismissed_at"] == word["judged"]["at"]
        assert [c["video_id"] for c in s["clips"] if c["new"]] == [found]  # only what is new this time
        seen.append(s["came_back"]["dismissed_at"])
    assert seen[0] < seen[1]
    # an extension marks what is later than the dismissal too
    found = lore_clip("more", "flunk and more", night=5, reviewed=ago(minutes=-9))
    s = agent.sent(lore_more("extend", s, quoting(found, "flunk and more")))
    assert next(c for c in s["clips"] if c["video_id"] == found)["new"] is True


def test_a_removal_and_a_change_return(agent, add_lore, clip, lore_clip):
    entry = agent.entry(add_lore("fact", "The lamp", explanation="Old.")["id"])
    new = lore_clip("later", "flunk again", reviewed=ago(minutes=-1))
    for item in (lore_removal(entry, quoting(clip, "the flunk")), lore_change(entry, quoting(clip, "the flunk"), name="x")):
        s = agent.sent(item)
        agent.judge(verdict(s, "not_yet"))
        s = agent.sent(lore_more("return", agent.suggestion(s["id"]), quoting(new, "flunk")))
        assert s["state"] == "waiting" and s["came_back"]
        agent.judge(verdict(s, "never"))


def test_nothing_returns_beside_another_waiting_one(agent, add_lore, clip, lore_clip):
    entry = agent.entry(add_lore("fact", "The lamp", explanation="Old.")["id"])
    first = agent.sent(lore_change(entry, quoting(clip, "the flunk"), name="x"))
    agent.judge(verdict(first, "not_yet"))
    other = agent.sent(lore_change(entry, quoting(lore_clip("b", "the flunk"), "flunk"), explanation="y"))
    new = lore_clip("later", "flunk again", reviewed=ago(minutes=-1))
    answer = agent.refused(lore_more("return", agent.suggestion(first["id"]), quoting(new, "flunk")))
    assert (answer["code"], answer["suggestion_id"]) == ("waiting", other["id"])


@pytest.mark.parametrize("how", ["not_yet", "never"])
def test_an_extension_does_not_bring_a_dismissed_text_back(agent, add_lore, clip, lore_clip, how):
    entry = agent.entry(add_lore("fact", "The lamp", explanation="Old.")["id"])
    dismissed = agent.sent(lore_change(entry, quoting(clip, "the flunk"), name="Lamps"))
    agent.judge(verdict(dismissed, how))
    other = agent.sent(lore_change(entry, quoting(lore_clip("b", "the flunk"), "flunk"), name="Lampions"))
    answer = agent.refused(lore_more("extend", other, parts={"name": "Lamps"}))
    assert (answer["code"], answer["suggestion_id"]) == (how, dismissed["id"])
    assert agent.sent(lore_more("extend", other, parts={"name": "Lamps", "explanation": "New."}))  # another change


def test_an_extension_or_a_return_does_not_bring_a_never_new_entry_back(agent, word, lore_clip):
    never = agent.sent(new_lore("fact", "Flo", words=[WORDS]))
    agent.judge(verdict(never, "never"))
    parts = never["parts"]
    answer = agent.refused(lore_more("extend", word, parts=parts))
    assert (answer["code"], answer["suggestion_id"]) == ("never", never["id"])
    agent.judge(verdict(word, "not_yet"))
    new = quoting(lore_clip("later", "flunk again", reviewed=ago(minutes=-1)), "flunk")
    word = agent.suggestion(word["id"])
    answer = agent.refused(lore_more("return", word, new, parts=parts))
    assert (answer["code"], answer["suggestion_id"]) == ("never", never["id"])
    assert agent.sent(lore_more("return", word, new))


def test_an_extension_does_not_repeat_another_waiting_one_or_an_entry(agent, word):
    for how, code in ((None, "waiting"), ("accept", "accepted")):
        other = agent.sent(new_lore("fact", f"Flo {code}", words=[WORDS]))
        if how:
            agent.judge(verdict(other, how))
        answer = agent.refused(lore_more("extend", word, parts=other["parts"]))
        assert (answer["code"], answer["suggestion_id"]) == (code, other["id"])


def test_of_two_that_say_the_same_the_not_yet_returns_unless_the_other_is_a_never(agent, lore_clip, person, admin_client):
    ana = person("Ana")
    one, two = (agent.sent(new_lore("fact", "Flo", words=[WORDS], person_ids=ids)) for ids in ([], [ana["id"]]))
    agent.judge(verdict(one, "not_yet"), verdict(two, "not_yet"))
    admin_client.delete(f"/api/admin/persons/{ana['tag']}")  # now nothing tells them apart
    back = lore_more("return", agent.suggestion(one["id"]),
                     quoting(lore_clip("later", "flunk", reviewed=ago(minutes=-1)), "flunk"))
    agent.judge(verdict(agent.suggestion(two["id"]), "never"))
    assert agent.refused(back)["suggestion_id"] == two["id"]
    agent.judge(verdict(agent.suggestion(two["id"]), "not_yet"))
    assert agent.sent(back)
