"""ChangeLog.md: what changed, for readers and for developers, in one file.

Its entries for readers are the site's What's new (offline/news.py), so the
file must read as What's new reads it; a release is a version in it and a tag
`vX.Y.Z` on main, each with the other (Tigran, 2026-10-18).  The whole file was
also the page /changelog until 2026-12-04, when What's new? was found enough,
the file being public with the source: the address sends a reader there.
"""

import pathlib
import re
import sqlite3
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from offline import news  # noqa: E402
from build import changelog  # noqa: E402
from test_appendix_pages import DB, get  # noqa: E402

CHANGELOG = changelog.CHANGELOG

RE_VERSION = re.compile(r"^## \[(Unreleased|(\d+)\.(\d+)\.(\d+))\](?: - (\d{4}-\d\d-\d\d))?$")


class ChangeLog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = news.CHANGELOG.read_text(encoding="utf-8")
        cls.lines = cls.text.splitlines()

    def test_news_can_read_it(self):
        news.entries(self.text)   # raises on what What's new could not show

    def test_versions(self):
        versions = [RE_VERSION.match(l) for l in self.lines if l.startswith("## [")]
        self.assertTrue(all(versions), "a version heading out of form")
        self.assertEqual(versions[0][1], "Unreleased")
        self.assertIsNone(versions[0][5], "Unreleased has no date")
        released = [(tuple(map(int, m.group(2, 3, 4))), m[5]) for m in versions[1:]]
        self.assertTrue(all(d for _, d in released), "a release without its date")
        self.assertEqual(released, sorted(released, reverse=True), "versions not newest first")
        self.assertEqual(len({v for v, _ in released}), len(released))
        try:
            tags = subprocess.run(["git", "-C", str(ROOT), "tag", "--list", "v*"],
                                  capture_output=True, text=True, check=True).stdout.split()
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("no git")
        self.assertEqual(sorted(f"v{a}.{b}.{c}" for (a, b, c), _ in released), sorted(tags))

    def test_entries_newest_first(self):
        # "The newest is at the top", under each heading of a version too, as
        # What's new lists them: no entry was written after the one above it.
        # A line not yet committed is the newest; the lines of one commit keep
        # the order they were written in.  /changelog showed Unreleased oldest
        # first, being the file as written (Tigran, 2026-10-18).
        when = changelog.written()
        if not when:
            self.skipTest("no git")
        under = {}
        for x in changelog.parse(self.text):
            if x.kind == "entry" and x.version:
                t = when[x.line].timestamp() if x.line in when else float("inf")
                under.setdefault((x.version, x.heading), []).append((x.line, t))
        for (version, heading), es in under.items():
            for (_, above), (line, t) in zip(es, es[1:]):
                self.assertGreaterEqual(above, t, f"ChangeLog.md:{line}, under {version} › {heading},"
                                                  " is newer than the entry above it")

    def test_one_line_to_a_paragraph(self):
        # Read full width (Obsidian, MarkText): never wrapped by hand.
        for i in range(1, len(self.lines)):
            a, b = self.lines[i - 1], self.lines[i]
            if a.strip() and b.strip() and not a.startswith("#") and not b.startswith("- "):
                self.fail(f"ChangeLog.md:{i + 1} continues the line before it")

    def test_whats_new_is_the_entries_for_readers(self):
        n = news.news()
        if not n["items"]:
            self.skipTest("no git")
        ours = {w for _, w in news.entries(self.text)}
        for x in n["items"]:
            self.assertEqual(set(x), {"t", "d", "s"})
        # Never what is for developers, nor where the file began.
        beyond = [l[2:].strip() for l in self.lines if l.startswith("- ")]
        self.assertFalse({x["s"] for x in n["items"]} & (set(beyond) - ours))


class Parse(unittest.TestCase):
    """What What's new reads of the file, and what it refuses."""

    def test_every_line_is_parsed(self):
        # Every non-blank line is a block: none is dropped unseen.
        text = CHANGELOG.read_text(encoding="utf-8")
        seen = {x.line for x in changelog.parse(text)}
        for i, l in enumerate(text.splitlines(), 1):
            if l.strip():
                self.assertIn(i, seen, f"ChangeLog.md:{i} is not parsed")

    def test_refuses_what_it_cannot_place(self):
        for text in ("## [Unreleased]\n\n- an entry under no heading\n",
                     "## [Unreleased]\n\n### Changed\n\nA paragraph in a version.\n",
                     "## [Unreleased]\n\n### Improved\n\n- not a heading of Keep a Changelog\n",
                     "## [Unreleased]\n\n### Fixed\n\n- Markdown for readers: `code`\n",
                     "## Began\n\n- an entry above every heading\n"):
            with self.assertRaises(ValueError, msg=text):
                changelog.parse(text)


@unittest.skipUnless(DB.exists(), "var/ub.db not built")
class Gone(unittest.TestCase):
    """The page /changelog, gone on 2026-12-04 (Tigran): its address sends a
    reader to the file on GitHub, from the server and from the offline copy
    alike (offline/check.py), and nothing links it."""

    def test_the_address_goes_to_github(self):
        from ubsite.app import CHANGELOG as URL
        self.assertEqual(URL, "https://github.com/The-Urantia-Book-Fellowship/ubsite/blob/main/ChangeLog.md")
        status, headers, _ = get("/changelog")
        self.assertEqual(status, 301)
        self.assertEqual(dict(headers)["location"], URL)
        core = (ROOT / "ubsite" / "static" / "offline-core.js").read_text(encoding="utf-8")
        self.assertIn(f"if (path === '/changelog') return {{ res: redirect('{URL}', 301) }};", core)

    def test_no_table_and_no_page(self):
        with sqlite3.connect(DB) as con:
            self.assertFalse(con.execute("SELECT 1 FROM sqlite_master WHERE name='changelog'").fetchone())
        self.assertFalse((ROOT / "ubsite" / "templates" / "changelog.html").exists())
        for url in ("/", "/101:4", "/help", "/privacy"):
            self.assertNotIn('href="/changelog"', get(url)[2], url)


if __name__ == "__main__":
    unittest.main()
