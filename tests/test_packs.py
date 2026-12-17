"""The recordings as published: the packs, their lists, and the way there and back.

The recordings are published in a release of ubsite-data, a paper's files to a
pack (tools/audio/packs.py; GitHub issue 19), sent by tools/audio/publish.py
and brought back by tools/audio/fetch.py, which a host is to run.  Held here:
that a pack is the same bytes whatever the day or the machine; that the packs'
lists are the file lists', pack for pack, which a machine with no recording
can say; that nothing is taken from a pack that is not its line's and its
list's; and the journey itself, against a stand-in for GitHub's API on this
machine, since the real one is met once, when a release is made.

The stand-in keeps a release's files in memory and answers the few calls
tools/ubsite_data.py makes, as GitHub's documentation has them: a draft is
found by listing and by no tag, a file's bytes are at another address, which
refuses a request that brings the token, and a published release is locked
where the repository says so.
"""

import contextlib
import hashlib
import http.server
import io
import json
import pathlib
import sys
import tarfile
import tempfile
import threading
import unittest
import urllib.parse
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build import audio, config, problems  # noqa: E402
from tools import ubsite_data  # noqa: E402
from tools.audio import fetch, packs, publish  # noqa: E402

REPO = "someone/store"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tar_of(members) -> bytes:
    """A tar made any way but the tool's: [(name, bytes)] or TarInfo pairs."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, body in members:
            info = name if isinstance(name, tarfile.TarInfo) else tarfile.TarInfo(name)
            if not isinstance(name, tarfile.TarInfo):
                info.size = len(body)
            tar.addfile(info, io.BytesIO(body) if info.isreg() else None)
    return buf.getvalue()


class Format(unittest.TestCase):
    FILES = {"paper001/P001_00.mp3": b"a" * 700, "paper001/P001_01.mp3": b"b" * 10}

    def members(self, files=None):
        return tuple((name, len(body), sha(body)) for name, body in (files or self.FILES).items())

    def pack(self, files=None, digest=True):
        members = self.members(files)
        data = packs.build(members, (files or self.FILES).__getitem__)
        return data, packs.Pack("t", "master", 1, "t-001.tar", members, len(data), sha(data) if digest else None)

    def test_the_same_files_give_the_same_bytes_on_any_day(self):
        """A known answer: a change of tarfile's that moved a pack's bytes
        would make every published pack another than its line."""
        data, _ = self.pack()
        self.assertEqual(sha(data), "f4eb12eaba83e0d2ec81ad65efff77cd62c27ec48183368b6a035031c2477721")
        self.assertEqual(len(data), 10240)

    def test_its_size_is_what_the_lists_foretell(self):
        for sizes in ([0], [1], [511], [512], [513], [700, 10], [10240], [5000, 3000, 9000, 1], [10240 * 3 - 1024 - 512]):
            files = {f"f{i:02d}.mp3": bytes(n) for i, n in enumerate(sizes)}
            with self.subTest(sizes=sizes):
                data, _ = self.pack(files)
                self.assertEqual(len(data), packs.size_of(self.members(files)))
                self.assertEqual(len(data) % packs.RECORD, 0)

    def test_nothing_of_the_day_or_the_machine_is_in_it(self):
        data, _ = self.pack()
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            infos = tar.getmembers()
        self.assertEqual([i.name for i in infos], list(self.FILES))
        for i in infos:
            self.assertEqual((i.mtime, i.uid, i.gid, i.uname, i.gname, i.mode, i.isreg()), (0, 0, 0, "", "", 0o644, True))

    def test_a_file_that_is_not_its_list_s_does_not_go_in(self):
        members = self.members()
        for files in ({**self.FILES, "paper001/P001_01.mp3": b"b" * 11}, {**self.FILES, "paper001/P001_01.mp3": b"c" * 10}):
            with self.assertRaises(packs.Wrong) as e:
                packs.build(members, files.__getitem__)
            self.assertEqual((e.exception.code, e.exception.where), ("audio-changed", "paper001/P001_01.mp3"))

    def test_a_pack_gives_its_files_back(self):
        data, pack = self.pack()
        self.assertEqual(packs.unpack(data, pack), list(self.FILES.items()))

    def test_a_pack_that_is_not_its_line_s_is_not_opened(self):
        data, pack = self.pack()
        flipped = data[:600] + bytes([data[600] ^ 1]) + data[601:]
        for bad in (flipped, data + bytes(packs.RECORD), data[:-packs.RECORD]):
            with self.assertRaises(packs.Wrong) as e:
                packs.unpack(bad, pack)
            self.assertEqual(e.exception.code, "pack-changed")

    def test_nothing_is_taken_on_a_pack_s_word(self):
        """With no line to hold it to, a pack must still be its list's: its
        names, in order, each a file of its size and SHA-256."""
        _, pack = self.pack(digest=False)
        a, b = self.FILES.items()
        link = tarfile.TarInfo(b[0])
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        for what, members, code in (
                ("a file too many", [a, b, ("paper001/extra.mp3", b"x")], "pack-members"),
                ("a file too few", [a], "pack-members"),
                ("another name", [a, ("../../outside.mp3", b[1])], "pack-members"),
                ("another order", [b, a], "pack-members"),
                ("a link for a file", [a, (link, b"")], "pack-members"),
                ("another size", [a, (b[0], b[1] + b"b")], "pack-members"),
                ("other bytes", [a, (b[0], b"c" * 10)], "audio-changed")):
            data = tar_of(members)
            with self.subTest(what):
                with self.assertRaises(packs.Wrong) as e:
                    packs.unpack(data, packs.Pack("t", "master", 1, "t-001.tar", pack.members, len(data), None))
                self.assertEqual(e.exception.code, code)

    def test_a_file_s_paper_is_the_first_number_in_its_name(self):
        self.assertEqual([packs.paper_of(n) for n in ("paper005/P005_01.mp3", "5-01.webm", "139-09-10.mp3", "00-00.mp3")],
                         [5, 5, 139, 0])
        self.assertEqual((packs.pack_name("mh", "master", 5), packs.pack_name("mh", "compact", 139)),
                         ("mh-005.tar", "mh-compact-139.tar"))
        with self.assertRaises(packs.Wrong):
            packs.paper_of("readme.txt")


class Lists(unittest.TestCase):
    """data/audio/<key>-packs.tsv against the file lists: no recording is read."""

    def setUp(self):
        self.sources = {k: s for k, s in config.audio().items() if s.get("release")}

    def test_each_human_reading_is_published_and_the_store_is_named(self):
        self.assertEqual(sorted(self.sources), sorted(k for k, s in config.audio().items() if s["kind"] == "human"))
        self.assertRegex(config.store()["repo"], r"^[\w.-]+/ubsite-data$")
        self.assertNotIn("ubsite-data", config.load())

    def test_the_packs_are_the_file_lists_a_paper_to_a_pack(self):
        for key in self.sources:
            listed = packs.listed(key)          # Wrong, where the two disagree in any pack
            with self.subTest(key):
                for kind in packs.KINDS:
                    files = packs.files(key, kind)
                    mine = [p for p in listed if p.kind == kind]
                    self.assertEqual([p.paper for p in mine], sorted({packs.paper_of(n) for n in files}))
                    packed = [n for p in mine for n, _b, _s in p.members]
                    self.assertEqual(len(packed), len(files))
                    self.assertEqual(sorted(packed), sorted(files), "every file is in one pack, and one only")
                    for p in mine:
                        self.assertEqual(p.name, packs.pack_name(key, kind, p.paper))
                        self.assertEqual([n for n, _b, _s in p.members], [n for n in files if packs.paper_of(n) == p.paper],
                                         "a pack's files are its paper's, in their list's order")
                        self.assertEqual([(b, s) for _n, b, s in p.members], [files[n] for n, _b, _s in p.members])
                        self.assertLess(p.bytes, packs.LIMIT)

    def test_a_release_holds_no_more_than_github_allows(self):
        for tag, keys in publish.releases(config.audio()).items():
            names = [p.name for key in keys for p in packs.listed(key)]
            self.assertEqual(len(names), len(set(names)), f"{tag}: two packs of one name")
            self.assertLessEqual(len(names), 1000, f"{tag}: a release holds 1,000 files")

    def test_no_build_reads_them(self):
        """They are the tools' and a host's: the database is the same without them."""
        for d in ("build", "ubsite", "offline"):
            for p in sorted((ROOT / d).rglob("*.py")):
                self.assertNotIn("-packs.tsv", p.read_text(encoding="utf-8"), p.relative_to(ROOT).as_posix())


class Made(unittest.TestCase):
    """A reading of four files in two papers, with its compact copy, made in a
    temporary directory, and its packs' list as the tool writes it."""

    MASTERS = {"paper001/P001_00.mp3": b"m" * 1000, "paper001/P001_01.mp3": b"n" * 2000,
               "paper002/P002_00.mp3": b"o" * 600, "paper002/P002_01.mp3": b"p" * 20000}
    COPIES = {"paper001/P001_00.webm": b"c" * 100, "paper001/P001_01.webm": b"d" * 200,
              "paper002/P002_00.webm": b"e" * 60, "paper002/P002_01.webm": b"f" * 2000}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = pathlib.Path(self.tmp.name)
        self.data, self.masters, self.copy, self.into = t / "data", t / "masters", t / "copy", t / "into"
        self.data.mkdir()
        for at, files in ((self.masters, self.MASTERS), (self.copy, self.COPIES)):
            for name, body in files.items():
                (at / name).parent.mkdir(parents=True, exist_ok=True)
                (at / name).write_bytes(body)
        (self.data / "t-files.tsv").write_text("file\tbytes\tduration_ms\tsha256\n" + "".join(
            f"{n}\t{len(b)}\t60000\t{sha(b)}\n" for n, b in self.MASTERS.items()))
        (self.data / "t-compact.tsv").write_text("# made here\nfile\tbytes\tduration_ms\tsha256\tmaster_sha256\n" + "".join(
            f"{n}\t{len(b)}\t60000\t{sha(b)}\t{'a' * 64}\n" for n, b in self.COPIES.items()))
        self.src = {"kind": "human", "label": "Test", "release": "recordings-t", "path": self.masters,
                    "compact": {"kbps": 16, "root": "var/audio/compact/t", "path": self.copy}}
        patch = mock.patch.object(audio, "DATA", self.data)
        patch.start()
        self.addCleanup(patch.stop)
        report = problems.Report()
        made = packs.made("t", self.src, report, log=lambda *a, **k: None)
        self.assertEqual(report.problems, [])
        (self.data / "t-packs.tsv").write_text(packs.text("t", made), encoding="utf-8")
        self.wanted = packs.listed("t")

    def make(self, pack):
        return packs.build(pack.members, packs.reader(self.src, pack.kind))


class TheList(Made):
    def test_it_is_four_packs_and_reads_back_as_made(self):
        self.assertEqual([(p.name, p.kind, p.paper, len(p.members)) for p in self.wanted],
                         [("t-001.tar", "master", 1, 2), ("t-002.tar", "master", 2, 2),
                          ("t-compact-001.tar", "compact", 1, 2), ("t-compact-002.tar", "compact", 2, 2)])
        for p in self.wanted:
            self.assertEqual(sha(self.make(p)), p.sha256)

    def test_the_command_holds_the_machine_s_files_to_the_lists(self):
        said = io.StringIO()
        with mock.patch.object(config, "audio", return_value={"t": self.src}), \
                contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            self.assertEqual(packs.main([]), 0)
            (self.masters / "paper002/P002_00.mp3").write_bytes(b"O" * 600)       # the same size, other bytes
            self.assertEqual(packs.main([]), 1)
        self.assertIn("as listed", said.getvalue())
        self.assertIn("audio-changed", said.getvalue())
        self.assertIn("paper002/P002_00.mp3", said.getvalue())

    def test_a_list_that_is_not_the_file_lists_is_refused(self):
        path = self.data / "t-packs.tsv"
        good = path.read_text().split("\n")
        row = good[5].split("\t")
        for what, lines, code in (
                ("a pack of another size", good[:5] + ["\t".join(row[:4] + [str(int(row[4]) + 512), row[5]])] + good[6:], "pack-list"),
                ("a pack left out", good[:5] + good[6:], "pack-unlisted"),
                ("a pack no file is in", good[:6] + ["\t".join(["t-003.tar", "master", "3", "1", "10240", "a" * 64])] + good[6:], "pack-unknown"),
                ("no SHA-256", good[:5] + ["\t".join(row[:5] + ["-"])] + good[6:], "pack-list")):
            path.write_text("\n".join(lines))
            with self.subTest(what):
                with self.assertRaises(packs.Wrong) as e:
                    packs.listed("t")
                self.assertEqual(e.exception.code, code)


class Fake:
    """GitHub's releases, as far as tools/ubsite_data.py asks of them."""

    def __init__(self):
        self.releases, self.assets, self.n = {}, {}, 0
        self.locked = True                  # the repository's Release immutability
        self.hash = sha                     # what a file sent is hashed as
        self.script = []                    # (method, part of the path, what to do), each used once
        self.seen = []                      # (method, path, with the token)
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, status, payload=None, headers=None, raw=None):
                body = raw if raw is not None else (b"" if payload is None else json.dumps(payload).encode())
                self.send_response(status)
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def handle_one(self, method):
                u = urllib.parse.urlsplit(self.path)
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                fake.seen.append((method, u.path, "Authorization" in self.headers))
                for i, (m, part, act) in enumerate(fake.script):
                    if m == method and part in self.path:
                        del fake.script[i]
                        return act(self, u, body)
                return fake.route(self, method, u, body)

            def do_GET(self):
                self.handle_one("GET")

            def do_POST(self):
                self.handle_one("POST")

            def do_PATCH(self):
                self.handle_one("PATCH")

            def do_DELETE(self):
                self.handle_one("DELETE")

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def new(self) -> int:
        self.n += 1
        return self.n

    def shown(self, a):
        return {k: v for k, v in a.items() if k not in ("data", "release")}

    def add(self, release, name, data, state="uploaded"):
        a = {"id": self.new(), "release": release["id"], "name": name, "state": state, "size": len(data),
             "digest": f"sha256:{self.hash(data)}", "data": data}
        self.assets[a["id"]] = a
        return a

    def route(self, h, method, u, body):
        q = dict(urllib.parse.parse_qsl(u.query))
        parts = u.path.strip("/").split("/")
        if parts[0] == "blob":
            if "Authorization" in h.headers:
                return h.answer(400, raw=b"a signed address refuses a token")
            return h.answer(200, raw=self.assets[int(parts[1])]["data"])
        up = parts[0] == "up"
        parts = parts[1:] if up else parts
        if parts[:3] != ["repos", *REPO.split("/")] or "Authorization" not in h.headers:
            return h.answer(404, {"message": "Not Found"})
        rest = parts[3:]
        page = lambda rows: rows[(int(q.get("page", 1)) - 1) * int(q["per_page"]):][:int(q["per_page"])]  # noqa: E731
        if rest == ["immutable-releases"]:
            return h.answer(200, {"enabled": self.locked, "enforced_by_owner": False})
        if rest == ["releases"] and method == "GET":
            return h.answer(200, page(list(self.releases.values())))
        if rest == ["releases"] and method == "POST":
            want = json.loads(body)
            r = {"id": self.new(), "tag_name": want["tag_name"], "name": want["name"], "body": want["body"],
                 "draft": want["draft"], "immutable": False, "html_url": f"{self.base}/r"}
            self.releases[r["id"]] = r
            return h.answer(201, r)
        if rest[:2] == ["releases", "tags"]:
            found = [r for r in self.releases.values() if r["tag_name"] == rest[2] and not r["draft"]]
            return h.answer(200, found[0]) if found else h.answer(404, {"message": "Not Found"})
        if rest[:2] == ["releases", "assets"]:
            a = self.assets.get(int(rest[2]))
            if a is None:
                return h.answer(404, {"message": "Not Found"})
            if method == "DELETE":
                if self.releases[a["release"]]["immutable"]:
                    return h.answer(422, {"message": "Cannot delete assets from an immutable release"})
                del self.assets[a["id"]]
                return h.answer(204)
            return h.answer(302, headers={"Location": f"{self.base}/blob/{a['id']}"})
        r = self.releases.get(int(rest[1]))
        if r is None:
            return h.answer(404, {"message": "Not Found"})
        if rest[2:] == ["assets"] and method == "GET":
            return h.answer(200, page([self.shown(a) for a in self.assets.values() if a["release"] == r["id"]]))
        if rest[2:] == ["assets"] and method == "POST" and up:
            if r["immutable"]:
                return h.answer(422, {"message": "Cannot upload assets to an immutable release"})
            if any(a["release"] == r["id"] and a["name"] == q["name"] for a in self.assets.values()):
                return h.answer(422, {"message": "Validation Failed", "errors": [{"code": "already_exists"}]})
            return h.answer(201, self.shown(self.add(r, q["name"], body)))
        if len(rest) == 2 and method == "PATCH":
            want = json.loads(body)
            if want.get("draft") is False and r["draft"]:
                r["draft"], r["immutable"] = False, self.locked
            return h.answer(200, r)
        if len(rest) == 2 and method == "DELETE":
            del self.releases[r["id"]]
            return h.answer(204)
        return h.answer(404, {"message": "Not Found"})


class Journey(Made):
    def setUp(self):
        super().setUp()
        self.fake = Fake()
        self.addCleanup(self.fake.close)
        self.slept = []
        self.store = ubsite_data.Store(REPO, "a-token", api=self.fake.base, uploads=self.fake.base + "/up",
                                       sleep=self.slept.append, log=lambda *a, **k: None)
        self.release = self.store.draft("recordings-t", "The recordings", "notes", "main")

    def send(self, make=None):
        return publish.upload(self.store, self.release, self.wanted, make or self.make, log=lambda *a, **k: None)

    def on(self):
        return {a["name"]: a for a in self.store.assets(self.release)}

    def bring(self, **kw):
        return fetch.fetch(self.store, self.store.release("recordings-t"), self.wanted, self.into,
                           log=lambda *a, **k: None, **kw)

    def there(self):
        return {p.relative_to(self.into).as_posix(): p.read_bytes() for p in self.into.rglob("*") if p.is_file()}


class Sent(Journey):
    def test_every_pack_goes_and_what_is_there_is_passed_over(self):
        self.assertEqual(self.send(), (4, 0))
        self.assertEqual(publish.verify(self.store, self.release, self.wanted), [])
        self.assertEqual({n: a["digest"] for n, a in self.on().items()},
                         {p.name: f"sha256:{p.sha256}" for p in self.wanted})
        self.assertEqual(self.send(), (0, 4))

    def test_stopped_it_goes_on_from_where_it_was(self):
        def twice_then_stop(pack, n=[0]):
            n[0] += 1
            if n[0] > 2:
                raise KeyboardInterrupt
            return self.make(pack)
        with self.assertRaises(KeyboardInterrupt):
            self.send(twice_then_stop)
        self.assertEqual(sorted(self.on()), ["t-001.tar", "t-002.tar"])
        self.assertEqual(self.send(), (2, 2))
        self.assertEqual(publish.verify(self.store, self.release, self.wanted), [])

    def test_a_file_that_is_there_and_is_not_its_line_s_is_replaced(self):
        self.fake.add(self.release, "t-002.tar", b"not the pack")
        self.assertEqual(self.send(), (4, 0))
        self.assertEqual(publish.verify(self.store, self.release, self.wanted), [])

    def test_a_file_no_list_names_stops_it(self):
        self.fake.add(self.release, "stray.tar", b"x")
        with self.assertRaises(packs.Wrong) as e:
            self.send()
        self.assertEqual((e.exception.code, e.exception.where), ("release-unlisted", "stray.tar"))
        self.assertEqual(sorted(self.on()), ["stray.tar"])

    def test_a_wait_github_asks_for_is_kept(self):
        self.fake.script.append(("POST", "name=t-001.tar", lambda h, u, body: h.answer(
            403, {"message": "You have exceeded a secondary rate limit"}, {"Retry-After": "7"})))
        self.assertEqual(self.send(), (4, 0))
        self.assertEqual(self.slept, [7.0])

    def test_what_a_failed_try_left_behind_is_removed(self):
        """GitHub's own account of it: a 502 may leave an empty file of the
        name, and the name is then taken."""
        def fail(h, u, body):
            self.fake.add(self.release, "t-001.tar", b"", state="starter")
            h.answer(502, raw=b"Bad Gateway")
        self.fake.script.append(("POST", "name=t-001.tar", fail))
        self.assertEqual(self.send(), (4, 0))
        self.assertEqual(publish.verify(self.store, self.release, self.wanted), [])
        self.assertEqual(len(self.slept), 1)

    def test_a_pack_github_has_otherwise_is_removed_and_said(self):
        self.fake.hash = lambda data: "0" * 64
        with self.assertRaises(packs.Wrong) as e:
            self.send()
        self.assertEqual((e.exception.code, e.exception.where), ("pack-sent", "t-001.tar"))
        self.assertEqual(self.on(), {})

    def test_a_pack_made_of_files_since_changed_is_not_sent(self):
        (self.masters / "paper001/P001_00.mp3").write_bytes(b"M" * 1000)
        with self.assertRaises(packs.Wrong) as e:
            self.send()
        self.assertEqual(e.exception.code, "audio-changed")
        self.assertEqual(self.on(), {})


class Held(Journey):
    def test_a_release_that_is_not_the_lists_is_said_line_by_line(self):
        self.send()
        on = self.on()
        self.store.remove(on["t-001.tar"])
        self.fake.add(self.release, "stray.tar", b"x")
        self.fake.assets[on["t-compact-002.tar"]["id"]]["digest"] = "sha256:" + "0" * 64
        wrong = publish.verify(self.store, self.release, self.wanted)
        self.assertEqual([w.split(":")[0] for w in wrong], ["stray.tar", "t-001.tar", "t-compact-002.tar"])

    def test_only_a_draft_that_verifies_is_published_and_only_where_it_is_then_locked(self):
        with self.assertRaises(SystemExit) as e:
            publish.publish(self.store, self.release, self.wanted)
        self.assertIn("not the lists'", str(e.exception))
        self.send()
        self.fake.locked = False
        with self.assertRaises(SystemExit) as e:
            publish.publish(self.store, self.release, self.wanted)
        self.assertIn("does not lock", str(e.exception))
        self.assertTrue(self.store.release("recordings-t")["draft"])
        self.fake.locked = True
        got = publish.publish(self.store, self.release, self.wanted)
        self.assertEqual((got["draft"], got["immutable"]), (False, True))
        with self.assertRaises(SystemExit) as e:
            publish.publish(self.store, self.store.release("recordings-t"), self.wanted)
        self.assertIn("published already", str(e.exception))

    def test_a_draft_is_found_though_no_tag_finds_it(self):
        self.assertEqual(self.store.release("recordings-t")["id"], self.release["id"])
        self.assertIsNone(self.store.release("recordings-none"))
        self.assertIn(("GET", f"/repos/{REPO}/releases/tags/recordings-t", True), self.fake.seen)


class Brought(Journey):
    def setUp(self):
        super().setUp()
        self.send()
        self.right = {f"masters/t/{n}": b for n, b in self.MASTERS.items()} | {f"compact/t/{n}": b for n, b in self.COPIES.items()}

    def test_every_file_comes_back_as_it_went(self):
        self.assertEqual(self.bring(), (4, 0, 8))
        self.assertEqual(self.there(), self.right)
        self.assertEqual(self.bring(), (0, 4, 0))
        self.assertEqual(self.bring(verify=True), (0, 4, 0))

    def test_published_it_is_found_by_its_tag(self):
        publish.publish(self.store, self.release, self.wanted)
        self.assertFalse(self.store.release("recordings-t")["draft"])
        self.assertEqual(self.bring(), (4, 0, 8))
        self.assertEqual(self.there(), self.right)

    def test_the_token_does_not_follow_to_the_address_a_file_is_at(self):
        self.bring()
        blobs = [s for s in self.fake.seen if s[1].startswith("/blob/")]
        self.assertEqual(len(blobs), 4)
        self.assertEqual({with_token for _m, _p, with_token in blobs}, {False})
        self.assertEqual({with_token for _m, path, with_token in self.fake.seen if path.startswith("/repos/")}, {True})

    def test_only_what_is_missing_is_fetched_and_written(self):
        self.bring()
        (self.into / "masters/t/paper002/P002_01.mp3").unlink()
        before = {n: (self.into / n).stat().st_mtime_ns for n in self.right if (self.into / n).exists()}
        self.assertEqual(self.bring(), (1, 3, 1))
        self.assertEqual(self.there(), self.right)
        self.assertEqual({n: (self.into / n).stat().st_mtime_ns for n in before}, before)

    def test_nothing_is_written_from_a_pack_that_is_not_its_line_s(self):
        a = self.fake.assets[self.on()["t-001.tar"]["id"]]
        a["data"] = a["data"][:600] + bytes([a["data"][600] ^ 1]) + a["data"][601:]
        with self.assertRaises(packs.Wrong) as e:
            self.bring()
        self.assertEqual((e.exception.code, e.exception.where), ("pack-changed", "t-001.tar"))
        self.assertEqual(self.there(), {})

    def test_a_file_that_is_there_and_is_not_its_list_s_is_never_written_over(self):
        at = self.into / "masters/t/paper001/P001_01.mp3"
        at.parent.mkdir(parents=True)
        at.write_bytes(b"x" * 1999)
        with self.assertRaises(packs.Wrong) as e:
            self.bring()
        self.assertEqual(e.exception.code, "audio-changed")
        self.assertEqual(self.there(), {"masters/t/paper001/P001_01.mp3": b"x" * 1999})
        at.write_bytes(b"x" * 2000)                                   # its size, and other bytes
        self.assertEqual(self.bring(), (4, 0, 7))
        with self.assertRaises(packs.Wrong) as e:
            self.bring(verify=True)
        self.assertEqual(e.exception.code, "audio-changed")
        self.assertEqual(at.read_bytes(), b"x" * 2000)

    def test_a_pack_the_release_has_not_is_said(self):
        self.store.remove(self.on()["t-compact-001.tar"])
        with self.assertRaises(packs.Wrong) as e:
            self.bring()
        self.assertEqual((e.exception.code, e.exception.where), ("pack-missing", "t-compact-001.tar"))

    def test_a_reading_s_own_directory_is_never_written(self):
        sources = {"t": self.src}
        for into in (self.masters, self.masters / "paper001", self.masters / "new"):
            with self.assertRaises(SystemExit):
                fetch.refuse(into, sources)
        fetch.refuse(self.into, sources)
        fetch.refuse(self.masters.parent, sources)
        for key, src in config.audio().items():
            if src["kind"] == "human":
                with self.assertRaises(SystemExit):
                    fetch.refuse(pathlib.Path(src["path"]) / "paper001", config.audio())


class OnThisMachine(unittest.TestCase):
    """The smallest pack of each set, made from this machine's recordings, is
    its line's.  All 13 GB are the tool's to hold (python -m tools.audio.packs),
    not every run's."""

    def test_a_pack_made_here_is_its_line_s(self):
        for key, src in config.audio().items():
            if not src.get("release"):
                continue
            listed = packs.listed(key)
            for kind in packs.KINDS:
                at = packs.root(src, kind)
                if at is None or not at.is_dir():
                    self.skipTest("the recordings are not on this machine")
                p = min((p for p in listed if p.kind == kind), key=lambda p: p.bytes)
                with self.subTest(p.name):
                    self.assertEqual(sha(packs.build(p.members, packs.reader(src, kind))), p.sha256)


if __name__ == "__main__":
    unittest.main()
