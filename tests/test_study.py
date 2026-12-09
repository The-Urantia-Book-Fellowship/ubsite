"""The study edition's notes, reviewed one paper at a time (build/study.py).

Proved on a throwaway repository and a made-up paragraph, so the study
edition is never read: what the reader takes from a paper, the list of its
notes and sources made of that (data/study/origins.tsv, which the build reads
where it read the edition until 2026-12-09), how a reviewed copy is held to
the list, where a marker stands, and how a note is set.
"""

import pathlib
import subprocess
import sys
import tempfile
import textwrap
import tomllib
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "study"))

import block  # noqa: E402
from build import config, study  # noqa: E402
from build.expand import Expanded, Note, Span  # noqa: E402
from build.problems import Report  # noqa: E402
from build.readers import study as reader  # noqa: E402
from build.readers.press import Paper, Paragraph  # noqa: E402
from build.render import render  # noqa: E402

PAPER = textwrap.dedent(r"""
    \upaper{0}{Foreword}
    \vs p000 0:1 In the minds of the mortals of Urantia\fnst{A {nested \bibemph{note}} with \} brace.} --- the name of your world --- there exists great confusion.\fnst{Second.}
    \vs p000 0:2 \pc Plain paragraph.
    \quizlink
    \tunemarkuptwo{nobiblio}{}{%
    \begin{thebibliography}{100}
    \bibitem{p000Hart1}
    Charles Hartshorne.
    {``Man's Vision of God.''}
    {\em Chicago: Willett, Clark \&\ Company}, 1941.
    \end{thebibliography}
    }
    """).lstrip()

PRESS = {"0:0.1": "In the minds of the mortals of Urantia—the name of your world—there exists"
                  " great confusion respecting the meanings of such terms as God, divinity, and deity.",
         "0:0.2": "It is exceedingly difficult to present enlarged concepts and advanced truth."}
CHART = "https://urantiabooksources.com/wp-content/uploads/2019/12/000.pdf"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t",
                           "-c", "user.email=t@example.invalid", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def press():
    paras = []
    for ref, text in PRESS.items():
        s, n = ref.split(":")[1].split(".")
        paras.append(Paragraph(0, int(s), int(n), "vs", 1, Expanded(text, [], [], {}, set())))
    return [Paper(0, "Foreword", None, {0: ""}, paras)]


def codes(report):
    return sorted({p.code for p in report.problems})


class Study(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = pathlib.Path(self.tmp.name) / "study"
        self.tex = self.repo / "tex"
        self.tex.mkdir(parents=True)
        (self.tex / "p000.tex").write_text(PAPER, encoding="utf-8")
        git(self.repo, "init", "-q")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "v1")
        self.at = git(self.repo, "rev-parse", "HEAD")
        self.data = pathlib.Path(self.tmp.name) / "data"
        self.data.mkdir()
        self.block = {"path": self.data, "charts": {0: {"url": CHART}}, "library": []}
        report = Report()
        self.orig = reader.read(self.tex, self.at, [0], report)[0]
        self.assertEqual(report.problems, [])

    def tearDown(self):
        self.tmp.cleanup()

    def toml(self, notes=None, chart=CHART, sources=None, dropped=None, dated="2019-12-04",
             ahead=None):
        o = self.orig
        if notes is None:
            notes = [("0:0.1", "mortals of Urantia", o.notes[0].origin,
                      r"See \cite{Hart}, p.~8: ``seven'' cases.", "block")]
        if dropped is None:
            dropped = [("at", "0:0.1", o.notes[1].origin, "the edition's own reading")]
        if sources is None:
            sources = [("Hart", o.sources[0].origin, r"Charles Hartshorne, \emph{Man's Vision of God} (1941).")]
        out = ["paper = 0", f'chart = "{chart}"'] + ([f"chart_date = {dated}"] if dated else []) \
            + ([f"ahead = {ahead}"] if ahead is not None else []) + [""]
        for key, origin, tex in sources:
            out += ["[[source]]", f'key = "{key}"', f'origin = "{origin}"', f"tex = '''{tex}'''", ""]
        for at, after, origin, tex, credit, *corrects in notes:
            out += ["[[note]]", f'at = "{at}"', f'after = "{after}"', f'origin = "{origin}"',
                    f"tex = '''{tex}'''"] + ([f'credit = "{credit}"'] if credit else []) \
                + [f"corrects = '''{c}'''" for c in corrects] + [""]
        for kind, what, origin, why in dropped:
            out += ["[[dropped]]", f'{kind} = "{what}"', f'origin = "{origin}"', f'why = "{why}"', ""]
        (self.data / "000.toml").write_text("\n".join(out), encoding="utf-8")

    def origins(self, report):
        """The list the build reads, made of the throwaway edition as it stands
        at self.at, as tools/study/draft.py --origins makes it of the real one:
        written out and read back, so every test goes through the file's form."""
        f = pathlib.Path(self.tmp.name) / "origins.tsv"
        f.write_text(study.origins_text(reader.read(self.tex, self.at, [0], report), self.at),
                     encoding="utf-8")
        return study.load_origins(report, f)

    def attach(self):
        report = Report()
        cur = study.load_curated(report, self.data)
        papers = press()
        built = study.attach(papers, cur, self.origins(report), self.block, report)
        return papers, built, report

    # -- the reader -------------------------------------------------------
    def test_reader_counts_braces_and_skips_escapes(self):
        n = self.orig.notes
        self.assertEqual([x.body for x in n],
                         ["A {nested \\bibemph{note}} with \\} brace.", "Second."])
        self.assertEqual([(x.ref, x.k) for x in n], [("0:0.1", 0), ("0:0.1", 1)])
        self.assertTrue(n[1].before.endswith("great confusion."))
        self.assertEqual(n[0].origin, reader.digest(n[0].body))
        s = self.orig.sources
        self.assertEqual([x.key for x in s], ["p000Hart1"])
        self.assertEqual(s[0].body, "Charles Hartshorne.\n{``Man's Vision of God.''}\n"
                                    "{\\em Chicago: Willett, Clark \\&\\ Company}, 1941.")

    def test_reader_reads_the_commit_not_the_worktree(self):
        (self.tex / "p000.tex").write_text(PAPER.replace("Second.", "Changed."), encoding="utf-8")
        self.assertEqual(reader.read(self.tex, self.at, [0], Report())[0].notes[1].body, "Second.")
        self.assertEqual(reader.read(self.tex, "worktree", [0], Report())[0].notes[1].body, "Changed.")

    def test_reader_refuses_what_it_cannot_be_sure_of(self):
        for bad, code in [(PAPER.replace("Second.}", "Second.} % a comment"), "study-note-comment"),
                          (PAPER + "\\section{x\\fnst{y}}\n", "study-note-unplaced"),
                          (PAPER.replace("\\tunemarkuptwo{nobiblio}{}{%\n", ""),
                           "study-bibliography-wrapper"),
                          (PAPER + "\\bibitem{stray}\n", "study-bibitem-unwrapped"),
                          (PAPER.replace("Second.}", "Second."), "study-note-unbalanced")]:
            with self.subTest(code=code):
                report = Report()
                reader.read_paper(0, bad, report)
                self.assertIn(code, codes(report))

    # -- accounting -------------------------------------------------------
    def test_a_reviewed_paper_attaches(self):
        self.toml()
        papers, built, report = self.attach()
        self.assertEqual(report.problems, [])
        q = papers[0].paragraphs[0]
        a = PRESS["0:0.1"].index("Urantia") + len("Urantia")
        self.assertEqual([(s.start, s.attr) for s in q.ex.spans],
                         [(a, {"kind": "study", "key": "st0_0_1_0", "n": 1, "hs": True})])
        note = q.ex.notes[0]
        self.assertEqual((note.offset, note.kind), (a, "study"))
        self.assertEqual(note.text, "See [1], p.\u00a08: “seven” cases.")
        self.assertEqual(built.papers[0]["block_date"], "2019-12-04")
        self.assertEqual(built.papers[0]["n_dropped"], 1)
        self.assertEqual(built.notes[0]["cites"], ["Hart"])
        self.assertEqual(built.sources[0]["text"], "Charles Hartshorne, Man’s Vision of God (1941).")
        self.assertIn('<a class="fn" href="#fnst0_0_1_0" id="fnrefst0_0_1_0" data-k="st"'
                      ' data-n="1" data-hs="1" aria-label="Note 1"></a>—the name',
                      render(q.ex.text, q.ex.spans, "0_0_1"))

    def test_a_note_on_the_words_of_a_1955_reading(self):
        """A study note may stand on the very words a 1955 reading marks
        (0:1.24's edition note did, after "perfection in all").  The press's
        marker stays first and keeps its number, the study note's follows it,
        and each links its own note."""
        self.toml()
        papers = press()
        q = papers[0].paragraphs[0]
        a = PRESS["0:0.1"].index("Urantia") + len("Urantia")
        q.ex.notes.append(Note(a, "variant-1955", "Urantia", "Urantia", []))
        q.ex.spans.append(Span(a, a, "fnref", {"kind": "variant-1955", "i": 0}))
        report = Report()
        study.attach(papers, study.load_curated(report, self.data),
                     self.origins(report), self.block, report)
        self.assertEqual(report.problems, [])
        self.assertEqual([(n.offset, n.kind) for n in q.ex.notes], [(a, "variant-1955"), (a, "study")])
        html = render(q.ex.text, q.ex.spans, "0_0_1")
        self.assertIn('Urantia<a class="fn" href="#fn0_0_1_0" id="fnref0_0_1_0" data-k="1955"'
                      ' aria-label="1955 reading"></a><a class="fn" href="#fnst0_0_1_0"'
                      ' id="fnrefst0_0_1_0" data-k="st" data-n="1"', html)

    def test_every_original_is_accounted_for_once(self):
        o = self.orig
        for kw, code in [({"dropped": []}, "study-unaccounted"),
                         ({"dropped": [("at", "0:0.1", o.notes[0].origin, "twice")]},
                          "study-origin-unknown"),
                         ({"dropped": [("at", "0:0.2", o.notes[1].origin, "elsewhere")]},
                          "study-moved"),
                         ({"sources": []}, "study-unaccounted")]:
            with self.subTest(code=code):
                self.toml(**kw)
                self.assertIn(code, codes(self.attach()[2]))

    def test_notes_written_ahead_of_a_papers_review(self):
        """A note points only to a note that is on the site, so the note pointed
        to is written in its own paper ahead of that paper's turn (Tigran,
        2026-11-15: 103:8.6 and 112:3.2, which the Foreword's notes point to).
        `ahead = true`: the edition's other notes and sources there wait for
        the review, neither carried nor dropped, and so does Block's chart;
        what is carried is held to its original as in any paper."""
        o = self.orig
        one = [("0:0.1", "mortals of Urantia", o.notes[0].origin, "The editor's note, reviewed.", None)]
        # one note of two, no source, no chart named though Block has one
        self.toml(notes=one, sources=[], dropped=[], chart="none", dated=None, ahead="true")
        _, built, report = self.attach()
        self.assertEqual(report.problems, [])
        self.assertEqual((built.papers[0]["ahead"], built.papers[0]["n_notes"],
                          built.papers[0]["block_url"]), (1, 1, None))
        # the same file without the key is a reviewed paper, and fails twice over
        self.toml(notes=one, sources=[], dropped=[], chart="none", dated=None)
        got = codes(self.attach()[2])
        self.assertIn("study-unaccounted", got)
        self.assertIn("block-chart-new", got)
        self.assertEqual(self.attach()[1].papers[0]["ahead"], 0)
        # ahead or not, an origin the edition has not is refused, and so is one claimed twice
        for notes, dropped in [([("0:0.1", "mortals of Urantia", "0" * 16, "Changed upstream.", None)], []),
                               (one, [("at", "0:0.1", o.notes[0].origin, "twice")])]:
            self.toml(notes=notes, sources=[], dropped=dropped, chart="none", dated=None, ahead="true")
            self.assertIn("study-origin-unknown", codes(self.attach()[2]))
        # a note credited to Block needs his chart named, ahead too; named, it is held to the manifest
        blocks = [("0:0.1", "mortals of Urantia", "none", "Block's finding.", "block")]
        self.toml(notes=blocks, sources=[], dropped=[], chart="none", dated=None, ahead="true")
        self.assertIn("study-credit", codes(self.attach()[2]))
        self.toml(notes=blocks, sources=[], dropped=[], ahead="true")
        _, built, report = self.attach()
        self.assertEqual(report.problems, [])
        self.assertEqual(built.papers[0]["block_date"], "2019-12-04")
        self.toml(notes=blocks, sources=[], dropped=[], chart=CHART.replace("2019/12", "2020/01"),
                  ahead="true")
        self.assertIn("block-chart-revised", codes(self.attach()[2]))
        # and the key is true or false
        self.toml(notes=one, sources=[], dropped=[], chart="none", dated=None, ahead='"yes"')
        report = Report()
        study.load_curated(report, self.data)
        self.assertIn("study-ahead", codes(report))

    def test_a_note_the_review_adds(self):
        """A note the edition lacks, origin "none", as at 2:1.1, where Block's
        finding is a note of its own beside the editor's: counted against no
        \\fnst, stored without an origin, placed and numbered as any other."""
        o = self.orig
        notes = [("0:0.1", "mortals of Urantia", o.notes[0].origin, r"See \cite{Hart}.", None),
                 ("0:0.1", "great confusion", "none", "Block's finding.", "block")]
        self.toml(notes=notes)
        _, built, report = self.attach()
        self.assertEqual(report.problems, [])
        self.assertEqual([(n["num"], n["origin"], n["credit"]) for n in built.notes],
                         [(1, o.notes[0].origin, None), (2, None, "block")])
        self.toml(notes=notes[1:], sources=[])
        self.assertIn("study-unaccounted", codes(self.attach()[2]))

    def test_a_note_that_corrects_blocks_chart(self):
        """A note credited to Block that corrects his chart from the original
        says what it gives for his, set as a note is, and only such a note may
        (Tigran, 2026-10-19)."""
        o = self.orig
        note = ("0:0.1", "mortals of Urantia", o.notes[0].origin, r"See \cite{Hart}, p.~8.", "block",
                r"p.~8 for his 9, ``seven'' for ``six''")
        self.toml(notes=[note])
        _, built, report = self.attach()
        self.assertEqual(report.problems, [])
        self.assertEqual(built.notes[0]["corrects"], "p.\u00a08 for his 9, “seven” for “six”")
        self.toml(notes=[note[:4] + (None,) + note[5:]])
        self.assertIn("study-corrects", codes(self.attach()[2]))
        self.toml(notes=[note[:5] + (r"\cite{Hart}",)])
        self.assertIn("study-corrects", codes(self.attach()[2]))
        self.toml(notes=[note[:5] + ("",)])
        self.assertIn("study-corrects", codes(self.attach()[2]))

    def test_a_source_the_review_adds(self):
        """A work a note quotes and the edition does not list is carried with
        origin "none": counted against no \\bibitem, stored without an origin,
        and like any source, cited by a note or a failure."""
        o = self.orig
        hart = ("Hart", o.sources[0].origin, r"Charles Hartshorne, \emph{Man's Vision of God} (1941).")
        white = ("White1911", "none", r"Ellen G. White, \emph{The Great Controversy} (1911).")
        cited = [("0:0.1", "mortals of Urantia", o.notes[0].origin,
                  r"See \cite{Hart}, and White~\cite{White1911}, p.~493.", "block")]
        self.toml(sources=[hart, white], notes=cited)
        _, built, report = self.attach()
        self.assertEqual(report.problems, [])
        self.assertEqual([(s["key"], s["origin"]) for s in built.sources],
                         [("Hart", o.sources[0].origin), ("White1911", None)])
        self.toml(sources=[hart, white])
        self.assertEqual(codes(self.attach()[2]), ["study-source-uncited"])
        self.toml(sources=[white], notes=cited)
        self.assertIn("study-unaccounted", codes(self.attach()[2]))

    def test_a_work_that_can_be_read_freely_has_its_page(self):
        """data/block/LIBRARY.tsv gives a work its page in Tigran's library.
        The list is committed and holds only works a reader who has not
        logged in can open, so a line whose `public` is no fails, as one out
        of form does: `public` other than yes or no, a key twice, or a page
        that is not its file's.  And the list's absence fails, where it built
        a Bibliography with no page until 2026-12-09."""
        self.toml()
        page = "https://ulib.example/#/item/Science/Philosophy/Hart/Man's Vision.pdf"
        line = {"key": "Hart", "file": "/Books/Science/Philosophy/Hart/Man's Vision.pdf",
                "url": "https://ulib.example/#/item/Science/Philosophy/Hart/Man%27s%20Vision.pdf",
                "public": "yes"}
        other = {"key": "Other", "file": "/Books/Other.pdf",
                 "url": "https://ulib.example/#/item/Other.pdf", "public": "no"}
        for rows, url, want in [(None, None, ["library-missing"]),
                                ([], None, []),
                                ([line], line["url"], []),
                                ([line, other], line["url"], ["library-private"]),
                                ([{**line, "public": "no"}], None, ["library-private"]),
                                ([{**line, "public": "Yes"}], None, ["library-public"]),
                                ([line, line], line["url"], ["library-key-twice"]),
                                ([{**line, "url": page}], None, ["library-url"]),
                                ([{**line, "url": line["url"].replace("https", "http")}], None,
                                 ["library-url"]),
                                ([{**line, "file": line["file"].replace("/Books/", "/Other/")}], None,
                                 ["library-url"]),
                                ([{"key": "Hart", "file": line["file"], "url": line["url"]}], None,
                                 ["library-columns"])]:
            with self.subTest(rows=rows):
                self.block = {"path": self.data, "charts": {0: {"url": CHART}}, "library": rows}
                _, built, report = self.attach()
                self.assertEqual(codes(report), want)
                self.assertEqual([s["url"] for s in built.sources], [url])
        # The full record, originals/LIBRARY.tsv, is held to the same form
        # (tests/test_block.py), and there a line that is not public is in place.
        report = Report()
        self.assertEqual(study.library_form([line, other], "the record", report), [line, other])
        self.assertEqual(report.problems, [])
        self.assertEqual(study.library_form([line, {**other, "public": "No"}], "the record", report), [line])
        self.assertEqual(codes(report), ["library-public"])

    def test_a_key_names_one_work_in_every_paper(self):
        """The Bibliography lists a work once, by its key, whichever paper
        cites it: the same key for two works fails, and two keys for one."""
        hart = {"paper_n": 0, "key": "Hartshorne", "html": "Charles Hartshorne, <em>Man’s Vision</em>."}
        knud = {"paper_n": 1, "key": "Knudson", "html": "Albert C. Knudson, <em>The Doctrine of God</em>."}
        for later, want in [({**hart, "paper_n": 2}, []),
                            ({**knud, "paper_n": 2}, []),
                            ({**knud, "paper_n": 2, "key": "Hartshorne"}, ["study-source-key"]),
                            ({**hart, "paper_n": 2, "key": "Hartshorne1941"}, ["study-source-key"]),
                            ({**hart, "paper_n": 2, "html": "C. Hartshorne, <em>Man’s Vision</em>."},
                             ["study-source-key"])]:
            with self.subTest(later=later):
                report = Report()
                study.one_work_one_key([hart, knud, later], report)
                self.assertEqual(codes(report), want)

    def test_a_note_changed_upstream_fails_until_reviewed(self):
        """The edition is retired and its list made once; were the list ever
        made again of another commit, a note changed there would fail the
        papers that carry it, as it did when the build read the edition."""
        self.toml()
        (self.tex / "p000.tex").write_text(PAPER.replace("Second.", "Second, revised."), encoding="utf-8")
        git(self.repo, "commit", "-qam", "v2")
        self.at = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(codes(self.attach()[2]), ["study-origin-unknown", "study-unaccounted"])

    # -- the list of the edition's notes and sources ------------------------
    def test_the_list_is_the_edition_by_origin_and_nothing_of_its_words(self):
        report = Report()
        text = study.origins_text(reader.read(self.tex, self.at, [0], report), self.at)
        o = self.orig
        rows = [x.split("\t") for x in text.split("\n") if x and not x.startswith("#")]
        self.assertEqual(rows, [list(study.ORIGINS_COLUMNS),
                                ["0", "note", "0:0.1", o.notes[0].origin],
                                ["0", "note", "0:0.1", o.notes[1].origin],
                                ["0", "source", "p000Hart1", o.sources[0].origin]])
        self.assertIn(self.at, text)
        for words in ("nested", "Second", "Hartshorne", "Vision"):
            self.assertNotIn(words, text)
        got = self.origins(report)
        self.assertEqual(report.problems, [])
        self.assertEqual(list(got), [0])
        self.assertEqual([(x.ref, x.origin) for x in got[0].notes],
                         [("0:0.1", o.notes[0].origin), ("0:0.1", o.notes[1].origin)])
        self.assertEqual([(x.key, x.origin) for x in got[0].sources], [("p000Hart1", o.sources[0].origin)])

    def test_the_list_out_of_form_is_refused(self):
        f = pathlib.Path(self.tmp.name) / "origins.tsv"
        head = "\t".join(study.ORIGINS_COLUMNS) + "\n"
        good = "0\tnote\t0:0.1\t" + "a" * 16 + "\n"
        for text, code in [(None, "study-origins-absent"),
                           ("", "study-origins-form"),
                           ("# only a comment\n", "study-origins-form"),
                           (good, "study-origins-form"),                                  # no header
                           (head + "0\tnote\t0:0.1\n", "study-origins-form"),            # a column short
                           (head + "0\tfootnote\t0:0.1\t" + "a" * 16 + "\n", "study-origins-form"),
                           (head + "0\tnote\t1:0.1\t" + "a" * 16 + "\n", "study-origins-form"),   # another paper's
                           (head + "197\tnote\t197:0.1\t" + "a" * 16 + "\n", "study-origins-form"),
                           (head + "00\tnote\t0:0.1\t" + "a" * 16 + "\n", "study-origins-form"),
                           (head + "0\tnote\t0:0.1\t" + "A" * 16 + "\n", "study-origins-form"),
                           (head + "0\tnote\t0:0.1\t" + "a" * 15 + "\n", "study-origins-form"),
                           (head + "0\tsource\t\t" + "a" * 16 + "\n", "study-origins-form"),
                           (head + good + "0\tnote\t0:0.1\tnone\n", "study-origins-form")]:
            with self.subTest(text=text):
                if text is None:
                    f.unlink(missing_ok=True)
                else:
                    f.write_text(text, encoding="utf-8")
                report = Report()
                self.assertIsNone(study.load_origins(report, f))
                self.assertEqual(codes(report), [code])
        f.write_text("# a comment\n" + head + good + "3\tsource\tKnudson\t" + "b" * 16 + "\n", encoding="utf-8")
        report = Report()
        got = study.load_origins(report, f)
        self.assertEqual((report.problems, sorted(got)), ([], [0, 3]))

    def test_make_check_holds_the_list_to_its_count_and_digest(self):
        """study.check, `make check`'s "study notes": a line lost from the list,
        or changed, fails on any machine, with no edition to say so."""
        import contextlib
        import io
        f = pathlib.Path(self.tmp.name) / "origins.tsv"
        text = study.origins_text(reader.read(self.tex, self.at, [0], Report()), self.at)
        f.write_text(text, encoding="utf-8")
        want = pathlib.Path(self.tmp.name) / "expectations.toml"

        lists = {"charts": {0: {"url": CHART}}, "sha256": "c" * 64, "library": [], "library_sha256": "d" * 64}

        def run(block=lists, **over):
            v = {"study_footnotes": 2, "papers_with_notes": 1, "human_sources": 1, "papers_with_sources": 1,
                 "origins_sha256": f'"{study.origins_sha256(f)}"'} | over
            want.write_text("[study]\n" + "".join(f"{k} = {x}\n" for k, x in v.items()), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                rc = study.check(block, f, want)
            return rc, out.getvalue()

        self.assertEqual(run()[0], 0)
        # Block's list and the library's map are committed (data/block/): either gone fails
        for gone in ("charts", "library"):
            rc, said = run(lists | {gone: None})
            self.assertEqual(rc, 1, gone)
            self.assertIn("which is committed", said)
        rc, said = run(study_footnotes=3)
        self.assertEqual(rc, 1)
        self.assertIn("EXPECTED 3", said)
        self.assertEqual(run(origins_sha256='"' + "0" * 64 + '"')[0], 1)
        # a line lost: the count and the digest both say so
        f.write_text("".join(text.splitlines(keepends=True)[:-1]), encoding="utf-8")
        want_sha = study.origins_sha256(f)
        f.write_text(text, encoding="utf-8")
        self.assertEqual(run(human_sources=0, papers_with_sources=0, origins_sha256=f'"{want_sha}"')[0], 1)
        # and out of form, or absent, it fails before any count
        f.write_text(text.replace("\tnote\t", "\tfootnote\t", 1), encoding="utf-8")
        self.assertEqual(run()[0], 1)
        f.unlink()
        self.assertEqual(run()[0], 1)

    def test_the_real_list_is_as_expected(self):
        """data/study/origins.tsv itself: read without a problem, the counts and
        the digest verify/expectations.toml [study] holds, and every reviewed
        paper's file accounted for by it (the build says the same)."""
        report = Report()
        origins = study.load_origins(report)
        self.assertEqual(report.problems, [])
        with open(study.EXPECT, "rb") as fh:
            want = tomllib.load(fh)["study"]
        self.assertEqual((sum(len(o.notes) for o in origins.values()), sum(len(o.sources) for o in origins.values()),
                          study.origins_sha256()),
                         (want["study_footnotes"], want["human_sources"], want["origins_sha256"]))
        for n, cur in sorted(study.load_curated(report).items()):
            study._account(cur, origins.get(n, study.Originals([], [])), f"data/study/{n:03d}.toml", report)
        self.assertEqual(report.problems, [])

    def test_with_no_list_the_papers_are_held_to_nothing_and_the_build_has_failed(self):
        """attach() is given None where the list could not be read: that is a
        hard failure of its own, said once, not one more for every note."""
        self.toml(dropped=[])
        report = Report()
        missing = study.load_origins(report, pathlib.Path(self.tmp.name) / "none.tsv")
        self.assertIsNone(missing)
        study.attach(press(), study.load_curated(report, self.data), missing, self.block, report)
        self.assertEqual(codes(report), ["study-origins-absent"])

    def test_a_paper_the_edition_has_nothing_in(self):
        """Papers 7 to 9 are so: every note there is the review's own, and
        one claiming an origin is refused."""
        self.toml(notes=[("0:0.1", "mortals of Urantia", "none", "The review's own.", None)],
                  sources=[], dropped=[], chart="none", dated=None)
        self.block = {"path": self.data, "charts": {}, "library": []}
        report = Report()
        cur = study.load_curated(report, self.data)
        study.attach(press(), cur, {}, self.block, report)
        self.assertEqual(report.problems, [])
        self.toml(notes=[("0:0.1", "mortals of Urantia", self.orig.notes[0].origin, "Claimed.", None)],
                  sources=[], dropped=[], chart="none", dated=None)
        report = Report()
        study.attach(press(), study.load_curated(report, self.data), {}, self.block, report)
        self.assertEqual(codes(report), ["study-origin-unknown"])

    def test_blocks_chart_is_never_older_than_the_review(self):
        self.toml(chart=CHART.replace("2019/12", "2016/11"))
        self.assertIn("block-chart-revised", codes(self.attach()[2]))
        self.toml(chart="none", dated=None, notes=[("0:0.1", "mortals of Urantia", self.orig.notes[0].origin,
                                                    r"See \cite{Hart}.", None)])
        self.assertEqual(codes(self.attach()[2]), ["block-chart-new"])
        self.block = {"path": self.data, "charts": {}, "library": []}
        self.assertEqual(codes(self.attach()[2]), [])

    def test_a_chart_is_named_with_blocks_date(self):
        """The card's credit gives the chart's date as Block gives it, which
        the copy names: never after the month the address says it was
        uploaded, never missing beside a chart, never beside none."""
        none = dict(chart="none", notes=[("0:0.1", "mortals of Urantia", self.orig.notes[0].origin,
                                          r"See \cite{Hart}.", None)])
        for kw, want in [({"dated": "2019-12-31"}, []),
                         ({"dated": "2020-01-01"}, ["study-chart-date"]),
                         ({"dated": None}, ["study-chart-date"]),
                         ({"dated": '"December 4, 2019"'}, ["study-chart-date"]),
                         ({**none, "dated": "2019-12-04"}, ["study-chart-date"]),
                         ({**none, "dated": None}, [])]:
            with self.subTest(**kw):
                self.block = {"path": self.data, "library": [],
                              "charts": {} if kw.get("chart") == "none" else {0: {"url": CHART}}}
                self.toml(**kw)
                self.assertEqual(codes(self.attach()[2]), want)

    def test_each_reviewed_chart_date_is_blocks_own(self):
        """Held to the chart itself, which the build never opens."""
        b = config.block()
        for f in sorted(study.DATA.glob("[0-9][0-9][0-9].toml")):
            doc = tomllib.loads(f.read_text(encoding="utf-8"))
            pdf = b["path"] / f"{doc['paper']:03d}.pdf"
            if doc["chart"] == "none" or not pdf.exists():
                continue
            with self.subTest(f.name):
                self.assertEqual(doc["chart_date"], block.dated(pdf))

    def test_strict_keys(self):
        self.toml()
        f = self.data / "000.toml"
        f.write_text(f.read_text() + "\n[[note]]\nat = 'x'\n", encoding="utf-8")
        self.assertEqual(codes(self.attach()[2]), ["study-missing-key"])
        f.write_text("paper = 0\nchart = 'none'\nnotes = []\n", encoding="utf-8")
        self.assertEqual(codes(self.attach()[2]), ["study-unknown-key"])

    # -- where a marker stands ---------------------------------------------
    def test_after_is_once_and_whole_words(self):
        o = self.orig.notes[0].origin
        for after in ("of", "mortals of Uran", "ortals of Urantia", "not in the text", "Urantia "):
            with self.subTest(after=after):
                self.toml(notes=[("0:0.1", after, o, r"x \cite{Hart}.", None)])
                self.assertEqual(codes(self.attach()[2]), ["study-after"])
        self.toml(notes=[("0:0.1", "name of your world—", o, r"x \cite{Hart}.", None)])
        papers, _, report = self.attach()
        self.assertEqual(report.problems, [])
        self.assertEqual(papers[0].paragraphs[0].ex.notes[0].offset,
                         PRESS["0:0.1"].index("there exists"))

    def test_notes_in_the_order_of_the_text(self):
        o = self.orig.notes
        self.toml(notes=[("0:0.1", "great confusion", o[0].origin, "b.", None),
                         ("0:0.1", "Urantia", o[1].origin, "a.", None)], dropped=[],
                  sources=[])
        self.assertIn("study-order", codes(self.attach()[2]))

    def test_a_paragraph_reference_is_never_bare(self):
        # 187:4.1 as text is no link: Paper 11's review wrote 49 so (2026-11-05).
        o = self.orig.notes[0].origin
        self.toml(notes=[("0:0.1", "Urantia", o, r"see 0:0.2 and \cite{Hart}.", None)])
        self.assertEqual(codes(self.attach()[2]), ["study-bare-ref"])
        self.toml(notes=[("0:0.1", "Urantia", o,
                          r"see \bibref[0:0.2]{p000 0:2}, Luke~23:43 and \cite{Hart}, p.~8.", None)])
        self.assertEqual(self.attach()[2].problems, [])

    # -- how a note is set ------------------------------------------------
    def expand(self, tex, sources=None):
        report = Report()
        paras = {"1:2.9": None, "1:7.1": None, "1:7.3": None}
        out = study.expand(tex, paras, sources if sources is not None else {"Hart": {}}, "t", report)
        return out, codes(report)

    def test_tex_is_set_as_tex_sets_it(self):
        (text, html, cites), bad = self.expand(
            r"Nave's ``word'' and `this'---Psalms~104:2, oor\'anteeya, 12.6\,ly\ldots{} \textsc{Lord}")
        self.assertEqual(bad, [])
        self.assertEqual(text, "Nave’s “word” and ‘this’—Psalms\u00a0104:2, oorántee"
                               "ya, 12.6\u202fly… Lord")

    def test_a_suffix_keeps_its_hyphen(self):
        # Tigran saw "suffix -" end a line, and "tia" begin the next.
        (text, html, _), bad = self.expand(
            r"the Latin suffix \textit{-tia}, the ending -el/-al, but self\hyp{}realization")
        self.assertEqual(bad, [])
        self.assertIn('<em><span class="nobreak">-tia</span></em>', html)
        self.assertIn('<span class="nobreak">-el</span>/<span class="nobreak">-al</span>', html)
        self.assertIn("self-realization", html)
        self.assertEqual(text, "the Latin suffix -tia, the ending -el/-al, but self-realization")

    def test_a_long_tie_is_reported(self):
        report = Report()
        study.expand(r"Sir~Arthur~S.\,Eddington and Psalms~104:1--2", {}, {}, "t", report)
        self.assertEqual([(p.severity, p.code) for p in report.problems], [("warn", "study-long-tie")])
        report = Report()
        study.expand(r"Sir~Arthur S. Eddington, p.~8, 1~Corinthians~13:12, Dr~Sadler", {}, {}, "t", report)
        self.assertEqual(report.problems, [])

    def test_links_and_citations(self):
        (text, html, cites), bad = self.expand(
            r"\cite{Hart}, see \bibref[1:2.9]{p001 2:9} and \bibref[1:7.1--3]{p001 7:1}; \cite{Hart}.")
        self.assertEqual(bad, [])
        self.assertEqual(text, "[1], see 1:2.9 and 1:7.1–3; [1].")
        self.assertIn('<a href="/1:2.9">1:2.9</a>', html)
        self.assertIn('<a href="/1:7.1-3">1:7.1–3</a>', html)
        self.assertEqual(cites, ["Hart"])
        for tex, code in [(r"\cite{Nobody}", "study-cite-unknown"),
                          (r"\bibref[1:2.8]{p001 2:9}", "study-bibref"),
                          (r"\bibref[1:3.1]{p001 3:1}", "study-bibref"),
                          (r"100% sure", "comment-in-note"),
                          (r"\unknown{x}", "unknown-macro"),
                          (r"$a", "study-math-unpaired"),
                          (r"$\frac{a}{b}$", "study-math")]:
            with self.subTest(tex=tex):
                self.assertIn(code, self.expand(tex)[1])

    def test_math_inside_a_macro_and_languages(self):
        (text, html, _), bad = self.expand(
            r"\bibemph{so $2^3 - 1 = 7$} and \textheb{שְׁמַע} and \textgreek{οὐρανός}")
        self.assertEqual(bad, [])
        self.assertIn('<em>so <math xmlns="http://www.w3.org/1998/Math/MathML"><msup><mn>2</mn>', html)
        self.assertIn('<span class="lang" lang="he" dir="rtl">שְׁמַע</span>', html)
        self.assertIn('<span class="lang" lang="grc">οὐρανός</span>', html)
        self.assertEqual(text, "so 23−1=7 and שְׁמַע and οὐρανός")

    def test_what_is_typed_against_a_formula_stays_with_it(self):
        # 14:1.9 (2026-11-11): "$N_7=245+\delta$, $\epsilon>0$" broke before the
        # comma, a formula being a box the browser may break a line beside.
        M = '<math xmlns="http://www.w3.org/1998/Math/MathML">'
        (text, html, _), bad = self.expand(r"with $a$, $b$ and ($c$); the $k$\ts{th} one, $d$ alone")
        self.assertEqual(bad, [])
        self.assertIn(f'<span class="nobreak">{M}<mi>a</mi></math>,</span> ', html)
        self.assertIn(f'<span class="nobreak">({M}<mi>c</mi></math>);</span>', html)
        self.assertIn(f'<span class="nobreak">{M}<mi>k</mi></math><sup>th</sup></span>', html)
        self.assertIn(f' {M}<mi>d</mi></math> alone', html)
        self.assertEqual(text, "with a, b and (c); the kth one, d alone")
        # Not through a hyphen, where a line may break; nor across a span's edge.
        (_, html, _), bad = self.expand(r"an $n$-dimensional space, \bibemph{so ($x$}), and $y$.")
        self.assertEqual(bad, [])
        self.assertIn(f' {M}<mi>n</mi></math>-dimensional', html)
        self.assertIn(f'<em>so ({M}<mi>x</mi></math></em>),', html)
        self.assertIn(f'<span class="nobreak">{M}<mi>y</mi></math>.</span>', html)

    def test_a_figure_is_drawn_inline_with_its_labels_as_math(self):
        # Tigran, 2026-11-05: the gyroscope at 9:3.3, data/study/figures/.
        with mock.patch.object(study, "FIGURES", pathlib.Path(self.data) / "figures"):
            (pathlib.Path(self.data) / "figures").mkdir()
            (pathlib.Path(self.data) / "figures" / "wheel.svg").write_text(
                '<svg class="sfig" viewBox="0 0 10 10"><path d="M0 0H9"/>'
                '<foreignObject x="1" y="1" width="8" height="8"><div class="lab">$\\omega$</div>'
                '</foreignObject></svg>\n', encoding="utf-8")
            (text, html, _), bad = self.expand(r"turns at $\Omega$. \figure{wheel} Its weight")
            self.assertEqual(bad, [])
            self.assertIn('<span class="nobreak"><math xmlns="http://www.w3.org/1998/Math/MathML">'
                          '<mi mathvariant="normal">Ω</mi></math>.</span> <svg class="sfig"', html)
            self.assertIn('<div class="lab"><math xmlns="http://www.w3.org/1998/Math/MathML">'
                          '<mi>ω</mi></math></div></foreignObject></svg> Its weight', html)
            self.assertEqual(text, "turns at Ω. ω Its weight")
            _, bad = self.expand(r"\figure{nowhere}")
            self.assertEqual(bad, ["study-figure"])
            (pathlib.Path(self.data) / "figures" / "bad.svg").write_text(
                '<svg><foreignObject>$\\frac{a}{b}$</foreignObject></svg>', encoding="utf-8")
            _, bad = self.expand(r"\figure{bad}")
            self.assertEqual(bad, ["study-math"])


if __name__ == "__main__":
    unittest.main()
