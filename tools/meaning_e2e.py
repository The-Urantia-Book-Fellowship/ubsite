"""Search by meaning, in Chrome (templates/meaning.html, _meaning.html,
static/meaning.js, ub.js meanDraw; ARCHITECTURE.md, Search by meaning).

    .venv/bin/python tools/meaning_e2e.py

Not a gate: it needs Chrome, and the model (var/embed/bge-m3/, var/embed.db).
It runs the app itself on 127.0.0.1:8144, with the model, the visit counter
off and no offline copy to offer.

  the page: no title to see and no box of its own (GitHub issue 2), the
  header's box ticked By meaning there whatever the device keeps, and taking
  the keys on a desk;

  a question: an example tapped is asked, its words in the header's box and
  in the address after the #; the answer has the index's entries, passages
  set as the text is, and the King James Version's list; what the page is and
  its examples make way; typed and entered, the same words entered again
  asked again, and the one before come back to by Back;

  no question in any address asked of the server, only in a POST's body;

  the links (GitHub issue 2, item 1): every result begins with a link that
  looks like one, underlined and in the links' colour, as in the ordinary
  search: an index entry whole, a passage's reference, a verse's; a passage's
  link says its address, is what the pointer meets, and the paper and section
  after it are no link; within the window on a phone;

  a link followed and Back: the answer again, at the line left; a passage's
  link with Whole paper off and on (CLAUDE.md trap 44), and with Paragraph
  previews on, where it goes to the place and no card comes for the words
  already under it;

  the reader's texts: with a translation ticked each passage's fold says how
  many it holds, a tap opens them all, and with a translation first its words
  stand where the English stood, under the paragraph's address; the entries
  that brought a passage beside it, each a link under the pointer (trap 61);

  the question's words (GitHub issue 2, item 2): marked in the passages, the
  index's entries and the King James Version, each a whole word of the
  answer's list of forms, never a little word, nor in a passage's head, a
  reference or a heading, and no element made for them; a new question's
  own, and Back's; a Russian question's in the translation's words, in the
  folds once they are open, and where the translation stands first;

  the running head: a tap on a passage's words names its paper and its author
  there, as a page of the text does (GitHub issue 2, item 6), and a new
  answer takes the head away; the search box on its second line, the
  question in it, By meaning ticked, and a question entered there asked
  (item 5); the Contents beside the answer, the whole
  book with nothing marked, which the head's reference opens at the
  paragraph's paper with its section marked, on a phone a step that Back
  undoes, the paragraph where it stood and nothing asked again (item 3);

  the switches: Index and appendices off takes the entries beside the
  passages and the margin, and leaves the index's list, which Index and
  appendices in search results off takes, alone (GitHub issue 2, item 4);
  The Bible in search results off the King James Version's list;

  in Russian, a Russian question and the interface's words;

  the network taken away: the page says so, and answers again when it is back;
  a question too long is refused in words;

  the lists: each heading says how many it holds; the index's entries one to
  a line; with Width at Full the lists as wide as the passages, with Measured
  the measure; and before a question, what the page is and its examples as
  wide as the passages' text will be, at Full too (Tigran, 2026-12-02);

  the ways in: the header's tick, By meaning, at 320, 390, 836 and 1280 px,
  in both languages, at the four Interface text sizes: inside the box, under
  the pointer, the header no wider than the window (traps 65, 68); ticked,
  Enter asks the box's words by meaning, on any page and on the page itself,
  the tick kept from page to page and the box's placeholder saying which
  search it is; not ticked, Enter is the ordinary search; on Search by
  meaning's page ticked with nothing kept, and off again on the next page;
  unticked there by hand, Enter there is the ordinary search; the home page's
  tile; the line on the ordinary search's results.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PORT = 8144
BASE = f"http://127.0.0.1:{PORT}"
CHROME = "/usr/bin/google-chrome"
fails: list[str] = []

SEEN = "try { localStorage.setItem('ub_tour', 'seen'); localStorage.setItem('ub_install', 'no'); } catch (e) {}"
Q1 = "Why does God allow suffering?"
Q2 = "How do prayer and worship differ?"
QRU = "Чем молитва отличается от поклонения?"
# The header's box, the one Search by meaning asks in (base.html .find).
HBOX = '.find input[name="q"]'


def ok(cond, what):
    print(("  ok  " if cond else "  FAIL") + " " + what)
    if not cond:
        fails.append(what)


# Under each paragraph of an answer, how far below the text's last line its
# fold's line stands, and its box of entries: for a passage's last paragraph
# and for one that another follows.  `ents` says whether the row has entries,
# since on a phone a fold stands otherwise under a row that has them.
STAND = """() => {
  const out = [];
  for (const sec of document.querySelectorAll('.mnp')) {
    const rows = [...sec.querySelectorAll('.grid > .row')];
    rows.forEach((row, i) => {
      const p = row.querySelector(':scope > p.t, :scope > .verse'); if (!p) return;
      const r = document.createRange(); r.selectNodeContents(p);
      const foot = Math.max(...[...r.getClientRects()].filter(x => x.width > 0 && x.height > 0).map(x => x.bottom));
      const f = row.querySelector(':scope > .tf .trfold'), a = row.querySelector(':scope > .a');
      const box = e => e && e.getClientRects().length ? Math.round((e.getBoundingClientRect().top - foot) * 2) / 2 : null;
      out.push({ref: p.id, last: i === rows.length - 1, ents: !!(a && a.children.length), fold: box(f), a: a && a.children.length ? box(a) : null});
    });
  }
  return out;
}"""


def level(rows: list, what: str) -> tuple[bool, str]:
    """Whether what stands under a passage's last paragraph (`fold`, or `a`,
    the entries' box) stands as far below the text there as under a paragraph
    that another follows, row for row of a kind, and never on the text's last
    line; and the distances, said."""
    got = {(r["last"], r["ents"]): set() for r in rows}
    for r in rows:
        if r[what] is not None:
            got[(r["last"], r["ents"])].add(r[what])
    last = set().union(*[v for (end, _), v in got.items() if end])
    mid = set().union(*[v for (end, _), v in got.items() if not end])
    good = bool(last) and bool(mid) and min(last | mid) >= 0
    for ents in (False, True):
        a, b = got.get((True, ents)) or set(), got.get((False, ents)) or set()
        if a and b and (abs(min(a) - min(b)) > 1 or abs(max(a) - max(b)) > 1):
            good = False
    said = lambda xs: "none" if not xs else f"{min(xs):g} px" if min(xs) == max(xs) else f"{min(xs):g} to {max(xs):g} px"
    return good, f"(under a last paragraph {said(last)}, under one followed {said(mid)})"


def fresh(b, w=1280, h=900, settings=None):
    ctx = b.new_context(viewport={"width": w, "height": h}, service_workers="block")
    ctx.add_init_script(SEEN + (" try { localStorage.setItem('ub_settings', %s); } catch (e) {}"
                                % json.dumps(json.dumps(settings)) if settings else ""))
    pg = ctx.new_page()
    pg.errors, pg.asked = [], []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("request", lambda r: pg.asked.append((r.method, r.url, r.post_data)))
    return ctx, pg


# The Contents beside an answer: folded or shown, the page's classes, the
# rows marked (a paper's and its section's links), the parts open, and the
# first row marked, from the window's top and from the rail's.
RAIL = """() => { const r = document.querySelector('.rail'), here = [...r.querySelectorAll('li.here')];
    return { shown: r.classList.contains('shown'), main: document.querySelector('main').className,
             here: here.map(li => li.querySelector(':scope > a, :scope > details > summary a').getAttribute('href')),
             open: r.querySelectorAll('li.part > details[open]').length,
             top: here.length ? here[0].getBoundingClientRect().top : null,
             intop: here.length ? here[0].getBoundingClientRect().top - r.getBoundingClientRect().top : null,
             rh: r.clientHeight }; }"""


def at(q: str) -> str:
    return BASE + "/meaning#q=" + urllib.parse.quote(q, safe="")


def answered(pg, timeout=20000):
    pg.wait_for_selector(".mnout:not([hidden]) .mnp", timeout=timeout)
    pg.wait_for_timeout(250)


# The measure, as a block in the page sets it: a probe of that width, at the
# page's own font size, as the text's grid has it (CLAUDE.md trap 60).
MEASURE = """() => { const m = document.querySelector('main.meaning'), d = document.createElement('div');
    d.style.width = 'var(--measure)'; m.appendChild(d); const w = Math.round(d.getBoundingClientRect().width); d.remove(); return w; }"""


def text_track(ctx) -> int:
    """How wide a section page's text stands in this context's window and
    Width, beside its Contents and the index's margin: what an answer's
    text track is too, beside the same Contents."""
    pg = ctx.new_page()
    pg.goto(BASE + "/101:4")
    w = pg.evaluate("() => Math.round(document.querySelector('main.reader p.t[id]').getBoundingClientRect().width)")
    pg.close()
    return w


def lead_then_q1(pg) -> dict:
    """The page with nothing asked: how wide what it is and its examples
    stand; then Q1 asked on it, by the address."""
    pg.goto(BASE + "/meaning")
    pg.wait_for_function("() => window.ubMeaning")
    pg.wait_for_timeout(150)
    w = pg.evaluate("""() => { const w = s => Math.round(document.querySelector(s).getBoundingClientRect().width);
        return {lead: w('.mnlead'), tries: w('.mntry')}; }""")
    pg.evaluate("(q) => { location.hash = '#q=' + encodeURIComponent(q); }", Q1)
    answered(pg)
    return w


# The links of an answer, as they are drawn (GitHub issue 2, item 1): of each
# kind how many there are, how many are underlined and in the links' colour,
# and whether the first, brought to the window's middle, is what the pointer
# meets there (CLAUDE.md trap 61).
LINKS = """() => { const probe = document.createElement('span'); probe.style.color = 'var(--link)';
  document.body.appendChild(probe); const blue = getComputedStyle(probe).color; probe.remove();
  const kind = sel => { const as = [...document.querySelectorAll(sel)].filter(a => a.getClientRects().length), a = as[0];
    let under = false, first = '';
    if (a) { a.scrollIntoView({block: 'center'}); const r = a.getBoundingClientRect(),
      e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      under = !!e && (e === a || a.contains(e)); first = a.textContent.replace(/\\s+/g, ' ').trim().slice(0, 40); }
    return {n: as.length, lined: as.filter(x => getComputedStyle(x).textDecorationLine.includes('underline')).length,
            blue: as.filter(x => getComputedStyle(x).color === blue).length, under: under, first: first}; };
  const heads = [...document.querySelectorAll('.mnp > .mnh')], ink = getComputedStyle(document.querySelector('.mnlist p.t')).color;
  const out = {entries: kind('.mnix .mnentries a'), heads: kind('.mnp > .mnh a'), bible: kind('.mnbible .hits li > a:first-child'),
    said: heads.filter(h => { const a = h.querySelectorAll('a'); return a.length === 1 && a[0].matches('a.mnwhere') &&
                                     '/' + a[0].textContent.trim() === a[0].getAttribute('href'); }).length,
    plain: heads.filter(h => { const t = h.querySelector('.mnsec'); return t && !t.closest('a') && !t.querySelector('a') &&
                                      t.textContent.trim().length > 3; }).length,
    ink: heads.every(h => { const t = h.querySelector('.mnsec'); return t && getComputedStyle(t).color !== blue; }),
    wide: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    out: heads.filter(h => h.getBoundingClientRect().right > document.documentElement.clientWidth + 1).length,
    tall: Math.round((document.querySelector('.mnp > .mnh a') || document.body).getBoundingClientRect().height)};
  scrollTo(0, 0); return out; }"""

# The question's words as the page marks them (meaning.js; GitHub issue 2,
# item 2): how many, what each says read as the server reads a word, where
# they stand (a paragraph of the book, a translation's, an entry of the
# index's list or beside a passage, a note, a verse), any that is not a
# whole word of the answer's list, any outside the answer or in a passage's
# head, a reference or a heading, and any <mark> the page made.
MARKED = r"""() => { const h = CSS.highlights.get('ub-q'), rs = h ? [...h] : [];
  const qw = new Set(JSON.parse((document.querySelector('.mnanswer[data-qw]') || {dataset: {qw: '[]'}}).dataset.qw));
  const norm = w => w.replace(/[\u0300-\u036f\u00ad\u2060\u200b]/g, '').toLowerCase().replace(/ё/g, 'е');
  const kinds = {}, said = new Set(), bad = []; let outside = 0, head = 0;
  for (const r of rs) {
    const e = r.startContainer.parentElement, w = norm(r.toString());
    if (!e.closest('.mnanswer')) outside++;
    if (e.closest('.mnh, .stk, h2, .lbl, button')) head++;
    const k = e.closest('p.rt') ? 'rt' : e.closest('p.t') ? 't' : e.closest('.mnentries li') ? 'entry' :
              e.closest('.chips li') ? 'chip' : e.closest('.kjvh li') ? 'kjv' : e.closest('.mnnotes li') ? 'note' : 'other';
    kinds[k] = (kinds[k] || 0) + 1;
    said.add(w);
    if (!qw.has(w) || !/^[\p{L}\p{N}]+$/u.test(w)) bad.push(r.toString());
  }
  return {n: rs.length, kinds, said: [...said], bad: bad.slice(0, 5), outside, head,
          marks: document.querySelectorAll('.mnout mark:not(.chg)').length}; }"""

STATE = """() => ({
  box: document.querySelector('.find input[name="q"]').value,
  hash: decodeURIComponent(location.hash),
  entries: document.querySelectorAll('.mnix .mnentries a').length,
  passages: document.querySelectorAll('.mnp').length,
  paras: document.querySelectorAll('.mnlist p.t[id]').length,
  ids: [...document.querySelectorAll('.mnlist p.t[id]')].map(p => p.id),
  kjv: [...document.querySelectorAll('.mnbible li')].filter(x => x.getClientRects().length).length,
  ix: !!document.querySelector('.mnix') && document.querySelector('.mnix').getClientRects().length > 0,
  lead: document.querySelector('.mnlead').getClientRects().length > 0,
  tries: document.querySelector('.mntry').getClientRects().length > 0,
  say: document.querySelector('.mnsay').hidden ? '' : document.querySelector('.mnsay').textContent,
  wide: document.documentElement.scrollWidth - document.documentElement.clientWidth,
  words: (document.querySelector('.mnanswer') || {dataset: {}}).dataset.words || '',
  first: (document.querySelector('.mnlist p.t[id]') || {id: ''}).id,
})"""


def run() -> int:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME)

        print("a question")
        ctx, pg = fresh(b)
        pg.goto(BASE + "/meaning")
        pg.wait_for_function("() => window.ubMeaning")
        s = pg.evaluate(STATE)
        ok(s["lead"] and s["tries"] and not s["passages"] and not s["say"],
           "the page opens with what it is and its examples, and nothing asked")
        page = pg.evaluate("""() => { const h = document.querySelector('main.meaning h1').getBoundingClientRect();
            return {inputs: document.querySelectorAll('main.meaning .railmain :is(input, form, button)').length,
                    h1: [Math.round(h.width), Math.round(h.height)],
                    tick: document.querySelector('.find .bym input').checked,
                    kept: localStorage.getItem('ub_bym'),
                    holder: document.querySelector('.find input[name="q"]').getAttribute('placeholder'),
                    keys: document.activeElement === document.querySelector('.find input[name="q"]')}; }""")
        ok(page["inputs"] == 0 and page["h1"][0] <= 1 and page["h1"][1] <= 1,
           f"no box, button or title to see on the page itself ({page['inputs']} controls, the title {page['h1']})")
        ok(page["tick"] and page["kept"] is None and "question" in page["holder"],
           "with nothing kept the header's box is ticked By meaning here, and says it takes a question")
        ok(page["keys"], "the header's box has the keys on a desk")
        ok(pg.locator("a.mnex").count() == 6, "six examples")
        pg.locator("a.mnex").nth(1).click()
        answered(pg)
        s = pg.evaluate(STATE)
        ok(s["box"] == Q1 and s["hash"] == "#q=" + Q1, f"an example tapped is asked: the box and the address have it ({s['hash']})")
        ok(s["entries"] >= 3 and s["passages"] == 20 and s["paras"] >= s["passages"] and s["kjv"] >= 3,
           f"the answer: {s['entries']} index entries, {s['passages']} passages of {s['paras']} paragraphs, {s['kjv']} of the KJV")
        heads = pg.evaluate("""() => [...document.querySelectorAll('.mnanswer > section')].filter(x => x.getClientRects().length).map(x => {
            const c = x.querySelector('h2').cloneNode(true); c.querySelectorAll('x-ru').forEach(y => y.remove());
            return c.textContent.replace(/\\s+/g, ' ').trim(); })""")
        notes = pg.evaluate("() => document.querySelectorAll('.mnnotes li').length")
        want = ([f"In the index ({s['entries']})", "In the text (20)"] + ([f"In the study notes ({notes})"] if notes else [])
                + [f"In the King James Version ({s['kjv']})"])
        ok(heads == want, f"each list says how many it holds: {heads}")
        # One to a line, never run on in a row (DECISIONS.md, Search by
        # meaning); one longer than the text's track wraps, as at 1280 px
        # beside the Contents (GitHub issue 2, item 3).
        rows = pg.evaluate("""() => { const ls = [...document.querySelectorAll('.mnentries li')].map(l => l.getBoundingClientRect());
            return {n: ls.length, rows: ls.filter((r, i) => !i || r.top >= ls[i - 1].bottom - 1).length,
                    lines: ls.map(r => Math.round(r.height))}; }""")
        ok(rows["n"] >= 3 and rows["n"] == rows["rows"],
           f"the index's entries one to a line, each under the one before ({rows['n']} entries, {rows['rows']} rows, heights {rows['lines']})")
        ok(len(set(s["ids"])) == len(s["ids"]), "no paragraph twice")
        ok(not s["lead"] and not s["tries"] and not s["say"], "what the page is and its examples make way for the answer")
        ok(pg.evaluate("() => !!document.querySelector('.mnlist p.t .jesus, .mnlist p.t .num')"),
           "a passage is set as the text is: its reference, the red letter")
        look = pg.evaluate(LINKS)
        for kind, what in (("entries", "the index's entries"), ("heads", "the passages' references"), ("bible", "the King James Version's")):
            k = look[kind]
            ok(k["n"] >= 3 and k["lined"] == k["n"] and k["blue"] == k["n"],
               f"{what}: {k['n']} links, {k['lined']} underlined, {k['blue']} in the links' colour")
            ok(k["under"], f"and the first is what the pointer meets ({k['first']})")
        ok(look["heads"]["n"] == s["passages"] and look["said"] == look["heads"]["n"],
           f"each passage begins with one link, whose words are its address ({look['heads']['first']})")
        ok(look["plain"] == look["heads"]["n"] and look["ink"],
           "the paper and the section after it are no link, in the text's ink")
        first1 = s["first"]
        pg.locator(HBOX).fill(Q2)
        pg.keyboard.press("Enter")
        pg.wait_for_function("(q) => decodeURIComponent(location.hash) === '#q=' + q", arg=Q2)
        pg.wait_for_function("(f) => { const p = document.querySelector('.mnlist p.t[id]'); return p && p.id !== f; }", arg=first1)
        s2 = pg.evaluate(STATE)
        ok(s2["box"] == Q2 and s2["first"] != first1, f"typed and entered: another answer ({s2['first']})")
        n = len([a for a in pg.asked if a[0] == "POST"])
        pg.locator(HBOX).press("Enter")
        pg.wait_for_timeout(600)
        ok(len([a for a in pg.asked if a[0] == "POST"]) == n + 1, "the same words entered again are asked again")
        pg.go_back()
        pg.wait_for_function("(f) => { const p = document.querySelector('.mnlist p.t[id]'); return p && p.id === f; }", arg=first1)
        ok(pg.evaluate(STATE)["box"] == Q1, "Back: the question before, asked again, in the box")
        posts = [a for a in pg.asked if a[0] == "POST"]
        ok(all(a[1] == BASE + "/meaning/find" for a in posts) and all(json.loads(a[2])["q"] in (Q1, Q2) for a in posts),
           f"{len(posts)} questions, each in a POST's body to /meaning/find")
        leaked = [a[1] for a in pg.asked if "suffering" in urllib.parse.unquote(a[1]) or "prayer" in urllib.parse.unquote(a[1])]
        ok(not leaked, "no question in any address asked of the server" + (f": {leaked[:2]}" if leaked else ""))
        ok(not pg.errors, "no error in the page" + (f": {pg.errors[:2]}" if pg.errors else ""))

        print("a link followed, and Back")
        pg.evaluate("() => document.querySelectorAll('.mnp')[5].scrollIntoView()")
        pg.wait_for_timeout(200)
        y = pg.evaluate("() => Math.round(scrollY)")
        href = pg.evaluate("() => document.querySelectorAll('.mnp')[5].querySelector('a.mnwhere').getAttribute('href')")
        pg.locator(".mnp").nth(5).locator("a.mnwhere").click()
        pg.wait_for_url(lambda u: "/meaning" not in u)
        ok(urllib.parse.urlparse(pg.url).path == href.split("-")[0].rsplit(".", 1)[0] or href in pg.url,
           f"a passage's link goes to its place ({pg.url.replace(BASE, '')})")
        pg.go_back()
        answered(pg)
        pg.wait_for_timeout(500)
        y2 = pg.evaluate("() => Math.round(scrollY)")
        ok(abs(y2 - y) <= 4, f"Back: the answer again, at the line left ({y} px, {y2} px)")
        ctx.close()

        ctx, pg = fresh(b, settings={"whole": True})
        pg.goto(at(Q1))
        answered(pg)
        href = pg.evaluate("() => document.querySelector('.mnp a.mnwhere').getAttribute('href')")
        pg.locator(".mnp a.mnwhere").first.click()
        pg.wait_for_url(lambda u: "/meaning" not in u)
        paper = href.split(":")[0]
        ok(urllib.parse.urlparse(pg.url).path == paper and urllib.parse.urlparse(pg.url).fragment == href[1:],
           f"with Whole paper on the link goes to the paper's page, at the passage ({pg.url.replace(BASE, '')})")
        ctx.close()

        # With Paragraph previews on a reference shows its paragraph in a card,
        # and on a touch screen a tap shows the card and goes nowhere: not a
        # passage's own, whose words stand under it (ub.js pvLink), while an
        # entry beside it, to another place, has its card still.
        ctx, pg = fresh(b, settings={"preview": True})
        pg.goto(at(Q1))
        answered(pg)
        pg.locator(".mnp a.mnwhere").first.hover()
        pg.wait_for_timeout(700)
        ok(pg.evaluate("() => !document.querySelector('.pop.pv')"), "Paragraph previews on: no card at a passage's own reference")
        href = pg.evaluate("() => document.querySelector('.mnp a.mnwhere').getAttribute('href')")
        pg.locator(".mnp a.mnwhere").first.click()
        pg.wait_for_url(lambda u: "/meaning" not in u)
        ok(href.split("-")[0].rsplit(".", 1)[0] in pg.url, f"and a click on it goes to its place ({pg.url.replace(BASE, '')})")
        ctx.close()
        ctx = b.new_context(viewport={"width": 390, "height": 780}, service_workers="block", has_touch=True, is_mobile=True)
        ctx.add_init_script(SEEN + " try { localStorage.setItem('ub_settings', %s); } catch (e) {}" % json.dumps(json.dumps({"preview": True})))
        pg = ctx.new_page()
        pg.goto(at(Q1))
        answered(pg)
        href = pg.evaluate("() => document.querySelector('.mnp a.mnwhere').getAttribute('href')")
        pg.locator(".mnp a.mnwhere").first.scroll_into_view_if_needed()
        pg.locator(".mnp a.mnwhere").first.tap()
        pg.wait_for_url(lambda u: "/meaning" not in u, timeout=8000)
        ok(href.split("-")[0].rsplit(".", 1)[0] in pg.url, f"on a phone a tap on it goes there too, with previews on ({pg.url.replace(BASE, '')})")
        ctx.close()
        for w in (390, 320):
            for lang in ("en", "ru"):
                ctx = b.new_context(viewport={"width": w, "height": 780}, service_workers="block", has_touch=True, is_mobile=True)
                ctx.add_init_script(SEEN + " try { localStorage.setItem('ub_settings', %s); } catch (e) {}" % json.dumps(json.dumps({"lang": lang})))
                pg = ctx.new_page()
                pg.goto(at(Q1))
                answered(pg)
                look = pg.evaluate(LINKS)
                ok(look["wide"] <= 0 and look["out"] == 0 and look["heads"]["under"] and look["heads"]["lined"] == look["heads"]["n"] == 20,
                   f"{w} px, {lang}: each passage's head within the window, its reference the link under the finger "
                   f"({look['tall']} px tall with its room)")
                ctx.close()

        print("the reader's texts")
        ctx, pg = fresh(b, settings={"translations": "uf-ru"})
        pg.goto(at(Q1))
        answered(pg)
        pg.wait_for_function("() => [...document.querySelectorAll('.mnlist .trfold')].some(b => b.textContent)")
        folds = pg.evaluate("() => [...document.querySelectorAll('.mnlist .tf[data-has~=\"uf-ru\"] .trfold')].map(b => b.textContent)")
        ok(folds and all("1" in f for f in folds), f"each of {len(folds)} folds says how many it holds")
        ok(pg.evaluate("() => document.querySelectorAll('.mnlist .tf.open').length") == 0, "folded, as the reader keeps them")
        tr_asked = len([a for a in pg.asked if "/tr/" in a[1]])
        ok(tr_asked == 0, "and nothing asked of the translations until one is opened")
        good, said = level(pg.evaluate(STAND), "fold")
        ok(good, "the fold's line stands as far below a passage's last paragraph as below one that another follows " + said)
        pg.locator(".mnlist .trfold").nth(2).click()
        pg.wait_for_function("() => document.querySelectorAll('.mnlist .tf.open .tr p.rt').length >= document.querySelectorAll('.mnlist .tf[data-has]').length")
        o = pg.evaluate("() => ({open: document.querySelectorAll('.mnlist .tf.open').length, all: document.querySelectorAll('.mnlist .tf[data-has]').length,"
                        " ru: [...document.querySelectorAll('.mnlist .tf.open .tr p.rt')].every(p => p.lang === 'ru' && /[а-я]/.test(p.textContent))})")
        ok(o["open"] == o["all"] and o["ru"], f"a tap on one opens them all, each the translation's words ({o['open']} of {o['all']})")
        chip = pg.evaluate("""() => { const a = document.querySelector('.mnlist .row > .a .chips a'); if (!a) return null;
            a.scrollIntoView({block: 'center'}); const r = a.getBoundingClientRect();
            const e = document.elementFromPoint(r.left + Math.min(r.width, 40) / 2, r.top + r.height / 2);
            return {href: a.getAttribute('href'), under: e === a || a.contains(e)}; }""")
        ok(chip and chip["href"].startswith(("/i/", "/appendix/")) and chip["under"],
           f"the entries that brought a passage stand beside it, each a link under the pointer ({chip})")
        ctx.close()

        ctx, pg = fresh(b, 390, 844, settings={"translations": "uf-ru", "english": "1"})
        pg.goto(at(Q1))
        answered(pg)
        pg.wait_for_function("() => document.querySelectorAll('.mnlist .row[data-ftx]').length > 0")
        o = pg.evaluate("() => { const ps = [...document.querySelectorAll('.mnlist p.t[id]')];"
                        " return {n: ps.length, ru: ps.filter(p => p.lang === 'ru').length, en: [...document.querySelectorAll('.mnlist p.t.enoff, .mnlist .enoff')].length,"
                        " wide: document.documentElement.scrollWidth - document.documentElement.clientWidth}; }")
        ok(o["n"] and o["ru"] == o["n"] and o["wide"] <= 0,
           f"with a translation first its words stand where the English stood, under the paragraph's address ({o['ru']} of {o['n']})")
        ok(not pg.errors, "no error in the page" + (f": {pg.errors[:2]}" if pg.errors else ""))
        ctx.close()

        # A passage's last paragraph had no margin under it until 2026-12-02,
        # and what is placed against that margin stood on the text's last
        # line (Tigran: "too close to the text in 103:5.7").
        for name, st, what, thing in (("the index folded", {"translations": "uf-ru", "margin": "off"}, "fold", "the fold's line"),
                                      ("the index shown", {"translations": "uf-ru"}, "fold", "the fold's line"),
                                      ("the index off", {"translations": "uf-ru", "index": False}, "fold", "the fold's line"),
                                      ("no translation", {}, "a", "the entries' box")):
            ctx, pg = fresh(b, 390, 844, settings=st)
            pg.goto(at(Q1))
            answered(pg)
            if what == "fold":
                pg.wait_for_function("() => [...document.querySelectorAll('.mnlist .trfold')].some(b => b.textContent)")
            pg.wait_for_timeout(300)
            good, said = level(pg.evaluate(STAND), what)
            ok(good, f"390 px, {name}: {thing} as far below a passage's last paragraph as below one that another follows {said}")
            ctx.close()

        print("the question's words")
        ctx, pg = fresh(b)
        pg.goto(at(Q1))
        answered(pg)
        pg.wait_for_function("() => CSS.highlights.get('ub-q') && CSS.highlights.get('ub-q').size > 0")
        m = pg.evaluate(MARKED)
        ok(m["n"] >= 20 and m["outside"] == 0 and m["bad"] == [],
           f"{m['n']} words marked, each a whole word of the answer's forms of the question's ({sorted(m['said'])})")
        ok({"suffering", "god"} <= set(m["said"]) and not {"why", "does"} & set(m["said"]),
           "the question's words and their forms, never a little word")
        ok({"t", "entry", "kjv"} <= set(m["kinds"]) and m["head"] == 0,
           f"in the passages, the index's entries and the King James Version, never in a passage's head, a reference or a heading ({m['kinds']})")
        ok(m["marks"] == 0, "and nothing of the page changed: no element made for them")
        pg.locator(HBOX).fill(Q2)
        pg.keyboard.press("Enter")
        pg.wait_for_function("(q) => decodeURIComponent(location.hash) === '#q=' + q", arg=Q2)
        pg.wait_for_function("() => [...CSS.highlights.get('ub-q')].some(r => /prayer/i.test(r.toString()))")
        m2 = pg.evaluate(MARKED)
        ok(m2["outside"] == 0 and not {"suffering", "suffer"} & set(m2["said"]) and {"prayer", "worship"} <= set(m2["said"]),
           f"a new question, its own words marked, none of the last's ({sorted(m2['said'])[:8]})")
        pg.go_back()
        pg.wait_for_function("() => [...CSS.highlights.get('ub-q')].some(r => /suffer/i.test(r.toString()))")
        ok(pg.evaluate(MARKED)["outside"] == 0, "Back: the question before, its words marked again")
        ok(not pg.errors, "no error in the page" + (f": {pg.errors[:2]}" if pg.errors else ""))
        ctx.close()

        ctx, pg = fresh(b, settings={"translations": "uf-ru"})
        pg.goto(at(QRU))
        answered(pg)
        pg.wait_for_function("() => [...document.querySelectorAll('.mnlist .trfold')].some(b => b.textContent)")
        shut = pg.evaluate(MARKED)
        pg.locator(".mnlist .trfold").nth(0).click()
        pg.wait_for_function("() => [...CSS.highlights.get('ub-q')].some(r => r.startContainer.parentElement.closest('.tf p.rt'))")
        m = pg.evaluate(MARKED)
        ok(shut["n"] == 0 and m["kinds"].get("rt", 0) >= 10 and m["outside"] == 0 and m["bad"] == [],
           f"a Russian question: nothing in the English, and once the folds are open {m['kinds'].get('rt', 0)} words in the translation's ({sorted(m['said'])[:8]})")
        ok(any(w.startswith("молитв") for w in m["said"]) and any(w.startswith("поклонен") for w in m["said"]) and "чем" not in m["said"],
           "its words in their forms, and no little word")
        ctx.close()
        ctx, pg = fresh(b, 390, 844, settings={"translations": "uf-ru", "english": "1"})
        pg.goto(at(QRU))
        answered(pg)
        pg.wait_for_function("() => document.querySelectorAll('.mnlist .row[data-ftx]').length > 0")
        pg.wait_for_function("() => [...CSS.highlights.get('ub-q')].some(r => r.startContainer.parentElement.closest('p.rt[lang=ru]'))")
        m = pg.evaluate(MARKED)
        ok(m["kinds"].get("rt", 0) >= 10 and m["outside"] == 0, f"with the translation first, in its words where the English stood ({m['kinds']})")
        ok(not pg.errors, "no error in the page" + (f": {pg.errors[:2]}" if pg.errors else ""))
        ctx.close()

        print("the running head")
        ctx = b.new_context(viewport={"width": 390, "height": 780}, service_workers="block", has_touch=True, is_mobile=True)
        ctx.add_init_script(SEEN)
        pg = ctx.new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.goto(at(Q1))
        answered(pg)
        # Two passages of two papers: a tap on each paragraph's words names
        # its paper, as a page of the text does (GitHub issue 2, item 6).
        two = pg.evaluate("""() => { const ss = [...document.querySelectorAll('.mnp')], out = [];
            for (const s of ss) if (!out.length || out[0].pn !== s.dataset.pn) {
              out.push({ i: ss.indexOf(s), pn: s.dataset.pn, want: (s.dataset.pn ? 'Paper ' + s.dataset.pn : '') + s.dataset.pt, au: s.dataset.pa || '' });
              if (out.length === 2) break; }
            return out; }""")
        for x in two:
            para = pg.locator(".mnp").nth(x["i"]).locator("p.t[id]").first
            para.scroll_into_view_if_needed()
            box = para.bounding_box()
            pg.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            pg.wait_for_timeout(300)
            got = pg.evaluate("""() => { const h = document.querySelector('.runhead');
                return h && !h.hidden ? { pn: h.querySelector('.pn').textContent, au: h.querySelector('.au').textContent,
                                           link: !!h.querySelector('.mid a') } : null; }""")
            ok(got and got["pn"] == x["want"] and got["au"] == x["au"] and not got["link"],
               f"a tap on a passage of Paper {x['pn']} names it and its author in the running head: {got}")
            pg.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            pg.wait_for_timeout(200)
        # The Contents (GitHub issue 2, item 3, 2026-12-03): the whole book,
        # nothing marked, until the head's reference opens them at the
        # paragraph's paper with its section marked; Back puts the paragraph
        # back where it stood and asks nothing again, and Forward opens them
        # again.
        posts = []
        pg.on("request", lambda r: posts.append(r.url) if r.method == "POST" else None)
        r = pg.evaluate(RAIL)
        ok(r["here"] == [] and r["open"] == 0 and not r["shown"] and "reader" not in r["main"].split(),
           f"the Contents are the whole book, folded, every part shut, nothing marked, and the page no reader's: {r}")
        para = pg.locator(".mnp").nth(two[-1]["i"]).locator("p.t[id]").first
        pid = para.get_attribute("id")
        want = ["/" + pid.split(":")[0], "/" + pid.split(".")[0]]
        para.scroll_into_view_if_needed()
        box = para.bounding_box()
        pg.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        pg.wait_for_timeout(300)
        top0 = pg.evaluate("i => document.getElementById(i).getBoundingClientRect().top", pid)
        pg.tap(".runhead .ref")
        pg.wait_for_function("document.querySelectorAll('.rail li.here').length === 2")
        pg.wait_for_timeout(200)
        r = pg.evaluate(RAIL)
        ok(r["shown"] and r["here"] == want and abs(r["top"] - 780 / 6) < 40,
           f"the head's reference opens them at {pid}'s paper, its section marked, a sixth of the way down: {r['here']}, {r['top']:.0f} px")
        pg.go_back()
        pg.wait_for_timeout(300)
        top1 = pg.evaluate("i => document.getElementById(i).getBoundingClientRect().top", pid)
        ok(not pg.evaluate(RAIL)["shown"] and abs(top1 - top0) < 3 and not posts,
           f"Back folds them and puts the paragraph back where it stood, asking nothing: {top1:.0f} px for {top0:.0f}, {posts}")
        pg.go_forward()
        pg.wait_for_timeout(300)
        r = pg.evaluate(RAIL)
        ok(r["shown"] and r["here"] == want and not posts, f"Forward opens them again at the paper: {r['here']}")
        pg.go_back()
        pg.wait_for_timeout(300)
        pg.locator(".mnp p.t[id]").first.scroll_into_view_if_needed()
        box = pg.locator(".mnp p.t[id]").first.bounding_box()
        pg.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        pg.wait_for_timeout(300)
        before = pg.evaluate("() => document.querySelector('.mnp').outerHTML.slice(0, 300)")
        ok(pg.evaluate("() => !document.querySelector('.runhead').hidden"), "the head is up before the next question")
        pg.evaluate("q => { location.hash = 'q=' + encodeURIComponent(q); }", Q2)
        pg.wait_for_function("b => document.querySelector('.mnp') && document.querySelector('.mnp').outerHTML.slice(0, 300) !== b", arg=before, timeout=20000)
        pg.wait_for_timeout(250)
        ok(pg.evaluate("() => document.querySelector('.runhead').hidden") and not pg.errors,
           f"a new answer takes the head away with the paragraph it named {pg.errors}")
        # The head's search box (GitHub issue 2, item 5): the question in it,
        # By meaning ticked, and a question entered there asked here, the head
        # going with the answer it named.
        para = pg.locator(".mnp p.t[id]").first
        para.scroll_into_view_if_needed()
        box = para.bounding_box()
        pg.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        pg.wait_for_timeout(300)
        x = pg.evaluate("""() => { const f = document.querySelector('.runhead:not([hidden]) form.find');
            return f && { val: f.querySelector('input[name="q"]').value, tick: f.querySelector('.bym input').checked }; }""")
        ok(x and x["val"] == Q2 and x["tick"], f"the head's search box holds the question, By meaning ticked: {x}")
        before = pg.evaluate("() => document.querySelector('.mnp').outerHTML.slice(0, 300)")
        pg.locator(".runhead form.find input[name='q']").fill(Q1)
        pg.keyboard.press("Enter")
        pg.wait_for_function("b => document.querySelector('.mnp') && document.querySelector('.mnp').outerHTML.slice(0, 300) !== b", arg=before, timeout=20000)
        pg.wait_for_timeout(250)
        s = pg.evaluate(STATE)
        ok(pg.evaluate("() => document.querySelector('.runhead').hidden") and s["box"] == Q1 and s["hash"] == "#q=" + Q1 and not pg.errors,
           f"a question entered there is asked on the page, in the header's box and the address, and the head goes ({s['hash']})")
        ctx.close()
        # On a desk the rail beside the answer scrolls to the paper.
        ctx, pg = fresh(b)
        pg.goto(at(Q1))
        answered(pg)
        para = pg.locator(".mnp p.t[id]").nth(4)
        pid = para.get_attribute("id")
        para.scroll_into_view_if_needed()
        para.click()
        pg.wait_for_timeout(600)
        pg.click(".runhead .ref")
        pg.wait_for_function("document.querySelectorAll('.rail li.here').length === 2")
        pg.wait_for_timeout(200)
        r = pg.evaluate(RAIL)
        ok(r["here"] == ["/" + pid.split(":")[0], "/" + pid.split(".")[0]] and abs(r["intop"] - r["rh"] / 6) < 40 and not pg.errors,
           f"on a desk the reference scrolls the Contents beside the answer to {pid}'s paper, its section marked: {r['here']}, {r['intop']:.0f} px of {r['rh']}")
        ctx.close()

        print("the lists' width")
        # Beside the Contents (GitHub issue 2, item 3) the passages' text is
        # as wide as a section page's in the same window and Width: at 1280
        # px narrower than the measure, Full or Measured, as there.
        for width, want in (("full", "past the measure"), ("measure", "at the measure")):
            for mw in (1280, 1920):
                ctx, pg = fresh(b, mw, 900, settings={"width": width})
                sec = text_track(ctx)
                lead = lead_then_q1(pg)
                o = pg.evaluate("""() => { const w = s => { const e = document.querySelector(s); return e ? Math.round(e.getBoundingClientRect().width) : 0; };
                    return {main: w('main.meaning .railmain'),
                            grid: w('.mnp .grid'), text: w('.mnp p.t'), kjv: w('.mnbible .hits'), ix: w('.mnentries'),
                            wide: document.documentElement.scrollWidth - document.documentElement.clientWidth}; }""")
                o["measure"], o["section"] = pg.evaluate(MEASURE), sec
                same = abs(o["kjv"] - o["text"]) <= 2 and abs(o["ix"] - o["text"]) <= 2 and o["wide"] <= 0 and abs(o["text"] - sec) <= 2
                if mw == 1920:
                    same = same and (o["kjv"] > o["measure"] + 50 if width == "full" else abs(o["kjv"] - o["measure"]) <= 2)
                ok(same, f"Width {'Full' if width == 'full' else 'Measured'}, {mw} px: the lists as wide as the passages' text, as a section page's"
                         + (f", {want}" if mw == 1920 else "") + f" ({o})")
                ok(abs(lead["lead"] - o["text"]) <= 2 and abs(lead["tries"] - o["text"]) <= 2,
                   f"and before a question what the page is and its examples as wide as the passages' text ({lead}, the text {o['text']})")
                ctx.close()
        ctx, pg = fresh(b, 1920, 900, settings={"width": "full", "margin": "off"})
        lead = lead_then_q1(pg)
        o = pg.evaluate("""() => { const w = s => Math.round(document.querySelector(s).getBoundingClientRect().width);
            return {main: w('main.meaning .railmain'), text: w('.mnp p.t'), kjv: w('.mnbible .hits'), ix: w('.mnentries')}; }""")
        ok(abs(o["kjv"] - o["text"]) <= 2 and abs(o["ix"] - o["text"]) <= 2 and abs(o["text"] - o["main"]) <= 2
           and abs(lead["lead"] - o["main"]) <= 2,
           f"Width Full with the index folded: the passages, the lists, and before a question what the page is, all but the Contents ({o}, {lead})")
        ctx.close()
        ctx, pg = fresh(b, 390, 844, settings={"width": "full"})
        lead = lead_then_q1(pg)
        o = pg.evaluate("""() => { const w = s => Math.round(document.querySelector(s).getBoundingClientRect().width);
            return {text: w('.mnp p.t'), kjv: w('.mnbible .hits'), ix: w('.mnentries'), wide: document.documentElement.scrollWidth - document.documentElement.clientWidth}; }""")
        ok(abs(o["kjv"] - o["text"]) <= 2 and abs(o["ix"] - o["text"]) <= 2 and abs(lead["lead"] - o["text"]) <= 2 and o["wide"] <= 0,
           f"and on a phone ({o}, {lead})")
        ctx.close()

        print("the switches")
        # What has a box, never what class it has (CLAUDE.md trap 85): the
        # entries beside the passages, and the links of the index's own list.
        BESIDE = "() => [...document.querySelectorAll('.mnlist .row > .a')].filter(a => a.getClientRects().length).length"
        LISTED = "() => [...document.querySelectorAll('.mnix a')].filter(a => a.getClientRects().length).length"
        ctx, pg = fresh(b, settings={"index": False, "biblesearch": False})
        pg.goto(at(Q1))
        answered(pg)
        s = pg.evaluate(STATE)
        margin, listed = pg.evaluate(BESIDE), pg.evaluate(LISTED)
        ok(margin == 0, "Index and appendices off: no entries beside the passages, no margin")
        ok(s["ix"] and listed >= 3, f"and the index's own list stands, the search's switch being on ({listed} entries)")
        ok(s["kjv"] == 0, "The Bible in search results off: no list of the King James Version")
        ok(s["passages"] >= 10, "the passages stand")
        ctx.close()
        ctx, pg = fresh(b, settings={"indexsearch": False})
        pg.goto(at(Q1))
        answered(pg)
        s = pg.evaluate(STATE)
        margin, listed = pg.evaluate(BESIDE), pg.evaluate(LISTED)
        top = pg.evaluate("""() => Math.round(document.querySelector('.mnanswer > .mntext').getBoundingClientRect().top
            - document.querySelector('.mnout').getBoundingClientRect().top)""")
        ok(not s["ix"] and listed == 0, "Index and appendices in search results off: no list of the index's entries")
        ok(margin >= 1, f"and the entries that brought a passage still stand beside it ({margin})")
        ok(top == 0 and s["passages"] >= 10, f"the passages stand, at the answer's top ({top} px under it)")
        ctx.close()
        ctx, pg = fresh(b, settings={"index": False, "indexsearch": False})
        pg.goto(at(Q1))
        answered(pg)
        s = pg.evaluate(STATE)
        ok(not s["ix"] and pg.evaluate(LISTED) == 0 and pg.evaluate(BESIDE) == 0 and s["passages"] >= 10,
           "both off: the book's passages alone")
        ctx.close()

        print("in Russian")
        ctx, pg = fresh(b, 390, 844, settings={"lang": "ru"})
        pg.goto(at(QRU))
        answered(pg)
        s = pg.evaluate(STATE)
        h1 = pg.evaluate("() => [...document.querySelectorAll('main.meaning h1 *')].filter(x => x.getClientRects().length).map(x => x.textContent).join('')")
        ok(h1 == "Поиск по смыслу" and s["words"] == "ru" and s["passages"] >= 10 and s["wide"] <= 0,
           f"a Russian question, the interface in Russian, a phone's width ({s['passages']} passages, first {s['first']})")
        ok("5:3.3" in s["ids"] or "143:7.7" in s["ids"], "and the passage that says how prayer and worship differ among them")
        ctx.close()

        print("the network taken away, and a question too long")
        ctx, pg = fresh(b)
        track = text_track(ctx)
        pg.goto(BASE + "/meaning")
        pg.wait_for_function("() => window.ubMeaning")
        ctx.set_offline(True)
        pg.locator(HBOX).fill(Q1)
        pg.keyboard.press("Enter")
        pg.wait_for_function("() => !document.querySelector('.mnsay').hidden && !/Looking/.test(document.querySelector('.mnsay').textContent)")
        s = pg.evaluate(STATE)
        ok("needs the network" in s["say"] and not s["passages"], "offline the page says Search by meaning needs the network")
        say = pg.evaluate("() => Math.round(document.querySelector('.mnsay').getBoundingClientRect().width)")
        ok(abs(say - track) <= 2, f"in the text's track, as wide as a section page's text ({say} px)")
        ctx.set_offline(False)
        pg.locator(HBOX).press("Enter")
        answered(pg)
        ok(pg.evaluate(STATE)["passages"] >= 10, "and answers when the network is back")
        pg.goto(at("x" * 301))
        pg.wait_for_function("() => !document.querySelector('.mnsay').hidden")
        ok("300" in pg.evaluate(STATE)["say"], "a question over 300 characters is refused in words, and not sent")
        ctx.close()

        print("the ways in")
        for lang in ("en", "ru"):
            for w in (320, 390, 836, 1280):
                for size in ("90", "100", "112.5", "125"):
                    ctx, pg = fresh(b, w, 800, {"lang": lang, "uisize": size})
                    pg.goto(BASE + "/1:0")
                    pg.wait_for_selector(".find .bym:not([hidden])")
                    pg.wait_for_timeout(150)
                    o = pg.evaluate("""() => { const f = document.querySelector('.find input[name="q"]').getBoundingClientRect(),
                        a = document.querySelector('.find .bym'), r = a.getBoundingClientRect(), t = a.querySelector('input').getBoundingClientRect(),
                        e = document.elementFromPoint(t.left + t.width / 2, t.top + t.height / 2);
                        return {in: r.left >= f.left && r.right <= f.right + .5 && r.top >= f.top - .5 && r.bottom <= f.bottom + .5,
                                under: e === a.querySelector('input'), room: Math.round(r.left - f.left - parseFloat(getComputedStyle(document.querySelector('.find input[name="q"]')).paddingLeft)),
                                wide: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                                words: [...a.querySelectorAll('span *')].filter(x => x.getClientRects().length).map(x => x.textContent).join('')}; }""")
                    ok(o["in"] and o["under"] and o["wide"] <= 0 and o["room"] >= 70 and o["words"],
                       f"{lang} {w} px, {size}%: the tick inside the box and under the pointer, {o['room']} px to type in"
                       + ("" if o["in"] and o["under"] and o["wide"] <= 0 and o["room"] >= 70 else f" ({o})"))
                    ctx.close()
        ctx, pg = fresh(b, 390, 844)
        pg.goto(BASE + "/1:0")
        pg.wait_for_selector(".find .bym:not([hidden])")
        box, tick = pg.locator('.find input[name="q"]'), pg.locator(".find .bym input")
        ok(not tick.is_checked() and "citation" in box.get_attribute("placeholder"), "the tick is off at first, the box the ordinary search's")
        box.fill("prayer")
        pg.keyboard.press("Enter")
        pg.wait_for_url(lambda u: "/search?q=prayer" in u)
        ok(True, "not ticked, Enter is the ordinary search")
        pg.goto(BASE + "/1:0")
        pg.wait_for_selector(".find .bym:not([hidden])")
        pg.locator(".find .bym").click()
        ok(tick.is_checked() and "question" in box.get_attribute("placeholder")
           and pg.evaluate("() => document.activeElement === document.querySelector('.find input[name=\"q\"]')"),
           "ticked: the box says it takes a question, and has the keys")
        pg.keyboard.type("  life after   death ")
        pg.keyboard.press("Enter")
        pg.wait_for_url(lambda u: "/meaning#q=" in u)
        answered(pg)
        s = pg.evaluate(STATE)
        ok(s["box"] == "life after death" and s["hash"] == "#q=life after death", "ticked, Enter asks the box's words by meaning")
        ok(pg.locator(".find .bym input").is_checked() and pg.locator('.find input[name="q"]').input_value() == "life after death",
           "the tick is kept on the next page, and the header's box holds the question")
        first = s["first"]
        pg.locator('.find input[name="q"]').fill("mercy")
        pg.keyboard.press("Enter")
        pg.wait_for_function("(f) => { const p = document.querySelector('.mnlist p.t[id]'); return p && p.id !== f; }", arg=first)
        ok(pg.evaluate(STATE)["hash"] == "#q=mercy", "on the page itself the header's box asks again")
        n = len([a for a in pg.asked if a[0] == "POST"])
        pg.locator('.find input[name="q"]').press("Enter")
        pg.wait_for_timeout(600)
        ok(len([a for a in pg.asked if a[0] == "POST"]) == n + 1, "and the same words again are asked again")
        leaked = [a[1] for a in pg.asked if "mercy" in a[1] or "death" in urllib.parse.unquote(a[1])]
        ok(not leaked, "no question from the header's box in any address asked of the server" + (f": {leaked[:2]}" if leaked else ""))
        pg.goto(BASE + "/101:4")
        pg.wait_for_selector(".find .bym:not([hidden])")
        ok(pg.locator(".find .bym input").is_checked(), "the tick is the same on a page of the text")
        pg.locator('.find input[name="q"]').fill("")
        pg.keyboard.press("Enter")
        pg.wait_for_url(BASE + "/meaning")
        ok(True, "ticked with the box empty, Enter goes to the page")
        pg.locator(".find .bym").click()
        ok(not pg.locator(".find .bym input").is_checked(), "unticked")
        pg.goto(BASE + "/1:0")
        pg.wait_for_selector(".find .bym:not([hidden])")
        ok(not pg.locator(".find .bym input").is_checked() and "citation" in pg.locator('.find input[name="q"]').get_attribute("placeholder"),
           "and it stays unticked, the box the ordinary search's again")
        ctx.close()
        ctx, pg = fresh(b, 390, 844, {"lang": "ru"})
        pg.goto(BASE + "/1:0")
        pg.wait_for_selector(".find .bym:not([hidden])")
        pg.locator(".find .bym").click()
        ok("вопрос" in pg.locator('.find input[name="q"]').get_attribute("placeholder"), "in Russian the box says so in Russian")
        ctx.close()
        ctx, pg = fresh(b, 390, 844)
        pg.goto(BASE + "/")
        tile = pg.locator('.ftiles a[href="/meaning"]')
        ok(tile.count() == 1 and tile.locator("svg").count() == 1, "the home page has its tile, with its drawing")
        tile.click()
        pg.wait_for_url(BASE + "/meaning")
        pg.wait_for_function("() => window.ubMeaning")
        box, tick = pg.locator(HBOX), pg.locator(".find .bym input")
        ok(tick.is_checked() and pg.evaluate("() => localStorage.getItem('ub_bym')") is None,
           "come by the tile with nothing kept, the header's box is ticked By meaning on the page")
        box.fill("prayer")
        pg.keyboard.press("Enter")
        pg.wait_for_function("() => decodeURIComponent(location.hash) === '#q=prayer'")
        answered(pg)
        ok(pg.evaluate(STATE)["box"] == "prayer", "and a question typed in it and entered is asked by meaning")
        pg.goto(BASE + "/1:0")
        pg.wait_for_selector(".find .bym:not([hidden])")
        ok(not tick.is_checked() and "citation" in box.get_attribute("placeholder"),
           "on a page of the text the tick is what the device keeps, off")
        pg.goto(BASE + "/search?q=life%20after%20death")
        ok(pg.locator(".results .bymeaning a").get_attribute("href") == "/meaning#q=life%20after%20death",
           "the ordinary search's results have the line, with the same words")
        pg.locator(".results .bymeaning a").click()
        pg.wait_for_url(lambda u: "/meaning#q=" in u)
        answered(pg)
        ok(pg.evaluate(STATE)["box"] == "life after death" and tick.is_checked(), "which asks them, the box ticked and holding them")
        pg.locator(".find .bym").click()
        ok(not tick.is_checked() and "citation" in box.get_attribute("placeholder"), "unticked by hand on the page")
        box.fill("prayer")
        pg.keyboard.press("Enter")
        pg.wait_for_url(lambda u: "/search?q=prayer" in u)
        ok(True, "Enter there is the ordinary search")
        ok(not pg.errors, "no error in the page" + (f": {pg.errors[:2]}" if pg.errors else ""))
        ctx.close()
        b.close()
    return 1 if fails else 0


NO_COPY = """
import pathlib, sys
import uvicorn
import ubsite.app as A
A.OFFLINE = pathlib.Path(sys.argv[1])
uvicorn.run(A.app, host="127.0.0.1", port=int(sys.argv[2]), log_level="warning")
"""


def main() -> int:
    env = dict(os.environ, UB_VISITS="off")
    env.pop("UB_MEANING", None)
    srv = subprocess.Popen([str(ROOT / ".venv" / "bin" / "python"), "-c", NO_COPY,
                            str(ROOT / "var" / "no-offline-copy"), str(PORT)], cwd=ROOT, env=env)
    try:
        for _ in range(300):
            try:
                with urllib.request.urlopen(BASE + "/healthz", timeout=1) as r:
                    if json.load(r).get("meaning") is True:
                        break
            except OSError:
                pass
            time.sleep(0.2)
        else:
            print("the server did not load the model (var/embed/bge-m3/, var/embed.db)")
            return 1
        return run()
    finally:
        srv.terminate()
        srv.wait()


if __name__ == "__main__":
    rc = main()
    print("FAILED: " + "; ".join(fails) if fails else "all good")
    sys.exit(rc)
