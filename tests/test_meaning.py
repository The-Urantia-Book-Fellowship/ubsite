"""Search by meaning (Tigran, 2026-11-23 and 24; ARCHITECTURE.md, Search by meaning).

The units build/embed.py composes, the same twice and of the sizes the book
gives; the words route's query, which cannot fail to parse; the fusion's
arithmetic; one search, with the model's place taken by a stand-in that
answers a question with a known paragraph's own vector, so that the paragraph
must come first and its neighbours be joined to it; the page and the route,
their refusals, and that a question is written nowhere; and the pins of the
3090's environment, which are the site's.

Nothing here loads the model (1.5 GB): tools/embed/build.py embeds units
again on the CPU before it writes var/embed.db, and a worker embeds the probe
as it starts.  The tests of the vectors skip where var/embed.db is not built.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import pathlib
import re
import sqlite3
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("UB_VISITS", "off")

from build import config, embed                   # noqa: E402
from ubsite import meaning                        # noqa: E402

UB = ROOT / "var" / "ub.db"
BIBLE = ROOT / "var" / "bible.db"
EMBED = ROOT / "var" / "embed.db"
BUILT = UB.exists() and BIBLE.exists()


def ro(path: pathlib.Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


class Quiet(unittest.TestCase):
    """onnxruntime's Linux wheel reports to Microsoft unless
    ORT_DISABLE_TELEMETRY is in the environment as it loads (CLAUDE.md trap
    79): found in a host's journal on 2026-11-24, after the first deploy."""

    def test_the_runtime_is_imported_in_one_place_told_first_to_report_nothing(self):
        found = []
        for d in ("ubsite", "build", "tools", "offline", "tests"):
            for f in sorted((ROOT / d).rglob("*.py")):
                for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                    if re.match(r"\s*(import|from)\s+onnxruntime\b", line):
                        found.append(f"{f.relative_to(ROOT)}:{n}")
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("ubsite/meaning.py:"), found)
        import inspect
        src = inspect.getsource(meaning.runtime)
        self.assertIn("import onnxruntime", src, "the one import is runtime()'s")
        self.assertLess(src.index('os.environ["ORT_DISABLE_TELEMETRY"] = "1"'), src.index("    import onnxruntime"))

    def test_it_is_told_even_where_the_environment_said_otherwise(self):
        was = os.environ.pop("ORT_DISABLE_TELEMETRY", None)
        try:
            ort = meaning.runtime()
            self.assertEqual(os.environ.get("ORT_DISABLE_TELEMETRY"), "1")
            self.assertTrue(hasattr(ort, "InferenceSession"))
        finally:
            if was is not None:
                os.environ["ORT_DISABLE_TELEMETRY"] = was

    def test_the_unit_and_the_makefile_say_it_too(self):
        self.assertIn("\nEnvironment=ORT_DISABLE_TELEMETRY=1\n", (ROOT / "deploy/ubsite.service").read_text())
        self.assertRegex((ROOT / "Makefile").read_text(), r"(?m)^export ORT_DISABLE_TELEMETRY := 1$")


class Pins(unittest.TestCase):
    def test_the_gpu_environment_is_pinned_as_the_site_is(self):
        """tools/embed/requirements.in is written by hand: the runtime's GPU
        build at the version of the site's CPU build, the rest the same."""
        site = dict(re.findall(r"^([a-z0-9-]+)==(\S+)", (ROOT / "requirements.txt").read_text(), re.M))
        gpu = dict(re.findall(r"^([a-z0-9-]+)(?:\[[^\]]*\])?==(\S+)", (ROOT / "tools/embed/requirements.in").read_text(), re.M))
        self.assertEqual(gpu, {"onnxruntime-gpu": site["onnxruntime"], "tokenizers": site["tokenizers"],
                               "numpy": site["numpy"]})

    def test_the_model_is_named_by_revision_and_digest(self):
        cfg = config.embed()
        self.assertRegex(cfg["rev"], r"^[0-9a-f]{40}$")
        self.assertIn(cfg["rev"], cfg["base"])
        self.assertEqual(set(cfg["sha256"]), {meaning.GRAPH, meaning.GRAPH + "_data", meaning.TOKENIZER})
        for sha in cfg["sha256"].values():
            self.assertRegex(sha, r"^[0-9a-f]{64}$")
        self.assertEqual(cfg["dim"], meaning.DIM)


@unittest.skipUnless(BUILT, "var/ub.db and var/bible.db not built")
class Units(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ub, cls.bible = ro(UB), ro(BIBLE)
        cls.us = embed.units(cls.ub, cls.bible)
        cls.by = {}
        for u in cls.us:
            cls.by.setdefault(u.kind, []).append(u)

    def test_composed_the_same_twice(self):
        again = embed.units(ro(UB), ro(BIBLE))
        self.assertEqual(embed.digest(again), embed.digest(self.us))

    def test_the_kinds_stand_together_in_their_order(self):
        kinds = [u.kind for u in self.us]
        self.assertEqual(list(dict.fromkeys(kinds)), list(embed.KINDS))
        self.assertEqual(sorted(kinds, key=embed.KINDS.index), kinds)

    def test_every_paragraph_once_under_its_titles(self):
        refs = [r for (r,) in self.ub.execute("SELECT ref FROM paragraph ORDER BY ord")]
        self.assertEqual([u.label for u in self.by["para"]], refs)
        u = next(u for u in self.by["para"] if u.label == "101:4.2")
        self.assertTrue(u.text.startswith("The Real Nature of Religion: The Limitations of Revelation\n"))
        intro = next(u for u in self.by["para"] if u.label == "101:0.1")
        self.assertTrue(intro.text.startswith("The Real Nature of Religion\n"), "an introduction has no section's title")

    def test_an_entry_is_its_path_written_out_and_only_one_that_cites(self):
        n = self.ub.execute("SELECT COUNT(DISTINCT entry_id) FROM citation").fetchone()[0]
        self.assertEqual(len(self.by["entry"]), n)
        short = [u for u in self.by["entry"] if "T.A." in u.label]
        self.assertTrue(short)
        for u in short:
            self.assertNotIn("T.A.", u.text, u.label)
            self.assertIn("Thought Adjuster", u.text)
            self.assertNotRegex(u.text, r"\(\d+:\d", "an entry's text has no citation")
        ids = dict(self.ub.execute("SELECT id, path_plain FROM index_entry"))
        for u in self.by["entry"]:
            self.assertEqual(ids[int(u.target)], u.label)

    def test_a_note_leads_to_its_paragraph(self):
        refs = {r for (r,) in self.ub.execute("SELECT ref FROM paragraph")}
        self.assertEqual(len(self.by["note"]), self.ub.execute(
            "SELECT COUNT(*) FROM footnote WHERE kind = 'study'").fetchone()[0])
        for u in self.by["note"]:
            self.assertIn(u.target, refs)

    def test_every_verse_of_the_kjv_is_in_a_passage(self):
        have = set()
        for u in self.by["kjv"]:
            book, where = u.label.split(" ")
            chapter, verses = where.split(":")
            a, _, z = verses.partition("-")
            self.assertLessEqual(int(z or a) - int(a) + 1, embed.KJV_WHOLE)
            have.update((book, int(chapter), v) for v in range(int(a), int(z or a) + 1))
        want = {tuple(r) for r in self.bible.execute(
            "SELECT b.abbr, v.chapter, v.verse FROM bible_verse v JOIN bible_book b ON b.id = v.book"
            " WHERE v.version = 'kjv' AND v.kind = 'verse'")}
        self.assertEqual(have, want)
        psalm = next(u for u in self.by["kjv"] if u.label == "Psa 3:1-8")
        self.assertIn("A Psalm of David, when he fled from Absalom his son.", psalm.text)

    def test_no_name_twice(self):
        for k in ("para", "note", "kjv"):
            labels = [u.label for u in self.by[k]]
            self.assertEqual(len(labels), len(set(labels)), k)


class Words(unittest.TestCase):
    def test_every_word_quoted_and_a_longer_one_by_its_beginning(self):
        self.assertEqual(meaning.match("Why does God allow suffering?"),
                         '"why" OR "does" OR "god" OR "allow" OR "suffering" OR "sufferi"*')
        self.assertEqual(meaning.match("prayer", stems=False), '"prayer"')

    def test_what_fts5_would_read_as_its_own_syntax_is_words(self):
        m = meaning.match('self-conscious AND "NEAR" col:x -y *')
        self.assertEqual(m, '"self" OR "conscious" OR "conscio"* OR "and" OR "near" OR "col"')
        con = sqlite3.connect(":memory:")
        con.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        con.execute("SELECT * FROM t WHERE t MATCH ?", (m,)).fetchall()

    def test_yo_as_ye_and_nothing_of_nothing(self):
        self.assertEqual(meaning.match("Ёж", stems=False), '"еж"')
        self.assertIsNone(meaning.match("?! …"))
        self.assertIsNone(meaning.match("a"))

    def test_the_language_of_a_question(self):
        self.assertEqual(meaning.language("Кто такой Thought Adjuster?"), "ru")
        self.assertEqual(meaning.language("Who is God?"), "en")
        self.assertEqual(meaning.language("神は誰ですか"), "")

    def test_a_question_as_it_is_asked(self):
        self.assertEqual(meaning.question("  Who\n is   God? "), "Who is God?")
        for bad in ("", "   ", "x" * (meaning.QUESTION + 1), None, 5, ["q"]):
            with self.assertRaises(meaning.Refused) as c:
                meaning.question(bad)
            self.assertEqual(c.exception.status, 400)
        meaning.question("x" * meaning.QUESTION)


class Marks(unittest.TestCase):
    """The question's words that an answer marks (meaning.marks; GitHub issue
    2, item 2): their forms in the answer's texts, never a little word."""

    def test_the_forms_of_the_questions_words(self):
        text = "God allowed the sufferings of his Son; why does it matter? Godly men suffer, and the gods allow it."
        self.assertEqual(meaning.marks("Why does God allow suffering?", [text]),
                         ["allow", "allowed", "god", "godly", "gods", "suffer", "sufferings"])
        self.assertEqual(meaning.marks("Чем молитва отличается от поклонения?",
                                       ["Молитвы и молитву; поклонение. Чем отличаются они от молитв?"]),
                         ["молитв", "молитву", "молитвы", "отличаются", "поклонение"])

    def test_a_little_word_is_never_marked(self):
        """Not in the question, and not in a text where it has the stem of a
        question's word: "beings" is "be" to the stemmer."""
        got = meaning.marks("What happens to human beings after death?",
                            ["Being human, he was to be dead; beings die. What happened after it?"])
        self.assertEqual(got, ["being", "beings", "happened", "human"])
        self.assertEqual(meaning.marks("What is it, and who are they?", ["what is it and who are they"]), [])
        for w in ("god", "jesus", "father", "death", "бог", "смерть", "молитва"):
            self.assertNotIn(w, meaning.LITTLE)
        for w in meaning.LITTLE_EN + meaning.LITTLE_RU:
            self.assertEqual(meaning.norm(w), w, "the lists as they are compared")

    def test_each_word_by_its_own_language(self):
        self.assertEqual(meaning.marks("Бог", ["Bog, бога, Богу."]), ["бога", "богу"])
        self.assertEqual(meaning.marks("God", ["Бога, gods."]), ["gods"])
        self.assertEqual(meaning.marks("1955", ["In 1955, and 19550."]), ["1955"])

    def test_stress_yo_and_soft_hyphens_read_through(self):
        """The Foundation's stress marks (CLAUDE.md trap 38), ё read as е, and
        html_hy's soft hyphens, as the page reads its own text."""
        self.assertEqual(meaning.marks("большая ёлка", ["бо\u0301льшую елку и Ёлки"]), ["большую", "елки", "елку"])
        self.assertEqual(meaning.marks("Thought Adjuster", ["The Ad\u00adjusters of thought"]), ["adjusters", "thought"])
        self.assertEqual(meaning.norm("Ад\u00adъю\u0301стер Ёж"), "адъюстер еж")

    def test_only_words_the_texts_hold(self):
        self.assertEqual(meaning.marks("zebra-crossing-question-4471", ["Nothing of it here."]), [])
        self.assertEqual(meaning.marks("", ["God"]), [])

    def test_the_page_finds_a_word_as_the_server_does(self):
        """meaning.js WORD and norm() are this module's, written again."""
        js = (ROOT / "ubsite/static/meaning.js").read_text()
        self.assertIn(r"WORD = /(?:[\p{L}\p{N}]|[\u0300-\u036f\u00ad\u2060\u200b])+/gu", js)
        self.assertIn(r"QUIET = /[\u0300-\u036f\u00ad\u2060\u200b]/g", js)
        self.assertIn("return w.replace(QUIET, '').toLowerCase().replace(/ё/g, 'е');", js)
        self.assertEqual(meaning.WORD.pattern, r"(?:[^\W_]|[\u0300-\u036f\u00ad\u2060\u200b])+")
        self.assertEqual(meaning.QUIET.pattern, r"[\u0300-\u036f\u00ad\u2060\u200b]")


class Fusion(unittest.TestCase):
    def test_reciprocal_rank(self):
        got = dict(meaning.fuse({"para": [1, 2], "words": [2, 3]}, {"para": 1.0, "words": 1.0}, k=60))
        self.assertAlmostEqual(got[1], 1 / 61)
        self.assertAlmostEqual(got[2], 1 / 62 + 1 / 61)
        self.assertAlmostEqual(got[3], 1 / 62)
        self.assertEqual([p for p, _ in meaning.fuse({"para": [1, 2], "words": [2, 3]}, {"para": 1, "words": 1})][0], 2)

    def test_a_route_without_a_weight_is_left_out(self):
        self.assertEqual(meaning.fuse({"note": [9]}, {"para": 1.0}), [])
        self.assertNotIn("note", meaning.WEIGHTS, "the study notes' paragraphs are not fused")
        self.assertEqual(set(meaning.WEIGHTS), {"para", "index", "words"})


class Stand:
    """In the engine's place: a question's vector is a known paragraph's own."""

    def __init__(self, units: meaning.Units, ref: str):
        self.units, self.ref = units, ref

    def fresh(self) -> meaning.Units:
        return self.units

    def vector(self, q: str):
        a, z = self.units.at["para"]
        return self.units.m[a + self.units.label[a:z].index(self.ref)]


@unittest.skipUnless(BUILT and EMBED.exists(), "var/embed.db not built (make embed)")
class Search(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.units = meaning.Units()
        cls.was = meaning._engine

    def tearDown(self):
        meaning._engine = self.was

    def ask(self, ref: str, q: str = "zzzz") -> dict:
        meaning._engine = Stand(self.units, ref)
        return meaning.search(q, ro(UB))

    def refs(self, run: list[int]) -> list[str]:
        return [self.units.para[p][0] for p in run]

    def test_the_paragraph_whose_vector_it_is_is_in_the_answer(self):
        """Nearest of all by meaning, and so among the first passages; not
        first of all for certain: a paragraph two routes agree on is worth
        more than one a single route puts first, which is what the fusion is."""
        for ref in ("112:3.7", "5:3.3", "0:1.1", "196:3.35"):
            r = self.ask(ref)
            first = [x for run in r["runs"][:10] for x in self.refs(run)]
            self.assertIn(ref, first, ref)
            pid = next(p for run in r["runs"] for p in run if self.units.para[p][0] == ref)
            self.assertIn("meaning", r["why"][pid])
            self.assertEqual(self.refs([meaning.fuse({"para": [pid]})[0][0]]), [ref])

    def test_neighbours_are_one_passage_in_the_books_order(self):
        r = self.ask("112:3.7")
        for run in r["runs"]:
            secs = {self.units.para[p][1] for p in run}
            ns = [self.units.para[p][2] for p in run]
            self.assertEqual(len(secs), 1)
            self.assertEqual(ns, list(range(ns[0], ns[0] + len(ns))))
        flat = [p for run in r["runs"] for p in run]
        self.assertEqual(len(flat), len(set(flat)))
        self.assertEqual(len(r["runs"]), meaning.PASSAGES, "an answer is twenty passages, and says so")
        self.assertGreaterEqual(len(flat), meaning.PASSAGES)

    def test_words_find_what_meaning_does_not(self):
        r = self.ask("0:1.1", "Andon and Fonta lived to the age of forty-two")
        found = {self.units.para[p][0]: r["why"][p] for run in r["runs"] for p in run}
        self.assertTrue(any("words" in w for w in found.values()))
        self.assertEqual(r["lang"], "en")

    def test_through_the_index_names_the_entries_that_cite_it(self):
        r = self.ask("112:3.7")
        ub = ro(UB)
        self.assertTrue(r["via"])
        for pid, eids in r["via"].items():
            self.assertIn("index", r["why"][pid])
            for e in eids:
                self.assertTrue(ub.execute("SELECT 1 FROM citation_target WHERE entry_id = ? AND paragraph_id = ?",
                                           (e, pid)).fetchone())
        self.assertLessEqual(len(r["entries"]), meaning.SHOWN["entries"])
        self.assertEqual(len(r["entries"]), len(set(r["entries"])))

    def test_the_kjvs_passages_do_not_overlap(self):
        r = self.ask("112:3.7")
        self.assertEqual(len(r["kjv"]), meaning.SHOWN["kjv"])
        for i, a in enumerate(r["kjv"]):
            for b in r["kjv"][:i]:
                self.assertFalse(a[:2] == b[:2] and a[2] <= b[3] and b[2] <= a[3], (a, b))

    def test_a_database_of_another_build_is_refused_aloud(self):
        """An entry's id that is another entry's in the book's database."""
        units = meaning.Units()
        a, _ = units.at["entry"]
        row = units.nearest(units.m @ Stand(units, "112:3.7").vector(""), "entry", 1)[0]
        units.label[row] = "not this entry"
        meaning._engine = Stand(units, "112:3.7")
        with self.assertRaises(meaning.Mismatch):
            meaning.search("zzzz", ro(UB))
        self.assertGreaterEqual(row, a)


@unittest.skipUnless(BUILT, "var/ub.db not built")
class Page(unittest.TestCase):
    def test_the_page_is_one_for_every_question(self):
        from test_appendix_pages import get
        st, _, body = get("/meaning", raw=True)
        self.assertEqual(st, 200)
        self.assertIn('<main class="prose meaning railed"', body)
        # The Contents first, the whole book with nothing marked and every
        # part shut, which the running head's reference marks (GitHub issue
        # 2, item 3, 2026-12-03); never main.reader, which would make the
        # page a page of the text to ub.js and listen.js.
        main = body[body.index('<main class="prose meaning railed"'):body.index("</main>")]
        rail = main[main.index('<nav class="rail"'):main.index("</nav>")]
        self.assertEqual(body.count('<nav class="rail"'), 1)
        self.assertNotRegex(rail, r'class="[^"]*\bhere\b')
        self.assertNotIn("<details open", rail)
        # No box of its own, nor a title to see (Tigran, 2026-12-02, GitHub
        # issue 2): the header's box asks, and the script holds a question to
        # the length the page names.
        self.assertIn('data-most="%d"' % meaning.QUESTION, main[:main.index(">")])
        main = main[main.index('<div class="railmain">'):]
        self.assertNotIn("<form", main)
        self.assertNotIn("<input", main)
        self.assertRegex(main, r'<h1 class="mnh1">')
        self.assertRegex(body, r'<script src="/static/meaning\.js\?v=[0-9a-f]+" defer>')
        self.assertIn("Поиск по смыслу", body)
        self.assertEqual(body.count('class="mnex"'), 6)
        self.assertEqual(get("/meaning?q=anything", raw=True)[2], body, "the page is not drawn from a question")

    def test_a_machine_without_the_model_says_so(self):
        from test_board import call
        was, off = meaning._engine, os.environ.get("UB_MEANING")
        meaning._engine, os.environ["UB_MEANING"] = None, "off"
        try:
            st, h, j = call("POST", "/meaning/find", json.dumps({"q": "Who is God?"}).encode())
            self.assertEqual((st, j), (503, {"error": "none"}))
            self.assertEqual(h["cache-control"], "no-store")
            self.assertIsNone(meaning.status())
        finally:
            meaning._engine = was
            os.environ.pop("UB_MEANING") if off is None else os.environ.__setitem__("UB_MEANING", off)

    def test_refusals(self):
        from test_board import call
        self.assertEqual(call("POST", "/meaning/find", b"not json")[::2], (400, {"error": "json"}))
        self.assertEqual(call("POST", "/meaning/find", b"[]")[::2], (400, {"error": "json"}))
        self.assertEqual(call("POST", "/meaning/find", b"{}")[::2], (400, {"error": "json"}))
        self.assertEqual(call("POST", "/meaning/find", json.dumps({"q": " "}).encode())[::2], (400, {"error": "empty"}))
        long = json.dumps({"q": "x" * (meaning.QUESTION + 1)}).encode()
        self.assertEqual(call("POST", "/meaning/find", long)[::2], (400, {"error": "long"}))
        self.assertEqual(call("POST", "/meaning/find", b"x" * 1025)[::2], (413, {"error": "long"}))
        self.assertEqual(call("GET", "/meaning/find")[0], 405)

    def test_a_question_of_300_cyrillic_letters_fits_nginxs_kilobyte(self):
        from ubsite import app as A
        self.assertLessEqual(len(json.dumps({"q": "я" * meaning.QUESTION}, ensure_ascii=False).encode()), A.MEANING_BODY)
        for conf in ("ubsite.nginx", "ubsite-sigmaai.nginx"):
            self.assertIn("client_max_body_size 1k;", (ROOT / "deploy" / conf).read_text())


@unittest.skipUnless(BUILT and EMBED.exists(), "var/embed.db not built (make embed)")
class Answer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.units = meaning.Units()
        cls.was = meaning._engine

    def tearDown(self):
        meaning._engine = self.was

    def answer(self, ref: str, q: str = "What happens after death?") -> tuple[int, dict, str]:
        from test_board import call
        meaning._engine = Stand(self.units, ref)
        return call("POST", "/meaning/find", json.dumps({"q": q}).encode())

    def test_the_answer_is_set_as_the_text_is(self):
        st, h, body = self.answer("112:3.7")
        self.assertEqual(st, 200)
        self.assertEqual((h["cache-control"], h["x-robots-tag"]), ("no-store", "noindex"))
        self.assertTrue(h["content-type"].startswith("text/html"))
        self.assertTrue(body.lstrip().startswith('<div class="mnanswer"'))
        self.assertNotIn("<html", body)
        # Each passage names its paper for the running head (_text.html
        # paperdata, ub.js headOf; GitHub issue 2, item 6).
        self.assertRegex(body, r'<section class="mnp" data-sec="112:3" data-pn="112" data-pt="Personality Survival"'
                               r' data-pa="Solitary Messenger" data-trv="[0-9a-f]{12}">')
        self.assertRegex(body, r'<p class="t[^"]*"\s+id="112:3\.7">')
        self.assertIn('<div class="tf" data-has="', body)
        # The index's list is its own switch's (.byindex), and not Index and
        # appendices' (.ix): tests/test_search_switches.py.
        self.assertIn('<section class="mnix byindex">', body)
        self.assertNotIn('class="mnix ix"', body)
        self.assertIn('<ul class="hits mnentries">', body, "the index's entries one to a line, as every list is")
        self.assertIn('<section class="mnbible bybible" data-bible="kjv">', body)
        self.assertNotIn("id=\"112:3\"", body, "a passage's section has no id: an id is the page's")
        ids = re.findall(r'<p class="t[^"]*"\s+id="([^"]+)"', body)
        self.assertEqual(len(ids), len(set(ids)))

    def test_a_passage_begins_with_its_reference_which_is_its_link(self):
        """As a hit of the ordinary search begins: the reference, a link to the
        place, and after it the paper and the section, which are no link
        (Tigran, GitHub issue 2, item 1, 2026-12-02: a "clear (blue,
        underlined) indicator of the link" at the head of each result)."""
        _, _, body = self.answer("112:3.7")
        heads = re.findall(r'<header class="mnh">(.*?)</header>', body, re.S)
        self.assertEqual(len(heads), len(re.findall(r'<section class="mnp"', body)))
        self.assertGreaterEqual(len(heads), 10)
        first = set()
        for h in heads:
            m = re.match(r'<span class="mnat"><a class="mnwhere" href="/(\d+:\d+\.\d+(?:-\d+)?)">([^<]+)</a>\s*'
                         r'<span class="mnsec">(.*?)</span></span>\s*<span class="mnwhy">', h, re.S)
            self.assertIsNotNone(m, h[:200])
            self.assertEqual(m[1], m[2], "the link's words are its address")
            self.assertEqual(h.count("<a "), 1, "one link in a passage's head")
            self.assertNotIn("<a ", m[3])
            first.add(m[1])
        # The paragraph asked for is among them, alone or in a run (112:3.5-7).

        def holds(ref):
            head, _, last = ref.partition("-")
            sec, _, n = head.rpartition(".")
            return sec == "112:3" and int(n) <= 7 <= int(last or n)
        self.assertTrue(any(holds(r) for r in first), sorted(first))
        # With Paragraph previews on it is a way to the place and no card for
        # the words under it (ub.js pvLink; tools/meaning_e2e.py tries it).
        js = (ROOT / "ubsite" / "static" / "ub.js").read_text(encoding="utf-8")
        left = re.search(r"if \(!a \|\| a\.closest\('([^']*)'\)\) return null;", js)
        self.assertIsNotNone(left)
        self.assertIn(".mnh", left[1].split(", "))
        # The paragraph that begins a passage is the one its reference names.
        for sec in re.findall(r'<section class="mnp".*?</section>', body, re.S):
            ref = re.search(r'class="mnwhere" href="/([^"]+)"', sec)[1]
            self.assertEqual(re.search(r'<p class="t[^"]*"\s+id="([^"]+)"', sec)[1], ref.split("-")[0])

    def test_a_passage_s_last_paragraph_keeps_its_margin(self):
        """The translations' fold, and on a phone the box of entries, are
        placed against the margin under a paragraph (ub.css .tf, .a); a
        passage's last paragraph had none until 2026-12-02, and they stood on
        the text's last line there (Tigran: "too close to the text in 103:5.7
        (and in most other entries), but it is normal in 112:3.4").  The
        passage's own margin is what is wanting; tools/meaning_e2e.py measures
        where each stands."""
        css = (ROOT / "ubsite" / "static" / "ub.css").read_text(encoding="utf-8")
        for rule in re.findall(r"^[^{}/\n][^{}]*\{[^}]*\}", css, re.M):
            if ".mnp" in rule and "p.t" in rule:
                with self.subTest(rule=rule):
                    self.assertNotIn("margin", rule.split("{", 1)[1])
        self.assertIn(".mnp { margin: 0 0 calc(1.5em - .85rem); }", css)

    def test_every_word_of_it_in_both_languages(self):
        _, _, body = self.answer("112:3.7")
        for en, ru in (("In the index", "В указателе"), ("In the text", "В тексте"), ("by meaning", "по смыслу"),
                       ("In the King James Version", "В Библии короля Якова")):
            self.assertIn(f"<x-en>{en}</x-en>", body)
            self.assertIn(f'<x-ru lang="ru">{ru}</x-ru>', body)

    def test_each_list_says_how_many_it_holds(self):
        """In the text (20), as the ordinary search's headings say it."""
        _, _, body = self.answer("112:3.7")
        for name, cls, item in (("In the index", "mnix", r"<li>"), ("In the King James Version", "mnbible", r"<li>")):
            part = body[body.index(f'<section class="{cls}'):]
            part = part[:part.index("</section>")]
            n = len(re.findall(item, part))
            self.assertIn(f"<h2><x-en>{name}</x-en>", part)
            self.assertRegex(part, r"<h2>.*? <span>\(%d\)</span></h2>" % n)
        self.assertEqual(body.count('<section class="mnp"'), meaning.PASSAGES)
        self.assertRegex(body, r"<x-en>In the text</x-en><x-ru[^>]*>В тексте</x-ru> <span>\(%d\)</span></h2>" % meaning.PASSAGES)

    def test_the_answer_names_the_words_to_mark(self):
        """On its root, the forms of the question's words that it and its
        paragraphs' translations hold (meaning.marks), for meaning.js to
        mark: in English, and for a Russian question in the translations."""
        import html as H
        for q, want, never in (("What happens after death?", "death", ("what", "after")),
                               ("Что происходит после смерти?", "смерти", ("что", "после"))):
            _, _, body = self.answer("112:3.7", q)
            m = re.match(r'\s*<div class="mnanswer" data-qw="([^"]*)"', body)
            self.assertIsNotNone(m, body[:200])
            qw = json.loads(H.unescape(m[1]))
            self.assertIn(want, qw, q)
            self.assertEqual(qw, sorted(set(qw)))
            for w in never:
                self.assertNotIn(w, qw)
        self.assertEqual(body.count("data-qw="), 1)

    def test_the_entries_beside_a_passage_are_those_that_brought_it(self):
        _, _, body = self.answer("112:3.7")
        self.assertIn('<ul class="chips">', body)
        self.assertIn("<x-en>through the index</x-en>", body)

    def test_a_question_is_written_nowhere(self):
        """Not by the route, and not where the search fails either: only the
        failure's kind is said."""
        from test_board import call
        marker = "zebra-crossing-question-4471"

        class Broken(Stand):
            def vector(self, q):
                raise sqlite3.OperationalError(f"near {q}")
        meaning._engine = Broken(self.units, "112:3.7")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            st, _, j = call("POST", "/meaning/find", json.dumps({"q": marker}).encode())
            ok = self.answer("112:3.7", marker)
        self.assertEqual((st, j), (503, {"error": "none"}))
        self.assertEqual(ok[0], 200)
        self.assertNotIn(marker, out.getvalue() + err.getvalue())
        self.assertIn("OperationalError", err.getvalue())
        self.assertNotIn(marker, ok[2], "nor is it sent back in the answer")

    def test_only_a_get_is_counted(self):
        from ubsite import visits
        src = pathlib.Path(visits.__file__).read_text()
        self.assertIn('scope["method"] != "GET"', src)


class Wiring(unittest.TestCase):
    def test_the_scripts_words_are_sent(self):
        from ubsite import app as A
        self.assertIn("meaning.js", A.L10N_SCRIPTS)
        js = (ROOT / "ubsite/static/meaning.js").read_text()
        self.assertNotIn("localStorage", js)
        self.assertNotIn("sessionStorage", js)
        self.assertIn("'/meaning/find'", js)
        self.assertIn("method: 'POST'", js)

    def test_the_headers_tick_is_no_field_of_the_form(self):
        """Ticked, Enter asks by meaning; with scripts off the tick is hidden
        and sends nothing, having no name, and Enter is the ordinary search."""
        from test_appendix_pages import get
        for url in ("/", "/1:0", "/search?q=prayer", "/meaning", "/help"):
            body = get(url, raw=True)[2]
            form = body[body.index('<form class="find"'):]
            form = form[:form.index("</form>")]
            self.assertRegex(form, r'<label class="bym"[^>]* hidden><input type="checkbox"><span>', url)
            self.assertEqual(re.findall(r'\bname="([^"]+)"', form), ["q"], url)
            self.assertIn('action="/search"', form)
        js = (ROOT / "ubsite/static/ub.js").read_text()
        self.assertIn("'ub_bym'", js)
        self.assertIn("'/meaning' + (q ? '#q=' + encodeURIComponent(q) : '')", js)

    def test_the_words_are_painted_over_the_page(self):
        """The Custom Highlight API, one highlight, its tint the ordinary
        search's, in a rule of its own (a browser that knows no ::highlight()
        drops the whole rule it is in); nothing of the page changed."""
        js = (ROOT / "ubsite/static/meaning.js").read_text()
        self.assertIn("CSS.highlights.set('ub-q', HL)", js)
        self.assertIn("data-qw", js)
        self.assertNotIn("createElement", js)
        css = (ROOT / "ubsite/static/ub.css").read_text()
        tint = "color-mix(in oklch, var(--link) 22%, transparent)"
        self.assertIn(".hits mark { background: " + tint, css)
        self.assertIn("\n::highlight(ub-q) { background-color: " + tint + "; }", css)

    def test_ub_js_draws_the_readers_texts_over_the_passages(self):
        js = (ROOT / "ubsite/static/ub.js").read_text()
        for name in ("function meanArt()", "function txtArt()", "function meanDraw()", "'ub:meaning'", "window.ubMeaning"):
            self.assertIn(name, js)

    def test_the_writers_are_held_to_var(self):
        from test_no_writes import ALLOWED
        self.assertEqual(ALLOWED["tools/embed/build.py"], "var/")
        self.assertEqual(ALLOWED["tools/embed/fetch.py"], "var/embed/")


if __name__ == "__main__":
    unittest.main()
