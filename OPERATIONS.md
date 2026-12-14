# Operating ubsite

How to set the project up, bring the site up to date when its sources change, and deploy it. The site is live at **https://ubsite.sigmaai.au**, the main site, and at **https://ubsite.ddns.net**, a machine at home.

For how it is built, read [`ARCHITECTURE.md`](ARCHITECTURE.md), and for why, [`DECISIONS.md`](DECISIONS.md); [`CLAUDE.md`](CLAUDE.md) is where to start, with the rules and the traps. The one-time root setup on each host (the unit, the certificate, nginx, sudoers) is in [`deploy/README.md`](deploy/README.md). It is done on both and need not be repeated.

---

## The one idea

**The site shows `var/ub.db`, and nothing else.** That file is built on this machine from its sibling repositories and shipped to its hosts, the VPS behind sigmaai.au first among them. Nothing updates by itself. When the index session commits a correction, the site carries it only after someone rebuilds and deploys. Until then, a paragraph can stand with nothing beside it while the index plainly cites it.

`/healthz` gives each commit the database was built from, and whether a source was dirty (the footer gave their dates until 2026-10-18).

Hover over either date for the full commit ID. Each date links to its commit on GitHub, at the `url` that `sources.toml` gives each repository. Both repositories are **private**: a link opens for members of The-Urantia-Book-Fellowship who are signed in, and is GitHub's 404 page for everyone else. That is a decision on the record, not an oversight. Delete a `url` and rebuild to drop its link.

---

## Setup, once

The source repositories must be at the paths `sources.toml` gives, relative to this directory (the translations', `ud` and `urantia-ru`, with them):

| key | path | read |
|---|---|---|
| `press` | `../urantia-uversa-press-claude` | from the working tree |
| `index` | `../index` | **at HEAD**, never the working tree |

**The press's directory may be called anything.** Here it is `urantia-uversa-press-claude`; the repository on GitHub is `urantia-uversa-press`, and a clone under that name, or any other, needs one line changed, the `path` of `[press]` in `sources.toml`, and nothing else (since 2026-12-09). The one place that depended on the name was the oracle of the plain text: the index's `build_srt.py` reads the press at `../urantia-uversa-press-claude/tex`, a constant of its own, and `build/oracle.py` now links the press into its sandbox under the name that constant gives, read from the script, wherever the press is and whatever it is called.

**The British Study Edition (`../urantia-study-edition`) and the Russian Synodal Bible's edition (`../russian-synodal-bible`) are not needed** (since 2026-12-09, GitHub issue 12): no build, gate or test reads either, and a machine without them builds the site and passes `make check` and `make test`. What the build needs of the study edition's notes is in this repository, `data/study/origins.tsv`. Each is read only by research tools, run by hand on the machine that has it: `tools/study/draft.py N` drafts a paper's notes for review, and `tools/study/draft.py --check` holds that list to the edition; `python -m tools.kjv.convert --check` and `python -m tools.rsb.convert --check` hold `data/kjv/` and `data/rsb/` to their editions, to be run when a copy is corrected. To prove that nothing else reads them, run the four targets with every tree of both an empty directory to them, which writes nothing to any (bubblewrap, which takes each tree by its full path, and only a tree that is there; `tests/test_sources.py` holds the same by reading the code):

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

The Bible needs none of them: `var/bible.db` is built from `data/kjv/`, `data/rsb/` and `data/bible.toml` alone (`make bible`, which `make data` runs where they have moved), the study edition's KJV and Tigran's Russian Synodal edition each converted once on 2026-11-21 (`data/kjv/README.md`, `data/rsb/README.md`). `./deploy/deploy.sh` ships it beside `var/ub.db`, only where a host's is another.

**Matthew Block's charts are not needed either** (since 2026-12-09, GitHub issue 12). What the build reads of them is in this repository, `data/block/`: the list of his charts by address and SHA-256, which the reviewed papers' notes are held to, and the map of the works that can be read in Tigran's library, whose pages the Bibliography links. The charts and the works themselves lie beside the lists on the machine where the notes are reviewed, ignored by git, and no build, gate or test needs them: `data/block/README.md` says where each is published. To prove it, run the four targets with that directory holding its committed files alone (`tests/test_block.py` then says which of its tests it skipped for want of a file):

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

Then:

```
make venv          # .venv on the pinned Python 3.12, from requirements-dev.txt (the site's pins, plus Playwright)
make sources       # the repositories a build reads, and the commits it would read
```

Merritt Horn's recordings must be at `/Audio/Urantia/Urantia-MH-Audio-DVD`, here **and on both hosts**: the build lists them, and each host serves them from that path. They are the Uversa Press DVD's MP3s (128 kbps stereo), copied once with the folder names lowercased. `/Audio/Urantia/Urantia-MH-Audio` is a 32 kbps transcode of the same recordings and is not used. `sources.toml` names it under `[audio.mh]`. They are a master like the repos, and nothing writes to them.

So must Григорий Войнер's, the Russian reading of the translation `urantia-ru` (USGNY), at `/Audio/Urantia/Urantia-USGNY-RUS-Voyner`, 4.5 GB, under `[audio.voyner]` (since 2026-11-12): a master too, in all three places, each copy held to `data/audio/voyner-files.tsv` by SHA-256. Most of its files are sent with an Info frame the database holds, the files themselves untouched, so a recording is served by the app and never straight from its directory.

**Search by meaning's vectors, `var/embed.db`, are made once on a machine that has none.** They are no source, but `make check` fails without them ("var/embed.db is missing"), and `/meaning` answers from them. `make embed-fetch` places the model in `var/embed/bge-m3/` (2.3 GB, from Hugging Face, by its revision and digests), and then the whole book is embedded, 52,519 texts: with a GPU, `make embed GPU=1`, four minutes on the 3090, in the environment `make embed-venv` makes; without one, `.venv/bin/python -m tools.embed.build --limit 60000`, about five hours on this machine's CPU, since a plain `make embed` refuses more than 2,000 new texts as the GPU's work. From then on `make embed` embeds only what a build changed, a minute at most.

### What this machine needs besides

Two programs outside the tree are needed by every build, and so by every deploy:

- **TeX Live 2026**, at `/usr/local/texlive/2026` (`[texlive]` in `sources.toml`). `make data` begins with `make vendor-check`, which holds `vendor/tex/hyphen.tex` to TeX Live's `hyphen.tex` and fails without it. The press needs it anyway, to set the book.
- **Node 24**, on the `PATH` (24.16.0 here, installed with nvm). `make offline`'s gates run `offline-core.js` and SQLite's WebAssembly build in Node, as the service worker does. No other version has been tried.

The rest are needed only by the tool named:

| program | here | for |
|---|---|---|
| uv | 0.11 | `make venv`, `make lock` |
| Google Chrome (`/usr/bin/google-chrome`) | 155 | `make e2e` (Playwright, in `.venv`), `tools/make_icons.py` |
| ImageMagick 7 (`magick`) | 7.1 | `tools/make_icons.py` |
| `cwebp` (libwebp, the package `webp`) | 1.5.0 | `tools/make_art.py` |
| `pdftotext`, `pdfinfo` (poppler-utils) | 26.01 | `tools/hyphen_print.py` |
| `ffprobe` (ffmpeg) | 8.0 | `tools/audio/manifest.py` |

Nothing else a tool uses lives outside the tree, but the environments in `~/Software/ml`: the audio work's ([Listening](#listening)), and `venv-embed`, the 3090's build of the runtime that embeds the whole book for Search by meaning (`make embed-venv`; `make embed GPU=1`). The model itself, 2.3 GB, is named in `sources.toml` `[embed]` by revision and digest and placed in `var/embed/bge-m3/` by `make embed-fetch`, from Hugging Face's cache in `~/Software/ml/hf` where it is there. SQLite's WebAssembly release is fetched by URL and held to a digest, into `vendor/` by `make vendor-sync`. The hosts need none of this but uv: `deploy.sh` ships what was built here.

---

## Every command

`CLAUDE.md` §2 has the dozen used every day. This is all of them: `make help` lists the targets, and the tools run by hand have no target.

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
make test           every test in tests/  (~1 min)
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

---

## Updating the site

### 0. Is the live site behind?

```
curl -s https://ubsite.ddns.net/healthz
curl -s https://ubsite.sigmaai.au/healthz
make sources
```

Every deploy gives both hosts the same build, so the two should agree; if they do not, a deploy stopped partway. `/healthz` returns the full commit of each source the live database was built from:

```
{"ok":true,"paragraphs":14586,"built_at":"2026-10-06T14:28:35",
 "sources":{"press":{"commit":"39836454…","dirty":false},
            "index":{"commit":"b12500f4…","dirty":false}}}
```

`make sources` prints the commits a build would read now. If either differs, the site is behind.

Two rules decide what a build sees:

- **The index is read at HEAD.** Uncommitted work in `../index` never reaches the site, by design: the index is edited in another session, and a build must not race an edit in progress. If a correction is missing, first check that it is *committed* there, with `git -C ../index log -1`.
- **Press is read from its working tree.** `make sources` marks it `+dirty` if a tracked file has uncommitted changes, or if `tex/` has an untracked file. An untracked directory elsewhere in press does not count. Do not deploy a dirty build: `/healthz` would say `"dirty":true`, and the commit alone could not reproduce it. `deploy.sh` refuses one, naming the files that make it dirty, unless given `--allow-dirty` (2026-10-18), for when the build reads none of them; the footer said `dirty` until then. The index cannot be dirty, being read at a commit: its uncommitted reports and journal never count.
- **Push the source commits.** `/healthz` names them, and a commit nobody else can fetch cannot be built again. If a commit is on no remote branch as of the last fetch, `make data` warns `source-not-pushed`.

To ask whether one paragraph is cited in the database you have built:

```
sqlite3 var/ub.db "SELECT COUNT(*) FROM citation_target ct JOIN paragraph p
  ON p.id = ct.paragraph_id WHERE p.ref = '2:5.12' AND ct.precision = 'para'"
```

### 1. `make vendor-check`, and when it fails

Eleven files are copied by value into `vendor/`, and their hashes are recorded in `vendor/UPSTREAM.lock`:

- `latex_tokenizer.py`, `macros.py` and `normalize.py` from press's `tools/text-verify/`;
- `cite.py` and `xref.py` from the index;
- `hyphen.tex`, Knuth's hyphenation patterns, from TeX Live (`[texlive]` in `sources.toml`). It is "NOT TO BE CHANGED IN ANY WAY", so a difference there means `sources.toml` names the wrong TeX Live tree.
- `sqlite3.js` and `sqlite3.wasm`, SQLite's WebAssembly build, from a release zip that `sources.toml` names by its URL and SHA-256 (`[sqlite_wasm]`). A release cannot move, so `vendor-check` holds the two files to the lock, and the lock to the release `sources.toml` names, without the network; `vendor-sync` fetches the zip only when `sources.toml` names another. To adopt a new release, give its URL and SHA-256 there, then `make vendor-sync`.
- `Garamond-Math.otf`, the study notes' math, from TeX Live, beside `hyphen.tex`.
- `SBL_grk.ttf` and `SBL_Hbrw.ttf`, the study notes' Greek and Hebrew, each a single file that `sources.toml` names by its address on SBL's fonts page and its SHA-256 (`[sbl_greek]`, `[sbl_hebrew]`), held as a release is. Not OFL: their licence lets them be served only as published, so they are never subset.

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
make vendor-sync          # copies all eleven files and rewrites the lock
git diff vendor/          # only what you reviewed, plus the lock's commit fields
git commit -am 'vendor: adopt press macros.py at 3983645 (\fill, stripped)'
```

Keep the message form: `vendor: adopt <repo> <file> at <short sha> (<what changed>)`. See `git log -- vendor/` for examples.

### 2. `make data`

Builds `var/ub.db` in about 20 seconds. The first two lines say what it is reading:

```
reading press text, worktree at 3983645 ...
reading index at b12500f ...
```

The build writes `var/ub.db.tmp` and moves it into place only on success, so a failed build leaves the previous database untouched. Failures are loud by design. An unknown macro, an unparseable citation, or a source line that nothing claimed is a hard error, listed under `problems`. A macro that is new to the press TeX must first be taught to press's own `tools/text-verify/macros.py`, and then adopted as in step 1.

Near the end it says where the [text API](#the-text-api) stands: `unchanged at version N`, or, when anything a syncing site receives has changed, `version N+1: … records new or changed`. In that case it has appended the new version to `data/text/`, which must be committed with the change that made it (step 5).

### 3. `make embed`, `make check` and `make test`

```
make embed        # Search by meaning's vectors of what make data changed, on the CPU; a minute after an edit of the index
make check        # every gate, about 8 s, after rebuilding the oracles from the sources
make offline      # the copy Work offline keeps, and its gates, about 45 s (needs Node)
make test         # unit tests, including the never-write-to-a-master guard
make paranoid     # optional: fingerprint every tree a build reads, build, prove nothing moved
```

`make embed` embeds only the texts that are new, and writes `var/embed.db` only where a unit has changed; without it `make check` fails on "units that are not today's". Where more than 2,000 are new, which is a change to the recipe (`build/embed.py`) or to the whole text, it stops and names `make embed GPU=1`, the 3090's four minutes. `./deploy/deploy.sh` runs it itself.

When a gate fails because a source *legitimately* changed a number:

- **Hard counts** are in `QUERIES` in `build/checks/check_db.py`: papers, sections, paragraphs, red-letter and em spans, 1955 notes, chronology events, and the entries of each of Appendices B–F (the index's own `check_tex.py` asserts the same). Also the source's `\-` and the soft hyphens: these move whenever press edits `tex/urantia-hyphen-en.tex` or adds a `\-`. Before changing them, run `tools/hyphen_print.py` against a fresh build of the book, the Uversa Press's (`make` there, not `make EDITION=uf`, which it refuses): every printed break must still be offered. Change the number, and add a comment naming the source commit and the reason. The `436` there is the model: index `6cd4d19` dropped one chronology event by ruling.
- **Index counts** (entries, citations, targets) are reported, not asserted, because the index is under daily editorial work.
- **The `tests/known-*-deltas.tsv` files** list the places where an oracle is wrong and we are right, and must match *exactly*. A new disagreement, or one that silently disappears, fails the gate. Decide it against the SRT HTML before changing the list.

### 4. Look at it

```
make serve        # http://127.0.0.1:8130, in the foreground; Ctrl-C to stop
```

Open the paragraph that prompted the update, for example `http://127.0.0.1:8130/2:5.12`, and check that `http://127.0.0.1:8130/healthz` names the commits `make sources` printed. To serve in the background, run `make serve-bg`, and stop it with `make stop`. **Never** use `pkill -f` (see CLAUDE.md §6).

### 5. Commit

Commit anything that changed in this repository: the vendor adoption, a moved count, and above all a new text version in `data/text/`. `deploy.sh` refuses to ship while `data/text/` is uncommitted, because a version number a site has been sent must never be made again for other text. `deploy.sh` rsyncs the working tree as it stands, and what runs on the hosts should be a commit. Then `git push`: the history is kept on GitHub, in the Fellowship's private repository `The-Urantia-Book-Fellowship/ubsite`.

A change a reader will notice also gets a line in `ChangeLog.md` under Unreleased, in the same commit: one plain sentence, under Added, Changed, Removed or Fixed. That line is what the site's What's new shows (see [Work offline](#work-offline)), dated by the commit. What matters only to someone who builds, deploys or reads the database goes under For developers, which What's new never shows. A new revision of the index or of the text is such a change: compare the database before and after (`ATTACH` the old one), and say what it changes for a reader, never the source's commit subjects.

A release is a tag on `main`. Put a heading `## [X.Y.Z] - YYYY-MM-DD` under `## [Unreleased]`, so that the entries above the next version heading become the release's, then commit, `git tag vX.Y.Z` and `git push --tags`. The numbering is explained at the top of `ChangeLog.md`, and `tests/test_changelog.py` holds every version to its tag.

### 6. Deploy

```
./deploy/deploy.sh               # rebuild + check here, ship code and database to every host, restart each
./deploy/deploy.sh sigmaai.au    # the same, to one host
./deploy/deploy.sh --no-data     # code or templates only; leave the hosts' databases alone
./deploy/deploy.sh --audio       # also copy the AI voice first, after `make tts` changed it
./deploy/deploy.sh --allow-dirty # ship a database built from uncommitted press files, which it otherwise refuses
```

On a host the site runs as a user of its own, `ubsite`, which owns what the service writes, `var/state/`, and nothing else (since 2026-11-29); the script logs in as the deploying user, who owns the code. Everything of the site's there is under `/home/ubsite/srv`: the tree, `app`, the staged copy beside it, `app.next`, and uv's Python and cache. `deploy/README.md` has the layout and the steps that need root.

The script builds once, asks of each host whether it is what those root steps make it (the user, the directories, the unit running as that user in the tree it deploys to), copies the quiz's board and the accounts off it, and then does the rest for each host in turn, stopping at the first that fails:

1. runs `make data`, `make check` and `make offline` again, so a deploy never ships an unchecked database or offline copy, refuses a database built from uncommitted press files (`python -m build dirty`, unless `--allow-dirty`), copies the recordings' compact copy (`var/audio/compact/`, 1.85 GB the first time, nothing after) and checks that the host holds every recording the database serves, and every compact copy, at the path and size it records;
2. rsyncs the code to `<host>:/home/ubsite/srv/app.next`, beside the live tree, without `.git`, `.venv`, `var/` or `export/`, nor any file git neither tracks nor ignores, such as a draft beside the code or an editor's swap file, nor this machine's plans (`.claude/`);
3. copies `var/geoip/dbip-city-lite.mmdb` when `make geoip` has changed it (the visit counter's places; see [Visits](#visits)), and runs `uv pip sync` in the host's venv against the requirements staged in `app.next`, the venv's interpreter being uv's own Python kept in `/home/ubsite/srv/python`, where the user the service runs as can run it;
4. ships the offline copy, its chunks before the manifest that names them, pruning chunks that neither it nor the manifest before it names (see [Work offline](#work-offline)); then `var/ub.db`, last, as `ub.db.new`, `mv`d into place, so a half-copied file is never the one being served; and only then copies the staged code into `/home/ubsite/srv/app`, on the host, the moment before the restart (since 2026-11-09: until then the code went live first, and the old process drew the new templates for as long as the rest took), and stops if anything in the tree is closed to the user that must read it;
5. runs `sudo systemctl restart ubsite`. This is password-free: the sudoers drop-in from `deploy/README.md` (block B) allows that, and a command run as `ubsite`, and nothing else;
6. polls `/healthz` for up to three minutes, which is for Search by meaning's model to be loaded, a page being served from the first second, and prints the unit's status if it never reports ok. (A minute until 2026-12-02: the VPS took longer one night, after a large copy, and the deploy stopped before the next host.)

It takes about a minute and a half, mostly the rebuild and the gates. The big copies to sigmaai.au go over the internet; a host at home has a fast link of its own (`van`'s is `vanf`). The script refuses to run on a host against its own live tree.

### 7. Verify live

```
curl -s https://ubsite.ddns.net/healthz      # ok:true, and the commits from `make sources`
curl -s https://ubsite.sigmaai.au/healthz    # the same
curl -s https://ubsite.ddns.net/2:5.12 | grep -c 'loses sight of love'
```

Then look at the page in a browser.

---

## Work offline

Every browser keeps the whole site and reads from it, with a connection or without (since 2026-11-10): the copy, "Base" in Settings' Offline tab, downloads by itself on a first visit, 48 MB, and the worker answers from it first while it is the site's build, so the server is not asked for a page the copy holds. Until then it was a reader's choice: a tick in that tab from 2026-10-30 ("Offline copy" until 2026-11-04), the cloud's menu from 2026-10-14, and a switch in Settings, "Read offline", before that. The cloud at the header's corner always says whether the page is online or offline, whether a copy is kept, and whether it is out of date, and a tap on it opens that tab. There is no offline mode to turn on or off: the copy answers while it is current, the server while it is not or for what it lacks, and it stays through both. It holds the book with its margin index and 1955 readings, every concept page and every headword's reading path in both orders, the appendices and the lists, search, and the text your browser's voice reads, so that listening works offline in that voice; and, since 2026-11-04, the recordings a reader chooses to keep, a paper, a part or a voice at a time, under "Recordings" in the same tab and from the ↓ in the player's bar, each verified and kept apart from the copy (Merritt Horn's whole reading is 864 MB, in the compact copy every browser but an old Safari is sent since 2026-11-22; 6.98 GB as MP3s). 44 MB to download, kept as it came, gzipped; unpacked it would be 191 MB, 132 of them the reading paths (2026-10-14).

- **The copy is the site's own pages.** `make offline` (`offline/`) asks the app for every page it will hold, in-process, cuts each into the build's shell, which every page shares, and what is the page's own, and writes them as gzipped chunks named by their hashes into `var/offline/`, with `manifest.json` listing them. A section's left rail is kept once for its paper. The reading paths go in chunks of about a megabyte, a letter of the index at a time, and Jesus's in one of its own.
- **The worker** (`ubsite/static/sw.js`) is registered by every page where one can run, and fetches the copy with nothing tapped, in every browser, saving data or not. While the copy is the site's build, which it asks at most once an hour, and the browser says it is online, the copy answers first, the server's page byte for byte, and the visit is not counted. Otherwise it goes to the network first, and the copy answers when the network fails, takes over 4 s, or the server answers 5xx, marking the page as its own. A section's translations and a search are the copy's only where it keeps every translation the reader shows. `ubsite/static/offline-core.js` joins the pages again and runs search. The browser keeps each chunk gzipped and unpacks it when it is read; a copy kept before 2026-10-14 was unpacked, and an update packs it again rather than fetch it.
- **Listening offline** is in the browser's voice: each section's spoken text (`/speech/`) is in the copy, and offline `ub.js` picks one of the device's own voices, since Chrome's Google voices and Edge's Natural ones are spoken by a server. Offline, with a recording chosen, it plays if its paper is kept, and otherwise the bar says where it is kept, beside its voice menu: the voice Settings names is never swapped for another. On Linux, Chrome has no voice of its own unless started with `--enable-speech-dispatcher`; Firefox uses speech-dispatcher. DevTools' Offline does not stop Chrome's Google voices, which the browser fetches itself.
- **The translations** beside the text are each a download of their own (2026-10-26), chosen in Settings' Offline tab, which lists them with their sizes once a copy is kept: a tick downloads one at once, into the copy's own cache, and an untick lets it go, offline too, asking first (2026-11-10). What the copy keeps is the worker's, not a setting, so ↺ never removes one. A section's fragment, `/tr/<paper>:<section>`, holds every translation it has, so the copy keeps each translation's share of each section apart, its headings and its paragraphs, twenty papers to a chunk, and the manifest lists them apart, under `translations`, each with a `build` of its own; offline the worker joins the shares of those kept inside the fragment's frame. A kept translation is updated with the copy, and a revision of one puts the copy out of date only for a reader who keeps it. Offline, a fold says which of those ticked is not kept. 0.7 MB for Урантийские документы and 3.2 MB for Книга Урантии (2026-10-26).
- **Search** runs on SQLite's own WebAssembly build (`vendor/sqlite-wasm/`), on two databases cut from `ub.db`, the text's and the index's, with the same FTS5 tables, tokenizer and queries as `app.py`.
- **The gates** (`python -m offline check`, run by `make offline`) have Node run `offline-core.js` on the copy and hold every page it makes to the page the server sends, byte for byte: all 10,283 stored pages, every section's translations with every one kept (and with none, or one alone, the frame around what is kept), every section with all its paragraphs marked, the not-found pages and redirects, and every query in `tests/fixtures/offline-queries.txt` and in this machine's `var/visits.db`, in each list. Every link in every page must land.
- **Stale copies.** The manifest's `build` is a hash of what the copy holds, so it moves only when something in the copy does. While online, the worker asks for the manifest at most once an hour, whenever the Offline tab opens, and since 2026-12-05 as a page opens or comes into view where the site was last heard more than five minutes ago (`offline.js heardLately`); when it differs, the copy is updated by itself (below), the cloud showing the flame's dot until it is, or while it cannot be: then the tab says the copy is from such a date, and offers the update with what it costs ("Update now (0.1 MB)"). Until 2026-10-30 the reader always tapped it (Tigran, 2026-10-13), in the cloud's menu; until 2026-10-14 a line under the header said so too. The update fetches only the chunks whose hashes are new, carrying over any this browser holds in any copy, checks each, and becomes the copy only when it is whole; one that fails leaves the copy before it, and says why, in the tab. Before it fetches anything, Update now asks the browser for the site's worker and waits for a new one to take over, so that the worker and the copy arrive together; once the copy is in, it reloads the page, so that the page on screen is the new one too (with What's new open, once it closes) (Tigran, 2026-10-18). The page does all this by itself whenever a check finds the copy out of date with the site reached and the page in view (a page loading, the browser coming online, the page coming back into view), without a word and with no reload since 2026-11-10 (until then it opened What's new, and reloaded once that was closed): never in the background, not with the browser's data saver on, and not again for an hour after an update that stopped (Tigran, 2026-10-25; a setting could turn this off until 2026-10-30, when it went with the menu, and in those two cases the tab offers Update now). **Automatic updates**, a switch under Base, turns it off again since 2026-11-10 (Tigran): the copy is then held as it is, nothing fetched by itself, and the worker answers from it first though the site has another build, where an out-of-date copy is otherwise passed over for the server; the cloud carries its dot, and the tab offers Update now and What's new, which lists what the update would bring. The worker keeps it (`meta.auto`), not Settings, so ↺ leaves it. It holds the copy and not the worker, which the browser replaces with whatever `/sw.js` the server sends, so it is no defence against a server taken over (`DECISIONS.md`, Work offline). A site that cannot be reached counts as offline though the browser is online (the network failing, or the server answering 5xx, to the worker's check or to a page): the disc after the site's address in the header is a red ring (since 2026-12-05; the cloud was struck through until 2026-11-17) and the tab offers nothing that needs the site, until a check reaches it again. The tab and the cloud's tooltip show it going on, in MB. The worker and the SQLite script it imports carry ETags, because a browser asks for them again after every page it loads. A build that changes nothing in the copy must leave its manifest as it was: until 2026-10-14 the rail carried `ub.db`'s mtime, and every deploy cost every reader 5.5 MB (CLAUDE.md trap 29).
- **What's new.** From Settings' last line, Help, What's new? and About (2026-12-03; the ? at the header's corner, a menu of the three, from 2026-11-10 until then), and beside Update now where that is offered, "What's new" opens a dialog of its own, over Settings when opened from there; never by itself (it did after an update made by itself, from 2026-10-25 until then, and the page reloaded when it closed). From that line it lists what the copy's last update brought, from the copy's own list, or the site's three newest days of changes; beside Update now, as before: what changed on the site after the copy was made, newest first, by day, and a line where the text or the index is newer than the copy's, with its date. The list is `ChangeLog.md`'s entries for readers, each dated by the commit that wrote its line, the 200 newest, written into the manifest as `news` by `offline/news.py` when the copy is built (the hosts have no `.git`). At its foot, "The whole changelog" opens `ChangeLog.md` on GitHub (the site's own page, `/changelog`, from 2026-10-18 until 2026-12-04, which the footer linked too, and which, being in the copy, made an edit to `ChangeLog.md` alone offer an update). Where no worker can run, a private window or an address without https, What's new? opens all the same and lists the site's three newest days. A copy made before the changelog began, on 2026-10-18, also sees the subjects of the commits before it that touched `ubsite/`, `offline/`, `build/` or `data/`. The index's and the press's own commits are never listed: their subjects are editorial notes.
- **Install as an app.** `/manifest.webmanifest` and `ubsite/static/icon-192.png`, `icon-512.png` (`tools/make_icons.py`) let a browser install the site. Chrome's own banner is held back; Settings' Offline tab offers the button, and on an iPhone says how, because Safari deletes what a site keeps after seven days without a visit, except for a Home Screen app. The site's address stands under the name at the top of every page, `ubsite.ddns.net` or `ubsite.sigmaai.au`, drawn by CSS from the page's own address (`base.html`'s head script, `--host`), and on the Offline tab's first line: an installed app shows no address bar (2026-10-30; the cloud's menu named it on its first line until then). The two apps are told apart without opening them too (2026-10-15): the manifest's full name names the site ("The Urantia Book · ubsite.sigmaai.au", which Chrome shows when installing and in `chrome://webapks`; Android's own label, under the icon and in Settings → Apps, is the short name, "Urantia Book" on both), and ubsite.ddns.net's icons have a burgundy book (`icon-192-burgundy.png`, `icon-512-burgundy.png`, `apple-touch-icon-burgundy.png`), its tab's icon too (`favicon-burgundy.svg`, `.ico`), while ubsite.sigmaai.au, the main site, has the blue (since 2026-10-24; the other way round until then). The manifest and the touch icon are answered by the host asked (`app.py SITES`), and so are never in the offline copy, which is one for both; the tab's icon is chosen by the page from its address, so the copy keeps both. The header's mark is the same on both.
- **To see it work**, end to end in Chrome: `make e2e`, which builds the copy and runs `tools/offline_e2e.py` under `.venv`, with Playwright driving the system's Chrome. It serves a scratch copy of `var/offline/` on port 8131, visits first with the browser saving data, where the copy comes with nothing tapped all the same, keeps a translation in it, reads from the copy with the server not asked, reads it offline, lets it go, keeps it again and takes a revision of it, reads and searches offline, unpacks the copy as the worker before 2026-10-14 kept it and updates from that, makes a newer build, with a newer worker, and takes it, the page reloading itself after, fails an update, stops its server to show that a site out of reach counts as offline, and visits again in a browser of its own, where the copy comes with nothing tapped, goes on after its worker is stopped half way, and answers first. On this machine the dev server works too, at `http://localhost:8130` (a secure context); a phone needs the HTTPS site. `tools/help_e2e.py` drives the tour the same way (`static/help.js`), on port 8133, and `tools/runhead_e2e.py` the running head, on 8132; `tools/play_e2e.py` a paragraph's ▶, the time beside it and the Contents' mark, on 8138.

---

## The EPUB

From 2026-10-10 to 2026-10-19 `make epub` made the whole site one EPUB 3, private and never shipped. It was retired once Work offline kept the whole site in the browser, search and reading paths included, with the site's own typography. The last commit that builds it is tagged `epub-last`.

---

## Listening

Every section can be heard in Merritt Horn's reading, and from any paragraph once his reading is aligned. The player and the Settings dialog are `ubsite/static/listen.js` and `ub.js`. The build turns the recordings into the tables `audio_source`, `audio_file` and `audio_segment`, through `build/audio.py`, from checked-in files in `data/audio/`, the same five for each human reading under its key, `mh` here and `voyner` for Григорий Войнер's Russian reading of USGNY (`sources.toml` `[audio.<key>]`, which also says how its files are named, which translation it reads and between which commits of it its text lies):

| file | what | made by |
|---|---|---|
| `mh-files.tsv` | every MP3, with its size, duration and SHA-256 | `.venv/bin/python -m tools.audio.manifest mh` |
| `mh-overrides.tsv` | the three files that break the naming rule, and why (`voyner-overrides.tsv`: none since 2026-11-21, when the three second copies it named were deleted) | by hand |
| `mh.tsv` | each paragraph's start and end in its file, and how much of it was heard | `make align` (`make align VOICE=voyner` for `voyner.tsv`, and so each alignment target) |
| `mh-unread.tsv` | paragraphs the recording does not contain (`voyner-unread.tsv`: all of 19:0 and 50:0, which no file reads) | by hand, from the review |
| `mh-low-match.tsv` | paragraphs where the reading and today's text differ (`voyner-low-match.tsv`: none) | by hand, from the review |
| `voyner-frames.tsv` | the 1,356 files a player would take for shorter than they are, each with what its Info frame is made from and the SHA-256 of the file as sent (`build/mp3.py`); Merritt Horn's has none | the same run of `tools.audio.manifest` |
| `mh-compact.tsv` | the compact copy the site sends, Opus in WebM at 16 kbps (`voyner-compact.tsv`, 14): each copy's size, length and SHA-256, and its master's SHA-256; the copies themselves in `var/audio/compact/<key>/`, which `deploy.sh` ships | `.venv/bin/python -m tools.audio.compact mh` |

The alignment needs a GPU and runs on this machine only, in its own venv in `~/Software/ml` (never in `requirements.txt`):

```
make align-venv          # once: faster-whisper and its CUDA libraries
make align-transcribe    # Whisper over all 121 hours on the 3090: about 1.5 h, resumable
make align               # match words to paragraphs, cut in the pauses: seconds
make align-repair        # re-hear, unbatched, what came out mostly unheard
make align               # again
less var/align/mh-review.tsv   # the paragraphs whose reading differs from the text
```

`make check` holds the differences to `mh-low-match.tsv` and `mh-unread.tsv` **exactly**. A text correction that makes the reading and the text diverge shows up there, and the gate fails until the paragraph is recorded. Use the 3090 alone: the 2080 Ti drives the display, and under load it reached 88 °C and throttled.

The recordings do not change with the text, so none of this reruns after an ordinary correction. Rerun it only when paragraphs are added, removed or renumbered.

With Settings' "Follow along" off, the reader can move anywhere on the site while a section plays. `listen.js` follows the site's links inside the page instead of loading a new one, so the reading goes on.

### Your browser's voice

Settings also offers the browser's own speech, the Web Speech API. Nothing is recorded: `listen.js` fetches a section's spoken text from `/speech/<paper>:<section>` (the `speech` table) and the browser reads it. How it sounds depends on the browser: Google's voices in desktop Chrome, Microsoft's in Edge, Apple's in Safari. It is offered beside the recordings, not instead of the AI voice below, because nobody can check what it says, and because a phone stops it when the screen locks. `listen.js` keeps the screen on while it speaks.

### The AI voice

The second voice is made here, by Higgs TTS 3 (Boson AI) on the 3090, from the spoken text the build derives (`build/speech.py`, table `speech`). Each heading and paragraph is read a sentence or two at a time. Every piece is checked for a drone, a dead pause or a cut-off end, then heard back by Whisper word by word, and made again at another seed until both pass (`tools/tts/higgs3.py`, `tools/tts/listen.py`). The pieces are joined into one MP3 per section under `var/audio/ai/`, which `deploy.sh --audio` copies to the hosts. Three files in `data/audio/` come out of it and are checked in:

| file | what |
|---|---|
| `ai.tsv` | each paragraph's start and end in its section's file, and the SHA of the spoken text it was made from |
| `ai-files.tsv` | every MP3, with its size, duration and SHA-256 |
| `ai-unsettled.tsv` | pieces used although no try was heard exactly as written, with what Whisper heard instead |

```
make tts                 # make what is missing, then assemble: ~27 h for the whole book, resumable
make tts-assemble        # assemble only, from what has been made (no GPU)
```

**Unlike Merritt Horn's reading, the AI voice follows the text.** After a correction, `make check` fails with "an AI reading is of the spoken text as it is now": the voice would read words the page no longer says. `make tts` makes only the changed paragraphs, in minutes; then deploy with `--audio`. Every piece ever made is kept in `var/tts/chunks/`, so nothing is made twice.

Boson's licence requires its acknowledgment, "This audio was created with Boson AI's Higgs Audio", beside the audio. `sources.toml` carries it as the source's `credit`, and Settings and the player show it. The licence allows the name only as that acknowledgment, so the voice is called "AI voice".

---

## Visits

The site counts its visitors itself, server-side, so a page carries nothing for it: no script, and no cookie for readers. `ubsite/visits.py` is an ASGI middleware that notes each request on a queue and goes on. A thread in each worker writes the queue to **`var/state/visits.db`** every two seconds, kept apart from `ub.db`, with the rest of what the service writes (`ubsite/state.py`), so that a deploy never touches it. Each address is placed (country, region, city) and hashed with a salt that is replaced every UTC day, and then dropped. **No IP address is stored.** The cost to a page is lost in the noise: on the development machine a section page took a median 3.75 ms with it on and 3.76 ms with it off.

The numbers are on **`/stats`**, behind a password:

```
make geoip                                # DB-IP City Lite -> var/geoip/ (monthly; deploy ships it)
ssh sigmaai.au 'cd /home/ubsite/srv/app && sudo -u ubsite .venv/bin/python -m ubsite.stats passwd'   # prints a password, once
```

Each host counts its own visitors, in its own `var/state/visits.db`, and has its own `/stats`. The two hosts have the same `stats.passwd`, a copy, so one password opens both. Without `var/state/stats.passwd`, `/stats` is a 404. On a host both are the files of the user the service runs as, so the command above is run as that user. The browser that logs in gets the cookie `ub_me=1`, and its own visits stop counting; the page has a link to count them again. The page shows:

- visits per day;
- countries and their cities;
- how each visit arrived, and every link from another site;
- the sections, papers and concepts read;
- every search, and **the searches that found nothing**;
- what is listened to, by voice;
- links shared into chats and posts (their preview fetches);
- devices, browsers and languages;
- the text API's callers, each by the name its User-Agent gives, with the version it holds;
- crawlers;
- pages not found;
- the latest 50 views.

`ubsite/stats.py` derives all of it at report time: which agents are bots, which referrers are external, what kind of page a path is. A *visit* is one browser on one UTC day, so a reader who comes back tomorrow counts twice. A view counts as a person's only if its visitor-day also fetched `/static/ub.css` and its user agent is no known bot.

`UB_VISITS=off` turns the counter off; `make test` sets it.

---

## The 1955 readings and their reasons

Wherever the text departs from the 1955 first printing, the press TeX carries the 1955 reading (`\fnc`, 180 of them). On the site each is a small ring above the words that changed. A click opens a card under the line, with the 1955 reading as the press gives it, and the **SRT Committee's decision and its reasons**. The committee's page has errors of its own, and misquotes the 1955 text in places, so the card takes from it only its reasons, under its name. What 1955 printed is the press's to say. Without JavaScript, and in print, the same words are the section's endnotes. Settings → "1955 readings" turns them off. Search finds them too, by the reading and by the committee's reasons, once Settings → "1955 readings in search results" is on (it is off by default): a 1955 spelling that today's text no longer has, such as *Badanon* or *forego*, then leads to its paragraph with the card open. The build keeps what each card says in `footnote_fts`. All 180 stand in one list, the List of 1955 readings at `/lists/1955`, by paper; there, and among the search results, each ring opens its card as it does in the text.

The reasons are the joint Fellowship–Foundation committee's, published by the Fellowship at https://members.urantiabook.org/text-standardization-Urantia-Book, the page the printed preface sends readers to as `urantiabook.org/SRT`.

- **`data/srt/considerations.html`** is a snapshot of the page's two tables of entries, exactly as served, with a header naming the URL, when it was fetched and the page's SHA-256. `make data` reads only the snapshot, never the network.
- **`build/srt.py`** reads it into `srt_item`, one row per change considered (319): its 1955 text, the verdict and the reasons, with links rewritten to our paragraphs. It then pairs each 1955 note with the change it shows (`footnote.srt_item_id`). An entry's reference is the Foundation's, mapped to ours through `uf_paragraph`.
- **`tests/known-srt-deltas.tsv`** lists, exactly, what does not pair one to one:
  - the 13 notes the page has no entry for;
  - the 5 whose entry is not "Adopted" though the text changed;
  - entries labelled "Adopted" that no note pairs with: in every case the 1955 printing already reads as our text does (the page swaps its columns at 85:4.1, and lists five places *Caesarea-Philippi* occurs as if they were changes);
  - the page's own slips, in its links and in quoting the 1955 text.

  A disagreement between the page and the press is settled by the 1955 printing itself, the Guardian plates in the press repo, never by the page alone.

To refresh it:

```
make srt-snapshot                       # fetches the page, keeps its two tables
git diff data/srt/                      # what the Fellowship changed
make data && make check                 # srt-undeclared / srt-declared-gone name what moved
```

Then update `tests/known-srt-deltas.tsv` and the SRT counts in `check_db.py` and `verify/expectations.toml`, and commit them all together.

## The chart of the personalities

`/cosmology` is drawn by the site from the data of Alexander Alyuev's "Cosmology of Personalities in the Urantia Book", https://github.com/alyuev/UniverseGenealogy_UrantiaBook_2D, for which it credits him, "Data source by Alexander Alyuev": a card's sources are links into the text, its name a link into the index, and the page is in both languages and in the offline copy. His repository, cloned beside the others (`sources.toml` `[cosmology]`), is a master and is never read by the build. `data/cosmology/chart.json` is a snapshot of it at a commit, with what his data does not hold, where each line runs, read out of his own page in Chrome; `data/cosmology/README.md` says what is in it, what the build holds it to, and how to refresh it:

```
git -C ../UniverseGenealogy_UrantiaBook_2D pull
make cosmo-snapshot                     # needs Chrome; writes data/cosmology/chart.json
git diff data/cosmology/                # what he changed
make data && make check
.venv/bin/python tools/cosmo_e2e.py     # the page in Chrome
```

## The text API

Other sites keep their own copies of the English text, and **`/api/v1`** lets them keep those copies in step with this one. **`/api`** documents it for them, with a client in Python.

The protocol is a **text version**. A site keeps the number it was last sent, and asks `/api/v1/text?since=N`. It gets every record new or changed since N, the keys of any removed, and the new number. Asked from 0, the reply is the whole text: 3 MB gzipped. A record is a part, a paper, a section or a paragraph, each with a hash for checking a copy. A paragraph is sent as HTML alone, the red letter and italics included; stripping its tags gives the plain text exactly. It also carries the Foundation's numbering (`uf_ref`), its 1955 page (`page_1955`), what stands before it, a separator's stars (`separator_before`, else `null`) and whether it begins a 1955 group, the site's ¶ (`group_before`), its `kind`: `prose`, `verse` (set one to a line) or `heading` (0:12.10), whether it is a line of verse set in further (`setoff`), and its 1955 readings: an empty `<span class="v1955">` in `html` where each stands, and `readings_1955`, what the 1955 printing reads there, in the same order.

A site may also ask for **a passage or a paper by reference**: `/api/v1/paragraphs/101:4.2-7,5:1.3,61:4` (paragraphs, ranges across sections and papers, whole sections) and `/api/v1/papers/0,101-103`. The reply holds the same records, byte for byte, in reading order and each once, with the section, paper and part each paragraph stands in. It has no `since`, `full` or `removed`, because it is not a step in keeping a copy. `?numbering=uf` reads the references as the Foundation numbers them. `/paragraphs/` refuses a bare number with a 400, because the index's `61:5.3,7` would otherwise fetch all of Paper 7. A reference not in the text is a 404 that lists each one under `missing`. The text version does not move for any of this.

- **`build/versions.py`** makes the versions. `ub.db` remembers no earlier build, so the history is a ledger in **`data/text/`**, checked in and append-only like `data/slugs.tsv`. A build that changes anything a site receives appends a version; one that changes nothing, which is almost every press commit, does not. The ledger is written only after the build passes, and `check_db` requires that it describes the database.
- **`build/foundation.py`** gives every paragraph and section the Urantia Foundation's reference, `uf_ref`, beside ours. It reads them from the Foundation's own HTML (SRT v1.22, a zip in the press repo). The two numberings differ in 106 paragraphs, and sites join their translations by the Foundation's. Both number the ACKNOWLEDGMENT 0:12.10, though the Foundation prints no number beside it. The differences must be exactly the runs in `tests/known-uf-refs.tsv`, or the build fails.
- **`ubsite/api.py`** only selects the stored records and concatenates them. Each worker keeps each reply gzipped, so the whole text is compressed once per deploy. Replies carry an ETag (a site that is up to date gets a 304) and `Access-Control-Allow-Origin: *`.
- **Calls are counted apart from page views**, in `api_call` in `var/state/visits.db`. `/stats` lists each caller by its User-Agent, which `/api` asks every site to set to its own name.
- **The licence:** the English text is public domain; credit is requested, not required (Tigran, 2026-10-11). The edition as a whole, with its index, is CC BY-NC-SA 4.0, as `/api` and every page's footer say (Tigran, 2026-10-14).
- **nginx** rate-limits `/api/` per address, with a burst of 5. The limit is 40 a minute while the first sites are built against the API, and is to come down to 10, since a syncing site needs one request a day. Every machine on this LAN shares one public address, and so one bucket.

`tests/test_api.py` builds a second database with one paragraph edited and one removed, and checks that the version after sends exactly those, and that a passage asked for by reference is the current text. `tests/test_versions.py` checks, on synthetic states, that a site at any version reaches the newest.

---

## The short form

```
make sources                         # what a build would read
make vendor-check                    # fails? review the diff, make vendor-sync, commit
make data && make check && make offline && make test
make serve                           # look; Ctrl-C
git status                           # commit anything here first, data/text/ above all
./deploy/deploy.sh
curl -s https://ubsite.ddns.net/healthz https://ubsite.sigmaai.au/healthz
```

---

## If a deploy goes wrong

- **The code:** check out the previous commit here and run `./deploy/deploy.sh --no-data`.
- **The index:** because the index is read at a revision, a bad index commit can be stepped round. Set `rev = "<good sha>"` under `[index]` in `sources.toml`, deploy, and put `HEAD` back once the index is fixed.
- **The database** on the hosts is derived and is never backed up. Rebuilding is the restore.

---

## Towards automation

- `make sources` against `/healthz` is the whole "is the site behind?" test, so a scheduled job can ask it without a person.
- The build must run on this machine: the hosts have no sources and need none.
- A changed vendored file stops the build **on purpose**. An automated update should stop there, report the diff, and wait for a person, rather than run `vendor-sync` itself.
