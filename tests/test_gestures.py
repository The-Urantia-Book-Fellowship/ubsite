"""Gestures (ub.js gestOn; Tigran, 2026-11-23), the static facts of what was
added on 2026-12-09: two fingers drawn down the page together go to its top,
and drawn up to its end ("can we add a way (to Gestures in general, not just
E-ink) to jump quickly to the top or the bottom of the chapter"; asked which
gesture, two fingers, over a double tap and over buttons in the bars).  The
strokes themselves are drawn in Chrome by tools/swipe_e2e.py, which also holds
the swipe across; neither is a gate.
"""

import re
import tomllib
import unittest

from test_appendix_pages import ROOT

from ubsite import settings

JS = (ROOT / "ubsite" / "static" / "ub.js").read_text()
JUMP = JS[JS.index("// Two fingers go the whole way"):JS.index("// Only a finger's tap, or a pen's")]


class TwoFingers(unittest.TestCase):
    def test_behind_the_gestures_switch(self):
        self.assertIn("if (ev.touches.length !== 2 || !gestOn() || !t.closest) return;", JUMP)
        self.assertIs(settings.defaults()["gestures"], False)

    def test_down_to_the_top_and_up_to_the_end(self):
        self.assertIn("var JUMP = 60, jmp = null;", JUMP)
        self.assertIn("jmpGo(dy > 0);", JUMP)
        self.assertIn("scrollTo({ top: top ? 0 : document.documentElement.scrollHeight, behavior: 'instant' });", JUMP)

    def test_both_fingers_the_same_way_and_no_pinch(self):
        self.assertIn("if (dy * ey <= 0 || Math.min(Math.abs(dy), Math.abs(ey)) < JUMP) return;", JUMP)
        # With Pinch to zoom off, however the two wander (Tigran: "I have to
        # consciously keep their trajectories parallel"); with it on, not if
        # the browser made the page larger, nor if they came apart by half.
        self.assertIn("if (document.documentElement.dataset.pinch !== 'off' &&\n"
                      "        ((inkVV && inkVV.scale > 1.01) || Math.abs(wide - s.wide) > Math.max(60, s.wide / 2))) return;", JUMP)

    def test_not_where_two_fingers_are_the_pages_own(self):
        # A page zoomed in, which they pan (the class is kept by inkZoom,
        # whatever E-ink screen says), and the chart, which they scale.
        self.assertIn("if (root.classList.contains('zoomed') || root.classList.contains('cchart')) return;", JUMP)
        self.assertIn("if (!getSelection().isCollapsed || document.querySelector('dialog[open]')) return;", JUMP)
        # A card is its own; Help's drawing of one is that page's text.
        self.assertIn("if ((!t.closest('.eg') && t.closest('.pop')) || t.closest('input, textarea, select, [contenteditable]')) return;", JUMP)
        self.assertRegex(JS, r"if \(inkVV\) \{ inkVV\.addEventListener\('resize', inkZoom\); inkZoom\(\); \}")

    def test_its_listeners_take_nothing_from_the_browser(self):
        self.assertEqual(len(re.findall(r"addEventListener\('touch\w+'", JUMP)), 4)
        self.assertEqual(len(re.findall(r"\{ passive: true \}", JUMP)), 4)
        self.assertNotIn("preventDefault", JUMP)

    def test_the_switch_and_help_say_it_in_both_languages(self):
        hint = next(s for s in settings.READING if s[0] == "gestures")[5]
        self.assertIn("two fingers drawn down or up go to the top of the page or its end", hint)
        with open(ROOT / "ubsite" / "ru.toml", "rb") as fh:
            ru = tomllib.load(fh)
        self.assertIn("два пальца", ru[hint])
        self.assertIn("two fingers drawn down the page go to its top, drawn up to its end, on any page", ru["help:moving:swipe"]["en"])
        self.assertIn("два пальца", ru["help:moving:swipe"]["ru"])


class PinchToZoom(unittest.TestCase):
    """The browser's own pinch, which a reader may turn off (Tigran,
    2026-12-09: the two fingers were "often misinterpreted as a pinch which
    zooms in ... we would need a separate toggle for that")."""

    def test_a_switch_of_its_own_after_gestures_on_as_browsers_are(self):
        keys = [s[0] for s in settings.READING]
        self.assertEqual(keys[keys.index("gestures") + 1], "pinch")
        key, kind, label, default, choices, hint = settings.READING[keys.index("pinch")]
        self.assertEqual((kind, label, default), ("switch", "Pinch to zoom", True))
        # Not E-ink screen's, which needs nothing of it, nor greyed by anything.
        self.assertNotIn("pinch", settings.NEEDS)

    def test_the_devices_own(self):
        self.assertIn("pinch", settings.DEVICE)
        self.assertNotIn("pinch", settings.followed())

    def test_off_the_root_leaves_the_pinch_out(self):
        css = (ROOT / "ubsite" / "static" / "ub.css").read_text()
        # But not from a page already made larger, which must be pinched back.
        self.assertIn(':root[data-pinch="off"]:not(.zoomed) { touch-action: pan-x pan-y; }', css)
        # With E-ink screen on as well, sideways alone; after that screen's own
        # rule and heavier than it by an attribute.
        eink = ':root[data-eink="true"]:not(.zoomed, .cchart) { touch-action: pan-x pinch-zoom; }\n'
        self.assertIn(eink + ':root[data-eink="true"][data-pinch="off"]:not(.zoomed, .cchart) { touch-action: pan-x; }', css)

    def test_its_row_only_where_there_is_a_touch_screen(self):
        css = (ROOT / "ubsite" / "static" / "ub.css").read_text()
        self.assertIn('@media not (any-pointer: coarse) {\n'
                      '  dialog.settings label:has(> input[name="gestures"]) { display: none; }\n'
                      '  dialog.settings label:has(> input[name="pinch"]) { display: none; }\n}', css)

    def test_its_hint_says_what_is_in_effect(self):
        # Tigran, 2026-12-09: "Is it expensive to make that explanation
        # dynamic? I.e. follow the actual setting. Otherwise it is not obvious
        # whether ticking the box turns it ON or OFF".  A pair, the first for
        # ticked; both in the dialog, and the stylesheet shows one.
        on, off = next(s for s in settings.READING if s[0] == "pinch")[5]
        self.assertIn("make the page larger or smaller", on)
        self.assertIn("never make the page larger or smaller", off)
        base = (ROOT / "ubsite" / "templates" / "base.html").read_text()
        self.assertIn('<small class="ifon">{{ t(it.hint[0]) }}</small><small class="ifoff">{{ t(it.hint[1]) }}</small>', base)
        css = (ROOT / "ubsite" / "static" / "ub.css").read_text()
        self.assertIn("dialog.settings label:has(> input:not(:checked)) > small.ifon,\n"
                      "dialog.settings label:has(> input:checked) > small.ifoff { display: none; }", css)
        # No other setting's hint is a pair yet, and every other is a string.
        every = settings.READING + settings.SHOW + settings.TRANSLATIONS + settings.LISTEN + settings.OFFLINE
        self.assertEqual([s[0] for s in every if not isinstance(s[5], str)], ["pinch"])

    def test_said_in_russian_and_in_help(self):
        with open(ROOT / "ubsite" / "ru.toml", "rb") as fh:
            ru = tomllib.load(fh)
        on, off = next(s for s in settings.READING if s[0] == "pinch")[5]
        self.assertEqual(ru["Pinch to zoom"], "Масштабирование двумя пальцами")
        self.assertIn(on, ru)
        self.assertIn(off, ru)
        self.assertIn("turn off <b>Pinch to zoom</b>", ru["help:moving:swipe"]["en"])
        self.assertIn("<b>Масштабирование двумя пальцами</b>", ru["help:moving:swipe"]["ru"])


if __name__ == "__main__":
    unittest.main()
