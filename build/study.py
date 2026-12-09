"""The British Study Edition's notes, one reviewed paper at a time.

The edition's 404 `\\fnst` notes are not imported: each is read, checked and
edited by hand (Tigran, 2026-10-18), so that a note asserts as fact nothing a
reader could not check, and a paper reaches the site only with its reviewed copy,
data/study/NNN.toml.  A paper without one has no study notes.  The rules of
that review are data/study/README.md; this module holds a copy to them where
a machine can:

  * Every `\\fnst` and `\\bibitem` of the paper, as the edition has them, is
    in the copy exactly once: carried, as a [[note]] or [[source]], or
    [[dropped]] with the reason.  Each names its original by `origin`, 16 hex
    digits of the SHA-256 of what it was made from.  The edition itself is
    not read: it is retired, and since 2026-12-09 the build holds a copy to
    data/study/origins.tsv, the list of the edition's notes and sources by
    paper, place and origin, made of it once at its last commit (ORIGINS,
    below; tools/study/draft.py --check holds the list to the edition, by
    hand, at the research stage).  A source the edition lacks may
    be added, `origin = "none"`, where the review finds the work a note quotes:
    Ellen G. White's, which Paper 1's notes quote and the edition does not list.
    So may a note, where what the review found is not the editor's to sign:
    at 2:1.1 the note on "touching" is Tigran's, and Block's finding that the
    paragraph's verses are Nave's a note of its own, credited to Block
    (Tigran, 2026-10-19).
  * A paper not yet reviewed may hold notes written ahead of its turn,
    `ahead = true` (Tigran, 2026-11-15): a note points only to a note that is
    on the site, so where a pointer is worth having, the note it points to is
    written in its own paper, reviewed and ruled on like any other, though the
    paper's review is months away (103:8.6 and 112:3.2, which the Foreword's
    notes had pointed to since 2026-10-19).  Such a copy
    carries what it carries: the edition's other notes and sources there are
    neither carried nor dropped and wait for the review, and so does Block's
    chart, which the copy names only if a note of it is credited to him.
    Everything else holds, an origin unknown or claimed twice above all.  The
    review of the paper takes the key out.
  * The copy names the chart of Matthew Block's it was checked against, the
    address `data/block/MANIFEST.tsv` gives the paper's chart, or "none".
    A chart revised since, or a chart where there was none, fails the build:
    a note on a human source is never older than the chart it relies on.  It
    names the chart's date too, `chart_date`, as Block dates it on its first
    page, which the card's credit gives (Tigran, 2026-10-19): the address's
    month is when it was uploaded, 2023-07 for a chart of March 14, 2023.  The
    build reads no PDF, so it holds the date only to be no later than that
    month, which all 139 dated charts were (2026-10-19); tests/test_study.py
    holds it to the chart itself.
  * A note credited to Block that corrects his chart from the original says
    what it gives for his, `corrects`, and the card's credit says so (Tigran,
    2026-10-19): at 2:7.6, p. 788 for his 610.  Only such a note may.
  * A work that can be read freely in Tigran's library has its page there, the
    `url` of its line in `data/block/LIBRARY.tsv`, which the Bibliography and
    a card link (Tigran, 2026-10-25).  An anonymous request answered that,
    which the build cannot ask: it holds the line to its form and its page to
    its file.  That list is committed and holds only such works, `public` yes:
    it is the public lines of the full record, `data/block/originals/
    LIBRARY.tsv`, which is kept by hand beside the works and is not committed,
    the rest of its lines naming what the library keeps behind a login (Tigran,
    2026-12-07).  A line that is not public fails the build, and so does the
    list's absence, which until 2026-12-09 built a Bibliography with no page
    linked and said nothing.
  * A note stands in the press text after the words its `after` gives, which
    occur once in the paragraph and end a word.  The study text is British
    and metricated (23:3.2 "299,789 kilometres" for "186,280 miles"), so an
    offset in it says nothing about the press's.

A note becomes a footnote of kind 'study' on its paragraph, appended after the
press's own notes: `footnote.ord`, and with it every 1955 reading's key and
its /…#note… link, must never move because a study note came before it.  Its
marker carries a number, from 1 in each paper in reading order.
"""

from __future__ import annotations

import collections
import dataclasses
import datetime
import hashlib
import pathlib
import re
import tomllib
import urllib.parse

from . import bibleref, texmath
from .expand import Expander, Note, Span, _raw
from .problems import Report
from .readers import study as reader
from .render import render, strip_tags
from .study_macros import ITALIC_OPENERS, SUBS, TABLE

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "study"
RE_FILE = re.compile(r"\d{3}\.toml")
RE_TARGET = re.compile(r"p(\d+) (\d+):(\d+)")
RE_MONTH = re.compile(r"/uploads/(\d{4})/(\d{2})/")
RE_HEB = re.compile(r"\\textheb\s*\{([^{}]*)\}")
SENTINEL = 0xE000                    # a private-use character stands for each $...$
FIG_SENTINEL = SENTINEL + 0x800      # and one for each \figure, put back after render()
FIGURES = DATA / "figures"           # \figure{name}: data/study/figures/name.svg
RE_FIGURE = re.compile(r"[a-z][a-z0-9-]*")
RE_DOLLAR = re.compile(r"\$([^$]*)\$")
# A hyphen that begins a word, a suffix's or an ending's ("the Latin suffix
# -tia", "-el/-al"): a browser may break a line after any hyphen, and left
# "-" alone at a line's end (Tigran, 2026-10-18).  Held to its letters.
RE_LEADING_HYPHEN = re.compile(r"(?:^|(?<=[\s(\[/“‘]))-[^\W\d_]+")
# Words joined by ties (~, \,) break as one, and a long run of them leaves a
# gap at the end of the line before it: "Sir~Arthur~S.\,Eddington" did
# (Tigran, 2026-10-18).  A tie goes after a title or an abbreviation (Dr~, p.~)
# and inside a reference (Psalms~104:2), never through a whole name.
# Measured between the places a line may break anyway: a space, a dash, a slash.
RE_TIED = re.compile(r"[^\s\u00a0\u202f—–/-]+(?:[\u00a0\u202f][^\s\u00a0\u202f—–/-]+)+")
TIED_MAX = 24
# What is typed against a formula stays on its line, as TeX sets it, which
# breaks a line at a space: to a browser a formula is a box, with a break
# allowed on either side of it, and 14:1.9's ", ε > 0" began a line
# (2026-11-11).  The punctuation that opens or closes around it, always; and
# whatever else is typed against it, an ordinal's "th", a number, where that is
# short and has no hyphen or dash, after which a line may break anyway.
RE_MATH_RUN = re.compile(f"[^\\s\u00a0\u202f]*[{chr(SENTINEL)}-{chr(FIG_SENTINEL - 1)}][^\\s\u00a0\u202f]*")
GLUE_MAX = 16


def glued(text: str) -> list[tuple[int, int]]:
    """Where each formula of `text`, a private-use character, and what is typed
    against it are to be kept together: (start, end), more than the formula."""
    out = []
    for m in RE_MATH_RUN.finditer(text):
        run = m.group()
        at = [k for k, c in enumerate(run) if SENTINEL <= ord(c) < FIG_SENTINEL]
        left, right = run[:at[0]], run[at[-1] + 1:]
        if len(left) > GLUE_MAX or re.search("[-–—]", left):
            left = re.search(r"[(\[“‘]*$", left).group()
        if len(right) > GLUE_MAX or re.search("[-–—]", right):
            right = re.match(r"[,.;:!?)\]’”]*", right).group()
        a, b = m.start() + at[0] - len(left), m.start() + at[-1] + 1 + len(right)
        if b - a > 1:
            out.append((a, b))
    return out
# A paragraph's reference is a link only as \bibref sets it; written bare,
# 187:4.1, it is text, and nothing said so: Paper 11's review wrote all 49 of
# its references so, and Tigran asked why none was a link (2026-11-05).
RE_BIBREF = re.compile(r"\\bibref\s*(?:\[[^\]]*\])?\s*\{[^}]*\}")
RE_BARE_REF = re.compile(r"(?<![\w\[.])\d{1,3}:\d{1,2}\.\d{1,3}(?![\w])")

KEYS = {"paper", "chart", "chart_date", "ahead", "study", "reviewed", "source", "note", "dropped"}
SOURCE_KEYS = {"key", "origin", "tex"}
NOTE_KEYS = {"at", "after", "origin", "tex", "credit", "corrects"}
DROPPED_KEYS = {"at", "key", "origin", "why"}
ADDED = "none"                       # the origin of a note or source the review added


@dataclasses.dataclass
class Curated:
    paper: int
    path: pathlib.Path
    sha256: str
    chart: str
    chart_date: datetime.date | None
    ahead: bool                      # notes written ahead of the paper's review
    sources: list[dict]
    notes: list[dict]
    dropped: list[dict]


@dataclasses.dataclass
class Built:
    """What attach() made: the rows store() writes once the text is loaded."""
    papers: list[dict]
    sources: list[dict]
    notes: list[dict]


# -- the edition's notes and sources, by their origins ------------------------
#
# The British Study Edition is retired, and the build does not read it (Tigran,
# 2026-12-07): what a reviewed paper's file is held to is ORIGINS, a list made
# of the edition once, at its last commit, a line to each of its notes and
# sources.  One form, written and read here, so that the tool that makes the
# list (tools/study/draft.py --origins, into var/study/, copied by hand) and
# the build that reads it cannot drift.

ORIGINS = DATA / "origins.tsv"
ORIGINS_COLUMNS = ("paper", "kind", "at", "origin")
ORIGINS_HEAD = """\
# The British Study Edition's notes and sources, a line to each: its paper,
# whether a note (\\fnst) or a source (\\bibitem), where it stands (a note's
# paragraph, a source's key), and its origin, 16 hex digits of the SHA-256 of
# what the edition has there (build/readers/study.py).  None of its words.
#
# Made once, from the edition at {commit},
# its last commit, by tools/study/draft.py --origins, and never changed: the
# edition is retired (2026-11-22) and the build does not read it.  A reviewed
# paper's file (NNN.toml, here) is held to these lines, every note and source
# carried or dropped exactly once (build/study.py), and so is a question of
# the quiz that a note answers (build/quiz.py).  tools/study/draft.py --check
# holds the list to the edition, and `make check` to its own count and digest
# (verify/expectations.toml [study]).
"""
RE_ORIGIN = re.compile(r"[0-9a-f]{16}")
RE_PARA_REF = re.compile(r"(\d{1,3}):\d{1,2}\.\d{1,3}")


@dataclasses.dataclass(frozen=True, slots=True)
class OriginalNote:
    ref: str
    origin: str


@dataclasses.dataclass(frozen=True, slots=True)
class OriginalSource:
    key: str
    origin: str


@dataclasses.dataclass(slots=True)
class Originals:
    """A paper's notes and sources in the edition, in its order."""
    notes: list[OriginalNote]
    sources: list[OriginalSource]


def origins_text(papers: dict, commit: str) -> str:
    """ORIGINS as it is written: of `papers`, {n: readers.study.Paper}, the
    edition whole as its reader read it at `commit`."""
    rows = []
    for n in sorted(papers):
        rows += [(n, "note", x.ref, x.origin) for x in papers[n].notes]
        rows += [(n, "source", x.key, x.origin) for x in papers[n].sources]
    return (ORIGINS_HEAD.format(commit=commit) + "\t".join(ORIGINS_COLUMNS) + "\n"
            + "".join("\t".join(map(str, r)) + "\n" for r in rows))


def load_origins(report, path: pathlib.Path = ORIGINS) -> dict[int, Originals] | None:
    """{paper: Originals} as ORIGINS lists them; a paper without a line has
    neither note nor source in the edition.  None, and a hard failure, where
    the list is absent or out of form: the papers are then held to nothing,
    and the build fails for that."""
    where = f"data/study/{path.name}"
    if not path.is_file():
        report.hard("study-origins-absent", where,
                    "the list of the edition's notes and sources, which the reviewed papers are held to")
        return None
    lines = [x for x in path.read_text(encoding="utf-8").split("\n") if x and not x.startswith("#")]
    if not lines or tuple(lines[0].split("\t")) != ORIGINS_COLUMNS:
        report.hard("study-origins-form", where, f"its columns are {', '.join(ORIGINS_COLUMNS)}")
        return None
    out: dict[int, Originals] = {}
    bad = 0
    for i, line in enumerate(lines[1:], 1):
        f = line.split("\t")
        m = RE_PARA_REF.fullmatch(f[2]) if len(f) == 4 else None
        ok = (len(f) == 4 and f[0].isdigit() and str(int(f[0])) == f[0] and int(f[0]) in reader.PAPERS
              and f[1] in ("note", "source") and RE_ORIGIN.fullmatch(f[3])
              and (m is not None and m[1] == f[0] if f[1] == "note" else bool(f[2].strip()) and f[2] == f[2].strip()))
        if not ok:
            report.hard("study-origins-form", f"{where} row {i}", f"{line!r}: paper, note or source,"
                        " its paragraph in that paper or its key, and 16 hex digits")
            bad += 1
            continue
        o = out.setdefault(int(f[0]), Originals([], []))
        if f[1] == "note":
            o.notes.append(OriginalNote(f[2], f[3]))
        else:
            o.sources.append(OriginalSource(f[2], f[3]))
    return None if bad else out


def origins_sha256(path: pathlib.Path = ORIGINS) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


EXPECT = ROOT / "verify" / "expectations.toml"


def check(block: dict, path: pathlib.Path = ORIGINS, expect: pathlib.Path = EXPECT) -> int:
    """`make check`: the list of the edition's notes and sources is the one
    made of it, to the line: its counts and the file's SHA-256 as
    verify/expectations.toml [study] holds them, so that a line lost or
    changed fails here, on any machine, where only the edition could say so
    otherwise.  Then, to read: what of it is on the site, and Block's charts.
    Until 2026-12-09 this section surveyed the edition itself, all 197 papers
    (checks/check_study.py)."""
    report = Report()
    origins = load_origins(report, path)
    if origins is None:
        return report.emit() or 1
    with open(expect, "rb") as fh:
        want = tomllib.load(fh).get("study", {})
    got = {"study_footnotes": sum(len(o.notes) for o in origins.values()),
           "papers_with_notes": sum(1 for o in origins.values() if o.notes),
           "human_sources": sum(len(o.sources) for o in origins.values()),
           "papers_with_sources": sum(1 for o in origins.values() if o.sources),
           "origins_sha256": origins_sha256(path)}
    rc = 0
    for k, v in got.items():
        ok = want.get(k) == v
        shown = f"{v:>7,}" if isinstance(v, int) else f"  {v[:12]}"
        print(f"  {k:20} {shown}" + ("" if ok else f"   EXPECTED {want.get(k)} (verify/expectations.toml [study])"))
        rc |= not ok
    curated = load_curated(Report())
    done = sorted(n for n, c in curated.items() if not c.ahead)
    ahead = sorted(n for n, c in curated.items() if c.ahead)
    left = [n for n, o in sorted(origins.items()) if o.notes and n not in done]
    print(f"  on the site: {len(done)} papers reviewed ({', '.join(map(str, done)) or 'none yet'});"
          f" {len(left)} with notes of the edition still to review")
    if ahead:
        print(f"  with notes written ahead of their review: {', '.join(map(str, ahead))}")
    if block["charts"] is None:
        print("  Block's charts: no MANIFEST.tsv   EXPECTED data/block/MANIFEST.tsv, which is committed")
        rc = 1
    else:
        print(f"  Block's charts: {len(block['charts'])} papers, manifest {block['sha256'][:12]}")
    if block["library"] is None:
        print("  the library's map: no LIBRARY.tsv   EXPECTED data/block/LIBRARY.tsv, which is committed")
        rc = 1
    else:
        print(f"  the library's map: {len(block['library'])} works a reader can open there,"
              f" {block['library_sha256'][:12]}")
    return rc


def load_curated(report, root: pathlib.Path = DATA) -> dict[int, Curated]:
    out: dict[int, Curated] = {}
    if not root.is_dir():
        return out
    for f in sorted(root.iterdir()):
        if f.suffix != ".toml":
            continue
        where = f"data/study/{f.name}"
        if not RE_FILE.fullmatch(f.name):
            report.hard("study-file-name", where, "a paper's notes are data/study/NNN.toml")
            continue
        raw = f.read_bytes()
        try:
            doc = tomllib.loads(raw.decode("utf-8"))
        except tomllib.TOMLDecodeError as e:
            report.hard("study-toml", where, str(e))
            continue
        bad = (set(doc) - KEYS
               | {f"source.{k}" for s in doc.get("source", []) for k in set(s) - SOURCE_KEYS}
               | {f"note.{k}" for s in doc.get("note", []) for k in set(s) - NOTE_KEYS}
               | {f"dropped.{k}" for s in doc.get("dropped", []) for k in set(s) - DROPPED_KEYS})
        if bad:
            report.hard("study-unknown-key", where, ", ".join(sorted(bad)))
            continue
        missing = ({k for k in ("paper", "chart") if k not in doc}
                   | {f"source.{k}" for s in doc.get("source", []) for k in SOURCE_KEYS - set(s)}
                   | {f"note.{k}" for s in doc.get("note", []) for k in NOTE_KEYS - {"credit", "corrects"} - set(s)}
                   | {f"dropped.{k}" for s in doc.get("dropped", []) for k in ("origin", "why")
                      if k not in s}
                   | {"dropped.at or dropped.key" for s in doc.get("dropped", [])
                      if ("at" in s) == ("key" in s)})
        if missing:
            report.hard("study-missing-key", where, ", ".join(sorted(missing)))
            continue
        if doc["paper"] != int(f.stem):
            report.hard("study-file-paper", where, f"says paper {doc['paper']}")
            continue
        dated = doc.get("chart_date")
        if (dated is None) != (doc["chart"] == "none"):
            report.hard("study-chart-date", where,
                        "a chart is named with its date, chart_date = YYYY-MM-DD, and none without")
            continue
        if dated is not None and type(dated) is not datetime.date:
            report.hard("study-chart-date", where, f"chart_date = {dated!r} is not a date")
            continue
        ahead = doc.get("ahead", False)
        if type(ahead) is not bool:
            report.hard("study-ahead", where, f"ahead = {ahead!r} is neither true nor false")
            continue
        out[doc["paper"]] = Curated(doc["paper"], f, hashlib.sha256(raw).hexdigest(),
                                    doc["chart"], dated, ahead, doc.get("source", []),
                                    doc.get("note", []), doc.get("dropped", []))
    return out


def attach(papers, curated: dict[int, Curated], origins: dict[int, Originals] | None, block: dict,
           report, hyphenator=None) -> Built:
    """Account for each admitted paper's notes and put them on the press text.

    `origins` is the edition's notes and sources as load_origins() gives them,
    which each paper's file is held to; None, where the list could not be read
    and the build has failed for it, holds the files to nothing.

    Appends to each paragraph's `ex.notes` and `ex.spans`, before load_text
    renders it, so that one render gives `html` and `html_hy` with the markers.
    """
    built = Built([], [], [])
    if not curated:
        return built
    paras = {q.ref: q for p in papers for q in p.paragraphs}
    order = {q.ref: i for i, q in enumerate(q for p in papers for q in p.paragraphs)}
    library = _library(block, report)
    # The notes' Bible references, links to the King James Version (build/bibleref.py).
    bible = bibleref.Recognizer.load()
    if bible is None:
        report.hard("study-bible-kjv", "var/bible.db", "the Bible is not built, and the notes link to it (make bible)")
    for n, cur in sorted(curated.items()):
        where = f"data/study/{cur.path.name}"
        if origins is not None:
            _account(cur, origins.get(n, Originals([], [])), where, report)
        dated = _chart(cur, block, where, report)
        sources = _sources(cur, paras, library, where, report)
        notes = _notes(cur, paras, order, sources, where, report, hyphenator, bible)
        built.papers.append({"paper_n": n, "file_sha256": cur.sha256,
                             "block_url": None if cur.chart == "none" else cur.chart,
                             "block_date": dated, "n_notes": len(notes),
                             "n_dropped": sum(1 for d in cur.dropped if "at" in d),
                             "ahead": int(cur.ahead)})
        built.sources.extend(sources.values())
        built.notes.extend(notes)
    one_work_one_key(built.sources, report)
    # A reference listed as carried that no note makes any more: the list is
    # exactly what the notes make, as tests/known-oracle-deltas.tsv is.
    for at, words, k in bible.stale() if bible is not None and len(curated) > 1 else ():
        report.hard("study-bible-carried", f"{bibleref.KNOWN.name}",
                    f"{at} {words!r} ({k}) is listed, and no note there makes it")
    return built


def one_work_one_key(sources: list[dict], report) -> None:
    """A key names one work in every paper, and a work has one key: the
    Bibliography (/lists/bibliography) lists a work once, by its key, with every
    note that cites it, in whichever paper (Tigran, 2026-10-19)."""
    html_of: dict[str, tuple[int, str]] = {}
    key_of: dict[str, tuple[int, str]] = {}
    for s in sources:
        where = f"data/study/{s['paper_n']:03d}.toml {s['key']}"
        n, html = html_of.setdefault(s["key"], (s["paper_n"], s["html"]))
        if html != s["html"]:
            report.hard("study-source-key", where,
                        f"Paper {n} has {s['key']} for another work, or words it differently")
        n, key = key_of.setdefault(s["html"], (s["paper_n"], s["key"]))
        if key != s["key"]:
            report.hard("study-source-key", where, f"Paper {n} has this work as {key}")


def _account(cur: Curated, orig: Originals, where: str, report) -> None:
    """Each original carried or dropped exactly once, and nothing else claimed.
    `orig` is the paper's notes and sources in the edition, as ORIGINS lists
    them; until 2026-12-09 the edition itself was read for them.

    A paper whose notes are ahead of its review (`ahead`) carries or drops no
    original twice either, but leaves the rest for the review."""
    have_n = collections.Counter(x.origin for x in orig.notes)
    have_s = collections.Counter(x.origin for x in orig.sources)
    ref_of = {x.origin: x.ref for x in orig.notes}
    key_of = {x.origin: x.key for x in orig.sources}
    got_n = collections.Counter([x["origin"] for x in cur.notes if x["origin"] != ADDED]
                                + [x["origin"] for x in cur.dropped if "at" in x])
    got_s = collections.Counter([x["origin"] for x in cur.sources if x["origin"] != ADDED]
                                + [x["origin"] for x in cur.dropped if "key" in x])
    for o in sorted(have_n - got_n) if not cur.ahead else ():
        report.hard("study-unaccounted", where,
                    f"the edition's note {o} at {ref_of[o]} is neither carried nor dropped")
    for o in sorted(got_n - have_n):
        report.hard("study-origin-unknown", where,
                    f"no note of the edition's in this paper is {o} (data/study/{ORIGINS.name}),"
                    " or it is claimed twice")
    for o in sorted(have_s - got_s) if not cur.ahead else ():
        report.hard("study-unaccounted", where,
                    f"the edition's source {key_of[o]} ({o}) is neither carried nor dropped")
    for o in sorted(got_s - have_s):
        report.hard("study-origin-unknown", where,
                    f"no \\bibitem of the edition's in this paper is {o}, or it is claimed twice")
    for x in cur.notes + [d for d in cur.dropped if "at" in d]:
        if x["origin"] in ref_of and ref_of[x["origin"]] != x["at"]:
            report.hard("study-moved", where,
                        f"{x['origin']} is the edition's note at {ref_of[x['origin']]},"
                        f" not at {x['at']}")
    for d in cur.dropped:
        if "key" in d and d["origin"] in key_of and key_of[d["origin"]] != d["key"]:
            report.hard("study-moved", where,
                        f"{d['origin']} is the edition's {key_of[d['origin']]}, not {d['key']}")


def _chart(cur: Curated, block: dict, where: str, report) -> str | None:
    """The date of the chart the notes were checked against, 'YYYY-MM-DD', or None."""
    if block["charts"] is None:
        report.hard("block-manifest-missing", _listed(block, "MANIFEST.tsv"),
                    "the list of Block's charts is not here: it is committed, restore it")
        return None
    row = block["charts"].get(cur.paper)
    if cur.chart == "none":
        if row and not cur.ahead:        # ahead of its review, the chart waits for it
            report.hard("block-chart-new", where,
                        f"Block has charted Paper {cur.paper} since it was reviewed"
                        f" ({row['url']}): review its notes against the chart")
        return None
    if not row or row["url"] != cur.chart:
        report.hard("block-chart-revised", where,
                    f"reviewed against {cur.chart}; the manifest now lists"
                    f" {row['url'] if row else 'no chart'}: review its notes against it")
        return None
    m = RE_MONTH.search(cur.chart)
    if not m:
        report.hard("block-chart-month", where, f"no /uploads/YYYY/MM/ in {cur.chart}")
        return None
    d = cur.chart_date
    if (d.year, d.month) > (int(m[1]), int(m[2])):
        report.hard("study-chart-date", where,
                    f"chart_date = {d} is after the chart was uploaded, {m[1]}-{m[2]}")
        return None
    return d.isoformat()


LIBRARY_COLUMNS = ("key", "file", "url", "public")
LIBRARY_ROOT = "/Books/"            # the library's root: a file's page is #/item/ and its path under it


def _listed(block: dict, name: str) -> str:
    """One of data/block/'s lists, as a message names it."""
    path = block["path"] / name
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)


def library_form(rows: list[dict], where: str, report) -> list[dict]:
    """The lines of a map of the library that hold to their form, the others
    reported: its key once, `public` yes or no, and its page the library's for
    its file, `#/item/` and the file's path under /Books, so that the two
    columns cannot drift apart.  The host is the file's to name: no address is
    written here.  For the committed map, and for the full record where it is
    (tests/test_block.py)."""
    if rows and not set(LIBRARY_COLUMNS) <= set(rows[0]):
        report.hard("library-columns", where, f"needs the columns {', '.join(LIBRARY_COLUMNS)}")
        return []
    good: list[dict] = []
    seen: set[str] = set()
    for r in rows:
        at = f"{where} {r['key']}"
        if r["key"] in seen:
            report.hard("library-key-twice", at, "a work has one line")
        seen.add(r["key"])
        if r["public"] not in ("yes", "no"):
            report.hard("library-public", at, f"public = {r['public']!r}: yes or no")
            continue
        page = "#/item/" + urllib.parse.quote(r["file"].removeprefix(LIBRARY_ROOT))
        if not r["file"].startswith(LIBRARY_ROOT) or not r["url"].startswith("https://") \
                or not r["url"].endswith(page):
            report.hard("library-url", at, f"{r['url']} is not the page of {r['file']}, https://…/{page}")
            continue
        good.append(r)
    return good


def _library(block: dict, report) -> dict[str, str]:
    """{key: page} for the works of data/block/LIBRARY.tsv, each of which an
    anonymous reader can open: the list is committed, and holds no other."""
    where = _listed(block, "LIBRARY.tsv")
    rows = block.get("library")
    if rows is None:
        report.hard("library-missing", where,
                    "the map of the works that can be read in the library is not here: it is committed, restore it")
        return {}
    out: dict[str, str] = {}
    for r in library_form(rows, where, report):
        if r["public"] != "yes":
            report.hard("library-private", f"{where} {r['key']}",
                        "public = no: this list is committed and holds only what a reader who has not logged in"
                        " can open; the line belongs to originals/LIBRARY.tsv alone")
            continue
        out[r["key"]] = r["url"]
    return out


def _sources(cur: Curated, paras, library: dict[str, str], where: str, report) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for s in cur.sources:
        if s["key"] in out:
            report.hard("study-source-twice", where, s["key"])
            continue
        text, html, _ = expand(s["tex"], paras, {}, f"{where} {s['key']}", report)
        out[s["key"]] = {"paper_n": cur.paper, "key": s["key"],
                         "origin": None if s["origin"] == ADDED else s["origin"],
                         "text": text, "html": html, "url": library.get(s["key"]), "cited": 0}
    return out


def _notes(cur: Curated, paras, order, sources, where, report,
           hyphenator=None, bible=None) -> list[dict]:
    out: list[dict] = []
    last = None
    per_para: collections.Counter = collections.Counter()
    for i, nt in enumerate(cur.notes, 1):
        at = f"{where} note {i} ({nt['at']})"
        # Set first, so that what it cites is counted even if it cannot be placed.
        text, html, cites = expand(nt["tex"], paras, sources, at, report, bible=bible, note_at=nt["at"])
        bare = RE_BARE_REF.search(RE_BIBREF.sub("", nt["tex"] + " " + nt.get("corrects", "")))
        if bare:
            report.hard("study-bare-ref", at, f"{bare[0]} is written bare, and links only as "
                        f"\\bibref[{bare[0]}]{{p… …}}")
        html_hy = (expand(nt["tex"], paras, sources, at, Report(), hyphenator, bible=bible, note_at=nt["at"])[1]
                   if hyphenator else html)
        for c in cites:
            if c in sources:
                sources[c]["cited"] += 1
        q = paras.get(nt["at"])
        if q is None or q.paper != cur.paper:
            report.hard("study-no-paragraph", at, f"Paper {cur.paper} has no {nt['at']}")
            continue
        a = _anchor(q.ex.text, nt["after"], at, report)
        if a is None:
            continue
        place = (order[q.ref], a)
        if last is not None and place < last:
            report.hard("study-order", at, "notes are listed in the order of the text")
        last = place
        credit = nt.get("credit")
        if credit == "block" and cur.chart == "none":
            report.hard("study-credit", at, "credited to Block's chart, and the paper has none")
        corrects = None
        if "corrects" in nt:
            if credit != "block":
                report.hard("study-corrects", at, "corrects Block's chart, and is not credited to it")
            ctext, corrects, ccites = expand(nt["corrects"], paras, sources, at, report,
                                             bible=bible, note_at=nt["at"], carry=False)
            if ccites or not ctext.strip():
                report.hard("study-corrects", at, "`corrects` says what it gives for Block's, citing nothing")
        k = per_para[q.ref]
        per_para[q.ref] += 1
        num = len(out) + 1
        key = f"st{q.paper}_{q.section}_{q.n}_{k}"
        hs = bool(cites) or credit == "block"
        q.ex.notes.append(Note(a, "study", nt["tex"], text, [], html, html_hy))
        q.ex.spans.append(Span(a, a, "fnref", {"kind": "study", "key": key, "n": num, "hs": hs}))
        out.append({"paper_n": cur.paper, "ref": q.ref, "ord": len(q.ex.notes) - 1,
                    "num": num, "key": key, "after": nt["after"],
                    "origin": None if nt["origin"] == ADDED else nt["origin"],
                    "human_source": int(hs), "credit": credit, "corrects": corrects,
                    "cites": cites})
    for s in sources.values():
        if not s["cited"]:
            report.hard("study-source-uncited", where,
                        f"{s['key']} is carried and no note cites it: drop it, with the reason")
    return out


def _anchor(text: str, after: str, where: str, report) -> int | None:
    """The offset just after `after`, which occurs once and is whole words."""
    if not after or after != after.strip():
        report.hard("study-after", where, f"{after!r}: no leading or trailing space")
        return None
    i = text.find(after)
    if i < 0:
        report.hard("study-after", where, f"{after!r} is not in the paragraph")
        return None
    if text.find(after, i + 1) >= 0:
        report.hard("study-after", where, f"{after!r} occurs more than once: say more")
        return None
    a = i + len(after)
    if (i > 0 and text[i - 1].isalnum() and after[0].isalnum()) or \
            (a < len(text) and text[a - 1].isalnum() and text[a].isalnum()):
        report.hard("study-after", where, f"{after!r} begins or ends inside a word")
        return None
    return a


def expand(tex: str, paras, sources: dict, where: str, report,
           hyphenator=None, *, table: dict = TABLE, subs=SUBS, ref_of=None,
           textheb: bool = False, odd: list | None = None, calls: dict | None = None,
           ties: bool = True, bible=None, note_at: str = "",
           carry: bool = True) -> tuple[str, str, list[str]]:
    """A note's or a source's TeX -> (text, html, the keys it cites, in order).

    `$...$` is taken out first, each replaced by one private-use character, and
    put back as MathML into the rendered HTML; so math inside a macro's
    argument stays where it was.  `text` is what the HTML says, tags stripped,
    which makes the round trip hold by construction.  With a `hyphenator`, the
    HTML carries the book's soft hyphens (build/hyphen.py), and `text` is
    still what it says without them.

    A translator's note is set by this too, the same lineage (build/translation.py):
    with its own `table` and `subs`; `ref_of`, which takes a \\bibref's target,
    (paper, section, n) as the translation numbers it, to our reference, or
    None where it is not ours to link; `textheb`, its Hebrew written word by
    word reversed, as the study edition's is (trap 32), to be turned; and
    `odd`, a list, which takes each \\bibref whose words disagree with its
    target as (words, target), set as its TeX sets it, the words linking the
    target, for the caller to hold to its declared list; `calls` of its own;
    and no `ties`, the warning of a long run of ties, which a study note's
    review mends and a translator's TeX is his to set.  Their defaults are the
    study notes'.

    `bible`, a build/bibleref.py Recognizer, makes each Bible reference in the
    text a link to the King James Version, over its own words; `note_at` is
    the note's paragraph, by which its references with no book named are
    listed, and `carry` False takes none of those (a note's `corrects`, whose
    numbers are Block's slips).  A study note's, not a translator's: his cite
    the Synodal Bible, numbered otherwise.
    """
    if any(SENTINEL <= ord(c) < SENTINEL + 0x1000 for c in tex):
        report.hard("study-private-use", where, "the TeX holds a private-use character")
        return "", "", []
    if textheb:
        if len(RE_HEB.findall(tex)) != tex.count("\\textheb"):
            report.hard("study-hebrew", where, "a \\textheb holding a brace: its words cannot be turned")
            return "", "", []
        tex = RE_HEB.sub(lambda m: "\\textheb{" + " ".join(reversed(m[1].split())) + "}", tex)
    dollars = reader.unescaped(tex, "$")
    if len(dollars) % 2:
        report.hard("study-math-unpaired", where, "an odd number of $")
        return "", "", []
    maths, pieces, last = [], [], 0
    for a, b in zip(dollars[::2], dollars[1::2]):
        pieces += [tex[last:a], chr(SENTINEL + len(maths))]
        maths.append(tex[a + 1:b])
        last = b + 1
    src = "".join(pieces) + tex[last:]
    cites: list[str] = []

    def cite(exp, opts, args, tok):
        key = _raw(args[0]).strip() if args else ""
        if key not in sources:
            report.hard("study-cite-unknown", where, f"\\cite{{{key}}}: no such source in the paper")
        if key not in cites:
            cites.append(key)
        exp._emit(f"[{cites.index(key) + 1}]")

    def bibref(exp, opts, args, tok):
        target = _raw(args[0]).strip() if args else ""
        m = RE_TARGET.fullmatch(target)
        if not m:
            report.hard("study-bibref", where, f"\\bibref target {target!r}")
            return
        p, s, n = int(m[1]), int(m[2]), int(m[3])
        ref = f"{p}:{s}.{n}"
        shown = (opts[0] or ref).strip() if opts else ref
        ours = ref_of(p, s, n) if ref_of else ref
        if ours is None:
            report.hard("study-bibref", where, f"\\bibref target {target!r} is not ours to link")
            return
        href = "/" + ours
        if shown == f"{p}:{s}" and n == 1:
            href = f"/{p}:{s}"                   # a section, named by its first paragraph
        elif shown != ref:
            r = re.fullmatch(re.escape(ref) + r"--(\d+)", shown)
            end = f"{p}:{s}.{r[1]}" if r else None
            if r and end in paras and int(r[1]) > n:
                href = f"/{ref}-{r[1]}"
            elif odd is not None:
                odd.append((shown, ours))
            else:
                report.hard("study-bibref", where, f"shows {shown!r} for {target!r}")
                return
        if ours not in paras:
            report.hard("study-bibref", where, f"{ours}: no such paragraph")
            return
        start = exp.n
        exp._text(shown)
        exp.spans.append(Span(start, exp.n, "link", {"href": href}))

    def myurl(exp, opts, args, tok):
        url = _raw(args[0]).strip() if args else ""
        start = exp.n
        exp._emit(url)
        exp.spans.append(Span(start, exp.n, "link", {"href": url}))

    def bibfrac(exp, opts, args, tok):
        exp._emit(f"{_raw(args[0]).strip()}/{_raw(args[1]).strip()}")

    figs: list[str] = []

    def figure(exp, opts, args, tok):
        # A figure of the review's own (Tigran, 2026-11-05: the gyroscope at
        # 9:3.3): data/study/figures/<name>.svg, an <svg> alone, drawn inline
        # in the note, so that the offline copy and the card carry it with the
        # words.  Its labels are $...$, set by texmath as the note's math is,
        # so they are held to the same set and drawn from the same font; what
        # they say is in `text`, as everything the HTML says is.
        name = _raw(args[0]).strip() if args else ""
        path = FIGURES / f"{name}.svg"
        if not RE_FIGURE.fullmatch(name) or not path.is_file():
            report.hard("study-figure", where, f"\\figure{{{name}}}: no {FIGURES.name}/{name}.svg")
            return
        svg = path.read_text(encoding="utf-8").strip()
        if not (svg.startswith("<svg") and svg.endswith("</svg>")) or "<script" in svg:
            report.hard("study-figure", where, f"{path.name}: not one <svg> element")
            return
        try:
            svg = RE_DOLLAR.sub(lambda m: texmath.convert(m[1]), svg)
        except texmath.MathError as e:
            report.hard("study-math", where, f"{path.name}: {e}")
            return
        # One space where the file breaks a line between elements, so that
        # `text` reads "Ω ω mg r" where the labels stand, not a run of lines.
        figs.append(re.sub(r">\s+<", "> <", svg))
        exp._emit(chr(FIG_SENTINEL + len(figs) - 1))

    exp = Expander(table, set(), report, where, italic_openers=ITALIC_OPENERS,
                   calls={"cite": cite, "bibref": bibref, "myurl": myurl, "bibfrac": bibfrac,
                          "figure": figure, **(calls or {})},
                   subs=subs, forbid_comments=True)
    ex = exp.run(src)
    if bible is not None:
        ex.spans += [Span(a, b, "link", {"href": h})
                     for a, b, h in bible.find(ex.text, ex.spans, where, note_at, report, carry)]
    ex.spans += [Span(m.start(), m.end(), "nobreak") for m in RE_LEADING_HYPHEN.finditer(ex.text)]
    for m in RE_TIED.finditer(ex.text) if ties else ():
        run = m.group().strip("()[],.;:")
        name = len(re.split("[\u00a0\u202f]", run)) >= 3 and not re.search(r"\d:\d", run)
        if name or len(run) > TIED_MAX:
            report.warn("study-long-tie", where,
                        f"{m.group()!r} cannot break: tie after a title or an abbreviation only")
    for i in range(len(maths)):
        if ex.text.count(chr(SENTINEL + i)) != 1:
            report.hard("study-math-lost", where, f"${maths[i]}$ did not survive its macro")
    # Kept with what is typed against it (glued), unless that would cross
    # another span's edge, which render() cannot nest.
    for a, b in glued(ex.text):
        if not any(s.start < a < s.end < b or a < s.start < b < s.end for s in ex.spans):
            ex.spans.append(Span(a, b, "nobreak"))
    html = render(ex.text, ex.spans, shy=hyphenator.points(ex.text, ex.spans) if hyphenator else ())
    for i, m in enumerate(maths):
        try:
            # In the text a line may break in a formula, after a relation or a
            # binary operation (texmath.BINARY); a figure's label, above, is
            # one box in a place drawn for it.
            html = html.replace(chr(SENTINEL + i), texmath.convert(m, breaks=True))
        except texmath.MathError as e:
            report.hard("study-math", where, f"${m}$: {e}")
    for i, svg in enumerate(figs):
        if html.count(chr(FIG_SENTINEL + i)) != 1:
            report.hard("study-figure", where, "a \\figure did not survive its macro")
        html = html.replace(chr(FIG_SENTINEL + i), svg)
    return strip_tags(html).replace("\u00ad", ""), html, cites


def store(con, built: Built) -> None:
    """The study_* rows, once load_text has made each note its footnote."""
    con.executemany(
        "INSERT INTO study_paper VALUES (:paper_n, :file_sha256, :block_url,"
        " :block_date, :n_notes, :n_dropped, :ahead)", built.papers)
    source_id = {}
    for i, s in enumerate(built.sources, 1):
        con.execute("INSERT INTO study_source VALUES (?,?,?,?,?,?,?)",
                    (i, s["paper_n"], s["key"], s["origin"], s["text"], s["html"], s["url"]))
        source_id[(s["paper_n"], s["key"])] = i
    for nt in built.notes:
        (fid,) = con.execute(
            "SELECT f.id FROM footnote f JOIN paragraph p ON p.id = f.paragraph_id"
            " WHERE p.ref = ? AND f.ord = ? AND f.kind = 'study'", (nt["ref"], nt["ord"])).fetchone()
        con.execute("INSERT INTO study_note VALUES (?,?,?,?,?,?,?,?,?)",
                    (fid, nt["paper_n"], nt["num"], nt["key"], nt["origin"], nt["after"],
                     nt["human_source"], nt["credit"], nt["corrects"]))
        con.executemany("INSERT INTO study_cite VALUES (?,?,?)",
                        [(fid, source_id[(nt["paper_n"], k)], j)
                         for j, k in enumerate(nt["cites"]) if (nt["paper_n"], k) in source_id])
