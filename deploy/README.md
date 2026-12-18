# Deploying ubsite

ubsite is deployed from the machine it is built on to its hosts, each of which gets the same build: the **VPS** that serves sigmaai.au, as `ubsite.sigmaai.au`, the main site; and the host of `ubsite.ddns.net`, at home, which is **van**. `./deploy/deploy.sh` does everything that does not need root, and the ordinary deploy is `OPERATIONS.md`, Updating the site. This file names the things on each host that do need root, so they can be read before they are run. They are Tigran's to run.

They are **not** in the script on purpose. A deploy script that quietly acquires root is a deploy script nobody reads twice.

**The database is the artifact.** The source repositories are not on the hosts and do not need to be. `make data` runs on the development machine, where the LaTeX lives, and `var/ub.db` is rsynced. The hosts need no TeX and no sources.

---

## Who runs what, and where it lies

On a host the site runs as a user of its own, **`ubsite`**: a system user with no login, no password and no shell, which owns what the service writes and nothing else. A fault in the public service so has none of the login user's reach: not the files of that user's home, and not that user's other processes (`DECISIONS.md`, The service's own user).

Two users, then, with different work:

- **`tigran` deploys.** `deploy.sh` logs in as tigran, who owns the code, the venv, and everything a deploy ships. tigran is in the group `ubsite`, so can read what the service writes, and in `systemd-journal`, so can read its log. tigran may run any command as `ubsite` (the sudoers drop-in), which is how the accounts are copied off a host and how the commands that write there are run.
- **`ubsite` serves.** It reads the tree and writes in one directory. It cannot change the code it runs, by ownership. The unit gives it a root of its own, a bare directory in which nothing stands but what the service needs, read-only but for that directory (What the service sees, below).

```
/home/ubsite/                root:ubsite   0750   the account's home in name; it cannot write here
  root/                      root:root     0755   made once by root: the service's root, bare (the unit mounts in it)
  srv/                       tigran:ubsite 0750   made once by root; all below is tigran's but state/
    app/                     the tree deploy.sh keeps: code, .venv, var/ = what a deploy ships
    app.next/                the staged copy of the code, between deploys too
    builds/<name>/           a published build staged by tools/host.py: its code, its files, a venv of its own
    before/                  what was live before tools/host.py last switched: its way back
    repo.git/                a bare clone of this repository, where tools/host.py takes a build's code from
    python/                  uv's CPython, which the venv's python is a link to (uv and Python on a host)
    cache/                   uv's cache
    app/var/state/           ubsite:ubsite 0750   made once by root: all the service writes
        visits.db  user.db  board.v  peer.lock  account.toml  stats.passwd  accounts/
```

Everything is under `/home` because that is the big disk on the machines made from Tigran's image, whose `/` is small. `/home/ubsite` is root's, not the account's, so that the account cannot put another tree where its own code, and tigran's deploy commands, run from. uv's Python is in `srv/python` and not where uv keeps one by default, `~/.local/share/uv` in tigran's home, which `ubsite` cannot enter: the venv's interpreter is a link there (trap 80).

`var/state/` is the same path in a working tree and on a host (`ubsite/state.py`), so nothing has to say where it is. It is, exactly, what a host holds that no build can make again.

**A command of the site's that reads or writes `var/state` is run as `ubsite`**, from the tree:

```
cd /home/ubsite/srv/app && sudo -u ubsite .venv/bin/python -m ubsite.account list
```

Run as tigran it fails, having no right to write there, which is the failure to want. The databases there are SQLite's write-ahead kind, which a reader with no right to write in their directory cannot open for certain, so reading is done as `ubsite` too (trap 80).

---

## The root steps

Two blocks, each once on a host, with the first deploy between them. On the VPS tigran has no sudo beyond what the drop-in grants, so these are run as root, and are written without `sudo`.

### A. The account

A host needs `rsync` and `curl`, and `uv` for the deploying user, in its `PATH` or at `~/.local/bin/uv`: `deploy.sh` makes the venv with it.

```
adduser --system --group --home /home/ubsite --no-create-home --shell /usr/sbin/nologin ubsite
usermod -aG ubsite,systemd-journal tigran
install -d -o root   -g ubsite -m 0750 /home/ubsite
install -d -o tigran -g ubsite -m 0750 /home/ubsite/srv
install -d -o root   -g root   -m 0755 /home/ubsite/root
```

Then, from the development machine, the first deploy, which puts the tree there and starts nothing:

```
./deploy/deploy.sh --no-restart HOST
```

It stops, naming this block, where the account, the group or the tree's directory is missing. It warns where the last line's directory is missing, since the unit will not start without it. A group joined counts from the next login. Where ssh keeps a connection open and uses it again (`ControlMaster`, `ControlPersist`), one opened before the `usermod` goes on giving the old groups, and `ssh -O exit HOST` closes it (trap 81).

### B. Where it writes, the units, the sudoers drop-in

From `/home/ubsite/srv/app`:

```
install -d -o ubsite -g ubsite -m 0750 var/state
install -m0644 -o root -g root deploy/ubsite.service deploy/ubsite-backup.service deploy/ubsite-backup.timer /etc/systemd/system/
visudo -cf deploy/ubsite.sudoers && install -m0440 -o root -g root deploy/ubsite.sudoers /etc/sudoers.d/ubsite
systemctl daemon-reload
systemctl enable --now ubsite ubsite-backup.timer
systemctl start ubsite-backup && journalctl -u ubsite-backup -n 3 --no-pager
curl -s 127.0.0.1:8130/healthz
```

The drop-in grants tigran `systemctl restart|start|stop ubsite` and `systemctl start ubsite-peer`, which is what makes every later deploy password-free, and any command as `ubsite`. It grants nothing else of root's. The last two lines prove the nightly copy's unit (on a host with no accounts it says so) and the site.

A unit changed in the repository is installed again by this block's second line, then `systemctl daemon-reload` and `systemctl restart ubsite`. `deploy.sh` warns where the installed `ubsite.service`, `ubsite-backup.service` or `ubsite-backup.timer` is not the tree's. It does not look at `ubsite-peer.service`, `ubsite-peer.timer`, the sudoers drop-in or the nginx file: after a change to one of those, install it again by its own lines. It stops where the unit runs another user or another tree than it deploys to: restarted, such a unit would bring the other tree up, and `/healthz` there would say ok.

### What the service sees

Its root is `/home/ubsite/root` (`RootDirectory=`), a bare directory, and the unit puts there, by name and read-only, what the service needs: `/usr` and the four names that lead into it, `/etc`, the resolver's file under `/run`, the tree, and the two readings' masters under `/Audio/Urantia`. To write in, it puts there `var/state` and a `/tmp` of its own. `/usr/local` is emptied, being whatever a machine's owner installed. Nothing else of the machine is hidden, because nothing else is there: not a home, not another disk, not what is mounted at the machine's top next year. systemd makes the mount points in the directory itself the first time the unit starts, as empty directories of root's, so `ls /home/ubsite/root` says what the top of the service's world is, and nothing is ever stored there.

On the network the service answers nginx on loopback and, where a host has accounts, asks Google. The unit lets no packet go to a private range or come from one (`IPAddressDeny=`: the LAN a host stands in, above all at home), and lets the service listen on its own port alone (`SocketBindAllow=`, `SocketBindDeny=`). These are the unit's cgroup's, so a root shell put into that cgroup proves them, on the host:

```
sh -c 'echo $$ > /sys/fs/cgroup/system.slice/ubsite.service/cgroup.procs
  curl -s -m 4 -o /dev/null -w "an address of the LAN: %{http_code}\n" http://192.168.1.1/
  curl -s -m 8 -o /dev/null -w "a public address: %{http_code}\n" https://www.google.com/generate_204
  python3 -c "import socket; s = socket.socket(); s.bind((\"0.0.0.0\", 9999))"'
```

It prints 000, 204 and a `PermissionError`, in that order. The address of the LAN must be one that answers the same request from outside the unit, or the 000 proves nothing.

**Before adding to what the service needs**, try the view as an ordinary user: `bwrap`, binding the same paths and nothing else, with the service started inside on a spare port, and every kind of page, both kinds of recording, a question by meaning, a name resolved and a certificate verified asked of it. A path it lacks is a page that fails for a reader, and systemd says nothing. Once the unit is installed, read a worker's table of mounts (`/proc/<pid>/mountinfo`) and list its root (trap 83).

**A host whose installed unit has no root of its own** goes on running that unit until this is done there, in this order, the directory first: block A's last line; block B's second line, from the tree a deploy has brought; `systemctl daemon-reload`; `systemctl restart ubsite`. `deploy.sh` says at each deploy that the directory is wanting, and refuses to restart a unit whose root is not there.

### C. The certificate

The site's name must resolve to the host first. The certificate renews by the HTTP-01 challenge over port 80, which must therefore reach the host, and stay so.

```
certbot certonly --nginx -d ubsite.sigmaai.au --deploy-hook "systemctl reload nginx"
```

This comes **before** step D, and the site must not be linked into `/etc/nginx/sites-enabled/` yet. The nginx file names key files that do not exist until this step has run, and certbot runs `nginx -t` before doing anything, so an enabled site that points at a missing key stops it. With no server block claiming the name, certbot adds a temporary one of its own for the challenge.

`certonly` rather than plain `--nginx` so that certbot does not rewrite the nginx file on the host: the installed file stays identical to the repository's. `--nginx` still records `installer = nginx` in the renewal config, and certbot reloads nginx after a renewal on that alone. The `--deploy-hook` (saved as `renew_hook`) is a second reload. It is harmless, and it still fires if the installer is ever changed.

Take a **separate** certificate for the name rather than adding it to another site's: independent renewal, and one name failing cannot take the other down. `certbot.timer` already runs twice daily and will pick it up.

### D. The nginx site

`deploy/ubsite-sigmaai.nginx` is the VPS's and `deploy/ubsite.nginx` ubsite.ddns.net's: the same block with the other name and certificate, and `tests/test_nginx.py` fails if the two differ in anything else.

```
install -m0644 -o root -g root deploy/ubsite-sigmaai.nginx /etc/nginx/sites-available/ubsite.sigmaai.au
ln -s /etc/nginx/sites-available/ubsite.sigmaai.au /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
```

The installed file is world-readable (0644), so checking it against the repository's needs no root: `ssh sigmaai.au cat /etc/nginx/sites-available/ubsite.sigmaai.au | diff - deploy/ubsite-sigmaai.nginx`.

nginx only passes requests on to `127.0.0.1:8130`. It reads nothing of the tree, which is closed to it (trap 43), so no nginx file names where the tree is.

---

## The VPS: ubsite.sigmaai.au

The VPS is the machine that serves sigmaai.au, and `deploy.sh` reaches it by that name (x86_64, 8 cores, 31 GB, Ubuntu 26.04). It is the main site.

nginx there serves two other sites. `sigmaai.au` serves by path: Open WebUI at `/`, CashReconAI at `/cashreconai/`. urantia-library has a name of its own, `ulib.sigmaai.au`, and `sigmaai.au/library/` only redirects there. ubsite has a name of its own instead of a path. It assumes it lives at `/`: its links, its service worker's scope and the links stored in `ub.db` all do. And under a name of its own its offline copy and settings live in an origin of their own, apart from those apps.

```
sigmaai.au         ->  Open WebUI, /cashreconai/   (the default, implicitly; /library/ redirects)
ubsite.sigmaai.au  ->  127.0.0.1:8130   ubsite
ulib.sigmaai.au    ->  127.0.0.1:8000   urantia-library
```

* **ubsite is public**, and so the nginx block gives it limits of its own: a rate limit on `/search`, `client_max_body_size 1k`, and nothing else exposed.
* **No `default_server`.** The VPS declares none: `sigmaai.au` is the default on 80 and 443 only because `/etc/nginx/sites-enabled/` is read in name order and it comes first. `ubsite-sigmaai.nginx` must never claim it.
* **The name is an A record at GoDaddy**, which holds sigmaai.au's DNS (`ns43`/`ns44.domaincontrol.com`): `ubsite` → `187.77.167.246`. No AAAA: nginx there listens on IPv4 only.
* **Port 80 is open** (a VPS has no router to forget it), and sigmaai.au's own certificate renews over HTTP-01 through it, as this one does.
* **The recordings** are at `/Audio/Urantia/Urantia-MH-Audio-DVD`, Merritt Horn's, and `/Audio/Urantia/Urantia-USGNY-RUS-Voyner`, Григорий Войнер's Russian reading (4.5 GB), the paths the database records. `deploy.sh` copies neither. It holds each host's files to the database's list, by name and size, and stops where one is missing, or where the user the service runs as could not read one: then `chmod -R o+rX` the directory, as the files' owner (trap 80). Both are served by the app (`/audio/<key>/<name>`), never by nginx from the directory: many of the Russian files go out with an Info frame the database holds, put in as each is sent (`build/mp3.py`), and without it a browser plays past the place it is asked for (trap 48).
* **One `/stats` password opens both sites**: the two hosts have the same `stats.passwd`, a copy. Each host counts its own visitors in its own `var/state/visits.db`.

## The host of ubsite.ddns.net

van, at home, behind the router, which forwards 80 and 443 to it. nginx there serves two names on 443, told apart by name (TLS SNI):

```
ulib.ddns.net        ->  127.0.0.1:8000   urantia-library
ubsite.ddns.net      ->  127.0.0.1:8130   ubsite
_  (no-sni-default)  ->  444
```

Each is one `server` block. The browser sends the hostname in the TLS ClientHello before any certificate is chosen, so nginx picks the block and presents that block's certificate. Two things that will break it silently if ignored:

* `no-sni-default` must remain the **only** `default_server` on 443.
* `ubsite.ddns.net` must not also appear in `ulib.ddns.net`'s `server_name`. Two blocks claiming one name means the first parsed wins.

Steps C and D there are the VPS's with `ubsite.ddns.net` and `deploy/ubsite.nginx`. The recordings must be at the same two paths under `/Audio/Urantia/`.

### Moving it to another machine at home

Make and try everything on the new machine while the old one goes on serving, and move the router's two ports last, in one step. The router sends 443 to one machine, so the library's name moves with the site's: until the library is on the new machine too (by its own repository's `webapp/deploy/`, urantia-library's), its name answers 502 from there. Tigran allowed that for the day it took, the library there being a mirror of the one at `ulib.sigmaai.au`. In order:

- **The site first**, by blocks A and B, on the machine's loopback (`UBSITE_EMBED_HOSTS=van ./deploy/deploy.sh --no-restart van` between them, with the new machine's name for `van`).
- **The certificates are copied, not issued** (step C does not apply): the names resolve to the old machine until the router changes, so the challenge certbot answers cannot reach the new one. `/etc/letsencrypt`, whole, as root from one machine to the other (`tar -C /etc -cz letsencrypt`, and `tar -C /etc -xzpf` there), brings the certificates, their keys, the account and the renewals' settings. `python3-certbot-nginx` must be installed beside certbot, the renewals' files saying `authenticator = nginx`. A renewal can be tried there (`certbot renew --dry-run`) only once the router points at it, and the old machine's `certbot.timer` is turned off then. Simulated renewals succeed under nginx's drop-in, below.
- **The three sites**: `deploy/ubsite.nginx` as step D has it; the old machine's `no-sni-default` and the library's file, as they are; `/etc/nginx/sites-enabled/default`, which Ubuntu's package puts there, removed. And `server_tokens off;` in `/etc/nginx/nginx.conf`, where the package says `build`.
- **nginx's own unit**, a drop-in, since the machine is not the sites' alone:

```
install -d -m0755 /etc/systemd/system/nginx.service.d
install -m0644 -o root -g root deploy/nginx-sandbox.conf /etc/systemd/system/nginx.service.d/sandbox.conf
systemctl daemon-reload
nginx -t && systemctl restart nginx
```

  It hides every home and what such a machine keeps beside the sites (`/data`, `/Audio`, `/Books`, `/opt` and the like, by name) from nginx, which only passes requests on to loopback. A reload does not take it. `systemd-analyze security nginx` gives 5.2 with it, 9.4 without. A worker's own table of mounts shows each of them inaccessible (`/proc/<pid>/mountinfo`).
- **Each name tried against the new machine before the router knows of it**, with the real certificate, from another machine of the house: `curl --resolve ubsite.ddns.net:443:ADDRESS https://ubsite.ddns.net/healthz`, and so a page, a recording's range, a chunk of the offline copy twice (`X-Cache: MISS`, then `HIT`), port 80's redirect, and a name that is neither site, which must be dropped. The library's name answers 502 until the library is there. The site files can be tried before root installs anything, by an ordinary user on spare ports with a certificate made for the trial (trap 43).
- **The accounts.** The host at home has accounts and asks the VPS for the exchange (One account at both addresses). This procedure has not yet been run with them. One machine at home asks the VPS at a time: two that ask with one secret each show cursors the VPS did not answer them with, and every turn of each then tells everything again. So the new machine's `ubsite-peer.service` and `ubsite-peer.timer` are installed beforehand (One account at both addresses, as root on the host at home) and neither is started or enabled: with no `account.toml` a run ends "this host asks no other" and the unit fails. At the switch `var/state/account.toml` and `user.db` move with `visits.db` and `stats.passwd`: `user.db` by SQLite's backup as `visits.db` is, and `account.toml` read as `ubsite`, whose alone it is. It holds Google's client and, in `[peer]`, the two hosts' secret and `ask`, so the VPS is told nothing and nothing changes in Google's console. Both go into the new machine's `var/state` as Backups puts a copy back: the site stopped, `user.db` mode 0640 and `account.toml` mode 0600, and no `user.db-wal` or `user.db-shm` left beside it. As soon as the router has moved, stop the old machine's site and `systemctl disable --now ubsite-peer.timer` there, before the new machine's timer is on. The copy is older than what the old machine went on telling the VPS, and the exchange does not find that by itself where it is one telling behind, so always say so on the new machine once its site is up: `sudo -u ubsite .venv/bin/python -m ubsite.peer restored`. Then `plan`, one run by hand and `sudo systemctl enable --now ubsite-peer.timer` there, as One account at both addresses has them. A reader who signed in at the old machine after the copy signs in again. Last, the old machine holds a whole copy of the accounts that nothing deletes any more: disable its `ubsite-backup.timer` too, and remove its `var/state/user.db`, `user.db-wal`, `user.db-shm`, `var/state/accounts/` and `var/state/account.toml`. Privacy's 30 days ask it, and so does the secret in that file. The other safe order, not chosen here and Tigran's to rule: the old machine's site and timer stopped before the copies are made, which needs no `restored` and loses no session, and costs the minutes the name is down until the router moves.
- **At the switch**: a whole copy of the old machine's `visits.db` (SQLite's backup) and its `stats.passwd`; the site stopped on the new machine, the copies put into its `var/state` as `ubsite`, with no `visits.db-wal` or `visits.db-shm` left beside the file, and started; the router's 80 and 443; then, from outside the house, `/healthz` by the public name, which names the build that answers; the old machine's site, its `ubsite-peer.timer` and `ubsite-backup.timer`, nginx and `certbot.timer` stopped and disabled; the new one named in `deploy.sh` (`HOSTS`, `EMBED_HOSTS`, and its fast name in `copy_host()` where it has one), and one deploy to every host.

What the unit does not do for nginx: hold its packets to public addresses, as the site's are held. A reader in the house comes from a private address, so nginx's workers are kept from the house's other machines by the firewall or not at all.

---

## After that

```
./deploy/deploy.sh              # build here, ship to every host, restart each, poll /healthz
./deploy/deploy.sh sigmaai.au   # to one host
./deploy/deploy.sh --no-data    # code only; leave the database in place
```

The script's head lists its other flags, and `OPERATIONS.md`, Updating the site, is the procedure around it. Everything in it is unprivileged except the `sudo systemctl restart ubsite` on each host, and the commands it runs as `ubsite` to copy the accounts off a host and to ask how the exchange stands, all of which block B's drop-in authorised.

**Before anything is copied it asks whether the host is what the two blocks make it**, without root, and stops with the block that is missing: the account, tigran in its group, `/home/ubsite/srv` tigran's to write; and, where it will restart the unit, `var/state` there and `ubsite`'s, a command runnable as `ubsite`, and the unit running as `ubsite` in the tree it deploys to. After the code is in, it stops if anything in the tree is closed to the user that must read it.

On each host the code goes first to `app.next`, beside the live tree, and is copied into `app` only once the venv, the offline copy and the database are there, the moment before the restart. Jinja reads a changed template at once, so code copied in earlier would have the old process draw the new templates over the minutes the rest takes, and go on doing so where a later step failed. `app.next` stays between deploys, so each sends only what changed.

`/healthz` reports `"ok":true` with the paragraphs' count, 14586, the build's time, the text version, Search by meaning's state and the source commits. It queries the database rather than merely returning 200, so a deploy that ships a missing or truncated `ub.db` fails at the push instead of at a reader. The script polls it for up to three minutes, the time a host may take to load Search by meaning's model, and on a host that answers by meaning it asks one question and stops where no passage comes back. If `/healthz` never reports ok, it prints the unit's status and stops, before the next host. The hosts after it are then on the build before. Ask the stopped host's `/healthz` again, since a host slow after a large copy comes up a moment later, and once it says ok deploy to each host left by its name, `./deploy/deploy.sh van`.

The database is shipped to `var/ub.db.new` and then `mv`d, so a half-transferred file is never the one being served.

**What `systemctl status ubsite` says**, to any user: the processes, memory now and at its peak against the unit's `MemoryMax`, CPU time, tasks, and the bytes read and written and the bytes in and out over the network (`IOAccounting`, `IPAccounting`). `ps -u ubsite` is the service and nothing else, and `find /home/ubsite -user ubsite` everything it has ever written.

---

## A host that installs for itself

`python -m tools.host` installs a published build on the host it is run on, as tigran, with nothing copied from another machine (GitHub issue 19; `OPERATIONS.md`, Installing a build on a host, tells what it does). It needs no root step beyond blocks A and B: it restarts the unit and runs the accounts' backup by what the sudoers drop-in already grants. `deploy.sh` goes on working on the same host.

**The token.** A build is a release of the Fellowship's private repository `ubsite-data`, and the script reads it with a token that can read that repository and nothing else: on GitHub, a fine-grained personal access token whose resource owner is the Fellowship's organisation, for the one repository `ubsite-data`, with the repository permission Contents, read-only. It is kept in tigran's home and never under `/home/ubsite/srv`, all of which the service sees:

```
mkdir -p ~/.config/ubsite
chmod 700 ~/.config/ubsite
nano ~/.config/ubsite/token
chmod 600 ~/.config/ubsite/token
```

The file holds the token and nothing else. The script refuses one that is open to anyone else or lies under the base, and never takes a token from `gh` or from the environment.

**The first time on a host**, from a clone of this repository at the commit of a published build, since the tree `deploy.sh` left has no such script:

```
git clone https://github.com/The-Urantia-Book-Fellowship/ubsite ~/ubsite-clone
cd ~/ubsite-clone
git checkout COMMIT
python3 -m tools.host check
python3 -m tools.host install
```

After that the live tree has the script, and it is run from there: `cd /home/ubsite/srv/app`, then `.venv/bin/python -m tools.host status`, `install`, `back`. A host laid out otherwise says so in a file given as `--config FILE`: `base`, `user`, `unit`, `port`, `token`.

**What it keeps.** `builds/<name>/` for the build that is live, and for one that was refused or failed, until the next good switch; `before/`, what was live before the last switch, the databases and the offline copy's chunks as hard links, which take no room while the live tree has the same files; `repo.git/`. One level of going back: after `back`, or after a switch that failed and was taken back, `before/` is the build that is live.

**Putting a snapshot back by hand.** Where the script says NOT PUT BACK and exits 2, the site may be down, or its tree half of two builds; what was live is whole in `before/`. First the cause, which the script names (a unit that will not start: `systemctl status ubsite`, `journalctl -u ubsite -n 50`). Then:

```
cd /home/ubsite/srv/app
.venv/bin/python -m tools.host back
```

Where the script will not start from a tree that is half of two builds, the same from the snapshot, `cd /home/ubsite/srv/before`, with `/home/ubsite/srv/app/.venv/bin/python`, or from the clone. And with no script at all, as tigran:

```
cd /home/ubsite/srv
rsync -a --checksum --delete --exclude var/ --exclude .venv/ --exclude __pycache__/ before/ app/
cp -l before/var/ub.db app/var/ub.db.new
mv app/var/ub.db.new app/var/ub.db
cp -l before/var/bible.db app/var/bible.db.new
mv app/var/bible.db.new app/var/bible.db
cp -l before/var/embed.db app/var/embed.db.new
mv app/var/embed.db.new app/var/embed.db
cp -l before/var/offline/manifest.json app/var/offline/manifest.json.new
mv app/var/offline/manifest.json.new app/var/offline/manifest.json
sudo systemctl restart ubsite
curl -s http://127.0.0.1:8130/healthz
```

and, where the two builds' `requirements.txt` differ, `uv pip sync --compile-bytecode requirements.txt` in `app` before the restart, with uv set as uv and Python on a host, below, says; where their `.python-version` differ, the venv made again as it says too.

## uv and Python on a host

Every uv command on a host is run with two settings, which `deploy.sh` and `tools/host.py` set for themselves, and which are set by hand before any uv command there:

```
export UV_PYTHON_INSTALL_DIR=/home/ubsite/srv/python
export UV_CACHE_DIR=/home/ubsite/srv/cache
```

The first keeps uv's Python under the base, where the service can follow the venv's link to it: without it uv keeps one in `~/.local/share/uv`, which `ubsite` cannot enter (trap 80). The second keeps uv's cache on the venv's disk, which uv fills by hard links: without it a command run by hand fills a second cache in the home and fetches everything again. uv is the deploying user's, at `~/.local/bin/uv`, which is not in the `PATH` of a command run over ssh on the host at home: `deploy.sh` and the script look there for it.

**The Python is the patch `.python-version` pins**, 3.12.16 since 2026-12-18. `deploy.sh`, `tools/host.py` and `make venv` each make a venv anew where its `python` does not link into uv's directory of that version (trap 107), and sync it otherwise. So a new patch is one commit, tested on the machine the site is made on and published with a build, and a host takes it at its next install from the cache, the staged build having fetched it, with nothing done there by hand. The old Python stays in `srv/python`, since `back` past the change needs it. Once neither `app/` nor `before/` pins it, remove it by hand: `uv python uninstall 3.12.15`, with the two settings. A Python is put in `srv/python` by `uv python install --no-bin VERSION`, never by `uv python upgrade`, which would also put a `python3.12` of the site's in the deploying user's `~/.local/bin`.

**Every venv on a host is compiled at every sync** (`--compile-bytecode`). The service cannot write into its tree, and without the compiled files would compile every module it imports at every start of each worker.

**A new uv reads none of the cache an older one wrote**, keeping its own in folders of another number. The first sync after it fetches from PyPI, once: the script falls back by itself where its sync from the cache alone fails. Then `uv cache prune` removes the older version's folders.

**A host's venv made again by hand**, as on 2026-12-18, the site down from `stop` to `start` and Search by meaning a minute or two after:

```
cd /home/ubsite/srv/app
sudo systemctl stop ubsite
rm -rf .venv
uv venv --managed-python --python $(cat .python-version)
uv pip sync --offline --compile-bytecode requirements.txt
sudo systemctl start ubsite
curl -s http://127.0.0.1:8130/healthz
```

`/healthz` says the Python the service runs, which `tools/host.py status` shows and an install holds to the build's pin.

---

## Backups

`var/ub.db` is **derived** and must never be backed up: it rebuilds in a minute from the source repositories, and a restored stale copy is worse than none. What a host holds that no build makes again is `var/state/`, all of it `ubsite`'s.

**`var/state/visits.db`** is the visit counter's record (`OPERATIONS.md`, Visits). Losing it loses the history of who came, and nothing else. The site does not read it except on `/stats`. It holds no IP addresses. To keep a copy, made by SQLite's own backup as the user that owns it, and brought here:

```
ssh sigmaai.au 'cd /home/ubsite/srv/app && sudo -u ubsite .venv/bin/python -c "import os, sqlite3; os.umask(0o027); sqlite3.connect(\"var/state/visits.db\").backup(sqlite3.connect(\"var/state/visits-backup.db\"))"'
rsync -a sigmaai.au:/home/ubsite/srv/app/var/state/visits-backup.db var/visits-sigmaai.au-$(date +%F).db
ssh sigmaai.au 'sudo -u ubsite rm /home/ubsite/srv/app/var/state/visits-backup.db'
```

Each host's record is its own, and each is worth keeping.

`var/state/stats.passwd` is the scrypt hash of the `/stats` password. It is not kept in any copy: where a host has lost it, copy the other host's file there as `ubsite`, mode 0600, and the one password opens both again. `sudo -u ubsite .venv/bin/python -m ubsite.stats passwd`, from the tree, is for changing the password: it makes a new one, prints it once and writes the file over, so the password before stops opening that host, and the other host keeps it until the new file is copied there (`OPERATIONS.md`, Visits). The DB-IP database in `var/geoip/` is shipped by `deploy.sh`.

**The quiz's board** (`ubsite/board.py`) is kept with the accounts in `user.db`, a line an account's, and is in every copy of them, below. A `var/state/quiz.db` left on a host from an older board is read by nothing, nor are the copies of it in `var/board/` here. Removing them is Tigran's word.

**`var/state/user.db`** is the accounts (`ubsite/account.py`), on a host that has them: who has signed in, by Google's id, with an address, a name and a picture, and what each keeps, their settings, place and bookmarks. No build makes it again, and its readers would miss it.

**The host backs it up itself, every night**, since the hosts are the machines that are always on, and the workstation the site is built on runs only while it is worked at. The command is the site's own, `python -m ubsite.account backup`. It makes a copy beside the accounts, `var/state/accounts/user-<date>.db`, mode 0600, by SQLite's own backup, so that it is whole whatever the site is writing meanwhile. It reads the copy back, since an untested backup is a rumour. It deletes every copy there that is 29 days old, because Privacy says that copies made for safekeeping are deleted within 30 days. One line each night, in the journal.

It is run by a timer of the system's, `deploy/ubsite-backup.timer`, at 03:17 by the host's clock, which starts `deploy/ubsite-backup.service`: the same user as the site, `ubsite`, and the same sandbox, line for line (`tests/test_deploy.py`). Both are installed with the unit, in block B. `Persistent=true`: a host that was off at that hour makes its copy as it comes up.

```
systemctl list-timers ubsite-backup.timer      # when it last ran, and when it runs next
journalctl -u ubsite-backup -n 5 --no-pager    # what it said
```

`var/` is left alone by every deploy, so the copies stay. A host with no accounts says "no accounts: nothing to back up" each night.

**And a deploy takes one copy off the host**, before it ships anything. `deploy.sh` has the host make one, by SQLite's backup again and whatever build the host is running, brings it to `var/accounts/user-<host>-<date>.db` here, mode 0600, reads it back, and keeps that one alone, the copy of the deploy before going as it comes. It goes itself at 29 days, at the next deploy or as the dev server is next started (`make accounts-prune`). So between deploys the copies off the host are as old as the last deploy, and the nightly ones, which are on the host's own disk, cover a mistake or a damaged file and not the loss of the host. The deploy also says which nightly copy the host made last, and warns where there is none from the last two days, nobody watching a timer. A copy is that host's accounts and is never put on the other.

**To put one back**: stop the unit on its host (`sudo systemctl stop ubsite`), and on the host at home the exchange's timer too, which runs whether the site does or not (`sudo systemctl stop ubsite-peer.timer`, as root), put the copy at `var/state/user.db` as `ubsite`, mode 0640, remove any `user.db-wal` and `user.db-shm` beside it, start the unit. Who was signed in when the copy was made still is. An account keeps what it kept then. A browser that has exchanged with the account since finds the server's number behind its own, begins again by itself and brings what it has, so that what a reader did after the copy comes back from their own devices: no bookmark is lost, one removed since may return, and the settings are the copy's. `tests/test_account.py` (`test_a_backup_put_back_loses_no_one_and_the_browser_starts_over`) tries this on a copy the same command made.

**And where the two hosts exchange their accounts** (One account at both addresses), say so on the host the copy was put back on, once the unit is up, as `ubsite`: `sudo -u ubsite .venv/bin/python -m ubsite.peer restored`. It gives the database a new id, so that every browser of that host's starts over as above, which the number alone no longer guarantees once the other host's news has raised it. It drops the cursors, so that the next exchange tells everything, both ways. What the other host has from after the copy then comes back from it, an account deleted since is deleted again, and where the two differ the later stands. Always run it. The exchange finds most databases put back by itself, by cursors it never answered with, but not the host at home's where the copy is one telling behind: the VPS takes those cursors for an answer lost and asked again, and what that host told after the copy stays away from it until everything is next told again, a week at most. Then, on the host at home, start the timer again (`sudo systemctl start ubsite-peer.timer`).

---

## Accounts

Signing in with Google (`ubsite/account.py`), and what follows the account, a reader's settings, place and bookmarks. Both hosts have them, each host's client in a project of its own in Google's console, since Google asks one home page of a project. Each host has its own `var/state/user.db`, and the two keep them in step by themselves (One account at both addresses, below). A host is switched on by the three things below, together.

A host has accounts when it has `var/state/account.toml`, which holds the site's own origin and Google's client id and secret, and which no deploy touches. On the host, as the user the service runs as, no root:

```
cd /home/ubsite/srv/app && sudo -u ubsite .venv/bin/python -m ubsite.account setup
```

It asks for the origin (`https://ubsite.sigmaai.au`; on van `https://ubsite.ddns.net`, whose client is of another project in Google's console), the client id, and the secret, which it does not show, and writes the file with mode 0600. It writes the file whole, the origin and Google's client and nothing else. On a host that exchanges its accounts that takes away the `[peer]` table, and the exchange stops with no error on the site: after it, send the two hosts' secret again by the first block under One account at both addresses, and put back any `gone_day`. The client's redirect address in Google's console must be exactly the origin with `/account/callback`. The service need not be restarted: the file is read again when it changes. `python -m ubsite.account list` then names the origin and the callback, and lists the accounts. `grant ADDRESS FEATURE` and `revoke ADDRESS FEATURE` give and take what some accounts may use. `remove ADDRESS` deletes that account and everything kept for it, at once and without asking, on this host and, at the next exchange, on the other, and no copy put back brings it again (Backups). `backup` is the nightly copy's.

And the host's name goes into `ubsite/settings.py` `ACCOUNT_HOSTS`, in the repository, which is what shows the account's menu at the header's corner, and the offer to sign in at Settings' foot, on that host.

**Google's proof of the address.** For its app's name and logo to show on Google's own sign-in screen, Google wants the home page's address proved the owner's in Search Console. The main site is proved by a DNS record. For ubsite.ddns.net no record can be set (the name is No-IP's), so its proof is a URL-prefix property's: a file Google names, served at the site's root with the one line Google reads. `settings.py SITE_VERIFICATION` names it by host and `app.py site_verification` answers it on that host alone. Google asks for it again from time to time, so it stays. Signing in works without any of this.

**And nginx needs its location for the exchange**, `location = /account/sync`, with its zone, `ubsite_sync`, in both files and installed on both hosts. The site's limit for a body is 1 KB, which the account's other POSTs fit. The exchange carries the bookmarks, 500 to a request, so its location allows 1 MB (`app.py SYNC_BODY`), 30 a minute from one address. Without it nginx answers an exchange of more than 1 KB with 413, and a reader's bookmarks never reach the account. To install it, as root, which is Tigran's to run: the two commands for each host under The quiz's board, below. Until a host has its `var/state/account.toml` the location answers the app's 404, so it may be installed first.

**Through nginx** (trap 19; tried before it is installed as The offline copy's chunks, kept by nginx, says):

- An exchange of 3 KB or of 1 MB to `/account/sync` reaches the app, which answers for itself (401, no one being signed in, where the request carries the site's own `Origin` and `Content-Type: application/json`, and 403, `{"error": "origin"}`, where it does not). One of 1.2 MB is nginx's 413.
- 3 KB to `/account/logout`, and to `/account/sync/` with a slash, are nginx's 413, the site's 1 KB.
- A GET of `/account/sync` is the app's 405, and `/account` is the page, with no redirect.
- Of eighteen exchanges at once the twelfth and after are 429, and a page asked meanwhile is sent.

The accounts are `var/state/user.db`, made by the first sign-in, and what each keeps. It is the first thing on a host that cannot be made again: Backups, above, says how it is kept and put back.

## One account at both addresses

An account is the same at ubsite.sigmaai.au and ubsite.ddns.net (`ubsite/peer.py`; `DECISIONS.md` and `ARCHITECTURE.md`, Accounts). Each host keeps its own `var/state/user.db`, and a browser exchanges with the host it is read at and no other. The two servers keep the files in step, **the host of ubsite.ddns.net asking the VPS every five minutes**, over HTTPS, with a secret that is the two hosts' own. One small request where nothing has changed. No login, key or shell between the hosts, and the VPS holds nothing that opens the house.

A host takes part when three things are there, and until then the code is inert: the address answers 404 and no unit runs. Both hosts have all three. The steps below set a host up again.

| | the VPS, which answers | the host at home, which asks |
|---|---|---|
| `var/state/account.toml`, `[peer]` | `secret` | `secret`, the same, and `ask = "https://ubsite.sigmaai.au"` |
| nginx | `location = /account/peer`, in the site's file | the same file's, where the app answers 404 |
| systemd | nothing | `ubsite-peer.service` and `ubsite-peer.timer` |

**The secret**, 32 characters or more, is written by the host's own command, as `ubsite`, read from standard input so that it is in no command line and on no screen. Made here and sent to both, each line a command of its own:

```
S="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')"
printf '%s\n' "$S" | ssh sigmaai.au 'cd /home/ubsite/srv/app && sudo -u ubsite .venv/bin/python -m ubsite.peer setup'
printf '%s\n' "$S" | ssh van 'cd /home/ubsite/srv/app && sudo -u ubsite .venv/bin/python -m ubsite.peer setup --ask https://ubsite.sigmaai.au'
unset S
```

It is a table of `account.toml`, which no deploy touches and which stays the service's user's alone. The app reads the file again when it changes: no restart. `setup` needs the file that Accounts' `setup` wrote, and writes the `[peer]` table anew: a `gone_day` set by hand is to be put back after it, and without `--ask` on the host at home that host no longer asks.

**As root, on the VPS**, from `/home/ubsite/srv/app`:

```
install -m0644 -o root -g root deploy/ubsite-sigmaai.nginx /etc/nginx/sites-available/ubsite.sigmaai.au
nginx -t
systemctl reload nginx
```

**As root, on the host at home**, from `/home/ubsite/srv/app`:

```
sudo install -m0644 -o root -g root deploy/ubsite.nginx /etc/nginx/sites-available/ubsite.ddns.net
sudo nginx -t
sudo systemctl reload nginx
sudo install -m0644 -o root -g root deploy/ubsite-peer.service /etc/systemd/system/
sudo install -m0644 -o root -g root deploy/ubsite-peer.timer /etc/systemd/system/
sudo visudo -cf deploy/ubsite.sudoers
sudo install -m0440 -o root -g root deploy/ubsite.sudoers /etc/sudoers.d/ubsite
sudo systemctl daemon-reload
```

**Then, before the timer is on, what a run would change**, on the host at home. It changes nothing on either host: its own side is done on a copy of the database, the other's asked for and not kept.

```
cd /home/ubsite/srv/app
sudo -u ubsite .venv/bin/python -m ubsite.peer plan
```

It says how many accounts and things each host would tell and take. The first time, everything is told, both ways: every account of each host is made on the other, and an account its reader has at both is settled as a second device's first sign-in is, the elder account's settings whole, every bookmark of both, the later place. Then one run by hand under the unit, the journal's word for it, and the timer:

```
sudo systemctl start ubsite-peer
journalctl -u ubsite-peer -n 5 --no-pager
sudo systemctl enable --now ubsite-peer.timer
systemctl list-timers ubsite-peer.timer
```

**What the journal says.**

- Nothing, where nothing changed, but systemd's own two lines to a run.
- `here: 2 accounts made, 39 things written; there: 1 accounts met, 1 things written; in 1 page` where something did, by what each host took.
- `not this time: https://ubsite.sigmaai.au not reached: ...; the last good exchange 6 min ago` while the other host cannot be reached, which is no failure: the next run begins where that one did.
- `FAILED` and a failed unit once that has lasted an hour, or at once where the other host sent what no host of this site's sends, or refuses what this one sent. Nothing was taken from such a page and no cursor moved.
- `AMISS` where a host was told of an account as one it has, and had not. Everything is told again in the same run, and it is to be looked into, since no rule should ever cause it.

`python -m ubsite.peer state`, as `ubsite`, on either host, says whether it asks or answers, when the two last exchanged, and what waits to be told. A deploy asks it of both and warns where the host that asks is an hour behind.

**Between the timer's turns** the site on the host at home asks the VPS by itself: before it answers a browser that asks what is new, the account's menu opened above all, and before a sign-in; and after anything a reader wrote there. So a change made at ubsite.ddns.net is at the VPS within a second or two, and one made at ubsite.sigmaai.au is at the home host the moment a reader asks there, or at the timer's next turn. These are the site's own process, under `ubsite.service`, with the same secret and the same line out. They say nothing where they succeed. Where the VPS is not reached, one warning goes to the site's journal (`journalctl -u ubsite`), the VPS is left alone for a minute, and the reader is answered all the same. Stopping the timer does not stop them: to stop the exchange altogether, take `ask` out of that host's `[peer]`.

**A deploy** needs nothing more: both hosts get one build, and for the minutes between the two a host that speaks another version of the exchange is refused and the run waits. `sudo systemctl start ubsite-peer` (`ubsite.sudoers`) runs one now. **To stop the exchange**: `sudo systemctl disable --now ubsite-peer.timer` on the host at home, and `ask` taken out of its `account.toml` `[peer]`, which the site reads again by itself. Each site goes on alone with the accounts it has, and takes up again, telling what changed, when both are back.

**Safeguards a keeper should know.** No more than 20 accounts are deleted on a host at the other's word in a day. A run that would is refused whole and says `deletions`, and `gone_day = N` in that host's `[peer]` lets a larger number through where it is meant. Everything is told again once a week by itself, and `sudo -u ubsite .venv/bin/python -m ubsite.peer full`, on the host at home, from the tree, does so now: `plan`, `run` and `full` are the asking host's, and on the VPS each says "this host asks no other". After a copy of the accounts is put back: Backups, above.

**Through nginx** (trap 19; tried before it is installed as The offline copy's chunks, kept by nginx, says, with `deploy/ubsite-sigmaai.nginx`): `/account/peer` is 404 without the secret and with another, and 405 to a GET. With it, 2 MB reaches the app and 9 MB is nginx's 413, while `/account/sync` keeps its own 1 MB. Of a hundred requests at once most are refused, 429. The access log holds no secret, which is a header. `tools/peer_e2e.py` runs the exchange in Chrome on the site run twice on this machine (its head says how). A step never yet run on the hosts, the accounts moved to another machine or a copy put back, is tried here first on copies of the two hosts' own databases, the ones each deploy leaves in `var/accounts/`: each copy given to a site of its own by `UB_USER_DB`, with an `account.toml` written for the trial and named by `UB_ACCOUNT_CONF` (`ubsite/account.py`), one site answering on a spare port and the other asking it at `http://localhost`, `plan` before any run. Never a host's own `account.toml`: with the real secret and `ask`, the copy would ask the VPS itself, as the host at home put back from a copy.

---

## The quiz's board

**One board at both addresses**, a line the account's (`DECISIONS.md`, The quiz): kept with the accounts in `var/state/user.db`, and passed between the two hosts with them, by the exchange above. It needs nothing installed of its own: no unit, no secret and no nginx change. The host at home tells the main site of a line put on or taken off there as the answer goes, and hears of one at the main site at its next asking, every five minutes or when a reader there looks at their own line.

Its writes, `/quiz/board/join` and `/quiz/board/answers`, have nginx locations of their own, exact matches (trap 19), with a body of up to 16 KB and 10 a minute from one address, installed on both hosts. `/quiz/board/leave` and everything else keep the 1 KB limit. Should a host's file ever differ from the repository's, as root, which is Tigran's to run:

```
# the VPS, from /home/ubsite/srv/app
install -m0644 -o root -g root deploy/ubsite-sigmaai.nginx /etc/nginx/sites-available/ubsite.sigmaai.au
nginx -t && systemctl reload nginx
# ubsite.ddns.net's host
install -m0644 -o root -g root deploy/ubsite.nginx /etc/nginx/sites-available/ubsite.ddns.net
nginx -t && systemctl reload nginx
```

Through nginx itself (trap 19), on each site:

- `curl -s -o /dev/null -w '%{http_code}\n' https://ubsite.sigmaai.au/quiz/board` is 200, not a 301. (With `-I` it is the app's 405, a HEAD, which is no 301 either.)
- `/quiz/board/lines` is the board, `{"lines": []}` where nobody is on it, the same at both addresses once the hosts have exchanged.
- `/quiz/board/me` with no cookie is a 401, `{"error": "signed out"}`, and so is a POST to `/quiz/board/join` with no cookie that carries the site's own `Origin` and `Content-Type: application/json`. Without them it is the app's 403, `{"error": "origin"}`. One of 40 KB is nginx's 413.
- An `OPTIONS` to `/quiz/board/join` with the other site's `Origin` is a 405 with no `Access-Control-Allow-Origin`.

A line that should not be there is hidden on either host, and is then hidden at both addresses once they have exchanged. The line and its answers are kept, and its reader is not told. By the account's number on that host, which `list` gives, with the name and the address:

```
cd /home/ubsite/srv/app
sudo -u ubsite .venv/bin/python -m ubsite.board list
sudo -u ubsite .venv/bin/python -m ubsite.board hide ID       # and `show ID` to put it back
```

The name and the picture are Google's, so there is nothing to rename: a reader changes them in their Google account, and the board has them from the next time they sign in.

---

## Search by meaning

A host answers Search by meaning (`ubsite/meaning.py`; `ARCHITECTURE.md`, Search by meaning) where it has the model, `var/embed/bge-m3/`, and the vectors, `var/embed.db`. `deploy.sh` ships both to the hosts its `EMBED_HOSTS` names, both hosts by default. On a host without them `/healthz` says `"meaning": null` and the page says Search by meaning is not available on this site.

Two steps need root on such a host, once, and neither is run by `deploy.sh`. Both hosts have had both.

**1. The unit's memory, before the first deploy that carries the model.** Each of the two workers holds the model, 1.5 GB, and the vectors, 0.25 GB, private to it, so `deploy/ubsite.service` says `MemoryMax=6G`. `deploy.sh` reads the limit on the host (`systemctl show ubsite -p MemoryMax`, no root) and stops, naming this step, where it is under 6G. The unit is installed by block B's second line, above, with `systemctl daemon-reload` and `systemctl restart ubsite`. `systemctl show ubsite -p MemoryMax` then says `MemoryMax=6442450944`.

**2. nginx's limit, after the deploy.** The search works without it, behind the app's own cap (one embedding at a time in a worker, four waiting). This adds twenty questions a minute from one address, in a zone of its own, on `location = /meaning/find`. From `/home/ubsite/srv/app` on the host, as root. These are the VPS's lines. On the host at home they are the two for it under The quiz's board, above:

```
install -m0644 -o root -g root deploy/ubsite-sigmaai.nginx /etc/nginx/sites-available/ubsite.sigmaai.au
nginx -t && systemctl reload nginx
```

Then, from anywhere: twelve questions one after another, of which the twelfth is answered 429, eleven being the burst and the one that is due (after that one more every three seconds), and the page says "That was many questions in a short time." Sent all at once, some questions are refused by nginx with 429, and some by the app's own cap with 503.

**Through nginx** (trap 19; tried before it is installed as The offline copy's chunks, kept by nginx, says, with `deploy/ubsite-sigmaai.nginx`):

- The file parses, and `/meaning` is the page.
- A question is answered through it with its twenty passages, in Russian too.
- One of 300 Cyrillic letters, the longest the page sends, is a body of 609 bytes and goes through the site's 1 KB. A body of 1.1 KB is nginx's 413, which the page words as a question too long.
- A GET of `/meaning/find` is the app's 405.
- Of a run of questions the twelfth and every one after it is a 429.

**The runtime's telemetry, off.** onnxruntime, which runs the model, reports to Microsoft unless `ORT_DISABLE_TELEMETRY=1` is in the environment as it loads (trap 79). `ubsite/meaning.py` sets it itself before its one import, so a host needs no step for it, and `deploy/ubsite.service` says it too. With it on, a worker's start writes "Failed to persist telemetry device ID" in the journal, the unit having no home to write in: `journalctl -u ubsite | grep -i telemetry` must be empty after a restart.

After a deploy: `curl -s https://ubsite.sigmaai.au/healthz` says `"meaning":true`; `systemctl show ubsite -p MemoryCurrent` on the host is about 4 GB once both workers have answered; and `journalctl -u ubsite | grep "Search by meaning"` is empty, a line there being the model that failed to load, with why.

## The offline copy's chunks, kept by nginx

Every browser fetches the offline copy. nginx keeps each chunk the app has sent once (`proxy_cache`, in the location `~ "^/offline/c/[0-9a-f]{16}\.gz$"` of both server blocks) and answers the next browser from its own file, without asking the app. A chunk is named by the hash of what it holds, so a kept one is never out of date. What a deploy changes has a new name, and the app sends that once more. Nothing of the tree is opened to nginx.

**A cache, not the files themselves.** nginx runs as `www-data`, and the tree is closed to it: `/home/ubsite` and `/home/ubsite/srv` are 0750, for root, tigran and the group `ubsite`. So a `location` with an `alias` to `var/offline/c/` would answer 403 (trap 43). The cache needs nothing opened.

**Where it is, and what keeps it from growing.** `/var/cache/ubsite-nginx`, which nginx makes for itself, owned by `www-data`, when it reads the file (`nginx -t` makes it too). It makes the last level of the path only, so this is one level under `/var/cache`, which both hosts have. `/var/cache/nginx` is on neither. nginx's cache manager deletes a chunk nobody has asked for in 60 days (`inactive=60d`) and, past 600 MB, those asked for longest ago first (`max_size=600m`). The tree's own `var/offline/c` is pruned by `deploy.sh` of what neither the new manifest nor the one before names. Everything under `/var/cache/ubsite-nginx` may be deleted at any time: nginx fills it again from the app.

**To install it**, as root, which is Tigran's to run. The `diff` of step D above shows what installing the repository's file will change on a host: where it shows the cache's lines and nothing else, this brings the cache and nothing else:

```
# the VPS, from /home/ubsite/srv/app
install -m0644 -o root -g root deploy/ubsite-sigmaai.nginx /etc/nginx/sites-available/ubsite.sigmaai.au
nginx -t && systemctl reload nginx
# ubsite.ddns.net's host
install -m0644 -o root -g root deploy/ubsite.nginx /etc/nginx/sites-available/ubsite.ddns.net
nginx -t && systemctl reload nginx
```

Then, through nginx itself, with a chunk the manifest names, on each site:

```
c=$(curl -s https://ubsite.sigmaai.au/offline/manifest.json | python3 -c 'import json, sys; print(json.load(sys.stdin)["chunks"][0]["file"])')
curl -sI https://ubsite.sigmaai.au/offline/$c | grep -i x-cache     # MISS
curl -sI https://ubsite.sigmaai.au/offline/$c | grep -i x-cache     # HIT
```

Without the cache the same `curl -sI` shows nothing: the app answers a HEAD with 405, and it is nginx's cache that turns one into a GET. As root, `du -sh /var/cache/ubsite-nginx` says how much it holds.

**To try a change to an nginx file before root installs it**, since no test of the app sees nginx (trap 19): build nginx of the hosts' version (1.28.3 on both when last tried) in a scratch directory, and run it as an ordinary user in front of the dev server with the repository's file, only the ports, the certificate and the paths changed (trap 43). For the chunks:

- A chunk is a MISS and then a HIT, byte for byte the file, by GET, HEAD, a range and with a query added, the app asked once.
- A name that is no chunk is the app's 404 each time and is not kept. `/offline/c` stays the app's 404, with no redirect.
- The manifest, a page, `/api` and the stylesheet go as before.
- With `max_size=5m` a whole copy is cut to under that within seconds.

`tests/test_nginx.py` holds the pattern to the app's `RE_CHUNK`, the key to the path alone, the directory to one level under `/var/cache`, and both limits in place.

## How the hosts came to stand

Both hosts were set up by the steps above, and both hold one build. What is particular to each beyond them:

- **The VPS** runs the site as `ubsite` from `/home/ubsite/srv/app`. The unit it ran before, as the login user from that user's home, is kept at `/root/ubsite.service.before`. It names another user and another tree, and `deploy.sh` stops where an installed unit does that.
- **The host at home is van.** It took ubsite.ddns.net over from pi5 by Moving it to another machine at home, above: its certificates were brought from pi5 and renew there over the router's port 80, and nginx runs under the drop-in. pi5 serves neither site now and is not deployed to. The library at `ulib.ddns.net` is urantia-library's, a mirror of `ulib.sigmaai.au`, and runs on van as a user of its own, `ulib`, set up by its own repository.

Four matters about the hosts themselves are open, and Tigran's to decide (`DECISIONS.md`, The service's own user):

- **A firewall rule on van** to keep nginx's workers from the house's other machines. Until there is one, nothing does: the drop-in hides paths and holds no packets (What the unit does not do for nginx, above).
- **The VPS's other services** still run as the login user. This is noted for Tigran and is not part of ubsite's setup.
- **A firewall rule by uid** to keep `ubsite` from the other services on 127.0.0.1: the unit's `IPAddressDeny=` leaves loopback open, nginx coming that way.
- **`ptrace_scope` on the VPS** is still 0.
