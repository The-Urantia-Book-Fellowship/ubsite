"""Settings' switches for what the search results list (Tigran, 2026-10-28).

As "1955 readings in search results" (`notesearch`) has done since 2026-10-12,
three switches under Show take a kind of result off the search overview: the
index's Headwords and In the index (`indexsearch`), the study notes
(`studysearch`) and the translations (`trsearch`).  Each list is always sent,
since no setting reaches the server, and ub.css hides it.  The study notes'
follows its own switch and is greyed while that is off (settings.NEEDS); the
translations' is never greyed.  All three are on by default, so that nothing
changed for a reader who never turns one off.

The index's is a switch of its own since 2026-12-02 (Tigran, GitHub issue 2:
"I want it to become independent from" Index and appendices): never greyed,
and its lists, the ordinary search's two and the entries an answer by meaning
begins with (tests/test_meaning.py), are `.byindex`, which it alone hides, and
no longer `.ix`, which Index and appendices off hides with the rest of the
index (tests/test_index_switch.py).  Until then it was greyed with the index
off, when its lists were hidden whatever it said.
"""

import re
import unittest

from test_appendix_pages import DB, ROOT, get
from ubsite import settings

# Each switch, and the one it follows in Show and needs, if any.
AFTER = {"indexsearch": ("index", None), "studysearch": ("studynotes", "studynotes"),
         "trsearch": ("notesearch", None)}


class Declared(unittest.TestCase):
    def test_each_follows_its_switch_and_is_on(self):
        keys = [s[0] for s in settings.SHOW]
        for key, (after, _) in AFTER.items():
            with self.subTest(key=key):
                self.assertEqual(keys[keys.index(key) - 1], after)
                self.assertIs(settings.defaults()[key], True)

    def test_greyed_while_what_it_lists_is_off(self):
        for key, (_, needs) in AFTER.items():
            with self.subTest(key=key):
                self.assertEqual(settings.NEEDS.get(key), needs)

    def test_css_hides_what_it_says(self):
        css = (ROOT / "ubsite" / "static" / "ub.css").read_text(encoding="utf-8")
        self.assertIn(':root:not([data-studynotes="off"]):not([data-studysearch="off"]) .bystudy { display: block; }', css)
        self.assertIn(':root[data-indexsearch="off"] .byindex { display: none; }', css)
        self.assertIn(':root[data-trsearch="off"] .trhits { display: none; }', css)

    def test_the_index_s_lists_are_their_own_switch_s_alone(self):
        """Nothing that Index and appendices hides names them: not the class
        its rule hides, and no rule of its own for .byindex."""
        css = (ROOT / "ubsite" / "static" / "ub.css").read_text(encoding="utf-8")
        for rule in re.findall(r"^[^{}/\n][^{}]*\{", css, re.M):
            if ".byindex" in rule:
                with self.subTest(rule=rule):
                    self.assertNotIn("data-index=", rule)
                    self.assertNotIn("data-margin", rule)
        # The offline copy's search page is the server's (python -m offline
        # check holds them byte for byte): the same class in both.
        js = (ROOT / "ubsite" / "static" / "offline-core.js").read_text(encoding="utf-8")
        tpl = (ROOT / "ubsite" / "templates" / "search.html").read_text(encoding="utf-8")
        self.assertEqual(js.count("""' class="byindex"'"""), 2)
        self.assertEqual(tpl.count('class="byindex"'), 2)
        self.assertNotIn('class="ix"', js)
        self.assertNotIn('class="ix"', tpl)


@unittest.skipUnless(DB.exists(), "var/ub.db not built")
class Dialog(unittest.TestCase):
    def test_in_the_dialog(self):
        page = get("/")[2]
        for key, (_, needs) in AFTER.items():
            with self.subTest(key=key):
                m = re.search(r'<label([^>]*)><input type="checkbox" name="' + key + '">', page)
                self.assertIsNotNone(m)
                self.assertEqual(re.search(r'data-needs="([^"]*)"', m[1])[1] if needs else m[1],
                                 needs or "")


if __name__ == "__main__":
    unittest.main()
