"""Sending Lore Suggestions: what a send stores, a trial, a run sent twice, and who may send."""
import pytest

from conftest import bearer, lore_removal, new_lore, quoting, verdict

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
    [said] = s["words"]
    assert said.pop("clip")["title"] == "At the lake"
    assert s["words"] == [{"text": "We say that every time.", "origin": "review_note", "compilation": "reel-7",
                           "written_at": "2026-05-04T08:00:00+00:00", "video_id": clip, "new": False}]
    assert s["sent_at"].endswith("+00:00") and s["judged"] is None and s["came_back"] is None
    # nothing enters Group Lore without an admin's OK
    lore = admin_client.get("/api/library/group-lore").get_json()
    assert lore["entries"] == [] and lore["note"] == ""


def test_a_trial_stores_nothing(agent, lore_clip):
    clip = lore_clip("a", "the flunk")
    good, bad = new_lore("word", "Flunk", quoting(clip, "flunk")), new_lore("word", "Flunk", quoting(clip, "nope"))
    before = agent.read()
    answers = agent.send(good, bad, run="r1", trial=True)
    assert [a["ok"] for a in answers] == [True, False]
    assert agent.read() == before
    # the real send afterwards is no repetition of the trial
    answer = agent.post(SEND, {"run": "r1", "items": [good, bad]})
    assert answer["repeated"] is False and [a["ok"] for a in answer["items"]] == [True, False]
    assert len(agent.read()["suggestions"]) == 1


def test_the_same_run_sent_twice_is_stored_once(agent, lore_clip):
    clip = lore_clip("a", "the flunk")
    body = {"run": "r1", "items": [new_lore("word", "Flunk", quoting(clip, "flunk")), new_lore("word", "Nope")]}
    first = agent.post(SEND, body)
    after = agent.read()
    again = agent.post(SEND, body)
    assert first["repeated"] is False and again == {**first, "repeated": True}
    assert agent.read() == after and len(after["suggestions"]) == 1
    assert agent.post(SEND, {**body, "run": "r2"})["repeated"] is False  # another run is judged anew


def test_a_run_number_can_not_be_used_for_something_else(agent, lore_clip):
    clip = lore_clip("a", "the flunk")
    agent.send(new_lore("word", "Flunk", quoting(clip, "flunk")), run="r1")
    resp = agent.client.post(SEND, headers=agent.headers, json={"run": "r1", "items": []})
    assert resp.status_code == 409 and resp.get_json()["code"] == "run_used"


@pytest.mark.parametrize("body", [
    {"items": []}, {"run": "", "items": []}, {"run": 5, "items": []}, {"run": "x" * 65, "items": []},
    {"run": "r"}, {"run": "r", "items": {}}, {"run": "r", "items": ["x"]}, {"run": "r", "items": [], "trial": "yes"},
    {"run": "r", "items": [{}] * 501}, {"run": "r", "items": [], "tiral": True}, [],
])
def test_a_body_that_is_no_send_is_a_400(agent, body):
    resp = agent.client.post(SEND, headers=agent.headers, json=body)
    assert resp.status_code == 400 and resp.get_json()["error"]


def test_a_trial_needs_no_run_number(agent):
    assert agent.post(SEND, {"trial": True, "items": []})["items"] == []


@pytest.mark.parametrize("method,url", [("get", READ), ("post", SEND), ("post", "/api/lore/judgements"),
                                        ("get", "/api/lore/suggestions"), ("get", "/api/lore/suggestions/count")])
def test_who_may_not(client, user_client, admin_client, mint, method, url):
    body = {} if method == "get" else {"json": {"run": "r", "items": [], "judgements": []}}
    secret = user_client.post("/api/account/upload-tokens", json={"name": "t"}).get_json()["token"]["secret"]

    def call(who, headers=None):
        resp = getattr(who, method)(url, headers=headers, **body)
        return resp.status_code, resp.get_data(as_text=True)

    # a library token, and a token whose account is no admin, are told what they lack
    for headers in (bearer(mint()["secret"]), {"X-Fireshare-Token": mint()["secret"]}):
        status, text = call(client, headers)
        assert status == 403 and "library token" in text and "API token of an admin" in text
    status, text = call(client, bearer(secret))
    assert status == 403 and "'member'" in text and "is no admin" in text
    # the token counts, not the session beside it
    assert call(admin_client, bearer(secret))[0] == 403
    assert call(user_client)[0] == (401 if url == SEND else 403)
    assert call(client)[0] == 401 and '"error"' in call(client)[1] and "API token" in call(client)[1]
    assert call(client, bearer("fsk_wrong"))[0] == 401


def test_an_admin_in_the_browser_reads_but_does_not_send(agent, admin_client):
    assert admin_client.get(READ).status_code == 200
    assert admin_client.get("/api/lore/suggestions").status_code == 200
    resp = admin_client.post(SEND, json={"run": "r", "items": []})
    assert resp.status_code == 401 and "API token" in resp.get_json()["error"]


@pytest.mark.parametrize("how,code,hint", [("never", "never", "never"), ("not_yet", "not_yet", "Return")])
def test_a_dismissed_new_entry_does_not_come_back_as_another_new_one(agent, how, code, hint, lore_clip):
    words = [{"text": "Flo is the slow one.", "origin": "brief"}]
    s = agent.sent(new_lore("fact", "Flo", words=words))
    agent.judge(verdict(s, how))
    explained = {"differs_from": {s["id"]: "It is another."}}
    for again in (new_lore("fact", "Flo", words=words), new_lore("fact", " Flo ", words=words, **explained),
                  new_lore("fact", "Flo", quoting(lore_clip("a", "slow"), "slow"))):
        answer = agent.refused(again)
        assert (answer["code"], answer["suggestion_id"]) == (code, s["id"])
        assert '"Flo"' in answer["error"] and hint in answer["error"]
    assert agent.sent(new_lore("fact", "Flo", words=words, explanation="Something else."))


FLO = {"words": [{"text": "Flo is the slow one.", "origin": "brief"}]}


def test_a_waiting_new_entry_is_not_sent_twice(agent):
    s = agent.sent(new_lore("fact", "Flo", **FLO))
    answer = agent.refused(new_lore("fact", "Flo", **FLO, differs_from={s["id"]: "It is another."}))
    assert (answer["code"], answer["suggestion_id"]) == ("waiting", s["id"])
    assert '"Flo"' in answer["error"] and "xtend" in answer["error"]
    first, second = agent.send(new_lore("fact", "Bo", **FLO), new_lore("fact", "Bo", **FLO))  # nor twice in one send
    assert first["ok"] and (second["code"], second["suggestion_id"]) == ("waiting", first["suggestion_id"])
    assert agent.sent(new_lore("fact", "Flo", **FLO, explanation="Something else."))


def test_an_accepted_new_entry_is_not_sent_again_while_it_stands(agent, admin_client):
    item, url = new_lore("fact", "Flo", **FLO), "/api/admin/group-lore/entries"
    s = agent.sent(item)
    entry = agent.judge(verdict(s, "accept"))[0]["entry"]
    admin_client.put(f"{url}/{entry['id']}", json={"name": "Flo the slow"})
    answer = agent.refused(item)
    assert (answer["code"], answer["suggestion_id"], answer["entry_id"]) == ("accepted", s["id"], entry["id"])
    assert '"Flo the slow"' in answer["error"]
    # deleted by hand it counts as "never"
    admin_client.delete(f"{url}/{entry['id']}")
    answer = agent.refused(item)
    assert (answer["code"], answer["entry_id"]) == ("never", entry["id"])
    agent.judge({"entry_id": entry["id"], "verdict": "take_back"})
    # removed because the agent suggested it, it may come up again
    agent.judge(verdict(agent.sent(lore_removal(agent.entry(entry["id"]), **FLO)), "accept"))
    assert agent.sent(item)
