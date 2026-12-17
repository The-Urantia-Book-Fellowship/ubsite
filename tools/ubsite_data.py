"""The releases of ubsite-data, the Fellowship's private repository, by
GitHub's REST API.

What this public repository cannot hold is kept there (sources.toml,
`[ubsite-data]`): the Foundation's zips in its tree, read by the build from a
clone, and, as its releases, what is too large for a tree, the recordings
first (tools/audio/publish.py, tools/audio/fetch.py) and then each build of
the site (tools/builds.py).  A release there is a
shelf of files beside the repository, and once published it is locked: the
repository's Release immutability is on, so GitHub refuses any change to a
published release's files or its tag (GitHub issue 19).

Store is the little of the API that needs: find a release by its tag, a
draft among them, which no tag finds; list its files; make a draft, send a
file, remove one, publish; fetch a file.  Standard library alone, since a
host is to run it.  The token is GH_TOKEN or GITHUB_TOKEN, else this
machine's `gh auth token`.

Three things it does for every caller.  An answer that says to wait, a rate
limit, is waited out as its headers say.  An answer of the server's own
failing, or a connection lost, is asked again a few times.  And a file is
fetched in two steps by hand: the API answers with another address, signed,
and the token must not follow it there.
"""

from __future__ import annotations

import http.client
import json
import os
import subprocess
import time
import urllib.parse

API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
AGENT = "python-http.client"
TIMEOUT = 300
TRIES = 5          # a failure of the server's or the line's
WAITS = 40         # a wait GitHub asks for


class Refused(Exception):
    """An answer that is no success and no reason to wait or ask again."""

    def __init__(self, method: str, url: str, status: int, body: bytes):
        self.status, self.body = status, body
        said = body[:300].decode("utf-8", "replace")
        super().__init__(f"{method} {url}: {status} {said}")


def token() -> str:
    for name in ("GH_TOKEN", "GITHUB_TOKEN"):
        if os.environ.get(name):
            return os.environ[name]
    try:
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=30)
    except OSError:
        out = None
    if out is None or out.returncode != 0 or not out.stdout.strip():
        raise SystemExit("ubsite_data: no token: set GH_TOKEN, or log in with gh")
    return out.stdout.strip()


class Store:
    def __init__(self, repo: str, token: str, api: str = API, uploads: str = UPLOADS,
                 sleep=time.sleep, log=print):
        self.repo, self.token, self.api, self.uploads = repo, token, api.rstrip("/"), uploads.rstrip("/")
        self.sleep, self.log = sleep, log

    # -- one request, and one asked until it is answered ---------------------

    def _once(self, method: str, url: str, body: bytes | None, headers: dict) -> tuple[int, dict, bytes]:
        u = urllib.parse.urlsplit(url)
        cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
        con = cls(u.netloc, timeout=TIMEOUT)
        try:
            con.request(method, u.path + ("?" + u.query if u.query else ""), body=body,
                        headers={"User-Agent": AGENT, **headers})
            r = con.getresponse()
            return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read()
        finally:
            con.close()

    def _wait(self, status: int, headers: dict, body: bytes, attempt: int) -> float | None:
        """How long an answer says to wait before asking again, or None where
        it is no rate limit."""
        if status not in (403, 429):
            return None
        if "retry-after" in headers:
            return float(headers["retry-after"])
        if headers.get("x-ratelimit-remaining") == "0" and "x-ratelimit-reset" in headers:
            return max(1.0, float(headers["x-ratelimit-reset"]) - time.time() + 1)
        if b"rate limit" in body.lower():
            return 60.0 * min(2 ** attempt, 16)
        return None

    def _ask(self, method: str, url: str, body: bytes | None = None, headers: dict | None = None,
             ok: tuple[int, ...] = (200, 201, 204), auth: bool = True) -> tuple[int, dict, bytes]:
        """Ask until answered: a wait GitHub asks for is kept, as often as it
        asks (WAITS), and a failure of the server's or the line's is tried
        again (TRIES).  Without `auth` nothing of GitHub's is sent, the
        address being another's."""
        if auth:
            headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                       **(headers or {}), "Authorization": f"Bearer {self.token}"}
        where = urllib.parse.urlsplit(url).path
        failed = waited = 0
        while True:
            try:
                status, got, data = self._once(method, url, body, headers or {})
            except (OSError, http.client.HTTPException) as e:
                failed += 1
                if failed >= TRIES:
                    raise
                self.log(f"  {method} {where}: {e!r}; again in {5 * 3 ** failed} s", flush=True)
                self.sleep(5 * 3 ** failed)
                continue
            if status in ok:
                return status, got, data
            wait = self._wait(status, got, data, waited)
            if wait is not None and waited < WAITS:
                waited += 1
                self.log(f"  GitHub says to wait: {wait:.0f} s", flush=True)
                self.sleep(wait)
                continue
            if status >= 500 and failed < TRIES - 1:
                failed += 1
                self.log(f"  {method} {where}: {status}; again in {5 * 3 ** failed} s", flush=True)
                self.sleep(5 * 3 ** failed)
                continue
            raise Refused(method, url, status, data)

    def _json(self, method: str, path: str, payload: dict | None = None, ok=(200, 201, 204)):
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        _status, _headers, data = self._ask(method, f"{self.api}/repos/{self.repo}{path}", body,
                                            {"Content-Type": "application/json"} if body else None, ok)
        return json.loads(data) if data else None

    def _pages(self, path: str) -> list[dict]:
        out, page = [], 1
        while True:
            got = self._json("GET", f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
            out += got
            if len(got) < 100:
                return out
            page += 1

    # -- the releases ---------------------------------------------------------

    def release(self, tag: str) -> dict | None:
        """The release of this tag, published or a draft, or None.  A draft
        has no tag in the repository yet, and is found by listing, which
        shows drafts to whoever may write."""
        try:
            return self._json("GET", f"/releases/tags/{urllib.parse.quote(tag, safe='')}")
        except Refused as e:
            if e.status != 404:
                raise
        found = [r for r in self.releases() if r["tag_name"] == tag]
        if len(found) > 1:
            raise SystemExit(f"ubsite_data: {len(found)} releases are named {tag!r} in {self.repo}")
        return found[0] if found else None

    def releases(self) -> list[dict]:
        """Every release, a draft among them where the token may write."""
        return self._pages("/releases")

    def latest(self) -> dict | None:
        """The release published as the latest, or None: a build, since
        nothing else is published so (tools/builds.py)."""
        try:
            return self._json("GET", "/releases/latest")
        except Refused as e:
            if e.status == 404:
                return None
            raise

    def draft(self, tag: str, title: str, notes: str, target: str) -> dict:
        return self._json("POST", "/releases", {"tag_name": tag, "target_commitish": target, "name": title,
                                                "body": notes, "draft": True, "prerelease": False})

    def assets(self, release: dict) -> list[dict]:
        return self._pages(f"/releases/{release['id']}/assets")

    def upload(self, release: dict, name: str, data: bytes, kind: str = "application/x-tar") -> dict:
        url = f"{self.uploads}/repos/{self.repo}/releases/{release['id']}/assets?name={urllib.parse.quote(name, safe='')}"
        _status, _headers, got = self._ask("POST", url, data, {"Content-Type": kind}, ok=(201,))
        return json.loads(got)

    def remove(self, asset: dict) -> None:
        self._json("DELETE", f"/releases/assets/{asset['id']}", ok=(204,))

    def publish(self, release: dict, latest: bool = False) -> dict:
        return self._json("PATCH", f"/releases/{release['id']}", {"draft": False, "make_latest": "true" if latest else "false"})

    def delete(self, release: dict) -> None:
        self._json("DELETE", f"/releases/{release['id']}", ok=(204,))

    def immutable(self) -> bool:
        """Whether the repository locks a release once it is published."""
        try:
            return bool(self._json("GET", "/immutable-releases").get("enabled"))
        except Refused as e:
            if e.status == 404:
                return False
            raise

    def fetch(self, asset: dict) -> bytes:
        """A release's file, whole.  The API answers with it, or with the
        address it is at, which is asked without the token."""
        url = f"{self.api}/repos/{self.repo}/releases/assets/{asset['id']}"
        status, headers, data = self._ask("GET", url, headers={"Accept": "application/octet-stream"}, ok=(200, 302))
        if status == 200:
            return data
        _status, _headers, data = self._ask("GET", headers["location"], headers={"Accept": "application/octet-stream"},
                                            ok=(200,), auth=False)
        return data


def store(**kw) -> Store:
    """The store sources.toml names, with this machine's token."""
    from build import config
    return Store(config.store()["repo"], token(), **kw)
