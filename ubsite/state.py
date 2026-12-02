"""Where the site keeps what it writes: var/state/.

Everything else under var/ is made by a build and shipped by a deploy, the
database, the offline copy, the model, and the service only reads it.  What it
writes is here and nowhere else: the visit counter's record (visits.py), the
accounts with their nightly copies and the host's own secrets for them
(account.py), the quiz's board, which is kept with the accounts since
2026-12-02 (board.py; and board.v, an empty file whose time says when the
board last changed), and the hash of the /stats password (stats.py).  So this
directory is, exactly, what a host holds that no build can make again, and
what is backed up.

On a host the service runs as a user of its own, `ubsite`, which owns this
directory and nothing else: the code and all that a deploy ships are the
deploying user's, and the unit lets the service write here alone (deploy/
ubsite.service, deploy/README.md; Tigran, 2026-11-29).  The path is the same in
a working tree and on a host, relative to the tree, so that no environment
variable names it and a command run from the tree cannot look in another
place.  Until that day these files lay in var/ itself, beside the database.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATE = ROOT / "var" / "state"
