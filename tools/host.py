"""A host installs a build for itself.

    python -m tools.host check             is this a host as the root steps make one, and does its token read the store
    python -m tools.host status            what is live, what is kept to switch back to, the latest build published
    python -m tools.host install [NAME]    the latest with no name; nothing to do where it is live already
    python -m tools.host back              put back what was live before the last switch

Run on a host, as the user who deploys there, from any checkout of this
repository: the live tree's, or a clone on a host that has no tree yet.  It
does there what deploy/deploy.sh does to a host from the maintainer's
machine, and takes nothing from any machine but GitHub: a build is a release
of the Fellowship's private repository (tools/builds.py), read with a token
that can read that repository and nothing else, kept in the deploying user's
home and never under the base, all of which the service sees; and the code
is the public repository's, at the commit the build's manifest names (GitHub
issue 19; Tigran, 2026-12-17).

Beside the live tree, app/, which stays where the unit runs it, the base
holds: builds/<name>/, a build laid out as a checkout, its code, its files
under var/ and a venv of its own; before/, what was live before the last
switch; repo.git, a bare clone of the public repository; host.lock.

install, in this order, stops at the first thing that is not right:

  ready     the host is what the root steps make it (deploy/README.md), asked
            without root, and the token is the deploying user's alone;
  which     the release named, or the latest, and its manifest;
  staged    the code by git, at the manifest's commit, which must be on main;
            the files by tools/builds.py, each held to the manifest, one the
            live tree has already linked in and not fetched; a venv by uv;
  prepared  by the staged build's own copy of this script: it is started on
            a spare port and its /healthz held to the manifest; the host's
            recordings are held to the new database by name and size, one
            that is missing fetched from its release, never one written
            over; the model, where the host answers Search by meaning;
  snapshot  what is live, to before/: only now, so that a build refused
            above leaves the snapshot before as it was;
  switched  by the staged build's own copy again, all of it on this disk and
            so in seconds (STEPS, below): nothing is live half-made for
            longer than deploy.sh leaves it so;
  answered  /healthz, for three minutes, held to the manifest, and Search by
            meaning asked a question where the host answers it.

Nothing live is touched before `snapshot`.  Where the switch fails, the copy
that started the install, the one the host was already running, puts the
snapshot back, restarts and holds /healthz to what was live: so a build
brings what it knows of itself, its lists and its requirements, and the way
back does not rest on it.  The exit says which: 0, installed, or nothing to
do; 1, refused or failed, and the site is as it was; 2, the site could not
be put back, and a person must look.  A build whose switch failed here is
not tried again by a run that names none, which is the timer's.

Every write here is under the base, through the few functions under "what
writes", each of which holds its target to it; a recording is added under
its reading's directory by tools/audio/fetch.py, at a place this module
gives.  A base whose app/ is a git working tree is refused, so that this
cannot be pointed at a checkout that is worked in.  tests/test_host.py
holds all three by reading this file.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import fcntl
import grp
import hashlib
import io
import json
import os
import pathlib
import pwd
import shutil
import socket
import sqlite3
import subprocess
import sys
import tarfile
import time
import tomllib
import urllib.error
import urllib.request

from build import config
from tools import builds, ubsite_data
from tools.audio import fetch as recordings
from tools.audio import packs

FORMAT = 1                      # of before/: what a snapshot holds, and where
CODE = "https://github.com/The-Urantia-Book-Fellowship/ubsite"
KEEP = ("var", ".venv")         # of a tree, what is no build's code: never mirrored, never removed by a mirror
MODEL = "var/embed/bge-m3"      # a host that has it answers Search by meaning
NEEDS = 6 * 2 ** 30             # which needs this much memory of the unit (deploy/ubsite.service MemoryMax)
ROOM = 3 * 2 ** 30              # free under the base before a build is staged
QUESTION = "Who is the Universal Father?"
PAGES = ("/", "/1", "/1:1")     # asked of the staged build beside /healthz
MARK = "var/staged.json"        # a staged build's, written last
FAILED = "var/failed.json"      # a staged build's whose switch failed here: not tried again unless it is named
SNAP = "var/snapshot.json"      # a snapshot's, written last
CHILD = "UBSITE_HOST_INSTALL"   # set for the staged build's copy, which is never run by hand
# The switch, in its order: as deploy.sh's, the offline copy's chunks before
# the manifest that names them, the databases after, the code last and the
# restart a moment after it.
STEPS = ("backup", "chunks", "venv", "copy", "databases", "code", "kept", "restart", "answer", "prune")


class Refused(Exception):
    """Why nothing was done, or why it was undone."""


# -- the host -----------------------------------------------------------------

@dataclasses.dataclass
class Host:
    """Where a host keeps the site and how it is run there.  The defaults are
    the unit's and deploy.sh's (tests/test_deploy.py holds the three
    together); a host laid out otherwise, and a rehearsal, give a file."""
    base: pathlib.Path = pathlib.Path("/home/ubsite/srv")
    user: str = "ubsite"                    # whom the service runs as, and who owns var/state
    unit: str = "ubsite"                    # "" where there is no unit to ask: a rehearsal
    port: int = 8130
    token: pathlib.Path = pathlib.Path("~/.config/ubsite/token")
    code: str = CODE                        # the public repository, where a build's code is fetched from
    api: str = ubsite_data.API
    restart: tuple | None = None            # the command that restarts the service
    runas: tuple | None = None              # what goes before a command run as the service's user
    uv: str = ""                            # found where this is empty
    wait: int = 180                         # seconds for /healthz, the model's loading among them
    file: pathlib.Path | None = None        # the file these were read from, given on to the staged copy

    @property
    def app(self) -> pathlib.Path:
        return self.base / "app"

    @property
    def builds(self) -> pathlib.Path:
        return self.base / "builds"

    @property
    def before(self) -> pathlib.Path:
        return self.base / "before"

    @property
    def repo(self) -> pathlib.Path:
        return self.base / "repo.git"

    @property
    def restarts(self) -> tuple:
        return tuple(self.restart) if self.restart is not None else ("sudo", "-n", "systemctl", "restart", self.unit)

    @property
    def serves(self) -> tuple:
        return tuple(self.runas) if self.runas is not None else ("sudo", "-n", "-u", self.user)


def load(file: pathlib.Path | None) -> Host:
    raw = {}
    if file is not None:
        with open(file, "rb") as fh:
            raw = tomllib.load(fh)
        known = {f.name for f in dataclasses.fields(Host)} - {"file"}
        if set(raw) - known:
            raise Refused(f"{file}: it names {sorted(set(raw) - known)}, and a host has {sorted(known)}")
    for key in ("base", "token"):
        if key in raw:
            raw[key] = pathlib.Path(raw[key])
    for key in ("restart", "runas"):
        if key in raw:
            raw[key] = tuple(raw[key])
    h = Host(**raw, file=file.resolve() if file is not None else None)
    h.token = h.token.expanduser()
    if not h.base.is_absolute():
        raise Refused(f"the base {h.base} is not an absolute path")
    return h


def run(argv, cwd=None, env=None, quiet: bool = True) -> subprocess.CompletedProcess:
    """One command, its output kept where `quiet`.  Everything this module
    asks of git, uv, systemd and sudo goes by here, for the tests' sake."""
    return subprocess.run([str(a) for a in argv], cwd=cwd, env=env, text=True,
                          capture_output=quiet, check=False)


# -- what writes --------------------------------------------------------------

def _under(h: Host, at: pathlib.Path) -> pathlib.Path:
    """`at`, once it is known to lie under the base, by where its directory
    really is: a link that leads out of the base is found here."""
    base = h.base.resolve()
    there = at.parent.resolve() / at.name
    if base != there and base not in there.parents:
        raise Refused(f"{at} is not under {h.base}: this script writes nowhere else")
    return at


def _mkdir(h: Host, at: pathlib.Path) -> None:
    _under(h, at).mkdir(parents=True, exist_ok=True)


def _write(h: Host, at: pathlib.Path, data: bytes) -> None:
    """By a name beside it and a rename, so that it is whole or not there."""
    _mkdir(h, at.parent)
    part = _under(h, at.with_name(at.name + ".part"))
    part.write_bytes(data)
    os.replace(part, at)


def _link(h: Host, src: pathlib.Path, at: pathlib.Path) -> None:
    """`at` becomes the file `src` is, by a hard link under a name beside it
    and a rename: nothing is copied, and what was at `at` goes on being
    whatever else names it, a snapshot or a process that has it open."""
    _mkdir(h, at.parent)
    if at.is_file() and os.path.samefile(src, at):
        return                                  # the same file already: a rename of one of its names onto another does nothing
    part = _under(h, at.with_name(at.name + ".part"))
    if os.path.lexists(part):
        os.unlink(part)
    try:
        os.link(src, part)
    except OSError:                             # another filesystem
        shutil.copy2(src, part)
    os.replace(part, at)


def _copy(h: Host, src: pathlib.Path, at: pathlib.Path) -> None:
    _mkdir(h, at.parent)
    part = _under(h, at.with_name(at.name + ".part"))
    if os.path.lexists(part):
        os.unlink(part)
    if src.is_symlink():
        os.symlink(os.readlink(src), part)
    else:
        shutil.copy2(src, part)
    os.replace(part, at)


def _remove(h: Host, at: pathlib.Path) -> None:
    _under(h, at)
    if at.is_dir() and not at.is_symlink():
        shutil.rmtree(at)
    elif os.path.lexists(at):
        os.unlink(at)


def _rename(h: Host, src: pathlib.Path, at: pathlib.Path) -> None:
    os.rename(_under(h, src), _under(h, at))


def _log(h: Host, at: pathlib.Path):
    """A file to write a process's output to."""
    _mkdir(h, at.parent)
    return open(_under(h, at), "wb")


def _lockfile(h: Host) -> int:
    _mkdir(h, h.base)
    return os.open(_under(h, h.base / "host.lock"), os.O_RDWR | os.O_CREAT, 0o644)


def _extract(h: Host, tar: bytes, into: pathlib.Path) -> None:
    """A tree as git archives it, under `into`: tarfile's own filter refuses
    a member that would lie outside it, a link that leads out, a device."""
    _mkdir(h, into)
    with tarfile.open(fileobj=io.BytesIO(tar), mode="r:") as t:
        t.extractall(_under(h, into), filter="data")


# -- a tree into another -------------------------------------------------------

def _files(root: pathlib.Path, keep=KEEP) -> dict[str, pathlib.Path]:
    """Every file and link of a tree's code by its path in it: nothing of
    `keep` at its top, and no __pycache__ anywhere."""
    out = {}
    for d, dirs, names in os.walk(root):
        rel = pathlib.Path(d).relative_to(root)
        dirs[:] = sorted(x for x in dirs if x != "__pycache__" and not (rel == pathlib.Path(".") and x in keep))
        for x in list(dirs):
            if (pathlib.Path(d) / x).is_symlink():
                dirs.remove(x)
                names.append(x)
        for n in sorted(names):
            if rel == pathlib.Path(".") and n in keep:
                continue
            out[(rel / n).as_posix()] = pathlib.Path(d) / n
    return out


def _same(a: pathlib.Path, b: pathlib.Path) -> bool:
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and os.readlink(a) == os.readlink(b)
    if not b.is_file() or a.stat().st_size != b.stat().st_size or (a.stat().st_mode ^ b.stat().st_mode) & 0o777:
        return False
    return a.read_bytes() == b.read_bytes()


def mirror(h: Host, src: pathlib.Path, dst: pathlib.Path) -> tuple[int, int]:
    """The code of `src` into `dst`, by what each file holds and never by
    its time: (files written, files removed).  What `dst` has more is
    removed, but for what KEEP names at its top, which no build's code is: a
    host's own var/, where the service writes, and its venv."""
    want, have = _files(src), _files(dst) if dst.is_dir() else {}
    written = removed = 0
    for rel, at in want.items():
        to = dst / rel
        if to.is_dir() and not to.is_symlink():         # a directory where a file is now
            _remove(h, to)
        if not (os.path.lexists(to) and _same(at, to)):
            _copy(h, at, to)
            written += 1
    for rel in sorted(set(have) - set(want)):
        _remove(h, dst / rel)
        removed += 1
    for d, dirs, names in os.walk(dst, topdown=False):  # the directories that emptied
        p = pathlib.Path(d)
        rel = p.relative_to(dst)
        if rel == pathlib.Path(".") or rel.parts[0] in KEEP or "__pycache__" in rel.parts:
            continue
        if not dirs and not names and not any(p.iterdir()):
            _remove(h, p)
    return written, removed


def closed(tree: pathlib.Path, but: tuple = ()) -> list[str]:
    """What the service cannot read under `tree`, which it reads as another
    user and so by what a file allows everyone (trap 80): the first few."""
    out = []
    for d, dirs, names in os.walk(tree):
        p = pathlib.Path(d)
        dirs[:] = [x for x in dirs if (p / x) not in but and not (p / x).is_symlink()]
        if not p.stat().st_mode & 0o005 == 0o005:
            out.append(str(p))
        for n in names:
            f = p / n
            if not f.is_symlink() and not f.stat().st_mode & 0o004:
                out.append(str(f))
        if len(out) >= 5:
            break
    return out[:5]


# -- what is here --------------------------------------------------------------

def _ro(path: pathlib.Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def digest(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def built(tree: pathlib.Path) -> dict | None:
    """{built_at, schema} of a tree's database, {build} too where its
    var/build.json is of that database; None where it has none."""
    db = tree / "var" / "ub.db"
    if not db.is_file():
        return None
    con = _ro(db)
    try:
        at, schema = con.execute("SELECT built_at, schema_version FROM build").fetchone()
    finally:
        con.close()
    out = {"built_at": at, "schema": schema}
    kept = tree / builds.KEPT
    if kept.is_file():
        m = json.loads(kept.read_text(encoding="utf-8"))
        if m.get("built_at") == at:
            out["build"] = m["build"]
    return out


def chunks(manifest: pathlib.Path) -> set[str]:
    """The names of the chunks an offline copy's manifest names, its
    translations' and the Bible's among them; none where it is not there."""
    if not manifest.is_file():
        return set()
    m = json.loads(manifest.read_text(encoding="utf-8"))
    every = m.get("chunks", []) + [c for t in m.get("translations", []) + m.get("bible", []) for c in t["chunks"]]
    return {c["file"][2:] for c in every}


def token(h: Host) -> str:
    """The token, from its file: the deploying user's alone, and outside the
    base, which the service sees whole.  Never gh's, never the environment's:
    a host reads the store with what can read it and do nothing else."""
    at = h.token
    if not at.is_file():
        raise Refused(f"no token at {at}: a fine-grained token that reads the store and nothing else (deploy/README.md)")
    base, there = h.base.resolve(), at.resolve()
    if base == there or base in there.parents:
        raise Refused(f"the token {at} lies under {h.base}, all of which the service sees: keep it in the deploying user's home")
    st = at.stat()
    if st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise Refused(f"the token {at} is not the deploying user's alone: chmod 600 {at}")
    body = at.read_text(encoding="utf-8").strip()
    if not body or any(c.isspace() for c in body):
        raise Refused(f"the token {at} is empty, or more than a token")
    return body


def store(h: Host):
    return ubsite_data.Store(config.store()["repo"], token(h), api=h.api, log=lambda *a, **k: None)


def ready(h: Host) -> list[str]:
    """What stands between this machine and a host as the root steps make
    one (deploy/README.md, blocks A and B), asked without root; nothing
    where it is one.  deploy.sh's ready(), on the host itself."""
    wrong = []
    if (h.app / ".git").exists():
        return [f"{h.app} is a git working tree, and no host's live tree is: this is not a host"]
    if not (h.base.is_dir() and os.access(h.base, os.W_OK)):
        wrong.append(f"{h.base} is not there, or not the deploying user's to write in (block A)")
    for tool in ("git",):
        if shutil.which(tool) is None:
            wrong.append(f"there is no {tool} here")
    if not uv(h):
        wrong.append("there is no uv here (deploy/README.md, block A)")
    try:
        token(h)
    except Refused as e:
        wrong.append(str(e))
    if not h.unit:
        return wrong
    try:
        pwd.getpwnam(h.user)
    except KeyError:
        return wrong + [f"there is no user {h.user!r}, which the service runs as (block A)"]
    mine = {grp.getgrgid(g).gr_name for g in os.getgroups()}
    if h.user not in mine:
        wrong.append(f"the deploying user is not in the group {h.user!r}, and could not read what the service writes"
                     " (block A; a login from before it was joined does not have it)")
    state = h.app / "var" / "state"
    if not state.is_dir() or pwd.getpwuid(state.stat().st_uid).pw_name != h.user:
        wrong.append(f"{state} is not there, or not {h.user}'s: the service has nowhere to write (block B)")
    if run([*h.serves, "true"]).returncode != 0:
        wrong.append(f"the deploying user may not run a command as {h.user!r} without a password"
                     " (block B, the sudoers drop-in)")
    if h.restarts[:2] == ("sudo", "-n") and run(["sudo", "-n", "-l", *h.restarts[2:]]).returncode != 0:
        wrong.append("the deploying user may not restart the unit without a password (block B, the sudoers drop-in)")
    show = lambda what: run(["systemctl", "show", h.unit, "-p", what, "--value"]).stdout.strip()  # noqa: E731
    if (show("User"), show("WorkingDirectory")) != (h.user, str(h.app)):
        wrong.append(f"the unit runs as {show('User')!r} in {show('WorkingDirectory')!r}, not as {h.user!r} in {h.app}:"
                     " a restart would bring up another tree (block B)")
    root = show("RootDirectory")
    if root and not pathlib.Path(root).is_dir():
        wrong.append(f"the unit runs the service in {root}, which is not there: restarted, it would not start (block A)")
    return wrong


def uv(h: Host) -> str | None:
    for at in (h.uv, shutil.which("uv"), str(pathlib.Path.home() / ".local/bin/uv")):
        if at and os.access(at, os.X_OK):
            return at
    return None


@contextlib.contextmanager
def locked(h: Host):
    """One run at a time on a host: the timer's and a person's never meet."""
    fd = _lockfile(h)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Refused(f"another run holds {h.base / 'host.lock'}: one at a time") from None
        yield
    finally:
        os.close(fd)


# -- which build, and its files beside the live tree -----------------------------

def which(st, name: str | None) -> tuple[dict, dict]:
    """The release named, or the one published as the latest, and its
    manifest, which must be of a format this script knows."""
    release = st.release(name) if name else st.latest()
    if release is None:
        raise Refused(f"{st.repo} has no build {name!r}" if name else f"{st.repo} has published no build")
    if release.get("draft") or not release["tag_name"].startswith(builds.PREFIX):
        raise Refused(f"{release['tag_name']} is not a published build")
    on = {a["name"]: a for a in st.assets(release)}
    if "manifest.json" not in on:
        raise Refused(f"{release['tag_name']} has no manifest.json")
    m = json.loads(st.fetch(on["manifest.json"]))
    if m.get("format") != builds.FORMAT or m.get("build") != release["tag_name"]:
        raise Refused(f"the manifest of {release['tag_name']} is of format {m.get('format')}, build {m.get('build')}:"
                      f" this script knows format {builds.FORMAT}")
    return release, m


def code(h: Host, commit: str, into: pathlib.Path) -> None:
    """The public repository's tree at `commit` under `into`, which must
    not be there: fetched into the bare clone the host keeps, and archived
    from it, so that it is that commit's files and nothing else.  The commit
    must be on main: what a build was published from is (tools/builds.py)."""
    if len(commit) != 40 or set(commit) - set("0123456789abcdef"):
        raise Refused(f"the manifest's commit {commit!r} is not one")
    git = ["git", "--git-dir", h.repo]
    if not (h.repo / "HEAD").is_file():
        _mkdir(h, h.repo.parent)
        if run(["git", "init", "-q", "--bare", _under(h, h.repo)]).returncode != 0:
            raise Refused(f"git could not make {h.repo}")
    if run([*git, "remote", "get-url", "origin"]).stdout.strip() != h.code:
        run([*git, "remote", "remove", "origin"])
        run([*git, "remote", "add", "origin", h.code])
    got = run([*git, "fetch", "-q", "origin", "+refs/heads/main:refs/heads/main"])
    if got.returncode != 0:
        raise Refused(f"git could not fetch {h.code}: {got.stderr.strip()[-300:]}")
    if run([*git, "merge-base", "--is-ancestor", commit, "refs/heads/main"]).returncode != 0:
        raise Refused(f"the commit {commit[:8]} the manifest names is not on main of {h.code}")
    tar = subprocess.run([str(a) for a in (*git, "archive", "--format=tar", commit)], capture_output=True, check=False)
    if tar.returncode != 0:
        raise Refused(f"git could not archive {commit[:8]}: {tar.stderr.decode(errors='replace').strip()[-300:]}")
    _extract(h, tar.stdout, into)


def bound(py: pathlib.Path, pin: str) -> bool:
    """Whether a venv's interpreter is the one `.python-version` pins.  uv
    links a venv's python to the directory of the version it was made for:
    for a pin of a patch, that patch's own, cpython-3.12.16-...; for a pin of
    a minor version alone, as every build's was before 2026-12-18,
    cpython-3.12-..., a link uv moves to whichever patch it installed last
    (trap 107).  So the version the link's directory is named for is held
    to the pin: the pin itself, or, for a pin of a minor version, any of its
    patches.  A venv made for another version, or whose Python is gone, is
    not the pin's."""
    try:
        target = pathlib.Path(os.readlink(py))
    except OSError:
        return False
    names = [p.split("-")[1] for p in target.parts if p.startswith("cpython-") and p.count("-") >= 2]
    real = os.path.realpath(py)
    return (any(v == pin or v.startswith(pin + ".") for v in names)
            and os.path.isfile(real) and os.access(real, os.X_OK))


def venv(h: Host, tree: pathlib.Path, requirements: pathlib.Path, offline: bool = False, log=print) -> None:
    """The tree's venv, of the Python the requirements' `.python-version`
    pins, synced to `requirements` and compiled, as deploy.sh makes one:
    uv's Python and uv's cache under the base, on the venv's own disk and
    where the service can follow the venv's link to its interpreter, which
    no home is (trap 80).  Made anew where it is of another Python: a build
    that moves the pin, or `back` past one, whose Python is still here,
    nothing uninstalling one.  Compiled, because the service cannot write
    into its tree, and would otherwise compile every module it imports at
    every start (Tigran, 2026-12-18)."""
    at = uv(h)
    if at is None:
        raise Refused("there is no uv here")
    env = {**os.environ, "UV_PYTHON_INSTALL_DIR": str(h.base / "python"), "UV_CACHE_DIR": str(h.base / "cache")}
    py = tree / ".venv" / "bin" / "python"
    version = (requirements.parent / ".python-version").read_text(encoding="utf-8").strip()
    _under(h, tree / ".venv")
    if not bound(py, version):
        if os.path.lexists(tree / ".venv"):
            log(f"    the venv in {tree} is not of Python {version}: made anew", flush=True)
            _remove(h, tree / ".venv")
        for argv in ([at, "python", "install", "-q", "--no-bin", version],
                     [at, "venv", "-q", "--managed-python", "--python", version, tree / ".venv"]):
            got = run(argv, cwd=tree, env=env)
            if got.returncode != 0:
                raise Refused(f"uv could not make the venv of {tree}: {got.stderr.strip()[-400:]}")
    sync = [at, "pip", "sync", "-q", "--compile-bytecode", "--python", py, requirements]
    got = run([*sync, "--offline"], cwd=tree, env=env) if offline else None
    if got is None or got.returncode != 0:      # not all of it in uv's cache: from the network
        got = run(sync, cwd=tree, env=env)
    if got.returncode != 0:
        raise Refused(f"uv could not sync the venv of {tree}: {got.stderr.strip()[-400:]}")
    real = pathlib.Path(os.path.realpath(py))
    if h.base.resolve() not in real.parents:
        raise Refused(f"the venv's interpreter is {real}, outside {h.base}, where the service cannot run it")


def stage(h: Host, st, release: dict, m: dict, log=print) -> pathlib.Path:
    """The build under builds/<name>/, as a checkout holds one: its code,
    its files under var/, a venv of its requirements.  Each part is left
    where it is whole, so a staging that stopped is taken up; the mark is
    written last, and says the staging is."""
    staged = h.builds / m["build"]
    commit = m["code"]["commit"]
    said = staged / "var" / "code.json"
    if not (said.is_file() and json.loads(said.read_text(encoding="utf-8")) == {"commit": commit}):
        log(f"==> the code at {commit[:8]}, from {h.code}", flush=True)
        part = h.builds / (m["build"] + ".part")
        _remove(h, part)
        _remove(h, staged)
        code(h, commit, part)
        _write(h, part / "var" / "code.json", json.dumps({"commit": commit}).encode())
        _rename(h, part, staged)
    if not (staged / "tools" / "host.py").is_file():
        raise Refused(f"{m['build']} was made before a build could install itself (its code has no tools/host.py):"
                      " publish one from a later commit")
    # What the host has already is not fetched again: the Bible's database
    # and the vectors move seldom, and an offline copy of the same text is
    # the same copy.
    log(f"==> the files of {m['build']}", flush=True)
    for f in m["files"]:
        to = staged / f["to"]
        if f["name"] == builds.OFFLINE[0]:
            for tree in (h.app, h.before):
                copy = tree / f["to"]
                if (not (to / "manifest.json").is_file() and (copy / "manifest.json").is_file()
                        and json.loads((copy / "manifest.json").read_text(encoding="utf-8")).get("build") == m["offline"]["build"]
                        and all((copy / "c" / n).is_file() for n in chunks(copy / "manifest.json"))):
                    for n in sorted(chunks(copy / "manifest.json")):
                        _link(h, copy / "c" / n, to / "c" / n)
                    _link(h, copy / "manifest.json", to / "manifest.json")
                    log(f"  {f['name']}: the copy in {tree.name}/ is this build's, linked", flush=True)
            continue
        for tree in (h.app, h.before):
            have = tree / f["to"]
            if not to.is_file() and have.is_file() and have.stat().st_size == f["bytes"] and digest(have) == f["sha256"]:
                _link(h, have, to)
                log(f"  {f['name']}: the one in {tree.name}/ is this build's, linked", flush=True)
    _under(h, staged / "var")
    got = builds.fetch(st, release, staged, log)
    if got != m:
        raise Refused(f"the manifest of {m['build']} changed while it was fetched")
    log("==> its venv", flush=True)
    venv(h, staged, staged / "requirements.txt", log=log)
    _write(h, staged / MARK, json.dumps({"build": m["build"], "commit": commit}).encode())
    return staged


# -- the way back ---------------------------------------------------------------

def snapshot(h: Host, log=print) -> bool:
    """What is live, to before/: the code, copied; the three databases, the
    offline copy's manifest and the chunks it names, by hard links, which
    cost nothing and stay whole whatever takes those names next.  The
    snapshot before goes only once this one is whole.  False where nothing
    is live."""
    now = built(h.app)
    if now is None:
        return False
    new = h.base / "before.new"
    _remove(h, new)
    mirror(h, h.app, new)
    for _name, to in builds.DATABASES:
        if (h.app / to).is_file():
            _link(h, h.app / to, new / to)
    copy = h.app / builds.OFFLINE[1]
    if (copy / "manifest.json").is_file():
        for n in sorted(chunks(copy / "manifest.json")):
            if (copy / "c" / n).is_file():
                _link(h, copy / "c" / n, new / builds.OFFLINE[1] / "c" / n)
        _link(h, copy / "manifest.json", new / builds.OFFLINE[1] / "manifest.json")
    if (h.app / builds.KEPT).is_file():
        _link(h, h.app / builds.KEPT, new / builds.KEPT)
    _write(h, new / SNAP, json.dumps({"format": FORMAT, **now, "taken": time.strftime("%Y-%m-%dT%H:%M:%S")}).encode())
    _remove(h, h.before)
    _rename(h, new, h.before)
    log(f"==> kept to switch back to: the build of {now['built_at']}", flush=True)
    return True


def kept(h: Host) -> dict | None:
    """What before/ holds, or None; a snapshot a stopped run left whole
    beside it is taken up first."""
    new = h.base / "before.new"
    if not h.before.exists() and (new / SNAP).is_file():
        _rename(h, new, h.before)
    at = h.before / SNAP
    if not at.is_file():
        return None
    said = json.loads(at.read_text(encoding="utf-8"))
    if said.get("format") != FORMAT:
        raise Refused(f"{h.before} is a snapshot of format {said.get('format')}: this script knows format {FORMAT}")
    return said


def restore(h: Host, log=print) -> dict:
    """The snapshot put back as the live tree, and the service restarted on
    it: the venv to its requirements, from uv's cache; the offline copy's
    chunks, then its manifest; the databases; the code.  What it is held to
    after is returned.  Nothing of this needs the network."""
    said = kept(h)
    if said is None:
        raise Refused(f"nothing is kept in {h.before} to switch back to")
    log(f"==> putting back the build of {said['built_at']}", flush=True)
    b = h.before
    # Always, and not only where the requirements differ from the live
    # tree's: a switch that stopped half way may have synced the venv to the
    # new ones and left the old file in the tree.  In step, it does nothing.
    if (h.app / ".venv").exists() and (b / "requirements.txt").is_file():
        venv(h, h.app, b / "requirements.txt", offline=True, log=log)
    copy = b / builds.OFFLINE[1]
    if (copy / "manifest.json").is_file():
        for n in sorted(chunks(copy / "manifest.json")):
            to = h.app / builds.OFFLINE[1] / "c" / n
            if not to.is_file() and (copy / "c" / n).is_file():
                _link(h, copy / "c" / n, to)
        _link(h, copy / "manifest.json", h.app / builds.OFFLINE[1] / "manifest.json")
    for _name, to in builds.DATABASES:
        if (b / to).is_file() and not ((h.app / to).is_file() and os.path.samefile(b / to, h.app / to)):
            _link(h, b / to, h.app / to)
    mirror(h, b, h.app)
    if (b / builds.KEPT).is_file():
        _link(h, b / builds.KEPT, h.app / builds.KEPT)
    else:
        _remove(h, h.app / builds.KEPT)
    return {"built_at": said["built_at"]}


# -- the service, asked ---------------------------------------------------------

def ask(port: int, path: str, data: dict | None = None, timeout: float = 20) -> tuple[int, bytes]:
    """One request of the service on this machine: (status, body); (0, the
    failure) where nothing answers."""
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                 data=None if data is None else json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json"} if data is not None else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (OSError, ValueError) as e:
        return 0, str(e).encode()


def answers(got: dict, expect: dict) -> list[str]:
    """How /healthz's answer is not the one expected; nothing where it is.
    `expect` has `built_at`, and of a build's manifest `schema`,
    `text_version` and `sources` too: what was live before a script like
    this is held to its build's time alone, having said no more.  And the
    Python the build pins, where the service says which it runs, as a build's
    code does since 2026-12-18: a pin of a minor version alone, as before,
    is met by any of its patches."""
    wrong = []
    if got.get("ok") is not True:
        wrong.append(f"it is not ok ({got.get('error') or 'ok: ' + json.dumps(got.get('ok'))})")
    for key in ("built_at", "schema", "text_version"):
        if key in expect and got.get(key) != expect[key]:
            wrong.append(f"{key} is {got.get(key)!r}, where the build's is {expect[key]!r}")
    if "python" in expect and "python" in got:
        pin, runs = expect["python"], str(got["python"])
        if runs != pin and not runs.startswith(pin + "."):
            wrong.append(f"it runs Python {runs}, where the build pins {pin}")
    if "sources" in expect:
        mine = {k: v.get("commit") for k, v in (got.get("sources") or {}).items()}
        theirs = {k: v.get("commit") for k, v in expect["sources"].items()}
        for k in sorted(set(mine) | set(theirs)):
            if mine.get(k) != theirs.get(k):
                wrong.append(f"the source {k} is at {str(mine.get(k))[:12]}, where the build's is at {str(theirs.get(k))[:12]}")
        wrong += [f"the source {k} was read dirty" for k, v in sorted((got.get("sources") or {}).items()) if v.get("dirty")]
    return wrong


def expected(m: dict) -> dict:
    out = {k: m[k] for k in ("built_at", "schema", "text_version", "sources")}
    if "python" in m:                               # every manifest's; kept optional for a hand-made one
        out["python"] = m["python"]
    return out


def health(h: Host, port: int, expect: dict, model: bool, wait: int, log=print, final: bool = False) -> None:
    """/healthz, until it is the one expected or `wait` seconds are over;
    and where the host has the model, until it is loaded and a question is
    answered with a passage.  Refused with the last thing that was wrong.
    `final`: an answer that is not the one expected ends the wait, where
    nothing but what was just started can be answering."""
    wrong = ["nothing answered"]
    for _ in range(max(1, wait)):
        status, body = ask(port, "/healthz", timeout=5)
        try:
            got = json.loads(body) if status == 200 else None
        except ValueError:
            got = None
        if got is None:
            wrong = [f"/healthz answered {status or 'nothing'}"]
        else:
            wrong = answers(got, expect)
            if wrong and final:
                break
            if not wrong and model and got.get("meaning") is not True:
                wrong = [f"Search by meaning's model is not loaded (meaning: {json.dumps(got.get('meaning'))})"]
            if not wrong:
                if model:
                    status, body = ask(port, "/meaning/find", {"q": QUESTION}, timeout=60)
                    if status != 200 or b'class="mnp"' not in body:
                        raise Refused(f"Search by meaning answered no passage ({status})")
                    log("    Search by meaning answers", flush=True)
                log(f"    /healthz: ok, the build of {got.get('built_at')}", flush=True)
                return
        time.sleep(1)
    raise Refused((f"on port {port}: " if final and wrong != ["nothing answered"] else f"after {wait} s on port {port}: ")
                  + "; ".join(wrong))


def restart(h: Host) -> None:
    got = run(h.restarts)
    if got.returncode != 0:
        raise Refused(f"{' '.join(h.restarts)} failed: {(got.stderr or got.stdout).strip()[-300:]}")


# -- prepared: by the staged build's own copy --------------------------------------

def spare() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def preflight(h: Host, staged: pathlib.Path, m: dict, log=print, wait: int = 60) -> None:
    """The staged build started where it lies, on a spare port, as the
    deploying user and with no visit counted, and held to its manifest
    before anything of the live site is touched; stopped by its pid."""
    port = spare()
    out = staged / "var" / "preflight.log"
    env = {**os.environ, "UB_VISITS": "off", "UB_MEANING": "off", "ORT_DISABLE_TELEMETRY": "1"}
    with _log(h, out) as fh:
        proc = subprocess.Popen([str(staged / ".venv" / "bin" / "python"), "-m", "uvicorn", "ubsite.app:app",
                                 "--host", "127.0.0.1", "--port", str(port), "--no-access-log"],
                                cwd=staged, env=env, stdout=fh, stderr=subprocess.STDOUT)
    try:
        log(f"==> the staged build, asked on port {port}", flush=True)
        try:
            health(h, port, expected(m), model=False, wait=wait, log=log, final=True)
        except Refused as e:
            tail = out.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-6:]
            raise Refused(f"the staged build did not answer as its manifest says: {e}\n    " + "\n    ".join(tail)) from None
        for path in PAGES:
            status, _body = ask(port, path)
            if status != 200:
                raise Refused(f"the staged build answered {status} for {path}")
    finally:
        proc.terminate()
        try:
            proc.wait(15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(15)
    _remove(h, staged / "var" / "state")        # what it wrote as it ran, which is no part of a build


def heard(h: Host, staged: pathlib.Path, m: dict, st, log=print) -> None:
    """The host's recordings, held to the staged database: every file it
    names and every compact copy, by name and size, as deploy.sh holds them.
    One that is missing is fetched from the reading's release, each held to
    its list's SHA-256, and added (Tigran, 2026-12-17); one of another size
    is a failure and is left as it is; and each must be open to the service,
    which is not their owner."""
    con = _ro(staged / "var" / "ub.db")
    try:
        sources = con.execute("SELECT id, key, root, compact_root FROM audio_source ORDER BY id").fetchall()
        want = {}
        for sid, key, root, croot in sources:
            masters = dict(con.execute("SELECT name, bytes FROM audio_file WHERE source_id = ?", (sid,)))
            compact = dict(con.execute("SELECT c.name, c.bytes FROM audio_compact c JOIN audio_file f ON f.id = c.file_id"
                                       " WHERE f.source_id = ?", (sid,))) if croot else {}
            want[key] = (pathlib.Path(root) if os.path.isabs(root) else h.app / root, masters,
                         h.app / croot if croot else None, compact)
    finally:
        con.close()
    for key, (root, masters, croot, compact) in want.items():
        where = {"master": root, "compact": croot}
        lacking = {}
        for kind, files in (("master", masters), ("compact", compact)):
            for name, size in files.items():
                at = where[kind] / name
                if not at.is_file():
                    lacking.setdefault(kind, set()).add(name)
                elif at.stat().st_size != size:
                    raise packs.Wrong("audio-changed", str(at), f"{at.stat().st_size:,} bytes there, {size:,} in the database")
        if lacking:
            tag = (m.get("recordings") or {}).get(key)
            n = sum(len(v) for v in lacking.values())
            if not tag:
                raise Refused(f"{key}: {n} of the files the database names are not here, and the build names no"
                              f" release that holds them (the first: {sorted(next(iter(lacking.values())))[0]})")
            release = st.release(tag)
            if release is None:
                raise Refused(f"{key}: {n} files are missing, and {st.repo} has no release {tag!r}")
            wanted = [p for p in packs.listed(key) if p.kind in lacking and lacking[p.kind] & {x[0] for x in p.members}]
            log(f"==> recordings ({key}): {n} files missing, in {len(wanted)} packs of {tag}", flush=True)

            def place(_into, kind, _key, name, where=where):
                # By the name itself, never by where a link leads: what a
                # host's own directory links to is the host's to say.
                at = where[kind] / name
                if where[kind] not in pathlib.Path(os.path.normpath(at)).parents:
                    raise Refused(f"{name}: not a name under {where[kind]}")
                return at

            recordings.fetch(st, release, wanted, None, log=log, place=place)
        for kind, files in (("master", masters), ("compact", compact)):
            if files and closed(where[kind]):
                raise Refused(f"{key}: the service cannot read all that is under {where[kind]}, the first"
                              f" {closed(where[kind])[0]}: chmod -R o+rX {where[kind]}")
        log(f"    recordings ({key}): {len(masters)} files at {root}, {len(compact)} compact copies, all here", flush=True)


def model(h: Host) -> bool:
    """Whether this host answers Search by meaning: it has the model."""
    return (h.app / MODEL).is_dir()


def modelled(h: Host, log=print) -> None:
    """Where the host answers Search by meaning: the unit allows the memory
    the model needs, and the model is the one this build's config names, by
    its files; by their digests where the config has moved since the live
    tree's.  A new model is placed by a person (python -m tools.embed.fetch):
    2.3 GB, and never yet."""
    if not model(h):
        return
    if h.unit:
        most = run(["systemctl", "show", h.unit, "-p", "MemoryMax", "--value"]).stdout.strip()
        if most != "infinity" and not (most.isdigit() and int(most) >= NEEDS):
            raise Refused(f"the unit's MemoryMax is {most or 'unknown'}, and Search by meaning needs 6G"
                          " (deploy/README.md, Search by meaning: a root step)")
    cfg = config.embed()
    live = None
    with contextlib.suppress(OSError, tomllib.TOMLDecodeError, KeyError):
        with open(h.app / "sources.toml", "rb") as fh:
            live = dict(tomllib.load(fh)["embed"]["sha256"])
    for name, sha in cfg["sha256"].items():
        at = h.app / MODEL / name
        if not at.is_file() or (live != cfg["sha256"] and digest(at) != sha):
            raise Refused(f"the model at {h.app / MODEL} is not the one this build names ({name}):"
                          " place it with python -m tools.embed.fetch, in the live tree")
    log("    Search by meaning's model is here" + ("" if live == cfg["sha256"] else ", held to its digests"), flush=True)


def prepare(h: Host, staged: pathlib.Path, m: dict, log=print) -> None:
    preflight(h, staged, m, log)
    heard(h, staged, m, store(h), log)
    modelled(h, log)


# -- switched: by the staged build's own copy ---------------------------------------

def _backup(h, staged, m, state, log):
    """The accounts, copied beside themselves as the host does every night
    (ubsite/account.py), by the tree that is live and as the service's user,
    before anything of it changes."""
    py = h.app / ".venv" / "bin" / "python"
    if not py.exists() or not (h.app / "ubsite" / "account.py").is_file():
        return
    got = run([*h.serves, py, "-m", "ubsite.account", "backup"], cwd=h.app)
    if got.returncode != 0:
        raise Refused(f"the accounts could not be copied: {(got.stderr or got.stdout).strip()[-300:]}")
    log(f"    accounts: {got.stdout.strip()[-200:]}", flush=True)


def _chunks(h, staged, m, state, log):
    copy = staged / builds.OFFLINE[1]
    state["replaced"] = chunks(h.app / builds.OFFLINE[1] / "manifest.json")
    n = 0
    for name in sorted(chunks(copy / "manifest.json")):
        to = h.app / builds.OFFLINE[1] / "c" / name
        if not to.is_file():
            _link(h, copy / "c" / name, to)
            n += 1
    log(f"    offline copy: {n} chunks added", flush=True)


def _venv(h, staged, m, state, log):
    """From uv's cache, which the staged build's own venv has just filled:
    nothing is asked of the network between the first change and the restart."""
    _mkdir(h, h.app)
    venv(h, h.app, staged / "requirements.txt", offline=True, log=log)


def _copy_in(h, staged, m, state, log):
    _link(h, staged / builds.OFFLINE[1] / "manifest.json", h.app / builds.OFFLINE[1] / "manifest.json")


def _databases(h, staged, m, state, log):
    for _name, to in builds.DATABASES:
        if not ((h.app / to).is_file() and os.path.samefile(staged / to, h.app / to)):
            _link(h, staged / to, h.app / to)
            log(f"    {to}", flush=True)


def _code(h, staged, m, state, log):
    written, removed = mirror(h, staged, h.app)
    shut = closed(h.app, but=(h.app / "var" / "state", h.app / "var" / "audio"))
    if shut:
        raise Refused("the service cannot read:\n    " + "\n    ".join(shut) + "\n  chmod o+r there (o+rx for a directory)")
    log(f"    the code: {written} files written, {removed} removed", flush=True)


def _kept(h, staged, m, state, log):
    _link(h, staged / builds.KEPT, h.app / builds.KEPT)


def _restart(h, staged, m, state, log):
    restart(h)


def _answer(h, staged, m, state, log):
    health(h, h.port, expected(m), model(h), h.wait, log)


def _prune(h, staged, m, state, log):
    """A chunk neither this build's copy names nor the one it replaced: a
    reader updating from the copy before still finds every chunk it was
    told of, as after a deploy by deploy.sh."""
    at = h.app / builds.OFFLINE[1]
    keep = chunks(at / "manifest.json") | state.get("replaced", set())
    stale = sorted(p.name for p in (at / "c").iterdir() if p.name not in keep) if keep else []
    for name in stale:
        _remove(h, at / "c" / name)
    if stale:
        log(f"    offline copy: {len(stale)} chunks no copy names, removed", flush=True)


DO = {"backup": _backup, "chunks": _chunks, "venv": _venv, "copy": _copy_in, "databases": _databases,
      "code": _code, "kept": _kept, "restart": _restart, "answer": _answer, "prune": _prune}


def switch(h: Host, staged: pathlib.Path, m: dict, log=print) -> None:
    state = {}
    for step in STEPS:
        log(f"==> {step}", flush=True)
        DO[step](h, staged, m, state, log)


# -- the commands -------------------------------------------------------------------

def child(h: Host, staged: pathlib.Path, verb: str) -> int:
    """`prepare` or `switch`, by the staged build's own copy of this script,
    under its own venv, its output going where this one's goes."""
    argv = [staged / ".venv" / "bin" / "python", "-m", "tools.host", verb, *(["--config", h.file] if h.file else [])]
    return run(argv, cwd=staged, env={**os.environ, CHILD: "1"}, quiet=False).returncode


def back(h: Host, log=print) -> int:
    """The snapshot put back and held to its answer: 0, or 2 where the site
    could not be put back."""
    try:
        expect = restore(h, log)
        restart(h)
        health(h, h.port, expect, model(h), h.wait, log)
    except (Refused, OSError, packs.Wrong) as e:
        log(f"\nNOT PUT BACK: {e}\n  The site may be down or half of two builds.  What was live is whole in {h.before}:"
            f"\n  see deploy/README.md, A host that installs for itself, Putting a snapshot back by hand.", flush=True)
        return 2
    log("==> the site is on the build it was on", flush=True)
    return 0


def install(h: Host, name: str | None, log=print) -> int:
    with locked(h):
        wrong = ready(h)
        if wrong:
            raise Refused("this is not a host that can install a build:\n  " + "\n  ".join(wrong))
        st = store(h)
        release, m = which(st, name)
        now = built(h.app)
        if now and now["built_at"] == m["built_at"]:
            # In place; and served?  A run that could not put a site back
            # leaves the build's files here and the service not answering,
            # which must never read as nothing to do.
            try:
                health(h, h.port, expected(m), False, min(h.wait, 30), log=lambda *a, **k: None)
            except Refused as e:
                log(f"\nFAILED: {m['build']} is in place in {h.app}, and the service does not answer as it should: {e}"
                    f"\n  A person must look: python -m tools.host status; python -m tools.host back", flush=True)
                return 2
            log(f"{m['build']} is live already: nothing to do")
            return 0
        failed = h.builds / m["build"] / FAILED
        if name is None and failed.is_file():
            # The timer's case: a build that took the site down and was taken
            # back would do so again at every run, with two restarts each.
            raise Refused(f"{m['build']}, the latest, failed here at {json.loads(failed.read_text(encoding='utf-8'))['at']}"
                          f" and was taken back: python -m tools.host install {m['build']} tries it again")
        if now and name is None and now["built_at"] > m["built_at"]:
            log(f"what is live, of {now['built_at']}, is newer than the latest build published, {m['build']}: nothing to do")
            return 0
        if shutil.disk_usage(h.base).free < ROOM:
            raise Refused(f"under {ROOM // 2 ** 30} GB free at {h.base}")
        log(f"{m['build']}: the code at {m['code']['commit'][:8]}, schema {m['schema']}, text version {m['text_version']}"
            + (f"; live now: the build of {now['built_at']}" if now else "; nothing is live here yet"), flush=True)
        staged = stage(h, st, release, m, log)
        if child(h, staged, "prepare") != 0:
            raise Refused(f"{m['build']} was not prepared: nothing of the live site was touched")
        had = snapshot(h, log)
        _remove(h, staged / FAILED)
        if child(h, staged, "switch") != 0:
            log(f"\nFAILED: the switch to {m['build']} did not end well", flush=True)
            _write(h, staged / FAILED, json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S")}).encode())
            if not had:
                log("  Nothing was live before it, and there is nothing to put back.", flush=True)
                return 1
            return 1 if back(h, log) == 0 else 2
        for other in sorted(p for p in h.builds.iterdir() if p.name != m["build"]):
            _remove(h, other)
        log(f"==> {m['build']} is live", flush=True)
        return 0


def status(h: Host, log=print) -> int:
    now = built(h.app)
    log(f"live in {h.app}: " + ("nothing" if now is None else f"the build of {now['built_at']}, schema {now['schema']}"
                                + (f" ({now['build']})" if "build" in now else " (not installed by this script)")))
    code_, body = ask(h.port, "/healthz", timeout=5)
    try:
        got = json.loads(body) if code_ == 200 else None
    except ValueError:
        got = None
    log(f"the service on port {h.port}: " + ("no answer" if got is None else
        f"ok {json.dumps(got.get('ok'))}, the build of {got.get('built_at')}, meaning {json.dumps(got.get('meaning'))}"
        + (f", Python {got['python']}" if "python" in got else "")))
    said = kept(h)
    log(f"kept in {h.before}: " + ("nothing" if said is None else f"the build of {said['built_at']}, taken {said['taken']}"))
    staged = sorted(p.name for p in h.builds.iterdir() if (p / MARK).is_file()) if h.builds.is_dir() else []
    log("staged: " + (", ".join(staged) or "nothing"))
    try:
        _release, m = which(store(h), None)
        log(f"the latest published: {m['build']}, the code at {m['code']['commit'][:8]}"
            + ("  (live)" if now and now["built_at"] == m["built_at"] else ""))
    except Refused as e:
        log(f"the latest published: not asked ({e})")
    return 0


def check(h: Host, log=print) -> int:
    wrong = ready(h)
    for w in wrong:
        log(f"NOT READY: {w}")
    if wrong:
        return 1
    _release, m = which(store(h), None)
    log(f"ready: {h.base}, the unit {h.unit or '(none)'}, port {h.port}; the token reads the store, whose latest"
        f" build is {m['build']}")
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], prog="python -m tools.host")
    ap.add_argument("verb", choices=("check", "status", "install", "back", "prepare", "switch"))
    ap.add_argument("name", nargs="?", help="install: the build, as its release is named (the latest)")
    ap.add_argument("--config", type=pathlib.Path, help="a file that says where this host keeps the site")
    args = ap.parse_args(argv)
    os.umask(0o022)                             # what is made here is read by the service, as another user
    try:
        h = load(args.config)
        if args.name and args.verb != "install":
            raise Refused(f"{args.verb} takes no name")
        if (h.app / ".git").exists():
            raise Refused(f"{h.app} is a git working tree, and no host's live tree is: this is not a host")
        if args.verb in ("prepare", "switch"):
            # The staged build's own copy, started by install from the tree it lies in.
            staged = config.ROOT
            if os.environ.get(CHILD) != "1" or staged.parent != h.builds.resolve() or not (staged / MARK).is_file():
                raise Refused(f"{args.verb} is a part of install, and is not run by hand")
            m = json.loads((staged / builds.KEPT).read_text(encoding="utf-8"))
            (prepare if args.verb == "prepare" else switch)(h, staged, m)
            return 0
        if args.verb == "install":
            return install(h, args.name)
        if args.verb == "back":
            with locked(h):
                if kept(h) is None:
                    raise Refused(f"nothing is kept in {h.before} to switch back to")
                return back(h)
        return (status if args.verb == "status" else check)(h)
    except (Refused, packs.Wrong) as e:
        print(f"\nREFUSED: {e}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
