"""The slips in a release of the Urantia Foundation's translation, as a report
for the Foundation.

    .venv/bin/python -m tools.uf.slips > var/uf/<name>.html
    .venv/bin/python -m tools.uf.slips --tsv > var/uf/<name>.tsv

Reads the zip the build reads (sources.toml, `[uf-ru]`), by the build's own
reader, and its line of the manifest beside it, for the day and the address
it was downloaded from, and writes nothing: the report is printed.  The site shows the release
as the Foundation made it, and what the build reads otherwise on the way to a
page (build/tr_html.py LATIN_STRESS, build/translation.py PART_SUBSTITUTE and
PARA_SUBSTITUTE, the slips it shows mended, each an entry of REVIEWED) is
here place by place, with what else a reading of every character finds.

Two kinds of finding.  What a scan finds and no one need judge is listed as
found: a word with letters of both alphabets.  What must be read before it is
called a slip is listed from REVIEWED, each entry held to the text, and a scan
stands behind each kind: a candidate that is neither reviewed nor declared
right (LEGIT) is named on stderr, so a new release cannot bring one unseen, and
an entry the text no longer has is named there too, mended.
"""

from __future__ import annotations

import argparse
import collections
import dataclasses
import datetime
import hashlib
import html
import io
import re
import sys
import zipfile

from build import config
from build.readers import _io, uf_html

ACUTE = "́"
# The Latin vowels with an acute that stand for a Cyrillic one with the stress
# mark (build/tr_html.py LATIN_STRESS), and the Cyrillic letter each stands for.
STRESS = {"á": "а", "é": "е", "ó": "о", "ý": "у"}
# A Latin letter and the Cyrillic one it is taken for.
ALIKE = dict(zip("AaBCcEeHKMOoPpTXxy", "АаВСсЕеНКМОоРрТХху"))
RE_WORD = re.compile(r"(?:[^\W\d_]|́)+")
RE_CYR = re.compile(r"[Ѐ-ӿ]")
RE_LAT = re.compile(r"[A-Za-zÀ-ɏ]")
RE_TAG = re.compile(r"<[^>]+>")
RE_BR = re.compile(r"<br ?/?>")
RE_DOUBLED = re.compile(r"(?<![\ẃ-])([^\W\d_]{2,})\s+\1(?![\ẃ-])", re.I)
# Spacing a reader of Russian sees as wrong: a space before a stop, none after
# one, a space inside a quotation mark or a bracket, a hyphen set as a dash,
# two spaces.
RE_SPACING = re.compile(r"\s[,.;:!?]|[,;:!?](?=[^\W\d])|[«„(\[]\s|\s[»“)\]]| - |  +")

# Read, and slips: the section, the Foundation's reference (or a page's key),
# the words to find there, the part of them to mark, and what to say.  `raw`:
# found in the markup, where the text alone does not show it.
REVIEWED = [
    ("quotes", "8:4.8", "праведными»» и", "»»", "The closing mark stands twice."),
    ("quotes", "40:6.2", "нежели «сыны»;", "«сыны»",
     "An inner quotation in « », the marks of the quotation it stands in; the release's inner marks"
     " are „ “, as earlier in this paragraph («„Отец наш!“»)."),
    ("quotes", "131:2.10", "“‘Придите", "“‘",
     "The quotation opens with “‘ (U+201C, U+2018), the English marks, and closes with “ after"
     " «шерсть»: „ (U+201E) is meant, as at 131:2.9 and 131:2.11."),
    ("doubled", "0:12.2", "вечный вечный союз", "вечный вечный", "The word stands twice."),
    ("doubled", "146:5.2", "после после своего", "после после", "The word stands twice."),
    ("spacing", "19:0.2", "1. Троичные Сыны-Учителя", "Сыны-Учителя",
     "No full stop at the end; the six items after it, 19:0.3 to 19:0.8, end with one."),
    ("spacing", "42:2.9", "энергии . На", " .", "A space before the full stop."),
    ("spacing", "96:7.7", "говорит: „ Отпусти", "„ ", "A space after the opening mark."),
    ("spacing", "96:7.7", "выкуп “.", " “", "A space before the closing mark."),
    ("spacing", "96:7.7", "кто: „ Я грешил", "„ ", "A space after the opening mark."),
    ("spacing", "100:3.3", "что <em> является</em>", "<em> ", "Two spaces, one of them inside the italics.", True),
    ("spacing", "105:6.2", "вселенной,а также", ",а", "No space after the comma."),
    ("spacing", "106:5.3", "<em>и есть</em>  троица", "</em>  ", "Two spaces.", True),
    ("spacing", "137:6.2", "Господь: „ Небеса", "„ ", "A space after the opening mark."),
    ("spacing", "145:3.9", "и... » –", " »", "A space before the closing mark."),
    ("spacing", "149:5.3", "гонится“. „ Нечестивцы", "„ ", "A space after the opening mark."),
    ("spacing", "156:1.5", "ты - язычница", "-",
     "A hyphen where the release's dash, – (U+2013), is meant."),
    ("spacing", "185:1.3", "место:бросать", ":б", "No space after the colon."),
    ("cover", "cover", "Русский - Книга Урантии", "-",
     "A hyphen; every other language in this list has the dash, – (U+2013)."),
    ("cover", "cover", "Chicago, IL 60614, EE.UU.A", "EE.UU.A",
     "The Spanish abbreviation; the English edition has USA here."),
]
# Read, and right: what a scan finds that is no slip.
LEGIT = {
    ("doubled", "101:7.4"),     # «от добра добра не ищут», the proverb
    ("quotes", "147:8.4"),      # „Я здесь“ inside „ “: a third quotation, closed
    # „ opens twice and “ closes once: a third quotation that ends with the
    # second, their closing marks of one design and so set once, as Russian
    # typesetting has it (Tigran, 2026-12-09).
    ("quotes", "155:1.1"),      # «…: „Почему … говоря: „Разобьем … путы любви“.»
    ("quotes", "169:1.8"),      # «… сказал: „Сколько … скажу: „Отец! … твоим слугой“.»
    ("quotes", "174:4.6"),      # « » inside „ “ inside « »: a third quotation, closed
}
SECTIONS = {"quotes": "Quotation marks", "doubled": "Words repeated",
            "spacing": "Spacing and punctuation", "cover": "The cover page"}


@dataclasses.dataclass(slots=True)
class Unit:
    ref: str                 # the Foundation's reference, or what names it
    where: str               # the reference as the report prints it
    kind: str                # para, heading, note, page
    text: str                # as a reader sees it
    raw: str                 # as written, HTML
    name: str                # the file
    paper: int | None = None


class _Report:
    """The reader's findings: none is expected of a zip the build has read."""

    def __init__(self):
        self.found = []

    def hard(self, code, where, message):
        self.found.append(f"{code}: {where}: {message}")


def _text(body: str) -> str:
    return html.unescape(RE_TAG.sub("", RE_BR.sub("\n", body))).strip()


def units(data: bytes) -> tuple[list[Unit], dict[int, uf_html.Paper]]:
    """Every piece of the release a reader reads: the pages before the papers
    and the parts' own, whole, then each paper's title, headings, paragraphs
    and editor's notes."""
    report = _Report()
    papers = uf_html.read(data, report)
    if report.found:
        raise SystemExit("slips: the reader reports:\n  " + "\n  ".join(report.found))
    of_paper = {p.name for p in papers.values()}
    out = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in sorted(z.namelist()):
            if name.endswith(".html") and name not in of_paper:
                src = z.read(name).decode("utf-8")
                body = uf_html.RE_BODY.search(src).group(1)
                key = "cover" if name.startswith("00-") else name
                text = " ".join(html.unescape(RE_TAG.sub(" ", body)).split())
                out.append(Unit(key, name, "page", text, body, name))
    for n, p in papers.items():
        out.append(Unit(f"{n}:0.0", f"Paper {n}, its title", "heading", _text(p.title.body), p.title.body, p.name, n))
        heads = {h.before: h for h in p.sections}
        for q in p.paras:
            if q.key in heads:
                h = heads[q.key]
                out.append(Unit(f"{n}:{h.section}.0", f"{n}:{h.section}, its title", "heading",
                                _text(h.body), h.body, p.name, n))
            ref = uf_html.fmt(q.key)
            where = f"{ref} ({q.page})" if q.page else ref
            body, *notes = q.body.split("{{")
            out.append(Unit(ref, where, "para", _text(body), q.body, p.name, n))
            for i, note in enumerate(notes):
                out.append(Unit(f"{ref} note {i + 1}", f"{where}, the note after it", "note",
                                _text(note), note, p.name, n))
    return out, papers


# ---------------------------------------------------------------- the scans

def mixed(us: list[Unit]):
    """Each word with letters of both alphabets: (unit, start, end, stress),
    stress where every Latin letter of it is a stressed vowel's."""
    for u in us:
        for m in RE_WORD.finditer(u.text):
            w = m.group()
            if RE_CYR.search(w) and RE_LAT.search(w):
                yield u, m.start(), m.end(), all(c in STRESS for c in w if RE_LAT.match(c))


def combining(us: list[Unit]) -> collections.Counter:
    """The stress marks written as the release writes them elsewhere, U+0301
    after the letter: how many, by the letter."""
    out = collections.Counter()
    for u in us:
        for m in re.finditer(ACUTE, u.text):
            out[u.text[m.start() - 1].lower()] += 1
    return out


def quotes(us: list[Unit]) -> set[str]:
    """The paragraphs where « » or „ “ do not follow one another: a mark opened
    inside its own kind, or closed with none open.  A quotation runs on through
    a paper's paragraphs, opened once and closed once, so the count is the
    paper's."""
    out = set()
    depth = collections.Counter()
    paper = None
    for u in us:
        if u.kind != "para":
            continue
        if u.paper != paper:
            out.update(f"paper {paper}, its end" for k in depth if depth[k])
            depth.clear()
            paper = u.paper
        for c in u.text:
            for open_, close in ("«»", "„“"):
                if c == open_:
                    depth[open_] += 1
                    if depth[open_] > 1:
                        out.add(u.ref)
                        depth[open_] = 1
                elif c == close:
                    depth[open_] -= 1
                    if depth[open_] < 0:
                        out.add(u.ref)
                        depth[open_] = 0
    out.update(f"paper {paper}, its end" for k in depth if depth[k])
    return out


def brackets(us: list[Unit]) -> list[str]:
    """Where ( ) or [ ] are out of step, counted through each paper."""
    out = []
    depth = collections.Counter()
    paper = None
    for u in us:
        if u.kind != "para":
            continue
        if u.paper != paper:
            out += [f"paper {paper}: {k} left open" for k in depth if depth[k]]
            depth.clear()
            paper = u.paper
        for c in u.text:
            for open_, close in ("()", "[]"):
                if c == open_:
                    depth[open_] += 1
                elif c == close:
                    depth[open_] -= 1
                    if depth[open_] < 0:
                        out.append(f"{u.ref}: {close} with none open")
                        depth[open_] = 0
    return out + [f"paper {paper}: {k} left open" for k in depth if depth[k]]


def contents(data: bytes, papers: dict[int, uf_html.Paper]) -> tuple[int, int, list[str]]:
    """The list of the papers' titles and the contents, held to the papers:
    each title as the paper has it, on the page its first paragraph is on.
    How many of each were compared, and what differs."""
    def text(b):
        return re.sub(r"\s+", " ", _text(b))
    title = {(n, 0): text(p.title.body) for n, p in papers.items()}
    title.update({(n, h.section): text(h.body) for n, p in papers.items() for h in p.sections})
    page = {}
    for n, p in papers.items():
        for q in p.paras:
            if q.page:
                page.setdefault((n, 0), q.page.split(".")[0])
                page.setdefault((n, q.key[1]), q.page.split(".")[0])
    src = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if name.startswith(("02-", "03-")):
                src[name[:2]] = z.read(name).decode("utf-8")
    differs = []
    rows = re.findall(r'<span class="pnr">(\d+)</span><span class="ptc"><a [^>]*>(.*?)</a></span>'
                      r'<span class="pac">.*?</span><span class="ppg">(\d+)</span>', src["02"])
    for num, t, pg in rows:
        k = (int(num), 0)
        if text(t) != title[k] or pg != page[k]:
            differs.append(f"the list of titles, paper {int(num)}: {text(t)!r}, page {pg}")
    entries = 0
    for m in re.finditer(r'<p (?:id="P\d+" )?class="(?:phd|psc)">(.*?)</p>', src["03"]):
        body = m.group(1)
        a = re.search(r'<a href="[^"#]*#U(\d+)_(\d+)_0"[^>]*>(.*?)</a>', body)
        pg = re.search(r'<span class="ppg">(\d+)</span>', body)
        k = (int(a.group(1)), int(a.group(2)))
        shown = (text(body[:a.start()]) + " " + text(a.group(3))).strip()
        if not k[1]:
            shown = re.sub(r"^\d+\. ", "", shown)
        entries += 1
        if shown != title.get(k) or pg.group(1) != page.get(k):
            differs.append(f"the contents, {k[0]}:{k[1]}: {shown!r}, page {pg.group(1)}")
    return len(rows), entries, differs


def candidates(us: list[Unit]) -> set[tuple[str, str]]:
    """What the scans behind REVIEWED find: (section, reference)."""
    out = {("quotes", r) for r in quotes(us)}
    for u in us:
        if u.kind == "page":
            continue
        if RE_DOUBLED.search(u.text):
            out.add(("doubled", u.ref))
        if RE_SPACING.search(u.text):
            out.add(("spacing", u.ref))
    return out


# ---------------------------------------------------------------- the report

def esc(s: str) -> str:
    return html.escape(s, quote=False)


def snippet(text: str, start: int, end: int, a: int, b: int, pad: int = 42) -> str:
    """`text` about [start, end), cut at a space, with [a, b) marked."""
    lo, hi = max(0, start - pad), min(len(text), end + pad)
    if lo:
        lo = text.find(" ", lo, start) + 1 or lo
    if hi < len(text):
        cut = text.rfind(" ", end, hi)
        hi = cut if cut > end else hi
    s = esc(text[lo:a]) + "<mark>" + esc(text[a:b]) + "</mark>" + esc(text[b:hi])
    return ("…" if lo else "") + s.replace("\n", " ") + ("…" if hi < len(text) else "")


def letters(word: str) -> str:
    """Each Latin letter of a word, by its code point, and the Cyrillic one meant."""
    out = []
    for c in dict.fromkeys(c for c in word if RE_LAT.match(c)):
        meant = STRESS[c] + ACUTE if c in STRESS else ALIKE.get(c)
        was = f"the Latin {c} (U+{ord(c):04X})"
        if meant:
            was += f" for the Cyrillic {meant} ({' '.join(f'U+{ord(x):04X}' for x in meant)})"
        out.append(was)
    return "; ".join(out)


def mended(word: str) -> str:
    return "".join(STRESS[c] + ACUTE if c in STRESS else ALIKE.get(c, c) if RE_LAT.match(c) else c for c in word)


def marked(word: str) -> str:
    return "".join(f"<mark>{esc(c)}</mark>" if RE_LAT.match(c) else esc(c) for c in word)


def gather(data: bytes):
    us, papers = units(data)
    by_ref = {u.ref: u for u in us}
    order = {u.ref: i for i, u in enumerate(us)}
    found = {"other": [], "stress": [], "notes": []}
    for u, a, b, stress in mixed(us):
        found["stress" if stress else "other"].append((u, a, b))
    # An editor's note stands after `{{` at its paper's end, and its place in
    # the text is a bare asterisk (the separators' stars are no paragraph's):
    # paired in order, by paper.
    marks = collections.defaultdict(list)
    for u in us:
        if u.kind == "para":
            marks[u.paper] += [(u, m.start()) for m in re.finditer(r"\*", u.text)]
    seen = collections.Counter()
    for u in us:
        if u.kind == "note":
            host = by_ref[u.ref.split(" note")[0]]
            at = marks[u.paper][seen[u.paper]] if seen[u.paper] < len(marks[u.paper]) else None
            seen[u.paper] += 1
            found["notes"].append((host, u, at))
    reviewed, gone = [], []
    for section, ref, needle, mark, note, *raw in REVIEWED:
        u = by_ref.get(ref)
        body = (u.raw if raw else u.text) if u else ""
        i = body.find(needle)
        if i < 0:
            gone.append(f"{section} {ref}: {needle!r} is no longer there")
            continue
        a = i + needle.index(mark)
        reviewed.append((section, u, body, i, i + len(needle), a, a + len(mark), note))
    known = {(s, r) for s, r, *_ in REVIEWED} | LEGIT
    unread = sorted(candidates(us) - known, key=lambda x: order.get(x[1], 0))
    return {"units": us, "papers": papers, "found": found, "reviewed": reviewed, "gone": gone,
            "unread": unread, "combining": combining(us), "brackets": brackets(us),
            "contents": contents(data, papers), "order": order}


def rows(g) -> list[tuple[str, str, str, str, str, str]]:
    """Every finding, one to a line: kind, reference, file, as written, as it
    would be, what is wrong."""
    out = []
    for u, a, b in g["found"]["other"]:
        w = u.text[a:b]
        out.append(("letter of the other alphabet", u.where, u.name, w, mended(w), letters(w)))
    for u, a, b in g["found"]["stress"]:
        w = u.text[a:b]
        out.append(("stress mark as a Latin letter", u.where, u.name, w, mended(w), letters(w)))
    for host, note, at in g["found"]["notes"]:
        out.append(("editor's note left as text", host.where, host.name, "{{" + note.text, "",
                    "its mark in the text: " + (f"{at[0].where}" if at else "none found")))
    for section, u, body, i, j, a, b, note in g["reviewed"]:
        out.append((SECTIONS[section].lower(), u.where, u.name, body[i:j], "", note))
    return out


# Printed on US Letter, the Foundation's office being in Chicago: the page is
# the report's own (@page), so that Chrome prints it so without being told.
CSS = """
body { font: 16px/1.5 Arial, 'Helvetica Neue', 'Noto Sans', 'DejaVu Sans', sans-serif; color: #111; max-width: 62rem; margin: 2rem auto; padding: 0 1.2rem; }
h1 { font-size: 1.6rem; line-height: 1.25; margin-bottom: .3rem; }
h2 { font-size: 1.25rem; margin-top: 2.2rem; border-bottom: 1px solid #bbb; padding-bottom: .2rem; }
h3 { font-size: 1.05rem; margin-top: 1.6rem; }
table { border-collapse: collapse; width: 100%; margin: .8rem 0 1.2rem; font-size: .95rem; }
th, td { border: 1px solid #ccc; padding: .3rem .55rem; text-align: left; vertical-align: top; }
th { background: #f1f1f1; }
td.n, th.n { text-align: right; white-space: nowrap; }
td.r { white-space: nowrap; }
td.w { white-space: pre-wrap; }
td.p { font-size: .9rem; color: #333; }
mark { background: #ffd24d; color: #000; padding: 0 .08em; }
code { font: .92em Consolas, 'DejaVu Sans Mono', monospace; background: #f4f4f4; padding: 0 .2em; }
dl.id { display: grid; grid-template-columns: max-content 1fr; gap: .15rem 1rem; font-size: .95rem; }
dl.id dt { color: #555; } dl.id dd { margin: 0; overflow-wrap: anywhere; }
p.small { font-size: .92rem; color: #333; }
@page { size: letter; margin: 15mm 14mm; }
@media print { body { font-size: 11pt; margin: 0; max-width: none; } h2 { break-after: avoid; } tr { break-inside: avoid; } }
"""


def places(pairs, order) -> str:
    """References in the book's order, one counted where it comes more than once."""
    n = collections.Counter(pairs)
    return ", ".join(w + (f" ×{k}" if k > 1 else "")
                     for (w, _), k in sorted(n.items(), key=lambda x: order[x[0][1]]))


def report(g, info: dict, notes: list[str]) -> str:
    o = []
    add = o.append
    other, stress = g["found"]["other"], g["found"]["stress"]
    comb = g["combining"]
    same = sum(comb[c] for c in STRESS.values())
    forms = collections.defaultdict(list)
    for u, a, b in stress:
        forms[u.text[a:b]].append((u.where, u.ref))
    in_notes = sum(1 for u, _, _ in stress if u.kind == "note")
    by_section = collections.defaultdict(list)
    for r in g["reviewed"]:
        by_section[r[0]].append(r)
    titles, entries, differs = g["contents"]

    add("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">")
    add(f"<title>{esc(info['text_id'])}: slips found in the HTML edition</title>")
    add(f"<style>{CSS}</style>\n</head>\n<body>")
    add("<h1>The Urantia Book in Russian, the Foundation's release "
        f"{esc(info['text_id'])}: slips found in the HTML edition</h1>")
    add(f"<p class=\"small\">{esc(info['date'])}</p>")
    add("<dl class=\"id\">")
    for k, v in (("File", info["file"]), ("Text id", info["text_id"]), ("Version stamp", info["stamp"]),
                 ("SHA-256", info["sha256"]), ("Downloaded", info["downloaded"])):
        add(f"<dt>{k}</dt><dd>{esc(v)}</dd>")
    add("</dl>")
    add("<p>The release was read by a program, every character of its "
        f"{info['files']} pages. The places of 1.2 are listed as the program found them, a Latin letter "
        "inside a Russian word needing no judgment; every other item was then read in its place. "
        "References are the release's own, with the page of the 1955 text beside them as it prints it. "
        "The letters at fault are <mark>marked</mark>. Nothing here is a judgment of the translation: "
        "these are slips of typing and of the file's making.</p>")
    for n in notes:
        add(f"<p>{esc(n)}</p>")

    add("<h2>Summary</h2>\n<table>\n<tr><th>What</th><th class=\"n\">Places</th></tr>")
    summary = [
        ("1.1&ensp;A Latin letter in a Russian word", len(other)),
        ("1.2&ensp;A stressed vowel written as a Latin letter", len(stress)),
        ("2&ensp;An editor's note left as text at a paper's end", len(g["found"]["notes"])),
        ("3&ensp;Quotation marks", len(by_section["quotes"])),
        ("4&ensp;Words repeated", len(by_section["doubled"])),
        ("5&ensp;Spacing and punctuation", len(by_section["spacing"])),
        ("6&ensp;The cover page", len(by_section["cover"])),
    ]
    for what, k in summary:
        add(f"<tr><td>{what}</td><td class=\"n\">{k:,}</td></tr>")
    total = sum(k for _, k in summary)
    if total != len(rows(g)):
        raise SystemExit(f"slips: the summary counts {total:,} places and the list has {len(rows(g)):,}")
    add(f"<tr><th>Total</th><th class=\"n\">{total:,}</th></tr>")
    add("</table>")

    add("<h2>1. Letters of the other alphabet in Russian words</h2>")
    add("<p>A Latin letter that looks like a Cyrillic one reads right on the page and is another letter "
        "to everything else: a search for the word does not find it, and a program that reads the text aloud, "
        "checks its spelling or breaks its lines takes it for a foreign letter.</p>")
    add("<h3>1.1 A Latin letter in a Russian word</h3>")
    add("<table>\n<tr><th>Page</th><th>As written</th><th class=\"n\">Times</th><th>The letter</th></tr>")
    groups = collections.OrderedDict()
    for u, a, b in other:
        groups.setdefault((u.where, u.text[a:b]), []).append((u, a, b))
    for (where, w), hits in groups.items():
        u, a, b = hits[0]
        m = next(i for i, c in enumerate(w) if RE_LAT.match(c))
        # A word that heads a column, time after time, alone; another in its line.
        shown = marked(w) if len(hits) > 1 else snippet(u.text, a, b, a + m, a + m + 1, 30)
        add(f"<tr><td class=\"r\">{esc(where)}</td><td class=\"w\" lang=\"ru\">{shown}</td>"
            f"<td class=\"n\">{len(hits)}</td><td>{esc(letters(w))}</td></tr>")
    add("</table>")

    add("<h3>1.2 A stressed vowel written as a Latin letter</h3>")
    add(f"<p>In {len(stress):,} places a stressed vowel of a Russian word is a Latin letter with an acute, "
        "<span lang=\"ru\">чт<mark>ó</mark></span> with U+00F3, where the Cyrillic letter and the combining "
        f"acute, <span lang=\"ru\">что́</span> with U+043E U+0301, is meant: {len(forms)} forms of words"
        + (f", {in_notes} of the places in an editor's note" if in_notes else "") + ". By the letter:</p>")
    add("<table>\n<tr><th>Written</th><th>Meant</th><th class=\"n\">Places</th></tr>")
    per = collections.Counter(c for u, a, b in stress for c in u.text[a:b] if c in STRESS)
    for c, cyr in STRESS.items():
        add(f"<tr><td>{c}&ensp;<code>U+{ord(c):04X}</code></td>"
            f"<td lang=\"ru\">{cyr}{ACUTE}&ensp;<code>U+{ord(cyr):04X} U+0301</code></td>"
            f"<td class=\"n\">{per[c]:,}</td></tr>")
    add("</table>")
    add(f"<p>The release itself writes the stress the other way too, the Cyrillic letter and U+0301: "
        f"{sum(comb.values()):,} times in all, {same} of them on these same four vowels "
        f"({', '.join(f'{c}{ACUTE} {comb[c]}' for c in STRESS.values())}) and "
        f"{sum(comb.values()) - same} on ы, ю and и, which no Latin letter resembles. "
        "So the two spellings stand side by side.</p>")
    where = collections.Counter(u.paper for u, a, b in stress for c in u.text[a:b] if c in STRESS)
    if None not in where and min(where):
        first = min(where)
        four = collections.Counter()
        for u in g["units"]:
            if u.paper is not None:
                four[u.paper >= first] += sum(1 for m in re.finditer(ACUTE, u.text)
                                              if u.text[m.start() - 1].lower() in STRESS.values())
        add(f"<p>They part at Paper {first}. Papers 0 to {first - 1} have none of the Latin letters, and the "
            f"stress on these four vowels {four[False]} times, each with U+0301; Papers {first} to {max(where)} "
            f"have all {len(stress):,} of the Latin letters, and U+0301 on these vowels {four[True]} times.</p>")
    add("<p>These words are written both ways:</p>")
    lat = collections.Counter(mended(w).lower() for w, hits in forms.items() for _ in hits)
    cyr = collections.defaultdict(list)
    for u in g["units"]:
        for m in RE_WORD.finditer(u.text):
            w = m.group()
            if ACUTE in w and not RE_LAT.search(w):
                cyr[w.lower()].append((u.where, u.ref))
    both = sorted(set(lat) & set(cyr), key=lambda w: (-lat[w], w))
    add("<table>\n<tr><th>Word</th><th class=\"n\">With the Latin letter</th>"
        "<th class=\"n\">With U+0301</th><th>Where it has U+0301</th></tr>")
    for w in both:
        add(f"<tr><td lang=\"ru\">{esc(w)}</td><td class=\"n\">{lat[w]}</td><td class=\"n\">{len(cyr[w])}</td>"
            f"<td class=\"p\">{esc(places(cyr[w], g['order']))}</td></tr>")
    add("</table>")
    add("<p>One replacement mends them all: in a word that has Cyrillic letters, each of "
        "á, é, ó, ý by а, е, о, у with U+0301 after it. Every place is in the appendix, by the word.</p>")

    add("<h2>2. An editor's note left as text at a paper's end</h2>")
    add("<p>The note is run on at the end of its paper's last paragraph, opened by "
        "<code>{{*</code> and never closed; its place in the text is a bare asterisk.</p>")
    add("<table>\n<tr><th>Where</th><th>As written</th><th>Its mark in the text</th></tr>")
    for host, note, at in g["found"]["notes"]:
        i = host.raw.find("{{")
        t = _text(host.raw[:i]) + "{{" + note.text
        j = t.find("{{")
        mark = snippet(at[0].text, at[1], at[1] + 1, at[1], at[1] + 1, 30) if at else "none found"
        add(f"<tr><td class=\"r\">{esc(host.where)}</td><td class=\"w\" lang=\"ru\">"
            f"{snippet(t, j, len(t), j, j + 3, 40)}</td>"
            f"<td class=\"w\" lang=\"ru\">{esc(at[0].where) + ': ' if at else ''}{mark}</td></tr>")
    add("</table>")

    for num, section in ((3, "quotes"), (4, "doubled"), (5, "spacing"), (6, "cover")):
        add(f"<h2>{num}. {SECTIONS[section]}</h2>")
        if section == "quotes":
            add("<p>The release sets a quotation in « » and one inside it in „ “, opened once and closed once "
                "though it run through several paragraphs. Followed through every paper, the marks are out of "
                "step in these places alone.</p>")
        add("<table>\n<tr><th>Where</th><th>As written</th><th>What is wrong</th></tr>")
        for _, u, body, i, j, a, b, note in by_section[section]:
            add(f"<tr><td class=\"r\">{esc(u.where)}</td><td class=\"w\" lang=\"ru\">{snippet(body, i, j, a, b)}</td>"
                f"<td>{esc(note)}</td></tr>")
        add("</table>")

    add("<h2>What was read and found in order</h2>\n<ul>")
    add("<li>No other word of the release has letters of both alphabets.</li>")
    if not differs:
        add(f"<li>The list of the papers' titles and the contents agree with the papers: {titles} titles and "
            f"{entries:,} entries, each worded as its paper words it and on the page its first paragraph is on.</li>")
    if not g["brackets"]:
        add("<li>Round and square brackets are in step through every paper.</li>")
    add("</ul>")
    for d in differs + g["brackets"]:
        add(f"<p>{esc(d)}</p>")

    add("<h2>Appendix: every stressed vowel written as a Latin letter</h2>")
    add(f"<p class=\"small\">{len(forms)} forms, {len(stress):,} places. A reference followed by ×2 has the word twice.</p>")
    add("<table>\n<tr><th>As written</th><th class=\"n\">Times</th><th>Where</th></tr>")
    for w, hits in sorted(forms.items(), key=lambda x: (-len(x[1]), mended(x[0]).lower())):
        add(f"<tr><td lang=\"ru\">{marked(w)}</td><td class=\"n\">{len(hits)}</td>"
            f"<td class=\"p\">{esc(places(hits, g['order']))}</td></tr>")
    add("</table>\n</body>\n</html>")
    return "\n".join(o) + "\n"


def _day(iso: str) -> str:
    d = datetime.date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--key", default="uf-ru", help="the translation's key in sources.toml")
    ap.add_argument("--tsv", action="store_true", help="every finding, one to a line, in place of the report")
    ap.add_argument("--date", default=None, help="the report's day, YYYY-MM-DD (today)")
    ap.add_argument("--note", action="append", default=[], help="a sentence for the report's head; may be given again")
    args = ap.parse_args()

    repo = config.load()[args.key]
    data = _io.read_bytes(repo["path"])
    digest = hashlib.sha256(data).hexdigest()
    if digest != repo["sha256"]:
        raise SystemExit(f"slips: {repo['path']} is not the zip sources.toml names: its SHA-256 is {digest}")
    ids, stamps = uf_html.release(data)
    manifest = {}
    for line in _io.read_text(repo["path"].parent / "MANIFEST.tsv").splitlines()[1:]:
        f = line.split("\t")
        manifest[f[0]] = f
    row = manifest.get(repo["path"].name)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = sum(1 for n in z.namelist() if n.endswith(".html"))
    day = datetime.date.fromisoformat(args.date) if args.date else datetime.date.today()
    info = {"file": repo["path"].name, "text_id": ", ".join(sorted(ids)), "stamp": ", ".join(sorted(stamps)),
            "sha256": digest, "files": files, "date": _day(day.isoformat()),
            "downloaded": f"{_day(row[3])}, from {row[4]}" if row else "-"}

    g = gather(data)
    for line in g["gone"]:
        print(f"slips: mended? {line}", file=sys.stderr)
    for section, ref in g["unread"]:
        print(f"slips: not yet read: {section} {ref}", file=sys.stderr)
    found = rows(g)
    if args.tsv:
        print("\t".join(("kind", "reference", "file", "as written", "mended", "what")))
        for r in found:
            print("\t".join(c.replace("\t", " ").replace("\n", " ") for c in r))
    else:
        sys.stdout.write(report(g, info, args.note))
    print(f"slips: {len(found):,} findings", file=sys.stderr)


if __name__ == "__main__":
    main()
