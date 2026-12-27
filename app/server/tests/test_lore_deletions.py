"""What the deletion of a Clip, a Person or an account takes along of Lore Suggestions."""
import pytest

from conftest import lore_change, new_lore, quoting, verdict

WORDS = {"text": "That's what we call it.", "origin": "brief"}


@pytest.fixture
def clip(lore_clip):
    return lore_clip("a", "the flunk")


def delete(client, video_id):
    assert client.delete(f"/api/video/delete/{video_id}").status_code == 200


def test_a_deleted_clip_takes_its_quotes_along_in_every_state(agent, lore_clip, admin_client):
    gone, stays = lore_clip("gone", "the flunk", night=1), lore_clip("stays", "the flunk", night=2)
    found = {}
    for state in ("waiting", "not_yet", "never", "accept"):
        s = agent.sent(new_lore("word", state, quoting(gone, "the flunk"), quoting(stays, "flunk"),
                                words=[{**WORDS, "video_id": gone}],
                                differs_from={i: "Another one." for i in found.values()}))
        found[state] = s["id"]
        if state != "waiting":
            assert agent.judge(verdict(s, state))[0]["ok"]
            if state == "accept":
                found["entry"] = agent.suggestion(s["id"])["entry"]["id"]
    delete(admin_client, gone)
    assert gone not in str(agent.read())
    for state in ("waiting", "not_yet", "never", "accept"):
        s = agent.suggestion(found[state])
        assert [c["video_id"] for c in s["clips"]] == [stays]
        assert s["words"][0]["text"] == WORDS["text"] and s["words"][0]["video_id"] is None


def test_a_waiting_suggestion_with_nothing_left_disappears_and_a_judged_one_stays(agent, clip, admin_client):
    waiting = agent.sent(new_lore("word", "One", quoting(clip, "flunk")))
    on_words = agent.sent(new_lore("word", "Two", quoting(clip, "flunk"), words=[WORDS],
                                   differs_from={waiting["id"]: "x"}))
    names = {i: "x" for i in (waiting["id"], on_words["id"])}
    dismissed = agent.sent(new_lore("word", "Three", quoting(clip, "flunk"), differs_from=names))
    agent.judge(verdict(dismissed, "never"))
    delete(admin_client, clip)
    assert {s["id"] for s in agent.read()["suggestions"]} == {on_words["id"], dismissed["id"]}
    [told] = agent.judge(verdict(waiting, "accept"))
    assert (told["code"], told["suggestion"]) == ("unknown", None)


@pytest.mark.parametrize("first,back", [("not_yet", "take_back"), ("never", "take_back"), ("never", "undo"), ("accept", "undo")])
def test_a_judged_one_with_nothing_left_does_not_wait_again(agent, clip, admin_client, first, back):
    s = agent.sent(new_lore("word", "One", quoting(clip, "flunk")))
    agent.judge(verdict(s, first))
    delete(admin_client, clip)
    before = agent.read()
    [told] = agent.judge(verdict(agent.suggestion(s["id"]), back))
    assert (told["ok"], told["code"]) == (False, "gone") and "clip" in told["error"] and "words" in told["error"]
    assert told["suggestion"] == agent.suggestion(s["id"]) and agent.read() == before
    if first != "accept":  # an admin may still want it
        assert agent.judge(verdict(told["suggestion"], "accept"))[0]["ok"]


def test_a_covered_one_with_nothing_left_does_not_wait_again(agent, clip, lore_clip, add_lore, admin_client):
    entry = agent.entry(add_lore("fact", "The lamp", explanation="It fell.")["id"])
    first = agent.sent(lore_change(entry, words=[WORDS], name="Lamps", explanation="One."))
    agent.judge(verdict(first, "not_yet"))
    second = agent.sent(lore_change(entry, quoting(clip, "flunk"), name="Lamps"))
    agent.judge(verdict(agent.suggestion(first["id"]), "accept"))
    delete(admin_client, clip)
    [undone] = agent.judge(verdict(agent.suggestion(first["id"]), "undo"))
    assert undone["ok"] and agent.suggestion(second["id"]) is None
    assert admin_client.get("/api/lore/suggestions/count").get_json() == {"waiting": 0}


def test_a_stored_answer_forgets_a_deleted_clip(agent, clip, lore_clip, admin_client):
    other = lore_clip("b", "nothing")
    item = new_lore("word", "One", quoting(clip, "flunk"), quoting(other, "a secret"))
    first = agent.send(item, run="r1")
    assert first[0]["dropped"][0]["video_id"] == other
    delete(admin_client, other)
    again = agent.post("/api/lore/runs", {"run": "r1", "items": [item]})
    assert again["repeated"] and again["items"] == [{**first[0], "dropped": []}]


def test_a_deleted_person_is_unlinked_and_a_new_one_does_not_take_the_place(agent, clip, person, admin_client):
    ana = person("Ana")
    s = agent.sent(new_lore("word", "Flunk", quoting(clip, "flunk"), person_ids=[ana["id"]]))
    assert agent.read()["persons"] == [{"id": ana["id"], "name": "Ana"}]
    admin_client.delete(f"/api/admin/persons/{ana['tag']}")
    assert person("Bo")["id"] == ana["id"]  # SQLite uses the id again
    s = agent.suggestion(s["id"])
    assert s["parts"]["person_ids"] == []
    [result] = agent.judge(verdict(s, "accept"))
    assert result["entry"]["persons"] == []


def test_a_deleted_account_leaves_its_judgements(agent, clip, app, admin_client):
    from fireshare import db
    from fireshare.models import User
    s = agent.sent(new_lore("word", "Flunk", quoting(clip, "flunk")))
    with app.app_context():
        db.session.add(User(username="second", admin=True, password="x"))
        db.session.commit()
        second = User.query.filter_by(username="second").one().id
        from fireshare.api.upload_tokens import mint_token
        token = mint_token(db.session.get(User, second), "t")["secret"]
    from conftest import LoreAgent
    LoreAgent(app.test_client(), token).judge(verdict(s, "never"))
    assert agent.suggestion(s["id"])["judged"]["by"]["username"] == "second"
    assert admin_client.delete(f"/api/admin/users/{second}").status_code == 200
    s = agent.suggestion(s["id"])
    assert s["state"] == "never" and s["judged"]["by"] is None
    [told] = agent.judge({**verdict(s, "never"), "version": "x"})
    assert "Somebody" in told["error"]
