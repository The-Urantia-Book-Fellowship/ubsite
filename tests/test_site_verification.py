"""Google's proof that an address is its owner's: the file Search Console asks a
site to serve at its root (settings.py SITE_VERIFICATION, app.py
site_verification).

Held here: each host answers its own file, with the one line Google reads, and
no host answers another's or a name that is not its file; the file is nobody's
page view; and the offline copy leaves it to the server, which alone knows the
host it is asked on.
"""

import pathlib
import re
import unittest

from test_account import Browser

from ubsite import settings, visits

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Proof(unittest.TestCase):
    def test_each_host_answers_its_own_file_with_googles_line(self):
        self.assertTrue(settings.SITE_VERIFICATION)
        for host, name in settings.SITE_VERIFICATION.items():
            with self.subTest(host=host):
                self.assertRegex(name, r"^google[0-9a-f]{16}\.html$")
                status, headers, body = Browser(host).get("/" + name)
                self.assertEqual(status, 200)
                self.assertTrue(headers["content-type"].startswith("text/html"))
                self.assertEqual(body, "google-site-verification: " + name)

    def test_no_other_host_answers_it_and_no_other_name_is_answered(self):
        host, name = next(iter(settings.SITE_VERIFICATION.items()))
        for other in ("ubsite.sigmaai.au", "localhost", "ubsite.example"):
            if settings.SITE_VERIFICATION.get(other) != name:
                self.assertEqual(Browser(other).get("/" + name)[0], 404, other)
        # (with a slash after it the app sends a browser to the name without, as for any route)
        for wrong in ("/google0000000000000000.html", "/" + name[:-1], "/x" + name, "/static/" + name):
            self.assertEqual(Browser(host).get(wrong)[0], 404, wrong)

    def test_the_hosts_named_are_hosts_of_the_site(self):
        from ubsite.app import SITES
        self.assertLessEqual(set(settings.SITE_VERIFICATION), set(SITES))

    def test_it_is_nobodys_visit(self):
        self.assertEqual(visits.PROOFS, {"/" + n for n in settings.SITE_VERIFICATION.values()})

    def test_the_offline_copy_leaves_it_to_the_server(self):
        core = (ROOT / "ubsite" / "static" / "offline-core.js").read_text(encoding="utf-8")
        left = re.search(r"if \(/\^\\/\((.+?)\)/\.test\(path\) \|\| HOSTED", core).group(1)
        self.assertIn(r"google[0-9a-f]+\.html$", left.split("|"))
        for name in settings.SITE_VERIFICATION.values():
            self.assertRegex("/" + name, r"^/google[0-9a-f]+\.html$")


if __name__ == "__main__":
    unittest.main()
