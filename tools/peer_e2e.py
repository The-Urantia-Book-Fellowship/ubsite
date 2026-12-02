"""One account at both addresses, in Chrome (ubsite/peer.py; Tigran,
2026-11-30 and 2026-12-01): the site twice on this machine, each with accounts
of its own in a temporary directory and one stand-in for Google, the second
asking the first as the host at home asks the main site, by its own command
(`python -m ubsite.peer run`, which a timer runs there and this runs by hand).

    .venv/bin/python tools/peer_e2e.py
    .venv/bin/python tools/peer_e2e.py --by-hand [SECONDS]   the two sites left running, to try in a browser

A reader signs in at the second address and keeps something; after an
exchange she signs in at the first with no terms to tick, and it is there.
What she changes at either is at the other; of two changes to one thing the
later stands; and deleting the account at one address signs her out at the
other, where nothing of it is left.  The quiz's board is one: her results,
put on it at the second address, are on the first's as the answer goes, her
row marked as hers there; taken off at the first, they are off the second's
when she next looks.  No page of either site asks the other anything: every
request a browser makes is to the address it is at.

By hand (--by-hand): the same two sites and the stand-in, left running until
stopped, their accounts in var/peer/try/, made anew at each start, and the
second's timer every five minutes as on the hosts, or every SECONDS; each of
its turns that had anything to say is printed.  What is seen sooner than that
is the sites' own asking: the second asks the first before it answers a
browser that asks, and tells it what a reader wrote there (peer.turn()).  Signing in is
the stand-in's, at once and always as the one reader, Ada: no Google account
is asked for.  The two addresses are both `localhost`, and a browser keeps
one set of cookies for that name whatever the port: so each address in a
browser of its own, an Incognito window and a Guest window, as two sites
with two names would be kept apart.
"""

from __future__ import annotations

import http.server
import io
import json
import os
import pathlib
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import contextlib  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402

import account_e2e as E  # noqa: E402
import follow_e2e as F  # noqa: E402
import quiz_e2e as Q  # noqa: E402

ROOT = E.ROOT
FIRST, SECOND = "http://localhost:8146", "http://localhost:8147"      # the one that answers, the one that asks
ok, until = E.ok, E.until


class Google(E.Google):
    """The stand-in, for either site: it is told which by where the reader
    is to come back to."""

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        back = urllib.parse.parse_qs(body.decode()).get("redirect_uri", [""])[0]
        for site in (FIRST, SECOND):
            if back == site + "/account/callback":
                E.SITE = site
        self.rfile = io.BytesIO(body)
        super().do_POST()


def accounts(db: pathlib.Path) -> list[tuple]:
    if not db.exists():
        return []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return con.execute("SELECT subject, made, link, (SELECT COUNT(*) FROM session s WHERE s.user_id = user.id) FROM user").fetchall()
    finally:
        con.close()


def run(tmp: pathlib.Path, exchange) -> int:
    first, second = tmp / "first" / "user.db", tmp / "second" / "user.db"
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
        at2, at1 = F.Device(b, {}), F.Device(b, {})

        print("an account made at the second address")
        at2.pg.goto(SECOND + "/101:4")
        at2.sign_in(new=True)
        until(at2.pg, "!!localStorage.getItem('ub_sync')")
        F.settings(at2.pg)
        at2.pg.check('dialog.settings input[name="theme"][value="dark"]', force=True)
        at2.pg.keyboard.press("Escape")
        at2.bookmark("101:4.3")
        until(at2.pg, "JSON.parse(localStorage.getItem('ub_sync')).n >= 2", 9000)
        ok(F.items(second).get(("set", "theme")) == "dark" and ("mark", "101:4.3") in F.items(second), "kept at the second address")
        # Told to the first as each answer went, with no timer's turn between.
        for _ in range(40):
            if len(accounts(first)) == 1 and ("mark", "101:4.3") in F.items(first):
                break
            time.sleep(0.25)
        ok(len(accounts(first)) == 1 and accounts(first)[0][:2] == accounts(second)[0][:2], "the account is at the first address, made when it was")
        ok(F.items(first).get(("set", "theme")) == "dark" and ("mark", "101:4.3") in F.items(first), "with what it keeps, told at once")
        ok(exchange() == "", "and the timer's turn has nothing left to say")

        print("signing in at the first address: no terms to tick, and what she keeps is there")
        at1.pg.goto(FIRST + "/101:4")
        at1.sign_in(new=False)
        until(at1.pg, "!!localStorage.getItem('ub_sync')")
        ok("/account/welcome" not in " ".join(at1.asked), "no page of terms was shown")
        until(at1.pg, "document.documentElement.dataset.theme === 'dark'")
        k = at1.kept()
        ok(k["set"].get("theme") == "dark" and k["marks"] == ["101:4.3"], f"her theme and her bookmark, at the first address: {k['set']} {k['marks']}")
        ok(at1.pg.evaluate("document.querySelector('p.t[id=\"101:4.3\"]').classList.contains('bmk')"), "and its ribbon in the margin")

        print("a change at the first address reaches the second, and a removal")
        at1.bookmark("101:4.5")
        at1.bookmark("101:4.3")                                           # taken off
        until(at1.pg, "JSON.parse(localStorage.getItem('ub_marks')).length === 1")
        at1.pg.goto(FIRST + "/101:5")                                      # leaving the page sends what changed
        until(at1.pg, "!!localStorage.getItem('ub_sync')")
        for _ in range(40):
            if ("mark", "101:4.5") in F.items(first) and F.items(first).get(("mark", "101:4.3"), 1) is None:
                break
            time.sleep(0.25)
        time.sleep(3.2)                                                    # longer ago than the second host takes for fresh
        at2.later()                                                        # the reader asks there, and its host asks the first
        until(at2.pg, "JSON.stringify(JSON.parse(localStorage.getItem('ub_marks')).map(m => m.ref)) === '[\"101:4.5\"]'", 9000)
        ok(at2.kept()["marks"] == ["101:4.5"], f"the second address's browser has the one bookmark: {at2.kept()['marks']}")

        print("of two changes to one thing before an exchange, the later stands")
        F.settings(at1.pg)
        at1.pg.check('dialog.settings input[name="theme"][value="light"]', force=True)
        at1.pg.keyboard.press("Escape")
        until(at1.pg, "JSON.parse(localStorage.getItem('ub_sync')).base.set.theme === 'light'", 9000)
        time.sleep(1.1)
        F.settings(at2.pg)
        at2.pg.check('dialog.settings input[name="theme"][value="system"]', force=True)    # back at its default, a second later
        at2.pg.keyboard.press("Escape")
        until(at2.pg, "JSON.parse(localStorage.getItem('ub_sync')).base.set.theme !== 'dark'", 9000)
        for _ in range(40):                                                # the second's own turn, as its answer went
            if F.items(first).get(("set", "theme"), "none") is None:
                break
            time.sleep(0.25)
        both = (F.items(first).get(("set", "theme"), "none"), F.items(second).get(("set", "theme"), "none"))
        ok(both == (None, None), f"the later, the default, on both hosts: {both}")
        at1.later()
        until(at1.pg, "!JSON.parse(localStorage.getItem('ub_settings')).theme", 9000)
        ok("theme" not in at1.kept()["set"], f"and in the browser whose change was the earlier: {at1.kept()['set']}")

        print("the quiz's board is one at both addresses")

        def lines(base: str) -> list:
            with urllib.request.urlopen(base + "/quiz/board/lines", timeout=5) as r:
                return json.loads(r.read())["lines"]

        def answers(db: pathlib.Path) -> int:
            con = sqlite3.connect(db)
            try:
                return con.execute("SELECT COUNT(*) FROM answer").fetchone()[0]
            finally:
                con.close()
        n = Q.take(at2.pg, 32, base=SECOND)
        at2.pg.wait_for_selector(".qjoin button.solid")                    # signed in, and not on the board: the offer
        at2.pg.click(".qjoin button.solid")
        at2.pg.wait_for_selector(".qplace")
        on = lines(SECOND)
        ok(len(on) == 1 and {k: on[0][k] for k in ("name", "right", "answered", "papers")}
           == {"name": E.ADA["name"], "right": n, "answered": n, "papers": 1}, f"put on at the second address: {on}")
        for _ in range(40):                                                # told to the first as the answer went
            if lines(FIRST):
                break
            time.sleep(0.25)
        ok(lines(FIRST) == lines(SECOND), f"and on the first's board, the same line: {lines(FIRST)}")
        at1.pg.goto(FIRST + "/quiz/board")
        until(at1.pg, "!!document.querySelector('.qtable tr.you')")
        ok(at1.pg.evaluate("() => document.querySelector('.qtable tr.you .qwho > span:last-child').textContent") == E.ADA["name"],
           "her row marked as hers at the first address, where she never put it on")
        ok(at1.pg.evaluate("() => { const p = document.querySelector('.qtable tr.you img.qpic'); return !!p && p.complete && p.naturalWidth > 0; }"),
           "with her picture, from that site's own copy")
        at1.pg.click(".qfoot .qown button")                                 # Take me off the board, there
        at1.pg.click(".qfoot .qjoin button.solid")
        until(at1.pg, "!document.querySelector('.boardrun > .qtable')")
        ok(lines(FIRST) == [] and answers(first) == 0, "taken off at the first address: gone, and the answers kept for it")
        time.sleep(3.2)                                                    # longer ago than the second host takes for fresh
        at2.pg.goto(SECOND + "/quiz/board")                                # she looks there: its host asks the first
        until(at2.pg, "!!document.querySelector('.qfoot .qjoin h2')", 9000)
        ok(not at2.pg.evaluate("() => !!document.querySelector('.boardrun > .qtable')") and answers(second) == 0,
           "off the second's board when she next looks, the answers gone there too")
        ok(at2.pg.evaluate(Q.SAID, ".qfoot .qjoin h2") == "Put your results on the board?", "and she is offered again")

        print("no page asked the other address anything")
        ok(not [a for a in at1.asked if SECOND in a], "the first address's pages")
        ok(not [a for a in at2.asked if FIRST in a], "the second address's pages")

        print("deleted at the first address: signed out at the second, and nothing of it left")
        pg = at1.pg
        if not pg.evaluate("() => document.querySelector('.top .acctmenu').open"):
            pg.click(".top .acctmenu > summary")
        until(pg, "document.querySelector('.top .acctmenu .acct').dataset.state === 'in'")
        pg.click(".top .acctmenu .acct-del")                               # asked, and answered yes
        until(pg, "!localStorage.getItem('ub_who')")
        ok(accounts(first) == [], "gone from the first address")
        ok(len(accounts(second)) == 1, "still at the second, until its reader asks there or its timer's turn comes")
        time.sleep(3.2)
        at2.later()                                                        # asks: its host asks the first, and is told
        until(at2.pg, "!localStorage.getItem('ub_who')", 9000)
        ok(at2.pg.evaluate("!localStorage.getItem('ub_who')"), "its browser there, asking, is signed out")
        ok(accounts(second) == [], "gone from the second address")
        blob = b"".join(x.read_bytes() for x in second.parent.iterdir() if x.name.startswith("user.db"))
        ok(E.ADA["email"].encode() not in blob and E.ADA["sub"].encode() not in blob, "its bytes too")
        ok(exchange() == "", "and the timer's turn has nothing left to say")
        ok(not E.errors, f"no script errors ({E.errors})")
        b.close()
    return 1 if E.fails else 0


@contextlib.contextmanager
def sites(tmp: pathlib.Path, loud: bool = True):
    """The two sites and the stand-in for Google, started, their accounts
    and settings under `tmp`: yields the second host's turn of the exchange,
    as its timer would run it, a function that returns what it said."""
    secret = secrets.token_urlsafe(40)
    envs, servers = {}, []
    google = http.server.ThreadingHTTPServer(("127.0.0.1", int(E.GOOGLE.rsplit(":", 1)[1])), Google)
    threading.Thread(target=google.serve_forever, daemon=True).start()
    try:
        for name, site, ask in (("first", FIRST, ""), ("second", SECOND, FIRST)):
            (tmp / name).mkdir()
            conf = tmp / name / "account.toml"
            conf.write_text(f'origin = "{site}"\n[google]\nclient_id = "{E.CLIENT}"\nclient_secret = "e2e-secret"\n'
                            f'auth_uri = "{E.GOOGLE}/auth"\ntoken_uri = "{E.GOOGLE}/token"\nissuers = ["{E.GOOGLE}"]\n'
                            f'pictures = "{E.GOOGLE}/photo/[a-z]+"\n\n[peer]\nsecret = "{secret}"\n'
                            + (f'ask = "{ask}"\n' if ask else ""), encoding="utf-8")
            envs[name] = dict(os.environ, UB_VISITS="off", UB_MEANING="off", UB_ACCOUNT_CONF=str(conf),
                              UB_USER_DB=str(tmp / name / "user.db"))
            servers.append(subprocess.Popen([str(ROOT / ".venv" / "bin" / "python"), "-c", E.SERVE,
                                             str(ROOT / "var" / "no-offline-copy"), site.rsplit(":", 1)[1]],
                                            cwd=ROOT, env=envs[name]))
        for site in (FIRST, SECOND):
            for _ in range(100):
                try:
                    urllib.request.urlopen(site + "/healthz", timeout=1)
                    break
                except OSError:
                    time.sleep(0.2)

        def exchange() -> str:
            r = subprocess.run([str(ROOT / ".venv" / "bin" / "python"), "-m", "ubsite.peer", "run"], cwd=ROOT,
                               env=envs["second"], capture_output=True, text=True)
            if loud:
                ok(r.returncode == 0 and not r.stderr, f"the exchange ran ({r.returncode}, {r.stderr.strip()!r})")
            return (r.stdout + r.stderr).strip()

        yield exchange
    finally:
        for s in servers:
            s.terminate()
            s.wait()
        google.shutdown()


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        with sites(pathlib.Path(d)) as exchange:
            return run(pathlib.Path(d), exchange)


def by_hand(every: int = 300) -> int:
    """The two sites left running, for a browser: until stopped.  The timer's
    turn every five minutes, as on the hosts, unless another number of
    seconds is given: what a reader sees sooner is the sites' own asking."""
    tmp = ROOT / "var" / "peer" / "try"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, mode=0o700)

    def stop(*_):                            # however it is stopped, the two sites go with it
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    with sites(tmp, loud=False) as exchange:
        print(f"the first address, which answers:  {FIRST}\nthe second, which asks the first:  {SECOND}\n"
              f"the timer's turn every {every} seconds; a line here where one had anything to say", flush=True)
        try:
            while True:
                said = exchange()
                if said:
                    print(said, flush=True)
                time.sleep(every)
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--by-hand"]:
        sys.exit(by_hand(*map(int, sys.argv[2:3])))
    rc = main()
    print("FAILED: " + "; ".join(E.fails) if E.fails else "all good")
    sys.exit(rc)
