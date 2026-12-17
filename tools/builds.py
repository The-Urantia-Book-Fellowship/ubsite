"""A build of the site as a thing with a name: published as a release of the
Fellowship's private repository, and fetched from there.

    make publish                                              (.venv/bin/python -m tools.builds publish)
    .venv/bin/python -m tools.builds manifest                 what lies in var/, as its manifest would say it
    .venv/bin/python -m tools.builds list                     the builds published
    .venv/bin/python -m tools.builds fetch [NAME] --into DIR  (the latest, with no name)

A build is what a host serves: var/ub.db, var/bible.db, var/embed.db and the
offline copy, var/offline/, made by one commit of this repository from one
commit of each source.  It is published whole, as a release named by the time
its database was built, build-20261217T115239, of five files: the three
databases, offline.tar (the copy's chunks and their manifest, a plain tar
with nothing of the day in it, as the recordings' packs are), and
manifest.json, which says what the build is: its name and time, this
repository's commit, each source's, the schema's number and the text's
version, the counts, and each file's size and SHA-256.  The code is not in
it: the manifest names its commit, and this repository is public.  That
repository locks a release once it is published, so everything goes to a
draft, is held there to the manifest by GitHub's own SHA-256 of each file,
and is published last (GitHub issue 19).

publish is the one command, and builds afresh every time (Tigran,
2026-12-17), so that what is published is of the commit its manifest names
and has passed every gate and test in the same run.  It refuses a build
nobody else could make again: a tree that is not its commit, a commit that is
not on origin's main, passages not ruled, a source read from uncommitted
files, or a source's commit that is not on its remote, as far as this
machine's last fetch or push there knows.  It asks first, so that ten minutes
are not spent in vain, and again on what was built, since a build can append
a text version to data/text/, and a source can move while it runs.  A draft a
stopped run left is taken up again; a name that is published is refused.

fetch brings a build under DIR as it lies in a checkout, var/ub.db and the
rest, each file held to the manifest's size and SHA-256 before it takes its
place by a rename; a file that is there and is the manifest's is not fetched
again, so the Bible's database and the vectors come only when they change.
The offline copy's chunks go in first and its manifest last, and nothing of
the tar is written but a regular file named manifest.json or c/<chunk>.  The
build's own manifest is left as var/build.json, last of all.  A host's script
is to call this; nothing here touches a host.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import io
import json
import pathlib
import re
import sqlite3
import subprocess
import sys
import tarfile

from build import config
from tools import ubsite_data
from tools.audio import packs, publish as releases

FORMAT = 1
PREFIX = "build-"
DATABASES = (("ub.db", "var/ub.db"), ("bible.db", "var/bible.db"), ("embed.db", "var/embed.db"))
OFFLINE = ("offline.tar", "var/offline/")
KEPT = "var/build.json"                 # a fetched build's own manifest, beside what it names
TARGETS = ("data", "embed", "check", "offline", "test")
RE_BUILT = re.compile(r"^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)$")
RE_CHUNK = re.compile(r"^c/[A-Za-z0-9._-]+$")

File = collections.namedtuple("File", "name to bytes sha256")


class Refusal(Exception):
    """Why a build is not published: one line to each reason."""

    def __init__(self, what: str, reasons: list[str]):
        super().__init__(what + ":\n  " + "\n  ".join(reasons))
        self.reasons = reasons


# -- what a build is ----------------------------------------------------------

def name_of(built_at: str) -> str:
    m = RE_BUILT.match(built_at)
    if m is None:
        raise ValueError(f"not a database's time: {built_at!r}")
    return f"{PREFIX}{''.join(m.groups()[:3])}T{''.join(m.groups()[3:])}"


def digest_of(path: pathlib.Path) -> tuple[int, str]:
    h, n = hashlib.sha256(), 0
    with open(path, "rb") as fh:
        while block := fh.read(1 << 20):
            h.update(block)
            n += len(block)
    return n, h.hexdigest()


def offline_tar(copy: pathlib.Path) -> bytes:
    """The offline copy as it goes: its chunks by name, then its manifest,
    the same bytes for the same copy."""
    names = sorted(f"c/{p.name}" for p in (copy / "c").iterdir()) + ["manifest.json"]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in names:
            data = (copy / name).read_bytes()
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime, info.type = len(data), 0o644, 0, tarfile.REGTYPE
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _ro(path: pathlib.Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def manifest(root: pathlib.Path, code: dict, recordings: dict) -> tuple[dict, bytes]:
    """What the build under `root` is, from its files alone, and its offline
    copy as a tar.  `code` is this repository's {repo, commit, date}, and
    `recordings` each reading's release."""
    var = root / "var"
    with _ro(var / "ub.db") as con:
        built_at, schema = con.execute("SELECT built_at, schema_version FROM build").fetchone()
        counts = {k: v for k, v in con.execute("SELECT key, value FROM stat ORDER BY key")}
        sources = {repo: {"commit": commit, "date": date, "url": url}
                   for repo, commit, date, url in con.execute(
                       "SELECT repo, commit_id, committed_at, commit_url FROM build_source ORDER BY repo")}
    with _ro(var / "embed.db") as con:
        meta = dict(con.execute("SELECT key, value FROM embed_meta WHERE key IN ('model', 'rev', 'dim', 'n', 'recipe')"))
    with _ro(var / "bible.db") as con:
        (bible,) = con.execute("SELECT value FROM bible_meta WHERE key = 'data'").fetchone()
    copy = json.loads((var / "offline" / "manifest.json").read_text(encoding="utf-8"))
    tar = offline_tar(var / "offline")
    files = [File(name, to, *digest_of(root / to)) for name, to in DATABASES]
    files.append(File(*OFFLINE, len(tar), hashlib.sha256(tar).hexdigest()))
    return {
        "format": FORMAT,
        "build": name_of(built_at),
        "built_at": built_at,
        "code": code,
        "schema": schema,
        "text_version": int(counts["text_version"]),
        "sources": sources,
        "counts": {k: int(v) if str(v).lstrip("-").isdigit() else v for k, v in counts.items()},
        "embed": {"model": meta["model"], "rev": meta["rev"], "dim": int(meta["dim"]),
                  "units": int(meta["n"]), "recipe": int(meta["recipe"])},
        "bible": {"data": bible},
        "offline": {"build": copy["build"], "format": copy["format"]},
        "recordings": recordings,
        "python": (root / ".python-version").read_text(encoding="utf-8").strip(),
        "files": [f._asdict() for f in files],
    }, tar


def dumps(m: dict) -> bytes:
    return (json.dumps(m, indent=1, ensure_ascii=False) + "\n").encode("utf-8")


# -- what stands in the way of publishing one ---------------------------------

def git(at: pathlib.Path, *args: str) -> str | None:
    """A git command's output, or None where it fails.  Read-only, and with
    no lock taken: `at` may be a source, a master."""
    return config._git(at, *args)


def tree(root: pathlib.Path) -> tuple[list[str], list[str]]:
    """(what is not the commit's, what is let be) in this repository's tree.
    A tracked file that differs, and an untracked one in a directory the
    tree has files in, where a build could read it; an untracked file
    elsewhere, a draft at the top, is named and let be."""
    # As git writes it: the first two characters of a line are its state, and
    # a space may be the first of them, which git() would take off the first line.
    out = subprocess.run([*config.GIT, "-C", str(root), "status", "--porcelain"], capture_output=True, text=True)
    if out.returncode != 0:
        return ["git status failed here"], []
    status = out.stdout
    tops = {f.split("/", 1)[0] for f in (git(root, "ls-files") or "").split("\n") if "/" in f}
    wrong, let = [], []
    for line in status.split("\n"):
        if not line.strip():
            continue
        state, path = line[:2], line[3:]
        if state != "??":
            wrong.append(f"{path}: not as committed ({state.strip()})")
        elif path.split("/", 1)[0] in tops and "/" in path:
            wrong.append(f"{path}: not tracked, in a directory a build reads")
        else:
            let.append(path)
    return wrong, let


def ours(root: pathlib.Path) -> list[str]:
    """Why this repository's tree is not a commit on origin's main."""
    wrong, _let = tree(root)
    subprocess.run([*config.GIT, "-C", str(root), "fetch", "-q", "origin"], capture_output=True, timeout=120)
    if subprocess.run([*config.GIT, "-C", str(root), "merge-base", "--is-ancestor", "HEAD", "origin/main"],
                      capture_output=True).returncode != 0:
        wrong.append("HEAD is not on origin/main: push it first")
    passages = root / "data" / "passages.tsv"
    if passages.exists() and "NOT YET RULED" in passages.read_text(encoding="utf-8"):
        wrong.append("data/passages.tsv holds passages not yet ruled")
    return wrong


def on_remote(repo: pathlib.Path, commit: str) -> bool:
    """Whether a commit is on a remote of its repository, as far as this
    machine's last fetch or push there knows.  Nothing is fetched: a source
    is never written, its .git no more than its files."""
    return bool(git(repo, "branch", "-r", "--contains", commit))


def zipped(path: pathlib.Path) -> list[str]:
    """Why a source that is one file, the Foundation's zip, is not one its
    repository has committed and pushed."""
    at, name = path.parent, path.name
    if git(at, "ls-files", "--error-unmatch", "--", name) is None:
        return [f"{path} is not tracked by its repository"]
    if git(at, "status", "--porcelain", "--", name):
        return [f"{path} is not as its repository has it committed"]
    commit = git(at, "log", "-1", "--format=%H", "--", name)
    if not commit or not on_remote(at, commit):
        return [f"{path} is in a commit that is not pushed"]
    return []


def sources(repos: dict, recorded: dict | None = None) -> list[str]:
    """Why a build of these sources could not be made again from their
    remotes.  `recorded`, where a database has been built: the commit it
    read of each, which is what must be there."""
    wrong = []
    for key, r in repos.items():
        if r.get("zip"):
            wrong += [f"{key}: {w}" for w in zipped(r["path"])]
            continue
        commit = (recorded or {}).get(key, r["commit"])
        if r["dirty"]:
            wrong.append(f"{key}: read from files that are not committed, in {r['path']}")
        if not commit or not on_remote(r["path"], commit):
            wrong.append(f"{key}: its commit {(commit or '?')[:8]} is not on a remote of {r['path']}: push it"
                         " (or fetch there, if it was pushed from elsewhere)")
    return wrong


def recorded(db: pathlib.Path) -> tuple[dict, list[str]]:
    """({source: the commit the database read}, the sources it read dirty)."""
    with _ro(db) as con:
        rows = con.execute("SELECT repo, commit_id, dirty FROM build_source").fetchall()
    return {repo: commit for repo, commit, _d in rows}, sorted(repo for repo, _c, dirty in rows if dirty)


def code_of(root: pathlib.Path) -> dict:
    url = (git(root, "remote", "get-url", "origin") or "").strip()
    m = re.fullmatch(r"(?:git@|ssh://git@|https://)github\.com[:/](.+?)(?:\.git)?", url)
    return {"repo": f"https://github.com/{m[1]}" if m else url,
            "commit": (git(root, "rev-parse", "HEAD") or "").strip(),
            "date": (git(root, "log", "-1", "--format=%cd", "--date=short", "HEAD") or "").strip()}


# -- the way there ------------------------------------------------------------

def send(store, m: dict, tar: bytes, root: pathlib.Path, log=print) -> dict:
    """A build to its release: the draft, where there is none; each file it
    has not; the draft held to the manifest; published as the latest, in a
    repository that locks what it publishes."""
    name, body = m["build"], dumps(m)
    release = store.release(name)
    if release is not None and not release["draft"]:
        raise Refusal(f"{name} is not published again", ["a build of that name is published already"])
    if not store.immutable():
        raise Refusal(f"{name} is not published", [f"{store.repo} does not lock what it publishes:"
                                                   " turn Release immutability on first"])
    if release is None:
        release = store.draft(name, f"Build {m['built_at']}", notes(m), "main")
    wanted = [File(**f) for f in m["files"]]
    wanted.append(File("manifest.json", None, len(body), hashlib.sha256(body).hexdigest()))

    def make(f) -> bytes:
        if f.name == "manifest.json":
            return body
        return tar if f.name == OFFLINE[0] else (root / f.to).read_bytes()
    releases.upload(store, release, wanted, make, log=log)
    wrong = releases.verify(store, release, wanted)
    if wrong:
        raise Refusal(f"{name} is not published", wrong)
    got = store.publish(release, latest=True)
    if got.get("draft") is not False or got.get("immutable") is not True:
        raise Refusal(f"{name} was sent, and GitHub does not say it is published and locked",
                      [f"draft {got.get('draft')}, immutable {got.get('immutable')}"])
    return got


def notes(m: dict) -> str:
    said = ", ".join(f"{k} {v['commit'][:8]}" for k, v in m["sources"].items())
    return (f"ubsite at {m['code']['commit'][:8]}, built {m['built_at']}: schema {m['schema']}, text version"
            f" {m['text_version']}, {m['counts'].get('paragraphs', 0):,} paragraphs. Read from {said}.\n\n"
            "`manifest.json` says the rest, and each file's size and SHA-256."
            " `python -m tools.builds fetch` in ubsite fetches a build and holds each file to it.\n")


def publish(root: pathlib.Path, store=None, run=subprocess.run, log=print) -> dict:
    """The one command: ask, build afresh, ask again, send."""
    store = store or ubsite_data.store()
    if not store.immutable():
        raise Refusal("nothing is built", [f"{store.repo} does not lock what it publishes:"
                                           " turn Release immutability on first"])
    wrong = ours(root)
    if wrong:
        raise Refusal("this tree is not a commit on origin's main", wrong)
    wrong = sources(config.load())
    if wrong:
        raise Refusal("a build of these sources could not be made again from GitHub", wrong)
    commit = code_of(root)["commit"]
    for target in TARGETS:
        log(f"==> make {target}", flush=True)
        if run(["make", target], cwd=root).returncode != 0:
            raise Refusal("the build did not pass", [f"make {target} failed"])
    wrong = ours(root)
    if code_of(root)["commit"] != commit:
        wrong.append("HEAD moved while the build ran")
    read, dirty = recorded(root / "var" / "ub.db")
    wrong += [f"{key}: the database was read from files that are not committed" for key in dirty]
    wrong += sources(config.load(), read)
    if wrong:
        raise Refusal("the build is made, and is not published: commit what it changed, or push, and publish again", wrong)
    log("==> the manifest", flush=True)
    m, tar = manifest(root, code_of(root), {k: s["release"] for k, s in config.audio().items() if s.get("release")})
    log(f"==> {m['build']} to {store.repo}", flush=True)
    send(store, m, tar, root, log=log)
    return m


# -- and back -----------------------------------------------------------------

def builds(store) -> list[dict]:
    """The builds of the store, the newest first: published ones, and a draft a run left."""
    return sorted((r for r in store.releases() if r["tag_name"].startswith(PREFIX)),
                  key=lambda r: r["tag_name"], reverse=True)


def _put(at: pathlib.Path, data: bytes) -> None:
    at.parent.mkdir(parents=True, exist_ok=True)
    part = at.with_name(at.name + ".part")
    part.write_bytes(data)
    part.replace(at)


def _unpack(tar: bytes, into: pathlib.Path) -> int:
    """The offline copy's files from its tar, the chunks first and the
    manifest last.  A chunk is named by what it holds, so one that is there
    is left; nothing is written but a regular file of a name a copy has."""
    with tarfile.open(fileobj=io.BytesIO(tar), mode="r:") as t:
        infos = t.getmembers()
        for i in infos:
            if not i.isreg() or not (i.name == "manifest.json" or RE_CHUNK.match(i.name)):
                raise packs.Wrong("build-offline", i.name, "not a file of an offline copy")
        if [i.name for i in infos].count("manifest.json") != 1:
            raise packs.Wrong("build-offline", "manifest.json", "the copy's manifest is not there once")
        n = 0
        for i in sorted(infos, key=lambda i: i.name == "manifest.json"):
            at = into / i.name
            if i.name != "manifest.json" and at.is_file() and at.stat().st_size == i.size:
                continue
            _put(at, t.extractfile(i).read())
            n += 1
    return n


def fetch(store, release: dict, into: pathlib.Path, log=print) -> dict:
    """A build's files under `into`, as they lie in a checkout, each held to
    the manifest; its manifest returned, and left as var/build.json."""
    on = {a["name"]: a for a in store.assets(release)}
    if "manifest.json" not in on:
        raise packs.Wrong("build-manifest", release["tag_name"], "the release has no manifest.json")
    body = store.fetch(on["manifest.json"])
    m = json.loads(body)
    if m.get("format") != FORMAT or m.get("build") != release["tag_name"]:
        raise packs.Wrong("build-manifest", release["tag_name"], f"its manifest is of format {m.get('format')},"
                          f" build {m.get('build')}")
    for f in (File(**f) for f in m["files"]):
        at = into / f.to
        if f.name == OFFLINE[0]:
            there = at / "manifest.json"
            if there.is_file() and json.loads(there.read_text(encoding="utf-8")).get("build") == m["offline"]["build"]:
                log(f"  {f.name}: the copy there is this build's", flush=True)
                continue
        elif at.is_file() and digest_of(at) == (f.bytes, f.sha256):
            log(f"  {f.name}: there already", flush=True)
            continue
        if f.name not in on:
            raise packs.Wrong("build-file", f.name, "named by the manifest and not on the release")
        data = store.fetch(on[f.name])
        if len(data) != f.bytes or hashlib.sha256(data).hexdigest() != f.sha256:
            raise packs.Wrong("build-file", f.name, "not the manifest's size and SHA-256")
        if f.name == OFFLINE[0]:
            log(f"  {f.name}: {_unpack(data, at)} files written", flush=True)
        else:
            _put(at, data)
            log(f"  {f.name}: {f.bytes:,} bytes", flush=True)
    _put(into / KEPT, body)
    return m


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("publish", help="build afresh, and publish the build as a release")
    sub.add_parser("manifest", help="what lies in var/, as its manifest would say it")
    sub.add_parser("list", help="the builds published")
    f = sub.add_parser("fetch", help="a build's files under a directory, each held to its manifest")
    f.add_argument("name", nargs="?", help="the build (the latest)")
    f.add_argument("--into", required=True, type=pathlib.Path)
    args = ap.parse_args(argv)
    root = config.ROOT
    try:
        if args.cmd == "publish":
            m = publish(root)
            print(f"published: {m['build']}, ubsite at {m['code']['commit'][:8]}")
        elif args.cmd == "manifest":
            m, _tar = manifest(root, code_of(root), {k: s["release"] for k, s in config.audio().items() if s.get("release")})
            sys.stdout.write(dumps(m).decode("utf-8"))
        elif args.cmd == "list":
            for r in builds(ubsite_data.store()):
                print(f"{r['tag_name']}  {'a draft' if r['draft'] else r.get('published_at')}")
        else:
            store = ubsite_data.store()
            release = store.release(args.name) if args.name else store.latest()
            if release is None or not release["tag_name"].startswith(PREFIX):
                raise SystemExit(f"builds: no build {args.name or '(the latest)'} in {store.repo}")
            print(f"{release['tag_name']} of {store.repo}, into {args.into}", flush=True)
            m = fetch(store, release, args.into)
            print(f"fetched: {m['build']}, ubsite at {m['code']['commit'][:8]}, schema {m['schema']}")
    except Refusal as e:
        print(f"\nREFUSED: {e}", file=sys.stderr)
        return 1
    except packs.Wrong as e:
        print(f"\nFAILED: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
