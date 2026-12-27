"""fork_017 runs on a library that has Lore Entries, both ways."""
from conftest import MIGRATIONS, new_lore, quoting


def test_entries_survive_both_ways_and_deleted_ones_go_for_good(app, agent, add_lore, cite_words, lore_clip, admin_client):
    from flask_migrate import downgrade, upgrade
    from fireshare import db
    clip = lore_clip("a", "the lamp")
    kept, deleted = add_lore("word", "Kept"), add_lore("word", "Deleted")
    for entry in (kept, deleted):
        cite_words(entry, "So we say.", origin="brief")
    agent.sent(new_lore("word", "Lamp", quoting(clip, "the lamp")))
    before = agent.entry(kept["id"])
    admin_client.delete(f"/api/admin/group-lore/entries/{deleted['id']}")
    with app.app_context():
        downgrade(directory=str(MIGRATIONS), revision="fork_016_lore_entries")
        db.session.remove()
        upgrade(directory=str(MIGRATIONS))
        db.session.remove()
    read = agent.read()
    assert read["entries"] == [before] and read["deleted_entries"] == read["suggestions"] == []
