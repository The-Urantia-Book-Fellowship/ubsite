"""A stand-in for GitHub's releases API, for the tests of what is sent there.

tools/ubsite_data.py is the client of ubsite-data's releases, and the real
API is met only when a release is made.  Fake keeps releases and their files
in memory and answers, on this machine, the few calls the client makes, as
GitHub's documentation has them: a draft is found by listing and by no tag;
a file's bytes are at another address, which refuses a request that brings
the token; a published release is locked where the repository says so, and
is the latest only where it was published as that.  `script` puts an answer
of the test's own in place of the next call that matches, and `seen` keeps
what was asked.

Shared by tests/test_packs.py and tests/test_builds.py, each of which names
it (trap 98): a change here is a change to both.
"""

import hashlib
import http.server
import json
import threading
import urllib.parse

REPO = "someone/store"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Fake:
    """GitHub's releases, as far as tools/ubsite_data.py asks of them."""

    def __init__(self):
        self.releases, self.assets, self.n = {}, {}, 0
        self.latest = None                  # the release published as the latest
        self.locked = True                  # the repository's Release immutability
        self.hash = sha                     # what a file sent is hashed as
        self.script = []                    # (method, part of the path, what to do), each used once
        self.seen = []                      # (method, path, with the token)
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, status, payload=None, headers=None, raw=None):
                body = raw if raw is not None else (b"" if payload is None else json.dumps(payload).encode())
                self.send_response(status)
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def handle_one(self, method):
                u = urllib.parse.urlsplit(self.path)
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                fake.seen.append((method, u.path, "Authorization" in self.headers))
                for i, (m, part, act) in enumerate(fake.script):
                    if m == method and part in self.path:
                        del fake.script[i]
                        return act(self, u, body)
                return fake.route(self, method, u, body)

            def do_GET(self):
                self.handle_one("GET")

            def do_POST(self):
                self.handle_one("POST")

            def do_PATCH(self):
                self.handle_one("PATCH")

            def do_DELETE(self):
                self.handle_one("DELETE")

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def new(self) -> int:
        self.n += 1
        return self.n

    def shown(self, a):
        return {k: v for k, v in a.items() if k not in ("data", "release")}

    def add(self, release, name, data, state="uploaded"):
        a = {"id": self.new(), "release": release["id"], "name": name, "state": state, "size": len(data),
             "digest": f"sha256:{self.hash(data)}", "data": data}
        self.assets[a["id"]] = a
        return a

    def route(self, h, method, u, body):
        q = dict(urllib.parse.parse_qsl(u.query))
        parts = u.path.strip("/").split("/")
        if parts[0] == "blob":
            if "Authorization" in h.headers:
                return h.answer(400, raw=b"a signed address refuses a token")
            return h.answer(200, raw=self.assets[int(parts[1])]["data"])
        up = parts[0] == "up"
        parts = parts[1:] if up else parts
        if parts[:3] != ["repos", *REPO.split("/")] or "Authorization" not in h.headers:
            return h.answer(404, {"message": "Not Found"})
        rest = parts[3:]
        page = lambda rows: rows[(int(q.get("page", 1)) - 1) * int(q["per_page"]):][:int(q["per_page"])]  # noqa: E731
        if rest == ["immutable-releases"]:
            return h.answer(200, {"enabled": self.locked, "enforced_by_owner": False})
        if rest == ["releases"] and method == "GET":
            return h.answer(200, page(list(self.releases.values())))
        if rest == ["releases"] and method == "POST":
            want = json.loads(body)
            r = {"id": self.new(), "tag_name": want["tag_name"], "name": want["name"], "body": want["body"],
                 "draft": want["draft"], "immutable": False, "html_url": f"{self.base}/r"}
            self.releases[r["id"]] = r
            return h.answer(201, r)
        if rest == ["releases", "latest"]:
            r = self.releases.get(self.latest)
            return h.answer(200, r) if r else h.answer(404, {"message": "Not Found"})
        if rest[:2] == ["releases", "tags"]:
            found = [r for r in self.releases.values() if r["tag_name"] == rest[2] and not r["draft"]]
            return h.answer(200, found[0]) if found else h.answer(404, {"message": "Not Found"})
        if rest[:2] == ["releases", "assets"]:
            a = self.assets.get(int(rest[2]))
            if a is None:
                return h.answer(404, {"message": "Not Found"})
            if method == "DELETE":
                if self.releases[a["release"]]["immutable"]:
                    return h.answer(422, {"message": "Cannot delete assets from an immutable release"})
                del self.assets[a["id"]]
                return h.answer(204)
            return h.answer(302, headers={"Location": f"{self.base}/blob/{a['id']}"})
        r = self.releases.get(int(rest[1]))
        if r is None:
            return h.answer(404, {"message": "Not Found"})
        if rest[2:] == ["assets"] and method == "GET":
            return h.answer(200, page([self.shown(a) for a in self.assets.values() if a["release"] == r["id"]]))
        if rest[2:] == ["assets"] and method == "POST" and up:
            if r["immutable"]:
                return h.answer(422, {"message": "Cannot upload assets to an immutable release"})
            if any(a["release"] == r["id"] and a["name"] == q["name"] for a in self.assets.values()):
                return h.answer(422, {"message": "Validation Failed", "errors": [{"code": "already_exists"}]})
            return h.answer(201, self.shown(self.add(r, q["name"], body)))
        if len(rest) == 2 and method == "PATCH":
            want = json.loads(body)
            if want.get("draft") is False and r["draft"]:
                r["draft"], r["immutable"] = False, self.locked
                if want.get("make_latest") == "true":
                    self.latest = r["id"]
            return h.answer(200, r)
        if len(rest) == 2 and method == "DELETE":
            del self.releases[r["id"]]
            return h.answer(204)
        return h.answer(404, {"message": "Not Found"})
