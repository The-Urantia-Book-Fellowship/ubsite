"""Matthew Block's lists and the library's map, data/block/ (GitHub issue 12).

A build reads two lists there, and both are committed: MANIFEST.tsv, his
charts by address and SHA-256, which a reviewed paper's notes are held to, and
LIBRARY.tsv, the works checked in Tigran's own copies that a reader who has
not logged in to his library can open, which the Bibliography links.  A third
is committed as the review's record, originals/MANIFEST.tsv: the works
downloaded to check a note against, each with its address.

What the lists name is not committed: the charts, the works, and the full
record of the library's map, originals/LIBRARY.tsv, of which the committed map
is the public lines.  So a clone builds and passes the gates with the lists
alone (Tigran, 2026-12-07 and 2026-12-09).  The tests of the lists run
anywhere; the tests of the files run where the files are, and say so where
they are not.
"""

import csv
import datetime
import pathlib
import re
import subprocess
import sys
import tomllib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build import config, study  # noqa: E402
from build.problems import Report  # noqa: E402
from tools.block import library  # noqa: E402

HERE = ROOT / "data" / "block"
CHARTS = HERE / "MANIFEST.tsv"
MAP = HERE / "LIBRARY.tsv"
WORKS = HERE / "originals" / "MANIFEST.tsv"
RECORD = HERE / "originals" / "LIBRARY.tsv"
COMMITTED = ("data/block/README.md", "data/block/MANIFEST.tsv", "data/block/LIBRARY.tsv",
             "data/block/originals/README.md", "data/block/originals/MANIFEST.tsv")
SHA = re.compile(r"[0-9a-f]{64}")
CHART = re.compile(r"https://urantiabooksources\.com/wp-content/uploads/(\d{4})/(\d{2})/(\d{3})\.pdf")
OLD = "block-" + "sources"          # the directory beside the repository, until 2026-12-09


def rows(path: pathlib.Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE))


def header(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8").split("\n", 1)[0]


def sources() -> set[str]:
    """Every key a reviewed paper's file gives a work."""
    out = set()
    for f in sorted(study.DATA.glob("[0-9][0-9][0-9].toml")):
        out |= {s["key"] for s in tomllib.loads(f.read_text(encoding="utf-8")).get("source", [])}
    return out


class TheLists(unittest.TestCase):
    """What is committed, on any machine."""

    def test_the_build_reads_them_here(self):
        with open(ROOT / "sources.toml", "rb") as fh:
            self.assertEqual(tomllib.load(fh)["block"]["path"], "data/block")
        b = config.block()
        self.assertEqual(b["path"], HERE.resolve())
        self.assertEqual(b["manifest"], CHARTS.resolve())
        self.assertEqual(len(b["charts"]), len(rows(CHARTS)))
        self.assertEqual(b["library"], rows(MAP))
        self.assertRegex(b["sha256"], SHA)
        self.assertRegex(b["library_sha256"], SHA)

    def test_the_charts_list(self):
        """A line to a chart, in the order of the papers: its address, which
        is its version, carries the paper and the month it was uploaded."""
        self.assertEqual(header(CHARTS), "paper\turl\tuploaded\tlast_modified\tbytes\tsha256")
        got = rows(CHARTS)
        self.assertEqual([r["paper"] for r in got], sorted({r["paper"] for r in got}), "a paper once, in order")
        for r in got:
            with self.subTest(paper=r["paper"]):
                m = CHART.fullmatch(r["url"])
                self.assertTrue(m, r["url"])
                self.assertEqual(m[3], r["paper"])
                self.assertLessEqual(int(r["paper"]), 196)
                self.assertEqual(r["uploaded"], f"{m[1]}-{m[2]}")
                self.assertGreater(int(r["bytes"]), 0)
                self.assertRegex(r["sha256"], SHA)

    def test_the_map_holds_only_what_a_reader_can_open(self):
        """Every line `public` yes, and each to its form: its key once and its
        page the library's for its file (build/study.py library_form).  A work
        the library does not show without a login has no line here."""
        self.assertEqual(header(MAP), "key\tfile\turl\tpublic\tfrom\tchecked\tbytes\tsha256\twhere")
        got = rows(MAP)
        report = Report()
        self.assertEqual(study.library_form(got, "data/block/LIBRARY.tsv", report), got)
        self.assertEqual(report.problems, [])
        self.assertEqual({r["public"] for r in got}, {"yes"})
        for r in got:
            with self.subTest(key=r["key"]):
                datetime.date.fromisoformat(r["checked"])
                self.assertGreater(int(r["bytes"]), 0)
                self.assertRegex(r["sha256"], SHA)

    def test_the_works_list(self):
        """A line to a file kept in originals/: the address it was downloaded
        from, the day, its size and its SHA-256."""
        self.assertEqual(header(WORKS), "key\tfile\turl\tfrom\tfetched\tbytes\tsha256\twhere")
        got = rows(WORKS)
        self.assertEqual(len({r["file"] for r in got}), len(got), "a file once")
        for r in got:
            with self.subTest(file=r["file"]):
                self.assertNotIn("/", r["file"])
                self.assertTrue(r["url"].startswith("https://"), r["url"])
                datetime.date.fromisoformat(r["fetched"])
                self.assertGreater(int(r["bytes"]), 0)
                self.assertRegex(r["sha256"], SHA)
                self.assertTrue(r["from"] and r["where"])

    def test_every_work_listed_is_a_source_of_the_notes(self):
        """By the key the notes cite it by; a file a note cites that is no
        source of the Bibliography has `-`.  And a work is in one list: it was
        downloaded, or it was read in Tigran's copy."""
        known = sources()
        mapped = {r["key"] for r in rows(MAP)}
        fetched = {r["key"] for r in rows(WORKS)} - {"-"}
        self.assertEqual(sorted(mapped - known), [])
        self.assertEqual(sorted(fetched - known), [])
        self.assertEqual(sorted(mapped & fetched), [])

    def test_git_keeps_the_lists_and_nothing_else_of_it(self):
        """The charts are Block's and the works their publishers'; the record
        names what the library keeps behind a login.  Whatever else is put in
        the directory is ignored with them."""
        if not (ROOT / ".git").exists():
            self.skipTest("no repository here")

        def ignored(rel: str) -> bool:
            return subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", rel]).returncode == 0

        for rel in COMMITTED:
            with self.subTest(rel):
                self.assertTrue((ROOT / rel).is_file(), rel)
                self.assertFalse(ignored(rel), f"{rel} is ignored")
        for rel in ("data/block/000.pdf", "data/block/196.pdf", "data/block/anything-else",
                    "data/block/originals/LIBRARY.tsv", "data/block/originals/a-work.pdf",
                    "data/block/originals/anything-else"):
            with self.subTest(rel):
                self.assertTrue(ignored(rel), f"{rel} is not ignored")

    def test_a_host_is_sent_none_of_it(self):
        """rsync sends what git ignores unless it is told not to, and a host
        reads nothing here; and what is deployed was built from lists that are
        committed."""
        sh = (ROOT / "deploy" / "deploy.sh").read_text(encoding="utf-8")
        excludes = sh[sh.index("EXCLUDES=("):sh.index('NEXT="$DEST.next"')]
        self.assertIn("--exclude 'data/block/'", excludes)
        self.assertIn('git status --porcelain -- data/block', sh)

    def test_nothing_names_the_directory_it_was(self):
        for d in ("build", "ubsite", "offline", "tools", "tests", "deploy"):
            for p in sorted((ROOT / d).rglob("*")):
                if p.suffix not in (".py", ".sh", ".js", ".html", ".toml", ".md", ".sql") or "__pycache__" in p.parts:
                    continue
                with self.subTest(p.relative_to(ROOT).as_posix()):
                    self.assertNotIn(OLD, p.read_text(encoding="utf-8"))
        self.assertNotIn(OLD, (ROOT / "sources.toml").read_text(encoding="utf-8"))


class TheFiles(unittest.TestCase):
    """What the lists name, where it is: on the machine the notes are reviewed on."""

    def test_the_map_is_the_record_s_public_lines(self):
        if not RECORD.is_file():
            self.skipTest("the full record of the library's map is not on this machine")
        self.assertEqual(MAP.read_text(encoding="utf-8"), library.public(RECORD.read_text(encoding="utf-8")),
                         "python -m tools.block.library --write, review, commit")

    def test_the_record_holds_to_its_form(self):
        if not RECORD.is_file():
            self.skipTest("the full record of the library's map is not on this machine")
        self.assertEqual(header(RECORD), header(MAP))
        got = rows(RECORD)
        report = Report()
        self.assertEqual(study.library_form(got, "data/block/originals/LIBRARY.tsv", report), got)
        self.assertEqual(report.problems, [])
        self.assertEqual(sorted({r["key"] for r in got} - sources()), [])
        self.assertEqual(sorted({r["key"] for r in got} & {r["key"] for r in rows(WORKS)}), [])

    def test_each_work_is_its_line_s(self):
        """By its size, which is cheap: 840 MB are not hashed at every run."""
        kept = {p.name for p in WORKS.parent.iterdir()} - {"README.md", "MANIFEST.tsv", "LIBRARY.tsv"}
        if not kept:
            self.skipTest("the works are not on this machine")
        got = rows(WORKS)
        self.assertEqual(sorted(kept), sorted(r["file"] for r in got))
        for r in got:
            with self.subTest(file=r["file"]):
                self.assertEqual((WORKS.parent / r["file"]).stat().st_size, int(r["bytes"]))

    def test_each_chart_is_its_line_s(self):
        kept = {p.name for p in HERE.glob("[0-9][0-9][0-9].pdf")}
        if not kept:
            self.skipTest("the charts are not on this machine")
        got = {r["paper"] + ".pdf": r for r in rows(CHARTS)}
        self.assertEqual(sorted(kept - set(got)), [], "a chart the list does not name")
        for name in sorted(kept):
            with self.subTest(chart=name):
                self.assertEqual((HERE / name).stat().st_size, int(got[name]["bytes"]))


if __name__ == "__main__":
    unittest.main()
