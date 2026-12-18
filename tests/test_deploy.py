"""The deploy files, held to each other.

On a host the site runs as a user of its own, `ubsite`, which owns what the
service writes and nothing else (2026-11-29; deploy/README.md).  Four files
then name one user and one tree: the unit, the unit that copies the accounts
each night, deploy.sh and the README whose commands root runs by hand.  Where
two of them differ, a deploy puts the code where the unit does not look, the
restart brings the tree before up again, and /healthz says ok: no test of the
app sees any of it.  So they are compared here.

And the sandbox: the service and the nightly copy run under the same one, line
for line, since a line added to the first and forgotten in the second would
leave the second the wider door.  Since 2026-11-29 its root is a directory of
its own with what the service needs put there by name, so what is put there
is a list held here: a line more is a door more.
"""

import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEPLOY = ROOT / "deploy"
sys.path.insert(0, str(ROOT))

from build import config  # noqa: E402
from ubsite import state  # noqa: E402

import fake_uv  # noqa: E402

BASE = "/home/ubsite/srv"
DEST = BASE + "/app"
SEES = "/home/ubsite/root"        # the bare directory that is the service's root
UNITS = ("ubsite.service", "ubsite-backup.service", "ubsite-peer.service")


def text(name: str) -> str:
    return (DEPLOY / name).read_text(encoding="utf-8")


def lines(name: str) -> list[str]:
    """A unit's lines without its comments, a continued line joined."""
    joined = re.sub(r"\\\n\s*", "", text(name))
    return [line.strip() for line in joined.splitlines() if line.strip() and not line.lstrip().startswith("#")]


def said(name: str, key: str) -> list[str]:
    return [line.split("=", 1)[1] for line in lines(name) if line.startswith(key + "=")]


def bound(name: str, key: str) -> dict[str, str]:
    """A unit's bind mounts of one kind, every line of them: {where it stands
    in the service's root: the host's path}.  A leading "-" (ignored where the
    host has no such path) is not part of either."""
    out = {}
    for value in said(name, key):
        for one in value.split():
            src, _, dst = one.lstrip("-").partition(":")
            out[dst.split(":")[0] or src] = src
    return out


def masters() -> set[str]:
    """Where the readings' masters lie on a host: the absolute paths
    sources.toml gives (the AI voice's is the tree's own, under var/)."""
    return {a["root"] for a in config.audio().values() if a["root"].startswith("/")}


def sandbox(name: str) -> list[str]:
    """What follows the unit's own mark, to its end or its next part."""
    body = text(name).split("# ---- the sandbox", 1)[1].split("\n[", 1)[0]
    return [line.strip() for line in body.splitlines()[1:] if line.strip() and not line.lstrip().startswith("#")]


class Deploy(unittest.TestCase):
    def test_the_units_and_deploy_sh_name_one_user_and_one_tree(self):
        sh = text("deploy.sh")
        self.assertIn('BASE="${UBSITE_BASE:-%s}"' % BASE, sh)
        self.assertIn('DEST="${UBSITE_DEST:-$BASE/app}"', sh)
        self.assertIn('STATE="$DEST/var/state"', sh)
        self.assertRegex(sh, r"(?m)^RUNAS=ubsite\b")
        self.assertEqual(state.STATE, ROOT / "var" / "state")
        for unit in UNITS:
            with self.subTest(unit):
                self.assertEqual(said(unit, "User"), ["ubsite"])
                self.assertEqual(said(unit, "Group"), ["ubsite"])
                self.assertEqual(said(unit, "WorkingDirectory"), [DEST])
                self.assertTrue(said(unit, "ExecStart")[0].startswith(DEST + "/.venv/bin/"))

    def test_the_service_writes_in_one_directory_and_its_root_holds_what_is_named_here(self):
        """A bind into a home or a data disk is the thing the root is there
        to prevent, and it would pass every test of the app."""
        system = {"/usr": "/usr", "/bin": "/usr/bin", "/sbin": "/usr/sbin", "/lib": "/usr/lib",
                  "/lib64": "/usr/lib64", "/etc": "/etc", "/run/systemd/resolve": "/run/systemd/resolve"}
        self.assertEqual(len(masters()), 2)
        for unit in UNITS:
            with self.subTest(unit):
                self.assertEqual(said(unit, "ProtectSystem"), ["strict"])
                self.assertEqual(said(unit, "ProtectHome"), ["tmpfs"])
                self.assertEqual(said(unit, "RootDirectory"), [SEES])
                self.assertEqual(said(unit, "MountAPIVFS"), ["yes"])
                self.assertEqual(said(unit, "TemporaryFileSystem"), ["/usr/local:ro"])
                self.assertEqual(bound(unit, "BindReadOnlyPaths"),
                                 {**system, BASE: BASE, **{m: m for m in masters()}})
                self.assertEqual(bound(unit, "BindPaths"), {DEST + "/var/state": DEST + "/var/state"})
                self.assertEqual(said(unit, "ReadWritePaths"), [DEST + "/var/state"])
                self.assertEqual(said(unit, "CapabilityBoundingSet"), [""])
                self.assertEqual(said(unit, "NoNewPrivileges"), ["yes"])
        self.assertFalse(SEES.startswith(BASE + "/"))     # bound into itself, it would be seen twice
        self.assertIn('SEES="${UBSITE_SEES:-%s}"' % SEES, text("deploy.sh"))

    def test_the_service_reaches_no_private_network_and_listens_on_its_own_port(self):
        """A host at home stands in a network of other machines; a service taken
        over is not to reach one."""
        deny = " ".join(said("ubsite.service", "IPAddressDeny")).split()
        for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "169.254.0.0/16",
                    "fc00::/7", "fe80::/10"):
            with self.subTest(net):
                self.assertIn(net, deny)
        self.assertFalse({"any", "localhost", "127.0.0.0/8", "::1/128"} & set(deny))   # nginx comes by loopback
        self.assertEqual(said("ubsite.service", "IPAddressAllow"), [])
        port = re.search(r"--port (\d+)", said("ubsite.service", "ExecStart")[0]).group(1)
        self.assertEqual(said("ubsite.service", "SocketBindAllow"), ["tcp:" + port])
        self.assertEqual(said("ubsite.service", "SocketBindDeny"), ["any"])
        self.assertIn('PORT="${UBSITE_PORT:-%s}"' % port, text("deploy.sh"))
        self.assertEqual(said("ubsite-backup.service", "PrivateNetwork"), ["yes"])

    def test_nginx_is_shown_no_home_and_none_of_what_a_host_keeps_beside_the_sites(self):
        """The drop-in for nginx's own unit, on a host that is not the sites'
        alone: it passes requests on to loopback and reads nothing of these."""
        self.assertEqual(said("nginx-sandbox.conf", "ProtectHome"), ["yes"])
        hidden = " ".join(said("nginx-sandbox.conf", "InaccessiblePaths")).split()
        for path in ("-/data", "-/Audio", "-/Books"):
            with self.subTest(path):
                self.assertIn(path, hidden)                       # each "-": a host without it starts all the same
        self.assertEqual(said("nginx-sandbox.conf", "IPAddressDeny"), [])   # the house's own readers come from private addresses
        self.assertIn("install -m0644 -o root -g root deploy/nginx-sandbox.conf /etc/systemd/system/nginx.service.d/sandbox.conf",
                      text("README.md"))

    def test_the_nightly_copy_and_the_exchange_run_under_the_services_sandbox_line_for_line(self):
        service, backup, peer = (sandbox(u) for u in UNITS)
        self.assertGreater(len(service), 20)
        self.assertEqual(backup, service)
        self.assertEqual(peer, service)

    def test_the_exchange_asks_every_five_minutes_and_reaches_what_the_site_reaches(self):
        """The host that asks the other (ubsite/peer.py): out to the other's
        public address and nowhere private, as the site itself, and no port."""
        self.assertEqual(said("ubsite-peer.service", "Type"), ["oneshot"])
        self.assertEqual(said("ubsite-peer.service", "ExecStart"), [DEST + "/.venv/bin/python -m ubsite.peer run"])
        self.assertEqual(said("ubsite-peer.service", "IPAddressDeny"), said("ubsite.service", "IPAddressDeny"))
        self.assertEqual(said("ubsite-peer.service", "SocketBindDeny"), ["any"])
        self.assertEqual(said("ubsite-peer.service", "SocketBindAllow"), [])
        self.assertEqual(said("ubsite-peer.service", "PrivateNetwork"), [])
        self.assertEqual(said("ubsite-peer.timer", "OnCalendar"), ["*:02/5"])
        self.assertEqual(said("ubsite-peer.timer", "WantedBy"), ["timers.target"])
        # A run that hangs ends before the next is due.
        self.assertEqual(said("ubsite-peer.service", "TimeoutStartSec"), ["4min"])

    def test_nothing_names_the_login_users_home(self):
        """The tree was there until 2026-11-29; a path left behind would be
        one the service's user cannot reach."""
        for name in (*UNITS, "ubsite-backup.timer", "ubsite-peer.timer", "deploy.sh", "ubsite.sudoers"):
            with self.subTest(name):
                self.assertNotIn("/home/tigran", text(name))

    def test_the_timer_copies_the_accounts_every_night(self):
        self.assertEqual(said("ubsite-backup.service", "Type"), ["oneshot"])
        self.assertEqual(said("ubsite-backup.service", "ExecStart"), [DEST + "/.venv/bin/python -m ubsite.account backup"])
        self.assertEqual(said("ubsite-backup.timer", "OnCalendar"), ["*-*-* 03:17:00"])
        self.assertEqual(said("ubsite-backup.timer", "Persistent"), ["true"])
        self.assertEqual(said("ubsite-backup.timer", "WantedBy"), ["timers.target"])

    def test_sudoers_grants_three_verbs_on_the_unit_a_run_of_the_exchange_and_the_services_user(self):
        rules = re.sub(r"\\\n\s*", "", text("ubsite.sudoers"))
        rules = [re.sub(r"\s+", " ", line) for line in rules.splitlines() if line.strip() and not line.startswith("#")]
        self.assertEqual(rules, [
            "tigran ALL=(root) NOPASSWD: /usr/bin/systemctl restart ubsite, "
            "/usr/bin/systemctl start ubsite, /usr/bin/systemctl stop ubsite, "
            "/usr/bin/systemctl start ubsite-peer",
            "tigran ALL=(ubsite) NOPASSWD: ALL",
        ])

    def test_the_script_a_host_runs_names_the_same_user_tree_port_and_restart(self):
        """tools/host.py installs a build on the host itself (GitHub issue
        19).  With no file given it must take the host for what the unit and
        deploy.sh make it: another tree, and it would switch one the unit does
        not run, restart the other, and be told that all is well."""
        from tools import host
        h = host.load(None)
        self.assertEqual((str(h.base), str(h.app)), (BASE, DEST))
        self.assertEqual(said("ubsite.service", "WorkingDirectory"), [str(h.app)])
        self.assertEqual((said("ubsite.service", "User"), h.unit + ".service"), ([h.user], "ubsite.service"))
        self.assertIn(f"--port {h.port} ", said("ubsite.service", "ExecStart")[0])
        self.assertIn(f'PORT="${{UBSITE_PORT:-{h.port}}}"', text("deploy.sh"))
        self.assertIn(f'RUNAS={h.user} ', text("deploy.sh"))
        # The restart and a command as the service's user are what the
        # sudoers drop-in grants without a password, and nothing more.
        self.assertEqual(h.restarts, ("sudo", "-n", "systemctl", "restart", "ubsite"))
        self.assertIn("/usr/bin/systemctl restart ubsite,", text("ubsite.sudoers"))
        self.assertEqual(h.serves, ("sudo", "-n", "-u", "ubsite"))
        self.assertIn("ALL=(ubsite) NOPASSWD: ALL", text("ubsite.sudoers"))
        # Search by meaning's memory, as the unit allows it and deploy.sh asks it.
        self.assertEqual(said("ubsite.service", "MemoryMax"), ["6G"])
        self.assertEqual(host.NEEDS, 6 * 2 ** 30)
        self.assertIn(f"EMBED_NEEDS={host.NEEDS} ", text("deploy.sh"))
        # The model, where the unit's tree has it, and the wait for it to load.
        self.assertEqual(host.MODEL, "var/embed/bge-m3")
        self.assertIn("for i in $(seq 1 %d); do" % h.wait, text("deploy.sh"))
        # The token is never under what the service sees, which is all of the base.
        self.assertIn(BASE, bound("ubsite.service", "BindReadOnlyPaths"))
        self.assertNotIn(BASE, str(h.token))

    def test_deploy_sh_stops_where_the_unit_runs_another_tree(self):
        """The failure that would say nothing: a unit left at another tree is
        restarted, comes up, and answers /healthz."""
        sh = text("deploy.sh")
        self.assertIn("systemctl show ubsite -p WorkingDirectory --value", sh)
        self.assertIn('[ "$(fact unit_user)" != "$RUNAS" ] || [ "$(fact unit_dir)" != "$DEST" ]', sh)
        check = sh.index('    ready "$HOST"\ndone')
        self.assertLess(check, sh.index('copy_made "$HOST" user'))
        self.assertNotIn('copy_made "$HOST" quiz', sh)            # the board is kept with the accounts since 2026-12-02
        self.assertLess(check, sh.index('    ship "$HOST"\ndone'))

    def test_the_venvs_interpreter_is_kept_where_the_service_can_run_it(self):
        sh = text("deploy.sh")
        self.assertIn("export UV_PYTHON_INSTALL_DIR=$BASE/python UV_CACHE_DIR=$BASE/cache", sh)
        self.assertIn("--managed-python", sh)
        self.assertIn("$BASE/*) ;;", sh)

    def venv_on_a_host(self, base: pathlib.Path, pin: str) -> list[str]:
        """deploy.sh's own venv(), run with ssh standing in as a local shell
        and uv as tests/fake_uv.py: the uv calls it made."""
        fn = re.search(r"^venv\(\) \{\n.*?^\}\n", text("deploy.sh"), re.S | re.M).group(0)
        dest, nxt = base / "app", base / "app.next"
        for d in (dest, nxt, base / "bin"):
            d.mkdir(parents=True, exist_ok=True)
        (nxt / ".python-version").write_text(pin + "\n")
        (nxt / "requirements.txt").write_text("fastapi==1\n")
        log = base / "uv.log"
        before = len(fake_uv.calls(log))
        script = (f'set -euo pipefail\nssh() {{ bash -c "$2"; }}\nDEST={dest}\nNEXT={nxt}\nBASE={base}\n'
                  f'UV={fake_uv.write(base / "bin")}\n{fn}venv host\n')
        got = subprocess.run(["bash", "-c", script], env={**os.environ, "UV_LOG": str(log)},
                             capture_output=True, text=True)
        self.assertEqual(got.returncode, 0, got.stderr)
        return fake_uv.calls(log)[before:]

    def make_venv(self, at: pathlib.Path, pin: str) -> list[str]:
        """The Makefile's own `make venv`, in a directory of its own, with uv
        as tests/fake_uv.py first on the PATH: the uv calls it made."""
        (at / "bin").mkdir(exist_ok=True)
        (at / ".python-version").write_text(pin + "\n")
        (at / "requirements-dev.txt").write_text("fastapi==1\n")
        fake_uv.write(at / "bin")
        log = at / "uv.log"
        env = {**os.environ, "UV_LOG": str(log), "UV_PYTHON_INSTALL_DIR": str(at / "python"),
               "PATH": f"{at / 'bin'}:{os.environ['PATH']}"}
        before = len(fake_uv.calls(log))
        got = subprocess.run(["make", "-s", "-f", str(ROOT / "Makefile"), "-C", str(at), "venv"],
                             env=env, capture_output=True, text=True)
        self.assertEqual(got.returncode, 0, got.stderr)
        return fake_uv.calls(log)[before:]

    def test_make_venv_is_of_the_python_pinned_and_made_anew_for_another(self):
        with tempfile.TemporaryDirectory() as t:
            at = pathlib.Path(t).resolve()
            py = at / ".venv" / "bin" / "python"
            self.assertEqual([c.split()[0] for c in self.make_venv(at, "3.12.16")], ["venv", "pip"])
            self.assertIn("/python/cpython-3.12.16-linux-x86_64-gnu/", os.readlink(py))
            self.assertEqual([c.split()[0] for c in self.make_venv(at, "3.12.16")], ["pip"])
            self.assertEqual([c.split()[0] for c in self.make_venv(at, "3.12.17")], ["venv", "pip"])
            self.assertIn("/python/cpython-3.12.17-linux-x86_64-gnu/", os.readlink(py))
            self.assertEqual([c.split()[0] for c in self.make_venv(at, "3.12")], ["pip"])    # a minor pin: any patch
            self.assertEqual([c.split()[0] for c in self.make_venv(at, "3.1")], ["venv", "pip"])
            (at / "python" / "cpython-3.1-linux-x86_64-gnu" / "bin" / "python3.12").unlink()
            self.assertEqual([c.split()[0] for c in self.make_venv(at, "3.1")], ["venv", "pip"])  # its Python gone

    def test_the_venv_is_of_the_python_pinned_made_anew_for_another_and_compiled(self):
        """A venv is the pin's where its python links into uv's directory of
        that version (trap 107): made where it is not, synced and compiled
        where it is (Tigran, 2026-12-18)."""
        with tempfile.TemporaryDirectory() as t:
            base = pathlib.Path(t).resolve()
            py = base / "app" / ".venv" / "bin" / "python"
            calls = self.venv_on_a_host(base, "3.12.16")
            self.assertEqual([c.split()[:2] for c in calls], [["python", "install"], ["venv", "-q"], ["pip", "sync"]])
            self.assertIn("--no-bin 3.12.16", calls[0])
            self.assertIn("--compile-bytecode", calls[2])
            self.assertIn("/python/cpython-3.12.16-linux-x86_64-gnu/", os.readlink(py))
            calls = self.venv_on_a_host(base, "3.12.16")
            self.assertEqual([c.split()[:3] for c in calls], [["pip", "sync", "-q"]])
            self.assertIn("--compile-bytecode", calls[0])
            (py.parent.parent / "mine").write_text("left by the venv before\n")
            calls = self.venv_on_a_host(base, "3.12.17")
            self.assertEqual(len(calls), 3, calls)
            self.assertIn("/python/cpython-3.12.17-linux-x86_64-gnu/", os.readlink(py))
            self.assertFalse((py.parent.parent / "mine").exists())
            (base / "python" / "cpython-3.12.17-linux-x86_64-gnu" / "bin" / "python3.12").unlink()
            self.assertEqual(len(self.venv_on_a_host(base, "3.12.17")), 3)       # its Python gone
        with tempfile.TemporaryDirectory() as t:
            base = pathlib.Path(t).resolve()
            self.venv_on_a_host(base, "3.12")                                # as every host had it
            self.assertEqual(len(self.venv_on_a_host(base, "3.12")), 1)
            self.assertEqual(len(self.venv_on_a_host(base, "3.12.16")), 3)
            self.assertEqual(len(self.venv_on_a_host(base, "3.12")), 1)    # back to such a build
            self.assertEqual(len(self.venv_on_a_host(base, "3.1")), 3)

    def test_this_machines_recordings_are_held_to_their_lists_before_anything_is_built_or_sent(self):
        """The build looked at the recordings' directories itself until
        2026-12-16, and reads their lists alone now (GitHub issue 12).  The
        compact copies are shipped from this machine, so deploy.sh holds them
        to the lists first (tools/audio/check.py): a wrong one must not be
        sent over a host's good one.  As a command of its own, on a line of
        its own, where `set -e` stops the deploy on its failure."""
        sh = text("deploy.sh")
        self.assertIn("\nset -euo pipefail\n", sh)
        run = re.search(r"^    \.venv/bin/python -m tools\.audio\.check$", sh, re.M)
        self.assertIsNotNone(run, "deploy.sh no longer runs tools.audio.check")
        self.assertTrue((ROOT / "tools" / "audio" / "check.py").is_file())
        self.assertLess(run.start(), re.search(r"^    make data$", sh, re.M).start())
        self.assertLess(run.start(), min(m.start() for m in re.finditer(r"^\s*rsync ", sh, re.M)))

    def test_this_machines_plans_are_not_shipped(self):
        """.claude/ is ignored by a rule of the user's, not the repository's,
        so the list of untracked files does not keep it off a host."""
        sh = text("deploy.sh")
        excludes = sh[sh.index("EXCLUDES=("):sh.index('NEXT="$DEST.next"')]
        self.assertIn("--exclude '.claude/'", excludes)
        self.assertIn("--exclude 'var/'", excludes)

    def test_a_sandboxs_empty_directories_are_not_shipped(self):
        """Codex's sandbox lays .agents/, .aws/ and .codex/ empty at the top
        of the tree, and git sees no empty directory, so the list of
        untracked files does not keep them off a host either (trap 82)."""
        sh = text("deploy.sh")
        excludes = sh[sh.index("EXCLUDES=("):sh.index('NEXT="$DEST.next"')]
        for rule in (".agents/", ".aws/", ".codex/"):
            self.assertIn(f"--exclude '{rule}'", excludes)

    def test_what_the_repository_ignores_in_data_is_not_shipped(self):
        """rsync sends what git ignores, and the list of untracked files names
        none of it: the home page's masters, and data/block/, where the
        charts and the works lie beside the lists (tests/test_block.py).  The
        Foundation's zips were a third until 2026-12-17: they are outside the
        tree now, in ubsite-data, and the two rules went together."""
        sh = text("deploy.sh")
        excludes = sh[sh.index("EXCLUDES=("):sh.index('NEXT="$DEST.next"')]
        for rule in ("data/art/*.jpeg", "data/block/"):
            self.assertIn(f"--exclude '{rule}'", excludes)
        self.assertNotIn("data/uf", excludes)
        self.assertNotIn("data/uf", (ROOT / ".gitignore").read_text(encoding="utf-8"))

    def test_the_readme_gives_root_the_same_user_and_tree(self):
        readme = text("README.md")
        for line in (
            "adduser --system --group --home /home/ubsite --no-create-home --shell /usr/sbin/nologin ubsite",
            "usermod -aG ubsite,systemd-journal tigran",
            "install -d -o root   -g ubsite -m 0750 /home/ubsite",
            "install -d -o tigran -g ubsite -m 0750 %s" % BASE,
            "install -d -o root   -g root   -m 0755 %s" % SEES,
            "install -d -o ubsite -g ubsite -m 0750 var/state",
            "install -m0644 -o root -g root deploy/ubsite.service deploy/ubsite-backup.service deploy/ubsite-backup.timer /etc/systemd/system/",
            "visudo -cf deploy/ubsite.sudoers && install -m0440 -o root -g root deploy/ubsite.sudoers /etc/sudoers.d/ubsite",
            "systemctl enable --now ubsite ubsite-backup.timer",
        ):
            with self.subTest(line):
                self.assertIn(line, readme)
        self.assertNotIn("/home/tigran/ubsite &&", readme)        # the crontab's line, gone with the crontab


if __name__ == "__main__":
    unittest.main()
