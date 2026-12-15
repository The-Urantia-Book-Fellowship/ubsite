"""The documents name only what the tree has, and keep their maps of each other.

A document that names a file, a `make` target, a trap or a section that is not
there sends its reader wrong, and nothing else notices: no build reads a
document.  So what each names is held here to the tree, and what CLAUDE.md says
of the other documents to those documents: its traps' headlines are TRAPS.md's,
its groups DECISIONS.md's, its features ARCHITECTURE.md's, and it stays as short
as it says it is, being read whole at the start of every session.

Held to what git tracks, or ignores by a rule, never to what happens to lie in
this checkout: a clone must pass.  A name that is another repository's or a
host's is in ELSEWHERE, each with whose it is.
"""

from __future__ import annotations

import pathlib
import re
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# The documents an agent or an operator works from.  INTEGRATION.md is the
# Fellowship's and ChangeLog.md the site's own page: neither is held here.
DOCS = ("CLAUDE.md", "ARCHITECTURE.md", "DECISIONS.md", "TRAPS.md", "OPERATIONS.md",
        "README.md", "ROADMAP.md", "AGENTS.md", "deploy/README.md")

# A path that begins with one of these is this repository's own, and must be there.
OWN = ("build/", "ubsite/", "tests/", "tools/", "deploy/", "data/", "offline/",
       "vendor/", "verify/", "docs/")
# And one written from inside a package, `static/ub.js`, `schema/009_study.sql`.
INSIDE = ("static", "templates", "schema", "schema_bible", "readers", "checks")
# A file named by its name alone, `app.py`, is looked for by these endings.
NAMED = (".py", ".js", ".mjs", ".css", ".html", ".sql", ".sh")

# Names that are right and are not this repository's files: whose each is.
ELSEWHERE = {
    # the index's and the press's tools, run in sandboxes by build/oracle.py
    "build_srt.py", "extract_tex.py", "read_pack.py", "check_tex.py",
    # the retired study edition's
    "extracttext.py",
    # the press's own tools, where its macro table is read from
    "tools/text-verify/", "tools/text-verify/macros.py",
}
# Files the code reads where there is one, and there is none yet.
ABSENT = {
    "data/audio/ai.tsv", "data/audio/ai-files.tsv", "data/audio/ai-unsettled.tsv",   # the AI reading, not yet made
    "tests/known-cosmo-terms.tsv",                       # the chart's terms the book has not: none so far
}

SPAN = re.compile(r"`([^`\n]+)`")
FENCE = re.compile(r"^```.*?^```", re.S | re.M)
PLACEHOLDER = re.compile(r"[*<>{}$…]|NNN|\.\.\.|\bN\b")


def git(*args: str, stdin: str | None = None) -> str:
    out = subprocess.run(["git", *args], cwd=ROOT, input=stdin, capture_output=True, text=True)
    return out.stdout


def read(doc: str) -> str:
    return (ROOT / doc).read_text(encoding="utf-8")


def tokens(text: str):
    """Every word a document sets as code: its backticked spans, and the words
    of its fenced blocks."""
    for block in FENCE.findall(text):
        yield from block.split()
    for span in SPAN.findall(FENCE.sub("", text)):
        yield span.strip()
        yield from span.split()


def headings(doc: str) -> list[str]:
    return [line[3:].strip() for line in read(doc).split("\n") if line.startswith("## ")]


class Tree(unittest.TestCase):
    """What a document names is in the tree."""

    @classmethod
    def setUpClass(cls):
        cls.tracked = [f for f in git("ls-files").split("\n") if f]
        if not cls.tracked:
            raise unittest.SkipTest("not a git checkout")
        cls.names = {f.rsplit("/", 1)[-1] for f in cls.tracked}
        cls.targets = set(re.findall(r"^([a-z][a-z0-9-]*):", read("Makefile"), re.M))

    def there(self, path: str) -> bool:
        path = path.rstrip("/")
        return any(f == path or f.startswith(path + "/") for f in self.tracked)

    def inside(self, path: str) -> bool:
        path = path.rstrip("/")
        return any(f.endswith("/" + path) or ("/" + path + "/") in f for f in self.tracked)

    def ignored(self, paths: list[str]) -> set[str]:
        """Those git ignores by a rule: a master kept out of the repository
        is named rightly, there or not."""
        if not paths:
            return set()
        return set(git("check-ignore", "--stdin", stdin="\n".join(paths) + "\n").split("\n"))

    def test_every_make_target_named_is_in_the_makefile(self):
        for doc in DOCS:
            # A command begins its line or its span, or follows another: `make`
            # in a comment's sentence ("make what is missing") names no target.
            run = re.compile(r"(?:^|&&|;|\|\|)[ \t]*(?:[A-Z_]+=\S+[ \t]+)*make ([a-z][a-z0-9-]+)", re.M)
            gone = sorted({t for tok in SPAN.findall(read(doc)) + FENCE.findall(read(doc))
                           for t in run.findall(tok)} - self.targets)
            with self.subTest(doc=doc):
                self.assertEqual(gone, [], f"{doc} names make targets the Makefile has not")

    def test_every_path_named_is_in_the_tree(self):
        for doc in DOCS:
            own, rel = set(), set()
            for tok in tokens(read(doc)):
                tok = re.sub(r":\d+$", "", tok.strip("()[]\"',;:.").rstrip("."))
                if PLACEHOLDER.search(tok) or not re.fullmatch(r"[\w./@+-]+", tok) or "/" not in tok:
                    continue
                if tok.startswith(OWN):
                    own.add(tok)
                elif tok.split("/", 1)[0] in INSIDE:
                    rel.add(tok)
            missing = {p for p in own if not self.there(p)} - ABSENT - ELSEWHERE
            missing -= self.ignored(sorted(missing))
            missing |= {p for p in rel if not self.inside(p)}
            with self.subTest(doc=doc):
                self.assertEqual(sorted(missing), [], f"{doc} names paths that are not in the tree")

    def test_every_file_named_by_its_name_alone_is_somewhere(self):
        for doc in DOCS:
            missing = set()
            for tok in tokens(read(doc)):
                tok = tok.strip("()[]\"',;:.")
                if "/" in tok or PLACEHOLDER.search(tok) or not re.fullmatch(r"[\w.@+-]+", tok):
                    continue
                if tok.endswith(NAMED) and tok not in self.names and tok not in ELSEWHERE:
                    missing.add(tok)
            with self.subTest(doc=doc):
                self.assertEqual(sorted(missing), [], f"{doc} names files that no directory has")

    def test_the_front_page_s_links_and_pictures_resolve(self):
        text = read("README.md")
        for target in re.findall(r"\]\(([^)#\s]+)", text) + re.findall(r'src="([^"]+)"', text):
            if re.match(r"[a-z]+:", target):
                continue
            with self.subTest(target=target):
                self.assertTrue(self.there(target), f"README.md links {target}, which is not tracked")


class Traps(unittest.TestCase):
    """A trap keeps its number for ever, and CLAUDE.md its headline."""

    @classmethod
    def setUpClass(cls):
        cls.traps = re.findall(r"^(\d+)\. \*\*(.+?)\*\*", read("TRAPS.md"), re.M)
        cls.numbers = {n for n, _ in cls.traps}

    def test_claude_md_keeps_each_trap_s_headline(self):
        claude = read("CLAUDE.md")
        section = claude[claude.index("## 7. Traps"):claude.index("## 8. ")]
        mine = re.findall(r"^(\d+)\. (.+)$", section, re.M)
        norm = lambda s: re.sub(r"[.\s]+$", "", s.strip())
        self.assertEqual([(n, norm(h)) for n, h in mine], [(n, norm(h)) for n, h in self.traps])

    def test_every_trap_cited_is_a_trap(self):
        cite = re.compile(r"\btraps? (\d+(?:(?:, | and | to |–)\d+)*)", re.I)
        files = [f for f in git("ls-files").split("\n")
                 if f.endswith((".py", ".js", ".mjs", ".css", ".html", ".sh", ".sql", ".toml", ".md",
                                ".service", ".timer", ".nginx", ".conf")) or f == "Makefile"]
        for f in files:
            if f.startswith(("vendor/", "ChangeLog")):
                continue
            try:
                text = (ROOT / f).read_text(encoding="utf-8")
            except (UnicodeDecodeError, FileNotFoundError):
                continue
            cited = {n for run in cite.findall(text) for n in re.findall(r"\d+", run)}
            with self.subTest(file=f):
                self.assertEqual(sorted(cited - self.numbers, key=int), [], f"{f} cites traps TRAPS.md has not")


class Maps(unittest.TestCase):
    """What the documents say of each other."""

    def test_claude_md_is_as_short_as_it_says(self):
        claude = read("CLAUDE.md")
        cap = int(re.search(r"under ([\d,]+) characters", claude)[1].replace(",", ""))
        self.assertLess(len(claude), cap, "CLAUDE.md is read whole at the start of every session")

    def test_claude_md_names_the_groups_of_decisions_md_in_its_order(self):
        line = next(l for l in read("CLAUDE.md").split("\n") if l.startswith("**The groups** of"))
        named = [re.sub(r" \(.*\)$", "", g).strip().rstrip(".") for g in line.split(": ", 1)[1].split(" · ")]
        self.assertEqual(named, headings("DECISIONS.md"))

    def test_claude_md_names_the_sections_of_architecture_md(self):
        claude = read("CLAUDE.md")
        part = claude[claude.index("**The features.**"):claude.index("## 4. ")]
        named = [n for line in re.findall(r"^- (\*\*.+?)(?::|$)", part, re.M) for n in re.findall(r"\*\*(.+?)\*\*", line)]
        self.assertEqual(sorted(named), sorted(headings("ARCHITECTURE.md")))

    def test_every_section_cited_by_name_is_a_heading(self):
        cite = re.compile(r"(DECISIONS|ARCHITECTURE)\.md`?,\s+([A-Z][\w'’-]*(?:,? [A-Za-z][\w'’-]*)*)")
        heads = {d: headings(d + ".md") for d in ("DECISIONS", "ARCHITECTURE")}
        for f in git("ls-files").split("\n"):
            if not f.endswith((".py", ".js", ".mjs", ".css", ".html", ".sh", ".sql", ".toml", ".md")) \
                    or f.startswith(("vendor/", "ChangeLog", "INTEGRATION")):
                continue
            try:
                text = (ROOT / f).read_text(encoding="utf-8")
            except (UnicodeDecodeError, FileNotFoundError):
                continue
            text = re.sub(r"\s*\n\s*(?://|#|\*)?\s*", " ", text)          # a citation may run over a comment's line
            for doc, name in cite.findall(text):
                with self.subTest(file=f, cited=f"{doc}.md, {name[:40]}"):
                    self.assertTrue(any(name.startswith(h) or h.startswith(name) for h in heads[doc]),
                                    f"{f} cites {doc}.md, {name[:60]!r}, and no heading there begins so")

    def test_architecture_md_says_what_is_in_one_shape(self):
        text = read("ARCHITECTURE.md")
        self.assertEqual(re.findall(r"20\d\d-\d\d-\d\d", text), [], "a date is history: git and ChangeLog.md keep it")
        body = text.split("\n## ")[1:]
        for section in body:
            name = section.split("\n", 1)[0]
            for part in ("**Where.**", "**Must hold.**", "**Run after a change.**"):
                with self.subTest(section=name, part=part):
                    self.assertIn(part, section)

    def test_no_document_names_a_plan(self):
        """`.claude/plans/` is not in the repository, so a plan named is a
        pointer to nothing for every reader but this machine's."""
        for doc in DOCS:
            with self.subTest(doc=doc):
                self.assertEqual(re.findall(r"\.claude/plans/[\w-]+", read(doc)), [])


if __name__ == "__main__":
    unittest.main()
