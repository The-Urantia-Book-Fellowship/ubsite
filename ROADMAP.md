# What this data makes possible

The survey the project began from, kept because its reasoning is worth more than its list. **It is not the plan.** What is to be done is in the GitHub issues, and what is built is told feature by feature in `ARCHITECTURE.md`. Each item carries its mark: `[built]`, `[partly built]`, `[absorbed]` where another feature took it in, `[set aside]`, or `[an idea]`. The numbers are the survey's own, measured when it was made in October 2026: today's are in `verify/expectations.toml`.

---

## The asset

Three corpora, one address space: `paper:section.paragraph`. The same `\vs` macro addresses `\vs p133 1:3` and `\vs Gen 1:1` alike.

| | |
|---|---|
| text | 14,586 paragraphs · 197 papers · 1,626 sections |
| index | 32,837 entries · 4,736 headwords · **50,758 references** |
| apparatus | the study edition's footnotes and human-source records · the King James Version · a quiz · 84 figures |
| appendices | 436 dated events · 1,351 named beings, persons and places |

**The differentiator**: urantia.org has text and paragraph search, the Fellowship has a reader, Urantiapedia has a wiki and the Paramony's Bible cross-references, ubannotated has Katzen's study edition. *Nobody has the index as live data.* Roughly 3.5 curated concept links per paragraph, made by people over decades. Everything below leans on that.

---

## Tier 1: unique, and the data is already there

**1. The annotated reader.** `[built]`
Every paragraph carries the index entries that cite it. On paper the index runs one way; here it runs both. This is the thing that started the project.

**2. Concept pages for all 4,736 headwords.** `[built]`
Each headword's subtree, its cited paragraphs, its cross-references resolved to links. An encyclopedia of the revelation that nobody had to write, because it was already written, editorially vetted and not machine-derived.

**3. The reading path.** `[built]`
A headword's subentry list is a hand-written outline of a topic across the whole book: a topical anthology of the Urantia Papers compiled by a careful human. Built as `/i/<slug>/read`, a headword's paragraphs each drawn once, in the order of the book, with the entries citing it beside it, and `/i/<slug>/read/theme`, the same paragraphs in the index's own groups (`ARCHITECTURE.md`, Reading paths). Not the outline as printed, one heading to each subentry: most headwords are alphabetical lists, and read in that order the book jumps about.

**4. The chronology as an interactive timeline.** `[partly built]`
Appendix A: **436 dated events**, from *987,000,000,000 years ago* to *1200 A.D.*, each citing paragraphs. `year_sort` is in the database and monotone in document order, which is itself the proof the parse is right. A log-scale scrub from the Andronover nebula to the crucifixion exists nowhere, in any form. Built: `/appendix/A`, the list as printed, with a jump bar by period, and every event beside the paragraphs it cites, in a window onto its neighbours. Still an idea: the timeline itself, on that page and never in place of the list.

**5. Persons, beings and places.** `[partly built]`
Appendices B–F: types of celestial being, named celestial individuals, named mortals, celestial places, and **456 terrestrial places, real geography**. Appendix F is geocodable, so Jesus's Mediterranean journey (Papers 129–134) can be drawn on an actual map. Built: `/appendix/B` to `/F` as printed; nearly every name is an A–Z headword, so the person pages exist as concept pages, each saying which appendix lists it; and the types of being have a chart, `/cosmology`, drawn from Alexander Alyuev's data (`ARCHITECTURE.md`, The chart of the personalities). Still an idea: the map.

**6. What the index does not see.** `[an idea]`
About a tenth of the paragraphs carry no citation naming them precisely, and a few are cited by nothing at all. Not a gimmick heatmap: a research page with the list. It is both a reader's guide to dense territory and an honest advertisement for the index's quality, and it feeds findings back into the index project.

---

## Tier 2: high value, moderate work

**7. Blended search.** `[partly built]`
Index hits and text hits kept apart, never merged into one ranked list, because the scores are incommensurable and a merged list buries the curated result. Text hits default to book order, not relevance, because this is a book. Citation-aware: `101:4.2`, `Paper 61`, `76:2sec` jump rather than search. Built so, with lists of their own for the notes, the 1955 readings, the translations and the Bible. Still an idea: scopes (`index:` `bible:` `jesus:`), filters, `NEAR/n`, and sentence-boundary snippets.

**8. The words of Jesus.** `[partly built]`
**1,267 red-letter spans**, already marked in the press's TeX, where `ubdarkred` is defined as `{gray}{0.0}`: *black in print*. This site is the first place they have ever been red, which is built (Settings' Words of Jesus in red). Still an idea: the words read end to end, searchable, each one citable.

**9. The quiz.** `[built]`
Questions already written and tagged by paper. Some have more than one right answer, and a single-answer model marks correct responses wrong. Built: the quiz is the site's own, in `data/quiz/`, asked a paper at a time and ten at random, with a board for readers who choose to show their results (`ARCHITECTURE.md`, The quiz). Still an idea: spaced repetition.

**10. The variorum layer.** `[partly built]`
"What the 1955 printing said here", as a toggle. Built: each 1955 reading is a ring in the text whose card carries the SRT Committee's decision and reasons (`ARCHITECTURE.md`, The 1955 readings and their reasons). Still an idea: the index's errata.

**11. Two editions, diffed.** `[set aside]`
The press text is authoritative American; the British Study Edition was revised, metricated, Oxford-spelled and science-corrected, and a paragraph-level diff of the two would have been a join. The edition is retired and no build reads it (`DECISIONS.md`, What a build reads): what it held for a reader comes to the site as study notes.

**12. Bible parallels.** `[built]`
The King James Version in the same address space, with its translators' marginal notes. The study notes carry exact verse references, so "show me the scripture this paragraph is quoting" is a join, not a research project. Built: the whole KJV with its notes and the Russian Synodal Bible beside it, a chapter to a page at `/bible`; every Bible reference of a study note a link to its verses; and the reverse join, beside a verse the paragraphs whose notes cite it (`ARCHITECTURE.md`, The Bible). Still an idea: Tigran's Russian notes in `ud`, which cite the Synodal Bible by its own numbers, linked through `/bible/rsb/`.

---

## Tier 3: ambitious

**13. Sources and Antecedents.** `[absorbed]`
The human sources the Papers draw on, as Matthew Block's research found them. They come to the site with the study notes, one reviewed paper at a time: a note that rests on a source quotes it with its page, cites the work in full and credits Block's chart, and the Bibliography lists every work once (`ARCHITECTURE.md`, Study notes; `data/study/README.md`). Two rules decided in advance still hold: parallel reading, **never similarity scores or percentages**, because a score is a claim and invites a fight the site should not be in; and every claim links to primary evidence. Still an idea: reading a source side by side with the paragraph that draws on it.

**14. The concept graph.** `[partly built]`
Co-citation pairs over level-1 headwords. The "cited alongside" strip exists. Do **not** build a force-directed graph of 4,736 nodes first: it will be pretty and say nothing. Earn it with the strip.

**15. Parallel translations.** `[built for Russian]`
The translations are all `\vs`-addressed, so the address space is already language-independent, and the hard part is done. Two steps, Russian first:

1. **The interface in Russian.** `[built]` Both languages are in every page and CSS shows one, so no setting reaches the server and the offline copy stays one copy for every reader (`ARCHITECTURE.md`, The interface in Russian).
2. **Translations beside the text.** `[built]` Three Russian translations, Tigran's own, the Fellowship's and the Foundation's, each joined to our numbering, with their translators' notes: in columns where the window has room and in a fold under each paragraph where it has not, in the reader's order, in search, and offline as a download each (`ARCHITECTURE.md`, Translations beside the text). None of them marks the red letter.

Still an idea: other languages. The Foundation's translations are read by the same reader, each needing its language's hyphenation, a script check and, beyond Latin and Cyrillic, fonts.

**16. A public API and stable permalinks.** `[partly built]`
`/101:4.2` resolves. **`/api/v1/text`** is built: a versioned sync of the whole text, which other sites use to keep their copies in step. It serves the text as public domain, and gives each paragraph the Foundation's numbering beside ours (`ARCHITECTURE.md`, The text API). Still an idea: `/api/v1/reverse/101:4.2`, the entries citing a paragraph, and `cite.parse` as a service. Together they would make the data a commons. The index's licence is settled, CC BY-NC-SA 4.0 with the edition as a whole, so they can be built, the licence marked on what they send.

**17. Reader-proposed index entries** `[an idea]` for the thin paragraphs, feeding the next printing. The website becomes an instrument for editing the book.

---

## What not to build

- **No discussion forum or comments.** Every site in this space has died of its comment section.
- **Nothing that buries the index.** The index *is* the semantic layer, made by people, and it is the entire differentiator. Search by meaning is built beside it, in a window of its own, with the index as one of its routes; nothing, AI or otherwise, replaces the index or mixes into the ordinary search.
- **Do not re-derive the Paramony.** Urantiapedia has 13,000 Bible↔UB cross-references. Differentiate or link out.

---

## Offline

The book is the book. The press project imposes text and index into one press file, and print is better at being a book. The web is for what print cannot do: the reverse index, the timeline, the map, search.

**Work offline** `[built]` keeps the whole site in every browser, the reverse index, search and the reading paths with it, in the site's own typography (`ARCHITECTURE.md`, Work offline).

**The EPUB** `[retired]` carried the reverse index to an e-reader: beneath every paragraph the entries that cite it, and every citation in the index opening its paragraph. It could not carry the site's search, the Show switches, listening or freshness, and a second view to keep working cost time on every feature. Work offline took its place. The last commit that builds it is tagged `epub-last`.
