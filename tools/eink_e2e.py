"""An e-ink screen, end to end, in Chrome with a touch screen (GitHub issue
14, 2026-12-09; Tigran's Viwoods AiPaper, whose window this is, 960 by 1154).

Off, which is every reader until they turn it on: the paper is the theme's and
a finger drags the page as ever.  With Settings' E-ink screen on: white paper
and black ink, on a device set dark too, the words of Jesus black with the
rest; nothing has a transition; Theme's row and Words of Jesus in red's are
greyed and the header's half-disc not shown; and a finger drawn up the
page turns one screen at once, drawn down one back, where the browser would
have dragged the page.  In columns the first line stands clear under the
columns' names.  Nothing for a short stroke, one more across than down, two
fingers, words selected, Settings open, or a page zoomed in, which pans; a
tap still brings the running head, and with Gestures on a swipe across still
goes on a section and two fingers go to the page's end or its top.  Every page turns so, the home page too, which has none of
the book's text, and Help, far down it and over its drawings of the player
and the bars; the chart, drawn across as well as down, is left to the finger.  A box that scrolls by itself turns by its own height where the stroke
begins in it, a panel of Settings in a short window and the Contents beside
the text, and the page behind stays.  And with the switch off but reduced
motion asked of the device, nothing has a transition either.

    .venv/bin/python tools/eink_e2e.py        (after make data)

Playwright is in .venv as a dev requirement and drives the system's Chrome.
It runs the app itself on 127.0.0.1:8151 with the visit counter off, and
leaves the dev server alone.  Not a gate, like swipe_e2e.py, whose way with a
finger this follows.  What the panel itself shows no test can see.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PORT = "8151"
BASE = "http://127.0.0.1:" + PORT
WIN = {"width": 960, "height": 1154}
fails: list[str] = []


def ok(cond, what):
    print(("  ok  " if cond else "  FAIL") + " " + what)
    if not cond:
        fails.append(what)


def context(b, settings: dict | None = None, **kw):
    ctx = b.new_context(has_touch=True, viewport=kw.pop("viewport", WIN), device_scale_factor=2, **kw)
    # A fresh context is a first visit, which the tour would meet (help.js).
    # The settings once, on the tab's first page.
    ctx.add_init_script("try { localStorage.setItem('ub_tour', 'seen'); if (!sessionStorage.getItem('seeded')) {"
                        " sessionStorage.setItem('seeded', '1'); localStorage.setItem('ub_settings', %s); } } catch (e) {}"
                        % json.dumps(json.dumps(settings or {})))
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    return ctx, pg, ctx.new_cdp_session(pg), errors


def go(pg, path: str) -> None:
    pg.goto(BASE + path)
    pg.wait_for_load_state("load")
    pg.wait_for_timeout(600)


def touch(cdp, kind: str, pts: list[tuple[float, float]]) -> None:
    cdp.send("Input.dispatchTouchEvent",
             {"type": kind, "touchPoints": [{"x": x, "y": y, "id": i + 1} for i, (x, y) in enumerate(pts)]})


def stroke(cdp, pg, x: float, y: float, dx: float, dy: float, steps: int = 14, fingers: int = 1) -> None:
    """A finger (or two, side by side) down at x, y, drawn by dx, dy, and lifted."""
    at = lambda f: [(x + dx * f + 60 * i, y + dy * f) for i in range(fingers)]
    touch(cdp, "touchStart", at(0))
    for i in range(1, steps + 1):
        pg.wait_for_timeout(16)
        touch(cdp, "touchMove", at(i / steps))
    pg.wait_for_timeout(60)
    touch(cdp, "touchEnd", [])
    pg.wait_for_timeout(700)


def up(cdp, pg, by: float = 300, **kw) -> float:
    """A finger drawn up the middle of the window by `by`; how far the page went on."""
    y0 = pg.evaluate("scrollY")
    stroke(cdp, pg, WIN["width"] / 2, WIN["height"] / 2 + by / 2, kw.pop("dx", 0), -by, **kw)
    return pg.evaluate("scrollY") - y0


def down(cdp, pg, by: float = 300) -> float:
    y0 = pg.evaluate("scrollY")
    stroke(cdp, pg, WIN["width"] / 2, WIN["height"] / 2 - by / 2, 0, by)
    return pg.evaluate("scrollY") - y0


SCREEN = WIN["height"]
LOOK = """() => { const r = document.documentElement, cs = getComputedStyle(document.body),
    p = document.querySelector('main p.t[id]'), th = document.querySelector('.top .theme');
  let moving = 0;
  for (const e of document.querySelectorAll('*'))
    if (getComputedStyle(e).transitionDuration.split(',').some(d => parseFloat(d) > 0)) moving++;
  return { paper: cs.backgroundColor, ink: cs.color, text: p ? getComputedStyle(p).color : null,
           scheme: getComputedStyle(r).colorScheme, touch: getComputedStyle(r).touchAction, moving,
           halfDisc: th ? getComputedStyle(th).display : null, calm: window.ubCalm() }; }"""
# The last whole line on the screen that crosses the middle of the first
# column, a title's as much as a paragraph's, kept as a range on one of its
# letters so that it can be found again after a turn: it is the line a reader
# picks up at.  Found from the page's text nodes, not as ub.js finds it.
MARK = """() => { const c = document.querySelector('main p.t[id]').getBoundingClientRect(), x = c.left + c.width / 2;
  let best = null, node = null;
  const w = document.createTreeWalker(document.querySelector('main article'), NodeFilter.SHOW_TEXT), range = document.createRange();
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    if (!n.data.trim()) continue;
    const box = n.parentElement.getBoundingClientRect();
    if (box.bottom < 0 || box.top > innerHeight || n.parentElement.closest('.cmpnames')) continue;
    range.selectNodeContents(n);
    for (const q of range.getClientRects())
      if (q.left <= x && x <= q.right && q.height < 60 && q.top >= 40 && q.bottom <= innerHeight - 6 && (!best || q.top > best.top)) { best = q; node = n; }
  }
  const at = document.caretPositionFromPoint(x, best.top + best.height / 2), m = document.createRange();
  m.setStart(at.offsetNode, Math.max(0, at.offset - 1)); m.setEnd(at.offsetNode, Math.max(1, at.offset));
  window.__line = m; return Math.round(best.top); }"""
# Where that line is now, and the columns' names it must stand clear of.
TOP = """() => { const n = document.querySelector('article.cmp .cmpnames').getBoundingClientRect();
  return { names: [Math.round(n.top), Math.round(n.bottom)], line: Math.round(window.__line.getBoundingClientRect().top) }; }"""
HEAD = "(() => { const h = document.querySelector('.runhead'); return !!h && !h.hidden; })()"


def off(b) -> None:
    print("Off, as every reader has it")
    ctx, pg, cdp, errors = context(b)
    go(pg, "/1:1")
    look = pg.evaluate(LOOK)
    ok(look["paper"] != "rgb(255, 255, 255)" and look["touch"] == "auto" and not look["calm"],
       "the theme's paper, and the page is the finger's to drag: " + json.dumps(look))
    ok(look["halfDisc"] != "none" and look["moving"] > 0, "the half-disc shown, and things have their transitions")
    moved = up(cdp, pg)
    ok(100 < moved < SCREEN * .5, f"a finger drawn up 300 px drags the page about as far: {moved:.0f}")
    ok(not errors, "no script error: " + "; ".join(errors))
    ctx.close()


def on(b) -> None:
    print("\nE-ink screen on")
    ctx, pg, cdp, errors = context(b, {"eink": True})
    go(pg, "/1:1")
    look = pg.evaluate(LOOK)
    ok((look["paper"], look["ink"], look["text"]) == ("rgb(255, 255, 255)", "rgb(0, 0, 0)", "rgb(0, 0, 0)"),
       "white paper, black ink, the book's text black")
    ok(look["moving"] == 0 and look["calm"], "nothing has a transition, and the scripts are told")
    ok(look["halfDisc"] == "none", "the header's half-disc is not shown")
    ok(look["touch"] == "pan-x pinch-zoom", "the page is not the finger's to drag up or down: " + look["touch"])

    print("\nThe stroke")
    moved = up(cdp, pg)
    ok(SCREEN * .6 < moved <= SCREEN, f"a finger drawn up 300 px turns one screen: {moved:.0f} of {SCREEN}")
    back = down(cdp, pg)
    ok(-SCREEN <= back < -SCREEN * .6, f"and drawn down, one back: {back:.0f}")
    up(cdp, pg)
    ok(abs(up(cdp, pg, 20)) < 1, "a stroke of 20 px is no stroke")
    ok(abs(up(cdp, pg, 120, dx=260)) < 1, "nor one more across than down")
    ok(abs(up(cdp, pg, fingers=2)) < SCREEN * .5, "nor two fingers, which pinch")
    pg.evaluate("getSelection().selectAllChildren(document.querySelector('main article p.t[id]'))")
    ok(abs(up(cdp, pg)) < 1, "nor with words selected")
    pg.evaluate("getSelection().removeAllRanges()")
    pg.evaluate("document.querySelector('header .gear').click()")
    pg.wait_for_timeout(300)
    idle = pg.evaluate("(() => [...document.querySelectorAll('dialog.settings [data-needs=\"eink\"]')].map(r =>"
                       " [r.querySelector('input').name, r.classList.contains('idle') &&"
                       " [...r.querySelectorAll('input')].every(i => i.disabled)]))()")
    ok(idle == [["theme", True], ["redletter", True]],
       "Settings open: Theme's row and Words of Jesus in red's are greyed and cannot be changed: " + json.dumps(idle))
    ok(abs(up(cdp, pg)) < 1, "and a stroke over Settings turns nothing behind it")
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(300)
    cdp.send("Emulation.setPageScaleFactor", {"pageScaleFactor": 2})
    pg.wait_for_timeout(400)
    if pg.evaluate("visualViewport.scale") > 1.01:
        ok(pg.evaluate("document.documentElement.classList.contains('zoomed')"
                       " && getComputedStyle(document.documentElement).touchAction === 'auto'"),
           "a page zoomed in is the finger's to pan again")
        ok(abs(up(cdp, pg)) < SCREEN * .5, "and a stroke there turns no screen")
    else:
        print("  --   the page could not be zoomed here; not tried")
    cdp.send("Emulation.setPageScaleFactor", {"pageScaleFactor": 1})
    pg.wait_for_timeout(400)
    ok(not pg.evaluate("document.documentElement.classList.contains('zoomed')"), "and at its own size the stroke's again")

    print("\nA tap is still a tap")
    go(pg, "/1:1")
    pg.touchscreen.tap(WIN["width"] / 2, pg.evaluate("document.querySelector('main p.t[id]').getBoundingClientRect().top + 20"))
    pg.wait_for_timeout(500)
    ok(pg.evaluate(HEAD), "a tap on a paragraph brings the running head")
    moved = up(cdp, pg)
    ok(SCREEN * .6 < moved <= SCREEN and not pg.evaluate(HEAD), "and a stroke then turns the screen, the head gone with it")

    print("\nEvery page")
    go(pg, "/")
    moved = up(cdp, pg)
    ok(SCREEN * .5 < moved <= SCREEN, f"the home page, which has none of the book's text, turns too: {moved:.0f}")
    go(pg, "/i/prayer")
    moved = up(cdp, pg)
    ok(SCREEN * .5 < moved <= SCREEN, f"and a headword's page of the index: {moved:.0f}")
    go(pg, "/140:1")
    red = pg.evaluate("(() => { const j = document.querySelector('main p.t .jesus');"
                      " return j ? [getComputedStyle(j).color, document.documentElement.dataset.redletter || 'on'] : null; })()")
    ok(red == ["rgb(0, 0, 0)", "on"], "the words of Jesus are black, their switch still on: " + json.dumps(red))
    # Help, which draws the player and the bars among its examples: far down
    # it, past them all, where until 2026-12-09 no stroke moved the page.
    go(pg, "/help")
    pg.evaluate("document.getElementById('keys').scrollIntoView()")
    pg.wait_for_timeout(300)
    back = down(cdp, pg)
    ok(-SCREEN <= back < -SCREEN * .5, f"Help turns far down its page, past its drawing of the player: {back:.0f}")
    moved = up(cdp, pg)
    ok(SCREEN * .5 < moved <= SCREEN, f"and on again: {moved:.0f}")
    eg = pg.evaluate("""(() => { for (const e of document.querySelectorAll('main .eg :is(.runhead .mid, .player, .pop)')) {
        if (!e.getClientRects().length) continue;
        e.scrollIntoView({ block: 'center' });
        const r = e.getBoundingClientRect();
        return { cls: e.closest('.runhead, .player, .pop').className.split(' ')[0], x: r.left + r.width / 2, y: r.top + r.height / 2 };
      } return null; })()""")
    if eg:      # not on its search box: a stroke begun on a field is the field's
        y0 = pg.evaluate("scrollY")
        stroke(cdp, pg, eg["x"], eg["y"], 0, -300)
        moved = pg.evaluate("scrollY") - y0
        ok(SCREEN * .5 < moved <= SCREEN, f"a stroke begun on Help's drawing of the {eg['cls']} turns the page as its words do: {moved:.0f}")
    else:
        ok(False, "Help has a drawing of the running head, the player or a card to begin a stroke on")
    go(pg, "/cosmology")
    pg.wait_for_timeout(800)
    ok(pg.evaluate("getComputedStyle(document.documentElement).touchAction") == "auto",
       "the chart, drawn across as well as down, is left to the finger")
    ok(not errors, "no script error: " + "; ".join(errors))
    ctx.close()


def columns(b) -> None:
    print("\nIn columns")
    ctx, pg, cdp, errors = context(b, {"eink": True, "width": "full", "whole": True, "translations": "urantia-ru"})
    go(pg, "/2")
    pg.wait_for_function("() => !!document.querySelector('article.cmp .cmpnames')")
    pg.wait_for_timeout(800)
    for n in (1, 2, 3):
        was = pg.evaluate(MARK)
        up(cdp, pg)
        top = pg.evaluate(TOP)
        ok(top["names"][0] == 0 and 0 <= top["line"] - top["names"][1] <= 8,
           f"turn {n}: the last whole line, at {was}, is the first under the columns' names: names to {top['names'][1]}, line at {top['line']}")
    ok(not errors, "no script error: " + "; ".join(errors))
    ctx.close()


# A box that scrolls by itself, the first such that is shown: where it is, how
# far it is scrolled, and how far it could be.
BOX = """(sel) => { for (const e of document.querySelectorAll(sel)) {
    const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    if (r.height && cs.visibility !== 'hidden' && e.scrollHeight > e.clientHeight + 1)
      return { x: r.left + r.width / 2, y: r.top + r.height / 2, h: e.clientHeight, top: e.scrollTop,
               room: e.scrollHeight - e.clientHeight, touch: cs.touchAction, page: scrollY };
  } return null; }"""


def box(cdp, pg, sel: str, say: str) -> None:
    was = pg.evaluate(BOX, sel)
    if not was:
        ok(False, say + ": no such box that scrolls here")
        return
    ok(was["touch"] == "pan-x pinch-zoom", say + " is not the finger's to drag: " + was["touch"])
    stroke(cdp, pg, was["x"], was["y"] + min(80, was["h"] / 3), 0, -min(160, was["h"] * .6))
    now = pg.evaluate(BOX, sel)
    want = min(was["room"], was["h"] * .9)
    ok(abs(now["top"] - was["top"] - want) < 3 and now["page"] == was["page"],
       f"a stroke begun in it turns it by nine tenths of its height, the page behind still: {now['top'] - was['top']:.0f} of {was['h']}")
    stroke(cdp, pg, was["x"], was["y"] - min(80, was["h"] / 3), 0, min(160, was["h"] * .6))
    ok(abs(pg.evaluate(BOX, sel)["top"] - was["top"]) < 3, "and one drawn down, back")


def boxes(b) -> None:
    print("\nThe boxes that scroll by themselves")
    ctx, pg, cdp, errors = context(b, {"eink": True}, viewport={"width": 960, "height": 520})
    go(pg, "/1:1")
    pg.evaluate("document.querySelector('header .gear').click()")
    pg.wait_for_timeout(400)
    box(cdp, pg, "dialog.settings .panel", "Settings' panel, in a short window,")
    ok(not errors, "no script error: " + "; ".join(errors))
    ctx.close()
    ctx, pg, cdp, errors = context(b, {"eink": True}, viewport={"width": 1280, "height": 800})
    go(pg, "/1:1")
    box(cdp, pg, ".rail", "the Contents, beside the text at a desk's width,")
    ok(not errors, "no script error: " + "; ".join(errors))
    ctx.close()


def with_gestures(b) -> None:
    print("\nWith Gestures on as well")
    ctx, pg, cdp, errors = context(b, {"eink": True, "gestures": True})
    go(pg, "/1:1")
    moved = up(cdp, pg)
    ok(SCREEN * .6 < moved <= SCREEN and pg.evaluate("location.pathname") == "/1:1", "a stroke up turns a screen, and goes nowhere")
    stroke(cdp, pg, WIN["width"] / 2 + 150, WIN["height"] / 2, -300, 0)
    pg.wait_for_timeout(1200)
    ok(pg.evaluate("location.pathname") == "/1:2", "a swipe across still goes on a section: " + pg.evaluate("location.pathname"))
    pg.evaluate("scrollTo(0, 900)")
    pg.wait_for_timeout(200)
    stroke(cdp, pg, WIN["width"] / 2, WIN["height"] / 2 + 110, 0, -220, fingers=2)
    end = pg.evaluate("[Math.round(scrollY), Math.round(document.documentElement.scrollHeight - innerHeight)]")
    ok(abs(end[0] - end[1]) <= 2, f"two fingers drawn up go to the page's end: {end[0]} of {end[1]}")
    stroke(cdp, pg, WIN["width"] / 2, WIN["height"] / 2 - 110, 0, 220, fingers=2)
    ok(pg.evaluate("scrollY") == 0, "and drawn down, to its top")
    go(pg, "/help")
    pg.evaluate("document.getElementById('keys').scrollIntoView()")
    pg.wait_for_timeout(300)
    stroke(cdp, pg, WIN["width"] / 2, WIN["height"] / 2 - 110, 0, 220, fingers=2)
    ok(pg.evaluate("scrollY") == 0, "on Help too, from far down it, two fingers drawn down go to its top")
    stroke(cdp, pg, WIN["width"] / 2, WIN["height"] / 2 + 110, 0, -220, fingers=2)
    end = pg.evaluate("[Math.round(scrollY), Math.round(document.documentElement.scrollHeight - innerHeight)]")
    ok(abs(end[0] - end[1]) <= 2, "and drawn up, to its end")
    ok(not errors, "no script error: " + "; ".join(errors))
    ctx.close()


def dark_device(b) -> None:
    print("\nOn a device set dark")
    ctx, pg, cdp, errors = context(b, {"eink": True}, color_scheme="dark")
    go(pg, "/1:1")
    look = pg.evaluate(LOOK)
    ok((look["paper"], look["ink"], look["scheme"]) == ("rgb(255, 255, 255)", "rgb(0, 0, 0)", "light"),
       "white paper and black ink all the same: " + json.dumps(look))
    ctx.close()
    ctx, pg, cdp, errors = context(b, {"eink": True, "theme": "dark"})
    go(pg, "/1:1")
    look = pg.evaluate(LOOK)
    ok((look["paper"], look["ink"]) == ("rgb(255, 255, 255)", "rgb(0, 0, 0)"), "and with Theme left at Dark")
    ctx.close()


def reduced_motion(b) -> None:
    print("\nReduced motion asked of the device, the switch off")
    ctx, pg, cdp, errors = context(b, reduced_motion="reduce")
    go(pg, "/1:1")
    look = pg.evaluate(LOOK)
    ok(look["moving"] == 0 and look["calm"], "nothing has a transition, and the scripts are told")
    ok(look["paper"] != "rgb(255, 255, 255)" and look["touch"] == "auto", "and nothing else is changed")
    ok(not errors, "no script error: " + "; ".join(errors))
    ctx.close()


def run() -> int:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
        off(b)
        on(b)
        columns(b)
        boxes(b)
        with_gestures(b)
        dark_device(b)
        reduced_motion(b)
        b.close()
    return 1 if fails else 0


# The server with no offline copy to offer (the manifest a 404), so that no page
# registers the worker and fetches the copy, 48 MB to each fresh context
# (tools/runhead_e2e.py NO_COPY).
NO_COPY = """
import pathlib, sys
import uvicorn
import ubsite.app as A
A.OFFLINE = pathlib.Path(sys.argv[1])
uvicorn.run(A.app, host="127.0.0.1", port=int(sys.argv[2]), log_level="warning")
"""


def main() -> int:
    env = dict(os.environ, UB_VISITS="off", UB_MEANING="off")
    srv = subprocess.Popen([str(ROOT / ".venv" / "bin" / "python"), "-c", NO_COPY,
                            str(ROOT / "var" / "no-offline-copy"), PORT], cwd=ROOT, env=env)
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(BASE + "/healthz", timeout=1)
                break
            except OSError:
                time.sleep(0.2)
        return run()
    finally:
        srv.terminate()
        srv.wait()


if __name__ == "__main__":
    rc = main()
    print("FAILED: " + "; ".join(fails) if fails else "all good")
    sys.exit(rc)
