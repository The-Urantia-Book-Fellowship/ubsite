"""Rebuild the comparison oracles, without writing to any sibling repo.

Both oracles are derived, gitignored, and regenerate in seconds -- and both
describe the press text, so a stale one silently describes an older book.  The
gate would then compare today's extraction against last week's evidence and
report agreement, which is worse than no check at all.

Neither tool takes an output path; both write relative to the current
directory:

    ../index/build_srt.py          TEXDIR = "../urantia-uversa-press-claude/tex"
                                   OUT    = "data/srt.jsonl"
    press tools/text-verify/extract_tex.py
                                   reads  tex/pNNN.tex (argv), as --edition uversa
                                   writes artifacts/text-verify/tex/pNNN.jsonl

The press sets the Urantia Foundation's edition too since 2026-12-07, and
extract_tex.py extracts either: it is told the Uversa Press's, the site's, and
not left to its default.  build_srt.py knows one, the same (its ba0197a).

So each runs in a sandbox under var/ with its inputs symlinked into place.  The
tools are used exactly as their authors wrote them -- no edits, no patched
constants -- and everything they produce lands here.

build_srt.py names the press's directory in that constant of its own, and the
press need not be called so on the machine that builds: the link it reads
through is made under the name its TEXDIR gives, read from the script, whatever
the press's directory is called (press_as(), since 2026-12-09; until then the
link took the directory's own name, which served only while the two agreed).
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys

from .readers._io import read_text

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Where build_srt.py reads the press from, a path relative to its working
# directory, in a constant of its own: one line, a quoted string.
RE_TEXDIR = re.compile(r"""^TEXDIR[ \t]*=[ \t]*(["'])([^"'\n]+)\1[ \t]*(?:\#.*)?$""", re.M)


def _link(link: pathlib.Path, target: pathlib.Path) -> None:
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(target)


def press_as(script: pathlib.Path, report) -> str | None:
    """The name build_srt.py knows the press's directory by: its TEXDIR is
    "../<name>/tex", from the directory it is run in.  The press is linked
    beside the sandbox under that name, so the script finds it whatever its
    directory is called on this machine: a clone under its repository's own
    name builds as this one does (GitHub issue 12).  A TEXDIR of any other
    shape, none, or two, is a script this does not understand, and fails."""
    found = RE_TEXDIR.findall(read_text(script))
    parts = pathlib.PurePosixPath(found[0][1]).parts if len(found) == 1 else ()
    if len(parts) != 3 or parts[0] != ".." or parts[1] in (".", "..") or parts[2] != "tex":
        report.hard("oracle-texdir", str(script),
                    'not one TEXDIR = "../<name>/tex" in it: where it reads the press from is not known')
        return None
    return parts[1]


def build_srt(repos, report) -> pathlib.Path | None:
    """-> var/oracle/data/srt.jsonl, freshly built from the current press text."""
    index, press = repos["index"]["path"], repos["press"]["path"]
    script = index / "build_srt.py"
    if not script.exists():
        # A failure, not a warning: without it the text is held to nothing
        # (review of 2026-11-09; cli.py used a copy of 2026-10-13 instead).
        report.hard("oracle-missing", str(script), "build_srt.py not found")
        return None
    name = press_as(script, report)
    if name is None:
        return None

    sandbox = ROOT / "var" / "oracle"
    (sandbox / "data").mkdir(parents=True, exist_ok=True)
    # The script reads "../<name>/tex" from the sandbox, so the press tree must
    # appear one level above it, under that name.  Only ever in place of a
    # link, an earlier run's: anything else of that name under var/ is in the
    # way, and is left as it is.
    link = sandbox.parent / name
    if link.exists() and not link.is_symlink():
        report.hard("oracle-build-failed", f"var/{name}",
                    "in the way of the link the script reads the press through, and no link itself")
        return None
    _link(link, press)

    out = subprocess.run([sys.executable, "-B", str(script)],
                         cwd=sandbox, capture_output=True, text=True)
    produced = sandbox / "data" / "srt.jsonl"
    if out.returncode != 0 or not produced.exists():
        report.hard("oracle-build-failed", "build_srt.py",
                    (out.stderr or out.stdout).strip().splitlines()[-1:][0]
                    if (out.stderr or out.stdout).strip() else "no output")
        return None
    return produced


def build_italics(repos, report) -> pathlib.Path | None:
    """-> var/pressverify/artifacts/text-verify/tex/*.jsonl (italic offsets)."""
    press = repos["press"]["path"]
    script = press / "tools" / "text-verify" / "extract_tex.py"
    if not script.exists():
        report.hard("oracle-missing", str(script), "extract_tex.py not found")
        return None

    sandbox = ROOT / "var" / "pressverify"
    produced = sandbox / "artifacts" / "text-verify" / "tex"
    # Nothing is written, linked or cleared but under var/, whatever links lie there.
    for d in (sandbox, produced):
        if not d.resolve().is_relative_to((ROOT / "var").resolve()):
            report.hard("oracle-build-failed", str(d), "the oracle would be written outside var/")
            return None
    sandbox.mkdir(parents=True, exist_ok=True)
    _link(sandbox / "tex", press / "tex")          # it reads tex/pNNN.tex
    papers = sorted(f"tex/{p.name}" for p in (press / "tex").glob("p[0-9][0-9][0-9].tex"))

    # The last run's papers go first: a run that fails part of the way must not
    # leave them to be counted, and compared with, as this one's.
    for old in produced.glob("p[0-9][0-9][0-9].jsonl") if produced.is_dir() else ():
        old.unlink()
    out = subprocess.run([sys.executable, "-B", str(script), "--edition", "uversa", *papers],
                         cwd=sandbox, capture_output=True, text=True)
    made = sorted(produced.glob("p[0-9][0-9][0-9].jsonl")) if produced.is_dir() else []
    if out.returncode != 0 or len(made) != len(papers):
        report.hard("oracle-build-failed", "extract_tex.py",
                    f"exit {out.returncode}, {len(made)} of {len(papers)} papers: "
                    + ((out.stderr or out.stdout).strip().splitlines() or ["no output"])[-1][:200])
        return None
    # Each paper's first line says which edition it was extracted as.
    def edition(f: pathlib.Path):
        try:
            return json.loads(f.read_text(encoding="utf-8").partition("\n")[0]).get("edition")
        except (ValueError, AttributeError):
            return None
    other = [f.name for f in made if edition(f) != "uversa"]
    if other:
        report.hard("oracle-edition", "extract_tex.py",
                    f"{len(other)} papers not extracted as the Uversa Press's: {', '.join(other[:5])}")
        return None
    return produced


def freshness(repos) -> str:
    """A one-line note on whether the sources moved since the oracles were built."""
    press = repos["press"]["path"]
    newest = max((p.stat().st_mtime for p in (press / "tex").glob("p*.tex")),
                 default=0)
    srt = ROOT / "var" / "oracle" / "data" / "srt.jsonl"
    if not srt.exists():
        return "oracle absent"
    age = srt.stat().st_mtime - newest
    return ("built after the newest source" if age >= 0
            else f"STALE by {-age / 3600:.1f} h")
