"""Clips that an agent adds to accepted gags, without an OK."""
import pytest

from conftest import lore_change, new_lore, quoting, verdict


@pytest.fixture
def clip(lore_clip):
    return lore_clip("The lamp", "well the lamp fell", summary="They joke about the lamp.")


@pytest.fixture
def gag(add_lore):
    return add_lore("gag", "The lamp", explanation="Somebody always hits the lamp.")


def joins(entry, *clips):
    return {"type": "clips", "entry_id": entry["id"], "clips": list(clips)}


def test_a_clip_joins_an_accepted_gag_at_once_and_is_marked(agent, gag, clip, admin_client):
    [answer] = agent.send({**joins(gag, quoting(clip, "the lamp fell"), quoting(clip, "nope")), "ref": "g"})
    assert answer == {"ok": True, "type": "clips", "ref": "g", "entry_id": gag["id"], "added": [clip], "dropped": [
        {"video_id": clip, "quote": "nope", "source": "speech", "why": "not_in_clip"}]}
    [cited] = agent.entry(gag["id"])["clips"]
    assert (cited["video_id"], cited["new"]) == (clip, True) and cited["added_at"]
    assert cited["citations"] == [{"time": 1.0, "quote": "the lamp fell", "source": "speech"}]
    assert admin_client.get(f"/api/library/clips/{clip}/context").get_json()["lore"][0]["times"] == [1.0]
    assert agent.read()["suggestions"] == []


def test_a_title_shows_a_gag_and_a_summary_does_not(agent, gag, clip):
    answer = agent.refused(joins(gag, quoting(clip, "joke about", source="summary")))
    assert answer["code"] == "no_evidence" and answer["dropped"][0]["why"] == "summary"
    assert agent.send(joins(gag, quoting(clip, "the lamp", source="title")))[0]["ok"]


@pytest.mark.parametrize("kind", ["person", "fact", "word"])
def test_only_a_gag_collects_clips(agent, add_lore, clip, kind):
    entry = add_lore(kind, "x", explanation="x")
    assert agent.refused(joins(entry, quoting(clip, "the lamp")))["code"] == "no_gag"


def test_only_an_accepted_gag_collects_clips(agent, lore_clip, clip, gag, admin_client):
    clips = [lore_clip(f"c{n}", "my chair broke", night=n) for n in (1, 2, 3)]
    waiting = agent.sent(new_lore("gag", "The chair", *(quoting(c, "chair") for c in clips)))
    answer = agent.refused(joins(waiting, quoting(clip, "the lamp")))
    assert answer["code"] == "unknown" and "extend" in answer["error"]
    admin_client.delete(f"/api/admin/group-lore/entries/{gag['id']}")
    assert agent.refused(joins(gag, quoting(clip, "the lamp")))["code"] == "never"


def test_a_clip_an_admin_removed_never_comes_back_to_that_gag(agent, gag, clip, lore_clip, add_lore, admin_client):
    agent.send(joins(gag, quoting(clip, "the lamp")))
    admin_client.delete(f"/api/admin/group-lore/entries/{gag['id']}/clips/{clip}")
    answer = agent.refused(joins(gag, quoting(clip, "the lamp")))
    assert answer["code"] == "no_evidence" and answer["dropped"][0]["why"] == "removed"
    # neither with a change of the gag
    answer = agent.refused(lore_change(agent.entry(gag["id"]), quoting(clip, "the lamp"), name="x"))
    assert answer["code"] == "no_evidence" and answer["dropped"][0]["why"] == "removed"
    other = lore_clip("b", "the lamp")
    [answer] = agent.send(joins(gag, quoting(clip, "the lamp"), quoting(other, "the lamp")))
    assert answer["ok"] and answer["added"] == [other]
    # but to another gag
    assert agent.send(joins(add_lore("gag", "Another", explanation="x"), quoting(clip, "the lamp")))[0]["ok"]


def test_a_clip_the_gag_lists_already_is_no_change(agent, gag, clip):
    agent.send(joins(gag, quoting(clip, "the lamp")))
    assert agent.refused(joins(gag, quoting(clip, "the lamp")))["code"] == "no_change"
    [answer] = agent.send(joins(gag, quoting(clip, "lamp fell")))  # one more moment of it
    assert answer["ok"] and answer["added"] == []
    assert len(agent.entry(gag["id"])["clips"][0]["citations"]) == 2


def test_a_compilation_never_joins_a_gag(agent, gag, clip, app):
    from fireshare import compilation, db
    from fireshare.source_note import SourceNote
    with app.app_context():
        db.session.add(SourceNote(video_id=clip, kind=compilation.KIND))
        db.session.commit()
    answer = agent.refused(joins(gag, quoting(clip, "the lamp")))
    assert answer["code"] == "no_evidence" and answer["dropped"][0]["why"] == "compilation"


def test_the_change_of_a_gag_that_lost_the_clip_meanwhile_is_accepted_without_it(agent, gag, clip, lore_clip, admin_client):
    other = lore_clip("b", "the lamp")
    agent.send(joins(gag, quoting(clip, "the lamp")))
    s = agent.sent(lore_change(agent.entry(gag["id"]), quoting(clip, "lamp fell"), quoting(other, "the lamp"), name="x"))
    admin_client.delete(f"/api/admin/group-lore/entries/{gag['id']}/clips/{clip}")
    [result] = agent.judge(verdict(s, "accept"))
    assert result["ok"] and [c["video_id"] for c in result["entry"]["clips"]] == [other]
