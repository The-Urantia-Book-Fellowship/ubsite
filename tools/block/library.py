"""The library's map the build reads, made of the full record.

data/block/originals/LIBRARY.tsv is the record, kept by hand, of every work a
study note was checked against in Tigran's own copies: the copy, its page in
his library, whether a reader who has not logged in can open that page
(`public`), and where in it the notes' quotations are.  Its lines whose
`public` is yes are data/block/LIBRARY.tsv, as written and in its order:
that file is committed, and it is the one the build reads, to link a work's
page from the Bibliography (build/study.py).  The record itself is not
committed (data/block/README.md), so it is on the machine where the notes are
reviewed and on no other.

    python -m tools.block.library            is the map the record's public lines?  exit 1 with the difference
    python -m tools.block.library --write    make it so

tests/test_block.py holds the same, where the record is.
"""

from __future__ import annotations

import difflib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
HERE = ROOT / "data" / "block"
RECORD = HERE / "originals" / "LIBRARY.tsv"
MAP = HERE / "LIBRARY.tsv"


def public(record: str) -> str:
    """The record's header and its lines whose `public` is yes, as written."""
    lines = record.splitlines(keepends=True)
    col = lines[0].rstrip("\n").split("\t").index("public")
    return lines[0] + "".join(x for x in lines[1:] if x.rstrip("\n").split("\t")[col] == "yes")


def main(argv: list[str]) -> int:
    if argv not in ([], ["--write"]):
        print(__doc__)
        return 2
    if not RECORD.is_file():
        print(f"{RECORD.relative_to(ROOT)} is not on this machine: the map stays as committed")
        return 1
    want = public(RECORD.read_text(encoding="utf-8"))
    have = MAP.read_text(encoding="utf-8") if MAP.is_file() else ""
    n = want.count("\n") - 1
    if want == have:
        print(f"{MAP.relative_to(ROOT)}: the record's {n} public lines")
        return 0
    if argv:
        MAP.write_text(want, encoding="utf-8")
        print(f"{MAP.relative_to(ROOT)}: written, the record's {n} public lines; review the diff and commit it")
        return 0
    sys.stdout.writelines(difflib.unified_diff(have.splitlines(keepends=True), want.splitlines(keepends=True),
                                               "data/block/LIBRARY.tsv", "the record's public lines", n=0))
    print(f"{MAP.relative_to(ROOT)} is not the record's public lines: run with --write, review, commit")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
