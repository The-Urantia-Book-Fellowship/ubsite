"""Fetch the recordings from their release, each file held to its list.

    .venv/bin/python -m tools.audio.fetch --into DIR [--only master|compact] [--verify] [key ...]

The recordings are published in a release of the Fellowship's private
repository, a paper's files to a pack (tools/audio/packs.py,
tools/audio/publish.py; the config names the release under each reading).
This brings them back: every reading's with no key, the masters as
DIR/masters/<key>/... and the compact copies as DIR/compact/<key>/..., each
under the name its list gives, so that `--into var/audio --only compact` puts
the compact copies where the site reads them.

A pack is fetched only where a file of it is missing.  It is held to its line
of data/audio/<key>-packs.tsv, by size and SHA-256, before it is opened, and
must hold exactly its list's files, each of its listed size and SHA-256
(packs.unpack): nothing is written from a pack that fails in any of it.  A
file that is there at its listed size is left as it is, and --verify reads
each such file and holds it to its SHA-256 too.  A file that is there and is
not its list's is a failure, and is never written over: what is wrong with a
machine's recordings is for a person to look at.

This command writes nothing into a reading's own directory, where its
masters lie: on the machine the site is made on, those are never written by
this project.  A host has no masters, only its copy of the recordings, and
its own script adds there a file it lacks, by fetch() with a place of its
own (tools/host.py; Tigran, 2026-12-17; GitHub issue 19).
"""

from __future__ import annotations

import argparse
import pathlib
import sys

from build import config
from tools import ubsite_data
from tools.audio import packs

SETS = {"master": "masters", "compact": "compact"}


def place(into: pathlib.Path, kind: str, key: str, name: str) -> pathlib.Path:
    return into / SETS[kind] / key / name


def missing(pack, into: pathlib.Path, verify: bool = False, place=place) -> list[str]:
    """The files of a pack that are not there.  One that is there and is not
    its list's, by size, or by SHA-256 where that is asked, is Wrong."""
    out = []
    for name, size, sha in pack.members:
        at = place(into, pack.kind, pack.key, name)
        if not at.is_file():
            out.append(name)
        elif at.stat().st_size != size:
            raise packs.Wrong("audio-changed", str(at), f"{at.stat().st_size:,} bytes there, {size:,} listed")
        elif verify:
            with open(at, "rb") as fh:
                if packs.digest(fh.read()) != sha:
                    raise packs.Wrong("audio-changed", str(at), "its SHA-256 is not the listed one")
    return out


def fetch(store, release: dict, wanted: list, into: pathlib.Path, verify: bool = False, log=print,
          place=place) -> tuple[int, int, int]:
    """Bring every file of these packs that is not under `into`: (packs
    fetched, packs with nothing missing, files written).  `place` says where
    a file lies, this module's own unless a caller gives another: a host's
    script does, whose recordings lie where the site reads them
    (tools/host.py)."""
    on = {a["name"]: a for a in store.assets(release)}
    fetched = kept = written = 0
    for n, pack in enumerate(wanted, 1):
        want = set(missing(pack, into, verify, place))
        if not want:
            kept += 1
            continue
        if pack.name not in on:
            raise packs.Wrong("pack-missing", pack.name, f"not on the release {release.get('tag_name')}")
        files = packs.unpack(store.fetch(on[pack.name]), pack)
        for name, body in files:
            if name not in want:
                continue
            at = place(into, pack.kind, pack.key, name)
            at.parent.mkdir(parents=True, exist_ok=True)
            part = at.with_name(at.name + ".part")
            part.write_bytes(body)
            part.replace(at)
            written += 1
        fetched += 1
        log(f"  {n:>3}/{len(wanted)}  {pack.name:<26} {len(want):>3} file(s)", flush=True)
    return fetched, kept, written


def refuse(into: pathlib.Path, sources: dict) -> None:
    """Never into a reading's own directory, or under it."""
    there = into.resolve()
    for key, src in sources.items():
        if src["kind"] == "human" and there.is_relative_to(pathlib.Path(src["path"]).resolve()):
            raise SystemExit(f"fetch: {into} is {key}'s own directory, which is never written: name another")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--into", required=True, type=pathlib.Path, help="the directory the files go under")
    ap.add_argument("--only", choices=sorted(SETS), help="the masters alone, or the compact copies")
    ap.add_argument("--verify", action="store_true", help="hold every file that is there to its SHA-256 too")
    ap.add_argument("keys", nargs="*", help="the readings (every one with a release)")
    args = ap.parse_args(argv)
    sources = config.audio()
    for key in args.keys:
        if key not in sources or not sources[key].get("release"):
            raise SystemExit(f"fetch: the config publishes no reading {key!r}")
    refuse(args.into, sources)
    keys = args.keys or [k for k, s in sources.items() if s.get("release")]
    store = ubsite_data.store()
    try:
        for tag in sorted({sources[k]["release"] for k in keys}):
            release = store.release(tag)
            if release is None:
                raise SystemExit(f"fetch: no release {tag!r} in {store.repo}")
            wanted = [p for k in keys if sources[k]["release"] == tag for p in packs.listed(k)
                      if args.only in (None, p.kind)]
            print(f"{tag} of {store.repo}: {len(wanted)} packs, into {args.into}", flush=True)
            fetched, kept, written = fetch(store, release, wanted, args.into, args.verify)
            print(f"fetched {fetched} packs, {written:,} files written; {kept} packs had nothing missing")
    except packs.Wrong as e:
        print(f"\nFAILED: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
