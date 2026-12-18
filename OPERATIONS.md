# Operating ubsite

How to set the project up, every command, how to bring the live site up to date and deploy it, and what to run for each feature. The site is live at **https://ubsite.sigmaai.au**, the main site, and at **https://ubsite.ddns.net**, a machine at home. [`README.md`](README.md) is the front page for a visitor, [`ARCHITECTURE.md`](ARCHITECTURE.md) tells how each feature is built, [`DECISIONS.md`](DECISIONS.md) why, [`TRAPS.md`](TRAPS.md) what has gone wrong before, and [`deploy/README.md`](deploy/README.md) the steps on a host that need root, which are done on both hosts and need not be repeated.

---

## The one idea

**The site shows `var/ub.db`, and nothing else.** That file is built on this machine from its sibling repositories and shipped to its hosts, the VPS behind sigmaai.au first among them. Nothing updates by itself. When the index session commits a correction, the site carries it only after someone rebuilds and deploys. Until then, a paragraph can stand with nothing beside it while the index plainly cites it.

`/healthz` gives each commit the database was built from, and whether a source was dirty.

---

## Setup, once

Read What this machine needs besides, below, before the first command: `make venv` needs uv, every `make data` needs TeX Live 2026, and `make offline` needs Node 24.

The sources must be at the paths `sources.toml` gives, relative to this directory:

| key | path | read |
|---|---|---|
| `press` | `../urantia-uversa-press-claude` | from the working tree |
| `index` | `../index` | **at HEAD**, never the working tree |
| `ud` | `../ud` | at HEAD |
| `urantia-ru` | `../urantia-ru` | at HEAD |
| `uf-ru` | `../ubsite-data/uf/uf-rus-001-1997-1.5-html.zip` | the zip, as a file, held to its SHA-256: clone the Fellowship's private repository `ubsite-data` beside the others; its README says what it holds |

**The press's directory may be called anything.** A clone under another name, such as the repository's own, `urantia-uversa-press`, needs one line changed, the `path` of `[press]` in `sources.toml`, and nothing else. The index's `build_srt.py` names the press's directory in a constant of its own, and `build/oracle.py` links the press into the oracle's sandbox under that name, wherever the press is.

Then:

```
make venv          # .venv on the Python .python-version pins, made anew where it is another, from requirements-dev.txt (the site's pins, plus Playwright)
make sources       # the repositories a build reads, and the commits it would read
```

**The recordings are not needed to build.** `make data` reads their lists in `data/audio/` and looks at no directory, so a machine with none of them builds the same database and passes the gates and the tests (the proof is below). They are needed to hear them here, to work on them (the aligner, the compact copy), to deploy, and on every host: without them a ▶ finds nothing, the app answering 404 for each file.

Merritt Horn's recordings are at `/Audio/Urantia/Urantia-MH-Audio-DVD`, here **and on both hosts**, each of which serves them from that path. They are the Uversa Press DVD's MP3s, copied with the folder names lowercased. `sources.toml` names them under `[audio.mh]`. They are a master like the repos, and nothing writes to them.

So are Григорий Войнер's, the Russian reading of the translation `urantia-ru` (USGNY), at `/Audio/Urantia/Urantia-USGNY-RUS-Voyner`, 4.5 GB, under `[audio.voyner]`: a master too, in all three places, each copy held to `data/audio/voyner-files.tsv` by SHA-256. Most of its files are sent with an Info frame the database holds, the files themselves untouched, so a recording is served by the app and never straight from its directory.

**The recordings' compact copy, `var/audio/compact/mh/` and `var/audio/compact/voyner/`, is what the site sends, and `deploy.sh` ships it from here.** It is no source: `.venv/bin/python -m tools.audio.compact` makes it from the two masters, 5 minutes for `mh` and 12 for `voyner`, and needs `ffmpeg` with libopus. The tool writes `data/audio/<key>-compact.tsv` again, and another ffmpeg gives other bytes than the committed list names. So on a second machine fetch it from the recordings' release, which holds each file to its list: `.venv/bin/python -m tools.audio.fetch --into var/audio --only compact` (Listening, The recordings' release). The masters come the same way, with `--only master`, as `var/audio/masters/mh/` and `var/audio/masters/voyner/`, to be moved to the paths `sources.toml` gives: the tool writes into no reading's own directory. To make the compact copy again instead is to review the diff of the two lists, commit it, and publish a new release.

`.venv/bin/python -m tools.audio.check` says whether this machine's recordings and their compact copies are as the lists name them, by name and size. `deploy.sh` runs it before it builds, and stops where they are not.

Then build once, in this order: `make data`, `make embed-fetch`, the whole book's vectors as the next paragraph says, `make check`, `make offline`, `make test`.

**Search by meaning's vectors, `var/embed.db`, are made once on a machine that has none.** They are no source, but `make check` fails without them ("var/embed.db is missing"), and `/meaning` answers from them. `make embed-fetch` places the model in `var/embed/bge-m3/` (2.3 GB, from Hugging Face, by its revision and digests). Then, after a first `make data`, since the texts are read from `var/ub.db` and `var/bible.db`, embed the whole book: with a GPU, `make embed GPU=1`, four minutes on the 3090, in the environment `make embed-venv` makes. Without one, run `.venv/bin/python -m tools.embed.build --limit 60000`, about five hours on this machine's CPU, since a plain `make embed` refuses more than 2,000 new texts as the GPU's work. From then on `make embed` embeds only what a build changed, a minute at most.

**The British Study Edition (`../urantia-study-edition`) and the Russian Synodal Bible's edition (`../russian-synodal-bible`) are not needed.** No build, gate or test reads either, and a machine without them builds the site and passes `make check` and `make test`. What the build needs of the study edition's notes is in this repository, `data/study/origins.tsv`. Each is read only by research tools, run by hand on the machine that has it: `tools/study/draft.py N` drafts a paper's notes for review, and `tools/study/draft.py --check` holds that list to the edition. `python -m tools.kjv.convert --check` and `python -m tools.rsb.convert --check` hold `data/kjv/` and `data/rsb/` to their editions, to be run when a copy is corrected. To prove that nothing else reads them, once the setup above is done, run the four targets with every tree of both an empty directory to them. This writes nothing to any tree, and bubblewrap takes each tree by its full path, so the function names only a tree that is there. `tests/test_sources.py` holds the same by reading the code.

```
hide() {
    local t=()
    for d in ../urantia-study-edition ../urantia-study-edition-latest ../translation/urantia-study-edition ../russian-synodal-bible; do
        [ -d "$d" ] && t+=(--tmpfs "$(realpath "$d")")
    done
    bwrap --dev-bind / / "${t[@]}" -- "$@"
}
hide make data
hide make check
hide make test
hide make offline
```

The Bible needs none of them: `var/bible.db` is built from `data/kjv/`, `data/rsb/` and `data/bible.toml` alone (`make bible`, which `make data` runs where they have moved). `data/kjv/README.md` and `data/rsb/README.md` say what each copy was converted from. `./deploy/deploy.sh` ships `var/bible.db` beside `var/ub.db`, only where a host's is another.

**Matthew Block's charts are not needed either.** What the build reads of them is in this repository, `data/block/`: the list of his charts by address and SHA-256, and the map of the works that can be read in Tigran's library. The charts and the works themselves lie beside the lists on the machine where the notes are reviewed, ignored by git, and no build, gate or test needs them. `data/block/README.md` says where each is published. To prove it, run the four targets with that directory holding its committed files alone (`tests/test_block.py` then says which of its tests it skipped for want of a file):

```
rm -rf var/as-cloned
mkdir -p var/as-cloned
git ls-files -z data/block | xargs -0 cp --parents -t var/as-cloned
clone() { bwrap --dev-bind / / --bind "$PWD/var/as-cloned/data/block" "$PWD/data/block" -- "$@"; }
clone make data
clone make check
clone make test
clone make offline
```

**Nor are the recordings**, as said above. To prove it, run the four targets with no recording on the machine: the masters' directories gone, and `var/audio/` empty. The tests that fetch a recording through the app then say they were skipped, and `python -m tools.audio.check`, run the same way, fails with `audio-absent` and `audio-compact-absent`, as a deploy from such a machine would.

```
bare() { bwrap --dev-bind / / --tmpfs /Audio/Urantia --tmpfs "$PWD/var/audio" -- "$@"; }
bare make data
bare make check
bare make test
bare make offline
```

**Clones are enough** (GitHub issue 12). A clone of this repository, with clones of the five the table above names beside it, builds the site and passes its gates: no build, gate or test reads a file that no repository holds. To prove the whole of it at once, clone the six into an empty directory, the press under the name `sources.toml` gives it, and run the setup there from `make venv` on, with the recordings and the directory the working checkouts are in, here `~/bible`, each an empty directory to it. `make test` then says which tests it skipped: those that want a recording, a chart or a work of Matthew Block's, the full record of the library's map, or the visit counter's place database (`make geoip`). The database comes out the working checkout's, table for table, but for the time it was built and the path of the press's clone, which the table `edition` records.

```
mkdir ~/fresh
cd ~/fresh
git clone git@github.com:The-Urantia-Book-Fellowship/ubsite.git
git clone git@github.com:The-Urantia-Book-Fellowship/urantia-uversa-press.git urantia-uversa-press-claude
git clone git@github.com:The-Urantia-Book-Fellowship/index.git
git clone git@github.com:The-Urantia-Book-Fellowship/ubsite-data.git
git clone git@github.com:tigran123/ud.git
git clone git@github.com:tigran123/urantia-ru.git
cd ubsite
alone() { bwrap --dev-bind / / --tmpfs /Audio/Urantia --tmpfs "$(realpath ~/bible)" -- "$@"; }
alone make venv
alone make data
alone make embed-fetch
alone make embed GPU=1
alone make check
alone make offline
alone make test
```

### What this machine needs besides

Two programs outside the tree are needed by every build, and so by every deploy:

- **TeX Live 2026**, at `/usr/local/texlive/2026` (`[texlive]` in `sources.toml`). `make data` begins with `make vendor-check`, which holds `vendor/tex/hyphen.tex` and the other files copied from TeX Live to TeX Live's own, and fails without it. The press needs it anyway, to set the book.
- **Node 24**, on the `PATH` (24.16.0 here, installed with nvm). `make offline`'s gates run `offline-core.js` and SQLite's WebAssembly build in Node, as the service worker does. No other version has been tried.

**The Python is the patch `.python-version` pins**, 3.12.16 since 2026-12-18 (trap 107). A new patch is a commit: `.python-version` changed, `make venv`, which makes `.venv` anew, `make check` and `make test`, then published with a build, and each host takes it at its next install (`deploy/README.md`, uv and Python on a host). The environments in `~/Software/ml` are made of the pin by their targets, and not made again by a new one.

The rest are needed only by the tool named:

| program | here | for |
|---|---|---|
| uv | 0.14, at `~/.local/bin/uv` | `make venv`, `make lock`; it fetches the Python `.python-version` pins |
| `sqlite3`, `rsync` | 3.46, 3.5 | `./deploy/deploy.sh`; `sqlite3` also for the query in Updating the site, 0 |
| `bwrap` (bubblewrap) | 0.11 | the three proofs in Setup, once |
| Google Chrome (`/usr/bin/google-chrome`) | 159 | `make e2e` and every `tools/*_e2e.py` (Playwright, in `.venv`), `make cosmo-snapshot`, `tools/make_icons.py`, `tools/readme_shots.py` |
| ImageMagick 7 (`magick`) | 7.1 | `tools/make_icons.py` |
| `cwebp` (libwebp, the package `webp`) | 1.5.0 | `tools/make_art.py`, `tools/readme_shots.py` |
| `pdftotext`, `pdfinfo` (poppler-utils) | 26.01 | `tools/hyphen_print.py` |
| `ffmpeg` and `ffprobe` (ffmpeg, with libopus and libmp3lame) | 8.0 | `tools/audio/manifest.py`, `tools/audio/compact.py`, the alignment targets, `make tts` and `make tts-assemble` |

Nothing else a tool uses lives outside the tree but the environments in `~/Software/ml`, for the work on the GPU alone: the recordings' (`venv-align`, `make align-venv`), the AI voice's (`venv-tts`, `make tts-venv`, and `venv-vllm`, which no target makes: `tools/tts/higgs3.py`'s head says what it is), and `venv-embed`, the 3090's build of the runtime that embeds the whole book for Search by meaning (`make embed-venv`). `make embed-fetch` takes the model from Hugging Face's cache in `~/Software/ml/hf` where it is there. Since 2026-12-18 only `venv-align` and `venv-vllm` are there, with Whisper and the Higgs model, the trial of the AI reading having been made with them; the others are made by their targets when they are next needed. SQLite's WebAssembly release is fetched by URL and held to a digest, into `vendor/` by `make vendor-sync`. The hosts need none of this but uv and `rsync`, and `curl`, which `deploy.sh` runs there to ask `/healthz`: `deploy.sh` ships what was built here.

---

## Every command

`CLAUDE.md` §2 has the dozen used every day. This is all of them: `make help` lists the targets, and the tools run by hand have no target.

```
make venv           create .venv (uv) and sync requirements-dev.txt -- run this first
make lock           recompile requirements.txt and requirements-dev.txt from their .in files
make sources        the repositories a build reads and the revisions in use
make vendor-check   re-hash the vendored copies against upstream (fails with a diff)
make vendor-sync    adopt upstream changes into vendor/: a reviewed commit, never a build step (Updating the site, 1)
make bible          build var/bible.db, the KJV and the Synodal, from data/kjv/ and data/rsb/ alone  (~14 s)
make data           build var/ub.db          (~60 s; builds var/bible.db first where data/ has moved)
make check          every gate               (~8 s; rebuilds the oracles first)
make offline        the copy Work offline keeps -> var/offline/  (~4 min, ~2 min more for its gates; needs Node)
make e2e            make offline, then Work offline end to end in Chrome  (~2 min more)
make test           every test in tests/  (~1 min)
make paranoid       fingerprint every source tree, build, and prove nothing moved
make srt-snapshot   refetch the SRT Committee's page into data/srt/ (review the diff)
make cosmo-snapshot the chart of the personalities, from Alexander Alyuev's repository into data/cosmology/ (needs Chrome; review the diff)
make geoip          DB-IP City Lite -> var/geoip/, the visit counter's places (monthly; deploy ships it)
make clean          remove var/ub.db and the __pycache__ directories (make data makes it again)
make serve          the reader on 127.0.0.1:8130 (HOST=0.0.0.0 to reach it from a phone)
make serve-bg       the reader in the background, without --reload (start it again after a change to the Python); its pid in var/serve.pid and its output in var/serve.log
make accounts-prune this machine's copies of the hosts' accounts, var/accounts/user-*.db*, which deploy.sh takes at each deploy: those older than 28 days deleted, since Privacy promises it within 30 (make serve, make serve-bg and deploy.sh run it)
make stop           stop it (by pid, never by pattern: CLAUDE.md §6)
make ports          show anything this project has left listening on 8130

make embed-venv     ~/Software/ml/venv-embed, the 3090's runtime for make embed GPU=1, made anew each time
make embed-fetch    the model Search by meaning embeds with -> var/embed/bge-m3/, held to its digests
make embed          var/embed.db, its vectors, of what has changed since the last time, on the CPU  (a minute after an edit of the index; nothing where nothing moved)
make embed GPU=1    the same on the 3090, under ~/Software/ml/venv-embed (make embed-venv): the whole book, 4 min
.venv/bin/python -m tools.embed.build --limit 60000   the whole book on the CPU, where there is no GPU (~5 h)
.venv/bin/python -m tools.embed.bench [--ask "a question"]   the retrieval test -> var/embed/bench.md; or what one question finds, as text
.venv/bin/python tools/meaning_e2e.py     Search by meaning in Chrome (needs the model)

make align-venv         once: ~/Software/ml/venv-align, faster-whisper and its CUDA libraries
make align-transcribe   Whisper over a reading, 3090 only (~1.5 h, resumable); VOICE=voyner for the Russian (~2 h)
make align / align-repair   cut it at the paragraph -> data/audio/<key>.tsv (mh.tsv; VOICE=voyner, voyner.tsv); align-repair SHORT=1 re-hears the short units and headings too, NEAR="161:1.8" the start of one
make align-spotcheck    hear 300 paragraph starts: is each where the cuts say? (N=1500 for more, LISTS=1 for every list paragraph, REFS="2:5.5" for those alone)
.venv/bin/python -m tools.audio.manifest mh   a recording directory's list -> data/audio/<key>-files.tsv (only when the recordings have changed; review the diff)
.venv/bin/python -m tools.audio.compact [key]   the recordings' compact copy, Opus, from the masters -> var/audio/compact/<key>/ and data/audio/<key>-compact.tsv (resumable; 5 min for mh and 12 for voyner)
.venv/bin/python -m tools.audio.check [key]   this machine's recordings and their compact copies against the lists in data/audio/, by name and size (deploy.sh runs it before it builds; writes nothing)
make publish            build afresh, gate and test, and publish the build as a release of ubsite-data (~12 min; refuses a tree or a source that is not a pushed commit: Updating the site, Publishing a build)
.venv/bin/python -m tools.host check|status|install [NAME]|back   ON A HOST: install a published build there, or put back the one before (Updating the site, Installing a build on a host)
.venv/bin/python -m tools.builds list|manifest|fetch   the builds published; what lies in var/ as its manifest would say it; a build fetched under --into DIR, each file held to its manifest
.venv/bin/python -m tools.audio.packs [key]   this machine's recordings against the lists by SHA-256, and the packs they are published in against their own lists (85 s; --write writes those lists)
.venv/bin/python -m tools.audio.fetch --into DIR [--only master|compact] [key]   the recordings fetched from their release of ubsite-data, each file held to its list; never over a file, never into a reading's own directory
.venv/bin/python -m tools.audio.publish draft|upload|verify|publish   a release of recordings, made once: the draft, the packs sent, the draft held to the lists, published for good (Listening, The recordings' release)

make tts-venv           ~/Software/ml/venv-tts, for the listening test's candidate voices (Kokoro, torch)
make tts-bakeoff        the AI-voice listening test -> var/tts/bakeoff/
make tts-bakeoff-higgs3 0:0.1 in Higgs TTS 3, cloned from synthetic references (~/Software/ml/venv-vllm)
make tts-hear           Whisper listens back to the listening test's clips: did each voice say the words?
make tts ARGS="--papers 1,30,144"   a trial of those papers alone: its MP3s -> var/audio/ai/higgs3_mature/, where the whole book's go, its three lists -> var/tts/trial/; nothing in data/ is written
make tts                the whole book in the AI voice, 3090 only (~27 h, resumable): NOT before Tigran approves the trial (CLAUDE.md §10)
make tts-assemble       one MP3 per section from what has been made -> data/audio/ai*.tsv
.venv/bin/python -m tools.tts.sample OUT 1 30:1 30:2 144:3 144:5   sections of the trial as a listening page in OUT (its head says how)

.venv/bin/python tools/study/draft.py N   a paper's study notes drafted for review -> var/study/ (reads the study edition, as the next does: research tools, by hand)
.venv/bin/python tools/study/draft.py --check   data/study/origins.tsv is the study edition's notes and sources by origin, and nothing else (--origins writes it again -> var/study/)
.venv/bin/python -m tools.block.library [--write]   data/block/LIBRARY.tsv, the library's map the build reads, is the public lines of the full record, data/block/originals/LIBRARY.tsv (by hand, on the machine that has the record, after a line of it is added or changed)
.venv/bin/python tools/make_art.py        the home page's part pictures, from data/art/ -> ubsite/static/art/ (needs cwebp)
.venv/bin/python tools/make_icons.py      the tab's and the app's icons, from ubsite/static/favicon.svg, once for each host's colour (needs Chrome and ImageMagick)
.venv/bin/python tools/hyphen_print.py [BOOK.pdf]   every break the press's printed book makes must be one the site offers (Updating the site, 3)
.venv/bin/python tools/readme_shots.py    the pictures in README.md -> docs/img/ (needs cwebp; commit them with the change of design)
.venv/bin/python -m ubsite.account setup  a host's accounts: its var/state/account.toml (also list, grant, revoke, remove); on a host as the service's user, `sudo -u ubsite`
.venv/bin/python tools/account_e2e.py     signing in, end to end in Chrome against a stand-in for Google
.venv/bin/python tools/follow_e2e.py      what follows the account, two browsers side by side as two devices
.venv/bin/python tools/peer_e2e.py        one account at both addresses: the site twice on this machine, the second asking the first; --by-hand leaves the two running, localhost:8146 and :8147, to try in two browsers
.venv/bin/python -m ubsite.peer plan      what an exchange of the accounts with the site's other host would change, changing nothing (also setup, run, full, state, restored); on a host as the service's user, `sudo -u ubsite`
.venv/bin/python -m ubsite.account backup a host's accounts copied beside them, read back, old copies deleted: its timer's, nightly (deploy/ubsite-backup.timer)
.venv/bin/python -m ubsite.board list     the quiz's board on a host, as the service's user: each line with its account's number (also hide ID and show ID, which take a line off the board and put it back at both addresses)
.venv/bin/python -m ubsite.stats passwd   a NEW password for /stats on a host, as the service's user: it ends the one before there (Visits)
.venv/bin/python tools/passages/apply.py  the home page's passages: check a file of candidates, draft var/passages/review.md or add to it, rule it into data/passages.tsv
.venv/bin/python -m tools.kjv.convert --check   data/kjv/ is the study edition's KJV, its corrections and the witness's lines, and nothing else (reads the study edition: by hand, when the copy is corrected; no gate runs it)
.venv/bin/python -m tools.kjv.compare [--fetch] data/kjv/ beside the 1769 witness -> var/kjv/compare.txt; merge [--check] -> data/kjv/witness.tsv
.venv/bin/python -m tools.kjv.facsimile [--fetch]   where each gloss stands in the 1769 printing's facsimile -> var/kjv/marks-review.md (--fetch first, for its OCR)
.venv/bin/python -m tools.rsb.convert --check   data/rsb/ is Tigran's Synodal edition, its corrections, and nothing else (reads ../russian-synodal-bible: by hand, when the copy is corrected; no gate runs it)
.venv/bin/python -m tools.rsb.versify [--fetch|--check|--write]   SIL's versification composed against both copies -> var/rsb/review.md; --write -> data/rsb/versification.tsv
.venv/bin/python -m tools.uf.slips [--tsv]   what the Foundation's Russian release has wrong, as a report for the Foundation, printed: kept by hand in var/uf/ (a new release's candidates not yet read, and entries since mended, on stderr)
.venv/bin/python tools/<name>_e2e.py      one feature in Chrome under Playwright: ls tools/*_e2e.py tools/audio/seek_e2e.py lists them, and each head says what it drives and on which port
```

The browser tools are not gates. Each starts the app on a port of its own, except `tools/bible_e2e.py`, which wants `make serve` running. Some share a port, so run them one at a time. `make e2e` runs `tools/offline_e2e.py`.

---

## Updating the site

### 0. Is the live site behind?

```
curl -s https://ubsite.ddns.net/healthz
curl -s https://ubsite.sigmaai.au/healthz
make sources
```

Every deploy gives both hosts the same build, so the two should agree. If they do not, a deploy stopped partway. `/healthz` returns the full commit of each source the live database was built from:

```
{"ok":true,"paragraphs":14586,"built_at":"2026-12-09T22:47:41","text_version":9,"meaning":true,
 "sources":{"press":{"commit":"330f1a68…","dirty":false},
            "index":{"commit":"2b0dbe9b…","dirty":false}, …}}
```

`make sources` prints the commits a build would read now. If any differs, the site is behind.

What a build sees, and what it records:

- **The index and the translations are read at HEAD.** Uncommitted work in `../index` never reaches the site, by design: the index is edited in another session, and a build must not race an edit in progress. If a correction is missing, first check that it is *committed* there, with `git -C ../index log -1`.
- **Press is read from its working tree.** `make sources` marks it `+dirty` if a tracked file has uncommitted changes, or if `tex/` has an untracked file. An untracked directory elsewhere in press does not count. Do not deploy a dirty build: `/healthz` would say `"dirty":true`, and the commit alone could not reproduce it. `deploy.sh` refuses one, naming the files that make it dirty, unless given `--allow-dirty`, for when the build reads none of them. The index cannot be dirty, being read at a commit: its uncommitted reports and journal never count.
- **Push the source commits.** `/healthz` names them, and a commit nobody else can fetch cannot be built again. If a commit is on no remote branch as of the last fetch, `make data` warns `source-not-pushed`.

To ask whether one paragraph is cited in the database you have built:

```
sqlite3 var/ub.db "SELECT COUNT(*) FROM citation_target ct JOIN paragraph p
  ON p.id = ct.paragraph_id WHERE p.ref = '2:5.12' AND ct.precision = 'para'"
```

### 1. `make vendor-check`, and when it fails

Fifteen files are copied by value into `vendor/`, and their hashes are recorded in `vendor/UPSTREAM.lock` (`build/vendorlib.py` lists them):

- `latex_tokenizer.py`, `macros.py` and `normalize.py` from press's `tools/text-verify/`.
- `cite.py` and `xref.py` from the index.
- `hyphen.tex`, Knuth's hyphenation patterns, from TeX Live (`[texlive]` in `sources.toml`). It is "NOT TO BE CHANGED IN ANY WAY", so a difference there means `sources.toml` names the wrong TeX Live tree. Beside it, `hyph-ru.tex` and `hyph-grc.tex`, the patterns the Russian translations and a study note's Greek break by.
- `sqlite3.js` and `sqlite3.wasm`, SQLite's WebAssembly build, from a release zip that `sources.toml` names by its URL and SHA-256 (`[sqlite_wasm]`). A release cannot move, so `vendor-check` holds the two files to the lock, and the lock to the release `sources.toml` names, without the network. `vendor-sync` fetches the zip only when `sources.toml` names another. To adopt a new release, give its URL and SHA-256 there, then `make vendor-sync`.
- `Garamond-Math.otf`, the study notes' math, and `EBGaramond-Regular.otf` and `EBGaramond-Italic.otf`, the Cyrillic of the Russian, all from TeX Live, beside `hyphen.tex`.
- `SBL_grk.ttf` and `SBL_Hbrw.ttf`, the study notes' Greek and Hebrew, each a single file that `sources.toml` names by its address on SBL's fonts page and its SHA-256 (`[sbl_greek]`, `[sbl_hebrew]`), held as a release is. Their licence lets them be served only as published, so they are never subset.

`make data` runs `vendor-check` first. If upstream has moved, the build stops and prints a unified diff:

```
vendor: UPSTREAM MOVED  press:tools/text-verify/macros.py
--- vendor/press/macros.py
+++ …/urantia-uversa-press-claude/tools/text-verify/macros.py
+    "fill":          Spec(STRIP, note="infinite glue inside \\vspace*{\\fill} …"),
```

This is deliberate. Adopting upstream code is a reviewed commit, never a side effect of a build. Read the diff and decide:

| the change | what to do |
|---|---|
| a `note=` or a comment only | adopt; nothing in `build/` reads `Spec.note` |
| a new `STRIP`, `EMIT_TEXT`, `EMIT_ARG`, `EMIT_SUP`, `EMIT_ARG_ITALIC` or `STRUCTURAL` macro | adopt; `build/press_macros.py` translates these automatically |
| a new action name | adopt, then `make data` fails with "has no translation": add it to `_TRANSLATE` in `build/press_macros.py` |
| a change to a macro named in `OVERRIDES` (`textcolor`, `fnc`, `pc`, `pcman`, `ublistelem`, `bibdf`, `-`, `uvuf`) | think: our override hides upstream's change, which may be what is wanted, or may not. `uvuf`'s is meant to hide one change, `set_edition()`'s choice of reading, and no other: a change to its arguments must be followed here |
| anything in `cite.py` or `xref.py` | adopt, and expect `make check`'s citation and cross-reference counts to move; explain any change |

To adopt:

```
make vendor-sync          # copies all fifteen files and rewrites the lock
git diff vendor/          # only what you reviewed, plus the lock's commit fields
git commit -am 'vendor: adopt press macros.py at 3983645 (\fill, stripped)'
```

`-a` commits every tracked file that has changed: where other work is open in the tree, add `vendor/` alone and commit that. Keep the message form: `vendor: adopt <repo> <file> at <short sha> (<what changed>)`. See `git log -- vendor/` for examples.

### 2. `make data`

Builds `var/ub.db` in about 60 seconds. Two lines near the start say what it is reading:

```
reading press text, worktree at 3983645 ...
reading index at b12500f ...
```

The build writes `var/ub.db.tmp` and moves it into place only on success, so a failed build leaves the previous database untouched. Failures are loud by design. An unknown macro, an unparseable citation, or a source line that nothing claimed is a hard error, listed under `problems`. A macro that is new to the press TeX must first be taught to press's own `tools/text-verify/macros.py`, in the press repository and never from here, and then adopted as in step 1.

Near the end it says where the [text API](#the-text-api) stands: `unchanged at version N`, or, when anything a syncing site receives has changed, `version N+1: … records new or changed`. In that case it has appended the new version to `data/text/`, which must be committed with the change that made it (step 5).

### 3. `make embed`, `make check` and `make test`

```
make embed        # Search by meaning's vectors of what make data changed, on the CPU; a minute after an edit of the index
make check        # every gate, about 8 s, after rebuilding the oracles from the sources
make offline      # the copy Work offline keeps, and its gates, about 4 min and 2 more (needs Node)
make test         # unit tests, including the never-write-to-a-master guard, about 1 min
make paranoid     # optional: fingerprint every tree a build reads, build, prove nothing moved
```

`make embed` embeds only the texts that are new, and writes `var/embed.db` only where a unit has changed. Without it `make check` fails on "units that are not today's". Where more than 2,000 are new, which is a change to the recipe (`build/embed.py`) or to the whole text, it stops and names `make embed GPU=1`, the 3090's four minutes. `./deploy/deploy.sh` runs it itself.

When a gate fails because a source *legitimately* changed a number:

- **Hard counts** are in `QUERIES` in `build/checks/check_db.py`, and recorded again in `verify/expectations.toml` with `source_commit` and `measured_on`: papers, sections, paragraphs, red-letter and em spans, 1955 notes, chronology events, and the entries of each of Appendices B–F (the index's own `check_tex.py` asserts the same). Also the source's `\-` and the soft hyphens: these move whenever press edits `tex/urantia-hyphen-en.tex` or adds a `\-`. Before changing them, run `tools/hyphen_print.py` against a fresh build of the book, the Uversa Press's (`make` there, not `make EDITION=uf`, which it refuses): every printed break must still be offered. Change the number in both files, and add a comment naming the source commit and the reason. The comment on `436` in `check_db.py` is the model.
- **Index counts** (entries, citations, targets) are reported, not asserted, because the index is under daily editorial work.
- **The offline copy's counts** are in `verify/expectations.toml` `[offline]` alone, and `make offline` holds `pages`, `paths`, `spoken` and `chunks` to them exactly (`offline/check.py` `bands`). A revision of the index that adds or withdraws a headword, or gives one a reading path, moves `pages` and `paths`, and a new script or a longer letter of reading paths moves `chunks`: the gate fails with "pages: N, expected M" until the number is changed there, with a comment naming the commit and the reason, as the comments there do. The copy's sizes are bands, and so are `[embed]`'s counts of entries and notes.
- **The `tests/known-*-deltas.tsv` files** list the places where an oracle is wrong and we are right, and must match *exactly*. A new disagreement, or one that silently disappears, fails the gate. Decide it against the SRT HTML before changing the list.

### 4. Look at it

```
make serve        # http://127.0.0.1:8130, in the foreground; Ctrl-C to stop
```

Open the paragraph that prompted the update, for example `http://127.0.0.1:8130/2:5.12`, and check that `http://127.0.0.1:8130/healthz` names the commits `make sources` printed. To serve in the background, run `make serve-bg`, and stop it with `make stop`. **Never** use `pkill -f` (CLAUDE.md §6).

### 5. Commit

Commit anything that changed in this repository: the vendor adoption, a moved count, and above all a new text version in `data/text/`. `deploy.sh` refuses to ship while `data/text/` is uncommitted, because a version number a site has been sent must never be made again for other text. It refuses likewise while one of these is uncommitted: `data/study/`, `data/quiz/`, `data/cosmology/`, `data/kjv/`, `data/rsb/`, `data/bible.toml`, `data/block/` or `data/passages.tsv`, and while `data/passages.tsv` holds passages not yet ruled. It does not look at the rest of `data/`. `make data` appends a line to `data/slugs.tsv` for every new headword of the index, and that line is a permanent address: commit it with the revision of the index that made it. `git status` before a deploy is the only check of it, and of `data/audio/`, `data/srt/`, `data/translations.toml` and `data/units.toml`. `deploy.sh` rsyncs the working tree as it stands, and what runs on the hosts should be a commit. Then `git push`: the history is kept on GitHub, in the Fellowship's public repository `The-Urantia-Book-Fellowship/ubsite`.

A change a reader will notice also gets a line in `ChangeLog.md` under Unreleased, at the top of its heading, in the same commit: one plain sentence, under Added, Changed, Removed or Fixed. That line is what the site's What's new shows (see [Work offline](#work-offline)), dated by the commit. What matters only to someone who builds, deploys or reads the database goes under For developers, which What's new never shows. A new revision of the index or of the text is such a change: compare the database before and after (`ATTACH` the old one), and say what it changes for a reader, never the source's commit subjects.

A release is a tag on `main`. Put a heading `## [X.Y.Z] - YYYY-MM-DD` under `## [Unreleased]`, so that the entries above the next version heading become the release's, then commit, `git tag vX.Y.Z` and `git push --tags`. The numbering is explained at the top of `ChangeLog.md`, and `tests/test_changelog.py` holds every version to its tag.

### 6. Deploy

```
./deploy/deploy.sh               # rebuild + check here, ship code and database to every host, restart each
./deploy/deploy.sh sigmaai.au    # the same, to one host
./deploy/deploy.sh --no-data     # code only: no build, and the hosts' databases and offline copy stay as they are
./deploy/deploy.sh --audio       # also copy the AI voice first, after `make tts` changed it
./deploy/deploy.sh --allow-dirty # ship a database built from uncommitted press files, which it otherwise refuses
./deploy/deploy.sh --no-restart  # ship, do not restart: the first deploy to a host, between the two blocks of root steps
```

`--no-data` builds nothing and ships neither a database nor the offline copy. Every browser reads from its copy first while the copy is the site's build, so a change to a template, a script or a stylesheet shipped this way reaches no reader who holds the copy: ship those with a full deploy. `--no-data` is for what the server alone answers.

On a host the site runs as a user of its own, `ubsite`, which owns what the service writes, `var/state/`, and nothing else. The script logs in as the deploying user, who owns the code. Everything of the site's there is under `/home/ubsite/srv`: the tree, `app`, the staged copy beside it, `app.next`, and uv's Python and cache. `deploy/README.md` has the layout and the steps that need root.

The script does this, in this order, and stops at the first failure:

1. Holds this machine's recordings and their compact copies to the lists in `data/audio/`, by name and size (`python -m tools.audio.check`): the build looks at no recording, and the compact copies are shipped from here. Then builds once, here: `make data`, `make embed`, `make check` and `make offline` again, so a deploy never ships an unchecked database or offline copy. It refuses a database built from uncommitted press files (`python -m build dirty`, unless `--allow-dirty`), and the uncommitted masters under `data/` that step 5 names.
2. Asks of each host whether it is what the root steps make it: the user, the directories, the unit running as that user in the tree it deploys to. It stops with the block of `deploy/README.md`, The root steps, that is missing.
3. Copies each host's accounts, the quiz's board among them, to `var/accounts/` here, reads the copy back, and warns where the host has made no nightly copy of its own in the last two days (`deploy/README.md`, Backups).
4. Then, for each host in turn: where the host answers Search by meaning, stops unless the unit's `MemoryMax` allows 6G. It rsyncs the code to `<host>:/home/ubsite/srv/app.next`, beside the live tree, without `.git`, `.venv`, `var/`, `data/block/`, `docs/` or the Foundation's zips, nor any file git neither tracks nor ignores, such as a draft beside the code or an editor's swap file, nor this machine's plans (`.claude/`). A directory git ignores by the user's own rule is shipped unless the script names it, and so is an empty one, which git does not see (trap 82).
5. Copies `var/geoip/dbip-city-lite.mmdb` (the visit counter's places; see [Visits](#visits)), the AI voice with `--audio`, and the recordings' compact copy (`var/audio/compact/`, 1.85 GB the first time, nothing after). It checks that the host holds every recording the database serves, and every compact copy, at the path and size it records, readable by the user the service runs as. It runs `uv pip sync` in the host's venv against the requirements staged in `app.next`, the venv's interpreter being uv's own Python kept in `/home/ubsite/srv/python`, where the user the service runs as can run it.
6. Ships the offline copy, its chunks before the manifest that names them, pruning chunks that neither it nor the manifest before it names (see [Work offline](#work-offline)). Then `var/ub.db`, as `ub.db.new`, `mv`d into place, so a half-copied file is never the one being served, and after it `var/bible.db` and `var/embed.db` the same way, each only where the host's differs. To a host that answers Search by meaning it sends the model, 2.3 GB, once, each file checked against its digest there. Only then it copies the staged code into `/home/ubsite/srv/app`, on the host, the moment before the restart, and stops if anything in the tree is closed to the user that must read it.
7. Runs `sudo systemctl restart ubsite`. This is password-free: the sudoers drop-in from `deploy/README.md` (block B) allows `systemctl restart`, `start` and `stop` of `ubsite`, `systemctl start ubsite-peer`, and a command run as `ubsite`, and nothing else of root's.
8. Polls `/healthz` for up to three minutes, the time a host takes to load Search by meaning's model, a page being served from the first second. Where the host answers Search by meaning, it asks it a question and fails if no passage comes back. It prints the unit's status if `/healthz` never reports ok, and stops before the next host.

Last, it says how the exchange of accounts stands on each host (`python -m ubsite.peer state`), and warns where a host that asks has not reached the other for an hour.

Most of its time is the rebuild and the gates of its first step, timed in steps 2 and 3 above. The big copies to sigmaai.au go over the internet; a host at home has a fast link of its own (`van`'s is `vanf`). The script refuses to run on a host against its own live tree.

### 7. Verify live

```
curl -s https://ubsite.ddns.net/healthz      # ok:true, and the commits from `make sources`
curl -s https://ubsite.sigmaai.au/healthz    # the same
curl -s https://ubsite.ddns.net/2:5.12 | grep -c 'loses sight of love'
```

Then look at the page in a browser.

### Publishing a build

`make publish` builds afresh and publishes the build as a release of the Fellowship's private repository `ubsite-data`, which a host is to install for itself (GitHub issue 19). Until the hosts do, it stands beside a deploy and not in place of one: `deploy.sh` goes on shipping a build of its own.

A build is published whole and is locked from then on: `ub.db`, `bible.db`, `embed.db`, `offline.tar` (the offline copy's chunks and their manifest) and `manifest.json`, under a name made of the time its database was built, such as `build-20261217T115239`. The manifest says what the build is: this repository's commit, each source's, the schema's number, the text's version, the counts, and each file's size and SHA-256. The code is not in the release, since the manifest names its commit.

It refuses a build that nobody else could make again, before it builds and again on what was built:

- a tracked file that is not as committed, or a file not tracked in a directory the tree has files in (a draft at the top level is let be);
- a commit that is not on `origin/main`;
- passages not yet ruled;
- a source read from uncommitted files, or a source's commit that is not on its remote, as far as this machine's last fetch or push there knows: push the press and the index first;
- the Foundation's zip, where `ubsite-data` has not committed and pushed it.

A build that appends a text version to `data/text/` is made and not published: commit the version and run it again. Stopped while sending, it takes its draft up again. A name once published is never published again.

```
make publish                                         # about twelve minutes: data, embed, check, offline, test, then the release
.venv/bin/python -m tools.builds list                # the builds published, the newest first
.venv/bin/python -m tools.builds manifest            # what lies in var/ now, as its manifest would say it
.venv/bin/python -m tools.builds fetch --into DIR    # the latest build under DIR as it lies in a checkout, each file held to its manifest
```

**The schema's number** is in the manifest and in `/healthz`, which is ok only on a database of the number the code reads. It names the shape of `ub.db`, its tables and their columns. Adding, removing, renaming or retyping one moves the shape, and `make check` then fails until the number is raised in `build/db.py` and in `ubsite/app.py` and recorded with the new shape in `verify/expectations.toml`, under `[schema]`: the failing line gives the shape to record.

### Installing a build on a host

`python -m tools.host`, run on a host by the user who deploys there, installs a published build with nothing copied from any other machine: the build from the Fellowship's private repository, its code from this public one at the commit the build's manifest names (GitHub issue 19). It is run by hand; no timer runs it yet, and `deploy.sh` goes on working on the same host beside it.

```
cd /home/ubsite/srv/app
.venv/bin/python -m tools.host check             # is this a host as the root steps make one, and does its token read the store
.venv/bin/python -m tools.host status            # what is live, what is kept to switch back to, the latest build published
.venv/bin/python -m tools.host install           # the latest build; nothing to do where it is live already
.venv/bin/python -m tools.host install NAME      # that build, an older one too, as its release is named
.venv/bin/python -m tools.host back              # put back what was live before the last switch
```

On a host whose tree has no such script yet, or no tree at all, the same from any clone of this repository at a published build's commit, with the system's own `python3`. `deploy/README.md`, A host that installs for itself, has the token it needs, what it keeps on the host and how a snapshot is put back by hand.

What `install` does, stopping at the first thing that is not right:

1. Asks whether the host is what the root steps make it, without root, as `deploy.sh` does.
2. Lays the build out beside the live tree, under `/home/ubsite/srv/builds/`: the code, each file held to the manifest's SHA-256, a venv of its requirements. A file the host has already is linked and not fetched.
3. Starts the staged build on a spare port and holds its `/healthz` to the manifest. Holds the host's recordings to the new database by name and size, and fetches one that is missing from the recordings' release. Until here nothing of the live site has been touched, and a build refused leaves everything as it was.
4. Keeps what is live, in `/home/ubsite/srv/before/`, and switches in `deploy.sh`'s order: the accounts' backup, the offline copy's chunks, the venv, the copy's manifest, the databases, the code, the restart. It then holds `/healthz` to the manifest for three minutes, and asks Search by meaning a question where the host answers it.
5. Where the switch fails, puts back what was live, restarts, and holds `/healthz` to that.

It exits 0 where the build is live, or there was nothing to do; 1 where it refused or failed and the site is as it was; 2 where the site could not be put back, which a person must look at. A build whose switch failed on a host is not tried there again unless it is named.

---

## Work offline

Every browser keeps the whole site and reads from it first. `make offline` (`offline/`) builds that copy: it asks the app for every page it will hold, in-process, cuts each into the build's shell, which every page shares, and what is the page's own, and writes them as gzipped chunks named by their hashes into `var/offline/`, with `manifest.json` listing them. Each translation, and the Synodal, is a download of its own, listed apart in the manifest. Search runs in the browser on SQLite's own WebAssembly build (`vendor/sqlite-wasm/`), on databases cut from `ub.db`. How the copy and the worker (`ubsite/static/sw.js`) work is `ARCHITECTURE.md`, Work offline.

- **The gates** (`python -m offline check`, run by `make offline`) have Node run `offline-core.js` on the copy and hold every page it makes to the page the server sends, byte for byte: every stored page, every section's translations with every one kept (and with none, or one alone, the frame around what is kept), every section with all its paragraphs marked, the not-found pages and redirects, and every query in `tests/fixtures/offline-queries.txt` and in this machine's `var/state/visits.db`, in each list. Every link in every page must land.
- **A build that changes nothing in the copy must leave the manifest's `build` as it was**, and the `build` of each translation and of the Synodal (trap 29). `build` is a hash of what the copy holds, and a new one has every reader's browser update. After changing a template, build the database and the copy twice and compare those values, not the files: `made` is the time of the build and always differs, and `news` is not counted in `build`. Any change to `listen.js`, a comment's too, changes every paper's chunk (trap 51, `listen.js`'s address): before a deploy, compare the new manifest's chunks with the live `/offline/manifest.json`.
- **What's new** lists `ChangeLog.md`'s entries for readers, each dated by the commit that wrote its line, the 200 newest. `offline/news.py` writes them into the manifest as `news` when the copy is built, from git here, since the hosts have no `.git`. The news is not in the manifest's `build`, so a change to `ChangeLog.md` alone offers readers no update. The index's and the press's own commits are never listed: a new revision of either needs its own line (Updating the site, 5).
- **Install as an app.** `/manifest.webmanifest` and the icons let a browser install the site. `tools/make_icons.py` draws the icons, once for each host's colour: ubsite.ddns.net's book is burgundy and ubsite.sigmaai.au's blue. The manifest and the touch icon are answered by the host asked (`app.py SITES`), and so are never in the offline copy, which is one for both.
- **Listening offline** is in the browser's voice: each section's spoken text (`/speech/`) is in the copy, and offline `ub.js` picks one of the device's own voices. On Linux, Chrome has no voice of its own unless started with `--enable-speech-dispatcher`; Firefox uses speech-dispatcher. DevTools' Offline does not stop Chrome's Google voices, which the browser fetches itself, so it does not show what a reader offline hears.
- **To see it work**, end to end in Chrome: `make e2e`, which builds the copy and runs `tools/offline_e2e.py` under `.venv`, with Playwright driving the system's Chrome. It serves a scratch copy of `var/offline/` on port 8131, and its head lists what it tries. On this machine the dev server works too, at `http://localhost:8130`. A phone needs the HTTPS site, since a worker runs only in a secure context (trap 25). `tools/help_e2e.py` drives the tour the same way (`static/help.js`), on port 8133, `tools/runhead_e2e.py` the running head, on 8132, and `tools/play_e2e.py` a paragraph's ▶, the time beside it and the Contents' mark, on 8138.

---

## The EPUB

The EPUB is retired, and its target is gone from the `Makefile`: the last commit that builds it is the git tag `epub-last`.

---

## Listening

The build turns the recordings into the tables `audio_source`, `audio_file` and `audio_segment`, through `build/audio.py`, from checked-in files in `data/audio/` alone, never a recording itself, the same set for each human reading under its key: `mh` for Merritt Horn's, `voyner` for Григорий Войнер's Russian reading of USGNY. `sources.toml` `[audio.<key>]` says where each reading's files are, how they are named, which translation it reads and between which commits of it its text lies.

| file | what | made by |
|---|---|---|
| `mh-files.tsv` | every MP3, with its size, duration and SHA-256 | `.venv/bin/python -m tools.audio.manifest mh` |
| `mh-overrides.tsv` | the files that break the naming rule, and why (`voyner-overrides.tsv`: none) | by hand |
| `mh.tsv` | each paragraph's start and end in its file, and how much of it was heard | `make align` (`make align VOICE=voyner` for `voyner.tsv`, and so each alignment target) |
| `mh-unread.tsv` | paragraphs the recording does not contain (`voyner-unread.tsv`: all of 19:0 and 50:0, which no file reads) | by hand, from the review |
| `mh-low-match.tsv` | paragraphs where the reading and today's text differ (`voyner-low-match.tsv`: none) | by hand, from the review |
| `voyner-frames.tsv` | the files a player would take for shorter than they are, each with what its Info frame is made from and the SHA-256 of the file as sent (`build/mp3.py`); Merritt Horn's has none | the same run of `tools.audio.manifest` |
| `mh-compact.tsv` | the compact copy the site sends, Opus in WebM at 16 kbps (`voyner-compact.tsv`, 14): each copy's size, length and SHA-256, and its master's SHA-256; the copies themselves in `var/audio/compact/<key>/`, which `deploy.sh` ships | `.venv/bin/python -m tools.audio.compact mh` |

The alignment needs a GPU and runs on this machine only, in its own venv in `~/Software/ml` (never in `requirements.txt`). For Войнер's reading, give each target `VOICE=voyner`.

```
make align-venv          # once: faster-whisper and its CUDA libraries
make align-transcribe    # Whisper over all 121 hours on the 3090: about 1.5 h, resumable
make align               # match words to paragraphs, cut in the pauses: seconds
make align-repair        # re-hear, unbatched, what came out mostly unheard
make align               # again
less var/align/mh-review.tsv   # the paragraphs whose reading differs from the text
```

`make check` holds the differences to `mh-low-match.tsv` and `mh-unread.tsv` **exactly**. A text correction that makes the reading and the text diverge shows up there, and the gate fails until the paragraph is recorded. Use the 3090 alone: the 2080 Ti drives the display (trap 20).

The recordings do not change with the text, so none of this reruns after an ordinary correction. Rerun it only when paragraphs are added, removed or renumbered.

### The recordings' release

The recordings are published once, as a release of the Fellowship's private repository `ubsite-data`: `recordings-1`, which `sources.toml` names under each reading (`release`). A release holds no more than 1,000 files, so a paper's files go to a pack, a plain tar, for each reading's masters and for its compact copy: 788 packs, 13.3 GB. `data/audio/mh-packs.tsv` and `data/audio/voyner-packs.tsv` list them, each by its size and SHA-256. The lists of the files stay the authority: whoever unpacks a pack holds each file to them. No build reads any of this.

```
.venv/bin/python -m tools.audio.packs               # this machine's files to their lists by SHA-256, and each pack to its line: 85 s
.venv/bin/python -m tools.audio.fetch --into DIR    # fetch what DIR lacks, each file held to its list
```

`tools.audio.fetch` lays the masters out under `masters/` and the compact copies under `compact/` of the directory given, each in a directory of its reading's key, so that `--into var/audio --only compact` puts the compact copies where the site reads them. It takes `--only master` or `--only compact`, the readings' keys, and `--verify`, which reads every file that is there and holds it to its SHA-256 too. It needs a token that may read `ubsite-data`: `GH_TOKEN`, or this machine's `gh` login. It never writes over a file, and never into a reading's own directory.

**A release is made once and is never changed.** `ubsite-data` locks what it publishes (Release immutability, in the repository's settings on GitHub), so a reading made again, or a new one, is a new release under a new name. Name it in `sources.toml`, then:

```
.venv/bin/python -m tools.audio.packs --write       # the packs' lists; review the diff
.venv/bin/python -m tools.audio.publish draft       # a draft release, which only those who may write there can see
.venv/bin/python -m tools.audio.publish upload      # each pack made in memory and sent; stopped, run it again
.venv/bin/python -m tools.audio.publish verify      # the draft against the lists, by GitHub's own SHA-256 of each file
.venv/bin/python -m tools.audio.fetch --into var/proof    # every file back from the draft, held to its list
.venv/bin/python -m tools.audio.publish publish     # for good: its name is never used again
```

### Your browser's voice

Settings also offers the browser's own speech, the Web Speech API. Nothing is recorded or run for it: `listen.js` fetches a section's spoken text from `/speech/<paper>:<section>` (the `speech` table, which `make data` derives) and the browser reads it. How it sounds depends on the browser: Google's voices in desktop Chrome, Microsoft's in Edge, Apple's in Safari. On Linux, see Listening offline under [Work offline](#work-offline).

### The AI voice

The AI voice is made here, by Higgs TTS 3 (Boson AI) on the 3090, from the spoken text the build derives (`build/speech.py`, table `speech`). Every piece is checked and heard back by Whisper, and made again at another seed until it passes (`tools/tts/book.py`, `tools/tts/higgs3.py`, whose heads tell how). The pieces are joined into one MP3 per section under `var/audio/ai/`, which `deploy.sh --audio` copies to the hosts. Three files in `data/audio/` come out of it, to be checked in. Until the voice is made they do not exist, and `make data` warns `audio-ai-unmade`.

| file | what |
|---|---|
| `ai.tsv` | each paragraph's start and end in its section's file, and the SHA of the spoken text it was made from |
| `ai-files.tsv` | every MP3, with its size, duration and SHA-256 |
| `ai-unsettled.tsv` | pieces used although no try was heard exactly as written, with what Whisper heard instead |

**Do not start the whole-book run before Tigran approves the trial** of Papers 1, 30 and 144 (`CLAUDE.md` §10). A trial is `make tts ARGS="--papers 1,30,144"`. It writes the sections' MP3s to `var/audio/ai/higgs3_mature/`, beside where the whole book's will be, its three lists to `var/tts/trial/`, and nothing in `data/`.

```
make tts                 # make what is missing, then assemble: ~27 h for the whole book, resumable
make tts-assemble        # assemble only, from what has been made (no GPU)
```

**Unlike Merritt Horn's reading, the AI voice follows the text.** After a correction, `make check` fails with "an AI reading is of the spoken text as it is now": the voice would read words the page no longer says. `make tts` makes only the changed paragraphs, in minutes; then deploy with `--audio`. Every piece ever made is kept in `var/tts/chunks/`, so nothing is made twice.

Boson's licence requires its acknowledgment, "This audio was created with Boson AI's Higgs Audio", beside the audio. `sources.toml` carries it as the source's `credit`, and Settings and the player show it. The licence allows the name only as that acknowledgment, so the voice is called "AI voice".

---

## Visits

The site counts its visitors itself, server-side, into **`var/state/visits.db`** on each host, apart from `ub.db`, so that a deploy never touches it. No IP address is stored. `ARCHITECTURE.md`, Visits, tells how.

The numbers are on **`/stats`**, behind a password:

```
make geoip                                # DB-IP City Lite -> var/geoip/ (monthly; deploy ships it)
ssh sigmaai.au 'cd /home/ubsite/srv/app && sudo -u ubsite .venv/bin/python -m ubsite.stats passwd'   # makes a NEW password, prints it once, and ends the one before on this host
```

Run it only to set the password or to change it: it writes `var/state/stats.passwd` over, so the password before stops opening `/stats` on that host, and the other host keeps the old one until the file is copied to it.

Each host counts its own visitors, in its own `var/state/visits.db`, and has its own `/stats`. The two hosts have the same `stats.passwd`, a copy, so one password opens both. Without `var/state/stats.passwd`, `/stats` is a 404. On a host both are the files of the user the service runs as, so the command above is run as that user. The browser that logs in gets the cookie `ub_me=1`, and its own visits stop counting; the page has a link to count them again. `ubsite/stats.py`'s head says what counts as a visit and as a person's. `deploy/README.md`, Backups, says how to keep a copy of `visits.db`.

`UB_VISITS=off` turns the counter off; `make test` sets it.

---

## The 1955 readings and their reasons

Each 1955 reading's card gives the SRT Committee's decision and reasons, from the committee's page, which the Fellowship publishes at https://members.urantiabook.org/text-standardization-Urantia-Book. The card takes only its reasons from it, under its name: the page has errors of its own, and what 1955 printed is the press's to say (trap 21).

- **`data/srt/considerations.html`** is a snapshot of the page's two tables of entries, exactly as served, with a header naming the URL, when it was fetched and the page's SHA-256. `make data` reads only the snapshot, never the network.
- **`build/srt.py`** reads it into `srt_item` and pairs each 1955 note with the change it shows. An entry's reference is the Foundation's, mapped to ours through `uf_paragraph`.
- **`tests/known-srt-deltas.tsv`** lists, exactly, what does not pair one to one: the notes the page has no entry for, those whose entry is not "Adopted" though the text changed, entries labelled "Adopted" that no note pairs with, and the page's own slips, in its links and in quoting the 1955 text. A disagreement between the page and the press is settled by the 1955 printing itself, the Guardian plates in the press repo, never by the page alone.

To refresh it:

```
make srt-snapshot                       # fetches the page, keeps its two tables
git diff data/srt/                      # what the Fellowship changed
make data && make check                 # srt-undeclared / srt-declared-gone name what moved
```

Then update `tests/known-srt-deltas.tsv` and the SRT counts in `check_db.py` and `verify/expectations.toml`, and commit them all together.

## The chart of the personalities

`/cosmology` is drawn from the data of Alexander Alyuev's "Cosmology of Personalities in the Urantia Book", https://github.com/alyuev/UniverseGenealogy_UrantiaBook_2D. His repository, cloned beside the others (`sources.toml` `[cosmology]`), is a master and is never read by the build. The build reads `data/cosmology/chart.json`, a snapshot of it at a commit, with where each line runs, read out of his own page in Chrome. `data/cosmology/README.md` says what is in it and what the build holds it to. `deploy.sh` refuses to ship while `data/cosmology/` is uncommitted. To refresh it:

```
git -C ../UniverseGenealogy_UrantiaBook_2D pull
make cosmo-snapshot                     # needs Chrome; writes data/cosmology/chart.json
git diff data/cosmology/                # what he changed
make data && make check
.venv/bin/python tools/cosmo_e2e.py     # the page in Chrome
```

Then bring `verify/expectations.toml` `[cosmology]` to the new commit and its counts, which no gate does, add a line to `ChangeLog.md` described from the diff, and commit them together with `data/cosmology/` (`data/cosmology/README.md`, Refreshing it).

## The text API

**`/api/v1`** lets other sites keep their copies of the English text in step with this one, and **`/api`** documents it for them, with a client in Python. A site keeps the text version it was last sent, and asks `/api/v1/text?since=N`. It may also ask for a passage or a paper by reference, `/api/v1/paragraphs/101:4.2-7,5:1.3,61:4` and `/api/v1/papers/0,101-103`, with `?numbering=uf` to read the references as the Foundation numbers them. `ARCHITECTURE.md`, The text API, tells the records and the protocol, and `DECISIONS.md`, The text API and the licence, the terms.

- **`data/text/`** is the ledger of versions that `build/versions.py` appends to, checked in and append-only like `data/slugs.tsv`. A build that changes anything a site receives appends a version; one that changes nothing, which is almost every press commit, does not. The ledger is written only after the build passes, and `check_db` requires that it describes the database. Commit it with the change that made it: `deploy.sh` refuses to ship it uncommitted (Updating the site, 5).
- **`build/foundation.py`** gives every paragraph and section the Urantia Foundation's reference, `uf_ref`, beside ours, from the Foundation's own HTML (SRT v1.22, a zip in the press repo). The two numberings must differ exactly in the runs of `tests/known-uf-refs.tsv`, or the build fails.
- **Calls are counted apart from page views**, in `api_call` in `var/state/visits.db`. `/stats` lists each caller by its User-Agent, which `/api` asks every site to set to its own name.
- **nginx** rate-limits `/api/` per address, 40 a minute with a burst of 5 (`deploy/ubsite.nginx`). A syncing site needs one request a day. Every machine on this LAN shares one public address, and so one bucket.

---

## The short form

```
make sources                         # what a build would read
make vendor-check                    # fails? review the diff, make vendor-sync, commit
make data && make embed && make check && make offline && make test
make serve                           # look; Ctrl-C
git status                           # commit anything here first, data/ above all
./deploy/deploy.sh
curl -s https://ubsite.ddns.net/healthz https://ubsite.sigmaai.au/healthz
```

---

## If a deploy goes wrong

- **The code:** check out the previous commit here and run `./deploy/deploy.sh --no-data`. This puts back the server's code alone: the pages a browser reads from its copy are the build's before, until a full deploy.
- **The index:** because the index is read at a revision, a bad index commit can be stepped round. Set `rev = "<good sha>"` under `[index]` in `sources.toml`, deploy, and put `HEAD` back once the index is fixed.
- **The database** on the hosts is derived and is never backed up. Rebuilding is the restore.
- **What a host holds that no build makes again**, its `var/state/`: `deploy/README.md`, Backups, says how each file is kept and put back.

---

## Towards automation

- `make sources` against `/healthz` is the whole "is the site behind?" test, so a scheduled job can ask it without a person.
- The build must run on this machine: the hosts have no sources and need none.
- A changed vendored file stops the build **on purpose**. An automated update should stop there, report the diff, and wait for a person, rather than run `vendor-sync` itself.
