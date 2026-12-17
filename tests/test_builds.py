"""A build as it is published and fetched: its manifest, what refuses it, and
the way there and back.

tools/builds.py publishes a build as a release of ubsite-data (GitHub issue
19): the three databases, the offline copy and a manifest that says which
commit of this repository and of each source made it.  Held here, on trees,
repositories and databases made in a temporary directory: that the manifest
is of the build's files alone, with nothing of the machine in it; that a
build nobody else could make again is refused, before it is built and again
after; that the one command builds, asks again and only then sends; and the
journey, against the stand-in for GitHub that tests/test_packs.py uses too
(tests/fake_github.py).
"""

import hashlib
import io
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import types
import unittest
from unittest import mock

from fake_github import REPO, Fake

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build import config  # noqa: E402
from tools import builds, ubsite_data  # noqa: E402
from tools.audio import packs  # noqa: E402

WHO = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
QUIET = lambda *a, **k: None  # noqa: E731


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# git, repository, commit and built are tests/test_host.py's too, which
# imports them from here (trap 98): a change to one is a change to both.

def git(at, *args) -> str:
    return subprocess.run(["git", "-C", str(at), *args], check=True, capture_output=True, text=True,
                          env={**os.environ, **WHO}).stdout.strip()


def repository(t: pathlib.Path, name: str, files: dict) -> pathlib.Path:
    """A repository with an origin beside it, its one commit pushed."""
    origin, work = t / f"{name}.git", t / name
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True, capture_output=True)
    git(work, "checkout", "-q", "-b", "main")
    commit(work, files, push=True)
    return work


def commit(work: pathlib.Path, files: dict, push: bool = False) -> str:
    for name, body in files.items():
        (work / name).parent.mkdir(parents=True, exist_ok=True)
        (work / name).write_bytes(body if isinstance(body, bytes) else body.encode())
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "a commit")
    if push:
        git(work, "push", "-q", "origin", "main")
    return git(work, "rev-parse", "HEAD")


def built(root: pathlib.Path, at: str = "2026-12-17T11:52:39", sources=None) -> None:
    """A build in root/var: the three databases, as little of each as a
    manifest reads, and an offline copy of two chunks."""
    var = root / "var"
    (var / "offline" / "c").mkdir(parents=True, exist_ok=True)
    for name in ("ub.db", "embed.db", "bible.db"):
        (var / name).unlink(missing_ok=True)
    con = sqlite3.connect(var / "ub.db")
    con.executescript("CREATE TABLE build (id INTEGER, built_at TEXT, schema_version INTEGER, degraded INTEGER);"
                      "CREATE TABLE stat (key TEXT, value);"
                      "CREATE TABLE build_source (repo TEXT, commit_id TEXT, dirty INTEGER, rev TEXT,"
                      " committed_at TEXT, commit_url TEXT);")
    con.execute("INSERT INTO build VALUES (1, ?, 3, 0)", (at,))
    con.executemany("INSERT INTO stat VALUES (?, ?)", [("paragraphs", 14586), ("text_version", 9)])
    con.executemany("INSERT INTO build_source VALUES (?, ?, ?, 'HEAD', '2026-12-08', ?)",
                    sources or [("index", "a" * 40, 0, "https://example.invalid/index/commit/" + "a" * 40)])
    con.commit()
    con.close()
    con = sqlite3.connect(var / "embed.db")
    con.execute("CREATE TABLE embed_meta (key TEXT, value)")
    con.executemany("INSERT INTO embed_meta VALUES (?, ?)", [("model", "some/model"), ("rev", "r1"), ("dim", "1024"),
                                                              ("n", "52519"), ("recipe", "1"), ("probe", "x")])
    con.commit()
    con.close()
    con = sqlite3.connect(var / "bible.db")
    con.execute("CREATE TABLE bible_meta (key TEXT, value)")
    con.execute("INSERT INTO bible_meta VALUES ('data', 'd1')")
    con.commit()
    con.close()
    (var / "offline" / "c" / "bbbb").write_bytes(b"chunk b" * 100)
    (var / "offline" / "c" / "aaaa").write_bytes(b"chunk a" * 300)
    (var / "offline" / "manifest.json").write_text(json.dumps({"format": 2, "build": "c0ffee", "chunks": []}))
    (var / "offline" / "expect.json").write_text("{}")
    (root / ".python-version").write_text("3.12\n")


CODE = {"repo": "https://github.com/someone/site", "commit": "c" * 40, "date": "2026-12-17"}


class Temporary(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = pathlib.Path(tmp.name)


class TheManifest(Temporary):
    def setUp(self):
        super().setUp()
        self.root = self.t / "site"
        self.root.mkdir()
        built(self.root)
        self.m, self.tar = builds.manifest(self.root, CODE, {"mh": "recordings-1"})

    def test_it_says_what_the_build_is_from_its_files_alone(self):
        m = self.m
        self.assertEqual((m["format"], m["build"], m["built_at"], m["schema"], m["text_version"]),
                         (1, "build-20261217T115239", "2026-12-17T11:52:39", 3, 9))
        self.assertEqual(m["code"], CODE)
        self.assertEqual(m["sources"], {"index": {"commit": "a" * 40, "date": "2026-12-08",
                                                  "url": "https://example.invalid/index/commit/" + "a" * 40}})
        self.assertEqual(m["counts"], {"paragraphs": 14586, "text_version": 9})
        self.assertEqual(m["embed"], {"model": "some/model", "rev": "r1", "dim": 1024, "units": 52519, "recipe": 1})
        self.assertEqual((m["bible"], m["offline"], m["recordings"], m["python"]),
                         ({"data": "d1"}, {"build": "c0ffee", "format": 2}, {"mh": "recordings-1"}, "3.12"))

    def test_each_file_is_named_with_its_place_its_size_and_its_sha256(self):
        self.assertEqual([(f["name"], f["to"]) for f in self.m["files"]],
                         [("ub.db", "var/ub.db"), ("bible.db", "var/bible.db"), ("embed.db", "var/embed.db"),
                          ("offline.tar", "var/offline/")])
        for f in self.m["files"][:3]:
            data = (self.root / f["to"]).read_bytes()
            self.assertEqual((f["bytes"], f["sha256"]), (len(data), sha(data)))
        self.assertEqual((self.m["files"][3]["bytes"], self.m["files"][3]["sha256"]), (len(self.tar), sha(self.tar)))

    def test_nothing_of_the_machine_or_the_day_is_in_it(self):
        again, tar = builds.manifest(self.root, CODE, {"mh": "recordings-1"})
        self.assertEqual((builds.dumps(again), tar), (builds.dumps(self.m), self.tar))
        said = builds.dumps(self.m).decode()
        self.assertNotIn(str(self.t), said)
        self.assertNotIn("/home/", said)

    def test_the_offline_copy_goes_as_its_chunks_and_then_its_manifest(self):
        with tarfile.open(fileobj=io.BytesIO(self.tar)) as tar:
            infos = tar.getmembers()
        self.assertEqual([i.name for i in infos], ["c/aaaa", "c/bbbb", "manifest.json"])       # the gate's expect.json stays
        self.assertEqual({(i.mtime, i.uid, i.gid, i.uname, i.mode) for i in infos}, {(0, 0, 0, "", 0o644)})

    def test_a_build_is_named_by_its_database_s_time(self):
        self.assertEqual(builds.name_of("2026-12-09T14:53:31"), "build-20261209T145331")
        for bad in ("2026-12-09 14:53:31", "2026-12-09T14:53", ""):
            with self.assertRaises(ValueError):
                builds.name_of(bad)


class ThisTree(Temporary):
    """What makes this repository's tree a commit on origin's main, or not."""

    def setUp(self):
        super().setUp()
        self.root = repository(self.t, "site", {"build/x.py": "x = 1\n", "data/passages.tsv": "ref\n1:1.1\n",
                                                ".gitignore": "var/\n", "README.md": "site\n"})

    def test_a_commit_that_is_pushed_and_nothing_else(self):
        self.assertEqual(builds.ours(self.root), [])
        (self.root / "var").mkdir()
        (self.root / "var" / "ub.db").write_bytes(b"ignored")
        self.assertEqual(builds.ours(self.root), [])

    def test_a_tracked_file_that_is_not_as_committed(self):
        (self.root / "build/x.py").write_text("x = 2\n")
        self.assertEqual(builds.ours(self.root), ["build/x.py: not as committed (M)"])
        (self.root / "build/x.py").unlink()
        self.assertEqual(builds.ours(self.root), ["build/x.py: not as committed (D)"])

    def test_a_file_not_tracked_where_a_build_could_read_it(self):
        (self.root / "data/study").mkdir()
        (self.root / "data/study/001.toml").write_text("a note\n")
        (self.root / "build/y.py").write_text("y = 1\n")
        self.assertEqual(builds.ours(self.root), ["build/y.py: not tracked, in a directory a build reads",
                                                  "data/study/: not tracked, in a directory a build reads"])

    def test_a_draft_at_the_top_is_named_and_let_be(self):
        (self.root / "A-draft.md").write_text("mine\n")
        (self.root / "scratch").mkdir()
        (self.root / "scratch" / "notes.txt").write_text("mine\n")
        self.assertEqual(builds.ours(self.root), [])
        self.assertEqual(builds.tree(self.root), ([], ["A-draft.md", "scratch/"]))

    def test_a_commit_that_is_not_on_origin_s_main(self):
        commit(self.root, {"build/x.py": "x = 3\n"})
        self.assertEqual(builds.ours(self.root), ["HEAD is not on origin/main: push it first"])
        git(self.root, "push", "-q", "origin", "main")
        self.assertEqual(builds.ours(self.root), [])

    def test_passages_not_yet_ruled(self):
        commit(self.root, {"data/passages.tsv": "# NOT YET RULED\nref\n1:1.1\n"}, push=True)
        self.assertEqual(builds.ours(self.root), ["data/passages.tsv holds passages not yet ruled"])

    def test_its_address_is_said_as_a_page_whatever_the_remote_is_written_as(self):
        for url in ("git@github.com:The-Org/site.git", "https://github.com/The-Org/site.git",
                    "https://github.com/The-Org/site", "ssh://git@github.com/The-Org/site.git"):
            git(self.root, "remote", "set-url", "origin", url)
            self.assertEqual(builds.code_of(self.root)["repo"], "https://github.com/The-Org/site")
        self.assertEqual(builds.code_of(self.root)["commit"], git(self.root, "rev-parse", "HEAD"))


class TheSources(Temporary):
    """What makes a build's sources ones anybody can fetch."""

    def setUp(self):
        super().setUp()
        self.src = repository(self.t, "index", {"tex/a.tex": "a\n"})
        self.pushed = git(self.src, "rev-parse", "HEAD")
        self.store = repository(self.t, "store", {"uf/one.zip": b"PK-one", "README.md": "store\n"})

    def repos(self, **kw):
        return {"index": {"key": "index", "path": self.src, "commit": git(self.src, "rev-parse", "HEAD"),
                          "dirty": False, **kw},
                "uf": {"key": "uf", "path": self.store / "uf" / "one.zip", "zip": True, "commit": "f" * 64, "dirty": False}}

    def test_commits_that_are_on_their_remotes(self):
        self.assertEqual(builds.sources(self.repos()), [])

    def test_a_commit_that_is_not_pushed(self):
        head = commit(self.src, {"tex/a.tex": "b\n"})
        wrong = builds.sources(self.repos())
        self.assertEqual(len(wrong), 1)
        self.assertIn(f"index: its commit {head[:8]} is not on a remote", wrong[0])

    def test_it_is_the_commit_the_database_read_that_must_be_there(self):
        """A source can move while a build runs: the build read the commit
        that was its head when it began."""
        later = commit(self.src, {"tex/a.tex": "b\n"})
        self.assertEqual(builds.sources(self.repos(), {"index": self.pushed, "block": "0" * 64}), [])
        self.assertEqual(len(builds.sources(self.repos(), {"index": later})), 1)
        self.assertEqual(len(builds.sources(self.repos(), {"index": "d" * 40})), 1)

    def test_a_source_read_from_files_that_are_not_committed(self):
        self.assertEqual(builds.sources(self.repos(dirty=True)),
                         [f"index: read from files that are not committed, in {self.src}"])

    def test_the_zip_must_be_one_its_repository_has_committed_and_pushed(self):
        zip_ = self.store / "uf" / "one.zip"
        zip_.write_bytes(b"PK-other")
        self.assertEqual(builds.sources(self.repos()), [f"uf: {zip_} is not as its repository has it committed"])
        commit(self.store, {})
        self.assertEqual(builds.sources(self.repos()), [f"uf: {zip_} is in a commit that is not pushed"])
        git(self.store, "push", "-q", "origin", "main")
        self.assertEqual(builds.sources(self.repos()), [])
        new = self.store / "uf" / "two.zip"
        new.write_bytes(b"PK-two")
        repos = self.repos()
        repos["uf"]["path"] = new
        self.assertEqual(builds.sources(repos), [f"uf: {new} is not tracked by its repository"])

    def test_what_a_database_says_it_read(self):
        root = self.t / "site"
        root.mkdir()
        built(root, sources=[("press", "1" * 40, 1, None), ("index", "2" * 40, 0, None)])
        self.assertEqual(builds.recorded(root / "var" / "ub.db"), ({"press": "1" * 40, "index": "2" * 40}, ["press"]))


class Journey(Temporary):
    def setUp(self):
        super().setUp()
        self.root = self.t / "site"
        self.root.mkdir()
        built(self.root)
        self.m, self.tar = builds.manifest(self.root, CODE, {})
        self.fake = Fake()
        self.addCleanup(self.fake.close)
        self.store = ubsite_data.Store(REPO, "a-token", api=self.fake.base, uploads=self.fake.base + "/up",
                                       sleep=lambda s: None, log=QUIET)
        self.into = self.t / "into"

    def send(self):
        return builds.send(self.store, self.m, self.tar, self.root, log=QUIET)

    def on(self):
        return {a["name"]: a for a in self.store.assets(self.store.release(self.m["build"]))}

    def there(self):
        return {p.relative_to(self.into).as_posix(): p.read_bytes() for p in self.into.rglob("*") if p.is_file()}


class Sent(Journey):
    def test_five_files_go_and_it_is_published_as_the_latest_and_locked(self):
        got = self.send()
        self.assertEqual((got["tag_name"], got["draft"], got["immutable"]), ("build-20261217T115239", False, True))
        on = self.on()
        self.assertEqual(sorted(on), ["bible.db", "embed.db", "manifest.json", "offline.tar", "ub.db"])
        for f in self.m["files"]:
            self.assertEqual((on[f["name"]]["size"], on[f["name"]]["digest"]), (f["bytes"], "sha256:" + f["sha256"]))
        self.assertEqual(self.fake.assets[on["manifest.json"]["id"]]["data"], builds.dumps(self.m))
        self.assertEqual(self.store.latest()["tag_name"], "build-20261217T115239")
        self.assertEqual([r["tag_name"] for r in builds.builds(self.store)], ["build-20261217T115239"])

    def test_a_name_that_is_published_is_not_published_again(self):
        self.send()
        with self.assertRaises(builds.Refusal) as e:
            self.send()
        self.assertIn("published already", str(e.exception))

    def test_a_draft_a_stopped_run_left_is_taken_up(self):
        draft = self.store.draft(self.m["build"], "Build", "notes", "main")
        self.store.upload(draft, "ub.db", (self.root / "var/ub.db").read_bytes())
        self.fake.add(draft, "embed.db", b"cut short")
        got = self.send()
        self.assertEqual((got["id"], got["draft"]), (draft["id"], False))
        self.assertEqual(len([s for s in self.fake.seen if s[0] == "POST" and s[1].endswith("/assets")]), 5)   # ub.db once

    def test_nothing_is_sent_where_a_published_release_is_not_locked(self):
        self.fake.locked = False
        with self.assertRaises(builds.Refusal) as e:
            self.send()
        self.assertIn("does not lock", str(e.exception))
        self.assertEqual(self.fake.releases, {})

    def test_a_file_that_changed_since_the_manifest_was_made_stops_it_unpublished(self):
        (self.root / "var/bible.db").write_bytes(b"another")
        with self.assertRaises(packs.Wrong):
            self.send()
        self.assertTrue(self.store.release(self.m["build"])["draft"])
        self.assertIsNone(self.store.latest())

    def test_the_recordings_release_is_no_build_and_not_the_latest(self):
        r = self.store.draft("recordings-1", "The recordings", "", "main")
        self.store.publish(r)
        self.assertIsNone(self.store.latest())
        self.assertEqual(builds.builds(self.store), [])
        self.send()
        self.assertEqual([r["tag_name"] for r in builds.builds(self.store)], ["build-20261217T115239"])


class Fetched(Journey):
    def setUp(self):
        super().setUp()
        self.release = self.send()

    def bring(self):
        return builds.fetch(self.store, self.store.latest(), self.into, log=QUIET)

    def test_every_file_takes_its_place_as_in_a_checkout(self):
        self.assertEqual(self.bring(), self.m)
        var = self.root / "var"
        self.assertEqual(self.there(), {
            "var/ub.db": (var / "ub.db").read_bytes(), "var/bible.db": (var / "bible.db").read_bytes(),
            "var/embed.db": (var / "embed.db").read_bytes(), "var/offline/c/aaaa": b"chunk a" * 300,
            "var/offline/c/bbbb": b"chunk b" * 100,
            "var/offline/manifest.json": (var / "offline/manifest.json").read_bytes(),
            "var/build.json": builds.dumps(self.m)})

    def test_what_is_there_and_is_the_manifest_s_is_not_fetched_again(self):
        self.bring()
        blobs = lambda: len([s for s in self.fake.seen if s[1].startswith("/blob/")])  # noqa: E731
        n = blobs()
        self.bring()
        self.assertEqual(blobs() - n, 1)                                   # the manifest alone
        (self.into / "var/bible.db").write_bytes(b"an older one")
        n = blobs()
        self.bring()
        self.assertEqual(blobs() - n, 2)
        self.assertEqual((self.into / "var/bible.db").read_bytes(), (self.root / "var/bible.db").read_bytes())

    def test_a_file_that_is_not_the_manifest_s_is_not_put_in_place(self):
        a = self.fake.assets[self.on()["ub.db"]["id"]]
        a["data"] = a["data"][:-1] + bytes([a["data"][-1] ^ 1])
        with self.assertRaises(packs.Wrong) as e:
            self.bring()
        self.assertEqual((e.exception.code, e.exception.where), ("build-file", "ub.db"))
        self.assertEqual(self.there(), {})

    def test_a_manifest_of_another_build_is_refused(self):
        a = self.fake.assets[self.on()["manifest.json"]["id"]]
        a["data"] = builds.dumps({**self.m, "build": "build-20000101T000000"})
        with self.assertRaises(packs.Wrong) as e:
            self.bring()
        self.assertEqual(e.exception.code, "build-manifest")
        self.assertEqual(self.there(), {})

    def test_nothing_of_a_tar_is_written_but_a_copy_s_own_files(self):
        def tar_of(*infos):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tar:
                for info, body in infos:
                    info.size = len(body) if info.isreg() else 0
                    tar.addfile(info, io.BytesIO(body) if info.isreg() else None)
            return buf.getvalue()
        good, copy = tarfile.TarInfo("c/aaaa"), tarfile.TarInfo("manifest.json")
        link = tarfile.TarInfo("c/link")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        for what, members in (("a name outside the copy", [(tarfile.TarInfo("../outside"), b"x")]),
                              ("a name climbing out of c/", [(tarfile.TarInfo("c/../../outside"), b"x")]),
                              ("another file", [(tarfile.TarInfo("expect.json"), b"{}")]),
                              ("a link", [(link, b"")]),
                              ("no manifest", []),
                              ("two manifests", [(tarfile.TarInfo("manifest.json"), b"{}")])):
            with self.subTest(what):
                tar = tar_of((good, b"chunk"), *members, *(() if what == "no manifest" else [(copy, b"{}")]))
                with self.assertRaises(packs.Wrong) as e:
                    builds._unpack(tar, self.into / "var/offline")
                self.assertEqual(e.exception.code, "build-offline")
                self.assertEqual(self.there(), {})
        self.assertEqual(builds._unpack(tar_of((good, b"chunk"), (copy, b"{}")), self.into / "var/offline"), 2)

    def test_the_manifest_of_the_copy_goes_in_last(self):
        """A reader's browser asks for the chunks the manifest names: they
        are there before it is."""
        order = []
        real = builds._put
        with mock.patch.object(builds, "_put", side_effect=lambda at, data: (order.append(at.name), real(at, data))):
            builds._unpack(self.tar, self.into / "var/offline")
        self.assertEqual(order, ["aaaa", "bbbb", "manifest.json"])


class TheCommand(Temporary):
    """publish(): it asks, builds afresh, asks again, and only then sends."""

    def setUp(self):
        super().setUp()
        self.root = repository(self.t, "site", {"build/x.py": "x = 1\n", "data/passages.tsv": "ref\n",
                                                ".gitignore": "var/\n", ".python-version": "3.12\n"})
        self.src = repository(self.t, "index", {"tex/a.tex": "a\n"})
        self.fake = Fake()
        self.addCleanup(self.fake.close)
        self.store = ubsite_data.Store(REPO, "a-token", api=self.fake.base, uploads=self.fake.base + "/up",
                                       sleep=lambda s: None, log=QUIET)
        self.ran = []
        for target, what in ((config, "load"), (config, "audio")):
            patch = mock.patch.object(target, what, side_effect=getattr(self, what))
            patch.start()
            self.addCleanup(patch.stop)

    def load(self):
        return {"index": {"key": "index", "path": self.src, "commit": git(self.src, "rev-parse", "HEAD"), "dirty": False}}

    def audio(self):
        return {"mh": {"release": "recordings-1"}, "ai": {"release": None}}

    def make(self, argv, cwd):
        """`make`: the build is made at the first target, of the source as it stands."""
        self.assertEqual((argv[0], cwd), ("make", self.root))
        self.ran.append(argv[1])
        if argv[1] == "data":
            built(self.root, sources=[("index", git(self.src, "rev-parse", "HEAD"), 0, None)])
        return types.SimpleNamespace(returncode=0)

    def publish(self, run=None):
        return builds.publish(self.root, store=self.store, run=run or self.make, log=QUIET)

    def test_it_builds_afresh_passes_every_gate_and_publishes(self):
        m = self.publish()
        self.assertEqual(self.ran, ["data", "embed", "check", "offline", "test"])
        self.assertEqual(m["code"]["commit"], git(self.root, "rev-parse", "HEAD"))
        self.assertEqual(m["recordings"], {"mh": "recordings-1"})
        latest = self.store.latest()
        self.assertEqual((latest["tag_name"], latest["draft"], latest["immutable"]), (m["build"], False, True))

    def test_a_tree_that_is_not_its_commit_is_refused_before_anything_is_built(self):
        (self.root / "build/x.py").write_text("x = 2\n")
        with self.assertRaises(builds.Refusal) as e:
            self.publish()
        self.assertIn("build/x.py: not as committed", str(e.exception))
        self.assertEqual((self.ran, self.fake.releases), ([], {}))

    def test_a_source_not_pushed_is_refused_before_anything_is_built(self):
        commit(self.src, {"tex/a.tex": "b\n"})
        with self.assertRaises(builds.Refusal) as e:
            self.publish()
        self.assertIn("is not on a remote", str(e.exception))
        self.assertEqual((self.ran, self.fake.releases), ([], {}))

    def test_a_repository_that_does_not_lock_is_refused_before_anything_is_built(self):
        self.fake.locked = False
        with self.assertRaises(builds.Refusal):
            self.publish()
        self.assertEqual((self.ran, self.fake.releases), ([], {}))

    def test_a_gate_that_fails_stops_it(self):
        def failing(argv, cwd):
            self.make(argv, cwd)
            return types.SimpleNamespace(returncode=2 if argv[1] == "check" else 0)
        with self.assertRaises(builds.Refusal) as e:
            self.publish(failing)
        self.assertIn("make check failed", str(e.exception))
        self.assertEqual((self.ran, self.fake.releases), (["data", "embed", "check"], {}))

    def test_a_build_that_changed_the_tree_is_made_and_not_published(self):
        """A new text version is appended to data/text/ by the build that
        makes it: it is committed, and the build made again of that commit."""
        def appending(argv, cwd):
            if argv[1] == "data":
                (self.root / "data" / "text").mkdir()
                (self.root / "data" / "text" / "10.tsv").write_text("a version\n")
            return self.make(argv, cwd)
        with self.assertRaises(builds.Refusal) as e:
            self.publish(appending)
        self.assertIn("data/text/: not tracked", str(e.exception))
        self.assertEqual((self.ran, self.fake.releases), (["data", "embed", "check", "offline", "test"], {}))

    def test_a_source_that_moved_while_it_ran_is_judged_by_what_was_read(self):
        def moving(argv, cwd):
            got = self.make(argv, cwd)
            if argv[1] == "data":
                commit(self.src, {"tex/a.tex": "b\n"})                  # after the build read it, and not pushed
            return got
        m = self.publish(moving)
        self.assertEqual(self.store.latest()["tag_name"], m["build"])

    def test_a_database_read_from_uncommitted_files_is_not_published(self):
        def dirty(argv, cwd):
            self.ran.append(argv[1])
            if argv[1] == "data":
                built(self.root, sources=[("index", git(self.src, "rev-parse", "HEAD"), 1, None)])
            return types.SimpleNamespace(returncode=0)
        with self.assertRaises(builds.Refusal) as e:
            self.publish(dirty)
        self.assertIn("index: the database was read from files that are not committed", str(e.exception))
        self.assertEqual(self.fake.releases, {})


if __name__ == "__main__":
    unittest.main()
