"""The translations beside the text, read and joined to our numbering.

ROADMAP item 15, step 2 (build/translation.py).  Proved on the reader and the
expander for the cases each translation's TeX has, then on the built database
(skipped when var/ub.db has not been built): every translation is stored under
OUR paragraph, the press's numbering, wherever it numbers otherwise.
"""

import pathlib
import re
import sqlite3
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build import tr_html, translation  # noqa: E402
from build.problems import Report  # noqa: E402
from build.readers import translation as reader  # noqa: E402
from build.readers import uf_html  # noqa: E402
from test_appendix_pages import DB  # noqa: E402


def expand(key: str, body: str):
    report = Report()
    text, spans, notes = translation._expand(key, body, report, "test")
    return text, spans, notes, [p.code for p in report.problems]


def note(tex: str, odd=None, paras=("104:4.1", "2:4.2", "2:4.3")):
    """A note of ud's set as the build sets it (build/translation.py _notes)."""
    report = Report()
    text, html, cites = translation.set_note("ud", tex, set(paras), {"Jeans1": ""}, "test", report, odd=odd)
    return text, html, cites, [p.code for p in report.problems]


class TeX(unittest.TestCase):
    def test_the_stress_mark_is_kept(self):
        text, *_ = expand("ud", "Все миры призна\\'ют Отца")
        self.assertEqual(text, "Все миры признаю\u0301т Отца")  # on the letter after it, as TeX sets it

    def test_the_quotes_and_dashes_are_set(self):
        text, *_ = expand("ud", "Бог~--- <<вечный>> и ,,тот``")
        self.assertEqual(text, "Бог\u00a0— «вечный» и „тот“")

    def test_a_group_mark_takes_no_argument(self):
        # Read with the press's optional argument, 31:10.21 was lost whole (trap 2).
        text, *_, problems = expand("urantia-ru", "\\pc [Под объединенным покровительством]")
        self.assertEqual((text, problems), ("[Под объединенным покровительством]", []))

    def test_a_list_label_is_marked_and_spaced(self):
        for key, body in (("ud", "\\li{1.}Семь Главных Духов."),
                          ("urantia-ru", "\\ublistelem{1.}\\bibnobreakspace Семь Главных Духов.")):
            text, spans, *_ = expand(key, body)
            self.assertEqual(text, "1. Семь Главных Духов.", key)
            self.assertEqual([(s.start, s.end, s.kind) for s in spans], [(0, 2, "listmark")], key)

    def test_a_note_is_kept_as_written_at_its_place(self):
        text, spans, notes, _ = expand("ud", "о вседержителе\\fnst{То есть <<о вечно>>.}. Истина")
        self.assertEqual(text, "о вседержителе. Истина")
        self.assertEqual([(n.offset, n.raw) for n in notes], [(14, "То есть <<о вечно>>.")])

    def test_a_fraction_is_drawn_as_one(self):
        self.assertEqual(expand("ud", "2\\bibfrac{1}{2} минуты")[0], "2½ минуты")
        text, spans, *_ = expand("ud", "3\\bibfrac{1}{8} секунды")
        self.assertEqual(text, "3\u20601\u20448 секунды")
        self.assertEqual([(s.start, s.end, s.kind) for s in spans], [(2, 5, "frac")])

    def test_spaces_are_squeezed(self):
        text, spans, *_ = expand("ud", "вселенной  и \\bibemph{сверх}")
        self.assertEqual(text, "вселенной и сверх")
        self.assertEqual([(s.start, s.end) for s in spans], [(12, 17)])

    def test_an_unknown_macro_fails(self):
        self.assertIn("unknown-macro", expand("urantia-ru", "\\fnst{x}")[3])


class Slips(unittest.TestCase):
    """A word of both alphabets must be exactly known-tr-mixed.tsv, and a
    paper's title in the contents the paper's own but for case (slips())."""

    def codes(self, key, text, titles=(), toc=()):
        b = translation.Built(key, {}, "", [translation.TPara((16, 0, 2), "", text, [], [], [])],
                              list(titles), 0, [], toc=list(toc))
        report = Report()
        translation.slips(b, report)
        return sorted(p.code for p in report.problems)

    def test_a_word_of_both_alphabets_fails(self):
        self.assertEqual(self.codes("x", "Cемь Главных Духов"), ["tr-mixed-alphabets"])

    def test_one_declared_passes_and_one_mended_fails(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            known = pathlib.Path(d) / "known.tsv"
            known.write_text("# a slip\nx\t16:0.2\tCемь\n", encoding="utf-8")
            was, translation.KNOWN_MIXED = translation.KNOWN_MIXED, known
            try:
                self.assertEqual(self.codes("x", "Cемь Главных Духов"), [])
                self.assertEqual(self.codes("x", "Семь Главных Духов"), ["tr-mixed-gone"])
            finally:
                translation.KNOWN_MIXED = was

    def test_the_contents_title_is_the_paper_s_but_for_case(self):
        heads = [(46, None, "title", "Центр локальной системы", "")]
        self.assertEqual(self.codes("x", "Семь", heads, [("paper", 46, None, "Столица локальной системы", 0)]),
                         ["tr-toc-title"])
        self.assertEqual(self.codes("x", "Семь", heads, [("paper", 46, None, "ЦЕНТР ЛОКАЛЬНОЙ СИСТЕМЫ", 1)]), [])


class Notes(unittest.TestCase):
    """A translator's note, set as a study note is, by ud's own table."""

    def test_its_quotes_and_its_own_macros_are_set(self):
        text, html, _, problems = note("<<Бог>>~--- 700\\,000\\dt 3 и \\textbf{У}верса")
        self.assertEqual(text, "«Бог»\u00a0— 700\u202f000·3 и Уверса")
        self.assertIn("<strong>У</strong>верса", html)
        self.assertEqual(problems, [])

    def test_its_hebrew_is_turned_to_logical_order(self):
        # Written word by word reversed, as the study edition writes it (trap 32).
        html = note("\\textheb {עוֹלָם אֱלֹהֵי}")[1]
        self.assertEqual(html, '<span class="lang" lang="he" dir="rtl">אֱלֹהֵי עוֹלָם</span>')
        self.assertIn("study-hebrew", note("\\textheb {עוֹלָם {אֱלֹהֵי}}")[3])

    def test_a_section_named_by_its_first_paragraph_links_the_section(self):
        self.assertEqual(note("См. \\bibref [104:4]{p104 4:1}.")[1], 'См. <a href="/104:4">104:4</a>.')

    def test_words_that_disagree_with_their_target_fail_unless_declared(self):
        self.assertIn("study-bibref", note("\\bibref [2:4.2]{p002 4:3}")[3])
        odd = []
        _, html, _, problems = note("\\bibref [2:4.2]{p002 4:3}", odd)
        self.assertEqual((html, odd, problems), ('<a href="/2:4.3">2:4.2</a>', [("2:4.2", "2:4.3")], []))

    def test_its_math_is_mathml(self):
        html = note("$\\{\\int x^n\\,d\\mu (x)|n\\in \\mathbb {N}\\}$")[1]
        # And a line may break in it after a relation, as in a study note's
        # (texmath.BINARY): the set is two <math>, the ∈ told the form it had.
        self.assertTrue(html.startswith("<math") and "<mo>∫</mo>" in html
                        and '<mo form="infix">∈</mo></math><wbr/><math' in html, html)

    def test_its_citations_are_numbered(self):
        self.assertEqual(note("по \\cite {Jeans1} и \\cite {Jeans1}")[:3:2], ("по [1] и [1]", ["Jeans1"]))


class Reader(unittest.TestCase):
    def read(self, src: str, n: int = 0):
        report = Report()
        paper = reader.read_paper("ud", n, src, report)
        return paper, [p.code for p in report.problems]

    def test_a_title_belongs_to_the_paragraph_after_it(self):
        paper, problems = self.read("\\upaper{0}{ПРЕДИСЛОВИЕ}\n\\vs p000 12:9 Слова.\n"
                                    "\\usection{БЛАГОДАРНОСТЬ}\n\\vs p000 12:11 Ещё.\n")
        self.assertEqual(problems, [])
        self.assertEqual([h.before for h in paper.sections], [(12, 11)])

    def test_a_separator_of_five_stars_or_three_stands_before_the_next_paragraph(self):
        paper, problems = self.read("\\upaper{144}{X}\n\\vs p144 5:10 \n\\separatorshort\n\\vs p144 5:11 \n"
                                    "\\vs p144 5:12 \n\\separatorline\n", 144)
        self.assertEqual(problems, [])
        self.assertEqual([before for _, before in paper.seps], [(5, 11), None])

    def test_a_separator_it_does_not_know_fails(self):
        self.assertIn("tr-line-unread", self.read("\\upaper{0}{X}\n\\separatorlong\n\\vs p000 0:1 Слова.\n")[1])

    def test_a_line_it_cannot_place_fails(self):
        self.assertIn("tr-line-unread", self.read("\\upaper{0}{X}\n\\something{else}\n")[1])

    def test_the_page_s_own_lines_are_passed_over(self):
        paper, problems = self.read("\\upaper{1}{X}\n\\uminitoc{ИМЯ}\n\\author{Y}\n\\vsetoff\n"
                                    "\\begin{quote}\n\\vs p001 0:1 Слова.\n\\end{quote}\n\\quizlink\n", 1)
        self.assertEqual((problems, len(paper.paras)), ([], 1))

    def test_its_hyphenation_list_is_read(self):
        report = Report()
        got = reader.read_hyphenation("\\begin{hyphenrules}{russian}\n\\lccode`\\==`\\- % compounds\n"
                                      "\\hyphenation{%\nне-лич-ност-ным\nИе-ру-се-ма\n}\n\\end{hyphenrules}\n",
                                      "test", report)
        self.assertEqual((got, report.problems), (["не-лич-ност-ным", "Ие-ру-се-ма"], []))


def html(body: str):
    """A body of the Foundation's HTML as the build reads it (build/tr_html.py)."""
    report = Report()
    body, n = tr_html.normalise(body, tr_html.LATIN_STRESS)
    text, spans, marks = tr_html.expand(body, report, "test")
    return text, [(s.start, s.end, s.kind) for s in spans], marks, n, [p.code for p in report.problems]


class FoundationHTML(unittest.TestCase):
    def test_its_inline_forms(self):
        self.assertEqual(html("называют <em>чистой</em> <span class=\"scaps\">абсолюта</span>, 10<sup>27</sup>")[:2],
                         ("называют чистой абсолюта, 1027", [(9, 15, "em"), (16, 24, "sc"), (28, 30, "sup")]))

    def test_a_table_row_s_leader_is_the_press_s(self):
        text, spans, *_, problems = html('<span class="pra">Сверхвселенные<span class="dot"></span>'
                                         '<span class="ran">7</span></span>')
        self.assertEqual((text, spans, problems), ("Сверхвселенные 7", [(14, 14, "dotleader")], []))

    def test_a_line_break_in_a_title_is_a_space(self):
        self.assertEqual(html("1. Ранняя жизнь<br />Эпоха трилобитов")[0], "1. Ранняя жизнь Эпоха трилобитов")

    def test_a_latin_stress_letter_is_read_as_cyrillic(self):
        text, _, _, n, problems = html("чтó и бóльшую, Sol Invictus, «дýхи»")
        self.assertEqual((text, n, problems), ("что\u0301 и бо\u0301льшую, Sol Invictus, «ду\u0301хи»", 3, []))

    def test_a_word_of_both_alphabets_fails(self):
        self.assertIn("tr-mixed-script", html("вoда")[-1])         # a Latin o
        self.assertEqual(html("ENERGY [энергия] используется")[-1], [])

    def test_a_star_is_a_note_s_mark(self):
        self.assertEqual(html("самого человека*.")[:3], ("самого человека.", [], [15]))

    def test_anything_else_fails(self):
        for body in ('<a href="x">ссылка</a>', '<span class="x">слово</span>', "<em>слово", "a < b",
                     '<em class="scaps">слово</em>'):
            self.assertIn("tr-html-unread", html(body)[-1], body)


def zipped(**files) -> bytes:
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, src in files.items():
            z.writestr(name + ".html", f"<html><body>\n{src}\n</body></html>")
    return buf.getvalue()


PAPER0 = """<div class="container">
<p class="title">Книга Урантии</p>
<hr />
<p class="ctr"><a href="x.html" title="x">x</a></p>
<hr />
<h1 id="U0_0_0">Предисловие</h1>
<h2 id="U0_12_0">XII. Троицы</h2>
<p id="U0_12_9" class="btn"><small>0:12.9 (16.6)</small> Слова.</p>
<p id="U0_12_10F" class="fll"><em>ПРИМЕЧАНИЕ</em></p>
<p id="U0_12_11" class="btn"><small>0:12.11 (16.8)</small> Ещё.</p>
<p id="U0_12_11F" class="fll">* * * * *</p>
<p id="U0_12_12" class="bte"><small>0:12.12 (16.9)</small> И ещё.</p>
</div>"""


class FoundationReader(unittest.TestCase):
    def read(self, **files):
        report = Report()
        got = uf_html.read(zipped(**files), report)
        return got, [p.code for p in report.problems]

    def test_a_paper_s_file_is_known_by_its_title_s_id(self):
        got, problems = self.read(**{"00-Титульный-лист": "<p>UF-RUS-001-1997-1.5</p>", "04-Документ000": PAPER0})
        self.assertEqual((list(got), problems), ([0], []))
        p = got[0]
        self.assertEqual((p.title.body, p.word), ("Предисловие", None))
        self.assertEqual([(h.section, h.before) for h in p.sections], [(12, (0, 12, 9))])

    def test_an_f_entry_is_a_separator_or_the_acknowledgment(self):
        p = self.read(a=PAPER0)[0][0]
        self.assertEqual([(q.key, q.bare, q.page) for q in p.paras],
                         [((0, 12, 9), False, "16.6"), ((0, 12, 10), True, None),
                          ((0, 12, 11), False, "16.8"), ((0, 12, 12), False, "16.9")])
        self.assertEqual(p.paras[1].body, "<em>ПРИМЕЧАНИЕ</em>")
        self.assertEqual([(k, s) for k, s, _ in p.seps], [((0, 12, 12), "* * * * *")])

    def test_a_reference_that_is_not_its_id_s_fails(self):
        self.assertIn("uf-paragraph-unlabelled", self.read(a=PAPER0.replace("0:12.11 (", "0:12.1 ("))[1])

    def test_a_block_it_does_not_know_fails(self):
        self.assertIn("uf-html-unread", self.read(a=PAPER0.replace("<hr />", "<table></table>", 1))[1])
        self.assertIn("uf-html-unread", self.read(a=PAPER0.replace('class="bte"', 'class="xyz"'))[1])

    def test_its_parts_from_the_page_that_lists_them(self):
        note = {r: '<p class="btl ctr">Под.</p>\n' for r in ("I", "II", "III")}
        note["IV"] = '<p class="btn ctr">Один.</p>\n<p class="btl ctr">Два.</p>\n'
        page = "".join(f'<p class="paper"><a href="0{n}.html" title="x">Часть {r}</a></p>\n<h2>Т{r}</h2>\n{note[r]}'
                       for n, r in enumerate(("I", "II", "III", "IV"), 5))
        own = '<p class="paper">Часть IV</p>\n<h2>ТIV</h2>\n' + note["IV"] + '<p class="btn pti"><a href="x">Документ 120</a></p>'
        report = Report()
        got = uf_html.parts(zipped(a=page, b=own), report)
        self.assertEqual(got[1], {"label": "Часть I", "title": "ТI", "sponsor": ["Под."]})
        self.assertEqual((sorted(got), got[4]["sponsor"]), ([1, 2, 3, 4], ["Один.", "Два."]))
        self.assertEqual(report.problems, [])
        report = Report()
        uf_html.parts(zipped(a=page.split("<p", 4)[0]), report)
        self.assertEqual([p.code for p in report.problems], ["uf-parts-unread"])
        # A part's own page that does not repeat the listing fails; so does a
        # part listed without its note.
        report = Report()
        uf_html.parts(zipped(a=page, b=own.replace("Два.", "Три.")), report)
        self.assertEqual([p.code for p in report.problems], ["uf-part-differs"])
        report = Report()
        uf_html.parts(zipped(a=page.replace("<h2>ТII</h2>\n" + note["II"], "<h2>ТII</h2>\n")), report)
        self.assertEqual([p.code for p in report.problems], ["uf-parts-unread"])


STY = ("\\def\\partitxt{ЧАСТЬ I}\n\\def\\partiup{ЦЕНТРАЛЬНАЯ ВСЕЛЕННАЯ}\n"
       "\\def\\partimix{Часть I. Центральная вселенная}\n\\def\\partisub{При поддержке Корпуса.}\n"
       "\\def\\partiitxt{ЧАСТЬ II}\n\\def\\partiiup{ЛОКАЛЬНАЯ}\n\\def\\partiimix{Часть II. Локальная}\n"
       "\\def\\partiisub{При поддержке.}\n"
       "\\def\\partiiitxt{ЧАСТЬ III}\n\\def\\partiiiup{ИСТОРИЯ}\n\\def\\partiiimix{Часть III. История}\n"
       "\\def\\partiiisub{Созданы при поддержке.}\n"
       "\\def\\partivtxt{ЧАСТЬ IV}\n\\def\\partivup{ЖИЗНЬ}\n\\def\\partivmix{Часть IV. Жизнь}\n"
       "\\def\\partivsubone{Один.}\n\\def\\partivsubtwo{Два.}\n")


class Parts(unittest.TestCase):
    """A translation's four dividers, from its style or its parts page
    (build/translation.py _tex_parts, _part_title, _parts)."""

    def parts(self, key, src, sty=True):
        report = Report()
        got = translation._tex_parts(key, src, report) if sty else src
        heads = {n: translation._part_title(key, p["title"], report, f"t {n}") for n, p in got.items()}
        out = translation._parts(key, got, heads, report)
        return out, heads, [(p.severity, p.code) for p in report.problems]

    def test_its_style_s_dividers(self):
        out, heads, problems = self.parts("ud", STY)
        self.assertEqual(problems, [])
        self.assertEqual(out[0], (1, "ЧАСТЬ I", "Центральная вселенная", "При поддержке Корпуса."))
        self.assertEqual(out[3], (4, "ЧАСТЬ IV", "Жизнь", "Один.\nДва."))   # Part IV's two paragraphs
        self.assertEqual(heads[1], ("Центральная вселенная", "Центральная вселенная"))  # its number cut, for the rail

    def test_a_title_in_capitals_must_be_the_title(self):
        _, _, problems = self.parts("ud", STY.replace("{ЛОКАЛЬНАЯ}", "{ЛОКАЛЬНАЯ ВСЕЛЕННАЯ}"))
        self.assertEqual(problems, [("hard", "tr-part-title")])

    def test_a_macro_missing_fails(self):
        _, _, problems = self.parts("ud", STY.replace("\\def\\partivsubtwo{Два.}\n", ""))
        self.assertEqual(problems, [("hard", "tr-part-undefined")])
        _, _, problems = self.parts("ud", STY.replace("\\def\\partiiitxt{ЧАСТЬ III}\n", ""))
        self.assertEqual(problems, [("hard", "tr-part-undefined")])

    def test_a_label_is_its_word_and_the_numeral(self):
        _, _, problems = self.parts("ud", STY.replace("{ЧАСТЬ II}", "{ЧАСТЬ III}"))
        self.assertEqual(problems, [("hard", "tr-part-label")])

    def test_markup_in_a_divider_fails(self):
        _, _, problems = self.parts("ud", STY.replace("{При поддержке.}", "{При \\bibemph{поддержке}.}"))
        self.assertEqual(problems, [("hard", "tr-part-markup")])

    def test_the_foundation_s_slip_is_set_mended_and_declared(self):
        src = {n: {"label": f"Часть {r}", "title": f"Том {r}", "sponsor": ["Подготовлено Корпусом."]}
               for n, r in enumerate(("I", "II", "III", "IV"), 1)}
        src[1]["sponsor"] = ["Подготовлено Увeрсским Корпусом."]        # a Latin e, as released
        out, _, problems = self.parts("uf-ru", src, sty=False)
        self.assertEqual(out[0][3], "Подготовлено Уверсским Корпусом.")
        self.assertEqual(problems, [("warn", "tr-substituted")])
        src[1]["sponsor"] = ["Подготовлено Уверсским Корпусом."]        # a release that mends it
        _, _, problems = self.parts("uf-ru", src, sty=False)
        self.assertEqual(problems, [("hard", "tr-substitute-gone")])

    def test_its_text_id_and_version_stamp(self):
        data = zipped(a="<p>Идентификационный номер текста: UF-RUS-001-1997-1.5<br />"
                        "Штамп версии: UF-202412132348</p>", b=PAPER0)
        self.assertEqual(uf_html.release(data), ({"UF-RUS-001-1997-1.5"}, {"UF-202412132348"}))


class Mends(unittest.TestCase):
    """A release's slip in a paragraph, shown mended and declared
    (build/translation.py PARA_SUBSTITUTE, _mend)."""

    def mend(self, src, body):
        report = Report()
        out = translation._mend("uf-ru", src, body, report, "test")
        return out, [(p.severity, p.code) for p in report.problems]

    def test_a_declared_slip_is_set_mended_and_named(self):
        out, problems = self.mend("0:12.2", "<em>Райская Троица</em> – вечный вечный союз Божеств")
        self.assertEqual(out, "<em>Райская Троица</em> – вечный союз Божеств")
        self.assertEqual(problems, [("warn", "tr-substituted")])

    def test_each_of_a_paragraph_s_is_mended(self):
        out, problems = self.mend("96:7.7", "говорит: „ Отпусти его; я нашел выкуп “. И кто: „ Я грешил“")
        self.assertEqual(out, "говорит: „Отпусти его; я нашел выкуп“. И кто: „Я грешил“")
        self.assertEqual(problems, [("warn", "tr-substituted")] * 3)

    def test_a_paragraph_with_none_declared_is_as_written(self):
        body = "вечный вечный союз"
        self.assertEqual(self.mend("0:12.3", body), (body, []))
        report = Report()
        self.assertEqual(translation._mend("urantia-ru", "0:12.2", body, report, "test"), body)

    def test_a_release_that_mends_it_fails(self):
        out, problems = self.mend("0:12.2", "Райская Троица – вечный союз Божеств")
        self.assertEqual(problems, [("hard", "tr-substitute-gone")])
        _, problems = self.mend("0:12.2", "вечный вечный союз и вечный вечный союз")
        self.assertEqual(problems, [("hard", "tr-substitute-gone")])

    def test_a_mend_that_only_adds_is_of_the_whole_paragraph(self):
        # 19:0.2 wants its full stop: a release that has it must not be given a second.
        self.assertEqual(self.mend("19:0.2", "1. Троичные Сыны-Учителя"),
                         ("1. Троичные Сыны-Учителя.", [("warn", "tr-substituted")]))
        out, problems = self.mend("19:0.2", "1. Троичные Сыны-Учителя.")
        self.assertEqual((out, problems), ("1. Троичные Сыны-Учителя.", [("hard", "tr-substitute-gone")]))

    def test_a_mend_changes_its_words(self):
        for key, by_ref in translation.PARA_SUBSTITUTE.items():
            for src, pairs in by_ref.items():
                for was, to in pairs:
                    self.assertTrue(was and to and was != to, (key, src))

    def test_the_foundation_is_told_of_each(self):
        # What the site mends in a release of the Foundation's, the report for
        # the Foundation lists, at the same place and by the same words.
        from tools.uf import slips
        words = lambda s: slips.RE_TAG.sub("", s)            # a mend is of the HTML as written
        told = {(ref, words(find)) for _, ref, find, *_ in slips.REVIEWED}
        for src, pairs in translation.PARA_SUBSTITUTE["uf-ru"].items():
            for was, _ in pairs:
                self.assertIn((src, words(was)), told)


class Numbering(unittest.TestCase):
    def test_the_runs_are_of_one_length_and_section(self):
        for key, rows in translation.load_known().items():
            m, titles = translation._mapping(rows)
            self.assertEqual(len(set(v for v in m.values() if v)), len([v for v in m.values() if v]), key)
            self.assertEqual(list(titles), [(0, 12)], key)


@unittest.skipUnless(DB.exists(), "var/ub.db not built")
class Database(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(DB)

    def text(self, key: str, ref: str) -> str | None:
        row = self.con.execute("SELECT t.text FROM tr_paragraph t JOIN paragraph p ON p.id = t.paragraph_id"
                               " WHERE t.translation = ? AND p.ref = ?", (key, ref)).fetchone()
        return row and row[0]

    def src(self, key: str, ref: str) -> str | None:
        return self.con.execute("SELECT t.src_ref FROM tr_paragraph t JOIN paragraph p ON p.id = t.paragraph_id"
                                " WHERE t.translation = ? AND p.ref = ?", (key, ref)).fetchone()[0]

    def test_each_is_under_our_numbering_where_it_numbers_otherwise(self):
        self.assertEqual(self.src("urantia-ru", "144:5.11"), "144:5.12")
        self.assertEqual(self.src("urantia-ru", "144:5.102"), "144:5.108")
        self.assertIsNone(self.src("urantia-ru", "144:5.10"))
        self.assertEqual(self.src("ud", "0:12.10"), "title 0:12")
        self.assertIsNone(self.src("ud", "31:10.22"))       # its 31:10.23 until 8a7bbb7

    def test_the_foundation_s_is_joined_by_its_own_numbering(self):
        # uf_paragraph's (build/foundation.py): its 139:10 is our 139:9, it
        # numbers the separators in 134:6 and 144:5.
        self.assertEqual(self.src("uf-ru", "139:9.1"), "139:10.1")
        self.assertEqual(self.src("uf-ru", "134:6.14"), "134:6.15")
        self.assertEqual(self.src("uf-ru", "144:5.11"), "144:5.12")
        self.assertIsNone(self.src("uf-ru", "144:5.10"))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM tr_paragraph WHERE translation = 'uf-ru'"
                                          " AND src_ref IS NOT NULL").fetchone()[0],
                         self.con.execute("SELECT COUNT(*) FROM uf_paragraph u JOIN paragraph p"
                                          " ON p.id = u.paragraph_id WHERE u.ref <> p.ref").fetchone()[0])

    def test_the_foundation_s_editor_s_notes_stand_at_their_marks(self):
        got = self.con.execute(
            "SELECT p.ref, n.num, n.at, n.text FROM tr_note n JOIN paragraph p ON p.id = n.paragraph_id"
            " WHERE n.translation = 'uf-ru' ORDER BY p.ord").fetchall()
        self.assertEqual([(r, num) for r, num, _, _ in got], [("62:4.2", 1), ("85:2.1", 1)])
        self.assertTrue(self.text("uf-ru", "62:4.2")[:got[0][2]].endswith("самого человека"))
        self.assertEqual(got[0][3], "Английское primates означает «первенствующие». (Прим. ред.)")
        self.assertNotIn("{{", self.text("uf-ru", "62:7.8"))
        self.assertNotIn("*", self.text("uf-ru", "62:4.2"))

    def test_the_foundation_s_slips_are_mended(self):
        # Each declared mend is in the text, and its slip is not (PARA_SUBSTITUTE).
        # The Foundation's reference of each is ours: none is where it numbers otherwise.
        words = lambda s: re.sub(r"<[^>]+>", "", s)          # a mend is of the HTML as written
        for src, pairs in translation.PARA_SUBSTITUTE["uf-ru"].items():
            text = self.text("uf-ru", src)
            self.assertIsNone(self.src("uf-ru", src), src)
            for was, to in pairs:
                self.assertIn(words(to), text, src)
                if was not in to:
                    self.assertNotIn(words(was), text, src)
        self.assertIn("– вечный союз Божеств", self.text("uf-ru", "0:12.2"))
        self.assertEqual(self.text("uf-ru", "19:0.2"), "1. Троичные Сыны-Учителя.")

    def test_urantia_ru_has_the_whole_book(self):
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM tr_paragraph WHERE translation = 'urantia-ru'"
                                          ).fetchone()[0],
                         self.con.execute("SELECT COUNT(*) FROM paragraph").fetchone()[0])

    def test_the_acknowledgment_s_heading_is_our_0_12_10(self):
        self.assertEqual(self.text("ud", "0:12.10"), "БЛАГОДАРНОСТЬ")
        self.assertEqual(self.text("urantia-ru", "0:12.10"), "Заключительные замечания")
        self.assertEqual(self.text("uf-ru", "0:12.10"), "ПРИМЕЧАНИЕ")

    def test_it_is_set_in_italic_as_its_style_sets_it(self):
        # ud.sty's \usection italicises its \ackn; urantia-ru writes \bibemph itself.
        for key, want in (("ud", "<em>БЛАГОДАРНОСТЬ</em>"), ("urantia-ru", "<em>Заключительные замечания</em>")):
            got = self.con.execute("SELECT t.html_hy FROM tr_paragraph t JOIN paragraph p ON p.id = t.paragraph_id"
                                   " WHERE t.translation = ? AND p.ref = '0:12.10'", (key,)).fetchone()[0]
            self.assertEqual(got, want, key)

    def test_a_paragraph_reads_as_written(self):
        self.assertTrue(self.text("ud", "1:1.1").startswith("Из всех имён, под которыми Бог Отец известен"))
        self.assertIn("признаю\u0301т", self.text("ud", "1:0.3"))

    def test_no_placeholder_and_no_empty_paragraph_is_stored(self):
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM tr_paragraph WHERE text = ''"
                                          " OR text LIKE 'Бла-бла%'").fetchone()[0], 0)
        self.assertIsNone(self.text("ud", "100:0.1"))

    def test_a_translator_s_note_is_numbered_through_its_paper(self):
        nums = [n for (n,) in self.con.execute(
            "SELECT n.num FROM tr_note n JOIN paragraph p ON p.id = n.paragraph_id"
            " WHERE n.translation = 'ud' AND p.paper_n = 1 ORDER BY p.ord, n.at")]
        self.assertEqual(nums, list(range(1, len(nums) + 1)))
        self.assertGreater(len(nums), 5)

    def notes(self, ref: str) -> list[tuple]:
        return self.con.execute(
            "SELECT n.num, n.at, n.key, n.text, n.html_hy FROM tr_note n JOIN paragraph p ON p.id = n.paragraph_id"
            " WHERE n.translation = 'ud' AND p.ref = ? ORDER BY n.num", (ref,)).fetchall()

    def test_a_note_s_marker_stands_where_its_fnst_stood(self):
        got = self.notes("1:1.3")
        self.assertEqual([(n, key) for n, _, key, *_ in got], [(6, "tn_ud_1_1_3_0"), (7, "tn_ud_1_1_3_1")])
        text = self.text("ud", "1:1.3")
        self.assertEqual(text[:got[0][1]], "Когда ты")
        (hy,) = self.con.execute("SELECT t.html_hy FROM tr_paragraph t JOIN paragraph p ON p.id = t.paragraph_id"
                                 " WHERE t.translation = 'ud' AND p.ref = '1:1.3'").fetchone()
        self.assertTrue(hy.startswith('Ко\u00adгда ты<a class="fn" href="#fntn_ud_1_1_3_0" id="fnreftn_ud_1_1_3_0"'
                                      ' data-k="tn" data-n="6" aria-label="Note 6"></a> на\u00adко\u00adнец'), hy[:200])

    def test_a_note_s_hebrew_is_in_logical_order(self):
        self.assertIn("Исайя\u00a040:28: אֱלֹהֵי עוֹלָם", self.notes("1:1.6")[0][3])

    def test_a_note_links_the_book(self):
        self.assertIn('<a href="/2:4.3">2:4.3</a>', self.notes("0:1.15")[0][4])   # 2:4.2 until ud's d59363d
        self.assertIn('<a href="/158:1.6-7">158:1.6–7</a>', self.notes("35:1.2")[0][4])
        self.assertIn('<a href="/104:4">104:4</a>', self.notes("10:5.7")[0][4])

    def test_a_note_s_math_is_mathml(self):
        html = self.notes("19:5.7")[0][4]
        self.assertIn("<mo>∫</mo>", html)
        self.assertIn('<mo form="infix">∈</mo></math><wbr/><math', html)

    def test_a_note_s_sources_are_its_paper_s_in_the_order_it_cites_them(self):
        got = self.con.execute(
            "SELECT x.key, x.paper_n FROM tr_cite c JOIN tr_note n ON n.id = c.note_id"
            " JOIN tr_source x ON x.id = c.source_id WHERE n.key = 'tn_ud_41_3_2_1' ORDER BY c.ord").fetchall()
        self.assertEqual(got, [("Aivazian1", 41), ("Jeans1", 41), ("Ohnaka1", 41)])
        self.assertIn("[1]", self.notes("41:3.2")[1][3])


if __name__ == "__main__":
    unittest.main()
