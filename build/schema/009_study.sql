-- The British Study Edition's notes, one reviewed paper at a time
-- (build/study.py, data/study/).  Each note is a footnote of kind 'study',
-- whose marker in the text carries its number; these tables say what the
-- footnote row cannot: the number, where the note came from, what it cites.
--
-- The edition is not read by the build: a paper's file is held to
-- data/study/origins.tsv, and `origin` below is a note's or a source's name
-- in that list.  Until 2026-12-09 study_paper had the edition's commit
-- (study_commit) and study_note whether a note differed from the edition's
-- (edited); nothing read either.

-- A paper whose notes are on the site, and what they were reviewed against.
CREATE TABLE study_paper (
    paper_n      INTEGER PRIMARY KEY,
    file_sha256  TEXT NOT NULL,        -- data/study/NNN.toml, as built
    block_url    TEXT,                 -- Block's chart, as reviewed; NULL: the paper has none
    block_date   TEXT,                 -- 'YYYY-MM-DD': the chart's date, as Block gives it
    n_notes      INTEGER NOT NULL,
    n_dropped    INTEGER NOT NULL,     -- the edition's notes not carried, each with its reason
    ahead        INTEGER NOT NULL      -- 1: its notes were written ahead of the paper's review,
                                       -- which is still to come; the edition's other notes wait
);

-- A source the paper's notes cite: a \bibitem of the edition, as reviewed, or
-- a work the review found a note quoting, which the edition does not list.
CREATE TABLE study_source (
    id      INTEGER PRIMARY KEY,
    paper_n INTEGER NOT NULL REFERENCES study_paper(paper_n),
    key     TEXT NOT NULL,             -- as \cite names it
    origin  TEXT,                      -- the \bibitem it was made from (readers/study.py digest);
                                       -- NULL: added in review
    text    TEXT NOT NULL,
    html    TEXT NOT NULL,
    url     TEXT,                      -- its page where it can be read freely: Tigran's library,
                                       -- from block-sources' originals/LIBRARY.tsv; NULL if none
    UNIQUE (paper_n, key)
);

CREATE TABLE study_note (
    footnote_id  INTEGER PRIMARY KEY REFERENCES footnote(id),
    paper_n      INTEGER NOT NULL REFERENCES study_paper(paper_n),
    num          INTEGER NOT NULL,     -- the marker's number: 1.. in the paper, in reading order
    key          TEXT NOT NULL UNIQUE, -- st<paper>_<section>_<para>_<k>: #fn<key>, #fnref<key>
    origin       TEXT,                 -- the \fnst it was made from; NULL: added in review
    after        TEXT NOT NULL,        -- the words of the press text the marker follows
    human_source INTEGER NOT NULL,     -- 1 where it cites a source or rests on Block's chart
    credit       TEXT,                 -- 'block', or a contributor's name
    corrects     TEXT,                 -- HTML: what the note gives for Block's chart, from the original
    UNIQUE (paper_n, num)
);

CREATE TABLE study_cite (
    footnote_id INTEGER NOT NULL REFERENCES study_note(footnote_id),
    source_id   INTEGER NOT NULL REFERENCES study_source(id),
    ord         INTEGER NOT NULL,      -- [1], [2] ... in the note
    PRIMARY KEY (footnote_id, ord)
);
