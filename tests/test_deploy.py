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
leave the second the wider door.
"""

import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEPLOY = ROOT / "deploy"
sys.path.insert(0, str(ROOT))

from ubsite import state  # noqa: E402

BASE = "/home/ubsite/srv"
DEST = BASE + "/app"
UNITS = ("ubsite.service", "ubsite-backup.service")


def text(name: str) -> str:
    return (DEPLOY / name).read_text(encoding="utf-8")


def lines(name: str) -> list[str]:
    """A unit's lines without its comments, a continued line joined."""
    joined = re.sub(r"\\\n\s*", "", text(name))
    return [line.strip() for line in joined.splitlines() if line.strip() and not line.lstrip().startswith("#")]


def said(name: str, key: str) -> list[str]:
    return [line.split("=", 1)[1] for line in lines(name) if line.startswith(key + "=")]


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

    def test_the_service_writes_in_one_directory_and_sees_no_home_but_its_own_tree(self):
        for unit in UNITS:
            with self.subTest(unit):
                self.assertEqual(said(unit, "ProtectSystem"), ["strict"])
                self.assertEqual(said(unit, "ProtectHome"), ["tmpfs"])
                self.assertEqual(said(unit, "BindReadOnlyPaths"), [BASE])
                self.assertEqual(said(unit, "BindPaths"), [DEST + "/var/state"])
                self.assertEqual(said(unit, "ReadWritePaths"), [DEST + "/var/state"])
                self.assertEqual(said(unit, "CapabilityBoundingSet"), [""])
                self.assertEqual(said(unit, "NoNewPrivileges"), ["yes"])

    def test_the_nightly_copy_runs_under_the_services_sandbox_line_for_line(self):
        service, backup = (sandbox(u) for u in UNITS)
        self.assertGreater(len(service), 20)
        self.assertEqual(backup, service)

    def test_nothing_names_the_login_users_home(self):
        """The tree was there until 2026-11-29; a path left behind would be
        one the service's user cannot reach."""
        for name in (*UNITS, "ubsite-backup.timer", "deploy.sh", "ubsite.sudoers"):
            with self.subTest(name):
                self.assertNotIn("/home/tigran", text(name))

    def test_the_timer_copies_the_accounts_every_night(self):
        self.assertEqual(said("ubsite-backup.service", "Type"), ["oneshot"])
        self.assertEqual(said("ubsite-backup.service", "ExecStart"), [DEST + "/.venv/bin/python -m ubsite.account backup"])
        self.assertEqual(said("ubsite-backup.timer", "OnCalendar"), ["*-*-* 03:17:00"])
        self.assertEqual(said("ubsite-backup.timer", "Persistent"), ["true"])
        self.assertEqual(said("ubsite-backup.timer", "WantedBy"), ["timers.target"])

    def test_sudoers_grants_three_verbs_on_the_unit_and_the_services_user(self):
        rules = re.sub(r"\\\n\s*", "", text("ubsite.sudoers"))
        rules = [re.sub(r"\s+", " ", line) for line in rules.splitlines() if line.strip() and not line.startswith("#")]
        self.assertEqual(rules, [
            "tigran ALL=(root) NOPASSWD: /usr/bin/systemctl restart ubsite, "
            "/usr/bin/systemctl start ubsite, /usr/bin/systemctl stop ubsite",
            "tigran ALL=(ubsite) NOPASSWD: ALL",
        ])

    def test_deploy_sh_stops_where_the_unit_runs_another_tree(self):
        """The failure that would say nothing: a unit left at another tree is
        restarted, comes up, and answers /healthz."""
        sh = text("deploy.sh")
        self.assertIn("systemctl show ubsite -p WorkingDirectory --value", sh)
        self.assertIn('[ "$(fact unit_user)" != "$RUNAS" ] || [ "$(fact unit_dir)" != "$DEST" ]', sh)
        check = sh.index('    ready "$HOST"\ndone')
        self.assertLess(check, sh.index('copy_made "$HOST" quiz'))
        self.assertLess(check, sh.index('    ship "$HOST"\ndone'))

    def test_the_venvs_interpreter_is_kept_where_the_service_can_run_it(self):
        sh = text("deploy.sh")
        self.assertIn("export UV_PYTHON_INSTALL_DIR=$BASE/python UV_CACHE_DIR=$BASE/cache", sh)
        self.assertIn("--managed-python", sh)
        self.assertIn("$BASE/*) ;;", sh)

    def test_this_machines_plans_are_not_shipped(self):
        """.claude/ is ignored by a rule of the user's, not the repository's,
        so the list of untracked files does not keep it off a host."""
        sh = text("deploy.sh")
        excludes = sh[sh.index("EXCLUDES=("):sh.index('NEXT="$DEST.next"')]
        self.assertIn("--exclude '.claude/'", excludes)
        self.assertIn("--exclude 'var/'", excludes)

    def test_the_readme_gives_root_the_same_user_and_tree(self):
        readme = text("README.md")
        for line in (
            "adduser --system --group --home /home/ubsite --no-create-home --shell /usr/sbin/nologin ubsite",
            "usermod -aG ubsite,systemd-journal tigran",
            "install -d -o root   -g ubsite -m 0750 /home/ubsite",
            "install -d -o tigran -g ubsite -m 0750 %s" % BASE,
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
