"""Read the Uversa Press papers into structured paragraphs.

Line-oriented, because the source is: one printed paragraph per physical line,
introduced by ``\\vs pNNN S:P``.  The exception is verse, which is set inside a
``quoting`` environment one line per ``\\par``, where only the first line of a
block prints its number (``\\printvssuper{N}``) and the rest are numbered by
position -- except in Paper 144, where every line carries an explicit
``\\vsmark{S}{P}`` that always wins.

Splitting on ``\\vs`` alone yields 14,442 paragraphs and silently swallows the
144 verses of 48:6.9-19, 122:9.5-27 and 144:5.2-101 into the preceding prose.
The real total is 14,586.
"""

from __future__ import annotations

import dataclasses
import pathlib
import re

from ..expand import Expander, Expanded
from ..press_macros import (ITALIC_OPENING_MACROS, KNOWN_ENVIRONMENTS, TABLE,
                            UNBRACED_LENGTH_MACROS, ITALIC_OPENING_MACROS)
from ._io import read_text

RE_VS       = re.compile(r"\\vs p(\d+) (\d+):(\d+) ?")
RE_UPAPER   = re.compile(r"^\\upaper\{(\d+)\}\{")
RE_AUTHOR   = re.compile(r"^\\author\{")
RE_USECTION = re.compile(r"^\\usection(two)?\b")
RE_SUPER    = re.compile(r"\\printvssuper\{(\d+)\}")
RE_MARK     = re.compile(r"\\vsmark\{(\d+)\}\{(\d+)\}")
# \\ in a section title is a printed line break.  It may carry a star and an
# optional vertical skip, \\[1ex], which is spacing and never text.
RE_NEWLINE  = re.compile(r"\\\\\*?(?:\[[^\]]*\])?")
RE_LAYOUT   = re.compile(r"\\hspace\*?\{[^{}]*\}|\\setlength\{[^{}]*\}\{[^{}]*\}"
                         r"|\\par\b|\\parindent|\\relax")
# A \pc the press source took out for its own page and says so in a comment:
# "\end{quoting}% The \pc at 48:6.20 has been removed to avoid double-line
# vskip".  The blank line is the 1955 printing's, not the press layout's, so the
# web gives it back.  (144:3.13 met the same clash and kept its \pc, cancelling
# the extra space with \vspace{-\baselineskip} instead.)
RE_PC_REMOVED = re.compile(r"%.*\\pc at (\d+):(\d+)\.(\d+) has been removed")
# A group mark before a paragraph's address: \pc, or its twin \pcman.
RE_PC = re.compile(r"\\pc(?:man)?(?![A-Za-z])")
# A \vs whose body is one group pushed in by a fraction of the column is a
# heading within the text, not prose: 0:12.10 "{\hspace*{0.15\columnwidth}\itshape
# ACKNOWLEDGMENT}", which heads the Acknowledgment.  The press indents it; the
# site centres it, as it does a section's title.
RE_HEADING  = re.compile(r"\{\\hspace\*\{[\d.]+\\columnwidth\}")
# A separator, on a line of its own between two paragraphs: the stars as the
# press style prints them, `\separatorshort` three and `\separatorline` five,
# the line's set wider.  Its optional argument is the press's spacing.  It is
# kept on the paragraph after it (paragraph.sep_before).  Until 2026-10-12 the
# reader skipped it as layout, and the site showed none of the eleven.
RE_SEPARATOR = re.compile(r"\\separator(short|line)(?:\[[^\]]*\])?")
STARS = {"short": "* * *", "line": "* * * * *"}
# `\uvuf{<Uversa>}{<UF>}` (since 2026-12-07) gives each edition its reading, and
# the table takes the first (press_macros.py).  But this reader finds a paper's
# structure in its lines before anything is expanded: a `\vs` or a mark in either
# reading would be read as the Uversa Press's, a `\\` in a title split it, and an
# argument not in braces leave the token TeX would take for it in the text.  So
# a `\uvuf` must hold both readings in braces on its line, and neither of them
# any of the book's structure: a paragraph's address or mark, a separator, a
# group mark, a line's end (`\\`, a verse line's `\par`), a heading's indent.
# The paper's tokenizer ends a control word at the first character that is not a
# letter, `@` among them, and so do these.
RE_UVUF = re.compile(r"\\uvuf(?![A-Za-z])")
RE_STRUCTURE = re.compile(r"\\\\|\\hspace\*\{[\d.]+\\columnwidth\}"
                          r"|\\(?:vs|vsmark|printvssuper|separator[A-Za-z]*|pc|pcman|par"
                          r"|usection[A-Za-z]*|upaper|author|begin|end|hsetoff)(?![A-Za-z])")
# Verse is set in a quoting block, one line to a paragraph: the press indents the
# block and hangs each line's wrapped part.  The first line of each block is kept
# (verse_start), and so is a line the press sets in further with a leading
# \hsetoff (setoff: the Lord's Prayer's second lines, 144:3).  Anywhere else an
# \hsetoff would be dropped unseen, so it fails.
HSETOFF = "\\hsetoff"


@dataclasses.dataclass(slots=True)
class Paragraph:
    paper: int
    section: int
    n: int
    src: str                # 'vs' | 'poetry' | 'vsmark'
    line: int
    ex: Expanded
    heading: bool = False
    sep_before: str | None = None   # the stars of a separator standing before it
    verse_start: bool = False       # the first line of a block of verse
    setoff: bool = False            # a verse line set in further (\hsetoff)

    @property
    def ref(self) -> str:
        return f"{self.paper}:{self.section}.{self.n}"


@dataclasses.dataclass(slots=True)
class Paper:
    n: int
    title: str
    author: str | None
    # section number -> title ('' for the introduction), its printed line
    # breaks kept as "\n": the book sets some titles on two or three lines.
    sections: dict[int, str]
    paragraphs: list[Paragraph]


def _brace_arg(s: str, start: int) -> tuple[str, int]:
    """Read a balanced {...} beginning at s[start] == '{'."""
    depth, i = 0, start
    while i < len(s):
        c = s[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return s[start + 1:i], i + 1
        elif c == "\\":
            i += 1
        i += 1
    raise ValueError(f"unbalanced brace at {start}")


def _skip_optional(s: str, i: int) -> int:
    while i < len(s) and s[i] == "[":
        depth = 0
        while i < len(s):
            if s[i] == "[":
                depth += 1
            elif s[i] == "]":
                depth -= 1
                if depth == 0:
                    i += 1
                    break
            i += 1
    return i


def read_paper(path: pathlib.Path, report) -> Paper:
    where = path.name
    exp = Expander(TABLE, KNOWN_ENVIRONMENTS, report, where,
                   UNBRACED_LENGTH_MACROS, ITALIC_OPENING_MACROS)
    src = read_text(path)

    paper_n, title, author = None, None, None
    sections: dict[int, str] = {}
    secnum = 0
    paras: list[Paragraph] = []
    in_block, counter, cur_sec = False, None, 0
    pending: list[str] = []
    restore: dict[tuple[int, int, int], int] = {}     # (paper, section, n) -> line
    sep: tuple[str, int] | None = None                # a separator awaiting its paragraph
    block = False                                     # a block of verse awaiting its first line

    def place(q: Paragraph) -> None:
        nonlocal sep, block
        # None is empty in the book.  One that is would be a line whose words are
        # one edition's alone (`\uvuf{}{...}`), and a line of verse would renumber
        # those after it.
        if not q.ex.text.strip():
            report.hard("paragraph-empty", f"{where}:{q.line}",
                        f"{q.paper}:{q.section}.{q.n} has no text")
        paras.append(q)
        if sep:
            q.sep_before, sep = sep[0], None
        if block and q.src != "vs":
            q.verse_start, block = True, False

    def inline(text: str) -> Expanded:
        return exp.run(text)

    def title_of(body: str) -> str:
        # Each printed line expanded on its own.  Replacing \\ with a space ran
        # the lines together, and left the [1ex] of a \\[1ex] behind as text.
        lines = [re.sub(r"\s+", " ", inline(part).text).strip()
                 for part in RE_NEWLINE.split(body)]
        return "\n".join(x for x in lines if x)

    for lineno, raw in enumerate(src.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        for m in RE_PC_REMOVED.finditer(line):
            restore[tuple(map(int, m.groups()))] = lineno

        if HSETOFF in line and not (in_block and line.startswith(HSETOFF)
                                    and HSETOFF not in line[len(HSETOFF):]):
            report.hard("hsetoff-unplaced", f"{where}:{lineno}",
                        "an \\hsetoff that does not begin a line of verse")

        if line.startswith("\\separator"):
            m = RE_SEPARATOR.fullmatch(line)
            if not m:
                report.hard("unknown-separator", f"{where}:{lineno}", line[:70])
            elif sep:
                report.hard("separator-twice", f"{where}:{lineno}",
                            f"a second separator, with the one on line {sep[1]} still"
                            " waiting for its paragraph")
            else:
                sep = (STARS[m.group(1)], lineno)
            continue

        code = _uncommented(line)
        for u in RE_UVUF.finditer(code):
            uversa = _group(code, u.end())
            uf = uversa and _group(code, uversa[1])
            if not uf:
                report.hard("uvuf-unbraced", f"{where}:{lineno}",
                            "a \\uvuf without both its readings in braces on its line")
            elif RE_STRUCTURE.search(uversa[0]) or RE_STRUCTURE.search(uf[0]):
                report.hard("uvuf-structure", f"{where}:{lineno}",
                            "a \\uvuf reading holds the book's structure, which this reader "
                            "takes from the line whatever the edition")

        m = RE_UPAPER.match(line)
        if m:
            paper_n = int(m.group(1))
            i = line.index("{", line.index("}") + 1) if False else None
            _, j = _brace_arg(line, line.index("{"))
            title = inline(_brace_arg(line, j)[0]).text.strip()
            continue

        if RE_AUTHOR.match(line):
            author = inline(_brace_arg(line, line.index("{"))[0]).text.strip()
            continue

        m = RE_USECTION.match(line)
        if m:
            i = _skip_optional(line, m.end())
            body, j = _brace_arg(line, line.index("{", i - 1) if line[i:i+1] != "{" else i)
            if m.group(1):                      # \usectiontwo{L}{Title}: counter +2
                body, _ = _brace_arg(line, j)
                secnum += 2
                sections[secnum - 1] = sections[secnum] = title_of(body)
            else:
                secnum += 1
                sections[secnum] = title_of(body)
            continue

        m = RE_VS.search(line)
        if m:
            p, s, n = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if paper_n is not None and p != paper_n:
                report.hard("paper-mismatch", f"{where}:{lineno}",
                            f"\\vs says paper {p}, file is {paper_n}")
            cur_sec = s
            prefix, body = line[:m.start()], line[m.end():]
            ex = inline(body)
            if prefix.strip():
                ex.flags.update(inline(prefix).flags)
            # Whatever the table makes of it, a group mark there is the
            # paragraph's gap_before: a table that drops one loses its pilcrow
            # without a word, as STRIP did \pcman's until 2026-11-09.
            if RE_PC.search(prefix) and not ex.flags.get("gap_before"):
                report.hard("pc-dropped", f"{where}:{lineno}",
                            f"{p}:{s}.{n} has a group mark before it that set no gap_before")
            place(Paragraph(p, s, n, "vs", lineno, ex, bool(RE_HEADING.match(body))))
            continue

        m = re.match(r"\\(begin|end)\{(\w+)\}", line)
        if m:
            env = m.group(2)
            if env not in KNOWN_ENVIRONMENTS:
                report.hard("unknown-environment", f"{where}:{lineno}",
                            f"\\{m.group(1)}{{{env}}} not in the table")
            elif env == "quoting":
                in_block = block = (m.group(1) == "begin")
                if in_block:
                    counter = None
            continue

        if line.startswith("\\makeatletter"):
            continue

        if in_block:
            body, setoff = line, line.startswith(HSETOFF)
            if setoff:
                body = body[len(HSETOFF):]
            mm = RE_SUPER.search(body)
            if mm:
                counter = int(mm.group(1))
                body = body[:mm.start()] + body[mm.end():]
            mk = RE_MARK.search(body)
            if mk:
                sec, num, kind = int(mk.group(1)), int(mk.group(2)), "vsmark"
                body = body[:mk.start()] + body[mk.end():]
            else:
                sec, num, kind = cur_sec, counter, "poetry"
            body = RE_LAYOUT.sub("", body).strip()
            if not body:
                continue
            if num is None:
                report.hard("verse-unnumbered", f"{where}:{lineno}",
                            "verse text with no number in scope")
                continue
            place(Paragraph(paper_n, sec, num, kind, lineno, inline(body), setoff=setoff))
            counter = num + 1
            continue

        # Anything else is a layout line.  Nothing may be silently dropped.
        if RE_LAYOUT.fullmatch(line) or line.startswith((
                "\\vsetoff", "\\vspace", "\\clp", "\\need",
                "\\makeatletter", "\\makeatother", "\\write", "\\hsetoff",
                "%", "{\\setlength", "}")):
            continue
        pending.append(f"{where}:{lineno}: {line[:70]}")

    if sep:
        report.hard("separator-at-end", f"{where}:{sep[1]}",
                    "a separator with no paragraph after it")

    for key, at in restore.items():
        q = next((q for q in paras if (q.paper, q.section, q.n) == key), None)
        if q is None:
            report.hard("pc-restore-nowhere", f"{where}:{at}",
                        "a comment says the \\pc at %d:%d.%d was removed, and there is"
                        " no such paragraph" % key)
        elif q.ex.flags.get("gap_before"):
            report.hard("pc-restore-stale", f"{where}:{at}",
                        f"{q.ref} has its \\pc again, so the comment saying it was"
                        " removed is out of date")
        else:
            q.ex.flags["gap_before"] = 1.0

    # A line nothing claimed may hold text that never reaches the site: a hard
    # failure, as CLAUDE.md §6 says, which until 2026-11-09 it was only said to
    # be (a warning).
    for p in pending:
        report.hard("unclaimed-line", p.split(":")[0] + ":" + p.split(":")[1],
                    p.split(": ", 1)[1])

    if not sections and paras:
        sections = {}
    sections.setdefault(0, "")
    return Paper(paper_n, title, author, sections, paras)


# The four parts, from the press style's own definitions, one line each:
#   \def\partitxt{PART I}   \def\partiup{The Central\\and Superuniverses}
#   \def\partimix{The Central and Superuniverses}   \def\partisub{Sponsored by ...}
# txt and up are what its divider page prints (\part{i}), with sub beneath;
# mix is the title on one line, as the book's page of Parts sets it.
#
# Since 2026-12-07 the style sets the Urantia Foundation's edition too, and
# defines Parts I-III's sub a second time for it, inside `\ifuf ... \fi`
# (`\AtBeginDocument{\ifuf`, its lines ending in `%`).  This site carries the
# Uversa Press edition alone (Tigran, 2026-12-07: "ubsite should follow only
# Uversa Press variant, everywhere, including the Part pages"), so the style is
# read as TeX reads it for the Uversa Press's edition, where `\ifuf` is false:
#   - the Foundation's branch of an `\ifuf` (its first, or its `\else` after
#     `\unless\ifuf`) is skipped as TeX skips it: nothing in it is read, but every
#     `\if...`, `\else` and `\fi` in it is counted, in a definition's words too;
#   - an `\ifuf` must end in the brace group it began in, and none may stand in
#     another's Uversa Press branch;
#   - a definition in the other branch, or outside any `\ifuf`, is the Uversa
#     Press's: `\def` and its kin (`\gdef`, `\edef`, `\xdef`), on one line, its
#     words skipped for tokens, as TeX stores them unread;
#   - a field the Uversa Press defines twice fails: TeX takes the later, and that
#     may not be the one meant;
#   - a part's name anywhere else must be one this reader knows for a use: the
#     name as a control word with no command just before it, or just after a
#     command in USES, which only reads it or sets it in type; or the name built
#     at run time (`part#1sub`) where the style reads it, by `\csname` after
#     no command or one in USES, or as the source of expl3's `\tl_set_eq:Nc`.
#     Just after any other command, and written out (in braces, a `\csname`, a
#     hook's name), it fails: it may define the part another way
#     (`\renewcommand`, `\let`, `\patchcmd`, `\@namedef`, expl3's setters ...),
#     and an earlier `\def` would stand in for it unseen;
#   - a comment is no definition, and a control symbol (`\\`, `\%`) no word.
# Outside the Foundation's branch a conditional that is only an operand
# (`\ifdefined\ifuf`, `\let\x\ifuf`, `\ifx\a\ifuf`) opens nothing.  Every other
# `\if...` inside an `\ifuf` is taken for TeX's; one that is not (`\ifthenelse`,
# etoolbox's `\ifdef`) leaves the `\ifuf` open past its group, and that fails.
# A name goes on past `_` and `:`, as expl3's do (`\l_ub_partisub_tl` is another
# name).
#
# A reader of TeX that is not TeX cannot be complete, and this one fails on the
# forms it knows, not on every one.  "Just before" is across spaces, `{`, `*`
# and `=` alone (RE_BEFORE), so a part's name after a command's optional
# argument (`\patchcmd[\long]{\partisub}...`), as a later argument
# (`\foo{x}{\partisub}`) or after an expl3 function's other arguments
# (`\regex_replace_once:nnN {..} {..} \partisub`) is taken for a use, and a
# redefinition made that way would go unread (review of 2026-12-08: found, and
# left so).  The style has none.  What is built is held to the Uversa Press's
# words where they differ most, tests/test_editions.py Built.
# Until 2026-12-07 the reader took the last definition on a line of its own, and
# the Foundation's three were left out only because their lines end in `%`.
STYLE = "urantia-uversa-press.sty"
ROMAN = ("i", "ii", "iii", "iv")
_PARTNAME = r"part(?P<roman>i|ii|iii|iv)(?P<field>txt|up|mix|sub)(?![A-Za-z@_:])"
_ANYPART = _PARTNAME.replace("?P<roman>", "?:").replace("?P<field>", "?:")
# The commands a part's name may follow as a use: the style's own (its Part
# pages, \titlefont\partheaderfontsize\partitxt, \subfont\csname part#1sub...),
# and those that only read a macro or set its words in type.
USES = {"partheaderfontsize", "parttextfontsize", "subfont", "ifdefined", "ifx", "show", "meaning",
        "string", "noexpand", "relax", "uppercase", "MakeUppercase", "textbf", "textit", "textsc", "emph"}
RE_PARTTOKEN = re.compile(
    r"(?P<symbol>\\[^A-Za-z@])"                                   # \\ \% \{ ...: no word
    r"|(?P<open>\{)|(?P<close>\})"
    r"|(?P<newif>\\newif\s*\\if[A-Za-z@]+)"                       # declares a conditional
    r"|(?P<define>\\[gex]?def\s*\\" + _PARTNAME + r")"
    r"|(?P<named>\\" + _ANYPART + r")"
    r"|(?P<written>(?<![\\A-Za-z@_:])" + _ANYPART + r")"
    r"|(?P<built>(?<![\\A-Za-z@_:])part(?=[#\\]))"
    r"|(?P<unless>\\unless\s*)?\\(?P<word>ifuf|if[A-Za-z@]*|else|fi)(?![A-Za-z@])")
# What a conditional, \else or \fi is only an operand of, just before it: the
# one-operand primitives, or the two-operand ones and their first operand.
RE_OPERAND = re.compile(r"(?:\\(?:ifdefined|show|meaning|noexpand|string)"
                        r"|\\(?:ifx|[gx]?let)(?![A-Za-z@])\s*"
                        r"(?:(?:\\[A-Za-z@]+|\\[^A-Za-z@]|[^\s\\{}])\s*=?)?)\s*$")
# The command just before: a backslash that is not the second of a `\\`.
RE_BEFORE = re.compile(r"(?<!\\)(?:\\\\)*\\([A-Za-z@_:]+)[\s{*=]*$")
RE_READ_BUILT = re.compile(r"(?<!\\)(?:\\\\)*\\(?:csname|tl_set_eq:Nc\s*\\[A-Za-z@_:]+\s*\{)\s*$")


def _group(s: str, at: int) -> tuple[str, int] | None:
    """The group opening at s[at], spaces before it passed over: (its text, the
    index after it), or None if no group opens there or closes on the line."""
    while at < len(s) and s[at] in " \t":
        at += 1
    if s[at:at + 1] != "{":
        return None
    try:
        return _brace_arg(s, at)
    except ValueError:
        return None


def _uncommented(line: str) -> str:
    """The line up to its first `%` that is not `\\%`."""
    i = 0
    while i < len(line):
        if line[i] == "\\":
            i += 2
            continue
        if line[i] == "%":
            return line[:i]
        i += 1
    return line


def _a_read(code: str, at: int) -> bool:
    """Whether a part's name built at code[at] is one the style reads: in a
    \\csname, or as expl3's \\tl_set_eq:Nc source, after nothing or a command in USES."""
    m = RE_READ_BUILT.search(code, 0, at)
    if m is None:
        return False
    before = RE_BEFORE.search(code, 0, m.start())
    return before is None or before.group(1) in USES


def read_parts(repo: pathlib.Path, report) -> dict[int, dict]:
    """{n: {label, title, title_lines, sponsor}} for the four parts, as the Uversa Press sets them."""
    found: dict[tuple[int, str], tuple[str, int]] = {}
    uf = None        # inside an \ifuf: [conditionals opened in it since, in the Foundation's branch, its group]
    opened = 0
    braces = 0       # groups open
    for lineno, line in enumerate(read_text(pathlib.Path(repo) / STYLE).splitlines(), 1):
        code = _uncommented(line)
        pos = 0
        while m := RE_PARTTOKEN.search(code, pos):
            pos = m.end()
            word = m.group("word")
            foundations = uf is not None and uf[1]
            if m.group("symbol") or m.group("newif"):
                continue
            if m.group("open"):
                braces += 1
                continue
            if m.group("close"):
                braces -= 1
                if uf is not None and braces < uf[2]:
                    report.hard("ifuf-across-groups", f"{STYLE}:{lineno}",
                                f"the \\ifuf of line {opened} is still open where its group ends")
                    uf = None
                continue
            if word is not None:
                if not foundations and RE_OPERAND.search(code, 0, m.start()):
                    continue                                   # \ifdefined\ifuf: asks, opens nothing
                if word == "ifuf" and uf is None:
                    # \unless\ifuf: its first branch is the Uversa Press's
                    uf, opened = [0, not m.group("unless"), braces], lineno
                elif word in ("else", "fi") and uf is not None and uf[0] == 0:
                    if braces != uf[2]:
                        report.hard("ifuf-across-groups", f"{STYLE}:{lineno}",
                                    f"an \\{word} for the \\ifuf of line {opened} in another group")
                    if word == "else":
                        uf[1] = not uf[1]
                    else:
                        uf = None
                elif word == "fi" and uf is not None:
                    uf[0] -= 1
                elif word not in ("else", "fi") and uf is not None:
                    if word == "ifuf" and not foundations:
                        report.hard("ifuf-nested", f"{STYLE}:{lineno}",
                                    f"an \\ifuf in the Uversa Press's branch of the \\ifuf of line {opened}")
                    uf[0] += 1                                 # a conditional inside the \ifuf
                continue
            if foundations:
                continue                                       # skipped, as TeX skips it
            if m.group("define"):
                name = f"\\part{m.group('roman')}{m.group('field')}"
                key = (ROMAN.index(m.group("roman")) + 1, m.group("field"))
                group = _group(code, m.end())
                if group is None:
                    report.hard("part-markup", f"{STYLE}:{lineno}",
                                f"{name} not defined by one group on one line")
                    continue
                pos = group[1]                                 # its words are no tokens
                if key in found:
                    report.hard("part-defined-twice", f"{STYLE}:{lineno}",
                                f"{name} defined for the Uversa Press edition on line "
                                f"{found[key][1]} too")
                else:
                    found[key] = (group[0], lineno)
                continue
            if m.group("built"):
                if not _a_read(code, m.start()):
                    report.hard("part-defined-otherwise", f"{STYLE}:{lineno}",
                                "a part's name built where the style does not read one: "
                                "this reader cannot tell it from a definition")
                continue
            before = RE_BEFORE.search(code, 0, m.start())
            if m.group("named") and (before is None or before.group(1) in USES):
                continue                                       # a use
            report.hard("part-defined-otherwise", f"{STYLE}:{lineno}",
                        f"{m.group(0).strip()}"
                        + (f" after \\{before.group(1)}" if m.group("named") and before else "")
                        + ": this reader cannot tell it from a definition, and reads one from \\def alone")
    if uf is not None:
        report.hard("ifuf-unclosed", f"{STYLE}:{opened}",
                    "an \\ifuf whose \\fi this reader cannot find: no \\fi, or an \\if... inside "
                    "it that takes none (\\ifthenelse, etoolbox's \\ifdef), counted as one that does")
    parts = {}
    for n, r in enumerate(ROMAN, 1):
        lines = {}
        for field in ("txt", "up", "mix", "sub"):
            if (n, field) not in found:
                report.hard("part-undefined", STYLE, f"no \\part{r}{field}")
                continue
            value, at = found[(n, field)]
            # \\ is a printed line break, and nothing else is expected here.
            lines[field] = [x.strip() for x in RE_NEWLINE.split(value)]
            if any(c in x for x in lines[field] for c in "\\{}$%&~"):
                report.hard("part-markup", f"{STYLE}:{at}",
                            f"\\part{r}{field} holds TeX this reader does not know: {value[:60]}")
        if len(lines) == 4:
            parts[n] = {"label": " ".join(lines["txt"]), "title": " ".join(lines["mix"]),
                        "title_lines": "\n".join(lines["up"]), "sponsor": " ".join(lines["sub"])}
    return parts


def read_all(texdir: pathlib.Path, report) -> list[Paper]:
    return [read_paper(f, report) for f in sorted(texdir.glob("p[0-9][0-9][0-9].tex"))]


HYPHENATION = "urantia-hyphen-en.tex"
RE_HYPH_ENTRY = re.compile(r"[A-Za-z]+(?:-[A-Za-z]+)*")


def read_hyphenation(texdir: pathlib.Path, report) -> list[str]:
    """The press's \\hyphenation list, its entries as written, in file order.

    The press style inputs this one file (urantia-uversa-press.sty); build/hyphen.py
    applies it.  The whole file is a single \\hyphenation{%...} group of one or
    more entries to a line, with % comments between: anything else is a hard
    failure, since TeX would have read it differently from us.
    """
    src = read_text(pathlib.Path(texdir) / HYPHENATION)
    out: list[str] = []
    state = "before"
    for lineno, line in enumerate(src.splitlines(), 1):
        t = re.sub(r"(?<!\\)%.*", "", line).strip()
        if state == "before":
            if not t:
                continue
            if not t.startswith("\\hyphenation{"):
                report.hard("hyphenation-unread", f"{HYPHENATION}:{lineno}", t[:60])
                return out
            state, t = "in", t[len("\\hyphenation{"):].strip()
        if state == "after":
            if t:
                report.hard("hyphenation-unread", f"{HYPHENATION}:{lineno}",
                            f"after the list closed: {t[:60]}")
            continue
        if t.endswith("}"):
            state, t = "after", t[:-1].strip()
        for raw in t.split():
            if not RE_HYPH_ENTRY.fullmatch(raw):
                report.hard("hyphenation-entry", f"{HYPHENATION}:{lineno}",
                            f"{raw!r} is not letters and hyphens")
                continue
            out.append(raw)
    if state != "after":
        report.hard("hyphenation-unread", HYPHENATION, "the list never closes")
    if not out:
        report.hard("hyphenation-unread", HYPHENATION, "no entries")
    return out
