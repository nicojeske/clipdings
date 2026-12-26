"""Group Lore (fork-only): Lore Entries and everything generated from them.

- `models`: the tables.
- `service`: the form of an entry, every write to one, and what readers get.
- `routes`: an admin's editing in the browser, /api/admin/group-lore.

Seam for the Scribe and Gemini steps: `get_group_lore()`.
"""
from .service import get_group_lore  # noqa: F401
