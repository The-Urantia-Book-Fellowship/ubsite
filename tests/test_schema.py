"""The schema's number names the shape of ub.db, and is raised when it changes.

Every database carries a number for its shape (build.schema_version): which
tables it has, and which columns each (build/db.py SCHEMA_VERSION, shape()).
Whatever reads ub.db by its tables reads a shape, the app first; a published
build's manifest carries the number (tools/builds.py), so that a host can
refuse a build its code cannot read, and /healthz is not ok on a database of
another number than the app's (GitHub issue 19; Tigran, 2026-12-17).

A number nothing held would be raised when somebody remembered.  So the shape
is a digest, recorded beside the number in verify/expectations.toml [schema],
`make check` holds the built database to both, and this holds the pair to the
last commit's: another shape needs a greater number, and the same shape the
same.  An index is no part of it, nor a comment: neither changes what a
reader of the tables must do.
"""

import pathlib
import sqlite3
import subprocess
import sys
import tomllib
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build import db  # noqa: E402

DB = ROOT / "var" / "ub.db"


def expected(text: str | None = None) -> dict | None:
    if text is None:
        text = (ROOT / "verify" / "expectations.toml").read_text(encoding="utf-8")
    return tomllib.loads(text).get("schema")


class Shape(unittest.TestCase):
    def made(self, *sql: str) -> str:
        con = sqlite3.connect(":memory:")
        for s in sql:
            con.execute(s)
        return db.shape(con)

    def test_it_is_the_tables_and_their_columns(self):
        base = self.made("CREATE TABLE a (x INTEGER NOT NULL, y TEXT)", "CREATE TABLE b (k TEXT PRIMARY KEY)")
        self.assertRegex(base, r"^[0-9a-f]{64}$")
        for what, sql in (
                ("a column more", ["CREATE TABLE a (x INTEGER NOT NULL, y TEXT, z TEXT)", "CREATE TABLE b (k TEXT PRIMARY KEY)"]),
                ("a column of another name", ["CREATE TABLE a (x INTEGER NOT NULL, w TEXT)", "CREATE TABLE b (k TEXT PRIMARY KEY)"]),
                ("a column of another type", ["CREATE TABLE a (x INTEGER NOT NULL, y INTEGER)", "CREATE TABLE b (k TEXT PRIMARY KEY)"]),
                ("a column that may be null", ["CREATE TABLE a (x INTEGER, y TEXT)", "CREATE TABLE b (k TEXT PRIMARY KEY)"]),
                ("another key", ["CREATE TABLE a (x INTEGER NOT NULL, y TEXT)", "CREATE TABLE b (k TEXT)"]),
                ("a table more", ["CREATE TABLE a (x INTEGER NOT NULL, y TEXT)", "CREATE TABLE b (k TEXT PRIMARY KEY)",
                                  "CREATE TABLE c (n)"]),
                ("a table of another name", ["CREATE TABLE a (x INTEGER NOT NULL, y TEXT)", "CREATE TABLE bb (k TEXT PRIMARY KEY)"])):
            with self.subTest(what):
                self.assertNotEqual(self.made(*sql), base)

    def test_an_index_a_comment_and_the_order_of_making_are_no_part_of_it(self):
        base = self.made("CREATE TABLE a (x INTEGER NOT NULL, y TEXT)", "CREATE TABLE b (k TEXT PRIMARY KEY)")
        self.assertEqual(self.made("CREATE TABLE b (k TEXT PRIMARY KEY)",
                                   "CREATE TABLE a (\n  x INTEGER NOT NULL,   -- told here\n  y TEXT\n)",
                                   "CREATE INDEX a_y ON a (y)"), base)

    def test_a_search_table_is_its_own_columns_and_not_what_sqlite_keeps_under_it(self):
        fts = self.made("CREATE VIRTUAL TABLE f USING fts5(title, body)")
        self.assertEqual(self.made("CREATE VIRTUAL TABLE f USING fts5(title, body, tokenize = 'porter')"), fts)
        self.assertNotEqual(self.made("CREATE VIRTUAL TABLE f USING fts5(title, body, more)"), fts)
        self.assertNotEqual(self.made("CREATE TABLE f (title, body)"), fts)
        con = sqlite3.connect(":memory:")
        con.execute("CREATE VIRTUAL TABLE f USING fts5(title, body)")
        con.execute("CREATE TABLE f_notes (n)")                 # a table of ours whose name only begins so
        self.assertEqual([t[0] for t in db.described(con)], ["f", "f_notes"])


class Held(unittest.TestCase):
    def test_the_three_places_say_one_number(self):
        from ubsite import app
        self.assertEqual(expected()["version"], db.SCHEMA_VERSION)
        self.assertEqual(app.SCHEMA, db.SCHEMA_VERSION)
        cli = (ROOT / "build" / "cli.py").read_text(encoding="utf-8")
        self.assertIn('"INSERT INTO build VALUES (1, ?, ?, 0)"', cli)
        self.assertIn("db.SCHEMA_VERSION", cli)

    def test_the_built_database_is_of_that_number_and_that_shape(self):
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        self.assertEqual(con.execute("SELECT schema_version FROM build").fetchone()[0], db.SCHEMA_VERSION)
        self.assertEqual(db.shape(con), expected()["shape"],
                         "the shape of ub.db has changed: raise build/db.py SCHEMA_VERSION and ubsite/app.py SCHEMA,"
                         " and record the number and the new shape in verify/expectations.toml [schema]")

    def test_against_the_last_commit(self):
        """Another shape than the last commit's needs a greater number; the
        same shape keeps its number."""
        out = subprocess.run(["git", "-C", str(ROOT), "show", "HEAD:verify/expectations.toml"],
                             capture_output=True, text=True, encoding="utf-8")
        then = expected(out.stdout) if out.returncode == 0 else None
        if then is None:
            self.skipTest("the last commit records no shape")
        now = expected()
        if now["shape"] == then["shape"]:
            self.assertEqual(now["version"], then["version"], "the shape is the last commit's, and the number is not")
        else:
            self.assertGreater(now["version"], then["version"], "the shape changed, and the number was not raised")

    def test_healthz_is_not_ok_on_a_database_of_another_number(self):
        from ubsite import app
        got = app.healthz()
        self.assertEqual((got["ok"], got["schema"]), (True, db.SCHEMA_VERSION))
        self.assertEqual(got["python"], "%d.%d.%d" % sys.version_info[:3])   # held to the build's pin (tools/host.py)
        with mock.patch.object(app, "SCHEMA", db.SCHEMA_VERSION + 1):
            got = app.healthz()
        self.assertEqual((got["ok"], got["schema"], got["paragraphs"]), (False, db.SCHEMA_VERSION, 14586))


if __name__ == "__main__":
    unittest.main()
