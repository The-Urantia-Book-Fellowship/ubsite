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
the four targets with each edition hidden from them, is in OPERATIONS.md.

Nor the recordings (2026-12-16): the build loads them from their lists in
data/audio/ and looks at no directory, so that a machine with none of the
13 GB builds the same database.  Held by loading them here with paths that
cannot be asked of a disk.

And the last thing a build read that no repository held, the Foundation's
Russian zip, is in one since 2026-12-17: ubsite-data, the Fellowship's private
repository, a source like the others (GitHub issue 19; tests/test_uf_manifest.py
holds its manifest).  So clones of this repository and of those config.load()
names build the site, which is what issue 12 asked.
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

    def test_a_release_is_read_from_a_repository_beside_this_one(self):
        """A zip config.load() gives lies outside this project, in a clone
        beside it, as the repositories do, and nothing of the build or of
        the tools names the directory of this one the Foundation's lay in."""
        zips = {k: r for k, r in config.load().items() if r.get("zip")}
        self.assertEqual(sorted(zips), ["uf-ru"])
        for key, repo in zips.items():
            with self.subTest(key):
                self.assertFalse(repo["path"].is_relative_to(ROOT), f"{key}: {repo['path']} is inside this repository")
                self.assertEqual(repo["path"].parent.parent.parent, ROOT.parent,
                                 f"{key}: {repo['path']} is not in a repository beside this one")
        for rel, src in sources("build", "ubsite", "offline", "tools"):
            with self.subTest(rel):
                self.assertNotRegex(src, r"""data/uf\b|['"]data['"]\s*/\s*['"]uf['"]""",
                                    f"{rel} names data/uf, where no release lies")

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


class Named:
    """A path that can be named and never asked of a disk: str() gives it,
    and it has nothing else, no glob, no stat, no is_dir, no __fspath__."""

    def __init__(self, path):
        self.path = str(path)

    def __str__(self):
        return self.path


@unittest.skipUnless((ROOT / "var" / "ub.db").exists(), "var/ub.db not built")
class TheRecordingsAreNotRead(unittest.TestCase):
    def test_the_build_loads_them_from_their_lists_with_no_disk_to_ask(self):
        """build/audio.py load_audio, on the sections and paragraphs of the
        database as built, with every reading said to be absent and each
        path, the masters' and the compact copy's, one that only str() can
        use: no problem, and the rows the database holds, to the last."""
        import sqlite3
        from unittest import mock
        from build import audio
        from build.problems import Report
        blind = {key: dict(src, present=False, path=Named(src["path"]),
                           compact=src["compact"] and dict(src["compact"], path=Named(src["compact"]["path"])))
                 for key, src in config.audio().items()}
        self.assertTrue(any(src["compact"] for src in blind.values()))
        con = sqlite3.connect(":memory:", uri=True)
        con.execute("ATTACH DATABASE ? AS built", (f"file:{ROOT / 'var' / 'ub.db'}?mode=ro",))
        for t in ("section", "paragraph", "translation"):
            con.execute(f"CREATE TABLE {t} AS SELECT * FROM built.{t}")
        con.executescript((ROOT / "build" / "schema" / "005_audio.sql").read_text(encoding="utf-8"))
        report = Report()
        with mock.patch.object(config, "audio", return_value=blind):
            audio.load_audio(con, report)
        self.assertEqual([str(p) for p in report.blocking], [])
        for t in ("audio_source", "audio_file", "audio_compact", "audio_segment", "audio_unread"):
            with self.subTest(t):
                mine = con.execute(f"SELECT * FROM main.{t}").fetchall()
                self.assertTrue(mine, t)
                self.assertEqual(sorted(mine, key=repr),
                                 sorted(con.execute(f"SELECT * FROM built.{t}").fetchall(), key=repr))


SCRIPT = """\
import glob, os
TEXDIR = "../as-the-index-knows-it/tex"
OUT = "data/srt.jsonl"
files = sorted(glob.glob(os.path.join(TEXDIR, "p[0-9][0-9][0-9].tex")))
with open(OUT, "w", encoding="utf-8") as f:
    f.write("".join(open(x, encoding="utf-8").read() for x in files))
"""


class ThePressUnderAnyName(unittest.TestCase):
    """build/oracle.py build_srt: the index's build_srt.py reads the press at
    "../<a name>/tex", a constant of its own, and the press's directory need
    not have that name on the machine that builds: on GitHub the repository is
    urantia-uversa-press.  The link the script reads through is made under the
    name the script gives (2026-12-09)."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name) / "ubsite"
        self.index = pathlib.Path(self.tmp.name) / "index"
        self.press = pathlib.Path(self.tmp.name) / "cloned-under-another-name"
        (self.root / "var").mkdir(parents=True)
        self.index.mkdir()
        (self.press / "tex").mkdir(parents=True)
        (self.press / "tex" / "p000.tex").write_text("the Foreword\n", encoding="utf-8")
        self.script = self.index / "build_srt.py"
        self.script.write_text(SCRIPT, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def build(self):
        from unittest import mock
        from build import oracle
        from build.problems import Report
        report = Report()
        with mock.patch.object(oracle, "ROOT", self.root):
            made = oracle.build_srt({"index": {"path": self.index}, "press": {"path": self.press}}, report)
        return made, sorted({p.code for p in report.problems})

    def test_the_script_finds_the_press_whatever_its_directory_is_called(self):
        made, codes = self.build()
        self.assertEqual(codes, [])
        self.assertEqual(made, self.root / "var" / "oracle" / "data" / "srt.jsonl")
        self.assertEqual(made.read_text(encoding="utf-8"), "the Foreword\n")
        link = self.root / "var" / "as-the-index-knows-it"
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), self.press.resolve())
        self.assertFalse((self.root / "var" / self.press.name).exists(), "no link under the directory's own name")
        # and again, over the link of the run before
        self.assertEqual(self.build()[1], [])

    def test_a_script_whose_texdir_is_not_understood_is_refused(self):
        for bad in (SCRIPT.replace('TEXDIR = "../as-the-index-knows-it/tex"', "TEXDIR = find_the_press()"),
                    SCRIPT.replace("../as-the-index-knows-it/tex", "../../elsewhere/press/tex"),
                    SCRIPT.replace("../as-the-index-knows-it/tex", "../as-the-index-knows-it/src"),
                    SCRIPT.replace("../as-the-index-knows-it/tex", "/an/absolute/path/tex"),
                    SCRIPT.replace("../as-the-index-knows-it/tex", "../../tex"),
                    SCRIPT + 'TEXDIR = "../a-second/tex"\n',
                    SCRIPT.replace("TEXDIR", "TEX_DIR")):
            with self.subTest(bad=bad[:60]):
                self.script.write_text(bad, encoding="utf-8")
                made, codes = self.build()
                self.assertEqual((made, codes), (None, ["oracle-texdir"]))
                self.assertEqual(sorted(p.name for p in (self.root / "var").iterdir()), [], "nothing made, nothing linked")

    def test_what_is_in_the_way_is_left_alone(self):
        """A file or a directory of that name under var/ is no link of ours:
        it is not removed, and the oracle fails saying so."""
        kept = self.root / "var" / "as-the-index-knows-it"
        kept.mkdir()
        (kept / "something.db").write_text("kept", encoding="utf-8")
        made, codes = self.build()
        self.assertEqual((made, codes), (None, ["oracle-build-failed"]))
        self.assertEqual((kept / "something.db").read_text(encoding="utf-8"), "kept")

    def test_the_real_script_is_understood(self):
        """The index's own build_srt.py, where it is on this machine."""
        from build import oracle
        from build.problems import Report
        script = config.load()["index"]["path"] / "build_srt.py"
        if not script.exists():
            self.skipTest("no index here")
        report = Report()
        self.assertTrue(oracle.press_as(script, report))
        self.assertEqual(report.problems, [])


if __name__ == "__main__":
    unittest.main()
