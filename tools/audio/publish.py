"""Publish the recordings as a release of ubsite-data.

    .venv/bin/python -m tools.audio.publish draft   [release]
    .venv/bin/python -m tools.audio.publish upload  [release]
    .venv/bin/python -m tools.audio.publish verify  [release]
    .venv/bin/python -m tools.audio.publish publish [release]

The config names, under each reading, the release its files are published
in (build/config.py audio()), and data/audio/<key>-packs.tsv the packs they go in (tools/audio/packs.py).
A release is made once and never changed: ubsite-data locks a release when it
is published, so everything is done to a draft, which nothing can fetch but
those who may write there, and it is published last.

  draft     makes the draft release, where there is none of that name.
  upload    sends each pack the draft has not: one that is there with its
            line's size and SHA-256 is passed over, one that is there
            otherwise is removed first, and each is made from this machine's
            files as it is sent, held to the lists (packs.build) and to its
            line.  Nothing is kept on disk.  Stopped, it is run again.
  verify    holds the release to the lists: exactly their packs, each of its
            line's size and of the SHA-256 GitHub itself gives the file.
  publish   publishes a draft that verifies, in a repository that locks what
            it publishes, and says what GitHub then says of it.  Not as the
            latest release, which is for the site's builds.

With no release named it is the one the config names, where it names one.
Publishing is outward and for good: a release's name is never used twice.
"""

from __future__ import annotations

import sys

from build import config
from tools import ubsite_data
from tools.audio import packs

TITLE = "The recordings"
NOTES = """The recordings the site plays, as ubsite's `data/audio/` lists them: {readings}. Each reading is here as its masters (MP3) and as the compact copy the site sends (Opus in WebM), a paper's files to a pack, a plain tar: {names}.

ubsite's `data/audio/` holds every recording's size and SHA-256 (`<key>-files.tsv`, `<key>-compact.tsv`) and every pack's (`<key>-packs.tsv`). `python -m tools.audio.fetch` there fetches the packs and holds each file to its list.

Never changed once published: a new reading, or a recording made again, is a release of its own.
"""


def releases(sources: dict) -> dict[str, list[str]]:
    """{release: [the readings published in it]}, as the config has them."""
    out: dict[str, list[str]] = {}
    for key, src in sources.items():
        if src.get("release"):
            out.setdefault(src["release"], []).append(key)
    return out


def notes(keys: list[str], sources: dict) -> str:
    readings = "; ".join(f"{sources[k]['label']}'s (`{k}`)" for k in keys)
    names = ", ".join(f"`{k}-NNN.tar` and `{k}-compact-NNN.tar`" for k in keys)
    return NOTES.format(readings=readings, names=names)


def good(asset: dict, pack, sent_now: bool = False) -> bool:
    """A file of the release that is its pack's line: sent whole, of its size,
    and of its SHA-256 as GitHub gives it.  In the answer to an upload GitHub
    may not have the digest yet, and verify() asks again."""
    digest = asset.get("digest")
    return (asset.get("state") == "uploaded" and asset.get("size") == pack.bytes
            and (digest == f"sha256:{pack.sha256}" or (sent_now and digest is None)))


def upload(store, release: dict, wanted: list, make, log=print) -> tuple[int, int]:
    """Send every pack the release has not, `make(pack)` giving its bytes:
    (sent, passed over)."""
    names = {p.name for p in wanted}
    have = {}
    for a in store.assets(release):
        if a["name"] not in names:
            raise packs.Wrong("release-unlisted", a["name"], "on the release, and no list names it")
        have[a["name"]] = a
    sent = kept = done = 0
    total = sum(p.bytes for p in wanted)
    for n, p in enumerate(wanted, 1):
        done += p.bytes
        a = have.get(p.name)
        if a is not None and good(a, p):
            kept += 1
            continue
        if a is not None:
            store.remove(a)
        data = make(p)
        if len(data) != p.bytes or packs.digest(data) != p.sha256:
            raise packs.Wrong("pack-changed", p.name, "made here it is not its line's")
        try:
            got = store.upload(release, p.name, data)
        except ubsite_data.Refused as e:
            if e.status != 422:
                raise
            # A file of this name is there: what a try that failed left behind.
            for stale in [x for x in store.assets(release) if x["name"] == p.name]:
                store.remove(stale)
            got = store.upload(release, p.name, data)
        if not good(got, p, sent_now=True):
            store.remove(got)
            raise packs.Wrong("pack-sent", p.name, f"GitHub has it as {got.get('size')} bytes, {got.get('digest')},"
                              f" {got.get('state')}: removed")
        sent += 1
        log(f"  {n:>3}/{len(wanted)}  {p.name:<26} {p.bytes:>11,} bytes   {100 * done / total:5.1f}%", flush=True)
    return sent, kept


def verify(store, release: dict, wanted: list) -> list[str]:
    """What is wrong with the release against the lists, one line to each."""
    have = {a["name"]: a for a in store.assets(release)}
    wrong = [f"{name}: on the release, and no list names it" for name in sorted(set(have) - {p.name for p in wanted})]
    for p in wanted:
        a = have.get(p.name)
        if a is None:
            wrong.append(f"{p.name}: not on the release")
        elif not good(a, p):
            wrong.append(f"{p.name}: {a.get('state')}, {a.get('size')} bytes, {a.get('digest')};"
                         f" listed {p.bytes} bytes, sha256:{p.sha256}")
    return wrong


def publish(store, release: dict, wanted: list) -> dict:
    """Publish a draft that verifies, where a published release is locked."""
    wrong = verify(store, release, wanted)
    if wrong:
        raise SystemExit("publish: the release is not the lists':\n  " + "\n  ".join(wrong[:20]))
    if not release["draft"]:
        raise SystemExit(f"publish: {release['tag_name']} is published already")
    if not store.immutable():
        raise SystemExit(f"publish: {store.repo} does not lock what it publishes: turn Release immutability on first")
    return store.publish(release)


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("draft", "upload", "verify", "publish") or len(argv) > 2:
        raise SystemExit(__doc__.split("\n\n")[1])
    cmd, sources = argv[0], config.audio()
    named = releases(sources)
    if len(argv) == 2:
        tag = argv[1]
    elif len(named) == 1:
        tag = next(iter(named))
    else:
        raise SystemExit(f"publish: name the release: the config has {sorted(named) or 'none'}")
    if tag not in named:
        raise SystemExit(f"publish: the config publishes no reading in {tag!r}")
    keys = named[tag]
    try:
        wanted = [p for key in keys for p in packs.listed(key)]
    except packs.Wrong as e:
        raise SystemExit(f"publish: {e}") from None
    if len(wanted) > 1000:
        raise SystemExit(f"publish: {len(wanted)} packs, and a release holds 1,000 files")
    store = ubsite_data.store()
    release = store.release(tag)
    said = f"{tag} of {store.repo}: {len(wanted)} packs, {sum(p.bytes for p in wanted):,} bytes, of {', '.join(keys)}"

    if cmd == "draft":
        if release is not None:
            print(f"{said}: there already, {'a draft' if release['draft'] else 'PUBLISHED'}")
            return 0
        release = store.draft(tag, TITLE, notes(keys, sources), "main")
        print(f"{said}: a draft made")
        return 0
    if release is None:
        raise SystemExit(f"publish: no release {tag!r} in {store.repo}: make the draft first")

    if cmd == "upload":
        if not release["draft"]:
            raise SystemExit(f"publish: {tag} is published, and a published release is not changed")
        print(said, flush=True)

        def make(p):
            return packs.build(p.members, packs.reader(sources[p.key], p.kind))
        try:
            sent, kept = upload(store, release, wanted, make)
        except packs.Wrong as e:
            raise SystemExit(f"publish: {e}") from None
        print(f"sent {sent}, there already {kept}")
        return 0

    if cmd == "verify":
        wrong = verify(store, release, wanted)
        for line in wrong[:40]:
            print(line, file=sys.stderr)
        if wrong:
            print(f"\nFAILED: {len(wrong)} problem(s): {tag} is not the lists'", file=sys.stderr)
            return 1
        print(f"{said}: as listed, {'a draft' if release['draft'] else 'published'}")
        return 0

    got = publish(store, release, wanted)
    print(f"{said}: published; draft {got.get('draft')}, immutable {got.get('immutable')}, {got.get('html_url')}")
    return 0 if got.get("draft") is False else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
