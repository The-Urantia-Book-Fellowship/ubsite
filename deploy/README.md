# Deploying ubsite

ubsite is deployed from the machine it is built on to its hosts, each of which gets the same build: the **VPS** that serves sigmaai.au, as `ubsite.sigmaai.au`, the main site; and the host of `ubsite.ddns.net`, at home. `./deploy/deploy.sh` does everything that does not need root. This file names the things on each host that do, so they can be read before they are run.

They are **not** in the script on purpose. A deploy script that quietly acquires root is a deploy script nobody reads twice.

`ubsite.ddns.net` is on **van** since 2026-11-29, installed as this file says, with the name's certificate and the visit counter's record brought from **pi5**, which served that site from 2026-10-08 until that evening (not deployed to after 2026-11-23) and does not face the internet any more. The library that shared pi5's nginx with it, ulib.ddns.net, a mirror of the one at ulib.sigmaai.au, followed on 2026-11-30, as a user of its own there too, `ulib` (its own repository's `webapp/deploy/`); its name answered 502 from van in between. Since that evening it refreshes itself from the main library every 20 minutes, van asking over HTTPS (that repository's `webapp/backend/replica.py`).

**The database is the artifact.** The source repositories are not on the hosts and do not need to be. `make data` runs on the development machine, where the LaTeX lives, and `var/ub.db` is rsynced. The hosts need no TeX and no sources.

---

## Who runs what, and where it lies

Since 2026-11-29 the site runs on a host as a user of its own, **`ubsite`**: a system user with no login, no password and no shell, which owns what the service writes and nothing else. Until then it ran as the login user, `tigran`, from that user's home, and a fault in a public service was a fault with that user's reach: every file in the home it could read, and every other process of that user it could signal. (`DECISIONS.md`, The service's own user.)

Two users, then, with different work:

- **`tigran` deploys.** `deploy.sh` logs in as tigran, who owns the code, the venv, and everything a deploy ships. tigran is in the group `ubsite`, so can read what the service writes; in `systemd-journal`, so can read its log; and may run a command as `ubsite` (the sudoers drop-in), which is how the board and the accounts are copied off a host and how the commands that write there are run.
- **`ubsite` serves.** It reads the tree and writes in one directory. It cannot change the code it runs, by ownership; and the unit gives it a root of its own, a bare directory in which nothing stands but what the service needs, read-only but for that directory (What the service sees, below).

```
/home/ubsite/                root:ubsite   0750   the account's home in name; it cannot write here
  root/                      root:root     0755   made once by root: the service's root, bare (the unit mounts in it)
  srv/                       tigran:ubsite 0750   made once by root; all below is tigran's but state/
    app/                     the tree deploy.sh keeps: code, .venv, var/ = what a deploy ships
    app.next/                the staged copy of the code, between deploys too
    python/                  uv's CPython, which the venv's python is a link to
    cache/                   uv's cache
    app/var/state/           ubsite:ubsite 0750   made once by root: all the service writes
        visits.db  user.db  board.v  account.toml  stats.passwd  accounts/
```

Under `/home` because that is the big disk on the machines made from Tigran's image, whose `/` is small (Tigran, 2026-11-29). `/home/ubsite` is root's, not the account's, so that the account cannot put another tree where its own code, and tigran's deploy commands, run from. uv's Python is in `srv/python` and not where uv keeps one by default, `~/.local/share/uv` in tigran's home, which `ubsite` cannot enter: the venv's interpreter is a link there.

`var/state/` is the same path in a working tree and on a host (`ubsite/state.py`), so nothing has to say where it is. It is, exactly, what a host holds that no build can make again.

**A command of the site's that reads or writes `var/state` is run as `ubsite`**, from the tree:

```
cd /home/ubsite/srv/app && sudo -u ubsite .venv/bin/python -m ubsite.account list
```

Run as tigran it fails, having no right to write there, which is the failure to want. The three databases are SQLite's write-ahead kind, which a reader with no right to write in their directory cannot open for certain, so reading is done as `ubsite` too.

---

## The root steps

Two blocks, each once on a host, with the first deploy between them. On the VPS tigran has no sudo beyond what the drop-in grants, so these are run as root, and are written without `sudo`.

### A. The account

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

It stops, naming this block, where the account, the group or the tree's directory is missing, and warns where the last line's is: the unit will not start without it. A group joined counts from the next login: where ssh keeps a connection open and uses it again (`ControlMaster`, `ControlPersist`), one opened before the `usermod` goes on giving the old groups, and `ssh -O exit HOST` closes it.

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

The drop-in grants tigran `systemctl restart|start|stop ubsite`, which is what makes every later deploy password-free, and any command as `ubsite`; nothing else of root's. The last two lines prove the nightly copy's unit (on a host with no accounts it says so) and the site.

A unit changed in the repository is installed again by this block's second line, `systemctl daemon-reload` and `systemctl restart ubsite`. `deploy.sh` warns where an installed unit is not the tree's, and stops where the unit runs another user or another tree than it deploys to: restarted, such a unit would bring the other tree up, and `/healthz` there would say ok.

### What the service sees

Its root is `/home/ubsite/root` (`RootDirectory=`), a bare directory, and the unit puts there, by name and read-only, what the service needs: `/usr` and the four names that lead into it, `/etc`, the resolver's file under `/run`, the tree, and the two readings' masters under `/Audio/Urantia`; and, to write in, `var/state` and a `/tmp` of its own. `/usr/local` is emptied, being whatever a machine's owner installed. Nothing else of the machine is hidden, because nothing else is there: not a home, not another disk, not what is mounted at the machine's top next year. systemd makes the mount points in the directory itself the first time the unit starts, as empty directories of root's, so `ls /home/ubsite/root` says what the top of the service's world is, and nothing is ever stored there.

Until 2026-11-29 the unit hid the homes and `/Books` by name and left the rest in view, which is right for a machine that holds nothing else and wrong for one that is not the site's alone, as the host at home is. What the service's user could read of them by the files' own modes was little; a root of its own does not depend on every mode on the machine being right.

On the network the service answers nginx on loopback and, where a host has accounts, asks Google. The unit lets no packet go to a private range or come from one (`IPAddressDeny=`: the LAN a host stands in, above all at home), and lets the service listen on its own port alone (`SocketBindAllow=`, `SocketBindDeny=`). These are the unit's cgroup's, so a root shell put into that cgroup proves them, on the host:

```
sh -c 'echo $$ > /sys/fs/cgroup/system.slice/ubsite.service/cgroup.procs
  curl -s -m 4 -o /dev/null -w "an address of the LAN: %{http_code}\n" http://192.168.1.1/
  curl -s -m 8 -o /dev/null -w "a public address: %{http_code}\n" https://www.google.com/generate_204
  python3 -c "import socket; s = socket.socket(); s.bind((\"0.0.0.0\", 9999))"'
```

000, 204 and a `PermissionError`, in that order (on van, 2026-11-29, against a machine of the LAN that answers the same request from outside the unit).

The view itself was tried before any unit had it, as an ordinary user: `bwrap`, binding the same paths and nothing else, with the service started inside on a spare port and every kind of page, both kinds of recording, a question by meaning, a name resolved and a certificate verified asked of it. Do that again before adding to what the service needs: a path it lacks is a page that fails for a reader, and systemd says nothing.

**A host set up before 2026-11-29's unit** (the VPS) goes on running the unit it has until this is done there, in this order, the directory first: block A's last line; block B's second line, from the tree a deploy has brought; `systemctl daemon-reload`; `systemctl restart ubsite`. `deploy.sh` says at each deploy that the directory is wanting, and refuses to restart a unit whose root is not there.

### C. The certificate

The site's name must resolve to the host first. The certificate renews by the HTTP-01 challenge over port 80, which must therefore reach the host, and stay so.

```
certbot certonly --nginx -d ubsite.sigmaai.au --deploy-hook "systemctl reload nginx"
```

This comes **before** step D, and the site must not be linked into `sites-enabled/` yet. The nginx file names key files that do not exist until this step has run, and certbot runs `nginx -t` before doing anything, so an enabled site that points at a missing key stops it. With no server block claiming the name, certbot adds a temporary one of its own for the challenge.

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

nginx only passes requests on to `127.0.0.1:8130`. It reads nothing of the tree, which is closed to it as tigran's home was (trap 43), so nothing in an nginx file names where the tree is, and none changed when the tree moved.

---

## The VPS: ubsite.sigmaai.au

The VPS is the machine that serves sigmaai.au, and `deploy.sh` reaches it by that name (x86_64, 8 cores, 31 GB, Ubuntu 26.04). ubsite went live there on 2026-10-14, and it is the main site.

nginx there serves two other sites. `sigmaai.au` serves by path: Open WebUI at `/`, CashReconAI at `/cashreconai/`. urantia-library has a name of its own, `ulib.sigmaai.au`, since 2026-10-25; until then it was at `sigmaai.au/library/`, which now only redirects there. ubsite has a name of its own instead of a path. It assumes it lives at `/`: its links, its service worker's scope and the links stored in `ub.db` all do. And under a name of its own its offline copy and settings live in an origin of their own, apart from those apps.

```
sigmaai.au         ->  Open WebUI, /cashreconai/   (the default, implicitly; /library/ redirects)
ubsite.sigmaai.au  ->  127.0.0.1:8130   ubsite
ulib.sigmaai.au    ->  127.0.0.1:8000   urantia-library
```

* **ubsite is public**, and so the nginx block gives it limits of its own: a rate limit on `/search`, `client_max_body_size 1k`, and nothing else exposed.
* **No `default_server`.** The VPS declares none: `sigmaai.au` is the default on 80 and 443 only because `sites-enabled/` is read in name order and it comes first. `ubsite-sigmaai.nginx` must never claim it.
* **The name is an A record at GoDaddy**, which holds sigmaai.au's DNS (`ns43`/`ns44.domaincontrol.com`): `ubsite` → `187.77.167.246`. No AAAA: nginx there listens on IPv4 only.
* **Port 80 is open** (a VPS has no router to forget it), and sigmaai.au's own certificate renews over HTTP-01 through it, as this one does.
* **The recordings** are at `/Audio/Urantia/Urantia-MH-Audio-DVD`, Merritt Horn's, and `/Audio/Urantia/Urantia-USGNY-RUS-Voyner`, Григорий Войнер's Russian reading (since 2026-11-12; 4.5 GB), the paths the database records. `deploy.sh` copies neither: it holds each host's files to the database's list, by name and size, and stops where one is missing, or where the user the service runs as could not read one (Merritt Horn's came off the disc as 0400, the owner's alone, and were made readable on 2026-11-29: `chmod -R o+rX`, as their owner). Both are served by the app (`/audio/<key>/<name>`), never by nginx from the directory: 1,356 of the Russian files go out with an Info frame the database holds, put in as each is sent (`build/mp3.py`), and without it a browser plays past the place it is asked for.
* **It runs as `ubsite` since 2026-11-29**, cut over that day from the login user's `~/ubsite`: block A; the tree made beside the old one by a deploy with `--no-data --no-restart`, its databases, model and offline copy hard links to the old tree's (`cp -al`, one file system, nothing sent twice); then, as root, the unit stopped, the old tree's state copied into `var/state` and given to `ubsite` (`visits.db*`, `quiz.db*`, `user.db*`, `account.toml`, `stats.passwd`, `accounts/`), block B, and the unit started, the site down for 78 seconds (16:37:13 to 16:38:31 by its journal), the time the commands took to type. The unit of before is kept at `/root/ubsite.service.before`. The login user's crontab line for the nightly copy went the same day, the timer having taken it over.
* The `/stats` password is ubsite.ddns.net's: its hash was copied, so one password opens both. Each host counts its own visitors in its own `var/state/visits.db`.

## The host of ubsite.ddns.net

van, at home, behind the router, which forwards 80 and 443 to it since 2026-11-29 (to pi5 before). nginx there serves two names on 443, told apart by name (TLS SNI):

```
ulib.ddns.net, urantia.zapto.org  ->  127.0.0.1:8000   urantia-library
ubsite.ddns.net                   ->  127.0.0.1:8130   ubsite
_  (no-sni-default)               ->  444
```

Each is one `server` block. The browser sends the hostname in the TLS ClientHello before any certificate is chosen, so nginx picks the block and presents that block's certificate. Two things that will break it silently if ignored:

* `no-sni-default` must remain the **only** `default_server` on 443.
* `ubsite.ddns.net` must not also appear in `ulib.ddns.net`'s `server_name`. Two blocks claiming one name means the first parsed wins.

Steps C and D there are the VPS's with `ubsite.ddns.net` and `deploy/ubsite.nginx`. The recordings must be at the same two paths under `/Audio/Urantia/`.

### Moving it to another machine at home

van took the names over from pi5 on 2026-11-29. Everything was made and tried on van while pi5 went on serving, and the router's two ports moved last, in one step, since it sends 443 to one machine: so the library's name moved with the site's, before the library, and answered 502 from van until the library was there, the next day (Tigran: "In the meantime the library will be inaccessible, that is fine", it being a mirror). As it was done, and as it would be again:

- **The site first**, by blocks A and B, on the machine's loopback (`UBSITE_EMBED_HOSTS=van ./deploy/deploy.sh --no-restart van` between them).
- **The certificates are copied, not issued** (step C does not apply): the names resolve to the old machine until the router changes, so the challenge certbot answers cannot reach the new one. `/etc/letsencrypt`, whole, as root from one machine to the other (`tar -C /etc -cz letsencrypt`, and `tar -C /etc -xzpf` there), brings the certificates, their keys, the account and the renewals' settings; and `python3-certbot-nginx` must be installed beside certbot, the renewals' files saying `authenticator = nginx`. A renewal can be tried there (`certbot renew --dry-run`) only once the router points at it, and the old machine's `certbot.timer` is turned off then; on van that night both names' simulated renewals succeeded, under nginx's drop-in and with the library not yet there.
- **The three sites**: `deploy/ubsite.nginx` as step D has it; the old machine's `no-sni-default` and the library's file, as they are; `sites-enabled/default`, which Ubuntu's package puts there, removed. And `server_tokens off;` in `nginx.conf`, where the package says `build`.
- **nginx's own unit**, a drop-in, since the machine is not the sites' alone:

```
install -d -m0755 /etc/systemd/system/nginx.service.d
install -m0644 -o root -g root deploy/nginx-sandbox.conf /etc/systemd/system/nginx.service.d/sandbox.conf
systemctl daemon-reload
nginx -t && systemctl restart nginx
```

  It hides every home and what such a machine keeps beside the sites (`/data`, `/Audio`, `/Books`, `/opt` and the like, by name) from nginx, which only passes requests on to loopback; `systemd-analyze security nginx` gives 5.2 with it, 9.4 without. A worker's own table of mounts shows each of them inaccessible (`/proc/<pid>/mountinfo`).
- **Each name tried against the new machine before the router knows of it**, with the real certificate, from another machine of the house: `curl --resolve ubsite.ddns.net:443:ADDRESS https://ubsite.ddns.net/healthz`, and so a page, a recording's range, a chunk of the offline copy twice (`X-Cache: MISS`, then `HIT`), port 80's redirect, and a name that is neither site, which must be dropped. The library's name answers 502 until the library is there. The site files can be tried before root installs anything, by an ordinary user on spare ports with a certificate made for the trial (trap 43).
- **At the switch**: a whole copy of the old machine's `visits.db` (SQLite's backup), its `quiz.db` where it has one (pi5 had none: nobody had joined the board there) and its `stats.passwd`; the site stopped on the new machine, the three put into its `var/state` as `ubsite`, and started; the router's 80 and 443; then, from outside the house, `/healthz` by the public name, which names the build that answers; the old machine's site, nginx and `certbot.timer` stopped and disabled; the new one named in `deploy.sh` (`HOSTS`, `EMBED_HOSTS`), and one deploy to every host.

What the unit does not do for nginx: hold its packets to public addresses, as the site's are held. A reader in the house comes from a private address; nginx's workers are kept from the house's other machines by the firewall or not at all.

---

## After that

```
./deploy/deploy.sh              # build here, ship to every host, restart each, poll /healthz
./deploy/deploy.sh sigmaai.au   # to one host
./deploy/deploy.sh --no-data    # code only; leave the database in place
```

Everything in it is unprivileged except the `sudo systemctl restart ubsite` on each host, and the commands it runs as `ubsite` to copy the board and the accounts, both of which block B's drop-in authorised.

**Before anything is copied it asks whether the host is what the two blocks make it**, without root, and stops with the block that is missing: the account, tigran in its group, `/home/ubsite/srv` tigran's to write; and, where it will restart the unit, `var/state` there and `ubsite`'s, a command runnable as `ubsite`, and the unit running as `ubsite` in the tree it deploys to. After the code is in, it stops if anything in the tree is closed to the user that must read it.

On each host the code goes first to `app.next`, beside the live tree, and is copied into `app` only once the venv, the offline copy and the database are there, the moment before the restart: Jinja reads a changed template at once, so until 2026-11-09, when the code went straight into the live tree, the old process drew the new templates over the minutes the rest took, and went on doing so where a later step failed. `app.next` stays between deploys, so each sends only what changed.

`/healthz` reports `{"ok":true,"paragraphs":14586}`. It queries the database rather than merely returning 200, so a deploy that ships a missing or truncated `ub.db` fails at the push instead of at a reader. The script polls it for a minute and prints the unit's status if it never comes up, and then stops, before the next host.

The database is shipped to `var/ub.db.new` and then `mv`d, so a half-transferred file is never the one being served.

**What `systemctl status ubsite` says**, to any user: the processes, memory now and at its peak against the unit's `MemoryMax`, CPU time, tasks, and since 2026-11-29 the bytes read and written and the bytes in and out over the network (`IOAccounting`, `IPAccounting`). `ps -u ubsite` is the service and nothing else, and `find /home/ubsite -user ubsite` everything it has ever written.

---

## Backups

`var/ub.db` is **derived** and must never be backed up: it rebuilds in a minute from the source repositories, and a restored stale copy is worse than none. What a host holds that no build makes again is `var/state/`, all of it `ubsite`'s.

**`var/state/visits.db`** is the visit counter's record (README, "Visits"). Losing it loses the history of who came, and nothing else; the site does not read it except on `/stats`. It holds no IP addresses. To keep a copy, made by SQLite's own backup as the user that owns it, and brought here:

```
ssh sigmaai.au 'cd /home/ubsite/srv/app && sudo -u ubsite .venv/bin/python -c "import os, sqlite3; os.umask(0o027); sqlite3.connect(\"var/state/visits.db\").backup(sqlite3.connect(\"var/state/visits-backup.db\"))"'
rsync -a sigmaai.au:/home/ubsite/srv/app/var/state/visits-backup.db var/visits-sigmaai.au-$(date +%F).db
ssh sigmaai.au 'sudo -u ubsite rm /home/ubsite/srv/app/var/state/visits-backup.db'
```

Each host's record is its own, and each is worth keeping.

`var/state/stats.passwd` is the scrypt hash of the `/stats` password, and is remade, not restored (`sudo -u ubsite .venv/bin/python -m ubsite.stats passwd`, from the tree). The DB-IP database in `var/geoip/` is shipped by `deploy.sh`.

**The quiz's board** (`ubsite/board.py`) is kept with the accounts since 2026-12-02, in `user.db`, a line an account's, and is in every copy of them, below. `var/state/quiz.db`, where each host kept a board of its own until then, is read by nothing; the copies of it that `deploy.sh` brought to `var/board/` here before each deploy are of that board, and are made no more. Removing the file from a host, and those copies, is Tigran's word.

**`var/state/user.db`** is the accounts (`ubsite/account.py`), on a host that has them: who has signed in, by Google's id, with an address, a name and a picture, and what each keeps, their settings, place and bookmarks. No build makes it again, and its readers would miss it.

**The host backs it up itself, every night**, since the hosts are the machines that are always on, and the workstation the site is built on runs only while it is worked at (Tigran, 2026-11-19; a nightly pull from the workstation, written first, could never have run). The command is the site's own, `python -m ubsite.account backup`: a copy beside the accounts, `var/state/accounts/user-<date>.db`, mode 0600, made by SQLite's own backup, so that it is whole whatever the site is writing meanwhile; read back, since an untested backup is a rumour; and every copy there that is 29 days old deleted, because Privacy says that copies made for safekeeping are deleted within 30 days. One line each night, in the journal.

It is run by a timer of the system's, `deploy/ubsite-backup.timer`, at 03:17 by the host's clock, which starts `deploy/ubsite-backup.service`: the same user as the site, `ubsite`, and the same sandbox, line for line (`tests/test_deploy.py`). Both are installed with the unit, in block B. Until 2026-11-29 it was a line in the crontab of the user the site ran as, which needed no root; `ubsite` has no crontab and no login, and a unit beside the service's is the same root step as the service's own. `Persistent=true`: a host that was off at that hour makes its copy as it comes up.

```
systemctl list-timers ubsite-backup.timer      # when it last ran, and when it runs next
journalctl -u ubsite-backup -n 5 --no-pager    # what it said
```

`var/` is left alone by every deploy, so the copies stay. On the VPS since 2026-11-19; a host with no accounts says "no accounts: nothing to back up" each night.

**And a deploy takes one copy off the host**, before it ships anything: `deploy.sh` has the host make one, by SQLite's backup again and whatever build the host is running, brings it to `var/accounts/user-<host>-<date>.db` here, mode 0600, reads it back, and keeps that one alone, the copy of the deploy before going as it comes; it goes itself at 29 days, at the next deploy or as the dev server is next started (`make accounts-prune`). So between deploys the copies off the host are as old as the last deploy, and the nightly ones, which are on the host's own disk, cover a mistake or a damaged file and not the loss of the host. The deploy also says which nightly copy the host made last, and warns where there is none from the last two days, nobody watching a timer. A copy is that host's accounts and is never put on the other.

**To put one back**: stop the unit on its host (`sudo systemctl stop ubsite`), put the copy at `var/state/user.db` as `ubsite`, mode 0640, remove any `user.db-wal` and `user.db-shm` beside it, start the unit. Who was signed in when the copy was made still is. An account keeps what it kept then; a browser that has exchanged with the account since finds the server's number behind its own, begins again by itself and brings what it has, so that what a reader did after the copy comes back from their own devices: no bookmark is lost, one removed since may return, and the settings are the copy's. Tried in `tests/test_account.py` (`test_a_backup_put_back_loses_no_one_and_the_browser_starts_over`), on a copy the same command made.

**And where the two hosts exchange their accounts** (One account at both addresses), say so on the host the copy was put back on, once the unit is up, as `ubsite`: `sudo -u ubsite .venv/bin/python -m ubsite.peer restored`. It gives the database a new id, so that every browser of that host's starts over as above, which the number alone no longer guarantees once the other host's news has raised it; and it drops the cursors, so that the next exchange tells everything, both ways. What the other host has from after the copy then comes back from it, an account deleted since is deleted again, and where the two differ the later stands. The exchange finds a database put back by itself too, by cursors it never answered with; the command is for not leaving that to be found.

---

## Accounts

Signing in with Google (`ubsite/account.py`), and what follows the account, a reader's settings, place and bookmarks (2026-11-19). On the VPS, ubsite.sigmaai.au, since 2026-11-19, and on ubsite.ddns.net since 2026-11-30, by a project of its own in Google's console, since Google asks one home page of a project. Each host has its own `var/state/user.db`, and the two keep them in step by themselves (One account at both addresses, below). A host is switched on by the three things below, together.

A host has accounts when it has `var/state/account.toml`, which holds the site's own origin and Google's client id and secret, and which no deploy touches. On the host, as the user the service runs as, no root:

```
cd /home/ubsite/srv/app && sudo -u ubsite .venv/bin/python -m ubsite.account setup
```

It asks for the origin (`https://ubsite.sigmaai.au`; on van `https://ubsite.ddns.net`, whose client is of another project in Google's console), the client id, and the secret, which it does not show, and writes the file with mode 0600. The client's redirect address in Google's console must be exactly the origin with `/account/callback`. The service need not be restarted: the file is read again when it changes. `python -m ubsite.account list` then names the origin and the callback, and lists the accounts; `grant ADDRESS FEATURE`, `revoke ADDRESS FEATURE` and `remove ADDRESS` are its other words.

And the host's name goes into `settings.py ACCOUNT_HOSTS`, in the repository, which is what shows the account's menu at the header's corner, and the offer to sign in at Settings' foot, on that host.

**Google's proof of the address.** For its app's name and logo to show on Google's own sign-in screen, Google wants the home page's address proved the owner's in Search Console. The main site is proved by a DNS record. For ubsite.ddns.net no record can be set (the name is No-IP's), so its proof is a URL-prefix property's: a file Google names, served at the site's root with the one line Google reads. `settings.py SITE_VERIFICATION` names it by host and `app.py site_verification` answers it on that host alone; Google asks for it again from time to time, so it stays. Signing in works without any of this.

**And nginx needs its location for the exchange**, `location = /account/sync`, with its zone, `ubsite_sync`, in both files since 2026-11-19; installed on the VPS that day by Tigran (the installed file is the repository's, and through nginx an exchange of 3 KB reached the app where 3 KB to `/account/logout` was nginx's 413), and on van with its site's file on 2026-11-29 (tried 2026-11-30: 3 KB reached the app). The site's limit for a body is 1 KB, which the account's other POSTs fit; the exchange carries the bookmarks, 500 to a request, so its location allows 1 MB (`app.py SYNC_BODY`), 30 a minute from one address. Without it nginx answers an exchange of more than 1 KB with 413, and a reader's bookmarks never reach the account. To install it, as root, which is Tigran's to run (CLAUDE.md, Privilege): the two commands for each host under The quiz's board, below. Until a host has its `var/account.toml` the location answers the app's 404, so it may be installed first.

**Tried here first** (2026-11-19), since no test of the app sees nginx (trap 19): nginx 1.28.3, the VPS's version, built in a scratch directory and run as an ordinary user in front of the dev server with the VPS's file, only the ports, the certificate and the paths changed. An exchange of 3 KB and one of 1 MB reached the app, which answered for itself (401, no one being signed in); one of 1.2 MB was nginx's 413; 3 KB to `/account/logout`, and to `/account/sync/` with a slash, were nginx's 413 as before, the site's 1 KB; a GET of `/account/sync` was the app's 405 and `/account` the page, with no redirect; of eighteen exchanges at once the twelfth and after were 429, and a page asked meanwhile was sent.

The accounts are `var/state/user.db`, made by the first sign-in, and what each keeps. It is the first thing on a host that cannot be made again: Backups, above, says how it is kept and put back.

## One account at both addresses

An account is the same at ubsite.sigmaai.au and ubsite.ddns.net (Tigran, 2026-11-30 and 2026-12-01; `ubsite/peer.py`; `DECISIONS.md` and `ARCHITECTURE.md`, Accounts), since 2026-12-02. Each host keeps its own `var/state/user.db`, and a browser exchanges with the host it is read at and no other; the two servers keep the files in step, **the host of ubsite.ddns.net asking the VPS every five minutes**, over HTTPS, with a secret that is the two hosts' own. One small request where nothing has changed. No login, key or shell between the hosts, and the VPS holds nothing that opens the house.

A host takes part when three things are there, and until then the code is inert: the address answers 404 and no unit runs.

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

It is a table of `account.toml`, which no deploy touches and which stays the service's user's alone. The app reads the file again when it changes: no restart.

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

**Then, before the timer is on, what a run would change**, on the host at home, which changes nothing on either host (its own side is done on a copy of the database, the other's asked for and not kept):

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

**What the journal says.** Nothing, where nothing changed, but systemd's own two lines to a run. `here: 2 accounts made, 39 things written; there: 1 accounts met, 1 things written; in 1 page` where something did, by what each host took. `not this time: https://ubsite.sigmaai.au not reached: ...; the last good exchange 6 min ago` while the other host cannot be reached, which is no failure: the next run begins where that one did. `FAILED` and a failed unit once that has lasted an hour, or at once where the other host sent what no host of this site's sends, or refuses what this one sent: nothing was taken from such a page and no cursor moved. `AMISS` where a host was told of an account as one it has, and had not: everything is told again in the same run, and it is to be looked into, since no rule should ever cause it. `python -m ubsite.peer state`, as `ubsite`, on either host: whether it asks or answers, when the two last exchanged, what waits to be told. A deploy asks it of both and warns where the host that asks is an hour behind.

**Between the timer's turns** the site on the host at home asks the VPS by itself (Tigran, 2026-12-02): before it answers a browser that asks what is new, the account's menu opened above all, and before a sign-in; and after anything a reader wrote there. So a change made at ubsite.ddns.net is at the VPS within a second or two, and one made at ubsite.sigmaai.au is at the home host the moment a reader asks there, or at the timer's next turn. These are the site's own process, under `ubsite.service`, with the same secret and the same line out; they say nothing where they succeed, and where the VPS is not reached one warning goes to the site's journal (`journalctl -u ubsite`), the VPS is left alone for a minute, and the reader is answered all the same. Stopping the timer does not stop them: to stop the exchange altogether, take `ask` out of that host's `[peer]`.

**A deploy** needs nothing more: both hosts get one build, and for the minutes between the two a host that speaks another version of the exchange is refused and the run waits. `sudo systemctl start ubsite-peer` (`ubsite.sudoers`) runs one now. **To stop the exchange**: `sudo systemctl disable --now ubsite-peer.timer` on the host at home, and `ask` taken out of its `account.toml` `[peer]`, which the site reads again by itself; each site goes on alone with the accounts it has, and takes up again, telling what changed, when both are back.

**Safeguards a keeper should know.** No more than 20 accounts are deleted on a host at the other's word in a day; a run that would is refused whole and says `deletions`, and `gone_day = N` in that host's `[peer]` lets a larger number through where it is meant. Everything is told again once a week by itself, and `sudo -u ubsite .venv/bin/python -m ubsite.peer full` does so now. After a copy of the accounts is put back: Backups, above.

**Tried here first** (2026-12-01), since no test of the app sees nginx (trap 19) and each root step is a turn of Tigran's. The exchange on copies of the two hosts' real databases, the VPS's three accounts and the home host's one, the dev server answering on a spare port: `plan` said what would change and changed nothing; a run made two accounts on the home host's copy and settled the one both had, and the two files were then equal, thing for thing; a second run said nothing. The same through nginx 1.28.3, both hosts' version, built in a scratch directory and run as an ordinary user with `deploy/ubsite-sigmaai.nginx`, only the port, the certificate and the paths changed: 404 without the secret, with another, and to a GET 405; with it, 2 MB reached the app and 9 MB was nginx's 413, while `/account/sync` kept its own 1 MB; of a hundred requests at once 76 were refused, 429; and the access log holds no secret, which is a header. In Chrome, `tools/peer_e2e.py`: the site twice, a reader signing in at the second address and then at the first with no terms to tick, her bookmark and theme there; a change and a removal crossing; the later of two changes standing; no request from either site's pages to the other; and the account deleted at one, gone from the other with its bytes and its browser there signed out.

---

## The quiz's board

**One board at both addresses**, a line the account's, since 2026-12-02 (Tigran; `DECISIONS.md`, The quiz): kept with the accounts in `var/state/user.db`, and passed between the two hosts with them, by the exchange above, whose version is 2 with it. It needs nothing installed: no unit, no secret and no nginx change of its own. The host at home tells the main site of a line put on or taken off there as the answer goes, and hears of one at the main site at its next asking, every five minutes or when a reader there looks at their own line. Until that day each site kept its own, in `var/state/quiz.db`, a line a browser's (from 2026-11-18; one on the main site for both before).

Its writes, `/quiz/board/join` and `/quiz/board/answers`, have nginx locations of their own, exact matches (trap 19), with a body of up to 16 KB and 10 a minute from one address, installed on both hosts since 2026-10-28; `/quiz/board/leave` and everything else keep the 1 KB limit. Should a host's file ever differ from the repository's, as root, which is Tigran's to run (CLAUDE.md, Privilege):

```
# the VPS, from /home/ubsite/srv/app
install -m0644 -o root -g root deploy/ubsite-sigmaai.nginx /etc/nginx/sites-available/ubsite.sigmaai.au
nginx -t && systemctl reload nginx
# ubsite.ddns.net's host
install -m0644 -o root -g root deploy/ubsite.nginx /etc/nginx/sites-available/ubsite.ddns.net
nginx -t && systemctl reload nginx
```

Through nginx itself (trap 19), on each site: `curl -sI https://ubsite.sigmaai.au/quiz/board` is a 200, not a 301; `/quiz/board/lines` is the board, `{"lines": []}` where nobody is on it, the same at both addresses once the hosts have exchanged; `/quiz/board/me` with no cookie is a 401, `{"error": "signed out"}`, and so is a POST to `/quiz/board/join` with no cookie; one of 40 KB is nginx's 413; and an `OPTIONS` to `/quiz/board/join` with the other site's `Origin` is a 405 with no `Access-Control-Allow-Origin`.

A line that should not be there is hidden on either host, and is then hidden at both addresses once they have exchanged; the line and its answers are kept, and its reader is not told. By the account's number on that host, which `list` gives, with the name and the address:

```
cd /home/ubsite/srv/app
sudo -u ubsite .venv/bin/python -m ubsite.board list
sudo -u ubsite .venv/bin/python -m ubsite.board hide ID       # and `show ID` to put it back
```

The name and the picture are Google's, so there is nothing to rename: a reader changes them in their Google account, and the board has them from the next time they sign in.

---

## Search by meaning

A host answers Search by meaning (`ubsite/meaning.py`; `ARCHITECTURE.md`, Search by meaning) where it has the model, `var/embed/bge-m3/`, and the vectors, `var/embed.db`. `deploy.sh` ships both to the hosts its `EMBED_HOSTS` names, both since 2026-11-29, when van took ubsite.ddns.net over (`sigmaai.au` alone before: pi5's power did not carry four cores at full load). On a host without them `/healthz` says `"meaning": null` and the page says Search by meaning is not available on this site.

Two steps need root on such a host, once, and neither is run by `deploy.sh`.

**1. The unit's memory, before the first deploy that carries the model.** Each of the two workers holds the model, 1.5 GB, and the vectors, 0.25 GB, private to it, so `deploy/ubsite.service` says `MemoryMax=6G` where it said 2G until 2026-11-24. `deploy.sh` reads the limit on the host (`systemctl show ubsite -p MemoryMax`, no root) and stops, naming this step, where it is under 6G. The unit is installed by block B's second line, above, with `systemctl daemon-reload` and `systemctl restart ubsite`; `systemctl show ubsite -p MemoryMax` then says `MemoryMax=6442450944`.

**2. nginx's limit, after the deploy.** The search works without it, behind the app's own cap (one embedding at a time in a worker, four waiting); this adds twenty questions a minute from one address, in a zone of its own, on `location = /meaning/find`. From `/home/ubsite/srv/app` on the host, as root:

```
install -m0644 -o root -g root deploy/ubsite-sigmaai.nginx /etc/nginx/sites-available/ubsite.sigmaai.au
nginx -t && systemctl reload nginx
```

Then, from anywhere: twelve questions one after another, of which the twelfth is answered 429, eleven being the burst and the one that is due (after that one more every three seconds), and the page says "That was many questions in a short time."

On the VPS since 2026-11-29 (Tigran; of sixteen questions sent at once after it, nine were answered, six refused by nginx and one by the app's own cap, a 503); on van from its first install, its file being the repository's.

**Tried here first** (2026-11-24, trap 43): nginx 1.28.3, the VPS's version, built in a scratch directory and run as an ordinary user in front of the dev server with `deploy/ubsite-sigmaai.nginx`, only the ports, the certificate and the paths changed. The file parses; `/meaning` is the page; a question is answered through it with its twenty passages in 0.15 s, in Russian too; one of 300 Cyrillic letters, the longest the page sends, is a body of 609 bytes and goes through the site's 1 KB; a body of 1.1 KB is nginx's 413, which the page words as a question too long; a GET of `/meaning/find` is the app's 405; and of a run of questions the twelfth and every one after it was a 429.

**The runtime's telemetry, off.** onnxruntime, which runs the model, reports to Microsoft unless `ORT_DISABLE_TELEMETRY=1` is in the environment as it loads (CLAUDE.md trap 79). `ubsite/meaning.py` sets it itself before its one import, so a host needs no step for it; `deploy/ubsite.service` says it too since 2026-11-24, and has on every host since the unit of 2026-11-29 was installed there. With it on, a worker's start writes "Failed to persist telemetry device ID" in the journal, the unit having no home to write in: `journalctl -u ubsite | grep -i telemetry` must be empty after a restart.

After a deploy: `curl -s https://ubsite.sigmaai.au/healthz` says `"meaning":true`; `systemctl show ubsite -p MemoryCurrent` on the host is about 4 GB once both workers have answered; and `journalctl -u ubsite | grep "Search by meaning"` is empty, a line there being the model that failed to load, with why.

## The offline copy's chunks, kept by nginx

Every browser fetches the offline copy since 2026-11-10, about 48 MB in some 420 chunks on a first visit, and until then each chunk was read and sent by the app, two workers, for every browser. nginx now keeps each chunk the app has sent once (`proxy_cache`, in the location `~ "^/offline/c/[0-9a-f]{16}\.gz$"` of both server blocks) and answers the next browser from its own file, without asking the app. A chunk is named by the hash of what it holds, so a kept one is never out of date; what a deploy changes has a new name, and the app sends that once more. `deploy.sh` is unchanged, and nothing of the tree is opened to nginx.

**A cache, not the files themselves.** nginx runs as `www-data`, and the tree is closed to it: `/home/ubsite` and `/home/ubsite/srv` are 0750, for root, tigran and the group `ubsite` (and while the tree was in tigran's home, until 2026-11-29, that home was closed to it, `drwx------` on pi5 and `drwxr-x---` on the VPS). So a `location` with an `alias` to `var/offline/c/` would answer 403. The cache needs nothing opened.

**Where it is, and what keeps it from growing.** `/var/cache/ubsite-nginx`, which nginx makes for itself, owned by `www-data`, when it reads the file (`nginx -t` makes it too). It makes the last level of the path only, so this is one level under `/var/cache`, which both hosts have; `/var/cache/nginx` is on neither. nginx's cache manager deletes a chunk nobody has asked for in 60 days (`inactive=60d`) and, past 600 MB, those asked for longest ago first (`max_size=600m`); a build is 74 MB with the three translations. The tree's own `var/offline/c` is pruned by `deploy.sh`, as before, of what neither the new manifest nor the one before names. Everything under `/var/cache/ubsite-nginx` may be deleted at any time: nginx fills it again from the app.

**To install it**, as root, which is Tigran's to run (CLAUDE.md, Privilege). The installed files were the repository's on 2026-11-10 (the `diff` of step D above), so this brings the cache and nothing else:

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

Before the install the same `curl -sI` shows nothing: the app answers a HEAD with 405, and it is nginx's cache that turns one into a GET. As root, `du -sh /var/cache/ubsite-nginx` says how much it holds.

**Tried here first** (2026-11-10), since no test of the app sees nginx (trap 19): nginx 1.28.3, the VPS's version (pi5 has 1.26.3), built in a scratch directory and run as an ordinary user in front of the dev server with these two files, only the ports, the certificate and the paths changed. A chunk was a MISS and then a HIT, byte for byte the file, by GET, HEAD, a range and with a query added, the app asked once; a name that is no chunk was the app's 404 each time and was not kept; `/offline/c` stayed the app's 404, with no redirect; the manifest, a page, `/api` and the stylesheet went as before; and with `max_size=5m` the 48 MB of a whole copy was cut to 3.3 MB within seconds. `tests/test_nginx.py` holds the pattern to the app's `RE_CHUNK`, the key to the path alone, the directory to one level under `/var/cache`, and both limits in place.

## How the hosts came to stand

Moved here from `CLAUDE.md` §11 on 2026-12-03, as it was written there, when that file had passed 150,000 characters: its § references are `CLAUDE.md`'s, and its trap numbers `TRAPS.md`'s. What is still open stands in `CLAUDE.md` §11.

One account at both addresses (§3, Accounts; `DECISIONS.md`, Accounts) is live since 2026-12-02, 00:06: the two hosts' secret on both, nginx's location on both, the unit and its timer on van, the root steps Tigran's, after a `plan` read to him. The first turn made the VPS's two other accounts van's and settled the one both had, his own; the timer's next turn carried two more things; and a plan then found nothing to tell either way. Before that it was rehearsed here on copies of both hosts' real databases, through nginx itself, and in Chrome, and tried by him by hand on the site run twice on this machine. The quiz's board followed over the same exchange on 2026-12-02 (below). (`deploy.sh` waits three minutes for Search by meaning's model since 2026-12-02, a minute before: the VPS outlasted that on 2026-12-01 after a large copy, the deploy stopped before van, and van was deployed to by itself.)

The quiz's board is one at both addresses, a line the account's, under the name and the picture Google gives it (§3, The quiz; `DECISIONS.md`, The quiz and Accounts): built on 2026-12-02 from `.claude/plans/proceed-with-planning-the-whimsical-bonbon.md`, with two faults of the exchange as it had gone live found by its reviews and mended with it (traps 92 and 97), its buttons made Tigran's way at his look (Put me on the board and Reset my results in the offer, Take me off the board and Reset my results under the board). **Live since 2026-12-02**, 17:09 on the main site and 17:10 at home, deployed at his word with Search by meaning's page without its own box (0f38ade, GitHub issue 2, item 7), an ordinary deploy with no root step; the terms' date and `account.TERMS` are that day; the exchange at version 2 from the timer's turn of 17:12, the first, which found nothing to tell either way. Its Russian waits for his check. `var/state/quiz.db` on the main site, and the copies of it in `var/board/` here, are read by nothing now, and removing them is his word. Open with him: whether it is right that two readers who share a browser put on the board what both answered there, the first answers being the browser's. Set aside the same day, each a GitHub issue: a standby for the host at home (4), a plan of its own; and the exchange for more than two hosts (5), not needed while there are two.

The service's own user (§3, `deploy/`; `DECISIONS.md`, The service's own user): ubsite.sigmaai.au runs so since 2026-11-29, cut over that day from the login user's `~/ubsite` to `ubsite` in `/home/ubsite/srv/app`, the root steps Tigran's, after a rehearsal on the development machine, a deploy to itself. On the VPS every check of the rehearsal passed again: the unit's whole sandbox (`systemd-analyze security` 1.5, from 3.4), the accounts, the board and both secrets the same in `var/state` as in the old tree, row for row and by digest, the public site through nginx and in Chrome, sign-in sent on to Google, the timer's first copy read back whole, and a routine deploy with its copies and its restart. And **ubsite.ddns.net is van's since the same evening**, a machine at home, where pi5 served it: the site there by blocks A and B, the same checks passed, Search by meaning answering on its processor (a question embedded in 74 ms), nginx with the certificates brought from pi5 and a drop-in of its own, each name tried against van before the router knew of it, pi5's record of visits carried over, and then the router's two ports; from outside the house `/healthz` named van's build within the minute (`deploy/README.md`, Moving it to another machine at home). With it the unit was made stricter, since that machine is not the site's alone: a root of its own for the service and no way into a private network (`deploy/README.md`, What the service sees), each form installed by Tigran and read from inside. The VPS has the same unit since that night, its root step done and a sign-in tried under it. Both hosts hold one build since 2026-11-30, a deploy to both that night, and the library followed to van that day, as a user of its own, `ulib`, its name having answered 502 in between; since that evening the mirror refreshes itself from the main library, every 20 minutes over HTTPS (the library's own repository, `webapp/backend/replica.py`). What is left: a firewall rule on van to keep nginx's workers from the house's other machines (the certificates' renewal was tried there that night, both names' simulated renewals succeeding); and, noted for Tigran and not part of this, the VPS's other services, which still run as the login user (`DECISIONS.md`).

Search by meaning is live on ubsite.sigmaai.au (2026-11-24), and one thing of it is open: Tigran's check of the Russian test questions (`tests/fixtures/meaning-ru.tsv`) and of the page's Russian. nginx's `location = /meaning/find` with its limit, and the unit's `ORT_DISABLE_TELEMETRY` line, are installed on the VPS since 2026-11-29 (`deploy/README.md`, Search by meaning), and ubsite.ddns.net has the search since that day, van answering there. The other three kinds of AI, which need a language model, wait for a plan of their own, a bench of models first.
