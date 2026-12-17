"""The Foundation's releases lie in ubsite-data, each as its manifest names it.

The zips are in the Fellowship's private repository, ubsite-data, cloned
beside this one (sources.toml; GitHub issues 12 and 19), never in this one,
which is public, the Foundation's permission being to show the text.  Each has
its line in uf/MANIFEST.tsv there: its name, digest and text id, the day it was
downloaded and its address.  sources.toml holds the build to the same digest
and id, and the two must not drift apart unnoticed.  That repository has no
code and no tests of its own, so its manifest is held to its zips here too.

Until 2026-12-17 the zips lay in this repository's data/uf/, ignored by git,
with the manifest beside them, and only one machine could build.
"""

import csv
import hashlib
import pathlib
import subprocess
import sys
import tomllib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build.readers import _io  # noqa: E402

STORE = "../ubsite-data/uf"


class Manifest(unittest.TestCase):
    def setUp(self):
        with open(ROOT / "sources.toml", "rb") as f:
            self.sources = {k: v for k, v in tomllib.load(f).items() if isinstance(v, dict) and "zip" in v}
        self.uf = (ROOT / STORE).resolve()
        rows = list(csv.DictReader(_io.read_text(self.uf / "MANIFEST.tsv").splitlines(), delimiter="\t"))
        self.manifest = {r["file"]: r for r in rows}
        self.assertEqual(len(rows), len(self.manifest), "a zip is listed twice")

    def test_every_zip_read_is_in_the_store_and_in_its_manifest(self):
        self.assertTrue(self.sources, "sources.toml names no zip")
        for key, cfg in self.sources.items():
            path = pathlib.PurePosixPath(cfg["zip"])
            self.assertEqual(path.parent.as_posix(), STORE, f"{key}: the zip lies outside ubsite-data's uf/")
            self.assertIn(path.name, self.manifest, f"{key}: {path.name} is not in ubsite-data's uf/MANIFEST.tsv")
            row = self.manifest[path.name]
            self.assertEqual(row["sha256"], cfg["sha256"], f"{key}: the manifest's digest is not sources.toml's")
            self.assertEqual(row["text_id"], cfg["text_id"], f"{key}: the manifest's text id is not sources.toml's")

    def test_the_manifest_names_the_zips_there_each_by_its_own_bytes(self):
        """Every line, read or not: a release the site has left stays there,
        since a build names the one it was made from."""
        there = {p.name for p in self.uf.glob("*.zip")}
        self.assertEqual(set(self.manifest), there, "the manifest and the zips beside it are not the same list")
        for name, row in self.manifest.items():
            with self.subTest(name):
                self.assertEqual(hashlib.sha256(_io.read_bytes(self.uf / name)).hexdigest(), row["sha256"],
                                 "the zip is not the bytes its line names")
                self.assertRegex(row["text_id"], r"^UF-[A-Z]{3}-\d{3}-\d{4}-[\d.]+$")
                self.assertRegex(row["downloaded"], r"^\d{4}-\d{2}-\d{2}$")
                self.assertTrue(row["from"].startswith("https://"), "where it came from is not an address")

    def test_no_release_lies_in_this_repository(self):
        """Not tracked, which would publish it, and not left in the checkout
        either, where no rule ignores it any longer."""
        tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True).stdout.split("\0")
        named = {pathlib.PurePosixPath(c["zip"]).name for c in self.sources.values()} | set(self.manifest)
        self.assertEqual([f for f in tracked if f.startswith("data/uf/") or f.rsplit("/", 1)[-1] in named], [],
                         "a release of the Foundation's is tracked here")
        self.assertEqual(sorted(p.name for p in (ROOT / "data" / "uf").glob("*.zip")), [],
                         "a zip lies in data/uf/: it is in ubsite-data now, and this copy is to be removed")


if __name__ == "__main__":
    unittest.main()
