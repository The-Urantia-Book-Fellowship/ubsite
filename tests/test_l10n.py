"""The interface in English and Russian (ubsite/l10n.py, ru.toml, l10n.js).

Every word around the book is in the page in both languages, and CSS shows the
reader's; an attribute carries its Russian beside it, data-ru-<name>, which
ub.js puts in place.  Held here:

  - the catalog: each entry in both languages, the plurals with their forms,
    the same placeholders and the same markup in each, every entry used;
  - the rules, in Python and in the script that the offline copy draws with,
    which must agree, or the copy's pages would not be the server's;
  - the pages: English alone until the Russian is turned on (BILINGUAL), and
    with it, no markup where markup cannot stand, and a shell with nothing
    left in English in its Russian view but names.

Page tests are skipped when var/ub.db has not been built, and the scripts'
when Node is not installed.
"""

import contextlib
import html
import json
import pathlib
import re
import shutil
import subprocess
import tomllib
import unittest

from test_appendix_pages import DB, ROOT, en, get
from ubsite import l10n, settings

CATALOG = tomllib.loads((ROOT / "ubsite" / "ru.toml").read_text(encoding="utf-8"))
RE_SLOT = re.compile(r"\{(\w+)(?::,)?\}")
RE_TAG = re.compile(r"<(/?[a-z][\w-]*)([^>]*)>")
RE_HREF = re.compile(r'\b(?:href|class)="([^"]*)"')


@contextlib.contextmanager
def drawn(both: bool = True):
    """Both languages drawn, as since 2026-10-25, or English alone
    (UB_BILINGUAL=0)."""
    was = l10n.BILINGUAL
    l10n.BILINGUAL = both
    try:
        yield
    finally:
        l10n.BILINGUAL = was


def forms(v) -> list[str]:
    return v if isinstance(v, list) else [v]


def entries():
    """(key, English forms, Russian forms) for every entry."""
    for key, v in CATALOG.items():
        v = {"ru": v} if isinstance(v, str) else v
        yield key, forms(v.get("en", key.split("|", 1)[0])), forms(v.get("ru"))


def skeleton(words: str) -> list:
    """What a sentence's markup is: its tags, each with its href and class."""
    return sorted((m[1], tuple(RE_HREF.findall(m[2]))) for m in RE_TAG.finditer(words))


class Catalog(unittest.TestCase):
    def test_every_entry_is_in_both_languages(self):
        for key, en, ru in entries():
            with self.subTest(key=key):
                self.assertTrue(all(ru) and all(en), "an empty form")
                if len(en) > 1 or len(ru) > 1:
                    self.assertEqual((len(en), len(ru)), (2, 3), "a plural: [one, other], [one, few, many]")

    def test_placeholders_are_the_same(self):
        for key, en, ru in entries():
            with self.subTest(key=key):
                want = set(RE_SLOT.findall(en[0]))
                for w in en + ru:
                    self.assertEqual(set(RE_SLOT.findall(w)), want, w)

    def test_markup_is_the_same(self):
        """So that what CSS assembles of a sentence (.ix, .n1955, .nst) holds in
        Russian, and a link goes where the English one does."""
        for key, en, ru in entries():
            with self.subTest(key=key):
                for w in ru + en[1:]:
                    self.assertEqual(skeleton(w), skeleton(en[0]), w)

    def test_no_id_in_the_words(self):
        """Both languages stand in the page: an id would be there twice."""
        for key, en, ru in entries():
            for w in en + ru:
                self.assertNotIn("id=", w, key)

    def test_every_entry_is_used(self):
        """Each key stands in the code, as a literal, or is one of those named by
        data: a tab's (settings.py, '|tab'), a voice's (the database), what
        ub.css draws itself (css:, below)."""
        literals = set()
        for f in [*(ROOT / "ubsite" / "templates").glob("*.html"), *(ROOT / "ubsite").glob("*.py"),
                  *(ROOT / "offline").glob("*.py"), *(ROOT / "ubsite" / "static").glob("*.js")]:
            src = f.read_text(encoding="utf-8")
            for m in re.finditer(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"", src):
                s = m[1] if m[1] is not None else m[2]
                literals.add(re.sub(r"\\u([0-9a-fA-F]{4})", lambda e: chr(int(e[1], 16)),
                                    s.replace("\\'", "'").replace('\\"', '"')))
        tabs = {g["legend"] + "|tab" for g in settings.groups([])}
        voices = {"Merritt Horn", "Grigory Voyner"}
        # The four parts' titles, which the home page's cards say in the
        # interface's language (home.html t(part.title); test_foreword.py
        # holds the page to them).
        parts = {"The Central and Superuniverses", "The Local Universe", "The History of Urantia",
                 "The Life and Teachings of Jesus"}
        for key in CATALOG:
            with self.subTest(key=key):
                self.assertTrue(key in literals or key in tabs or key in voices or key in parts or key.startswith("css:")
                                or key == l10n.NUMBER_WORDS, "named nowhere")

    def test_what_ub_css_draws_is_the_catalog(self):
        css = (ROOT / "ubsite" / "static" / "ub.css").read_text(encoding="utf-8")
        for key in ("css:show", "css:fold"):
            for lang in ("en", "ru"):
                self.assertIn(f'content: "{CATALOG[key][lang]}"', css, key)
        for lang, attr in (("en", "data-copy"), ("ru", "data-copy-ru")):
            before, after = CATALOG["css:copy"][lang].split("{d}")
            self.assertIn(f'content: "{before}" attr({attr}) "{after}"', css)

    def test_scripts_name_their_keys_as_literals(self):
        """l10n.script_keys() finds a key by its quotes: single, always."""
        for f in (ROOT / "ubsite" / "static").glob("*.js"):
            self.assertIsNone(re.search(r"\bT(?:\.\w+)?\(\s*\"", f.read_text()), f.name)


class Rules(unittest.TestCase):
    def test_russian_plural(self):
        for n, form in ((0, 2), (1, 0), (2, 1), (4, 1), (5, 2), (11, 2), (12, 2), (14, 2), (21, 0),
                        (22, 1), (25, 2), (101, 0), (104, 1), (111, 2), (112, 2), (1001, 0)):
            self.assertEqual(l10n.plural(n, "ru"), form, n)
        self.assertEqual([l10n.plural(n, "en") for n in (0, 1, 2)], [1, 0, 1])

    def test_grouping(self):
        self.assertEqual([l10n.group(n, "en") for n in (196, 1960, 14586)], ["196", "1,960", "14,586"])
        self.assertEqual([l10n.group(n, "ru") for n in (196, 1960, 14586, 1234567)],
                         ["196", "1960", "14 586", "1 234 567"])

    def test_dates(self):
        d = l10n.date("2026-10-18")
        self.assertEqual((d["en"], d["ru"]), ("October 18, 2026", "18 октября 2026 г."))

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_python_and_the_script_agree(self):
        """The script the offline copy draws with makes what the templates make,
        in both languages: its numbers, plurals and dates, and the words."""
        from ubsite import app
        ns = list(range(0, 2001)) + [10 ** k + d for k in range(3, 8) for d in (-1, 0, 1)]
        cases = [("({a:,}–{b:,} of {n:,})", {"a": 101, "b": 200, "n": 14586}),
                 ("{n} subentries", {"n": 22}), ("Appendix {x}, {title}", {"x": "C", "title": "A & B"}),
                 ("All results for “{q}”", {"q": "<x> 'y'"}), ("nothing", {})]
        with drawn():
            src = app.l10n_js()[0].decode()
            want = [str(l10n.t(k, **p)) for k, p in cases]
            want_a = str(l10n.ta("aria-label", "The 1955 readings"))
        js = src + """
const T = globalThis.ubT, ns = %s, cases = %s;
console.log(JSON.stringify({
  plural: ns.map(n => [T.plural(n, 'en'), T.plural(n, 'ru')]),
  group: ns.map(n => [T.group(n, 'en'), T.group(n, 'ru')]),
  date: T.date('2026-10-18T00:00:00Z', true),
  words: cases.map(c => T(c[0], c[1])),
  a: T.a('aria-label', 'The 1955 readings')}));""" % (json.dumps(ns), json.dumps(cases, ensure_ascii=False))
        got = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True,
                                        check=True).stdout)
        self.assertEqual(got["plural"], [[l10n.plural(n, "en"), l10n.plural(n, "ru")] for n in ns])
        self.assertEqual(got["group"], [[l10n.group(n, "en"), l10n.group(n, "ru")] for n in ns])
        self.assertEqual(got["date"], {"en": "October 18, 2026", "ru": "18 октября 2026 г."})
        self.assertEqual(got["words"], want)
        self.assertEqual(got["a"], want_a)


class Settings(unittest.TestCase):
    def test_the_language_is_kept_and_spared(self):
        # In the dialog since 2026-11-10, first in Reading, which the flags
        # set too; kept in KEPT, with no place in the dialog, until then.
        self.assertEqual(settings.defaults()["lang"], "auto")
        self.assertEqual(settings.READING[0][:2], ("lang", "language"))
        self.assertEqual(settings.SPARED, ["lang"])


PAGES = ["/", "/101:4", "/101:10", "/144:3", "/i/humor", "/i/humor/read", "/search?q=jesus", "/lists",
         "/lists/1955", "/appendix/A", "/part/1", "/0:0.0-1", "/nothing", "/help"]


@unittest.skipUnless(DB.exists(), "var/ub.db not built")
class Pages(unittest.TestCase):
    def test_english_alone_is_the_english_of_both(self):
        """UB_BILINGUAL=0 draws English alone, as every page was before both
        were: which is what en() makes of a page in both, as the tests read
        them.  The script's address alone differs, its words being others."""
        script = re.compile(r'/l10n\.js\?v=\w+|data-v="\w+"')
        for p in PAGES:
            with drawn(False):
                alone = get(p, raw=True)[2]
            both = get(p, raw=True)[2]
            with self.subTest(page=p):
                self.assertNotIn("<x-ru", alone)
                self.assertIsNone(re.search(r'\sdata-ru(-[\w-]+)?="', alone))
                self.assertEqual(script.sub("", en(both)), script.sub("", alone))

    def test_both_with_it(self):
        with drawn():
            body = get("/101:4", raw=True)[2]
            lists = get("/lists", raw=True)[2]
        self.assertIn('<x-en>Audio</x-en><x-ru lang="ru">Аудио</x-ru>', body)
        # The book's own words are not the interface's: PAPER 101 over its
        # English title stays English (2026-11-22).
        self.assertIn('<p class="papernum">Paper 101</p>', body)
        self.assertIn('<details class="langmenu" hidden>', body)
        self.assertIn('<title data-ru="Списки">Lists</title>', lists)

    def test_the_language_a_list(self):
        # Two flags side by side from 2026-10-25, a list since 2026-11-21
        # (Tigran, to make room for full screen): closed, the flag of the
        # language in effect, which the stylesheet chooses by data-lang
        # before first paint; open, each language its flag and its name in
        # its own language.  The Union Jack's clip is named once a copy.
        with drawn():
            body = get("/101:4", raw=True)[2]
        menu = body[body.index('<details class="langmenu" hidden>'):]
        menu = menu[:menu.index("</details>")]
        summary = menu[:menu.index("</summary>")]
        self.assertIn('<span class="fl" data-to="en">', summary)
        self.assertIn('<span class="fl" data-to="ru">', summary)
        self.assertIn('class="lchev"', summary)
        for k, name in (("en", "English"), ("ru", "Русский")):
            self.assertIn(f'<button type="button" data-to="{k}" lang="{k}" aria-pressed="false">', menu)
            self.assertIn(f"<span>{name}</span>", menu)
        self.assertEqual(menu.count('id="uk-a"') + menu.count('id="uk-b"'), 2)
        self.assertEqual(body.count('id="uk-'), 2)
        css = (ROOT / "ubsite" / "static" / "ub.css").read_text(encoding="utf-8")
        self.assertIn(":root:not([data-lang]) .top .langmenu .fl[data-to=\"en\"],\n"
                      ":root[data-lang=\"ru\"] .top .langmenu .fl[data-to=\"ru\"] { display: block; }", css)
        self.assertNotIn(".top .langs", css)
        # One width for every flag, so that the header does not move as the
        # language changes (Tigran, 2026-11-21): each 3:2.
        self.assertIn(".top .langmenu .flg { display: block; width: 1.23rem; height: .82rem;", css)
        self.assertNotIn('.flg[data-l="en"] { width', css)
        chrome = (ROOT / "ubsite" / "templates" / "_chrome.html").read_text(encoding="utf-8")
        self.assertEqual(chrome.count('class="flg"'), 2)
        self.assertEqual(chrome.count('viewBox="0 0 45 30"'), 2)

    def test_full_screen_beside_the_half_disc(self):
        # Full screen (Tigran, 2026-11-21): after the half-disc, before the
        # language, hidden until ub.js finds the browser can do it.
        with drawn():
            body = get("/101:4", raw=True)[2]
        ctl = body[body.index('<div class="ctl">'):body.index("</header>")]
        order = [ctl.index(x) for x in ('class="gear"', 'class="theme"', 'class="fscreen"',
                                        'class="langmenu"', 'class="acctmenu"')]
        self.assertEqual(order, sorted(order))
        self.assertNotIn('class="help"', ctl)
        self.assertIn('<button class="fscreen" type="button" aria-pressed="false" aria-label="Full screen"', ctl)
        self.assertIn('data-ru-aria-label="Во весь экран"', ctl)
        js = (ROOT / "ubsite" / "static" / "ub.js").read_text(encoding="utf-8")
        self.assertIn("if (fsBtn && (document.fullscreenEnabled || document.webkitFullscreenEnabled)) {", js)

    def test_the_controls_on_a_phone_where_they_fit(self):
        # Beside the name where they fit (tools/runhead_e2e.py and
        # account_e2e.py measure it in Chrome): the line first drawn closer
        # (.tight), then the half-disc left out (.notheme), the language
        # (.nolang) and last full screen (.nofull, 2026-11-21).  Never the
        # account's mark (Tigran, 2026-12-03, GitHub issue 8: "surely it
        # should be visible at all sizes"), which was the first to go from
        # 2026-11-18 (.noacct), before the language, the half-disc and full
        # screen in that order.  All out and the controls still under the
        # name, all stand on that line, with room.
        css = (ROOT / "ubsite" / "static" / "ub.css").read_text(encoding="utf-8")
        phone = css[css.index("@media (max-width: 40rem) {\n  .top, .top .ctl"):]
        phone = phone[:phone.index("}\n}") + 3]
        self.assertIn(".top.nolang .langmenu, .top.notheme .theme, .top.nofull .fscreen { display: none; }", phone)
        self.assertNotIn("noacct", css)
        self.assertNotIn(".top .langmenu { display: none; }", css)
        js = (ROOT / "ubsite" / "static" / "ub.js").read_text(encoding="utf-8")
        self.assertIn("CTL_OUT = ['notheme', 'nolang', 'nofull'];", js)
        self.assertNotIn("noacct", js)
        fit = js[js.index("var ctlFit = function () {"):js.index("ctlFit();")]
        order = [fit.index(x) for x in ("ctlTop.classList.add('tight');", "ctlTop.classList.add(CTL_OUT[i]);",
                                        "if (below()) DOMTokenList.prototype.remove.apply(ctlTop.classList, all);")]
        self.assertEqual(order, sorted(order))
        # Closer, and only on a phone.
        tight = css[css.index("@media (max-width: 40rem) {\n  .top.tight, .top.tight .ctl { column-gap: .35rem; }"):]
        tight = tight[:tight.index("}\n}") + 3]
        for rule in (".top.tight .langmenu > summary .flg { width: 1.05rem; height: .7rem; }",
                     ".top.tight .acctmenu > summary :is(.acctphoto, .acctinit) { width: 1.25rem; height: 1.25rem;"):
            self.assertIn(rule, tight)
        self.assertIn("document.addEventListener('ub:settings', ctlFit);", js)

    def test_no_markup_where_it_cannot_stand(self):
        """Not in an attribute, the title, a menu's option, nor the player's JSON."""
        with drawn():
            for p in PAGES:
                body = get(p, raw=True)[2]
                with self.subTest(page=p):
                    self.assertIsNone(re.search(r'="[^"]*<x-', body))
                    self.assertIsNone(re.search(r"<(title|option)\b[^>]*>[^<]*<x-", body))
                    for j in re.findall(r'<script type="application/json"[^>]*>(.*?)</script>', body, re.S):
                        self.assertNotIn("x-en", j)

    def test_the_russian_shell_says_nothing_in_english_but_names(self):
        """The header, the offline menu, Settings and the footer, as a reader of
        Russian sees them: x-en gone, every data-ru-<name> in its place."""
        with drawn():
            body = get("/", raw=True)[2]
        shell = body[body.index("<header"):body.index("</dialog>")] + body[body.index("<footer"):]
        shell = re.sub(r"<x-en>.*?</x-en>", "", shell, flags=re.S)
        shell = re.sub(r"<(script|svg)\b.*?</\1>", "", shell, flags=re.S)
        said = []
        for tag in re.findall(r"<[^>]+>", shell):
            ru = dict(re.findall(r'data-ru-([\w-]+)="([^"]*)"', tag))
            for name in ("title", "aria-label", "placeholder"):
                m = re.search(rf'\s{name}="([^"]*)"', tag)
                if m:
                    said.append(ru.get(name, m[1]))
            m = re.search(r'\sdata-ru="([^"]*)"', tag)
            if m:
                said.append(m[1])
        shell = re.sub(r"<option\b[^>]*\sdata-ru=[^>]*>[^<]*</option>", "", shell)
        said.append(re.sub(r"<[^>]+>", " ", shell))
        words = set(re.findall(r"[A-Za-z]{2,}", html.unescape(" ".join(said))))
        # The Fellowship's name stays in Latin letters in Russian, as the home
        # page writes it (ru.toml home:edition) and a translation's credit does.
        # Not "Foreword": Settings' "Foreword in Part I" is «Предисловие в части I»,
        # the interface's words, not the book's title as listed (DECISIONS.md,
        # Russian, 2026-11-06).
        names = {"Ctrl", "OFL", "CC", "BY", "NC", "SA", "Goudy", "Uversa", "Press", "The", "Urantia", "Book",
                 "British", "Study", "Edition", "Badanon", "English", "localhost", "Fellowship",
                 # Whose sign-in it is, on the Account tab's button (2026-11-18).
                 "Google",
                 # E Ink, the maker's name for the panel, as Russian writes it
                 # too: Settings' «Экран E-Ink» (GitHub issue 14, 2026-12-09).
                 "Ink"}
        # And the translations' short names, which no language translates (data/translations.toml).
        with open(ROOT / "data" / "translations.toml", "rb") as fh:
            names |= {w for x in tomllib.load(fh).values() for w in re.findall(r"[A-Za-z]{2,}", x["label"])}
        # And the Bible's versions' titles and short names (data/bible.toml),
        # never translated either, and the Synodal's edition's publisher,
        # Bibles.org.uk, which its Russian credit names (2026-11-21).
        with open(ROOT / "data" / "bible.toml", "rb") as fh:
            names |= {w for k, x in tomllib.load(fh).items() if k != "names"
                      for w in re.findall(r"[A-Za-z]{2,}", x["title"] + " " + x["label"])}
        names |= {"Bibles", "org", "uk"}
        self.assertEqual(words - names, set())


if __name__ == "__main__":
    unittest.main()
