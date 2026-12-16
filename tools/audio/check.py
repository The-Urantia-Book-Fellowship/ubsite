"""Hold this machine's recordings to their lists in data/audio/.

    .venv/bin/python -m tools.audio.check [key ...]      (every reading with none)

Each reading's directory against data/audio/<key>-files.tsv, and its compact
copy's against data/audio/<key>-compact.tsv, by name and size: a file the list
does not name, a listed file that has gone, one of another size.  By size,
which is cheap and catches a missing or truncated file; the lists hold each
one's SHA-256 for when that is not enough.

Until 2026-12-16 `make data` did this on every build, and so could be run
only on a machine that had the recordings (GitHub issue 12).  A build reads
the lists alone now, and gives the same database with or without them.  What
holds a machine's files to the lists is this, run by whatever is about to
depend on them: deploy/deploy.sh, before it builds, since it ships the
compact copies from here.  A host's own are held to the database by
deploy.sh, as before; a script on the host is to take both over (GitHub
issue 19).

The AI voice is held to its list where it has been made (data/audio/ai.tsv),
and passed over where it has not, as the build passes over it.

Nothing is opened: names and sizes.  Nothing is written.
"""

from __future__ import annotations

import sys

from build import audio, config
from build.problems import Report


def masters(key: str, src, listed: dict, report) -> int:
    """A reading's directory against data/audio/<key>-files.tsv, by size: a
    file it does not list, or lists and is not there, is a failure.  Returns
    how many files are there."""
    if not src["present"]:
        report.hard("audio-absent", str(src["path"]), "the recordings are not where the config says")
        return 0
    on_disk = {p.relative_to(src["path"]).as_posix(): p.stat().st_size
               for p in src["path"].glob(src["glob"])}
    for name in sorted(on_disk.keys() - listed.keys()):
        report.hard("audio-unlisted", name, f"an MP3 data/audio/{key}-files.tsv does not list")
    for name in sorted(listed.keys() - on_disk.keys()):
        report.hard("audio-missing", name, f"listed in {key}-files.tsv but not on disk")
    for name in sorted(listed.keys() & on_disk.keys()):
        if listed[name][0] != on_disk[name]:
            report.hard("audio-changed", name, f"{on_disk[name]:,} bytes on disk,"
                        f" {listed[name][0]:,} listed")
    return len(on_disk)


def copies(key: str, src, report) -> int:
    """A reading's compact copy (tools/audio/compact.py) against
    data/audio/<key>-compact.tsv, by size, as the masters against theirs.
    Nothing where the config gives the reading no compact copy.  Returns how
    many copies are there."""
    cfg = src["compact"]
    if not cfg:
        return 0
    path = audio.DATA / f"{key}-compact.tsv"
    if not path.exists():
        report.hard("audio-compact-unmade", key, f"the config gives {key} a compact copy and there is"
                    f" no data/audio/{key}-compact.tsv: .venv/bin/python -m tools.audio.compact {key}")
        return 0
    listed = {name: int(b) for name, b, _d, _sha, _master in audio._tsv(path)[2]}
    if not cfg["path"].is_dir():
        report.hard("audio-compact-absent", cfg["root"], "the compact copy is not where the config says"
                    f" (.venv/bin/python -m tools.audio.compact {key})")
        return 0
    on_disk = {p.relative_to(cfg["path"]).as_posix(): p.stat().st_size for p in cfg["path"].rglob("*.webm")}
    for name in sorted(on_disk.keys() - listed.keys()):
        report.hard("audio-compact-unlisted", name, f"a copy data/audio/{key}-compact.tsv does not list")
    for name in sorted(listed.keys() - on_disk.keys()):
        report.hard("audio-compact-missing", name, f"listed in {key}-compact.tsv but not on disk")
    for name in sorted(listed.keys() & on_disk.keys()):
        if listed[name] != on_disk[name]:
            report.hard("audio-compact-changed", name, f"{on_disk[name]:,} bytes on disk, {listed[name]:,} listed")
    return len(on_disk)


def main(keys: list[str]) -> int:
    sources = config.audio()
    for key in keys:
        if key not in sources:
            raise SystemExit(f"check: the config names no reading {key!r}")
    report = Report()
    for key in keys or list(sources):
        src = sources[key]
        if not (audio.DATA / f"{key}-files.tsv").exists():
            if src["kind"] == "synthetic":
                print(f"{key}: not made, nothing to hold", flush=True)
                continue
            report.hard("audio-unlisted", key, f"no data/audio/{key}-files.tsv:"
                        f" .venv/bin/python -m tools.audio.manifest {key}")
            continue
        before = len(report.problems)
        n, c = masters(key, src, audio.files(key), report), copies(key, src, report)
        said = f"{key}: {n:,} files at {src['path']}"
        if src["compact"]:
            said += f", {c:,} compact copies at {src['compact']['root']}"
        print(said + ("" if len(report.problems) == before else "   FAIL"), flush=True)
    for p in sorted(report.problems, key=lambda p: (p.code, p.where))[:40]:
        print(p, file=sys.stderr)
    if len(report.problems) > 40:
        print(f"... and {len(report.problems) - 40} more", file=sys.stderr)
    if report.problems:
        print(f"\nFAILED: {len(report.problems)} problem(s): this machine's recordings are not as data/audio/ lists them",
              file=sys.stderr)
        return 1
    print("as listed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
