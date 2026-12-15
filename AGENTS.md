# Working on ubsite

## Session continuity

`var/codex/` holds Codex's notes. If you are Codex, read `var/codex/MEMORY.md` and `var/codex/next-session.md` at the start of each session, if present, and follow the index to the relevant notes. Check the current branch, HEAD and working tree before relying on a handoff. Treat old notes as context. The current request determines what to do.

When asked to save progress or prepare to resume, update the relevant topic notes and your `next-session.md`. Record decisions, remaining questions, changes, checks and the next concrete step. Keep the index current. Preserve unrelated sessions' notes. Keep these files private and free of credentials. Never stage them.

More than one agent works in this checkout. Another agent keeps its notes where its own instructions say, and what this section says of `var/codex/` is not for it: it may read those notes where they are newer than its own, and writes only in its own.

## Project guidance

Start with `CLAUDE.md` §§0–2, 6 and 8. Before changing a feature, use §§3, 7 and 8 to find its implementation in `ARCHITECTURE.md`, past failures in `TRAPS.md` and editorial decisions in `DECISIONS.md`. Read those sections in full. Ask Tigran before reversing a recorded decision. Use `OPERATIONS.md` for setup, every command, updating the site and deploying it, and `deploy/README.md` for the steps on a host that need root. `README.md` is the front page for a visitor. `ROADMAP.md` is the survey the project began from, not the plan.

What is to be done is in the GitHub issues, the project's only tracker. Where a document names a file, a command or a way of working that the tree no longer has, believe the tree and mend the document.

## Privilege

Never run `sudo`, or any other privilege escalation, without asking first and getting an explicit yes. This holds on every machine, and inside an `ssh` command as much as at a local prompt. If a step needs root, stop, name the command and why, and hand Tigran the exact commands to run, one short command to a line. Do not route around the need. A script of the project that itself escalates, as `deploy/deploy.sh` does to restart the unit, is not this rule. Commands such a script only prints for a person to run are.

## Protect the sources and checkout

- Check `git status --short` first. Other sessions may edit the same files or rebuild the database. Check running jobs and `make sources` before rebuilding. A rebuild can pick up a new upstream revision.
- Preserve ignored files. Some are irreplaceable master material. Never use `git clean -x`, `git stash --all` or replace the checkout with a fresh clone. Dry-run any sync that deletes files and review every deletion.
- Never write into source repositories, even their generated directories. Only `build/config.py` reads `sources.toml`. Route source reads through `build/readers/_io.py`. Vendor code by value and review updates separately.
- Report source errors prominently with exact locations. A known error is mended, in its master where that is ours and by a declared substitution in the build where it is not. The Uversa Press reading is authoritative. The retired Study Edition is for research only.

## Follow the data

The Uversa Press index connects concepts to paragraphs in both directions. Keep parsing, verification and derived relationships in `build/`. The reader and API consume `var/ub.db`. Trace a change from `build/readers/` through `build/load.py`, `build/schema/` and `build/derive.py` to `ubsite/queries.py`, routes in `ubsite/app.py` and templates.

- Fail on unknown macros, unclaimed input or invalid references. Stripping HTML tags must recover the stored paragraph or index text byte for byte. Draw decorative markers in CSS. Keep `data/slugs.tsv` append-only.
- Preserve meaningful HTML without JavaScript. Declare settings in `ubsite/settings.py` and apply them in the browser. Render both English and Russian interface strings through the localization helpers and `ubsite/ru.toml`. Size surrounding controls in em. Check new pages at Width set to Full and on narrow screens.
- Keep routes and searches in sync with `ubsite/static/offline-core.js`. Search by meaning has a server-only answer. Preserve deterministic page bytes and append-only worker commands and state fields so older copies keep working.
- Every number a gate asserts is recorded in `verify/expectations.toml`: look a count up there, and keep counts out of the documents.

## Verify and hand off

- For initial setup use `make venv`. Run `make data` for build or data changes, then `make embed` where the text, the index, the study notes or the Bible moved, since `make check` fails on Search by meaning's units that are not today's without it, then `make check` for verification gates. Run `make test` for unit tests and source protections, the documents' among them (`tests/test_docs.py`). Use `make paranoid` to verify source trees survive a build unchanged.
- For offline parity run `make offline` with Node available. `make e2e` includes that build and runs the Chrome checks. Avoid concurrent database rebuilds during these checks.
- For a requested LAN preview use `make serve HOST=0.0.0.0` on port 8130. Check for an existing server first because the target stops it. Leave the preview running for review. Use `make stop` when needed.
- Keep Markdown paragraphs on one line each. Add a short plain sentence for each reader-visible change at the top of the appropriate Unreleased heading in `ChangeLog.md`. The site displays these entries. Describe source revisions from the database diff.
- Let Tigran look at anything a reader will see before proposing its commit: give him the preview's address.
- When asked to commit, wait for checks to pass, stage only your own changes and inspect `git diff --cached`. Keep the commit message brief: a short subject and a few plain sentences. For work on an open issue end it `Part of #N.`, and `Closes #N` only in the commit that completes it.
