"""The Uversa Press reading, never the Foundation's.

Since 2026-12-07 the press sets two editions from one source: `\\uvuf{Uversa}{UF}`
gives each its reading, `\\ufsqueezepar[f][L]{text}` is the Foundation's setting
of a paragraph, and `\\ifuf ... \\fi` holds what the two editions set otherwise
than by a reading: front matter one has and the other has not, and the Part
pages' sponsorship notes, which the Foundation's capitalises and leaves without
a full stop.  The two number the paragraphs alike (Geoff, 2026-12-08; press
3ce914e): for a day the Foundation's counted seven separators as paragraphs, by
an `\\srtsep` after each, which is gone from the sources.  This site carries the
Uversa Press text, with its latest corrections (Tigran, 2026-12-07), and each
road from the press is held to it here:
  - build/press_macros.py chooses `\\uvuf`'s first argument itself, not leaving
    it to upstream's default, which upstream's set_edition('uf') changes;
  - build/readers/press.py refuses a `\\uvuf` it cannot read whole or that holds
    the book's structure, and a paragraph with no text, and its read_parts
    reads the style as TeX does for the Uversa Press's edition, failing on the
    forms it knows;
  - build/oracle.py extracts the italics' oracle as the Uversa Press's, and
    fails if it is not that;
  - tools/hyphen_print.py refuses a PDF of the Foundation's, or of no edition
    it can tell.
Proved on throwaway files, then on the built database (skipped when var/ub.db
has not been built).
"""

import contextlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build import oracle, press_macros  # noqa: E402
from build.problems import Report  # noqa: E402
from build.readers.press import STYLE, read_paper, read_parts  # noqa: E402

DB = ROOT / "var" / "ub.db"
HEAD = "\\upaper{11}{The Eternal Isle of Paradise}\n\\author{Perfector of Wisdom}\n"


def codes(report: Report) -> list[str]:
    return [p.code for p in report.problems if p.severity != "warn"]


def paper_of(body: str):
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "p011.tex"
        path.write_text(HEAD + body, encoding="utf-8")
        report = Report()
        paper = read_paper(path, report)
    return paper, codes(report)


def read(body: str):
    paper, problems = paper_of(body)
    return {q.ref: q.ex for q in paper.paragraphs}, problems


class Reader(unittest.TestCase):
    def test_uvuf_gives_the_uversa_reading_with_its_1955_note(self):
        ex, problems = read("\\vs p011 7:3 It would resemble a \\uvuf{Maltese\\fnc{maltese}}{maltese} cross.\n")
        self.assertEqual(ex["11:7.3"].text, "It would resemble a Maltese cross.")
        self.assertEqual([n.kind for n in ex["11:7.3"].notes], ["variant-1955"])
        self.assertEqual(problems, [])

    def test_an_empty_uversa_reading_gives_nothing(self):
        # 119:8.9: the Foundation opens the paragraph with a bracket, the press does not.
        ex, problems = read("\\vs p011 7:3 \\uvuf{}{[}This paper.\n")
        self.assertEqual(ex["11:7.3"].text, "This paper.")
        self.assertEqual(problems, [])

    def test_the_foundations_setting_of_a_paragraph_is_its_text(self):
        ex, problems = read("\\vs p011 7:3 \\ufsqueezepar[0.95][-1]{This short ray.}\n")
        self.assertEqual(ex["11:7.3"].text, "This short ray.")
        self.assertEqual(problems, [])

    def test_a_uvuf_without_both_readings_in_braces_fails(self):
        # TeX would take the [ for the Foundation's reading; the expander, finding
        # no group, would leave it in the Uversa Press's text.
        for body in ("\\vs p011 7:3 \\uvuf{}[This paper.\n",
                     "\\vs p011 7:3 This paper.\\uvuf{]}\n",
                     "\\vs p011 7:3 This \\uvuf{paper.\n"):
            with self.subTest(body=body):
                _, problems = read(body)
                self.assertIn("uvuf-unbraced", problems)

    def test_a_uvuf_holding_the_books_structure_fails(self):
        for inner in ("\\vs p011 7:4 The Foundation's alone.", "\\vsmark{7}{4}", "\\printvssuper{4}",
                      "\\separatorshort", "\\separatorline", "\\pc", "\\pcman", "\\\\",
                      "\\usection{Another}", "\\usectiontwo{L}{Another}", "\\upaper{12}{Another}",
                      "\\author{Another}", "\\begin{quoting}", "\\end{quoting}", "\\hsetoff",
                      "\\vs@ p011 7:4", "\\pc@", "\\par Another.", "{\\hspace*{0.15\\columnwidth}\\itshape ACK}"):
            for body in ("\\vs p011 7:3 Both.\\uvuf{}{" + inner + "}\n", "\\vs p011 7:3 Both.\\uvuf{" + inner + "}{}\n"):
                with self.subTest(body=body):
                    _, problems = read(body)
                    self.assertIn("uvuf-structure", problems)
        _, problems = read("\\usection{The \\uvuf{Divine\\\\Residence}{Divine Residence}}\n\\vs p011 1:1 Both.\n")
        self.assertIn("uvuf-structure", problems)

    def test_a_macro_whose_name_only_begins_like_structure_is_none(self):
        for inner in ("\\vspace{1ex}", "\\vsetoff", "\\pcx", "\\parbox{1em}{x}", "\\endgraf", "\\hspace{1em}"):
            with self.subTest(inner=inner):
                _, problems = read("\\vs p011 7:3 Both.\\uvuf{" + inner + "}{}\n")
                self.assertNotIn("uvuf-structure", problems)

    def test_its_name_ends_where_the_tokenizer_ends_it(self):
        # `@` is no letter to the tokenizer: \uvuf@ is \uvuf, and \uvufx another macro.
        _, problems = read("\\vs p011 7:3 A \\uvuf@{x}{y} B.\n")
        self.assertIn("uvuf-unbraced", problems)
        _, problems = read("\\vs p011 7:3 A \\uvufx B.\n")
        self.assertNotIn("uvuf-unbraced", problems)
        _, problems = read("\\vs p011 7:3 A \\uvuf1{x}{y} B.\n")
        self.assertIn("uvuf-unbraced", problems)

    def test_a_comment_is_read_as_tex_reads_it(self):
        ex, problems = read("\\vs p011 7:3 A cross.% a \\uvuf{x} was here\n")
        self.assertEqual((ex["11:7.3"].text, problems), ("A cross.", []))
        _, problems = read("\\vs p011 7:3 A \\uvuf{Maltese%}{maltese} cross.\n")
        self.assertIn("uvuf-unbraced", problems)
        _, problems = read("\\vs p011 7:3 Fifty\\% \\uvuf{x}[y.\n")      # \\% is no comment
        self.assertIn("uvuf-unbraced", problems)

    def test_the_numbering_mark_the_press_took_back_is_read_nowhere(self):
        # \\srtsep, 2026-12-07 to 08: gone from the sources, and unknown here.
        for body, code in (("\\vs p011 7:3 Before.\n\\separatorshort\\srtsep\n\\vs p011 7:4 After.\n", "unknown-separator"),
                           ("\\vs p011 7:3 Before.\n\\srtsep\n\\vs p011 7:4 After.\n", "unclaimed-line"),
                           ("\\vs p011 7:3 Before.\\srtsep\n", "unknown-macro")):
            with self.subTest(body=body):
                _, problems = read(body)
                self.assertIn(code, problems)

    def test_a_paragraph_of_one_editions_words_alone_fails(self):
        # A line of verse that is the Foundation's alone would renumber those after it.
        _, problems = read("\\vs p011 7:2 Before.\n\\begin{quoting}[vskip=\\baselineskip]\n"
                           "\\printvssuper{3}\nFirst.\\par\n\\uvuf{}{The Foundation's alone.}\\par\n"
                           "Third.\\par\n\\end{quoting}\n")
        self.assertEqual(problems, ["paragraph-empty"])
        _, problems = read("\\vs p011 7:3 \\uvuf{}{The Foundation's alone.}\n")
        self.assertEqual(problems, ["paragraph-empty"])


def parts(extra: str = "", sub_i: str = "\\def\\partisub{Sponsored by a Uversa Corps of superuniverse personalities.}\n"):
    """read_parts over a style of the four parts, Part I's sub as given, then `extra`."""
    style = ""
    for n, r in enumerate(("i", "ii", "iii", "iv"), 1):
        style += (f"\\def\\part{r}txt{{PART {r.upper()}}}\n\\def\\part{r}up{{Part\\\\{n}}}\n"
                  f"\\def\\part{r}mix{{Part {n}}}\n")
        style += sub_i if r == "i" else f"\\def\\part{r}sub{{Sponsored {n}.}}\n"
    with tempfile.TemporaryDirectory() as tmp:
        (pathlib.Path(tmp) / STYLE).write_text("\\newif\\ifuf\n" + style + extra, encoding="utf-8")
        report = Report()
        found = read_parts(pathlib.Path(tmp), report)
    return {n: d["sponsor"] for n, d in found.items()}, codes(report)


UVERSA = "Sponsored by a Uversa Corps of superuniverse personalities."
UF = "\\def\\partisub{Sponsored by a Uversa Corps of Superuniverse Personalities}"


class Parts(unittest.TestCase):
    """build/readers/press.py read_parts: the Part pages' words, the Uversa Press's."""

    def test_the_foundations_notes_are_passed_over_as_the_press_writes_them(self):
        sponsors, problems = parts("\\AtBeginDocument{\\ifuf\n  " + UF + "%\n\\fi}\n")
        self.assertEqual(sponsors[1], UVERSA)
        self.assertEqual(sponsors[2], "Sponsored 2.")
        self.assertEqual(problems, [])

    def test_and_without_the_percent_that_once_hid_them(self):
        sponsors, problems = parts("\\AtBeginDocument{\\ifuf\n  " + UF + "\n\\fi}\n")
        self.assertEqual(sponsors[1], UVERSA)
        self.assertEqual(problems, [])

    def test_and_on_one_line_after_a_conditional_of_their_own(self):
        sponsors, problems = parts("\\ifuf \\ifx\\a\\b\\else\\fi " + UF + " \\fi\n")
        self.assertEqual(sponsors[1], UVERSA)
        self.assertEqual(problems, [])

    def test_an_else_branch_is_the_uversa_presss(self):
        sponsors, problems = parts(sub_i="\\ifuf " + UF + " \\else \\def\\partisub{" + UVERSA + "} \\fi\n")
        self.assertEqual(sponsors[1], UVERSA)
        self.assertEqual(problems, [])

    def test_after_unless_the_first_branch_is_the_uversa_presss(self):
        sponsors, problems = parts(sub_i="\\unless\\ifuf \\def\\partisub{" + UVERSA + "} \\else " + UF + " \\fi\n")
        self.assertEqual(sponsors[1], UVERSA)
        self.assertEqual(problems, [])

    def test_every_def_is_a_definition(self):
        sponsors, problems = parts("\\ifuf \\gdef\\partisub{Foundation} \\fi\n")
        self.assertEqual((sponsors[1], problems), (UVERSA, []))
        sponsors, problems = parts(sub_i="\\def \\partisub {" + UVERSA + "}\n")
        self.assertEqual((sponsors[1], problems), (UVERSA, []))
        for extra in ("\\xdef\\partisub{Another.}\n", "\\global\\edef\\partisub{Another.}\n"):
            with self.subTest(extra=extra):
                _, problems = parts(extra)
                self.assertEqual(problems, ["part-defined-twice"])

    def test_a_note_the_uversa_press_defines_twice_fails(self):
        _, problems = parts("\\def\\partisub{Another.}\n")
        self.assertEqual(problems, ["part-defined-twice"])

    def test_a_note_given_otherwise_than_by_def_fails(self):
        # Unread, it would leave the earlier \def to stand for it.
        for extra in ("\\renewcommand{\\partisub}{Another.}\n", "\\renewcommand*\\partisub{Another.}\n",
                      "\\let\\partisub\\relax\n", "\\futurelet\\partisub\\relax\n",
                      "\\expandafter\\def\\csname partisub\\endcsname{Another.}\n",
                      "\\@namedef{partisub}{Another.}\n", "\\protected@edef\\partisub{Another.}\n",
                      "\\RenewDocumentCommand{\\partisub}{}{Another.}\n", "\\DeclareDocumentCommand\\partisub{}{Another.}\n",
                      "\\NewCommandCopy\\partisub\\relax\n", "\\g@addto@macro\\partisub{ Another.}\n",
                      "\\appto\\partisub{ Another.}\n", "\\tl_set:cn { partisub } { Another. }\n",
                      "\\tl_set:Nn \\partisub {Another.}\n", "\\tl_put_right:Nn \\partisub { Another.}\n",
                      "\\cs_set:Npn \\partisub {Another.}\n", "\\cs_gset:Npx \\partisub {Another.}\n",
                      "\\cs_gset_eq:NN \\partisub \\relax\n", "\\cs_new:Npn \\partisub {Another.}\n",
                      "\\tl_const:Nn \\partisub {Another.}\n",
                      "\\patchcmd\\partisub{a}{b}{}{}\n", "\\xpatchcmd\\partisub{a}{b}{}{}\n",
                      "\\cslet{partisub}\\relax\n", "\\csletcs{partisub}{x}\n", "\\letcs\\partisub{x}\n",
                      "\\renewrobustcmd{\\partisub}{Another.}\n", "\\LetLtxMacro\\partisub\\x\n",
                      "\\AddToHook{cmd/partisub/after}{Another.}\n",
                      "\\ifuf\\else \\renewcommand{\\partisub}{Another.} \\fi\n",
                      "\\unless\\ifuf \\patchcmd\\partisub{a}{b}{}{} \\fi\n"):
            with self.subTest(extra=extra):
                _, problems = parts(extra)
                self.assertEqual(problems, ["part-defined-otherwise"])

    def test_a_use_it_knows_is_no_definition(self):
        # As the style's Part pages use them, and what only reads a macro or sets it in type.
        for extra in ("       \\titlefont\\partheaderfontsize\\partitxt\\\\[2ex]\n",
                      "       \\parttextfontsize\\partiup\\\\[3ex]\n", "       \\partitxt.~\\partitoc\n",
                      "\\ifdefined\\partisub \\fi\n", "\\ifx\\partisub\\relax\\fi\n", "\\MakeUppercase{\\partitxt}\n",
                      "\\ifx\\relax\\partisub\\fi\n", "\\subfont\\partisub\n"):
            with self.subTest(extra=extra):
                sponsors, problems = parts(extra)
                self.assertEqual((sponsors[1], problems), (UVERSA, []))

    def test_what_it_cannot_tell_from_a_definition_fails(self):
        for extra in ("\\cs_if_exist:cTF {partisub} {} {}\n", "\\csname partisub\\endcsname\n",
                      "\\newline\\partitxt\n", "\\tl_use:N \\partisub\n", "\\cs_set_eq:NN \\foo \\partisub\n",
                      "\\ifdef\\partisub{}{}\n", "\\ifundef{\\partisub}{}{}\n"):
            with self.subTest(extra=extra):
                _, problems = parts(extra)
                self.assertEqual(problems, ["part-defined-otherwise"])

    def test_an_ifuf_that_is_only_asked_about_opens_nothing(self):
        # TeX defines these in both editions: so they are the Uversa Press's, and twice.
        for extra in ("\\ifdefined\\ifuf \\def\\partisub{Another.}\\fi\n",
                      "\\ifx\\a\\ifuf \\def\\partisub{Another.}\\fi\n",
                      "\\let\\x\\ifuf\n\\def\\partisub{Another.}\n", "\\let\\ifuf\\iffalse\n\\def\\partisub{Another.}\n",
                      "\\ifuf \\show\\x\\else \\def\\partisub{Another.}\\fi\n",
                      "\\show\\ifuf\n\\def\\partisub{Another.}\n", "\\meaning\\ifuf\n\\def\\partisub{Another.}\n",
                      "\\string\\ifuf\n\\def\\partisub{Another.}\n", "\\noexpand\\ifuf\n\\def\\partisub{Another.}\n"):
            with self.subTest(extra=extra):
                _, problems = parts(extra)
                self.assertEqual(problems, ["part-defined-twice"])

    def test_an_operand_is_one_token(self):
        # \ifxa is a conditional of its own, not \ifx and an operand a: the \ifuf
        # after it is TeX's, and skipped with it, as TeX skips both.
        sponsors, problems = parts("\\newif\\ifxa\n\\ifxa\\ifuf \\def\\partisub{Another.}\\fi\\fi\n")
        self.assertEqual((sponsors[1], problems), (UVERSA, []))

    def test_in_the_foundations_branch_every_conditional_counts(self):
        # Skipping it, TeX counts \iffalse though it is \let's or \ifx's operand.
        for extra in ("\\ifuf \\let\\x\\iffalse \\fi " + UF + " \\fi\n",
                      "\\ifuf \\ifx\\a\\iffalse \\fi \\fi " + UF + " \\fi\n"):
            with self.subTest(extra=extra):
                sponsors, problems = parts(extra)
                self.assertEqual((sponsors[1], problems), (UVERSA, []))

    def test_futurelet_takes_no_operand(self):
        # \futurelet\next puts the \ifuf back, and TeX runs it.
        sponsors, problems = parts("\\futurelet\\next\\ifuf\\relax " + UF + "\\fi\n")
        self.assertEqual((sponsors[1], problems), (UVERSA, []))

    def test_an_ifuf_ends_in_its_own_group(self):
        # An \ifdef that takes no \fi leaves the \ifuf open, and the \else and \fi of
        # another definition's words would end it: the Foundation's note read for the Uversa Press's.
        for extra in ("\\AtBeginDocument{\\ifuf \\ifdef\\foo{}{}\\fi}\n\\def\\helper{\\else \\def\\partisub{F}\\fi}\n",
                      "\\AtBeginDocument{\\ifuf}\n" + UF + "\n\\fi\n",
                      "\\ifuf {\\else} \\fi\n"):
            with self.subTest(extra=extra):
                _, problems = parts(extra)
                self.assertIn("ifuf-across-groups", problems)

    def test_an_ifuf_in_the_uversa_presss_branch_of_another_fails(self):
        _, problems = parts("\\ifuf\\else \\ifuf " + UF + "\\else \\def\\partiisub{Another.}\\fi \\fi\n")
        self.assertIn("ifuf-nested", problems)
        sponsors, problems = parts("\\ifuf \\ifuf " + UF + " \\fi \\fi\n")      # skipped, it is only counted
        self.assertEqual((sponsors[1], problems), (UVERSA, []))

    def test_a_built_name_the_style_reads_is_no_definition(self):
        # As the style's Part pages and \partsubcaption read them.
        extra = ("\\newcommand{\\partpage}[1]{%\n    \\csname part#1txt\\endcsname\\\\[1ex]\n"
                 "  \\subfont\\csname part#1sub\\endcsname\\\\%\n}\n"
                 "\\ExplSyntaxOn\n\\NewDocumentCommand{\\partsubcaption}{m}\n  {\n"
                 "    \\tl_set_eq:Nc \\l__ub_partsub_tl { part#1sub }\n  }\n\\ExplSyntaxOff\n")
        sponsors, problems = parts(extra)
        self.assertEqual((sponsors[1], problems), (UVERSA, []))

    def test_a_built_name_anywhere_else_fails(self):
        for extra in ("\\expandafter\\def\\csname part\\romannumeral1 sub\\endcsname{Changed.}\n",
                      "\\@for\\x:=i\\do{\\@namedef{part\\x sub}{Changed.}}\n",
                      "\\ExplSyntaxOn\n\\cs_new:Npn \\setpartsub #1#2 { \\tl_set:cn { part#1sub } {#2} }\n\\ExplSyntaxOff\n",
                      "\\newcommand{\\setsub}[2]{\\expandafter\\def\\csname part#1sub\\endcsname{#2}}\n"):
            with self.subTest(extra=extra):
                _, problems = parts(extra)
                self.assertEqual(problems, ["part-defined-otherwise"])

    def test_expl3_names_go_on_past_underscore_and_colon(self):
        sponsors, problems = parts("\\ExplSyntaxOn\n\\tl_new:N \\l_ub_partisub_tl\n\\tl_new:N \\partisub_tl\n"
                                   "\\tl_new:N \\l_ub_partisub\n\\ExplSyntaxOff\n")
        self.assertEqual((sponsors[1], problems), (UVERSA, []))

    def test_a_line_break_is_no_command(self):
        sponsors, problems = parts("\\typeout{x\\\\def\\partisub}\n")
        self.assertEqual((sponsors[1], problems), (UVERSA, []))
        _, problems = parts("\\\\\\renewcommand{\\partisub}{Another.}\n")
        self.assertEqual(problems, ["part-defined-otherwise"])

    def test_the_words_of_the_uversa_presss_definition_are_no_tokens(self):
        sponsors, problems = parts(sub_i="\\def\\partisub{Sponsored by partiisub.}\n")
        self.assertEqual((sponsors[1], problems), ("Sponsored by partiisub.", []))

    def test_but_those_of_the_foundations_are_counted_as_tex_skips_them(self):
        # Setting the Uversa Press's edition, TeX skips the Foundation's branch and
        # counts every \fi in it: this one ends the \ifuf inside the definition's
        # braces (TeX: "Too many }'s"), and what follows is read.
        _, problems = parts("\\ifuf \\def\\partisub{Foundation \\fi only} \\def\\partiisub{Foundation} \\fi\n")
        self.assertEqual(problems, ["ifuf-across-groups", "part-defined-twice"])

    def test_but_not_in_the_foundations_branch(self):
        sponsors, problems = parts("\\ifuf \\renewcommand{\\partisub}{Foundation} \\fi\n")
        self.assertEqual((sponsors[1], problems), (UVERSA, []))

    def test_a_commented_definition_is_none(self):
        sponsors, problems = parts("% \\def\\partisub{Another.}\n")
        self.assertEqual(sponsors[1], UVERSA)
        self.assertEqual(problems, [])

    def test_a_line_break_before_a_word_is_no_conditional(self):
        # \\ is a control symbol: "\\fi rst" is a line break and a word, not \fi.
        sponsors, problems = parts("\\ifuf \\typeout{Both\\\\fi rst} " + UF + " \\fi\n")
        self.assertEqual((sponsors[1], problems), (UVERSA, []))
        sponsors, problems = parts(sub_i="\\def\\partisub{Sponsored\\\\if need be.}\n")
        self.assertEqual((sponsors[1], problems), ("Sponsored if need be.", []))

    def test_a_newif_declares_and_opens_nothing(self):
        sponsors, problems = parts("\\newif \\ifuf\n\\newif\\ifufnote\n")
        self.assertEqual((sponsors[1], problems), (UVERSA, []))

    def test_an_ifuf_left_open_fails(self):
        _, problems = parts("\\AtBeginDocument{\\ifuf\n  " + UF + "%\n")
        self.assertEqual(problems, ["ifuf-unclosed"])

    def test_a_note_without_a_closing_brace_on_its_line_fails(self):
        _, problems = parts(sub_i="\\def\\partisub{Sponsored by\nmore.}\n")
        self.assertIn("part-markup", problems)


class Oracle(unittest.TestCase):
    """build/oracle.py build_italics: the press's extract_tex.py, run as the Uversa Press's."""

    def italics(self, edition="uversa", returncode=0, write=True, stale=False):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            press = tmp / "press"
            (press / "tools" / "text-verify").mkdir(parents=True)
            (press / "tools" / "text-verify" / "extract_tex.py").write_text("", encoding="utf-8")
            (press / "tex").mkdir()
            for n in (1, 2):
                (press / "tex" / f"p{n:03d}.tex").write_text("", encoding="utf-8")
            if stale:                   # the last run's, which a failed run must not stand on
                last = tmp / "var" / "pressverify" / "artifacts" / "text-verify" / "tex"
                last.mkdir(parents=True)
                for n in (1, 2):
                    (last / f"p{n:03d}.jsonl").write_text(json.dumps({"paper": n, "edition": "uversa"}) + "\n")

            def run(argv, cwd, **kw):
                calls.append(argv)
                if write:
                    out = pathlib.Path(cwd) / "artifacts" / "text-verify" / "tex"
                    out.mkdir(parents=True, exist_ok=True)
                    for n in (1, 2):
                        head = "not json" if edition == "not json" else json.dumps({"paper": n, "edition": edition})
                        (out / f"p{n:03d}.jsonl").write_text(head + "\n")
                return subprocess.CompletedProcess(argv, returncode, "", "" if returncode == 0 else "it broke")

            report = Report()
            with mock.patch.object(oracle, "ROOT", tmp), mock.patch.object(oracle.subprocess, "run", run):
                produced = oracle.build_italics({"press": {"path": press}}, report)
        return produced, codes(report), calls

    def test_it_is_asked_for_the_uversa_presss(self):
        produced, problems, calls = self.italics()
        self.assertIsNotNone(produced)
        self.assertEqual(problems, [])
        self.assertEqual(calls[0][3:], ["--edition", "uversa", "tex/p001.tex", "tex/p002.tex"])

    def test_a_failed_run_fails(self):
        for returncode, write in ((1, True), (1, False)):
            with self.subTest(returncode=returncode, write=write):
                produced, problems, _ = self.italics(returncode=returncode, write=write)
                self.assertIsNone(produced)
                self.assertEqual(problems, ["oracle-build-failed"])

    def test_the_last_runs_papers_are_not_this_ones(self):
        produced, problems, _ = self.italics(write=False, stale=True)
        self.assertIsNone(produced)
        self.assertEqual(problems, ["oracle-build-failed"])

    def test_papers_of_the_foundations_edition_fail(self):
        produced, problems, _ = self.italics(edition="uf")
        self.assertIsNone(produced)
        self.assertEqual(problems, ["oracle-edition"])

    def test_a_paper_that_says_no_edition_fails(self):
        for edition in (None, "not json"):
            with self.subTest(edition=edition):
                produced, problems, _ = self.italics(edition=edition)
                self.assertIsNone(produced)
                self.assertEqual(problems, ["oracle-edition"])

    def test_it_writes_nothing_outside_var(self):
        # var/pressverify linked out of var/, and its papers' directory linked back in or not.
        for back_in in (False, True):
            with self.subTest(back_in=back_in), tempfile.TemporaryDirectory() as tmp, \
                    tempfile.TemporaryDirectory() as outside:
                tmp, outside = pathlib.Path(tmp), pathlib.Path(outside)
                (tmp / "var").mkdir()
                (tmp / "var" / "pressverify").symlink_to(outside)
                if back_in:
                    (tmp / "var" / "papers").mkdir()
                    (outside / "artifacts").symlink_to(tmp / "var" / "papers")
                press = tmp / "press"
                (press / "tools" / "text-verify").mkdir(parents=True)
                (press / "tools" / "text-verify" / "extract_tex.py").write_text("", encoding="utf-8")
                (press / "tex").mkdir()
                report = Report()
                with mock.patch.object(oracle, "ROOT", tmp), \
                        mock.patch.object(oracle.subprocess, "run", lambda *a, **k: self.fail("it ran")):
                    self.assertIsNone(oracle.build_italics({"press": {"path": press}}, report))
                self.assertEqual(codes(report), ["oracle-build-failed"])
                self.assertEqual(sorted(x.name for x in outside.iterdir()), ["artifacts"] if back_in else [])

    def test_it_clears_nothing_outside_var(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            tmp, outside = pathlib.Path(tmp), pathlib.Path(outside)
            (outside / "text-verify" / "tex").mkdir(parents=True)
            kept = outside / "text-verify" / "tex" / "p001.jsonl"
            kept.write_text("{}\n")
            (tmp / "var" / "pressverify").mkdir(parents=True)
            (tmp / "var" / "pressverify" / "artifacts").symlink_to(outside)
            press = tmp / "press"
            (press / "tools" / "text-verify").mkdir(parents=True)
            (press / "tools" / "text-verify" / "extract_tex.py").write_text("", encoding="utf-8")
            (press / "tex").mkdir()
            report = Report()
            with mock.patch.object(oracle, "ROOT", tmp), \
                    mock.patch.object(oracle.subprocess, "run", lambda *a, **k: self.fail("it ran")):
                self.assertIsNone(oracle.build_italics({"press": {"path": press}}, report))
            self.assertEqual(codes(report), ["oracle-build-failed"])
            self.assertTrue(kept.exists())


_HYPHEN_PRINT = []


def hyphen_print():
    if not _HYPHEN_PRINT:
        spec = importlib.util.spec_from_file_location("hyphen_print", ROOT / "tools" / "hyphen_print.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _HYPHEN_PRINT.append(module)
    return _HYPHEN_PRINT[0]


UVERSA_PAGE = "The Index contained in this book is protected by US copyright and is used by permission."


def a_pdf(subject: str | None = None, words: str = "") -> bytes:
    """A PDF of one page with the words given, which pdfinfo and pdftotext read, and the /Subject given."""
    stream = b"BT /F1 6 Tf 2 20 Td (" + words.encode() + b") Tj ET"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 50] /Resources << /Font << /F1 5 0 R >> >>"
            b" /Contents 6 0 R >>",
            b"<< /Subject (" + (subject or "").encode() + b") >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info 4 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


@unittest.skipUnless(shutil.which("pdfinfo") and shutil.which("pdftotext"), "poppler-utils is not installed")
class PrintedBook(unittest.TestCase):
    """tools/hyphen_print.py: which edition the press built a PDF as, and the refusal."""

    def pdf(self, tmp, select: str | None = None, select_newer: bool = False, name="urantia-uversa-press.pdf",
            subject: str | None = None, words: str = ""):
        pdf = pathlib.Path(tmp) / name
        pdf.write_bytes(a_pdf(subject, words))
        if select is not None:
            sel = pathlib.Path(tmp) / "select-book.tex"
            sel.write_text(select, encoding="utf-8")
            os.utime(sel, (1_000, 1_000))
            os.utime(pdf, (2_000, 2_000) if not select_newer else (500, 500))
        return pdf

    def edition(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            return hyphen_print().edition(self.pdf(tmp, **kw))

    def test_the_book_in_the_press_tree_by_its_selection(self):
        self.assertEqual(self.edition(select=""), "uversa")
        self.assertEqual(self.edition(select="\\uftrue\n", words=UVERSA_PAGE), "uf")
        self.assertIsNone(self.edition(select="", select_newer=True, words=UVERSA_PAGE))

    def test_any_other_by_its_name_subject_or_copyright_page(self):
        self.assertEqual(self.edition(name="Urantia_Book_UF_20261207.pdf", words=UVERSA_PAGE), "uf")
        self.assertEqual(self.edition(name="press.pdf", words=UVERSA_PAGE,
                                      subject="book 33340f3; Urantia Foundation edition, no index"), "uf")
        self.assertEqual(self.edition(name="Urantia_Book_20261121.pdf", words=UVERSA_PAGE,
                                      subject="book 33340f3; index 194519e"), "uversa")
        self.assertEqual(self.edition(words=UVERSA_PAGE), "uversa")       # the book, copied out of the tree
        self.assertIsNone(self.edition())                                  # nothing says which
        self.assertIsNone(self.edition(name="Urantia_Book_20261121.pdf", subject="book 33340f3; index 194519e"))

    def test_a_select_book_tex_beside_another_pdf_is_not_its(self):
        self.assertEqual(self.edition(name="The-Urantia-Book-2012.pdf", select="", select_newer=True,
                                      words=UVERSA_PAGE), "uversa")

    def test_a_link_is_followed_to_the_file(self):
        with tempfile.TemporaryDirectory() as built, tempfile.TemporaryDirectory() as elsewhere:
            pdf = self.pdf(built, select="\\uftrue\n", words=UVERSA_PAGE)
            link = pathlib.Path(elsewhere) / "book.pdf"
            link.symlink_to(pdf)
            self.assertEqual(hyphen_print().edition(link), "uf")

    def test_none_when_pdfinfo_cannot_read_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = pathlib.Path(tmp) / "book.pdf"
            pdf.write_bytes(b"not a PDF")
            self.assertIsNone(hyphen_print().edition(pdf))

    def test_the_tool_refuses_all_but_the_uversa_presss(self):
        for kw in ({"select": "\\uftrue\n"}, {"select": "", "select_newer": True},
                   {"name": "Urantia_Book_UF_20261207.pdf", "words": UVERSA_PAGE}, {"name": "book.pdf"}):
            with self.subTest(kw=kw), tempfile.TemporaryDirectory() as tmp:
                pdf = self.pdf(tmp, **kw)
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    self.assertEqual(hyphen_print().main([str(pdf)]), 2)
                self.assertIn("the site sets the Uversa Press's", err.getvalue())


class Table(unittest.TestCase):
    def test_the_first_argument_whatever_upstream_is_set_to(self):
        up = press_macros._upstream
        try:
            up.set_edition("uf")
            self.assertEqual(up.TABLE["uvuf"].which, 2)        # upstream follows it ...
            self.assertEqual(press_macros.build_table()["uvuf"].which, 1)   # ... and ours does not
        finally:
            up.set_edition("uversa")

    def test_every_macro_upstream_sets_by_edition_is_overridden(self):
        # Ours copies upstream's other entries as they stand when it is imported.
        up = press_macros._upstream

        def table():
            return {k: (v.action, v.opt, v.args, v.which, v.text) for k, v in up.TABLE.items()}
        try:
            up.set_edition("uversa")
            uversa = table()
            up.set_edition("uf")
            uf = table()
        finally:
            up.set_edition("uversa")
        differ = {k for k in uversa.keys() | uf.keys() if uversa.get(k) != uf.get(k)}
        self.assertTrue(differ)
        self.assertLessEqual(differ, set(press_macros.OVERRIDES))


@unittest.skipUnless(DB.exists(), "var/ub.db has not been built (make data)")
class Built(unittest.TestCase):
    def test_the_printed_readings(self):
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        text = dict(con.execute("SELECT ref, text FROM paragraph WHERE ref IN ('11:7.3', '58:1.7', '119:8.9')"))
        self.assertIn("resemble a Maltese cross", text["11:7.3"])
        self.assertIn("a marine origin, the ideal conditions", text["58:1.7"])
        self.assertTrue(text["119:8.9"].startswith("This paper, depicting"))

    def test_the_printed_sponsorship_notes(self):
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        sponsor = dict(con.execute("SELECT n, sponsor FROM part"))
        self.assertIn("a Uversa Corps of superuniverse personalities", sponsor[1])
        self.assertTrue(all(sponsor[n].endswith(".") for n in (1, 2, 3, 4)))


if __name__ == "__main__":
    unittest.main()
