"""Client for the Fireshare library API.

Every CLI command is also an importable function here; they return parsed JSON
(dicts and lists) and raise `FireshareLibError` subclasses.

New in 0.4.0: `fetch_tracks(ids)` / `fireshare-lib fetch-tracks ID...` downloads the sound of each
Track (game, mic, voice, other) of a Clip that has them, as .m4a files into the same cache as
`fetch`, with the same trim offset. `clip(id)["clip"]["tracks"]` says beforehand which Tracks there
are and which are silent. It needs a Fireshare that knows Tracks; everything else is unchanged.
"""
__version__ = "0.4.0"

from .commands import clip, clips, login, lore  # noqa: E402
from .fetch import cache_prune, fetch, fetch_tracks  # noqa: E402
from .errors import (AuthError, ClientTooOldError, ConfigError, FireshareLibError,  # noqa: E402
                     NotFoundError, ServerError, UnreachableError)

__all__ = ["fetch", "fetch_tracks", "cache_prune", "clip", "clips", "lore", "login", "__version__",
           "FireshareLibError", "AuthError", "ClientTooOldError", "ConfigError", "NotFoundError", "ServerError", "UnreachableError"]
