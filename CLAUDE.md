# ubsite

An interactive presentation of the Urantia revelation: the Uversa Press text read together with the Uversa Press index, so that the index works in both directions — from a concept into the text, and from any paragraph back to everything the index says about it.

The plan this was built from is `.claude/plans/have-a-look-at-fluttering-peacock.md`. `ROADMAP.md` beside this file is the survey of what the data makes possible — seventeen ideas ranked, with what to build and what deliberately not to.

Read §0 and §1 here first. Before changing a feature, read its section of `ARCHITECTURE.md`, how it is built, its group in `DECISIONS.md`, what was chosen and why, and its traps in `TRAPS.md`, what has already gone wrong: §3, §8 and §7 here are their maps. Keep this file a map: what a feature is and how it was built goes in those three, and this file stays well under 150,000 characters. `ROADMAP.md` is where this is going, the plan the phase-by-phase detail, and `ChangeLog.md` what has changed, which is also the site's What's new (§8).

---

## 0. The one thing to understand

**The product is the database.** The website, a future API, and any export are views over `var/ub.db`. The LaTeX of the text and of its index is read, verified against independent evidence, and loaded into one queryable store, with the translations beside the text since 2026-10-26, and the study notes, the quiz and the Bible from `data/`. If you are tempted to put logic in a template or a route that belongs in the build, don't.

The second thing: **the source repos are masters and are never written to**, the translations' among them. Not their `tex/`, not even their gitignored derived directories. This is enforced mechanically, not by good intentions — see §6.

---

## 1. The sources

Paths live in `sources.toml` and **nowhere else**; `build/config.py` is the only module that reads it.

| key | repo | what it supplies |
|---|---|---|
| `press` | `../urantia-uversa-press-claude` | the authoritative text, the Uversa Press edition's: since 2026-12-07 the press sets the Urantia Foundation's from the same sources too (`\uvuf{Uversa}{UF}`, `make EDITION=uf` there), and the site carries the Uversa Press reading, with its latest corrections, never the Foundation's, the Part pages too (Tigran, 2026-12-07; `press_macros.py` and `readers/press.py` pin it, `tests/test_editions.py` holds it) |
| `study` | `../urantia-study-edition` | the British Study Edition, Tigran's: footnotes, human sources, KJV, quiz, images. No longer maintained since 2026-11-22: he gave it up, its essence to migrate into ubsite. **Not a source the build reads since 2026-12-09** (GitHub issue 12): `config.load()` leaves it out, as it does `rsb`, no gate or test reads it, and a machine without it builds the site. Pinned at its last commit, 0a1f055, and read only by hand-run research tools (`config.study()`): `tools/study/draft.py`, which drafts a paper's notes for review, and `tools/kjv/convert.py`. Its notes reach the site one reviewed paper at a time, each paper's file held to `data/study/origins.tsv`, the list of its 404 notes and 60 sources by origin, made of it once (`ARCHITECTURE.md`, Study notes); its KJV was converted once into `data/kjv/` (2026-11-21) and its quiz into `data/quiz/` (2026-11-22); the rest is not yet imported |
| `index` | `../index` | the Uversa Press index, revised for the third edition |
| `block` | `data/block` | Matthew Block's parallel charts of the human sources, one PDF per paper, and the works the notes were checked against. No repository of its own: in this one since 2026-12-09 (`../block-sources` before; GitHub issue 12), its lists committed and what they name ignored, on this machine alone (`data/block/README.md`). The build reads two lists: `MANIFEST.tsv`, each chart's address, its version, and `LIBRARY.tsv`, the works checked in Tigran's own copies in `/Books` that a reader who has not logged in to his library at ulib.sigmaai.au (sigmaai.au/library until 2026-10-25) can open, each with its page there. That map is the `public` lines of the full record, `originals/LIBRARY.tsv`, kept by hand and never committed (`python -m tools.block.library`). `originals/`, kept by hand, holds the works themselves where a note was checked against one, each with its official address in `originals/MANIFEST.tsv`, which is committed. `tools/study/` reads the PDFs. A refresh of the charts' list asks Block's site and is Tigran's call |
| `ud` | `../ud` | Tigran's own Russian translation, «Урантийские документы», with notes of his own (`\fnst`): Papers 0–40, and 41, 43, 195 and 196 in part. GPL v3. Read at HEAD |
| `urantia-ru` | `../urantia-ru` | the late Lila Dogim's Russian translation, with Sergey Prokopov's corrections, made by the Urantia Book Society of Greater New York (urantia.nyc), whose name its short name USGNY keeps, and owned since 2026 by The Urantia Book Fellowship, which is credited for it (`data/translations.toml`, 2026-11-04): the whole book, no notes. Read at HEAD |
| `uf-ru` | `data/uf/uf-rus-001-1997-1.5-html.zip` | the Urantia Foundation's own Russian translation, its 2024 release, as its HTML: the whole book. A zip, fixed by SHA-256 and text id, kept in `data/uf/` with every Foundation release to come (since 2026-11-04; `../urantia-rus/misc/` before), gitignored, since the repository is public and the permission is to show the text, and named in `data/uf/MANIFEST.tsv`; `../urantia-rus`'s old TeX is never read. Shown by the Foundation's written permission |
| `audio.mh` | `/Audio/Urantia/Urantia-MH-Audio-DVD` | Merritt Horn's reading, one MP3 per section, 121 h, as on the Uversa Press DVD (2006): 128 kbps stereo, 44.1 kHz. On both hosts too, same path. Sent as its compact copy since 2026-11-22, Opus at 16 kbps, 864 MB, made here into `var/audio/compact/mh/` and shipped (§3, Listening) |
| `audio.voyner` | `/Audio/Urantia/Urantia-USGNY-RUS-Voyner` | Григорий Войнер's reading in Russian of `urantia-ru` (USGNY), one MP3 per section, flat, 154 h, recorded 2012–2014 from the translation as it then stood, which no commit of its repository is: `edition` names the two it lies between, 94b54ca of April 2017 and 507a36b of 2014 (trap 46); mostly 64 kbps mono. 1,624 files, every one used, and none reads 19:0 or 50:0 (trap 47); three more, second copies under another section's name, were deleted on 2026-11-21. 1,356 are sent with an Info frame, the files untouched (trap 48). The Fellowship has the rights (Tigran, 2026-11-12). On both hosts too, same path. Sent as its compact copy since 2026-11-22, Opus at 14 kbps, 981 MB, in `var/audio/compact/voyner/` |
| `cosmology` | `../UniverseGenealogy_UrantiaBook_2D` | Alexander Alyuev's chart, "Cosmology of Personalities in the Urantia Book" (github.com/alyuev), a friend and student of Tigran's: 120 orders of personalities in the units of the universe, as YAML, with an engine that draws it in the browser. Read at `rev` by `make cosmo-snapshot` alone, never by the build, which reads the snapshot it makes, `data/cosmology/chart.json` (since 2026-11-13). His repository has no licence file, and none is waited for: committed and deployed on Tigran's word, 2026-11-13, who sees no problem there (2026-11-20); the site credits him for the data, "Data source by" (Tigran, 2026-11-14) |
| `rsb` | `../russian-synodal-bible` | Tigran's own edition of the Russian Synodal Bible (Bibles.org.uk), its text unchanged since 2016: converted once into `data/rsb/` by `tools/rsb/convert.py`, which alone reads it, as `data/kjv/` was from the study edition, the copy the master since (2026-11-21, `data/rsb/README.md`); the Synodal as printed, its 66 books and eleven non-canonical, not its Acts 29 nor its apocrypha. Not a source the build reads: `config.rsb()`, which `config.load()` leaves out. Its numbering against the KJV's is `data/rsb/versification.tsv`, made from SIL's versification files (`[rsb_vrs]`, by address and SHA-256) and ruled by reading |
| `embed` | `var/embed/bge-m3/` | the model Search by meaning turns a text into a vector with: BAAI's bge-m3, MIT, in Xenova's ONNX export, at full precision, 2.3 GB, named by the repository's revision and the SHA-256 of each of its three files, and placed by `make embed-fetch` from Hugging Face's cache in `~/Software/ml/hf` or by address. Not read by `make data`: `make embed` embeds the book's units with it, and a host a reader's question, the same files and the same code (`ubsite/meaning.py Embedder`). Shipped to the hosts that answer by `deploy.sh` |

The text, the index and the study edition share one address space: the `\vs` macro addresses `\vs p133 1:3` (a Urantia paragraph) and `\vs Gen 1:1` (a Bible verse) alike.

The index is read **at HEAD** and the revision recorded in the build, because that repo is under active editorial work. Count gates against it are therefore reported bands; structural gates stay hard.

Until 2026-10-06 the first half of that was not true. The readers opened the working tree, while `config` reported HEAD as clean. Now `config` resolves `rev` to one SHA (`at`), `_io.read_tex` reads `tex/` at it, and `build_source` records it. `tests/test_read_tex.py` proves that worktree edits do not get through.

The translations are read at HEAD too, since 2026-10-26: a translator's uncommitted paragraph never reaches the site. The Foundation's is a release, read from its zip, whose digest stands where a commit does. The study edition was read at HEAD as well, from 2026-10-18, when its notes began to reach the site, until 2026-12-09: no build reads it now (the `study` row above), and its tools read it at the commit it is pinned to (`_io.read_tex_many`, one `git cat-file --batch` for all 197 papers).

Careful: there are three `urantia-study-edition` trees on this machine. `urantia-study-edition-latest` is the **oldest**. `sources.toml` pins the right one.

---

## 2. Commands

```
make venv           create .venv (uv) and sync requirements-dev.txt -- run this first
make lock           recompile requirements.txt and requirements-dev.txt from their .in files
make sources        the repositories a build reads and the revisions in use
make vendor-check   re-hash the vendored copies against upstream (fails with a diff)
make bible          build var/bible.db, the KJV and the Synodal, from data/kjv/ and data/rsb/ alone  (~14 s)
make data           build var/ub.db          (~60 s; builds var/bible.db first where data/ has moved)
make check          every gate               (~8 s; rebuilds the oracles first)
make offline        the copy Work offline keeps -> var/offline/  (~4 min, ~2 min more for its gates; needs Node)
make e2e            make offline, then Work offline end to end in Chrome  (~2 min more)
make test           the never-write-to-a-master guards
make paranoid       fingerprint every source tree, build, and prove nothing moved
make srt-snapshot   refetch the SRT Committee's page into data/srt/ (review the diff)
make cosmo-snapshot the chart of the personalities, from Alexander Alyuev's repository into data/cosmology/ (needs Chrome; review the diff)
make serve          the reader on 127.0.0.1:8130 (HOST=0.0.0.0 to reach it from a phone)
make stop           stop it (by pid — never by pattern, see §6)

make embed-fetch    the model Search by meaning embeds with -> var/embed/bge-m3/, held to its digests
make embed          var/embed.db, its vectors, of what has changed since the last time, on the CPU  (a minute after an edit of the index; nothing where nothing moved)
make embed GPU=1    the same on the 3090, under ~/Software/ml/venv-embed (make embed-venv): the whole book, 4 min
.venv/bin/python -m tools.embed.bench [--ask "a question"]   the retrieval test -> var/embed/bench.md; or what one question finds, as text
.venv/bin/python tools/meaning_e2e.py     Search by meaning in Chrome (needs the model)

make align-transcribe   Whisper over a reading, 3090 only (~1.5 h, resumable); VOICE=voyner for the Russian (~2 h)
make align / align-repair   cut it at the paragraph -> data/audio/<key>.tsv (mh.tsv; VOICE=voyner, voyner.tsv); align-repair SHORT=1 re-hears the short units and headings too, NEAR="161:1.8" the start of one
make align-spotcheck    hear 300 paragraph starts: is each where the cuts say? (N=1500 for more, LISTS=1 for every list paragraph)
make tts-bakeoff        the AI-voice listening test -> var/tts/bakeoff/
make tts                the whole book in the AI voice, 3090 only (~27 h, resumable)
make tts-assemble       one MP3 per section from what has been made -> data/audio/ai*.tsv
.venv/bin/python -m tools.audio.compact [key]   the recordings' compact copy, Opus, from the masters -> var/audio/compact/<key>/ and data/audio/<key>-compact.tsv (resumable; 5 min for mh and 12 for voyner, 2026-11-21)

.venv/bin/python tools/study/draft.py N   a paper's study notes drafted for review -> var/study/ (reads the study edition, as the next does: research tools, by hand)
.venv/bin/python tools/study/draft.py --check   data/study/origins.tsv is the study edition's notes and sources by origin, and nothing else (--origins writes it again -> var/study/)
.venv/bin/python -m tools.block.library [--write]   data/block/LIBRARY.tsv, the library's map the build reads, is the public lines of the full record, data/block/originals/LIBRARY.tsv (by hand, on the machine that has the record, after a line of it is added or changed)
.venv/bin/python tools/make_art.py        the home page's part pictures, from data/art/ -> ubsite/static/art/ (needs cwebp)
.venv/bin/python -m ubsite.account setup  a host's accounts: its var/state/account.toml (also list, grant, revoke, remove); on a host as the service's user, `sudo -u ubsite`
.venv/bin/python tools/account_e2e.py     signing in, end to end in Chrome against a stand-in for Google
.venv/bin/python tools/follow_e2e.py      what follows the account, two browsers side by side as two devices
.venv/bin/python tools/peer_e2e.py        one account at both addresses: the site twice on this machine, the second asking the first; --by-hand leaves the two running, localhost:8146 and :8147, to try in two browsers
.venv/bin/python -m ubsite.peer plan      what an exchange of the accounts with the site's other host would change, changing nothing (also setup, run, full, state, restored); on a host as the service's user, `sudo -u ubsite`
.venv/bin/python -m ubsite.account backup a host's accounts copied beside them, read back, old copies deleted: its timer's, nightly (deploy/ubsite-backup.timer)
.venv/bin/python tools/passages/apply.py  the home page's passages: check a file of candidates, draft var/passages/review.md or add to it, rule it into data/passages.tsv
.venv/bin/python -m tools.kjv.convert --check   data/kjv/ is the study edition's KJV, its corrections and the witness's lines, and nothing else (reads the study edition: by hand, when the copy is corrected; no gate runs it)
.venv/bin/python -m tools.kjv.compare [--fetch] data/kjv/ beside the 1769 witness -> var/kjv/compare.txt; merge [--check] -> data/kjv/witness.tsv
.venv/bin/python -m tools.rsb.convert --check   data/rsb/ is Tigran's Synodal edition, its corrections, and nothing else (reads ../russian-synodal-bible: by hand, when the copy is corrected; no gate runs it)
.venv/bin/python -m tools.rsb.versify [--fetch|--check|--write]   SIL's versification composed against both copies -> var/rsb/review.md; --write -> data/rsb/versification.tsv
.venv/bin/python -m tools.uf.slips [--tsv]   what the Foundation's Russian release has wrong, as a report for the Foundation, printed: kept by hand in var/uf/ (a new release's candidates not yet read, and entries since mended, on stderr)
```

The ML environments (`venv-align`, `venv-tts`, `venv-vllm`, and since 2026-11-24 `venv-embed`, the 3090's build of the runtime that embeds the book, by his OK of 2026-11-23) and their caches live in **`~/Software/ml`**, on the NVMe home, never in `requirements.txt` and never on `/Audio`. They are for the work on the GPU, the audio's and the embedding's, **and nothing else** (Tigran, 2026-10-16): a general tool's dependencies go in `.venv`, or are fetched into the tree by URL and digest (the SQLite release). TeX Live 2026 and Node 24 stay system installs; `OPERATIONS.md`, "What this machine needs besides". Playwright was in a `venv-browser` there until that day; it is now in `requirements-dev.in`.

`make data` never edits in place: it builds `var/ub.db.tmp` and swaps it in, so a failed build leaves the previous database untouched.

**Updating the live site and deploying it** is a fixed procedure, and it lives in `OPERATIONS.md`, not here: is the live site behind, vendor drift, build, gate, look, commit, `./deploy/deploy.sh`, verify.

---

## 3. What is built

**Phases 0–5 are done.** The annotated reader runs.

- `build/` — LaTeX → `var/ub.db`, stdlib only
  - `expand.py` — the span-emitting expander. Plain text plus code-point spans.
  - `press_macros.py` — derived from press's own table, with 8 overrides (`\pcman` the seventh, 2026-11-09; `\uvuf` the eighth, 2026-12-07, its first argument, the Uversa Press reading, whatever upstream's `set_edition` says), each of which must name a macro upstream has; a macro in the book that upstream's table lacks fails the expander as unknown
  - `index_macros.py` — the index's closed 25-macro set, plain and HTML renderers
  - `readers/` — pure file → dataclasses; `_io.py` is the only module allowed to open a source path, always mode `'r'`
  - `render.py` — `(text, spans) → HTML`. **The only renderer.**
  - `load.py`, `derive.py`, `schema/*.sql`, `oracle.py`, `fonts.py`, `slugs.py`
  - `checks/` — the gates
- `ubsite/` — FastAPI + Jinja2, server-rendered, no build step, ~70 KB CSS, ~18 KB `ub.js` plus `listen.js` on section pages
- `vendor/` — copied by value with `UPSTREAM.lock`: press's tokenizer/macros/normalize, index's `cite.py`/`xref.py`, TeX Live's `hyphen.tex`, `hyph-ru.tex` and `hyph-grc.tex` (the book's, the Russian translations' and the notes' Greek hyphenation), the SBL Greek and SBL Hebrew fonts (`fonts/`, each by its address on SBL's page and its SHA-256, served as published: `ARCHITECTURE.md`, Study notes), and SQLite 3.53.4's WebAssembly build (`sqlite-wasm/`, from the release zip `sources.toml` names by URL and SHA-256: `vendor-check` holds the copy to the lock without the network, and `vendor-sync` fetches the zip only for another release; until 2026-10-16 it was unpacked by hand in `~/Software`, and `make data` failed without it)
- `.venv/` — `uv venv` + `uv pip sync requirements-dev.txt`, gitignored; `requirements.txt` is compiled from `requirements.in` with `uv pip compile`, and `requirements-dev.txt` from `requirements-dev.in`: the same pins (`-c requirements.txt`) plus what only this machine's tools need, Playwright for `make e2e`. The hosts sync `requirements.txt` alone. Same arrangement as `../libnodes`. **Everything runs under it** — `make` sets `PY := .venv/bin/python`, so the build gets fontTools and the server gets uvicorn from one place.
  **Python 3.12**, pinned in `.python-version` to match `../libnodes` and `urantia-library`: all three will be hosted on the same Raspberry Pi 5 with uv-managed venvs, and sharing one interpreter saves fetching and storing a second. The full gate suite passes on it, with byte-identical output.
- `deploy/` — the systemd units (the site's; the accounts' nightly copy, `ubsite-backup.timer`; the hosts' exchange of accounts on van, `ubsite-peer.timer`), the nginx server blocks, a drop-in for nginx's own unit at home, the sudoers drop-in and `deploy.sh`; its README names the steps that need root on a host, and tells how each host came to stand as it does. **On a host the site runs as a user of its own, `ubsite`** (since 2026-11-29), which owns `var/state/` (`ubsite/state.py`: all the service writes) and nothing else; the tree, under `/home/ubsite/srv`, is the deploying user's, who may run a command as it, and every command that touches `var/state` there is `sudo -u ubsite`. The unit gives the service a root of its own and no way into a private network (`deploy/README.md`, What the service sees). The site is live at **https://ubsite.sigmaai.au** (the VPS behind sigmaai.au, the main site) and **https://ubsite.ddns.net** (van, a machine at home, since 2026-11-29), and both stay live: `deploy.sh` builds once and ships the same build to each host it names (`./deploy/deploy.sh sigmaai.au` deploys to one). **The database is the artifact**: the source repos are not on the hosts, so `make data` runs here and `var/ub.db` is shipped. `tests/test_deploy.py` holds the units, `deploy.sh` and the README to one user and one tree. `ARCHITECTURE.md`, Deploy.

**The features**, each a section of `ARCHITECTURE.md`, which says what each module and table does, and a group of `DECISIONS.md`, which says what was chosen and why. Read both before changing one.

- **Listening** (2026-10-07): Merritt Horn's reading and Григорий Войнер's of USGNY, each cut at the paragraph and sent as a compact Opus copy, the MP3s a fallback; the browser's voice for the English and the translations; the player's bar steps a paragraph and a section. `build/audio.py`, `build/speech.py`, `build/mp3.py`, `tools/align/`, `tools/audio/`, `tools/tts/`, `static/listen.js`.
- **The appendices** (2026-10-09): `/appendix/A` … `/F`, and every *q.v.*, B–F name and *See* linked (`derive.links`).
- **Visits** (2026-10-09): `ubsite/visits.py` → `var/state/visits.db`, and `/stats`.
- **The EPUB, retired** (2026-10-19): tag `epub-last` builds it.
- **The text API** (2026-10-11): `/api/v1`, its text versions in `data/text/` (`build/versions.py`), the Foundation's references (`build/foundation.py`), `ubsite/api.py`.
- **The 1955 readings and their reasons** (2026-10-12): rings and cards, the SRT Committee's reasons from `data/srt/` (`build/srt.py`), `queries.notes()`, `/lists/1955`, and in search.
- **Justified, hyphenated where the book hyphenates** (2026-10-12): `build/hyphen.py`, `paragraph.html_hy`, `check_hyphen`.
- **Reading paths** (2026-10-13): `/i/<slug>/read` and `/read/theme`, with the Contents since 2026-12-03 (`main.railed`); `derive.reading_path`, `queries.reading_path()`, `templates/path.html`.
- **Work offline** (2026-10-13): every browser's copy of the site, fetched by itself and read first, held as it is with Automatic updates off; the translations and the recordings downloads of their own. Online or offline, a disc after the address in the header (2026-12-05: `ub.js netIs`, `ub_net`). `offline/` → `var/offline/`, `sw.js`, `offline-core.js`, `offline.js` (Settings' Offline tab); its gate, `python -m offline check`; `make e2e`.
- **Study notes** (2026-10-18): one reviewed paper at a time, `data/study/NNN.toml`, whose README holds the rules, each held to the list of the edition's notes and sources by origin, `data/study/origins.tsv`, the edition itself read by no build (2026-12-09); their math MathML made at build (`build/texmath.py`, trap 59). `build/study.py`, `tools/study/draft.py`, `tests/test_sources.py`; Matthew Block's lists and the library's map, `data/block/`, `tests/test_block.py`.
- **The interface in Russian** (2026-10-25): `ubsite/ru.toml`, `ubsite/l10n.py`, `/l10n.js`.
- **Translations beside the text** (2026-10-26): ud, urantia-ru and the Foundation's uf-ru under our numbering, with their notes, offline and in search (`build/translation.py`, `readers/uf_html.py`, `tr_html.py`, `tests/known-tr-*.tsv`); the English one of the texts, in the reader's order (Settings' Texts); in parallel columns where the window has room, else in folds under each paragraph that open and shut as one (`ub.js cmpFits`, `trAll`). `tools/compare_e2e.py`, `tools/trfold_e2e.py`.
- **Whole paper** (2026-10-30): a paper on one page at `/N`, chosen in Settings, decided in the browser before paint (`base.html ubUnit`, `paper.html`, `templates/_text.html`).
- **The running head** (2026-10-31): a tap on the text brings the paragraph's reference, which opens the Contents, on a reading path and an answer of Search by meaning marking its paper and section (`railAt`), the paper and its author, Settings, Full screen since 2026-12-09 and Home, the search box on its second line since 2026-12-03, on the search's results too, and the bar at the foot with it (`ub.js tapHead`, `showHead`, `buildHead`, `toContents`). `tests/test_runhead.py`, `tools/runhead_e2e.py`.
- **Paragraph previews**: off by default, the paragraph a reference points to in a card (`ub.js pvLink`). `tools/preview_e2e.py`.
- **The Foreword in Part I** (2026-11-04): Settings' `foreword`; every list carries it both ways and the CSS shows one (`.fwin`, `.fwout`).
- **The quiz** (2026-10-28): `data/quiz/NNN.toml`, the master since 2026-11-22 (`build/quiz.py`, `data/quiz/README.md`), asked at `/quiz` and `/quiz/N` (`static/quiz.js`); and its board, a line the account's, one at both addresses (`ubsite/board.py`). `tests/test_board.py`, `tools/quiz_e2e.py`.
- **Help and the tour** (2026-11-06): `/help` (`templates/help.html`) and the tour (`static/help.js`); Help, What's new? and About the last line of Settings (`base.html p.helpline`), Help in the footer too.
- **Gestures** (2026-11-23): Settings' Gestures, on a touch screen, a swipe across the text clicking the transport bar (`ub.js gestOn`), and since 2026-12-09 two fingers drawn down or up going to the page's top or its end (`ub.js jmp`), with Pinch to zoom, the device's own, to turn the browser's pinch off. `tests/test_gestures.py`, `tools/swipe_e2e.py`.
- **An e-ink screen** (2026-12-09): Settings' E-ink screen, the device's own: black on white with nothing pale (`ub.css :root[data-eink="true"]`), nothing that moves by itself, which a device asking for reduced motion has too (`ub.js ubCalm`), and a finger's stroke up or down turning one screen (`ub.js inkAt`, `turn`). `tests/test_eink.py`, `tools/eink_e2e.py`.
- **Full screen** (2026-11-21): `base.html .fscreen`, `ub.js fsGo`, the choice kept on the device.
- **The footer on three pages** (2026-11-14): the home page, Help and the API's page (`main:is(.front, .helppage, .api) ~ footer`).
- **Privacy and Terms** (2026-11-18): `/privacy` and `/terms`, each statement held to the code or a host (`tests/test_legal.py`).
- **Accounts** (2026-11-18): signing in with Google by the server's own flow (`ubsite/account.py`, `var/state/user.db`, `var/state/account.toml`), a menu at the header's corner never left out on a phone (`templates/_account.html`); a reader's settings, place and bookmarks following the account by one versioned exchange (`POST /account/sync`, `static/account.js`; trap 71); `user.db` copied every night by the host's own timer; and since 2026-12-01 one account at both addresses, van asking the VPS every five minutes and whenever a reader there asks or writes (`ubsite/peer.py`, `python -m ubsite.peer`). `tests/test_account.py`, `tests/test_peer.py`, `tools/account_e2e.py`, `follow_e2e.py`, `peer_e2e.py`.
- **The home page** (2026-11-17): Tigran's design: the parts as cards with his pictures (`tools/make_art.py`), the passage of the moment (`data/passages.tsv`, `tools/passages/apply.py`), the tiles, the bar at the foot of every page but the text's with Continue reading and the bookmarks, the install banner and the offline copy's state. `templates/home.html`; `tests/test_front.py`, `tools/front_e2e.py`, `tools/place_e2e.py`.
- **The Bible** (2026-11-21): the KJV with its translators' notes (`data/kjv/`, `tools/kjv/`) and the Russian Synodal beside it (`data/rsb/`, `tools/rsb/`, its numbering `data/rsb/versification.tsv`), in `var/bible.db` (`build/bible.py`, `make bible`); a chapter to a page at `/bible/<Abbr>/<c>`, treated as the book's texts are; every Bible reference of a study note a link (`build/bibleref.py`); in search and offline. Next: ud's notes' references, through `/bible/rsb/`. `tests/test_bible.py`, `tools/bible_e2e.py`.
- **The chart of the personalities** (2026-11-13): `/cosmology`, drawn by the site from Alexander Alyuev's data (`data/cosmology/chart.json`, `make cosmo-snapshot`), held to the book (`build/cosmo.py`), `static/cosmo.js`. `tools/cosmo_e2e.py`.
- **Search by meaning** (2026-11-24, on both hosts): `/meaning`, a question in a reader's own words answered with passages of the book, no language model: bge-m3's vectors of 52,519 units (`build/embed.py`, `tools/embed/build.py`, `make embed`, `var/embed.db`), three routes fused (`ubsite/meaning.py`), asked by `POST /meaning/find` and kept nowhere, By meaning a tick in the header's box, the Contents beside the answer, the question's words marked in it in all their forms (`meaning.marks`, Snowball's stemmers; `static/meaning.js`, the Custom Highlight API); online only. `tests/test_meaning.py`, `tools/meaning_e2e.py`.
- **Charts and Unit conversions** (2026-11-22): `/charts`, a card to each chart, and `/units` (`data/units.toml`, `build/units.py`, `static/units.js`). `tests/test_units.py`, `tools/units_e2e.py`.

## 4. The numbers

Every asserted number lives in `verify/expectations.toml` with `measured_on` and `source_commit`, **never in code**. `verify/exceptions.toml` is currently empty and should stay that way.

```
papers 197 · sections 1,626 · paragraphs 14,586
the study edition's notes and sources by origin (data/study/origins.tsv, of 0a1f055, made 2026-12-09): 404 notes in 119 papers, 60 sources in 19; the 22 reviewed papers' files carry or drop 166 and 33 of them
Matthew Block's lists (data/block/, 2026-12-09): 140 charts, as his site listed them on 2026-10-07; the library's map 13 works a reader can open, of the full record's 28; 32 works downloaded to be checked against
separators 11 (3 of five stars, 8 of three) · the Foundation's 10 at the same places, all but 119:8.9
verse lines 144 in 10 blocks (48:6, 122:9, 144:3, 144:5 ×7) · set in further 4 (144:3.4, .6, .8, .10)
red-letter spans 1,267 · em spans 2,295 · 1955 variant notes 180
index entries 34,751 (32,964 A–Z + 1,351 appendix + 436 chronology events)
citations 39,885 → 50,842 targets {para 47,954, sec 2,254, paper 634}
cross-references 5,133 See/See also + 1,026 q.v., 0 dangling · headwords 4,736
B–F names that are A–Z headwords 1,332 · para_citers 113,992 · cocitation pairs 9,719
paragraphs continuing a range 8,822 of 47,958 paragraph targets (index at 2026-10-13)
headwords with a reading path 2,058 (3+ paragraphs), 1,820 of them with 2+ chapters (index at 2026-10-13)
paragraphs the Foundation numbers otherwise 106 · text API records 16,413, at version 8 (2026-10-13)
SRT changes considered 319 (303 entries) · 1955 notes with the committee's reason 167 of 180 (2026-10-12)
soft hyphens 530,865, of them the source's \- 1,392, a paragraph's last word breaking as any other (2026-11-22; from 2026-10-31 it carried none, 515,975; press 806c7ac, 2026-10-12)
translations 3: ud 3,579 paragraphs (45 papers) and 346 notes, citing 11 works, at cc37b29, urantia-ru 14,586 at 04146d5 (2026-10-26), uf-ru 14,586 and 2 editor's notes, its 2024 release (2026-10-27), 16 of its slips mended in 14 paragraphs (2026-12-09); ud numbers 2 of them otherwise, urantia-ru 93, uf-ru 106; each with its four parts' dividers (tr_part, 2026-11-07)
offline copy 10,609 pages (3,878 reading paths, 126 of the quiz since 2026-10-30, 127 before, and the 197 whole papers since 2026-10-30, joined from the sections' pieces) + 1,626 spoken texts in 419 chunks since 2026-11-04, with Merritt Horn's list of files by paper for keeping it offline (418 before): 47.9 MB to download and keep, 223 MB unpacked (2026-11-01, at index 682e07d: vale of tears has a path by theme too, and the reading paths a chunk more; 417 on 2026-10-31, two chunks fewer since the paragraph's reference is text, not a link; 419 on 2026-10-30), and each translation a download of its own, chosen by the reader: ud 2.6 MB in 10 chunks, urantia-ru 11.8 MB in 22, uf-ru 11.8 MB in 22, each with its database for search (2026-10-26) and its spoken text (2026-10-27; how it grew: `ARCHITECTURE.md`, Work offline)
translations spoken (tr_speech): ud 3,579 paragraphs and 371 headings, urantia-ru and uf-ru 14,586 and 1,626 each (2026-10-27)
recordings: the compact copies (2026-11-22), Opus: Merritt Horn's 1,627 files at 16 kbps, 0.864 GB (the MP3s 6.98 GB), Григорий Войнер's 1,624 at 14 kbps, 0.981 GB (4.48 GB as sent); Merritt Horn's 1,627 files, 121 h, 16,208 segments, 4 paragraphs unread and 3 below 0.6 match; Григорий Войнер's 1,624 files (1,627 until three second copies were deleted, 2026-11-21), 154 h (154.48, by the frames), 16,199 segments, 11 paragraphs unread (19:0 and 50:0, which no file reads) and none of ten words or more below 0.6, median pace 1.63 words a second; of 14,575 paragraphs 14,116 at 0.95 match or better, each matched to the translation as it stood at 94b54ca (14,462) or 507a36b (118), whichever is nearer what was heard; every paragraph's start heard against its cut (2026-11-13): 14,435 as the text opens, 136 in Whisper's spelling of a coined name or in another wording, the cut right, and four seams 3 to 12 s early, mended and heard again (135:5.2, 135:7.3, 86:1.4, 47:3.7); the offline copy 421 chunks with his list of files
quiz 811 questions on 125 papers since 2026-11-22, data/quiz/ (the edition's 817 converted, less 750, which it asked twice, and 33 of its 40 dropped, deleted that day; and Paper 1's 28, ids 823-850), 37 with more than one right answer, 3,621 answers (891 right), 804 asked, the Foreword's 7 on the Existential Flower dropped until its figure, no slips (the edition's 63 mended or, its metric units and 24-hour times, kept that day); the ids 1-850, 39 of them gone. Of the edition's: 51 with more than one right answer, 3,686 answers (962 right), all 817 reviewed: 774 by the text (24 by more than one passage, 18 by a run of paragraphs shown whole), 3 by a study note, 40 dropped (the Foreword's 8, 11 Q20, and 31 ruled on 2026-10-30, Paper 138's only question among them), so 777 asked on 125 papers (study 0a1f055, 2026-11-18, where Tigran mended one question's wording, id 94; the counts measured at d6c3206, 2026-10-30; 819 at 2474116, until Tigran mended 30 on 2026-10-29)
chart of the personalities: 120 in 25 units nested 8 deep, 132 cards (12 drawn again where they serve), 153 lines (131 of origin, 10 of service, 12 of ascent; 73 far), 136 references (23 papers, 113 sections), 116 personalities and 24 units with a headword of the index (104 and 10 by name, 12 and 14 by data/cosmology/headwords.tsv), every name in the text, canvas 1900 × 6680; his 1.2.3 at dffe509 (2026-11-13); the offline copy 10,613 pages in 423 chunks with it
the Bible (2026-11-21, var/bible.db): 77 books in the Contents (the KJV's 66, the Synodal's eleven non-canonical between the testaments), 1,362 chapters' pages, 37,249 rows, 31,207 with a verse of each; the KJV's 31,102 verses, 116 psalms' titles (rows 0 of their own) and 22 letters of Psalm 119, 6,684 translators' notes (the edition's 6,648, three moved, 36 more of the 1769's), 7,852 glosses each a mark and a card, 204 of them placed by reading (data/kjv/marks.tsv, 201 lines, 2026-11-22), 2,970 pilcrows, 14 subscriptions; 67 corrections and 3,231 lines of the 1769 witness; the Synodal's 37,255 verses (its own numbers, its titles and prologues among them) and 110 notes, 694 stress marks, 2,289 paragraphs and 16 more inside a verse; the table 239 lines, 29 runs set right by reading; the study notes' links to it 344, in 150 notes, 17 of them naming no book (tests/known-bible-carried.tsv), naming 246 verses (bible_cite); offline the KJV in Base, its pages 4.8 MB in 67 chunks and its database for search, and the Synodal's download 9.3 MB in 78, 2,629 pages and fragments; Base 500 chunks and 57.1 MB with the KJV (433 and about 53 MB while its pages were a download of their own, that afternoon)
passages of the moment 574, from 150 papers: 1 of the Foreword, 90 of Part I, 73 of Part II, 162 of Part III, 248 of Part IV; the longest 388 characters (2026-11-18; 996 proposed from a reading of the whole book, 476 chosen first and taken whole, 98 brought back from the reserve by Tigran's rule)
Search by meaning (2026-11-24, var/embed.db, 242 MB): 52,519 units, 14,586 paragraphs, 28,633 index entries that cite (of 34,842), 560 study notes, 8,740 passages of the KJV, each a vector of 1,024 float32; the whole book 4 min on the 3090 at 35,000 tokens a second (5.6 million tokens), about 5 h on this machine's CPU; a question 40-60 ms to embed and 10-35 ms to search here, and on the VPS 0.17 s from asked to answered (the median of 36, the slowest 0.49 s; 2026-11-24); a worker holds 1.5 GB of model and 0.25 GB of vectors, the VPS's two 3.8 GB of the unit's 6; the retrieval test, a judged paragraph in the first ten: the edition's 773 questions 87.8% (by meaning alone 85.4%, by words 77.5%, through the index 67.5%), Paper 1's 27 96.3%, in Russian 84.9% of 73 and 92.6% of 27
unit conversions (2026-11-22, data/units.toml): 5 tables, 46 units (time 14, distance 11, speed 11, weight 7, temperature 3), 17 of them the papers' and 4 of those about; 16 examples from the text, 6 gated against the figure the papers give in a second unit
home page part pictures: 4 masters, 2752 × 1536, 12.8 MB, not committed; served as 8 WebP files, 640 and 1280 wide, 0.47 MB; the offline copy 10,614 pages in 431 chunks, 49.5 MB to download, with them (2026-11-18)
privacy and terms: 2 pages, each in English and Russian, linked from the footer; the offline copy 10,616 pages in 431 chunks with them (2026-11-18), 432 since 2026-11-19, with the script of what follows an account
```

The index lines move as the index is edited (these are at its `224c84d`, 2026-10-09).

**The best single structural check** is that every one of the 1,626 sections numbers its paragraphs 1..N with no gap and no duplicate. It holds in the press's text, and held in the study edition's when that was last read (0a1f055). A verse block numbered wrongly shows up immediately as a hole.

---

## 5. Three oracles, and what each can prove

The comparison sources are **not the text**. Our text and all its spans come from our own parse; the oracles exist to prove that parse is right rather than merely self-consistent.

| source | proves |
|---|---|
| `build_srt.py` output | the plain text of all 14,586 paragraphs |
| press `extract_tex.py` output | the `em` spans, **by offset** |
| press `misc/uf-eng-001-1955-1.22-html.zip`, the Foundation's HTML, which the press tracks (`misc/html/` beside it is its untracked extraction, read by nothing here since 2026-12-09) | the section titles, line for line; dot-leader rows (26), `<sup>` (23), the 1955 page refs |

Both derived oracles are gitignored and regenerate in seconds, so a stale one would silently describe an older book. `make check` therefore **rebuilds them first**, by running the sibling projects' own tools unmodified in sandboxes under `var/` with the inputs symlinked in. Neither tool takes an output path; both write relative to the working directory, so giving them the right working directory is the whole trick. The index's names the press's directory in a constant of its own, `../urantia-uversa-press-claude/tex`, and the press is linked into the sandbox under the name that constant gives, read from the script (`oracle.press_as`, 2026-12-09): the press's directory may be called anything, a clone under its repository's name, `urantia-uversa-press`, needing one line of `sources.toml` and nothing else.

**Nothing external marks the red letter.** The SRT HTML sets "Fear not." plain. Those 1,267 spans exist only in the press TeX — unverifiable, and the most distinctive thing the site carries.

Three places where the oracle is wrong and we are right are recorded in `tests/known-oracle-deltas.tsv`, each arbitrated against the SRT HTML. The gate requires **exactly** that set: a new disagreement fails, and so does one of these silently going away.

---

## 6. Rules

**Never write to a source repo.** `build/readers/_io.py` is the only module that may open a source path. `tests/test_no_writes.py` greps the package for write-mode opens and for writes near a sibling path; allowlisted writers must name their target and it must resolve inside this project. `make paranoid` fingerprints every tree a build reads before and after it.

**Vendor by value, never `sys.path` into a live sibling.** Press rewrites paragraph wrappers on every build; the index is edited daily. `make check-vendor` re-hashes and fails with a unified diff. Refreshing is a reviewed commit.

**Fail loudly.** An unknown macro, an unparseable citation, a span outside its paragraph, a source line nothing claimed — all are hard failures. The upstream readers *skip* what they do not recognise; we invert that everywhere.

**Never `pkill -f <pattern>`** where the pattern appears in the command you are typing. It matches the shell running it, kills itself, and orphans the process. This is how four dev servers ended up listening at once. Use `make stop`.

**Round-trip is the contract.** Stripping the tags from any rendered HTML must return the stored text byte for byte — 14,586 paragraphs and 34,625 index entries, both gated. This is why dot leaders and footnote markers are drawn in CSS: markup must not inject characters a reader would copy.

---

## 7. Traps, each of which has already cost something

Each is told in full in `TRAPS.md`, under the same number: here is its headline alone. Before changing anything in an area, read its traps there; a new one is written there in full and its headline added here.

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
15. `/Audio/Urantia/Urantia-MH-Audio` is a transcode, not the master.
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
51. Jinja reads `c.keys` as the dictionary's method.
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
72. A fold's `.tf` has no box on a phone with the index folded.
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

---

## 8. Decisions on the record

`DECISIONS.md` holds them, with who chose each and when, grouped by subject. A decision there is not undone without asking Tigran. Read the group of what you are about to change.

**What binds every change**, wherever it is made:

- **No page is drawn by the server from a setting** ("No setting reaches the server" until 2026-11-19, when a signed-in reader's settings came to be kept with the account too). A switch is CSS keyed off `data-<key>` on `<html>`, set by the head script before first paint from the browser's own copy, so every page carries what every setting needs and is the same for every reader. Every setting is declared once, in `ubsite/settings.py`: a new one is an entry there and a CSS rule, and only values that differ from the default are stored. Its label is a bare noun phrase, with no article. (Settings)
- **A route or a search is made twice**, in `app.py` and in `ubsite/static/offline-core.js`, which the offline copy runs; `python -m offline check` holds the two byte for byte. (`ARCHITECTURE.md`, Work offline) The one exception is Search by meaning's answer, a POST the server alone makes (Tigran, 2026-11-23); its page is in the copy.
- **Nothing a stored page carries may move with a build that changes nothing** (trap 29).
- **The worker's commands, and the fields of its state, are append-only**: a reader with Automatic updates off holds a copy of a build before the worker's, whose pages ask as that build asked, Update now (`get`) above all; `tests/test_offline.py` `COMMANDS` holds the list. (Work offline)
- **With every change a reader will notice, add its line to `ChangeLog.md`** under Unreleased, at the top of its heading, in the commit that makes it: one plain sentence, no Markdown, and short, about 300 characters for a paper's study notes and under 400 for a revision of the index (Tigran, 2026-11-16); what only developers need goes under For developers. A new revision of the index or the text is such a change, described from a comparison of the database before and after, never from the source's commit subjects. What's new? lists the entries for readers; the whole file is read on GitHub, the site having no page for it since 2026-12-04. (The changelog and What's new)
- **A text version moves only when something a site receives changes**, and a number is never made again for other text: `data/text/` is append-only. (The text API and the licence)
- **Only the press says what 1955 printed.** The SRT Committee's page supplies its reasons, under its name, and nothing else (trap 21). (The 1955 readings)
- **Every word the interface says is in English and Russian**, in `ubsite/ru.toml`, drawn by `l10n.py`'s `t()` and `l10n.js`'s `T()`; the book, its index, the changelog's entries, `/api`'s documentation and `/stats` stay English. (Russian, and the translations)
- **A date in words is American, October 18, 2026**; one that names a build or a commit stays ISO. (The changelog and What's new)
- **Slugs are data**: `data/slugs.tsv` is append-only, and a headword keeps its slug for ever. (Moving about the book)
- **What is around a page's text is sized from it, in em, never in rem**: the text grows with the window and a rem does not, so .85rem is half the text on a desk (Tigran, 2026-11-22: "microscopic"). The interface itself stays in rem, Interface text size's. Measure against `getComputedStyle(document.body).fontSize` at 1280 px. (The text on the page)
- **The book's text is black** (`--text`), everything around it `--ink`; **a link is grey** around the reading and **blue** where going somewhere is the page's job. (The text on the page)
- **A known error is mended, whoever made it** (Tigran, 2026-12-09: "There cannot be any rule or decision that would say 'don't fix a known problem'"). In a master of ours, there; in one that cannot be mended here, the Foundation's release, by the build, declared place by place and named, failing when its source mends it (`translation.PARA_SUBSTITUTE`). That a text is shown "as released" says where it is read from, never that its slips are kept. (Russian, and the translations)
- **Never serve Goudy Handtooled BT**, which is Bitstream's. The Foundation's three concentric circles may be drawn, by its written permission to Tigran for his Urantia Book websites (Mo Siegel, then its President, 2019; the rule against them stood until 2026-11-18), and nothing was redrawn with them that day. SBL Greek and SBL Hebrew are served byte for byte, never subset. (The text on the page; The sites; `ARCHITECTURE.md`, Study notes)

**The groups**, and what each decides; each is told in full in `DECISIONS.md`, with who chose what and when:

- **The text on the page**: the Uversa Press's text, never the Foundation's; justified, with the book's hyphenation; dot leaders; a paper's head; the dropped capital; verse; separators; pilcrows; a paragraph's reference, ▶ and 1955 page; the small indent; a list's label; UB Goudy; the colours of the text and its links.
- **Moving about the book**: `/101` the whole paper or its first section; paragraph addresses and the tint; the left rail and its fold; the Foreword in Part I; Back and a reload coming back to the line; the transport bar; keys, and no tap that turns a page; the running head; `/lists`; the appendices; slugs.
- **The index beside the text**: chips; ordinals; what a paper or section cites, once; a range at its first paragraph; *See* links; a concept page; the Chronology; entries of one headword run on; reading paths in two orders; the index's fold and its switch.
- **Search**: an exact headword wins; Ctrl+X; the magnifier searches; the index's lists among the results, by their own switch.
- **An e-ink screen**: one switch, the device's own; black on white, the words of Jesus too; nothing that moves by itself, nor where a device asks for reduced motion; a stroke that turns one screen, over buttons and over a tap; installing there not the site's to mend.
- **Settings**: one mode; the dialog, its tabs and every setting; the header's controls and the order they give way in on a phone; full screen; Help's line at the dialog's foot; Whole paper; Paragraph previews; the two text sizes; a site's own defaults.
- **Listening**: no Listen button; a section's end; a whole paper one unit; Follow along; ⏮; the browser's voice; the translations' voices and Войнер's recording; the AI voice; Bark, rejected.
- **The sites, their apps and their visitors**: the mark; the address under the name; each site's app; the footer; visits counted without an IP address or cookie; robots.txt; Privacy and Terms.
- **The service's own user**: `ubsite` owns `var/state/` and nothing else; the tree under `/home/ubsite/srv`; the nightly copy a timer of the system's.
- **Accounts**: one account at both addresses, and how the hosts exchange; the server's own flow, nothing of Google's in a page; the menu at the header's corner; sessions and the picture; what follows the account, and the versioned exchange; a second device and a second reader; signing out; AI for the accounts given it.
- **The text API and the licence**: `ref` and `uf_ref`; the text public domain, the edition CC BY-NC-SA 4.0; passages by reference; HTML alone; text versions.
- **The 1955 readings**: a ring and a card with the committee's reasons; the 1955 page references.
- **Work offline**: the copy every browser's, read first; Automatic updates; Base's size; the recordings and the translations kept apart; the whole paper joined from its sections.
- **The changelog and What's new**: What's new? in every browser, the whole file on GitHub, no page of its own; American dates.
- **Russian, and the translations**: the interface in both languages, from a list at the header's corner; the translations in Settings, offline and in search; the English one of the texts; parallel columns by room, else folds, one state; the place kept.
- **The quiz**: two ways in; one question at a time, in a new order; references reviewed; English only; kept in the browser; the board.
- **Help and the tour**: no ? in the header; Help a page in both languages, its examples the site's own markup; the tour on the first visit.
- **The home page**: Tigran's design of 2026-11-17; the parts' cards and pictures; the tiles; the bar with Continue reading and the bookmarks; the install banner; the passage of the moment.
- **The Bible**: the KJV whole with its notes; the Synodal beside it, as the book's texts are; the 1769's marks; its ways in; offline.
- **The chart of the personalities**: drawn from Alexander Alyuev's data, "Data source by"; a reviewed snapshot; the page scrolling as a page of the text does; its Russian, not yet ruled.
- **Search by meaning**: for every reader; a page of its own; nothing written by a machine; online only; the index one of three routes; the question kept nowhere; the ways in; the answer's lists; the Contents beside it; the question's words marked, in all their forms, and the little words not.
- **Unit conversions**: `/units`, under Charts; both directions; the papers' units held to their words; the year 365¼ days.
- **What a build reads**: the repositories of the text, the index and the translations, and nothing a clone could not have (GitHub issue 12); the British Study Edition and the Synodal's edition read by no build, gate or test, only by hand-run tools; a reviewed paper's notes held to a list of the edition's origins; Matthew Block's list of charts and the public part of the library's map in `data/block/`, the charts, the works and the map's full record beside them and never committed.

---

## 9. Things the editor has asked for, and facts easy to get wrong

- The index is **bound with the text in a single volume** for the seventh printing (third edition, 2026) — *not* a standalone volume. `tools/press/build_press.py` in the press repo: `book | pad | index | pad`, 2,192 pages, fixed by the spine width of an already-printed case.
- Say **"numerous corrections"**, not a number — the count is still moving and prints in October.
- Do not disparage the printed index. It is the achievement this site depends on. An early draft said it "has never been anything but ink" and that was rightly cut.
- The study edition's paragraph numbering was aligned to press on 2026-09-21 (commit `8af25c5`): ten numbered separators de-numbered, and `0:12.10` ACKNOWLEDGMENT restored as a numbered paragraph. Both editions held at 14,586 with no gaps when the study edition was last read, at 0a1f055; no gate compares them since 2026-12-09.

---

## 10. Open questions

Carried from the plan, none blocking:

1. **Index rights** — publishing 32,837 entries as queryable data is a stronger act than quoting from it. The design keeps an `INDEX_MODE` switch so a change of footing is a config edit.
2. **Site licence** — the press repo is CC BY-NC-SA 4.0, and NC forecloses most of what a public API is for. For the text this is settled: the API serves it as public domain (2026-10-11, `DECISIONS.md`). So is the index's (2026-10-14, `DECISIONS.md`): CC BY-NC-SA 4.0, with the edition as a whole, so it may go through the API, its licence marked on what is sent. Not built.
3. **Domain and host**; whether `urantia-library` on this box merges or coexists. Port 80 is reportedly not forwarded, which affects certbot.
4. **The 58 rights-restricted images** — attribution cards, or seek permission.
5. **Work offline and the index: answered** (2026-10-14). The copy puts the whole index on every device that asks, as pages and as a SQLite file DevTools can extract. Tigran asked Geoff, who asked Harry, who "is happy as long as our terms of use don't introduce the book into the public domain": the book as a whole, the index with it. The text of *The Urantia Book* stays public domain. Work offline was deployed the same day.
6. **A concept page's first line: answered** (2026-11-21). It is out of every page's tree: its words are the heading, its See or See also is under Cross-references (Tigran, who saw that `/i/oaths`'s line, said here to earn its place, has no citations and is repeated there), and its citations, on 907 headwords, stand under the heading (`derive.head_cites`, `DECISIONS.md`, The index beside the text).
7. **The chart of the personalities: its Russian.** Alexander Alyuev's repository has no licence file; Tigran asked him about it and how he is to be credited on 2026-11-13, and the same day, having looked at the page, had it committed and deployed, the integration being Alexander's own suggestion. The licence is no open question (Tigran, 2026-11-20: "I don't see any problem there"), nor is the sign for Trinity origin, which stays the site's own (the same day). The credit is ruled (Tigran, 2026-11-14): "Data source by Alexander Alyuev" (`ru.toml` `cosmo:by`, `charts:cosmo`, `help:chart:1`), its Russian, «Источник данных — Александр Алюев», still for his review. And Tigran has yet to rule which Russian it speaks (his is the Foundation's terminology), and to review `data/cosmology/headwords.tsv` (`DECISIONS.md`, The chart of the personalities).

---

## 11. What comes next

How the two hosts came to stand as they do, the service's own user, the move to van and the accounts and the quiz's board going live at both addresses, is told in `deploy/README.md`, How the hosts came to stand. What is still open:

- **The quiz's board**, live at both addresses since 2026-12-02: its Russian waits for Tigran's check; `var/state/quiz.db` on the main site and the copies in `var/board/` here are read by nothing, and removing them is his word; open with him, whether two readers who share a browser should put on the board what both answered there, the first answers being the browser's. Set aside the same day, each a GitHub issue: a standby for the host at home (4) and the exchange for more than two hosts (5).
- **The hosts**: a firewall rule on van to keep nginx's workers from the house's other machines; and, noted for Tigran and not part of this, the VPS's other services, which still run as the login user (`DECISIONS.md`).
- **Search by meaning**: Tigran's check of the Russian test questions (`tests/fixtures/meaning-ru.tsv`) and of the page's Russian. The other three kinds of AI, which need a language model, wait for a plan of their own, a bench of models first.

Phase 6, the study-edition apparatus, is under way: its `\fnst` notes reach the site paper by paper, Papers 0–17 and 32 so far, with five notes written ahead of their papers' reviews (54:5.13, 103:8.6 twice, 112:0.1 and 112:3.2: `ARCHITECTURE.md`, Study notes), and the quiz is live (2026-10-30: its questions, their references all reviewed, its pages and its board), the site's own since 2026-11-22 (`data/quiz/`), the edition being given up, and so is the whole KJV (2026-11-21), every Bible reference of the notes a link to it, with the Russian Synodal beside it. Then the figures behind the rights gate; then Phase 8 (the timeline, the map). The plan's Phase 7, the human sources, is no phase of its own: they come with the study notes, paper by paper, as they have since Paper 1 (Tigran, 2026-11-20). The plan has the phases, and `ROADMAP.md` why each is worth doing.

What Phase 6 imports: 404 `\fnst` study footnotes (307 on 2026-09-21, when this was first written; the human-source notes of Papers 1–6 came on 2026-10-07 and 09), 60 human-source `\bibitem` records, 116 `\bibref` cross-references, the whole KJV (31,102 verses and 6,648 marginal notes; 24,974 and 5,069 were written here, never measured on this tree; in the site since 2026-11-21, `ARCHITECTURE.md`, The King James Version), 817 quiz questions (**51 of them multi-answer**, 962 right answers — a single-answer model marks correct responses wrong; this said 83 and 1,002, never measured, until 2026-10-28, and 819, 53 and 966 at 2474116; the quiz is in the database since then, `ARCHITECTURE.md`, The quiz), and 84 figures of which **58 are rights-restricted** and must be separable at query time.

Traps 1 and 12 are about the study edition's TeX and its own tools.

---

## 12. The recorded AI reading

Merritt Horn's reading and the browser's voice have been live since 2026-10-08. The recorded AI reading is still to be made, once and carefully (Tigran: "we are doing this only once, there is no rush, so we should make sure there are no errors in the final audio"). The voice is chosen (`higgs3_mature`), the pipeline is built (`make tts`), and a trial of Papers 1, 30 and 144 is on a private page for Tigran to hear and mark. **Do not start the whole-book run before Tigran approves the trial.** Where it stands and the next steps: `ARCHITECTURE.md`, Listening; the session-by-session detail is in memory (`audio-feature.md`).
