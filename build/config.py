"""Resolve sources.toml.  The ONLY module that knows where the sources live.

Every other module takes paths from here, so re-pointing a source is a one-line
edit in one file -- which matters, because the study edition alone has three
trees on this machine and the one named "-latest" is the oldest of them.

load() gives the repositories a build reads: the text, the index, the
translations.  What only a tool reads has a function of its own, which stops
where its source is not on the machine: study() and rsb(), the two editions a
copy in data/ was made from.  A machine without them builds the site.
"""

from __future__ import annotations

import pathlib
import subprocess
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent


# A source repo is a master (CLAUDE.md §0): `git status` there refreshes its
# .git/index and takes index.lock while it does, which a git command of the
# session working in it can fail on, and which `make paranoid` does not see.
# --no-optional-locks keeps it to reading (review of 2026-11-09).
GIT = ["git", "--no-optional-locks"]


def _git(repo: pathlib.Path, *args: str) -> str | None:
    try:
        out = subprocess.run([*GIT, "-C", str(repo), *args],
                             capture_output=True, text=True, timeout=30)
        return out.stdout.strip() if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def _dirty(path: pathlib.Path, tex: str) -> bool:
    """Do the inputs differ from the commit?

    Any change to a tracked file, or an untracked file under tex/, where the
    reader globs for papers.  Untracked files elsewhere are not inputs: press
    carries an untracked tools/press/Lakeside/ that no build reads, and counting
    it would mark every build from that tree as modified.
    """
    return bool(_git(path, "status", "--porcelain", "--untracked-files=no")
                or _git(path, "ls-files", "--others", "--exclude-standard", "--", tex))


def dirty_files(path: pathlib.Path, tex: str) -> list[str]:
    """What makes it dirty, as `git status --short` writes it: each tracked file
    with uncommitted changes, and each untracked file under tex/ ('?? ...')."""
    def lines(*args: str) -> list[str]:
        out = subprocess.run([*GIT, "-C", str(path), *args], capture_output=True, text=True, timeout=30)
        return out.stdout.splitlines() if out.returncode == 0 else []
    return (lines("status", "--short", "--untracked-files=no")
            + ["?? " + f for f in lines("ls-files", "--others", "--exclude-standard", "--", tex)])


def load() -> dict:
    """Return {key: {path, written, tex, rev, at, commit, dirty, commit_url, pushed, subject, date}}.

    ``at`` is what the readers read: 'worktree', or the commit ``rev`` resolved
    to, resolved here ONCE.  The index session can commit while a build runs;
    reading at a fixed SHA means the build reads exactly the commit it records.
    """
    with open(ROOT / "sources.toml", "rb") as fh:
        raw = tomllib.load(fh)

    repos = {}
    for key, cfg in raw.items():
        if key in ("study", "audio", "srt", "texlive", "sqlite_wasm", "sbl_greek", "sbl_hebrew", "block", "cosmology", "kjv_witness", "kjv_1769", "rsb", "rsb_vrs", "embed", "ubsite-data"):
            continue                                # not repositories the build reads: see study(), which tools/study/ and tools/kjv/ read, audio(), srt(), texlive(), sqlite_wasm(), sbl(), block(), cosmology(); kjv_witness and kjv_1769 tools/kjv/'s, rsb and rsb_vrs tools/rsb/'s, embed tools/embed/'s, ubsite-data store()'s, whose releases the tools and a host ask GitHub for
        if "zip" in cfg:
            repos[key] = _zip(key, cfg)
            continue
        path = (ROOT / cfg["path"]).resolve()
        if not path.is_dir():
            raise SystemExit(f"config: source {key!r} not found at {path}\n"
                             f"        fix the path in sources.toml")
        rev = cfg.get("rev", "worktree")
        tex = cfg.get("tex", "tex")
        commit = _git(path, "rev-parse", "HEAD" if rev == "worktree" else f"{rev}^{{commit}}")
        if rev != "worktree" and commit is None:
            raise SystemExit(f"config: {key}: cannot resolve rev {rev!r} in {path}")
        dirty = _dirty(path, tex) if rev == "worktree" else False
        url = cfg.get("url")
        repos[key] = {
            "key": key,
            "path": path,
            "written": cfg["path"],                 # as sources.toml writes it: what a database may say of where it was read
            "tex": path / tex,
            "rev": rev,
            "at": "worktree" if rev == "worktree" else commit,
            "commit": commit,
            "dirty": dirty,
            # The commit's page on the repository's host, or None.  `pushed` is
            # as of the last fetch: an unpushed commit's page is a 404 until it is.
            "commit_url": f"{url.rstrip('/')}/commit/{commit}" if url and commit else None,
            "pushed": bool(commit and _git(path, "branch", "-r", "--contains", commit)),
            "subject": _git(path, "log", "-1", "--format=%s", commit or "HEAD"),
            "date": _git(path, "log", "-1", "--format=%cd", "--date=short", commit or "HEAD"),
        }
    return repos


def _zip(key: str, cfg: dict) -> dict:
    """A source that is a release, not a repository: one zip, by its path, its
    SHA-256 and the text id its cover page gives (the Foundation's HTML,
    build/readers/uf_html.py).  It lies in the Fellowship's private
    repository, ubsite-data, cloned beside this one, and is read as a file,
    not at a commit.  In a repository's shape, the digest standing where a
    commit does, as sqlite_wasm()'s: the reader checks both against the bytes
    it reads."""
    path = (ROOT / cfg["zip"]).resolve()
    if not path.is_file():
        raise SystemExit(f"config: source {key!r} not found at {path}\n"
                         f"        clone ubsite-data beside this repository, or fix the path in sources.toml")
    return {"key": key, "path": path, "tex": None, "rev": "zip", "at": None, "zip": True,
            "sha256": cfg["sha256"], "text_id": cfg["text_id"],
            "commit": cfg["sha256"], "dirty": False, "commit_url": None, "pushed": True,
            "subject": cfg["text_id"], "date": None}


def audio() -> dict:
    """Return {key: {key, path, root, label, kind, ...}} for each [audio.<key>]
    in sources.toml, in the file's order, which is the order the voices are
    loaded and listed in.

    A recording directory has no git and no revision: what pins it is the
    per-file list in data/audio/<key>-files.tsv.  A human reading's is a master
    like the repos, at an absolute path that every host shares, and no source
    of a build, which reads the lists alone (build/audio.py): `present` is for
    what does read a recording, the tools and a few tests.  The AI voice's is
    made here (tools/tts/book.py), under var/, so its path is relative to the
    project: `root` is the path as written, which the database records and the
    app resolves against its own tree, here or on a host.

    A human reading says how it is filed, `glob` and `name` (sources.toml), and
    `translation` where it reads one, the key of that text; None, the English.
    `edition`, where it read that translation as it stood before today: the
    commits of its repository its text lies between, one or several, the
    nearest first, as a tuple (none, an empty one).  The aligner matches each
    paragraph to the text at whichever is nearer what was heard
    (tools/align/edition.py); the site shows the text the build reads, as ever.
    `compact`, where the site sends a compact copy of it: {kbps, root, path},
    `root` as written, under var/, which the database records and the app
    resolves against its own tree, as the AI voice's; None where there is none.
    `release`, where its files are published: the name of the release of
    store()'s repository that holds them, a paper's files to a pack
    (tools/audio/packs.py); None where they are not.  No build reads it.
    """
    with open(ROOT / "sources.toml", "rb") as fh:
        raw = tomllib.load(fh).get("audio", {})
    out = {}
    for key, cfg in raw.items():
        path = pathlib.Path(cfg["path"]).expanduser()
        if not path.is_absolute():
            path = ROOT / path
        out[key] = {"key": key, "path": path, "root": cfg["path"], "label": cfg["label"],
                    "kind": cfg["kind"], "credit": cfg.get("credit"),
                    "credit_url": cfg.get("credit_url"), "present": path.is_dir(),
                    "translation": cfg.get("translation"),
                    "edition": tuple([e] if isinstance(e := cfg.get("edition", []), str) else e),
                    "glob": cfg.get("glob", "paper*/*.mp3"), "name": cfg.get("name"),
                    "compact": _compact(cfg.get("compact")), "release": cfg.get("release")}
    return out


def _compact(cfg) -> dict | None:
    """A reading's [audio.<key>] compact = {kbps, path}: the copy made here,
    which must lie inside the project, as what deploy.sh ships must."""
    if cfg is None:
        return None
    path = (ROOT / cfg["path"]).resolve()
    if pathlib.Path(cfg["path"]).is_absolute() or not str(path).startswith(str(ROOT.resolve()) + "/"):
        raise SystemExit(f"sources.toml: a compact copy is made inside the project, not at {cfg['path']}")
    return {"kbps": int(cfg["kbps"]), "root": cfg["path"], "path": path}


def store() -> dict:
    """Return {repo} for ubsite-data, the Fellowship's private repository of
    what this public one cannot hold: its name on GitHub, where its releases
    are asked for (tools/ubsite_data.py).  The build reads none of them, and
    reads the repository's tree only as a clone beside this one, by the paths
    the sources give (_zip)."""
    with open(ROOT / "sources.toml", "rb") as fh:
        cfg = tomllib.load(fh)["ubsite-data"]
    return {"repo": cfg["repo"]}


def srt() -> dict:
    """Return {url, path} for the SRT Committee's page and its snapshot here.

    The page is the Fellowship's; the snapshot of its two tables, under data/,
    is what the build reads (build/srt.py), and only tools/srt/snapshot.py
    writes it.
    """
    with open(ROOT / "sources.toml", "rb") as fh:
        cfg = tomllib.load(fh)["srt"]
    return {"url": cfg["url"], "path": ROOT / cfg["path"]}


def cosmology() -> dict:
    """Return {key, path, rev, commit, date, url, commit_url, snapshot} for
    Alexander Alyuev's chart of the personalities.

    A repository, and a master, which the build never reads: `snapshot`, under
    data/, is what it reads (build/cosmo.py), and only tools/cosmo/snapshot.py
    writes it, from the repository at `commit`, what `rev` names now.  `path`
    is None where the repository is not on this machine, a host's or a fresh
    clone's: the snapshot is enough to build from.
    """
    with open(ROOT / "sources.toml", "rb") as fh:
        cfg = tomllib.load(fh)["cosmology"]
    path = (ROOT / cfg["path"]).resolve()
    url = cfg.get("url")
    out = {"key": "cosmology", "path": None, "rev": cfg.get("rev", "HEAD"), "commit": None, "date": None,
           "url": url, "commit_url": None, "snapshot": ROOT / cfg["snapshot"]}
    if not path.is_dir():
        return out
    commit = _git(path, "rev-parse", f"{out['rev']}^{{commit}}")
    return out | {"path": path, "commit": commit,
                  "date": _git(path, "log", "-1", "--format=%cd", "--date=short", commit) if commit else None,
                  "commit_url": f"{url.rstrip('/')}/commit/{commit}" if url and commit else None}


def texlive() -> dict:
    """Return {key, path} for the TeX Live tree that hyphen.tex is vendored from.

    Shaped like a repository entry so that vendorlib can take it beside them;
    it has no commit, and `make paranoid` does not fingerprint it, because the
    build never reads it.
    """
    with open(ROOT / "sources.toml", "rb") as fh:
        cfg = tomllib.load(fh)["texlive"]
    return {"key": "texlive", "path": pathlib.Path(cfg["path"]), "commit": None}


def sqlite_wasm() -> dict:
    """Return {key, url, sha256, commit} for the SQLite WASM release that
    vendor/sqlite-wasm/ is copied from: a zip, by its address and digest, with
    no path on this machine.  vendorlib takes it beside the repositories, the
    digest standing where a repository's commit does, and the build never
    reads it."""
    with open(ROOT / "sources.toml", "rb") as fh:
        cfg = tomllib.load(fh)["sqlite_wasm"]
    return {"key": "sqlite_wasm", "url": cfg["url"], "sha256": cfg["sha256"], "commit": cfg["sha256"]}


def sbl() -> dict[str, dict]:
    """{key: {key, url, sha256, commit}} for the SBL fonts vendor/fonts/ holds:
    each a single file, by its address and digest, taken by vendorlib as a
    release is.  Served as published, never modified (sources.toml)."""
    with open(ROOT / "sources.toml", "rb") as fh:
        raw = tomllib.load(fh)
    return {k: {"key": k, "url": raw[k]["url"], "sha256": raw[k]["sha256"], "commit": raw[k]["sha256"]}
            for k in ("sbl_greek", "sbl_hebrew")}


def kjv_witness() -> dict:
    """{url, sha256} of the electronic KJV that data/kjv/ was set beside for
    its slips (tools/kjv/compare.py): fetched only by that tool, never read by
    the build."""
    with open(ROOT / "sources.toml", "rb") as fh:
        cfg = tomllib.load(fh)["kjv_witness"]
    return {"url": cfg["url"], "sha256": cfg["sha256"]}


def kjv_1769() -> dict:
    """{url, sha256} of the 1769 printing's facsimile, its OCR text, the witness
    of where each gloss of data/kjv/'s notes stands (tools/kjv/facsimile.py):
    fetched only by that tool, never read by the build."""
    with open(ROOT / "sources.toml", "rb") as fh:
        cfg = tomllib.load(fh)["kjv_1769"]
    return {"url": cfg["url"], "sha256": cfg["sha256"]}


def _edition(key: str) -> dict:
    """{key, path, tex, rev, at, commit, url} of a repository the build does
    not read and a tool does, at the commit its `rev` names: the same fields
    load() gives a repository it reads.  Stops where the repository is not on
    this machine, which is no fault of a build: only its tools ask."""
    with open(ROOT / "sources.toml", "rb") as fh:
        cfg = tomllib.load(fh)[key]
    path = (ROOT / cfg["path"]).resolve()
    if not path.is_dir():
        raise SystemExit(f"config: source {key!r} not found at {path}")
    commit = _git(path, "rev-parse", f"{cfg['rev']}^{{commit}}")
    if commit is None:
        raise SystemExit(f"config: {key}: cannot resolve rev {cfg['rev']!r} in {path}")
    return {"key": key, "path": path, "tex": path / cfg.get("tex", "tex"), "rev": cfg["rev"],
            "at": commit, "commit": commit, "url": cfg.get("url")}


def rsb() -> dict:
    """The Russian Synodal Bible's edition, which tools/rsb/convert.py alone
    reads (data/rsb/ the master since its conversion)."""
    return _edition("rsb")


def study() -> dict:
    """The British Study Edition, retired on 2026-11-22 and pinned to its last
    commit, which the research tools alone read: tools/study/draft.py, a
    paper's notes drafted for review and data/study/origins.tsv held to the
    edition, and tools/kjv/convert.py, data/kjv/ held to its KJV.  Never the
    build, a gate or a test (Tigran, 2026-12-07): load() leaves it out, and a
    machine without it builds the site."""
    return _edition("study")


def rsb_vrs() -> dict:
    """{base, files} of the versification files tools/rsb/versify.py fetches."""
    with open(ROOT / "sources.toml", "rb") as fh:
        cfg = tomllib.load(fh)["rsb_vrs"]
    return {"base": cfg["base"], "files": list(cfg["files"]), "sha256": dict(cfg["sha256"])}


def embed() -> dict:
    """{repo, rev, base, dim, sha256} of the model Search by meaning embeds
    with: `sha256` maps each of its files, by its path in the repository, to
    its digest.  tools/embed/ fetches and reads it; the build never does."""
    with open(ROOT / "sources.toml", "rb") as fh:
        cfg = tomllib.load(fh)["embed"]
    return {"repo": cfg["repo"], "rev": cfg["rev"], "base": cfg["base"], "dim": cfg["dim"],
            "sha256": dict(cfg["sha256"])}


def block() -> dict:
    """Return {path, manifest, sha256, charts, library, library_sha256} for
    Matthew Block's parallel charts and the works the notes were checked
    against: data/block/, whose two lists the build reads, both committed
    (since 2026-12-09, GitHub issue 12; data/block/README.md).

    MANIFEST.tsv: `charts` maps a paper's number to its row (url, uploaded,
    sha256, ...).  A chart is revised under a new address, so the url is the
    chart's version, and a paper without a chart has no row.  The charts
    themselves, one PDF per paper beside the list, are not committed, and the
    build opens none.  None for each if the list is absent.

    LIBRARY.tsv: the works checked in Tigran's own copies that a reader who has
    not logged in to his library can open, each with its page there.  `library`
    is its rows as written, which build/study.py holds to their form; None if
    the file is absent.  It is the public lines of originals/LIBRARY.tsv, the
    full record, kept by hand and not committed (tools/block/library.py).
    """
    import csv
    import hashlib

    from .readers._io import read_bytes

    with open(ROOT / "sources.toml", "rb") as fh:
        cfg = tomllib.load(fh)["block"]
    path = (ROOT / cfg["path"]).resolve()
    manifest = path / "MANIFEST.tsv"
    library = path / "LIBRARY.tsv"
    out = {"key": "block", "path": path, "manifest": None, "sha256": None, "charts": None,
           "library": None, "library_sha256": None}
    if library.is_file():
        raw = read_bytes(library)
        out["library"] = list(csv.DictReader(raw.decode("utf-8").splitlines(), delimiter="\t",
                                             quoting=csv.QUOTE_NONE))
        out["library_sha256"] = hashlib.sha256(raw).hexdigest()
    if not manifest.is_file():
        return out
    raw = read_bytes(manifest)
    rows = csv.DictReader(raw.decode("utf-8").splitlines(), delimiter="\t")
    return out | {"manifest": manifest, "sha256": hashlib.sha256(raw).hexdigest(),
                  "charts": {int(r["paper"]): r for r in rows}}


def describe(repos: dict) -> str:
    lines = []
    w = max(6, *(len(k) for k in repos))
    for r in repos.values():
        mark = " +dirty" if r["dirty"] else ""
        rel = r["path"]
        lines.append(f"  {r['key']:<{w}} {str(rel):<52} "
                     f"{(r['commit'] or '-')[:8]} {r['date'] or ''}{mark}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(describe(load()))
