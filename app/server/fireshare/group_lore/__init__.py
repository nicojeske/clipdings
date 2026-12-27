"""Group Lore (fork-only): Lore Entries and everything generated from them.

- `models`: the tables.
- `service`: the form of an entry, every write to one, and what readers get.
- `routes`: an admin's editing in the browser, /api/admin/group-lore.

Lore Suggestions, which add to it (/api/lore, `suggestion_routes`):
- `suggestions`: their states and how they are read. `corrected_words`: what else an agent reads.
- `sending`: the items of a run, checked and stored; `evidence` checks them against the library.
- `judging`: accept, dismiss, take back, undo.
- `notice`: the Discord message about a run that brought some.

Seam for the Scribe and Gemini steps: `get_group_lore()`.
"""
from .service import get_group_lore  # noqa: F401
