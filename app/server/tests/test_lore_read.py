"""What a lore agent reads in one go, corrected words among it, and two sides writing at once."""
import threading
from datetime import datetime

import pytest

from conftest import lore_removal, new_lore, quoting, verdict
from test_correction_revision import at_once

READ = "/api/lore"


@pytest.fixture
def correct(admin_client):
    """correct(video_id, *words): save a Correction with these (word, start) or (word, start, speaker)."""
    def save(video_id, *words):
        resp = admin_client.put(f"/api/clips/{video_id}/correction", json={"extends": None, "persons": {}, "words": [
            {"text": w[0], "start": w[1], "end": w[1] + 0.4, "speaker": w[2] if len(w) > 2 else "speaker_0"}
            for w in words]})
        assert resp.status_code in (200, 201), resp.get_data(as_text=True)
    return save


def corrected(agent):
    return [(w["heard"], w["corrected"], w["time"]) for w in agent.read()["corrected_words"]]


def test_corrected_words_pair_what_was_heard_with_what_was_said(agent, lore_clip, correct):
    clip = lore_clip("a", "the funk is my car sten yes no")
    lore_clip("untouched", "funk")
    correct(clip, ("The", 0), ("Flunk", 1), ("is", 2), ("my", 3), ("Karsten!", 4), ("yes,", 6), ("no", 7))
    assert agent.read()["corrected_words"] == [
        {"video_id": clip, "time": 1.0, "heard": "funk", "corrected": "Flunk"},
        {"video_id": clip, "time": 4.0, "heard": "car sten", "corrected": "Karsten!"}]


def test_words_only_added_taken_out_or_given_to_somebody_else_are_no_pair(agent, lore_clip, correct):
    clip = lore_clip("a", "one two three four")
    correct(clip, ("one", 0), ("and", 0.5), ("two", 1, "speaker_1"), ("four", 3))
    assert corrected(agent) == []


def test_corrected_words_are_in_no_clip_context(agent, lore_clip, correct, admin_client):
    clip = lore_clip("a", "the funk")
    correct(clip, ("the", 0), ("Flunk", 1))
    assert corrected(agent) == [("funk", "Flunk", 1.0)]
    for url in (f"/api/library/clips/{clip}/context", f"/api/clips/{clip}/context"):
        assert "funk" not in admin_client.get(url).get_data(as_text=True)


def test_one_read_has_everything_in_every_state(agent, lore_clip, add_lore, person, admin_client):
    ana = person("Ana")["id"]
    sent = {}
    for state in ("waiting", "accept", "not_yet", "never"):
        s = agent.sent(new_lore("word", state, quoting(lore_clip(state, "the lamp"), "the lamp")))
        sent[state] = s["id"]
        if state != "waiting":
            agent.judge(verdict(s, state, **({"parts": {"name": "Edited"}} if state == "accept" else {})))
    admin_client.delete(f"/api/admin/group-lore/entries/{add_lore('word', 'Deleted')['id']}")
    read = agent.read()
    assert set(read) == {"persons", "entries", "deleted_entries", "suggestions", "corrected_words"}
    assert admin_client.get(READ).get_json()["as_of"].endswith("+00:00")
    assert read["persons"] == [{"id": ana, "name": "Ana"}]
    [entry] = read["entries"]
    assert entry["name"] == "Edited" and entry["removed_clips"] == [] and entry["version"]
    assert [e["name"] for e in read["deleted_entries"]] == ["Deleted"]
    found = {s["id"]: (s["state"], s["parts"]["name"]) for s in read["suggestions"]}
    assert found == {sent["waiting"]: ("waiting", "waiting"), sent["accept"]: ("accepted", "accept"),
                     sent["not_yet"]: ("not_yet", "not_yet"), sent["never"]: ("never", "never")}
    # the page gets the same, without what only the agent needs
    page = admin_client.get("/api/lore/suggestions").get_json()
    assert page == {k: read[k] for k in ("persons", "suggestions", "deleted_entries")}
    # nothing of it reaches a reader of Group Lore
    library = admin_client.get("/api/library/group-lore").get_json()
    assert [e["name"] for e in library["entries"]] == ["Edited"] and "version" not in library["entries"][0]


def test_the_read_is_of_one_moment(agent, lore_clip, admin_client, monkeypatch):
    from fireshare.group_lore import suggestions
    s = agent.sent(new_lore("word", "Lamp", quoting(lore_clip("a", "the lamp"), "the lamp")))
    read_all = suggestions.read_all

    def accepted_meanwhile():
        t = threading.Thread(target=lambda: admin_client.post("/api/lore/judgements",
                                                              json={"judgements": [verdict(s, "accept")]}))
        t.start()
        t.join()
        return read_all()

    monkeypatch.setattr(suggestions, "read_all", accepted_meanwhile)
    read = agent.read()
    monkeypatch.undo()
    assert read["entries"] == [] and read["suggestions"][0]["state"] == "waiting"
    assert agent.suggestion(s["id"])["state"] == "accepted"


def test_of_two_judgements_at_the_same_moment_one_holds(app, agent, lore_clip, admin_client):
    s = agent.sent(new_lore("word", "Lamp", quoting(lore_clip("a", "the lamp"), "the lamp")))
    answers = at_once(app, *(lambda v=v: admin_client.post("/api/lore/judgements", json={"judgements": [verdict(s, v)]})
                             for v in ("accept", "never")))
    results = [a.get_json()["results"][0] for a in answers]
    assert sorted(r["ok"] for r in results) == [False, True]
    won, lost = sorted(results, key=lambda r: not r["ok"])
    assert lost["code"] == "judged" and lost["suggestion"] == won["suggestion"] == agent.suggestion(s["id"])


def test_the_same_run_sent_twice_at_the_same_moment_is_stored_once(app, agent, lore_clip):
    body = {"run": "r1", "items": [new_lore("word", "Lamp", quoting(lore_clip("a", "the lamp"), "the lamp"))]}
    answers = at_once(app, *[lambda: agent.client.post("/api/lore/runs", json=body, headers=agent.headers)] * 2)
    assert sorted(a.get_json()["repeated"] for a in answers) == [False, True]
    assert len(agent.read()["suggestions"]) == 1


def test_a_clip_says_its_gaming_night_and_what_was_trimmed_off(app, agent, lore_clip, admin_client):
    clip = lore_clip("a", "the lamp", night=datetime(2026, 5, 2, 1))  # 3 am in the group's time
    with app.app_context():
        from fireshare import db
        from fireshare.models import VideoInfo
        info = VideoInfo.query.filter_by(video_id=clip).one()
        info.has_crop, info.start_time = True, 0.5
        db.session.commit()
    s = agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp")))
    [accepted] = agent.judge(verdict(s, "accept"))
    for [found] in (s["clips"], accepted["entry"]["clips"]):
        assert (found["night"], found["trim"]) == ("2026-05-01", {"start": 0.5, "end": None})
    [public] = admin_client.get("/api/library/group-lore").get_json()["entries"]
    assert not {"night", "trim"} & set(public["clips"][0])


@pytest.mark.parametrize("how", ["by hand", "by a suggestion"])
def test_the_page_of_a_clip_shows_no_deleted_entry(agent, lore_clip, admin_client, how):
    clip = lore_clip("a", "the lamp")
    entry = agent.judge(verdict(agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp"))), "accept"))[0]["entry"]

    def shown():
        listed = admin_client.get(f"/api/admin/group-lore/entries?video_id={clip}").get_json()["entries"]
        context = admin_client.get(f"/api/library/clips/{clip}/context").get_json()["lore"]
        return [e["id"] for e in listed], [e["id"] for e in context]

    assert shown() == ([entry["id"]], [entry["id"]])
    if how == "by hand":
        admin_client.delete(f"/api/admin/group-lore/entries/{entry['id']}")
    else:
        agent.judge(verdict(agent.sent(lore_removal(entry, quoting(clip, "the lamp"))), "accept"))
    assert shown() == ([], [])


def test_an_admin_reads_which_clip_a_humans_words_are_about(agent, lore_clip, admin_client):
    about = lore_clip("At the lake", "nothing to quote", night=3)
    words = [{"text": "She means the lake.", "origin": "review_note", "video_id": about}, {"text": "So we say.", "origin": "brief"}]
    s = agent.sent(new_lore("word", "Lake", words=words))
    [accepted] = agent.judge(verdict(s, "accept"))
    for read in (s, accepted["suggestion"], agent.entry(accepted["entry"]["id"])):
        [linked, alone] = read["words"]
        assert (linked["clip"]["video_id"], linked["clip"]["title"], linked["clip"]["night"]) == (about, "At the lake", "2026-05-03")
        assert alone["clip"] is None and read["clips"] == []
    [library] = admin_client.get("/api/library/group-lore").get_json()["entries"]
    assert [set(w) for w in library["words"]] == [{"text", "origin", "compilation", "written_at", "video_id"}] * 2
    assert admin_client.delete(f"/api/video/delete/{about}").status_code == 200
    assert agent.suggestion(s["id"])["words"][0]["clip"] is None
