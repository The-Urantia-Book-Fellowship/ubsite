"""The quiz's board: readers who chose to show their results, ranked.

A line is an account's (Tigran, 2026-12-02), under the name and the picture
Google gives it: no name is typed, and a reader who would not show theirs stays
off the board ("the freedom to NOT enter the results at all should be
sufficient").  So the board is for readers signed in, one line to a reader at
both of the site's addresses and on every device, and it lives with the
accounts, in var/state/user.db (account.py): deleted with its account in one
transaction, exchanged between the two hosts as the account is (peer.py), and
in the nightly copy.  From 2026-10-28 until then a line was a browser's, by a
random token, under any name its reader typed, with no login, in a quiz.db of
its own, each site keeping its own since 2026-11-18.

After a quiz a reader signed in may put their results on it; their browser then
sends the first answer it gave each question (static/quiz.js, `first` in
ub_quiz), and after each later quiz those it has not sent.  The server marks
them itself, against the right answers in ub.db (build/quiz.py): a score cannot
be typed in, though a program that sends the right answers can still be
written, which is accepted.  The board ranks by the questions a reader had
right the first time they met them, which retaking a quiz cannot raise; a tie
goes to whoever reached the count first.  Beside it, how many questions were
answered, and on how many papers every question was.

A reader takes their own line off again (leave()): the answers kept for it are
deleted, and that it was taken off, and when, is kept with the account, so that
the other host deletes them too.  A line that should not be there is hidden
from the host's command line (`python -m ubsite.board`), at both addresses,
and its reader is not told.

How two hosts' versions of a line meet (meet(), first(); peer.py takes them).
Each part is a largest-of, so the end is the same in any order and any number
of times:

  since    when the line was last taken off: the larger.
  e, at    its putting on, under the `since` of the time: the larger e, and of
           one e the earlier at.  The line is on the board where e = since.
  hid      hidden by hand, with its stamp: the larger stamp.
  answer   (e, mask, at) to a question under a layout: the larger e, and of
           one e the earlier (at, mask), which is the first answer a reader
           gave, at whichever address.  One with e less than `since` is gone.

Taking a line off sets `since` past its old value, and with that its putting on
and every answer given under the old one are dead on every host that hears of
it, one still on its way from the other address too.  No answer's time is ever
compared with a leaving's, so the two hosts' clocks do not enter into it.

Every writer here finds its account inside its own transaction, so that no
line is written for an account deleted a moment before; and writes the line's
row whole (put()), never by an UPDATE, which would leave the row's `g` as it
was and the change untold to the other host.

One board for every worker.  The site runs as two, and the timer that asks the
other host is a process besides; each reads the ranked lines for itself and
keeps them ten seconds.  So whatever changes the board touches a file beside
the accounts, board.v (changed()), and each worker reads again when that
file's time is not the one it read under: a line taken off is off the board at
once, whichever worker is asked.  And a reader's own row is known by a key of
its own (line_key()), never by its place.
"""

from __future__ import annotations

import hashlib
import sys
import threading
import time

from ubsite import account
from ubsite.account import Refused

MAX_BODY = 16 * 1024                 # a request, which is nginx's limit for the two addresses too (deploy/ubsite.nginx)
MAX_ANSWERS = 2000                   # to a request: quiz.js sends them in parts
CACHE_S = 10
NONE = (0, None, None, 0, 0)         # a line never put on: since, e, at, hid, hid_w


def answers_of(raw) -> list[tuple[int, int, int]]:
    if not isinstance(raw, list) or len(raw) > MAX_ANSWERS:
        raise Refused(400, "answers")
    out = []
    for a in raw:
        if (not isinstance(a, list) or len(a) != 3 or not all(type(x) is int for x in a)
                or not (0 < a[0] < 100000 and 0 < a[1] < 1000 and 0 < a[2] < 512)):
            raise Refused(400, "answers")
        out.append(tuple(a))
    return out


# ---- a line, and how two versions of one meet ----------------------------------------
def line_of(con, user: int) -> tuple:
    """An account's line as it stands here: (since, e, at, hid, hid_w)."""
    return con.execute("SELECT since, e, at, hid, hid_w FROM board WHERE user_id = ?", (user,)).fetchone() or NONE


def put(con, user: int, line: tuple, g: int | None = None) -> None:
    """The line's row, written whole: `g` NULL, for the other host to be told
    of, unless the caller knows it stands as the other host has it."""
    con.execute("INSERT OR REPLACE INTO board (user_id, since, e, at, hid, hid_w, g) VALUES (?,?,?,?,?,?,?)",
                (user, *line, g))


def on(line: tuple) -> bool:
    """Whether the line is on the board: put on since it was last taken off."""
    return line[1] is not None and line[1] == line[0]


def meet(a: tuple, b: tuple) -> tuple:
    """Two versions of a line met (the module's own account of it, above)."""
    e, at = max((a[1], a[2]), (b[1], b[2]), key=lambda j: (-1, 0) if j[0] is None else (j[0], -j[1]))
    hid_w, hid = max((a[4], a[3]), (b[4], b[3]))
    return max(a[0], b[0]), e, at, hid, hid_w


def first(a: tuple, b: tuple) -> tuple:
    """Of two answers to one question under one layout, (e, mask, at), the one
    that stands: the later putting on's, and of one putting on the earlier."""
    return max(a, b, key=lambda x: (x[0], -x[2], -x[1]))


def line_key(provider: str, subject: str) -> str:
    """What a line is known by, to the page that draws the board: it names no
    account, and is the same at both addresses.  A reader's own row is marked
    by it, and not by its place, which another worker may have read a moment
    before or after."""
    return hashlib.sha256(f"line\n{account.fingerprint(provider, subject)}".encode("ascii")).hexdigest()[:20]


def changed(accounts: account.Accounts) -> None:
    """The board has changed: every worker of the site reads it again at its
    next asking, and not from what it read up to ten seconds ago.  Said by a
    file beside the accounts, whose time is all it holds: by every writer
    here, by the exchange with the site's other host when it has taken
    anything (peer.py), which may be another process, the timer's, and when an
    account is deleted (app.py)."""
    try:
        accounts.path.with_name("board.v").touch()
    except OSError:
        pass                                     # no accounts here yet: nothing was read


def pic_key(provider: str, subject: str, w: int) -> str:
    """What a line's picture is asked for by: it names no account, is the
    same at both addresses, and is another once the picture has changed, so
    that a browser may keep the picture for good."""
    return hashlib.sha256(f"{account.fingerprint(provider, subject)}\n{w}".encode("ascii")).hexdigest()[:20]


class Board:
    def __init__(self, accounts: account.Accounts | None = None):
        self.accounts = accounts or account.accounts()
        self._cache: tuple | None = None         # (when, the lines, their accounts, their pictures' keys, the board's stamp)
        self._lock = threading.Lock()
        self._missed = 0.0

    def _con(self, write: bool):
        """The accounts' file, with ub.db beside it to read; None if nothing
        was ever written there and this is only a read."""
        con = self.accounts._con(write)
        if con is not None:
            con.execute("ATTACH DATABASE ? AS ub", (f"file:{self.accounts.ub}?mode=ro",))
        return con

    @staticmethod
    def _user(con, user: int) -> str:
        """The account's name; Refused where there is no such account, one
        deleted since its session was read among them."""
        row = con.execute("SELECT name FROM user WHERE id = ?", (user,)).fetchone()
        if row is None:
            raise Refused(401, "signed out")
        return row[0]

    def _write(self, user: int, act):
        """One of the board's writes, in a transaction of its own that begins
        by finding the account: act(con, the line) does it."""
        con = self._con(False)
        if con is None:
            raise Refused(401, "signed out")
        try:
            con.execute("BEGIN IMMEDIATE")
            self._user(con, user)
            out = act(con, line_of(con, user))
            con.execute("COMMIT")
        except BaseException:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        finally:
            con.close()
        changed(self.accounts)
        return out

    def _stamp(self) -> int:
        """When the board last changed, by the file every writer touches (changed())."""
        try:
            return self.accounts.path.with_name("board.v").stat().st_mtime_ns
        except OSError:
            return 0

    def _add(self, con, user: int, e: int, answers) -> None:
        """The first answer a reader gives a question stands, here as in the
        browser: of a question the quiz has, under a layout it has or has had."""
        layouts = dict(con.execute("SELECT id, v FROM ub.quiz_question"))
        t = account.now_ms()
        con.executemany(
            "INSERT INTO answer (user_id, question, v, e, mask, at) VALUES (?,?,?,?,?,?)"
            " ON CONFLICT (user_id, question, v) DO UPDATE SET e = excluded.e, mask = excluded.mask, at = excluded.at,"
            " g = NULL WHERE answer.e < excluded.e",
            [(user, q, v, e, m, t) for q, v, m in answers if v <= layouts.get(q, 0)])

    def join(self, user: int, answers: list) -> dict:
        """The account's line put on the board, where it is not, with these
        answers; where it is on already, the answers added."""
        got = answers_of(answers)

        def act(con, line):
            if not on(line):
                line = (line[0], line[0], account.now_ms(), line[3], line[4])
                put(con, user, line)
            self._add(con, user, line[0], got)
        self._write(user, act)
        return self.me(user)

    def add(self, user: int, answers: list) -> dict:
        """The answers an account on the board has not sent before."""
        got = answers_of(answers)

        def act(con, line):
            if not on(line):
                raise Refused(404, "unknown")
            self._add(con, user, line[0], got)
        self._write(user, act)
        return self.me(user)

    def leave(self, user: int) -> dict:
        """The account's line taken off the board, and the answers kept for it
        deleted, from the journal too, as an account's rows are."""
        def act(con, line):
            if not on(line):
                raise Refused(404, "unknown")
            put(con, user, (max(account.now_ms(), line[0] + 1),) + line[1:])
            con.execute("DELETE FROM answer WHERE user_id = ?", (user,))
        self._write(user, act)
        con = self._con(False)
        try:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            con.close()
        return self.me(user)

    def hide(self, user: int, hidden: bool = True) -> bool:
        """A line hidden, or shown again, by hand: at both addresses, once the
        hosts have exchanged.  False where there is no such account."""
        def act(con, line):
            put(con, user, line[:3] + (int(hidden), max(account.now_ms(), line[4] + 1)))
        try:
            self._write(user, act)
        except Refused:
            return False
        return True

    def _read(self) -> tuple[dict, list, dict]:
        """The board, ranked: (what anyone is told, {lines: [{name, pic,
        right, answered, papers}]}; the accounts, in the lines' order; the
        account of each picture's key)."""
        stamp = self._stamp()
        with self._lock:
            if self._cache and self._cache[4] == stamp and time.monotonic() - self._cache[0] < CACHE_S:
                return self._cache[1:4]
        con = self._con(False)
        out, ids, pics = {"lines": []}, [], {}
        if con is not None:
            try:
                kinds = ",".join("?" * len(account.PHOTO_TYPES))
                rows = con.execute(
                    "SELECT u.id, u.name, u.provider, u.subject, COALESCE(u.w, 0),"
                    f" u.photo IS NOT NULL AND u.photo_type IN ({kinds}), b.at,"
                    " SUM(q.id IS NOT NULL), SUM(q.id IS NOT NULL AND a.mask = q.mask),"
                    " MAX(CASE WHEN a.mask = q.mask THEN a.at END)"
                    " FROM board b JOIN user u ON u.id = b.user_id"
                    " LEFT JOIN answer a ON a.user_id = b.user_id AND a.e = b.since"
                    " LEFT JOIN ub.quiz_question q ON q.id = a.question AND q.v = a.v AND q.state <> 'drop'"
                    " WHERE b.e = b.since AND NOT b.hid GROUP BY u.id", account.PHOTO_TYPES).fetchall()
                whole = dict(con.execute("SELECT paper_n, n FROM ub.quiz_paper"))
                done: dict[int, int] = {}
                for user, paper, n in con.execute(
                        "SELECT a.user_id, q.paper_n, COUNT(*) FROM answer a"
                        " JOIN board b ON b.user_id = a.user_id AND b.e = b.since AND a.e = b.since"
                        " JOIN ub.quiz_question q ON q.id = a.question AND q.v = a.v AND q.state <> 'drop'"
                        " GROUP BY a.user_id, q.paper_n"):
                    if whole.get(paper) == n:
                        done[user] = done.get(user, 0) + 1
            finally:
                con.close()
            # By the questions right the first time; a tie to whoever reached
            # the count first, then to whoever was put on first; and what is
            # left by the account itself, so that both hosts order alike.
            rows.sort(key=lambda r: (-(r[8] or 0), r[9] if r[9] is not None else float("inf"), r[6] or 0,
                                     account.fingerprint(r[2], r[3])))
            for r in rows:
                key = pic_key(r[2], r[3], r[4]) if r[5] else ""
                if key:
                    pics[key] = r[0]
                ids.append(r[0])
                out["lines"].append({"key": line_key(r[2], r[3]), "name": r[1], "pic": key, "right": r[8] or 0,
                                     "answered": r[7] or 0, "papers": done.get(r[0], 0)})
        with self._lock:
            self._cache = (time.monotonic(), out, ids, pics, stamp)
        return out, ids, pics

    def lines(self) -> dict:
        return self._read()[0]

    def me(self, user: int) -> dict:
        """The account's own line: {on, key, name, place, of, e}.  `key` is
        what its row on the board is known by; `e` the putting on its answers
        are kept under, which a browser compares with the one it last sent
        under.  A line hidden by hand is on, with no place."""
        con = self._con(False)
        if con is None:
            raise Refused(401, "signed out")
        try:
            name, line = self._user(con, user), line_of(con, user)
            who = con.execute("SELECT provider, subject FROM user WHERE id = ?", (user,)).fetchone()
        finally:
            con.close()
        _, ids, _ = self._read()
        return {"on": on(line), "key": line_key(*who), "name": name,
                "place": ids.index(user) + 1 if on(line) and user in ids else None, "of": len(ids), "e": line[0]}

    def photo(self, key: str) -> tuple[bytes, str] | None:
        """The picture of a line on the board, by its key: (its bytes, its
        type); None for a key of no line that is on the board and not hidden.
        The picture of an account that is not on the board is never given."""
        pics = self._read()[2]
        if key not in pics and time.monotonic() - self._missed >= 1:
            # A line put on since the board was last read: read again, and no
            # more than once a second, whatever is asked for.
            self._missed = time.monotonic()
            with self._lock:
                self._cache = None
            pics = self._read()[2]
        user = pics.get(key)
        con = self._con(False) if user is not None else None
        if con is None:
            return None
        try:
            row = con.execute("SELECT photo, photo_type, provider, subject, COALESCE(w, 0) FROM user WHERE id = ?",
                              (user,)).fetchone()
        finally:
            con.close()
        if row is None or not row[0] or row[1] not in account.PHOTO_TYPES or pic_key(row[2], row[3], row[4]) != key:
            return None
        return bytes(row[0]), row[1]


_board: Board | None = None


def board() -> Board:
    global _board
    if _board is None:
        _board = Board()
    return _board


def main(argv: list[str]) -> int:
    """python -m ubsite.board list | hide ID | show ID"""
    b = Board()
    if argv == ["list"]:
        con = b._con(False)
        if con is None:
            print(f"no accounts here: {b.accounts.path} has never been written")
            return 0
        try:
            rows = con.execute(
                "SELECT u.id, u.name, u.email, b.since, b.e, b.at, b.hid,"
                " (SELECT COUNT(*) FROM answer a WHERE a.user_id = u.id AND a.e = b.since)"
                " FROM board b JOIN user u ON u.id = b.user_id ORDER BY u.id").fetchall()
        finally:
            con.close()
        for user, name, email, since, e, at, hid, n in rows:
            where = account.stamp_of(at) if e is not None and e == since else "taken off" if e is not None else "never put on"
            print(f"{user:5}  {where:20}  {n:4} answers  {'HIDDEN  ' if hid else ''}{name} <{email}>")
        if not rows:
            print("no one has been on the board here")
        return 0
    if len(argv) == 2 and argv[0] in ("hide", "show") and argv[1].isdigit():
        ok = b.hide(int(argv[1]), argv[0] == "hide")
        print("done" if ok else f"no account {argv[1]} here: `list` says which there are")
        return 0 if ok else 1
    print(main.__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
