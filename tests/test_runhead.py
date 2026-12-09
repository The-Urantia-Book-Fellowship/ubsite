"""The running head on demand (ub.js tapHead, 2026-10-31): a tap on the text
shows the book's running head over the top of the window, the paragraph's
reference, the paper's number, title and author, and the gear, and a tap or
two lines of reading hides it; since 2026-11-01 the reference is a button to
the Contents (toContents) and the site's mark beside the gear a link home.
It is built by ub.js from what the page carries and kept on <body>, so that
no template names it and no stored page of the offline copy moves with it
(CLAUDE.md trap 29).  These hold the static facts: the stylesheet hides it in
print and tints the paragraph it names as a search hit; the script names its
interface words as literals, in the form test_l10n and app.py read, and
appends the head to the body; and no template knows of it.  Chrome is driven through the gesture itself by
tools/runhead_e2e.py, which is not a gate.
"""

import re
import unittest

from test_appendix_pages import ROOT

CSS = (ROOT / "ubsite" / "static" / "ub.css").read_text()
JS = (ROOT / "ubsite" / "static" / "ub.js").read_text()


class RunningHead(unittest.TestCase):
    def test_hidden_in_print(self):
        start = CSS.index("@media print {")
        block = CSS[start:CSS.index("\n}\n", start)]
        self.assertRegex(block, r"[^\n]*\.runhead[^\n]*display: none")

    def test_named_paragraph_is_tinted_as_a_hit(self):
        self.assertIn("p.t.hit, p.t.named, .rc p.rt.hit, .rc p.rt.named, .tf p.rt.named, p.kv.hit, p.kv.named {", CSS)

    def test_the_paragraph_arrived_at_is_let_go_of_by_itself(self):
        # Tigran, 2026-11-19: the mark of the paragraph a link arrived at
        # goes after five seconds, fading; one tapped (.named) stays.  The
        # columns' second placing (arrive(true)) neither marks again nor
        # counts again, and arrive() as a listener is handed no event for it.
        self.assertIn("var HIT_HOLD = 5000,", JS)
        self.assertIn("p.t.hit.hitgo, .rc p.rt.hit.hitgo, p.kv.hit.hitgo { background-color: transparent;", CSS)
        self.assertIn(".verse p.t.hit.hitgo::before { background-color: transparent;", CSS)
        self.assertNotRegex(CSS, r"\.named[^{]*\.hitgo|\.hitgo[^{]*\.named")
        self.assertIn("if (!again) hitLater();", JS)
        self.assertEqual(JS.count("arrive(true)"), 2)
        self.assertNotIn("addEventListener('ub:page', arrive)", JS)
        unhit = JS[JS.index("function unhit() {"):JS.index("// True when the tap was the head's")]
        self.assertIn("clearTimeout(hitTimer);", unhit)

    def test_a_translation_tapped_in_the_fold_is_named_too(self):
        # The fold under a paragraph is how a phone shows a translation, and
        # a tap on its text did nothing there (Tigran, 2026-11-17): its
        # paragraphs are text, its tabs, names and the room about them not.
        self.assertIn("function inFold(t) { return !!t.closest('.tf') && !t.closest('.tf p.rt'); }", JS)
        head = JS[JS.index("function tapHead(ev) {"):JS.index("// The second press of a mouse's double-click")]
        self.assertIn("|| inFold(t) ||", head)
        self.assertNotIn(".tf", head)
        # A fold drawn again or shut takes the head of a paragraph in it.
        self.assertIn("if (headP && panel.contains(headP)) hideHead();", JS)
        self.assertIn("if (headP && tf.contains(headP)) hideHead();", JS)

    def test_a_translations_head_is_its_own(self):
        # The paper's number, title and author as the translation has them,
        # from the fragment its paragraph was drawn from, never the English
        # (Tigran, 2026-11-17: "the page header is from English even on the
        # Russian text"); the English only where the fragment cannot be had.
        # A translation's line, its first text's too, which has the id
        # (2026-11-20); the English's own head for the English, "up".
        # Not a verse of the Bible's, whose line names its version too (2026-11-21).
        self.assertIn("if (p.dataset.k && p.dataset.k !== 'up' && p.dataset.ref && !p.classList.contains('kv')) headTr(p);", JS)
        tr = JS[JS.index("function headTr(p) {"):JS.index("function showHead(p) {")]
        self.assertIn("trFetch(sec, p.dataset.ref.split('.')[0]).then(function (got) {", tr)
        self.assertIn("var g = got.h[k];", tr)
        self.assertIn("if (headP !== p) return;", tr)
        self.assertIn("num: g.paper ? '<b>' + g.paper + '</b>' : ''", tr)
        self.assertIn("function () { if (headP === p) headSay(en); }", tr)
        # The dash before the title is drawn where an element comes before it.
        self.assertIn('.runhead .tt:not(:first-child)::before { content: " – "; }', CSS)
        self.assertIn(".runhead .pn b { font-weight: inherit; }", CSS)

    def test_a_page_without_a_papers_head_names_the_paper_alike(self):
        # A reading path and an answer of Search by meaning have no paper's
        # head: the head takes the paper's number, title and author from the
        # run of paragraphs the paragraph stands in (_text.html paperdata), as
        # a page of the text's takes them from its head, never a link's words
        # (GitHub issue 2, item 6: a path's head was its running head's link,
        # underlined, and an answer's was empty).
        head = JS[JS.index("function headOf(p) {"):JS.index("function buildHead() {")]
        self.assertIn("document.querySelectorAll('main [data-pt]')", head)
        self.assertIn("num: at.dataset.pn ? '<b>Paper ' + at.dataset.pn + '</b>' : ''", head)
        self.assertIn("title: at.dataset.pt, author: at.dataset.pa || ''", head)
        self.assertNotIn("innerHTML", head.replace(".papernum').innerHTML", ""))
        self.assertNotIn("rh-paper", JS)
        text = (ROOT / "ubsite" / "templates" / "_text.html").read_text()
        self.assertIn('{% if n %} data-pn="{{ n }}"{% endif %} data-pt="{{ title }}"{% if author %} data-pa="{{ author }}"{% endif %}', text)
        for name, call in (("path.html", "{{ paperdata(it.paper, it.paper_title, it.author) }}"),
                           ("_meaning.html", "{{ paperdata(x.paper_n, x.paper_title, x.paper_author) }}")):
            self.assertIn(call, (ROOT / "ubsite" / "templates" / name).read_text(), name)
        # A new answer takes away the paragraph the head named.
        self.assertIn("document.addEventListener('ub:meaning', hideHead);", JS)

    def test_full_screen_between_the_gear_and_home(self):
        # Tigran, 2026-12-09: the way out of full screen from the middle of a
        # paper, and the way in ("I would be able to enter it, not just leave
        # it").  The header's own corners, clicked, wherever they are shown;
        # tools/runhead_e2e.py goes in and out by them.
        build = JS[JS.index("function buildHead() {"):JS.index("function headSay(")]
        self.assertIn("if (fsBtn && !fsBtn.hidden) {", build)
        self.assertIn("full.className = 'fscreen';", build)
        self.assertIn("full.setAttribute('aria-pressed', String(fsNow()));", build)
        self.assertIn("full.addEventListener('click', function () { hideHead(); fsBtn.click(); });", build)
        self.assertLess(build.index("ctl.appendChild(btn);"), build.index("ctl.appendChild(full);"))
        self.assertLess(build.index("ctl.appendChild(full);"), build.index("ctl.appendChild(home);"))
        # Kept in step with the header's as the page goes in and out.
        self.assertIn("var on = fsNow(), hb = document.querySelector('.runhead .fscreen');", JS)
        self.assertIn("if (hb) hb.setAttribute('aria-pressed', String(on));", JS)
        # The first tap of a page that brings full screen back is never one on the corners, here or there.
        self.assertIn("t.closest('a[href], .fscreen')", JS)
        # And Help's example has them where the head has.
        eg = (ROOT / "ubsite" / "templates" / "help.html").read_text()
        eg = eg[eg.index('<div class="runhead"'):]
        self.assertLess(eg.index('<span class="set">'), eg.index('<span class="fscreen">'))
        self.assertLess(eg.index('<span class="fscreen">'), eg.index('<a class="home"'))

    def test_room_about_each_control_where_the_window_has_it(self):
        # Tigran, 2026-12-09: "too close to each other and it is easy to miss
        # them when tapping ... on wider screens, can they be made a little
        # bit more spaced apart?"  The room is each control's own, a gap
        # between them being the head's, where a tap hides it.
        self.assertIn(".runhead .ctl { display: flex; align-items: start; gap: .15rem; justify-self: end; margin: -.3rem -.3rem 0 0; }", CSS)
        self.assertIn("@media (min-width: 40rem) {\n"
                      "  .runhead { grid-template-columns: minmax(8.1rem, auto) 1fr minmax(8.1rem, auto); }\n"
                      "  .runhead .ctl { gap: 0; margin-right: -.7rem; }\n"
                      "  .runhead :is(.set, .fscreen, .home) { padding-inline: .75rem; }\n}", CSS)

    def test_the_gear_comes_first(self):
        # As it is the first of the header's controls (Tigran, 2026-11-17).
        self.assertLess(JS.index("ctl.appendChild(btn);"), JS.index("ctl.appendChild(home);"))
        page = (ROOT / "ubsite" / "templates" / "help.html").read_text()
        eg = page[page.index('<div class="runhead"'):]
        self.assertLess(eg.index('<span class="set">'), eg.index('<a class="home"'))
        base = (ROOT / "ubsite" / "templates" / "base.html").read_text()
        ctl = base[base.index('<div class="ctl">'):]
        self.assertLess(ctl.index('class="gear"'), ctl.index('class="langmenu"'))

    def test_a_translation_tapped_in_columns_is_named_alone(self):
        # Never the English beside it (Tigran, 2026-11-08): its own reference
        # in the head, and Back from the Contents kept by the row's English.
        self.assertIn("return t.closest('p.t[id], p.t[data-ref], .rc p.rt, .tf p.rt, p.kv[id], p.kv[data-ref]') ||", JS)
        # A verse of the Bible names itself as its version numbers it, the
        # Synodal's 22:1 on the KJV's Psalm 23, a title its chapter (2026-11-21).
        self.assertIn("? (p.dataset.ref || '').replace(/:0$/, '') : p.id || p.dataset.ref;", JS)
        self.assertIn("toContents(p && (p.id ? p : document.getElementById(p.dataset.ref)), p && p.dataset.k || '');", JS)

    def test_a_tap_on_a_title_names_its_own_sections_first_paragraph(self):
        # Never the first on the screen, which above a title is a paragraph
        # of the section before (Tigran, 2026-11-15); under a translation's
        # title in columns, that translation's.  tools/compare_e2e.py clicks.
        js = (ROOT / "ubsite/static/ub.js").read_text()
        self.assertIn("paraCol((row = t.closest('.grid > .row')) && row.querySelector('p.t[id]'), x) || paraUnder(t, y, x);", js)
        self.assertIn("if (r.height && r.bottom > y) return paraCol(ps[i], x);", js)
        self.assertIn("""own = sec && sec.querySelector('.rc[data-k="' + ch.dataset.k + '"] p.rt')""", js)
        self.assertIn("      p = paraOf(t, ev.clientY, ev.clientX);\n", js)
        self.assertIn("showHead(paraOf(t, ev.clientY, ev.clientX) || firstOnScreen());", js)
        self.assertNotIn("paraOf(t)", js)

    def test_a_tap_in_a_columns_empty_room_names_that_columns_paragraph(self):
        # Between two sections, above a translation's title, beside a cell:
        # the paragraph named is the one of the column the tap fell in, never
        # the English whichever it was (Tigran, 2026-11-18).  By the row's own
        # cells, half the room between two columns to each; the English where
        # the column has not the paragraph, past the last column, in the
        # margin, and on a page not in columns.  The room is measured: a row
        # is a subgrid, whose own column-gap computes to normal.
        # tools/runhead_e2e.py clicks.
        col = JS[JS.index("function paraCol(p, x) {"):JS.index("// The first paragraph on the screen")]
        # Since 2026-11-20 any text may stand in any column, the English too:
        # the columns are the row's own, whichever text, left to right.
        self.assertIn("var row = p && p.closest('article.cmp .grid > .row'), cols, edge = 0, at = null, i, r, ref;", col)
        self.assertIn("row.querySelectorAll(':scope > :is(p.t, .verse, .rc[data-k])')", col)
        self.assertIn("if (!row || !(x >= 0)) return p;", col)
        self.assertIn("if (!i || x >= (edge + r.left) / 2) at = cols[i];", col)
        self.assertIn("if (!at || x >= edge) return p;", col)
        self.assertNotIn("columnGap", col)
        self.assertIn("""return at.querySelector('p[data-ref="' + ref + '"], p[id="' + ref + '"]') || at.querySelector('p.rt, p.t') || p;""", col)

    def test_the_contents_mark_the_section_of_the_paragraph_named(self):
        # On the whole paper's page the mark was the section at the window's
        # top alone, and a wide window has the end of one there and the next
        # under it: 0:6.2 named, the Contents marked section 5 (Tigran,
        # 2026-11-18).  A paragraph named holds the mark while it is on the
        # screen, and the Contents opened at an entry of the history take it
        # from the entry's paragraph.
        show = JS[JS.index("function showHead(p) {"):JS.index("function hideHead() {")]
        self.assertIn("railMarkOf(p);", show)
        to = JS[JS.index("function toContents(p, k) {"):JS.index("// The place the address names")]
        self.assertIn("q = p || (contentsAt && document.getElementById(contentsAt.p));\n    railMarkOf(q);", to)
        of = JS[JS.index("function railMarkOf(p) {"):JS.index("  railMark();\n")]
        self.assertIn("var s = p && p.closest && p.closest('article.whole > section[id]');", of)
        self.assertIn("railMarkP = p;\n    railMarkAt = s;\n    railPut(s);", of)
        mark = JS[JS.index("function railMark() {"):JS.index("function railPut(s) {")]
        self.assertIn("if (r && r.height && r.bottom > 0 && r.top < innerHeight) return;\n      railMarkP = null;", mark)
        self.assertLess(mark.index("railMarkP = null;"), mark.index("if (s === railMarkAt) return;"))
        self.assertIn("document.addEventListener('ub:swap', function () { railMarkAt = railMarkP = null; railMark(); });", JS)

    def test_contents_with_no_paper_of_their_own_are_marked_from_the_paragraph(self):
        # A reading path and an answer of Search by meaning have the whole
        # book for Contents, nothing marked (GitHub issue 2, item 3,
        # 2026-12-03): the reference marks the paragraph's paper and section
        # as it opens them, and they are placed again once the paper's
        # sections are in, as once a translation's titles are.  Nowhere else:
        # a page of the text has its own marks.
        to = JS[JS.index("function toContents(p, k) {"):JS.index("// The place the address names")]
        self.assertIn("opened = q && railAt(rail, q);", to)
        self.assertIn("if (drawn || opened) Promise.all([drawn, opened]).then(function () {", to)
        at = JS[JS.index("function railAt(rail, p) {"):JS.index("  railMark();\n")]
        self.assertIn("if (!m || !rail.closest('main.railed')) return null;", at)
        self.assertIn("return railSecs(d).then(function () {", at)
        # One asking for a paper's sections, whoever asks, the reader's
        # chevron leaving for the paper where it fails, the head never.
        self.assertIn("railSecs(d).catch(function () { if (a) location.href = a.href; });", JS)
        self.assertEqual(JS.count("fetch('/rail/' + n + "), 1)
        for page in ("path.html", "meaning.html"):
            html = (ROOT / "ubsite" / "templates" / page).read_text()
            self.assertIn("{{ rail(book(), none, none, none) }}", html, page)
            self.assertRegex(html, r'<main class="[^"]*\brailed\b', page)
            self.assertNotRegex(html, r'<main class="[^"]*\breader\b', page)

    def test_a_contents_link_is_told_by_the_address_the_rail_gave_it(self):
        # The Whole paper handler rewrites a link as it is clicked and leaves
        # it so (CLAUDE.md, trap 44): the Contents drawn in a translation knew
        # /0:6 and not /0#0:6, and a section once followed stayed in English
        # among the translation's titles (Tigran, 2026-11-18, his phone).
        self.assertIn("if (!hrefWas.has(a)) hrefWas.set(a, a.getAttribute('href'));", JS)
        self.assertLess(JS.index("hrefWas.set(a, a.getAttribute('href'));"), JS.index("a.href = to;"))
        self.assertIn("var m = RE_RAILA.exec(hrefWas.get(a) || a.getAttribute('href'));", JS)

    def test_a_double_click_is_never_a_tap(self):
        # A mouse's click shows the head after DBL, which the second press
        # cancels; Ctrl+X takes the head away, or it covers the box at the
        # page's top (Tigran, 2026-11-08).
        self.assertIn("var headSoon = 0, headBy = 0, DBL = 350;", JS)
        self.assertIn("if (!touch && (!head || head.hidden)) {", JS)
        # Not in the head itself, where a double-click selects a word of its
        # search box (GitHub issue 2, item 5).
        self.assertIn("document.addEventListener('mousedown', function (ev) {\n    if (ev.detail < 2 || (head && head.contains(ev.target))) return;\n    clearTimeout(headSoon);", JS)
        start = JS.index("function hideHead() {")
        self.assertIn("clearTimeout(headSoon);", JS[start:JS.index("}", start)])
        start = JS.index("// Ctrl+X searches")
        self.assertIn("hideHead();\n      back = { value: box.value", JS[start:])

    def test_dash_is_generated_content(self):
        # So that build/fonts.py, which reads content: strings and never a
        # script, keeps the glyph in the face.
        self.assertIn('.runhead .tt:not(:first-child)::before { content: " – "; }', CSS)
        self.assertNotIn("' – '", JS)

    def test_script_names_its_words_as_literals(self):
        self.assertIn("T.attr(head, 'aria-label', 'Running head')", JS)
        self.assertIn("T.attr(btn, 'aria-label', 'Settings')", JS)
        self.assertIn("T.attr(ref, 'title', 'Show in the contents')", JS)
        self.assertIn("T.attr(home, 'aria-label', 'Home')", JS)

    def test_reference_is_a_button_to_the_contents(self):
        # With the Contents' chevron after it, drawn and not a glyph.
        self.assertIn("ref = document.createElement('button')", JS)
        self.assertIn("ref.addEventListener('click', function () {\n      var p = headP;\n      hideHead();", JS)
        self.assertIn('.runhead .ref::after { content: "";', CSS)

    def test_home_is_the_mark_and_a_link(self):
        self.assertIn("home.href = '/'", JS)
        self.assertIn("logo = document.querySelector('.brand .logo')", JS)
        # In its own colours, the header's .logo rules (Tigran, 2026-11-01).
        self.assertNotIn(".runhead .home .logo .book", CSS)
        self.assertNotIn("currentColor; }\n.runhead .home", CSS)

    def test_the_jump_is_a_history_step(self):
        # On a phone; Back puts the paragraph back, arrive() leaves the entry's place alone.
        self.assertIn("state = { ub: 'contents', p: p.id, top: p.getBoundingClientRect().top, shown: !shut, href: location.href, k: k || '' };", JS)
        self.assertIn("if (location.href !== was.href) return;", JS)
        self.assertIn("if (contentsAt) history.replaceState(state, ''); else history.pushState(state, '');", JS)
        self.assertIn("if (contentsAt && history.state && history.state.ub === 'contents') return;", JS)
        self.assertIn("if (history.state && history.state.ub === 'contents') { contentsAt = history.state; toContents(null, history.state.k); }", JS)

    def test_the_contents_own_section_is_a_step_too(self):
        # A link in the Contents to the address their entry already has, the
        # section being read: the browser would only replace the entry, with
        # a popstate at the same address, which is Back's sign (Tigran,
        # 2026-11-17).  So it is a step of its own, as another section's is,
        # named so in its state, for Forward to it from the Contents.
        self.assertIn("var a = contentsAt && ev.target.closest && ev.target.closest('.rail a[href]'), to;", JS)
        self.assertIn("if (window.ubUnit) to = window.ubUnit(to);", JS)
        self.assertIn("if (to !== location.pathname + location.hash || a.search !== location.search) return;", JS)
        self.assertIn("history.pushState({ ub: 'place' }, '', location.href);", JS)
        self.assertIn("if (s && s.ub === 'place') { toPlace(); return; }", JS)
        # Before the same address is read as Back.
        self.assertLess(JS.index("if (s && s.ub === 'place') { toPlace(); return; }"),
                        JS.index("if (location.href !== was.href) return;"))
        self.assertEqual(len(re.findall(r"function toPlace\(", JS)), 1)

    def test_the_section_being_read_is_on_a_band(self):
        # Tinted as a paragraph named is, the section's own link alone
        # (Tigran, 2026-11-17: ink against grey was "not bold enough").
        tint = "color-mix(in oklch, var(--link) 12%, transparent)"
        m = re.search(r"\.rail li\.here > a \{([^}]*)\}", CSS)
        self.assertIsNotNone(m)
        self.assertIn("background: " + tint, m.group(1))
        self.assertIn("box-shadow: 0 0 0 .3rem " + tint, m.group(1))
        self.assertIn("p.t.hit, p.t.named, .rc p.rt.hit, .rc p.rt.named, .tf p.rt.named, p.kv.hit, p.kv.named { background: " + tint, CSS)

    def test_the_contents_open_in_the_paragraphs_translation(self):
        # From a translation's paragraph, as that translation gives its
        # contents (Tigran, 2026-11-17: "it would be nice to switch
        # automatically to that translation's variant of Contents"): for that
        # opening, the reader's own choice, `toc`, never changed by it.
        to = JS[JS.index("function toContents(p, k) {"):JS.index("// The place the address names")]
        self.assertIn("k = k && (k === 'up' || tocTicked().indexOf(k) >= 0) ? k : null;", to)
        self.assertIn("if (tocOver !== k) { tocOver = k; drawn = tocApply(); }", to)
        self.assertNotIn("ubSettings.set", to)
        # Not chosen, the first text's (2026-11-20).
        self.assertIn("var k = tocOver || load().toc || texts()[0];", JS)
        # Forward to the entry opens them in it again, Back lets go of it, and
        # so do a choice in the list and a new page.
        self.assertIn("if (s && s.ub === 'contents') { contentsAt = s; toContents(null, s.k); return; }", JS)
        self.assertIn("if (tocOver) { tocOver = null; tocApply(); }", JS)
        self.assertIn("    tocOver = null;\n    window.ubSettings.set('toc', ev.target.value === texts()[0] ? '' : ev.target.value);\n    tocApply();", JS)
        self.assertIn("document.addEventListener('ub:swap', function () { tocOver = null; tocApply(); });", JS)
        # The entry's fresh load comes after the translations are read.
        self.assertLess(JS.index("TRS.forEach(function (x) { trBy[x.key] = x; });"),
                        JS.index("toContents(null, history.state.k); }"))

    def test_the_contents_line_is_the_way_back(self):
        # On a phone, open from the running head's reference: a tap on their
        # line goes back to the paragraph left, as Back does (Tigran,
        # 2026-11-17), and the line stays at the window's top while they are
        # open, so that it is at hand wherever in them the reader is.
        self.assertIn("if (!shut && contentsAt) { history.back(); return; }", JS)
        fold = JS[JS.index("var b = ev.target.closest && ev.target.closest('.railfold'), rail, shut;"):JS.index("  railSync();\n  if (phone.addEventListener)")]
        self.assertLess(fold.index("history.back()"), fold.index("rail.classList.toggle('shown', shut);"))
        phone = CSS[CSS.index("/* ---- phone ----"):]
        self.assertIn(".rail.shown { overflow: visible; }", phone)
        self.assertIn(".rail.shown .railhead { position: sticky; top: 0; }", phone)

    def test_rail_keeps_its_mark_above_the_text(self):
        # Scrolled up to the Contents, the rail still names the section left.
        self.assertIn("if (railMarkAt && s.getBoundingClientRect().top > 60) return;", JS)

    def test_head_lives_on_body(self):
        self.assertIn("document.body.appendChild(head)", JS)
        self.assertNotRegex(JS, r"main[^\n]*appendChild\(head\)")

    def test_the_search_box_is_its_second_line_everywhere(self):
        # The header's own form, cloned by the script, so that no stored page
        # moves with it (GitHub issue 2, item 5, 2026-12-03): Ctrl+X stays the
        # header's; a tap on the box, the keyboard coming up for it and the
        # page moving under it while it has the keys leave the head where it
        # is; and on the search's results, which name no paragraph, the head
        # comes for the box alone.
        build = JS[JS.index("function buildHead() {"):JS.index("function headSay(h, lang) {")]
        self.assertIn("hf = document.querySelector('header.top form.find')", build)
        self.assertIn("find = hf.cloneNode(true);", build)
        self.assertIn("box.removeAttribute('aria-keyshortcuts');", build)
        self.assertIn("if (!ev.target.closest('a, button, form')) hideHead();", build)
        show = JS[JS.index("function showHead(p) {"):JS.index("function hideHead() {")]
        self.assertIn("if (!p && !document.querySelector('main.results')) return;", show)
        self.assertIn("head.classList.toggle('noref', !p);", show)
        self.assertIn("f.querySelector('input[name=\"q\"]').value = hb.value;", show)
        self.assertIn("!document.querySelector('main :is(p.t, p.kv)[id], main.results')) return false;", JS)
        self.assertNotIn("addEventListener('resize', hideHead);", JS)
        self.assertIn("addEventListener('resize', function () { if (head && !head.hidden && innerWidth !== headW) hideHead(); });", JS)
        self.assertIn("if (!head || head.hidden || headInUse()) return;", JS)
        self.assertRegex(CSS, r"\.runhead > \.find \{ grid-column: 1 / -1;")
        self.assertIn(".runhead.noref .ref { visibility: hidden; }", CSS)
        # One By meaning for every box: a tick in either is both, and Enter
        # in either asks as its own tick says.
        self.assertIn("function bymTicks() { return document.querySelectorAll('form.find .bym input'); }", JS)
        self.assertIn("if (!t.matches || !t.matches('form.find .bym input')) return;", JS)
        self.assertIn("var f = ev.target, t = f.matches && f.matches('form.find') && f.querySelector('.bym input');", JS)
        self.assertNotIn("ev.target !== bymTick.form", JS)
        # Help draws it in its example, as the script makes it.
        help = (ROOT / "ubsite" / "templates" / "help.html").read_text()
        eg = help[help.index('<div class="runhead"'):help.index('<p class="cap">', help.index('<div class="runhead"'))]
        self.assertIn('<form class="find" action="/search" role="search"><input name="q"', eg)
        self.assertIn('<label class="bym"', eg)

    def test_no_template_names_it(self):
        # But Help's, which draws one still as an example (2026-11-06): a page
        # of its own, not a page of the text.
        for path in (ROOT / "ubsite" / "templates").glob("*.html"):
            if path.name != "help.html":
                self.assertNotIn("runhead", path.read_text(), path.name)

    def test_a_tap_names_and_never_turns(self):
        # The one click handler decides: a card, else the head.  A tap turned
        # the page too, by Settings' Tap to turn the page, until 2026-11-17
        # (Tigran): the setting, its handler and its band at the window's top
        # are gone, and a tap on a paragraph names it wherever it lands.
        self.assertIn("if (!card) { tapHead(ev); return; }", JS)
        self.assertRegex(JS, r"selDown = !getSelection\(\)\.isCollapsed")
        for gone in ("tapTurn", "tappage", "BAND"):
            self.assertNotIn(gone, JS)
        self.assertNotIn("tappage", (ROOT / "ubsite" / "settings.py").read_text().replace("`tappage`", ""))
        self.assertNotIn("Tap to turn the page", (ROOT / "ubsite" / "ru.toml").read_text())


if __name__ == "__main__":
    unittest.main()
