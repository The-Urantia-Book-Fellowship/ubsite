"""Privacy and Terms (templates/privacy.html, terms.html; Tigran, 2026-11-18,
with accounts): two pages of the server's and of the offline copy, in both
languages, linked from the footer of every page, which they show as the home
page does.  Each says when it last changed, the same day in each language.
"""

from __future__ import annotations

import pathlib
import re
import sqlite3
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
DB = ROOT / "var" / "ub.db"

from test_appendix_pages import get  # noqa: E402
from ubsite import app as site, l10n  # noqa: E402

PAGES = {"/privacy": ("Privacy", "privacy:lead"), "/terms": ("Terms of use", "terms:lead")}
# When each last changed, as its lead says it: moved with the page's words.
CHANGED = {"privacy:lead": "2026-12-04", "terms:lead": "2026-12-04"}


class Words(unittest.TestCase):
    def test_each_says_when_it_changed_in_both_languages(self):
        for key, iso in CHANGED.items():
            day, entry = l10n.date(iso), l10n.tr(key)
            with self.subTest(key=key):
                self.assertIn(str(day["en"]), str(entry["en"]))
                self.assertIn(str(day["ru"]), str(entry["ru"]))

    def test_privacy_says_where_signing_in_is_offered_and_what_then_leaves_the_browser(self):
        """Held to settings.py: the hosts the page names as having accounts
        and as having none are the hosts that do and do not; and what it says
        is kept with an account is what follows one (account.py KINDS)."""
        from ubsite import account, settings
        first, browser = (str(l10n.tr(k)["en"]) for k in ("privacy:account:1", "privacy:browser"))
        live = [h for h in settings.ACCOUNT_HOSTS if h != "localhost"]
        self.assertEqual(live, ["ubsite.sigmaai.au", "ubsite.ddns.net"])
        # Both addresses the page names (privacy:who) offer it, each its own accounts.
        who = str(l10n.tr("privacy:who", mail="contact@example.com")["en"])
        for host in live:
            self.assertIn(host, who)
        self.assertIn("offered at both addresses", first)
        self.assertNotIn("has no accounts", first)
        self.assertNotIn("being added", first)
        self.assertNotIn("each keeps its own", first)
        self.assertNotIn("nothing is passed", who)
        self.assertIn("not sent to the server, unless you sign in: your settings, the place you last read and your "
                      "bookmarks are then kept with your account too", browser)
        self.assertEqual(account.KINDS, ("set", "place", "mark"))
        for k in ("privacy:account:1", "privacy:browser"):
            self.assertTrue(str(l10n.tr(k)["ru"]).strip())

    def test_privacy_says_what_the_quizs_board_shows_and_keeps(self):
        """A line is an account's, under the name and picture Google gives
        it (ubsite/board.py; Tigran, 2026-12-02).  Held to the code: the board
        is kept with the accounts and passed between the hosts with them
        (peer.TABLES), an account deleted takes its line (account.remove_in),
        a line taken off has its answers deleted (board.leave), and nothing
        of the quiz follows an account but by the board (account.KINDS)."""
        import inspect
        from ubsite import account, board, peer
        said, browser, two, three, terms = (str(l10n.tr(k)["en"]) for k in (
            "privacy:board", "privacy:browser", "privacy:account:2", "privacy:account:3", "terms:board"))
        self.assertIn("for readers who are signed in, and only if you ask", said)
        self.assertIn("shows everyone the name and picture of your Google account", said)
        self.assertIn("passed between the site’s two servers as the account is", said)
        self.assertTrue({"board", "answer"} <= set(peer.TABLES))
        self.assertIn("your line goes and those answers are deleted", said)
        self.assertIn('"DELETE FROM answer WHERE user_id = ?"', inspect.getsource(board.Board.leave))
        self.assertIn("that the line was taken off, and when, stays with the account", said)
        self.assertIn("Deleting your account deletes them too", said)
        gone = inspect.getsource(account.Accounts.remove_in)
        self.assertIn('("answer", "user_id")', gone)
        self.assertIn('("board", "user_id")', gone)
        self.assertIn(f"up to {account.KEEP_DAYS + 1} days more", said)
        self.assertIn("Your answers in the quiz stay in the browser unless you put your results on the quiz’s board", browser)
        self.assertEqual(account.KINDS, ("set", "place", "mark"))
        self.assertIn("to everyone beside your results if you put them on the quiz’s board: no page of the site loads it from Google", two)
        self.assertIn("only your name and picture are shown to others, on the quiz’s board, and only if you put your results there", three)
        self.assertIn("shows the name and picture of your Google account, and is seen by everyone", terms)
        self.assertIn("may be hidden", terms)
        for k in ("privacy:board", "privacy:browser", "privacy:account:2", "privacy:account:3", "terms:board", "quiz:offer",
                  "quiz:kept", "quiz:leave", "quiz:board"):
            self.assertTrue(str(l10n.tr(k)["ru"]).strip(), k)

    def test_privacy_says_what_the_two_servers_pass_to_each_other_and_how_an_account_is_deleted(self):
        """One account at both addresses (ubsite/peer.py; Tigran, 2026-12-01).
        Held to the code: how often the two exchange is the asking host's
        timer, and how long a deletion's note is kept is account.GONE_KEEP,
        which is longer than a copy made for safekeeping lives."""
        from ubsite import account
        who, first, last = (l10n.tr(k, mail="contact@example.com") for k in ("privacy:who", "privacy:account:1", "privacy:account:5"))
        timer = (ROOT / "deploy" / "ubsite-peer.timer").read_text(encoding="utf-8")
        self.assertIn("OnCalendar=*:02/5\n", timer)
        self.assertIn("with one exception: the accounts of readers who sign in, and with them the quiz’s board, "
                      "which the two servers pass to each other", str(who["en"]))
        self.assertIn("An account is the same at both addresses: the two servers pass it to each other, with what it keeps, "
                      "over an encrypted connection, at least every five minutes", str(first["en"]))
        self.assertIn("не реже чем каждые пять минут", str(first["ru"]))
        days = account.GONE_KEEP // (86400 * 1000)
        self.assertEqual(days, 35)
        self.assertGreater(days, account.KEEP_DAYS + 1)
        self.assertIn("deleted at once from the server of the address you are at, and from the other as the two next "
                      "exchange, ordinarily within five minutes", str(last["en"]))
        self.assertIn(f"kept until {days} days after both servers have removed it: a fingerprint", str(last["en"]))
        self.assertIn(f"хранится {days} дней после того, как её удалили оба сервера", str(last["ru"]))
        self.assertIn(f"deleted within {account.KEEP_DAYS + 1} days", str(last["en"]))
        # The exchange is over TLS or not at all: the other host's origin is https (account.RE_ORIGIN, peer.wire()).
        self.assertIsNone(account.RE_ORIGIN.fullmatch("http://ubsite.sigmaai.au"))
        help_ = l10n.tr("help:account:1")
        self.assertIn("It is one account at both of the site’s addresses, ubsite.sigmaai.au and ubsite.ddns.net", str(help_["en"]))
        self.assertIn("Это одна учётная запись на обоих адресах сайта", str(help_["ru"]))
        # At once, where a reader asks: the menu opened is a browser asking its host, which asks the other first (peer.turn()).
        self.assertIn("within five minutes, and at once when you open your account’s menu there", str(help_["en"]))
        self.assertIn("а если открыть там меню учётной записи — сразу", str(help_["ru"]))

    def test_the_footer_links_them_in_every_page(self):
        base = (ROOT / "ubsite" / "templates" / "base.html").read_text(encoding="utf-8")
        footer = base[base.index("<footer>"):base.index("</footer>")]
        self.assertIn("<a href=\"/privacy\">{{ t('Privacy') }}</a>", footer)
        self.assertIn("<a href=\"/terms\">{{ t('Terms') }}</a>", footer)

    def test_the_offline_copy_keeps_them_and_an_older_one_says_so(self):
        pages = (ROOT / "offline" / "pages.py").read_text(encoding="utf-8")
        self.assertIn('"/privacy", "/terms"', pages)
        core = (ROOT / "ubsite" / "static" / "offline-core.js").read_text(encoding="utf-8")
        self.assertIn("if (path === '/privacy' || path === '/terms') return { res: away(sh, T('This page is read online.')) };",
                      core)


@unittest.skipUnless(DB.exists(), "var/ub.db not built")
class Pages(unittest.TestCase):
    def test_each_is_a_page_in_both_languages_with_the_footer(self):
        for url, (title, lead) in PAGES.items():
            status, _, body = get(url, raw=True)
            with self.subTest(url=url):
                self.assertEqual(status, 200)
                self.assertIn('<main class="prose legal">', body)
                self.assertRegex(body, r"<title[^>]*>%s</title>" % re.escape(title))
                self.assertIn(f"<h1><x-en>{title}</x-en>", body)
                self.assertIn(str(l10n.tr(lead)["ru"]), body)
                # A word of the catalog for every sentence: none left in one language.
                main = body[body.index("<main"):body.index("</main>")]
                self.assertEqual(main.count("<x-en>"), main.count('<x-ru lang="ru">'))
                bare = re.sub(r"<x-(en|ru)\b.*?</x-\1>", "", main, flags=re.S)
                self.assertNotRegex(re.sub(r"<[^>]+>", "", bare), r"\w")

    def test_whom_to_write_to_is_named_on_both(self):
        for url in PAGES:
            body = get(url)[2]
            with self.subTest(url=url):
                self.assertIn(f'<a href="mailto:{site.CONTACT}">{site.CONTACT}</a>', body)
                self.assertNotIn("{mail}", body)

    def test_the_pages_link_each_other_and_what_they_name(self):
        terms = get("/terms")[2]
        self.assertIn('<a href="/privacy">Privacy</a>', terms)
        self.assertIn('<a href="/api">text API</a>', terms)
        self.assertIn('href="https://creativecommons.org/licenses/by-nc-sa/4.0/"', terms)
        privacy = get("/privacy")[2]
        # The changelog both promise a change is listed in: the file on GitHub,
        # the page /changelog until 2026-12-04.
        for body in (privacy, terms):
            self.assertIn(f'<a href="{site.CHANGELOG}">changelog</a>', body)
            self.assertNotIn('href="/changelog"', body)

    def test_what_privacy_says_of_the_counter_is_what_it_keeps(self):
        """The page names the place database the counter reads, and the
        counter's table has no column for an address."""
        from ubsite import visits
        self.assertIn("dbip", visits.GEOIP.name)
        self.assertIn("DB-IP", get("/privacy")[2])
        con = sqlite3.connect(":memory:")
        con.executescript((ROOT / "ubsite" / "visits.sql").read_text(encoding="utf-8"))
        cols = {r[1] for r in con.execute("PRAGMA table_info(view)")}
        self.assertEqual(cols, {"id", "ts", "day", "visitor", "path", "query", "status", "referrer", "agent_id",
                                "place_id", "lang", "via", "hits"})

    def test_the_copy_holds_them(self):
        from offline import pages
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        misc = pages.universe(con)["misc"]
        for url in PAGES:
            self.assertIn(url, misc)


if __name__ == "__main__":
    unittest.main()
