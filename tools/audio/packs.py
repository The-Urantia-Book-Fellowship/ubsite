"""The recordings as they are published: a paper's files to a pack.

    .venv/bin/python -m tools.audio.packs [key ...]          (every reading with a release)
    .venv/bin/python -m tools.audio.packs --write [key ...]

A reading's files are published as a release of the Fellowship's private
repository (the config: `release` under [audio.<key>], and the repository's
own section; build/config.py audio(), store()), where a release holds no more than 1,000 files: so each set, a
reading's masters and its compact copy, goes a paper to a file, a pack.
data/audio/ stays the authority for every recording, <key>-files.tsv and
<key>-compact.tsv, each file by its size and SHA-256; a pack only carries
them, and whoever unpacks one holds every file to those lists (unpack(),
tools/audio/fetch.py).  data/audio/<key>-packs.tsv lists the packs: its name,
its set (`master` or `compact`), its paper, how many files, its size and its
SHA-256, so that a pack can be held to its line before it is opened, and a
release to the list whole (tools/audio/publish.py).

A pack is a plain ustar file with nothing of the day or the machine in it:
its files in their list's order under the names the list gives, mode 0644, no
owner, time 0, and no compression, MP3 and Opus having none to give.  The same
files give the same bytes, so a pack's SHA-256 is a fact of the recordings.
It is what GNU tar makes of them too, with --format=ustar --mtime=@0
--owner=0 --group=0 --numeric-owner --mode=644, the names given in that order.
Its size follows from the file lists alone (size_of), which a machine with no
recording can hold; its SHA-256 needs the files.  A file's paper is the first
number in its name: paper005/P005_01.mp3, 5-01.webm.

Run with no option it makes every pack in memory, at most 65 MB, holding each
file on this machine to its list by size and SHA-256 and each pack to its
line, and keeps none.  --write writes the lists: once for a reading, and
again only when its recordings have really changed, which is a new release.

The recordings are read, never written.
"""

from __future__ import annotations

import dataclasses
import hashlib
import io
import re
import sys
import tarfile

from build import audio, config
from build.problems import Report

KINDS = ("master", "compact")
HEAD = ["pack", "kind", "paper", "files", "bytes", "sha256"]
BLOCK, RECORD = tarfile.BLOCKSIZE, tarfile.RECORDSIZE
LIMIT = 2 * 2 ** 30          # a release's file is under 2 GiB
RE_PAPER = re.compile(r"\d+")


class Wrong(Exception):
    """A file or a pack that is not what its list names: (code, where, message)."""

    def __init__(self, code: str, where: str, message: str):
        super().__init__(f"{code}: {where}: {message}")
        self.code, self.where, self.message = code, where, message


@dataclasses.dataclass(frozen=True)
class Pack:
    key: str
    kind: str                                   # 'master' | 'compact'
    paper: int
    name: str
    members: tuple[tuple[str, int, str], ...]   # (file, bytes, sha256), in the list's order
    bytes: int
    sha256: str | None                          # None until its list is written


def paper_of(name: str) -> int:
    m = RE_PAPER.search(name)
    if m is None:
        raise Wrong("pack-no-paper", name, "no number in the file's name says its paper")
    return int(m[0])


def pack_name(key: str, kind: str, paper: int) -> str:
    return f"{key}-{paper:03d}.tar" if kind == "master" else f"{key}-compact-{paper:03d}.tar"


def files(key: str, kind: str) -> dict[str, tuple[int, str]]:
    """A set's files as its list names them, in its order: {name: (bytes, sha256)}.
    None of them where a reading has no compact copy listed."""
    if kind == "master":
        return {name: (b, sha) for name, (b, _d, sha) in audio.files(key).items()}
    path = audio.DATA / f"{key}-compact.tsv"
    if not path.exists():
        return {}
    return {name: (int(b), sha) for name, b, _d, sha, _master in audio._tsv(path)[2]}


def size_of(members) -> int:
    """A pack's size, from its files' sizes alone: a block of header to each,
    its bytes to the next block, two empty blocks, and the whole to the next
    record, as tarfile writes it."""
    n = sum(BLOCK + -(-b // BLOCK) * BLOCK for _name, b, _sha in members) + 2 * BLOCK
    return -(-n // RECORD) * RECORD


def expected(key: str) -> list[Pack]:
    """A reading's packs as its file lists give them, the masters' and then
    the compact copy's, each set's papers in order: all but the SHA-256."""
    out = []
    for kind in KINDS:
        by_paper: dict[int, list] = {}
        for name, (b, sha) in files(key, kind).items():
            by_paper.setdefault(paper_of(name), []).append((name, b, sha))
        for paper in sorted(by_paper):
            members = tuple(by_paper[paper])
            out.append(Pack(key, kind, paper, pack_name(key, kind, paper), members, size_of(members), None))
    return out


def path(key: str):
    return audio.DATA / f"{key}-packs.tsv"


def listed(key: str) -> list[Pack]:
    """data/audio/<key>-packs.tsv, each pack with its files from the file
    lists.  The two must agree, pack for pack, or the list is of other
    recordings than these: Wrong."""
    _comments, head, rows = audio._tsv(path(key))
    if head != HEAD:
        raise Wrong("pack-list", path(key).name, f"its columns are {head}, not {HEAD}")
    want = {p.name: p for p in expected(key)}
    out = []
    for name, kind, paper, n, b, sha in rows:
        p = want.pop(name, None)
        if p is None:
            raise Wrong("pack-unknown", name, f"{path(key).name} lists a pack the file lists do not give")
        if (kind, int(paper), int(n), int(b)) != (p.kind, p.paper, len(p.members), p.bytes):
            raise Wrong("pack-list", name, f"listed as {kind} {paper}, {n} files, {b} bytes;"
                        f" the file lists give {p.kind} {p.paper}, {len(p.members)} files, {p.bytes} bytes")
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise Wrong("pack-list", name, "its SHA-256 is not one")
        out.append(dataclasses.replace(p, sha256=sha))
    if want:
        raise Wrong("pack-unlisted", sorted(want)[0], f"{len(want)} pack(s) the file lists give are not in {path(key).name}")
    return out


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build(members, read) -> bytes:
    """A pack of these files, `read(name)` giving each one's bytes, which are
    held to the list as they go in."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, size, sha in members:
            data = read(name)
            if len(data) != size:
                raise Wrong("audio-changed", name, f"{len(data):,} bytes, {size:,} listed")
            if digest(data) != sha:
                raise Wrong("audio-changed", name, "its SHA-256 is not the listed one")
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime, info.type = size, 0o644, 0, tarfile.REGTYPE
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def unpack(data: bytes, pack: Pack) -> list[tuple[str, bytes]]:
    """A pack's files, [(name, bytes)], once the pack is its line's and holds
    exactly its list's files, each of its listed size and SHA-256.  Nothing
    is taken on the pack's word: a name it gives is only compared."""
    if len(data) != pack.bytes:
        raise Wrong("pack-changed", pack.name, f"{len(data):,} bytes, {pack.bytes:,} listed")
    if pack.sha256 is not None and digest(data) != pack.sha256:
        raise Wrong("pack-changed", pack.name, "its SHA-256 is not the listed one")
    out = []
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
        infos = tar.getmembers()
        if [i.name for i in infos] != [name for name, _b, _sha in pack.members]:
            raise Wrong("pack-members", pack.name, "its files are not its list's, in its order")
        for info, (name, size, sha) in zip(infos, pack.members):
            if not info.isreg() or info.size != size:
                raise Wrong("pack-members", name, f"in {pack.name}: not a file of {size:,} bytes")
            body = tar.extractfile(info).read()
            if digest(body) != sha:
                raise Wrong("audio-changed", name, f"in {pack.name}: its SHA-256 is not the listed one")
            out.append((name, body))
    return out


def root(src: dict, kind: str):
    """Where a reading's set lies on this machine, or None."""
    if kind == "master":
        return src["path"]
    return src["compact"]["path"] if src.get("compact") else None


def reader(src: dict, kind: str):
    """read(name) for a set on this machine: the file's bytes."""
    at = root(src, kind)

    def read(name: str) -> bytes:
        try:
            with open(at / name, "rb") as fh:
                return fh.read()
        except OSError as e:
            raise Wrong("audio-missing", name, f"not read at {at}: {e.strerror}") from None
    return read


def made(key: str, src: dict, report, log=print) -> list[Pack]:
    """Every pack of a reading, made from this machine's files and dropped:
    each with its SHA-256.  A file that is not its list's is reported, and
    its pack left out."""
    out = []
    for kind in KINDS:
        packs = [p for p in expected(key) if p.kind == kind]
        if not packs:
            continue
        read, n, total = reader(src, kind), 0, 0
        for p in packs:
            try:
                data = build(p.members, read)
            except Wrong as e:
                report.hard(e.code, e.where, e.message)
                continue
            if len(data) != p.bytes:
                report.hard("pack-size", p.name, f"{len(data):,} bytes made, {p.bytes:,} foretold")
                continue
            out.append(dataclasses.replace(p, sha256=digest(data)))
            n, total = n + len(p.members), total + sum(b for _n, b, _s in p.members)
        log(f"{key} {kind}: {n:,} files, {total:,} bytes, in {len(packs)} packs,"
            f" the largest {max(p.bytes for p in packs):,} bytes", flush=True)
    return out


def text(key: str, packs: list[Pack]) -> str:
    lines = [f"# {key}: the recordings as published, a paper's files to a pack (tools/audio/packs.py),",
             "# in the release the config names for it.  A pack is a plain ustar file: its files in their",
             "# list's order under their listed names, mode 0644, no owner, time 0.  `master` is of",
             f"# {key}-files.tsv, `compact` of {key}-compact.tsv, which hold each file's own size and SHA-256.",
             "\t".join(HEAD)]
    lines += ["\t".join([p.name, p.kind, str(p.paper), str(len(p.members)), str(p.bytes), p.sha256]) for p in packs]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    write = "--write" in argv
    keys = [a for a in argv if a != "--write"]
    sources = config.audio()
    for key in keys:
        if key not in sources:
            raise SystemExit(f"packs: the config names no reading {key!r}")
        if not sources[key].get("release"):
            raise SystemExit(f"packs: the config names no release for {key!r}")
    report = Report()
    for key in keys or [k for k, s in sources.items() if s.get("release")]:
        src = sources[key]
        before = len(report.problems)
        packs = made(key, src, report)
        if len(report.problems) > before:
            continue
        for p in packs:
            if p.bytes >= LIMIT:
                report.hard("pack-too-large", p.name, f"{p.bytes:,} bytes: a release's file is under 2 GiB")
        if write:
            path(key).write_text(text(key, packs), encoding="utf-8")
            print(f"{key}: {len(packs)} packs written to data/audio/{path(key).name}")
            continue
        if not path(key).exists():
            report.hard("pack-list", key, f"no data/audio/{path(key).name}: .venv/bin/python -m tools.audio.packs --write {key}")
            continue
        try:
            want = {p.name: p for p in listed(key)}
        except Wrong as e:
            report.hard(e.code, e.where, e.message)
            continue
        for p in packs:
            if want[p.name].sha256 != p.sha256:
                report.hard("pack-changed", p.name, "made here it has another SHA-256 than its line's")
    for p in sorted(report.problems, key=lambda p: (p.code, p.where))[:40]:
        print(p, file=sys.stderr)
    if len(report.problems) > 40:
        print(f"... and {len(report.problems) - 40} more", file=sys.stderr)
    if report.problems:
        print(f"\nFAILED: {len(report.problems)} problem(s): this machine's recordings, or the packs' lists,"
              " are not as data/audio/ has them", file=sys.stderr)
        return 1
    print("written" if write else "as listed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
