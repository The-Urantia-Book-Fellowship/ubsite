"""Reduced motion (GitHub issue 14, 2026-12-09): where the device asks for it,
nothing on a page moves by itself.  Tigran's e-ink tablet asks, and until
that day the site honoured it nowhere: every step of a fade or of a smooth
scroll is a redraw of the whole panel.  These hold the static facts: the
stylesheet takes every transition away under the media query, the one
animation steps and keeps its time, and no script scrolls smoothly without
asking ub.js first.  What a browser then does is for a look in one that asks.
"""

import re
import unittest

from test_appendix_pages import ROOT

STATIC = ROOT / "ubsite" / "static"
CSS = (STATIC / "ub.css").read_text()
JS = (STATIC / "ub.js").read_text()


class ReducedMotion(unittest.TestCase):
    def test_no_transition_where_it_is_asked(self):
        self.assertIn("@media (prefers-reduced-motion: reduce) {\n"
                      "  *, *::before, *::after { transition: none !important; }\n}", CSS)

    def test_the_one_animation_steps_and_keeps_its_time(self):
        # The note over a link just copied: 1.6 s either way, which is also
        # how long ub.js keeps its words (copySaid).
        names = set(re.findall(r"@keyframes ([\w-]+)", CSS))
        self.assertEqual(names, {"lnote", "lnote-still"})
        self.assertIn(".lnote.lon { animation: lnote 1.6s ease both; }", CSS)
        self.assertIn("@media (prefers-reduced-motion: reduce) "
                      "{ .lnote.lon { animation: lnote-still 1.6s step-end both; } }", CSS)
        self.assertIn("@keyframes lnote-still { 0%, 99% { opacity: 1; } 100% { opacity: 0; } }", CSS)
        self.assertIn("lnote.textContent = ''; }, 1600);", JS)

    def test_ub_js_says_when_nothing_is_to_move(self):
        self.assertIn("window.ubCalm = function () { return matchMedia('(prefers-reduced-motion: reduce)').matches; };", JS)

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


if __name__ == "__main__":
    unittest.main()
