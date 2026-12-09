"""Help, and the tour (templates/help.html, static/help.js, the line at
Settings' foot; Tigran, 2026-11-06): the page in both languages with every
chapter, Help a link on every page with the script to load (the ? in the
header until 2026-12-03, GitHub issue 8), the drawings one source, the tour
built by script alone, and what the offline copy keeps.
"""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import sqlite3
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
DB = ROOT / "var" / "ub.db"
TEMPLATES = ROOT / "ubsite" / "templates"
STATIC = ROOT / "ubsite" / "static"
HELP_JS = (STATIC / "help.js").read_text(encoding="utf-8")
CHROME = (TEMPLATES / "_chrome.html").read_text(encoding="utf-8")
CHAPTERS = ["text", "index", "moving", "search", "meaning", "listening", "notes", "translations", "settings", "account",
            "offline", "quiz", "chart", "russian", "keys", "about"]


class Static(unittest.TestCase):
    def test_help_is_a_line_at_settings_foot_with_its_script(self):
        """The dialog's last line since 2026-12-03 (Tigran, GitHub issue 8: "The
        first one to go should always be Help. In fact, I doubt that it
        deserves any space on that panel at all"), each item a link, so that
        it goes somewhere where no script takes it; a <details> at the
        header's corner from 2026-11-10 until then, and a link to /help alone
        before."""
        base = (TEMPLATES / "base.html").read_text(encoding="utf-8")
        head, _, _ = base.partition("</dialog>")
        dlg = head[head.index('<dialog class="settings"'):]
        self.assertRegex(dlg, r'<p class="helpline" data-src="\{\{ asset\(\'help\.js\'\) \}\}" data-repo="\{\{ repo \}\}"'
                              r' data-log="\{\{ changelog \}\}"><a href="/help">')
        line = dlg[dlg.index('<p class="helpline"'):]
        # What's new? goes to the whole changelog on GitHub where no dialog is
        # drawn (the page /changelog until 2026-12-04).
        self.assertEqual(re.findall(r'<a (?:class="\w+" )?href="([^"]+)"', line), ["/help", "{{ changelog }}", "/help#about"])
        # After the line that says where the settings are kept, and the last
        # thing in the dialog's form.
        self.assertLess(dlg.index('<p class="kept">'), dlg.index('<p class="helpline"'))
        self.assertTrue(line.endswith("</a></p>\n  </form>\n"), line[-60:])
        self.assertEqual(base.count('class="helpline"'), 1)
        # Not in the header, nor a menu anywhere.
        self.assertNotIn('class="help"', base)
        self.assertNotIn("helpitems", base)
        self.assertNotIn("help_svg", base + CHROME + (TEMPLATES / "help.html").read_text(encoding="utf-8"))
        # And in the footer, which the home page shows: with scripts off there
        # is no gear, and so no Settings.
        foot = base[base.index("\n<footer>"):base.index("</footer>")]
        self.assertIn("""<a href="/help">{{ t('Help') }}</a>.""", foot)
        self.assertNotRegex(foot, r'href="[^"]*changelog', "no changelog in the footer since 2026-12-04")
        # The header's corner is a reader's account, a menu, the last thing in
        # the controls' box, the box last in the header, so that on a phone the
        # controls wrap as one (ub.css .ctl); hidden where the host has none
        # (Tigran, 2026-11-18; tests/test_account.py).
        self.assertRegex(head, r'</details>\n  \{#-[^#]*#\}\n  \{#-[^#]*#\}\n  <details class="acctmenu" data-src="\{\{ asset\(\'account\.js\'\) \}\}" hidden>\n'
                               r'    <summary \{\{ ta\(\'aria-label\', \'Account\'\) \}\}[^\n]*</summary>\n'
                               r'    <div class="acctitems">\n      \{\{ acct\(\) \}\}\n    </div>\n  </details>\n'
                               r'  <script>window\.ubMe && window\.ubMe\(\);</script>\n  </div>\n</header>')
        self.assertLess(head.index('<div class="ctl">'), head.index('<button class="gear"'))
        # No nav in the header since the same day.  The theme's half-disc went
        # with it and is back since 2026-11-18 (Tigran), beside the gear and
        # before full screen (2026-11-21) and the language, a button drawn as
        # the gear is and, like it, hidden until ub.js runs; named in both
        # languages.
        top = head[head.index('<header class="top">'):head.index('</header>')]
        self.assertNotIn('<nav', top)
        self.assertRegex(top, r'<button class="theme" type="button" \{\{ ta\(\'aria-label\', \'Light or dark\'\) \}\} '
                              r'\{\{ ta\(\'title\', \'Light or dark\'\) \}\} hidden>\n      \{\{ chrome\.theme_svg\(\) \}\}</button>')
        self.assertLess(top.index('<button class="gear"'), top.index('<button class="theme"'))
        self.assertLess(top.index('<button class="theme"'), top.index('<button class="fscreen"'))
        self.assertLess(top.index('<button class="fscreen"'), top.index('<details class="langmenu"'))
        self.assertNotIn("◐", head)
        js = (ROOT / "ubsite" / "static" / "ub.js").read_text(encoding="utf-8")
        self.assertIn("var themeBtn = document.querySelector('.top .theme');", js)
        self.assertIn("window.ubSettings.set('theme', dark ? 'light' : 'dark');", js)
        self.assertEqual(js.count("themeBtn"), 4)
        self.assertLess(head.index('<details class="langmenu"'), head.index('<details class="acctmenu"'))
        # What the line does (ub.js): the tour's script from its data-src,
        # and Settings shut before What's new? or About opens.
        self.assertIn("var helpLink = document.querySelector('dialog.settings .helpline'), tourDue = false;", js)
        self.assertIn("shutSet = function () { ev.preventDefault(); if (setDlg && setDlg.open) setDlg.close(); };", js)
        # One dialog in the shell: offline/pages.py cut() takes the first </dialog>.
        self.assertEqual(base.count("<dialog"), 1)

    def test_tour_is_built_by_script_alone(self):
        for path in TEMPLATES.glob("*.html"):
            self.assertNotIn("tour-card", path.read_text(encoding="utf-8"), path.name)
        css = (STATIC / "ub.css").read_text(encoding="utf-8")
        self.assertIn(".tour-shield, .tour-ring, .tour-card", css[css.index("@media print"):])

    def test_steps_are_keyed_by_name_and_the_page_shows_them(self):
        steps = re.findall(r"\{ k: '(\w+)'", HELP_JS)
        # "touch", on a touch screen alone, since 2026-12-09: what Gestures and
        # E-ink screen give, which no reader could guess (Tigran: "How would
        # a user know without reading the source code?").
        self.assertEqual(steps, ["welcome", "chips", "cited", "search", "contents", "transport", "runhead",
                                 "listen", "notes", "gear", "touch", "help"])
        self.assertIn("return matchMedia('(any-pointer: coarse)').matches ? lit('.top .gear') : null; } },", HELP_JS)
        page = (TEMPLATES / "help.html").read_text(encoding="utf-8")
        for k in re.findall(r"showme\('(\w+)'\)", page):
            self.assertIn(k, steps)
        for ch in re.findall(r"ch: '(\w+)'", HELP_JS):
            self.assertIn(ch, CHAPTERS)

    def test_script_names_its_words_as_literals(self):
        from ubsite import l10n
        keys = l10n.script_keys([HELP_JS])
        for k in ("tour:welcome", "tour:chips", "tour:help:title", "Skip the tour", "Open the book", "{a} of {b}|tour"):
            self.assertIn(k, keys)
        for k in keys:
            l10n.tr(k, **{s: 1 for s in re.findall(r"\{(\w+)", k)}) if "{" in k else l10n.tr(k) if not k.startswith("tour:welcome") else None
        self.assertNotIn('T("', HELP_JS)

    def test_player_icons_are_one_source(self):
        listen = (STATIC / "listen.js").read_text(encoding="utf-8")
        m = re.search(r"var ICON = \{(.*?)\};", listen, re.S)
        theirs = dict(re.findall(r"(\w+): '([^']+)'", m.group(1)))
        ours = dict(re.findall(r"'(\w+)': '([^']+)'", re.search(r"player_paths = \{(.*?)\}", CHROME, re.S).group(1)))
        self.assertEqual(ours, theirs)
        keep = re.search(r"none: '<svg[^>]*><path d=\"([^\"]+)\"", listen).group(1)
        self.assertIn(f'd="{keep}"', CHROME)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_the_players_screen_is_one_drawing(self):
        """The time left on a phone's bar, as a watch's screen shows it
        (2026-11-21): listen.js lcd() draws it, and _chrome.html lcd_svg for
        Help's picture of the bar, the same for every time; and what is lit
        reads as the time."""
        listen = (STATIC / "listen.js").read_text(encoding="utf-8")
        fn = re.search(r"  var SEG = \{[\s\S]*?\n  function lcd\(c\) \{[\s\S]*?\n  \}\n", listen)[0]
        times = ["0:01", "4:06", "9:59", "10:00", "38:27", "59:59", "1:00:00", "1:09:08", "12:34:56"]
        js = fn + "\nconsole.log(JSON.stringify(" + json.dumps(times) + ".map(lcd)));"
        theirs = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
        from ubsite import app
        macro = app.T.env.get_template("_chrome.html").module.lcd_svg
        lit = dict(zip(re.findall(r"'(\w+)'", re.search(r"var LIT = \[(.*?)\];", listen)[1]), "0123456789"))
        for t, svg in zip(times, theirs):
            with self.subTest(t=t):
                self.assertEqual(str(macro(t)), svg)
                read = ""
                for cell in re.findall(r'<g transform="translate[^>]*>(.*?)</g>|(<rect class="on"[^>]*y="4.7")', svg):
                    if cell[1]:
                        read += ":"
                    else:
                        on = "".join(re.findall(r'data-s="(\w)" class="on"', cell[0]))
                        # Named by an attribute, never a class: `.a` is the
                        # index's entries, hidden with the index folded.
                        self.assertNotIn('class="a', cell[0])
                        read += lit.get(on, " ") if on else " "
                self.assertEqual(read.strip(), t)
                # Under ten minutes a first digit all unlit, so the screen keeps its width.
                self.assertEqual(svg.count("<polygon"), 7 * sum(c.isdigit() for c in t) + (7 if len(t) == 4 else 0))

    def test_the_offline_copy_keeps_it(self):
        from offline import pack
        from ubsite import app
        self.assertIn("help.js", pack.ASSETS)
        self.assertIn("help.js", app.L10N_SCRIPTS)
        core = (STATIC / "offline-core.js").read_text(encoding="utf-8")
        self.assertIn("if (path === '/help') return { res: away(sh, T('The Help page is read online.')) };", core)
        pages = (ROOT / "offline" / "pages.py").read_text(encoding="utf-8")
        self.assertIn('"/help"', pages)

    def test_fonts_excuse_the_arrows_the_keys_draw(self):
        from build import fonts
        self.assertIn("←", fonts.ELSEWHERE)
        self.assertIn("→", fonts.ELSEWHERE)

    def test_integration_names_help_among_the_controls_that_stay(self):
        text = (ROOT / "INTEGRATION.md").read_text(encoding="utf-8")
        self.assertIn("Help", text[text.index("The reader's own controls stay"):][:300])


@unittest.skipUnless(DB.exists(), "var/ub.db has not been built")
class Pages(unittest.TestCase):
    def test_help_page_has_every_chapter_and_its_examples(self):
        from test_appendix_pages import get
        status, _, body = get("/help")
        self.assertEqual(status, 200)
        for ch in CHAPTERS:
            self.assertIn(f'<section id="{ch}">', body)
        self.assertIn("<title>Help</title>", body)     # English alone here; test_l10n holds the Russian
        self.assertIn('class="pill solid tourstart"', body)
        self.assertIn('data-tour="chips"', body)
        # The examples are the site's own markup on 11:7.
        self.assertIn('<ul class="chips">', body)
        self.assertIn('<aside class="blanket">', body)
        self.assertIn('data-k="1955"', body)
        self.assertIn('data-k="st"', body)
        self.assertIn('<aside class="note" id="fn11_7_3_0">', body)
        self.assertIn('<nav class="transport"', body)
        self.assertIn('<div class="player"', body)
        # Its buttons in the bar's order, the section's around the paragraph's
        # (listen.js makeBar, 2026-11-23), in both rows' pictures.
        order = re.findall(r'<button type="button" class="(sprev|prev|toggle|next|snext)"', body)
        self.assertEqual(order, ["sprev", "prev", "toggle", "next", "snext"] * 2)
        # The cloud in its states until it left the header (2026-11-17).
        self.assertNotIn('<path class="cloud"', body)
        self.assertIn('/static/help.js?v=', body)
        # Help's line is on this page too, and on the text's.
        self.assertIn('<p class="helpline" data-src=', body)
        self.assertNotIn("tour-card", body)

    def test_every_page_carries_helps_line_and_its_script(self):
        from test_appendix_pages import get
        from ubsite.app import CHANGELOG, REPO
        for path in ("/", "/101:4", "/i/humor", "/quiz", "/nothing"):
            body = get(path)[2]
            self.assertRegex(body, r'<p class="helpline" data-src="/static/help\.js\?v=\w+" data-repo="'
                                   + re.escape(REPO) + r'" data-log="' + re.escape(CHANGELOG) + r'"><a href="/help">', path)
            line = body[body.index('<p class="helpline"'):body.index("</dialog>")]
            for item in ('<a href="/help">', f'<a class="whatsnew" href="{CHANGELOG}" rel="noopener">',
                         '<a class="about" href="/help#about">'):
                self.assertIn(item, line, path)
            header = body[body.index('<header class="top">'):body.index("</header>")]
            self.assertNotIn('class="help"', header, path)
            self.assertNotIn("/help", header, path)

    def test_help_is_a_misc_page_of_the_copy(self):
        from offline import pages
        con = sqlite3.connect(DB)
        self.assertIn("/help", pages.universe(con)["misc"])

    def test_stats_count_it_as_its_own_kind(self):
        from ubsite import stats
        self.assertEqual(stats.page_kind("/help"), ("help", ""))
        self.assertIn("help", stats.KIND_LABEL)


if __name__ == "__main__":
    unittest.main()
