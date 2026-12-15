"""The pictures in README.md, taken from the site itself.

    .venv/bin/python tools/readme_shots.py            every picture -> docs/img/
    .venv/bin/python tools/readme_shots.py meaning    the named ones alone

Run it again after a change of design, look at what it made, and commit the
pictures with the change.  It starts a server of its own on a spare port, as
the browser tools do (tools/front_e2e.py), so the dev server is left alone, and
drives the system's Chrome through Playwright.  Each picture is a first visit
in the light theme with the tour already seen, at the settings SHOTS gives it;
the PNGs stay in var/readme/ and the WebP copies (cwebp) are what is committed.

It fails rather than make a picture that does not show what it is for: a
reading that did not start, a player without its screen, a note's figure cut
off by its card.

Needs var/ub.db, var/bible.db, the recordings where sources.toml says they
are, and, for Search by meaning's picture, the model and var/embed.db (make
embed-fetch, make embed): without those two that picture is skipped and said so.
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
PORT = 8152
BASE = f"http://127.0.0.1:{PORT}"
CHROME = "/usr/bin/google-chrome"
PNG = ROOT / "var" / "readme"
OUT = ROOT / "docs" / "img"
QUALITY = 80
# The address a page shows under the site's name is the one it was asked at
# (base.html, --host): the pictures show the main site's, not this machine's.
SITE = "ubsite.sigmaai.au"
READY = "main.reader article .row"


def shot(path, size=(1280, 800), scale=1.5, ready=READY, phone=False, play=None, note=None, **settings):
    """A picture: an address, a window and its screen's scale, what to wait for,
    the settings a reader would have made, and what is done before it is taken:
    `play`, the paragraph whose ▶ is clicked, and `note`, the mark of a study
    note to open."""
    return dict(path=path, size=size, scale=scale, ready=ready, phone=phone, play=play, note=note,
                settings=dict(settings, theme="light"))


SHOTS = {
    # The text with the index beside it, the words of Jesus in red, and Merritt
    # Horn's reading under way: the paragraph being read marked, and the player
    # at the window's foot with the time left on its screen.  Follow along is off,
    # which would bring the paragraph to the window's top and take the header out.
    "reader": shot("/140:3", play="140:3.1", follow=False),
    # The beginning of a paper, for its dropped capital, in two languages.
    "columns": shot("/1:0", size=(1600, 900), scale=1.25, ready="article.cmp", translations="urantia-ru"),
    # A study note with a figure, open under its paragraph.  A card's text is sized
    # from the page's, which grows with the window: at this width the figure is whole
    # in the card, and at 1280 px it is not.
    "note": shot("/15:1", size=(1024, 820), note="#fnrefst15_1_5_0"),
    "meaning": shot("/meaning#q=" + urllib.parse.quote("What happens to us after death?"),
                    ready=".mnout:not([hidden]) .mnp"),
    "home": shot("/", size=(390, 844), scale=2, ready=".fpass", phone=True),
    "chart": shot("/cosmology", ready="main.cosmo .cpan"),
}

# The server with no offline copy to offer (tools/front_e2e.py NO_COPY): a page
# then shows no banner about a copy this machine happens to have built.
SERVER = """
import pathlib, sys
import uvicorn
import ubsite.app as A
A.OFFLINE = pathlib.Path(sys.argv[1])
uvicorn.run(A.app, host="127.0.0.1", port=int(sys.argv[2]), log_level="warning")
"""

# Is the note's card all in the window, and its figure all in the card?
FITS = """(() => { const c = document.querySelector('.pop.st'); if (!c) return 'the card closed';
  const r = c.getBoundingClientRect(), b = c.querySelector('.body').getBoundingClientRect(),
        f = c.querySelector('svg.sfig'), g = f && f.getBoundingClientRect();
  if (r.top < 0 || r.bottom > innerHeight) return 'the card is not all in the window';
  if (g && (g.top < b.top - 1 || g.bottom > b.bottom + 1)) return 'the figure is not all in the card';
  return ''; })()"""
# The player's screen: the time left, and whether it is drawn as the LCD.  The
# player's audio is no element of the page (listen.js), so that the reading is
# under way is told by the time falling.
SCREEN = """(() => { const t = document.querySelector('.player .tleft');
  return t && !t.hidden ? [t.dataset.t, t.dataset.fit] : null; })()"""


def health() -> dict | None:
    try:
        with urllib.request.urlopen(BASE + "/healthz", timeout=1) as r:
            return json.load(r)
    except (OSError, ValueError):
        return None


def refuse(name: str, why: str) -> None:
    raise SystemExit(f"readme_shots: {name}: {why}")


def take(b, name: str) -> pathlib.Path:
    s = SHOTS[name]
    w, h = s["size"]
    more = dict(has_touch=True, is_mobile=True) if s["phone"] else {}
    ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=s["scale"],
                        service_workers="block", color_scheme="light", **more)
    ctx.add_init_script("try { localStorage.setItem('ub_tour', 'seen'); localStorage.setItem('ub_install', 'no');"
                        " localStorage.setItem('ub_settings', %s); } catch (e) {}" % json.dumps(json.dumps(s["settings"])))
    pg = ctx.new_page()
    pg.goto(BASE + s["path"])
    pg.wait_for_selector(s["ready"], timeout=60_000)
    pg.evaluate("document.fonts.ready")
    pg.evaluate("h => document.documentElement.style.setProperty('--host', JSON.stringify(h))", SITE)
    pg.wait_for_timeout(600)
    if s["play"]:
        pg.click('p.t[id="%s"] > .stk > .playp' % s["play"])
        pg.mouse.move(w - 2, h // 2)                 # off the button, which is drawn lit under a pointer
        pg.wait_for_selector(".player .tleft:not([hidden])", timeout=20_000)
        before = pg.evaluate(SCREEN)
        pg.wait_for_timeout(9000)                    # past the section's spoken heading, into the paragraph
        after = pg.evaluate(SCREEN)
        if not before or not after or before[0] == after[0]:
            refuse(name, f"the reading is not under way: the time left was {before} and is {after}")
        if after[1] != "lcd":
            refuse(name, f"the player's screen is not drawn as its LCD here, but as '{after[1]}'")
    if s["note"]:
        # The mark near the window's top first: the site then brings the paragraph's
        # first line into view, and the card opens under the mark with room below.
        pg.evaluate("([m, y]) => scrollTo(0, document.querySelector(m).getBoundingClientRect().top + scrollY - y)",
                    [s["note"], h // 6])
        pg.wait_for_timeout(300)
        pg.click(s["note"])
        pg.locator(".pop.st").first.wait_for(state="visible", timeout=5000)
        pg.wait_for_timeout(400)
        # A card's body is no taller than 28rem and scrolls, and its foot may stand
        # past the window's: bring the foot in.
        pg.evaluate("(() => { const over = document.querySelector('.pop.st').getBoundingClientRect().bottom - innerHeight + 24;"
                    " if (over > 0) scrollBy(0, over); })()")
        pg.wait_for_timeout(300)
        if (why := pg.evaluate(FITS)):
            refuse(name, why + ": try another window")
    png = PNG / f"{name}.png"
    pg.screenshot(path=str(png))
    ctx.close()
    return png


def main(names: list[str]) -> int:
    names = names or list(SHOTS)
    unknown = [n for n in names if n not in SHOTS]
    if unknown:
        print(f"readme_shots: no picture called {', '.join(unknown)}; there are {', '.join(SHOTS)}", file=sys.stderr)
        return 2
    PNG.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    srv = subprocess.Popen([str(ROOT / ".venv" / "bin" / "python"), "-c", SERVER,
                            str(ROOT / "var" / "no-offline-copy"), str(PORT)],
                           cwd=ROOT, env=dict(os.environ, UB_VISITS="off"))
    try:
        for _ in range(300):
            state = health()
            # /healthz says of Search by meaning true once it answers, false
            # while its model loads, and null where this machine has none: only
            # false is worth waiting for.
            if state is not None and ("meaning" not in names or state.get("meaning") is not False):
                break
            time.sleep(0.2)
        state = health()
        if state is None:
            print("readme_shots: the server did not start", file=sys.stderr)
            return 1
        if "meaning" in names and state.get("meaning") is not True:
            print("readme_shots: Search by meaning is not ready here (make embed-fetch, make embed): its picture is skipped")
            names = [n for n in names if n != "meaning"]
            if not names:
                return 0
        with sync_playwright() as p:
            # A reading starts at a click, which the browser takes for the reader's
            # own; the flag is for a Chrome that asks more (tools/play_e2e.py).
            b = p.chromium.launch(executable_path=CHROME, args=["--autoplay-policy=no-user-gesture-required"])
            for name in names:
                png = take(b, name)
                webp = OUT / f"{name}.webp"
                subprocess.run(["cwebp", "-quiet", "-q", str(QUALITY), str(png), "-o", str(webp)], check=True)
                print(f"  {name}: {webp.relative_to(ROOT)}, {webp.stat().st_size // 1024} KB")
            b.close()
    finally:
        srv.terminate()
        srv.wait(timeout=10)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
