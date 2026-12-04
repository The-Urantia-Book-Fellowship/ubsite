"""The annotated reader.

Server-rendered HTML.  A citable corpus must produce a correct document at a URL
with JavaScript disabled -- for archive.org, for a Kindle browser, for curl --
so JS only enhances.

There is one mode: the study apparatus is always on.  The individual elements
-- red letter, paragraph numbers, the 1955 variants -- are switches under
Settings (ub.js, kept per browser), rather than one coarse lever that hides
them together; the margin index folds where it stands (templates/_fold.html).
"""

from __future__ import annotations

import contextlib
import datetime
import functools
import gzip
import hashlib
import html
import json
import pathlib
import re
import secrets
import sqlite3
import sys
from urllib.parse import quote

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor" / "index"))

import cite  # noqa: E402
from fastapi import FastAPI, Query, Request  # noqa: E402
from fastapi.exception_handlers import http_exception_handler  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from fastapi.templating import Jinja2Templates  # noqa: E402
from markupsafe import Markup, escape  # noqa: E402
from starlette.background import BackgroundTask  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402
from starlette.exceptions import HTTPException  # noqa: E402

from ubsite import account, api, bible, board, l10n, meaning, peer, queries, settings, stats, visits  # noqa: E402

DB = ROOT / "var" / "ub.db"
STATIC = ROOT / "ubsite" / "static"
# The offline copy (offline/, `make offline`): its manifest and its chunks.
OFFLINE = ROOT / "var" / "offline"


@contextlib.asynccontextmanager
async def _lifespan(_app):
    """As a worker starts, the app's one hook: Search by meaning's model is
    loaded behind the start, where the host has one, so that neither the
    worker nor the first question waits for it (ubsite/meaning.py start).  The
    tests' in-process app sends no lifespan, and never loads it."""
    meaning.start()
    yield


# No /openapi.json: it described every HTML route by accident, and a site
# looking for the text API would have taken it for that.  /api documents it.
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=_lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "ubsite" / "static"), name="static")
# The text API, /api/v1 (ubsite/api.py): before the catch-all /{ref} below.
app.include_router(api.router)
# Who reads what, from where: noted after each response, written by a thread
# (ubsite/visits.py).  The page carries nothing for it.
app.add_middleware(visits.Counter)
T = Jinja2Templates(directory=str(ROOT / "ubsite" / "templates"))
# Every word around the book in English and Russian (ubsite/l10n.py, ru.toml).
l10n.install(T.env)


def entry_href(rslug: str, level: int, anchor: str) -> str:
    """Where an index entry lives: its headword's page, at the entry's own line.

    A headword is the page itself, so it takes no fragment; a subentry takes its
    anchor, and the concept page highlights it with :target.
    """
    return f"/i/{rslug}" + (f"#{anchor}" if level > 1 else "")


T.env.globals["entry_href"] = entry_href


@functools.lru_cache(maxsize=64)
def _asset(name: str, mtime_ns: int) -> str:
    return f"/static/{name}?v={hashlib.sha256((STATIC / name).read_bytes()).hexdigest()[:10]}"


def asset(name: str) -> str:
    """A static file's URL with a hash of its content: /static/ub.css?v=3f2a....

    So a page names the stylesheet and scripts it was made with.  An offline
    copy (sw.js) then always draws a page with its own build's, and a deploy
    reaches a browser that kept the old ones.  The server ignores the query.
    """
    return _asset(name, (STATIC / name).stat().st_mtime_ns)


T.env.globals["asset"] = asset


# The scripts' words (ubsite/l10n.js): the entries of ru.toml the scripts name,
# and the voices' names, which a page's player draws (listen.js), put in its
# place of __CATALOG__.  Made again when any of them changes, as the dev
# server runs; named by a hash of what it sends, so a build that changes
# nothing moves nothing (CLAUDE.md trap 29).
L10N_SCRIPTS = ("ub.js", "listen.js", "offline.js", "sw.js", "offline-core.js", "quiz.js", "help.js", "cosmo.js",
                "account.js", "units.js", "meaning.js")
L10N_JS = ROOT / "ubsite" / "l10n.js"


@functools.lru_cache(maxsize=4)
def _l10n_js(stamp: tuple) -> tuple[bytes, bytes, str]:
    keys = l10n.script_keys([(STATIC / n).read_text() for n in L10N_SCRIPTS])
    keys |= {v[k] for v in voices() for k in ("label", "credit") if v[k]}
    src = L10N_JS.read_text()
    if src.count("var L10N = __CATALOG__;") != 1:
        raise RuntimeError("ubsite/l10n.js has lost its `var L10N = __CATALOG__;`")
    data = src.replace("var L10N = __CATALOG__;", f"var L10N = {l10n.script_catalog(keys)};").encode()
    return data, gzip.compress(data, 9, mtime=0), hashlib.sha256(data).hexdigest()[:10]


def l10n_js() -> tuple[bytes, bytes, str]:
    """/l10n.js: (its bytes, gzipped, the hash its address carries)."""
    files = [L10N_JS, l10n.CATALOG, DB, *(STATIC / n for n in L10N_SCRIPTS)]
    return _l10n_js((l10n.BILINGUAL, *(f.stat().st_mtime_ns if f.exists() else 0 for f in files)))


def l10n_url() -> str:
    return f"/l10n.js?v={l10n_js()[2]}"


T.env.globals["l10n_url"] = l10n_url


def _mark() -> Markup:
    """The site's mark, inline, from the one drawing in static/favicon.svg.

    Inline rather than <img> so that ub.css colours it from the theme tokens: an
    SVG image follows the operating system's dark mode, but not the site's own
    theme switch.  Its built-in colours are stripped; .logo rules supply them.
    """
    svg = (ROOT / "ubsite" / "static" / "favicon.svg").read_text()
    svg = re.sub(r"\s*<style>.*?</style>|\s*<!--.*?-->", "", svg, flags=re.S)
    return Markup(svg.replace("<svg ", '<svg class="logo" aria-hidden="true" focusable="false" ', 1))


T.env.globals["mark"] = _mark()


def appendix_href(scope: str, anchor: str) -> str:
    """Where an appendix entry lives: its line on the appendix's one page."""
    return f"/appendix/{scope}#{anchor}"


T.env.globals["appendix_href"] = appendix_href


def reading_time(words: int) -> l10n.L:
    """How long a reading path takes, at 230 words a minute: "about 12
    minutes", and in hours from an hour and a half."""
    minutes = max(1, round(words / 230))
    if minutes < 90:
        return l10n.tr("about {n} minutes", n=minutes)
    return l10n.tr("about {n} hours", n=round(minutes / 60))


T.env.globals["reading_time"] = reading_time

# Search reaches an Appendix B-F row only when no A-Z headword has its name: the
# other 1,332 would come up twice, once as the headword and once as the row.
APP_OWN = (" OR (e.scope IN ('B','C','D','E','F')"
           " AND e.id NOT IN (SELECT entry_id FROM appendix_head))")

# A paragraph's, a section's or a range's address, whole (fullmatch): digits
# 0-9 alone, as offline-core.js RE_REF takes them.  Until 2026-11-09 it was
# \d and $, so /１:１, in fullwidth digits, and /1:1 with a newline after it
# were pages here and not in the offline copy.
RE_REF = re.compile(r"([0-9]+):([0-9]+)(?:\.([0-9]+)(?:-([0-9]+))?)?")
RE_TERM = re.compile(r'"([^"]*)"?|(\S+)')
# SQLite binds an integer only below 2**63, and raised OverflowError, a 500,
# for a number in an address larger than that (/9223372036854775808:0, /quiz/…,
# /part/…, /tr/…).  It names nothing in the book: such a number is answered as
# any the book has not, never asked of the database, as the offline copy
# answers it (offline-core.js resolve).
SQL_INT = 2**63
# A section's address in the routes that serve one to a script (/tr/, /speech/).
RE_SEC = re.compile(r"([0-9]{1,18}):([0-9]{1,18})")

# How many hits each list shows on the overview, and per page once a list is
# opened on its own with ?in=index, ?in=text, ?in=notes, ?in=study, or a
# translation's key, ?in=ud (build/translation.py SCOPES).
OVERVIEW = {"index": 25, "text": 40, "notes": 10, "study": 10, "tr": 40, "kjv": 10, "rsb": 10}
PER_PAGE = 100


def _terms(q: str) -> list[tuple[str, bool]]:
    """The reader's terms, each (text, is a prefix): what fts_query quotes."""
    out = []
    for m in RE_TERM.finditer(q):
        text, star = m.group(1), False
        if text is None:
            text = m.group(2)
            if text.endswith("*"):
                text, star = text.rstrip("*"), True
        if any(c.isalnum() for c in text):
            out.append((text, star))
    return out


def fts_query(q: str) -> str | None:
    """The reader's words as an FTS5 query that cannot fail to parse.

    FTS5 has a syntax of its own -- `-` and `:` open a column filter, `"` and
    `'` delimit strings, AND/OR/NOT/NEAR are operators -- and passing the query
    through raw made "self-conscious" ask for a column called `conscious`: every
    hyphenated word in the book was a 500.  So every term is quoted.  The
    tokenizer then reads "self-conscious" as the two-word phrase it is, a
    double-quoted phrase stays one phrase, and only a trailing * survives, as a
    prefix.  A term with no letter or digit in it is dropped: FTS5 treats an
    empty phrase as matching nothing, and would empty the whole result.
    """
    return " ".join(_phrase(text, star) for text, star in _terms(q)) or None


def _phrase(text: str, star: bool) -> str:
    return '"' + text.replace('"', '""') + '"' + ("*" if star else "")


# As build/schema/004_fts.sql declares it; tests/test_search.py holds them equal.
TOKENIZE = "unicode61 remove_diacritics 2"


def mark_terms(texts: list[str], q: str, at: list | None = None) -> list[Markup]:
    """Each text with what the search matched in <mark>, as snippet() marks a paragraph.

    An index hit is shown by its chip -- `path_plain`, or a Chronology event's
    dated label -- which is not a column FTS5 indexes, so snippet() cannot reach
    it.  Rather than copy the tokenizer's rules (Unicode 6.1's idea of a letter,
    diacritics folded, a prefix, a phrase), the texts go into a throwaway table
    with the same tokenizer and FTS5's own highlight() marks them.  The terms are
    OR'd: a hit can match one of them only in a citation, and its chip should
    still show the others.  The marks go in as control characters and become
    tags only after the text is escaped, so "6. & 7." stays text.  `at`, one
    list to a text, says where its superscripts stand (sups()), so that a chip
    shows "1st" as it stands beside the text.
    """
    at = at or [()] * len(texts)
    terms = _terms(q)
    if not terms or not texts:
        return [_snip(t, t, a) for t, a in zip(texts, at)]
    con = sqlite3.connect(":memory:")
    con.execute(f"CREATE VIRTUAL TABLE t USING fts5(x, tokenize='{TOKENIZE}')")
    con.executemany("INSERT INTO t(rowid, x) VALUES (?, ?)", enumerate(texts))
    anyq = " OR ".join(_phrase(t, star) for t, star in terms)
    marked = dict(con.execute(
        "SELECT rowid, highlight(t, 0, char(2), char(3)) FROM t WHERE t MATCH ?", (anyq,)))
    con.close()
    return [_snip(marked.get(i, t), t, at[i]) for i, t in enumerate(texts)]


RE_SUP = re.compile(r"(</?sup>)")
RE_TAG = re.compile(r"<[^>]+>")


def sups(h: str | None) -> list[tuple[int, int]]:
    """Where the superscripts of an HTML fragment stand in its text, as
    (start, end): in the fragment's tags stripped and its entities read, which
    the round-trip gates hold to the stored text (render.strip_tags)."""
    out: list[tuple[int, int]] = []
    if not h or "<sup>" not in h:
        return out
    n = start = 0
    for piece in RE_SUP.split(h):
        if piece == "<sup>":
            start = n
        elif piece == "</sup>":
            out.append((start, n))
        else:
            n += len(html.unescape(RE_TAG.sub("", piece)))
    return out


def _html(s: str, base: int = 0, at=()) -> Markup:
    """`s`, a stretch of a text from `base` on, as HTML: escaped, FTS5's marks
    \\x02 and \\x03 as <mark> tags and a snippet's cut \\x04 as an ellipsis, and
    the text's superscripts (`at`, as sups() gives them) set as the page sets
    them, 611,121<sup>st</sup>.  FTS5 marks whole tokens and a superscript stands
    inside one, so each <sup> falls within a <mark> or outside them all."""
    n = sum(c not in "\x02\x03\x04" for c in s)
    opens = {max(a - base, 0) for a, b in at if a < base + n and b > base}
    closes = {min(b - base, n) for a, b in at if a < base + n and b > base}
    if not opens:
        return Markup(str(escape(s)).replace("\x02", "<mark>").replace("\x03", "</mark>")
                      .replace("\x04", "…"))
    out, i = [], 0
    for c in s:
        if c == "\x02":
            out.append("<mark>")
        elif c == "\x03":
            out.append("</mark>")
        elif c == "\x04":
            out.append("…")
        else:
            if i in opens:
                out.append("<sup>")
            out.append(str(escape(c)))
            i += 1
            if i in closes:
                out.append("</sup>")
    return Markup("".join(out))


def _snip(s: str, text: str = "", at=()) -> Markup:
    """What FTS5's highlight() or snippet() made of `text`, as HTML (_html).  A
    snippet is the text verbatim between its cuts, so where it stands, which
    places the superscripts, is found by looking."""
    base = 0
    if at:
        core = s.replace("\x02", "").replace("\x03", "").strip("\x04")
        base = text.find(core)
        if base < 0:
            raise ValueError(f"a search hit is not in its text: {core[:60]!r}")
    return _html(s, base, at)


def fold(s: str) -> str:
    """ё read as е, as the translations' search reads their text
    (build/schema/004_fts.sql): one letter for one."""
    return s.replace("ё", "е").replace("Ё", "Е")


def _unfold(s: str, text: str) -> str:
    """What snippet() made of a translation's text read through its view, ё as
    е, in the translation's own letters: the view folds one letter for one, so
    the snippet's stretch stands at the same place in `text`, and FTS5's marks
    \\x02 \\x03 \\x04 stay where they are."""
    if "ё" not in text and "Ё" not in text:
        return s
    core = s.replace("\x02", "").replace("\x03", "").strip("\x04")
    i = fold(text).find(core)
    if i < 0:
        raise ValueError(f"a search hit is not in its text: {core[:60]!r}")
    out = []
    for c in s:
        if c in "\x02\x03\x04":
            out.append(c)
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def _reasons_at(a_text, a_html, b_text, b_html) -> list[tuple[int, int]]:
    """Where the superscripts of a 1955 note's reasons stand in footnote_fts's
    `reasons`: the committee's two joined as derive.fts joins them,
    TRIM(a || ' ' || b)."""
    joined = f"{a_text or ''} {b_text or ''}"
    lead = len(joined) - len(joined.lstrip(" "))
    return [(x - lead, y - lead) for x, y in sups(f"{a_html or ''} {b_html or ''}")]


RE_WORD = re.compile(r"\S+")
RE_GLUE = re.compile(r"(.*?)(\S*)\Z", re.S)


def _around(text: str, at: int, before: int = 8, after: int = 6,
            sup=()) -> tuple[Markup, Markup, Markup, Markup]:
    """Today's words on either side of a 1955 note's ring, `at` in `text`.

    The ring stands after the words that changed, so what shows is what
    replaced the 1955 reading, and enough on each side to read it by: so many
    words, cut where a word ends, with an ellipsis only where something was cut.
    As (lead, word, glue, rest): `word` and `glue` touch the ring on either
    side -- "forgo" and "", "mussels" and "," -- and the page keeps them on
    one line with it, which the browser would otherwise break around it.
    Each as HTML, with the text's superscripts where `sup` (sups()) puts them.
    """
    head, tail = text[:at], text[at:]
    hw, tw = list(RE_WORD.finditer(head)), list(RE_WORD.finditer(tail))
    a = hw[-before].start() if len(hw) > before else 0
    b = at + tw[after - 1].end() if len(tw) > after else len(text)
    w = at - len(RE_GLUE.match(text[a:at]).group(2))
    g = at + len(re.match(r"\S*", text[at:b]).group(0))
    piece = lambda i, j: _html(text[i:j], i, sup)
    return (Markup("…" if a else "") + piece(a, w), piece(w, at), piece(at, g),
            piece(g, b) + Markup("…" if b < len(text) else ""))


def db() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only = ON")
    return con


# There is one mode, and it is the study apparatus.  What used to be Reading
# mode is now a set of switches under Settings -- red letter, the index in the
# margin, paragraph numbers, the 1955 readings -- kept in the browser and
# applied by base.html before first paint, rather than one coarse lever.
def mode_of(request: Request) -> str:
    return "study"


def page(request, template, status_code=200, **ctx):
    ctx.setdefault("mode", mode_of(request))
    return T.TemplateResponse(request, template, ctx, status_code=status_code)


def missing(request, msg):
    """A 404 that is still a page of the site, with its header and search box:
    `msg` a key of ru.toml, or its words made (l10n.tr())."""
    return page(request, "notfound.html", status_code=404, msg=msg,
                path=request.url.path)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    # Routes nothing matches, such as /i/foo/bar, would otherwise get FastAPI's
    # JSON {"detail": "Not Found"}.  Under /api/ a program is asking, and JSON
    # is what it can read.
    if request.url.path.startswith("/api/"):
        return api.error(exc.status_code, "There is no such endpoint." if exc.status_code == 404
                         else str(exc.detail))
    if exc.status_code == 404:
        return missing(request, "There is no page at this address.")
    return await http_exception_handler(request, exc)


@app.exception_handler(api.Unbuilt)
async def api_unbuilt(request: Request, exc: api.Unbuilt):
    return api.error(503, "This database was built before the text API.")


@functools.lru_cache(maxsize=4)
def _sources(mtime_ns: int) -> dict:
    try:
        rows = db().execute(
            "SELECT repo, commit_id, dirty, committed_at, commit_url"
            " FROM build_source").fetchall()
    except sqlite3.Error:
        # A database from before build_source or its commit_url -- a --no-data
        # deploy of this code over an older ub.db.  /healthz then omits the
        # commits; turning into a 500 would be the worse failure.
        return {}
    return {r["repo"]: {"commit": r["commit_id"], "dirty": bool(r["dirty"]),
                        "date": r["committed_at"], "url": r["commit_url"]} for r in rows}


def sources() -> dict:
    """The commits this database was built from, keyed by repo.

    Cached on the file's mtime, so a database swapped in under a running server
    is re-read, and an unchanged one is not queried once per page.
    """
    try:
        return _sources(DB.stat().st_mtime_ns)
    except OSError:
        return {}



@functools.lru_cache(maxsize=4)
def _voices(mtime_ns: int) -> list[dict]:
    try:
        return [dict(r) for r in db().execute(
            "SELECT s.key, s.label, s.kind, s.granularity, s.credit, s.credit_url,"
            "  s.translation AS tr, t.lang, t.label AS tr_label"
            " FROM audio_source s LEFT JOIN translation t ON t.key = s.translation ORDER BY s.id")]
    except sqlite3.Error:
        return []                                  # a database from before 005_audio.sql


def voices() -> list[dict]:
    """The readings this database carries, in the order Settings lists them.
    `tr` is the translation one reads, with that text's language and short
    name (`lang`, `tr_label`); None, the English text's own."""
    try:
        return _voices(DB.stat().st_mtime_ns)
    except OSError:
        return []


T.env.globals["voices"] = voices


def _runs(ns: list[int]) -> str:
    """[0, 1, 2, 3, 5] -> "0–3, 5"."""
    out, a = [], None
    for i, n in enumerate(ns):
        if a is None:
            a = n
        if i + 1 == len(ns) or ns[i + 1] != n + 1:
            out.append(f"{a}–{n}" if n > a else f"{a}")
            a = None
    return ", ".join(out)


def _cover(whole: list[int], part: list[int]) -> l10n.L:
    """What a translation covers, from its papers: "the whole book", or
    "Papers 0–40, and 41, 43, 195 and 196 in part"."""
    if not part and len(whole) == 197:
        return l10n.tr("the whole book")
    some = l10n.tr("{a} and {b}", a=", ".join(map(str, part[:-1])), b=part[-1]) if len(part) > 1 \
        else l10n.L.same(part[0]) if part else None
    if whole and some:
        return l10n.tr("Papers {r}, and {p} in part", r=_runs(whole), p=some)
    return l10n.tr("Papers {r}", r=_runs(whole)) if whole else l10n.tr("Papers {p} in part", p=some)


@functools.lru_cache(maxsize=4)
def _translations(mtime_ns: int, bilingual: bool) -> list[dict]:
    try:
        con = db()
        rows = con.execute("SELECT * FROM translation ORDER BY ord").fetchall()
        n = dict(con.execute("SELECT paper_n, COUNT(*) FROM paragraph GROUP BY paper_n").fetchall())
        out = []
        for r in rows:
            have = dict(con.execute(
                "SELECT p.paper_n, COUNT(*) FROM tr_paragraph t JOIN paragraph p ON p.id = t.paragraph_id"
                " WHERE t.translation = ? GROUP BY p.paper_n", (r["key"],)).fetchall())
            whole = [k for k in sorted(have) if have[k] == n[k]]
            part = [k for k in sorted(have) if have[k] < n[k]]
            out.append({"key": r["key"], "lang": r["lang"], "title": r["title"],
                        "by": l10n.L({"en": escape(r["by_en"]), "ru": escape(r["by_ru"])}),
                        "label": escape(r["label"]),
                        # Its language, as Settings names it: "Russian".
                        "language": l10n.tr(LANGUAGES[r["lang"]]),
                        # What its owner asks a reader be told, "Copyright © …", or None.
                        "credit": r["credit_en"] and l10n.L({"en": escape(r["credit_en"]),
                                                              "ru": escape(r["credit_ru"])}),
                        "cover": _cover(whole, part)})
        return out
    except sqlite3.Error:
        return []                                  # a database from before 010_translation.sql


def translations() -> list[dict]:
    """The translations this database carries, in the order Settings lists them
    (data/translations.toml): each with its words in both languages, an l10n.L,
    and what it covers, counted from what it has."""
    return _translations(db_version(), l10n.BILINGUAL)


T.env.globals["translations"] = translations
# Whether the Bible is built (ubsite/bible.py): Settings' Offline tab offers
# its versions to keep, its Texts tab to show, and the home page and /lists
# lead to it.
T.env.globals["bible_there"] = bible.there


def bible_versions() -> list[dict]:
    """The Bible's versions (data/bible.toml, bible_version), in their order,
    each with what it is in both languages, an l10n.L, for Settings."""
    if not bible.there():
        return []
    return [{**v, "by": l10n.L({"en": escape(v["by_en"]), "ru": escape(v["by_ru"])})} for v in bible.versions()]


def bible_json() -> Markup:
    """What the Bible's pages need of each version (ub.js bib*): its key, title,
    language and short name, in their order.  In the dialog, so in the shell."""
    out = [{"key": v["key"], "lang": v["lang"], "title": str(escape(v["title"])), "label": v["label"]}
           for v in bible_versions()]
    return Markup(json.dumps(out, ensure_ascii=False).replace("</", "<\\/"))


def book_name(b: dict, c: int | None = None) -> l10n.L:
    """A Bible book's name, with its chapter, in the interface's language, as
    the Contents, the breadcrumb, the transport bar and the window's title say
    it (Tigran, 2026-11-21: "the Bible books should be in Russian if the
    Russian UI is selected ... I am talking about the Contents only, but in
    the actual text the title should match its own text"): English Bibles'
    name, the KJV's or the eleven's, and the Synodal's.  A chapter's number is
    the page's, the KJV's."""
    n = "" if c is None else f" {c}"
    return l10n.L({"en": escape(b["en"] + n), "ru": escape((b["ru"] or b["en"]) + n)})


T.env.globals["bible_versions"] = bible_versions
T.env.globals["book_name"] = book_name
T.env.globals["bible_json"] = bible_json
# A translation's language, as Settings names it.
LANGUAGES = {"ru": "Russian"}
T.env.globals["LANGUAGES"] = LANGUAGES


def translations_json() -> Markup:
    """What a fold needs of each translation (ub.js): its key, title and
    language, its short name, and who made it and its language's name in each
    language, as {en, ru}, which l10n.js's T() takes as words made (the player
    names its voices so, listen.js); the version of its contents,
    which the left rail asks for under it (/rail/<key>); and the recordings of
    it, `voices`, each by its key and name, the first of which its ▶ plays
    unless Settings names a browser's voice.  HTML, escaped.  In the dialog,
    so in the shell."""
    out = [{"key": x["key"], "lang": x["lang"], "title": str(escape(x["title"])),
            "label": str(x["label"]), "by": dict(x["by"].by), "language": dict(x["language"].by),
            "toc": (toc_of(x["key"]) or {}).get("v"),
            "voices": [{"key": v["key"], "label": v["label"]} for v in voices() if v["tr"] == x["key"]]}
           for x in translations()]
    return Markup(json.dumps(out, ensure_ascii=False).replace("</", "<\\/"))


T.env.globals["translations_json"] = translations_json


@functools.lru_cache(maxsize=256)
def _translated(mtime_ns: int, bilingual: bool, paper: int, sec: int) -> dict:
    try:
        got = queries.translated(db(), paper, sec)
    except sqlite3.Error:
        return {"has": {}, "html": "", "v": ""}       # a database from before 010_translation.sql
    html = T.env.get_template("tr_section.html").render(heads=got["heads"], rows=got["rows"])
    # Its version is a hash of what it sends, the words of its cards in each
    # language with it: a build that changes nothing moves nothing (trap 29).
    return {"has": got["has"], "html": html,
            "v": hashlib.sha256(html.encode()).hexdigest()[:12] if got["rows"] else ""}


def translated(paper: int, sec: int) -> dict:
    """A section's translations, kept per database: the section page reads
    its version and its folds' data-has, /tr/ its fragment, drawn from
    queries.translated() by templates/tr_section.html."""
    return _translated(db_version(), l10n.BILINGUAL, paper, sec)


# The fragment's frame: tr_section.html with nothing in it.  Between its ends
# stand every translation's headings, then every translation's paragraphs, each
# in Settings' order, as queries.translated() orders them.
TR_FRAME = ('<div class="trs">\n', "</div>")


def tr_pieces(paper: int, sec: int) -> dict[str, tuple[str, str]]:
    """Each translation's share of /tr/<paper>:<section>, {key: (its headings,
    its paragraphs and their notes)}, in Settings' order, for the offline copy,
    which keeps each translation apart (offline/pages.py): the frame around
    them all, joined in order, is the fragment."""
    got = queries.translated(db(), paper, sec)
    tpl = T.env.get_template("tr_section.html")
    if tpl.render(heads=[], rows=[]) != "".join(TR_FRAME):
        raise ValueError("tr_section.html's frame is not TR_FRAME")

    def inner(**what) -> str:
        return tpl.render(**what)[len(TR_FRAME[0]):-len(TR_FRAME[1])]
    return {k: (inner(heads=[h for h in got["heads"] if h["k"] == k], rows=[]),
                inner(heads=[], rows=[r for r in got["rows"] if r["k"] == k]))
            for k in dict.fromkeys(r["k"] for r in got["rows"])}


@app.get("/tr/{ref}", include_in_schema=False)
def translations_of(ref: str, v: str = ""):
    """A section's translations, for the folds under its paragraphs (ub.js),
    which fetch it the first time one is opened: every translation the section
    has, not only those a reader ticked, so that no setting reaches the server.
    Asked for under its version (the article's data-trv), the answer is kept
    for good, as /rail/N's is."""
    m = RE_SEC.fullmatch(ref)
    got = translated(int(m[1]), int(m[2])) if m else None
    if not got or not got["v"]:
        return Response("No translation has this section.\n", status_code=404, media_type="text/plain")
    cache = "public, max-age=31536000, immutable" if v == got["v"] else "no-cache"
    return HTMLResponse(got["html"], headers={"Cache-Control": cache})


def db_version() -> int:
    """Which database this is: its mtime, which every cache here keys on."""
    try:
        return DB.stat().st_mtime_ns
    except OSError:
        return 0


ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV"}
# What the left rail says itself (templates/_rail.html), which its version holds:
# the interface's words.  Not its contents' own words, "0. Introduction",
# "Part I.", "9 and 10.", which are in the contents' language, English for the
# book's and the translation's own in a translation's (/rail/<key>), whatever
# the interface's (Tigran, 2026-10-27): until then they followed the
# interface, and a reader of it in Russian read «0. Введение» and «Часть I.»
# among the book's English titles.
RAIL_WORDS = ("Contents", "The book", "Show the contents in a translation")
# The contents' own words, keyed as l10n's catalog keys them.
TOC_WORDS = {"intro": "0. Introduction", "part": "Part {r}.", "and": "{a} and {b}"}


@functools.lru_cache(maxsize=4)
def _book(mtime_ns: int, bilingual: bool) -> dict:
    con = db()
    sections: dict[int, list[dict]] = {}
    for r in con.execute("SELECT paper_n, n, title_html, combined_with FROM section"
                         " ORDER BY paper_n, n"):
        sections.setdefault(r["paper_n"], []).append(dict(r))
    papers = [dict(r) for r in con.execute("SELECT n, title, part_n FROM paper ORDER BY n")]
    parts = [dict(r, roman=ROMAN[r["n"]],
                  papers=[p for p in papers if p["part_n"] == r["n"]])
             for r in con.execute("SELECT n, title FROM part ORDER BY n")]
    # What the rail draws, hashed: the rail asks for a paper's sections under
    # it (/rail/N?v=...), so a browser may keep the answer for good and still
    # never show a stale one.  Not the database's mtime, which every build
    # moves: every section page carries it, and the offline copy would change
    # every paper's chunk with each deploy, the book unchanged.  With the words
    # the rail says itself, in each language (ubsite/l10n.py), so that a fragment
    # kept from before they changed is not drawn again.
    said = [l10n.BILINGUAL] + [l10n.tr(k).by for k in RAIL_WORDS]
    v = hashlib.sha256(json.dumps([papers, sections, said], sort_keys=True).encode()).hexdigest()[:12]
    return {"foreword": [p for p in papers if p["part_n"] is None],
            "parts": parts, "sections": sections, "v": v}


def book() -> dict:
    """The whole book as the left rail draws it: the Foreword, the four parts
    with their papers, and every paper's sections.  Cached on the database's
    mtime, as sources() is."""
    return _book(db_version(), l10n.BILINGUAL)


T.env.globals["book"] = book


@functools.lru_cache(maxsize=2)
def _text_version(mtime_ns: int) -> str:
    row = db().execute("SELECT value FROM stat WHERE key='text_version'").fetchone()
    return str(row[0]) if row else ""


def text_version() -> str:
    """The version of the text this database carries (build/versions.py), which
    the bar at the foot hands the browser (base.html `data-tv`), so that the
    place it keeps, and a bookmark, says which text its reference is in."""
    return _text_version(db_version())


T.env.globals["text_version"] = text_version
T.env.globals["settings_groups"] = settings.groups
T.env.globals["settings_defaults"] = settings.defaults()
T.env.globals["site_defaults"] = settings.site_defaults()
T.env.globals["settings_spared"] = settings.SPARED
settings.followed()          # or ValueError: settings.DEVICE names a setting there is not
T.env.globals["settings_device"] = settings.DEVICE
T.env.globals["account_hosts"] = settings.ACCOUNT_HOSTS
T.env.globals["bilingual"] = lambda: l10n.BILINGUAL


# The same build is live at two addresses, and an app installed from each looked
# the same, as did a tab of each (Tigran, 2026-10-15).  So each says which it is:
# its manifest's full name names the site, and ubsite.ddns.net's icons have a
# burgundy book (tools/make_icons.py VARIANTS): ubsite.sigmaai.au is the main
# site, and has the blue (Tigran, 2026-10-24; the other way round until then).
# Only Chrome's install dialog and chrome://webapks show that name: Android
# labels the app with short_name, under its icon and in Settings > Apps alike
# (Chromium's WebAPK template), and it stays "Urantia Book" on both, since it
# has no room for more.  Any other host, this machine's included, looks like the
# main site, without its name.  The server answers the manifest and the touch
# icon by host, and the offline copy, made once for both, holds neither
# (offline-core.js HOSTED).  The tab's icon is chosen in the page, from its
# address, by base.html's head script, which is handed this table; the header's
# mark and the home page's logo are the same on both.
SITES = {"ubsite.ddns.net": "-burgundy", "ubsite.sigmaai.au": ""}
T.env.globals["sites"] = SITES
# Where the site's source is kept, which About names (base.html, Settings' last
# line; ub.js draws the window).
REPO = "https://github.com/The-Urantia-Book-Fellowship/ubsite"
T.env.globals["repo"] = REPO
# Whom a reader writes to about what the site keeps and about its terms
# (privacy.html, terms.html): Tigran's own address (2026-11-18: "make them
# both my Gmail"), the one Google's sign-in screen gives for the site too,
# since the pages say that he runs it.  /api keeps its own, for questions
# about the API.  In the code, not a host's own, since the pages are kept in
# the offline copy, which is one for every host.
CONTACT = "aivazian.tigran@gmail.com"


def _site(request: Request) -> tuple[str, str]:
    """(the site's name, its icons' suffix) for the host the request was sent to."""
    host = request.url.hostname or ""
    return (host, SITES[host]) if host in SITES else ("", "")


# Asked for by fixed name at the root, with or without a <link>: browsers try
# /favicon.ico, iOS /apple-touch-icon.png.  Both are drawn from favicon.svg by
# tools/make_icons.py.  Without these they fell through to the {ref} route and
# got the not-found page, as HTML.
@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(ROOT / "ubsite" / "static" / "favicon.ico", media_type="image/x-icon")


@app.get("/apple-touch-icon.png", include_in_schema=False)
def touch_icon(request: Request):
    return FileResponse(ROOT / "ubsite" / "static" / f"apple-touch-icon{_site(request)[1]}.png")


# Asked for by a crawler before it crawls; every other crawler may read it all.
# Reflectionbot gathers pages to train Reflection AI's models (reflection.ai/bot)
# and sends no readers: from 2026-10-09 it took a thousand pages a day from pi5,
# asking here 32 times and getting a 404, which says take everything.  Refused
# here alone on 2026-10-15 (Tigran); should it crawl on, nginx refuses it next.
ROBOTS = "User-agent: Reflectionbot\nDisallow: /\n"


@app.get("/robots.txt", include_in_schema=False)
def robots():
    return Response(ROBOTS, media_type="text/plain")


@app.get("/google{token}.html", include_in_schema=False)
def site_verification(request: Request, token: str):
    """Google's proof that this address is its owner's (settings.py
    SITE_VERIFICATION): the file Search Console names, with the one line it
    asks for, on the host it was given for and on no other."""
    name = f"google{token}.html"
    if settings.SITE_VERIFICATION.get(request.url.hostname or "") != name:
        raise HTTPException(status_code=404)
    return Response(f"google-site-verification: {name}", media_type="text/html")


@app.get("/audio/{key}/{name:path}", include_in_schema=False)
def audio_file(request: Request, key: str, name: str):
    """A recording, by the name the database lists -- and only such a name.

    Nothing is resolved from the URL alone: the file must be a row of
    audio_file, so no path the build did not check can be served.  Starlette
    answers a Range request with 206, which Safari needs before it will seek.
    The names never change content (the MH files are pinned by SHA-256 in
    data/audio/mh-files.tsv, the synthetic ones carry their hash), so a browser
    may keep them for good.

    A file a player would take for shorter than it is goes out with an Info
    frame after its ID3v2 tag (build/mp3.py; 1,356 of Григорий Войнер's):
    the file on the disk is the master, untouched, and `_with_head` sends it
    with the frame the build stored put in, whole or by range.

    A name in .webm is a file's compact copy, where its reading has one
    (audio_compact, 2026-11-22): the file's own name, .webm for .mp3, which
    listen.js asks for where the browser plays Opus, from the reading's
    compact_root under the project.
    """
    headers = {"Cache-Control": "public, max-age=31536000, immutable"}
    if name.endswith(".webm"):
        try:
            row = db().execute(
                "SELECT s.compact_root FROM audio_compact c JOIN audio_file f ON f.id = c.file_id"
                " JOIN audio_source s ON s.id = f.source_id WHERE s.key = ? AND c.name = ?", (key, name)).fetchone()
        except sqlite3.Error:
            row = None
        if row is None:
            raise HTTPException(status_code=404)
        return FileResponse(ROOT / row["compact_root"] / name, media_type="audio/webm", headers=headers)
    try:
        row = db().execute(
            "SELECT s.root, f.head_at, f.head, f.sent_sha256 FROM audio_file f"
            " JOIN audio_source s ON s.id=f.source_id WHERE s.key=? AND f.name=?", (key, name)).fetchone()
    except sqlite3.Error:
        row = None
    if row is None:
        raise HTTPException(status_code=404)
    # A relative root is the project's own (the AI voice, under var/).
    path = ROOT / row["root"] / name
    if row["head"] is None:
        return FileResponse(path, media_type="audio/mpeg", headers=headers)
    return _with_head(request, path, row["head_at"], bytes(row["head"]), row["sent_sha256"], headers)


RE_BYTES = re.compile(r"bytes=(\d*)-(\d*)")     # a Range header's one range


def _with_head(request: Request, path: pathlib.Path, at: int, head: bytes, sha: str, headers: dict) -> Response:
    """The file at `path` with `head` put in at byte `at`: all of it, or the
    one range asked for, as FileResponse answers for a file sent as it is.
    Its ETag is its digest as sent, which never changes; a range asked for
    under another (If-Range) gets the whole."""
    try:
        size = path.stat().st_size + len(head)
    except OSError:
        raise HTTPException(status_code=404)
    etag = f'"{sha[:32]}"'
    headers = {**headers, "Accept-Ranges": "bytes", "ETag": etag}
    lo, hi, status = 0, size - 1, 200
    asked = request.headers.get("range")
    if asked and request.headers.get("if-range", etag) == etag:
        m = RE_BYTES.fullmatch(asked.strip())
        if m and (m[1] or m[2]):
            if m[1]:
                lo, hi = int(m[1]), min(int(m[2]) if m[2] else size - 1, size - 1)
            else:
                lo = max(0, size - int(m[2]))                 # the last so many bytes
            if lo > hi or lo >= size:
                return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{size}"})
            status = 206
            headers["Content-Range"] = f"bytes {lo}-{hi}/{size}"
        # Several ranges at once, or another unit: the whole, which is allowed.
    headers["Content-Length"] = str(hi - lo + 1)

    def body():
        # What is sent is three pieces: the file up to `at`, the frame, the rest.
        with open(path, "rb") as fh:
            pos = lo
            while pos <= hi:
                if pos < at:
                    fh.seek(pos)
                    piece = fh.read(min(1 << 16, at - pos, hi - pos + 1))
                elif pos < at + len(head):
                    piece = head[pos - at:hi - at + 1]
                else:
                    fh.seek(pos - len(head))
                    piece = fh.read(min(1 << 16, hi - pos + 1))
                if not piece:
                    return                                   # shorter than listed: the build checks sizes
                pos += len(piece)
                yield piece

    return _Pieces(body(), status_code=status, headers=headers, media_type="audio/mpeg")


class _Pieces(Response):
    """A body sent as its pieces come, each read off the event loop, as
    FileResponse sends a file's.  Not Starlette's streaming response, which
    listens for the client's leaving in a loop of its own beside the sending:
    nothing here needs it, a piece that cannot be sent raising as a file's
    does."""

    def __init__(self, pieces, status_code: int, headers: dict, media_type: str):
        self.pieces = pieces
        self.status_code = status_code
        self.media_type = media_type
        self.background = None
        self.body = b""
        self.init_headers(headers)

    async def __call__(self, scope, receive, send) -> None:
        await send({"type": "http.response.start", "status": self.status_code, "headers": self.raw_headers})
        try:
            while True:
                piece = await run_in_threadpool(next, self.pieces, None)
                if piece is None:
                    break
                await send({"type": "http.response.body", "body": piece, "more_body": True})
        finally:
            await run_in_threadpool(self.pieces.close)       # the file, whatever became of the sending
        await send({"type": "http.response.body", "body": b"", "more_body": False})


def section_audio(con, section_id: int) -> dict:
    """Every voice's segments for one section, as listen.js wants them.

    {key: {label, kind, by, files: [url, ...], segs: [[ref, file, start, end], ...]}}
    A segment's ref is its paragraph's, or null for the spoken heading.  A
    reading of a translation says so, `tr` its key and `lang` its language:
    the player starts it from that translation's ▶ and marks that
    translation's lines, never the English text's (listen.js).  A reading
    with a compact copy says so too, `compact`: each file's is at its
    address, .webm for .mp3, which listen.js asks for where the browser
    plays Opus; the addresses here stay the files', for a browser that does
    not, and for a page from before the copy.
    """
    out = {}
    try:
        rows = con.execute(
            "SELECT s.key, s.label, s.kind, s.granularity, s.credit, s.credit_url,"
            "  s.translation AS tr, s.compact_root, t.lang, f.name, g.start_ms, g.end_ms,"
            "  p.ref FROM audio_segment g JOIN audio_source s ON s.id=g.source_id"
            " JOIN audio_file f ON f.id=g.file_id"
            " LEFT JOIN translation t ON t.key = s.translation"
            " LEFT JOIN paragraph p ON p.id=g.paragraph_id"
            " WHERE g.section_id=? ORDER BY s.id, g.ord", (section_id,)).fetchall()
    except sqlite3.Error:
        return {}
    for r in rows:
        v = out.get(r["key"])
        if v is None:
            v = out[r["key"]] = {"label": r["label"], "kind": r["kind"],
                                 "by": r["granularity"], "credit": r["credit"],
                                 "credit_url": r["credit_url"], "files": [], "segs": []}
            if r["tr"]:
                v["tr"], v["lang"] = r["tr"], r["lang"]
            if r["compact_root"]:
                v["compact"] = True
        url = f"/audio/{r['key']}/{r['name']}"
        if url not in v["files"]:
            v["files"].append(url)
        v["segs"].append([r["ref"], v["files"].index(url), r["start_ms"], r["end_ms"]])
    return out


def play_times(audio: dict) -> dict:
    """Each paragraph's time beside its ▶, {ref: "m:ss"}, as listen.js draws it
    (place(), clock()): in the English text's first reading cut at the
    paragraph, from where the ▶ starts, a section's first paragraph with its
    spoken heading.  For Help's example, where listen.js does not run."""
    v = next((v for v in audio.values() if not v.get("tr") and v["by"] == "paragraph"), None)
    out, segs = {}, v["segs"] if v else []
    for i, (ref, _file, start, end) in enumerate(segs):
        if ref is None:
            continue
        ms = end - start
        if i and segs[i - 1][0] is None:
            ms += segs[i - 1][3] - segs[i - 1][2]
        n = max(1, int(ms / 1000 + .5))
        out[ref] = f"{n // 60}:{n % 60:02d}"
    return out


@app.get("/speech/{ref}", include_in_schema=False)
def speech(ref: str):
    """A section's text as a voice reads it (build/speech.py), for the
    browser's own voice: {"segs": [[ref, text], ...]} in reading order, the
    heading first with ref null.  listen.js fetches it only when that voice is
    chosen, so a page carries its text once.
    """
    m = RE_SEC.fullmatch(ref)
    rows = db().execute(
        "SELECT p.ref, x.text FROM speech x JOIN section s ON s.id=x.section_id"
        " LEFT JOIN paragraph p ON p.id=x.paragraph_id"
        " WHERE s.paper_n=? AND s.n=? ORDER BY p.para_n IS NOT NULL, p.para_n",
        (int(m[1]), int(m[2]))).fetchall() if m else []
    if not rows:
        raise HTTPException(status_code=404)
    return JSONResponse({"segs": [[r["ref"], r["text"]] for r in rows]},
                        headers={"Cache-Control": "no-cache"})


@app.get("/speech/{key}/{ref}", include_in_schema=False)
def speech_tr(key: str, ref: str):
    """A section of translation `key` as the browser's voice reads it
    (build/speech.py derive_tr), in the shape /speech/ sends the English's:
    its heading first, where it titles the section, then each paragraph it
    has.  404 for a section it has none of."""
    m = RE_SEC.fullmatch(ref)
    try:
        rows = db().execute(
            "SELECT p.ref, x.text FROM tr_speech x JOIN section s ON s.id=x.section_id"
            " LEFT JOIN paragraph p ON p.id=x.paragraph_id"
            " WHERE x.translation=? AND s.paper_n=? AND s.n=? ORDER BY p.para_n IS NOT NULL, p.para_n",
            (key, int(m[1]), int(m[2]))).fetchall() if m else []
    except sqlite3.Error:
        rows = []                                    # a database from before tr_speech
    if not any(r["ref"] for r in rows):
        raise HTTPException(status_code=404)
    return JSONResponse({"segs": [[r["ref"], r["text"]] for r in rows]},
                        headers={"Cache-Control": "no-cache"})


# --------------------------------------------------------------------------
# Work offline.  Every page registers /sw.js where a worker can run, which
# downloads the copy that `make offline` built (offline/, var/offline/) and
# answers from it, first while the copy is the site's build, and otherwise
# when the network does not (Tigran, 2026-11-10; until then only a reader who
# ticked the copy in Settings ran the worker, which went to the network
# first).

# SQLite's WebAssembly build (vendor/sqlite-wasm/), which searches the copy.
ENGINE = {"sqlite3.js": "text/javascript", "sqlite3.wasm": "application/wasm"}
RE_CHUNK = re.compile(r"[0-9a-f]{16}\.gz")


@functools.lru_cache(maxsize=4)
def _engine(name: str, mtime_ns: int) -> tuple[bytes, str]:
    data = (ROOT / "vendor" / "sqlite-wasm" / name).read_bytes()
    return gzip.compress(data, 9, mtime=0), hashlib.sha256(data).hexdigest()[:10]


def engine(name: str) -> tuple[bytes, str]:
    """A file of the engine, gzipped once, and the hash its URL carries."""
    return _engine(name, (ROOT / "vendor" / "sqlite-wasm" / name).stat().st_mtime_ns)


def _etagged(request: Request, body: bytes, media_type: str, salt: str = "", gz: bool = False,
             **headers) -> Response:
    """`body`, or a bodiless 304 when the browser holds it already.  A browser
    with Work offline on asks again for the worker and the scripts it imports
    after every page it loads, to see whether the worker has changed.  With
    `gz`, gzipped where the browser takes it, the tag the body's own: nginx
    compresses only under /static/ (deploy/ubsite.nginx)."""
    tag = '"' + hashlib.sha256(body).hexdigest()[:16] + salt + '"'
    headers = {"ETag": tag, "Cache-Control": "no-cache", **headers}
    if gz:
        headers["Vary"] = "Accept-Encoding"
    if tag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    if gz and "gzip" in request.headers.get("accept-encoding", ""):
        return Response(gzip.compress(body, 6, mtime=0), media_type=media_type,
                        headers={**headers, "Content-Encoding": "gzip"})
    return Response(body, media_type=media_type, headers=headers)


@app.get("/sw.js", include_in_schema=False)
def service_worker(request: Request):
    """The offline copy's service worker, at the root so that its scope is the
    whole site.  The scripts it loads are named with their hashes, put in place
    of __VERSIONS__ here, so that a change to any of them is a change to this
    file, which is what makes a browser install the worker again."""
    v = {"core": asset("offline-core.js"), "l10n": l10n_url(),
         **{k.split(".")[1]: f"/offline/{k}?v={engine(k)[1]}" for k in ENGINE}}
    src = (STATIC / "sw.js").read_text()
    if src.count("var V = __VERSIONS__;") != 1:
        raise RuntimeError("static/sw.js has lost its `var V = __VERSIONS__;`")
    body = src.replace("var V = __VERSIONS__;", f"var V = {json.dumps(v)};")
    return _etagged(request, body.encode(), "text/javascript")


@app.get("/l10n.js", include_in_schema=False)
def l10n_script(request: Request, v: str = ""):
    """The scripts' words (l10n_js()), kept for good under its hash.  Gzipped
    here: nginx compresses only under /static/."""
    data, gz, h = l10n_js()
    headers = {"Cache-Control": "public, max-age=31536000, immutable" if v == h else "no-cache",
               "Vary": "Accept-Encoding"}
    if "gzip" in request.headers.get("accept-encoding", ""):
        return Response(gz, media_type="text/javascript", headers={**headers, "Content-Encoding": "gzip"})
    return Response(data, media_type="text/javascript", headers=headers)


@app.get("/offline/manifest.json", include_in_schema=False)
def offline_manifest(request: Request):
    """What the copy holds: every chunk, by the hash of its bytes.  A worker
    asks for it to learn whether its copy is still the site's, and its ETag
    makes the usual answer a 304 of a few hundred bytes."""
    try:
        body = (OFFLINE / "manifest.json").read_bytes()
    except OSError:
        return Response("No offline copy has been built.\n", status_code=404, media_type="text/plain")
    return _etagged(request, body, "application/json")


@functools.lru_cache(maxsize=8)
def _audio_list(key: str, mtime_ns: int) -> bytes | None:
    """A recording's files by paper, for keeping it offline (sw.js, offline.js):
    each file's name under /audio/<key>/, its size and the head of its
    SHA-256, as the copy's chunks are hashed, so that the worker can hold each
    to the list; each paper's and part's size and length, and the voice's own.
    A file is heard in one paper: a recording of part of the book lists the
    papers it has, and the parts that have any.  Made once per database, and
    the same bytes from the same rows (CLAUDE.md trap 29).

    A reading with a compact copy (2026-11-22) has each copy's size and the
    head of its digest after the file's, `[name, bytes, sha, cbytes, csha]`,
    and each paper's, part's and its own size in it, `cbytes`, beside
    `bytes`: appended, so that a worker or a page from before reads the file
    as it did.  offline.js shows the copy's sizes where the browser plays
    Opus, and asks the worker to keep the copy (sw.js keepOne)."""
    con = db()
    src = con.execute("SELECT id, key, label, kind, credit, credit_url, translation FROM audio_source"
                      " WHERE key = ?", (key,)).fetchone()
    if src is None:
        return None
    by_paper: dict[int, list] = {}
    for r in con.execute(
            # As sent: with its Info frame, where it has one (audio_file()).
            "SELECT f.name, f.bytes + COALESCE(LENGTH(f.head), 0) AS bytes, f.duration_ms,"
            " COALESCE(f.sent_sha256, f.sha256) AS sha256, MIN(sec.paper_n) AS paper,"
            " COUNT(DISTINCT sec.paper_n) AS papers, c.bytes AS cbytes, c.sha256 AS csha256"
            " FROM audio_file f JOIN audio_segment g ON g.file_id = f.id JOIN section sec ON sec.id = g.section_id"
            " LEFT JOIN audio_compact c ON c.file_id = f.id"
            " WHERE f.source_id = ? GROUP BY f.id ORDER BY paper, f.name", (src["id"],)):
        if r["papers"] != 1:
            raise RuntimeError(f"audio {key}: {r['name']} is heard in {r['papers']} papers")
        by_paper.setdefault(r["paper"], []).append(r)
    titles = {r["n"]: (r["title"], r["part_n"] or 1) for r in con.execute("SELECT n, title, part_n FROM paper")}
    part_titles = {r["n"]: r["title"] for r in con.execute("SELECT n, title FROM part")}
    # A translation's reading is listed under that translation's own titles,
    # where it has them: who keeps a Russian reading reads Russian.
    if src["translation"]:
        for r in con.execute("SELECT paper_n, text FROM tr_heading WHERE translation = ? AND kind = 'title'"
                             " AND section_n IS NULL", (src["translation"],)):
            if r["paper_n"] in titles:
                titles[r["paper_n"]] = (r["text"], titles[r["paper_n"]][1])
        for r in con.execute("SELECT n, title FROM tr_part WHERE translation = ?", (src["translation"],)):
            part_titles[r["n"]] = r["title"]
    compact = bool(by_paper) and all(f["cbytes"] is not None for fs in by_paper.values() for f in fs)
    papers = [{"n": n, "title": titles[n][0], "part": titles[n][1],
               "bytes": sum(f["bytes"] for f in fs), "seconds": round(sum(f["duration_ms"] for f in fs) / 1000),
               "files": [[f["name"], f["bytes"], f["sha256"][:16]]
                         + ([f["cbytes"], f["csha256"][:16]] if compact else []) for f in fs],
               **({"cbytes": sum(f["cbytes"] for f in fs)} if compact else {})}
              for n, fs in sorted(by_paper.items())]
    parts = []
    for p in con.execute("SELECT n, title, first_paper, last_paper FROM part ORDER BY n"):
        first = 0 if p["n"] == 1 else p["first_paper"]       # the Foreword with Part I
        mine = [x for x in papers if first <= x["n"] <= p["last_paper"]]
        if mine:
            parts.append({"n": p["n"], "title": part_titles[p["n"]], "first": first, "last": p["last_paper"],
                          "papers": len(mine), "of": p["last_paper"] - first + 1,
                          "bytes": sum(x["bytes"] for x in mine), "seconds": sum(x["seconds"] for x in mine),
                          **({"cbytes": sum(x["cbytes"] for x in mine)} if compact else {})})
    data = {"key": key, "label": src["label"], "kind": src["kind"], "credit": src["credit"],
            "credit_url": src["credit_url"], "bytes": sum(x["bytes"] for x in papers),
            "seconds": sum(x["seconds"] for x in papers), "parts": parts, "papers": papers,
            **({"cbytes": sum(x["cbytes"] for x in papers)} if compact else {})}
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()


@app.get("/offline/audio/{key}.json", include_in_schema=False)
def offline_audio_list(request: Request, key: str):
    """A recording's files by paper (_audio_list), which Settings' Offline tab
    draws its tree from and the worker keeps papers by; the copy holds it as
    the chunk audio-<key> (offline/pages.py), so the tab draws offline too."""
    body = _audio_list(key, DB.stat().st_mtime_ns) if re.fullmatch(r"[a-z0-9-]+", key) else None
    if body is None:
        return Response("No such recording.\n", status_code=404, media_type="text/plain")
    return _etagged(request, body, "application/json", gz=True)


@app.get("/offline/c/{name}", include_in_schema=False)
def offline_chunk(name: str):
    """A chunk of the copy, gzipped, named by its hash, so kept for good."""
    f = OFFLINE / "c" / name
    if not RE_CHUNK.fullmatch(name) or not f.is_file():
        return Response("No such chunk.\n", status_code=404, media_type="text/plain")
    return FileResponse(f, media_type="application/octet-stream",
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/offline/{name}", include_in_schema=False)
def offline_engine(name: str, request: Request):
    if name not in ENGINE:
        return Response("No such file.\n", status_code=404, media_type="text/plain")
    body, _ = engine(name)
    if "gzip" not in request.headers.get("accept-encoding", ""):
        return _etagged(request, gzip.decompress(body), ENGINE[name], Vary="Accept-Encoding")
    return _etagged(request, body, ENGINE[name], "-gz", Vary="Accept-Encoding", **{"Content-Encoding": "gzip"})


@app.get("/manifest.webmanifest", include_in_schema=False)
def web_manifest(request: Request):
    """What lets a reader install the site as an app: a Home Screen icon, and on
    an iPhone the only way an offline copy is kept for good (Safari deletes a
    site's stored data after seven days of use without a visit).  Each host's
    names it and its icons (SITES).  A variant's icons are its PNGs alone: the
    SVG is the blue book, and a browser may take it over a PNG."""
    host, v = _site(request)
    icons = [{"src": f"/static/icon-192{v}.png", "sizes": "192x192", "type": "image/png"},
             {"src": f"/static/icon-512{v}.png", "sizes": "512x512", "type": "image/png"}]
    if not v:
        icons.append({"src": "/static/favicon.svg", "sizes": "any", "type": "image/svg+xml"})
    return JSONResponse({
        "name": f"The Urantia Book · {host}" if host else "The Urantia Book", "short_name": "Urantia Book",
        "description": "The Uversa Press text read together with its index.",
        "start_url": "/", "scope": "/", "display": "standalone",
        "background_color": "#f8f5f0", "theme_color": "#f8f5f0",  # --paper
        "icons": icons,
    }, media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})


@app.get("/healthz")
def healthz():
    """What deploy.sh polls, and what a restart must satisfy before it counts.

    Touches the database rather than just returning 200, so a deploy that ships
    a missing or truncated ub.db fails at the push instead of at a reader.  The
    source commits say which text and index the site carries, so whether it is
    behind is one comparison with `git rev-parse HEAD` in each repo.
    """
    try:
        con = db()
        n = con.execute("SELECT value FROM stat WHERE key='paragraphs'").fetchone()
        built = con.execute("SELECT built_at FROM build").fetchone()
        tv = con.execute("SELECT value FROM stat WHERE key='text_version'").fetchone()
        return {"ok": bool(n and n[0] == 14586), "paragraphs": n[0] if n else 0,
                "built_at": built[0] if built else None,
                "text_version": tv[0] if tv else None,
                # Search by meaning: true, answering; false, this host has the
                # model and has not loaded it, yet or at all; null, it has none.
                "meaning": meaning.status(),
                "sources": {k: {"commit": v["commit"], "dirty": v["dirty"]}
                            for k, v in sources().items()}}
    except Exception as exc:                       # noqa: BLE001
        return {"ok": False, "error": str(exc)}


@app.get("/stats", include_in_schema=False)
def stats_page(request: Request, days: str = "30", me: str = ""):
    """Who visits, from where, and what they read: the owner's page.

    Behind HTTP Basic auth (ubsite/stats.py); without its stats.passwd it does
    not exist.  It marks the browser that opens it with the cookie ub_me=1, so
    that the owner's own reading is not counted; ?me=count says count it after
    all (ub_me=0), and ?me=skip goes back.
    """
    ok = stats.allowed(request.headers.get("authorization"))
    if ok is None:
        return missing(request, "There is no page at this address.")
    if not ok:
        return Response("The password is wrong, or was not given.", status_code=401,
                        headers={"WWW-Authenticate": 'Basic realm="ubsite stats", charset="UTF-8"'})
    period = days if days in stats.PERIODS else "30"
    skip = {"count": "0", "skip": "1"}.get(me, request.cookies.get("ub_me", "1"))
    resp = page(request, "stats.html", r=stats.report(db(), stats.PERIODS[period]),
                period=period, periods=stats.PERIODS, counted=skip == "0")
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Robots-Tag"] = "noindex"
    resp.set_cookie("ub_me", skip, max_age=10 * 365 * 86400, path="/", secure=True,
                    httponly=True, samesite="lax")
    return resp


# --------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    con = db()
    stats = dict(con.execute("SELECT key, value FROM stat").fetchall())
    # The A-Z alone: index_entries in `stat` also counts the appendices and the
    # chronology, which the home page counts on a line of their own.
    stats["headwords"] = con.execute(
        "SELECT COUNT(*) FROM index_entry WHERE scope='az' AND level=1").fetchone()[0]
    stats["az_entries"] = con.execute(
        "SELECT COUNT(*) FROM index_entry WHERE scope='az'").fetchone()[0]
    stats["app_events"], stats["app_names"] = con.execute(
        "SELECT SUM(n_events), SUM(n_entries) FROM appendix").fetchone()
    parts = con.execute("SELECT * FROM part ORDER BY n").fetchall()
    papers = con.execute("SELECT * FROM paper ORDER BY n").fetchall()
    # The passages of the moment (build/passage.py), all of them: the page
    # carries the list and a line of script shows one, another at each visit,
    # since a stored page is the same for every reader and every visit.
    passages = [list(r) for r in con.execute("SELECT ref, title, html FROM passage ORDER BY n")]
    return page(request, "home.html", stats=stats, parts=parts, papers=papers, roman=ROMAN, passages=passages)


@app.get("/read", response_class=HTMLResponse)
def contents(request: Request):
    con = db()
    parts = con.execute("SELECT * FROM part ORDER BY n").fetchall()
    papers = con.execute("SELECT * FROM paper ORDER BY n").fetchall()
    return page(request, "contents.html", parts=parts, papers=papers)


# A citation typed into the search box opens its first target, but cite.py
# makes a list of every number a range names, one at a time, as it parses
# (Papers 1-3, 1:2-5secs) and as it expands: 1:1.1-99999999 asked a worker for
# 3 GB, more than the unit's MemoryMax, whose end is the service stopped, and
# 1:1.1-99999999999999999999 was a 500 (review of 2026-11-09).  The book has
# 14,586 paragraphs, so words whose ranges together span more name nothing in
# it, and are searched for as words, as are a long query's and those written
# in other digits than 0-9, which offline-core.js never read as a citation.
# offline-core.js citable() is the same rule.
RE_RANGE = re.compile(r"([0-9]+)\s*[-–]\s*([0-9]+)")


def citable(q: str) -> bool:
    """Whether the search box's words may be read as a citation (cite.parse,
    cite.diagnose) without making more than the book's paragraphs of it."""
    if len(q) > 200 or re.search(r"(?![0-9])\d", q):
        return False
    span = 0
    for a, b in RE_RANGE.findall(q):
        if len(a) > 6 or len(b) > 6:
            return False
        span += max(int(b) - int(a), 0)
    return span <= 14586


@app.get("/search", response_class=HTMLResponse)
def search(request: Request, q: str = "", scope: str = Query("", alias="in"),
           page_no: str = Query("1", alias="page")):
    """Index hits, text hits, the study notes, each translation and the 1955
    readings, kept apart.

    With no `in`, an overview: the first few of each list.  `in=index`,
    `in=text`, `in=study`, `in=notes` or a translation's key, `in=ud`, opens
    that one list whole, a hundred to a page.  Either way the number beside a
    heading counts exactly what its list holds, so "Show all" always delivers
    the number it promised.  Every list is sent, and CSS shows those Settings
    asks for, since no setting reaches the server.
    """
    q = q.strip()
    con = db()
    # A Bible address, "John 3:16", «Ин 3:16», goes to the verse (ubsite/bible.py
    # jump), the Synodal's by its own names and numbers, before the book's
    # citations are tried: none of those reads a book's name.
    to = bible.jump(q) if q else None
    if to:
        return RedirectResponse(to, status_code=303)
    jump = cite.parse(q) if q and citable(q) else None
    if jump is not None:
        tg = list(jump.expand())
        if tg:
            p, s, n = tg[0]
            # A range of paragraphs opens whole, /86:5.14-15, as the address
            # takes it, and the address says what is wrong with one that
            # cannot be.  Only the first span: an address holds one range, not
            # a list, so 86:5.14,16 opens at 14 as before.
            if jump.kind == "para" and jump.spans[0][1] != n:
                n = f"{n}-{jump.spans[0][1]}"
            to = (f"/{p}" if s is None else f"/{p}:{s}"
                  + (f".{n}" if n is not None else ""))
            return RedirectResponse(to, status_code=303)
    trs = translations()
    scope = scope if scope in ("index", "text", "notes", "study", "kjv", "rsb", *(x["key"] for x in trs)) else ""
    # Digits 0-9 alone, as offline-core.js reads them: "²".isdigit() is True,
    # and int("²") was a 500, as was a page of 5,000 digits, more than int()
    # reads; a number that long is past the last page, where it opens (_window).
    digits = page_no.lstrip("0") if re.fullmatch(r"[0-9]+", page_no) else ""
    number = (int(digits) if len(digits) <= 18 else 10**18) if digits else 1
    fq = fts_query(q)
    heads, idx, txt, old, stu, bibs, found_tr = [], None, None, None, None, [], []
    if q and scope in ("", "index"):
        # An exact headword match must win.  Full-text rank cannot deliver that
        # -- bm25 scores term statistics and has no notion that the query names
        # an entry -- so searching "Jesus" put Joshua, parables and Amos above
        # it and the 796-entry article never appeared. Headwords are therefore
        # resolved separately: exact first, then prefix, then everything else.
        #
        # An Appendix B-F name counts as a headword when the A-Z has none by that
        # name -- 'Sumeria', 'widow in Rome' -- and links to its appendix line.
        heads = con.execute(
            "SELECT e.id, e.slug, e.headword, e.headword_html, e.scope, e.anchor, a.title AS appendix,"
            "  (SELECT n_descendants FROM entry_stats WHERE entry_id=e.id) AS kids"
            " FROM index_entry e LEFT JOIN appendix a ON a.letter=e.scope"
            " WHERE (e.scope='az' AND e.level=1" + APP_OWN + ")"
            "   AND (LOWER(RTRIM(e.headword,'.')) = LOWER(?)"
            "        OR LOWER(e.headword) LIKE LOWER(?) || '%')"
            " ORDER BY LOWER(RTRIM(e.headword,'.')) = LOWER(?) DESC,"
            "          e.scope<>'az', e.ord"
            " LIMIT 12",
            (q, q, q)).fetchall()
    if fq and scope in ("", "index"):
        # The headwords listed above are left out of this list, by entry id.
        # Not by slug: a subentry links through its headword's slug, so that
        # would drop every subentry of a headword already shown.
        shown = [h["id"] for h in heads]
        where = (" FROM index_entry_fts f JOIN index_entry e ON e.id=f.rowid"
                 " WHERE index_entry_fts MATCH ? AND (e.scope IN ('az','A')" + APP_OWN + ")"
                 + (f" AND e.id NOT IN ({','.join('?' * len(shown))})" if shown else ""))
        n = con.execute("SELECT COUNT(*)" + where, (fq, *shown)).fetchone()[0]
        size, off = _window(scope == "index", "index", number, n)
        rows = con.execute(
            "SELECT e.path_plain AS path, e.path_html, e.level, e.anchor, e.scope,"
            "  (SELECT slug FROM index_entry WHERE id=e.root_id) AS rslug,"
            "  (SELECT title FROM appendix WHERE letter=e.scope) AS appendix,"
            "  (SELECT label FROM chronology_event WHERE entry_id=e.id) AS event,"
            "  (SELECT label_html FROM chronology_event WHERE entry_id=e.id) AS event_html"
            + where + " ORDER BY rank LIMIT ? OFFSET ?",
            (fq, *shown, size, off)).fetchall()
        # What each hit shows, with the reader's words marked as in the text hits,
        # and its superscripts as beside the text.
        marked = mark_terms([r["event"] or r["path"] for r in rows], q,
                            [sups(r["event_html"] or r["path_html"]) for r in rows])
        idx = _hits(n, off, [dict(r, marked=m) for r, m in zip(rows, marked)])
    if fq and scope in ("", "text"):
        n = con.execute("SELECT COUNT(*) FROM paragraph_fts WHERE paragraph_fts MATCH ?",
                        (fq,)).fetchone()[0]
        size, off = _window(scope == "text", "text", number, n)
        # Each with its superscripts, as the page sets them: "611,121st".
        txt = _hits(n, off, [{"ref": r["ref"], "s": _snip(r["s"], r["text"], sups(r["html"]))}
                             for r in con.execute(
            "SELECT p.ref, p.text, p.html,"
            "  snippet(paragraph_fts, 0, char(2), char(3), char(4), 24) AS s"
            " FROM paragraph_fts f JOIN paragraph p ON p.id=f.rowid"
            " WHERE paragraph_fts MATCH ? ORDER BY p.ord LIMIT ? OFFSET ?",
            (fq, size, off)).fetchall()])
    if fq and scope in ("", "study"):
        # The study notes' words (Tigran, 2026-10-26), each line as the List of
        # study notes has it.  Always looked up, and shown only while Settings
        # shows the notes, and them in search results (ub.css .bystudy), for
        # settings never reach the server.
        where = (" FROM footnote_fts x JOIN footnote f ON f.id=x.rowid"
                 " JOIN paragraph p ON p.id=f.paragraph_id"
                 " WHERE footnote_fts MATCH ? AND f.kind='study'")
        n = con.execute("SELECT COUNT(*)" + where, (fq,)).fetchone()[0]
        size, off = _window(scope == "study", "study", number, n)
        hits = con.execute(
            "SELECT f.id, snippet(footnote_fts, 0, char(2), char(3), char(4), 24) AS s,"
            "  x.reading AS text, f.html" + where
            + " ORDER BY p.ord, f.anchor, f.ord LIMIT ? OFFSET ?", (fq, size, off)).fetchall()
        found = {n["id"]: n for n in queries.study(
            con, f"f.id IN ({','.join('?' * len(hits))})", tuple(h["id"] for h in hits))}
        stu = _hits(n, off, [_study_hit(found[h["id"]], _snip(h["s"], h["text"], sups(h["html"])))
                             for h in hits])
    for v in bible_versions() if fq else ():
        # The Bible, a list to each version (Tigran, 2026-11-21), a verse to a
        # line, what was found in its words and in its notes, the Synodal's
        # with ё as е.  Always looked up, every one, and on the overview shown
        # only where it found something, for a version Settings shows in the
        # Bible's pages (base.html, data-bible) and while it shows the Bible in
        # search results (ub.css .bybible).
        if scope not in ("", v["key"]):
            continue
        n = bible.hits(v["key"], fq, 0, 0)[0]
        size, off = _window(scope == v["key"], v["key"], number, n)
        got = _hits(n, off, [{**r, "s": r["s"] and _snip(r["s"]), "note": r["note"] and _snip(r["note"])}
                             for r in bible.hits(v["key"], fq, size, off)[1]])
        if got["n"] or scope:
            bibs.append({**v, "hits": got})
    # Each translation beside the text (Tigran, 2026-10-26), its paragraphs and
    # its translator's notes, ё as е.  Always looked up, every one of them, and
    # each list shown only for a translation Settings shows (base.html ubTr),
    # and while it shows the translations in search results (ub.css .trhits);
    # on the overview, only where it found something.
    tq = fts_query(fold(q))
    for x in trs:
        if scope in ("", x["key"]):
            got = _tr_hits(con, x["key"], tq, scope == x["key"], number) if tq else _hits(0, 0, [])
            if got["n"] or scope:
                found_tr.append({**x, "hits": got})
    if fq and scope in ("", "notes"):
        # What the 1955 cards say: the reading, and the committee's reasons beneath
        # it.  Always looked up, and shown only when Settings asks (ub.css
        # .by1955, off by default), for settings never reach the server.
        where = (" FROM footnote_fts x JOIN footnote f ON f.id=x.rowid"
                 " JOIN paragraph p ON p.id=f.paragraph_id"
                 " LEFT JOIN srt_item s ON s.id=f.srt_item_id"
                 " LEFT JOIN srt_item t ON t.id=s.see_id"
                 " WHERE footnote_fts MATCH ? AND f.kind='variant-1955'")
        n = con.execute("SELECT COUNT(*)" + where, (fq,)).fetchone()[0]
        size, off = _window(scope == "notes", "notes", number, n)
        hits = con.execute(
            "SELECT f.id, highlight(footnote_fts, 0, char(2), char(3)) AS reading,"
            "  snippet(footnote_fts, 1, char(2), char(3), char(4), 20) AS reasons,"
            "  x.reading AS reading_text, f.html AS reading_html, x.reasons AS reasons_text,"
            "  s.why_text AS a_text, s.why_html AS a_html, t.why_text AS b_text, t.why_html AS b_html"
            + where + " ORDER BY p.ord, f.ord LIMIT ? OFFSET ?", (fq, size, off)).fetchall()
        found = {n["id"]: n for n in queries.notes(
            con, f"f.id IN ({','.join('?' * len(hits))})", tuple(h["id"] for h in hits))}
        old = _hits(n, off, [
            _old_hit(found[h["id"]], _snip(h["reading"], h["reading_text"], sups(h["reading_html"])),
                     # Only where the search found something in them.
                     reasons=_snip(h["reasons"], h["reasons_text"],
                                   _reasons_at(h["a_text"], h["a_html"], h["b_text"], h["b_html"]))
                     if "\x02" in h["reasons"] else None)
            for h in hits])
    if q:
        # For the visit counter: a search that finds nothing is one the index might
        # answer.  So the 1955 readings, the study notes and the translations,
        # which most readers never see, count only where a reader asked for one
        # of them alone.
        request.state.hits = (len(heads) + (idx["n"] if idx else 0) + (txt["n"] if txt else 0)
                              + (old["n"] if old and scope == "notes" else 0)
                              + (stu["n"] if stu and scope == "study" else 0)
                              + sum(x["hits"]["n"] for x in bibs if scope == x["key"])
                              + sum(x["hits"]["n"] for x in found_tr if scope == x["key"]))
    return page(request, "search.html", q=q, scope=scope, idx=idx, txt=txt, old=old, stu=stu,
                bibs=bibs, trs=found_tr, heads=heads, diagnose=cite.diagnose(q) if q and citable(q) else None)


def _study_hit(n: dict, s: Markup) -> dict:
    """One study note among the search results (templates/_hits.html
    study_hit): its note (queries.study), the words it stands after, as the
    List of study notes shows them, and `s`, what the search found in it."""
    lead, word, _, _ = _around(n["para_text"], n["anchor"], before=10)
    return {**n, "before": lead + word, "s": s}


# A paragraph a translation's list holds: one whose words matched, or one of
# whose translator's notes did, for one translation (004_fts.sql).
TR_HIT = ("SELECT t.paragraph_id AS pid FROM tr_paragraph_fts f JOIN tr_paragraph t ON t.id=f.rowid"
          " WHERE tr_paragraph_fts MATCH ? AND t.translation=?"
          " UNION SELECT n.paragraph_id FROM tr_note_fts f JOIN tr_note n ON n.id=f.rowid"
          " WHERE tr_note_fts MATCH ? AND n.translation=?")


def _tr_hits(con: sqlite3.Connection, key: str, tq: str, whole: bool, number: int) -> dict:
    """One translation's list: a line to each paragraph it holds (TR_HIT), in
    the order of the book, by our reference.  Each with what the search found
    in the paragraph's words, `s`, or None where it found nothing there, and in
    its translator's notes, `notes`, each its key, number and snippet.  `tq` is
    the reader's words as fts_query() makes them, ё read as е (fold())."""
    args = (tq, key, tq, key)
    n = con.execute(f"SELECT COUNT(*) FROM ({TR_HIT})", args).fetchone()[0]
    size, off = _window(whole, "tr", number, n)
    rows = con.execute(f"SELECT h.pid, p.ref FROM ({TR_HIT}) h JOIN paragraph p ON p.id=h.pid"
                       " ORDER BY p.ord LIMIT ? OFFSET ?", (*args, size, off)).fetchall()
    ids = tuple(r["pid"] for r in rows)
    within = ",".join("?" * len(ids))
    said = {r["paragraph_id"]: _snip(_unfold(r["s"], r["text"]), r["text"],
                                     sups(r["html_hy"].replace("­", "")))
            for r in con.execute(
        "SELECT t.paragraph_id, t.text, t.html_hy,"
        "  snippet(tr_paragraph_fts, 0, char(2), char(3), char(4), 24) AS s"
        " FROM tr_paragraph_fts f JOIN tr_paragraph t ON t.id=f.rowid"
        f" WHERE tr_paragraph_fts MATCH ? AND t.translation=? AND t.paragraph_id IN ({within})",
        (tq, key, *ids))}
    notes: dict[int, list] = {}
    for r in con.execute(
            "SELECT n.paragraph_id, n.key, n.num, n.text, n.html_hy,"
            "  snippet(tr_note_fts, 0, char(2), char(3), char(4), 24) AS s"
            " FROM tr_note_fts f JOIN tr_note n ON n.id=f.rowid"
            f" WHERE tr_note_fts MATCH ? AND n.translation=? AND n.paragraph_id IN ({within})"
            " ORDER BY n.num", (tq, key, *ids)):
        notes.setdefault(r["paragraph_id"], []).append(
            {"key": r["key"], "num": r["num"],
             "s": _snip(_unfold(r["s"], r["text"]), r["text"], sups(r["html_hy"].replace("­", "")))})
    return _hits(n, off, [{"ref": r["ref"], "s": said.get(r["pid"]), "notes": notes.get(r["pid"], [])}
                          for r in rows])


def _old_hit(n: dict, reading: Markup, **more) -> dict:
    """One 1955 reading for a list (templates/_old.html), on the List of 1955
    readings and among the search results: its note (queries.notes), the
    reading as that list shows it, and today's words around its ring.  `more`
    is what that list alone shows -- `dec`, the verdict on the line, and
    `reasons`, a search's snippet -- under keys of their own: the note's
    columns are what its card is made from."""
    return {**n, "reading": reading,
            "now": _around(n["para_text"], n["anchor"], sup=sups(n["para_html"])), **more}


def _window(whole: bool, kind: str, number: int, n: int) -> tuple[int, int]:
    """(LIMIT, OFFSET) for one list: its overview slice, or one page of it whole.
    A page past the end is read as the last page."""
    if not whole:
        return OVERVIEW[kind], 0
    last = max(1, -(-n // PER_PAGE))
    return PER_PAGE, (min(number, last) - 1) * PER_PAGE


def _hits(n: int, off: int, rows) -> dict:
    return {"n": n, "rows": rows, "first": off + 1, "last": off + len(rows),
            "page": off // PER_PAGE + 1, "more": off + len(rows) < n}


@app.get("/index", response_class=HTMLResponse)
def index_front(request: Request):
    con = db()
    letters = con.execute(
        "SELECT letter, COUNT(*) n FROM index_entry WHERE scope='az' AND level=1"
        " GROUP BY letter ORDER BY letter='NUMBERS' DESC, letter").fetchall()
    return page(request, "index_front.html", letters=letters, apps=queries.appendices(con))


@app.get("/index/{letter}", response_class=HTMLResponse)
def index_letter(request: Request, letter: str):
    con = db()
    rows = con.execute(
        "SELECT e.slug, e.headword_html, s.n_descendants"
        " FROM index_entry e JOIN entry_stats s ON s.entry_id=e.id"
        " WHERE e.scope='az' AND e.level=1 AND e.letter=? ORDER BY e.ord",
        (letter.upper(),)).fetchall()
    if not rows:
        return missing(request, l10n.tr("The index has no section headed “{l}”.", l=letter))
    return page(request, "index_letter.html", letter=letter.upper(), rows=rows)


@app.get("/i/{slug}", response_class=HTMLResponse)
def concept(request: Request, slug: str):
    con = db()
    root = con.execute("SELECT * FROM index_entry WHERE slug=?", (slug,)).fetchone()
    if root is None:
        return missing(request, "No headword in the index has this address.")
    # And where it stands on the chart of the personalities, if it does.
    return page(request, "concept.html", root=root, chart=queries.cosmo_marks(con, [slug]).get(slug, []),
                **queries.concept(con, root["id"]))


# A headword's reading path: every paragraph it cites, read as one text, in the
# order of the book or by the index's own groups (queries.reading_path).  A
# headword citing too few paragraphs to have one goes to its concept page, and
# one whose citations all fall in one group has nothing to read by theme.
@app.get("/i/{slug}/read", response_class=HTMLResponse)
def reading_path(request: Request, slug: str):
    return _reading_path(request, slug, "book")


@app.get("/i/{slug}/read/theme", response_class=HTMLResponse)
def reading_path_theme(request: Request, slug: str):
    return _reading_path(request, slug, "theme")


def _reading_path(request: Request, slug: str, by: str):
    con = db()
    root = con.execute("SELECT * FROM index_entry WHERE slug=?", (slug,)).fetchone()
    if root is None:
        return missing(request, "No headword in the index has this address.")
    c = queries.concept(con, root["id"])
    if c["path"] is None:
        return RedirectResponse(f"/i/{slug}", status_code=307)
    if by == "theme" and c["path"]["n_chapters"] < 2:
        return RedirectResponse(f"/i/{slug}/read", status_code=307)
    return page(request, "path.html", path=c["path"], xrefs=c["xrefs"], near=c["near"],
                **queries.reading_path(con, root["id"], by))


@app.get("/appendix", response_class=HTMLResponse)
def appendix_front(request: Request):
    return page(request, "appendices.html", apps=queries.appendices(db()))


@app.get("/appendix/{letter}", response_class=HTMLResponse)
def appendix(request: Request, letter: str):
    if letter.upper() != letter and len(letter) == 1:
        return RedirectResponse(f"/appendix/{letter.upper()}", status_code=301)
    con = db()
    app_ = con.execute("SELECT * FROM appendix WHERE letter=?", (letter,)).fetchone()
    if app_ is None:
        return missing(request, "The appendices are lettered A to F.")
    if letter != "A":
        rows = queries.appendix_rows(con, letter)
        # Where each initial begins, for the jump bar: the list is in the print's
        # order, which is alphabetical without regard to case.
        initials = []
        for r in rows:
            c = r["headword"][:1].upper()
            c = c if c.isalpha() else "#"
            if not initials or initials[-1][0] != c:
                initials.append((c, r["anchor"]))
        # A row whose headword is on the chart of the personalities says so
        # (queries.cosmo_marks): Appendix B's, the types of celestial being.
        chart = queries.cosmo_marks(con, sorted({r["head_slug"] for r in rows if r["head_slug"]}))
        return page(request, "appendix.html", app=app_, apps=queries.appendices(con),
                    rows=rows, chart=chart, initials=initials if len(rows) > 150 else [])
    years, bands = queries.chronology(con)
    return page(request, "chronology.html", app=app_, apps=queries.appendices(con),
                years=years, bands=bands)


# The edition's lists, as a book's front matter names them: the 1955 readings
# (Tigran, 2026-10-12), the study notes as their papers are reviewed (Tigran,
# 2026-10-18), the works those notes cite (2026-10-19), and the illustrations
# with Phase 6.
@app.get("/lists", response_class=HTMLResponse)
def lists(request: Request):
    stats = dict(db().execute("SELECT key, value FROM stat").fetchall())
    return page(request, "lists.html", stats=stats)


# The charts (Tigran, 2026-11-22: the home page's tile "a generic container
# Charts with Cosmology of Personalities its first element", and Unit
# conversions beside it), as /lists lists the lists.
@app.get("/charts", response_class=HTMLResponse)
def charts(request: Request):
    con = db()
    stats = dict(con.execute("SELECT key, value FROM stat").fetchall())
    mtime = DB.stat().st_mtime_ns
    chart = _cosmo(mtime, l10n.BILINGUAL)
    return page(request, "charts.html", stats=stats, cosmo_meta=chart["meta"] if chart else {},
                minis=_minis(mtime, l10n.BILINGUAL))


@functools.lru_cache(maxsize=2)
def _minis(mtime_ns: int, bilingual: bool) -> dict:
    return queries.charts_minis(_cosmo(mtime_ns, bilingual), _units(mtime_ns, bilingual))


@functools.lru_cache(maxsize=2)
def _units(mtime_ns: int, bilingual: bool) -> dict | None:
    return queries.units(db())


@app.get("/units", response_class=HTMLResponse)
def units_page(request: Request):
    """Unit conversions (build/units.py, queries.units; templates/units.html):
    the units of time, distance, speed, weight and temperature the papers
    define or use, beside the familiar ones, a table to each, every row of
    which converts into all the others (static/units.js)."""
    u = _units(DB.stat().st_mtime_ns, l10n.BILINGUAL)
    if u is None:
        return missing(request, "There is no page at this address.")
    return page(request, "units.html", u=u)


# ---- Search by meaning (ubsite/meaning.py; templates/meaning.html, _meaning.html; static/meaning.js) ----

MEANING_HEAD = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex"}
# nginx's own limit for a body, which a question of 300 characters fits.
MEANING_BODY = 1024


@app.get("/meaning", response_class=HTMLResponse)
def meaning_page(request: Request):
    """Search by meaning's page: the box, and the answer under it, which the
    page's script asks for (static/meaning.js).  The same for every reader and
    every question: the question is in the address's fragment, which a browser
    does not send, so it is in no log and no count."""
    return page(request, "meaning.html", most=meaning.QUESTION)


def _meaning_json(body: dict, status: int, head: dict | None = None) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers={**MEANING_HEAD, **(head or {})})


@app.post("/meaning/find")
async def meaning_find(request: Request):
    """One question, {"q": ...}, answered with the passages that answer it,
    as HTML for the page to set in (templates/_meaning.html); a refusal as
    JSON, {"error": a word the page has a sentence for}.

    Nothing of the question is kept: a POST is not counted (visits.Counter
    takes GETs alone), uvicorn writes no access log, nginx logs a POST's
    address without its body, and nothing here writes it, in an error either,
    of which only the kind is said."""
    if int(request.headers.get("content-length") or 0) > MEANING_BODY:
        return _meaning_json({"error": "long"}, 413)
    raw = await request.body()
    if len(raw) > MEANING_BODY:
        return _meaning_json({"error": "long"}, 413)
    try:
        got = json.loads(raw)
    except (ValueError, RecursionError):
        got = None
    if not isinstance(got, dict):
        return _meaning_json({"error": "json"}, 400)
    try:
        q = meaning.question(got.get("q"))
        return HTMLResponse(await run_in_threadpool(_meaning_answer, q), headers=MEANING_HEAD)
    except meaning.Refused as e:
        return _meaning_json({"error": e.why}, e.status, {"Retry-After": "2"} if e.why == "busy" else None)
    except (meaning.Mismatch, sqlite3.Error) as e:
        print(f"Search by meaning: {type(e).__name__}", file=sys.stderr, flush=True)
        return _meaning_json({"error": "none"}, 503)


def _meaning_answer(q: str) -> str:
    """The answer to one question, drawn: meaning.search()'s ids as the rows
    templates/_meaning.html sets, each passage as the text itself is set
    (templates/_text.html grid), with the index entries that brought it
    beside it, its translations' folds under it, and its paragraphs' 1955
    readings and study notes for their cards."""
    con = db()
    res = meaning.search(q, con)
    marks = lambda xs: ",".join("?" * len(xs))
    ids = [pid for run in res["runs"] for pid in run]
    paras = {r["id"]: r for r in con.execute(
        "SELECT p.*, u.page AS page_1955 FROM paragraph p LEFT JOIN uf_paragraph u ON u.paragraph_id = p.id"
        f" WHERE p.id IN ({marks(ids)})", ids)}
    secs = {r["id"]: r for r in con.execute(
        "SELECT s.*, k.title AS paper_title, k.author AS paper_author FROM section s JOIN paper k ON k.id = s.paper_id"
        f" WHERE s.id IN (SELECT section_id FROM paragraph WHERE id IN ({marks(ids)}))", ids)}
    passages = []
    for run in res["runs"]:
        ps = [paras[i] for i in run]
        s = secs[ps[0]["section_id"]]
        tr_has, trv = _tr_marks(db_version(), l10n.BILINGUAL, s["paper_n"], s["n"])
        rows: list[dict] = []
        for x in ps:                                   # a block of verse set as one, as queries.section() sets it
            if x["src"] == "vs":
                rows.append({"p": x})
            elif x["verse_start"] or not rows or "lines" not in rows[-1]:
                rows.append({"lines": [x]})
            else:
                rows[-1]["lines"].append(x)
        citers, nciters = {}, {}
        for pid in run:
            eids = res["via"].get(pid)
            if eids:
                cs = con.execute(
                    "SELECT c.paragraph_id, " + queries.CHIP_COLS + " FROM para_citers c"
                    " JOIN index_entry e ON e.id = c.entry_id JOIN index_entry r ON r.id = e.root_id"
                    + queries.CHIP_JOIN + f" WHERE c.paragraph_id = ? AND c.precision = 'para'"
                    f" AND e.id IN ({marks(eids)}) ORDER BY" + queries.CHIP_ORDER, (pid, *eids)).fetchall()
                if cs:
                    nciters[pid] = len(cs)
                    citers[pid] = queries.groups(con, queries.windows(con, cs))
        passages.append({
            "ref": ps[0]["ref"] + (f"-{ps[-1]['para_n']}" if len(ps) > 1 else ""),
            "sec": f"{s['paper_n']}:{s['n']}", "paper_n": s["paper_n"], "paper_title": s["paper_title"],
            "paper_author": s["paper_author"] or "",
            "section_n": s["n"], "section_title": s["title_html"], "combined": s["combined_with"],
            "rows": rows, "citers": citers, "nciters": nciters, "tr_has": tr_has, "trv": trv,
            "why": [w for w in ("meaning", "words", "index") if any(w in res["why"][pid] for pid in run)]})
    by_note: dict[int, list] = {}
    for n in queries.notes(con, f"p.id IN ({marks(ids)})", tuple(ids)) if ids else ():
        by_note.setdefault(n["paragraph_id"], []).append(n)
    by_study: dict[int, list] = {}
    for n in queries.study(con, f"p.id IN ({marks(ids)})", tuple(ids)) if ids else ():
        by_study.setdefault(n["paragraph_id"], []).append(n)
    chips = {r["eid"]: r for r in con.execute(
        "SELECT " + queries.CHIP_COLS + " FROM index_entry e JOIN index_entry r ON r.id = e.root_id"
        + queries.CHIP_JOIN + f" WHERE e.id IN ({marks(res['entries'])})", res["entries"])}
    found = {n["key"]: n for n in queries.study(con, f"s.key IN ({marks(res['notes'])})", tuple(res["notes"]))} \
        if res["notes"] else {}
    stnotes = [_study_hit(found[k], Markup(escape(_opening(_plain(found[k]["html"])))))
               for k in res["notes"] if k in found]
    kjv = []
    for abbr, chapter, a, z in res["kjv"] if bible.there() else ():
        b = bible.book(abbr)
        with bible.db() as bcon:
            text = " ".join(t for (t,) in bcon.execute(
                "SELECT v.text FROM bible_verse v WHERE v.version = 'kjv' AND v.book = ? AND v.chapter = ?"
                " AND v.kind = 'verse' AND v.verse BETWEEN ? AND ? ORDER BY v.id", (b["id"], int(chapter), a, z)))
        kjv.append({"href": bible.href(b, int(chapter), a, z), "text": text,
                    "ref": book_name(b, int(chapter)) + (f":{a}" + (f"-{z}" if z != a else ""))})
    ordered = [paras[i] for i in ids]
    out = T.env.get_template("_meaning.html").render(
        passages=passages, entries=[chips[e] for e in res["entries"] if e in chips], stnotes=stnotes, kjv=kjv,
        paras=ordered, notes=by_note, study=by_study, refw=refw(ordered), lang=res["lang"])
    # The words to mark for the question, the forms of its words that the
    # answer holds (meaning.marks): in what it draws, read once with a tag as
    # nothing and once as a space, so that a word across an inline element
    # and two words in two blocks with no space between are both read; and in
    # the translations of its paragraphs, which the page draws over them.
    # On the answer's root, for static/meaning.js to paint.
    trs = [t for (t,) in con.execute(
        f"SELECT text FROM tr_paragraph WHERE paragraph_id IN ({marks(ids)})", ids)] if ids else []
    qw = meaning.marks(q, [html.unescape(RE_TAG.sub("", out)), html.unescape(RE_TAG.sub(" ", out)), *trs])
    root = '<div class="mnanswer"'
    assert out.lstrip().startswith(root), out[:80]
    return out.replace(root, f'{root} data-qw="{escape(json.dumps(qw, ensure_ascii=False))}"', 1)


@functools.lru_cache(maxsize=2048)
def _tr_marks(mtime_ns: int, bilingual: bool, paper: int, sec: int) -> tuple[dict, str]:
    """What a passage's folds need of its section's translations: which have
    each paragraph, and the version their fragment is asked under.  Kept for
    every section, being small, where translated() keeps the fragments
    themselves for a few: an answer names twenty sections from anywhere in
    the book, and making a fragment only to hash it is 10 ms of each."""
    tr = translated(paper, sec)
    return tr["has"], tr["v"]


def _plain(markup: str) -> str:
    """A note's HTML as its words."""
    return html.unescape(RE_TAG.sub("", markup))


def _opening(words: str, most: int = 240) -> str:
    """A note's first words, to a word's end, with an ellipsis where cut."""
    if len(words) <= most:
        return words
    return words[:most].rsplit(" ", 1)[0].rstrip(",;:—– ") + "…"


@app.get("/lists/1955", response_class=HTMLResponse)
def list_1955(request: Request):
    """Every 1955 reading in one list, by paper, in the order of the book.

    The reading as the press gives it (footnote.html, which keeps its italics),
    today's words around the ring, and the committee's verdict.  The ring opens
    the card in place, as in the text; the reference opens the paragraph.
    """
    groups: list[dict] = []
    for n in queries.notes(db()):
        if not groups or groups[-1]["n"] != n["paper_n"]:
            groups.append({"n": n["paper_n"], "title": n["paper_title"], "rows": []})
        groups[-1]["rows"].append(_old_hit(n, Markup(n["html"]), dec=n["verdict"]))
    return page(request, "list_1955.html", groups=groups,
                n=sum(len(g["rows"]) for g in groups))


@app.get("/lists/notes", response_class=HTMLResponse)
def list_notes(request: Request):
    """Every study note on the site in one list, by paper, in the order of the
    book (Tigran, 2026-10-18): the words it stands after, and the note itself,
    as its card shows it.  The reference opens its paragraph, with the card.
    Only the papers whose notes are reviewed (build/study.py)."""
    groups: list[dict] = []
    for n in queries.study(db()):
        if not groups or groups[-1]["n"] != n["paper_n"]:
            groups.append({"n": n["paper_n"], "title": n["paper_title"], "rows": []})
        lead, word, _, _ = _around(n["para_text"], n["anchor"], before=10)
        groups[-1]["rows"].append({**n, "before": lead + word})
    return page(request, "list_notes.html", groups=groups,
                n=sum(len(g["rows"]) for g in groups))


@app.get("/lists/bibliography", response_class=HTMLResponse)
def list_bibliography(request: Request):
    """Every work the study notes on the site cite, once, by its author's
    surname, with the notes that cite it (Tigran, 2026-10-19): so that, as the
    papers' notes are reviewed, the human sources the book draws on can be
    seen in one list.  A note's reference opens its paragraph, with the card."""
    return page(request, "list_bibliography.html", works=queries.bibliography(db()))


# The changelog, ChangeLog.md as build/changelog.py put it in the database
# (Tigran, 2026-10-18): the file as written, every block in its order, each
# entry in a version with the day it was written, and what is for developers
# folded where it stands.  What's new lists the same entries for readers, those
# after a reader's copy.  The footer links it from every page.
def us_date(iso: str) -> str:
    """"October 18, 2026": the site writes a date in words in the American
    order (Tigran, 2026-10-18), as offline.js and sw.js do."""
    d = datetime.date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _blocks(rows) -> list[dict]:
    """[{kind: h1 h2 h3 p ul dev, ...}] in the file's order: a run of entries is
    one list, and what stands under For developers one folded block."""
    out: list[dict] = []
    into = out
    for r in rows:
        k, h = r["kind"], Markup(r["html"])
        if k in ("h1", "h2", "h3"):
            into = out
            if k == "h3" and r["part"] == "developers":
                out.append({"kind": "dev", "summary": h, "blocks": []})
                into = out[-1]["blocks"]
                continue
            out.append({"kind": k, "html": h})
        elif k == "para":
            into.append({"kind": "p", "html": h})
        else:
            if not into or into[-1]["kind"] != "ul":
                into.append({"kind": "ul", "items": []})
            into[-1]["items"].append({"html": h, "day": r["version"] and us_date(r["written"])})
    return out


def _releases(blocks: list[dict]) -> list[dict]:
    """The blocks with each release (a ##) gathered: its heading, what stands
    under it before any ### (`lead`), and each ### with its blocks as a part,
    For developers among them, marked `dev`.  The page shows a release's parts
    as tabs (templates/changelog.html, ub.js; Tigran, 2026-11-06, For
    developers a tab too the same day).  What stands before the first ## is
    left as it is."""
    out: list[dict] = []
    rel = part = None
    for b in blocks:
        if b["kind"] == "h2":
            rel = {"kind": "release", "html": b["html"], "lead": [], "parts": []}
            part = None
            out.append(rel)
        elif rel is None:
            out.append(b)
        elif b["kind"] == "h3":
            part = {"html": b["html"], "blocks": [], "dev": False}
            rel["parts"].append(part)
        elif b["kind"] == "dev":
            part = {"html": b["summary"], "blocks": b["blocks"], "dev": True}
            rel["parts"].append(part)
        elif part is None:
            rel["lead"].append(b)
        else:
            part["blocks"].append(b)
    return out


@app.get("/changelog", response_class=HTMLResponse)
def changelog(request: Request):
    rows = db().execute("SELECT * FROM changelog ORDER BY line").fetchall()
    return page(request, "changelog.html", blocks=_releases(_blocks(rows)))


# Help's examples are drawn from one section: 11:7, the one early section
# with a box of what the whole section cites, 1955 readings and study notes
# together; and from its paragraph with a ring and a note on one line.
HELP_EXAMPLE = (11, 7)
HELP_NOTES_PARA = "11:7.3"


@app.get("/help", response_class=HTMLResponse)
def help_page(request: Request):
    """Help (templates/help.html; Tigran, 2026-11-06): what each part of the
    page does, in chapters, each illustrated with the site's own markup on
    the text of HELP_EXAMPLE, never a screenshot: the shortest paragraph
    with entries beside it, the box of what the whole section cites, the
    paragraph with a 1955 ring and a study note, the transport bar.  A page,
    so that it has an address, works with JavaScript off and is in the
    offline copy once (offline/pages.py misc); the tour (static/help.js)
    starts from its buttons."""
    con = db()
    paper, sec = HELP_EXAMPLE
    p = con.execute("SELECT * FROM paper WHERE n=?", (paper,)).fetchone()
    s = con.execute("SELECT * FROM section WHERE paper_n=? AND n=?", (paper, sec)).fetchone()
    d = section_text(con, p, s)
    rows = [r for r in d["rows"] if "p" in r]
    cited = [r for r in rows if d["citers"].get(r["p"]["id"])]
    eg_index = min(cited, key=lambda r: len(r["p"]["text"]))
    eg_text = min(rows, key=lambda r: len(r["p"]["text"]))
    eg_notes = next(r for r in rows if r["p"]["ref"] == HELP_NOTES_PARA)
    return page(request, "help.html", paper=p, eg=d, eg_text=eg_text, eg_index=eg_index, eg_notes=eg_notes,
                go=transport(con, paper, sec), nquiz=queries.quiz_count(con, paper),
                playtimes=play_times(section_audio(con, s["id"])))


@app.get("/privacy", response_class=HTMLResponse)
def privacy_page(request: Request):
    """What the site keeps about a reader and what it does not
    (templates/privacy.html; Tigran, 2026-11-18, with accounts).  A page, in
    both languages, linked from the footer and kept in the offline copy
    (offline/pages.py misc)."""
    return page(request, "privacy.html", contact=CONTACT)


@app.get("/terms", response_class=HTMLResponse)
def terms_page(request: Request):
    """The site's terms (templates/terms.html), beside /privacy and made as it is."""
    return page(request, "terms.html", contact=CONTACT)


# The passage /api shows a reply for: across a section's end, so that the reply
# has two sections in it.
PASSAGE = "101:4.7-5.2"


@app.get("/api", response_class=HTMLResponse)
def api_docs(request: Request):
    """How another site keeps its copy of the text in step with ours (ubsite/api.py)."""
    meta = api.about_meta()
    con = db()
    # The red letter, an italic and a list mark; a paragraph and a section the
    # Foundation numbers otherwise; a 1955 reading.
    example = {}
    for kind, key in (("paragraph", "147:4.4"), ("paragraph", "144:5.11"), ("section", "139:9"),
                      ("paragraph", "112:1.7")):
        row = con.execute("SELECT body FROM text_unit WHERE kind=? AND key=?",
                          (kind, key)).fetchone()
        if row:
            example[key] = json.dumps(json.loads(row[0]), ensure_ascii=False, indent=1)
    base = str(request.base_url)
    since, reply = api.example(base)
    return page(request, "api.html", base=base, meta=meta, example=example,
                api_licence=api.licence(base), reply=reply, reply_since=since,
                passage=api.example_selection(base, PASSAGE), passage_refs=PASSAGE)


@app.get("/rail/{paper:int}", include_in_schema=False)
def rail_sections(request: Request, paper: int, v: str = ""):
    """One paper's sections, for the left rail when a reader opens that paper.

    A section page carries the tree only down to the papers, and its own
    paper's sections: all 1,626 inline would add 111 KB to a page of about 20.
    Asked for under the rail's version (book()["v"]), the answer is kept for good.
    """
    secs = book()["sections"].get(paper)
    if secs is None:
        return Response("No such paper.\n", status_code=404, media_type="text/plain")
    cache = "public, max-age=31536000, immutable" if v == book()["v"] else "no-cache"
    return T.TemplateResponse(request, "rail_sections.html",
                              {"paper_n": paper, "secs": secs},
                              headers={"Cache-Control": cache})


@functools.lru_cache(maxsize=16)
def _toc(mtime_ns: int, bilingual: bool, key: str) -> dict | None:
    try:
        con = db()
        row = con.execute("SELECT lang FROM translation WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        rows = con.execute("SELECT kind, n, section_n, html, caps FROM tr_toc WHERE translation = ?"
                           " ORDER BY kind, n, section_n", (key,)).fetchall()
    except sqlite3.Error:
        return None                                # a database from before tr_toc
    lang = row["lang"]
    words = {}
    for w, k in TOC_WORDS.items():
        by = l10n.tr(k, r="{r}", a="{a}", b="{b}").by
        words[w] = str(by.get(lang, by["en"]))
    out = {"lang": lang, "words": words, "parts": {}, "papers": {}, "sections": {},
           "caps": {"parts": [], "papers": [], "sections": []}}
    for r in rows:
        k = str(r["n"]) if r["section_n"] is None else f"{r['n']}:{r['section_n']}"
        out[r["kind"] + "s"][k] = r["html"]
        if r["caps"]:
            out["caps"][r["kind"] + "s"].append(k)
    body = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    return {"body": body, "v": hashlib.sha256(body.encode()).hexdigest()[:12]}


def toc_of(key: str) -> dict | None:
    """A translation's own contents as the left rail shows them when a reader
    chooses it (ub.js tocApply), JSON: its parts', papers' and sections' titles
    by our numbers, those written in capitals (`caps`, set in small capitals),
    and the rail's own words in its language, 0. Введение, Часть I., 9 и 10.;
    with its version, a hash of it.  None for a key no translation has."""
    return _toc(db_version(), l10n.BILINGUAL, key)


@app.get("/rail/{key}", include_in_schema=False)
def rail_toc(key: str, v: str = ""):
    """A translation's contents, for the left rail when a reader chooses it on
    the rail's line (Tigran, 2026-10-27): asked for under its version
    (translations_json's `toc`), the answer is kept for good, as /rail/N's is."""
    got = toc_of(key)
    if got is None:
        return Response("No such translation.\n", status_code=404, media_type="text/plain")
    cache = "public, max-age=31536000, immutable" if v == got["v"] else "no-cache"
    return Response(got["body"], media_type="application/json", headers={"Cache-Control": cache})


@functools.lru_cache(maxsize=2)
def _cosmo(mtime_ns: int, bilingual: bool) -> dict | None:
    return queries.cosmo(db())


@app.get("/cosmology", response_class=HTMLResponse)
def cosmology_page(request: Request):
    """The chart of the personalities (build/cosmo.py, queries.cosmo;
    templates/cosmology.html): Alexander Alyuev's "Cosmology of Personalities
    in the Urantia Book", from the snapshot of his repository, drawn by the
    site (Tigran, 2026-11-13).  One page, the same for every reader: the
    chart, its legend and an entry to every unit and personality, which
    static/cosmo.js shows one at a time.  Made once for a database, since it
    is some two hundred rows read and joined."""
    chart = _cosmo(DB.stat().st_mtime_ns, l10n.BILINGUAL)
    if chart is None:
        return missing(request, "There is no page at this address.")
    return page(request, "cosmology.html", c=chart)


def bible_cited(book: str | None = None) -> dict:
    """What the study notes cite of the Bible, the KJV's verses (ub.db
    bible_cite, build/bibleref.py store), read from the Bible's side (Tigran,
    2026-11-21: "see if Urantia Book is quoting a given Bible verse, i.e. by
    browsing from the Bible side"): with no book, {book: verses cited} and the
    totals; with one, {chapter: {verse: [paragraph refs]}}, a chapter cited
    whole under verse 0, each list in the book's order."""
    con = db()
    if book is None:
        per = {b: n for b, n in con.execute(
            "SELECT book, COUNT(DISTINCT chapter || ':' || coalesce(verse, 0)) FROM bible_cite GROUP BY book")}
        papers = con.execute("SELECT COUNT(DISTINCT p.paper_n) FROM bible_cite k"
                             " JOIN paragraph p ON p.id = k.paragraph_id").fetchone()[0]
        return {"books": per, "verses": sum(per.values()), "papers": papers}
    out: dict[int, dict[int, list[str]]] = {}
    for ref, c, v, w in con.execute(
            "SELECT p.ref, k.chapter, k.verse, k.verse_end FROM bible_cite k JOIN paragraph p ON p.id = k.paragraph_id"
            " WHERE k.book = ? ORDER BY p.ord, k.footnote_id", (book,)):
        for n in (range(v, w + 1) if v else (0,)):
            refs = out.setdefault(c, {}).setdefault(n, [])
            if ref not in refs:
                refs.append(ref)
    return out


@app.get("/bible", response_class=HTMLResponse)
def bible_contents(request: Request):
    """The Bible (build/bible.py, ubsite/bible.py): its 77 books, the Old
    Testament's, the Synodal's eleven non-canonical between the testaments, and
    the New's, each to its page (Tigran, 2026-11-21), a book a study note cites
    marked."""
    if not bible.there():
        return missing(request, "There is no page at this address.")
    return page(request, "bible.html", books=bible.books(), cited=bible_cited())


def _bible_book(request: Request, name: str, rest: str = ""):
    """The book an address names, or the answer to give instead: a book
    written in another case or by a name (/bible/gen, /bible/Genesis,
    /bible/Бытие) sent on to its address, which is the copies' abbreviation for
    ever; none, a page that says so."""
    if not bible.there():
        return None, missing(request, "There is no page at this address.")
    b = bible.book(name)
    if b is not None:
        return b, None
    b = bible.book_loosely(name)
    if b is not None:
        return None, RedirectResponse(bible.href(b) + rest, status_code=301)
    return None, missing(request, l10n.tr("The Bible has no book {b}.", b=name))


@app.get("/bible/{name}", response_class=HTMLResponse)
def bible_book(request: Request, name: str):
    """A book of the Bible: its title, as each version prints it, and its chapters."""
    b, other = _bible_book(request, name)
    if other:
        return other
    cited, sn = bible_cited(b["abbr"]), bible.numbers(b)
    # A chapter as the Synodal numbers it is cited where a verse in its rows
    # is, or a chapter of the KJV's it has a verse of is cited whole.
    scited = {s for s, vs in sn["verses"].items()
              if any(v in cited.get(c, {}) or 0 in cited.get(c, {}) for c, v in vs)} if sn else set()
    return page(request, "bible_book.html", b=b, cited=cited, sn=sn, scited=scited)


@functools.lru_cache(maxsize=512)
def _bible_tr(mtime_ns: int, abbr: str, c: int) -> dict:
    b = bible.book(abbr)
    ch = bible.chapter(b, c)
    html = T.env.get_template("bible_tr.html").render(b=b, c=c, ch=ch, head=bible.synodal_head(b, ch["rows"]))
    # Its version a hash of what it sends: a build that changes nothing moves
    # nothing (trap 29).  None where it has nothing: a chapter of one version.
    has = any(r["base"] == "kjv" and r["rsb"] for r in ch["rows"])
    return {"html": html, "v": hashlib.sha256(html.encode()).hexdigest()[:12] if has else ""}


def bible_tr(b: dict, c: int) -> dict:
    """The other version's lines of a chapter, for rows whose base line is the
    KJV's: the page reads its version, /bible/tr/ its fragment."""
    return _bible_tr(bible.DB.stat().st_mtime_ns, b["abbr"], c)


@app.get("/bible/tr/{name}/{c}", include_in_schema=False)
def bible_tr_of(name: str, c: str, v: str = ""):
    """A chapter's Synodal lines, for the rows whose base line is the KJV's,
    which ub.js draws first, in columns or in folds (bibFetch): sent whether
    or not a reader shows them, so that no setting reaches the server, and
    kept for good under its version, as /tr/'s is."""
    b = bible.book(name) if bible.there() else None
    got = bible_tr(b, int(c)) if b and c.isdigit() and 1 <= int(c) <= b["chapters"] else None
    if not got or not got["v"]:
        return Response("No other version has this chapter.\n", status_code=404, media_type="text/plain")
    cache = "public, max-age=31536000, immutable" if v == got["v"] else "no-cache"
    return HTMLResponse(got["html"], headers={"Cache-Control": cache})


@app.get("/bible/rsb/{name}/{at}", include_in_schema=False)
def bible_synodal(request: Request, name: str, at: str):
    """A verse named as the Synodal numbers it, /bible/rsb/Psa/22:1, sent on
    to its row, the KJV's Psalm 23:1, its fold open at the Synodal; a chapter,
    /bible/rsb/Psa/22, to the page its first verse stands on.  What a Russian
    address typed in the search box and a Synodal search hit link to; the
    offline copy answers it from the Synodal's download (offline-core.js)."""
    b = bible.book(name) if bible.there() else None
    m = bible.RE_AT.fullmatch(at)
    if not (b and m and b["rsb"]) or m[3]:
        return missing(request, "There is no page at this address.")
    if m[2] is None:                                   # a chapter, /bible/rsb/Psa/22: its first row's page
        row = bible.synodal_row(b, int(m[1]), None)
        to = row and bible.href(b, row[0])
    else:
        to = bible.synodal(b, int(m[1]), int(m[2]))
    if not to:
        return missing(request, "There is no page at this address.")
    return RedirectResponse(to, status_code=301)


@app.get("/bible/{name}/{at}", response_class=HTMLResponse)
def bible_chapter(request: Request, name: str, at: str):
    """A chapter of the Bible, /bible/Mat/5; and /bible/Mat/5:48,
    /bible/Psa/104:1-2, the same chapter with those verses tinted and arrived
    at, as a paragraph's address does in the book.  Its numbers the KJV's; in a
    book or a chapter only the Synodal has, its own.  The verses named must be
    the chapter's and a range must run forwards, or the page says so."""
    b, other = _bible_book(request, name, "/" + at)
    if other:
        return other
    m = bible.RE_AT.fullmatch(at)
    if not m:
        return missing(request, "There is no page at this address.")
    c = int(m[1])
    v = int(m[2]) if m[2] else None
    w = int(m[3]) if m[3] else v
    go = Markup('<a href="{0}">{1}</a>').format
    if not 1 <= c <= b["chapters"]:
        return missing(request, l10n.tr("{book} has no chapter {c}: its chapters run from {a} to {b}.",
                                        book=b["ref_name"], c=c, a=go(bible.href(b, 1), 1),
                                        b=go(bible.href(b, b["chapters"]), b["chapters"])))
    ch = bible.chapter(b, c)
    # The verses an address may name: the KJV's in its chapters, the Synodal's
    # own in a chapter only it has.
    nums = sorted({v["verse"] for r in ch["rows"] for v in r["kjv" if ch["kjv"] else "rsb"]
                   if v["kind"] == "verse" and not v["alt"] and v["verse"]})
    n = max(nums) if nums else 0
    if v is not None:
        for k in (v, w):
            if k not in nums:
                return missing(request, l10n.tr("{ch} has no verse {v}: its verses run from {a} to {b}.",
                                                ch=bible.name(b, c), v=k, a=go(bible.href(b, c, 1), 1),
                                                b=go(bible.href(b, c, n), n)))
        if w < v:
            return missing(request, l10n.tr("A range runs forwards, in the order of the book: {a}, not {b}.",
                                            a=go(bible.href(b, c, w, v), f"{c}:{w}-{v}"), b=f"{c}:{v}-{w}"))
    # The transport bar, as a section's (templates/_transport.html): ⏪ the
    # book before, at its first chapter, ⏮ the chapter before, ⏭ the next, ⏩
    # the next book; greyed at the Bible's ends.
    at_ = lambda h, label: {"href": h, "label": label}
    pv, nx = ch["prev"], ch["next"]
    go_ = {"fb": ch["fb"] and at_(bible.href(ch["fb"], 1), l10n.tr("Previous book: {b}", b=book_name(ch["fb"]))),
           "prev": pv and at_(bible.href(pv[0], pv[1]),
                              l10n.tr("Previous chapter: {c}", c=book_name(pv[0], pv[1]))),
           "next": nx and at_(bible.href(nx[0], nx[1]),
                              l10n.tr("Next chapter: {c}", c=book_name(nx[0], nx[1]))),
           "ff": ch["ff"] and at_(bible.href(ch["ff"], 1), l10n.tr("Next book: {b}", b=book_name(ch["ff"])))}
    tr = bible_tr(b, c)
    return page(request, "bible_chapter.html", b=b, c=c, ch=ch, focus=v, last=w, go=go_, books=bible.books(),
                here=book_name(b, c), first=c == 1, final=c == b["chapters"], trv=tr["v"],
                rhead=bible.synodal_head(b, ch["rows"]), cited=bible_cited(b["abbr"]).get(c, {}), sn=bible.numbers(b))


@app.get("/quiz", response_class=HTMLResponse)
def quiz_page(request: Request):
    """The British Study Edition's quiz (build/quiz.py), its own page: ten
    questions at random, from the whole book or one part, and every paper that
    has questions, with how many this reader has had right (quiz.js, from what
    the browser keeps).  All 819 questions are in the page, so that ten can be
    drawn from them offline too (Tigran, 2026-10-28)."""
    con = db()
    papers = queries.quiz_papers(con)
    if not papers:
        return missing(request, "There is no page at this address.")
    parts = con.execute("SELECT n, title FROM part ORDER BY n").fetchall()
    data = {"papers": [{"n": x["n"], "part": x["part"] or 0, "count": x["count"]} for x in papers],
            "q": queries.quiz(con)}
    return page(request, "quiz.html", papers=papers, parts=parts, roman=ROMAN, data=data,
                total=sum(x["count"] for x in papers))


# ---- the quiz's board (ubsite/board.py) -----------------------------------------
# One board at both of the site's addresses, a line the account's (Tigran,
# 2026-12-02): the page, filled by quiz.js from this site's JSON; the lines and
# their pictures, for anyone and with no cookie; and what a reader signed in
# asks of their own line, by their session, as the routes under /account are
# asked (further down: _acct_who, _acct_post).  Every address under
# /quiz/board/ is the server's alone: the worker and the offline copy leave it
# to the network (sw.js, offline-core.js) and the visit counter does not count
# it (visits.py).  No other origin's page is answered: no Access-Control header
# is sent and no OPTIONS answered.  Not for search engines: the names are
# readers'.  Until that day a line was a browser's, by a token it sent, under
# a name its reader typed, each site keeping its own board.

@app.get("/quiz/board", response_class=HTMLResponse)
def quiz_board_page(request: Request):
    resp = page(request, "quiz_board.html")
    resp.headers["X-Robots-Tag"] = "noindex"
    return resp


BOARD_HEAD = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex"}
RE_PIC = re.compile(r"[0-9a-f]{20}")


def _board_json(body: dict, status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers=BOARD_HEAD)


@app.get("/quiz/board/lines")
def quiz_board_lines(request: Request):
    try:
        return _board_json(board.board().lines())
    except sqlite3.Error:                        # the accounts' file held by a writer for longer than this waits
        return _board_json({"error": "server"}, 503)


@app.get("/quiz/board/key")
def quiz_board_key(request: Request):
    """The right answers of every question the quiz asks, [[id, layout, the
    right answers as bits, paper], ...]: what each quiz page already carries
    for its own questions (queries.quiz), here for all of them and nothing
    else, so that a browser can count its reader's own results as the board
    would (quiz.js tally()) and show them before they are put on it, with no
    answer sent anywhere to be counted.  It names no reader, and is the same
    for everyone."""
    rows = db().execute("SELECT id, v, mask, paper_n FROM quiz_question WHERE state <> 'drop' ORDER BY id").fetchall()
    return _board_json({"q": [list(r) for r in rows]})


@app.get("/quiz/board/photo/{key}")
def quiz_board_photo(key: str):
    """The picture of a line on the board, from the site's own copy of it
    (account.py fetch_photo): no page loads one from Google.  Its address
    changes when the picture does, so a browser keeps it for good; and it is
    one of four kinds of picture and read as nothing else."""
    try:
        got = board.board().photo(key) if RE_PIC.fullmatch(key) else None
    except sqlite3.Error:
        return Response(status_code=503, headers=BOARD_HEAD)
    if got is None:
        return Response(status_code=404, headers=BOARD_HEAD)
    return Response(got[0], media_type=got[1], headers={
        "Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff",
        "X-Robots-Tag": "noindex"})


@app.get("/quiz/board/me")
def quiz_board_me(request: Request):
    """The reader's own line: whether it is on the board, and where.  Signed
    out is said before anything else is done; then, on the host that asks the
    site's other host, that one is asked first, so that a line put on at the
    other address a moment ago is known here, and never waited for where a
    turn of the exchange is already at work."""
    conf = account.config()
    try:
        me = _acct_who(request, conf) if conf is not None else None
    except sqlite3.Error:
        return _board_json({"error": "server"}, 503)
    if me is None:
        return _board_json({"error": "signed out"}, 401)
    if _peer_asks():
        peer.turn(wait=0, timeout=3.0, fresh=3000)
    try:
        return _board_json(board.board().me(me["id"]))
    except account.Refused as e:
        return _board_json({"error": e.why}, e.status)
    except sqlite3.Error:
        return _board_json({"error": "server"}, 503)


async def _board_post(request: Request, act) -> Response:
    """What a reader signed in asks of their own line: JSON from this site's
    own origin, by the session's cookie (_acct_post), and then told to the
    site's other host.  A page from before 2026-12-02 sends a token and no
    cookie, and is answered 401: it says the board could not be reached, until
    its copy of the site is the new one."""
    conf = account.config()
    try:
        if conf is None:
            raise account.Refused(401, "signed out")
        got = await _acct_post(request, conf, board.MAX_BODY)
        me = await run_in_threadpool(_acct_who, request, conf)
        if me is None:
            raise account.Refused(401, "signed out")
        # In a thread, as a plain route runs: SQLite waits up to 5 s for its
        # lock, and the whole board is read after.
        out = await run_in_threadpool(act, me["id"], got)
    except account.Refused as e:
        return _board_json({"error": e.why}, e.status)
    except sqlite3.Error:
        return _board_json({"error": "server"}, 503)
    return _peer_after(_board_json(out))


@app.post("/quiz/board/join")
async def quiz_board_join(request: Request):
    return await _board_post(request, lambda user, d: board.board().join(user, d.get("a", [])))


@app.post("/quiz/board/answers")
async def quiz_board_answers(request: Request):
    return await _board_post(request, lambda user, d: board.board().add(user, d.get("a", [])))


@app.post("/quiz/board/leave")
async def quiz_board_leave(request: Request):
    return await _board_post(request, lambda user, d: board.board().leave(user))


# ---- accounts (ubsite/account.py) ------------------------------------------------
# Signing in with Google (Tigran, 2026-11-18), an account the same at both of
# the site's addresses since the two hosts exchange (peer.py).  Every address
# under /account is the server's alone: never in the offline copy, which the
# worker leaves to the network (sw.js), never counted (visits.py), never kept
# by a browser or a proxy, and none says where its reader came from or goes.
# With no account.toml (account.py CONF) the site has no accounts, and all of them are 404.

ACCT_HEAD = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer"}
ACCT_BODY = 1024              # nginx's own limit for the site (deploy/ubsite.nginx)
SYNC_BODY = 1024 * 1024       # and for /account/sync, which has a location of its own there


def _acct() -> account.Config:
    conf = account.config()
    if conf is None:
        raise HTTPException(404)
    return conf


def _acct_page(request: Request, template: str, status_code: int = 200, **ctx) -> Response:
    resp = page(request, template, status_code=status_code, **ctx)
    resp.headers.update(ACCT_HEAD)
    return resp


def _acct_json(body: dict, status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers=ACCT_HEAD)


def _acct_go(to: str) -> RedirectResponse:
    return RedirectResponse(to, 303, headers=ACCT_HEAD)


def _peer_asks() -> bool:
    """Whether this host is the one that asks the site's other host (peer.py)."""
    try:
        conf = account.peer_conf()
    except ValueError:
        return False
    return bool(conf and conf["ask"])


def _peer_first() -> None:
    """On the host that asks, before a reader's exchange that brings nothing
    or a sign-in: the other host asked first, so that what it has is in the
    answer (peer.turn()).  Three seconds at most, and nothing where it fails."""
    if _peer_asks():
        peer.turn(wait=1.0, timeout=3.0, fresh=3000)


def _peer_after(resp: Response) -> Response:
    """And after anything a reader wrote here: told to the other host once
    the answer has gone, so that it is there too when the reader asks there."""
    if _peer_asks():
        resp.background = BackgroundTask(peer.turn, wait=10.0, timeout=10.0, told=True)
    return resp


def _acct_cookie(resp: Response, conf: account.Config, name: str, value: str | None, max_age: int = 0) -> None:
    """A cookie of the server's own, which no script reads, set or (None) cleared."""
    if value is None:
        resp.delete_cookie(conf.cookie(name), path="/", secure=conf.secure, httponly=True, samesite="lax")
    else:
        resp.set_cookie(conf.cookie(name), value, max_age=max_age, path="/", secure=conf.secure,
                        httponly=True, samesite="lax")


def _acct_in(resp: Response, conf: account.Config, session: str | None) -> None:
    """Signed in, or (None) out: the session's cookie, and beside it one a
    script may read that says only that there is a session.  Safari clears
    everything a script keeps after seven days unvisited and leaves the
    server's cookies (CLAUDE.md, trap 23): a page that finds this one and
    nothing in its own storage asks /account/me, and its reader has
    everything back."""
    _acct_cookie(resp, conf, "ub_sid", session, account.SESSION_S)
    if session is None:
        resp.delete_cookie("ub_in", path="/", secure=conf.secure, samesite="lax")
    else:
        resp.set_cookie("ub_in", "1", max_age=account.SESSION_S, path="/", secure=conf.secure, samesite="lax")


def _acct_who(request: Request, conf: account.Config, renew: bool = False) -> dict | None:
    return account.accounts().who(request.cookies.get(conf.cookie("ub_sid"), ""), renew)


async def _acct_post(request: Request, conf: account.Config, most: int = ACCT_BODY) -> dict:
    """What a page of this site sent: JSON, from this site's own origin.  With
    the session's cookie SameSite Lax, which no other site's request carries,
    that is the defence against a request forged from elsewhere.  The board's
    POSTs are asked the same way (_board_post)."""
    if (request.headers.get("origin") != conf.origin
            or not request.headers.get("content-type", "").lower().startswith("application/json")):
        raise account.Refused(403, "origin")
    try:
        said = int(request.headers.get("content-length") or 0)
    except ValueError:
        said = most + 1
    if said > most:
        raise account.Refused(413, "too large")
    raw = await request.body()
    if len(raw) > most:
        raise account.Refused(413, "too large")
    try:
        got = json.loads(raw)
    except (ValueError, RecursionError):
        got = None
    if not isinstance(got, dict):
        raise account.Refused(400, "json")
    return got


@app.get("/account", response_class=HTMLResponse)
def account_page(request: Request, nxt: str = Query("", alias="next")):
    """A reader's account, which Settings' foot leads to (templates/
    account.html): signing in, and signed in, who, signing out and deleting.
    `next` is where the reader came from, to go back to once signed in."""
    _acct()
    return _acct_page(request, "account.html", next=account.local(nxt) if nxt else "/account")


@app.get("/account/login")
def account_login(request: Request, nxt: str = Query("/", alias="next")):
    conf = _acct()
    url, kept = account.accounts().begin(conf, nxt)
    resp = _acct_go(url)
    _acct_cookie(resp, conf, "ub_oauth", kept, account.STATE_S)
    return resp


@app.get("/account/callback", response_class=HTMLResponse)
def account_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    """Google's answer.  Whatever is wrong with it, a page of the site's and
    never a 500: the worker would put the copy's own 404 in a 500's place."""
    conf = _acct()
    kept = request.cookies.get(conf.cookie("ub_oauth"), "")
    try:
        if error or not code:
            raise account.Refused(400, "cancelled" if error == "access_denied" else "google")
        _peer_first()                # an account made at the other address a moment ago is known here
        kind, token, nxt = account.accounts().finish(conf, kept, state, code)
    except account.Refused as e:
        resp = _acct_page(request, "account.html", status_code=e.status if e.status < 500 else 400,
                          failed=e.why, next="/account")
        _acct_cookie(resp, conf, "ub_oauth", None)
        return resp
    except (sqlite3.Error, OSError):
        resp = _acct_page(request, "account.html", status_code=400, failed="server", next="/account")
        _acct_cookie(resp, conf, "ub_oauth", None)
        return resp
    to = "?next=" + quote(nxt, safe="")
    if kind == "in":
        resp = _acct_go("/account/done" + to)
        _acct_cookie(resp, conf, "ub_oauth", None)
        _acct_in(resp, conf, token)
    else:
        # No account yet: what Google said waits for the reader's tick.
        resp = _acct_go("/account/welcome" + to)
        _acct_cookie(resp, conf, "ub_oauth", token, account.PENDING_S)
    return _peer_after(resp)


@app.get("/account/welcome", response_class=HTMLResponse)
def account_welcome(request: Request, nxt: str = Query("/", alias="next")):
    """A first sign-in: the terms, and a tick, before any account is made."""
    conf = _acct()
    who = account.accounts().pending(request.cookies.get(conf.cookie("ub_oauth"), ""))
    if who is None:
        return _acct_go("/account")
    return _acct_page(request, "account_welcome.html", who=who, next=account.local(nxt))


@app.post("/account/agree")
async def account_agree(request: Request):
    conf = _acct()
    try:
        got = await _acct_post(request, conf)
        if got.get("agree") is not True:
            raise account.Refused(400, "agree")
        token = request.cookies.get(conf.cookie("ub_oauth"), "")
        session = await run_in_threadpool(account.accounts().agree, conf, token)
    except account.Refused as e:
        return _acct_json({"error": e.why}, e.status)
    resp = _acct_json({"ok": True})
    _acct_cookie(resp, conf, "ub_oauth", None)
    _acct_in(resp, conf, session)
    return _peer_after(resp)


@app.get("/account/done", response_class=HTMLResponse)
def account_done(request: Request, nxt: str = Query("/", alias="next")):
    """Signed in: the page that tells the browser so (localStorage ub_who),
    since every other page is the same for everyone and is read from the
    offline copy, and then goes on to where the reader was.  `next` is checked
    here and written into the page: its script never reads the address."""
    _acct()
    return _acct_page(request, "account_done.html", next=account.local(nxt))


@app.get("/account/me")
def account_me(request: Request):
    conf = _acct()
    me = _acct_who(request, conf, renew=True)
    if me is None:
        resp = _acct_json({"error": "signed out"}, 401)
        _acct_in(resp, conf, None)
        return resp
    resp = _acct_json({k: me[k] for k in ("id", "name", "email", "photo", "features", "db")})
    if me["renewed"]:
        _acct_in(resp, conf, request.cookies.get(conf.cookie("ub_sid"), ""))
    return resp


@app.post("/account/logout")
async def account_logout(request: Request):
    conf = _acct()
    try:
        await _acct_post(request, conf)
    except account.Refused as e:
        return _acct_json({"error": e.why}, e.status)
    await run_in_threadpool(account.accounts().sign_out, request.cookies.get(conf.cookie("ub_sid"), ""))
    resp = _acct_json({"ok": True})
    _acct_in(resp, conf, None)
    return resp


@app.post("/account/sync")
async def account_sync(request: Request):
    """What follows the account, in one exchange (account.py sync(),
    static/account.js): the browser says what changed there, and is told what
    changed elsewhere.  A session that has ended is answered as /account/me
    answers it, so that the browser stops asking."""
    conf = _acct()
    try:
        got = await _acct_post(request, conf, SYNC_BODY)
        if not got.get("ch"):
            # A browser asking what is new, the account's menu opened above
            # all: the site's other host is asked first.
            await run_in_threadpool(_peer_first)
        out = await run_in_threadpool(account.accounts().sync, request.cookies.get(conf.cookie("ub_sid"), ""), got)
    except account.Refused as e:
        resp = _acct_json({"error": e.why}, e.status)
        if e.status == 401:
            _acct_in(resp, conf, None)
        return resp
    except sqlite3.Error:
        return _acct_json({"error": "server"}, 503)
    return _peer_after(_acct_json(out))


@app.post("/account/peer")
async def account_peer(request: Request):
    """The site's other host, asking (peer.py): what changed there, taken,
    and answered with what changed here, so that an account is the same at
    both addresses.  No page asks this, and no browser can: it is answered
    only to the two hosts' own secret, a Bearer header compared in constant
    time, and to anything else it is the 404 of an address that is not
    there.  On a host that asks (`ask` in account.toml's [peer]) it is not
    there at all."""
    conf = account.peer_conf() if account.config() is not None else None
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if (conf is None or conf["ask"] or scheme.lower() != "bearer"
            or not secrets.compare_digest(token.strip().encode("utf-8"), conf["secret"].encode("utf-8"))):
        raise HTTPException(404)
    try:
        said = int(request.headers.get("content-length") or 0)
    except ValueError:
        said = peer.BODY_MAX + 1
    try:
        if said > peer.BODY_MAX:
            raise account.Refused(413, "too large")
        raw = await request.body()
        if len(raw) > peer.BODY_MAX:
            raise account.Refused(413, "too large")
        try:
            got = json.loads(raw)
        except (ValueError, RecursionError):
            raise account.Refused(400, "json")
        out = await run_in_threadpool(peer.Peer(account.accounts(), gone_day=conf["gone_day"]).answer, got)
    except account.Refused as e:
        return _acct_json({"error": e.why}, e.status)
    except sqlite3.Error:
        return _acct_json({"error": "server"}, 503)
    return _acct_json(out)


@app.post("/account/delete")
async def account_delete(request: Request):
    """The account and everything kept for it, gone at once: its reader names
    it by its address."""
    conf = _acct()
    try:
        got = await _acct_post(request, conf)
        await run_in_threadpool(account.accounts().delete, request.cookies.get(conf.cookie("ub_sid"), ""),
                                got.get("email"))
    except account.Refused as e:
        return _acct_json({"error": e.why}, e.status)
    board.changed(account.accounts())            # its line, if it had one, is off the board with it
    resp = _acct_json({"ok": True})
    _acct_in(resp, conf, None)
    return _peer_after(resp)


@app.get("/quiz/{n:int}", response_class=HTMLResponse)
def quiz_paper_page(request: Request, n: int):
    """A paper's questions, asked one at a time (quiz.js), and without
    JavaScript, or in print, listed with each answer under a fold."""
    con = db()
    p = con.execute("SELECT * FROM paper WHERE n=?", (n,)).fetchone() if n < SQL_INT else None
    if p is None:
        return missing(request, l10n.tr(NO_PAPER, n=n))
    papers = queries.quiz_papers(con)
    here = next((x for x in papers if x["n"] == n), None)
    if here is None:
        return missing(request, l10n.tr("Paper {n} has no questions in the quiz: {quiz} lists those that have.",
                                        n=n, quiz=Markup('<a href="/quiz">/quiz</a>')))
    questions = queries.quiz(con, n)
    nxt = next((x for x in papers if x["n"] > n), None)
    data = {"paper": n, "count": len(questions), "q": questions,
            "next": nxt and {"n": nxt["n"], "count": nxt["count"]}}
    return page(request, "quiz_paper.html", paper=p, questions=questions, nxt=nxt, data=data)


@app.get("/part/{n:int}", response_class=HTMLResponse)
def part_page(request: Request, n: int):
    """A part's own page: its divider, as the book prints it, and nothing more.

    The rail's part titles link here, so a part opens on its title page rather
    than only unfolding in the rail.  Each translation's divider is in the
    page too, shown for those ticked (part.html, base.html ubTr), under the
    English or, where the window has room for columns, a column each
    (Tigran, 2026-11-07; ub.js cmpFits, 2026-11-16).
    """
    con = db()
    part = con.execute("SELECT * FROM part WHERE n=?", (n,)).fetchone() if n < SQL_INT else None
    if part is None:
        return missing(request, "There are four parts, I to IV.")
    # Its one way on is the transport bar's ⏭, to its first paper's first
    # section (Tigran, 2026-10-14), at the page's foot and again at its top,
    # shown there where two dividers or more stand one under another
    # (Tigran, 2026-11-22; part.html, base.html ubTr).  Part I's goes to
    # the Foreword while Settings' Foreword in Part I is on (Tigran,
    # 2026-11-07; to Paper 1 either way until then): the page carries both
    # links, .fwin and .fwout, and the CSS shows one, since no setting
    # reaches the server.
    def on(paper: int) -> dict:
        first = con.execute("SELECT MIN(n) FROM section WHERE paper_n=?", (paper,)).fetchone()[0]
        return {"href": f"/{paper}:{first}", "label": l10n.tr("Next section: {s}", s=f"{paper}:{first}")}
    nxt_fw = on(0) if n == 1 else None
    return page(request, "part.html", part=part, roman=ROMAN[n], nxt=on(part["first_paper"]), nxt_fw=nxt_fw,
                trs=queries.tr_parts(con, n))


# Compare's old address on a part's page, as a section's (read_compare, below).
@app.get("/part/{n:int}/compare")
def part_compare(request: Request, n: int):
    return uncompare(request)


NO_PAPER = "There is no Paper {n}. The Foreword is Paper 0, and the papers run to 196."


def section_text(con, p, s) -> dict:
    """One section's text and everything that stands beside it, as
    templates/_text.html textof() draws it: queries.section()'s keys, the
    section's row, the translations that have each paragraph and the version
    they are asked for under (translated()), and every voice's segments
    (section_audio())."""
    tr = translated(p["n"], s["n"])
    return {**queries.section(con, p["n"], s["n"]), "section": s,
            "tr_has": tr["has"], "trv": tr["v"], "audio": section_audio(con, s["id"])}


def refw(paras) -> int:
    """The longest reference among `paras`, in characters: how far the text
    stands in from them (ub.css .num, --refw)."""
    return max((len(q["ref"]) for q in paras), default=0)


@app.get("/{paper:int}")
def paper_page(request: Request, paper: int):
    """A paper's address is the paper, whole: every section's text on one
    page (templates/paper.html), with the two paper buttons alone at its end,
    for reading the book straight through (Tigran, 2026-10-30).

    Whether a reader sees it or the paper's first section is Settings' Whole
    paper, decided in the browser before first paint, since no setting
    reaches the server (base.html ubUnit): with it off, /101 goes on to
    /101:0, the first words of the text, as the server itself sent it until
    2026-10-30; with it on, /101:4 comes here, to #101:4.  Every paper opens
    with an unnumbered introduction, section 0, so the rule needs no table.
    The section list is always in the left rail, so a table of a paper's
    sections was never a page (Tigran, 2026-10-09).
    """
    con = db()
    p = con.execute("SELECT * FROM paper WHERE n=?", (paper,)).fetchone() if paper < SQL_INT else None
    if p is None:
        return missing(request, l10n.tr(NO_PAPER, n=paper))
    secs = con.execute("SELECT * FROM section WHERE paper_n=? ORDER BY n", (paper,)).fetchall()
    texts = [section_text(con, p, s) for s in secs]
    go = paper_transport(con, paper)
    # Where listening goes on to: the next paper, whole, as ⏩ does.
    onward = None
    if go["ff"]:
        w = l10n.tr("Paper {n}. {title}", n=go["ff"]["n"], title=go["ff"]["title"])
        onward = {"href": go["ff"]["href"], "label": w.en.unescape()}
        if l10n.BILINGUAL:
            onward["label_ru"] = w["ru"].unescape()
    # Where ⏮⏮ goes back to from the paper's first section: the paper
    # before, whole, from its last section (listen.js secStep).
    back = go["fb"] and {"href": go["fb"]["href"]}
    return page(request, "paper.html", paper=p, texts=texts,
                paras=[q for d in texts for q in d["paras"]],
                notes={k: v for d in texts for k, v in d["notes"].items()},
                study={k: v for d in texts for k, v in d["study"].items()},
                refw=refw(q for d in texts for q in d["paras"]), go=go, onward=onward, back=back,
                quizcall_n=queries.quiz_count(con, paper) or None, audio=whole_audio(texts))


def paper_transport(con, paper: int) -> dict:
    """The whole paper's transport bar (paper.html): ⏪ the paper before, ⏩
    the paper after, each by its own address, /100 and /102, since a reader
    who sees that page reads whole papers and the next is one too.  None at
    the book's ends.  The labels are transport()'s."""
    def at(row, foreword, numbered):
        return row and {**dict(row), "href": f"/{row['n']}",
                        "label": l10n.tr(foreword) if row["n"] == 0 else l10n.tr(numbered, p=row["n"])}
    fb = con.execute("SELECT n, title FROM paper WHERE n < ? ORDER BY n DESC LIMIT 1", (paper,)).fetchone()
    ff = con.execute("SELECT n, title FROM paper WHERE n > ? ORDER BY n LIMIT 1", (paper,)).fetchone()
    return {"fb": at(fb, "Previous paper: the Foreword", "Previous paper: {p}"),
            "ff": at(ff, "Next paper: the Foreword", "Next paper: {p}")}


def whole_audio(texts: list[dict]) -> dict:
    """Every voice's segments for a whole paper, in the shape section_audio()
    gives a section's, so that listen.js plays a paper as it plays a section:
    each voice's files in the order of the book, each section's segments
    after the last section's, their file numbers moved up, and a spoken
    heading's ref, null in a section's, the section's own address, "15:3",
    which no paragraph's is (listen.js headOf)."""
    out: dict = {}
    for d in texts:
        here = f"{d['section']['paper_n']}:{d['section']['n']}"
        for key, v in d["audio"].items():
            w = out.setdefault(key, {**{k: x for k, x in v.items() if k not in ("files", "segs")},
                                     "files": [], "segs": []})
            at = []
            for f in v["files"]:
                if f not in w["files"]:
                    w["files"].append(f)
                at.append(w["files"].index(f))
            for ref, fi, a, b in v["segs"]:
                w["segs"].append([here if ref is None else ref, at[fi], a, b])
    return out


# Compare, the text and the translations a reader has ticked side by side
# (ROADMAP item 15, step 2), had an address of its own from 2026-10-26,
# /1:1/compare, the same page as /1:1, byte for byte, and the whole paper's,
# /1/compare, and a part's, /part/1/compare.  From 2026-11-08 it was a setting,
# Translations in parallel columns (Tigran), and since 2026-11-16 the columns
# come wherever the window has room for them (ub.js cmpFits); an address kept
# from before goes to the page's own for good, which the reader's window and
# settings show: a link never changes them.  The hash goes with it, the
# browser's.  An address that is no page of the book is the 404 it was,
# naming itself (read).  offline-core.js resolve() answers the same.
def uncompare(request: Request) -> RedirectResponse:
    # With its query, which a 301, kept by the browser, would otherwise lose
    # for good (review of 2026-11-09); sw.js fromCopy keeps it too.
    q = request.url.query
    return RedirectResponse(request.url.path[:-len("/compare")] + (f"?{q}" if q else ""), status_code=301)


@app.get("/{paper:int}/compare")
def paper_compare(request: Request, paper: int):
    return uncompare(request)


@app.get("/{ref}/compare", response_class=HTMLResponse)
def read_compare(request: Request, ref: str):
    if ref == "api":
        raise HTTPException(404)               # a program's, answered in JSON (http_error)
    if not RE_REF.fullmatch(ref):
        return read(request, ref)
    return uncompare(request)


@app.get("/{ref}", response_class=HTMLResponse)
def read(request: Request, ref: str):
    m = RE_REF.fullmatch(ref)
    if not m:
        return missing(request, "There is no page at this address.")
    paper, sec = int(m.group(1)), int(m.group(2))
    focus = int(m.group(3)) if m.group(3) else None
    last = int(m.group(4)) if m.group(4) else focus
    con = db()
    p = con.execute("SELECT * FROM paper WHERE n=?", (paper,)).fetchone() if paper < SQL_INT else None
    s = con.execute("SELECT * FROM section WHERE paper_n=? AND n=?",
                    (paper, sec)).fetchone() if p and sec < SQL_INT else None
    if p is None:
        return missing(request, l10n.tr(NO_PAPER, n=paper))
    if s is None:
        return missing(request, l10n.tr("Paper {n} has no section {s}.", n=paper, s=sec))
    # The paragraphs named must exist and a range run forwards, as the API
    # requires: /0:0.0-1 or /86:5.15-14 once opened the section with nothing
    # marked and nothing said.  Every section numbers its paragraphs 1..N.
    if focus is not None:
        here = f"{paper}:{sec}"
        n = con.execute("SELECT MAX(para_n) FROM paragraph WHERE paper_n=? AND section_n=?",
                        (paper, sec)).fetchone()[0]
        # What the message offers instead is a link to it.
        go = Markup('<a href="/{0}">{0}</a>').format
        for k in (focus, last):
            if not 1 <= k <= n:
                return missing(request, l10n.tr("There is no paragraph {p}: {s} runs from {a} to {b}.",
                                                p=f"{here}.{k}", s=here, a=go(f"{here}.1"), b=go(f"{here}.{n}")))
        if last < focus:
            return missing(request, l10n.tr("A range runs forwards, in the order of the book: {a}, not {b}.",
                                            a=go(f"{here}.{last}-{focus}"), b=f"{here}.{focus}-{last}"))
    d = section_text(con, p, s)
    go = transport(con, paper, sec)
    # Where listening goes on to: the next section, or from a paper's last
    # section the next paper's first, as the transport bar's ⏭ does.
    onward = None
    if go["next"]:
        n = go["next"]
        onward = {"href": n["href"], "label": f"{n['n']}. {n['title']}"}
        if n["paper_n"] != paper:
            # Text, as listen.js sets it: in Russian too, where both are drawn.
            w = l10n.tr("Paper {n}. {title}", n=n["paper_n"], title=n["ptitle"])
            onward["label"] = w.en.unescape()
            if l10n.BILINGUAL:
                onward["label_ru"] = w["ru"].unescape()
    # And where ⏮⏮ goes back to, the section before, as ⏮ in the transport
    # bar does (listen.js secStep).
    back = go["prev"] and {"href": go["prev"]["href"]}
    # A paper's last section asks, after its notes, whether to take its quiz,
    # where the paper has questions (Tigran, 2026-10-28).
    quizcall = None
    if not go["next"] or go["next"]["paper_n"] != paper:
        quizcall = queries.quiz_count(con, paper) or None
    return page(request, "section.html", paper=p, section=s, text=d, refw=refw(d["paras"]),
                focus=focus, last=last, go=go, onward=onward, back=back, quizcall_n=quizcall)


def transport(con, paper: int, sec: int) -> dict:
    """The transport bar at a section's end: a paper back (fb), a section back
    (prev), a section on (next), a paper on (ff), in the order of the book.

    A section steps across a paper's edge, 101:0 back to 100's last section;
    a paper goes to its first section, /100:0, not /100: a section's page is
    shown only to a reader whose unit is the section (base.html ubUnit), and
    the whole paper's page has a bar of its own (paper_transport).  Part
    pages are not stops.  None at the book's ends.  The label is the tooltip
    and the accessible name alike (Tigran, 2026-10-14).
    """

    def at(row, label):
        return row and {**dict(row), "href": f"/{row['paper_n']}:{row['n']}", "label": label}
    here = (paper, sec)
    prev = con.execute("SELECT paper_n, n FROM section WHERE (paper_n, n) < (?, ?)"
                       " ORDER BY paper_n DESC, n DESC LIMIT 1", here).fetchone()
    nxt = con.execute("SELECT s.paper_n, s.n, s.title, p.title AS ptitle FROM section s"
                      " JOIN paper p ON p.id=s.paper_id WHERE (s.paper_n, s.n) > (?, ?)"
                      " ORDER BY s.paper_n, s.n LIMIT 1", here).fetchone()
    fb = con.execute("SELECT paper_n, MIN(n) AS n FROM section WHERE paper_n < ?"
                     " GROUP BY paper_n ORDER BY paper_n DESC LIMIT 1", (paper,)).fetchone()
    ff = con.execute("SELECT paper_n, MIN(n) AS n FROM section WHERE paper_n > ?"
                     " GROUP BY paper_n ORDER BY paper_n LIMIT 1", (paper,)).fetchone()
    def paper(row, foreword, numbered):
        return row and (l10n.tr(foreword) if row["paper_n"] == 0 else l10n.tr(numbered, p=row["paper_n"]))
    return {"fb": at(fb, paper(fb, "Previous paper: the Foreword", "Previous paper: {p}")),
            "prev": at(prev, prev and l10n.tr("Previous section: {s}", s=f"{prev['paper_n']}:{prev['n']}")),
            "next": at(nxt, nxt and l10n.tr("Next section: {s}", s=f"{nxt['paper_n']}:{nxt['n']}")),
            "ff": at(ff, paper(ff, "Next paper: the Foreword", "Next paper: {p}"))}
