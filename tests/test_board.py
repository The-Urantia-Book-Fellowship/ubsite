"""The quiz's board (ubsite/board.py, its routes in app.py).

A line is an account's (Tigran, 2026-12-02), under the name and the picture
Google gives it.  Its marking against ub.db's right answers, the first answer
standing; a line put on, taken off and put on again; one hidden by hand; that
no line is written for an account that has gone; the picture, served for a
line on the board and for no other account; the routes, by the session and
from the site's own origin; and what the file keeps.  How two hosts' boards
meet is tests/test_peer.py's.  Each test has accounts of its own in a
temporary directory: nothing here writes var/state/user.db.
"""

import asyncio
import contextlib
import io
import json
import pathlib
import secrets
import sqlite3
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ubsite import account, board  # noqa: E402
from ubsite.board import Board, Refused  # noqa: E402

DB = ROOT / "var" / "ub.db"
ORIGIN = "https://ubsite.example"
CONF = account.Config(ORIGIN, "client", "secret")
# Paper 32's six (build/quiz.py ids 366-371): the right answers' masks.
RIGHT = [[366, 1, 2], [367, 1, 7], [368, 1, 8], [369, 1, 4], [370, 1, 2], [371, 1, 32]]
JPEG = b"\xff\xd8\xff\xe0" + b"a-picture" * 8
PNG = b"\x89PNG\r\n\x1a\n" + b"another" * 8


def call(method: str, path: str, body: bytes = b"", session: str | None = None, origin: str | None = ORIGIN,
         kind: str = "application/json", host: str = "ubsite.example") -> tuple[int, dict, object]:
    """The site's own application asked, as nginx would hand it a request
    (tests/test_meaning.py asks its own address with this too)."""
    from ubsite.app import app
    head = {"host": host, "content-length": str(len(body)), "content-type": kind}
    if origin:
        head["origin"] = origin
    if session:
        head["cookie"] = "__Host-ub_sid=" + session
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "https",
             "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "",
             "headers": [(k.encode(), v.encode()) for k, v in head.items()],
             "client": ("127.0.0.1", 1), "server": (host, 443)}
    out = {"status": 0, "headers": {}, "body": b""}

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(m):
        if m["type"] == "http.response.start":
            out["status"], out["headers"] = m["status"], {k.decode().lower(): v.decode() for k, v in m["headers"]}
        elif m["type"] == "http.response.body":
            out["body"] += m.get("body", b"")

    asyncio.run(app(scope, receive, send))
    try:
        return out["status"], out["headers"], json.loads(out["body"])
    except ValueError:
        pass
    try:
        return out["status"], out["headers"], out["body"].decode("utf-8")       # a page, as text
    except UnicodeDecodeError:
        return out["status"], out["headers"], out["body"]                       # a picture


@unittest.skipUnless(DB.exists(), "var/ub.db not built")
class Accounts(unittest.TestCase):
    """Accounts in a file of the test's own, and the board over them."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.acc = account.Accounts(pathlib.Path(self.tmp.name) / "user.db")
        self.b = Board(self.acc)
        self.session: dict[int, str] = {}

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, name: str, photo: tuple[bytes, str] | None = None) -> int:
        """An account, made as after the tick: its id."""
        n, token = len(self.session) + 1, secrets.token_urlsafe(16)
        con = self.acc._con(True)
        con.execute("INSERT INTO pending (token, subject, email, name, expires, picture) VALUES (?,?,?,?,?,'')",
                    (account.digest(token), str(10 ** 20 + n), f"reader{n}@example.org", name, int(time.time()) + 600))
        con.close()
        session = self.acc.agree(CONF, token)
        user = self.acc.who(session)["id"]
        self.session[user] = session
        if photo:
            self.do("UPDATE user SET photo = ?, photo_type = ? WHERE id = ?", photo[0], photo[1], user)
        return user

    def q(self, sql: str, *args) -> list:
        con = sqlite3.connect(self.acc.path)
        try:
            return con.execute(sql, args).fetchall()
        finally:
            con.close()

    def do(self, sql: str, *args) -> None:
        con = sqlite3.connect(self.acc.path)
        con.execute(sql, args)
        con.commit()
        con.close()

    def lines(self) -> list:
        return self.b.lines()["lines"]

    def lkey(self, user: int) -> str:
        """What the account's line is known by on the board."""
        return board.line_key(*self.q("SELECT provider, subject FROM user WHERE id = ?", user)[0])

    def line(self, name: str) -> dict:
        return next(x for x in self.lines() if x["name"] == name)


class Marking(Accounts):
    def test_the_server_marks_first_answers(self):
        ganid = self.make("Ganid")
        self.b.join(ganid, RIGHT[:2] + [[368, 1, 1]])              # 368 wrong
        self.assertEqual(self.line("Ganid"), {"key": self.lkey(ganid), "name": "Ganid", "pic": "", "right": 2, "answered": 3,
                                              "papers": 0})
        self.b.add(ganid, [[368, 1, 8]] + RIGHT[3:])               # 368 again: the first stands
        self.assertEqual((self.line("Ganid")["right"], self.line("Ganid")["answered"]), (5, 6))
        self.assertEqual(self.line("Ganid")["papers"], 1)           # every question of 32

    def test_a_multi_answer_question_is_its_whole_set(self):
        self.b.join(self.make("Ruth"), [[367, 1, 3]])              # two of its three
        self.assertEqual(self.line("Ruth")["right"], 0)

    def test_only_a_layout_its_question_has_or_has_had(self):
        """Any layout to 999 was taken until 2026-12-02, some 810,000 rows to
        an account for the asking: more than the hosts' exchange would carry."""
        martha = self.make("Martha")
        self.b.join(martha, [[366, 2, 2], [366, 999, 2], [99998, 1, 1]])
        self.assertEqual((self.line("Martha")["answered"], self.q("SELECT COUNT(*) FROM answer")), (0, [(0,)]))
        two = self.q_book("SELECT id FROM quiz_question WHERE v = 2 LIMIT 1")[0][0]
        self.b.add(martha, [[two, 1, 1], [two, 2, 1], [two, 3, 1]])      # the layout it had, and the one it has
        self.assertEqual(self.q("SELECT v FROM answer ORDER BY v"), [(1,), (2,)])
        self.assertEqual(self.line("Martha")["answered"], 1)        # and the board counts the one it has

    def q_book(self, sql: str) -> list:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()

    def test_ranked_by_right_then_who_got_there_first(self):
        abner, nalda, rodan = self.make("Abner"), self.make("Nalda"), self.make("Rodan")
        self.b.join(abner, RIGHT[:1])
        self.b.join(nalda, RIGHT[:1])
        self.b.join(rodan, RIGHT[:2])
        self.assertEqual([x["name"] for x in self.lines()], ["Rodan", "Abner", "Nalda"])
        self.assertEqual([self.b.me(u)["place"] for u in (abner, nalda, rodan)], [2, 3, 1])
        self.assertEqual(self.b.me(abner), {"on": True, "key": self.lkey(abner), "name": "Abner", "place": 2, "of": 3, "e": 0})
        # A reader's own row is told by its key, which is its line's on the board and no other's.
        self.assertEqual([x["key"] for x in self.lines()], [self.lkey(u) for u in (rodan, abner, nalda)])
        self.assertEqual(len({self.lkey(u) for u in (rodan, abner, nalda)}), 3)

    def test_two_readers_of_one_name_are_two_lines(self):
        """No name is taken: a line is the account's, whatever Google calls it."""
        self.b.join(self.make("John Smith"), RIGHT[:1])
        self.b.join(self.make("John Smith"), [])
        self.assertEqual([(x["name"], x["right"]) for x in self.lines()], [("John Smith", 1), ("John Smith", 0)])

    def test_answers_are_checked(self):
        thomas = self.make("Thomas")
        for a in ([[366, 1]], [[366, 1, 0]], [[366, 1, 512]], "x", [[366, 1, 2.0]], [[0, 1, 1]], [[366, True, 2]],
                  [[366, 1, 2]] * (board.MAX_ANSWERS + 1)):
            with self.assertRaises(Refused, msg=repr(a)[:40]) as e:
                self.b.join(thomas, a)
            self.assertEqual(e.exception.status, 400)
        self.assertEqual(self.q("SELECT COUNT(*) FROM board"), [(0,)])       # and nothing was written for it

    def test_no_file_until_an_account_is_made(self):
        self.assertEqual(self.b.lines(), {"lines": []})
        self.assertIsNone(self.b.photo("0" * 20))
        self.assertFalse(self.acc.path.exists())
        with self.assertRaises(Refused):
            self.b.join(1, [])
        self.assertFalse(self.acc.path.exists())


class OnAndOff(Accounts):
    def test_put_on_taken_off_and_put_on_again(self):
        jacob = self.make("Jacob")
        with self.assertRaises(Refused) as e:
            self.b.add(jacob, RIGHT[:1])                           # not on the board: the browser offers
        self.assertEqual(e.exception.status, 404)
        with self.assertRaises(Refused) as e:
            self.b.leave(jacob)
        self.assertEqual(e.exception.status, 404)
        self.assertEqual(self.b.me(jacob), {"on": False, "key": self.lkey(jacob), "name": "Jacob", "place": None, "of": 0, "e": 0})
        self.assertEqual(self.q("SELECT COUNT(*) FROM board"), [(0,)])       # and asking wrote nothing
        me = self.b.join(jacob, RIGHT[:3])
        self.assertEqual((me["on"], me["place"], me["of"], me["e"]), (True, 1, 1, 0))
        self.assertEqual(self.b.join(jacob, RIGHT[3:4])["on"], True)         # put on already: the answers added
        self.assertEqual(self.line("Jacob")["right"], 4)
        # Taken off: the line gone, and the answers kept for it deleted.
        off = self.b.leave(jacob)
        self.assertEqual((off["on"], off["place"], self.lines()), (False, None, []))
        self.assertEqual(self.q("SELECT COUNT(*) FROM answer"), [(0,)])
        self.assertGreater(off["e"], 0)                            # another putting on from here: a browser sends again
        with self.assertRaises(Refused):
            self.b.add(jacob, RIGHT[:1])
        # Put on again, it begins from nothing, and may answer afresh.
        on = self.b.join(jacob, [[366, 1, 1]])
        self.assertEqual((on["on"], on["e"], self.line("Jacob")["right"], self.line("Jacob")["answered"]), (True, off["e"], 0, 1))
        again = self.b.leave(jacob)
        self.assertGreater(again["e"], off["e"])                   # each leaving past the last, whatever the clock

    def test_a_line_is_never_written_for_an_account_that_has_gone(self):
        """A session read a moment before its account was deleted, in another
        tab or at the site's other address: a line of no account would stop
        the exchange between the hosts for good (peer.py number())."""
        user = self.make("Fortune")
        self.b.join(user, RIGHT[:1])
        self.acc._remove(user)
        self.assertEqual(self.q("SELECT COUNT(*) FROM board") + self.q("SELECT COUNT(*) FROM answer"), [(0,), (0,)])
        for act in (lambda: self.b.join(user, RIGHT), lambda: self.b.add(user, RIGHT), lambda: self.b.leave(user),
                    lambda: self.b.me(user)):
            with self.assertRaises(Refused) as e:
                act()
            self.assertEqual(e.exception.status, 401)
        self.assertFalse(self.b.hide(user))
        self.assertEqual(self.q("SELECT COUNT(*) FROM board") + self.q("SELECT COUNT(*) FROM answer"), [(0,), (0,)])

    def test_hidden_by_hand_and_its_reader_not_told(self):
        jacob, ruth = self.make("Jacob"), self.make("Ruth")
        self.b.join(jacob, RIGHT[:2])
        self.b.join(ruth, RIGHT[:1])
        self.assertTrue(self.b.hide(jacob))
        self.assertEqual([x["name"] for x in self.lines()], ["Ruth"])
        self.assertEqual(self.b.me(jacob), {"on": True, "key": self.lkey(jacob), "name": "Jacob", "place": None, "of": 1, "e": 0})
        self.assertEqual(self.b.add(jacob, RIGHT[2:3])["on"], True)          # and it goes on being kept
        self.b.leave(jacob)
        self.b.join(jacob, [])
        self.assertEqual([x["name"] for x in self.lines()], ["Ruth"])        # put on again, hidden still
        self.assertTrue(self.b.hide(jacob, False))
        self.assertEqual([x["name"] for x in self.lines()], ["Ruth", "Jacob"])
        self.assertFalse(self.b.hide(999))

    def test_the_command_line(self):
        jacob = self.make("Jacob")
        self.b.join(jacob, RIGHT[:2])
        saved, account._accounts = account._accounts, self.acc
        try:
            def run(*argv):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    return board.main(list(argv)), out.getvalue()
            code, out = run("list")
            self.assertEqual(code, 0)
            self.assertRegex(out, rf"^ +{jacob}  20\S+Z +2 answers  Jacob <reader1@example.org>\n$")
            self.assertEqual(run("hide", str(jacob)), (0, "done\n"))
            self.assertIn("HIDDEN", run("list")[1])
            self.assertEqual(self.lines(), [])
            self.assertEqual(run("show", str(jacob))[0], 0)
            self.assertEqual(len(self.lines()), 1)
            self.assertEqual(run("hide", "999")[0], 1)
            for bad in (["hide", "Jacob"], ["rename", "1", "x"], []):
                self.assertEqual(run(*bad)[0], 2, bad)
        finally:
            account._accounts = saved

    def test_what_the_file_keeps(self):
        self.b.join(self.make("Nathaniel"), RIGHT)
        cols = {t: [c[1] for c in self.q(f"PRAGMA table_info({t})")] for t in ("board", "answer")}
        self.assertEqual(cols, {"board": ["user_id", "since", "e", "at", "hid", "hid_w", "g"],
                                "answer": ["user_id", "question", "v", "e", "mask", "at", "g"]})
        # Every write leaves its rows for the site's other host to be told of.
        self.assertEqual(self.q("SELECT DISTINCT g FROM board") + self.q("SELECT DISTINCT g FROM answer"), [(None,), (None,)])

    def test_a_backup_reads_back(self):
        self.b.join(self.make("Gonod"), RIGHT)
        got = self.acc.backup()                                    # the nightly copy, read back there
        copy = Board(account.Accounts(pathlib.Path(got["copy"])))
        self.assertEqual((got["accounts"], copy.lines()), (1, self.b.lines()))
        self.assertEqual(len(copy.lines()["lines"]), 1)


class Workers(Accounts):
    """The site runs as two workers, and the timer that asks the other host is
    a third process: each has read the board for itself."""

    def test_what_one_worker_writes_another_shows_at_once(self):
        """And not from what it read up to ten seconds before: a line taken
        off is off the board at once, as Privacy says, whichever worker is
        asked; and a reader's own row is the one marked."""
        other = Board(self.acc)
        rodan, abner, nalda = self.make("Rodan"), self.make("Abner"), self.make("Nalda")
        self.b.join(rodan, RIGHT[:2])
        self.b.join(abner, RIGHT[:1])
        self.assertEqual([x["name"] for x in other.lines()["lines"]], ["Rodan", "Abner"])
        self.b.join(nalda, RIGHT[:3])                              # through one worker
        me, lines = other.me(nalda), other.lines()["lines"]        # asked of the other
        self.assertEqual((me["place"], [x["name"] for x in lines]), (1, ["Nalda", "Rodan", "Abner"]))
        self.assertEqual([x["name"] for x in lines if x["key"] == me["key"]], ["Nalda"])
        self.b.leave(rodan)
        self.assertEqual([x["name"] for x in other.lines()["lines"]], ["Nalda", "Abner"])
        self.b.hide(nalda)
        self.assertEqual([x["name"] for x in other.lines()["lines"]], ["Abner"])
        self.acc._remove(abner)
        board.changed(self.acc)                                    # as the route that deletes an account says (app.py)
        self.assertEqual(other.lines(), {"lines": []})

    def test_nothing_changed_the_board_is_read_once_in_ten_seconds(self):
        self.b.join(self.make("Rodan"), RIGHT[:2])
        first = self.b.lines()
        self.assertIs(self.b.lines(), first)
        self.b._cache = (self.b._cache[0] - board.CACHE_S - 1,) + self.b._cache[1:]      # ten seconds on: a name may have changed
        self.assertIsNot(self.b.lines(), first)


class Pictures(Accounts):
    def key(self, user: int) -> str:
        return board.pic_key(*self.q("SELECT provider, subject, COALESCE(w, 0) FROM user WHERE id = ?", user)[0])

    def test_served_for_a_line_on_the_board_and_for_no_other_account(self):
        nalda, rodan, abner = self.make("Nalda", (JPEG, "image/jpeg")), self.make("Rodan", (PNG, "image/png")), self.make("Abner")
        self.b.join(nalda, RIGHT[:1])
        self.b.join(abner, [])
        lines = {x["name"]: x["pic"] for x in self.lines()}
        self.assertRegex(lines["Nalda"], r"^[0-9a-f]{20}$")
        self.assertEqual((lines["Nalda"], lines["Abner"]), (self.key(nalda), ""))        # and a line with no picture
        self.assertEqual(self.b.photo(lines["Nalda"]), (JPEG, "image/jpeg"))
        self.assertIsNone(self.b.photo(self.key(rodan)))                                   # not on the board: never given
        self.assertIsNone(self.b.photo(self.key(abner)))
        self.assertIsNone(self.b.photo("0" * 20))
        # Put on a moment ago, by another worker: found, though this one read
        # the board before.  And for a key no line has, the board is read again
        # no more than once a second, whatever is asked for.
        Board(self.acc).join(rodan, [])
        self.assertEqual(self.b.photo(self.key(rodan)), (PNG, "image/png"))
        reads = []
        read, self.b._read = self.b._read, lambda: reads.append(1) or read()
        for _ in range(5):
            self.assertIsNone(self.b.photo("f" * 20))
        self.assertEqual(self.b._cache is not None and len(reads), 5)                       # each from what was read, none anew
        self.assertLess(time.monotonic() - self.b._cache[0], 1)

    def test_gone_once_the_line_is_taken_off_or_hidden(self):
        nalda = self.make("Nalda", (JPEG, "image/jpeg"))
        self.b.join(nalda, [])
        key = self.key(nalda)
        self.assertIsNotNone(self.b.photo(key))
        self.b.hide(nalda)
        self.assertIsNone(self.b.photo(key))
        self.b.hide(nalda, False)
        self.assertIsNotNone(self.b.photo(key))
        self.b.leave(nalda)
        self.assertIsNone(self.b.photo(key))

    def test_under_another_key_once_it_changes(self):
        """So that a browser may keep a picture for good."""
        nalda = self.make("Nalda", (JPEG, "image/jpeg"))
        self.b.join(nalda, [])
        old = self.key(nalda)
        self.do("UPDATE user SET photo = ?, photo_type = 'image/png', w = COALESCE(w, 0) + 1 WHERE id = ?", PNG, nalda)
        self.assertIsNone(self.b.photo(old))                       # at once, though the board was read before it changed
        board.changed(self.acc)                                    # as a sign-in that brings another picture says (account.py finish())
        new = self.lines()[0]["pic"]
        self.assertNotEqual(new, old)
        self.assertEqual((self.b.photo(new), self.b.photo(old)), ((PNG, "image/png"), None))
        # A picture of a kind the site does not keep is no picture.
        self.do("UPDATE user SET photo_type = 'image/svg+xml' WHERE id = ?", nalda)
        board.changed(self.acc)
        self.assertEqual(self.lines()[0]["pic"], "")


class Routes(Accounts):
    """The module's own accounts and configuration are the test's here."""

    def setUp(self):
        super().setUp()
        self.saved = (account.CONF, account._conf, account._accounts, account._peer, board._board)
        account.CONF = pathlib.Path(self.tmp.name) / "account.toml"
        account.CONF.write_text(f'origin = "{ORIGIN}"\n[google]\nclient_id = "c"\nclient_secret = "s"\n')
        account._conf = account._peer = None
        account._accounts, board._board = self.acc, self.b

    def tearDown(self):
        account.CONF, account._conf, account._accounts, account._peer, board._board = self.saved
        super().tearDown()

    def post(self, path: str, body, user: int | None = None, **kw):
        return call("POST", path, body if isinstance(body, bytes) else json.dumps(body).encode(),
                    self.session.get(user), **kw)

    def test_put_on_answers_and_taken_off_by_the_session(self):
        gonod = self.make("Gonod")
        st, h, j = self.post("/quiz/board/join", {"a": RIGHT[:3]}, gonod)
        self.assertEqual((st, j), (200, {"on": True, "key": self.lkey(gonod), "name": "Gonod", "place": 1, "of": 1, "e": 0}))
        self.assertEqual((h["cache-control"], h["x-robots-tag"]), ("no-store", "noindex"))
        st, _, j = self.post("/quiz/board/answers", {"a": RIGHT[3:]}, gonod)
        self.assertEqual((st, j["place"]), (200, 1))
        st, h, j = call("GET", "/quiz/board/lines", origin=None)
        self.assertEqual((st, j), (200, {"lines": [{"key": self.lkey(gonod), "name": "Gonod", "pic": "", "right": 6, "answered": 6,
                                                    "papers": 1}]}))
        self.assertEqual((h["cache-control"], h["x-robots-tag"]), ("no-store", "noindex"))
        st, _, j = call("GET", "/quiz/board/me", session=self.session[gonod])
        self.assertEqual((st, j["on"], j["place"]), (200, True, 1))
        st, _, j = self.post("/quiz/board/leave", {}, gonod)
        self.assertEqual((st, j["on"], call("GET", "/quiz/board/lines")[2]), (200, False, {"lines": []}))
        self.assertEqual(self.post("/quiz/board/leave", {}, gonod)[0], 404)

    def test_a_reader_signed_out_and_a_page_of_another_sites(self):
        gonod = self.make("Gonod")
        for path in ("/quiz/board/join", "/quiz/board/answers", "/quiz/board/leave"):
            self.assertEqual(self.post(path, {"a": RIGHT})[:3:2], (401, {"error": "signed out"}), path)
            self.assertEqual(self.post(path, {"a": RIGHT}, gonod, origin="https://example.com")[:3:2],
                             (403, {"error": "origin"}), path)
            self.assertEqual(self.post(path, {"a": RIGHT}, gonod, origin=None)[0], 403, path)
            self.assertEqual(self.post(path, {"a": RIGHT}, gonod, kind="text/plain")[0], 403, path)      # a form's post
        self.assertEqual(call("GET", "/quiz/board/me")[:3:2], (401, {"error": "signed out"}))
        self.assertEqual(self.q("SELECT COUNT(*) FROM board"), [(0,)])

    def test_a_page_from_before_the_board_was_the_accounts(self):
        """It sends a token, a name and no cookie (quiz.js until 2026-12-02):
        401, on which it says the board could not be reached."""
        self.make("Gonod")
        st, _, j = self.post("/quiz/board/join", {"t": "a" * 32, "n": "Ganid", "a": RIGHT})
        self.assertEqual((st, j), (401, {"error": "signed out"}))
        self.assertEqual(self.post("/quiz/board/answers", {"t": "a" * 32, "a": RIGHT})[0], 401)

    def test_refusals(self):
        gonod = self.make("Gonod")
        self.assertEqual(self.post("/quiz/board/answers", {"a": RIGHT}, gonod)[:3:2], (404, {"error": "unknown"}))
        self.assertEqual(self.post("/quiz/board/join", {"a": [[366, 1, 0]]}, gonod)[:3:2], (400, {"error": "answers"}))
        self.assertEqual(self.post("/quiz/board/join", b"not json", gonod)[0], 400)
        self.assertEqual(self.post("/quiz/board/join", b"[]", gonod)[0], 400)
        # Deeper than json.loads goes, inside the size allowed: a 500 until 2026-11-09.
        self.assertEqual(self.post("/quiz/board/join", b"[" * (board.MAX_BODY - 1), gonod)[0], 400)
        self.assertEqual(self.post("/quiz/board/join", b"x" * (board.MAX_BODY + 1), gonod)[0], 413)
        self.assertEqual(self.q("SELECT COUNT(*) FROM board"), [(0,)])

    def test_the_lines_are_anyones_and_name_no_account(self):
        nalda = self.make("Nalda", (JPEG, "image/jpeg"))
        self.b.join(nalda, RIGHT[:2])
        st, h, j = call("GET", "/quiz/board/lines", origin=None)
        self.assertEqual((st, sorted(j["lines"][0])), (200, ["answered", "key", "name", "papers", "pic", "right"]))
        text = json.dumps(j)
        for secret in ("reader1@example.org", str(10 ** 20 + 1), account.fingerprint("google", str(10 ** 20 + 1))):
            self.assertNotIn(secret, text)
        self.assertNotIn("set-cookie", h)

    def test_the_right_answers_by_which_a_browser_counts_its_readers_own_results(self):
        """Asked for with no cookie and with nothing of the reader's: every
        question the quiz asks, under the layout it has, and none it has
        dropped; counted by them, a line's numbers are the board's own."""
        st, h, j = call("GET", "/quiz/board/key", origin=None)
        self.assertEqual((st, h["cache-control"]), (200, "no-store"))
        book = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        asked = book.execute("SELECT COUNT(*) FROM quiz_question WHERE state <> 'drop'").fetchone()[0]
        dropped = {r[0] for r in book.execute("SELECT id FROM quiz_question WHERE state = 'drop'")}
        book.close()
        self.assertEqual((len(j["q"]), sorted(j)), (asked, ["q"]))
        self.assertTrue(all(len(q) == 4 and all(type(x) is int for x in q) for q in j["q"]))
        self.assertFalse(dropped & {q[0] for q in j["q"]})
        # As quiz.js tally() counts, for a browser that holds these first answers.
        first = {(q, v): m for q, v, m in RIGHT[:5] + [[371, 1, 1]] + [[366, 2, 2]]}
        got, per = {}, {}
        right = answered = 0
        for q, v, m, paper in j["q"]:
            per[paper] = per.get(paper, 0) + 1
            if (q, v) in first:
                answered += 1
                right += first[(q, v)] == m
                got[paper] = got.get(paper, 0) + 1
        gonod = self.make("Gonod")
        self.b.join(gonod, [[q, v, m] for (q, v), m in first.items()])
        line = self.lines()[0]
        self.assertEqual((right, answered, sum(got[p] == per[p] for p in got)), (line["right"], line["answered"], line["papers"]))
        self.assertEqual((right, answered), (5, 6))

    def test_the_picture_is_the_sites_own_copy(self):
        nalda = self.make("Nalda", (JPEG, "image/jpeg"))
        self.b.join(nalda, [])
        key = call("GET", "/quiz/board/lines")[2]["lines"][0]["pic"]
        st, h, body = call("GET", f"/quiz/board/photo/{key}", origin=None)
        self.assertEqual((st, body, h["content-type"]), (200, JPEG, "image/jpeg"))
        self.assertEqual((h["cache-control"], h["x-content-type-options"]),
                         ("public, max-age=31536000, immutable", "nosniff"))
        for bad in ("0" * 20, key[:-1], key.upper(), "x" * 20):
            st, h, _ = call("GET", f"/quiz/board/photo/{bad}", origin=None)
            self.assertEqual((st, h["cache-control"]), (404, "no-store"), bad)
        self.b.leave(nalda)
        self.assertEqual(call("GET", f"/quiz/board/photo/{key}")[0], 404)

    def test_the_accounts_file_held_by_a_writer_is_a_503_and_never_a_500(self):
        from unittest import mock
        gonod = self.make("Gonod")
        with mock.patch.object(Board, "_read", side_effect=sqlite3.OperationalError("database is locked")):
            self.assertEqual(call("GET", "/quiz/board/lines")[::2], (503, {"error": "server"}))
            self.assertEqual(call("GET", "/quiz/board/photo/" + "0" * 20)[0], 503)
            self.assertEqual(call("GET", "/quiz/board/me", session=self.session[gonod])[0], 503)
            self.assertEqual(self.post("/quiz/board/join", {"a": []}, gonod)[0], 503)
        with mock.patch.object(account.Accounts, "who", side_effect=sqlite3.OperationalError("database is locked")):
            self.assertEqual(call("GET", "/quiz/board/me", session=self.session[gonod])[0], 503)

    def test_no_other_origin_is_answered(self):
        """No Access-Control header whatever the Origin, and no OPTIONS: a
        browser then sends no JSON from another origin's page, and lets none
        read the lines."""
        for origin in ("https://ubsite.ddns.net", "https://example.com", "null", None):
            for path in ("/quiz/board/lines", "/quiz/board/me", "/quiz/board/join", "/quiz/board/answers", "/quiz/board/leave"):
                st, h, _ = call("OPTIONS", path, origin=origin)
                self.assertEqual(st, 405, (origin, path))
                self.assertFalse([k for k in h if k.startswith("access-control-")], (origin, path))
            st, h, _ = call("GET", "/quiz/board/lines", origin=origin)
            self.assertEqual(st, 200)
            self.assertFalse([k for k in h if k.startswith("access-control-")], origin)
            self.assertNotIn("vary", h)

    def test_a_host_with_no_accounts_has_a_board_of_no_one(self):
        account.CONF = pathlib.Path(self.tmp.name) / "none.toml"
        account._conf = None
        self.assertEqual(call("GET", "/quiz/board/lines")[::2], (200, {"lines": []}))
        self.assertEqual(call("GET", "/quiz/board/me")[0], 401)
        self.assertEqual(self.post("/quiz/board/join", {"a": []})[0], 401)

    def test_a_quiz_page_names_no_site(self):
        """The board is asked at the page's own origin (quiz.js), so the pages
        are the same on every host and in the one offline copy."""
        for host in ("ubsite.sigmaai.au", "ubsite.ddns.net"):
            st, h, body = call("GET", "/quiz/board", host=host, origin=None)
            self.assertEqual((st, h["x-robots-tag"]), (200, "noindex"))
            for path in ("/quiz/board", "/quiz", "/quiz/32"):
                body = call("GET", path, host=host, origin=None)[2]
                self.assertNotIn("data-board", body, path)
                self.assertNotIn("https://ubsite.", body.split("<main", 1)[1].split("</main>", 1)[0], path)


if __name__ == "__main__":
    unittest.main()
