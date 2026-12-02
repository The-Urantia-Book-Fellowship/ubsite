"""One account at both addresses (ubsite/peer.py; Tigran, 2026-11-30 and
2026-12-01): two hosts, each with a database of its own in a temporary
directory, and the exchange between them as functions, one asking and one
answering.  What reaches the other host and its browsers; what stands where
both changed one thing; an account deleted, and made again; two accounts of
one reader meeting; a copy put back on either host; what is refused; and, at
the end, the two files equal after any order of any of it.  Nothing here
touches var/state/user.db, and nothing leaves this process.

Each test that names a defect is one the design's first draft had, found in
review before anything was built (the plan, "What the review changed").
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import fcntl
import http.server
import io
import json
import pathlib
import random
import secrets
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ubsite import account, board, peer  # noqa: E402

DB = ROOT / "var" / "ub.db"
CONF = account.Config("https://ubsite.example", "client", "secret")
ADA = {"sub": "110169484474386276334", "email": "ada@example.org", "name": "Ada Reader"}
BEN = {"sub": "220169484474386276335", "email": "ben@example.org", "name": "Ben Reader"}
JPEG = b"\xff\xd8\xff\xe0" + b"a-picture" * 8
REFS = ["101:4.2", "2:0.1", "1:1.1", "196:3.1"]
DAY = 86400 * 1000
# Paper 32's six questions (build/quiz.py ids 366-371), each with its right answer.
P32 = [[366, 1, 2], [367, 1, 7], [368, 1, 8], [369, 1, 4], [370, 1, 2], [371, 1, 32]]


class Clock:
    """The time, for both hosts: it goes on a millisecond each time it is
    read, so that a test's order of events is its order in time, the same at
    every run, and each host reads it through its own skew."""

    def __init__(self):
        self.t = 1796000000.0

    def __call__(self) -> float:
        self.t += 0.001
        return self.t


_real = Clock()


def mark(ref: str, at: int, q: str = "words") -> list:
    return ["mark", ref, {"title": "A paper", "q": q, "at": at, "v": "9"}]


def place(ref: str, at: int) -> list:
    return ["place", "", {"ref": ref, "title": "A paper", "at": at, "v": "9"}]


class Lost(Exception):
    """An answer that was made, and kept by the host that made it, and never heard."""


class Device:
    """A browser signed in at one host: its session, and the number and the
    database it was last told."""

    def __init__(self, host: "Host", token: str):
        self.host, self.token, self.n, self.db, self.first = host, token, 0, None, True

    def say(self, *ch) -> dict:
        got = self.host.sync(self.token, {"first": self.first, "db": self.db, "n": self.n, "ch": list(ch),
                                          "v": 6})
        if got.get("restart"):
            self.first = True
            return got
        self.n, self.db, self.first = got["n"], got["db"], False
        return got


class Host:
    """One of the two: its accounts in a file of its own, its side of the
    exchange, and a clock that can be set apart from the other's."""

    def __init__(self, d: pathlib.Path, name: str):
        self.name, self.skew = name, 0
        self.acc = account.Accounts(d / f"{name}.db")
        self.acc._con(True).close()              # the file, made as a first sign-in makes it
        self.peer = peer.Peer(self.acc)
        self.board = board.Board(self.acc)

    @contextlib.contextmanager
    def time(self):
        with mock.patch.object(time, "time", lambda: _real() + self.skew / 1000):
            yield

    def now(self) -> int:
        return int(_real() * 1000) + self.skew

    def join(self, who: dict) -> Device:
        """A reader signed in here: the account made where there is none, as
        after the tick; a session either way."""
        token = secrets.token_urlsafe(16)
        con = self.acc._con(True)
        con.execute("INSERT INTO pending (token, subject, email, name, expires, picture) VALUES (?,?,?,?,?,'')",
                    (account.digest(token), who["sub"], who["email"], who["name"], int(_real()) + 10 ** 9))
        con.close()
        with self.time():
            return Device(self, self.acc.agree(CONF, token))

    def sync(self, token: str, body: dict) -> dict:
        with self.time():
            return self.acc.sync(token, body)

    def delete(self, who: dict) -> bool:
        with self.time():
            return self.acc.remove(who["email"])

    def uid(self, who: dict) -> int | None:
        row = self.q("SELECT id FROM user WHERE subject = ?", who["sub"])
        return row[0][0] if row else None

    # The quiz's board, as its routes work it for a reader signed in here.
    def put_on(self, who: dict, *answers) -> dict:
        with self.time():
            return self.board.join(self.uid(who), [list(a) for a in answers])

    def answer(self, who: dict, *answers) -> dict:
        with self.time():
            return self.board.add(self.uid(who), [list(a) for a in answers])

    def take_off(self, who: dict) -> dict:
        with self.time():
            return self.board.leave(self.uid(who))

    def hide(self, who: dict, hidden: bool = True) -> bool:
        with self.time():
            return self.board.hide(self.uid(who), hidden)

    def lines(self) -> list:
        """The board as this host shows it: read again whenever a writer here,
        or the exchange, has said that it changed (board.changed())."""
        return self.board.lines()["lines"]

    def answers(self, who: dict = ADA) -> dict:
        """The answers kept for the account's line here: {(question, layout): mask}."""
        return {(q, v): m for q, v, m in self.q(
            "SELECT a.question, a.v, a.mask FROM answer a JOIN user u ON u.id = a.user_id WHERE u.subject = ?", who["sub"])}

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

    def kept(self, who: dict = ADA) -> dict:
        """What the account keeps here: {(kind, key): value}."""
        return {(k, key): None if v is None else json.loads(v) for k, key, v in self.q(
            "SELECT kind, key, value FROM item i JOIN user u ON u.id = i.user_id WHERE u.subject = ?", who["sub"])}

    def all(self) -> dict:
        """Every account and all it keeps, its line on the board and the
        answers kept for it too, as it stands here: the two hosts are in step
        where this is equal on both.  Not what each keeps of an account
        deleted, which each lets go in its own time."""
        out = {}
        for uid, sub, *head in self.q("SELECT id, subject, made, terms, agreed, n > 0, email, name, photo_type, photo,"
                                      " COALESCE(w, 0) FROM user"):
            out[sub] = (tuple(head), {(k, key): (v, at, w) for k, key, v, at, w in self.q(
                "SELECT kind, key, value, at, COALESCE(w, at) FROM item WHERE user_id = ?", uid)},
                (self.q("SELECT since, e, at, hid, hid_w FROM board WHERE user_id = ?", uid) or [board.NONE])[0],
                {(q, v): (e, m, at) for q, v, e, m, at in self.q(
                    "SELECT question, v, e, mask, at FROM answer WHERE user_id = ?", uid)})
        return out

    def meta(self, key: str) -> str | None:
        return (self.q("SELECT value FROM meta WHERE key = ?", key) or [(None,)])[0][0]


@unittest.skipUnless(DB.exists(), "var/ub.db not built")
class Two(unittest.TestCase):
    """Two hosts: `a` answers, as the main site does, and `b` asks."""

    def setUp(self):
        _real.t = 1796000000.0
        self.tmp = tempfile.TemporaryDirectory()
        d = pathlib.Path(self.tmp.name)
        self.a, self.b = Host(d, "a"), Host(d, "b")
        self.asked: list[dict] = []
        self.said: list[dict] = []   # every answer made, heard or not
        self.lose = 0                # the next so many answers are lost
        self.drop = 0                # the next so many requests never arrive
        self.amiss = 0               # times a host found itself told of an account it had not

    def tearDown(self):
        self.tmp.cleanup()

    def wire(self, req: dict) -> dict:
        req = json.loads(json.dumps(req))        # as it would travel
        if self.drop:
            self.drop -= 1
            raise Lost()
        self.asked.append(req)
        with self.a.time():
            ans = json.loads(json.dumps(self.a.peer.answer(req)))
        self.said.append(ans)
        if self.lose:
            self.lose -= 1
            raise Lost()
        return ans

    def run_(self, **kw) -> dict:
        with self.b.time():
            got = self.b.peer.run(self.wire, **kw)
        self.amiss += got["amiss"]
        return got

    def settle(self) -> None:
        """Exchanges until one changes nothing on either host."""
        for _ in range(8):
            was = (self.a.all(), self.b.all())
            got = self.run_()
            if got["pages"] == 1 and (self.a.all(), self.b.all()) == was:
                return
        self.fail("the two hosts do not come to rest")

    def in_step(self) -> None:
        self.settle()
        self.assertEqual(self.a.all(), self.b.all())


class Crossing(Two):
    def test_an_account_made_at_one_address_is_at_the_other_with_all_it_keeps(self):
        d = self.b.join(ADA)
        self.b.do("UPDATE user SET photo = ?, photo_type = 'image/jpeg'", JPEG)
        d.say(["set", "theme", "dark"], mark(REFS[0], 1000), place(REFS[1], 2000))
        got = self.run_()
        self.assertEqual((got["made"], got["written"]), (0, 0))           # nothing came here
        self.assertEqual(self.a.q("SELECT email, name, photo, photo_type, link, n FROM user"),
                         [(ADA["email"], ADA["name"], JPEG, "image/jpeg", 1, 1)])
        self.assertEqual(self.a.kept(), self.b.kept())
        self.assertEqual(self.a.kept()[("set", "theme")], "dark")
        # Signing in there: no account to make, and a first device takes the
        # account's settings, which it has, and not its own.
        e = self.a.join(ADA)
        got = e.say(["set", "theme", "light"])
        self.assertTrue(got["had"])
        self.assertIn(["set", "theme", "dark"], got["ch"])
        self.in_step()
        # And the other way: made where the answers are, it comes with the answer.
        self.a.join(BEN).say(["set", "whole", True])
        self.assertEqual(self.run_()["made"], 1)
        self.assertEqual(self.b.kept(BEN), {("set", "whole"): True})
        self.in_step()

    def test_with_nothing_changed_it_is_one_small_request_and_changes_nothing(self):
        self.b.join(ADA).say(["set", "theme", "dark"])
        self.run_()
        was = (self.a.all(), self.b.all())
        del self.asked[:]
        got = self.run_()
        self.assertEqual({k: v for k, v in got.items() if v and k != "there"}, {"pages": 1})
        self.assertEqual({k: v for k, v in got["there"].items() if v}, {})
        self.assertEqual((self.asked[0]["gone"], self.asked[0]["blocks"]), ([], []))
        self.assertLess(len(json.dumps(self.asked[0])), 300)
        self.assertEqual((self.a.all(), self.b.all()), was)

    def test_a_change_reaches_the_other_hosts_browsers_as_another_devices_would(self):
        at_b, at_a = self.b.join(ADA), None
        at_b.say(["set", "theme", "dark"], mark(REFS[0], 1000))
        self.run_()
        at_a = self.a.join(ADA)
        at_a.say()
        # A change there, a removal too.
        at_a.say(["set", "theme", "light"], ["mark", REFS[0], None], mark(REFS[1], 3000))
        self.run_()
        got = at_b.say()
        self.assertCountEqual(got["ch"], [["set", "theme", "light"], ["mark", REFS[0], None], mark(REFS[1], 3000)])
        self.assertEqual(at_b.say()["ch"], [])                              # once
        self.in_step()

    def test_the_first_exchange_that_brought_nothing_is_the_other_hosts_to_know(self):
        """Or a first device there would make its own settings the account's."""
        d = self.b.join(ADA)
        self.run_()                              # the account crosses before it has had an exchange
        self.assertEqual(self.a.q("SELECT n FROM user"), [(0,)])
        d.say()                                  # which brings nothing, and is one
        self.run_()
        got = self.a.join(ADA).say(["set", "theme", "dark"])
        self.assertEqual((got["had"], self.a.kept()), (True, {}))

    def test_a_setting_this_build_does_not_know_is_kept_and_told_to_no_browser(self):
        d = self.b.join(ADA)
        d.say(["set", "theme", "dark"])
        uid = self.b.q("SELECT id FROM user")[0][0]
        # As the other host's build, a deploy ahead, would have written it.
        self.b.do("INSERT INTO item (user_id, kind, key, value, n, by, at) VALUES (?, 'set', 'tomorrow', '\"on\"', 1, 'x', 5)", uid)
        self.run_()
        self.assertEqual(self.a.kept()[("set", "tomorrow")], "on")
        got = self.a.join(ADA).say()
        self.assertEqual(got["ch"], [["set", "theme", "dark"]])
        self.in_step()


class TheLaterStands(Two):
    def both(self) -> tuple[Device, Device]:
        at_b = self.b.join(ADA)
        at_b.say(["set", "theme", "system"])
        self.run_()
        at_a = self.a.join(ADA)
        at_a.say()
        return at_a, at_b

    def test_of_two_changes_to_one_thing_before_an_exchange(self):
        at_a, at_b = self.both()
        at_a.say(["set", "theme", "dark"])
        self.b.skew = 2000                        # two seconds later, there
        at_b.say(["set", "theme", "light"])
        self.in_step()
        self.assertEqual(self.a.kept()[("set", "theme")], "light")
        self.assertIn(["set", "theme", "light"], at_a.say()["ch"])
        # And the other way about, whichever host asks.
        at_b.say(["set", "whole", True])
        self.a.skew = 5000
        at_a.say(["set", "whole", False])
        self.in_step()
        self.assertIs(self.b.kept()[("set", "whole")], False)

    def test_the_place_and_a_bookmark_by_when_they_were_made_not_when_they_arrived(self):
        at_a, at_b = self.both()
        t = self.a.now()
        # Made on a train at half past, sent last; made at a desk later, sent first.
        at_b.say(place(REFS[1], t - 1000), mark(REFS[2], t - 1000, "the later made"))
        self.a.skew = 3000
        at_a.say(place(REFS[0], t - 60000), mark(REFS[2], t - 60000, "the earlier made"))
        self.in_step()
        self.assertEqual(self.a.kept()[("place", "")]["ref"], REFS[1])
        self.assertEqual(self.a.kept()[("mark", REFS[2])]["q"], "the later made")

    def test_a_later_write_outranks_what_it_replaced_whatever_its_devices_clock_said(self):
        at_a, at_b = self.both()
        t = self.a.now()
        at_a.say(place(REFS[0], t))
        self.run_()
        # A device there whose clock is an hour slow, having seen that place, moves on.
        other = self.b.join(ADA)
        other.say()
        other.say(place(REFS[3], t - 3600 * 1000))
        self.in_step()
        self.assertEqual(self.a.kept()[("place", "")]["ref"], REFS[3])

    def test_an_answer_lost_and_asked_again_undoes_no_later_change(self):
        """Defect 8.  The asking host's clock five seconds fast: what it
        told is taken, the answer is lost, and a device at the other host,
        having seen it, changes it back."""
        at_a, at_b = self.both()
        self.b.skew = 5000
        at_b.say(["set", "theme", "dark"])
        self.lose = 1
        with self.assertRaises(Lost):
            self.run_()
        self.assertEqual(at_a.say()["ch"], [["set", "theme", "dark"]])     # seen there
        at_a.say(["set", "theme", "light"])                               # and changed, deliberately
        self.in_step()
        self.assertEqual((self.a.kept()[("set", "theme")], self.b.kept()[("set", "theme")]), ("light", "light"))

    def test_a_request_sent_twice_and_an_answer_taken_twice_are_once(self):
        at_a, at_b = self.both()
        at_b.say(mark(REFS[0], 1000))
        at_a.say(mark(REFS[1], 2000))
        with self.b.time():
            req = self.b.peer.ask()
        ans = self.wire(req)
        again = self.wire(req)                    # the same request: the pair before
        self.assertEqual(again["blocks"], ans["blocks"])
        with self.b.time():
            self.b.peer.heard(req, ans)
            with self.assertRaises(account.Refused):                        # the cursors have moved
                self.b.peer.heard(req, again)
        self.in_step()
        self.assertEqual(set(self.a.kept()), {("set", "theme"), ("mark", REFS[0]), ("mark", REFS[1])})


class Told(Two):
    def test_a_writer_that_knows_nothing_of_the_exchange_is_still_told(self):
        """Defect 1.  A row written as the build before this one writes it,
        with neither stamp nor mark: the other host has it all the same."""
        d = self.b.join(ADA)
        d.say(["set", "theme", "dark"])
        self.run_()
        uid = self.b.q("SELECT id FROM user")[0][0]
        self.b.do("INSERT OR REPLACE INTO item (user_id, kind, key, value, n, by, at) VALUES (?, 'set', 'theme', '\"light\"', 2, 'x', ?)",
                  uid, self.b.now() + 10)
        self.run_()
        self.assertEqual(self.a.kept()[("set", "theme")], "light")

    def test_nothing_of_an_account_arrives_before_the_account_a_page_cut_at_every_block(self):
        """Defect 3."""
        self.b.peer.page = self.a.peer.page = 1
        for who in (ADA, BEN):
            self.b.join(who).say(["set", "theme", "dark"], mark(REFS[0], 1000), place(REFS[1], 500))
            self.a.join({**who, "sub": who["sub"][::-1], "email": "x" + who["email"]}).say(mark(REFS[2], 7))
        got = self.run_()
        self.assertEqual(got["pages"], 2)
        self.assertEqual([len(r["blocks"]) for r in self.asked], [1, 1])
        self.assertEqual(self.a.all(), self.b.all())
        self.assertEqual(len(self.a.q("SELECT 1 FROM user")), 4)
        # The profile changed after the account was told of: its things do not wait for it.
        self.b.do("UPDATE user SET name = 'Ada R.', w = ?, g = NULL WHERE subject = ?", self.b.now(), ADA["sub"])
        self.in_step()
        self.assertEqual(self.a.q("SELECT name FROM user WHERE subject = ?", ADA["sub"]), [("Ada R.",)])

    def test_the_later_name_and_picture_stand_and_an_older_told_again_changes_nothing(self):
        """The address, the name and the picture are one thing with one
        stamp, as Google last gave them at either address."""
        self.b.join(ADA)
        self.run_()
        self.a.skew = self.b.skew = 5000
        self.a.do("UPDATE user SET name = 'Ada Lovelace', photo = ?, photo_type = 'image/jpeg', w = ?, g = NULL", JPEG, self.a.now())
        self.run_(full=True)                      # everything told again, the older name with it
        self.in_step()
        for h in (self.a, self.b):
            self.assertEqual(h.q("SELECT name, photo FROM user"), [("Ada Lovelace", JPEG)], h.name)
        # And no picture at all, later, is the later.
        self.a.skew = self.b.skew = 9000
        self.b.do("UPDATE user SET photo = NULL, photo_type = NULL, w = ?, g = NULL", self.b.now())
        self.in_step()
        self.assertEqual(self.a.q("SELECT name, photo FROM user"), [("Ada Lovelace", None)])

    def test_told_of_an_account_it_has_not_a_host_asks_for_everything(self):
        """Out of step by a fault no rule foresaw: here, an account's rows
        lost on one host with nothing to say they were deleted."""
        self.b.join(ADA).say(["set", "theme", "dark"], mark(REFS[0], 1000))
        self.b.do("UPDATE user SET photo = ?, photo_type = 'image/jpeg', w = w + 1, g = NULL", JPEG)
        self.run_()
        self.a.join(ADA).say()
        for host, other in ((self.b, self.a), (self.a, self.b)):
            with self.subTest(lost_on=host.name):
                host.do("DELETE FROM item")
                host.do("DELETE FROM session")
                host.do("DELETE FROM user")
                device = other.join(ADA)
                device.say()
                device.say(mark(REFS[1], self.a.now()))              # told as news of an account the other has
                del self.asked[:], self.said[:]
                got = self.run_()
                # Made again from what came, on whichever host had lost it.
                self.assertEqual((got["made"] + sum(x["took"]["made"] for x in self.said), got["amiss"]), (1, 1))
                self.assertTrue(self.asked[-1]["full"])              # and everything asked for, in the same turn
                self.assertEqual(self.a.all(), self.b.all())
                self.assertEqual(host.q("SELECT photo FROM user"), [(JPEG,)])
                self.assertEqual(len(host.kept()), 3)
                self.in_step()

    def test_an_account_that_removed_more_bookmarks_than_it_may_keep_still_crosses(self):
        """Found in review on 2026-12-02, in the exchange as it had gone live
        the day before.  A bookmark removed stays as a row, so that its
        removal reaches the other devices, and a block was refused whole for
        more things than an account may keep: such an account stopped the
        exchange, for every account after it, at the next telling of
        everything.  No reader comes to it by reading; ten requests of a
        script's do."""
        self.b.join(ADA).say(["set", "theme", "dark"])
        uid = self.b.uid(ADA)
        book = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        refs = [r for (r,) in book.execute("SELECT ref FROM paragraph ORDER BY id LIMIT ?",
                                           (peer.SETS_MAX + peer.MARKS_MAX + 100,))]
        book.close()
        con = sqlite3.connect(self.b.acc.path)
        con.executemany("INSERT INTO item (user_id, kind, key, value, n, by, at, w) VALUES (?, 'mark', ?, NULL, 1, 'x', ?, ?)",
                        [(uid, ref, 1000 + i, 1000 + i) for i, ref in enumerate(refs)])
        con.commit()
        con.close()
        self.in_step()
        self.assertEqual(len(self.a.kept()), len(refs) + 1)
        self.run_(full=True)                      # and told whole, again
        self.in_step()

    def test_when_an_account_was_last_used_does_not_cross(self):
        """Defect 10: it would send every account in use across each day,
        picture and all."""
        d = self.b.join(ADA)
        self.run_()
        self.b.do("UPDATE session SET renewed = 0")
        with self.b.time():
            self.assertTrue(self.b.acc.who(d.token, renew=True)["renewed"])
        del self.asked[:]
        self.run_()
        self.assertEqual(self.asked[0]["blocks"], [])


class Deleted(Two):
    def test_at_one_address_is_at_the_other_its_sessions_and_its_bytes_too(self):
        at_b = self.b.join(ADA)
        at_b.say(["set", "theme", "dark"], mark(REFS[0], 1000, "kept-words-of-a-bookmark"))
        self.run_()
        at_a = self.a.join(ADA)
        self.assertTrue(self.b.delete(ADA))
        self.assertEqual(self.run_()["gone"], 0)                            # here it was gone already
        for table in ("user", "session", "item"):
            self.assertEqual(self.a.q(f"SELECT COUNT(*) FROM {table}"), [(0,)], table)
        with self.assertRaises(account.Refused):
            at_a.say()
        blob = b"".join(p.read_bytes() for p in self.a.acc.path.parent.iterdir() if p.name.startswith("a.db"))
        for word in (ADA["sub"].encode(), ADA["email"].encode(), b"Ada Reader", b"kept-words-of-a-bookmark"):
            self.assertNotIn(word, blob, word)
        # What is left is that it was: which account, and when, and nothing of its reader.
        self.assertEqual([r[0] for r in self.a.q("SELECT dig FROM gone")], [account.fingerprint("google", ADA["sub"])])
        self.in_step()

    def test_while_the_other_host_was_away_and_its_reader_went_on_there(self):
        at_b = self.b.join(ADA)
        at_b.say(mark(REFS[0], 1000))
        self.run_()
        at_a = self.a.join(ADA)
        at_a.say()
        self.assertTrue(self.a.delete(ADA))
        at_b.say(mark(REFS[1], 2000), ["set", "theme", "dark"])            # a day of reading, there
        got = self.run_()
        self.assertEqual(got["gone"], 1)
        self.assertEqual((self.a.q("SELECT COUNT(*) FROM user"), self.b.q("SELECT COUNT(*) FROM user")), ([(0,)], [(0,)]))
        with self.assertRaises(account.Refused):
            at_b.say()
        self.in_step()

    def test_at_the_host_that_answers_while_the_other_did_not_ask_for_weeks(self):
        """It waits to be told, however long: let go unheard, the account
        would stand at the other address and come back from it."""
        self.b.join(ADA).say(["set", "theme", "dark"])
        self.run_()
        self.assertTrue(self.a.delete(ADA))
        self.a.skew = self.b.skew = 40 * DAY
        self.run_()
        self.assertEqual((self.a.q("SELECT COUNT(*) FROM user"), self.b.q("SELECT COUNT(*) FROM user")), ([(0,)], [(0,)]))
        self.run_(full=True)
        self.in_step()
        self.assertEqual((self.a.q("SELECT COUNT(*) FROM user"), self.b.q("SELECT COUNT(*) FROM user")), ([(0,)], [(0,)]))

    def test_and_made_again_keeps_nothing_of_the_first(self):
        """Defect 4.  Deleted at one address and made again there while the
        other could not be reached, a tablet at the other writing on."""
        tablet = self.b.join(ADA)
        tablet.say(mark(REFS[0], 1000, "of the first account"))
        self.run_()
        self.assertTrue(self.a.delete(ADA))
        again = self.a.join(ADA)
        again.say(mark(REFS[1], 2000, "of the second"))
        tablet.say(mark(REFS[2], 3000, "of the first, later"), ["set", "theme", "dark"])
        self.in_step()
        for h in (self.a, self.b):
            self.assertEqual(h.kept(), {("mark", REFS[1]): mark(REFS[1], 2000, "of the second")[2]}, h.name)
        with self.assertRaises(account.Refused):
            tablet.say()
        # And made again at the other, the same.
        self.assertTrue(self.b.delete(ADA))
        self.b.join(ADA).say(["set", "whole", True])
        self.in_step()
        self.assertEqual(self.a.kept(), {("set", "whole"): True})

    def test_and_made_again_the_deletion_told_again_goes_before_the_account_whole(self):
        """Found by the test at this file's end, in one order of 1,500.  The
        asking host still tells of the first account, so the deletion is told
        it again, and by then stood after the second account in what the
        answering host tells: the second's news was laid over the first, and
        the deletion then took both."""
        tablet = self.b.join(ADA)
        tablet.say(mark(REFS[0], 1000, "of the first account"))
        self.run_()
        self.a.peer.page = self.b.peer.page = 1
        self.assertTrue(self.a.delete(ADA))
        self.a.join(BEN)
        again = self.a.join(ADA)
        again.say(mark(REFS[1], 2000, "of the second"))
        tablet.say(mark(REFS[2], 3000, "of the first, later"))
        self.lose = 1
        with self.assertRaises(Lost):
            self.run_()                           # the deletion and the second account numbered, and not heard
        tablet.say(["set", "theme", "dark"])
        self.run_()
        again.say(["set", "whole", True])
        self.in_step()
        for h in (self.a, self.b):
            self.assertEqual(h.kept(), {("mark", REFS[1]): mark(REFS[1], 2000, "of the second")[2], ("set", "whole"): True}, h.name)
        self.assertEqual(self.amiss, 0)             # by the rule itself, and not mended afterwards

    def test_two_accounts_met_at_one_address_only_and_deleted_there_do_not_come_back(self):
        """Found in the review of 2026-12-02, in the exchange as it had gone
        live.  Two accounts of one reader, each made at its own address; they
        meet at the one, whose answer is lost, so the other still holds its
        own as it was made, the later; the reader deletes at the first, whose
        clock is behind.  Dated by the elder's making alone, the deletion was
        earlier than the other host's account, which was kept there, told
        again, and made the account anew at both."""
        self.a.join(ADA).say(["set", "theme", "dark"])
        _real.t += 2
        self.b.join(ADA).say(["set", "lang", "ru"])
        self.a.skew = -4000
        self.lose = 1
        with self.assertRaises(Lost):
            self.run_()                           # met at a; b never hears
        self.assertTrue(self.a.delete(ADA))
        self.in_step()
        self.assertEqual(self.a.q("SELECT COUNT(*) FROM user") + self.b.q("SELECT COUNT(*) FROM user"), [(0,), (0,)])
        # And the other way about: met at b, which hears, and deleted there.
        self.a.skew = 0
        _real.t += 60
        self.a.join(ADA).say(["set", "theme", "dark"])
        _real.t += 2
        self.b.join(ADA).say(["set", "lang", "ru"])
        self.in_step()
        self.b.skew = -4000
        self.assertTrue(self.b.delete(ADA))
        self.in_step()
        self.assertEqual(self.a.q("SELECT COUNT(*) FROM user") + self.b.q("SELECT COUNT(*) FROM user"), [(0,), (0,)])
        self.assertEqual(self.amiss, 0)

    def test_a_deletion_is_never_dated_before_the_account_it_deletes(self):
        """An account made by a clock that is fast, deleted by one that is not."""
        self.a.skew = 60000
        self.a.join(ADA)
        self.run_()
        self.assertTrue(self.b.delete(ADA))
        self.in_step()
        self.assertEqual(self.a.q("SELECT COUNT(*) FROM user"), [(0,)])

    def test_is_forgotten_only_once_the_other_host_has_it_and_no_copy_can_bring_it_back(self):
        """Defect 5."""
        self.b.join(ADA)
        self.run_()
        self.lose = 99
        self.assertTrue(self.b.delete(ADA))
        self.a.skew = self.b.skew = 40 * DAY                                 # away for weeks, and not confirmed
        with self.assertRaises(Lost):
            self.run_()
        self.assertEqual(len(self.b.q("SELECT 1 FROM gone")), 1)
        self.lose = 0
        self.run_()
        # Taken there, where it deletes the account and is too old to keep:
        # no copy of this host's that still had the account is that old.
        gone = lambda: (len(self.a.q("SELECT 1 FROM gone")), len(self.b.q("SELECT 1 FROM gone")))
        self.assertEqual((self.a.q("SELECT COUNT(*) FROM user"), gone()), ([(0,)], (0, 1)))
        # Here it is kept from the day the other host had it: a copy of that
        # host's made the day before still has the account.
        self.a.skew = self.b.skew = 40 * DAY + 34 * DAY
        self.b.join(BEN)
        self.run_()                                # a week has passed: everything is told again
        self.assertEqual(gone(), (0, 1))
        self.a.skew = self.b.skew = 40 * DAY + 36 * DAY
        self.b.join(BEN).say(["set", "theme", "dark"])
        self.run_()
        self.assertEqual(gone(), (0, 0))

    def test_an_old_deletion_is_not_handed_back_and_forth_for_ever(self):
        """Each host lets a deletion go in its own time, and everything is
        told again once a week: what one host still has must not be kept
        anew by the other, which would then hand it back in its turn."""
        self.b.join(ADA)
        self.run_()
        self.lose = 99
        self.b.delete(ADA)
        self.a.skew = self.b.skew = 10 * DAY       # ten days before the other host could be reached
        with self.assertRaises(Lost):
            self.run_()
        self.lose = 0
        self.run_()
        gone = lambda: (len(self.a.q("SELECT 1 FROM gone")), len(self.b.q("SELECT 1 FROM gone")))

        def at(day: int) -> tuple:
            self.a.skew = self.b.skew = day * DAY
            self.run_(full=True)
            self.run_()
            return gone()

        for day in (12, 20, 30, 34):
            self.assertEqual(at(day), (1, 1), day)
        for day in (36, 40, 44):                   # let go there, 35 days after it was made; still kept here
            self.assertEqual(at(day), (0, 1), day)
        for day in (46, 60, 90):                   # and here, 35 days after the other host had it
            self.assertEqual(at(day), (0, 0), day)

    def test_no_more_than_a_few_at_the_other_hosts_word_in_a_day(self):
        self.a.peer.gone_day = 2
        readers = [{"sub": str(10 ** 20 + i), "email": f"r{i}@example.org", "name": f"Reader {i}"} for i in range(4)]
        for who in readers:
            self.b.join(who)
        self.run_()
        for who in readers[:3]:
            self.b.delete(who)
        with self.assertRaises(account.Refused) as e:
            self.run_()
        self.assertEqual((e.exception.status, e.exception.why), (409, "deletions"))
        self.assertEqual(self.a.q("SELECT COUNT(*) FROM user"), [(4,)])     # the page refused whole
        self.a.peer.gone_day = 20                                            # its keeper says it is meant
        self.in_step()
        self.assertEqual(self.a.q("SELECT COUNT(*) FROM user"), [(1,)])


class Meeting(Two):
    def test_two_accounts_of_one_reader_as_a_second_devices_first_sign_in(self):
        """Defect 7.  Not a setting at a time: the elder account's settings
        whole, every live bookmark of both, the later place."""
        at_a = self.a.join(ADA)
        at_a.say(["set", "theme", "dark"], mark(REFS[0], 1000), mark(REFS[3], 900), place(REFS[0], 5000))
        at_a.say(["mark", REFS[3], None])
        self.b.skew = 2000                        # the younger, made at the other address
        at_b = self.b.join(ADA)
        at_b.say(["set", "lang", "ru"], ["set", "theme", "light"], mark(REFS[1], 2000), mark(REFS[3], 950), place(REFS[1], 4000))
        got = self.run_()
        self.assertEqual(got["pages"], 1)
        self.in_step()
        k = self.a.kept()
        self.assertEqual(k[("set", "theme")], "dark")
        self.assertIsNone(k[("set", "lang")])                                # the younger's, back at its default
        self.assertEqual({key for kind, key in k if kind == "mark" and k[(kind, key)]}, {REFS[0], REFS[1], REFS[3]})
        self.assertEqual(k[("place", "")]["ref"], REFS[0])
        self.assertEqual(self.a.q("SELECT link FROM user") + self.b.q("SELECT link FROM user"), [(1,), (1,)])
        self.assertEqual(self.a.q("SELECT made FROM user"), self.b.q("SELECT made FROM user"))
        # The younger's browser is told, as of another device's changes.
        got = at_b.say()["ch"]
        self.assertIn(["set", "theme", "dark"], got)
        self.assertIn(["set", "lang", None], got)
        # The elder's, of the one bookmark it lacked.
        self.assertEqual({c[1] for c in at_a.say()["ch"] if c[0] == "mark"}, {REFS[1], REFS[3]})

    def test_an_account_the_other_host_has_never_had_is_told_whole(self):
        """Whatever of it was numbered before, in a request that never
        arrived: met by half of it, the elder's settings would not be whole."""
        self.a.join(ADA).say(["set", "theme", "dark"])
        self.b.skew = 2000
        at_b = self.b.join(ADA)
        at_b.say(["set", "theme", "light"])
        self.drop = 1
        with self.assertRaises(Lost):
            self.run_()
        at_b.say(["set", "lang", "ru"], mark(REFS[1], 2000))
        self.a.peer.page = self.b.peer.page = 1
        self.run_()
        self.assertEqual(len(self.asked[0]["blocks"][0]["items"]), 3)
        self.in_step()
        for h in (self.a, self.b):
            k = h.kept()
            self.assertEqual((k[("set", "theme")], k[("set", "lang")], k[("mark", REFS[1])]["at"]), ("dark", None, 2000), h.name)

    def test_the_youngers_settings_where_the_elder_never_had_an_exchange(self):
        self.a.join(ADA)
        self.b.skew = 2000
        self.b.join(ADA).say(["set", "theme", "light"])
        self.in_step()
        self.assertEqual(self.a.kept(), {("set", "theme"): "light"})

    def test_met_once_though_the_answer_was_lost(self):
        self.a.join(ADA).say(["set", "theme", "dark"], mark(REFS[0], 1000))
        self.b.skew = 2000
        self.b.join(ADA).say(["set", "lang", "ru"], mark(REFS[1], 2000))
        self.lose = 1
        with self.assertRaises(Lost):
            self.run_()
        self.assertEqual(self.a.q("SELECT link FROM user"), [(1,)])          # met, there
        self.in_step()
        self.assertEqual(sum(x["took"]["met"] for x in self.said) + self.b.q("SELECT COUNT(*) FROM user WHERE link = 0")[0][0], 1)
        k = self.b.kept()
        self.assertEqual((k[("set", "theme")], k[("set", "lang")]), ("dark", None))
        self.assertEqual({key for kind, key in k if kind == "mark"}, {REFS[0], REFS[1]})

    def test_the_bookmarks_of_two_accounts_each_at_a_browsers_limit_are_all_kept(self):
        """Defect 6: a row dropped for the limit, with the cursor moving on, was lost for good."""
        with mock.patch.object(account, "MARKS_MAX", 2), mock.patch.object(peer, "MARKS_MAX", 4):
            self.a.join(ADA).say(mark(REFS[0], 1), mark(REFS[1], 2))
            self.b.join(ADA).say(mark(REFS[2], 3), mark(REFS[3], 4))
            self.in_step()
            self.assertEqual(len(self.a.kept()), 4)
            # More than two accounts' worth is what no host of this site's sends.
            with mock.patch.object(peer, "MARKS_MAX", 3):
                self.b.do("UPDATE item SET g = NULL")
                self.a.do("DELETE FROM item")
                with self.assertRaises(account.Refused):
                    self.run_()


class OnTheBoard(Two):
    """The quiz's board over the exchange (board.py; Tigran, 2026-12-02: one
    board at both addresses, a line the account's).  Not "the later stands":
    of two answers the earlier does, and a line taken off takes with it every
    answer given before.  Each test that names a fault is one the design's
    review found before anything was built."""

    def both(self) -> None:
        """Ada's account at both addresses, and the two in step."""
        self.b.join(ADA).say(["set", "theme", "dark"])
        self.in_step()

    def test_a_line_put_on_at_one_address_is_at_the_other_with_its_answers(self):
        self.both()
        self.b.put_on(ADA, *P32[:3])
        got = self.run_()
        self.assertEqual((got["pages"], got["there"]["answers"]), (1, 3))
        self.assertEqual(self.a.lines(), self.b.lines())
        ada = {"key": board.line_key("google", ADA["sub"]), "name": ADA["name"], "pic": ""}
        self.assertEqual(self.a.lines(), [{**ada, "right": 3, "answered": 3, "papers": 0}])
        # An account with nothing but an answer to tell is found by it.
        self.b.answer(ADA, *P32[3:5])
        self.run_()
        self.assertEqual(self.a.lines()[0]["right"], 5)
        # And from the host that answers to the one that asks.
        self.a.answer(ADA, P32[5])
        self.in_step()
        self.assertEqual(self.b.lines(), [{**ada, "right": 6, "answered": 6, "papers": 1}])
        # With nothing changed, nothing of the board is told.
        self.run_()
        self.assertNotIn("quiz", json.dumps(self.asked[-1]) + json.dumps(self.said[-1]))

    def test_of_two_answers_to_one_question_the_earlier_stands_at_both(self):
        """Not the later, as of everything else an account keeps: the first
        answer a reader gave, at whichever address it was given."""
        self.both()
        self.a.put_on(ADA)
        self.in_step()
        self.a.answer(ADA, [366, 1, 1])           # wrong, and first, at one address
        self.b.answer(ADA, [366, 1, 2])           # right, and later, at the other, each unseen by the other
        self.b.answer(ADA, [367, 1, 7])           # and the other way about
        self.a.answer(ADA, [367, 1, 1])
        self.in_step()
        for h in (self.a, self.b):
            self.assertEqual(h.answers(), {(366, 1): 1, (367, 1): 7}, h.name)
        self.assertEqual(self.a.lines()[0]["right"], 1)

    def test_taken_off_at_one_address_it_is_off_at_the_other_an_answer_on_its_way_too(self):
        self.both()
        self.b.put_on(ADA, *P32[:2])
        self.in_step()
        self.a.take_off(ADA)
        self.b.answer(ADA, P32[2])                # meanwhile at the other address, where the line still stands
        got = self.run_()
        self.assertEqual(got["there"]["answers"], 0)        # come dead, and never written there
        self.in_step()
        for h in (self.a, self.b):
            self.assertEqual((h.lines(), h.answers()), ([], {}), h.name)
        with self.assertRaises(account.Refused) as e:
            self.b.answer(ADA, P32[3])            # not on the board: the browser offers again
        self.assertEqual(e.exception.status, 404)
        # Put on again, it begins from nothing, and nothing given before comes back,
        # not when everything is told again either.
        self.b.put_on(ADA, P32[4])
        self.in_step()
        self.run_(full=True)
        self.in_step()
        for h in (self.a, self.b):
            self.assertEqual(h.answers(), {(370, 1): 2}, h.name)
        self.assertEqual(self.amiss, 0)

    def test_a_leaving_stands_whatever_the_two_hosts_clocks_say(self):
        """No answer's time is compared with a leaving's: here every answer
        was given, by its host's clock, a minute after the line was taken off."""
        self.both()
        self.a.skew = 60000
        self.a.put_on(ADA, *P32[:2])
        self.in_step()
        self.b.take_off(ADA)
        self.in_step()
        for h in (self.a, self.b):
            self.assertEqual((h.lines(), h.answers()), ([], {}), h.name)
        self.b.put_on(ADA, P32[2])                # and what is given after it is kept, by the slower clock too
        self.in_step()
        for h in (self.a, self.b):
            self.assertEqual(h.answers(), {(368, 1): 8}, h.name)

    def test_each_leaving_is_past_the_last_though_the_clock_was_set_back(self):
        """Or a line taken off twice would be, to the other host, taken off
        once, and what was given between the two would stand there."""
        self.both()
        self.b.put_on(ADA, P32[0])
        self.b.take_off(ADA)
        self.in_step()
        self.b.skew = -3600 * 1000                # this host's clock, an hour back
        self.b.put_on(ADA, P32[1])
        self.in_step()
        self.b.take_off(ADA)
        self.in_step()
        for h in (self.a, self.b):
            self.assertEqual((h.lines(), h.answers()), ([], {}), h.name)
        self.b.put_on(ADA, P32[2])
        self.in_step()
        self.assertEqual(self.a.answers(), {(368, 1): 8})

    def test_hidden_at_one_address_it_is_hidden_at_both_and_its_reader_is_not_told(self):
        self.both()
        self.b.put_on(ADA, P32[0])
        self.in_step()
        self.assertTrue(self.a.hide(ADA))
        self.in_step()
        self.assertEqual((self.a.lines(), self.b.lines()), ([], []))
        me = self.b.board.me(self.b.uid(ADA))
        self.assertEqual((me["on"], me["place"]), (True, None))
        self.assertTrue(self.a.hide(ADA, False))
        self.in_step()
        self.assertEqual(len(self.b.lines()), 1)

    def test_hidden_at_one_address_while_taken_off_at_the_other_each_hears_of_the_others(self):
        """The line's row is three things under one mark: taking the other
        host's leaving must not make the row its own, the hiding untold."""
        self.both()
        self.b.put_on(ADA, P32[0])
        self.in_step()
        self.a.hide(ADA)
        self.b.take_off(ADA)
        self.run_()
        self.b.put_on(ADA, P32[1])
        self.in_step()
        self.assertEqual((self.a.lines(), self.b.lines()), ([], []))          # put on again, and hidden still, at both
        self.assertEqual(self.a.q("SELECT hid FROM board") + self.b.q("SELECT hid FROM board"), [(1,), (1,)])

    def test_every_writer_of_a_line_leaves_it_for_the_other_host_to_be_told(self):
        """A row changed in place keeps its mark, and the change is not told
        until everything is: the line's row is written whole by every one."""
        self.both()
        for h in (self.b, self.a):                # the row its own, and the row come from the other host
            for act in (lambda: h.put_on(ADA, P32[0]), lambda: h.hide(ADA), lambda: h.hide(ADA, False),
                        lambda: h.take_off(ADA)):
                act()
                self.assertEqual(h.q("SELECT g FROM board"), [(None,)], h.name)
                self.in_step()
                self.assertNotEqual(self.a.q("SELECT g FROM board") + self.b.q("SELECT g FROM board"), [(None,), (None,)])

    def test_the_account_deleted_its_line_is_gone_at_both(self):
        self.both()
        self.b.put_on(ADA, *P32)
        self.in_step()
        self.assertTrue(self.a.delete(ADA))
        self.in_step()
        for h in (self.a, self.b):
            self.assertEqual(h.q("SELECT COUNT(*) FROM board") + h.q("SELECT COUNT(*) FROM answer"), [(0,), (0,)], h.name)
            self.assertEqual(h.lines(), [])
            self.assertIsNone(h.meta("peer:orphans"))

    def test_deleted_and_made_again_the_second_accounts_line_is_kept_and_nothing_of_the_firsts(self):
        """As the test of that name for what an account keeps (Deleted): the
        deletion told again goes before the second account, whole, its line
        with it; told first, the line would be laid over the first account's
        and deleted with it."""
        self.b.join(ADA).say(["set", "theme", "dark"])
        self.b.put_on(ADA, *P32[:2])
        self.run_()
        self.a.peer.page = self.b.peer.page = 1
        self.assertTrue(self.a.delete(ADA))
        self.a.join(BEN)
        self.a.join(ADA)
        self.a.put_on(ADA, P32[5])
        self.b.answer(ADA, P32[2])                # of the first, later
        self.lose = 1
        with self.assertRaises(Lost):
            self.run_()                           # the deletion and the second account numbered, and not heard
        self.b.answer(ADA, P32[3])
        self.run_()
        self.a.answer(ADA, P32[4])
        self.in_step()
        for h in (self.a, self.b):
            self.assertEqual(h.answers(), {(371, 1): 32, (370, 1): 2}, h.name)
            self.assertEqual([x["answered"] for x in h.lines()], [2], h.name)
        self.assertEqual(self.amiss, 0)

    def test_a_deletion_told_again_is_followed_by_the_account_made_since_whole_its_line_with_it(self):
        """Though the other host has that account, and was told all of it
        before: the deletion deletes there whatever was made no later than
        it, and what is told after it must be enough to stand alone."""
        self.b.join(ADA).say(["set", "theme", "light"])
        self.in_step()
        self.assertTrue(self.a.delete(ADA))
        self.a.join(ADA).say(["set", "theme", "dark"], mark(REFS[0], 1000))
        self.a.put_on(ADA, *P32[:2])
        self.in_step()
        self.assertEqual(self.a.q("SELECT link FROM user"), [(1,)])
        self.a.do("UPDATE gone SET g = NULL")     # as when the other host tells of the first account once more
        self.run_()
        told = self.said[-1]
        self.assertEqual((len(told["gone"]), len(told["blocks"])), (1, 1))
        b = told["blocks"][0]
        self.assertEqual((len(b["items"]), len(b["quiz"]["ans"]), "prof" in b), (2, 2, True))
        self.in_step()
        self.assertEqual(self.b.answers(), {(366, 1): 2, (367, 1): 7})

    def test_two_accounts_of_one_reader_meeting_have_one_line_and_the_elders_settings_whole(self):
        """An account the other host has never had goes whole, its line and
        its answers under the one number with the rest.  Told apart, the line
        alone would meet the other account with no settings, which reads as
        every one of them put back to its default."""
        self.a.join(ADA).say(["set", "theme", "dark"])
        self.a.put_on(ADA, [366, 1, 1], P32[1])
        first = self.a.q("SELECT at FROM board")
        self.b.skew = 2000
        self.b.join(ADA).say(["set", "lang", "ru"])
        self.b.put_on(ADA, P32[0], P32[2])
        self.drop = 1
        with self.assertRaises(Lost):
            self.run_()                           # numbered, and never arrived
        self.b.answer(ADA, P32[3])
        self.a.peer.page = self.b.peer.page = 1
        self.run_()
        told = self.asked[0]["blocks"]
        self.assertEqual((len(told), len(told[0]["items"]), len(told[0]["quiz"]["ans"])), (1, 1, 3))
        self.in_step()
        for h in (self.a, self.b):
            k = h.kept()
            self.assertEqual((k[("set", "theme")], k[("set", "lang")]), ("dark", None), h.name)
            self.assertEqual(h.answers(), {(366, 1): 1, (367, 1): 7, (368, 1): 8, (369, 1): 4}, h.name)
            self.assertEqual(len(h.lines()), 1, h.name)
            self.assertEqual(h.q("SELECT at FROM board"), first, h.name)      # put on when it first was, at either address

    def test_a_row_of_the_board_with_no_account_or_no_line_is_cleared_counted_and_stops_nothing(self):
        """No writer makes one; a hand in the file, or the build before this
        one put back, could.  Left, either would stop the exchange for every
        account at the next numbering."""
        self.both()
        self.b.join(BEN).say(["set", "theme", "light"])
        ada = self.b.uid(ADA)
        self.b.do("INSERT INTO answer (user_id, question, v, e, mask, at) VALUES (?, 366, 1, 0, 2, 5)", ada)      # no line
        self.b.do("INSERT INTO board (user_id, since, e, at) VALUES (999, 0, 0, 5)")                             # no account
        self.b.do("INSERT INTO answer (user_id, question, v, e, mask, at) VALUES (999, 366, 1, 0, 2, 5)")
        with self.assertLogs("ubsite.peer", "WARNING"):
            self.in_step()
        self.assertEqual(self.b.q("SELECT COUNT(*) FROM board") + self.b.q("SELECT COUNT(*) FROM answer"), [(0,), (0,)])
        self.assertEqual(self.b.meta("peer:orphans"), "3")
        self.assertEqual(len(self.a.q("SELECT 1 FROM user")), 2)                # and the other account crossed all the same

    def test_an_answer_to_a_question_this_hosts_build_has_not_is_kept(self):
        """For the minutes of a deploy the two hosts' builds differ: not
        refused, which would stop the exchange, and counted for nothing."""
        self.both()
        self.b.put_on(ADA, P32[0])
        self.b.do("INSERT INTO answer (user_id, question, v, e, mask, at) VALUES (?, 99998, 1, 0, 1, ?)",
                  self.b.uid(ADA), self.b.now())
        self.in_step()
        self.assertEqual(self.a.answers(), {(366, 1): 2, (99998, 1): 1})
        self.assertEqual(self.a.lines()[0]["answered"], 1)

    def test_at_the_boards_door_only_a_layout_its_question_has_or_has_had(self):
        """A reader could once send any layout to 999 of each question: more
        rows than a block may hold, and the block refused whole."""
        self.both()
        self.b.put_on(ADA, [366, 1, 2], [366, 2, 2], [366, 999, 2], [99998, 1, 1])
        self.assertEqual(self.b.answers(), {(366, 1): 2})


class PutBack(Two):
    """Defects 2 and 9: a database put back from last night's copy, on
    either host, and the full exchange that follows."""

    def before(self):
        self.at_b, self.at_a = self.b.join(ADA), None
        self.at_b.say(["set", "theme", "dark"], mark(REFS[0], 1000))
        self.b.join(BEN)
        self.b.put_on(ADA, *P32[:2])              # and a line on the board, with two answers
        self.b.put_on(BEN, P32[0])
        self.run_()
        self.at_a = self.a.join(ADA)
        self.at_a.say()

    def put_back(self, h: Host, copy: dict) -> None:
        for p in h.acc.path.parent.glob(h.acc.path.name + "*"):
            p.unlink()
        copy["copy"].rename(h.acc.path)

    def after(self, h: Host):
        """What happens between the copy and its being put back: changes at
        both addresses, exchanged, and an account deleted."""
        with h.time():
            copy = h.acc.backup()
        self.a.skew = self.b.skew = 5000
        self.at_a.say(["set", "theme", "light"], mark(REFS[1], 2000))
        self.at_b.say(mark(REFS[2], 3000))
        self.a.take_off(ADA)                      # the line taken off, and put on again with one other answer
        self.b.delete(BEN)
        self.in_step()
        self.a.put_on(ADA, P32[5])
        self.in_step()
        return copy

    def check(self):
        for h in (self.a, self.b):
            k = h.kept()
            self.assertEqual(k[("set", "theme")], "light", h.name)
            self.assertEqual({key for kind, key in k if kind == "mark"}, {REFS[0], REFS[1], REFS[2]}, h.name)
            self.assertEqual(h.q("SELECT COUNT(*) FROM user"), [(1,)], h.name)   # and the deleted stays deleted
            # The leaving outlives the copy put back: nothing given before it is on the board again.
            self.assertEqual((h.answers(), [x["answered"] for x in h.lines()]), ({(371, 1): 32}, [1]), h.name)
        self.assertEqual(self.a.all(), self.b.all())

    def test_on_the_host_that_answers(self):
        self.before()
        copy = self.after(self.a)
        was = self.a.meta("id")
        self.put_back(self.a, copy)
        self.assertEqual(self.a.q("SELECT COUNT(*) FROM user"), [(2,)])
        got = self.run_()
        self.assertGreater(got["pages"], 1)                                  # refused, then everything
        self.assertNotEqual(self.a.meta("id"), was)                          # found behind: its browsers start over
        self.assertTrue(self.at_a.say().get("restart"))
        self.in_step()
        self.check()

    def test_on_the_host_that_asks(self):
        self.before()
        copy = self.after(self.b)
        was = self.b.meta("id")
        self.put_back(self.b, copy)
        self.run_()
        self.assertNotEqual(self.b.meta("id"), was)
        self.in_step()
        self.check()

    def test_and_written_past_the_number_it_was_seen_at(self):
        """Where no counter tells: the copy's numbers have passed what the
        other host saw.  The cursors are not a pair this database answered."""
        self.before()
        copy = self.after(self.a)
        self.put_back(self.a, copy)
        self.a.skew = self.b.skew = 9000
        ben = self.a.join(BEN)
        for i in range(30):                                                 # a day's writing there, unexchanged
            ben.say(["set", "theme", "dark" if i % 2 else "light"])
            self.a.peer.answer({"v": peer.V, "db": "0" * 16, "to": None, "sent": 0, "seen": 0, "upto": 0,
                                "full": None, "gone": [], "blocks": [], "dry": True})   # numbers given, as a run gives them
        with self.a.time():
            con = self.a.acc._con(True)
            con.execute("BEGIN IMMEDIATE")
            peer.number(con)
            account.meta_put(con, "g", 10 ** 6)
            con.execute("COMMIT")
            con.close()
        self.run_()
        self.in_step()
        for h in (self.a, self.b):
            self.assertEqual(h.kept()[("set", "theme")], "light", h.name)
            self.assertEqual({key for kind, key in h.kept() if kind == "mark"}, {REFS[0], REFS[1], REFS[2]}, h.name)

    def test_a_full_exchange_is_begun_once_however_often_its_first_page_is_sent(self):
        """Defect 9."""
        self.before()
        self.at_a.say(mark(REFS[3], 9))
        self.lose = 1
        with self.assertRaises(Lost):
            self.run_(full=True)
        token = self.b.meta("peer:full")
        self.assertEqual(self.a.meta("peer:token"), token)
        told = self.a.q("SELECT COUNT(*) FROM item WHERE g = 0")[0][0]      # what came from the other, in that page
        self.assertGreater(told, 0)
        del self.asked[:]
        self.run_()
        self.assertEqual(self.asked[0]["full"], token)                       # the same exchange, gone on with
        self.assertIsNone(self.b.meta("peer:full"))
        self.assertGreaterEqual(self.a.q("SELECT COUNT(*) FROM item WHERE g = 0")[0][0], told)
        self.in_step()

    def test_everything_is_told_again_once_a_week(self):
        self.before()
        del self.asked[:]
        self.run_()
        self.assertIsNone(self.asked[0]["full"])
        self.a.skew = self.b.skew = 8 * DAY
        del self.asked[:]
        self.run_()
        self.assertTrue(self.asked[0]["full"])
        self.assertIsNone(self.b.meta("peer:full"))                          # and done with
        del self.asked[:]
        self.run_()
        self.assertIsNone(self.asked[0]["full"])
        self.in_step()


class Refusing(Two):
    def page(self, **over) -> dict:
        """A page as the asking host would send it, with one thing wrong."""
        self.b.join(ADA).say(["set", "theme", "dark"], mark(REFS[0], 1000), place(REFS[1], 2000))
        self.b.do("UPDATE user SET photo = ?, photo_type = 'image/jpeg'", JPEG)
        with self.b.time():
            return json.loads(json.dumps(self.b.peer.ask()))

    def refused(self, req: dict, why: str | None = None, status: int = 422):
        was = self.a.all()
        with self.assertRaises(account.Refused) as e:
            with self.a.time():
                self.a.peer.answer(req)
        self.assertEqual(e.exception.status, status, e.exception.why)
        if why:
            self.assertEqual(e.exception.why, why)
        self.assertEqual(self.a.all(), was)
        self.assertIsNone(self.a.meta("peer:last"))                          # and no cursor moved

    def test_what_no_host_of_this_sites_would_send(self):
        """Defect 11.  Each refused whole, with nothing written."""
        req = self.page()
        ahead = self.a.now() + 10 * 60 * 1000
        b = req["blocks"][0]
        items = {(r[0], r[1]): i for i, r in enumerate(b["items"])}

        def with_(change):
            r = json.loads(json.dumps(req))
            change(r, r["blocks"][0], r["blocks"][0]["items"])
            return r

        for why, change in [
            ("ahead", lambda r, b, it: it[items[("set", "theme")]].__setitem__(4, ahead)),
            ("ahead", lambda r, b, it: b["prof"].__setitem__("w", ahead)),
            ("ahead", lambda r, b, it: b.__setitem__("made", account.stamp_of(ahead))),
            ("ahead", lambda r, b, it: r["gone"].append(["0" * 64, ahead])),
            ("item", lambda r, b, it: it[items[("set", "theme")]].__setitem__(4, 0)),            # a stamp before its time
            ("setting", lambda r, b, it: it[items[("set", "theme")]].__setitem__(2, True)),      # not of its setting's type
            ("setting", lambda r, b, it: it[items[("set", "theme")]].__setitem__(1, "Not A Key")),
            ("mark", lambda r, b, it: it[items[("mark", REFS[0])]][2].__setitem__("extra", 1)),
            ("mark", lambda r, b, it: it[items[("mark", REFS[0])]][2].__setitem__("q", "a\x00b")),
            ("mark", lambda r, b, it: it[items[("mark", REFS[0])]][2].__setitem__("at", 1000.0)),
            ("place", lambda r, b, it: it[items[("place", "")]][2].__setitem__("at", 1)),        # not its row's time
            ("paragraph", lambda r, b, it: it[items[("mark", REFS[0])]].__setitem__(1, "999:9.9")),
            ("item", lambda r, b, it: it.append(it[0])),
            ("picture", lambda r, b, it: b["prof"].__setitem__("photo", base64.b64encode(b"<svg onload=x>").decode())),
            ("picture", lambda r, b, it: b["prof"].__setitem__("type", "image/svg+xml")),
            ("block", lambda r, b, it: b.__setitem__("p", "elsewhere")),
            ("block", lambda r, b, it: b.__setitem__("email", "no address")),
            ("deletion", lambda r, b, it: r["gone"].append(["not a fingerprint", 5])),
        ]:
            with self.subTest(why=why):
                self.refused(with_(change), why)
        # As it was, it is taken.
        with self.a.time():
            self.assertEqual(self.a.peer.answer(req)["took"]["made"], 1)

    def test_what_no_host_of_this_sites_would_send_of_a_line(self):
        self.b.join(ADA).say(["set", "theme", "dark"])
        self.b.put_on(ADA, P32[0])
        self.b.take_off(ADA)
        self.b.put_on(ADA, *P32[:2])              # put on again: under a `since` that is not nothing
        with self.b.time():
            req = json.loads(json.dumps(self.b.peer.ask()))
        ahead = self.a.now() + 10 * 60 * 1000
        self.assertEqual(len(req["blocks"][0]["quiz"]["ans"]), 2)

        def with_(change):
            r = json.loads(json.dumps(req))
            change(r["blocks"][0], r["blocks"][0]["quiz"])
            return r

        for why, change in [
            ("line", lambda b, q: b.__setitem__("quiz", [])),
            ("ahead", lambda b, q: q.__setitem__("since", ahead)),
            ("line", lambda b, q: q.__setitem__("e", q["since"] + 1)),               # put on under a leaving that is not yet
            ("line", lambda b, q: q.__setitem__("at", None)),
            ("ahead", lambda b, q: q.__setitem__("at", ahead)),
            ("line", lambda b, q: q.__setitem__("hid", [2, 0])),
            ("line", lambda b, q: q.__setitem__("hid", [True, 0])),
            ("ahead", lambda b, q: q["hid"].__setitem__(1, ahead)),
            ("answers", lambda b, q: q.__setitem__("ans", "all of them")),
            ("answers", lambda b, q: q["ans"].append(q["ans"][0])),                   # a question twice under one layout
            ("answers", lambda b, q: q["ans"][0].__setitem__(2, q["since"] + 1)),
            ("answers", lambda b, q: q["ans"][0].__setitem__(3, 0)),
            ("answers", lambda b, q: q["ans"][0].__setitem__(3, 512)),
            ("answers", lambda b, q: q["ans"][0].__setitem__(0, 0)),
            ("answers", lambda b, q: q["ans"][0].__setitem__(1, 1.0)),
            ("answers", lambda b, q: q["ans"][0].append(1)),
            ("ahead", lambda b, q: q["ans"][0].__setitem__(4, ahead)),
        ]:
            with self.subTest(why=why):
                self.refused(with_(change), why)
        # A question under two of its layouts is no fault, and as it was it is taken.
        ok = with_(lambda b, q: q["ans"].append([q["ans"][0][0], 2] + q["ans"][0][2:]))
        with self.a.time():
            self.assertEqual(self.a.peer.answer(ok)["took"]["answers"], 3)

    def test_another_version_and_what_is_no_request(self):
        req = self.page()
        self.refused({**req, "v": peer.V + 1}, "version", 409)
        for bad in ([], {**req, "db": "x"}, {**req, "seen": -1}, {**req, "upto": True}, {**req, "full": "token?"},
                    {**req, "sent": 5, "upto": 4}):
            self.refused(bad, status=400)

    def test_cursors_it_never_answered_with_and_a_database_it_is_not(self):
        req = self.page()
        with self.a.time():
            self.assertEqual(self.a.peer.answer({**req, "to": "f" * 16}), {"restart": True, "db": self.a.meta("id"), "upto": 0})
            self.a.peer.answer(req)
            got = self.a.peer.answer({**req, "full": None, "sent": 3, "seen": 3, "upto": 3, "gone": [], "blocks": []})
        self.assertTrue(got["restart"])
        self.assertEqual(self.a.q("SELECT COUNT(*) FROM user"), [(1,)])

    def test_dry_is_all_of_it_done_and_none_of_it_kept(self):
        """Defect 13: what a run would change is asked without changing the
        host that answers."""
        self.a.join(BEN).say(["set", "whole", True])
        req = self.page()
        was = (self.a.all(), self.a.q("SELECT key, value FROM meta ORDER BY key"),
               self.a.q("SELECT g FROM item"), self.a.q("SELECT g FROM user"))
        with self.a.time():
            got = self.a.peer.answer({**req, "dry": True})
        self.assertEqual((got["took"]["made"], len(got["blocks"])), (1, 1))
        self.assertEqual((self.a.all(), self.a.q("SELECT key, value FROM meta ORDER BY key"),
                          self.a.q("SELECT g FROM item"), self.a.q("SELECT g FROM user")), was)


class Ids(Two):
    def test_an_accounts_id_is_never_one_that_an_account_had_before(self):
        """Defect 12: a browser knows an account by its id and the database's."""
        self.b.join(ADA)
        self.b.join(BEN)
        self.assertEqual(self.b.q("SELECT id FROM user ORDER BY id"), [(1,), (2,)])
        self.b.delete(BEN)
        self.b.join({**BEN, "sub": "3" * 21})
        self.assertEqual(self.b.q("SELECT id FROM user ORDER BY id"), [(1,), (3,)])
        # Nor one made at the other host's word.
        self.b.delete({**BEN, "sub": "3" * 21})
        self.a.skew = 2000                        # made after the first of that name was deleted, by more than a second
        self.a.join(BEN)
        self.run_()
        self.assertEqual(self.b.q("SELECT id FROM user ORDER BY id"), [(1,), (4,)])


class InAnyOrder(Two):
    """Whatever is done at either address, in whatever order, with pages cut
    anywhere and answers lost: once the hosts have exchanged and come to
    rest, the two files are equal; and telling everything again changes
    nothing."""

    READERS = [{"sub": str(10 ** 20 + i), "email": f"r{i}@example.org", "name": f"Reader {i}"} for i in range(3)]

    def one(self, seed: int) -> None:
        r = random.Random(seed)
        hosts = (self.a, self.b)
        devices: list[tuple[dict, Device]] = []
        for _ in range(70):
            what = r.random()
            h = r.choice(hosts)
            if what < 0.12 or not devices:
                who = r.choice(self.READERS)
                devices.append((who, h.join(who)))
            elif what < 0.27:
                # The quiz's board: a line put on, answers given, taken off, hidden by hand.
                who, act = r.choice(self.READERS), r.random()
                given = [[366 + r.randrange(6), 1, r.choice([1, 2, 4, 7, 8, 32])] for _ in range(r.randrange(0, 4))]
                try:
                    if act < 0.35:
                        h.put_on(who, *given)
                    elif act < 0.75:
                        h.answer(who, *given)
                    elif act < 0.90:
                        h.take_off(who)
                    else:
                        h.hide(who, r.random() < 0.6)
                except account.Refused:
                    pass                                                    # no such account there, or not on the board
            elif what < 0.70:
                who, d = r.choice(devices)
                t = d.host.now()
                ch = r.choice([
                    ["set", "theme", r.choice(["dark", "light", None])],
                    ["set", "whole", r.choice([True, False, None])],
                    ["set", "lang", r.choice(["ru", "en", None])],
                    mark(r.choice(REFS), t - r.randrange(0, 5000), r.choice(["one", "two"])),
                    ["mark", r.choice(REFS), None],
                    place(r.choice(REFS), t - r.randrange(0, 5000)),
                ])
                try:
                    d.say(ch)
                except account.Refused:
                    devices.remove((who, d))                               # its account deleted, or its session
            elif what < 0.75:
                h.delete(r.choice(self.READERS))
            elif what < 0.80:
                h.skew += r.randrange(0, 3000)
            elif what < 0.84:
                _real.t += r.choice([0.5, 1.5, 30])                          # and time passes
            else:
                self.a.peer.page = self.b.peer.page = r.choice([1, 1, 600, peer.PAGE])
                self.lose = 1 if r.random() < 0.3 else 0
                self.drop = 1 if r.random() < 0.15 else 0          # or the request itself never arrives
                try:
                    self.run_(full=r.random() < 0.1)
                except Lost:
                    pass
                self.lose = self.drop = 0
        self.lose = 0
        self.a.peer.page = self.b.peer.page = peer.PAGE
        self.in_step()
        self.assertEqual(self.amiss, 0)             # by the rules themselves, with nothing to mend
        was = self.a.all()
        self.run_(full=True)
        self.settle()
        self.assertEqual((self.a.all(), self.b.all()), (was, was))
        self.assertEqual(self.a.lines(), self.b.lines())                    # one board, at both addresses
        for h in hosts:                                                     # and no thing of an account that is not
            for t in ("item", "board", "answer"):
                self.assertEqual(h.q(f"SELECT COUNT(*) FROM {t} WHERE user_id NOT IN (SELECT id FROM user)"), [(0,)], t)
            self.assertIsNone(h.meta("peer:orphans"))                       # nor was one ever cleared away (trap 86)
            self.assertEqual(h.q("SELECT COUNT(*) FROM user WHERE link = 0"), [(0,)])
            # No answer but under its line's last putting on.
            self.assertEqual(h.q("SELECT COUNT(*) FROM answer a JOIN board b USING (user_id) WHERE a.e <> b.since"), [(0,)])

    def test_the_two_come_to_the_same(self):
        for seed in range(40):
            with self.subTest(seed=seed):
                self.setUp()
                try:
                    self.one(seed)
                finally:
                    self.tearDown()
        self.setUp()


SECRET = "the-two-hosts-own-secret-0123456789abcdef"


class Other:
    """The answering host on this machine's loopback, for the asking host's
    line to it: a real connection, answered by a host's answer() to the
    secret, or by whatever a test has it say instead."""

    def __init__(self, host: Host):
        other, self.heard, self.say = self, [], None

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):                     # what a request sent on elsewhere becomes
                other.heard.append((self.path, dict(self.headers)))
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                other.heard.append((self.path, dict(self.headers)))
                status, head, body = 200, {}, b""
                if other.say is not None:
                    status, head, body = other.say
                elif self.path != "/account/peer" or self.headers.get("Authorization") != "Bearer " + SECRET:
                    status = 404
                else:
                    try:
                        with host.time():
                            body = json.dumps(host.peer.answer(json.loads(raw))).encode()
                    except account.Refused as e:
                        status, body = e.status, json.dumps({"error": e.why}).encode()
                self.send_response(status)
                for k, v in {"Content-Type": "application/json", "Content-Length": str(len(body)), **head}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://localhost:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Line(Two):
    """Host b as the module's own accounts and configuration, asking host a
    over a real connection on this machine's loopback."""

    def setUp(self):
        super().setUp()
        self.other = Other(self.a)
        d = pathlib.Path(self.tmp.name)
        self.saved = (account.CONF, account._conf, account._accounts, account._peer, board._board)
        account.CONF = d / "account.toml"
        account.CONF.write_text('origin = "https://b.example"\n[google]\nclient_id = "c"\nclient_secret = "s"\n')
        account._conf = account._peer = None
        account._accounts = self.b.acc
        board._board = self.b.board
        peer.set_up(SECRET, self.other.url)

    def tearDown(self):
        account.CONF, account._conf, account._accounts, account._peer, board._board = self.saved
        self.other.close()
        super().tearDown()

    def cli(self, *argv, stdin: str = "") -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with self.b.time(), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.object(sys, "stdin", io.StringIO(stdin)):
            code = peer.main(list(argv))
        return code, out.getvalue(), err.getvalue()

class OverTheLine(Line):
    """The asking host's line to the other (peer.wire()), and its command line."""

    def test_a_run_says_a_line_where_there_was_something_to_say_and_nothing_where_not(self):
        self.b.join(ADA).say(["set", "theme", "dark"], mark(REFS[0], 1000))
        self.a.join(BEN)
        code, out, err = self.cli("run")
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, r"^\d{4}-\d\d-\d\dT[\d:]+Z here: 1 accounts made; there: 1 accounts made, 2 things written; in 1 page\n$")
        self.assertEqual(self.a.all(), self.b.all())
        self.assertEqual(self.cli("run"), (0, "", ""))                       # every five minutes, and nothing to say
        head = self.other.heard[-1][1]
        self.assertEqual((head["Authorization"], head["Content-Type"]), ("Bearer " + SECRET, "application/json"))
        code, out, _ = self.cli("state")
        self.assertEqual(code, 0)
        self.assertIn(f"asks {self.other.url}", out)
        self.assertRegex(out, r"the last good exchange: \d+ s ago")
        self.assertIn("to tell: 0 accounts, 0 things, 0 lines of the board, 0 answers, 0 deletions", out)
        # And on the host that answers, by the same command: what it has told is not waiting.
        account._accounts = self.a.acc
        peer.set_up(SECRET, "")
        code, out, _ = self.cli("state")
        self.assertEqual(code, 0)
        self.assertIn("answers", out)
        self.assertIn("to tell: 0 accounts, 0 things, 0 lines of the board, 0 answers, 0 deletions", out)

    def test_a_host_with_no_account_of_its_own_yet_asks_all_the_same(self):
        """One set up anew, its file not yet made: the other host's accounts are its too."""
        self.a.join(ADA).say(["set", "theme", "dark"])
        for x in self.b.acc.path.parent.glob("b.db*"):
            x.unlink()
        code, out, err = self.cli("plan")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("this host would take: 1 accounts made, 1 things written", out)
        self.assertFalse(self.b.acc.path.exists())                           # and the plan made nothing
        code, out, err = self.cli("run")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("here: 1 accounts made, 1 things written", out)
        self.assertEqual(self.a.all(), self.b.all())

    def test_one_run_at_a_time(self):
        self.b.join(ADA)
        with open(self.b.acc.path.with_name("peer.lock"), "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            code, out, _ = self.cli("run")
        self.assertEqual(code, 0)
        self.assertIn("another run is at work", out)
        self.assertEqual(self.other.heard, [])

    def test_what_a_run_would_change_is_said_and_neither_host_changed(self):
        """Defect 13, whole: the plan is made on a copy here, and asked for dry there."""
        ada, ben = self.b.join(ADA), self.a.join(BEN)
        ada.say(["set", "theme", "dark"], mark(REFS[0], 1000))
        ben.say(["set", "whole", True])
        self.cli("run")
        ada.say(mark(REFS[1], 2000))
        ben.say(["set", "whole", False])

        def whole(h: Host):
            return (h.all(), h.q("SELECT key, value FROM meta ORDER BY key"), h.q("SELECT g FROM item ORDER BY 1"),
                    h.q("SELECT g, link FROM user ORDER BY 1"))

        was = (whole(self.a), whole(self.b))
        code, out, err = self.cli("plan")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("this host tells: 1 accounts with 1 things; the other host would take: 1 things written", out)
        self.assertIn("the other host tells: 1 accounts with 1 things; this host would take: 1 things written", out)
        self.assertEqual((whole(self.a), whole(self.b)), was)
        self.assertEqual([p.name for p in self.b.acc.path.parent.glob("peer-plan*")], [])   # and the copy is gone
        # Before the two have ever exchanged: that everything would be told.
        self.cli("restored")
        code, out, _ = self.cli("plan")
        self.assertIn("everything is told, both ways", out)

    def test_the_other_host_not_reached_is_no_failure_until_it_has_been_an_hour(self):
        self.b.join(ADA)
        self.cli("run")
        self.other.say = (502, {}, b"Bad Gateway")
        self.b.join(BEN)
        code, out, err = self.cli("run")
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, r"not this time: http://localhost:\d+ not reached: it answers 502; the last good exchange \d+ s ago")
        self.b.skew = 2 * 3600 * 1000
        code, out, err = self.cli("run")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("FAILED", err)
        self.assertEqual(self.cli("state")[0], 1)                            # which a deploy asks, and warns of
        # Nothing was lost by it: the next run begins where that one did.
        self.other.say = None
        self.a.skew = self.b.skew
        self.assertEqual(self.cli("run")[0], 0)
        self.assertEqual(self.a.all(), self.b.all())

    def test_an_answer_that_sends_the_request_elsewhere_is_not_followed(self):
        """Defect 11.  urllib would follow it, the secret with it."""
        elsewhere = Other(self.a)
        try:
            for status in (301, 302, 303, 307, 308):
                self.other.say = (status, {"Location": elsewhere.url + "/account/peer"}, b"")
                self.b.join(ADA)
                with self.assertRaises(peer.Unreachable):
                    self.b.peer.run(peer.wire(self.other.url, SECRET))
            self.assertEqual(elsewhere.heard, [])
        finally:
            elsewhere.close()

    def test_what_is_no_answer_of_the_other_hosts(self):
        send = peer.wire(self.other.url, SECRET)
        self.b.join(ADA)
        for say, error in (((404, {}, b"{}"), peer.Unreachable), ((429, {}, b""), peer.Unreachable),
                           ((200, {}, b"<html>"), account.Refused), ((200, {}, b"[]"), account.Refused),
                           ((200, {}, json.dumps({"v": peer.V, "db": "0" * 16, "g": 0, "more": False, "gone": [],
                                                  "blocks": [{"p": "google"}]}).encode()), account.Refused),
                           ((409, {}, b'{"error": "version"}'), account.Refused)):
            self.other.say = say
            with self.assertRaises(error, msg=say):
                self.b.peer.run(send)
        self.other.say = None
        with self.assertRaises(peer.Unreachable):
            self.b.peer.run(peer.wire("http://localhost:9", SECRET, timeout=2))        # no one there
        with self.assertRaises(peer.Unreachable):
            self.b.peer.run(peer.wire(self.other.url, "not-the-secret-0123456789abcdefghij"))
        for url in ("http://example.org", "https://example.org/path", "file:///etc/passwd", "http://127.0.0.1:8130"):
            with self.assertRaises(ValueError, msg=url):
                peer.wire(url, SECRET)
        # And none of it moved a cursor.
        self.assertIsNone(self.b.meta("peer:db"))

    def test_setting_it_up_and_a_host_that_asks_no_other(self):
        text = account.CONF.read_text()
        self.assertIn(f'[peer]\nsecret = "{SECRET}"\nask = "{self.other.url}"\n', text)
        self.assertEqual(account.CONF.stat().st_mode & 0o777, 0o600)
        self.assertIn("[google]\nclient_id", text)                           # what was there, there still
        # Again, with another secret, and to answer: one [peer], the last.
        code, out, _ = self.cli("setup", stdin="another-secret-of-the-two-hosts-0123456789\n")
        self.assertEqual(code, 0)
        self.assertIn("answering", out)
        text = account.CONF.read_text()
        self.assertEqual((text.count("[peer]"), text.count("ask =")), (1, 0))
        self.assertEqual(account.peer_conf(), {"secret": "another-secret-of-the-two-hosts-0123456789", "ask": "", "gone_day": 20})
        code, _, err = self.cli("run")
        self.assertEqual(code, 2)
        self.assertIn("asks no other", err)
        for bad, args in (("short", ()), ('a"quote' + "x" * 40, ()), (SECRET, ("--ask", "ftp://x"))):
            code, _, err = self.cli("setup", *args, stdin=bad + "\n")
            self.assertEqual(code, 2, bad)
        self.assertEqual(account.peer_conf()["secret"], "another-secret-of-the-two-hosts-0123456789")
        self.assertEqual(self.cli("nonsense")[0], 2)
        # A secret written by hand, and too short to be one: said, and nothing done by it.
        account.CONF.write_text(text.replace("another-secret-of-the-two-hosts-0123456789", "short"))
        with self.assertRaises(ValueError):
            account.peer_conf()
        code, _, err = self.cli("state")
        self.assertEqual(code, 2)
        self.assertIn("32 characters", err)

    def test_after_a_copy_is_put_back_its_keeper_says_so(self):
        d = self.b.join(ADA)
        d.say(["set", "theme", "dark"])
        self.cli("run")
        was = self.b.meta("id")
        code, out, _ = self.cli("restored")
        self.assertEqual(code, 0)
        self.assertNotEqual(self.b.meta("id"), was)
        self.assertEqual(self.b.q("SELECT COUNT(*) FROM meta WHERE key LIKE 'peer:%'"), [(0,)])
        self.assertTrue(d.say().get("restart"))                              # its browsers start over
        self.cli("run")
        self.assertTrue(self.a.meta("peer:token"))                           # everything was told again
        self.assertEqual(self.a.all(), self.b.all())


class Asked(Line):
    """The exchange asked for by the site itself, between its timer's turns
    (peer.turn(), app.py; Tigran, 2026-12-02: "we should definitely have some
    manual way of forcing a sync, and opening the profile menu is as good a
    method as any").  The module's accounts are host b's, which asks; a
    browser is one signed in there, speaking to the site's own application."""

    def setUp(self):
        super().setUp()
        peer._quiet = 0.0
        self.apart = mock.patch.object(peer, "APART", 0)                     # no waiting between two turns that tell, but in its own test
        self.apart.start()

    def tearDown(self):
        self.apart.stop()
        peer._quiet = 0.0
        super().tearDown()

    def post(self, d: Device, path: str, body: dict) -> tuple[int, dict, object]:
        with self.b.time():
            return call("POST", path, json.dumps(body).encode(), {
                "Content-Type": "application/json", "Origin": "https://b.example", "Cookie": "__Host-ub_sid=" + d.token})

    def both(self) -> tuple[Device, Device]:
        at_b = self.b.join(ADA)
        at_b.say(["set", "theme", "system"])
        self.run_()
        at_a = self.a.join(ADA)
        at_a.say()
        del self.other.heard[:]
        _real.t += 60                              # a minute since the two last exchanged
        return at_a, at_b

    def test_turns_that_only_tell_are_kept_apart(self):
        """No more of them than nginx on the other host lets through."""
        at_a, at_b = self.both()
        slept = []
        with self.b.time(), mock.patch.object(peer, "APART", 2000), mock.patch.object(peer.time, "sleep", slept.append):
            at_b.say(["set", "theme", "dark"])
            self.assertTrue(peer.turn(told=True))                            # a minute after the last: at once
            self.assertEqual(slept, [])
            at_b.say(["set", "theme", "light"])
            self.assertTrue(peer.turn(told=True))
        self.assertEqual(len(slept), 1)
        self.assertTrue(1.5 < slept[0] <= 2.0, slept)
        self.assertEqual(self.a.kept()[("set", "theme")], "light")

    def test_a_browser_asking_what_is_new_is_answered_with_what_the_other_host_has(self):
        """The account's menu opened: an exchange that brings nothing."""
        at_a, at_b = self.both()
        at_a.say(mark(REFS[0], 1000), ["set", "theme", "dark"])              # at the other address, a moment ago
        st, _, got = self.post(at_b, "/account/sync", {"first": False, "db": at_b.db, "n": at_b.n, "ch": [], "v": 6})
        self.assertEqual(st, 200)
        self.assertCountEqual(got["ch"], [mark(REFS[0], 1000), ["set", "theme", "dark"]])
        self.assertEqual(len(self.other.heard), 1)                           # asked once, before it answered
        # Asked again at once, it does not ask the other host again: what it has is fresh.
        st, _, got = self.post(at_b, "/account/sync", {"first": False, "db": got["db"], "n": got["n"], "ch": [], "v": 6})
        self.assertEqual((st, got["ch"], len(self.other.heard)), (200, [], 1))

    def test_what_a_reader_writes_here_is_told_to_the_other_host_at_once(self):
        at_a, at_b = self.both()
        st, _, got = self.post(at_b, "/account/sync", {"first": False, "db": at_b.db, "n": at_b.n, "v": 6,
                                                       "ch": [mark(REFS[1], 2000), ["set", "whole", True]]})
        self.assertEqual(st, 200)
        k = self.a.kept()
        self.assertEqual((k[("mark", REFS[1])], k[("set", "whole")]), (mark(REFS[1], 2000)[2], True))
        self.assertEqual(at_a.say()["ch"], [mark(REFS[1], 2000), ["set", "whole", True]])   # and a browser there, asking
        # An account deleted here is deleted there as the answer goes.
        st, _, _ = self.post(at_b, "/account/delete", {"email": ADA["email"]})
        self.assertEqual((st, self.a.q("SELECT COUNT(*) FROM user")), (200, [(0,)]))

    def test_a_line_put_on_here_is_on_the_other_hosts_board_as_the_answer_goes(self):
        at_a, at_b = self.both()
        st, _, got = self.post(at_b, "/quiz/board/join", {"a": P32[:3]})
        self.assertEqual((st, got["on"], got["place"], got["of"], got["name"]), (200, True, 1, 1, ADA["name"]))
        self.assertEqual(self.a.lines()[0]["right"], 3)
        st, _, got = self.post(at_b, "/quiz/board/answers", {"a": P32[3:]})
        self.assertEqual((st, self.a.lines()[0]["right"]), (200, 6))
        st, _, got = self.post(at_b, "/quiz/board/leave", {})
        self.assertEqual((st, got["on"], self.a.lines(), self.a.answers()), (200, False, [], {}))

    def test_a_readers_own_line_is_asked_of_the_other_host_first_and_never_for_one_signed_out(self):
        at_a, at_b = self.both()
        self.a.put_on(ADA, *P32[:2])              # at the other address, a moment ago
        with self.b.time():
            st, _, got = call("GET", "/quiz/board/me", headers={"Cookie": "__Host-ub_sid=" + at_b.token})
        self.assertEqual((st, got["on"], got["place"], len(self.other.heard)), (200, True, 1, 1))
        del self.other.heard[:]
        _real.t += 60
        with self.b.time():
            st, _, got = call("GET", "/quiz/board/me")
        self.assertEqual((st, got, self.other.heard), (401, {"error": "signed out"}, []))

    def test_the_other_host_unreached_is_nothing_to_the_reader_and_is_left_alone_a_minute(self):
        at_a, at_b = self.both()
        self.other.say = (502, {}, b"Bad Gateway")
        with self.assertLogs("ubsite.peer", "WARNING"):
            st, _, got = self.post(at_b, "/account/sync", {"first": False, "db": at_b.db, "n": at_b.n, "ch": [], "v": 6})
        self.assertEqual((st, got["ch"], len(self.other.heard)), (200, [], 1))
        st, _, got = self.post(at_b, "/account/sync", {"first": False, "db": at_b.db, "n": at_b.n, "v": 6,
                                                       "ch": [["set", "theme", "dark"]]})
        self.assertEqual((st, self.b.kept()[("set", "theme")], len(self.other.heard)), (200, "dark", 1))
        # The timer's turn makes up for it.
        self.other.say = None
        self.assertEqual(self.cli("run")[0], 0)
        self.assertEqual(self.a.kept()[("set", "theme")], "dark")

    def test_one_turn_at_a_time_and_none_where_there_is_nothing_to_tell(self):
        at_a, at_b = self.both()
        with self.b.time():
            self.assertFalse(peer.turn(told=True))                           # nothing waits
            self.assertEqual(self.other.heard, [])
            at_b.say(["set", "theme", "dark"])
            with open(self.b.acc.path.with_name("peer.lock"), "a") as held:
                fcntl.flock(held, fcntl.LOCK_EX)
                self.assertFalse(peer.turn(wait=0.2, told=True))             # another turn is at work
            self.assertEqual(self.other.heard, [])
            self.assertTrue(peer.turn(told=True))
            self.assertFalse(peer.turn(fresh=3000))                          # and one ended a moment ago
        self.assertEqual((len(self.other.heard), self.a.kept()[("set", "theme")]), (1, "dark"))

    def test_signing_in_here_an_account_made_at_the_other_address_a_moment_ago_is_known(self):
        """No second account, and no terms to tick again."""
        from tests.test_account import id_token
        self.a.join(ADA).say(["set", "theme", "dark"])
        saved = (account.fetch_token, account.fetch_photo)
        account.fetch_photo = lambda conf, url: None
        try:
            with self.b.time():
                st, h, _ = call("GET", "/account/login")
                q = dict(x.split("=", 1) for x in h["location"].split("?", 1)[1].split("&"))
                cookie = h["set-cookie"].split(";")[0]
                account.fetch_token = lambda conf, code, verifier: {"id_token": id_token({
                    "iss": "https://accounts.google.com", "aud": "c", "exp": time.time() + 3600, "nonce": q["nonce"],
                    "email_verified": True, **ADA})}
                st, h, _ = call("GET", "/account/callback", headers={"Cookie": cookie}, query=f"code=x&state={q['state']}")
        finally:
            account.fetch_token, account.fetch_photo = saved
        self.assertEqual(st, 303)
        self.assertTrue(h["location"].startswith("/account/done"), h["location"])   # signed in, not asked to make one
        self.assertEqual(self.b.kept(), {("set", "theme"): "dark"})
        self.assertEqual(self.b.q("SELECT made FROM user"), self.a.q("SELECT made FROM user"))


def call(method: str, path: str, body: bytes = b"", headers: dict | None = None, query: str = "") -> tuple[int, dict, object]:
    """The site's own application asked, as nginx would hand it a request."""
    from ubsite.app import app
    head = {"host": "ubsite.example", "content-length": str(len(body)), **{k.lower(): v for k, v in (headers or {}).items()}}
    head = [(k.encode(), v.encode()) for k, v in head.items()]
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "https",
             "path": path, "raw_path": path.encode(), "query_string": query.encode(), "root_path": "", "headers": head,
             "client": ("127.0.0.1", 1), "server": ("ubsite.example", 443)}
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
        got = json.loads(out["body"])
    except ValueError:
        got = out["body"].decode()
    return out["status"], out["headers"], got


class TheAddress(Two):
    """POST /account/peer, the answering host's one address for it (app.py):
    the module's accounts and configuration are host a's here."""

    def setUp(self):
        super().setUp()
        d = pathlib.Path(self.tmp.name)
        self.saved = (account.CONF, account._conf, account._accounts, account._peer)
        account.CONF = d / "account.toml"
        account.CONF.write_text('origin = "https://ubsite.example"\n[google]\nclient_id = "c"\nclient_secret = "s"\n')
        account._conf = account._peer = None
        account._accounts = self.a.acc
        peer.set_up(SECRET, "")

    def tearDown(self):
        account.CONF, account._conf, account._accounts, account._peer = self.saved
        super().tearDown()

    def post(self, req, secret: str | None = SECRET, **head) -> tuple[int, dict, object]:
        body = req if isinstance(req, bytes) else json.dumps(req).encode()
        if secret is not None:
            head = {"Authorization": "Bearer " + secret, **head}
        with self.a.time():
            return call("POST", "/account/peer", body, {"Content-Type": "application/json", **head})

    def ask(self) -> dict:
        with self.b.time():
            return json.loads(json.dumps(self.b.peer.ask()))

    def test_answered_to_the_secret_and_kept_by_no_one(self):
        self.b.join(ADA).say(["set", "theme", "dark"])
        req = self.ask()
        st, h, got = self.post(req)
        self.assertEqual((st, got["took"]["made"], got["v"]), (200, 1, peer.V))
        self.assertEqual((h["cache-control"], h["x-robots-tag"]), ("no-store", "noindex"))
        with self.b.time():
            self.b.peer.heard(req, got)
        self.in_step()
        self.assertEqual(self.a.kept(), {("set", "theme"): "dark"})

    def test_to_anything_else_it_is_an_address_that_is_not_there(self):
        self.b.join(ADA)
        req = self.ask()
        for why, kw in (("no secret", {"secret": None}), ("another", {"secret": SECRET[:-1] + "x"}),
                        ("its beginning", {"secret": SECRET[:20]}), ("empty", {"secret": ""}),
                        ("another scheme", {"secret": None, "Authorization": "Basic " + SECRET}),
                        ("a cookie", {"secret": None, "Cookie": "__Host-ub_sid=" + SECRET})):
            st, _, got = self.post(req, **kw)
            self.assertEqual((st, self.a.q("SELECT COUNT(*) FROM user")), (404, [(0,)]), why)
        self.assertEqual(call("GET", "/account/peer", headers={"Authorization": "Bearer " + SECRET})[0], 405)
        # A host that asks answers no one; nor one with no [peer]; nor one with no accounts.
        peer.set_up(SECRET, "https://ubsite.example")
        self.assertEqual(self.post(req)[0], 404)
        account.CONF.write_text('origin = "https://ubsite.example"\n[google]\nclient_id = "c"\nclient_secret = "s"\n')
        self.assertEqual(self.post(req)[0], 404)
        account.CONF.unlink()
        self.assertEqual(self.post(req)[0], 404)
        self.assertEqual(self.a.q("SELECT COUNT(*) FROM user"), [(0,)])

    def test_what_it_will_not_take_it_says(self):
        self.b.join(ADA)
        req = self.ask()
        for body, status, why in ((b"{not json", 400, "json"), (b"[]", 400, "json"), ({**req, "v": 99}, 409, "version"),
                                  ({**req, "seen": -1}, 400, "request"),
                                  ({**req, "blocks": [{**req["blocks"][0], "made": "2999-01-01T00:00:00Z"}]}, 422, "ahead")):
            st, _, got = self.post(body)
            self.assertEqual((st, got), (status, {"error": why}), body if isinstance(body, bytes) else why)
        st, _, got = self.post(b"x" * 10, **{"Content-Length": str(peer.BODY_MAX + 1)})
        self.assertEqual(st, 413)
        self.assertEqual(self.a.q("SELECT COUNT(*) FROM user"), [(0,)])

    def test_the_host_that_answers_asks_no_one(self):
        """It cannot: the host at home asks, and the main site holds nothing that opens the house."""
        self.assertFalse(peer.turn())
        self.assertFalse(peer.turn(told=True))
        d = self.a.join(ADA)
        with self.a.time():
            st, _, got = call("POST", "/account/sync", json.dumps({"first": True, "n": 0, "ch": [["set", "theme", "dark"]], "v": 6}).encode(),
                              {"Content-Type": "application/json", "Origin": "https://ubsite.example", "Cookie": "__Host-ub_sid=" + d.token})
        self.assertEqual((st, self.a.kept()), (200, {("set", "theme"): "dark"}))

    def test_the_address_is_the_servers_alone(self):
        """Under /account: never in the offline copy, never counted as a
        visit, and nginx lets through to it what the exchange may send."""
        from ubsite import visits
        self.assertIn("/account", visits.SKIP)
        for name in ("ubsite.nginx", "ubsite-sigmaai.nginx"):
            text = (ROOT / "deploy" / name).read_text()
            block = text[text.index("location = /account/peer {"):]
            block = block[:block.index("}")]
            self.assertIn(f"client_max_body_size {peer.BODY_MAX >> 20}m;", block, name)
            self.assertIn("limit_req zone=ubsite_peer", block, name)


if __name__ == "__main__":
    unittest.main()
