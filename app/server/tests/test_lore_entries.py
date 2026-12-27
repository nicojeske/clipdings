"""Lore Entries: adding, editing and deleting them in the browser, and the clips they list."""
import pytest

from conftest import bearer, lore_removal, verdict

ADMIN = "/api/admin/group-lore"
ENTRIES = f"{ADMIN}/entries"

WORD = {"kind": "word", "name": "Flunk", "spellings": ["Flunk"]}
GAG = {"kind": "gag", "name": "The lamp", "explanation": "Somebody always hits the lamp."}


def entries(client):
    return client.get(ADMIN).get_json()["entries"]


def add(client, **parts):
    resp = client.post(ENTRIES, json=parts)
    assert resp.status_code == 201, resp.get_data(as_text=True)
    return resp.get_json()


@pytest.mark.parametrize("kind", ["person", "fact", "gag", "word"])
def test_an_entry_of_each_kind_is_added_edited_and_deleted(admin_client, person, kind):
    ana, bo = person("Ana"), person("Bo")
    parts = {"kind": kind, "name": "Heading", "explanation": "What it means.", "spellings": ["Kasten", "ab in den Kasten"],
             "misheard": ["Karsten"], "person_ids": [ana["id"], bo["id"]]}
    entry = add(admin_client, **parts)
    [listed] = entries(admin_client)
    assert listed == entry
    assert {k: entry[k] for k in ("kind", "name", "explanation", "spellings", "misheard")} == \
        {k: parts[k] for k in ("kind", "name", "explanation", "spellings", "misheard")}
    assert entry["persons"] == [{"id": ana["id"], "name": "Ana"}, {"id": bo["id"], "name": "Bo"}]
    assert entry["began"] == "hand" and entry["clips"] == [] and entry["words"] == []
    assert entry["last_change"]["by"]["username"] == "admin" and entry["last_change"]["at"].endswith("+00:00")

    # an edit names only the parts it changes
    resp = admin_client.put(f"{ENTRIES}/{entry['id']}", json={"name": "New heading", "person_ids": [bo["id"]]})
    assert resp.status_code == 200
    [edited] = entries(admin_client)
    assert edited == resp.get_json()
    assert edited["name"] == "New heading" and edited["explanation"] == "What it means."
    assert [p["name"] for p in edited["persons"]] == ["Bo"]

    assert admin_client.delete(f"{ENTRIES}/{entry['id']}").status_code == 204
    assert entries(admin_client) == []


def test_a_word_may_be_only_its_spelling(admin_client):
    assert add(admin_client, **WORD)["explanation"] == ""


def test_texts_are_tidied(admin_client):
    entry = add(admin_client, kind="word", name="  Flunk\n ", spellings=[" Flunk ", "", "Flunk", "das  Flunk"],
                misheard=["Funk", "Funk "])
    assert entry["name"] == "Flunk"
    assert entry["spellings"] == ["Flunk", "das Flunk"] and entry["misheard"] == ["Funk"]


@pytest.mark.parametrize("wrong,reason", [
    ({"kind": "saying"}, "kind"),
    ({"kind": None}, "kind"),
    ({"kind": ["gag"]}, "kind"),
    ({"name": "  "}, "name"),
    ({"name": 5}, "name"),
    ({"name": "x" * 201}, "name"),
    ({"explanation": " "}, "explanation"),
    ({"explanation": 5}, "explanation"),
    ({"spellings": "lamp"}, "spellings"),
    ({"spellings": [1]}, "spellings"),
    ({"misheard": None}, "misheard"),
    ({"spellings": ["Lampe"], "misheard": ["lampe"]}, "lampe"),
    ({"person_ids": [999]}, "Person"),
    ({"person_ids": ["1"]}, "person_ids"),
    ({"person_ids": [True]}, "person_ids"),
    ({"clips": []}, "clips"),
])
def test_a_wrong_form_is_refused_with_a_reason(admin_client, wrong, reason):
    refused = admin_client.post(ENTRIES, json={**GAG, **wrong})
    assert refused.status_code == 400 and reason in refused.get_json()["error"]
    entry = add(admin_client, **GAG)
    refused = admin_client.put(f"{ENTRIES}/{entry['id']}", json=wrong)
    assert refused.status_code == 400 and reason in refused.get_json()["error"]
    assert entries(admin_client) == [entry]


def test_an_edit_is_checked_together_with_the_parts_it_leaves_alone(admin_client):
    word = add(admin_client, **WORD)
    assert admin_client.put(f"{ENTRIES}/{word['id']}", json={"kind": "fact"}).status_code == 400  # no explanation
    assert admin_client.put(f"{ENTRIES}/{word['id']}", json={"misheard": ["Flunk"]}).status_code == 400


def test_an_edit_that_changes_nothing_is_no_change(admin_client):
    entry = add(admin_client, **GAG)
    assert admin_client.put(f"{ENTRIES}/{entry['id']}", json=GAG).get_json() == entry


def test_unknown_entry_is_404(admin_client):
    assert admin_client.put(f"{ENTRIES}/nope", json={"name": "x"}).status_code == 404
    assert admin_client.delete(f"{ENTRIES}/nope").status_code == 404


def test_the_old_note_and_terms_can_no_longer_be_written(admin_client):
    assert admin_client.put(ADMIN, json={"note": "n", "terms": "t"}).status_code == 405


def test_only_an_admin_in_the_browser_reads_and_writes(admin_client, user_client, client, mint):
    entry = add(admin_client, **GAG)
    secret = admin_client.post("/api/account/upload-tokens", json={"name": "desktop"}).get_json()["token"]["secret"]
    for who, headers in ((client, {}), (user_client, {}), (client, bearer(secret)), (client, bearer(mint()["secret"]))):
        for method, url in (("get", ADMIN), ("post", ENTRIES), ("put", f"{ENTRIES}/{entry['id']}"),
                            ("delete", f"{ENTRIES}/{entry['id']}")):
            resp = getattr(who, method)(url, headers=headers, **({"json": GAG} if method in ("post", "put") else {}))
            assert resp.status_code in (401, 403), (method, url)
    assert entries(admin_client) == [entry]


# ---- two admins at one entry ----

def test_an_edit_of_an_entry_that_changed_since_it_was_read_is_refused(admin_client):
    read = add(admin_client, **GAG)
    url = f"{ENTRIES}/{read['id']}"
    theirs = admin_client.put(url, json={"explanation": "Theirs.", "version": read["version"]}).get_json()
    assert theirs["explanation"] == "Theirs." and theirs["version"] != read["version"]

    refused = admin_client.put(url, json={"name": "Mine", "version": read["version"]})
    assert refused.status_code == 409
    answer = refused.get_json()
    assert (answer["code"], answer["entry"]) == ("outdated", theirs) and "changed" in answer["error"]
    assert entries(admin_client) == [theirs]
    # on what there is now, and without a version, it is taken
    assert admin_client.put(url, json={"name": "Mine", "version": theirs["version"]}).get_json()["name"] == "Mine"
    assert admin_client.put(url, json={"name": "Again"}).get_json()["explanation"] == "Theirs."


def test_a_new_entry_has_no_version_to_name(admin_client):
    assert admin_client.post(ENTRIES, json={**GAG, "version": "x"}).status_code == 400


def test_an_edit_of_a_deleted_entry_says_who_deleted_it(admin_client, agent):
    entry = add(admin_client, **GAG)
    admin_client.delete(f"{ENTRIES}/{entry['id']}")
    refused = admin_client.put(f"{ENTRIES}/{entry['id']}", json={"name": "Mine"})
    answer = refused.get_json()
    assert (refused.status_code, answer["code"]) == (404, "deleted")
    assert "admin deleted this entry" in answer["error"] and "Dismissed" in answer["error"]

    entry = add(admin_client, **GAG, spellings=["the lamp"])
    words = [{"text": "That's no gag.", "origin": "brief"}]
    agent.judge(verdict(agent.sent(lore_removal(agent.entry(entry["id"]), words=words)), "accept"))
    refused = admin_client.put(f"{ENTRIES}/{entry['id']}", json={"name": "Mine"})
    assert refused.status_code == 404 and refused.get_json()["code"] == "removed"
    assert "suggestion" in refused.get_json()["error"]
