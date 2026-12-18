# ubsite

An interactive presentation of the Urantia revelation: the Uversa Press text read together with the Uversa Press index, so that the index works in both directions — from a concept into the text, and from any paragraph back to everything the index says about it.

This file is the map and the rules. It is read whole at the start of every session, so it is kept short, under 32,000 characters, and says only what every session needs. The rest is one lookup away:

- `ARCHITECTURE.md`: each feature, where it lives, how its parts fit, what must hold, what to run after a change. §3 here is its map.
- `DECISIONS.md`: what was chosen, by whom and why. A decision there is not undone without asking Tigran. §8 is its map.
- `TRAPS.md`: what has already gone wrong, by number. §7 has each one's headline.
- `OPERATIONS.md`: setting up, every command, updating the site and deploying it. `deploy/README.md`: the steps on a host that need root.
- The GitHub issues: what is to be done, the project's only tracker. `ROADMAP.md` is the survey the project began from, and `ChangeLog.md` is what has changed, which is also the site's What's new.

Before changing a feature, read its section of the first, its group in the second and its traps in the third. Where a document names a file, a command or a way of working that the tree no longer has, believe the tree and mend the document.

---

## 0. The one thing to understand

**The product is the database.** The website, the API and any export are views over `var/ub.db`. The LaTeX of the text and of its index is read, verified against independent evidence, and loaded into one queryable store, with the translations beside the text, and the study notes, the quiz and the Bible from `data/`. If you are tempted to put logic in a template or a route that belongs in the build, don't.

The second thing: **the source repos are masters and are never written to**, the translations' among them. Not their `tex/`, not even their gitignored derived directories. This is enforced mechanically, not by good intentions — see §6.

---

## 1. The sources

Paths live in `sources.toml` and **nowhere else**; `build/config.py` is the only module that reads it.

| key | where | what it supplies |
|---|---|---|
| `press` | `../urantia-uversa-press-claude` | the authoritative text, the Uversa Press edition's. The press sets the Urantia Foundation's from the same sources too (`\uvuf{Uversa}{UF}`); the site carries the Uversa Press reading, with its latest corrections, never the Foundation's (`tests/test_editions.py`) |
| `index` | `../index` | the Uversa Press index, revised for the third edition |
| `ud` | `../ud` | Tigran's own Russian translation, «Урантийские документы», with his notes: Papers 0–40, and 41, 43, 195 and 196 in part. GPL v3 |
| `urantia-ru` | `../urantia-ru` | the late Lila Dogim's Russian translation with Sergey Prokopov's corrections, short name USGNY, owned by The Urantia Book Fellowship, which is credited for it (`data/translations.toml`): the whole book, no notes |
| `uf-ru` | `../ubsite-data/uf/uf-rus-001-1997-1.5-html.zip` | the Urantia Foundation's own Russian translation, its 2024 release, as HTML: a zip fixed by SHA-256, in the Fellowship's private repository `ubsite-data` and never in this public one, shown by the Foundation's written permission |
| `block` | `data/block` | Matthew Block's parallel charts of the human sources, and the works the notes were checked against. The build reads two committed lists, `MANIFEST.tsv` and `LIBRARY.tsv`; what they name is ignored, on this machine alone (`data/block/README.md`) |
| `audio.mh` | `/Audio/Urantia/Urantia-MH-Audio-DVD` | Merritt Horn's reading, one MP3 per section; a host's, on both at the same path, and no build reads it, only its lists in `data/audio/`; sent as its compact Opus copy, `var/audio/compact/mh/` |
| `audio.voyner` | `/Audio/Urantia/Urantia-USGNY-RUS-Voyner` | Григорий Войнер's reading in Russian of `urantia-ru`, recorded 2012–2014 from the translation as it then stood (traps 46–48); on both hosts, as `mh`; sent as its compact copy, `var/audio/compact/voyner/` |
| `cosmology` | `../UniverseGenealogy_UrantiaBook_2D` | Alexander Alyuev's chart of the personalities. Read by `make cosmo-snapshot` alone, never by the build, which reads the snapshot, `data/cosmology/chart.json`. The site credits him "Data source by" |
| `embed` | `var/embed/bge-m3/` | the model Search by meaning embeds with, BAAI's bge-m3, placed by `make embed-fetch` and held to its digests. Not read by `make data`: `make embed` embeds the book with it, and a host a reader's question |

Two more are read by **no build, gate or test**, only by research tools run by hand: `study` (`../urantia-study-edition`, the British Study Edition, retired and pinned at 0a1f055; `config.study()`), whose notes reach the site one reviewed paper at a time, each paper's file held to `data/study/origins.tsv`; and `rsb` (`../russian-synodal-bible`, Tigran's edition of the Russian Synodal Bible; `config.rsb()`), converted once into `data/rsb/`, as the edition's KJV was into `data/kjv/` and its quiz into `data/quiz/`. There are three `urantia-study-edition` trees on this machine, and `urantia-study-edition-latest` is the **oldest**: `sources.toml` pins the right one.

The text, the index and the notes share one address space: the `\vs` macro addresses `\vs p133 1:3` (a Urantia paragraph) and `\vs Gen 1:1` (a Bible verse) alike.

**What is read is a commit, not a working tree.** The index and the translations are read at HEAD (`_io.read_tex`), so an uncommitted paragraph never reaches the site (`tests/test_read_tex.py`), and the revision is recorded in the build (`build_source`). The Foundation's release is a zip, whose digest stands where a commit does. The press alone is read from its working tree, and a database built from uncommitted sources says so, and `deploy.sh` refuses it. The index is under daily editorial work, so count gates against it are reported bands; structural gates stay hard.

---

## 2. Commands

```
make venv           create .venv (uv) and sync requirements-dev.txt -- run this first
make sources        the repositories a build reads and the revisions in use
make vendor-check   re-hash the vendored copies against upstream (fails with a diff)
make data           build var/ub.db          (~60 s; builds var/bible.db first where data/ has moved)
make check          every gate               (~8 s; rebuilds the oracles first)
make test           every test in tests/     (~1 min)
make offline        the copy Work offline keeps -> var/offline/  (~4 min, ~2 min more for its gates; needs Node)
make e2e            make offline, then Work offline end to end in Chrome  (~2 min more)
make embed          var/embed.db, Search by meaning's vectors, of what has changed  (GPU=1: the whole book, on the 3090)
make paranoid       fingerprint every source tree, build, and prove nothing moved
make serve          the reader on 127.0.0.1:8130 (HOST=0.0.0.0 to reach it from a phone)
make stop           stop it (by pid — never by pattern, see §6)
make help           every target
```

Every other target and every tool run by hand, the recordings', the AI voice's, the Bible's copies', the study notes', the accounts' and the browser tools (`tools/*_e2e.py`), is in `OPERATIONS.md`, Every command. So is the fixed procedure for **updating the live site and deploying it**: is the live site behind, vendor drift, build, gate, look, commit, `./deploy/deploy.sh`, verify.

`make data` never edits in place: it builds `var/ub.db.tmp` and swaps it in, so a failed build leaves the previous database untouched.

The ML environments and their caches live in **`~/Software/ml`**, never in `requirements.txt` and never on `/Audio`. They are for the work on the GPU, the audio's and the embedding's, **and nothing else**: a general tool's dependencies go in `.venv`, or are fetched into the tree by URL and digest. GPU work runs on the 3090 alone (trap 20).

---

## 3. What is built

- `build/` — LaTeX → `var/ub.db`, stdlib only. `expand.py` is the span-emitting expander: plain text plus code-point spans. `press_macros.py` is derived from the press's own table, with 8 overrides, and a macro the table lacks fails as unknown. `index_macros.py` is the index's closed 25-macro set. `readers/` are pure file → dataclasses, and `_io.py` is the only module allowed to open a source path, always mode `'r'`. `render.py` is `(text, spans) → HTML`, **the only renderer**. `load.py`, `derive.py`, `slugs.py`, `fonts.py`, `schema/*.sql`, `oracle.py`, and `checks/`, the gates.
- `ubsite/` — FastAPI + Jinja2, server-rendered, no build step. `app.py` is one module and `ub.js` one function: a name in either is everyone's (traps 42, 50).
- `offline/` — the copy Work offline keeps, and its gate, `python -m offline check`.
- `data/` — what the site holds itself: the study notes, the quiz, the Bible's two copies, slugs, text versions, the lists. Each directory's README has its rules.
- `vendor/` — copied by value with `UPSTREAM.lock`: the press's tokenizer, macros and normalize, the index's `cite.py` and `xref.py`, TeX Live's hyphenation patterns, the SBL fonts, SQLite's WebAssembly build.
- `verify/expectations.toml` — every number a gate asserts (§4).
- `.venv/` — `uv`, Python 3.12.16, the patch `.python-version` pins (trap 107). `requirements.txt` is compiled from `requirements.in`, and `requirements-dev.txt`, from `requirements-dev.in`, adds what only this machine's tools need. **Everything runs under it**: `make` sets `PY := .venv/bin/python`.
- `deploy/` — the systemd units, nginx's blocks and `deploy.sh`. The site is live at **https://ubsite.sigmaai.au**, the main site, and **https://ubsite.ddns.net**, a machine at home, and `deploy.sh` ships one build to both. On a host the site runs as a user of its own, `ubsite`, which owns `var/state/` and nothing else, and every command that touches `var/state` there is `sudo -u ubsite`. **The database is the artifact**: the sources are not on the hosts, so `make data` runs here and `var/ub.db` is shipped.

**The features.** Each is a section of `ARCHITECTURE.md` under the name given here.

- **Listening**: Merritt Horn's reading and Григорий Войнер's, each cut at the paragraph; the browser's voice; the player.
- **The appendices**: `/appendix/A` to `/F`, every *q.v.*, name and *See* a link.
- **Visits**: counted by the site itself, with no IP address or cookie; `/stats`.
- **The text API**: `/api/v1`, its text versions and the Foundation's references.
- **The 1955 readings and their reasons**: rings and cards, with the SRT Committee's reasons.
- **Justified, hyphenated where the book hyphenates**: the book's own hyphenation, made at build.
- **Reading paths**: a headword's paragraphs read straight through, in two orders.
- **Work offline**: every browser's copy of the site, read first; the worker, its chunks and its gate.
- **Deploy**: the hosts, the service's own user, what is shipped.
- **Study notes**: one reviewed paper at a time, `data/study/NNN.toml`; Matthew Block's lists.
- **The interface in Russian**: `ubsite/ru.toml`, `l10n.py`, `/l10n.js`.
- **Translations beside the text**: three Russian translations, in columns or folds, offline and in search.
- **The quiz**: `data/quiz/NNN.toml`, asked at `/quiz`; the board.
- **The whole paper**: a paper on one page at `/N`, decided in the browser before paint.
- **The running head**: a tap on the text brings the paragraph's reference and the page's controls.
- **Gestures**: a swipe across the text, two fingers to the page's top or end, Pinch to zoom.
- **An e-ink screen**: black on white, nothing that moves by itself, a stroke that turns one screen.
- **Paragraph previews**: the paragraph a reference points to, in a card.
- **Help and the tour**: `/help`, and the tour on a first visit.
- **The footer**, **Privacy and Terms**, **The Foreword in Part I**: three small ones.
- **Accounts**: signing in with Google by the server's own flow; what follows the account; one account at both addresses.
- **The home page**: the parts' cards, the passage of the moment, the tiles, the bar with Continue reading.
- **The chart of the personalities**: `/cosmology`, drawn from Alexander Alyuev's data.
- **Charts and Unit conversions**: `/charts` and `/units`.
- **The Bible**: the KJV with its notes and the Russian Synodal beside it, in `var/bible.db`, at `/bible`.
- **Search by meaning**: `/meaning`, a question answered with passages of the book, no language model; online only.

---

## 4. The numbers

Every asserted number is in `verify/expectations.toml` with `measured_on` and `source_commit`, and that file is where a count is looked up, not this one. The text's own are asserted from `check_db.py` `QUERIES` too, changed with it; **no other count belongs in code**. `verify/exceptions.toml` is empty and should stay that way. These are the ones worth carrying in the head:

```
the text       papers 197 · sections 1,626 · paragraphs 14,586 · red-letter spans 1,267 · em spans 2,295
               separators 11 (3 of five stars, 8 of three) · verse lines 144 in 10 blocks · soft hyphens 530,865
1955           variant notes 180, 167 of them with the SRT Committee's reason · paragraphs the Foundation numbers otherwise 106
the index      34,842 entries (A–Z, the appendices, 436 chronology events) · headwords 4,735 · 39,933 citations to 50,878 targets, none dangling
study notes    the edition's 404 notes in 119 papers and 60 sources in 19, by origin (data/study/origins.tsv) · 22 papers with a reviewed file
translations   ud 3,579 paragraphs in 45 papers, 346 notes · urantia-ru 14,586 · uf-ru 14,586, 2 editor's notes, 16 slips mended
recordings     Merritt Horn 1,627 files, 121 h · Григорий Войнер 1,624 files, 154 h · their compact copies 864 MB and 981 MB
the quiz       811 questions on 125 papers, 804 of them asked, 37 with more than one right answer
the Bible      77 books, 1,362 chapters · the KJV 31,102 verses and 7,852 glosses · the Synodal 37,255 verses
offline copy   10,619 pages in 503 chunks, each translation and the Synodal a download of its own
by meaning     52,519 units, each a vector of 1,024 float32
the chart      120 personalities in 25 units, 153 lines, 136 references
conversions    5 tables, 46 units, 17 of them the papers'
passages       945 of the moment, from 158 papers
```

The index's line moves as the index is edited: it is as the database of 2026-12-09 had it, and `make check` reports it at every build.

**The best single structural check** is that every one of the 1,626 sections numbers its paragraphs 1..N with no gap and no duplicate. A verse block numbered wrongly shows up immediately as a hole.

---

## 5. Three oracles, and what each can prove

The comparison sources are **not the text**. Our text and all its spans come from our own parse; the oracles exist to prove that parse is right rather than merely self-consistent.

| source | proves |
|---|---|
| `build_srt.py` output | the plain text of all 14,586 paragraphs |
| press `extract_tex.py` output | the `em` spans, **by offset** |
| press `misc/uf-eng-001-1955-1.22-html.zip`, the Foundation's HTML | the section titles, line for line; dot-leader rows (26), `<sup>` (23), the 1955 page refs |

Both derived oracles are gitignored and regenerate in seconds, so a stale one would silently describe an older book. `make check` therefore **rebuilds them first**, by running the sibling projects' own tools unmodified in sandboxes under `var/` with the inputs symlinked in (`build/oracle.py`, whose head tells how; the press's directory may be called anything).

**Nothing external marks the red letter.** The SRT HTML sets "Fear not." plain. Those 1,267 spans exist only in the press TeX — unverifiable, and the most distinctive thing the site carries.

Where the oracle and we differ, and the SRT HTML says we are right, the place is recorded in `tests/known-oracle-deltas.tsv`: one is left, 168:0.3, a difference of convention (`\ldots`). The gate requires **exactly** that set: a new disagreement fails, and so does one of them silently going away.

---

## 6. Rules

**Never write to a source repo.** `build/readers/_io.py` is the only module that may open a source path. `tests/test_no_writes.py` greps the package for write-mode opens and for writes near a sibling path; allowlisted writers must name their target and it must resolve inside this project. `make paranoid` fingerprints every tree a build reads before and after it.

**Vendor by value, never `sys.path` into a live sibling.** Press rewrites paragraph wrappers on every build; the index is edited daily. `make vendor-check` re-hashes and fails with a unified diff. Refreshing is a reviewed commit.

**Fail loudly.** An unknown macro, an unparseable citation, a span outside its paragraph, a source line nothing claimed — all are hard failures. The upstream readers *skip* what they do not recognise; we invert that everywhere.

**Never `pkill -f <pattern>`** where the pattern appears in the command you are typing. It matches the shell running it, kills itself, and orphans the process. Use `make stop`.

**Round-trip is the contract.** Stripping the tags from any rendered HTML must return the stored text byte for byte, for every paragraph and every index entry, both gated. This is why dot leaders and footnote markers are drawn in CSS: markup must not inject characters a reader would copy.

**Ignored files here include masters that nothing can make again** (`.gitignore` says which). Never `git clean -x`, `git stash --all`, or a fresh clone in place of this checkout.

---

## 7. Traps, each of which has already cost something

Each is told in full in `TRAPS.md`, under the same number: here is its headline alone. Before changing anything in an area, read its traps there; a new one is written there in full and its headline added here. A retired one keeps its number.

1. `\tunemarkup` means the opposite thing in the two repos.
2. `\pc` takes an optional argument
3. `\kern-1pt` takes an unbraced length
4. `\itshape` switches to italic for the remainder of its group
5. Appendix A contains no `\iapp`.
6. `\chrontext` vs `\chronsubtext` is the parentage signal, not document position.
7. The terminal period on a headword is a convention with 15 documented exceptions
8. `xref.fold()` collides
9. `p139` has no section 10.
10. One cross-reference resolves to seven headwords
11. Two indexes are load-bearing for build time
12. The study edition's `extracttext.py` truncates ~2/3 of its footnotes
13. Batched Whisper drops whole stretches of speech.
14. Whisper starts the first word after a long pause too early
15. Retired.
16. A breath can fill the pause before a paragraph.
17. `P040_11` and `P041_11` are not sections.
18. The Foundation's numbering differs from ours across a section boundary.
19. nginx's `location /api/` answers `/api` with a 301 to `/api/`.
20. The 2080 Ti is the display GPU.
21. The SRT Committee's page has slips of its own, and the build trusts none of them silently.
22. pyphen is not the book's hyphenation, nor is any browser's.
23. Safari deletes everything a site keeps after seven days of Safari use without a visit to it
24. `sw.js` names `__VERSIONS__` in its own header comment.
25. A service worker runs only in a secure context
26. `tests/test_no_writes.py` finds `.write_bytes(` only after a word character.
27. What a service worker posts to a page must be plain data.
28. Nothing in `sw.js` writes back a `meta` it read before a wait.
29. Nothing a stored page carries may move with a build that changes nothing.
30. Chrome installs an app from the manifest it read when the page loaded.
31. The study edition is not the press text with notes.
32. The study edition writes Hebrew word by word reversed
33. A wrapper for the interface's words is never a span.
34. The language is resolved from the setting, never from `data-lang`.
35. A translation numbers the book as its source did, not as we do.
36. A translation's `\pc` comes after the address, and takes no argument.
37. TeX's `\'` stresses the letter after it.
38. The Foundation's Russian writes 650 stress marks as Latin letters
39. A font feature kept for one glyph tells the browser the face has it.
40. Chrome can say offline with the network working, until it is restarted.
41. Playwright's `wait_for_function` does not wait for a promise.
42. `ub.js` is one function, and a `var` in it is everyone's.
43. nginx cannot read the site's tree (`~/ubsite` then, `/home/ubsite/srv` since 2026-11-29), and makes only the last level of a cache's path.
44. The Whole paper handler has every click first, and rewrites the link.
45. A directory's name is not what it holds.
46. A recording reads the text of its day, and the repository has moved on; nor need any commit of it be that text.
47. `7-07.mp3` is not 7:7, nor `19-00.mp3` 19:0, nor `50-00.mp3` 50:0.
48. An MP3 with no length frame is as long as its bit rate says, to a browser.
49. Whisper loses words at a paragraph's seam, and in a long window loses them again.
50. `app.py` is one module, and a name in it is everyone's too
51. Every section's page carries `listen.js`'s address, with its hash.
52. `ub.js arrive()` scrolls the page to whatever the address names, and so does the browser.
53. His router keeps a line clear of a unit's title as wide as his font drew it
54. Chrome holds a finger's scroll to one axis unless the stroke is about half a right angle aslant.
55. What is laid over a scrolling window from outside it takes the wheel, and gives it to nothing.
56. A phone's Chrome, given a page wider than its window, says the page's width for `innerWidth`, and lets the whole page be pinched smaller.
57. `scroll-padding` and a sticky bar: the browser takes the bar's own controls for out of view.
58. A class name in `ub.css` is everyone's too
59. A `<math>` never breaks across lines, and a card looked at on a desktop says nothing of a phone.
60. A grid's tracks are measured at the grid's own font size.
61. Two things in one row of a grid: the later in the page lies over the earlier, and takes the pointer, with nothing to see.
62. A rule's weight is counted with the `:root` it hangs on.
63. `scrollY` moves without the reader.
64. A link to the address the page already has looks like Back, and is not.
65. Settings' row of tabs is full.
66. A selector for the interface's words finds them twice, and a state's words once more for each state.
67. A cut between two anchors in `ub.css` takes what lies between, and the far anchor may be far.
68. A width fixed in CSS for a thing whose need grows with the text's size makes a band where less fits than in a narrower window.
69. The answer to a request made as a page is left is never heard, and the browser must not take silence for no.
70. The pages a flow passes through run `ub.js` too.
71. A script from before a deploy takes back what it does not know.
72. A fold's `.tf` has no box on a phone unless the index is turned off.
73. The worker's word reaches a page by two roads, and they keep no order.
74. The interface's words are found in a script by its `T('…')`, comments too.
75. Three paragraphs together are found less well than one.
76. A paragraph nearest of all by meaning is not first in the answer for certain.
77. A box with a name sends its words in the address when scripts are off.
78. Hugging Face's cache keeps a file as a link.
79. onnxruntime's Linux wheel reports to Microsoft unless told not to as it loads.
80. A service that runs as a user of its own is not the owner of what it reads, and three things were its owner's alone.
81. ssh keeps a connection open and uses it again, and with it the groups of the login that opened it.
82. What git ignores by the user's own rule is shipped.
83. That a service works says nothing of what it sees.
84. A sticky box is a layer of its own, and a `z-index` inside it counts only inside it.
85. A switch that hides by `display: none` is undone by any later rule that gives the same thing a `display` and weighs more
86. A repair hides from the tests the fault it mends.
87. What each of two hosts lets go in its own time, and tells the other again every week, is never let go.
88. A test of random orders that reads the wall clock cannot be replayed.
89. What is told again goes to the end of the line, and what was made after it must follow.
90. A trial faster than the real thing proves the mechanism and hides the wait.
91. A row changed in place keeps its mark for the other host.
92. A thing removed is still a row, and a cap on what the other host may send must stand well above what a reader can make.
93. A break no test catches is a branch that changes nothing, or a test that never reaches it.
94. Two workers have each read for themselves, and the timer is a third process.
95. Asking whether a reader may is not sending what they have.
96. A page that draws itself again after a request that failed has no end.
97. The random orders must hold what the wire can do, and the clocks.
98. A test file's helper is another test file's too
99. What is placed against a margin moves when the margin is taken off.
100. A control left out by design is a fault to the reader who needs it.
101. What measures from the window's top must know what is stuck there.
102. No browser says that its screen is e-ink.
103. Chrome on Android offers to install a site only where the launcher takes a pinned shortcut.
104. Playwright's `wait_for_function` calls what its expression comes to, if that is a function.
105. A selector for a control finds Help's drawing of it.
106. Jinja reads `c.keys` as the dictionary's method.
107. A venv made for a minor version follows uv's link to whichever patch it installed last.

---

## 8. Decisions on the record

`DECISIONS.md` holds them, with who chose each and when, grouped by subject. A decision there is not undone without asking Tigran. Read the group of what you are about to change.

**What binds every change**, wherever it is made:

- **No page is drawn by the server from a setting.** A switch is CSS keyed off `data-<key>` on `<html>`, set by the head script before first paint from the browser's own copy, so every page carries what every setting needs and is the same for every reader. Every setting is declared once, in `ubsite/settings.py`: a new one is an entry there and a CSS rule, and only values that differ from the default are stored. Its label is a bare noun phrase, with no article.
- **A route or a search is made twice**, in `app.py` and in `ubsite/static/offline-core.js`, which the offline copy runs; `python -m offline check` holds the two byte for byte. The one exception is Search by meaning's answer, a POST the server alone makes.
- **Nothing a stored page carries may move with a build that changes nothing** (trap 29).
- **The worker's commands, and the fields of its state, are append-only**: a reader with Automatic updates off holds a copy of a build before the worker's, whose pages ask as that build asked. `tests/test_offline.py` `COMMANDS` holds the commands, and no test the fields.
- **With every change a reader will notice, add its line to `ChangeLog.md`** under Unreleased, at the top of its heading, in the commit that makes it: one plain sentence, no Markdown, and short, about 300 characters for a paper's study notes and under 400 for a revision of the index. What only developers need goes under For developers. A new revision of the index or the text is such a change, described from a comparison of the database before and after, never from the source's commit subjects.
- **A text version moves only when something a site receives changes**, and a number is never made again for other text: `data/text/` is append-only.
- **Only the press says what 1955 printed.** The SRT Committee's page supplies its reasons, under its name, and nothing else (trap 21).
- **Every word the interface says is in English and Russian**, in `ubsite/ru.toml`, drawn by `l10n.py`'s `t()` and `l10n.js`'s `T()`; the book, its index, the changelog's entries, `/api`'s documentation and `/stats` stay English.
- **A date in words is American, October 18, 2026**; one that names a build or a commit stays ISO.
- **Slugs are data**: `data/slugs.tsv` is append-only, and a headword keeps its slug for ever.
- **What is around a page's text is sized from it, in em, never in rem**: the text grows with the window and a rem does not. The interface itself stays in rem, Interface text size's. Measure against `getComputedStyle(document.body).fontSize` at 1280 px.
- **The book's text is black** (`--text`), everything around it `--ink`; **a link is grey** around the reading and **blue** where going somewhere is the page's job.
- **A known error is mended, whoever made it.** In a master of ours, there; in one that cannot be mended here, the Foundation's release, by the build, declared place by place and named, failing when its source mends it (`translation.PARA_SUBSTITUTE`). That a text is shown "as released" says where it is read from, never that its slips are kept.
- **Never serve Goudy Handtooled BT**, which is Bitstream's. The Foundation's three concentric circles may be drawn, by its written permission to Tigran for his Urantia Book websites. SBL Greek and SBL Hebrew are served byte for byte, never subset.

**The groups** of `DECISIONS.md`, in its order, with what the name does not tell: The text on the page (the edition, hyphenation, the dropped capital, pilcrows, a paragraph's reference, the colours) · Moving about the book (addresses, the rail, Back, the transport bar, keys, the running head, slugs) · The index beside the text (chips, *See* links, concept pages, reading paths) · Search · Settings (the dialog, every setting, the header's controls) · An e-ink screen · Listening · The sites, their apps and their visitors (the mark, the footer, visits, Privacy and Terms) · The service's own user · Accounts · The text API and the licence · The 1955 readings · Study notes · Work offline · The changelog and What's new · Russian, and the translations · The quiz · Help and the tour · The home page · The chart of the personalities · Unit conversions · The Bible · Search by meaning · What a build reads.

---

## 9. Things the editor has asked for

- The index is **bound with the text in a single volume** for the seventh printing (third edition, 2026), *not* a standalone volume.
- Say **"numerous corrections"**, not a number.
- Do not disparage the printed index. It is the achievement this site depends on.

---

## 10. Open, and Tigran's to rule

What is to be done is in the GitHub issues. These are questions, not work:

- **The index through the API.** Its licence is settled, CC BY-NC-SA 4.0 with the edition as a whole, marked on what is sent. Not built.
- **The 58 rights-restricted figures** of the study edition: attribution cards, or seek permission. Until then they are not shown.
- **The chart of the personalities: which Russian it speaks**, his review of `data/cosmology/headwords.tsv`, and Alexander Alyuev's review of the credit's Russian.
- **The quiz's board**: whether two readers who share a browser should put on the board what both answered there; its Russian waits for his check. `var/state/quiz.db` on the main site and `var/board/` here are read by nothing, and removing them is his word.
- **Search by meaning**: his check of the Russian test questions (`tests/fixtures/meaning-ru.tsv`) and of the page's Russian. The kinds of AI that need a language model wait for a plan of their own.
- **The recorded AI reading** is to be made once and carefully. The voice is chosen (`higgs3_mature`), the pipeline is built (`make tts`), and a trial of Papers 1, 30 and 144 waits for him to hear and mark. **Do not start the whole-book run before he approves the trial.**
