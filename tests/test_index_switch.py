"""Settings' "Index and appendices", and "Index and appendices in search
results": both off, the site is the book alone.

The first switch (settings.py `index`, Tigran, 2026-10-18) hides by CSS alone,
since no setting reaches the server: `data-index="off"` on <html> hides the
margin, the box of what a whole section or paper cites, the Index button, and
whatever is marked `.ix` (ub.css).  So the test is that every way into the
index or the appendices, on a page that is not one of their own, stands inside
something the switch hides.  Their own pages, /index, /i/..., /appendix..., and
the search results opened as the index alone, stay as they are.

A search's own lists of the index, Headwords and In the index, are the second
switch's alone since 2026-12-02 (`indexsearch`, `.byindex`; Tigran, GitHub
issue 2: "it should be possible to disable showing the index entries next to
a text paragraph and still show the index entries matching search results"),
where until then the first hid them too, as `.ix`.  So on a page of search
results a way into the index stands inside what one of the two hides, and
those the second hides are those two lists and nothing else; on no other page
is anything the second's.  Skipped when var/ub.db has not been built.
"""

import re
import unittest
from html.parser import HTMLParser

from test_appendix_pages import DB, ROOT, get
from ubsite import settings

# Where a link goes into the index or the appendices.
INTO = re.compile(r"^/(i/|index\b|appendix\b)")
# What the switch hides, by class (ub.css).
HIDDEN = {"ix", "a", "blanket", "marginhead"}
# What Index and appendices in search results hides, and nothing else does.
SEARCH = {"byindex"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "source", "track", "wbr"}
PAGES = ["/", "/read", "/part/1", "/lists", "/lists/1955", "/api", "/101:4", "/144:3",
         "/search?q=jesus", "/search?q=god", "/0:0.99"]


class Links(HTMLParser):
    """Every link into the index, and which switch hides it: "index", Index
    and appendices; "search", Index and appendices in search results; or
    neither, ""."""

    def __init__(self):
        super().__init__()
        self.stack, self.links = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = set((a.get("class") or "").split())
        hid = (self.stack[-1][1] if self.stack else "") or ("index" if HIDDEN & cls else "search" if SEARCH & cls else "")
        if tag == "a" and INTO.match(a.get("href") or ""):
            self.links.append((a["href"], hid))
        if tag not in VOID:
            self.stack.append((tag, hid))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def links(body: str) -> list[tuple[str, bool]]:
    p = Links()
    p.feed(body)
    return p.links


class Switch(unittest.TestCase):
    def test_declared_on_by_default(self):
        self.assertIs(settings.defaults()["index"], True)
        show = [s[0] for s in settings.SHOW]
        self.assertEqual(show[0], "index")

    def test_css_hides_what_it_says(self):
        css = (ROOT / "ubsite" / "static" / "ub.css").read_text()
        self.assertIn(':root[data-index="off"] :is(.ix, .a, .blanket, .reader .marginhead) { display: none; }', css)
        self.assertIn(':root:not([data-index="off"]) .noix { display: none; }', css)

    def test_the_phone_s_one_line_row_is_for_the_index_shown_or_folded_not_off(self):
        # On a phone, base.html's ubTr lays a row's entries' line and its
        # translations' on one line, by a rule that outranks the one above:
        # with the index folded (settings.py KEPT `margin`, which the switch
        # leaves as it was), and since 2026-11-21 with it shown too, each box
        # keeping its line, which folds them all (Tigran).  So it must leave
        # the index turned off alone, and the screen is its medium, since a
        # printed page is narrower than 62rem too.  Until 2026-10-31 the
        # entries' fold showed on that line with the index off, and printed.
        tpl = (ROOT / "ubsite" / "templates" / "base.html").read_text()
        self.assertIn(''':root:not(.compare, [data-index="off"]) .grid>.row:has(>:is(''', tpl)
        self.assertNotIn(''':root[data-margin="off"]:not(.compare''', tpl)
        self.assertIn("'@media screen and (max-width:62rem){'", tpl)
        # And the fold's place under a row whose hidden entries are still beside it.
        css = (ROOT / "ubsite" / "static" / "ub.css").read_text()
        self.assertIn(':root:not([data-index="off"]) .a:not(:empty) + .tf { margin-top: -.9rem; }', css)


@unittest.skipUnless(DB.exists(), "var/ub.db not built")
class Pages(unittest.TestCase):
    def test_every_way_into_the_index_is_hidden(self):
        seen = 0
        for url in PAGES:
            status, _, body = get(url)
            self.assertIn(status, (200, 404), url)
            if url == "/":
                self.assertIn('<input type="checkbox" name="index">', body)
            for href, hid in links(body):
                seen += 1
                if url.startswith("/search"):
                    self.assertTrue(hid, f"{url}: a link to {href} neither switch hides")
                else:
                    self.assertEqual(hid, "index", f"{url}: a link to {href} the switch leaves")
                    self.assertNotIn('class="byindex"', body, f"{url}: the search's switch has nothing here")
        # The pages above do link into the index, in their margins, boxes and lines.
        self.assertGreater(seen, 100)

    def test_a_box_and_a_margin_are_hidden(self):
        # 1:0 opens with entries citing the whole of Paper 1.
        status, _, body = get("/1:0")
        self.assertEqual(status, 200)
        self.assertIn('<aside class="blanket">', body)
        self.assertIn('<div class="marginhead">', body)
        self.assertTrue(all(hid == "index" for _, hid in links(body)))

    def test_a_search_s_lists_of_the_index_are_the_second_switch_s_alone(self):
        """Headwords and In the index on the overview: hidden by Index and
        appendices in search results, and by nothing Index and appendices
        hides, so that with the index off beside the text a search still
        lists what it finds in it (Tigran, GitHub issue 2, 2026-12-02)."""
        _, _, body = get("/search?q=jesus")
        self.assertIn('<section class="byindex"><h2>Headwords</h2>', body)
        self.assertIn('<section class="byindex"><h2>In the index', body)
        self.assertIn('<section data-tr="up"><h2>In the text', body)
        self.assertNotIn('class="ix"><h2>', body)
        ls = links(body)
        mine = [href for href, hid in ls if hid == "search"]
        self.assertGreater(len(mine), 20, "the two lists' links into the index")
        # Each of them is in one of the two lists, and no link of the lists
        # is hidden by the first switch.
        lists = "".join(re.findall(r'<section class="byindex">.*?</section>', body, re.S))
        self.assertEqual(len(mine), len([h for h, _ in links(lists)]))
        _, _, body = get("/search?q=jesus&in=index")
        self.assertIn("<section><h2>Headwords</h2>", body)
        self.assertIn("<section><h2>In the index", body)
        self.assertNotIn('class="ix"><h2>', body)
        self.assertNotIn('class="byindex"', body)

    def test_the_index_s_own_pages_stay(self):
        # An address asked for is answered: nothing on the index's own pages
        # is hidden but the header's link.
        for url in ("/index", "/i/god", "/appendix", "/appendix/C"):
            status, _, body = get(url)
            self.assertEqual(status, 200, url)
            ls = links(body)
            self.assertTrue(any(not hid for _, hid in ls), url)
