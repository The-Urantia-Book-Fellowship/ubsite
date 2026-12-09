# Matthew Block's charts, and the works the study notes were checked against

Matthew Block's parallel charts of the human sources of the Urantia Papers, one PDF per paper, as he publishes them at https://urantiabooksources.com (its Parts I–II, Part III and Part IV pages): 140 papers, `000.pdf` to `196.pdf`, a paper he has not charted having no file. A paper's study notes (`../study/`) are reviewed against its chart, and beside the charts, in `originals/`, are the works themselves where a note was checked against one.

## What is committed

Two lists that the build reads:

- `MANIFEST.tsv`, a line to a chart: the paper, the chart's address, the month of Block's upload, the server's Last-Modified, the size and the SHA-256. He uploads a revision under a new address (`wp-content/uploads/YYYY/MM/NNN.pdf`), so the address is the version. `data/study/NNN.toml` names the chart its paper's notes were reviewed against, and where this list comes to give that paper another address, or a chart where there was none, the build fails until the notes are reviewed against it (`build/study.py`).
- `LIBRARY.tsv`, the works checked in Tigran's own copies that a reader who has not logged in to his library, https://ulib.sigmaai.au, can open, each with its page there, which the Bibliography links. It is the lines of the full record, `originals/LIBRARY.tsv`, whose `public` is `yes`, as written and in its order: `python -m tools.block.library --write` makes it of the record, and `tests/test_block.py` holds the two together.

And the review's own record: `originals/README.md` and `originals/MANIFEST.tsv`, the works downloaded to check a note against, each with the address it was downloaded from.

## What is not

The charts themselves (55 MB), which are Block's work and are published at the addresses the list gives; the works in `originals/` (840 MB), each at its line's address; and the full record of the library's map, which names works the library does not show without a login. `.gitignore` keeps them, and anything else put here, out of the repository, and `deploy/deploy.sh` off the hosts. They are on the machine where the notes are reviewed.

No build, gate or test needs them: `make data` reads the two lists alone, and the tests of the files (`tests/test_block.py`, `tests/test_study.py`) run where the files are and are skipped where they are not. To review a paper's notes elsewhere, download its chart from its address in the list as `NNN.pdf` here: `tools/study/draft.py`, which reads it, holds it to the list's SHA-256.

## How the list is kept

It is the charts the site's three pages linked on the day of the last refresh, 2026-10-07. A refresh is a change to `MANIFEST.tsv`, reviewed as a diff and committed: a line whose address has moved is a chart revised, a new line a paper charted since, and the build then names every reviewed paper that waits for it. Three of the charts are of 2026: Paper 2's (July), Paper 77's (June) and Paper 128's (February).

Nothing here is written by a build. Like the source repositories, the charts and the works are masters.
