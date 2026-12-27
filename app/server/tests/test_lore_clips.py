"""The clips and human's words a Lore Entry rests on: what readers get of them, a clip removed
from a gag, clips no admin has looked at, and what a deletion takes along."""
from datetime import datetime

import pytest

from conftest import bearer

ADMIN = "/api/admin/group-lore"
READ = "/api/library/group-lore"
CONTEXT = "/api/clips/{}/context"
LIBRARY_CONTEXT = "/api/library/clips/{}/context"


@pytest.fixture
def gag(add_lore):
    return add_lore("gag", "The lamp", explanation="Somebody always hits the lamp.", spellings=["Lampe"])


def only_entry(client, url=ADMIN):
    [entry] = client.get(url).get_json()["entries"]
    return entry


def clip_ids(entry):
    return {c["video_id"] for c in entry["clips"]}


def test_an_entry_gives_its_clips_and_words(admin_client, gag, cite, cite_words, upload_clip):
    first, later = upload_clip("first"), upload_clip("later")
    cite(gag, first, "the lamp again", 0.5)
    cite(gag, first, "first", source="title")
    cite(gag, later, "lamp!", 0.25, later=True)
    cite_words(gag, "That's the lamp thing.", origin="review_note", compilation="reel-7",
               written_at=datetime(2026, 5, 1, 12), video_id=first)
    entry = only_entry(admin_client, READ)
    a, b = entry["clips"]
    assert (a["video_id"], a["title"], a["added_at"]) == (first, "first", None)
    assert a["citations"] == [{"time": 0.5, "quote": "the lamp again", "source": "speech"},
                              {"time": None, "quote": "first", "source": "title"}]
    assert a["recorded_at"] is None or a["recorded_at"].endswith("+00:00")
    assert a["uploaded_at"].endswith("+00:00")
    assert b["video_id"] == later and b["added_at"].endswith("+00:00")
    assert entry["words"] == [{"text": "That's the lamp thing.", "origin": "review_note", "compilation": "reel-7",
                               "written_at": "2026-05-01T12:00:00+00:00", "video_id": first}]


def test_a_clip_that_joins_a_gag_changes_neither_note_terms_nor_hash(admin_client, gag, cite, upload_clip):
    before = admin_client.get(READ).get_json()
    cite(gag, upload_clip("joins"), later=True)
    after = admin_client.get(READ).get_json()
    assert {k: after[k] for k in ("note", "terms", "hash")} == {k: before[k] for k in ("note", "terms", "hash")}
    assert after["entries"][0]["last_change"] == before["entries"][0]["last_change"]
    assert len(after["entries"][0]["clips"]) == 1


def test_a_gag_never_lists_a_clip_by_its_summary_and_the_others_only_what_proves_them(
        admin_client, gag, cite, upload_clip):
    summary, speech, joined = (upload_clip(t) for t in ("summary", "speech", "joined"))
    cite(gag, summary, source="summary")
    cite(gag, speech, source="speech")
    cite(gag, joined, later=True)
    assert clip_ids(only_entry(admin_client)) == {speech, joined}
    admin_client.put(f"{ADMIN}/entries/{gag['id']}", json={"kind": "fact"})
    assert clip_ids(only_entry(admin_client)) == {summary, speech}


def test_a_clip_removed_from_a_gag_is_remembered(admin_client, gag, cite, upload_clip, app):
    wrong, right = upload_clip("wrong"), upload_clip("right")
    cite(gag, wrong, "not a lamp", 0.5, later=True)
    cite(gag, right, "lamp", 0.5)
    resp = admin_client.delete(f"{ADMIN}/entries/{gag['id']}/clips/{wrong}")
    assert resp.status_code == 200 and resp.get_json() == only_entry(admin_client)
    entry = only_entry(admin_client)
    assert clip_ids(entry) == {right}
    [removed] = entry["removed_clips"]
    assert (removed["video_id"], removed["title"], removed["removed_by"]["username"]) == (wrong, "wrong", "admin")
    assert removed["removed_at"].endswith("+00:00")
    with pytest.raises(ValueError, match="removed"):
        cite(gag, wrong, "again", later=True)
    # no reader outside the browser learns of it
    assert "removed_clips" not in only_entry(admin_client, READ)


def test_only_a_listed_clip_of_a_gag_can_be_removed(admin_client, user_client, gag, add_lore, cite, upload_clip):
    vid = upload_clip("c")
    word = add_lore("word", "Flunk")
    cite(word, vid)
    assert admin_client.delete(f"{ADMIN}/entries/{gag['id']}/clips/{vid}").status_code == 404
    assert admin_client.delete(f"{ADMIN}/entries/nope/clips/{vid}").status_code == 404
    refused = admin_client.delete(f"{ADMIN}/entries/{word['id']}/clips/{vid}")
    assert refused.status_code == 400 and "gag" in refused.get_json()["error"]
    cite(gag, vid)
    assert user_client.delete(f"{ADMIN}/entries/{gag['id']}/clips/{vid}").status_code == 403


def test_clips_added_since_an_admin_looked_are_marked_until_one_has(admin_client, gag, cite, upload_clip):
    old, new, newer = (upload_clip(t) for t in ("old", "new", "newer"))
    cite(gag, old)
    cite(gag, new, later=True)

    def marked():
        return {c["video_id"] for c in only_entry(admin_client)["clips"] if c["new"]}

    assert marked() == {new}
    assert "new" not in only_entry(admin_client, READ)["clips"][0]
    cite(gag, newer, later=True)  # joins while the admin still looks at the first two
    url = f"{ADMIN}/entries/{gag['id']}/clips/seen"
    resp = admin_client.put(url, json={"video_ids": [old, new]})
    assert resp.status_code == 200 and marked() == {newer}
    assert admin_client.put(url).status_code == 200 and marked() == set()
    assert admin_client.put(url, json={"video_ids": "x"}).status_code == 400
    assert admin_client.put(f"{ADMIN}/entries/nope/clips/seen").status_code == 404


def test_clip_context_names_the_entries_that_list_the_clip(admin_client, gag, add_lore, cite, upload_clip):
    vid, other = upload_clip("shown"), upload_clip("other")
    word = add_lore("word", "Flunk", explanation="secret meaning")
    add_lore("word", "Unrelated")
    cite(gag, vid, "lamp", 0.75)
    cite(gag, vid, "lamp", 0.25)
    cite(gag, vid, "shown", source="title")
    cite(gag, other)
    cite(word, vid, "he is a flunk", 0.5, source="summary")
    lore = [{"id": gag["id"], "kind": "gag", "name": "The lamp", "times": [0.25, 0.75]},
            {"id": word["id"], "kind": "word", "name": "Flunk", "times": [0.5]}]
    for url in (CONTEXT, LIBRARY_CONTEXT):
        resp = admin_client.get(url.format(vid))
        assert resp.get_json()["lore"] == lore
        assert "secret meaning" not in resp.get_data(as_text=True)
    assert admin_client.get(LIBRARY_CONTEXT.format(upload_clip("plain"))).get_json()["lore"] == []


def test_the_library_token_gets_the_entries_and_a_member_who_may_review_does_not(
        client, user_client, mint, gag, cite, upload_clip):
    vid = upload_clip("shown")
    cite(gag, vid, "lamp", 0.5)
    auth = bearer(mint()["secret"])
    assert [e["name"] for e in client.get(LIBRARY_CONTEXT.format(vid), headers=auth).get_json()["lore"]] == ["The lamp"]
    in_range = client.get("/api/library/clips/context", headers=auth, query_string={
        "from": "2000-01-01T00:00:00Z", "to": "2100-01-01T00:00:00Z"}).get_json()
    assert [e["name"] for e in in_range[0]["lore"]] == ["The lamp"]

    assert user_client.put(f"/api/clips/{vid}/reviewed").status_code == 200  # may review
    secret = user_client.post("/api/account/upload-tokens", json={"name": "t"}).get_json()["token"]["secret"]
    for resp in (user_client.get(CONTEXT.format(vid)), client.get(CONTEXT.format(vid), headers=bearer(secret))):
        assert resp.status_code == 200
        assert "lore" not in resp.get_json() and "The lamp" not in resp.get_data(as_text=True)


def test_a_deleted_clip_takes_its_citations_along_and_leaves_the_entry(
        admin_client, gag, cite, cite_words, upload_clip):
    vid, wrong = upload_clip("gone"), upload_clip("wrong")
    cite(gag, vid, "private quote", 0.5)
    cite(gag, wrong, later=True)
    cite_words(gag, "My words.", origin="brief", video_id=vid)
    admin_client.delete(f"{ADMIN}/entries/{gag['id']}/clips/{wrong}")
    for v in (vid, wrong):
        assert admin_client.delete(f"/api/video/delete/{v}").status_code == 200
    entry = only_entry(admin_client)
    assert entry["name"] == "The lamp" and entry["clips"] == []
    assert [(w["text"], w["video_id"]) for w in entry["words"]] == [("My words.", None)]
    # uploaded again it has the same id, and still doesn't belong to the gag
    assert [c["video_id"] for c in entry["removed_clips"]] == [wrong]


def test_a_deleted_person_or_account_is_only_unlinked(admin_client, user_client, person, add_lore, app):
    ana, bo, cid = person("Ana"), person("Bo"), person("Cid")
    add_lore("fact", "Plumber", explanation="Ana is.", person_ids=[ana["id"], bo["id"], cid["id"]])
    assert admin_client.delete(f"/api/tags/{ana['tag']}").status_code == 200
    assert admin_client.delete(f"/api/admin/persons/{bo['tag']}").status_code == 204
    entry = only_entry(admin_client)
    assert [p["name"] for p in entry["persons"]] == ["Cid"] and entry["explanation"] == "Ana is."
    person("Dan")  # may get a deleted Person's old id
    assert [p["name"] for p in only_entry(admin_client)["persons"]] == ["Cid"]


def test_a_deleted_admin_leaves_the_entry_without_a_name(admin_client, user_client, add_lore):
    entry = add_lore("word", "Flunk")
    member = next(u for u in admin_client.get("/api/admin/users").get_json()["users"] if u["username"] == "member")
    assert admin_client.put(f"/api/admin/users/{member['id']}", json={"admin": True}).status_code == 200
    resp = user_client.put(f"{ADMIN}/entries/{entry['id']}", json={"name": "Flunky"})
    assert resp.get_json()["last_change"]["by"]["username"] == "member"
    assert admin_client.delete(f"/api/admin/users/{member['id']}").status_code == 200
    assert only_entry(admin_client)["last_change"]["by"] is None


def test_only_an_admin_gets_what_was_trimmed_off_a_clip(admin_client, app, gag, cite, upload_clip):
    whole, trimmed = upload_clip("whole"), upload_clip("trimmed")
    cite(gag, whole)
    cite(gag, trimmed)
    with app.app_context():
        from fireshare import db
        from fireshare.models import VideoInfo
        info = VideoInfo.query.filter_by(video_id=trimmed).one()
        info.has_crop, info.start_time, info.end_time = True, 2.5, None
        db.session.commit()
    trims = {c["video_id"]: c["trim"] for c in only_entry(admin_client)["clips"]}
    assert trims == {whole: None, trimmed: {"start": 2.5, "end": None}}
    assert all("trim" not in c for c in only_entry(admin_client, READ)["clips"])


def test_an_admin_reads_the_entries_of_one_clip(admin_client, user_client, gag, add_lore, cite, upload_clip):
    first, second, none = upload_clip("first"), upload_clip("second"), upload_clip("none")
    word = add_lore("word", "Flunk", spellings=["Flunk"])
    cite(gag, first, "lamp", 0.5)
    cite(gag, second, "lamp", 0.5)
    cite(word, second, "flunk", 0.25)
    cite(word, first, "flunk", 0.25, later=True)  # a word doesn't list it

    def entries(video_id):
        return admin_client.get(f"{ADMIN}/entries?video_id={video_id}").get_json()["entries"]

    every = admin_client.get(ADMIN).get_json()["entries"]
    assert entries(second) == every and len(every) == 2
    assert entries(first) == [e for e in every if e["id"] == gag["id"]]
    assert entries(none) == []
    assert admin_client.get(f"{ADMIN}/entries").status_code == 400
    assert user_client.get(f"{ADMIN}/entries?video_id={first}").status_code == 403
