"""One account at both of the site's addresses: the exchange between the two
hosts (Tigran, 2026-11-30: ubsite's accounts "both ways", over HTTPS with a
secret, the host at home asking; and 2026-12-01: every account on both, every
five minutes, and of two changes to one thing the later stands.  DECISIONS.md,
Accounts; the plan is .claude/plans/let-s-resume-the-work-zany-aurora.md).

Each host keeps its own var/state/user.db (account.py), and a browser goes on
exchanging with the host it is read at and no other: no page asks the other
site for anything, and each site works alone while the other cannot be
reached.  This module keeps the two files in step.

What crosses: an account (Google's id for it, the address, the name, the
picture, when it was made, the terms agreed to, whether it has had an
exchange), everything it keeps (`item`: the settings, the place, the
bookmarks, a removal too), its line on the quiz's board with the answers kept
for it (`board`, `answer`; Tigran, 2026-12-01: "The board too, later", and
2026-12-02, a line the account's), and that an account was deleted (`gone`).
What does not: a session, which is a host's cookie; an account's id and its running
number, which a browser knows its own host by; when it was last used; what a
host's command line has given some accounts (`allow`).

How two versions of one thing are told apart.  Every row that crosses has a
stamp, `w`, which the server that writes it gives it: the time the thing was
made, or arrived, and never less than one more than the stamp of the row it
replaces (account.py sync()).  So on one host a later write always has the
larger stamp, whatever a device's clock said; and between the hosts **the
larger (stamp, value) stands**, which for two changes made unseen by each
other is the later.  That rule needs nothing else to be right: a thing said
twice, an answer lost, a page taken out of turn all come to the same end.

What is told, and when, is only economy.  A row's `g` is NULL where the other
host has yet to be told of it, which is what every writer leaves it at; its
number in what this host tells, once number() has given it one; and 0 where
it came from the other host.  The host that asks keeps two cursors, the last
of its own numbers the other has taken (`sent`) and the last of the other's it
has taken itself (`seen`).  One request carries both ways: what changed here
since `sent`, answered with what changed there since `seen`.

An account travels as a block, whole: a head from which the account can be
made where it is not, the address, name and picture where those changed, and
its changed things.  A block is never cut across two pages, so no host ever
holds half of an account it has just been told of.

Deletions go first in every page.  An account here, made no later than a
deletion, is removed, the bytes too; a block for an account made no later
than a deletion known here is dropped and the deletion told again.  So an
account deleted at one address and made again there is, at the other, deleted
and then made, and nothing kept for the first comes back in the second.

Two accounts of one reader meeting for the first time, each made at its own
address before the hosts had exchanged, are settled as a second device's
first sign-in is (account.py sync(), `first`): the elder account's settings
whole, every live bookmark of both, the later place.  Not a setting at a
time: a setting left out means its default, and the two cannot be mixed.

A line on the board has rules of its own, and stamps of its own (board.py:
meet(), first()).  Not "the later stands": of two answers to one question the
EARLIER does, the first a reader gave at whichever address, and a line taken
off takes with it every answer given before, one still on its way too.  Each
of its rules is a largest-of, so a first meeting needs none besides.

A full exchange is "tell everything": both hosts mark every row NULL and the
cursors go back to nothing, under a token the asking host makes, so that it
is begun once however many times its first page is sent.  It is how the two
start, how they recover when the answering host does not know the cursors it
is shown (a database put back from a copy, on either side), and it runs once
a week besides, since it can do no harm and would mend what nothing else saw.
And at the next turn wherever either host is told of an account as one it
has, and has neither it nor its deletion (`amiss`): the two are out of step
by a fault no rule here foresaw, and telling everything mends it.

The other host is not trusted further than a browser is.  What it sends is
held to the rules a browser's changes are (account.changes_of), and a page
with a row that does not come out as it went in, names no paragraph of the
book, or is dated ahead of this host's clock is refused whole: no cursor
moves, and the run fails loudly.  And no more than a few accounts are deleted
at its word in a day.
"""

from __future__ import annotations

import base64
import binascii
import fcntl
import json
import logging
import math
import os
import pathlib
import re
import secrets
import sqlite3
import sys
import time
import urllib.error
import urllib.request

from ubsite import account, board, settings
from ubsite.account import Refused

V = 2                                # the exchange's version: a host that speaks another is refused (2, the board's line in a block)
PAGE = 1 << 20                       # bytes, about: a page is whole blocks, and at least one
AHEAD = 5 * 60 * 1000                # ms: nothing is dated further ahead of this host's clock
GONE_DAY = 20                        # accounts deleted at the other host's word in 24 hours, no more
GONE_KEEP = account.GONE_KEEP        # a deletion is kept this long: longer than any nightly copy of either database lives
FULL_EVERY = 7 * 86400 * 1000        # everything told again, this often
SETS_MAX = 200                       # settings to an account, this build's and any it does not know
MARKS_MAX = 2 * account.MARKS_MAX    # bookmarks: every one of two accounts each at a browser's limit
THINGS_MAX = 20000                   # things to a block, the bookmarks removed among them, which stay as rows: more than
                                     # the book has paragraphs, a bookmark being one's, so no honest block is refused for its size
ANSWERS_MAX = 20000                  # answers to a block: many times what the board's door lets an account have (board.py _add())
ROUNDS = 1000                        # pages to a run
BODY_MAX = 8 << 20                   # bytes: a request, which is nginx's limit for the address too (deploy/ubsite.nginx)
ANSWER_MAX = 16 << 20                # and an answer, as much as the asking host will read
TIMEOUT = 30                         # seconds, to the other host's answer
STALE = 3600 * 1000                  # ms: a run that cannot reach the other host fails once the last good one is this old
QUIET = 60                           # seconds the site itself leaves the other host alone, having failed to reach it (turn())
APART = 2000                         # ms, at least, between two turns that only tell: no more than nginx there lets through

log = logging.getLogger("ubsite.peer")

RE_KEY = re.compile(r"[a-z][a-z0-9_]{0,31}")
RE_DIG = re.compile(r"[0-9a-f]{64}")
RE_TOKEN = re.compile(r"[0-9a-f]{8,64}")
RE_STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
RE_DAY = re.compile(r"\d{4}-\d\d-\d\d")
# A picture is what it says it is by its first bytes.
MAGIC = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG\r\n\x1a\n",),
         "image/gif": (b"GIF87a", b"GIF89a"), "image/webp": (b"RIFF",)}
TABLES = ("gone", "user", "item", "board", "answer")
KEPT = ("item", "board", "answer")   # what an account keeps, a row to each thing, by user_id


def _int(v, most: int, why: str, status: int = 422) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= most:
        raise Refused(status, why)
    return v


def _word(v, most: int, why: str, least: int = 1) -> str:
    if not isinstance(v, str) or not least <= len(v) <= most or account.RE_CTRL.search(v):
        raise Refused(422, why)
    return v


# ---- what this host tells ---------------------------------------------------------
def number(con) -> int:
    """Every row the other host has yet to be told of, given its place in what
    this host tells: the deletions first, then an account at a time, all of
    an account's rows under one number, so that they travel as one block.  An
    account the other host has never had goes whole.  The last number given."""
    g = int(account.meta(con, "g", "0"))
    # A line or an answer of no account.  None is written by this build
    # (board.py finds the account inside each write's own transaction); the
    # build before this one knows neither table, and were it ever put back, an
    # account deleted under it would leave them.  Counted, so that a test can
    # hold that nothing needed this (trap 86).
    lost = sum(con.execute(f"DELETE FROM {t} WHERE user_id NOT IN (SELECT id FROM user)").rowcount
               for t in ("answer", "board"))
    # And an answer of no line, which no writer makes either: found by
    # _block(), it would stop the exchange for every account.
    lost += con.execute("DELETE FROM answer WHERE user_id NOT IN (SELECT user_id FROM board)").rowcount
    if lost:
        account.meta_put(con, "peer:orphans", int(account.meta(con, "peer:orphans", "0")) + lost)
        log.warning("%d rows of the board that were no account's, deleted", lost)
    again = [dig for (dig,) in con.execute("SELECT dig FROM gone WHERE g IS NULL ORDER BY at, dig")]
    if again:
        # A deletion told, or told again, and its reader has an account here,
        # made since: that account is told after it, whole, whatever was told
        # of it before.  The other host deletes what it has of the first and
        # is then given the second, never the second's news laid over the first.
        for uid, provider, subject in con.execute("SELECT id, provider, subject FROM user").fetchall():
            if account.fingerprint(provider, subject) in again:
                con.execute("UPDATE user SET g = NULL WHERE id = ?", (uid,))
                for t in KEPT:
                    con.execute(f"UPDATE {t} SET g = NULL WHERE user_id = ?", (uid,))
    for dig in again:
        g += 1
        con.execute("UPDATE gone SET g = ? WHERE dig = ?", (g, dig))
    for (uid,) in con.execute("SELECT id FROM user WHERE g IS NULL"
                              + "".join(f" UNION SELECT user_id FROM {t} WHERE g IS NULL" for t in KEPT)
                              + " ORDER BY 1").fetchall():
        row = con.execute("SELECT link FROM user WHERE id = ?", (uid,)).fetchone()
        if row is None:
            raise Refused(500, f"a row of no account: {uid}")
        g += 1
        which = " AND g IS NULL" if row[0] else ""
        con.execute(f"UPDATE user SET g = ? WHERE id = ?{which}", (g, uid))
        for t in KEPT:
            con.execute(f"UPDATE {t} SET g = ? WHERE user_id = ?{which}", (g, uid))
    account.meta_put(con, "g", g)
    return g


def _block(con, g: int) -> dict | None:
    row = con.execute("SELECT id FROM user WHERE g = ?", (g,)).fetchone()
    for t in KEPT:
        # An account with only its line, or an answer, to tell is found by it.
        row = row or con.execute(f"SELECT user_id FROM {t} WHERE g = ? LIMIT 1", (g,)).fetchone()
    if row is None:
        return None
    u = con.execute("SELECT provider, subject, email, name, made, terms, agreed, n, link, g, w, photo, photo_type"
                    " FROM user WHERE id = ?", (row[0],)).fetchone()
    block = {"p": u[0], "s": u[1], "email": u[2], "name": u[3], "made": u[4], "terms": u[5], "agreed": u[6],
             "had": u[7] > 0, "link": bool(u[8])}
    if u[9] == g:
        # The address, the name and the picture, as one thing with one stamp.
        whole = bool(u[11]) and u[12] in account.PHOTO_TYPES
        block["prof"] = {"w": u[10] or 0, "photo": base64.b64encode(u[11]).decode("ascii") if whole else None,
                         "type": u[12] if whole else None}
    block["items"] = [[kind, key, None if value is None else json.loads(value), at, w]
                      for kind, key, value, at, w in con.execute(
                          "SELECT kind, key, value, at, COALESCE(w, at) FROM item WHERE user_id = ? AND g = ?"
                          " ORDER BY kind, key", (row[0], g))]
    # Its line on the board: the line's row with every batch of answers, so
    # that the answers are never read without the `since` they were given under.
    line = con.execute("SELECT since, e, at, hid, hid_w, g FROM board WHERE user_id = ?", (row[0],)).fetchone()
    ans = [list(a) for a in con.execute("SELECT question, v, e, mask, at FROM answer WHERE user_id = ? AND g = ?"
                                        " ORDER BY question, v", (row[0], g))]
    if ans and line is None:
        raise Refused(500, f"answers of no line: {row[0]}")
    if line is not None and (line[5] == g or ans):
        block["quiz"] = {"since": line[0], "e": line[1], "at": line[2], "hid": [line[3], line[4]], "ans": ans}
    return block


def give(con, after: int, budget: int = PAGE) -> tuple[list, list, int, bool]:
    """What this host tells after number `after`, a page of it: (the
    deletions, the blocks, the last number in the page, whether there is
    more).  Whole blocks, and at least one whatever its size."""
    gone, blocks, upto, size = [], [], after, 0
    marks = sorted({g for (g,) in con.execute(
        " UNION ".join(f"SELECT g FROM {t} WHERE g > ?1" for t in TABLES), (after,))})
    for g in marks:
        if size >= budget:
            return gone, blocks, upto, True
        row = con.execute("SELECT dig, at FROM gone WHERE g = ?", (g,)).fetchone()
        if row:
            gone.append([row[0], row[1]])
            size += 96
        else:
            block = _block(con, g)
            if block is not None:
                blocks.append(block)
                size += len(json.dumps(block, ensure_ascii=False).encode("utf-8"))
        upto = g
    return gone, blocks, upto, False


def waiting(con, after: int) -> bool:
    """Whether this host has anything to tell after number `after`."""
    return any(con.execute(f"SELECT 1 FROM {t} WHERE g IS NULL OR g > ? LIMIT 1", (after,)).fetchone() for t in TABLES)


def all_again(con) -> None:
    """Everything to be told again: a full exchange."""
    for t in TABLES:
        con.execute(f"UPDATE {t} SET g = NULL")


# ---- what it is told: held to what a browser's changes are -----------------------------
def _thing(row, now: int, follows: dict) -> tuple[str, str, str | None, int, int]:
    """One thing an account keeps, as it came: (kind, key, the value as it is
    stored, its time, its stamp), or Refused."""
    if not isinstance(row, list) or len(row) != 5:
        raise Refused(422, "item")
    kind, key, v, at, w = row
    at, w = _int(at, now + AHEAD, "ahead"), _int(w, now + AHEAD, "ahead")
    if kind not in account.KINDS or not isinstance(key, str) or w < at:
        raise Refused(422, "item")
    if kind == "set":
        if not RE_KEY.fullmatch(key):
            raise Refused(422, "setting")
        if v is not None:
            # Of a setting this build has, a value of its type; of one it has
            # not, which the other host's build may, anything a setting can be.
            if isinstance(v, bool):
                kinds = (bool,)
            elif isinstance(v, (int, float)):
                if not math.isfinite(v) or abs(v) > 1e6:
                    raise Refused(422, "setting")
                kinds = (int, float)
            elif isinstance(v, str):
                _word(v, account.TEXT_MAX, "setting", 0)
                kinds = (str,)
            else:
                raise Refused(422, "setting")
            d = follows.get(key)
            if d is not None and (isinstance(d, bool) != (kinds == (bool,)) or not isinstance(d, kinds)):
                raise Refused(422, "setting")
        return kind, key, None if v is None else account._json(v), at, w
    if kind == "place":
        if key or not isinstance(v, dict) or not isinstance(v.get("ref"), str) or not account.RE_REF.fullmatch(v["ref"]):
            raise Refused(422, "place")
        made = {"ref": v["ref"], "title": account._text(v.get("title"), 200), "at": v.get("at"),
                "v": account._text(v.get("v"), 20)}
    else:
        if not account.RE_REF.fullmatch(key):
            raise Refused(422, "bookmark")
        if v is None:
            return kind, key, None, at, w
        if not isinstance(v, dict):
            raise Refused(422, "bookmark")
        made = {"title": account._text(v.get("title"), 200), "q": account._text(v.get("q"), 400), "at": v.get("at"),
                "v": account._text(v.get("v"), 20)}
    # As this host would have written it: what does not come out as it went
    # in was written by no host of this site's.
    if made != v or type(made["at"]) is not int or made["at"] != at:
        raise Refused(422, kind)
    return kind, key, account._json(made), at, w


def _head(b, now: int, follows: dict) -> dict:
    """A block as it came, checked: its head, its profile, its things."""
    if not isinstance(b, dict) or b.get("p") != "google":
        raise Refused(422, "block")
    out = {"p": "google", "s": _word(b.get("s"), 255, "block"), "email": _word(b.get("email"), 320, "block"),
           "name": _word(b.get("name"), 200, "block")}
    if "@" not in out["email"] or not isinstance(b.get("had"), bool) or not isinstance(b.get("link"), bool):
        raise Refused(422, "block")
    for k, pattern in (("made", RE_STAMP), ("agreed", RE_STAMP), ("terms", RE_DAY)):
        if not isinstance(b.get(k), str) or not pattern.fullmatch(b[k]):
            raise Refused(422, "block")
        out[k] = b[k]
    try:
        if account.ms_of(out["made"]) > now + AHEAD:
            raise Refused(422, "ahead")
        account.ms_of(out["agreed"])
    except ValueError:
        raise Refused(422, "block")
    out["had"], out["link"] = b["had"], b["link"]
    prof = b.get("prof")
    if prof is not None:
        if not isinstance(prof, dict):
            raise Refused(422, "profile")
        photo, kind = prof.get("photo"), prof.get("type")
        if photo is not None:
            try:
                photo = base64.b64decode(photo, validate=True) if isinstance(photo, str) else b""
            except (binascii.Error, ValueError):
                raise Refused(422, "picture")
            if (not photo or len(photo) > account.PHOTO_MAX or kind not in account.PHOTO_TYPES
                    or not photo.startswith(MAGIC[kind])):
                raise Refused(422, "picture")
        elif kind is not None:
            raise Refused(422, "picture")
        out["prof"] = (_int(prof.get("w"), now + AHEAD, "ahead"), out["email"], out["name"], kind or "", photo or b"")
    items = b.get("items")
    # Not by what an account may keep, which is counted once the block is
    # taken (Taking.block()): a bookmark removed stays as a row, and an
    # account may have removed more than it may keep.  Until 2026-12-02 the cap
    # here was that one, and such an account's whole block would have been
    # refused, and with it the exchange, at the next telling of everything.
    if not isinstance(items, list) or len(items) > THINGS_MAX:
        raise Refused(422, "block")
    out["items"] = {}
    for row in items:
        kind, key, value, at, w = _thing(row, now, follows)
        if (kind, key) in out["items"]:
            raise Refused(422, "item")
        out["items"][(kind, key)] = (value, at, w)
    if b.get("quiz") is not None:
        out["quiz"] = _quiz(b["quiz"], now)
    return out


def _quiz(q, now: int) -> tuple[tuple, dict]:
    """An account's line on the board as it came, checked: (the line, as
    board.line_of() gives one; its answers, {(question, layout): (e, mask,
    at)}), or Refused.  Held to shape, as a browser's answers are
    (board.answers_of()); whether a question is one the quiz has is not asked,
    since for the minutes of a deploy the two hosts' builds differ, and the
    board counts only what it knows."""
    if not isinstance(q, dict):
        raise Refused(422, "line")
    since = _int(q.get("since"), now + AHEAD, "ahead")
    e, at, hid = q.get("e"), q.get("at"), q.get("hid")
    if (e is None) != (at is None):
        raise Refused(422, "line")
    if e is not None:
        # Put on under a `since` no later than the one it now has.
        e, at = _int(e, since, "line"), _int(at, now + AHEAD, "ahead")
    if not isinstance(hid, list) or len(hid) != 2 or hid[0] not in (0, 1) or isinstance(hid[0], bool):
        raise Refused(422, "line")
    line = (since, e, at, hid[0], _int(hid[1], now + AHEAD, "ahead"))
    ans = q.get("ans")
    if not isinstance(ans, list) or len(ans) > ANSWERS_MAX:
        raise Refused(422, "answers")
    out = {}
    for a in ans:
        if not isinstance(a, list) or len(a) != 5:
            raise Refused(422, "answers")
        question, v, under, mask, when = a
        k = (_int(question, 99999, "answers"), _int(v, 999, "answers"))
        if not k[0] or not k[1] or not _int(mask, 511, "answers") or k in out:
            raise Refused(422, "answers")
        out[k] = (_int(under, since, "answers"), mask, _int(when, now + AHEAD, "ahead"))
    return line, out


def _rank(x) -> tuple:
    """A version of a thing, (value, time, stamp), as two are compared: the
    larger stamp, and of two with one stamp the larger value, a removal the
    least, so that both hosts choose alike."""
    return x[2], x[0] or ""


def _meet(mine: dict, theirs: dict, mine_sets: bool, now: int) -> dict:
    """Two accounts of one reader meeting for the first time: what each thing
    is to be, {(kind, key): (value, time)}.  The settings whole from one of
    them, `mine_sets` saying which; every live bookmark of both, of two the
    later made; the later place."""
    out = {}
    for k in set(mine) | set(theirs):
        a, b = mine.get(k), theirs.get(k)
        if k[0] == "set":
            src, other = (a, b) if mine_sets else (b, a)
            # Left out by the one whose settings stand: back at its default.
            out[k] = src[:2] if src else other[:2] if other[0] is None else (None, now)
        elif k[0] == "mark":
            live = [x for x in (a, b) if x and x[0] is not None]
            out[k] = (max(live, key=lambda x: (x[1], x[0])) if live else max((x for x in (a, b) if x), key=_rank))[:2]
        else:
            out[k] = max((x for x in (a, b) if x), key=lambda x: (x[1], x[0]))[:2]
    return out


class Taking:
    """A page of what the other host tells, taken into this database inside
    the caller's transaction (take())."""

    def __init__(self, con, accounts: account.Accounts, now: int, gone_day: int = GONE_DAY):
        self.con, self.accounts, self.now, self.gone_day = con, accounts, now, gone_day
        self.report = {"made": 0, "gone": 0, "met": 0, "dropped": 0, "written": 0, "ours": 0, "answers": 0}
        self.removed = False
        self.amiss = False           # told of an account as one this host has, which it has not

    # -- deletions
    def deletion(self, dig: str, at: int) -> None:
        """How long it is kept here: a deletion made on the other host,
        for as long after it as a copy of that host's database with the
        account in it can live, which a full exchange would bring back; so
        one already that old is acted on and not kept, and the two hosts do
        not hand an old deletion back and forth for ever, each keeping it
        anew as the other lets it go.  One made here is kept until the other
        host has it and as long again (confirmed())."""
        con = self.con
        was = con.execute("SELECT at FROM gone WHERE dig = ?", (dig,)).fetchone()
        if was is None or was[0] < at:
            con.execute("INSERT OR REPLACE INTO gone (dig, at, till, g) VALUES (?,?,?,0)", (dig, at, at + GONE_KEEP))
        elif was[0] > at:
            con.execute("UPDATE gone SET g = NULL WHERE dig = ?", (dig,))        # ours is the later: told again
            at = was[0]
        else:
            # As the other host has it, which is all one made here waited for.
            con.execute("UPDATE gone SET g = 0, till = COALESCE(till, ?) WHERE dig = ?", (self.now + GONE_KEEP, dig))
        for uid, provider, subject, made in con.execute("SELECT id, provider, subject, made FROM user").fetchall():
            if account.fingerprint(provider, subject) == dig and account.ms_of(made) <= at:
                self._budget()
                self.accounts.remove_in(con, uid, at, told=True)
                self.report["gone"] += 1
                self.removed = True

    def _budget(self) -> None:
        """No more than a few accounts deleted at the other host's word in a
        day: a fault there, or a break-in, is not to empty this one."""
        since = [t for t in json.loads(account.meta(self.con, "peer:removed", "[]")) if t > self.now - 86400 * 1000]
        if len(since) >= self.gone_day:
            raise Refused(409, "deletions")
        account.meta_put(self.con, "peer:removed", json.dumps(since + [self.now]))

    # -- accounts
    def block(self, b: dict) -> None:
        con = self.con
        dig = account.fingerprint(b["p"], b["s"])
        tomb = con.execute("SELECT at FROM gone WHERE dig = ?", (dig,)).fetchone()
        if tomb and account.ms_of(b["made"]) <= tomb[0]:
            # An account deleted, as far as this host knows: not made again
            # by what the other still tells of it.  The deletion is told again.
            con.execute("UPDATE gone SET g = NULL WHERE dig = ?", (dig,))
            self.report["dropped"] += 1
            return
        u = con.execute("SELECT id, made, terms, agreed, n, link, w, email, name, photo_type, photo FROM user"
                        " WHERE provider = ? AND subject = ?", (b["p"], b["s"])).fetchone()
        if u is None:
            uid, n0, mine, met = account.next_id(con), 0, {}, False
            prof = b.get("prof") or (0, b["email"], b["name"], "", b"")
            con.execute("INSERT INTO user (id, provider, subject, email, name, made, seen, terms, agreed, photo,"
                        " photo_type, n, w, g, link) VALUES (?,?,?,?,?,?,?,?,?,?,?,0,?,0,1)",
                        (uid, b["p"], b["s"], prof[1], prof[2], b["made"], b["made"], b["terms"], b["agreed"],
                         prof[4] or None, prof[3] or None, prof[0]))
            had, tell = b["had"], False
            self.report["made"] += 1
            if b["link"]:
                # The other host takes it for one this host has: only what
                # changed has come, and the rest is asked for (Peer.ask()).
                self.amiss = True
        else:
            uid, n0 = u[0], u[4]
            mine = {(kind, key): (value, at, w) for kind, key, value, at, w in con.execute(
                "SELECT kind, key, value, at, COALESCE(w, at) FROM item WHERE user_id = ?", (uid,))}
            met = not u[5] and not b["link"]
            had, tell = n0 > 0 or b["had"], n0 > 0 and not b["had"]
            # The elder account's making, and the terms agreed to with it.
            ours, theirs = (u[1], u[2], u[3]), (b["made"], b["terms"], b["agreed"])
            if theirs < ours:
                con.execute("UPDATE user SET made = ?, terms = ?, agreed = ? WHERE id = ?", theirs + (uid,))
            elif ours < theirs:
                tell = True
            if u[1] != b["made"]:
                # Two accounts of one reader, made apart: the later making is
                # kept beside the elder's, for a deletion to be dated by
                # (account.py remove_in()).  Until 2026-12-02 it was dated by
                # the elder's alone, and where the other host had not yet
                # heard of the meeting it kept its own account, the later
                # made, and told of it again: deleted, the account came back.
                con.execute("UPDATE user SET late = MAX(COALESCE(late, ''), ?) WHERE id = ?", (max(u[1], b["made"]), uid))
            if "prof" in b:
                here = (u[6] or 0, u[7], u[8], u[9] or "", u[10] or b"")
                if b["prof"] > here:
                    p = b["prof"]
                    con.execute("UPDATE user SET w = ?, email = ?, name = ?, photo_type = ?, photo = ? WHERE id = ?",
                                (p[0], p[1], p[2], p[3] or None, p[4] or None, uid))
                elif b["prof"] < here:
                    tell = True
        if met:
            # A first meeting.  The elder is this one unless the other was made earlier.
            elder_here = u[1] <= b["made"]
            elder_had = n0 > 0 if elder_here else b["had"]
            want = _meet(mine, b["items"], elder_here == elder_had, self.now)
            self.report["met"] += 1
            tell = True
        else:
            want = None
        n, changed = n0 + 1, False
        for k in sorted(set(mine) | set(b["items"])):
            a, c = mine.get(k), b["items"].get(k)
            if want is None:
                if c is None:
                    continue
                if a is None or _rank(c) > _rank(a):
                    new, g = c, 0
                elif _rank(c) == _rank(a):
                    new, g = a, 0
                else:
                    new, g = a, None                 # ours is the later: told again
                    self.report["ours"] += 1
            else:
                res = want[k]
                if c and c[:2] == res and (a is None or c[2] >= a[2]):
                    new, g = c, 0                    # as the other host has it, and that outranks ours
                elif a and a[:2] == res and (c is None or a[2] > c[2]):
                    new, g = a, None
                else:
                    # Above both, and never before its own time (_thing()).
                    new, g = res + (max(res[1], (a[2] if a else 0) + 1, (c[2] if c else 0) + 1),), None
            if a is not None and new == a:
                con.execute("UPDATE item SET g = ? WHERE user_id = ? AND kind = ? AND key = ?", (g, uid) + k)
            elif a is not None and new[0] == a[0]:
                # The same thing, under another time or stamp: no browser's news.
                con.execute("UPDATE item SET at = ?, w = ?, g = ? WHERE user_id = ? AND kind = ? AND key = ?",
                            (new[1], new[2], g, uid) + k)
            else:
                con.execute("INSERT OR REPLACE INTO item (user_id, kind, key, value, n, by, at, w, g)"
                            " VALUES (?,?,?,?,?,'peer',?,?,?)", (uid, k[0], k[1], new[0], n, new[1], new[2], g))
                changed = True
                self.report["written"] += 1
        if changed or (had and not n0):
            # The account's next number, so that a browser of this host's is
            # told as it would be of another device's change.
            con.execute("UPDATE user SET n = ? WHERE id = ?", (n, uid))
        if u is None or not u[5]:
            con.execute("UPDATE user SET link = 1 WHERE id = ?", (uid,))
        if tell:
            con.execute("UPDATE user SET g = NULL WHERE id = ?", (uid,))
        elif u is not None and "prof" in b:
            con.execute("UPDATE user SET g = 0 WHERE id = ?", (uid,))            # head and profile as the other has them
        if "quiz" in b:
            self.line(uid, *b["quiz"])
        counts = dict(con.execute("SELECT kind, COUNT(*) FROM item WHERE user_id = ? AND (kind = 'set' OR value IS NOT NULL)"
                                  " GROUP BY kind", (uid,)).fetchall())
        if counts.get("set", 0) > SETS_MAX or counts.get("mark", 0) > MARKS_MAX:
            raise Refused(409, "more than an account may keep")

    def line(self, uid: int, theirs: tuple, answers: dict) -> None:
        """The account's line on the board as the other host has it, met with
        the line here (board.py, whose rules these are).  The line's row is
        three things under one `g`: 0 only where the row now stands as the
        other host's in every part, and otherwise told again.  An answer's is
        0 where it stands as theirs, and NULL where ours is the earlier."""
        con = self.con
        line = board.meet(board.line_of(con, uid), theirs)
        board.put(con, uid, line, 0 if line == theirs else None)
        for (question, v), c in answers.items():
            if c[0] < line[0]:
                continue                         # given before the line was last taken off, which the other host has yet to hear
            k = (uid, question, v)
            a = con.execute("SELECT e, mask, at FROM answer WHERE user_id = ? AND question = ? AND v = ?", k).fetchone()
            if a is not None and (a == c or board.first(a, c) == a):
                if a != c:
                    self.report["ours"] += 1     # ours is the first: told again
                con.execute("UPDATE answer SET g = ? WHERE user_id = ? AND question = ? AND v = ?",
                            (0 if a == c else None,) + k)
            else:
                con.execute("INSERT OR REPLACE INTO answer (user_id, question, v, e, mask, at, g) VALUES (?,?,?,?,?,?,0)",
                            k + c)
                self.report["answers"] += 1
        if con.execute("DELETE FROM answer WHERE user_id = ? AND e < ?", (uid, line[0])).rowcount:
            self.removed = True                  # gone from the journal too, as at the host where the line was taken off
        if con.execute("SELECT COUNT(*) FROM answer WHERE user_id = ?", (uid,)).fetchone()[0] > ANSWERS_MAX:
            raise Refused(409, "more than an account may keep")


def confirmed(con, upto: int, now: int) -> None:
    """The other host has taken what this one told up to number `upto`: an
    account told of is one it has, and a deletion told of is kept from now
    for as long as a copy of its database, made before it knew, can live."""
    con.execute("UPDATE user SET link = 1 WHERE link = 0 AND g > 0 AND g <= ?", (upto,))
    con.execute("UPDATE gone SET till = ? WHERE till IS NULL AND g > 0 AND g <= ?", (now + GONE_KEEP, upto))


def take(con, accounts: account.Accounts, gone, blocks, now: int, gone_day: int = GONE_DAY) -> Taking:
    """A page from the other host taken, inside the caller's transaction:
    everything in it checked before anything is written, the deletions
    first, then the blocks.  Refused, and the caller rolls back, where the
    page is not what a host of this site's would send."""
    if not isinstance(gone, list) or not isinstance(blocks, list):
        raise Refused(422, "page")
    follows = settings.followed()
    for row in gone:
        if (not isinstance(row, list) or len(row) != 2 or not isinstance(row[0], str) or not RE_DIG.fullmatch(row[0])):
            raise Refused(422, "deletion")
        _int(row[1], now + AHEAD, "ahead")
    heads = [_head(b, now, follows) for b in blocks]
    refs = {json.loads(v[0])["ref"] if k[0] == "place" else k[1]
            for h in heads for k, v in h["items"].items() if k[0] != "set"}
    if refs - accounts._paragraphs(refs):
        raise Refused(422, "paragraph")
    t = Taking(con, accounts, now, gone_day)
    for dig, at in gone:
        t.deletion(dig, at)
    for h in heads:
        t.block(h)
    # A deletion kept as long as it was to be has done its work.
    con.execute("DELETE FROM gone WHERE till < ?", (now,))
    return t


# ---- the exchange -----------------------------------------------------------------------
class Peer:
    """A host's side of the exchange, over its accounts: ask() and heard()
    for the host that asks, answer() for the one that answers, and run(),
    the asking host's whole turn over a wire, which is any function that
    takes a request and gives the answer."""

    def __init__(self, accounts: account.Accounts | None = None, clock=account.now_ms, page: int = PAGE,
                 gone_day: int = GONE_DAY):
        self.accounts = accounts or account.accounts()
        self.clock, self.page, self.gone_day = clock, page, gone_day

    def _done(self, con, t: Taking | None, keep: bool = True) -> None:
        con.execute("COMMIT" if keep else "ROLLBACK")
        if keep and t is not None:
            board.changed(self.accounts)         # a line may have come, or gone: every worker reads the board again
        if keep and t is not None and t.removed:
            # An account deleted is gone from the journal too (account.py _remove()).
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    @staticmethod
    def _renew(con) -> str:
        """This database found behind what the other host saw of it: one put
        back from a copy.  A new id, so that every browser of this host's
        starts over, as it does where its number is ahead (account.py
        sync()): what the other host brings back raises an account's number
        past a browser's, and that sign is then gone."""
        new = secrets.token_hex(8)
        account.meta_put(con, "id", new)
        return new

    # -- the host that asks
    def ask(self, full: bool = False) -> dict:
        """The next request: what changed here since the other host last took
        anything, a page of it, and the cursors.  A full exchange is begun
        where there has been none, where a week has passed since the last,
        or where `full` asks."""
        con = self.accounts._con(True)
        try:
            con.execute("BEGIN IMMEDIATE")
            now = self.clock()
            token = account.meta(con, "peer:full")
            if token is None and (full or account.meta(con, "peer:db") is None or account.meta(con, "peer:amiss")
                                  or now - int(account.meta(con, "peer:fulled", "0")) >= FULL_EVERY):
                token = secrets.token_hex(8)
                all_again(con)
                for k, v in (("peer:full", token), ("peer:sent", 0), ("peer:seen", 0), ("peer:amiss", None)):
                    account.meta_put(con, k, v)
            sent, seen = int(account.meta(con, "peer:sent", "0")), int(account.meta(con, "peer:seen", "0"))
            number(con)
            gone, blocks, upto, _ = give(con, sent, self.page)
            req = {"v": V, "db": account.meta(con, "id"), "to": account.meta(con, "peer:db"), "sent": sent,
                   "seen": seen, "upto": upto, "full": token, "gone": gone, "blocks": blocks}
            con.execute("COMMIT")
            return req
        except BaseException:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        finally:
            con.close()

    def heard(self, req: dict, ans: dict) -> dict:
        """The answer to `req` taken, and the cursors moved: {more, took}; or
        {restart} where the other host does not know the cursors it was
        shown, and the next request begins a full exchange."""
        if not isinstance(ans, dict):
            raise Refused(502, "answer")
        con = self.accounts._con(True)
        t = None
        try:
            con.execute("BEGIN IMMEDIATE")
            now = self.clock()
            if (int(account.meta(con, "peer:sent", "0")), int(account.meta(con, "peer:seen", "0"))) != (req["sent"], req["seen"]):
                raise Refused(409, "another run has been")
            if ans.get("restart") is True:
                if not isinstance(ans.get("db"), str) or not RE_TOKEN.fullmatch(ans["db"]):
                    raise Refused(502, "answer")
                if _int(ans.get("upto", 0), 1 << 62, "answer") > int(account.meta(con, "g", "0")):
                    self._renew(con)             # it has taken more from here than this file ever told
                for k, v in (("peer:db", ans["db"]), ("peer:full", None), ("peer:fulled", 0), ("peer:sent", 0), ("peer:seen", 0)):
                    account.meta_put(con, k, v)
                con.execute("COMMIT")
                return {"restart": True}
            if (ans.get("v") != V or not isinstance(ans.get("db"), str) or not RE_TOKEN.fullmatch(ans["db"])
                    or not isinstance(ans.get("more"), bool)):
                raise Refused(502, "answer")
            g = _int(ans.get("g"), 1 << 62, "answer")
            if g < req["seen"]:
                raise Refused(502, "answer")
            confirmed(con, req["upto"], now)
            t = take(con, self.accounts, ans.get("gone"), ans.get("blocks"), now, self.gone_day)
            for k, v in (("peer:sent", req["upto"]), ("peer:seen", g), ("peer:db", ans["db"]), ("peer:ok", now)):
                account.meta_put(con, k, v)
            amiss = t.amiss or ans.get("amiss") is True
            if amiss:
                account.meta_put(con, "peer:amiss", now)
            more = ans["more"] or waiting(con, req["upto"])
            if req["full"] and not more:
                account.meta_put(con, "peer:full", None)
                account.meta_put(con, "peer:fulled", now)
            self._done(con, t)
            # What the other host says it took, for the line a run prints: its word, and only numbers.
            there = ans.get("took") if isinstance(ans.get("took"), dict) else {}
            there = {k: v for k, v in there.items() if k in t.report and isinstance(v, int) and not isinstance(v, bool)}
            return {"more": more or amiss, "took": t.report, "there": there, "amiss": amiss}
        except BaseException:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        finally:
            con.close()

    def run(self, wire, full: bool = False) -> dict:
        """The asking host's turn: pages asked and taken until neither host
        has more.  What was done here, by its counts, with `pages`, and
        `there`, what the other host says it did."""
        total, restarts = {"pages": 0, "there": {}}, 0
        for _ in range(ROUNDS):
            req = self.ask(full)
            full = False
            got = self.heard(req, wire(req))
            total["pages"] += 1
            if got.get("restart"):
                restarts += 1
                if restarts > 2:
                    raise Refused(409, "restart")
                continue
            for k, v in got["took"].items():
                total[k] = total.get(k, 0) + v
            for k, v in got["there"].items():
                total["there"][k] = total["there"].get(k, 0) + v
            total["amiss"] = total.get("amiss", 0) + got["amiss"]
            if not got["more"]:
                return total
        raise Refused(500, "no end to it")

    # -- the host that answers
    def answer(self, req) -> dict:
        """A request taken and answered, in one transaction: what the asking
        host tells taken, and what changed here since the last of this
        host's numbers it has.  {restart} where the cursors it shows are not
        ones this database answered with: its own, or this one, has been put
        back from a copy.  `dry`: all of it done and none of it kept."""
        if not isinstance(req, dict):
            raise Refused(400, "json")
        if req.get("v") != V:
            raise Refused(409, "version")
        if (not isinstance(req.get("db"), str) or not RE_TOKEN.fullmatch(req["db"])
                or not (req.get("to") is None or isinstance(req["to"], str))
                or not (req.get("full") is None or (isinstance(req["full"], str) and RE_TOKEN.fullmatch(req["full"])))):
            raise Refused(400, "request")
        sent, seen, upto = (_int(req.get(k), 1 << 62, "request", 400) for k in ("sent", "seen", "upto"))
        if upto < sent:
            raise Refused(400, "request")
        dry = req.get("dry") is True
        con = self.accounts._con(True)
        t = None
        try:
            con.execute("BEGIN IMMEDIATE")
            now = self.clock()
            mine = account.meta(con, "id")

            def restart(db: str) -> dict:
                top = json.loads(account.meta(con, "peer:last", "null"))
                self._done(con, None, not dry)
                return {"restart": True, "db": db, "upto": top[0] if top else 0}

            if req["to"] is not None and req["to"] != mine:
                return restart(mine)
            if req["full"]:
                if account.meta(con, "peer:token") != req["full"]:
                    all_again(con)
                    for k, v in (("peer:token", req["full"]), ("peer:db", req["db"]), ("peer:prev", "[0, 0]"), ("peer:last", None)):
                        account.meta_put(con, k, v)
            elif account.meta(con, "peer:db") != req["db"]:
                return restart(mine)
            last = json.loads(account.meta(con, "peer:last", "null"))
            prev = json.loads(account.meta(con, "peer:prev", "null"))
            if [sent, seen] not in (last, prev):
                # Cursors this database never answered with.  Where they are
                # ahead of its own numbers, it is this one that is behind.
                return restart(self._renew(con) if seen > int(account.meta(con, "g", "0")) else mine)
            confirmed(con, seen, now)
            t = take(con, self.accounts, req.get("gone"), req.get("blocks"), now, self.gone_day)
            number(con)
            gone, blocks, g, more = give(con, seen, self.page)
            if [sent, seen] == last:
                account.meta_put(con, "peer:prev", json.dumps(last))
            account.meta_put(con, "peer:last", json.dumps([upto, g]))
            account.meta_put(con, "peer:ok", now)
            self._done(con, t, not dry)
            return {"v": V, "db": mine, "g": g, "more": more, "gone": gone, "blocks": blocks, "took": t.report,
                    "amiss": t.amiss}
        except BaseException:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        finally:
            con.close()


def state(accounts: account.Accounts | None = None) -> dict:
    """How this host's side of the exchange stands, for its command line and
    a deploy: the cursors, the last good exchange, and how much waits."""
    con = (accounts or account.accounts())._con(False)
    if con is None:
        return {}
    try:
        out = {k: account.meta(con, "peer:" + k) for k in ("db", "sent", "seen", "ok", "full", "fulled", "last", "prev", "token")}
        # What waits: on the host that asks, after the last of its numbers
        # the other took; on the one that answers, after the last it told.
        told = int(out["sent"]) if out["sent"] is not None else (json.loads(out["last"] or "null") or [0, 0])[1]
        out["waiting"] = {t: con.execute(f"SELECT COUNT(*) FROM {t} WHERE g IS NULL OR g > ?", (told,)).fetchone()[0]
                          for t in TABLES}
        out["gone"] = con.execute("SELECT COUNT(*) FROM gone").fetchone()[0]
        return out
    except sqlite3.Error:
        return {}
    finally:
        con.close()


# ---- the line between the hosts ------------------------------------------------------------
class Unreachable(Exception):
    """The other host did not answer, or not as the other host: nothing was
    exchanged, and the next run begins where this one did."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """An answer that sends the request elsewhere is no answer.  urllib
    would follow it, with the secret, wherever it led: to this host's own
    loopback, which the unit's network rules leave open."""

    def redirect_request(self, *args, **kw):
        return None


def wire(url: str, secret: str, timeout: float = TIMEOUT):
    """The asking host's line to the other, as Peer.run() takes one: a
    function that sends a request and returns the answer.  Over TLS, to the
    origin account.toml names and nowhere it is sent on to; http only to this
    machine itself, for a test.  Unreachable where there is no answer of the
    other host's; Refused where it has answered that it will not."""
    if not account.RE_ORIGIN.fullmatch(url):
        raise ValueError(f"the other host's origin: {url!r}")
    opener = urllib.request.build_opener(_NoRedirect)

    def send(req: dict) -> dict:
        body = json.dumps(req, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(body) > BODY_MAX:
            raise Refused(413, "too large")
        r = urllib.request.Request(url + "/account/peer", data=body, method="POST", headers={
            "Authorization": "Bearer " + secret, "Content-Type": "application/json", "Accept": "application/json",
            "User-Agent": "ubsite-peer"})
        try:
            with opener.open(r, timeout=timeout) as resp:
                raw = resp.read(ANSWER_MAX + 1)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise Unreachable("it answers 404: it has no secret set, or not this one, or asks itself") from e
            try:
                why = json.loads(e.read(2000)).get("error")
            except (ValueError, AttributeError, OSError):
                why = None
            if e.code in (400, 409, 413, 422) and isinstance(why, str):
                raise Refused(e.code, f"the other host refuses: {why}") from e
            raise Unreachable(f"it answers {e.code}") from e
        except (OSError, ValueError) as e:        # refused, timed out, no such name, a certificate that is not its own
            raise Unreachable(str(e) or type(e).__name__) from e
        if len(raw) > ANSWER_MAX:
            raise Refused(502, "answer too large")
        try:
            return json.loads(raw)
        except (ValueError, RecursionError):
            raise Refused(502, "answer")

    return send


# ---- asked for by the site itself, between its timer's turns -----------------------------------
_quiet = 0.0                         # this process leaves the other host alone until then (time.monotonic())


def pending(accounts: account.Accounts | None = None) -> bool:
    """Whether this host has anything the other has yet to be told."""
    con = (accounts or account.accounts())._con(False)
    if con is None:
        return False
    try:
        return waiting(con, int(account.meta(con, "peer:sent", "0")))
    except sqlite3.Error:
        return False
    finally:
        con.close()


def turn(accounts: account.Accounts | None = None, wait: float = 1.0, timeout: float = 3.0, fresh: int = 0,
         told: bool = False) -> bool:
    """The asking host's turn of the exchange, asked for by the site itself
    and not its timer (Tigran, 2026-12-02: "we should definitely have some
    manual way of forcing a sync, and opening the profile menu is as good a
    method as any"; app.py).  Twice over.  Before a reader's own exchange
    with this host that brings nothing, which is a browser asking what is new,
    the account's menu opened above all, and before a sign-in: the other host
    is asked first, so that what it has is in the answer, and an account made
    there a moment ago is known here.  And, `told`, after anything written
    here, so that the other host has it within a second or two and a reader
    who asks there finds it.  The timer's turn every five minutes is then
    what makes up for one of these that failed.

    Never the reader's concern: nothing is raised, and False is the answer,
    where this host asks no other; where the other was not reached, or
    refused, after which this process leaves it alone for a minute; where
    another turn is at work for longer than `wait` seconds; where one ended
    less than `fresh` ms ago; and, `told`, where nothing waits to be told,
    another turn having told it."""
    global _quiet
    try:
        conf = account.peer_conf()
    except ValueError:
        return False
    if conf is None or not conf["ask"] or time.monotonic() < _quiet:
        return False
    accounts = accounts or account.accounts()
    until = time.monotonic() + wait
    try:
        with open(accounts.path.with_name("peer.lock"), "a") as lock:
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= until:
                        return False
                    time.sleep(0.05)
            since = account.now_ms() - int(state(accounts).get("ok") or 0)
            if told:
                if not pending(accounts):
                    return False
                if 0 <= since < APART:
                    time.sleep((APART - since) / 1000)
            elif 0 <= since < fresh:
                return False
            Peer(accounts, gone_day=conf["gone_day"]).run(wire(conf["ask"], conf["secret"], timeout))
            return True
    except (Unreachable, Refused, sqlite3.Error, OSError) as e:
        _quiet = time.monotonic() + QUIET
        log.warning("the other host, asked between the timer's turns: %s; left alone for %d s", getattr(e, "why", e), QUIET)
        return False


# ---- the host's command line ---------------------------------------------------------------
def _ago(ms: int) -> str:
    s = ms // 1000
    return f"{s // 86400} d" if s >= 2 * 86400 else f"{s // 3600} h" if s >= 2 * 3600 else f"{s // 60} min" if s >= 120 else f"{s} s"


def _counts(d: dict) -> str:
    words = (("made", "accounts made"), ("gone", "accounts deleted"), ("met", "accounts met"), ("written", "things written"),
             ("answers", "answers of the quiz written"), ("ours", "kept as ours"),
             ("dropped", "of a deleted account, dropped"))
    return ", ".join(f"{d[k]} {w}" for k, w in words if d.get(k)) or "nothing"


def _told(req: dict) -> str:
    things = sum(len(b["items"]) for b in req["blocks"])
    lines = [b["quiz"] for b in req["blocks"] if b.get("quiz")]
    return (f"{len(req['blocks'])} accounts with {things} things"
            + (f", {len(lines)} lines of the board with {sum(len(q['ans']) for q in lines)} answers" if lines else "")
            + (f", {len(req['gone'])} deletions" if req["gone"] else "")
            if req["blocks"] or req["gone"] else "nothing")


def set_up(secret: str, ask: str, path: pathlib.Path | None = None) -> None:
    """account.toml's [peer], written beside what is there: the secret, and
    on the host that asks the other's origin.  The file stays its owner's alone."""
    path = pathlib.Path(path or account.CONF)
    if len(secret) < account.PEER_SECRET or account.RE_CTRL.search(secret) or '"' in secret or "\\" in secret:
        raise ValueError(f"a secret of {account.PEER_SECRET} characters or more, with neither quote nor backslash")
    if ask and not account.RE_ORIGIN.fullmatch(ask):
        raise ValueError("the other host's origin: https://host")
    text = path.read_text(encoding="utf-8")            # the accounts are set up first: no file, no exchange
    text = re.sub(r"(?ms)^(?:# The exchange with the site's other host[^\n]*\n)?\[peer\]\n.*?(?=^\[|\Z)", "", text).rstrip("\n")
    text += (f"\n\n# The exchange with the site's other host (ubsite/peer.py), written by `python -m ubsite.peer setup`,"
             f" {account.now()}.\n[peer]\nsecret = {json.dumps(secret)}\n" + (f"ask = {json.dumps(ask)}\n" if ask else ""))
    tmp = path.with_name(path.name + ".new")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    account.peer_conf(path)                            # or ValueError: what was written is read as it is meant


def restored(accounts: account.Accounts | None = None) -> str:
    """After this host's database has been put back from a copy: a new id,
    so that every browser of this host's starts over (account.py sync()),
    and no cursors, so that the next exchange tells everything.  The new id."""
    con = (accounts or account.accounts())._con(True)
    try:
        con.execute("BEGIN IMMEDIATE")
        new = Peer._renew(con)
        con.execute("DELETE FROM meta WHERE key LIKE 'peer:%'")
        con.execute("COMMIT")
        return new
    finally:
        con.close()


def plan(accounts: account.Accounts, send, gone_day: int = GONE_DAY) -> list[str]:
    """What a run would change, as lines, with nothing changed on either
    host: this host's side done on a copy of its database, made beside it and
    deleted after, and the other's asked for `dry`.  One page each way."""
    copy = accounts.path.with_name(f"peer-plan-{os.getpid()}.db")
    out = []
    try:
        os.close(os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        if accounts.path.exists():               # with no accounts here yet, the copy is of none
            src = sqlite3.connect(f"file:{accounts.path}?mode=ro", uri=True, timeout=30)
            try:
                dst = sqlite3.connect(copy)
                try:
                    src.backup(dst)
                finally:
                    dst.close()
            finally:
                src.close()
        p = Peer(account.Accounts(copy, accounts.ub), gone_day=gone_day)
        for _ in range(2):
            req = p.ask()
            ans = send({**req, "dry": True})
            got = p.heard(req, ans)
            if got.get("restart"):
                out.append("the other host does not know this host's cursors: a run begins by telling everything")
                continue
            if req["full"]:
                out.append("everything is told, both ways")
            out.append(f"this host tells: {_told(req)}; the other host would take: {_counts(ans.get('took', {}))}")
            out.append(f"the other host tells: {_told(ans)}; this host would take: {_counts(got['took'])}")
            if got["more"]:
                out.append("and there is more than one page of it")
            break
        return out
    finally:
        for p_ in copy.parent.glob(copy.name + "*"):
            p_.unlink()


def main(argv: list[str]) -> int:
    cmd, rest = (argv[0] if argv else ""), argv[1:]
    usage = ("usage: python -m ubsite.peer setup [--ask ORIGIN] | plan | run | full | state | restored\n"
             "  setup reads the secret from standard input")
    if cmd == "setup" and rest in ([], ["--ask", *rest[1:2]]) and len(rest) in (0, 2):
        secret = sys.stdin.readline().strip()
        try:
            set_up(secret, rest[1].rstrip("/") if rest else "")
        except (ValueError, OSError) as e:
            print(f"not written: {e}", file=sys.stderr)
            return 2
        print(f"written: {account.CONF} [peer]" + (f", asking {rest[1].rstrip('/')}" if rest else ", answering"))
        return 0
    if rest:
        print(usage, file=sys.stderr)
        return 2
    try:
        conf = account.peer_conf()
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    accounts, now = account.accounts(), account.now_ms()
    if cmd == "state":
        s = state(accounts)
        ok = int(s.get("ok") or 0)
        print(f"{account.CONF} [peer]: " + ("none: this host exchanges with no other" if conf is None
                                            else f"asks {conf['ask']}" if conf["ask"] else "answers"))
        print("the last good exchange: " + (f"{_ago(now - ok)} ago" if ok else "none yet")
              + (f"; cursors {s.get('sent')}/{s.get('seen')}" if s.get("db") and conf and conf["ask"] else "")
              + (f"; everything being told again ({s['full']})" if s.get("full") else ""))
        if s:
            w = s["waiting"]
            print(f"to tell: {w['user']} accounts, {w['item']} things, {w['board']} lines of the board, {w['answer']} answers,"
                  f" {w['gone']} deletions; deletions kept: {s['gone']}")
        return 1 if conf and conf["ask"] and now - ok > STALE else 0
    if cmd == "restored":
        print(f"this database is now {restored(accounts)}: its browsers start over, and the next exchange tells everything")
        return 0
    if cmd not in ("plan", "run", "full"):
        print(usage, file=sys.stderr)
        return 2
    if conf is None or not conf["ask"]:
        print(f"{account.CONF}: no [peer] with ask: this host asks no other", file=sys.stderr)
        return 2
    # A host with no account of its own yet asks all the same: the other's are its too.
    send = wire(conf["ask"], conf["secret"])
    stamp = account.now()
    try:
        if cmd == "plan":
            for line in plan(accounts, send, conf["gone_day"]):
                print(line)
            return 0
        # One run at a time: the lock is beside the accounts, held to the end
        # of the run and let go with the process, however it ends.
        with open(accounts.path.with_name("peer.lock"), "a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print(f"{stamp} another run is at work")
                return 0
            got = Peer(accounts, gone_day=conf["gone_day"]).run(send, full=cmd == "full")
    except Unreachable as e:
        ok = int(state(accounts).get("ok") or 0)
        late = now - ok > STALE
        print(f"{stamp} {'FAILED' if late else 'not this time'}: {conf['ask']} not reached: {e}; the last good exchange "
              + (f"{_ago(now - ok)} ago" if ok else "none yet"), file=sys.stderr if late else sys.stdout)
        return 1 if late else 0
    except (Refused, sqlite3.Error, OSError) as e:
        print(f"{stamp} FAILED: {getattr(e, 'why', e)}", file=sys.stderr)
        return 1
    there = got.pop("there")
    if got["pages"] > 1 or any(v for k, v in got.items() if k != "pages") or any(there.values()):
        # A line only where there was something to say: one every five minutes says nothing.
        print(f"{stamp} here: {_counts(got)}; there: {_counts(there)}; in {got['pages']} page{'s' if got['pages'] != 1 else ''}"
              + ("; AMISS: told of an account this host had not, and everything told again" if got.get("amiss") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
