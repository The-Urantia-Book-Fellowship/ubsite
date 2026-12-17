<p align="center"><img src="ubsite/static/icon-192.png" width="96" alt=""></p>

# The Urantia Book, read with its index

*The Urantia Book* in the Uversa Press edition, read together with its index, so that the index works in both directions: from a concept into the text, and from any paragraph back to everything the index says about it.

**Read it at [ubsite.sigmaai.au](https://ubsite.sigmaai.au)**, or at [ubsite.ddns.net](https://ubsite.ddns.net). It is free, it asks for no account, and it goes on working with no connection once your browser has kept its copy.

![A section of Paper 140 being read aloud: the words of Jesus in red, the index's entries beside the paragraph, and the player at the foot of the window](docs/img/reader.webp)

## What it does

The site's own [Help](https://ubsite.sigmaai.au/help) shows all of this at work, with examples.

### Read

- **The index beside the text.** Every paragraph shows the entries of the index that cite it, and every entry opens the paragraphs it cites: some 34,800 entries under some 4,700 headwords.
- **Reading paths.** What the index gathers under a headword can be read straight through, its paragraphs brought together from across the book, in the book's order or by theme.
- **The page as the book sets it**: justified and hyphenated where the printed book hyphenates, the words of Jesus in red.
- **Study notes and human sources**, a reviewed paper at a time, every Bible reference in them a link.
- **The 1955 readings.** Where the text differs from the first printing, a ring marks the place, and a card gives what 1955 printed and the reason for the change.
- **The Bible beside it**: the King James Version with its translators' notes, and the Russian Synodal translation, a chapter to a page.

![A study note open under its paragraph, with its figure: the path of the seven superuniverses about Paradise](docs/img/note.webp)

### Find

- **Search** by a word, by a reference such as `101:4.2`, or by a headword of the index.
- **Search by meaning.** Ask a question in your own words and be answered with passages of the book. Nothing in the answer is written by a machine: every line is the book's or the index's.

![A question asked by meaning, answered from the index and the text](docs/img/meaning.webp)

### Listen

- **Two recorded readings**, Merritt Horn's in English and Григорий Войнер's in Russian, each cut at the paragraph: the page follows the voice, and any paragraph plays from its own start.
- **Your browser's own voice**, for the English text and for the translations.

### In other languages

- **Three Russian translations** beside the English: in parallel columns where the window has room, and in a fold under each paragraph where it has not.
- **The interface in English and in Russian.**

![The beginning of Paper 1, in English and in Russian side by side](docs/img/columns.webp)

### Anywhere

- **Work offline.** The browser keeps the whole site and reads from its copy first; the translations and the recordings are downloads of their own.
- **An app** on a phone or a computer, installed from the browser.
- **An e-ink screen**: black on white, nothing that moves by itself, and a stroke of the finger that turns one screen.
- **Your place, your bookmarks and your settings follow you** from one device to the next if you sign in with Google. Nothing needs it.

<p align="center"><img src="docs/img/home.webp" width="300" alt="The home page on a phone"></p>

### And more

- **A quiz** of some 800 questions on 125 of the papers, with a board for readers who choose to show their results.
- **The chart of the personalities**: 120 orders of beings in the units of the universe they belong to (data source by Alexander Alyuev).
- **Unit conversions** between the book's measures and ours.
- **A text API**, at `/api`, by which another site keeps its copy of the English text in step with this one.

![The chart of the personalities](docs/img/chart.webp)

## How it is made

The product is a database. The LaTeX of the text and of its index is read, verified against independent evidence, and loaded into one SQLite file; the website, the offline copy and the API are views over it. The pages are drawn by the server, FastAPI and Jinja2, with no build step for what the browser runs, and every setting is applied in the browser, so every reader is sent the same page.

- [`ARCHITECTURE.md`](ARCHITECTURE.md): how each feature is built
- [`DECISIONS.md`](DECISIONS.md): what was chosen, by whom, and why
- [`TRAPS.md`](TRAPS.md): what has already gone wrong
- [`OPERATIONS.md`](OPERATIONS.md): setting it up, bringing it up to date, deploying it
- [`INTEGRATION.md`](INTEGRATION.md): the reader and urantiabook.org
- [`ChangeLog.md`](ChangeLog.md): what has changed

## Building it yourself

All of the site's code is here. A build also reads the repositories of the text and of the index, and `ubsite-data`, which holds what a public repository cannot, all three private to The Urantia Book Fellowship, so a clone of this repository alone cannot build the site. With them beside it, [`OPERATIONS.md`](OPERATIONS.md) has every step, from `make venv` to a deploy.

## Credits and licences

- The text of *The Urantia Book* is in the public domain. The Uversa Press edition as a whole, with the Index and Appendices as revised for the third edition, is licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
- The site's code is under the GNU Affero General Public License, version 3: [`LICENSE`](LICENSE).
- The translations, the recordings and the chart of the personalities belong to those credited for them where the site offers them, and are there by their permission or under their own licences. The site is not affiliated with Urantia Foundation, whose translations are its copyright and used by permission.

## The app on a device whose browser will not install it

Chrome on Android offers to install the site only where the device's home screen, its launcher, takes pinned shortcuts. The launchers of some e-ink tablets do not (a Viwoods AiPaper's, for one): there Chrome shows no Install at all, Settings' Offline tab has no button, and nothing says why. The site is not at fault, and no page can change it (`TRAPS.md`, trap 103). The app itself runs on such a tablet once it is there, so the one Chrome has installed on another Android device, a phone, can be copied across with `adb`, from a computer. Both devices need USB debugging turned on, in Android's Developer options, and the tablet needs Chrome, in which the app runs.

With the phone connected, list the web apps Chrome has installed on it:

```
adb shell pm list packages | grep webapk
```

Each is a line like `package:org.chromium.webapk.addb92cbd0ca16a33_v2`. The site's two addresses are two apps, and the name does not say which is which; ask Android what address each answers for:

```
adb shell dumpsys package org.chromium.webapk.addb92cbd0ca16a33_v2 | grep Authority
```

which prints `Authority: "ubsite.sigmaai.au"`, or `"ubsite.ddns.net"`. Then ask where the app's file is, and fetch it:

```
adb shell pm path org.chromium.webapk.addb92cbd0ca16a33_v2
adb pull /data/app/~~kN…==/org.chromium.webapk.addb92cbd0ca16a33_v2-l3…==/base.apk ubsite.apk
```

The path to pull is the one `pm path` printed, after its `package:`. Now connect the tablet in the phone's place and install the file:

```
adb install ubsite.apk
```

The app is then among the tablet's apps and opens as it does on the phone, signing in with Google too. `adb uninstall` with the package's name takes it off again. With both devices connected at once, name the one meant in each command, `adb -s <serial>`, the serials being what `adb devices` lists.

The names above are those on one phone; Google's server makes the app for each device that asks, and another phone's will differ.
