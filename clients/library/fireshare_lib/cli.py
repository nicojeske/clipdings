"""`fireshare-lib` console script. JSON on stdout, errors on stderr with a non-zero exit code."""
import argparse
import getpass
import json
import os
import sys

from . import commands
from .fetch import TRACKS, cache_prune, fetch, fetch_tracks
from .config import ENV_TOKEN, ENV_URL
from .errors import FireshareLibError


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fireshare-lib", description="Fireshare library client")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("login", help="check URL and token, then save them")
    s.add_argument("--url")
    s.add_argument("--token")
    s = sub.add_parser("clip", help="print one Clip Context, with the Lore Entries that list the Clip")
    s.add_argument("id")
    s = sub.add_parser("clips", help="print Clip Contexts for a time range (naive times: Europe/Berlin)")
    s.add_argument("--from", dest="from_", required=True)
    s.add_argument("--to", required=True)
    sub.add_parser("lore", help="print Group Lore: the note, the Lore Terms and the Lore Entries with their clips")
    s = sub.add_parser("fetch", help="download Clips into the cache; prints path and trim offset")
    s.add_argument("ids", nargs="+")
    s.add_argument("--copy", choices=["preview", "source"], default="preview")
    s = sub.add_parser("fetch-tracks", help="download the sound of the Clips' Tracks into the cache, one .m4a per "
                       "Track, silent ones too; prints path and trim offset")
    s.add_argument("ids", nargs="+")
    s.add_argument("--track", dest="tracks", action="append", choices=TRACKS,
                   help="only this Track; can be given several times (default: all four)")
    s = sub.add_parser("cache", help="manage the cache of videos and Track files")
    s.add_argument("action", choices=["prune"])
    return p


def run(args):
    """Dispatch one parsed command. Add new commands here (fetch, cache prune)."""
    if args.command == "login":
        url = args.url or os.environ.get(ENV_URL) or input("Server URL: ").strip()
        token = args.token or os.environ.get(ENV_TOKEN) or getpass.getpass("API token: ").strip()
        return commands.login(url, token)
    if args.command == "clip":
        return commands.clip(args.id)
    if args.command == "clips":
        return commands.clips(args.from_, args.to)
    if args.command == "lore":
        return commands.lore()
    if args.command == "fetch":
        return fetch(args.ids, copy=args.copy)
    if args.command == "fetch-tracks":
        return fetch_tracks(args.ids, tracks=args.tracks)
    if args.command == "cache":
        return cache_prune()
    raise AssertionError(args.command)


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = run(args)
    except FireshareLibError as e:
        print(f"fireshare-lib: {e}", file=sys.stderr)
        return e.exit_code
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
