# vendor/

Fifteen files copied by value: five from two sibling repositories, six from TeX Live, two from SQLite's WebAssembly release, and two from the Society of Biblical Literature's fonts page. They are pinned by SHA-256 in `UPSTREAM.lock`, and `make vendor-check` fails if either side moves (CLAUDE.md §6). They are copies, never edited here; adopting a change upstream is `make vendor-sync` and a reviewed commit.

The SQLite release is not a tree on this machine: `sources.toml` names its zip by URL and SHA-256, and the lock records that digest. A release cannot move, so `make vendor-check` holds the two files to the lock, and the lock to that digest, without the network; `make vendor-sync` fetches the zip, and checks it, only when `sources.toml` names another release. The two SBL fonts are held the same way, each a file named by its address and digest (`[sbl_greek]`, `[sbl_hebrew]`).

| here | copied from |
|---|---|
| `press/latex_tokenizer.py` | the press repository, `tools/text-verify/latex_tokenizer.py` |
| `press/macros.py` | the press repository, `tools/text-verify/macros.py` |
| `press/normalize.py` | the press repository, `tools/text-verify/normalize.py` |
| `index/cite.py` | the index repository, `cite.py` |
| `index/xref.py` | the index repository, `xref.py` |
| `tex/hyphen.tex` | TeX Live, `texmf-dist/tex/generic/hyphen/hyphen.tex`: Knuth's hyphenation patterns, which the press sets the book with (`build/hyphen.py`) |
| `tex/hyph-ru.tex` | TeX Live, `texmf-dist/tex/generic/hyph-utf8/patterns/tex/hyph-ru.tex`: Alexander Lebedev's Russian patterns, which polyglossia's `russian` loads, and so both Russian translations' TeX (`build/hyphen.py`) |
| `tex/hyph-grc.tex` | TeX Live, `texmf-dist/tex/generic/hyph-utf8/patterns/tex/hyph-grc.tex`: Dimitrios Filippou's patterns for ancient Greek, which polyglossia's `greek` with variant=ancient loads: a study note's Greek breaks by them (`build/hyphen.py`, 2026-11-05) |
| `fonts/Garamond-Math.otf` | TeX Live, `texmf-dist/fonts/opentype/public/garamond-math/Garamond-Math.otf`: the face a study note's mathematics is set in, which `build/fonts.py` subsets to what the notes draw |
| `fonts/EBGaramond-Regular.otf`, `fonts/EBGaramond-Italic.otf` | TeX Live, `texmf-dist/fonts/opentype/public/ebgaramond/`: the Cyrillic of the interface in Russian and of the translations, which UB Goudy has none of (`build/fonts.py` `CYRILLIC_FACES`) |
| `fonts/SBL_grk.ttf`, `fonts/SBL_Hbrw.ttf` | SBL Greek and SBL Hebrew, from the Society of Biblical Literature's fonts page: a study note's Greek and Hebrew, which `build/fonts.py` copies into the site byte for byte |
| `sqlite-wasm/sqlite3.js` | SQLite 3.53.4's WebAssembly release (`sqlite-wasm-3530400.zip` from sqlite.org), `jswasm/sqlite3.js`: the classic script, which a service worker can load with `importScripts` |
| `sqlite-wasm/sqlite3.wasm` | the same release, `jswasm/sqlite3.wasm`: SQLite with FTS5, which searches the offline copy in a reader's browser (`ubsite/static/sw.js`) |

## Licence

The five Python files were written by Tigran Aivazian, who makes them available here under the GNU Affero General Public License v3.0, as the rest of this repository is (`../LICENSE`).

Their home repositories keep their own terms. The press repository is licensed as a whole under CC BY-NC-SA 4.0, and the index repository states no licence; neither changes. Nothing here licenses the text of *The Urantia Book*, the Uversa Press edition or the Uversa Press index, which these files only read.

`tex/hyphen.tex` is Donald Knuth's, and is copied here unmodified, as its own header requires: "Unlimited copying and redistribution of this file are permitted as long as this file is not modified."

`tex/hyph-ru.tex` is Alexander I. Lebedev's, part of the hyph-utf8 package, under the LaTeX Project Public License 1.2 or later, and is copied here unmodified.

`tex/hyph-grc.tex` is Dimitrios Filippou's, part of the hyph-utf8 package, under the LaTeX Project Public License or the MIT licence as its header offers, and is copied here unmodified.

`fonts/Garamond-Math.otf` and the two EB Garamond faces are under the SIL Open Font License 1.1, and are copied here unmodified.

`fonts/SBL_grk.ttf` and `fonts/SBL_Hbrw.ttf` are John Hudson's, of Tiro Typeworks, made for the Society of Biblical Literature, and are **not** under an open licence. The SBL Font End User License Agreement makes them free for non-commercial use, lets them be embedded in non-commercial web pages and e-books, and lets them be redistributed only unmodified, with their notices. So each is served as published, never subset and never made WOFF2 (`sources.toml` quotes the agreement's sections).

The two SQLite files are SQLite's, which its authors have dedicated to the public domain (https://sqlite.org/copyright.html), and are copied here unmodified.
