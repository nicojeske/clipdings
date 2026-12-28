"""What readers get from the Lore Entries: the note, the Lore Terms and the hash."""
import pytest

from conftest import bearer

ADMIN = "/api/admin/group-lore"
READ = "/api/library/group-lore"


def read(client, **kwargs):
    return client.get(READ, **kwargs).get_json()


def test_empty_lore_returns_empty_values(admin_client):
    empty = {"note": "", "terms": [], "hash": "", "entries": []}
    assert read(admin_client) == empty
    assert admin_client.get(ADMIN).get_json() == empty


def test_the_note_groups_the_entries_by_person(admin_client, person, add_lore):
    bo, ana = person("Bo"), person("Ana")
    # written in no order at all
    add_lore("word", "Flunk", spellings=["Flunk"])
    add_lore("gag", "The bet", explanation="They always bet.", person_ids=[bo["id"], ana["id"]])
    add_lore("word", "Anaism", explanation="A word only Ana uses.", person_ids=[ana["id"]])
    add_lore("gag", "The lamp", explanation="Ana hits it.", spellings=["Lampe", "die Lampe, wieder"],
             misheard=["Lampen"], person_ids=[ana["id"]])
    add_lore("fact", "Plumber", explanation="Bo is a plumber.", person_ids=[bo["id"]])
    add_lore("fact", "Left-handed", explanation="Ana is.\nSince ever.", person_ids=[ana["id"]])
    add_lore("person", "Annie", explanation="Ana's nickname.", spellings=["Annie"], person_ids=[ana["id"]])
    add_lore("person", "Rex", explanation="A dog.")
    assert read(admin_client)["note"] == """\
## Ana

Names:
- **Annie**: Ana's nickname. (spellings: "Annie")

Facts:
- **Left-handed**: Ana is.
  Since ever.

Gags:
- **The lamp**: Ana hits it. (spellings: "Lampe", "die Lampe, wieder"; often misheard as: "Lampen")

Words:
- **Anaism**: A word only Ana uses.

## Bo

Facts:
- **Plumber**: Bo is a plumber.

## Ana, Bo

Gags:
- **The bet**: They always bet.

## The group and others

Names:
- **Rex**: A dog.

Words:
- **Flunk** (spellings: "Flunk")
"""


def test_lore_terms_are_the_spellings_of_persons_facts_and_words(admin_client, add_lore):
    add_lore("word", "A word", spellings=["Flunk", "Annie"])
    add_lore("gag", "A gag", explanation="e", spellings=["die Lampe"], misheard=["Lampen"])
    add_lore("fact", "A fact", explanation="e", spellings=["Kasten"], misheard=["Karsten"])
    add_lore("person", "A person", explanation="e", spellings=["Annie"])
    assert read(admin_client)["terms"] == ["Annie", "Kasten", "Flunk"]


def test_the_hash_follows_note_and_terms(admin_client, add_lore):
    entry = add_lore("gag", "The lamp", explanation="e", spellings=["Lampe"])
    first = read(admin_client)["hash"]
    assert len(first) == 64 and read(admin_client)["hash"] == first

    def hash_after(**parts):
        assert admin_client.put(f"{ADMIN}/entries/{entry['id']}", json=parts).status_code == 200
        return read(admin_client)["hash"]

    assert hash_after(explanation="other") != first
    assert hash_after(explanation="e") == first


def test_a_renamed_person_is_renamed_in_the_note_but_not_in_explanations(admin_client, person, add_lore):
    ana = person("Ana")
    add_lore("fact", "Plumber", explanation="Ana is a plumber.", person_ids=[ana["id"]])
    assert admin_client.put(f"/api/tags/{ana['tag']}", json={"name": "Anna"}).status_code == 200
    lore = read(admin_client)
    assert lore["note"].startswith("## Anna\n") and "Ana is a plumber." in lore["note"]
    assert lore["entries"][0]["persons"] == [{"id": ana["id"], "name": "Anna"}]


@pytest.mark.parametrize("version", ["0.1.0", "0.2.0", "0.3.0", "0.4.0"])
def test_the_library_token_reads_the_lore_with_every_client(admin_client, client, mint, add_lore, version):
    entry = add_lore("word", "Flunk", spellings=["Flunk"])
    lore = read(client, headers={**bearer(mint()["secret"]), "X-Fireshare-Client-Version": version})
    assert "**Flunk**" in lore["note"] and lore["terms"] == ["Flunk"] and lore["hash"]
    del entry["removed_clips"], entry["version"]  # only an admin's to see
    assert lore["entries"] == [entry]


@pytest.mark.parametrize("who,status", [("client", 401), ("user_client", 403)])
def test_others_do_not_read_the_lore(request, who, status):
    assert request.getfixturevalue(who).get(READ).status_code == status


def test_the_steps_read_the_same_lore(app, admin_client, add_lore):
    add_lore("word", "Flunk", spellings=["Flunk"])
    from fireshare.group_lore import get_group_lore
    with app.app_context():
        lore = get_group_lore()
    assert lore == {k: v for k, v in read(admin_client).items() if k != "entries"}
