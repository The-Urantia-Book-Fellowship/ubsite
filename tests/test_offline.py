"""Work offline: the server's side, and how the copy cuts the site's pages.

The gate that holds every page of the copy to the server's is
`python -m offline check` (offline/check.py), which needs Node and takes half
a minute.  These are the quick facts beneath it: the routes the worker uses,
the scripts it loads named by their hashes, and pages cut and joined again.
Driven through the app as ASGI, with the visit counter off; skipped where
var/ub.db or var/offline/ has not been built.
"""

import gzip
import hashlib
import json
import os
import pathlib
import re
import sys
import unittest

os.environ["UB_VISITS"] = "off"
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DB = ROOT / "var" / "ub.db"
COPY = ROOT / "var" / "offline"


def call(path: str, query: str = "", headers: dict | None = None):
    from offline import site
    import asyncio
    headers = {"host": "ubsite.test", **(headers or {})}
    hs = [(k.encode(), v.encode()) for k, v in headers.items()]
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
             "scheme": "https", "path": path, "raw_path": path.encode(), "query_string": query.encode(),
             "root_path": "", "headers": hs, "client": ("198.51.100.7", 1), "server": ("ubsite.test", 443)}
    out = {"status": 0, "headers": {}, "body": b""}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(m):
        if m["type"] == "http.response.start":
            out["status"] = m["status"]
            out["headers"] = {k.decode().lower(): v.decode() for k, v in m["headers"]}
        else:
            out["body"] += m.get("body", b"")

    asyncio.run(site.app(scope, receive, send))
    return out["status"], out["headers"], out["body"]


class Worker(unittest.TestCase):
    def test_sw_names_its_scripts_by_their_hashes(self):
        status, h, body = call("/sw.js")
        self.assertEqual(status, 200)
        self.assertTrue(h["content-type"].startswith("text/javascript"))
        self.assertEqual(h["cache-control"], "no-cache")
        text = body.decode()
        v = json.loads(re.search(r"var V = (\{.*?\});", text).group(1))
        self.assertNotIn("var V = __VERSIONS__", text)
        core = (ROOT / "ubsite/static/offline-core.js").read_bytes()
        self.assertEqual(v["core"], f"/static/offline-core.js?v={hashlib.sha256(core).hexdigest()[:10]}")
        for k, name in (("js", "sqlite3.js"), ("wasm", "sqlite3.wasm")):
            data = (ROOT / "vendor/sqlite-wasm" / name).read_bytes()
            self.assertEqual(v[k], f"/offline/{name}?v={hashlib.sha256(data).hexdigest()[:10]}")

    # The worker's commands, by name: append-only.  A reader who has turned
    # Automatic updates off (2026-11-10) keeps a copy of a build before the
    # worker's, since the browser replaces the worker whatever the copy; the
    # copy's pages ask as their build's offline.js asked, and Update now is
    # `get`.  A command renamed or dropped would leave such a reader with a
    # button that does nothing, and no way back but the browser's site data.
    COMMANDS = ("state", "check", "get", "drop", "keep", "unkeep", "stop", "shown", "news", "auto")

    def test_the_worker_answers_every_command_it_ever_did(self):
        static = ROOT / "ubsite" / "static"
        src = (static / "sw.js").read_text(encoding="utf-8")
        handler = src[src.index("self.addEventListener('message'"):]
        for cmd in self.COMMANDS:
            with self.subTest(cmd=cmd):
                if cmd == "state":           # what a command it does not know falls to
                    self.assertRegex(handler, r":\s*state\(\);")
                else:
                    self.assertIn(f"cmd === '{cmd}'", handler)
        # And the pages send none it lacks.
        sent = set()
        for name in ("offline.js", "ub.js", "listen.js"):
            js = (static / name).read_text(encoding="utf-8")
            sent |= set(re.findall(r"\bask\('(\w+)'", js)) | set(re.findall(r"\bcmd: '(\w+)'", js))
        self.assertTrue(sent)
        self.assertLessEqual(sent, set(self.COMMANDS))

    def test_the_engine_is_sent_gzipped_when_asked(self):
        data = (ROOT / "vendor/sqlite-wasm/sqlite3.wasm").read_bytes()
        status, h, body = call("/offline/sqlite3.wasm", headers={"accept-encoding": "gzip, br"})
        self.assertEqual((status, h["content-encoding"], h["content-type"]), (200, "gzip", "application/wasm"))
        self.assertEqual(gzip.decompress(body), data)
        status, h, body = call("/offline/sqlite3.wasm")
        self.assertNotIn("content-encoding", h)
        self.assertEqual(body, data)
        self.assertEqual(call("/offline/sqlite3.mjs")[0], 404)

    def test_what_a_browser_asks_again_after_every_page_is_a_304(self):
        # With Work offline on, a browser asks for the worker and each script it
        # imports after every page it loads, to see whether they have changed.
        for path, enc in (("/sw.js", ""), ("/offline/sqlite3.js", "gzip"), ("/offline/sqlite3.js", "")):
            hs = {"accept-encoding": enc} if enc else {}
            status, h, _ = call(path, headers=hs)
            self.assertEqual((status, h["cache-control"]), (200, "no-cache"), path)
            status, h2, body = call(path, headers={**hs, "if-none-match": h["etag"]})
            self.assertEqual((status, body), (304, b""), (path, enc))
            self.assertEqual(h2["etag"], h["etag"])
        gz = call("/offline/sqlite3.js", headers={"accept-encoding": "gzip"})[1]["etag"]
        self.assertNotEqual(gz, call("/offline/sqlite3.js")[1]["etag"])

    def test_a_chunk_is_named_by_its_hash_and_nothing_else(self):
        for name in ("..%2Fmanifest.json", "0123456789abcdef.gz.bak", "0123456789ABCDEF.gz", "x.gz"):
            self.assertEqual(call(f"/offline/c/{name}")[0], 404, name)

    def test_the_app_manifest_names_icons_that_exist(self):
        status, h, body = call("/manifest.webmanifest")
        self.assertEqual(status, 200)
        m = json.loads(body)
        self.assertEqual((m["start_url"], m["display"]), ("/", "standalone"))
        for icon in m["icons"]:
            self.assertTrue((ROOT / "ubsite" / icon["src"].lstrip("/")).is_file(), icon["src"])

    def test_each_site_names_itself_and_its_icons(self):
        # The same build at two addresses, and an installed app of each that
        # says which it is (app.py SITES): the full name names the site, the
        # label under the icon does not, and ddns.net's book is burgundy, the
        # main site, sigmaai.au, having the blue (Tigran, 2026-10-24).
        def site(host):
            m = json.loads(call("/manifest.webmanifest", headers={"host": host})[2])
            pngs = [(ROOT / "ubsite" / i["src"].lstrip("/")).read_bytes() for i in m["icons"]
                    if i["type"] == "image/png"]
            return m, pngs, call("/apple-touch-icon.png", headers={"host": host})[2]
        here, ddns, sigma = site("localhost:8130"), site("ubsite.ddns.net"), site("ubsite.sigmaai.au")
        self.assertEqual(here[0]["name"], "The Urantia Book")
        self.assertEqual(ddns[0]["name"], "The Urantia Book · ubsite.ddns.net")
        self.assertEqual(sigma[0]["name"], "The Urantia Book · ubsite.sigmaai.au")
        self.assertEqual({here[0]["short_name"], ddns[0]["short_name"], sigma[0]["short_name"]}, {"Urantia Book"})
        self.assertEqual(here[1:], sigma[1:])
        self.assertEqual(len(ddns[1]), 2)
        self.assertTrue(set(ddns[1]).isdisjoint(sigma[1]))
        self.assertNotEqual(ddns[2], sigma[2])
        self.assertTrue(ddns[2].startswith(b"\x89PNG"))
        self.assertNotIn("favicon.svg", json.dumps(ddns[0]["icons"]))    # the blue book
        self.assertIn("favicon.svg", json.dumps(sigma[0]["icons"]))

    def test_a_page_chooses_its_tab_icon_by_its_address(self):
        # The same page at both addresses, and in the offline copy: base.html's
        # head script picks /static/favicon<variant>.svg and .ico from this table.
        from ubsite.app import SITES
        self.assertIn(json.dumps(SITES, sort_keys=True), call("/101:4")[2].decode())
        static = ROOT / "ubsite" / "static"
        for v in set(SITES.values()) - {""}:
            for x in ("svg", "ico"):
                self.assertNotEqual((static / f"favicon{v}.{x}").read_bytes(), (static / f"favicon.{x}").read_bytes())


@unittest.skipUnless(DB.exists(), "var/ub.db has not been built")
class Pages(unittest.TestCase):
    def test_a_page_names_its_assets_by_their_hashes(self):
        from test_appendix_pages import en
        from ubsite.app import STATIC
        body = en(call("/101:4")[2].decode())
        for name in ("ub.css", "ub.js", "listen.js", "offline.js", "help.js"):
            h = hashlib.sha256((STATIC / name).read_bytes()).hexdigest()[:10]
            self.assertIn(f"/static/{name}?v={h}", body)
        self.assertIn('<link rel="manifest" href="/manifest.webmanifest">', body)
        # No cloud at the header's corner since 2026-11-17 (Tigran: Settings'
        # Offline tab does all it did); from 2026-10-14 Work offline's sign,
        # a menu of its own (#offmenu) until 2026-10-30.  What it held of the
        # page's state is on the tab's panel: the site reached, what the copy
        # is, and offline.js's address, which ub.js loads on every page.
        self.assertNotIn('class="offline" type="button"', body)
        self.assertNotIn('<path class="cloud"', body)
        self.assertRegex(body, r'id="set-p-offline" aria-labelledby="set-t-offline" hidden'
                               r' data-net="on" data-have="none" data-src="/static/offline\.js\?v=')
        self.assertNotIn("offmenu", body)
        # The site's address under the name, drawn by CSS from the page's own
        # (base.html's head script, --host): never written by the server, since
        # the offline copy's shell is one for both hosts.
        self.assertIn('<a class="brand" href="/" aria-keyshortcuts="Home">', body)
        self.assertIn("r.style.setProperty('--host', JSON.stringify(location.host))", body)
        # After it a disc, online or offline (Tigran, GitHub issue 11,
        # 2026-12-05), from data-net, which the head script sets before first
        # paint: the site's own last word where it is under five minutes old
        # (localStorage ub_net), else the browser's.  The same markup for every
        # reader, named by ub.js; ub.css draws it, a ring when offline, in
        # each theme's colours.
        self.assertIn('<span class="host"><span class="netdot"></span></span></span></a>', body)
        self.assertIn("window.ubNetFresh = 5 * 60 * 1000;", body)
        self.assertIn("localStorage.getItem('ub_net')", body)
        self.assertIn(": navigator.onLine === false ? 'off' : 'on';", body)
        css = (ROOT / "ubsite" / "static" / "ub.css").read_text(encoding="utf-8")
        for block in (css[css.index(":root {"):], css[css.index('  :root:not([data-theme="light"]) {'):],
                      css[css.index(':root[data-theme="dark"] {'):]):
            block = block[:block.index("}")]
            self.assertRegex(block, r"--net-on: oklch\([^)]+\); --net-off: oklch\([^)]+\);")
        self.assertIn(':root[data-net="off"] .brand .host .netdot { background: none; border:', css)
        self.assertIn(":root:not([data-net]) .brand .host .netdot { display: none; }", css)
        # offline.js asks the site again where it was last heard more than
        # five minutes ago, as a page loads and as it comes into view.
        js = (ROOT / "ubsite" / "static" / "offline.js").read_text(encoding="utf-8")
        self.assertEqual(js.count("ask('check', { force: !online() || !heardLately() })"), 2)
        self.assertIn("if (window.ubNet) window.ubNet(on, true);", js)
        # The Offline tab holds no setting: the copy's tick and the
        # translations' are what the worker keeps, not a reader's choice to
        # store (2026-10-30; until then one switch, `autoupdate`).  Tab and
        # panel hidden until ub.js finds that Work offline can run here.
        from ubsite import settings
        self.assertRegex(body, r'<button type="button" role="tab" id="set-t-offline"[^>]*'
                               r' class="offline" hidden>Offline</button>')
        fs = re.search(r'<div class="panel offline" role="tabpanel"\s+id="set-p-offline"'
                       r' aria-labelledby="set-t-offline" hidden[^>]*>(.*?)<p class="install" hidden></p>', body, re.S)
        self.assertTrue(fs)
        self.assertEqual(re.findall(r'name="(\w+)"', fs.group(1)), [])
        self.assertNotIn("autoupdate", settings.defaults())
        # Automatic updates is back under Base since 2026-11-10, and is no
        # setting either: a box with no name, which ub.js and Restore the
        # defaults pass by, drawn ticked and greyed until offline.js has the
        # worker's word (sw.js meta.auto).  Its name and no hint (Tigran).
        self.assertIn('<label class="offauto"><input type="checkbox" class="auto" checked disabled> Automatic updates</label>',
                      fs.group(1))
        self.assertIn('<p class="net"><span class="conn">', fs.group(1))
        # The copy is every browser's since 2026-11-10: a name, with no tick.
        self.assertIn('<p class="sub">Base</p>', fs.group(1))
        self.assertNotIn('class="copy"', fs.group(1))
        # The recordings' block: a fold to each voice, its control a button
        # drawn by offline.js, never a checkbox or a setting (2026-11-04).
        self.assertIn('<details class="recvoice" data-key="mh"><summary>', fs.group(1))
        # Each voice the database carries, Merritt Horn's first.
        self.assertEqual(re.findall(r'<details class="recvoice" data-key="([^"]+)">', fs.group(1)), ["mh", "voyner"])
        self.assertIn('<button type="button" class="keep" data-st="none" disabled></button>', fs.group(1))
        self.assertIn('<p class="state" aria-live="polite"></p>', fs.group(1))
        # The three translations, and the Synodal, a list of its own under The
        # Bible, the KJV being in Base (2026-11-21).
        self.assertEqual(fs.group(1).count('<li><label><input type="checkbox" value="'), 4)
        self.assertIn('<ul class="offtrs offbible">', fs.group(1))
        self.assertEqual(re.findall(r'<ul class="offtrs offbible">(.*?)</ul>', fs.group(1), re.S)[0].count('value="'), 1)

    def test_a_recordings_list_of_files_by_paper(self):
        # What Settings' Offline tab draws its tree from and the worker keeps
        # papers by (app.py offline_audio_list, 2026-11-04): every file of the
        # voice, by paper, with its size and the head of its digest, and each
        # paper's and part's totals; the Foreword with Part I.
        import sqlite3
        status, h, body = call("/offline/audio/mh.json")
        self.assertEqual((status, h["cache-control"], h["vary"]), (200, "no-cache", "Accept-Encoding"))
        self.assertEqual(call("/offline/audio/mh.json", headers={"if-none-match": h["etag"]})[0], 304)
        self.assertEqual(call("/offline/audio/nobody.json")[0], 404)
        self.assertEqual(call("/offline/audio/MH.json")[0], 404)
        d = json.loads(body)
        self.assertEqual(set(d), {"key", "label", "kind", "credit", "credit_url", "bytes", "seconds", "parts", "papers", "cbytes"})
        self.assertEqual((d["key"], d["label"], d["kind"]), ("mh", "Merritt Horn", "human"))
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        files = {n: (b, sha) for n, b, sha in con.execute(
            "SELECT f.name, f.bytes, f.sha256 FROM audio_file f JOIN audio_source s ON s.id = f.source_id"
            " WHERE s.key = 'mh'")}
        # And each file's compact copy, its size and the head of its digest
        # after the file's (2026-11-22), each total's beside the file's.
        copies = {n: (b, sha) for n, b, sha in con.execute(
            "SELECT f.name, c.bytes, c.sha256 FROM audio_compact c JOIN audio_file f ON f.id = c.file_id"
            " JOIN audio_source s ON s.id = f.source_id WHERE s.key = 'mh'")}
        self.assertEqual(set(copies), set(files))
        self.assertEqual([p["n"] for p in d["papers"]], list(range(197)))
        self.assertEqual(sum(len(p["files"]) for p in d["papers"]), len(files))
        for p in d["papers"]:
            self.assertEqual(set(p), {"n", "title", "part", "bytes", "seconds", "files", "cbytes"})
            for name, b, h16, cb, ch16 in p["files"]:
                self.assertEqual((b, h16), (files[name][0], files[name][1][:16]))
                self.assertEqual((cb, ch16), (copies[name][0], copies[name][1][:16]))
                self.assertTrue(name.startswith(f"paper{p['n']:03d}/"), name)
            self.assertEqual(p["bytes"], sum(f[1] for f in p["files"]))
            self.assertEqual(p["cbytes"], sum(f[3] for f in p["files"]))
        self.assertEqual(d["bytes"], sum(b for b, _ in files.values()))
        self.assertEqual(d["cbytes"], sum(b for b, _ in copies.values()))
        self.assertLess(d["cbytes"], d["bytes"] / 7)
        self.assertEqual(d["papers"][0], {**d["papers"][0], "title": "Foreword", "part": 1})
        self.assertEqual([(x["n"], x["first"], x["last"], x["papers"], x["of"]) for x in d["parts"]],
                         [(1, 0, 31, 32, 32), (2, 32, 56, 25, 25), (3, 57, 119, 63, 63), (4, 120, 196, 77, 77)])
        for part in d["parts"]:
            mine = [p for p in d["papers"] if part["first"] <= p["n"] <= part["last"]]
            self.assertEqual((part["bytes"], part["cbytes"], part["seconds"]),
                             (sum(p["bytes"] for p in mine), sum(p["cbytes"] for p in mine),
                              sum(p["seconds"] for p in mine)))
        self.assertEqual(d["seconds"], sum(p["seconds"] for p in d["parts"]))
        # Gzipped where the browser takes it, as /l10n.js is: nginx compresses
        # only under /static/.  And the same bytes twice (CLAUDE.md trap 29).
        status, h, gz = call("/offline/audio/mh.json", headers={"accept-encoding": "gzip"})
        self.assertEqual((status, h.get("content-encoding")), (200, "gzip"))
        self.assertEqual(gzip.decompress(gz), body)
        self.assertEqual(call("/offline/audio/mh.json")[2], body)

    def test_a_translation_s_recording_is_listed_under_its_own_titles(self):
        # Григорий Войнер's reading of USGNY (2026-11-12): the same list, its
        # files flat, a file to a section, and its papers and parts under the
        # translation's titles, which is what Settings' tree shows.
        import sqlite3
        status, _h, body = call("/offline/audio/voyner.json")
        self.assertEqual(status, 200)
        d = json.loads(body)
        self.assertEqual(set(d), {"key", "label", "kind", "credit", "credit_url", "bytes", "seconds", "parts", "papers", "cbytes"})
        self.assertEqual((d["key"], d["label"], d["kind"], d["credit"]), ("voyner", "Grigory Voyner", "human", None))
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        # Each file as it is sent: 1,356 of them with an Info frame before
        # the first frame (build/mp3.py), so longer than the file on the disk
        # by that frame, and under the digest of what is sent, which is what
        # the worker holds a kept file to.
        files = {n: (b, sha) for n, b, sha in con.execute(
            "SELECT f.name, f.bytes + COALESCE(LENGTH(f.head), 0), COALESCE(f.sent_sha256, f.sha256)"
            " FROM audio_file f JOIN audio_source s ON s.id = f.source_id WHERE s.key = 'voyner'")}
        copies = {n: (b, sha) for n, b, sha in con.execute(
            "SELECT f.name, c.bytes, c.sha256 FROM audio_compact c JOIN audio_file f ON f.id = c.file_id"
            " JOIN audio_source s ON s.id = f.source_id WHERE s.key = 'voyner'")}
        self.assertEqual(set(copies), set(files))
        self.assertEqual(con.execute(
            "SELECT COUNT(*), MIN(LENGTH(f.head)), MAX(LENGTH(f.head)) FROM audio_file f JOIN audio_source s"
            " ON s.id = f.source_id WHERE s.key = 'voyner' AND f.head IS NOT NULL").fetchone(), (1356, 208, 626))
        self.assertEqual(con.execute("SELECT COUNT(*) FROM audio_file WHERE head IS NOT NULL AND source_id <>"
                                     " (SELECT id FROM audio_source WHERE key = 'voyner')").fetchone()[0], 0)
        sections = dict(con.execute("SELECT paper_n, COUNT(*) FROM section GROUP BY paper_n"))
        # A file to a section, but 19:0 and 50:0, which the recording lacks.
        self.assertEqual(len(files), 1624)
        self.assertEqual([p["n"] for p in d["papers"]], list(range(197)))
        for p in d["papers"]:
            self.assertEqual(len(p["files"]), sections[p["n"]] - (p["n"] in (19, 50)), p["n"])
            for name, b, h16, cb, ch16 in p["files"]:
                self.assertEqual((b, h16), (files[name][0], files[name][1][:16]))
                self.assertEqual((cb, ch16), (copies[name][0], copies[name][1][:16]))
                self.assertTrue(name.startswith(f"{p['n']:02d}-"), name)
        self.assertEqual(d["bytes"], sum(b for b, _ in files.values()))
        self.assertEqual(d["cbytes"], sum(b for b, _ in copies.values()))
        self.assertEqual((d["papers"][0]["title"], d["papers"][1]["title"]), ("Предисловие", "Отец Всего Сущего"))
        self.assertEqual([x["title"] for x in d["parts"]],
                         [t for (t,) in con.execute("SELECT title FROM tr_part WHERE translation = 'urantia-ru' ORDER BY n")])
        self.assertEqual([(x["n"], x["first"], x["last"], x["papers"], x["of"]) for x in d["parts"]],
                         [(1, 0, 31, 32, 32), (2, 32, 56, 25, 25), (3, 57, 119, 63, 63), (4, 120, 196, 77, 77)])
        # Merritt Horn's stays under the book's own.
        self.assertEqual(json.loads(call("/offline/audio/mh.json")[2])["parts"][0]["title"],
                         "The Central and Superuniverses")
        # Its files are served by their names in the list, and no others: a
        # second encode Merritt Horn's directory holds and its list leaves out
        # (mh-overrides.tsv), and the second copy of 75:7 that Григорий
        # Войнер's held until 2026-11-21.  (A name in the list is sent where
        # the recording is on the machine: the test after this one.)
        self.assertEqual(call("/audio/mh/paper040/P040_11.mp3")[0], 404)
        self.assertEqual(call("/audio/voyner/7-07.mp3")[0], 404)
        self.assertEqual(call("/audio/mh/01-01.mp3")[0], 404)
        # And each one's compact copy by its name, .webm for .mp3, and no
        # other: not a file's left out, nor one under another voice's key.
        self.assertEqual(call("/audio/mh/paper040/P040_11.webm")[0], 404)
        self.assertEqual(call("/audio/voyner/7-07.webm")[0], 404)
        self.assertEqual(call("/audio/mh/01-01.webm")[0], 404)
        self.assertEqual(call("/audio/voyner/01-01.webm.part")[0], 404)

    def test_a_recording_s_file_is_sent_by_its_name_in_the_list(self):
        from build import config
        if not config.audio()["voyner"]["present"]:
            self.skipTest("the recording is not on this machine")
        status, h, part = call("/audio/voyner/01-01.mp3", headers={"range": "bytes=0-99"})
        self.assertEqual((status, len(part), h["content-type"]), (206, 100, "audio/mpeg"))

    def test_every_kind_of_page_cuts_and_joins_again(self):
        from offline import pages, site
        shell = None
        for path in ("/", "/101:4", "/101", "/i/god", "/appendix/A", "/lists/1955", "/part/2", "/search"):
            text = site.get(path).text
            sh, rec = pages.cut(text)
            shell = shell or sh
            self.assertEqual(sh, shell, path)
            self.assertEqual(pages.compose(sh, rec, rec.pop("q")), text, path)

    def test_a_sections_rail_is_its_papers_but_for_its_mark(self):
        from offline import pages, site
        rails = set()
        for s in (0, 4, 7):
            sh, rec = pages.cut(site.get(f"/101:{s}").text)
            body, rail = pages.lift_rail(rec["b"], 101, s)
            self.assertEqual(body.count(pages.RAIL), 1)
            self.assertNotIn('<li class="here"><a href="/101:', rail)
            rails.add(rail)
        self.assertEqual(len(rails), 1)

    def test_a_paths_rail_is_every_paths_and_marks_nothing(self):
        # A reading path's Contents (GitHub issue 2, item 3): the whole book
        # with nothing marked, the same on every path, kept once in each chunk
        # of the paths and put back in the NUL (offline-core.js).
        from offline import pages, site
        rail = None
        for path in ("/i/humor/read", "/i/humor/read/theme", "/i/prayer/read"):
            text = site.get(path).text
            sh, rec = pages.cut(text)
            body, rail = pages.lift_rail_bare(rec["b"], path, rail)
            self.assertEqual(body.count(pages.RAIL), 1, path)
            self.assertEqual(pages.compose(sh, {**rec, "b": body.replace(pages.RAIL, rail, 1)}, rec.pop("q")), text, path)
        with self.assertRaises(pages.Shape):
            pages.lift_rail_bare(body.replace(pages.RAIL, rail.replace('<li class="lazy">', '<li class="lazy here">', 1)), "/x", rail)
        with self.assertRaises(pages.Shape):
            sh, rec = pages.cut(site.get("/101:4").text)
            pages.lift_rail_bare(rec["b"], "/101:4", None)

    def test_a_whole_paper_is_its_sections_pieces_in_their_holes(self):
        # The whole paper's page is kept as its own text with a hole for each
        # section's, filled from the section's own page (pages.holes,
        # offline-core.js whole()); joined, it is the server's page again.
        import sqlite3
        from offline import pages, site
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        secs = [s for (s,) in con.execute("SELECT n FROM section WHERE paper_n=101 ORDER BY n")]
        self.assertEqual(len(secs), 11)
        out, rail = {}, None
        for s in secs:
            sh, rec = pages.cut(site.get(f"/101:{s}").text)
            rec["b"], rail = pages.lift_rail(rec["b"], 101, s)
            out[str(s)] = rec
        whole = site.get("/101").text
        sh, wrec = pages.cut(whole)
        wrec.pop("q")
        wrec["b"] = pages.holes(pages.lift_rail_whole(wrec["b"], 101, rail), out, 101, secs)
        self.assertEqual([x[0] for x in wrec["b"] if not isinstance(x, str)], secs)
        for s in secs:
            self.assertEqual(len(out[str(s)]["sec"]), 2)
        joined = pages.join_whole(wrec["b"], out).replace(pages.RAIL, rail, 1)
        self.assertEqual(pages.compose(sh, {**wrec, "b": joined}), whole)
        # Its own text is a small part of the page: the sections' pieces are the rest.
        own = sum(len(x) for x in wrec["b"] if isinstance(x, str))
        self.assertLess(own, len(joined) / 4)

    def test_a_page_that_is_not_a_page_will_not_cut(self):
        from offline import pages
        with self.assertRaises(pages.Shape):
            pages.cut("<!doctype html><title>x</title>")


@unittest.skipUnless((COPY / "manifest.json").exists(), "var/offline/ has not been built")
class Copy(unittest.TestCase):
    def test_the_manifest_is_revalidated_by_its_etag(self):
        status, h, body = call("/offline/manifest.json")
        self.assertEqual((status, h["cache-control"]), (200, "no-cache"))
        m = json.loads(body)
        self.assertEqual(m["format"], 2)    # the title piece begins inside its tag (2026-10-25)
        self.assertEqual(call("/offline/manifest.json", headers={"if-none-match": h["etag"]})[0], 304)

    def test_its_build_is_the_hash_of_what_it_holds(self):
        m = json.loads((COPY / "manifest.json").read_text())
        build = hashlib.sha256("\n".join(sorted(f"{c['name']} {c['hash']}" for c in m["chunks"]))
                               .encode()).hexdigest()[:16]
        self.assertEqual(m["build"], build)
        c = m["chunks"][0]
        status, h, body = call(f"/offline/{c['file']}")
        self.assertEqual((status, h["cache-control"]), (200, "public, max-age=31536000, immutable"))
        self.assertEqual(hashlib.sha256(gzip.decompress(body)).hexdigest()[:16], c["hash"])

    def test_each_translation_is_a_download_of_its_own(self):
        # Chosen in Settings' Offline tab: listed apart from the copy, whose
        # chunks, build and size are without them, so a worker from before
        # neither sees nor fetches them, each with a build of its own: its
        # pages, its spoken text (2026-10-27), and its database for search
        # (offline/searchdb.py tr_db).
        from offline import pack
        from ubsite import app as A
        m = json.loads((COPY / "manifest.json").read_text())
        self.assertEqual([t["key"] for t in m["translations"]], [x["key"] for x in A.translations()])
        for t in m["translations"]:
            self.assertEqual(set(t), {"key", "build", "bytes", "raw", "chunks"})
            self.assertEqual(t["build"], pack._build(t["chunks"]))
            self.assertEqual(t["bytes"], sum(c["bytes"] for c in t["chunks"]))
            k = re.escape(t["key"])
            for c in t["chunks"]:
                self.assertEqual(c["tr"], t["key"])
                self.assertRegex(f"{c['kind']} {c['name']}", rf"^(tr tr-{k}-(\d+|speech-\d+|toc)|db tr-{k}\.db)$")
            self.assertEqual(sum(c["kind"] == "db" for c in t["chunks"]), 1)
        self.assertFalse([c for c in m["chunks"] if "tr" in c])
        self.assertEqual(m["bytes"], sum(c["bytes"] for c in m["chunks"]))

    def test_each_recordings_list_is_a_chunk_of_the_copy(self):
        # One chunk to a voice, audio-<key>, the route's bytes as a string
        # (offline/pages.py), which offline-core.js answers /offline/audio/<key>.json
        # from; the shell names the voices it holds.
        from ubsite import app as A
        m = json.loads((COPY / "manifest.json").read_text())
        keys = [v["key"] for v in A.voices()]
        self.assertTrue(keys)
        for key in keys:
            c = next(c for c in m["chunks"] if c["name"] == f"audio-{key}")
            self.assertEqual(c["kind"], "pages")
            data = json.loads(gzip.decompress((COPY / c["file"]).read_bytes()))
            self.assertEqual(list(data), ["json"])
            self.assertEqual(data["json"].encode(), call(f"/offline/audio/{key}.json")[2])
        shell = json.loads(gzip.decompress((COPY / next(c["file"] for c in m["chunks"]
                                                         if c["name"] == "shell")).read_bytes()))
        self.assertEqual(shell["audio"], keys)
        self.assertEqual(m["counts"]["recordings"], len(keys))

    def test_deploy_keeps_every_chunk_the_manifest_names(self):
        # deploy.sh prunes on the hosts what neither manifest names: the
        # translations' chunks, listed apart, must be among what it keeps, and
        # the Bible's versions' (2026-11-21).
        import subprocess
        code = re.search(r"local chunks='(.*)'", (ROOT / "deploy" / "deploy.sh").read_text()).group(1)
        text = (COPY / "manifest.json").read_text()
        m = json.loads(text)
        got = subprocess.run([sys.executable, "-c", code], input=text, capture_output=True, text=True,
                             check=True).stdout.split()
        want = [c["file"][2:] for c in m["chunks"]] + [c["file"][2:] for t in m["translations"] for c in t["chunks"]]
        want += [c["file"][2:] for t in m["bible"] for c in t["chunks"]]
        self.assertTrue(m["translations"] and [t["key"] for t in m["bible"]] == ["rsb"])
        self.assertEqual(sorted(got), sorted(want))

    def test_it_holds_nothing_that_depends_on_the_host(self):
        # The copy is one for both hosts; what each host answers otherwise is
        # left to the server (offline-core.js HOSTED).
        names = {c["name"] for c in json.loads((COPY / "manifest.json").read_text())["chunks"]}
        core = (ROOT / "ubsite/static/offline-core.js").read_text()
        hosted = json.loads(re.search(r"var HOSTED = (\[.*?\]);", core).group(1).replace("'", '"'))
        self.assertEqual(hosted, ["/manifest.webmanifest", "/apple-touch-icon.png"])
        self.assertFalse(names & set(hosted))
        self.assertFalse({n for n in names if n.startswith("/static/icon-")})
        # But every site's tab icon, which the page chooses (base.html).
        self.assertLessEqual({"/static/favicon-burgundy.svg", "/static/favicon-burgundy.ico"}, names)

    def test_its_news_is_the_sites_own_changes(self):
        # What's new (offline/news.py): newest first, a UTC time to compare with
        # a copy's `made`, the date as git gives it, and the words alone: the
        # changelog's entries for readers, and before it began the subjects of
        # the commits that touch what a reader is sent; never a commit's id.
        from offline import news
        n = json.loads((COPY / "manifest.json").read_text())["news"]
        items = n["items"]
        self.assertTrue(items)
        self.assertLessEqual(len(items), news.LIMIT)
        self.assertEqual([x["t"] for x in items], sorted((x["t"] for x in items), reverse=True))
        for x in items:
            self.assertEqual(set(x), {"t", "d", "s"})
            self.assertRegex(x["t"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
            self.assertRegex(x["d"], r"^\d{4}-\d\d-\d\d$")
            self.assertTrue(x["s"].strip())
            self.assertNotRegex(x["s"], r"\b[0-9a-f]{40}\b")
        subjects = {x["s"] for x in items}
        self.assertNotIn("Ignore .obsidian", subjects)           # .gitignore alone
        self.assertNotIn("make stop frees the port however the server was started", subjects)


if __name__ == "__main__":
    unittest.main()
