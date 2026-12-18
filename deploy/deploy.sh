#!/usr/bin/env bash
# Push ubsite to its hosts and restart it there: the VPS behind sigmaai.au
# (ubsite.sigmaai.au), reached by that name, and van, at home (ubsite.ddns.net,
# since 2026-11-29; pi5 before, last deployed to on 2026-11-23).  Each deploy
# gives every host the same build.
#
#   ./deploy/deploy.sh                 build the database here, ship it to every host, restart
#   ./deploy/deploy.sh sigmaai.au      the same, to that host alone
#   ./deploy/deploy.sh --no-data       ship code only, leave the database and the offline copy alone
#   ./deploy/deploy.sh --no-restart    ship, do not restart
#   ./deploy/deploy.sh --audio         also copy the AI voice (var/audio/ai, ~4 GB) first
#   ./deploy/deploy.sh --allow-dirty   ship a database built from uncommitted press files
#
# On a host the site runs as a user of its own, `ubsite`, which owns what the
# service writes, var/state, and nothing else (since 2026-11-29).  This script
# logs in as the deploying user, who owns the code and everything it ships, and
# is a member of that user's group; what must be done as `ubsite`, a copy of
# the board or the accounts, it does by `sudo -n -u ubsite`, which the sudoers
# drop-in allows.  The first deploy to a host is `--no-restart`, between the
# two blocks of root steps in deploy/README.md.
#
# The three source repositories are NOT on the hosts, and do not need to be:
# the database is the artifact. `make data` runs here, where the LaTeX lives,
# and var/ub.db is shipped. The hosts need no TeX, no sources, and no build.
#
# Everything below is unprivileged. The steps that need root are listed in
# deploy/README.md and are not run from here -- see that file for why.
set -euo pipefail

HOSTS="${UBSITE_HOSTS:-sigmaai.au van}"
# The hosts that answer Search by meaning (ubsite/meaning.py): the model, 2.3
# GB, and var/embed.db go to these alone, and each must give the service 6G
# (deploy/ubsite.service MemoryMax; deploy/README.md).
EMBED_HOSTS="${UBSITE_EMBED_HOSTS:-sigmaai.au van}"
EMBED_NEEDS=6442450944                          # 6G, in bytes, as systemctl says it
# Everything of the site's on a host is under $BASE, which is the deploying
# user's: the tree the unit runs ($DEST), the staged copy beside it, uv's
# Python and uv's cache.  Under /home, the big disk on the machines made from
# Tigran's image, whose / is small; and not in the deploying user's own home,
# which is closed to the user the service runs as.  The unit names $DEST too
# (deploy/ubsite.service; tests/test_deploy.py holds the two to each other).
BASE="${UBSITE_BASE:-/home/ubsite/srv}"
DEST="${UBSITE_DEST:-$BASE/app}"
STATE="$DEST/var/state"                         # all the service writes (ubsite/state.py)
RUNAS=ubsite                                    # the user it runs as, which owns $STATE
# The service's root: a bare directory of root's, in which the unit puts what
# the service may see (deploy/ubsite.service RootDirectory; tests/test_deploy.py
# holds the two to each other).  Nothing is deployed there.
SEES="${UBSITE_SEES:-/home/ubsite/root}"
UV="${UBSITE_UV:-}"                             # uv on the host; found there where this is empty
PORT="${UBSITE_PORT:-8130}"                     # 8000 is taken on the VPS
BUILD=1
RESTART=1
AUDIO=0
ALLOW_DIRTY=0
CHOSEN=""

for arg in "$@"; do
    case "$arg" in
        --no-data)    BUILD=0 ;;
        --no-restart) RESTART=0 ;;
        --audio)      AUDIO=1 ;;
        --allow-dirty) ALLOW_DIRTY=1 ;;
        -*) echo "usage: $(basename "$0") [--no-data] [--no-restart] [--audio] [--allow-dirty] [host...]" >&2; exit 2 ;;
        *)  CHOSEN="$CHOSEN $arg" ;;
    esac
done
[ -n "$CHOSEN" ] && HOSTS="$CHOSEN"

# The address for big copies.  van has a fast link of its own, vanf; the
# VPS is reached over the internet whatever its name.
copy_host() {
    if [ -n "${UBSITE_COPY_HOST:-}" ]; then echo "$UBSITE_COPY_HOST"
    elif [ "$1" = van ]; then echo vanf
    else echo "$1"; fi
}

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"

# Refuse to deploy this tree onto itself. libnodes learned this the hard way:
# on a box that is both the development machine and the deployment, the reflex
# `./deploy/deploy.sh` becomes an rsync --delete against a live tree.
for HOST in $HOSTS; do
    if [ "$(hostname -s)" = "$HOST" ] && [ "$HERE" = "$DEST" ]; then
        echo "refusing: this IS $HOST:$DEST" >&2
        exit 1
    fi
done

if [ "$BUILD" = 1 ]; then
    # This machine's recordings against their lists in data/audio/, by name
    # and size (tools/audio/check.py).  The build did this itself until
    # 2026-12-16 and reads the lists alone now, so that a machine without the
    # recordings can build (GitHub issue 12); but the compact copies are
    # shipped from here, and a wrong one must stop the deploy before it is
    # sent over a host's good one.  Each host's own are held to the database
    # further down, as before.
    echo "==> the recordings here, against data/audio/"
    .venv/bin/python -m tools.audio.check
    echo "==> building the database here"
    make data
    # Search by meaning's vectors, of the texts just built: what has changed
    # is embedded here on the CPU, and where that is the whole book the step
    # stops and names the 3090's (`make embed GPU=1`).  Before the gates, of
    # which it is one.
    make embed
    make check
    make offline
fi

# A dirty build: press read from a working tree that differs from the commit it
# records (build/config.py _dirty), so that commit could not build what would go
# live.  The footer said "dirty" until 2026-10-18; now /healthz alone would, so
# it is refused here unless asked for (Tigran, 2026-10-18).  Checked on what the
# database records, so a press edit made during the build counts too.
if [ "$BUILD" = 1 ]; then
    RC=0
    DIRTY="$(.venv/bin/python -m build dirty var/ub.db)" || RC=$?
    if [ "$RC" = 3 ] && [ "$ALLOW_DIRTY" = 1 ]; then
        echo "==> shipping a dirty build, as asked (--allow-dirty); /healthz will say so:"
        echo "$DIRTY"
    elif [ "$RC" = 3 ]; then
        echo "refusing: the database was built from source files that are not committed," >&2
        echo "          so the commit /healthz would name could not build it again:" >&2
        echo "$DIRTY" >&2
        echo "          Deploy once they are committed; or, if the build reads none of them," >&2
        echo "          ./deploy/deploy.sh --allow-dirty ships it as it is." >&2
        exit 1
    elif [ "$RC" != 0 ]; then
        echo "refusing: could not tell whether the database is dirty (build dirty: $RC)" >&2
        exit 1
    fi
fi

# The text API's versions (data/text/, build/versions.py).  A site syncing with
# it keeps the number it was sent, so a number that reaches a host must never be
# made again for other text.  An uncommitted ledger can be: a checkout or a
# reset throws it away, and the next build hands out the same number.
if [ -n "$(git status --porcelain -- data/text)" ]; then
    echo "refusing: data/text/ holds a text version that is not committed." >&2
    echo "          Commit it with the change that made it, then deploy." >&2
    git status --short -- data/text >&2
    exit 1
fi

# The study notes the site shows are the reviewed copies in data/study/ (build/
# study.py).  One not committed was never looked at as a whole, and a checkout
# would lose the review that the hosts are already showing.
if [ -n "$(git status --porcelain -- data/study)" ]; then
    echo "refusing: data/study/ holds reviewed notes that are not committed." >&2
    echo "          Commit the paper's review, then deploy." >&2
    git status --short -- data/study >&2
    exit 1
fi

# The quiz's ledger (build/quiz.py): each question's id for ever, and the
# rulings on what answers it.  An id given and not committed could be given
# again to another question by the next checkout, and the board keeps answers
# by id.
if [ -n "$(git status --porcelain -- data/quiz)" ]; then
    echo "refusing: data/quiz/ holds the quiz's ledger, not committed." >&2
    echo "          Commit it, then deploy." >&2
    git status --short -- data/quiz >&2
    exit 1
fi

# The chart of the personalities (build/cosmo.py): the snapshot of its author's
# repository, and the reviewed table of its headwords.  A snapshot not
# committed was not reviewed, and the commit of his it was made at is on no
# record here; nor does his chart go live before it is on ours.
if [ -n "$(git status --porcelain -- data/cosmology)" ]; then
    echo "refusing: data/cosmology/ holds the chart's snapshot, or its headwords, not committed." >&2
    echo "          Review the diff and commit it, then deploy." >&2
    git status --short -- data/cosmology >&2
    exit 1
fi
if [ -n "$(git status --porcelain -- data/kjv data/rsb data/bible.toml)" ]; then
    echo "refusing: data/kjv/, data/rsb/ and data/bible.toml hold the Bible's copies, not committed." >&2
    echo "          Review the diff and commit it, then deploy." >&2
    git status --short -- data/kjv data/rsb data/bible.toml >&2
    exit 1
fi

# Matthew Block's lists (data/block/, build/study.py): the charts the reviewed
# papers' notes are held to, and the map of the works that can be read in the
# library, whose pages the Bibliography links.  A list not committed is on no
# record: the database would name, by its SHA-256, a file no checkout has.
if [ -n "$(git status --porcelain -- data/block)" ]; then
    echo "refusing: data/block/ holds a list that is not committed." >&2
    echo "          Review the diff and commit it, then deploy." >&2
    git status --short -- data/block >&2
    exit 1
fi

# The home page's passages of the moment (build/passage.py): a list Tigran
# rules, a line at a time or a part whole.  One made for a look at the page before he has ruled
# says so in its first lines (tools/passages/apply.py rule --accept), and one
# not committed was not reviewed either.
if [ -n "$(git status --porcelain -- data/passages.tsv)" ] || grep -q 'NOT YET RULED' data/passages.tsv 2>/dev/null; then
    echo "refusing: data/passages.tsv is not committed, or holds passages not yet ruled." >&2
    echo "          Rule them in var/passages/review.md, run tools/passages/apply.py rule, commit, then deploy." >&2
    git status --short -- data/passages.tsv >&2
    exit 1
fi

# What a host's tree keeps that no deploy sends, and so never deletes: the copy
# to $NEXT leaves them out, and the swap from $NEXT into $DEST leaves them be.
# And two directories of this machine's own tools, which git ignores by a rule
# of the user's and not the repository's, so that the list of untracked files
# below does not name them: the plans the work is done from (.claude/, in the
# project since 2026-11-28) and an editor's settings.  Neither is the site's.
# And data/block/ whole: a host reads nothing there, and beside its lists are
# 900 MB that the repository ignores (.gitignore), which the list of untracked
# files does not name either.  And docs/, the pictures of README.md
# (tools/readme_shots.py), which GitHub shows and no host reads.  And three
# directories that Codex's sandbox lays empty at the top of the tree it works
# in, .agents/, .aws/ and .codex/: git sees no empty directory, so the list of
# untracked files does not name them either, and the deploys of 2026-12-15 put
# them on both hosts.
EXCLUDES=(--exclude '.git/' --exclude '.venv/' --exclude '__pycache__/' --exclude 'var/'
          --exclude 'export/' --exclude 'data/art/*.jpeg'
          --exclude 'data/block/' --exclude 'docs/' --exclude '.claude/' --exclude '.obsidian/'
          --exclude '.agents/' --exclude '.aws/' --exclude '.codex/')
NEXT="$DEST.next"

# The venv, synced to the requirements staged in $NEXT before any of it is
# live.  Created where it is not there, or is of another Python than the one
# $NEXT/.python-version pins, and otherwise only synced: uv 0.12 refuses to
# create a venv over an existing one, so an unconditional `uv venv` failed
# every deploy but the first.  A venv is the pin's where its python links into
# the directory uv keeps that version in, cpython-<pin>-..., or, for a pin of a
# minor version alone, into one of its patches': a pin of a patch names that
# patch's own, a pin of a minor version the link uv moves to the newest patch
# it installed (trap 107).  Compiled, because the service
# cannot write into its tree, and would otherwise compile every module it
# imports at every start.
#
# Its interpreter is uv's own Python, kept in $BASE/python and not where uv
# keeps one by default, the deploying user's ~/.local/share/uv: the venv's
# python is a link to it, and the user the service runs as cannot follow a link
# into a home that is closed to it.  uv's cache is in $BASE too, on the same
# disk as the venv, which it then fills by hard links, and off the small /.
venv() {
    echo "==> venv on $1"
    ssh "$1" "set -e; cd $DEST
        uv=${UV:-\$(command -v uv || echo \$HOME/.local/bin/uv)}
        export UV_PYTHON_INSTALL_DIR=$BASE/python UV_CACHE_DIR=$BASE/cache
        pin=\$(cat $NEXT/.python-version)
        case \$(readlink .venv/bin/python || true) in
            */cpython-\$pin-*/*|*/cpython-\$pin.*-*/*) [ -x .venv/bin/python ] || rm -rf .venv ;;
            *) rm -rf .venv ;;
        esac
        if [ ! -x .venv/bin/python ]; then
            echo \"    a venv of Python \$pin\"
            \$uv python install -q --no-bin \$pin
            \$uv venv -q --managed-python --python \$pin
        fi
        \$uv pip sync -q --compile-bytecode $NEXT/requirements.txt
        py=\$(readlink -f .venv/bin/python)
        case \$py in
            $BASE/*) ;;
            *) echo \"FAILED: the venv's interpreter is \$py, outside $BASE, where the service cannot run it\" >&2; exit 1 ;;
        esac"
}

# What a host must be before anything is copied to it: the two blocks of root
# steps in deploy/README.md, read here without root.  Each stops the deploy
# with the step that is missing.  The unit's own are left for a deploy that
# restarts it: the first to a host does not, the unit being installed after it.
ready() {
    local HOST="$1" facts f
    facts=$(ssh "$HOST" "
        echo user=\$(getent passwd $RUNAS | cut -d: -f1)
        echo member=\$(id -nG | tr ' ' '\\n' | grep -cx $RUNAS)
        echo base=\$([ -d $BASE ] && [ -w $BASE ] && echo ok)
        echo state=\$(stat -c %U $STATE 2>/dev/null)
        echo runas=\$(sudo -n -u $RUNAS true 2>/dev/null && echo ok)
        echo unit_user=\$(systemctl show ubsite -p User --value 2>/dev/null)
        echo unit_dir=\$(systemctl show ubsite -p WorkingDirectory --value 2>/dev/null)
        echo sees=\$([ -d $SEES ] && echo ok)
        echo unit_root=\$(systemctl show ubsite -p RootDirectory --value 2>/dev/null)
        echo unit_root_there=\$(d=\$(systemctl show ubsite -p RootDirectory --value 2>/dev/null); [ -n \"\$d\" ] && [ -d \"\$d\" ] && echo ok)
        cd /etc/systemd/system 2>/dev/null && sha256sum ubsite.service ubsite-backup.service ubsite-backup.timer 2>/dev/null | sed 's/^/sum=/'
        true")
    fact() { echo "$facts" | sed -n "s/^$1=//p"; }
    stop() {
        echo "STOPPED: on $HOST, $1" >&2
        echo "         Nothing was copied.  deploy/README.md, The root steps: $2." >&2
        exit 1
    }
    [ "$(fact user)" = "$RUNAS" ] || stop "there is no user '$RUNAS', which the service runs as" "block A"
    # A group joined counts from the next login, and ssh may be keeping a
    # connection from before open and using it again (ControlMaster): then the
    # host still gives the old groups, to every command, until it is closed.
    [ "$(fact member)" = 1 ] || stop "the deploying user is not in the group '$RUNAS', and could not read what the service writes (if block A is done: ssh -O exit $HOST, to close a connection kept open from before it)" "block A"
    [ "$(fact base)" = ok ] || stop "$BASE is not there, or not the deploying user's to write in" "block A"
    # The unit in this tree runs the service in a root of its own, $SEES.  A
    # host set up before that (2026-11-29) has no such directory and goes on
    # running the unit it has; said at every deploy until it is there, since the
    # tree's unit installed without it would not start.
    [ "$(fact sees)" = ok ] || echo "==> WARNING: on $HOST there is no $SEES, which this tree's unit runs the service in: make it before that unit is installed (deploy/README.md, The root steps, block A, its last line)"
    [ "$RESTART" = 1 ] || return 0
    [ "$(fact state)" = "$RUNAS" ] || stop "$STATE is not there, or not ${RUNAS}'s: the service has nowhere to write" "block B"
    [ "$(fact runas)" = ok ] || stop "the deploying user may not run a command as '$RUNAS' (sudo -n -u $RUNAS), and could not copy the board or the accounts" "block B, the sudoers drop-in"
    if [ "$(fact unit_user)" != "$RUNAS" ] || [ "$(fact unit_dir)" != "$DEST" ]; then
        # The check that matters most: a restart of a unit that runs another
        # tree brings that tree up again, and /healthz there says ok.
        stop "the unit runs as '$(fact unit_user)' in '$(fact unit_dir)', not as '$RUNAS' in $DEST: a restart would bring up another tree, not the one deployed" "block B"
    fi
    # And the other failure a restart would bring: the installed unit names a
    # root that is not there, and would not start at all.
    if [ -n "$(fact unit_root)" ] && [ "$(fact unit_root_there)" != ok ]; then
        stop "the unit runs the service in '$(fact unit_root)', which is not there: restarted, it would not start, and the site would be down" "block A, its last line"
    fi
    for f in ubsite.service ubsite-backup.service ubsite-backup.timer; do
        if [ "$(fact sum | awk -v f="$f" '$2 == f {print $1}')" != "$(sha256sum "deploy/$f" | cut -d' ' -f1)" ]; then
            echo "==> WARNING: on $HOST the installed $f is not this tree's deploy/$f: a root step, deploy/README.md, The root steps (block B, its install line)"
        fi
    done
}

# A copy of one of a host's own databases, var/state/$2.db, made beside it as
# var/state/$2-backup.db: by SQLite's own backup, so that it is whole whatever
# the site is writing meanwhile, whatever build the host is running, and as
# the user the service runs as, which owns them.  (Both are WAL, and a reader
# with no right to write in their directory cannot open one for certain.)
# The deploying user reads the copy, being of that user's group.
copy_made() {
    ssh "$1" "cd $DEST && sudo -n -u $RUNAS $DEST/.venv/bin/python -c 'import os, sqlite3, sys
os.umask(0o027)
src, dst = (\"var/state/\" + sys.argv[1] + end for end in (\".db\", \"-backup.db\"))
if os.path.exists(dst): os.remove(dst)
sqlite3.connect(src).backup(sqlite3.connect(dst))' $2"
}

# The staged code into the live tree, on the host itself: seconds, and only
# once everything else is there.  With --no-restart too, as before.  By
# checksum, which a local copy of a few megabytes can afford: rsync's quick
# check passes over a file of the same size and time.
code_in() {
    echo "==> the code from $NEXT into $DEST"
    ssh "$1" "rsync -a --checksum --delete ${EXCLUDES[*]@Q} $NEXT/ $DEST/"
    # The tree is the deploying user's, and the service reads it as another
    # user, in no group of the owner's: so by what a file allows everyone.  One
    # that came closed (a 0600 file among the sources, a directory made under
    # another umask) would be a page that fails, found by a reader.
    local closed
    closed=$(ssh "$1" "find $DEST $BASE/python -path $STATE -prune -o \\( -type f ! -perm -o+r -o -type d ! -perm -o+rx \\) -print 2>/dev/null | head -5")
    if [ -n "$closed" ]; then
        echo "FAILED: on $1 the user the service runs as cannot read:" >&2
        echo "$closed" >&2
        echo "        chmod o+r (o+rx for a directory) there, as the deploying user, and deploy again." >&2
        exit 1
    fi
}

# One host: everything from here on is done once for each, with what was built above.
# Whether a host answers Search by meaning.
embeds() {
    case " $EMBED_HOSTS " in *" $1 "*) return 0 ;; esac
    return 1
}

ship() {
    local HOST="$1"
    local COPY_HOST
    COPY_HOST="$(copy_host "$HOST")"
    echo
    echo "=== $HOST"

    # Before anything is copied: the model in two workers needs the memory
    # the unit allows, and a service killed for want of it takes the site
    # down with it.  Read without root; raising it is a root step.
    if [ "$BUILD" = 1 ] && embeds "$HOST"; then
        local max
        max=$(ssh "$HOST" "systemctl show ubsite -p MemoryMax --value" 2>/dev/null || true)
        if [ "$max" != "infinity" ] && { [ -z "$max" ] || [ "$max" -lt "$EMBED_NEEDS" ]; }; then
            echo "STOPPED: on $HOST the service's MemoryMax is ${max:-unknown}, and Search by meaning needs 6G." >&2
            echo "         Nothing was copied.  The unit there is not this tree's: deploy/README.md," >&2
            echo "         The root steps, block B's install line, and then, as root," >&2
            echo "           systemctl daemon-reload && systemctl restart ubsite" >&2
            echo "         Or UBSITE_EMBED_HOSTS=\"\" $0 ... to deploy without Search by meaning." >&2
            exit 1
        fi
    fi

    echo "==> rsync to $HOST:$NEXT, swapped in just before the restart"
    # Excluded: .venv (per-architecture, the target builds its own), var/ except the
    # database, and everything only the build needs.  So is a file git neither
    # tracks nor ignores, being in no commit: a draft beside the code, an editor's
    # swap file (INTEGRATION.md, 2026-10-19).  What the build makes is ignored, and goes.
    # A host serves the database and never holds a source: the Foundation's zips,
    # which lay in this tree until 2026-12-17, ignored and left behind by a rule
    # here, are in the Fellowship's private repository, outside it.
    #
    # Into $NEXT, beside the live tree, and into it only once everything else is
    # there, the moment before the restart (code_in, below).  Until 2026-11-09 it
    # went into the live tree first: Jinja reads a changed template at once and
    # l10n a changed ru.toml, so for the minutes the database and the offline
    # copy took, the old Python drew the new templates (a4cdc0f's `sites|tojson`
    # would have failed every page), and for good where a step after failed.
    local -a untracked=()
    while IFS= read -r f; do untracked+=(--exclude "/$f"); done \
        < <(git -C "$HERE" ls-files --others --exclude-standard)
    ssh "$HOST" "mkdir -p $DEST"
    rsync -az --delete "${EXCLUDES[@]}" "${untracked[@]}" "$HERE"/ "$HOST:$NEXT"/

    # The visit counter's place database (`make geoip`, monthly), which the rsync
    # above skips with the rest of var/.  rsync writes a temporary file and renames
    # it, so a worker that has the old one mapped keeps reading it, and opens the new
    # one when it sees the change of mtime.  Unchanged, nothing is sent.
    local GEO=var/geoip/dbip-city-lite.mmdb
    if [ -f "$GEO" ]; then
        echo "==> $GEO ($(du -h "$GEO" | cut -f1))"
        ssh "$COPY_HOST" "mkdir -p $DEST/var/geoip"
        rsync -a "$GEO" "$COPY_HOST:$DEST/$GEO"
    else
        echo "    (no $GEO here: visits on $HOST are counted without places; make geoip)"
    fi

    if [ "$AUDIO" = 1 ]; then
        # The AI voice is made here, under var/, which the rsync above skips.  To
        # the same relative path on the host, adding and never deleting: a page
        # opened before the new database goes live still plays the files the old
        # one named.  The old files are pruned below, one deploy later.
        echo "==> AI voice to $COPY_HOST:$DEST/var/audio/ai ($(du -sh var/audio/ai | cut -f1))"
        ssh "$COPY_HOST" "mkdir -p $DEST/var/audio/ai"
        rsync -a --info=progress2 var/audio/ai/ "$COPY_HOST:$DEST/var/audio/ai/"
    fi

    if [ "$BUILD" = 1 ]; then
        # The recordings' compact copies (2026-11-22; tools/audio/compact.py,
        # sources.toml `compact`), made here under var/, which the rsync above
        # skips: to the same relative path on the host, adding and never
        # deleting, as the AI voice's.  1.85 GB the first time; after that a
        # listing, the copies never changing.
        local croot
        for croot in $(sqlite3 var/ub.db "SELECT compact_root FROM audio_source WHERE compact_root IS NOT NULL ORDER BY id"); do
            echo "==> compact recordings to $COPY_HOST:$DEST/$croot ($(du -sh "$croot" | cut -f1))"
            ssh "$COPY_HOST" "mkdir -p $DEST/$croot"
            rsync -a --info=progress2 --exclude '*.part' "$croot"/ "$COPY_HOST:$DEST/$croot/"
        done

        # The database names every recording it will serve; the host must hold
        # exactly those files, at the path the database records -- a relative one
        # under $DEST.  By size, which is cheap and catches a missing or truncated
        # copy; the SHA-256s are in data/audio/<key>-files.tsv for when that is
        # not enough.  And each compact copy, under the reading's compact_root.
        local key root want have missing closed
        for key in $(sqlite3 var/ub.db "SELECT key FROM audio_source ORDER BY id"); do
            root=$(sqlite3 var/ub.db "SELECT root FROM audio_source WHERE key='$key'")
            case "$root" in /*) ;; *) root="$DEST/$root" ;; esac
            echo "==> recordings ($key) on $HOST at $root"
            want=$(sqlite3 -separator ' ' var/ub.db \
                "SELECT f.name, f.bytes FROM audio_file f JOIN audio_source s ON s.id=f.source_id
                  WHERE s.key='$key'" | LC_ALL=C sort)
            # A missing directory is an empty list, reported below, not a silent
            # exit: under pipefail a failing ssh would end the script here.
            have=$(ssh "$HOST" "{ cd '$root' 2>/dev/null && find . -name '*.mp3' -printf '%P %s\n'; } || true" | LC_ALL=C sort)
            missing=$(LC_ALL=C comm -23 <(echo "$want") <(echo "$have") | head -5)
            if [ -n "$missing" ]; then
                echo "FAILED: $HOST lacks, or has a different size of, recordings the database serves:" >&2
                echo "$missing" >&2
                [ "$key" = ai ] && echo "(./deploy/deploy.sh --audio copies the AI voice)" >&2
                exit 1
            fi
            # And readable by the user the service runs as, which is not their
            # owner: Merritt Horn's came off the disc as 0400, the owner's
            # alone, and were so on every host until 2026-11-29.
            closed=$(ssh "$HOST" "find '$root' \\( -type f ! -perm -o+r -o -type d ! -perm -o+rx \\) -print 2>/dev/null | wc -l")
            if [ "$closed" != 0 ]; then
                echo "FAILED: on $HOST the user the service runs as cannot read $closed of the files and directories under $root." >&2
                echo "        As their owner there:  chmod -R o+rX '$root'" >&2
                exit 1
            fi
            echo "    $(echo "$want" | wc -l) files present, readable by the service"
            croot=$(sqlite3 var/ub.db "SELECT COALESCE(compact_root, '') FROM audio_source WHERE key='$key'")
            [ -n "$croot" ] || continue
            want=$(sqlite3 -separator ' ' var/ub.db \
                "SELECT c.name, c.bytes FROM audio_compact c JOIN audio_file f ON f.id=c.file_id
                   JOIN audio_source s ON s.id=f.source_id WHERE s.key='$key'" | LC_ALL=C sort)
            have=$(ssh "$HOST" "{ cd '$DEST/$croot' 2>/dev/null && find . -name '*.webm' -printf '%P %s\n'; } || true" | LC_ALL=C sort)
            missing=$(LC_ALL=C comm -23 <(echo "$want") <(echo "$have") | head -5)
            if [ -n "$missing" ]; then
                echo "FAILED: $HOST lacks, or has a different size of, compact copies the database serves:" >&2
                echo "$missing" >&2
                exit 1
            fi
            echo "    $(echo "$want" | wc -l) compact copies present"
        done

        # The AI files the database being replaced names: kept through this
        # deploy for pages already open, pruned at the next.
        local LIST="SELECT s.root || '/' || f.name FROM audio_file f JOIN audio_source s ON s.id=f.source_id WHERE s.key='ai'"
        local served
        served=$(ssh "$HOST" "cd $DEST && [ -f var/ub.db ] && .venv/bin/python -c \"import sqlite3; print('\\n'.join(r[0] for r in sqlite3.connect('file:var/ub.db?mode=ro', uri=True).execute(\\\"$LIST\\\")))\" 2>/dev/null" || true)

        venv "$HOST"

        # The offline copy (offline/, `make offline`), made from this database: its
        # chunks first, adding and never deleting, so that a reader updating from
        # the copy before still finds every chunk it was told of; then the manifest
        # that names them, by a temp name and mv.  A chunk neither this manifest
        # nor the one it replaced names is pruned, as the AI voice's files are;
        # the translations' too, which the manifest lists apart (offline/pack.py),
        # and the King James Version's.
        local chunks='import json, sys; d = sys.stdin.read().strip(); m = json.loads(d) if d else {}; print("\n".join(c["file"][2:] for c in m.get("chunks", []) + [c for t in m.get("translations", []) + m.get("bible", []) for c in t["chunks"]]))'
        local before keep stale
        echo "==> offline copy ($(du -sh var/offline/c | cut -f1))"
        before=$(ssh "$HOST" "cat $DEST/var/offline/manifest.json 2>/dev/null || true" | python3 -c "$chunks")
        ssh "$HOST" "mkdir -p $DEST/var/offline/c"
        rsync -a var/offline/c/ "$HOST:$DEST/var/offline/c/"
        rsync -a var/offline/manifest.json "$HOST:$DEST/var/offline/manifest.json.new"
        ssh "$HOST" "mv $DEST/var/offline/manifest.json.new $DEST/var/offline/manifest.json"
        keep=$( { echo "$before"; python3 -c "$chunks" < var/offline/manifest.json; } | { grep -v '^$' || true; } | LC_ALL=C sort -u)
        have=$(ssh "$HOST" "ls $DEST/var/offline/c" | LC_ALL=C sort)
        stale=$(LC_ALL=C comm -23 <(echo "$have") <(echo "$keep") | grep -v '^$' || true)
        if [ -n "$stale" ]; then
            echo "    pruning $(echo "$stale" | wc -l) chunks no manifest names"
            echo "$stale" | ssh "$HOST" "cd $DEST/var/offline/c && xargs -r rm -f --"
        fi

        # The database last of what is copied, the restart a moment after
        # (code_in): the old Python never runs long on the new database.
        echo "==> shipping var/ub.db ($(du -h var/ub.db | cut -f1))"
        ssh "$HOST" "mkdir -p $DEST/var"
        # To a temp name then mv, so a half-transferred database is never the one
        # being served. mv within a filesystem is atomic.
        rsync -az --info=progress2 var/ub.db "$HOST:$DEST/var/ub.db.new"
        ssh "$HOST" "mv $DEST/var/ub.db.new $DEST/var/ub.db"
        # The Bible, var/bible.db beside it (build/bible.py), in the same way,
        # and only where the host's is another: it moves only when data/kjv/,
        # data/rsb/ or data/bible.toml does.
        if [ "$(ssh "$HOST" "sha256sum $DEST/var/bible.db 2>/dev/null | cut -d' ' -f1")" != "$(sha256sum var/bible.db | cut -d' ' -f1)" ]; then
            echo "==> shipping var/bible.db ($(du -h var/bible.db | cut -f1))"
            rsync -az --info=progress2 var/bible.db "$HOST:$DEST/var/bible.db.new"
            ssh "$HOST" "mv $DEST/var/bible.db.new $DEST/var/bible.db"
        fi
        # Search by meaning, where the host answers it: the model, once, each
        # file held to its digest where it lands (2.3 GB; never again unless
        # the model named changes), and the vectors, var/embed.db, as the
        # Bible's database goes, where the host's is another.
        if embeds "$HOST"; then
            local sent sums
            ssh "$HOST" "mkdir -p $DEST/var/embed/bge-m3"
            sent=$(rsync -a --ignore-existing --itemize-changes var/embed/bge-m3/ "$COPY_HOST:$DEST/var/embed/bge-m3/" | grep '^<f' || true)
            if [ -n "$sent" ]; then
                echo "==> shipped the model to $HOST: $(echo "$sent" | wc -l) files; checking their digests there"
                sums=$(.venv/bin/python -c "from build import config; print(''.join(f'{s}  {n}\n' for n, s in config.embed()['sha256'].items()), end='')")
                echo "$sums" | ssh "$HOST" "cd $DEST/var/embed/bge-m3 && sha256sum -c --quiet -" \
                    || { echo "FAILED: the model on $HOST is not the one named" >&2; exit 1; }
            fi
            if [ "$(ssh "$HOST" "sha256sum $DEST/var/embed.db 2>/dev/null | cut -d' ' -f1")" != "$(sha256sum var/embed.db | cut -d' ' -f1)" ]; then
                echo "==> shipping var/embed.db ($(du -h var/embed.db | cut -f1))"
                rsync -az --info=progress2 var/embed.db "$COPY_HOST:$DEST/var/embed.db.new"
                ssh "$HOST" "mv $DEST/var/embed.db.new $DEST/var/embed.db"
            fi
        fi

        # Prune: an AI file neither the new database nor the one it replaced names.
        # grep exits 1 when it passes nothing, as it does while there are no AI
        # files at all; under pipefail that would end the script, before the restart.
        keep=$( { echo "$served"; sqlite3 var/ub.db "$LIST"; } | { grep -v '^$' || true; } | LC_ALL=C sort -u)
        have=$(ssh "$HOST" "cd $DEST && { [ ! -d var/audio/ai ] || find var/audio/ai -name '*.mp3'; }" | LC_ALL=C sort)
        stale=$(LC_ALL=C comm -23 <(echo "$have") <(echo "$keep") | grep -v '^$' || true)
        if [ -n "$stale" ]; then
            echo "==> pruning $(echo "$stale" | wc -l) AI files no database names"
            echo "$stale" | ssh "$HOST" "cd $DEST && xargs -r rm -f --"
        fi
    fi

    [ "$BUILD" = 1 ] || venv "$HOST"
    code_in "$HOST"

    if [ "$RESTART" = 1 ]; then
        echo "==> restart"
        ssh "$HOST" "sudo systemctl restart ubsite"
        echo "==> waiting for /healthz"
        local i out
        # Three minutes where the host loads Search by meaning's model, 2.3 GB
        # read from the disk once to a worker.  A minute until 2026-12-02: the
        # VPS took longer the night before, the deploy having just copied the
        # database and the offline copy there, and the site was up and well a
        # moment after this had called it failed and stopped, before the next
        # host, which was left on the build before.
        for i in $(seq 1 180); do
            out=$(ssh "$HOST" "curl -sf http://127.0.0.1:$PORT/healthz" 2>/dev/null || true)
            case "$out" in
                *'"ok":true'*)
                    # Up, where the host answers Search by meaning, is the model
                    # loaded too, and a question answered with passages:
                    # /healthz says "meaning" true, false while a worker is
                    # still loading it, and null on a host that has no model,
                    # which one that was just sent it must not be.
                    case "$out" in
                        *'"meaning":true'*)
                            ssh "$HOST" "curl -sf -X POST -H 'Content-Type: application/json' --data '{\"q\":\"Who is the Universal Father?\"}' http://127.0.0.1:$PORT/meaning/find" \
                                | grep -q 'class="mnp"' || { echo "FAILED: Search by meaning on $HOST answered no passage" >&2; exit 1; }
                            echo "    Search by meaning answers" ;;
                        *'"meaning":false'*) sleep 1; continue ;;
                        *)  if [ "$BUILD" = 1 ] && embeds "$HOST"; then
                                echo "FAILED: $HOST was sent Search by meaning's model and says it has none" >&2
                                ssh "$HOST" "journalctl --no-pager -n 20 -u ubsite" 2>/dev/null || true
                                exit 1
                            fi ;;
                    esac
                    echo "    $out"; echo "==> $HOST up"; return 0 ;;
            esac
            sleep 1
        done
        echo "FAILED: /healthz on $HOST did not report ok, or Search by meaning's model loaded, within 180s" >&2
        ssh "$HOST" "systemctl --no-pager -n 20 status ubsite" || true
        exit 1
    fi
    echo "==> $HOST done (not restarted)"
}

# Is each host what the root steps make it?  Before the copies below, which
# need the group and the sudoers line, and before anything is shipped.
for HOST in $HOSTS; do
    ready "$HOST"
done

# The quiz's board (ubsite/board.py) is kept with the accounts since 2026-12-02,
# a line an account's, and is in the copy of them made below.  Until then each
# host had a quiz.db of its own, a copy of which was brought to var/board/ here
# before every deploy; the file is read by nothing now.

# The accounts (ubsite/account.py), each host's own var/state/user.db: who has
# signed in there, and what each keeps.  The host backs them up itself every
# night, by its own timer (deploy/ubsite-backup.timer, which runs `python -m
# ubsite.account backup`; deploy/README.md, Backups), and keeps those copies
# 29 days.  This machine is on only while it is worked at, so it takes one copy
# off the host as it deploys, before anything is shipped: made there by
# SQLite's own backup, as the board's is, whatever build the host is running;
# read back here; and kept alone, the copy of the deploy before going as this
# one comes, and this one at 29 days (Makefile, accounts-prune), since Privacy
# says within 30.  And it says how the host's own nightly copies stand, nobody
# watching a timer.  None from a host with no accounts.
for HOST in $HOSTS; do
    if ssh "$HOST" "test -f $STATE/user.db"; then
        when="$(date +%F-%H%M%S)"
        mkdir -p -m 700 "$HERE/var/accounts"
        copy="$HERE/var/accounts/user-$HOST-$when.db"
        copy_made "$HOST" user
        rsync -a "$HOST:$STATE/user-backup.db" "$copy"
        ssh "$HOST" "sudo -n -u $RUNAS rm -f $STATE/user-backup.db"
        chmod 600 "$copy"
        # Read back, as it lies: an untested backup is a rumour.
        .venv/bin/python -c 'import sqlite3, sys
c = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro&immutable=1", uri=True)
s = c.execute("PRAGMA integrity_check").fetchone()[0]
if s != "ok": sys.exit("the copy of the accounts does not read back whole: " + s)
print("    read back whole:", c.execute("SELECT COUNT(*) FROM user").fetchone()[0], "accounts")' "$copy"
        find "$HERE/var/accounts" -name "user-$HOST-*.db*" ! -name "$(basename "$copy")" -type f -delete
        echo "==> $HOST's accounts, backed up: var/accounts/$(basename "$copy")"
        # The nightly copies are the service's user's alone, 0600 in a
        # directory of 0700, so they are listed as that user.
        last="$(ssh "$HOST" "sudo -n -u $RUNAS sh -c 'ls -t $STATE/accounts/user-*.db 2>/dev/null | head -1'")"
        if [ -z "$last" ] || [ -n "$(ssh "$HOST" "sudo -n -u $RUNAS find '$last' -mtime +1 2>/dev/null")" ]; then
            echo "==> WARNING: $HOST has made no nightly copy of its accounts since ${last:-it had any}: see its timer, systemctl list-timers ubsite-backup.timer (deploy/README.md, Backups)"
        else
            echo "    $HOST's own nightly copy: $(basename "$last")"
        fi
    fi
done
make -s accounts-prune

for HOST in $HOSTS; do
    ship "$HOST"
done

# One account at both addresses (ubsite/peer.py): the host that asks the other
# does so by its own timer (deploy/ubsite-peer.timer), nobody watching it.  So
# a deploy says how the exchange stands on each host, asked of the build it has
# just been given: whether the host asks, answers or exchanges with no one,
# when the two last exchanged, and what waits to be told.  The command fails,
# and this warns, where a host that asks has not reached the other for an hour.
for HOST in $HOSTS; do
    if ssh "$HOST" "test -f $STATE/user.db"; then
        if said="$(ssh "$HOST" "cd $DEST && sudo -n -u $RUNAS .venv/bin/python -m ubsite.peer state" 2>&1)"; then
            printf '%s\n' "$said" | sed "s/^/    $HOST: /"
        else
            printf '%s\n' "$said" | sed "s/^/    $HOST: /"
            echo "==> WARNING: $HOST asks the site's other host and has not reached it for an hour: journalctl -u ubsite-peer (deploy/README.md, One account at both addresses)"
        fi
    fi
done
