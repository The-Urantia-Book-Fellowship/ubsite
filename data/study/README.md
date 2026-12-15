# Study notes, one reviewed paper at a time

This directory holds the British Study Edition's notes (`../urantia-study-edition`, its `\fnst` footnotes) as the site shows them. Each paper has one file, `NNN.toml`, made by hand from a draft and reviewed with Tigran; a paper without a file has no study notes on the site. The edition itself is never written to, and since 2026-12-09 never read by a build: it is retired, and `origins.tsv` here is the list of its notes and sources that a build reads in its place (below). `build/study.py` reads these files, and fails the build where one no longer accounts for the edition's notes, by that list, or names another of Block's charts than the manifest does.

## The rules of the review

Every note is read, checked and edited, so that it asserts as fact nothing a reader could not check; an opinion is said as the editor's, with its reasons. Decided with Tigran on 2026-10-18.

**Kept, once checked:**

- Bible references, and the King James wording where a note quotes it.
- A human source's own words, with the page, where Matthew Block's chart (or the source itself, where it is held) confirms them.
- What differs between the source's wording and the book's, where anyone can see it by putting the two side by side.
- Cross-references to other paragraphs (`\bibref`).
- Arithmetic, shown in full and recomputed.
- A scientific figure, with its date and a named source; a stale one is brought up to date or dropped.

**Rewritten against the press text:** anything about the study edition's own wording. The study text is British and metricated: 23:3.2 reads "299,789 kilometres" where the press reads "186,280 miles", so a note about the conversion says nothing about the text the site shows.

**Dropped, with the reason in `[[dropped]]`:** a 1955 reading the press's own `\fnc` gives, which the site already shows as a ring and a card. Only the press says what 1955 printed (`DECISIONS.md`, The 1955 readings, 2026-10-12). These are dropped without a ruling (Tigran, 2026-10-19: "All 1955 reading notes from the British Study Edition you can silently ignore as we have the complete 1955 apparatus already"); the review lists them as dropped, and asks nothing. A study note giving a 1955 reading the press has no `\fnc` for is listed for the audit of the 1955 readings against the Guardian plates, and never called a press error without them (trap 21).

**A valid opinion is welcome** (Tigran, ruling on Paper 0, 2026-10-18): "Reflections in the first person make the notes lively and personal. This is a feature, not a bug. I said I don't want opinionated notes, but a valid opinion is perfectly acceptable." So a reflection or a reading of the text stays, in the first person, as the editor's, with its reasons. What does not stay as it is:

- **An unjustified assertion stated as fact** is hedged, said as what it is, a conjecture or a reading ("perhaps to reflect", "may be a coined word"), or else rewritten to what can be shown. Paper 0's notes on the lower-case "deity" and the capitals of "DEITY" stayed, with "perhaps".
- **A factual error** is corrected: Part IV is the midwayers', not the system's.
- **A verdict with no reason** ("the reason … is obvious") and **a digression from the text** (Tolstoy, at the word "English") go.

Every such change is proposed in the review and ruled on by Tigran, note by note, each numbered F1… in the order of the text.

**Each card stands alone.** A reader opens one note at a time, so "Here and in the notes below…" becomes a credit line on each note (`credit = "block"`). Block is credited on a note that rests on a human source his chart identifies, never on one that only gives a Bible reference, though his chart may give the verse too: the editor recognised those himself (Tigran, 2026-10-19).

**A source is cited as bibliographies cite it**: author, title, place, publisher, year, without the degrees and honours a title page or Block's chart gives ("Orville J. Nave", not "Orville J. Nave, A.M., D.D., LL.D."; Tigran, 2026-10-19).

**A quotation of the book carries the book's italics and its superscripts** (`\bibemph`, `\ts`). It is checked against the paragraph as the site sets it, `paragraph.html` in `var/ub.db`, never against its plain text, which carries neither. Both were found by Tigran: on 2026-11-15 he asked whether the "vs." of 53:9.3, quoted in the note at 15:12.2, is not italic, and on 2026-11-16, of 108:2.1 quoted in the note at 16:8.3: "you forgot the superscript in '2,134th'".

**A note points only to a note that is on the site** (Tigran, 2026-11-15, ruling on Paper 15: "you can't refer to them, only to our own", of 15:14.8's "see the note on 58:1.1", which was the edition's pointer to its own note there; and "if you believe the reference is beneficial, then you must also write that note in the corresponding paper. There is nothing wrong with that"). So where the edition's note points to a note of a paper not yet reviewed, either the note says itself what it needs from there and cites the paragraph, as 15:14.8's now gives the sum from 58:1.1's own words, or the note pointed to is written in its own paper ahead of that paper's turn, checked and ruled on like any other. A pointer taken out is recorded in the comment above its note, with what the note there is to give, so that it is put back when that paper is reviewed; `tools/study/draft.py` puts every reviewed note that links into a paper at the head of that paper's draft. Until that day the rule was the other way (Tigran, ruling on Paper 0, 2026-10-19: a note may point to a note still to come), and two pointers of the Foreword stood from it, 0:5.11's to 103:8.6 and 0:5.12's to 112:3.2, each opening a paragraph with no note; of those he said the same day, "it is a good idea to make that analysis now rather than wait until those papers come (which could be months away)", and the notes at 103:8.6 and 112:3.2 were written then.

**A paper may hold notes written ahead of its review**, `ahead = true` in its file (2026-11-15; Papers 54, 103 and 112 are the first). Such a note is checked in the original and ruled on as any other, and its file says at its head what of the paper was read and what waits. The build holds what the file carries to the edition's list as in any paper, an origin unknown or claimed twice failing it; but the edition's other notes and sources in the paper are neither carried nor dropped, and Block's chart is named only where a note is credited to him, so that the file may say `chart = "none"` of a paper he has charted. `make check` lists such papers apart from the reviewed ones, and `study_paper.ahead` says it in the database. When the paper's turn comes, `tools/study/draft.py` lists the notes already written at the head of its draft; they are carried as they stand and `ahead` is taken out.

**Human sources come from Block's current chart**, the one `data/block/MANIFEST.tsv` lists for the paper, never from the edition's citation of an older one. The file names that chart, and its date as Block gives it on its first page, "WORK-IN-PROGRESS (MARCH 14, 2023)", which a note's credit shows (Tigran, 2026-10-19): the address's month is only when the chart was uploaded, July 2023 for that one. The draft proposes the date from the chart, and `tests/test_study.py` holds it there. A chart revised since fails the build until the notes are checked against it. Refreshing that list, which asks Block's site, is Tigran's call; a chart itself, `data/block/NNN.pdf`, is not committed, and is at the address the list gives (`data/block/README.md`).

**A work a note quotes is a source, cited in full, even where the edition does not list it and Block only compares it** (Tigran, 2026-10-19, of Ellen G. White in Paper 1: "Block says 'compare', but I say it is an obvious source"). It is added as a `[[source]]` with `origin = "none"`, checked in the original, page and words, and the original is kept in `data/block/originals/`, not committed, whose `MANIFEST.tsv`, which is, gives the official address it was downloaded from; a work Tigran has in his own library, `/Books`, is checked in his copy, which is not copied but named, with its SHA-256 and its page in his library at https://ulib.sigmaai.au/, in `originals/LIBRARY.tsv`, and whether a reader who has not logged in can open that page, `public`: what `curl -G --data-urlencode 'path=<its path under /Books>' https://ulib.sigmaai.au/api/item` answers, 200 for `yes`, 403 for `no`. The Bibliography and a note's card link the page of a work that is `yes` (Tigran, 2026-10-25): those lines, and no other, are `data/block/LIBRARY.tsv`, the committed map the build reads, which `python -m tools.block.library --write` makes again of the record after a line of it is added or changed (the record itself, `data/block/originals/LIBRARY.tsv`, is not committed). The note then cites it as any other, `White~\cite{White1892}, p.~225`. "Compare" may stay where the note only compares: what Tigran ruled against was a work quoted and missing from the Bibliography, never the word (2026-10-20, of Eddy at 3:1.2, `Compare Eddy~\cite{Eddy}, p.~10`).

**What the editor wrote and what Block found are separate notes** (Tigran, 2026-10-19). Where the review finds something on Block's chart that no note of the edition says, it is added as a note of its own, `origin = "none"`, with Block's credit, never joined to the editor's note at the same place, which keeps none: at 2:1.1 the editor's note on "touching" stands at the paragraph's first words, and Block's finding that its verses are Nave's at its end. An added note is numbered and placed as any other; the review numbers it after the note before it (F1a).

**The most telling of Block's findings that no note gives are added** (Tigran, 2026-10-19). The review reads the paper's chart whole and proposes, as notes of their own, the parallels where the borrowing can be seen with the two side by side, a distinctive word or a sentence recast and not only a shared idea, and where the comparison shows the reader something: what the paper keeps, changes or goes beyond. Not a parallel that is only a Bible verse, which the editor gives himself, nor one a note already covers by its pages, unless the paragraph's own is close enough to stand alone. Each is checked in the original, credited to Block, and ruled on as any other. They are study notes like the edition's, under the same switch and the same name, with no category of their own: The British Study Edition is to be discontinued, the site superseding it, and this is work it would have taken in. 2:6.2's Knudson, p. 326, was the first asked for.

**A parallel the review finds itself, which neither Block's chart nor the edition gives, is proposed as a note of its own too** (Tigran, 2026-10-20, inviting it on Paper 3), by the same test, checked in the original and ruled on as any other, `origin = "none"`, and with no credit line, which makes it the editor's like the rest. The way such finds were made: reading a few pages either side of each page Block cites, where an author often answers his own question (Knudson, p. 271, at 3:4.1), and searching the whole source book for the paper's distinctive words (Lewis, "never surprised", p. 132, at 3:3.4). Paper 3's 3:1.4, 3:3.4, 3:4.1 and 3:5.15 were the first.

**A work that can only be borrowed is checked through the Internet Archive's full-text search** (Tigran, 2026-10-21, of Griffiths's *God in Idea and Experience* in Paper 5, which the Archive only lends). The search answers anyone, with a line of text around each phrase it finds: every quotation is checked six words at a time, each window found as a phrase in the book, and the running heads that fall inside a hit give the page breaks. What it cannot show rests on Block and is said so in the review: it reads æ as e. A work found nowhere at all is cited as Block gives it, with his credit and no "corrected here": Sadler's *Theory and Practice of Psychiatry* (1936) at 5:6.2, its pages taken from two of Block's charts that quote it.

**A note that corrects Block's chart says so in its credit line** (Tigran, 2026-10-19). Block is corrected only from the original, never from the edition or another chart, and the note then gives the original's page, words or date, with `corrects` saying what it gives for his: `corrects = '''p.~788 for his 610 (10 in his list of sources), ``View'' for ``Review'' in the article's title, and September~19 for September~17, 1899'''` (2:7.6). The card reads "Identified by Matthew Block · parallel chart, Paper 2, July 1, 2026 · corrected here from the original: p. 788 for his 610 …". Only a note credited to Block may say it, and it cites nothing. A slip of his that no note repeats, a chapter's title on his chart, say, is recorded in the review and nowhere else. Where the edition's note differs from Block and Block is right, the note is corrected and his credit says nothing more.

## How a paper is reviewed

1. `make data`, then `.venv/bin/python tools/study/draft.py N`. It writes `var/study/NNN.toml`, every note and source of the paper as the edition has them, each with its `origin` and, for a note, a proposed `after`; and beside each note, in comments, the press paragraph, the press's 1955 readings there, and what Block's chart sets beside it; and at its head, the reviewed notes of other papers that link into this one. `var/study/NNN.md` is the same, to read.
2. Each note is edited and checked, and the review written: each note's original and its proposed text, the reason for each change, and every flag with a proposed cut or rewording.
3. Tigran rules on the flags.
4. The file is saved here, the site built, and the paper looked at on the dev server.
5. It is committed only once Tigran has looked; `deploy.sh` refuses an uncommitted `data/study/`.

## The file

```toml
paper = 0
chart = "https://urantiabooksources.com/wp-content/uploads/2019/12/000.pdf"   # or "none"
chart_date = 2019-12-04             # the chart's date as Block gives it on its first page; none without a chart
# ahead = true                      # only where the notes are written ahead of the paper's review (above)

[[source]]                          # a \bibitem carried
key = "Hartshorne"                  # what \cite names: the author's surname, the Bibliography's order
origin = "1f3a…"                    # the \bibitem it was made from; "none" for a work the review adds
tex = '''Charles Hartshorne, \emph{Man's Vision of God and the Logic of Theism} (Chicago: Willett, Clark \& Company, 1941).'''

[[note]]
at = "0:1.19"                       # the paragraph
after = "seven conceivable types"   # the press words the marker follows: once in the paragraph, whole words
origin = "9c2e…"                    # the \fnst it was made from; "none" for a note the review adds
credit = "block"                    # the note rests on Block's chart; or a contributor's name; or none
tex = '''…'''

[[dropped]]                         # a note (at) or a source (key) not carried
at = "0:1.24"
origin = "77c1…"
why = "a 1955 reading: the press's \fnc{all other} at 0:1.24 gives it"
```

`origin` is 16 hex digits of the SHA-256 of what the edition has between the braces of the `\fnst`, or of a `\bibitem`'s key, a newline and its lines (`build/readers/study.py`). Every note and source of the paper is carried or dropped exactly once. Unknown keys fail.

## The list of the edition's notes, `origins.tsv`

The British Study Edition is retired, and no build, gate or test reads it (Tigran, 2026-12-07; GitHub issue 12): a machine without it builds the site. What the build needs of it is `origins.tsv`: its 404 notes and 60 sources, a line to each, the paper, `note` or `source`, where it stands (a note's paragraph, a source's key) and its `origin`; none of its words. It was made once, on 2026-12-09, from the edition's last commit, which its head names, and is never changed. `build/study.py` holds each paper's file to its paper's lines: every one carried or dropped exactly once (`study-unaccounted`), none that is not there or is claimed twice (`study-origin-unknown`), none at another paragraph or under another key (`study-moved`). A question of the quiz that a note answers is held to it too (`data/quiz/README.md`).

`make check` holds the list to its own counts and SHA-256 (`verify/expectations.toml [study]`). That it is the edition's is said by `tools/study/draft.py --check`, which reads the edition, all 197 papers, and is run by hand on the machine that has it; `tools/study/draft.py --origins` writes the list again, into `var/study/`, never here.

**`tex` is the edition's macros, and no others** (`build/study_macros.py`): `\bibemph`, `\emph`, `\textit`, `\textsc`, `\bibtextul`, `\ts`, `\hyp{}`, `\,`, `\ldots`, `\'`, `\"`, `\ae`, `\mbox`, `\texttt`, `\textgreek`, `\textheb`, `\textarm`, `\textchinese`, `\cite`, `\bibref[1:2.9]{p001 2:9}`, `\myurl`, `\bibfrac`, `\figure{gyroscope}` (below), and the escapes `\# \% \$ \&`. TeX's quotes: ``` ``a'' ``` is “a”, `` `a' `` is ‘a’, `Nave's` is Nave’s, `~` a space that does not break. A `%` must be `\%`. Math is `$...$`, inline, in the set `build/texmath.py` knows. A line may break in a formula where TeX would break one in a line of text, after a relation or a binary operation at its outer level (Tigran, 2026-11-15), inside a plainly written bracket too: braces keep a part whole, `{a+b}`, and a number written `1.77\times 10^{14}` is never broken at its ×. What cannot break, a fraction, a root, a long number, must fit a phone's card, 221 px of text at 320: after writing a note with a formula run `tools/math_e2e.py`, which opens every such card at a phone's widths, and look at the card there, not on a desktop alone. **A paragraph's reference is always `\bibref`**, never bare: `187:4.1` as text is no link, and the build refuses it (`study-bare-ref`, 2026-11-05, after Paper 11's review wrote all 49 of its so). **Hebrew is written in logical order** here, first word first: the edition writes it word by word reversed, for XeTeX without bidi, and the draft turns it round.

**A note may carry a figure of the review's own** (Tigran, 2026-11-05, asking for a schematic of the gyroscope at 9:3.3): `\figure{name}` draws `figures/name.svg` inline in the note, where the macro stands, so that the card, the endnote, the List of study notes and the offline copy carry it with the words, with no file of its own. The file is one `<svg class="sfig" viewBox="…">` and nothing else, no script, its strokes and fills in `currentColor`, so that it follows the text's colour in every theme; the build fails on anything else. Its labels are `$...$` inside `<foreignObject>`s (`<div class="lab">$\omega$</div>`), set by `build/texmath.py` as the note's own math is, held to the same set and drawn from the same font, and sized in the figure's units so that they scale with it. What the labels say is part of the note's text, as everything the HTML says is; the file's line breaks between elements become one space each.

**Ties as the accepted usage:** `~` after a title or an abbreviation (`Dr~Sadler`, `Sir~Arthur`, `p.~8`) and inside a reference (`Psalms~104:2`), never through a whole name: words tied together break as one, and `Sir~Arthur~S.\,Eddington` left a gap at the end of the line before it. The build warns of three words or more tied together that are no chapter and verse, and of any tied run longer than 24 characters (`study-long-tie`).

`\cite{key}` is set as `[1]`, numbered within the note, and the card lists the sources a note cites at its foot, in full.

**A key names one work, in every paper** (`build/study.py` `one_work_one_key`): the Bibliography, `/lists/bibliography`, lists each work once, in the order of its key, with every note that cites it, in whichever paper (Tigran, 2026-10-19). So a key begins with the author's surname, as the edition's do (`p001Knudson1`), and a work cited again in a later paper is carried there with the same key and the same `tex`; two works by one author take keys that tell them apart (`Eddington1920`, `Eddington1928`). A key used for two works, or two keys for one, fails the build.

A marker's number runs from 1 through the paper, in the order of the text, and the notes are listed in that order.
