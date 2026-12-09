"""What a build reads, and what only a hand-run tool does (GitHub issue 12).

`make data`, `make check`, `make test` and `make offline` read the source
repositories config.load() gives, the text, the index and the translations,
and never the two editions a copy in data/ was made from: the British Study
Edition (data/study/, data/quiz/, data/kjv/) and Tigran's Russian Synodal
Bible (data/rsb/).  Those are read by research tools alone, by hand, on the
machine that has them (Tigran, 2026-12-07 and 2026-12-09), so that a machine
without them builds the site and passes its gates.

Held by reading the code, since the editions are on this machine and a test
that ran without them here would prove nothing; the run that does prove it,
the four targets with each edition hidden from them, is in README.md.
"""

import pathlib
import re
import sys
import tomllib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build import config  # noqa: E402

ME = "tests/test_sources.py"
# What asks for an edition: its config function, the sources indexed by its
# key, or a converter run as a module (`-m tools.kjv.convert`), which is how
# make check's Bible gate and two tests read them until 2026-12-09.
ASKS = re.compile(r"""config\.(?:study|rsb)\(
                      |(?:repos|load\(\))\[\s*['"](?:study|rsb)['"]\s*\]
                      |['"]tools\.(?:kjv\.(?:convert|merge)|rsb\.convert)['"]""", re.X)
# The study edition's own reader, by the name a module imports it under, and
# its two functions that read: build/study.py keeps the module for its string
# helpers (unescaped), build/quiz.py for digest, and they read nothing.
IMPORTS = re.compile(r"from\s+(?:build)?\.{0,2}readers\s+import\s+study(?:\s+as\s+(\w+))?")


def sources(*dirs):
    for d in dirs:
        for p in sorted((ROOT / d).rglob("*.py")):
            yield p.relative_to(ROOT).as_posix(), p.read_text(encoding="utf-8")


class WhatABuildReads(unittest.TestCase):
    def test_load_gives_no_edition(self):
        with open(ROOT / "sources.toml", "rb") as fh:
            raw = tomllib.load(fh)
        self.assertIn("study", raw)
        self.assertIn("rsb", raw)
        repos = config.load()
        self.assertNotIn("study", repos)
        self.assertNotIn("rsb", repos)
        self.assertEqual(sorted(repos), ["index", "press", "ud", "uf-ru", "urantia-ru"])

    def test_the_study_edition_is_pinned(self):
        """To a commit, in full: the tools read the same text whatever is
        committed there later, and the list made of it stays its own."""
        with open(ROOT / "sources.toml", "rb") as fh:
            rev = tomllib.load(fh)["study"]["rev"]
        self.assertRegex(rev, r"^[0-9a-f]{40}$")
        from build import study
        self.assertIn(rev, study.ORIGINS.read_text(encoding="utf-8"),
                      "data/study/origins.tsv was made at the commit the edition is pinned to")

    def test_no_build_gate_or_test_asks_for_an_edition(self):
        for rel, src in sources("build", "ubsite", "offline", "tests"):
            if rel in ("build/config.py", ME):
                continue
            with self.subTest(rel):
                self.assertIsNone(ASKS.search(src), f"{rel} asks for an edition: {ASKS.search(src) and ASKS.search(src)[0]}")

    def test_nothing_of_the_build_reads_the_study_edition(self):
        for rel, src in sources("build", "ubsite", "offline"):
            if rel == "build/readers/study.py":
                continue
            names = {m[1] or "study" for m in IMPORTS.finditer(src)}
            with self.subTest(rel):
                self.assertNotRegex(src, r"from\s+(?:build)?\.{0,2}readers\.study\s+import\s+[^\n]*\bread",
                                    f"{rel} imports the study edition's reader's read")
                for name in names:
                    self.assertNotRegex(src, rf"\b{name}\.(?:read|read_paper)\(",
                                        f"{rel} calls the study edition's reader")

    def test_the_tools_that_read_an_edition_are_these(self):
        """A tool that comes to read one is a decision, and is named here."""
        asks = {"study": set(), "rsb": set()}
        for rel, src in sources("tools"):
            for key in asks:
                if re.search(rf"config\.{key}\(", src):
                    asks[key].add(rel)
        self.assertEqual(asks, {"study": {"tools/study/draft.py", "tools/kjv/convert.py"},
                                "rsb": {"tools/rsb/convert.py"}})
        # tools/kjv/merge.py reads the study edition through convert.convert().
        merge = (ROOT / "tools/kjv/merge.py").read_text(encoding="utf-8")
        self.assertTrue("from tools.kjv import convert as V" in merge and "V.convert()" in merge,
                        "tools/kjv/merge.py no longer reads the edition through convert.convert()")

    def test_the_titles_gate_reads_the_zip_the_press_tracks(self):
        """`make check` held the section titles to misc/html/ in the press's
        tree, its own extraction of the Foundation's HTML, which it does not
        track: a fresh clone has none.  It reads the zip beside it, which the
        press tracks and the build reads (foundation.ZIP), since 2026-12-09."""
        import io
        import zipfile
        from build.checks import check_titles
        for rel, src in sources("build", "offline", "ubsite"):
            with self.subTest(rel):
                self.assertNotRegex(src, r"""['"]misc['"]\s*/\s*['"]html['"]|['"]misc/html/?['"]""",
                                    f"{rel} reads the press's untracked misc/html/")
        cli = (ROOT / "build/cli.py").read_text(encoding="utf-8")
        self.assertIn("load_press_titles(srt_html)", cli)
        self.assertIn("from .foundation import ZIP as srt_zip", cli)
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("00-Front-Matter.html", '<h2 id="U9_9_0">not a paper</h2>')
            z.writestr("08-Paper041.html", '<h2 id="U41_4_0">4. Sun Density</h2>\n'
                                           '<h2 id="U41_5_0">5. Solar<br />Radiation</h2>')
            z.writestr("sub/04-Paper000.html", '<h2 id="U0_12_0">XII. The Trinities</h2>')
        self.assertEqual(check_titles.load_press_titles(data.getvalue()),
                         {(41, 4): ("Sun Density",), (41, 5): ("Solar", "Radiation"), (0, 12): ("The Trinities",)})

    def test_the_gates_and_checks_that_went_are_gone(self):
        for gone in ("build/checks/check_align.py", "build/checks/check_study.py",
                     "tools/quiz/convert.py", "tools/align_study.py"):
            self.assertFalse((ROOT / gone).exists(), gone)


if __name__ == "__main__":
    unittest.main()
