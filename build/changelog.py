"""ChangeLog.md read, for What's new and the font (Tigran, 2026-10-18).

What's new? lists the file's entries for readers, those under Added, Changed,
Deprecated, Removed, Fixed and Security in a version, each dated by the commit
that wrote its line, as `git blame` gives it, or today for a line not yet
committed (offline/news.py); and build/fonts.py keeps their letters in UB
Goudy, in which the dialog draws them.  The hosts have no .git, so the dates
are made here and shipped in the copy's manifest.

The whole file was also a page, /changelog, from 2026-10-18 until 2026-12-04,
when Tigran found What's new? enough, the file being public with the source;
the address sends a reader there (app.py CHANGELOG).  parse() still refuses
what What's new could not show or would miss: a heading it does not know,
anything in a version but an entry under one, and Markdown in an entry for
readers, which What's new shows as text.
"""

from __future__ import annotations

import dataclasses
import datetime
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "ChangeLog.md"

FOR_READERS = {"Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"}
FOR_DEVELOPERS = "For developers"
RE_VERSION = re.compile(r"^## \[(Unreleased|\d+\.\d+\.\d+)\](?: - (\d{4}-\d\d-\d\d))?$")
# What's new shows an entry for readers as text, so Markdown would show as written.
RE_MARKUP = re.compile(r"[`*\[\]<>]")


@dataclasses.dataclass
class Line:
    line: int                 # in ChangeLog.md, from 1
    part: str                 # 'intro', 'readers', 'developers' or 'began'
    version: str | None       # 'Unreleased' or '1.2.0'; None outside a version
    released: str | None      # the version's date, YYYY-MM-DD
    heading: str | None       # the ### it stands under, or is; None above any
    kind: str                 # 'h1', 'h2', 'h3', 'para' or 'entry'
    words: str                # as the file has it, Markdown and all


def parse(text: str) -> list[Line]:
    """Every block of the file, a heading, a paragraph or an entry, in its order.

    Raises on what What's new could not show, or would silently miss: a
    version's heading that is neither for readers nor for developers,
    anything in a version but an entry under one, an entry for readers with
    Markdown in it, an entry above every heading.
    """
    out: list[Line] = []
    part, version = "intro", None
    released = heading = None
    for i, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("# "):
            out.append(Line(i, part, None, None, None, "h1", line[2:].strip()))
        elif line.startswith("## "):
            m = RE_VERSION.match(line)
            version, released, heading = (m[1], m[2], None) if m else (None, None, None)
            part = "readers" if m else "began"
            out.append(Line(i, part, version, released, None, "h2", line[3:].strip()))
        elif line.startswith("### "):
            heading = line[4:].strip()
            if version and heading not in FOR_READERS | {FOR_DEVELOPERS}:
                raise ValueError(f"ChangeLog.md:{i}: {heading!r} is not a heading of Keep a"
                                 f" Changelog, nor {FOR_DEVELOPERS!r}")
            mine = "developers" if heading == FOR_DEVELOPERS else ("readers" if version else "began")
            out.append(Line(i, mine, version, released, heading, "h3", heading))
        elif line.startswith("- "):
            if heading is None:
                raise ValueError(f"ChangeLog.md:{i}: an entry stands under a '###' heading")
            words = line[2:].strip()
            mine = "developers" if heading == FOR_DEVELOPERS else ("readers" if version else "began")
            if mine == "readers" and RE_MARKUP.search(words):
                raise ValueError(f"ChangeLog.md:{i}: an entry for readers is plain text,"
                                 f" shown as written: {words!r}")
            out.append(Line(i, mine, version, released, heading, "entry", words))
        elif version:
            raise ValueError(f"ChangeLog.md:{i}: a version holds only entries, each one line"
                             f" begun by '- ', under a heading")
        else:
            out.append(Line(i, part, None, None, heading, "para", line.strip()))
    return out


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args],
                          capture_output=True, text=True, check=True).stdout


def written() -> dict[int, datetime.datetime]:
    """When each line of ChangeLog.md was written: its commit's time, where it
    was made.  A line not yet committed is not here; -M follows a line moved
    within the file, as entries are when a release is cut."""
    try:
        out = _git("blame", "--porcelain", "-M", "--", CHANGELOG.name)
    except (OSError, subprocess.CalledProcessError):   # no git, or not yet committed
        return {}
    when, line, commits = {}, 0, {}
    sha = None
    for row in out.splitlines():
        m = re.match(r"^([0-9a-f]{40}) \d+ (\d+)", row)
        if m:
            sha, line = m[1], int(m[2])
            commits.setdefault(sha, {})
        elif row.startswith("committer-time "):
            commits[sha]["time"] = int(row.split()[1])
        elif row.startswith("committer-tz "):
            tz = row.split()[1]
            sign = -1 if tz[0] == "-" else 1
            commits[sha]["tz"] = datetime.timezone(
                sign * datetime.timedelta(hours=int(tz[1:3]), minutes=int(tz[3:5])))
        elif row.startswith("\t"):
            c = commits[sha]
            when[line] = datetime.datetime.fromtimestamp(c["time"], c["tz"])
    return when
