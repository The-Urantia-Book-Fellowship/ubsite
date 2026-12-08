"""The macro table for the Uversa Press edition.

Derived mechanically from the press project's own exhaustive inventory, then
overridden where this project needs a distinction that theirs discards, and
where the edition must be fixed: the press sets the Urantia Foundation's too
since 2026-12-07, and upstream's set_edition() switches `\\uvuf`'s reading.

The derivation is the point: the table is upstream's keys, so the day a new
macro appears in the book and in upstream's table, it is in ours, and one in
the book that upstream lacks fails the expander as an unknown macro, instead of
quietly emitting whatever the tokenizer happened to do with it.  An override
must name a macro upstream has, or it would be dropped without a word: that
`build_table` refuses (until 2026-11-09 ``assert_covers_upstream()`` compared
the table with the upstream it was made from, which could never fail).
"""

from __future__ import annotations

import sys

from .spec import (EMIT_ARG, EMIT_SUP, EMIT_TEXT, FLAG, MARK, NOTE, SPAN,
                   STRIP, STRUCTURAL, Spec)

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "vendor" / "press"))
import macros as _upstream  # noqa: E402

# How the upstream action vocabulary maps onto ours.
_TRANSLATE = {
    "STRIP": lambda s: Spec(STRIP, s.opt, s.args, note=s.note),
    "EMIT_TEXT": lambda s: Spec(EMIT_TEXT, s.opt, s.args, text=s.text, note=s.note),
    "EMIT_ARG": lambda s: Spec(EMIT_ARG, s.opt, s.args, s.which, note=s.note),
    "EMIT_SUP": lambda s: Spec(EMIT_SUP, s.opt, s.args, s.which, note=s.note),
    "EMIT_ARG_ITALIC": lambda s: Spec(SPAN, s.opt, s.args, s.which, kind="em", note=s.note),
    "STRUCTURAL": lambda s: Spec(STRUCTURAL, s.opt, s.args, s.which, note=s.note),
}

# The overrides.  Each but `uvuf` recovers information the text-equality
# extractor deliberately throws away; `uvuf` fixes the edition, the Uversa
# Press's.  Plain-text output is unchanged by every one of them -- that is
# asserted separately (Phase 2 gate: text byte-identical).
OVERRIDES: dict[str, Spec] = {
    "textcolor": Spec(SPAN, args=2, which=2, kind="redletter",
                      note="THE WORDS OF JESUS. ubdarkred is defined {gray}{0.0} -- "
                           "black in print, so the web is the first place these are red."),
    "fnc": Spec(NOTE, args=1, kind="variant-1955",
                note="the 1955 First Edition reading at this point; unique to this "
                     "edition, absent from the SRT. Emits no text."),
    "pc": Spec(FLAG, opt=1, kind="gap_before",
               note="start of a blank-line-delimited group in the 1955 printing. "
                    "Typographic in print; the British edition prints it as a "
                    "visible section mark."),
    "pcman": Spec(FLAG, opt=1, kind="gap_before",
                  note="\\pc's twin, placed by hand (the press's style defines it as \\pc[#1]: the "
                       "distinct name keeps its autobalance from rewriting it).  The same "
                       "group mark: left to upstream's STRIP until 2026-11-09, which lost the "
                       "pilcrow of the 20 paragraphs that have it (17:0.2, 17:0.10, 104:4-5)."),
    "ublistelem": Spec(SPAN, args=1, kind="listmark",
                       note="list label ('1.', 'a.', 'IV.'). NOT an <ol>: the marker "
                            "is real text the index quotes, so converting it would "
                            "change the text."),
    "bibdf": Spec(MARK, kind="dotleader", text=" ",
                  note="dot leader in a pseudo-table row. Emits the single space "
                       "that LaTeX's control-word scan swallows, and marks the "
                       "point so the row can be set as label/leader/value."),
    "uvuf": Spec(EMIT_ARG, args=2, which=1,
                 note="\\uvuf{Uversa}{UF}: the Uversa Press reading, always.  The press sets the "
                      "Urantia Foundation's text from the same sources too (make EDITION=uf, "
                      "2026-12-07), and its table gives the second argument once set_edition('uf') "
                      "has run; this site carries the Uversa Press text as printed and never the "
                      "Foundation's (Tigran, 2026-12-07), so the first is chosen here and not "
                      "left to upstream's default."),
    "-": Spec(MARK, kind="shy", text="",
              note="discretionary hyphen: where the press lets this one occurrence "
                   "break, and nowhere else in the word (to pre\\-sent against the "
                   "pres-ent age). Emits no text; build/hyphen.py reads the point."),
}


def build_table() -> dict[str, Spec]:
    lost = sorted(set(OVERRIDES) - set(_upstream.TABLE))      # assert_covers_upstream(), below
    if lost:
        raise SystemExit(f"press_macros: overrides naming no macro upstream has: {lost}")
    table: dict[str, Spec] = {}
    for name, up in _upstream.TABLE.items():
        if name in OVERRIDES:
            table[name] = OVERRIDES[name]
            continue
        fn = _TRANSLATE.get(up.action)
        if fn is None:
            raise SystemExit(f"press_macros: upstream action {up.action!r} "
                             f"({name}) has no translation")
        table[name] = fn(up)
    return table


TABLE = build_table()
KNOWN_ENVIRONMENTS = set(_upstream.KNOWN_ENVIRONMENTS)
STARRED_FORMS = set(getattr(_upstream, "STARRED_FORMS", ()))
UNBRACED_LENGTH_MACROS = set(getattr(_upstream, "UNBRACED_LENGTH_MACROS", ()))
ITALIC_OPENING_MACROS = set(getattr(_upstream, "ITALIC_OPENING_MACROS", ()))


def assert_covers_upstream() -> list[str]:
    """Every override names a macro upstream has: build_table walks upstream's
    names, so one it lacks would be dropped without a word."""
    return [f"the override {n!r} names no macro upstream has"
            for n in sorted(set(OVERRIDES) - set(_upstream.TABLE))]


if __name__ == "__main__":
    bad = assert_covers_upstream()
    print(f"press table: {len(TABLE)} macros, {len(KNOWN_ENVIRONMENTS)} environments")
    print(f"overrides:   {', '.join(sorted(OVERRIDES))}")
    print("coverage:    " + ("OK" if not bad else "\n  " + "\n  ".join(bad)))
