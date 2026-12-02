"""The quiz's board, end to end, in Chrome (ubsite/board.py, static/quiz.js;
Tigran, 2026-12-02: one board at both addresses, a line the account's, under
the name and the picture Google gives it).

A reader signed out takes a quiz: nothing is asked of the board, and a line
leads to signing in; the board's page says the same under its table.  Signed
in through that line, the reader is on the board's page with the offer, which
names them and shows their picture as their line will; taken, the board lists
the line, with its picture from this site's own copy, the reader's row marked,
and under it the way to take it off.  Signed in and not on the board, a quiz
finished sends nothing: the board is asked only whether the line is on it.  A
later quiz sends its answers and makes no second offer; more first answers
than go in one request go in two; an answer the board will not take is tried
once to a page and not for ever; and with Quiz off a reader on the board can
still take their line off.  A reader sees their own results before anyone else
does: the offer shows the whole line the board then shows, counted in the
browser.  And Reset my results, a button beside Put me on the board and, for a
reader on the board, beside Take me off the board, starts afresh: what the
browser keeps forgotten, and the line taken off first where it is on.  A line hidden from the host's command line is on no one's
board, and its reader is not told.  A second reader on the same browser is
offered in their own name, with a letter where the account has no picture,
and their line gets every first answer the browser has.  A line taken off is
gone, the answers kept for it with it, and its reader is offered again.  With
Quiz off there is no offer, no link and no request.  A page from before the
board was the accounts', which sends a token and no cookie, is answered 401.
And at a phone's width the board fits its window.

    .venv/bin/python tools/quiz_e2e.py        (after make data)

The site and the stand-in for Google are tools/account_e2e.py's, which starts
them with accounts of their own in a temporary directory, the visit counter
off and no offline copy: the dev server and var/state/user.db are left alone.
How two sites' boards meet is tools/peer_e2e.py's.  Pictures of the page as it
goes are left in var/board-work/.  Not a gate: tests/test_board.py,
tests/test_peer.py and tests/test_quiz.py hold the static facts.
"""

from __future__ import annotations

import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import Error as PlaywrightError, sync_playwright

import account_e2e as E
from account_e2e import ok, until

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = E.SITE
SHOTS = ROOT / "var" / "board-work"
BEN = {"sub": "220169484474386276335", "email": "ben.reader@example.org", "name": "Ben Reader"}      # and no picture

# What a reader of English is shown of an element: the interface's words stand
# in both languages (CLAUDE.md trap 33).
SAID = """(sel) => { const el = document.querySelector(sel); if (!el || !el.getClientRects().length) return null;
  const c = el.cloneNode(true); c.querySelectorAll('x-ru').forEach(x => x.remove()); return c.textContent.replace(/\\s+/g, ' ').trim(); }"""
SHOWN = "(sel) => { const el = document.querySelector(sel); return !!el && el.getClientRects().length > 0; }"
KEPT = "() => JSON.parse(localStorage.getItem('ub_quiz') || 'null')"
# The board as drawn: each row's place, name, score, whether it is marked as
# the reader's, and its picture, an image that has loaded or a letter.
ROWS = """() => [...document.querySelectorAll('.boardrun > .qtable tbody tr')].map(tr => { const p = tr.querySelector('.qpic');
  return {n: +tr.cells[0].textContent, name: tr.querySelector('.qwho span:last-child').textContent, right: +tr.cells[2].textContent,
          you: tr.classList.contains('you'), pic: p.tagName === 'IMG' ? (p.complete && p.naturalWidth > 0 ? p.getAttribute('src') : 'broken')
                                                                         : 'letter ' + p.textContent}; })"""
# Which of the page's questions is asked now: a paper's come in a new order
# each time (quiz.js shuffle), so it is found by its words.
NOW = """() => { const qs = JSON.parse(document.getElementById('ub-quiz').textContent).q,
  t = document.querySelector('.quizrun .qq').textContent, d = document.createElement('div');
  return qs.findIndex(q => { d.innerHTML = q.q; return d.textContent === t; }); }"""


def take(pg, paper: int, wrong: int = 0, base: str | None = None) -> int:
    """A paper's quiz, answered to its score: right, but the first `wrong`
    asked.  How many questions it had."""
    pg.goto(f"{base or SITE}/quiz/{paper}")
    qs = pg.evaluate("() => JSON.parse(document.getElementById('ub-quiz').textContent).q")
    for i in range(len(qs)):
        q = qs[pg.evaluate(NOW)]
        mask = q["m"]
        if i < wrong:                       # one answer that is not the set
            mask = next(1 << k for k in range(len(q["a"])) if 1 << k != q["m"])
        for k in range(len(q["a"])):
            if mask >> k & 1:
                pg.click(f'.quizrun .qopt[data-k="{k}"]')
        if bin(q["m"]).count("1") > 1:
            pg.click(".quizrun .qcheck")
        pg.click(".quizrun .qnext")
    pg.wait_for_selector(".quizrun .qbig")
    return len(qs)


def board_asks(asked: list[str]) -> list[str]:
    return [a.replace(SITE, "") for a in asked if "/quiz/board/" in a]


def lines() -> list[dict]:
    with urllib.request.urlopen(SITE + "/quiz/board/lines", timeout=5) as r:
        return json.loads(r.read())["lines"]


def sign_in(pg, new: bool) -> None:
    """Through the line that leads to signing in, and on to the board's page."""
    pg.click(".qsign a")
    if new:
        pg.wait_for_url(lambda u: "/account/welcome" in u)
        pg.check(".acct-agree")
        pg.click(".acct-make")
    pg.wait_for_url(SITE + "/quiz/board")
    until(pg, "!document.querySelector('.boardrun .qwait')")


def shown(pg, sel: str, ms: int = 8000) -> bool:
    """Whether `sel` comes to be shown, through a page that is loaded again on
    the way: a second reader on the same browser is asked first, and the page
    then starts over with what is theirs (account.js)."""
    end = time.time() + ms / 1000
    while time.time() < end:
        try:
            if pg.evaluate(SHOWN, sel):
                return True
        except PlaywrightError:
            pass
        pg.wait_for_timeout(150)
    return False


def sign_out(pg) -> None:
    if not pg.evaluate("() => document.querySelector('.top .acctmenu').open"):
        pg.click(".top .acctmenu > summary")
    until(pg, "document.querySelector('.top .acctmenu .acct').dataset.state === 'in'")
    pg.click(".top .acctmenu .acct-bye")
    until(pg, "!localStorage.getItem('ub_who')")


def board(pg) -> None:
    pg.goto(SITE + "/quiz/board")
    until(pg, "!document.querySelector('.boardrun .qwait')")


def run(tmp: pathlib.Path) -> int:
    db = tmp / "user.db"
    SHOTS.mkdir(parents=True, exist_ok=True)

    def q(sql: str, *args) -> list:
        con = sqlite3.connect(db)
        try:
            return con.execute(sql, args).fetchall()
        finally:
            con.close()

    def cli(*argv) -> str:
        env = dict(os.environ, UB_USER_DB=str(db), UB_ACCOUNT_CONF=str(tmp / "account.toml"))
        r = subprocess.run([str(ROOT / ".venv" / "bin" / "python"), "-m", "ubsite.board", *argv], cwd=ROOT, env=env,
                           capture_output=True, text=True)
        return r.stdout + r.stderr

    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
        ctx, pg, asked = E.fresh(b, width=1280)

        print("A reader signed out")
        n32 = take(pg, 32, wrong=1)
        ok(pg.evaluate(SAID, ".qsign") == "Sign in to put your results on the quiz board.", "after a quiz, a line that leads to signing in")
        ok(not pg.evaluate(SHOWN, ".qjoin") and not pg.evaluate(SHOWN, ".qjoinbox button"), "and no offer, nor any button")
        ok(board_asks(asked) == [], f"nothing asked of the board: {board_asks(asked)}")
        board(pg)
        ok(pg.evaluate(SAID, ".boardrun > p") == "No one is on the board yet.", "the board's page: no one on it")
        ok(pg.evaluate(SAID, ".qfoot .qsign") == "Sign in to put your results on the quiz board.", "and the same line under it")
        ok(board_asks(asked) == ["GET /quiz/board/lines"], f"only the lines asked for, with no one signed in: {board_asks(asked)}")
        mine = "() => { const r = document.querySelector('.qmine .qtable tbody tr'); return r ? [...r.cells].slice(2).map(c => +c.textContent) : null; }"

        print("Signed in through that line: the offer, on the board's page")
        del asked[:]
        sign_in(pg, new=True)
        ok(pg.evaluate(SAID, ".qfoot .qjoin h2") == "Put your results on the board?", "the offer")
        said = pg.evaluate(SAID, ".qfoot .qjoin") or ""
        ok("your name and picture as Google gives them" in said and "Everyone can see it" in said, "says what the board will show, and to whom")
        ok(pg.evaluate(SAID, ".qfoot .qmine .qwho > span:last-child") == "Ada Reader", "names the reader as their line will")
        until(pg, "!!document.querySelector('.qmine .qtable')")
        ok(pg.evaluate(mine) == [n32 - 1, n32, 1], f"and shows the whole line, counted in the browser: {pg.evaluate(mine)}")
        ok(pg.evaluate("() => (document.querySelector('.qfoot .qmine img.qpic') || {src: ''}).src.startsWith('data:image/png;base64,')"),
           "with their picture, as the browser keeps it")
        ok("take your results off again" in said, "and how to take them off")
        ok(pg.evaluate("() => [...document.querySelectorAll('.qfoot .qjoin .qacts button')].map(b => { const c = b.cloneNode(true); c.querySelectorAll('x-ru').forEach(x => x.remove()); return c.textContent.trim(); })") == ["Put me on the board", "Reset my results"], "with two buttons: to put the line on, and to start afresh")
        ok([a for a in board_asks(asked) if a.startswith("POST")] == [], "nothing sent before the reader asks")
        ok(lines() == [], "and no one is on the board")
        pg.screenshot(path=str(SHOTS / "1-offer.png"))

        print("Signed in and not on the board, a quiz finished")
        del asked[:]
        take(pg, 32)
        pg.wait_for_selector(".quizrun .qjoin button.solid")
        ok(board_asks(asked)[:1] == ["GET /quiz/board/me"] and not [a for a in board_asks(asked) if a.startswith("POST")],
           f"the board is asked whether the line is on it, and sent nothing: {board_asks(asked)}")
        ok(pg.evaluate(KEPT)["sent"] == {} and lines() == [], "no answer has left the browser, and no one is on the board")
        ok(pg.evaluate(SAID, ".quizrun .qjoin h2") == "Put your results on the board?", "and the offer is made there too")
        until(pg, "!!document.querySelector('.qmine .qtable')")
        seen = pg.evaluate(mine)
        ok(board_asks(asked) == ["GET /quiz/board/me", "GET /quiz/board/key"], f"the line is counted by the board's key, nothing sent: {board_asks(asked)}")

        print("Taken: on the board")
        del asked[:]
        pg.click(".quizrun .qjoin button[type=submit]")
        pg.wait_for_selector(".quizrun .qplace")
        ok(pg.evaluate(SAID, ".qplace") == "Ada Reader is on the board, in place 1 of 1. See the board", "the place is said")
        ok(board_asks(asked) == ["POST /quiz/board/join"], f"one request put it on: {board_asks(asked)}")
        del asked[:]
        board(pg)
        until(pg, "!!document.querySelector('.qtable tr.you')")
        rows = pg.evaluate(ROWS)
        ok(len(rows) == 1 and rows[0]["n"] == 1 and rows[0]["name"] == "Ada Reader" and rows[0]["right"] == n32 - 1 and rows[0]["you"],
           f"one line, the reader's, marked: {rows}")
        ok(rows and rows[0]["pic"].startswith("/quiz/board/photo/"), f"its picture from the site's own copy, and loaded: {rows and rows[0]['pic']}")
        ok(seen == [lines()[0][k] for k in ("right", "answered", "papers")], f"the line is as the offer showed it: {seen}")
        ok([a for a in board_asks(asked) if a.startswith("POST")] == [], f"the board's page sends nothing more: {board_asks(asked)}")
        kept = pg.evaluate(KEPT)
        ok(len(kept["sent"]) == n32 and kept.get("on") and not any(k in kept for k in ("token", "line", "name", "pending")),
           f"the browser notes what was sent, and under which putting on: {sorted(kept)}")
        ok(pg.evaluate("() => [...document.querySelectorAll('.qfoot .qown button')].map(b => { const c = b.cloneNode(true); c.querySelectorAll('x-ru').forEach(x => x.remove()); return c.textContent.trim(); })") == ["Take me off the board", "Reset my results"],
           "under the board, two buttons: to take the line off, and to start afresh")
        ok(lines()[0]["answered"] == n32 and "id" not in lines()[0] and "email" not in json.dumps(lines()), "the lines name no account")
        ok(not [a for a in asked if not a.split(" ", 1)[1].startswith((SITE, "data:"))], "and no page asked any other site")
        pg.screenshot(path=str(SHOTS / "2-board.png"))

        print("A later quiz")
        del asked[:]
        take(pg, 32)
        until(pg, "!!document.querySelector('.qplace')")
        ok(pg.evaluate(SAID, ".qplace") == "Ada Reader is on the board, in place 1 of 1. See the board", "says the place, and offers nothing")
        ok(board_asks(asked) == ["GET /quiz/board/me", "POST /quiz/board/answers"],
           f"asked whether it is on, and then once, though there was nothing new: {board_asks(asked)}")
        ok(lines()[0]["right"] == n32 - 1, "and retaking a quiz raises nothing")
        del asked[:]
        n1 = take(pg, 1)
        until(pg, "!!document.querySelector('.qplace')")
        ok(lines()[0]["right"] == n32 - 1 + n1 and lines()[0]["answered"] == n32 + n1, f"another paper's answers are added: {lines()[0]}")

        print("More first answers than go in one request")
        pg.evaluate("""() => { const s = JSON.parse(localStorage.getItem('ub_quiz'));
            for (let i = 1; i <= 450; i++) s.first['9' + String(i).padStart(4, '0') + '.1'] = 1;
            localStorage.setItem('ub_quiz', JSON.stringify(s)); }""")
        del asked[:]
        board(pg)
        until(pg, "Object.keys(JSON.parse(localStorage.getItem('ub_quiz')).sent).length >= 450")
        posts = [a for a in board_asks(asked) if a.startswith("POST")]
        ok(posts == ["POST /quiz/board/answers"] * 2, f"they go in two, from the board's page: {posts}")
        ok(lines()[0]["answered"] == n32 + n1, "and what is no question of the quiz counts for nothing")

        print("An answer the board will not take")
        pg.evaluate("() => { const s = JSON.parse(localStorage.getItem('ub_quiz')); s.sent = {}; localStorage.setItem('ub_quiz', JSON.stringify(s)); }")
        pg.route("**/quiz/board/answers", lambda r: r.fulfill(status=400, content_type="application/json", body='{"error": "answers"}'))
        del asked[:]
        board(pg)
        pg.wait_for_timeout(1500)
        tried = [a for a in board_asks(asked) if "answers" in a]
        ok(len(tried) == 1 and len([a for a in board_asks(asked) if a.endswith("/lines")]) == 1,
           f"is tried once to a page, and the board drawn all the same: {board_asks(asked)}")
        ok(len(pg.evaluate(ROWS)) == 1 and pg.evaluate(SHOWN, ".qfoot .qown"), "with the reader's line and the way to take it off")
        pg.unroute("**/quiz/board/answers")
        pg.evaluate("""() => { const s = JSON.parse(localStorage.getItem('ub_quiz'));
            for (const k of Object.keys(s.first)) if (k[0] === '9' && k.length === 7) delete s.first[k];
            localStorage.setItem('ub_quiz', JSON.stringify(s)); }""")
        board(pg)                                 # and what it has is sent again, now that it is taken
        until(pg, "Object.keys(JSON.parse(localStorage.getItem('ub_quiz')).sent).length === %d" % (n32 + n1))

        print("With Quiz off, a reader on the board")
        pg.evaluate("() => localStorage.setItem('ub_settings', JSON.stringify({quiz: false}))")
        board(pg)
        ok(pg.evaluate(SHOWN, ".qfoot .qown") and pg.evaluate(ROWS)[0]["you"], "still has the way to take their line off")
        pg.evaluate("() => localStorage.removeItem('ub_settings')")

        print("Hidden from the host's command line")
        user = q("SELECT id FROM user WHERE email = ?", E.ADA["email"])[0][0]
        ok(f"{n32 + n1} answers  Ada Reader <{E.ADA['email']}>" in cli("list"), "the command line lists the line")
        ok("done" in cli("hide", str(user)), "and hides it")
        ok(until(pg, "fetch('/quiz/board/lines').then(r => r.json()).then(j => !j.lines.length)", 13000), "it is on no one's board")
        board(pg)
        ok(pg.evaluate(SAID, ".boardrun > p") == "No one is on the board yet." and pg.evaluate(SHOWN, ".qfoot .qown"),
           "and its reader is not told: the way to take it off is still there")
        take(pg, 32)
        pg.wait_for_selector(".quizrun .qplace")
        ok(pg.evaluate(SAID, ".qplace") == "Ada Reader is on the board. See the board", "after a quiz no place is said, and none that is another's")
        cli("show", str(user))
        until(pg, "fetch('/quiz/board/lines').then(r => r.json()).then(j => j.lines.length === 1)", 13000)

        print("A second reader on the same browser")
        sign_out(pg)
        board(pg)
        ok(pg.evaluate(ROWS)[0]["you"] is False and pg.evaluate(SHOWN, ".qfoot .qsign"), "signed out: no row marked, and the line to sign in")
        E.Google.who = dict(BEN)
        del asked[:]
        sign_in(pg, new=True)
        shown(pg, ".qfoot .qmine")
        pg.wait_for_timeout(1500)                 # and whatever it loads again has been
        shown(pg, ".qfoot .qmine")
        ok(pg.evaluate(SAID, ".qfoot .qmine .qwho > span:last-child") == "Ben Reader", "the offer in their own name")
        ok(pg.evaluate("() => (document.querySelector('.qfoot .qmine .qinit') || {}).textContent") == "B", "a letter where the account has no picture")
        pg.click(".qfoot .qjoin button[type=submit]")
        until(pg, "document.querySelectorAll('.boardrun > .qtable tbody tr').length === 2 && !!document.querySelector('.qtable tr.you')")
        rows = pg.evaluate(ROWS)
        ok([(r["name"], r["you"]) for r in rows] == [("Ada Reader", False), ("Ben Reader", True)], f"two lines, theirs the second, marked: {rows}")
        ok(rows[1]["pic"] == "letter B" and rows[0]["pic"].startswith("/quiz/board/photo/"), "each with its picture or its letter")
        ok(rows[1]["right"] == rows[0]["right"], "their line has every first answer this browser holds")
        pg.screenshot(path=str(SHOTS / "3-two-lines.png"))

        print("Taken off")
        ben = q("SELECT id FROM user WHERE email = ?", BEN["email"])[0][0]
        ok(q("SELECT COUNT(*) FROM answer WHERE user_id = ?", ben)[0][0] == n32 + n1, "the answers kept for the line, before")
        del asked[:]
        pg.click(".qfoot .qown button")           # Take me off the board, the first of the two
        ok("deletes the answers kept for it" in (pg.evaluate(SAID, ".qfoot .qjoin") or ""), "asked once more, and told what it does")
        ok(pg.evaluate("() => [...document.querySelectorAll('.qfoot .qjoin .qacts button')].map(b => { const c = b.cloneNode(true); c.querySelectorAll('x-ru').forEach(x => x.remove()); return c.textContent.trim(); })") == ["Take me off", "Keep me on"], "by two buttons")
        pg.screenshot(path=str(SHOTS / "4-leaving.png"))
        pg.click(".qfoot .qjoin button.solid")
        until(pg, "document.querySelectorAll('.boardrun > .qtable tbody tr').length === 1 && !!document.querySelector('.qfoot .qjoin h2')")
        ok([r["name"] for r in pg.evaluate(ROWS)] == ["Ada Reader"], "the line is gone from the board")
        ok(q("SELECT COUNT(*) FROM answer WHERE user_id = ?", ben)[0][0] == 0 and q("SELECT since > 0, e < since FROM board WHERE user_id = ?", ben) == [(1, 1)],
           "the answers kept for it deleted, and that it was taken off kept")
        kept = pg.evaluate(KEPT)
        ok(kept["sent"] == {} and "on" not in kept and len(kept["first"]) == n32 + n1, "the browser keeps its own record, and that nothing is sent")
        ok(pg.evaluate(SAID, ".qfoot .qjoin h2") == "Put your results on the board?", "and the reader is offered again")
        ok("POST /quiz/board/leave" in board_asks(asked), "by one request")

        print("Reset my results, for a reader on the board")
        pg.click(".qfoot .qjoin button[type=submit]")                   # put on again
        until(pg, "document.querySelectorAll('.boardrun > .qtable tbody tr').length === 2")
        del asked[:]
        pg.click(".qfoot .qown button:nth-child(2)")
        pg.wait_for_selector(".qfoot .qjoin button.solid")
        said = pg.evaluate(SAID, ".qfoot .qjoin") or ""
        ok("forgets every answer and score this browser keeps" in said and "taken off the board too" in said,
           "asked once more, and told that the line goes with them")
        pg.screenshot(path=str(SHOTS / "6-reset.png"))
        pg.click(".qfoot .qjoin button.solid")
        until(pg, "!localStorage.getItem('ub_quiz') && document.querySelectorAll('.boardrun > .qtable tbody tr').length === 1")
        ok(pg.evaluate(KEPT) is None and not pg.evaluate(SHOWN, ".qfoot"), "the browser keeps nothing of the quiz, and nothing is offered")
        ok([x["name"] for x in lines()] == ["Ada Reader"] and q("SELECT COUNT(*) FROM answer WHERE user_id = ?", ben)[0][0] == 0,
           "the line is off the board, and the answers kept for it deleted")
        ok("POST /quiz/board/leave" in board_asks(asked), "by the same request as taking it off")
        pg.goto(SITE + "/quiz")
        ok(not pg.evaluate("() => [...document.querySelectorAll('.qtoc i.done')].length"), "and no paper is marked as done on /quiz")

        print("Reset my results, in the offer")
        take(pg, 32)
        pg.wait_for_selector(".quizrun .qjoin button[type=submit]")
        ok(pg.evaluate("() => [...document.querySelectorAll('.quizrun .qjoin .qacts button')].map(b => { const c = b.cloneNode(true); c.querySelectorAll('x-ru').forEach(x => x.remove()); return c.textContent.trim(); })") == ["Put me on the board", "Reset my results"], "beside Put me on the board, after a quiz too")
        del asked[:]
        pg.click(".quizrun .qjoin .qacts button:nth-child(2)")
        pg.wait_for_selector(".quizrun .qjoinbox .qjoin p")
        ok("taken off the board" not in (pg.evaluate(SAID, ".quizrun .qjoinbox .qjoin") or "x taken off the board"),
           "says nothing of a board they are not on")
        pg.click(".quizrun .qjoinbox .qjoin button:not(.solid)")       # Keep them
        pg.wait_for_selector(".quizrun .qjoin button[type=submit]")
        ok(len(pg.evaluate(KEPT)["first"]) == n32, "kept, and the offer back, where the reader thinks better of it")
        pg.click(".quizrun .qjoin .qacts button:nth-child(2)")
        pg.wait_for_selector(".quizrun .qjoinbox .qjoin button.solid:only-of-type, .quizrun .qjoinbox .qjoin button.solid")
        pg.click(".quizrun .qjoinbox .qjoin button.solid")
        until(pg, "!localStorage.getItem('ub_quiz')")
        ok(pg.evaluate(KEPT) is None and not pg.evaluate(SHOWN, ".quizrun .qjoinbox"), "forgotten, and the offer gone")
        ok(not [a for a in board_asks(asked) if a.startswith("POST")], f"with nothing sent to the board: {board_asks(asked)}")

        print("With Quiz off")
        ctx2, pg2, asked2 = E.fresh(b, seed="localStorage.setItem('ub_settings', JSON.stringify({quiz: false}));")
        take(pg2, 32)
        ok(not pg2.evaluate(SHOWN, ".qjoinbox") and board_asks(asked2) == [], f"no offer, and nothing asked: {board_asks(asked2)}")
        ok(not pg2.evaluate(SHOWN, ".qtoboard"), "and no link to the board")
        ctx2.close()

        print("A page from before the board was the accounts'")
        st = pg.evaluate("""() => fetch('/quiz/board/join', {method: 'POST', credentials: 'omit',
            headers: {'Content-Type': 'application/json'}, body: JSON.stringify({t: 'a'.repeat(32), n: 'Ganid', a: []})}).then(r => r.status)""")
        ok(st == 401, f"a token and no cookie: {st}")

        print("At a phone's width")
        sign_out(pg)
        ctx3, pg3, _ = E.fresh(b, width=390, height=800)
        board(pg3)
        fit = pg3.evaluate("""() => { const p = document.querySelector('.qpic').getBoundingClientRect(),
            em = parseFloat(getComputedStyle(document.querySelector('.qtable td')).fontSize);
            return {wide: document.documentElement.scrollWidth, win: innerWidth, pic: Math.round(p.width / em * 100) / 100, round: p.width === p.height}; }""")
        ok(fit["wide"] <= fit["win"], f"the board fits its window: {fit}")
        ok(1.5 <= fit["pic"] <= 1.7 and fit["round"], f"the picture sized from the page's text: {fit['pic']} em")
        pg3.screenshot(path=str(SHOTS / "5-phone.png"))
        ctx3.close()

        ok(not E.errors, f"no script error on the way: {E.errors[:3]}")
        ok(len(E.Google.photos) == 1 and "Mozilla" not in E.Google.photos[0],
           f"the picture was asked of Google once, by the server and no page: {E.Google.photos}")
        b.close()
    return 1 if E.fails else 0


if __name__ == "__main__":
    rc = E.main(run)
    print("FAILED: " + "; ".join(E.fails) if E.fails else "all good")
    sys.exit(rc)
