"""An e-ink screen (GitHub issue 14, 2026-12-09; Tigran's Viwoods AiPaper).

Reduced motion: where the device asks for it, nothing on a page moves by
itself.  His tablet asks, and until that day the site honoured it nowhere:
every step of a fade or of a smooth scroll is a redraw of the whole panel.

Settings' E-ink screen, the device's own: black on white with nothing pale,
no shade under anything, the words of Jesus black with the rest, and nothing
that moves by itself whatever the device asks.  One switch, his choice, and no
fourth Theme, which would follow the account to a phone.

These hold the static facts: what the stylesheet takes away and where its
block stands, that no script scrolls smoothly without asking ub.js first, and
how the switch is declared.  What a browser then draws is for a look in one,
and what the panel shows for a reader's eyes.
"""

import re
import tomllib
import unittest

from test_appendix_pages import ROOT

from ubsite import settings

STATIC = ROOT / "ubsite" / "static"
CSS = (STATIC / "ub.css").read_text()
JS = (STATIC / "ub.js").read_text()

EINK = ':root[data-eink="true"]'


def block(opening: str) -> str:
    """The declarations of the one rule that opens so, at a line's start."""
    start = CSS.index("\n" + opening + " {\n") + len(opening) + 4
    return CSS[start:CSS.index("\n}\n", start)]


def names(decls: str) -> set[str]:
    return set(re.findall(r"(--[\w-]+)\s*:", decls))


class ReducedMotion(unittest.TestCase):
    def test_no_transition_where_it_is_asked(self):
        self.assertIn("@media (prefers-reduced-motion: reduce) {\n"
                      "  *, *::before, *::after { transition: none !important; }\n}", CSS)

    def test_the_one_animation_steps_and_keeps_its_time(self):
        # The note over a link just copied: 1.6 s either way, which is also
        # how long ub.js keeps its words (copySaid).
        self.assertEqual(set(re.findall(r"@keyframes ([\w-]+)", CSS)), {"lnote", "lnote-still"})
        self.assertIn(".lnote.lon { animation: lnote 1.6s ease both; }", CSS)
        self.assertIn("@media (prefers-reduced-motion: reduce) "
                      "{ .lnote.lon { animation: lnote-still 1.6s step-end both; } }", CSS)
        self.assertIn("@keyframes lnote-still { 0%, 99% { opacity: 1; } 100% { opacity: 0; } }", CSS)
        self.assertIn("lnote.textContent = ''; }, 1600);", JS)

    def test_ub_js_says_when_nothing_is_to_move(self):
        self.assertIn("window.ubCalm = function () {\n"
                      "    return document.documentElement.dataset.eink === 'true' || "
                      "matchMedia('(prefers-reduced-motion: reduce)').matches;\n  };", JS)

    def test_no_script_scrolls_smoothly_without_asking(self):
        # Every 'smooth' in a script is the other arm of a question to ubCalm.
        found = 0
        for f in sorted(STATIC.glob("*.js")):
            for n, line in enumerate(f.read_text().splitlines(), 1):
                if "'smooth'" in line or '"smooth"' in line:
                    found += 1
                    self.assertIn("window.ubCalm && window.ubCalm() ? 'instant' : 'smooth'", line, f"{f.name}:{n}")
        self.assertEqual(found, 3)      # listen.js, units.js, and cosmo.js's glide(), which both its scrolls ask

    def test_nothing_waits_for_a_transition_to_end(self):
        # A script that waited would wait for ever where there is none.
        for f in sorted(STATIC.glob("*.js")):
            self.assertNotRegex(f.read_text(), r"transitionend|animationend", f.name)


class TheSwitch(unittest.TestCase):
    def test_one_switch_after_theme_off_until_turned_on(self):
        keys = [s[0] for s in settings.READING]
        self.assertEqual(keys[keys.index("theme") + 1], "eink")
        key, kind, label, default, choices, hint = settings.READING[keys.index("eink")]
        self.assertEqual((kind, label, default, choices), ("switch", "E-ink screen", False, []))
        self.assertTrue(hint)

    def test_it_is_the_devices_own(self):
        # Chosen for a screen: it must not follow the account to a phone.
        self.assertIn("eink", settings.DEVICE)
        self.assertNotIn("eink", settings.followed())
        self.assertNotIn("eink", settings.LATE)

    def test_theme_means_nothing_while_it_is_on(self):
        # Greyed by the dialog's own means (ub.js unmet: String(false) is "false"),
        # and its shortcut in the header not shown.
        self.assertEqual(settings.NEEDS["theme"], ("eink", "false"))
        self.assertIn(EINK + " .top .theme { display: none; }", CSS)

    def test_nor_does_words_of_jesus_in_red(self):
        # Tigran, 2026-12-09, with it on the panel: "should be disabled and
        # greyed out if E-ink is selected".  Black whatever the switch says,
        # as with the switch off.
        self.assertEqual(settings.NEEDS["redletter"], ("eink", "false"))
        self.assertIn(':root[data-redletter="off"] .jesus { color: inherit; }', CSS)
        self.assertIn(EINK + " .jesus { color: inherit; }", CSS)
        self.assertIn("--jesus: #000;", block(EINK))

    def test_said_in_russian(self):
        with open(ROOT / "ubsite" / "ru.toml", "rb") as fh:
            ru = tomllib.load(fh)
        key, kind, label, default, choices, hint = next(s for s in settings.READING if s[0] == "eink")
        self.assertEqual(ru[label], "Экран E-Ink")
        self.assertIn(hint, ru)


class BlackOnWhite(unittest.TestCase):
    def test_white_paper_black_ink_no_shade(self):
        decls = block(EINK)
        self.assertIn("color-scheme: light;", decls)
        for want in ("--paper: #fff;", "--ink: #000;", "--text: #000;", "--link: #000;", "--card: #fff;",
                     "--shade: transparent;"):
            self.assertIn(want, decls)

    def test_it_stands_after_both_dark_blocks_and_sets_all_they_set(self):
        # Of their weight, so the later wins (trap 62); and a colour the dark
        # theme changes and this left alone would be the dark one on a device
        # set dark.
        dark = CSS.index('\n:root[data-theme="dark"] {\n')
        self.assertLess(CSS.index("@media (prefers-color-scheme: dark) {\n  :root:not([data-theme=\"light\"]) {"), dark)
        self.assertLess(dark, CSS.index("\n" + EINK + " {\n"))
        self.assertEqual(names(block(':root[data-theme="dark"]')) - names(block(EINK)), set())

    def test_no_transition_and_the_note_steps_whatever_the_device_asks(self):
        self.assertIn(EINK + " :is(*, *::before, *::after) { transition: none !important; }", CSS)
        self.assertIn(EINK + " .lnote.lon { animation: lnote-still 1.6s step-end both; }", CSS)

    def test_whatever_casts_a_shade_written_outright_is_named(self):
        # A shade through var(--shade) is none here.  One written as a colour
        # must be taken off by name: a new one fails here until it is.
        m = re.search(re.escape(EINK) + r" :is\(((?:[^()]|\([^()]*\))*)\) \{\n  box-shadow: none; border-color: var\(--ink\); \}", CSS)
        self.assertIsNotNone(m)
        named = {re.sub(r"\s+", " ", s).strip() for s in re.split(r",(?![^()]*\))", m[1])}
        casting = set()
        for rule in re.finditer(r"([^{}]+)\{([^{}]*)\}", re.sub(r"(?s)/\*.*?\*/", "", CSS)):
            if re.search(r"box-shadow:[^;]*\d+px \d+px[^;]*rgb\(", rule[2]):
                casting |= {re.sub(r"\s+", " ", s).strip() for s in re.split(r",(?![^()]*\))", rule[1])}
        self.assertEqual(len(casting), 8)
        self.assertEqual(casting, named)

    def test_no_veil(self):
        self.assertIn(EINK + " :is(dialog.settings, .offnews)::backdrop { background: transparent; }", CSS)
        self.assertIn(EINK + " .tour-shield { background: transparent; }", CSS)
        # Every veil there is: a new one fails here until it is taken off.
        self.assertEqual(sorted(set(re.findall(r"(?m)^([\w.-]+)::backdrop \{", CSS))),
                         [".offnews", "dialog.settings"])


class TheStroke(unittest.TestCase):
    """A finger drawn up or down the page turns one screen (his choice, tried
    by finger on the tablet, over two buttons and over a tap that turns).
    tools/eink_e2e.py draws the strokes in Chrome."""

    def test_the_browser_does_not_drag_the_page_there(self):
        # Sideways and two fingers as ever; not on a page pinched larger, nor
        # on the chart, which is drawn across as well as down.
        self.assertIn(EINK + ":not(.zoomed, .cchart) { touch-action: pan-x pinch-zoom; }", CSS)
        # <main> keeps its own (no double tap to zoom), which the browser takes
        # together with the root's.
        self.assertIn("main { touch-action: manipulation;", CSS)
        self.assertIn("document.documentElement.classList.toggle('zoomed', !!inkVV && inkVV.scale > 1.01);", JS)

    def test_a_stroke_turns_a_screen_and_is_no_tap(self):
        self.assertIn("var INK_STROKE = 30,", JS)
        self.assertIn("if (Math.abs(dy) < INK_STROKE || Math.abs(dy) <= Math.abs(dx) || !getSelection().isCollapsed) return;\n"
                      "    inkGo(s.box, dy < 0 ? 1 : -1);", JS)
        self.assertIn("if (box) box.scrollBy({ top: dir * box.clientHeight * .9, behavior: 'instant' });\n"
                      "    else turn(dir);", JS)
        # Its listeners take nothing from the browser, as Gestures' do not.
        stroke = JS[JS.index("var INK_STROKE"):JS.index("// Two fingers go the whole way")]
        self.assertEqual(len(re.findall(r"addEventListener\('touch\w+'", stroke)),
                         len(re.findall(r"\{ passive: true \}", stroke)))
        self.assertNotIn("preventDefault", stroke)

    def test_a_box_that_scrolls_by_itself_turns_as_the_page_does(self):
        # One list, the script's and the stylesheet's: a box the script turns
        # that the browser still dragged would move twice, and one held still
        # that the script did not turn could not be moved at all.
        boxes = re.search(r"INK_BOXES = '([^']+)';", JS)[1]
        self.assertIn(EINK + ":not(.zoomed) :is(" + boxes + ") {\n  touch-action: pan-x pinch-zoom; }", CSS)
        self.assertEqual(boxes, ".rail, .pop .body, dialog.settings .panel, .offnews, .fsheet, .player .voices")
        self.assertIn("if (box ? !box.matches(INK_BOXES)", JS)

    def test_every_page_turns_there_but_the_chart(self):
        self.assertIn("if (!col && (!einkOn() || document.documentElement.classList.contains('cchart'))) return false;", JS)

    def test_a_turn_begins_under_the_columns_names(self):
        # For the keys too: until 2026-12-09 the line to pick up at came to
        # rest under the names, which stick at the window's top in columns.
        self.assertIn("var n = document.querySelector('main article.cmp .cmpnames, main article.bcmp .bnames'), h;", JS)
        self.assertIn("lo = turnTop(), hi = innerHeight - EDGE,", JS)

    def test_a_turn_heeds_the_pages_own_player_never_helps_drawing_of_one(self):
        # Tigran, 2026-12-09, far down Help with E-ink screen on: "I am stuck
        # there, no way to get out at all".  Help draws the player among its
        # examples; taken for the page's own, far above the window, it left a
        # turn no room, and no stroke moved the page.  tools/eink_e2e.py turns
        # Help through.
        self.assertIn("for (var es = document.querySelectorAll(sel), i = 0; i < es.length; i++) if (!es[i].closest('.eg')) return es[i];", JS)
        self.assertIn("pl = ownBar('.player'),\n        fb = ownBar('.fbar'), lo = turnTop()", JS)
        self.assertIn("(!t.closest('.eg') && t.closest('.pop, .player, .runhead, .fbar, .tour-card'))) return;", JS)
        for names in ("article.cmp .cmpnames", "article.bcmp .bnames"):
            self.assertIn(names + " { position: sticky; top: 0;", CSS)

    def test_help_says_it_in_both_languages(self):
        with open(ROOT / "ubsite" / "ru.toml", "rb") as fh:
            ru = tomllib.load(fh)
        self.assertEqual(set(ru["help:moving:eink"]), {"en", "ru"})
        self.assertIn("{{ t('help:moving:eink') }}", (ROOT / "ubsite" / "templates" / "help.html").read_text())


if __name__ == "__main__":
    unittest.main()
