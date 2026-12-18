"""A host installs a build for itself, and can always go back.

tools/host.py runs on a host and does there what deploy.sh does to one from
the maintainer's machine: it fetches a build from the Fellowship's private
repository, lays it out beside the live tree, lets it answer before the site
is touched, switches to it, and puts back what was live where the answer
after is not the build's (GitHub issue 19; Tigran, 2026-12-17).  What is held
here is what a reader of the site would otherwise find out:

- nothing of the live tree changes before the build is whole on the host and
  has answered, and a build refused leaves the tree, and the snapshot before
  it, exactly as they were;
- the switch is in deploy.sh's order, the offline copy's chunks before the
  manifest that names them and the restart last, and a break at any step of
  it ends with the tree that was live, byte for byte, and its answer;
- the script writes under the host's base and nowhere else, by the few
  functions that hold their target to it, and adds a recording only where
  one is missing, never over a file.

Everything is on this machine: a temporary directory for the host's base,
git repositories made here for the public one, tests/fake_github.py for the
private one, and stand-ins for uv, the restart and the service's answers.
The helpers that make a small build and a repository are
tests/test_builds.py's, which names this file as their other user (trap 98).
"""

import ast
import contextlib
import hashlib
import io
import json
import os
import pathlib
import re
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest import mock

from fake_github import REPO, Fake
import fake_uv
from test_builds import built, commit, git, repository
from test_no_writes import WRITE_OPEN, WRITERS

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build import config  # noqa: E402
from tools import builds, host, ubsite_data  # noqa: E402
from tools.audio import packs  # noqa: E402

CODE = {"tools/host.py": "# the script\n", "tools/__init__.py": "", "requirements.txt": "fastapi==1\n",
        ".python-version": "3.12\n", "ubsite/app.py": "SCHEMA = 3\n", "ubsite/templates/page.html": "one\n"}
AUDIO = ("CREATE TABLE audio_source (id INTEGER PRIMARY KEY, key TEXT, root TEXT, compact_root TEXT);"
         "CREATE TABLE audio_file (id INTEGER PRIMARY KEY, source_id INTEGER, name TEXT, bytes INTEGER);"
         "CREATE TABLE audio_compact (file_id INTEGER, name TEXT, bytes INTEGER);")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tree(root: pathlib.Path, but=()) -> dict:
    """Every file under `root` by its path, with what it holds."""
    out = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and not any(rel == b or rel.startswith(b + "/") for b in but):
            out[rel] = sha(p.read_bytes())
    return out


class Laid(unittest.TestCase):
    """A host's base in a temporary directory, the two repositories beside
    it, and stand-ins for what a test cannot have: uv, the unit, the service."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = pathlib.Path(t.name).resolve()
        self.fake = Fake()
        self.addCleanup(self.fake.close)
        self.rw = ubsite_data.Store(REPO, "a-token", api=self.fake.base, uploads=self.fake.base + "/up",
                                    sleep=lambda s: None, log=lambda *a, **k: None)
        self.site = repository(self.t, "site", CODE)
        (self.t / "home").mkdir()
        (self.t / "home" / "token").write_text("a-token\n")
        (self.t / "home" / "token").chmod(0o600)
        self.h = host.Host(base=self.t / "srv", unit="", port=1, token=self.t / "home" / "token",
                           code=str(self.t / "site.git"), api=self.fake.base, restart=("true",), runas=(), wait=3)
        self.h.base.mkdir()
        self.said, self.events, self.down = [], [], set()
        self.log = lambda *a, **k: self.said.append(" ".join(str(x) for x in a))
        for name, stand_in in (("venv", self.venv), ("restart", self.restart), ("ask", self.ask),
                               ("child", self.child), ("preflight", self.preflight), ("uv", lambda h: "/no/uv/is/run")):
            p = mock.patch.object(host, name, stand_in)
            p.start()
            self.addCleanup(p.stop)
        for target, name, stand_in in ((config, "store", lambda: {"repo": REPO}), (host.time, "sleep", lambda s: None)):
            p = mock.patch.object(target, name, stand_in)
            p.start()
            self.addCleanup(p.stop)

    # -- the stand-ins ---------------------------------------------------------

    def venv(self, h, at, requirements, offline=False, log=None):
        self.events.append(("venv", at.name, requirements.read_text(), offline))
        (at / ".venv" / "bin").mkdir(parents=True, exist_ok=True)
        (at / ".venv" / "bin" / "python").write_text("#!/bin/sh\n")
        (at / ".venv" / "synced").write_text(requirements.read_text())

    def restart(self, h):
        self.events.append(("restart", host.built(h.app)["built_at"]))

    def ask(self, port, path, data=None, timeout=20):
        """The service, as the live tree would make it answer: /healthz of
        its database, unless the build it is of is one that never comes up."""
        db = self.h.app / "var" / "ub.db"
        if not db.is_file():
            return 0, b"nothing listens"
        con = sqlite3.connect(db)
        at, schema = con.execute("SELECT built_at, schema_version FROM build").fetchone()
        sources = {r: {"commit": c, "dirty": bool(d)} for r, c, d in con.execute("SELECT repo, commit_id, dirty FROM build_source")}
        con.close()
        self.events.append(("ask", path, at))
        if at in self.down:
            return 0, b"connection refused"
        if path == "/meaning/find":
            return 200, b'<p class="mnp">a passage</p>'
        return 200, json.dumps({"ok": True, "built_at": at, "schema": schema, "text_version": 9, "meaning": None,
                                "sources": sources}).encode()

    def preflight(self, h, staged, m, log=print):
        self.events.append(("preflight", m["build"]))

    def child(self, h, staged, verb):
        m = json.loads((staged / builds.KEPT).read_text())
        try:
            (host.prepare if verb == "prepare" else host.switch)(h, staged, m, log=self.log)
        except (host.Refused, packs.Wrong, OSError) as e:
            self.said.append(f"{verb} failed: {e}")
            return 1
        return 0

    # -- a build, published ------------------------------------------------------

    def publish(self, at: str, code: str | None = None, change=None, recordings=None) -> dict:
        """A build of this time, of the site's commit `code` (its head),
        published as the latest; `change(root)` alters it before it is."""
        root = self.t / "made" / at.replace(":", "")
        root.mkdir(parents=True)
        built(root, at)
        con = sqlite3.connect(root / "var" / "ub.db")
        con.executescript(AUDIO)
        con.commit()
        con.close()
        (root / "var" / "offline" / "manifest.json").write_text(json.dumps(
            {"format": 2, "build": "copy-of-" + at, "chunks": [{"file": "c/aaaa"}],
             "translations": [{"chunks": [{"file": "c/bbbb"}]}], "bible": []}))
        if change:
            change(root)
        m, tar = builds.manifest(root, {"repo": "https://example.invalid/site", "date": "2026-12-17",
                                        "commit": code or git(self.site, "rev-parse", "HEAD")}, recordings or {})
        builds.send(self.rw, m, tar, root, log=lambda *a, **k: None)
        return m

    def install(self, name=None) -> int:
        try:
            return host.install(self.h, name, log=self.log)
        except (host.Refused, packs.Wrong) as e:
            self.said.append(f"REFUSED: {e}")
            return 1

    def blobs(self, m: dict, name: str) -> int:
        """How many times a file of this build was fetched."""
        r = [r for r in self.fake.releases.values() if r["tag_name"] == m["build"]][0]
        a = [a for a in self.fake.assets.values() if a["release"] == r["id"] and a["name"] == name][0]
        return len([s for s in self.fake.seen if s[1] == f"/blob/{a['id']}"])

    def live(self, but=("var/state",)) -> dict:
        return tree(self.h.app, but)


class TheHost(Laid):
    def test_the_defaults_are_a_host_as_the_root_steps_make_one(self):
        h = host.load(None)
        self.assertEqual((str(h.base), str(h.app), h.user, h.unit, h.port), ("/home/ubsite/srv", "/home/ubsite/srv/app", "ubsite", "ubsite", 8130))
        self.assertEqual(h.restarts, ("sudo", "-n", "systemctl", "restart", "ubsite"))
        self.assertEqual(h.serves, ("sudo", "-n", "-u", "ubsite"))
        self.assertEqual(h.token, pathlib.Path.home() / ".config" / "ubsite" / "token")
        self.assertEqual(h.code, "https://github.com/The-Urantia-Book-Fellowship/ubsite")

    def test_a_file_says_another_layout_and_nothing_else(self):
        f = self.t / "host.toml"
        f.write_text('base = "/srv/x"\nunit = ""\nport = 9000\nrestart = ["sh", "restart.sh"]\nrunas = []\ntoken = "~/t"\n')
        h = host.load(f)
        self.assertEqual((str(h.base), h.unit, h.port, h.restarts, h.serves, h.token, h.file),
                         ("/srv/x", "", 9000, ("sh", "restart.sh"), (), pathlib.Path.home() / "t", f))
        f.write_text('base = "/srv/x"\nsecret = "s"\n')
        with self.assertRaisesRegex(host.Refused, "secret"):
            host.load(f)
        f.write_text('base = "srv"\n')
        with self.assertRaisesRegex(host.Refused, "absolute"):
            host.load(f)

    def test_the_token_is_the_deploying_users_alone_and_never_under_the_base(self):
        self.assertEqual(host.token(self.h), "a-token")
        t = self.h.token
        for what, make, said in (
                ("open to the group", lambda: t.chmod(0o640), "alone"),
                ("empty", lambda: (t.chmod(0o600), t.write_text("\n")), "empty"),
                ("more than a token", lambda: t.write_text("a token\n"), "more than a token"),
                ("absent", t.unlink, "no token")):
            with self.subTest(what):
                make()
                with self.assertRaisesRegex(host.Refused, said):
                    host.token(self.h)
        inside = self.h.base / "token"
        inside.write_text("a-token")
        inside.chmod(0o600)
        self.h.token = inside
        with self.assertRaisesRegex(host.Refused, "the service sees"):
            host.token(self.h)

    def test_a_working_tree_is_no_host(self):
        (self.h.app / ".git").mkdir(parents=True)
        self.assertEqual(len(host.ready(self.h)), 1)
        self.assertIn("git working tree", host.ready(self.h)[0])
        for verb in ("status", "back", "install", "check"):
            with self.subTest(verb), mock.patch.object(host, "load", lambda f: self.h), \
                    mock.patch("sys.stderr", new=mock.Mock()) as err:
                self.assertEqual(host.main([verb]), 1)
                self.assertIn("git working tree", "".join(c.args[0] for c in err.write.call_args_list))

    def test_what_a_host_lacks_is_named(self):
        self.assertEqual(host.ready(self.h), [])
        self.h.base.chmod(0o555)
        self.addCleanup(self.h.base.chmod, 0o755)
        self.assertIn("not the deploying user's to write in", host.ready(self.h)[0])
        self.h.base.chmod(0o755)
        self.h.token.unlink()
        self.assertIn("no token", host.ready(self.h)[0])

    def test_the_unit_is_asked_what_it_runs_without_root(self):
        import pwd
        me = pwd.getpwuid(os.getuid()).pw_name
        self.h.unit, self.h.user, self.h.restart, self.h.runas = "ubsite", me, None, None
        (self.h.app / "var" / "state").mkdir(parents=True)
        facts = {"User": me, "WorkingDirectory": str(self.h.app), "RootDirectory": str(self.t)}
        refuse = set()

        def run(argv, cwd=None, env=None, quiet=True):
            argv = [str(a) for a in argv]
            self.events.append(tuple(argv))
            out = facts.get(argv[4], "") if argv[:2] == ["systemctl", "show"] else ""
            return mock.Mock(returncode=1 if argv[0] == "sudo" and (argv[2] in refuse) else 0, stdout=out + "\n", stderr="")

        with mock.patch.object(host, "run", run), mock.patch.object(host.grp, "getgrgid", lambda g: mock.Mock(gr_name=me)):
            self.assertEqual(host.ready(self.h), [])
            self.assertIn(("sudo", "-n", "-l", "systemctl", "restart", "ubsite"), self.events)
            self.assertIn(("sudo", "-n", "-u", me, "true"), self.events)
            for what, change, said in (
                    ("another tree", lambda: facts.update(WorkingDirectory="/home/tigran/ubsite"), "bring up another tree"),
                    ("no root", lambda: facts.update(WorkingDirectory=str(self.h.app), RootDirectory="/nowhere/at/all"), "would not start"),
                    ("no restart", lambda: (facts.update(RootDirectory=""), refuse.add("-l")), "may not restart"),
                    ("not as the service", lambda: (refuse.clear(), refuse.add("-u")), "may not run a command as")):
                with self.subTest(what):
                    change()
                    got = host.ready(self.h)
                    self.assertEqual(len(got), 1, got)
                    self.assertIn(said, got[0])
        with mock.patch.object(host, "run", run), mock.patch.object(host.grp, "getgrgid", lambda g: mock.Mock(gr_name="other")):
            self.assertTrue(any("not in the group" in w for w in host.ready(self.h)))

    def test_one_run_at_a_time(self):
        with host.locked(self.h):
            with self.assertRaisesRegex(host.Refused, "another run"):
                with host.locked(self.h):
                    self.fail("two runs at once")
        with host.locked(self.h):
            pass

    def test_what_is_made_is_open_to_the_service(self):
        with mock.patch.object(host, "load", lambda f: self.h), mock.patch.object(host.os, "umask") as umask, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            host.main(["status"])
        self.assertIn(f"live in {self.h.app}: nothing", out.getvalue())
        umask.assert_called_once_with(0o022)

    def test_the_parts_of_install_are_not_run_by_hand(self):
        for verb in ("prepare", "switch"):
            with mock.patch.object(host, "load", lambda f: self.h), mock.patch("sys.stderr", new=mock.Mock()) as err:
                self.assertEqual(host.main([verb]), 1)
                self.assertIn("not run by hand", "".join(c.args[0] for c in err.write.call_args_list))
        # Nor from a staged build's own directory, where the script lies as install runs it.
        staged = self.h.builds / "build-x"
        (staged / "var").mkdir(parents=True)
        (staged / host.MARK).write_text("{}")
        (staged / builds.KEPT).write_text("{}")
        ran = []
        with mock.patch.object(host, "load", lambda f: self.h), mock.patch.object(config, "ROOT", staged), \
                mock.patch.object(host, "switch", lambda h, s, m: ran.append(s)), mock.patch("sys.stderr", new=mock.Mock()):
            with mock.patch.dict(os.environ, {host.CHILD: ""}):
                self.assertEqual(host.main(["switch"]), 1)
            self.assertEqual(ran, [])
            with mock.patch.dict(os.environ, {host.CHILD: "1"}):
                self.assertEqual(host.main(["switch"]), 0)
            self.assertEqual(ran, [staged])


class WhichBuild(Laid):
    def test_the_latest_or_the_one_named(self):
        a, b = self.publish("2026-12-17T10:00:00"), self.publish("2026-12-17T11:00:00")
        st = host.store(self.h)
        self.assertEqual(host.which(st, None)[1], b)
        self.assertEqual(host.which(st, a["build"])[1], a)
        with self.assertRaisesRegex(host.Refused, "no build 'build-20260101T000000'"):
            host.which(st, "build-20260101T000000")

    def test_nothing_published_and_what_is_no_build(self):
        st = host.store(self.h)
        with self.assertRaisesRegex(host.Refused, "published no build"):
            host.which(st, None)
        r = self.rw.draft("recordings-1", "the recordings", "", "main")
        self.rw.publish(r)
        with self.assertRaisesRegex(host.Refused, "not a published build"):
            host.which(st, "recordings-1")

    def test_a_manifest_of_another_format_is_refused(self):
        m = self.publish("2026-12-17T10:00:00")
        a = [a for a in self.fake.assets.values() if a["name"] == "manifest.json"][0]
        a["data"] = json.dumps({**m, "format": 2}).encode()
        with self.assertRaisesRegex(host.Refused, "format 2"):
            host.which(host.store(self.h), None)


class Staged(Laid):
    def stage(self, m):
        st = host.store(self.h)
        return host.stage(self.h, st, host.which(st, m["build"])[0], m, log=self.log)

    def test_the_code_is_the_commits_tree_and_nothing_else(self):
        first = git(self.site, "rev-parse", "HEAD")
        commit(self.site, {"ubsite/app.py": "SCHEMA = 4\n", "later.txt": "x"}, push=True)
        m = self.publish("2026-12-17T10:00:00", code=first)
        staged = self.stage(m)
        self.assertEqual(staged, self.h.builds / m["build"])
        self.assertEqual({k: v for k, v in tree(staged, but=("var", ".venv")).items()}, {k: sha(v.encode()) for k, v in CODE.items()})
        self.assertEqual(json.loads((staged / "var" / "code.json").read_text()), {"commit": first})
        self.assertEqual(json.loads((staged / host.MARK).read_text()), {"build": m["build"], "commit": first})
        self.assertEqual(json.loads((staged / builds.KEPT).read_text()), m)
        for name, to in builds.DATABASES:
            self.assertEqual(sha((staged / to).read_bytes()), [f["sha256"] for f in m["files"] if f["name"] == name][0])
        self.assertEqual(sorted(p.name for p in (staged / "var" / "offline" / "c").iterdir()), ["aaaa", "bbbb"])
        self.assertEqual(self.events, [("venv", m["build"], "fastapi==1\n", False)])
        self.assertFalse((self.h.app).exists(), "staging touched the live tree")

    def test_a_commit_that_is_not_on_main_is_refused(self):
        git(self.site, "checkout", "-q", "-b", "side")
        aside = commit(self.site, {"aside.txt": "x"})
        git(self.site, "push", "-q", "origin", "side")
        for what, c, said in (("on another branch", aside, "not on main"), ("nobody's", "d" * 40, "not on main"),
                              ("not one", "main", "is not one"), ("short", aside[:12], "is not one")):
            with self.subTest(what):
                m = self.publish(f"2026-12-17T1{len(self.fake.releases)}:00:00", code=c)
                with self.assertRaisesRegex(host.Refused, said):
                    self.stage(m)
                self.assertFalse((self.h.builds / m["build"]).exists())

    def test_a_build_from_before_the_script_cannot_install_itself(self):
        git(self.site, "rm", "-q", "tools/host.py")
        old = commit(self.site, {}, push=True)
        m = self.publish("2026-12-17T10:00:00", code=old)
        with self.assertRaisesRegex(host.Refused, "before a build could install itself"):
            self.stage(m)
        self.assertFalse((self.h.builds / m["build"] / host.MARK).exists())

    def test_what_the_host_has_already_is_linked_and_not_fetched(self):
        a = self.publish("2026-12-17T10:00:00")
        self.assertEqual(self.install(), 0, self.said)
        same = lambda root: (root / "var" / "bible.db").write_bytes((self.h.app / "var" / "bible.db").read_bytes())  # noqa: E731

        def other(root):
            same(root)
            (root / "var" / "offline" / "manifest.json").write_bytes((self.h.app / "var" / "offline" / "manifest.json").read_bytes())
        b = self.publish("2026-12-17T11:00:00", change=other)
        staged = self.stage(b)
        self.assertEqual((self.blobs(b, "bible.db"), self.blobs(b, "offline.tar"), self.blobs(b, "ub.db")), (0, 0, 1))
        self.assertTrue(os.path.samefile(staged / "var" / "bible.db", self.h.app / "var" / "bible.db"))
        self.assertTrue(os.path.samefile(staged / "var" / "offline" / "c" / "aaaa", self.h.app / "var" / "offline" / "c" / "aaaa"))
        self.assertEqual(self.blobs(a, "bible.db"), 1)

    def test_a_file_that_is_not_the_manifests_leaves_no_staged_build(self):
        m = self.publish("2026-12-17T10:00:00")
        a = [a for a in self.fake.assets.values() if a["name"] == "embed.db"][0]
        a["data"] = a["data"][:-1] + b"x"
        with self.assertRaises(packs.Wrong):
            self.stage(m)
        staged = self.h.builds / m["build"]
        self.assertFalse((staged / host.MARK).exists())
        self.assertFalse((staged / "var" / "embed.db").exists())
        self.assertEqual(self.events, [], "a venv was made of a build that is not whole")

    def test_a_staging_that_stopped_is_taken_up(self):
        m = self.publish("2026-12-17T10:00:00")
        staged = self.stage(m)
        (staged / host.MARK).unlink()
        (staged / "var" / "embed.db").unlink()
        with mock.patch.object(host, "code", side_effect=AssertionError("the code was fetched again")):
            self.stage(m)
        self.assertEqual((self.blobs(m, "ub.db"), self.blobs(m, "embed.db")), (1, 2))
        self.assertTrue((staged / host.MARK).is_file())


class Mirrored(Laid):
    def test_one_tree_into_another_by_what_each_file_holds(self):
        src, dst = self.h.base / "a", self.h.base / "b"
        make = lambda root, files: [((root / n).parent.mkdir(parents=True, exist_ok=True), (root / n).write_text(b)) for n, b in files.items()]  # noqa: E731
        make(src, {"x.py": "new", "d/y.py": "same", "now/a/file": "f", "was-dir": "a file now", ".hidden": "h",
                   "var/ub.db": "no code", ".venv/bin/python": "theirs"})
        (src / "run.sh").write_text("#!/bin/sh\n")
        (src / "run.sh").chmod(0o755)
        os.symlink("x.py", src / "link")
        make(dst, {"x.py": "old", "d/y.py": "same", "gone.py": "g", "emptied/only.py": "o", "was-dir/inside": "i",
                   "var/state/user.db": "the accounts", ".venv/bin/python": "ours", "d/__pycache__/y.pyc": "c"})
        (dst / "run.sh").write_text("#!/bin/sh\n")
        kept = (dst / "d" / "y.py").stat().st_ino
        self.assertEqual(host.mirror(self.h, src, dst), (6, 3))
        self.assertEqual(tree(dst, but=("var", ".venv", "d/__pycache__")), tree(src, but=("var", ".venv")))
        self.assertEqual(os.readlink(dst / "link"), "x.py")
        self.assertEqual((dst / "run.sh").stat().st_mode & 0o777, 0o755)
        self.assertEqual((dst / "d" / "y.py").stat().st_ino, kept, "a file that had not changed was written again")
        self.assertEqual(((dst / "var/state/user.db").read_text(), (dst / ".venv/bin/python").read_text(),
                          (dst / "d/__pycache__/y.pyc").read_text()), ("the accounts", "ours", "c"))
        self.assertFalse((dst / "var" / "ub.db").exists() or (dst / "emptied").exists())
        self.assertEqual(host.mirror(self.h, src, dst), (0, 0))

    def test_nothing_is_written_outside_the_base(self):
        out = self.t / "elsewhere"
        out.mkdir()
        (self.h.base / "a").mkdir()
        (self.h.base / "a" / "x").write_text("x")
        for what, call in (("a mirror", lambda: host.mirror(self.h, self.h.base / "a", out)),
                           ("a file", lambda: host._write(self.h, out / "f", b"x")),
                           ("a link", lambda: host._link(self.h, self.h.base / "a" / "x", out / "f")),
                           ("a removal", lambda: host._remove(self.h, out)),
                           ("a rename", lambda: host._rename(self.h, self.h.base / "a", out / "a")),
                           ("a tree", lambda: host._extract(self.h, b"", out / "t")),
                           ("by .. in the name", lambda: host._write(self.h, self.h.base / ".." / "elsewhere" / "f", b"x"))):
            with self.subTest(what), self.assertRaisesRegex(host.Refused, "writes nowhere else"):
                call()
        os.symlink(out, self.h.base / "door")
        with self.assertRaisesRegex(host.Refused, "writes nowhere else"):
            host._write(self.h, self.h.base / "door" / "f", b"x")
        self.assertEqual(list(out.iterdir()), [])

    def test_what_is_closed_to_the_service_is_found(self):
        a = self.h.base / "a"
        (a / "d").mkdir(parents=True)
        (a / "d" / "f").write_text("x")
        self.assertEqual(host.closed(a), [])
        (a / "d" / "f").chmod(0o600)
        self.assertEqual(host.closed(a), [str(a / "d" / "f")])
        self.assertEqual(host.closed(a, but=(a / "d",)), [])
        (a / "d" / "f").chmod(0o644)
        (a / "d").chmod(0o750)
        self.addCleanup((a / "d").chmod, 0o755)
        self.assertEqual(host.closed(a), [str(a / "d")])


class Installed(Laid):
    def test_a_host_with_no_tree_yet(self):
        m = self.publish("2026-12-17T10:00:00")
        self.assertEqual(self.install(), 0, self.said)
        self.assertEqual(tree(self.h.app, but=("var", ".venv")), {k: sha(v.encode()) for k, v in CODE.items()})
        self.assertEqual(host.built(self.h.app), {"built_at": m["built_at"], "schema": 3, "build": m["build"]})
        self.assertEqual(json.loads((self.h.app / builds.KEPT).read_text()), m)
        self.assertEqual([e for e in self.events if e[0] in ("preflight", "restart")],
                         [("preflight", m["build"]), ("restart", m["built_at"])])
        self.assertFalse(self.h.before.exists(), "a snapshot of nothing")
        self.assertEqual([p.name for p in self.h.builds.iterdir()], [m["build"]])
        self.assertIn(f"==> {m['build']} is live", self.said)

    def test_what_is_live_already_and_what_is_newer_than_the_latest(self):
        a = self.publish("2026-12-17T10:00:00")
        b = self.publish("2026-12-17T11:00:00")
        self.assertEqual(self.install(), 0, self.said)
        was, seen = self.live(), len(self.fake.seen)
        del self.events[:]
        self.assertEqual(self.install(), 0)
        self.assertEqual(self.install(b["build"]), 0)
        done = lambda: [e for e in self.events if e[0] != "ask"]  # noqa: E731
        self.assertEqual((self.live(), done()), (was, []))
        self.assertIn(f"{b['build']} is live already: nothing to do", self.said)
        # The latest is `a` again: what is live is newer, and stays, unless `a` is named.
        self.fake.latest = [r["id"] for r in self.fake.releases.values() if r["tag_name"] == a["build"]][0]
        self.assertEqual(self.install(), 0)
        self.assertEqual((self.live(), done()), (was, []))
        self.assertTrue(any("is newer than the latest build published" in s for s in self.said))
        self.assertEqual(self.install(a["build"]), 0, self.said)
        self.assertEqual(host.built(self.h.app)["build"], a["build"])
        self.assertGreater(len(self.fake.seen), seen)

    def test_the_next_build_and_what_is_kept_of_the_one_before(self):
        a = self.publish("2026-12-17T10:00:00")
        self.assertEqual(self.install(), 0, self.said)
        (self.h.app / "var" / "state").mkdir()
        (self.h.app / "var" / "state" / "user.db").write_text("the accounts")
        (self.h.app / "var" / "audio" / "compact").mkdir(parents=True)
        (self.h.app / "var" / "audio" / "compact" / "x.webm").write_text("a recording")
        (self.h.app / "var" / "offline" / "c" / "stale").write_text("of a copy before both")
        was, was_ub = self.live(), (self.h.app / "var" / "ub.db").stat().st_ino
        commit(self.site, {"requirements.txt": "fastapi==2\n", "ubsite/templates/page.html": "two\n", "new.py": "n\n"}, push=True)
        git(self.site, "rm", "-q", "ubsite/app.py")
        commit(self.site, {}, push=True)

        def other(root):
            (root / "var" / "offline" / "c" / "cccc").write_bytes(b"chunk c")
            (root / "var" / "offline" / "c" / "bbbb").unlink()
            (root / "var" / "offline" / "manifest.json").write_text(json.dumps(
                {"format": 2, "build": "another copy", "chunks": [{"file": "c/aaaa"}, {"file": "c/cccc"}], "translations": [], "bible": []}))
        b = self.publish("2026-12-17T11:00:00", change=other)
        del self.events[:]
        self.assertEqual(self.install(), 0, self.said)
        live = self.h.app
        self.assertEqual(host.built(live)["build"], b["build"])
        self.assertEqual(((live / "ubsite/templates/page.html").read_text(), (live / "new.py").read_text(),
                          (live / "ubsite/app.py").exists()), ("two\n", "n\n", False))
        self.assertEqual(((live / "var/state/user.db").read_text(), (live / "var/audio/compact/x.webm").read_text()),
                         ("the accounts", "a recording"))
        self.assertEqual((live / ".venv" / "synced").read_text(), "fastapi==2\n")
        # A chunk the copy before named is kept for a reader updating from it;
        # one neither names is removed.
        self.assertEqual(sorted(p.name for p in (live / "var/offline/c").iterdir()), ["aaaa", "bbbb", "cccc"])
        # What was live is whole in before/, the database the very file that was served.
        before = self.h.before
        self.assertEqual(tree(before, but=("var/snapshot.json",)), {k: v for k, v in was.items()
                                                                     if not k.startswith((".venv/", "var/audio/", "var/offline/c/stale"))})
        self.assertEqual((before / "var" / "ub.db").stat().st_ino, was_ub)
        self.assertEqual(host.kept(self.h)["built_at"], a["built_at"])
        self.assertEqual([p.name for p in self.h.builds.iterdir()], [b["build"]])
        self.assertEqual([e for e in self.events if e[0] == "restart"], [("restart", b["built_at"])])

    def test_the_switch_is_in_deploy_shs_order(self):
        self.publish("2026-12-17T10:00:00")
        self.assertEqual(self.install(), 0, self.said)
        commit(self.site, {"ubsite/templates/page.html": "two\n"}, push=True)

        def other(root):
            (root / "var" / "offline" / "c" / "cccc").write_bytes(b"chunk c")
            (root / "var" / "offline" / "manifest.json").write_text(json.dumps(
                {"format": 2, "build": "another copy", "chunks": [{"file": "c/cccc"}], "translations": [], "bible": []}))
        b = self.publish("2026-12-17T11:00:00", change=other)
        live, seen = self.h.app, []

        def looked(step, real):
            def do(h, staged, m, state, log):
                seen.append((step, {
                    "chunk": (live / "var/offline/c/cccc").is_file(),
                    "copy": json.loads((live / "var/offline/manifest.json").read_text())["build"] == "another copy",
                    "database": host.built(live)["built_at"] == b["built_at"],
                    "code": (live / "ubsite/templates/page.html").read_text() == "two\n",
                    "kept": json.loads((live / builds.KEPT).read_text())["build"] == b["build"],
                    "restarted": ("restart", b["built_at"]) in self.events,
                    "answered": ("ask", "/healthz", b["built_at"]) in self.events,
                    "pruned": not (live / "var/offline/c/bbbb").exists()}))
                real(h, staged, m, state, log)
            return do
        with mock.patch.dict(host.DO, {s: looked(s, f) for s, f in host.DO.items()}):
            self.assertEqual(self.install(), 0, self.said)
        self.assertEqual([s for s, _ in seen], list(host.STEPS))
        done = lambda step: [k for k, v in dict(seen)[step].items() if v]  # noqa: E731
        self.assertEqual(done("chunks"), [])
        self.assertEqual(done("copy"), ["chunk"], "the copy's manifest went in before a chunk it names")
        self.assertEqual(done("databases"), ["chunk", "copy"])
        self.assertEqual(done("code"), ["chunk", "copy", "database"])
        self.assertEqual(done("restart"), ["chunk", "copy", "database", "code", "kept"], "restarted before all of it was in")
        self.assertEqual(done("answer"), ["chunk", "copy", "database", "code", "kept", "restarted"])
        self.assertEqual(done("prune"), ["chunk", "copy", "database", "code", "kept", "restarted", "answered"],
                         "a chunk was pruned before the build had answered")

    def test_a_build_that_is_not_prepared_leaves_everything_as_it_was(self):
        a = self.publish("2026-12-17T10:00:00")
        self.assertEqual(self.install(), 0, self.said)
        self.publish("2026-12-17T11:00:00")
        self.assertEqual(self.install(), 0, self.said)
        was, kept = self.live(), tree(self.h.before)
        c = self.publish("2026-12-17T12:00:00")
        del self.events[:]
        with mock.patch.object(host, "preflight", side_effect=host.Refused("schema is 3, where the build's is 4")):
            self.assertEqual(self.install(), 1)
        self.assertEqual((self.live(), tree(self.h.before)), (was, kept))
        self.assertEqual(host.kept(self.h)["built_at"], a["built_at"], "the snapshot before was replaced by a build refused")
        self.assertEqual([e for e in self.events if e[0] == "restart"], [])
        self.assertTrue(any("was not prepared: nothing of the live site was touched" in s for s in self.said))
        self.assertTrue((self.h.builds / c["build"] / host.MARK).is_file(), "what was staged is kept for the next try")


class TheWayBack(Laid):
    def setUp(self):
        super().setUp()
        self.a = self.publish("2026-12-17T10:00:00")
        self.assertEqual(self.install(), 0, self.said)
        (self.h.app / "var" / "state").mkdir()
        (self.h.app / "var" / "state" / "user.db").write_text("the accounts")
        commit(self.site, {"requirements.txt": "fastapi==2\n", "ubsite/templates/page.html": "two\n", "new/deep/file.py": "n\n"}, push=True)
        git(self.site, "rm", "-q", "ubsite/app.py")
        commit(self.site, {}, push=True)

        def other(root):
            (root / "var" / "offline" / "c" / "cccc").write_bytes(b"chunk c")
            (root / "var" / "offline" / "manifest.json").write_text(json.dumps(
                {"format": 2, "build": "another copy", "chunks": [{"file": "c/cccc"}], "translations": [], "bible": []}))
        self.b = self.publish("2026-12-17T11:00:00", change=other)
        self.was = self.live(but=("var/state", "var/offline/c"))
        del self.events[:], self.said[:]

    def test_a_break_at_any_step_of_the_switch_ends_with_what_was_live(self):
        for step in host.STEPS:
            with self.subTest(step):
                del self.events[:], self.said[:]
                # By its name: a build that failed here is tried again only when it is named.
                with mock.patch.dict(host.DO, {step: mock.Mock(side_effect=host.Refused(f"broken at {step}"))}):
                    self.assertEqual(self.install(self.b["build"]), 1, self.said)
                self.assertTrue((self.h.builds / self.b["build"] / host.FAILED).is_file())
                self.assertEqual(self.live(but=("var/state", "var/offline/c")), self.was)
                self.assertEqual((self.h.app / ".venv" / "synced").read_text(), "fastapi==1\n")
                self.assertEqual((self.h.app / "var/state/user.db").read_text(), "the accounts")
                self.assertTrue(all((self.h.app / "var/offline/c" / n).is_file() for n in ("aaaa", "bbbb")),
                                "a chunk the copy that is live again names was lost")
                self.assertEqual(self.events[-2:], [("restart", self.a["built_at"]), ("ask", "/healthz", self.a["built_at"])])
                self.assertIn("==> the site is on the build it was on", self.said)
                self.assertTrue(any(f"switch failed: broken at {step}" in s for s in self.said))
                self.assertEqual(host.kept(self.h)["built_at"], self.a["built_at"])

    def test_a_build_whose_service_does_not_come_up_is_taken_back(self):
        self.down.add(self.b["built_at"])
        self.assertEqual(self.install(), 1, self.said)
        self.assertEqual(self.live(but=("var/state", "var/offline/c")), self.was)
        self.assertEqual([e for e in self.events if e[0] == "restart"],
                         [("restart", self.b["built_at"]), ("restart", self.a["built_at"])])
        self.assertTrue(any("switch failed: after 3 s on port 1: /healthz answered nothing" in s for s in self.said), self.said)
        # A run that names no build, the timer's, does not try it again: it
        # would take the site down again, and bring it back, every time.
        self.down.clear()
        del self.events[:], self.said[:]
        self.assertEqual(self.install(), 1)
        self.assertTrue(any("failed here at" in s and f"install {self.b['build']} tries it again" in s for s in self.said), self.said)
        self.assertEqual(self.events, [])
        # Named, it is: what was staged is still there, and nothing is fetched.
        seen = len([s for s in self.fake.seen if s[1].startswith("/blob/")])
        self.assertEqual(self.install(self.b["build"]), 0, self.said)
        self.assertFalse((self.h.builds / self.b["build"] / host.FAILED).exists())
        self.assertEqual(host.built(self.h.app)["build"], self.b["build"])
        self.assertEqual(len([s for s in self.fake.seen if s[1].startswith("/blob/")]), seen + 2, "more than the manifest, twice")

    def test_code_closed_to_the_service_stops_the_switch_before_the_restart(self):
        real = host.mirror

        def mirror(h, src, dst):
            out = real(h, src, dst)
            if dst == self.h.app and src != self.h.before:
                (dst / "new" / "deep" / "file.py").chmod(0o600)
            return out
        with mock.patch.object(host, "mirror", mirror):
            self.assertEqual(self.install(), 1, self.said)
        self.assertTrue(any("switch failed: the service cannot read" in s and "new/deep/file.py" in s for s in self.said), self.said)
        self.assertEqual([e for e in self.events if e[0] == "restart"], [("restart", self.a["built_at"])])
        self.assertEqual(self.live(but=("var/state", "var/offline/c")), self.was)

    def test_where_it_cannot_be_put_back_a_person_is_told(self):
        self.down.update((self.a["built_at"], self.b["built_at"]))
        self.assertEqual(self.install(), 2)
        said = "\n".join(self.said)
        self.assertIn("NOT PUT BACK", said)
        self.assertIn(str(self.h.before), said)
        self.assertIn("Putting a snapshot back by hand", said)

    def test_a_restore_that_fails_and_what_the_next_run_makes_of_it(self):
        with mock.patch.dict(host.DO, {"answer": mock.Mock(side_effect=host.Refused("no"))}), \
                mock.patch.object(host, "restore", side_effect=OSError("disk full")):
            self.assertEqual(self.install(), 2)
        self.assertTrue(any("NOT PUT BACK: disk full" in s for s in self.said))
        # The build's files are in place and its service is not answering:
        # the next run must not take that for the build being live.
        self.down.add(self.b["built_at"])
        del self.events[:], self.said[:]
        self.assertEqual(self.install(), 2)
        self.assertTrue(any("is in place" in s and "does not answer as it should" in s for s in self.said), self.said)
        self.assertEqual([e for e in self.events if e[0] != "ask"], [])
        self.down.clear()
        self.assertEqual(self.install(), 0)
        self.assertIn(f"{self.b['build']} is live already: nothing to do", self.said)

    def test_a_restart_that_fails_on_the_way_back(self):
        with mock.patch.object(host, "restart", side_effect=host.Refused("sudo: a password is required")):
            self.assertEqual(self.install(), 2)
        self.assertTrue(any("switch failed: sudo: a password is required" in s for s in self.said))
        self.assertTrue(any("NOT PUT BACK: sudo: a password is required" in s for s in self.said))

    def test_back_by_hand_and_forward_again(self):
        self.assertEqual(self.install(), 0, self.said)
        self.assertEqual(host.built(self.h.app)["build"], self.b["build"])
        seen = len([s for s in self.fake.seen if s[1].startswith("/blob/")])
        del self.events[:]
        with mock.patch.object(host, "load", lambda f: self.h), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(host.main(["back"]), 0, out.getvalue())
        self.assertIn("==> the site is on the build it was on", out.getvalue())
        self.assertEqual(self.live(but=("var/state", "var/offline/c")), self.was)
        self.assertEqual((self.h.app / ".venv" / "synced").read_text(), "fastapi==1\n")
        self.assertEqual(self.events[-2:], [("restart", self.a["built_at"]), ("ask", "/healthz", self.a["built_at"])])
        self.assertEqual(len([s for s in self.fake.seen if s[1].startswith("/blob/")]), seen, "putting back asked the network")
        self.assertEqual(self.install(self.b["build"]), 0, self.said)
        self.assertEqual(host.built(self.h.app)["build"], self.b["build"])
        self.assertEqual(len([s for s in self.fake.seen if s[1].startswith("/blob/")]), seen + 2, "more than the manifest, twice")

    def test_back_with_nothing_kept_is_refused(self):
        host._remove(self.h, self.h.before)
        with mock.patch.object(host, "load", lambda f: self.h), mock.patch("sys.stderr", new=mock.Mock()) as err:
            self.assertEqual(host.main(["back"]), 1)
            self.assertIn("nothing is kept", "".join(c.args[0] for c in err.write.call_args_list))
        self.assertEqual(self.events, [])

    def test_a_snapshot_replaces_the_one_before_only_once_it_is_whole(self):
        self.assertEqual(self.install(), 0, self.said)
        kept = tree(self.h.before)
        real = host._write

        def write(h, at, data):
            if at.name == "snapshot.json":
                raise OSError("disk full")
            real(h, at, data)
        with mock.patch.object(host, "_write", write), self.assertRaises(OSError):
            host.snapshot(self.h, self.log)
        self.assertEqual(tree(self.h.before), kept)
        # One left whole by a run that stopped between the two renames is taken up.
        host.snapshot(self.h, self.log)
        whole = tree(self.h.before)
        os.rename(self.h.before, self.h.base / "before.new")
        self.assertEqual(host.kept(self.h)["built_at"], self.b["built_at"])
        self.assertEqual(tree(self.h.before), whole)

    def test_a_snapshot_of_another_format_is_refused(self):
        self.assertEqual(self.install(), 0, self.said)
        (self.h.before / host.SNAP).write_text(json.dumps({"format": 2, "built_at": "x"}))
        with self.assertRaisesRegex(host.Refused, "format 2"):
            host.restore(self.h, self.log)


class Answered(Laid):
    M = {"built_at": "2026-12-17T10:00:00", "schema": 3, "text_version": 9,
         "sources": {"press": {"commit": "a" * 40, "date": "d", "url": "u"}, "uf-ru": {"commit": "b" * 64, "date": None, "url": None}}}
    GOT = {"ok": True, "paragraphs": 14586, "built_at": "2026-12-17T10:00:00", "schema": 3, "text_version": 9, "meaning": None,
           "sources": {"press": {"commit": "a" * 40, "dirty": False}, "uf-ru": {"commit": "b" * 64, "dirty": False}}}

    def test_the_answer_is_the_manifests_or_it_is_said_how_not(self):
        expect = host.expected({**self.M, "build": "b", "files": []})
        self.assertEqual(host.answers(self.GOT, expect), [])
        for what, got, said in (
                ("not ok", {**self.GOT, "ok": False}, "not ok"),
                ("an error", {"ok": False, "error": "no such table"}, "no such table"),
                ("another build", {**self.GOT, "built_at": "2026-12-17T09:13:49"}, "built_at is '2026-12-17T09:13:49'"),
                ("another schema", {**self.GOT, "schema": 4}, "schema is 4"),
                ("no schema said", {k: v for k, v in self.GOT.items() if k != "schema"}, "schema is None"),
                ("another text", {**self.GOT, "text_version": 8}, "text_version is 8"),
                ("a source elsewhere", {**self.GOT, "sources": {**self.GOT["sources"], "press": {"commit": "c" * 40, "dirty": False}}}, "the source press is at cccccccccccc"),
                ("a source more", {**self.GOT, "sources": {**self.GOT["sources"], "index": {"commit": "c" * 40, "dirty": False}}}, "the source index"),
                ("a source fewer", {**self.GOT, "sources": {"press": self.GOT["sources"]["press"]}}, "the source uf-ru is at None"),
                ("read dirty", {**self.GOT, "sources": {**self.GOT["sources"], "press": {"commit": "a" * 40, "dirty": True}}}, "read dirty")):
            with self.subTest(what):
                wrong = host.answers(got, expect)
                self.assertTrue(wrong and any(said in w for w in wrong), wrong)
        # What was live before a script like this said less, and is held to its time alone.
        old = {k: v for k, v in self.GOT.items() if k != "schema"}
        self.assertEqual(host.answers(old, {"built_at": self.GOT["built_at"]}), [])
        self.assertTrue(host.answers(old, {"built_at": "another"}))

    def test_the_python_the_service_runs_is_the_one_the_build_pins(self):
        """Since 2026-12-18 /healthz says which Python it runs, and a manifest
        has always said what .python-version pinned: a patch, or, before, a
        minor version alone, which any of its patches meets.  A service that
        does not say is not held to it: a build's code before then."""
        for pin, runs, ok in (("3.12.16", "3.12.16", True), ("3.12.16", "3.12.17", False), ("3.12.16", "3.12.1", False),
                              ("3.12", "3.12.16", True), ("3.12", "3.13.1", False), ("3.12", "3.120.1", False)):
            with self.subTest(pin=pin, runs=runs):
                expect = host.expected({**self.M, "python": pin})
                wrong = host.answers({**self.GOT, "python": runs}, expect)
                self.assertEqual(wrong == [], ok, wrong)
                if not ok:
                    self.assertIn(f"it runs Python {runs}, where the build pins {pin}", wrong)
        self.assertEqual(host.answers(self.GOT, host.expected({**self.M, "python": "3.12.16"})), [])
        self.assertNotIn("python", host.expected(self.M))

    def health(self, replies, model=False):
        replies = list(replies)
        asked = []

        def ask(port, path, data=None, timeout=20):
            asked.append((path, data))
            r = replies.pop(0) if len(replies) > 1 else replies[0]
            return r if isinstance(r, tuple) else (200, json.dumps(r).encode())
        with mock.patch.object(host, "ask", ask):
            host.health(self.h, 1, host.expected({**self.M}), model, 3, self.log)
        return asked

    def test_it_is_waited_for_and_not_for_ever(self):
        self.assertEqual(len(self.health([(0, b""), (502, b"bad"), self.GOT])), 3)
        for what, replies, said in (("nothing", [(0, b"refused")], "answered nothing"), ("an error page", [(500, b"<html>")], "answered 500"),
                                    ("no JSON", [(200, b"<html>")], "answered 200"),
                                    ("another build", [{**self.GOT, "built_at": "x"}], "built_at is 'x'")):
            with self.subTest(what), self.assertRaisesRegex(host.Refused, "after 3 s on port 1: .*" + said):
                self.health(replies)

    def test_where_the_host_has_the_model_it_must_load_and_answer(self):
        asked = self.health([{**self.GOT, "meaning": False}, {**self.GOT, "meaning": True}, (200, b'<li class="mnp">x</li>')], model=True)
        self.assertEqual(asked[-1], ("/meaning/find", {"q": host.QUESTION}))
        with self.assertRaisesRegex(host.Refused, "model is not loaded .meaning: false."):
            self.health([{**self.GOT, "meaning": False}], model=True)
        with self.assertRaisesRegex(host.Refused, "model is not loaded .meaning: null."):
            self.health([self.GOT], model=True)
        with self.assertRaisesRegex(host.Refused, "answered no passage"):
            self.health([{**self.GOT, "meaning": True}, (200, b"<p>nothing</p>")], model=True)
        self.assertEqual(len(self.health([self.GOT], model=False)), 1)        # a host without it is asked nothing more

    def test_a_host_has_the_model_where_its_directory_is(self):
        self.assertFalse(host.model(self.h))
        (self.h.app / host.MODEL).mkdir(parents=True)
        self.assertTrue(host.model(self.h))


class Heard(Laid):
    """The recordings a host holds, against a staged build's database."""

    FILES = {"master": {"paper001/1-00.mp3": b"m" * 300, "paper001/1-01.mp3": b"n" * 200, "paper002/2-00.mp3": b"o" * 100},
             "compact": {"paper001/1-00.webm": b"c" * 30, "paper001/1-01.webm": b"d" * 20, "paper002/2-00.webm": b"e" * 10}}

    def setUp(self):
        super().setUp()
        self.root = self.t / "Audio" / "Reading"
        self.croot = self.h.app / "var" / "audio" / "compact" / "mh"
        self.where = {"master": self.root, "compact": self.croot}
        self.staged = self.h.builds / "build-x"
        (self.staged / "var").mkdir(parents=True)
        con = sqlite3.connect(self.staged / "var" / "ub.db")
        con.executescript(AUDIO)
        con.execute("INSERT INTO audio_source VALUES (1, 'mh', ?, 'var/audio/compact/mh')", (str(self.root),))
        for i, ((name, body), (cname, cbody)) in enumerate(zip(self.FILES["master"].items(), self.FILES["compact"].items()), 1):
            con.execute("INSERT INTO audio_file VALUES (?, 1, ?, ?)", (i, name, len(body)))
            con.execute("INSERT INTO audio_compact VALUES (?, ?, ?)", (i, cname, len(cbody)))
        con.commit()
        con.close()
        # The reading's packs, a paper's files to each, and their release.
        self.packs = []
        release = self.rw.draft("recordings-9", "recordings", "", "main")
        for kind, files in self.FILES.items():
            for paper in (1, 2):
                members = tuple((n, len(b), sha(b)) for n, b in files.items() if n.startswith(f"paper00{paper}/"))
                data = packs.build(members, lambda n, files=files: files[n])
                p = packs.Pack("mh", kind, paper, packs.pack_name("mh", kind, paper), members, len(data), sha(data))
                self.rw.upload(release, p.name, data)
                self.packs.append(p)
        self.rw.publish(release)
        self.m = {"recordings": {"mh": "recordings-9"}}
        p = mock.patch.object(host.packs, "listed", lambda key: self.packs)
        p.start()
        self.addCleanup(p.stop)
        del self.fake.seen[:]

    def place(self, but=()):
        for kind, files in self.FILES.items():
            for name, body in files.items():
                if name not in but:
                    (self.where[kind] / name).parent.mkdir(parents=True, exist_ok=True)
                    (self.where[kind] / name).write_bytes(body)

    def heard(self, m=None):
        host.heard(self.h, self.staged, self.m if m is None else m, host.store(self.h), self.log)

    def test_all_of_them_here_and_nothing_is_asked(self):
        self.place()
        self.heard()
        self.assertEqual(self.fake.seen, [])
        self.assertTrue(any("3 files at" in s and "3 compact copies, all here" in s for s in self.said), self.said)

    def test_a_file_that_is_missing_is_added_and_no_other_is_written(self):
        self.place(but=("paper001/1-01.mp3", "paper002/2-00.webm"))
        kept = {p: p.stat().st_ino for kind in self.where.values() for p in kind.rglob("*") if p.is_file()}
        (self.root / "paper001" / "notes.txt").write_text("the host's own")
        self.heard()
        for kind, files in self.FILES.items():
            for name, body in files.items():
                self.assertEqual((self.where[kind] / name).read_bytes(), body)
        self.assertEqual({p: p.stat().st_ino for p in kept}, kept, "a file that was there was written again")
        self.assertEqual((self.root / "paper001" / "notes.txt").read_text(), "the host's own")
        self.assertEqual(len([s for s in self.fake.seen if s[1].startswith("/blob/")]), 2, "a pack with nothing missing was fetched")
        self.assertTrue((self.root / "paper001" / "1-01.mp3").stat().st_mode & 0o004, "added closed to the service")
        self.assertEqual([p for kind in self.where.values() for p in kind.rglob("*.part")], [])

    def test_a_host_with_none_of_them(self):
        self.heard()
        self.assertEqual(tree(self.root), {n: sha(b) for n, b in self.FILES["master"].items()})
        self.assertEqual(tree(self.croot), {n: sha(b) for n, b in self.FILES["compact"].items()})

    def test_a_file_of_another_size_is_a_failure_and_is_left(self):
        self.place()
        (self.root / "paper001" / "1-00.mp3").write_bytes(b"shorter")
        (self.croot / "paper002" / "2-00.webm").unlink()
        with self.assertRaisesRegex(packs.Wrong, "7 bytes there, 300 in the database"):
            self.heard()
        self.assertEqual((self.root / "paper001" / "1-00.mp3").read_bytes(), b"shorter")
        self.assertFalse((self.croot / "paper002" / "2-00.webm").exists(), "something was fetched for a reading that is wrong")
        self.assertEqual(self.fake.seen, [])

    def test_a_pack_that_is_not_its_lists_writes_nothing(self):
        self.place(but=("paper001/1-01.mp3",))
        a = [a for a in self.fake.assets.values() if a["name"] == packs.pack_name("mh", "master", 1)][0]
        a["data"] = a["data"][:-1] + b"x"
        with self.assertRaises(packs.Wrong):
            self.heard()
        self.assertFalse((self.root / "paper001" / "1-01.mp3").exists())

    def test_missing_with_no_release_to_fetch_it_from(self):
        self.place(but=("paper001/1-01.mp3",))
        with self.assertRaisesRegex(host.Refused, "1 of the files the database names are not here, and the build names no"):
            self.heard({"recordings": {}})
        with self.assertRaisesRegex(host.Refused, "has no release 'recordings-1'"):
            self.heard({"recordings": {"mh": "recordings-1"}})

    def test_a_recording_closed_to_the_service(self):
        self.place()
        (self.root / "paper001" / "1-00.mp3").chmod(0o400)
        with self.assertRaisesRegex(host.Refused, "the service cannot read all that is under .*chmod -R o\\+rX"):
            self.heard()

    def test_a_file_the_host_keeps_as_a_link_is_a_file(self):
        elsewhere = self.t / "disk2"
        elsewhere.mkdir()
        self.place(but=("paper001/1-01.mp3",))
        (elsewhere / "1-00.mp3").write_bytes(self.FILES["master"]["paper001/1-00.mp3"])
        (self.root / "paper001" / "1-00.mp3").unlink()
        os.symlink(elsewhere / "1-00.mp3", self.root / "paper001" / "1-00.mp3")
        self.heard()
        self.assertEqual((self.root / "paper001" / "1-01.mp3").read_bytes(), self.FILES["master"]["paper001/1-01.mp3"])
        self.assertTrue((self.root / "paper001" / "1-00.mp3").is_symlink())
        self.assertEqual(sorted(p.name for p in elsewhere.iterdir()), ["1-00.mp3"])

    def test_a_name_that_leads_out_of_the_readings_directory_is_refused(self):
        self.place(but=("paper001/1-01.mp3",))
        bad = (("../../elsewhere.mp3", 3, sha(b"bad")),)
        self.packs[0] = packs.Pack("mh", "master", 1, self.packs[0].name, self.packs[0].members + bad, 1, "0" * 64)
        con = sqlite3.connect(self.staged / "var" / "ub.db")
        con.execute("INSERT INTO audio_file VALUES (9, 1, '../../elsewhere.mp3', 3)")
        con.commit()
        con.close()
        with self.assertRaisesRegex(host.Refused, "not a name under"):
            self.heard()
        self.assertFalse((self.t / "elsewhere.mp3").exists())


class Modelled(Laid):
    def test_the_model_is_the_one_the_build_names(self):
        self.assertIsNone(host.modelled(self.h, self.log))           # a host without it
        d = self.h.app / host.MODEL
        d.mkdir(parents=True)
        cfg = {"sha256": {"a.bin": sha(b"weights"), "sub/b.json": sha(b"{}")}}
        with mock.patch.object(config, "embed", lambda: cfg):
            with self.assertRaisesRegex(host.Refused, "not the one this build names .a.bin."):
                host.modelled(self.h, self.log)
            (d / "sub").mkdir()
            (d / "a.bin").write_bytes(b"weights")
            (d / "sub" / "b.json").write_bytes(b"{}")
            host.modelled(self.h, self.log)
            self.assertIn("held to its digests", self.said[-1])
            (d / "a.bin").write_bytes(b"others!")
            with self.assertRaisesRegex(host.Refused, "a.bin"):
                host.modelled(self.h, self.log)
            # Where the config has not moved since the live tree's, the files are not read again.
            (self.h.app / "sources.toml").write_text('[embed.sha256]\n"a.bin" = "%s"\n"sub/b.json" = "%s"\n' % tuple(cfg["sha256"].values()))
            host.modelled(self.h, self.log)
            self.assertNotIn("held to its digests", self.said[-1])

    def test_the_unit_must_allow_the_models_memory(self):
        (self.h.app / host.MODEL).mkdir(parents=True)
        self.h.unit = "ubsite"
        for most, ok in (("6442450944", True), ("infinity", True), ("4294967296", False), ("", False)):
            with self.subTest(most), mock.patch.object(host, "run", lambda argv, **k: mock.Mock(returncode=0, stdout=most + "\n")), \
                    mock.patch.object(config, "embed", lambda: {"sha256": {}}):
                if ok:
                    host.modelled(self.h, self.log)
                else:
                    with self.assertRaisesRegex(host.Refused, "needs 6G"):
                        host.modelled(self.h, self.log)


class Status(Laid):
    def service_line(self, healthz: dict) -> list[str]:
        lines = []
        with mock.patch.object(host, "ask", lambda port, path, data=None, timeout=20: (200, json.dumps(healthz).encode())):
            self.assertEqual(host.status(self.h, log=lines.append), 0)
        return [line for line in lines if line.startswith("the service on port")]

    def test_it_says_the_python_the_service_runs_where_the_service_says(self):
        got = {"ok": True, "built_at": "2026-12-18T09:00:00", "meaning": True}
        self.assertEqual(self.service_line({**got, "python": "3.12.16"}),
                         ["the service on port 1: ok true, the build of 2026-12-18T09:00:00, meaning true, Python 3.12.16"])
        self.assertEqual(self.service_line(got), ["the service on port 1: ok true, the build of 2026-12-18T09:00:00, meaning true"])


class Venv(unittest.TestCase):
    """venv() itself, with a stand-in for uv (tests/fake_uv.py): made of the
    Python the requirements' .python-version pins, made anew where it is of
    another, and compiled at every sync (Tigran, 2026-12-18).  Everywhere
    else in these tests venv() is a stand-in itself."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = pathlib.Path(t.name).resolve()
        (self.t / "bin").mkdir()
        self.log = self.t / "uv.log"
        self.h = host.Host(base=self.t / "srv", unit="", port=1, uv=str(fake_uv.write(self.t / "bin")))
        self.tree = self.h.base / "app"
        self.tree.mkdir(parents=True)
        (self.tree / "requirements.txt").write_text("fastapi==1\n")
        self.said = []
        p = mock.patch.dict(os.environ, {"UV_LOG": str(self.log)})
        p.start()
        self.addCleanup(p.stop)

    def make(self, pin, offline=False):
        (self.tree / ".python-version").write_text(pin + "\n")
        before = len(fake_uv.calls(self.log))
        host.venv(self.h, self.tree, self.tree / "requirements.txt", offline=offline,
                  log=lambda *a, **k: self.said.append(" ".join(a)))
        return fake_uv.calls(self.log)[before:]

    def python(self):
        return os.readlink(self.tree / ".venv" / "bin" / "python")

    def test_made_of_the_pin_and_compiled(self):
        calls = self.make("3.12.16")
        self.assertEqual([c.split()[:2] for c in calls], [["python", "install"], ["venv", "-q"], ["pip", "sync"]])
        self.assertIn("--no-bin 3.12.16", calls[0])
        self.assertIn("--managed-python --python 3.12.16", calls[1])
        self.assertIn("--compile-bytecode", calls[2])
        self.assertIn("/python/cpython-3.12.16-linux-x86_64-gnu/", self.python())

    def test_a_venv_of_the_pin_is_only_synced(self):
        self.make("3.12.16")
        calls = self.make("3.12.16", offline=True)
        self.assertEqual(len(calls), 1, calls)
        self.assertTrue(calls[0].startswith("pip sync -q --compile-bytecode"), calls)
        self.assertIn("--offline", calls[0])
        self.assertEqual(self.said, [])

    def test_a_venv_of_another_patch_is_made_anew(self):
        self.make("3.12.16")
        (self.tree / ".venv" / "mine").write_text("left by the venv before\n")
        calls = self.make("3.12.17")
        self.assertEqual([c.split()[:2] for c in calls], [["python", "install"], ["venv", "-q"], ["pip", "sync"]])
        self.assertIn("/python/cpython-3.12.17-linux-x86_64-gnu/", self.python())
        self.assertFalse((self.tree / ".venv" / "mine").exists())
        self.assertTrue(any("is not of Python 3.12.17: made anew" in s for s in self.said), self.said)
        # and back, as `back` past a build that moved the pin does
        self.make("3.12.16")
        self.assertIn("/python/cpython-3.12.16-linux-x86_64-gnu/", self.python())

    def test_a_venv_of_the_minor_versions_link_is_made_anew_for_a_patch(self):
        """What every host had before the pin was a patch's: a venv made for
        "3.12", reaching its Python by the link uv moves (trap 107)."""
        self.make("3.12")
        self.assertIn("/python/cpython-3.12-linux-x86_64-gnu/", self.python())
        self.assertEqual(len(self.make("3.12", offline=True)), 1)          # a build pinned so: in step
        calls = self.make("3.12.16")
        self.assertEqual(len(calls), 3, calls)
        self.assertIn("/python/cpython-3.12.16-linux-x86_64-gnu/", self.python())
        # `back` to a build pinned so: a venv of one of its patches is in step
        self.assertEqual(len(self.make("3.12", offline=True)), 1)
        self.assertEqual(len(self.make("3.1")), 3)                   # not 3.12's prefix as a string
        self.assertIn("/python/cpython-3.1-linux-x86_64-gnu/", self.python())

    def test_a_venv_whose_python_is_gone_is_made_anew(self):
        self.make("3.12.16")
        (self.h.base / "python" / "cpython-3.12.16-linux-x86_64-gnu" / "bin" / "python3.12").unlink()
        calls = self.make("3.12.16")
        self.assertEqual(len(calls), 3, calls)
        self.assertTrue(os.access(self.tree / ".venv" / "bin" / "python", os.X_OK))

    def test_an_interpreter_outside_the_base_is_refused(self):
        (self.tree / ".python-version").write_text("3.12.16\n")
        (self.tree / ".venv" / "bin").mkdir(parents=True)
        elsewhere = self.t / "cpython-3.12.16-linux-x86_64-gnu" / "bin"
        elsewhere.mkdir(parents=True)
        (elsewhere / "python3.12").write_text("#!/bin/sh\n")
        (elsewhere / "python3.12").chmod(0o755)
        os.symlink(elsewhere / "python3.12", self.tree / ".venv" / "bin" / "python")
        with self.assertRaisesRegex(host.Refused, "outside"):
            host.venv(self.h, self.tree, self.tree / "requirements.txt", log=lambda *a, **k: None)


class Preflight(unittest.TestCase):
    """The real one: a staged tree is started where it lies and asked."""

    def test_the_staged_build_is_started_asked_and_stopped(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        h = host.Host(base=pathlib.Path(t.name).resolve() / "srv", unit="")
        staged = h.builds / "build-x"
        (staged / ".venv" / "bin").mkdir(parents=True)
        os.symlink(sys.executable, staged / ".venv" / "bin" / "python")
        (staged / "uvicorn").mkdir()
        (staged / "var").mkdir()
        # What stands for the server: it answers /healthz from a file, writes
        # as the app does where it runs, and says where it was started.
        (staged / "uvicorn" / "__main__.py").write_text(
            "import http.server, json, os, pathlib, sys\n"
            "port = int(sys.argv[sys.argv.index('--port') + 1])\n"
            "pathlib.Path('var/state').mkdir(parents=True, exist_ok=True)\n"
            "pathlib.Path('var/state/visits.db').write_text('x')\n"
            "pathlib.Path('var/started.json').write_text(json.dumps({'pid': os.getpid(), 'argv': sys.argv[1:], 'cwd': os.getcwd(),"
            " 'visits': os.environ.get('UB_VISITS'), 'meaning': os.environ.get('UB_MEANING')}))\n"
            "class H(http.server.BaseHTTPRequestHandler):\n"
            "    def log_message(self, *a): pass\n"
            "    def do_GET(self):\n"
            "        body = pathlib.Path('healthz.json').read_bytes() if self.path == '/healthz' else b'a page'\n"
            "        self.send_response(404 if self.path == '/1:1' and os.path.exists('no-section') else 200)\n"
            "        self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)\n"
            "http.server.HTTPServer(('127.0.0.1', port), H).serve_forever()\n")
        m = {**Answered.M, "build": "build-x"}
        (staged / "healthz.json").write_text(json.dumps(Answered.GOT))
        said = []
        host.preflight(h, staged, m, log=lambda *a, **k: said.append(a[0]))
        started = json.loads((staged / "var" / "started.json").read_text())
        self.assertEqual((started["cwd"], started["visits"], started["meaning"]), (str(staged), "off", "off"))
        self.assertEqual(started["argv"][:3], ["ubsite.app:app", "--host", "127.0.0.1"])
        with self.assertRaises(ProcessLookupError, msg="the staged build was left running"):
            os.kill(started["pid"], 0)
        self.assertFalse((staged / "var" / "state").exists(), "what it wrote as it ran was left in the build")
        (staged / "no-section").write_text("")
        with self.assertRaisesRegex(host.Refused, "answered 404 for /1:1"):
            host.preflight(h, staged, m, log=lambda *a, **k: None)
        (staged / "no-section").unlink()
        # An answer that is not the manifest's is final here, and not waited out.
        (staged / "healthz.json").write_text(json.dumps({**Answered.GOT, "schema": 4, "ok": False}))
        began = time.monotonic()
        with self.assertRaisesRegex(host.Refused, "did not answer as its manifest says: on port .*schema is 4"):
            host.preflight(h, staged, m, log=lambda *a, **k: None, wait=60)
        self.assertLess(time.monotonic() - began, 20)
        with self.assertRaises(ProcessLookupError):
            os.kill(json.loads((staged / "var" / "started.json").read_text())["pid"], 0)


class Writes(unittest.TestCase):
    """Every write of tools/host.py is in one of the functions that hold
    their target to the host's base, as tests/test_no_writes.py holds the
    build to this project.  What git and uv write is theirs, each given a
    place under the base by the function that runs it."""

    WRITERS = {"_under", "_mkdir", "_write", "_link", "_copy", "_remove", "_rename", "_log", "_lockfile", "_extract"}
    MORE = re.compile(r"\.mkdir\(|os\.link\(|os\.makedirs\(|\.extractall\(|\.extract\(|\.chmod\(|os\.chmod\(|os\.truncate\(")

    def setUp(self):
        self.src = (ROOT / "tools" / "host.py").read_text(encoding="utf-8")
        self.spans = {f.name: (f.lineno, f.end_lineno) for f in ast.parse(self.src).body if isinstance(f, ast.FunctionDef)}

    def hits(self, src):
        found = [m for pattern in (WRITE_OPEN, WRITERS, self.MORE) for m in pattern.finditer(src)]
        return sorted({(src[:m.start()].count("\n") + 1, m.group(0)) for m in found})

    def test_every_write_is_in_a_function_that_holds_its_target(self):
        self.assertTrue(self.WRITERS <= set(self.spans), self.WRITERS - set(self.spans))
        outside = [f"{line}: {text}" for line, text in self.hits(self.src)
                   if not any(a <= line <= b for name, (a, b) in self.spans.items() if name in self.WRITERS)]
        self.assertEqual(outside, [], "a write outside the functions that hold their target to the base")
        lines = self.src.splitlines()
        for name in sorted(self.WRITERS - {"_under"}):
            a, b = self.spans[name]
            body = "\n".join(lines[a - 1:b])
            self.assertTrue("_under(h, " in body or "_mkdir(h, " in body, f"{name} does not hold its target to the base")
            self.assertGreater(len([1 for _line, text in self.hits(body)]), 0, f"{name} writes nothing: no writer")

    def test_the_patterns_see_a_write(self):
        for line in ('p.write_text("x")', 'open(p, "wb")', "os.replace(a, b)", "shutil.rmtree(p)", "p.mkdir()", "os.link(a, b)",
                     "t.extractall(p)", "p.unlink()", "os.symlink(a, b)", "os.open(p, os.O_RDWR | os.O_CREAT)", "shutil.copy2(a, b)"):
            self.assertEqual(len(self.hits(f"def f():\n    {line}\n")), 1, line)

    def test_the_token_comes_from_its_file_and_from_nowhere_else(self):
        self.assertNotIn("ubsite_data.token", self.src)
        self.assertNotIn("ubsite_data.store(", self.src)
        self.assertNotRegex(self.src, r"GH_TOKEN|GITHUB_TOKEN|\"gh\"")


if __name__ == "__main__":
    unittest.main()
