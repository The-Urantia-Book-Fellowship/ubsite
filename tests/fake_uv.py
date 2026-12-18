"""A stand-in for uv, for the tests of what makes a venv: deploy/deploy.sh's
venv() and tools/host.py's venv().

It does what those ask of uv, as uv lays it out, and nothing more:
`python install --no-bin V` makes UV_PYTHON_INSTALL_DIR/cpython-V-linux-x86_64-gnu
with an interpreter in it that says V; `venv [-q] --python V [PATH]` makes PATH
(.venv by default) with its bin/python a link to that interpreter, which it
installs first where it is not there, as uv fetches a Python it lacks, and
refuses where PATH is there already; `pip sync` does nothing.  Every call is
written, one to a line, to the file UV_LOG names.
"""

from __future__ import annotations

import pathlib

SCRIPT = r"""#!/bin/sh
set -e
echo "$*" >> "$UV_LOG"
case "$1 $2" in
  "python install")
    v=$(eval echo \${$#})
    d="$UV_PYTHON_INSTALL_DIR/cpython-$v-linux-x86_64-gnu/bin"
    mkdir -p "$d"
    printf '#!/bin/sh\necho %s\n' "$v" > "$d/python3.12"
    chmod 755 "$d/python3.12" ;;
  venv\ *)
    shift
    at=.venv
    while [ $# -gt 0 ]; do
      case "$1" in
        --python) v=$2; shift 2 ;;
        -*) shift ;;
        *) at=$1; shift ;;
      esac
    done
    py="$UV_PYTHON_INSTALL_DIR/cpython-$v-linux-x86_64-gnu/bin/python3.12"
    [ -x "$py" ] || { mkdir -p "${py%/*}"; printf '#!/bin/sh\necho %s\n' "$v" > "$py"; chmod 755 "$py"; }
    [ ! -e "$at" ] || { echo "a venv is there already" >&2; exit 2; }
    mkdir -p "$at/bin"
    ln -s "$py" "$at/bin/python" ;;
esac
"""


def write(into: pathlib.Path) -> pathlib.Path:
    """The stand-in, as an executable `uv` in `into`."""
    at = into / "uv"
    at.write_text(SCRIPT)
    at.chmod(0o755)
    return at


def calls(log: pathlib.Path) -> list[str]:
    return log.read_text().splitlines() if log.is_file() else []
