"""The tour, end to end, in Chrome (static/help.js; Tigran, 2026-11-06): a
first visit to the home page is met by the welcome, whose "Open the book"
opens 1:1 with the tour going on from the entries beside the text, through
every step the page has, to Done, after which nothing comes again; a first
visit deep in the book is met by it too, and Skip ends it for good; the keys
move it; a control the page lacks is stepped over; Help's "Take the tour"
and "Show me" start it; the lit gear opens Settings over the dim; a note's
card opens clear of it; on a phone the folded index's line and the
contents' line are lit, and a tap on the lit contents keeps the tour; and in
Russian the cards are Russian.  And the footer, which Help is one of three
pages to show: on those three, and on no other.

    .venv/bin/python tools/help_e2e.py        (after make data)

Playwright is in .venv as a dev requirement and drives the system's Chrome.
It runs the app itself on 127.0.0.1:8133 with the visit counter off, and
leaves the dev server alone.  Not a gate, like runhead_e2e.py: tests/
test_help.py holds the static facts.
"""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:8133"
EN = "(el => { const c = el.cloneNode(true); c.querySelectorAll('x-ru').forEach(x => x.remove()); return c.textContent; })"
fails: list[str] = []


def ok(cond, what):
    print(("  ok  " if cond else "  FAIL") + " " + what)
    if not cond:
        fails.append(what)


def step(pg):
    return pg.evaluate("sessionStorage.getItem('ub_tour')")


def seen(pg):
    return pg.evaluate("localStorage.getItem('ub_tour')")


def card(pg):
    try:
        pg.wait_for_selector(".tour-card", timeout=10000)
    except Exception:
        # Say what the page holds, so that a timeout explains itself.
        print("  no card:", pg.evaluate("""() => ({ url: location.href, step: sessionStorage.getItem('ub_tour'),
            seen: localStorage.getItem('ub_tour'), tour: typeof window.ubTour,
            cards: [...document.querySelectorAll('.tour-card')].map(c => { const r = c.getBoundingClientRect();
              return [c.className, r.left, r.top, r.width, r.height]; }),
            dialog: !!document.querySelector('dialog[open]'), listening: document.body.classList.contains('listening') })"""))
        raise
    pg.wait_for_timeout(250)
    return pg.query_selector(".tour-card")


def title(pg):
    return pg.evaluate(EN, pg.query_selector(".tour-card h2")).strip()


def walk(pg):
    """Next through every step; the keys of the steps shown.  A button that
    navigates is clicked by the DOM (see the welcome): Playwright's own click is
    retried on the new page when a navigation detaches the button."""
    out = []
    for _ in range(14):
        pg.wait_for_timeout(300)
        k = step(pg)
        if not k:                      # Done or Skip let the step go: the tour is over
            break
        card(pg)
        out.append(k)
        go = pg.query_selector(".tour-card .go")
        if not go:
            break
        go.click()
    return out


def run() -> int:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
        errors: list[str] = []

        print("A first visit to the home page")
        ctx = b.new_context(viewport={"width": 1380, "height": 860})
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(BASE + "/")
        card(pg)
        ok(title(pg) == "Welcome", "the welcome")
        # Help is at Settings' foot since 2026-12-03, so the welcome names the
        # gear, drawn as the header draws it (the ? until then).
        ok(pg.evaluate("""() => { const q = document.querySelector('.tour-card .qi svg'), g = document.querySelector('.top .gear svg');
            return !!q && !!g && q.innerHTML === g.innerHTML; }""")
           and "at the foot of Settings" in pg.evaluate(EN, pg.query_selector(".tour-card")),
           "which says where the tour is taken again: Help, at the foot of Settings, with the gear's drawing")
        ok(pg.evaluate(EN, pg.query_selector(".tour-card .go")).strip() == "Open the book", "offers to open the book")
        ok(seen(pg) is None, "not yet seen")
        pg.evaluate("document.querySelector('.tour-card .go').click()")
        pg.wait_for_url(BASE + "/1:1", timeout=5000)
        ok(seen(pg) == "seen", "seen once the welcome is answered")
        steps = walk(pg)
        ok(steps[0] == "chips", f"the tour goes on at the entries: {steps}")
        # No cloud since 2026-11-17: the gear's step says what it said.
        ok("cloud" not in steps and "gear" in steps and "listen" in steps and "notes" in steps,
           f"the gear, the ▶ and a note among them, and no cloud: {steps}")
        ok(steps[-1] == "help", "and ends at Help's step")
        ok("touch" not in steps, "with no touch screen, no step about gestures")
        ok(step(pg) is None and not pg.query_selector(".tour-card"), "Done ends it and lets the step go")
        pg.reload()
        pg.wait_for_timeout(1200)
        ok(not pg.query_selector(".tour-card"), "nothing comes again")
        ok(not errors, f"no script errors: {errors[:3]}")
        pg.close()

        print("A first visit deep in the book, Skip, and the keys")
        pg = b.new_context(viewport={"width": 1380, "height": 860}).new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(BASE + "/101:4")
        card(pg)
        ok(title(pg) == "Welcome", "the welcome on a deep link")
        ok(pg.evaluate(EN, pg.query_selector(".tour-card .go")).strip() == "Begin", "Begin, on a page of the book")
        pg.keyboard.press("ArrowRight")
        card(pg)
        ok(step(pg) == "chips", "→ begins")
        pg.keyboard.press("ArrowRight")
        card(pg)
        ok(step(pg) == "cited", "→ goes on")
        pg.keyboard.press("ArrowLeft")
        card(pg)
        ok(step(pg) == "chips", "← goes back")
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(200)
        ok(step(pg) is None and not pg.query_selector(".tour-card") and seen(pg) == "seen", "Escape ends it for good")
        # The running head's step with a mouse: the head shown at once and lit,
        # where a click made by the tour waited 350 ms for a double-click, and
        # the paragraph was lit instead (review of 2026-11-09).
        pg.evaluate("ubTour.start('runhead')")
        card(pg)
        lit = pg.evaluate("""() => { const h = document.querySelector('.runhead');
            if (!h || h.hidden) return 'no head';
            const r = document.querySelector('.tour-ring').getBoundingClientRect(), b = h.getBoundingClientRect();
            return Math.abs(r.top - (b.top - 6)) < 3 && Math.abs(r.height - (b.height + 12)) < 3 ? 'head' : 'not the head'; }""")
        ok(lit == "head", f"with a mouse, the running head's step lights the head: {lit}")
        pg.keyboard.press("ArrowRight")
        pg.wait_for_timeout(600)
        ok(pg.evaluate("!document.querySelector('.runhead') || document.querySelector('.runhead').hidden"),
           "and the next step hides it")
        pg.close()

        print("Controls the page lacks")
        pg = b.new_context(viewport={"width": 1380, "height": 860}).new_page()
        pg.goto(BASE + "/1:1")
        pg.evaluate("ubSettings.set('listen', false); ubSettings.set('index', false)")
        pg.reload()
        card(pg)
        pg.click(".tour-card .go")
        steps = walk(pg)
        ok("listen" not in steps and "chips" not in steps and "cited" not in steps, f"Listening and the index off: {steps}")
        pg.close()

        print("Help's buttons")
        pg = b.new_context(viewport={"width": 1380, "height": 860}).new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.evaluate("1")
        pg.goto(BASE + "/help")
        pg.wait_for_timeout(900)
        ok(not pg.query_selector(".tour-card"), "no tour on the Help page itself")
        for ch in ("text", "index", "moving", "listening", "notes", "keys"):
            ok(pg.query_selector(f"#{ch}") is not None, f"chapter {ch}")
        pg.evaluate("document.querySelector('.showme[data-tour=\"listen\"]').click()")
        pg.wait_for_url(BASE + "/1:1", timeout=5000)
        card(pg)
        ok(step(pg) == "listen", "Show me on Listening lights the ▶")
        ok(pg.query_selector(".tour-card .prev") is not None, "with Back alive")
        pg.goto(BASE + "/101:4")
        pg.wait_for_timeout(300)
        # Help, What's new? and About are Settings' last line (2026-12-03,
        # GitHub issue 8; the ?'s menu at the header's corner from 2026-11-10
        # until then).  With the tour put away, which would come back over
        # this page and shield the header.
        pg.evaluate("sessionStorage.removeItem('ub_tour'); localStorage.setItem('ub_tour', 'seen')")
        pg.reload()
        pg.wait_for_timeout(300)
        SET = "document.querySelector('dialog.settings').open"
        ok(pg.evaluate("!document.querySelector('.top .help') && !document.querySelector('.helpitems') && !document.querySelector('.top a[href=\"/help\"]')"),
           "no ? in the header")
        pg.click(".top .gear")
        pg.wait_for_selector("dialog.settings[open]", timeout=3000)
        items = pg.evaluate("[...document.querySelectorAll('dialog.settings .helpline a')].map(a => a.querySelector('x-en').textContent)")
        ok(pg.is_visible("dialog.settings .helpline") and items == ["Help", "What’s new?", "About"], f"Settings' last line ({items})")
        ok(pg.evaluate("""() => { const d = document.querySelector('dialog.settings'), l = d.querySelector('.helpline').getBoundingClientRect(),
            k = d.querySelector('.kept').getBoundingClientRect(), r = d.getBoundingClientRect();
            return l.top >= k.bottom - 1 && l.bottom <= r.bottom && l.left >= r.left && l.right <= r.right; }"""),
           "under the line that says where the settings are kept, and inside the dialog")
        pg.click("dialog.settings .helpline a.about")
        pg.wait_for_selector("#about", state="visible", timeout=3000)
        said = pg.evaluate("(d => { const c = d.cloneNode(true); c.querySelectorAll('x-ru').forEach(x => x.remove()); return c.textContent; })(document.getElementById('about'))")
        repo = pg.get_attribute("#about .repo a", "href")
        ok(not pg.evaluate(SET) and "read together with its index" in said
           and repo == "https://github.com/The-Urantia-Book-Fellowship/ubsite"
           and pg.inner_text("#about .repo a") == "github.com/The-Urantia-Book-Fellowship/ubsite",
           f"About opens a small window, Settings shut: what the site is, and where its source is kept ({repo})")
        pg.click("#about .x")
        ok(pg.is_hidden("#about") and not pg.evaluate(SET) and pg.url == BASE + "/101:4", "its × closes it, the page where it was")
        pg.click(".top .gear")
        pg.click("dialog.settings .helpline a.whatsnew")
        pg.wait_for_selector("#offnews", state="visible", timeout=8000)
        ok(pg.url == BASE + "/101:4" and not pg.evaluate(SET),
           "What's new? opens its window over the page, Settings shut (this server has no copy to list from)")
        pg.keyboard.press("Escape")
        pg.click(".top .gear")
        pg.click('dialog.settings .helpline a[href="/help"]')     # by the link, as a reader comes: the referrer is the page
        pg.wait_for_url(BASE + "/help", timeout=5000)
        pg.wait_for_timeout(300)
        pg.evaluate("document.querySelector('.tourstart').click()")
        pg.wait_for_url(BASE + "/101:4", timeout=5000)
        card(pg)
        ok(title(pg) == "Welcome", "Take the tour goes back to the page the reader came from")
        pg.keyboard.press("Escape")
        pg.close()

        # What's new? where no worker can run, a private window or an address
        # without https: its window all the same, the site's newest days, as
        # where there is no copy (2026-12-04; it led to the changelog's page,
        # gone that day).  The worker taken from the browser before any script.
        print("What's new? with no worker")
        ctx = b.new_context(viewport={"width": 1380, "height": 860})
        ctx.add_init_script("delete Navigator.prototype.serviceWorker;"
                            " try { localStorage.setItem('ub_tour', 'seen'); } catch (e) {}")
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(BASE + "/101:4")
        pg.wait_for_timeout(300)
        pg.click(".top .gear")
        pg.wait_for_selector("dialog.settings[open]", timeout=3000)
        ok(pg.evaluate("!('serviceWorker' in navigator)") and pg.is_hidden("#set-t-offline"),
           "no worker, and no Offline tab")
        pg.click("dialog.settings .helpline a.whatsnew")
        pg.wait_for_selector("#offnews", state="visible", timeout=8000)
        pg.wait_for_function("!document.querySelector('#offnews .days').textContent.startsWith('…')", timeout=8000)
        whole = pg.get_attribute("#offnews .all a", "href")
        ok(pg.url == BASE + "/101:4" and not pg.evaluate(SET) and pg.evaluate("window.ubOfflineUI === undefined")
           and whole == "https://github.com/The-Urantia-Book-Fellowship/ubsite/blob/main/ChangeLog.md",
           f"What's new? opens its window all the same, Settings shut, Work offline not begun; at its foot the whole changelog ({whole})")
        pg.keyboard.press("Escape")
        ok(pg.is_hidden("#offnews"), "and Escape closes it")
        ctx.close()

        print("The lit gear, and a note's card")
        pg = b.new_context(viewport={"width": 1380, "height": 860}).new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(BASE + "/1:1")
        pg.evaluate("sessionStorage.setItem('ub_tour', 'gear'); localStorage.setItem('ub_tour', 'seen')")
        pg.reload()
        card(pg)
        ok(step(pg) == "gear", "at the gear")
        pg.click(".top .gear")
        pg.wait_for_timeout(300)
        ok(pg.evaluate("document.querySelector('dialog.settings').open"), "the lit gear opens Settings")
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(300)
        ok(not pg.evaluate("document.querySelector('dialog.settings').open") and step(pg) == "gear", "Settings closes, the tour stays")
        # The last step lit the ? until it left the header (2026-12-03); it
        # lights the gear again, and says where Help is.
        pg.evaluate("ubTour.start('help')")
        card(pg)
        lit = pg.evaluate("""() => { const r = document.querySelector('.tour-ring').getBoundingClientRect();
            const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            return !!el && !!el.closest('.top .gear'); }""")
        ok(step(pg) == "help" and lit and "at the foot of Settings" in pg.evaluate(EN, pg.query_selector(".tour-card"))
           and pg.evaluate(EN, pg.query_selector(".tour-card .go")).strip() == "Done",
           "the last step lights the gear again, says Help is at the foot of Settings, and ends with Done")
        pg.evaluate("ubTour.start('notes')")
        card(pg)
        mark = pg.query_selector("main a.fn")
        mark.click()
        pg.wait_for_timeout(300)
        ok(pg.query_selector(".pop") is not None, "the note's card opens under the lit mark")
        clear = pg.evaluate("""() => { const p = document.querySelector('.pop').getBoundingClientRect();
            const el = document.elementFromPoint(p.left + p.width / 2, p.top + 12);
            return !!el && !!el.closest('.pop'); }""")
        ok(clear, "and stands clear of the dimming")
        pg.close()

        print("A phone")
        ctx = b.new_context(has_touch=True, is_mobile=True, viewport={"width": 390, "height": 844}, device_scale_factor=2)
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(BASE + "/1:1")
        card(pg)
        pg.tap(".tour-card .go")
        card(pg)
        ok(step(pg) == "chips", "the entries' step")
        lit = pg.evaluate("""() => { const r = document.querySelector('.tour-ring').getBoundingClientRect();
            const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            return el ? (el.closest('.afold') ? 'afold' : el.closest('.a') ? 'a' : el.className) : ''; }""")
        ok(lit in ("afold", "a"), f"the folded line or the box is lit: {lit}")
        inside = pg.evaluate("""() => { const r = document.querySelector('.tour-card').getBoundingClientRect();
            return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight; }""")
        ok(inside, "the card is inside the window")
        # On a touch screen a step says what Gestures and E-ink screen give
        # (2026-12-09), lighting the gear, where they are turned on.
        pg.evaluate("ubTour.start('touch')")
        card(pg)
        ok(step(pg) == "touch" and title(pg) == "On a touch screen", f"a step about gestures on a touch screen: {step(pg)}, {title(pg)}")
        lit = pg.evaluate("""() => { const r = document.querySelector('.tour-ring').getBoundingClientRect();
            const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            return el && el.closest('.gear') ? 'gear' : (el ? el.className : ''); }""")
        said = pg.evaluate("document.querySelector('.tour-card').textContent")
        inside = pg.evaluate("""() => { const r = document.querySelector('.tour-card').getBoundingClientRect();
            return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight; }""")
        ok(lit == "gear" and "Gestures" in said and "E-ink screen" in said and inside,
           f"it lights the gear, names both switches, and its card is inside the window: {lit}")
        pg.evaluate("ubTour.start('contents')")
        card(pg)
        pg.tap(".rail .railfold")
        pg.wait_for_timeout(300)
        ok(step(pg) == "contents" and pg.query_selector(".tour-card") is not None, "a tap on the lit contents keeps the tour")
        pg.close()

        print("In Russian")
        pg = b.new_context(viewport={"width": 1380, "height": 860}).new_page()
        pg.goto(BASE + "/1:1")
        pg.evaluate("ubSettings.set('lang', 'ru')")
        pg.reload()
        card(pg)
        ru = pg.evaluate("() => { const h = document.querySelector('.tour-card h2'); return getComputedStyle(h.querySelector('x-ru')).display !== 'none' && getComputedStyle(h.querySelector('x-en')).display === 'none'; }")
        ok(ru, "the card is Russian")
        ok(title(pg) == "Welcome", "and carries the English too")
        pg.close()

        # The footer, the edition's licence and the site's disclaimer, is shown on
        # the home page, Help and the API's page, and nowhere else (Tigran,
        # 2026-11-14), but on Privacy and Terms, which it links (2026-11-18);
        # it is in every page's markup all the same.
        print("The footer")
        ctx = b.new_context(viewport={"width": 1380, "height": 860})
        ctx.add_init_script("try { localStorage.setItem('ub_tour', 'seen'); } catch (e) {}")
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        # The footer's height less the bar's, where the page has the bar at its
        # foot (base.html .fbar, 2026-11-17): the footer is the room it stands in.
        foot = """(() => { const f = document.querySelector('footer'), p = [...f.querySelectorAll('p')],
                           b = document.querySelector('.fbar'), bh = b && b.getClientRects().length ? b.getBoundingClientRect().height : 0;
            return [p.length, p.filter(x => getComputedStyle(x).display !== 'none').length,
                    Math.round(f.getBoundingClientRect().height - bh), getComputedStyle(f).borderTopWidth]; })()"""
        for path in ("/", "/help", "/api", "/privacy", "/terms"):
            pg.goto(BASE + path)
            f = pg.evaluate(foot)
            ok(f[0] == 2 and f[1] == 2 and f[3] == "1px" and "CC" in pg.inner_text("footer"),
               f"{path} has the footer, its licence and its disclaimer")
            ok(pg.locator('footer a[href="/privacy"]').is_visible() and pg.locator('footer a[href="/terms"]').is_visible(),
               f"{path}'s footer links Privacy and Terms")
            ok(pg.locator('footer a[href="/help"]').is_visible(), f"{path}'s footer links Help, which the header no longer does")
        for path in ("/1:1", "/1", "/read", "/index", "/i/god", "/appendix/B", "/lists", "/quiz", "/cosmology"):
            pg.goto(BASE + path)
            f = pg.evaluate(foot)
            ok(f[0] == 2 and f[1] == 0 and f[2] <= 40 and f[3] == "0px" and pg.inner_text("footer").strip() == "",
               f"{path} carries it and shows none of it, a little room at its foot ({f[2]} px, the bar's room apart)")
        ctx.close()

        print("Settings' last line on a phone")
        # One row inside the dialog at every size, in both languages, as the
        # tabs are (CLAUDE.md trap 65): at 320 px the three in Russian wanted
        # 239 px of the dialog's 226 at the menu's letter, so the letter and
        # the gap are set from the dialog's width where they must be.
        for w in (320, 390):
            for lang in ("en", "ru"):
                for size in ("100", "112.5", "125"):
                    c = b.new_context(has_touch=True, is_mobile=True, viewport={"width": w, "height": 740})
                    c.add_init_script("try { localStorage.setItem('ub_tour', 'seen'); localStorage.setItem('ub_settings', '%s'); }"
                                      " catch (e) {}" % ('{"lang":"%s","uisize":"%s"}' % (lang, size)))
                    q = c.new_page()
                    q.on("pageerror", lambda e: errors.append(str(e)))
                    q.goto(BASE + "/1:1")
                    q.wait_for_timeout(300)
                    q.click(".top .gear")
                    q.wait_for_timeout(250)
                    f = q.evaluate("""() => { const d = document.querySelector('dialog.settings'), l = d.querySelector('.helpline'), r = d.getBoundingClientRect(),
                        as = [...l.querySelectorAll('a')].filter(a => a.getClientRects().length).map(a => a.getBoundingClientRect()), t = d.querySelector('.tabs');
                        return {n: as.length, rows: new Set(as.map(x => Math.round(x.top))).size, tall: Math.round(Math.min(...as.map(x => x.height))),
                                inside: as.every(x => x.left >= r.left && x.right <= r.right) && l.getBoundingClientRect().bottom <= r.bottom + 1 && r.bottom <= innerHeight,
                                tabs: t.scrollWidth <= t.clientWidth}; }""")
                    ok(f["n"] == 3 and f["rows"] == 1 and f["inside"] and f["tabs"] and f["tall"] >= 27,
                       f"{w} px, {lang}, {size}%: Help, What's new? and About on one row inside the dialog, each {f['tall']} px tall ({f})")
                    c.close()

        ok(not errors, f"no script errors: {errors[:3]}")
        b.close()
    print(f"\n{len(fails)} failure(s)" if fails else "\nall ok")
    return 1 if fails else 0


# The server with no offline copy to offer (the manifest a 404), so that no page
# registers the worker and fetches the copy, 48 MB to each fresh context: since
# 2026-11-10 every page does where the site has one (static/offline.js).
# Settings' Offline tab is shown all the same.  tools/offline_e2e.py is the
# test of the copy.
NO_COPY = """
import pathlib, sys
import uvicorn
import ubsite.app as A
A.OFFLINE = pathlib.Path(sys.argv[1])
uvicorn.run(A.app, host="127.0.0.1", port=int(sys.argv[2]), log_level="warning")
"""


def main() -> int:
    env = dict(os.environ, UB_VISITS="off", UB_MEANING="off")
    srv = subprocess.Popen([sys.executable, "-c", NO_COPY, str(ROOT / "var" / "no-offline-copy"), "8133"], cwd=ROOT, env=env)
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(BASE + "/healthz", timeout=1)
                break
            except Exception:
                time.sleep(0.2)
        return run()
    finally:
        srv.terminate()
        srv.wait()


if __name__ == "__main__":
    sys.exit(main())
