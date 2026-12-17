"""Open the database and apply the schema, and say what shape it has."""

from __future__ import annotations

import hashlib
import json
import pathlib
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "build" / "schema"

# The number of the database's shape: which tables it has, and which columns
# each (shape(), below).  Written into every database (build.schema_version),
# said by the app of the shape it reads (ubsite/app.py SCHEMA, /healthz), and
# carried by a published build's manifest (tools/builds.py), so that whatever
# reads ub.db by its tables can tell a database it cannot read.  Raised
# whenever the shape changes, with the new shape recorded beside it in
# verify/expectations.toml [schema]: `make check` holds a built database to
# both, and tests/test_schema.py holds the pair to the last commit's (Tigran,
# 2026-12-17; it was a bare 3 that nothing read until then).
SCHEMA_VERSION = 3

# What SQLite keeps under an FTS5 table, by the ends of their names.
SHADOWS = ("_data", "_idx", "_content", "_docsize", "_config")


def connect(path: pathlib.Path) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = OFF")
    con.execute("PRAGMA synchronous = OFF")
    return con


def create(path: pathlib.Path) -> sqlite3.Connection:
    """Build from scratch into a .tmp, never in place."""
    if path.exists():
        path.unlink()
    con = connect(path)
    for f in sorted(SCHEMA.glob("*.sql")):
        con.executescript(f.read_text(encoding="utf-8"))
    return con


def described(con: sqlite3.Connection) -> list:
    """The database's tables by name, each [name, 'table' or 'virtual', its
    columns as [name, type, not null, place in the primary key]].  A search
    table is its declared columns, and what SQLite keeps under it is left
    out.  No index, and nothing of how a table was written: neither changes
    what a reader of the tables must do."""
    rows = con.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table'"
                       " AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    virtual = {name for name, sql in rows if sql.lstrip().upper().startswith("CREATE VIRTUAL TABLE")}
    out = []
    for name, _sql in rows:
        if any(name == v + end for v in virtual for end in SHADOWS):
            continue
        cols = [[c[1], c[2].upper(), int(c[3]), int(c[5])]
                for c in con.execute(f'PRAGMA table_xinfo("{name}")') if c[6] != 1]
        out.append([name, "virtual" if name in virtual else "table", cols])
    return out


def shape(con: sqlite3.Connection) -> str:
    """The SHA-256 of described(): the shape SCHEMA_VERSION is the number of."""
    return hashlib.sha256(json.dumps(described(con), separators=(",", ":")).encode("utf-8")).hexdigest()
