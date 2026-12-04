// The offline copy's own code: what static/sw.js answers an address with,
// from the copy that offline/ built.  No DOM and no fetch, only strings and
// SQLite, so that `python -m offline check` can run this same file in Node and
// hold every page it makes to the page the server sends, byte for byte.
//
// A page is the build's shell around the page's own pieces (offline/pages.py):
// this joins them, puts a section's rail back with its section marked, and
// marks a range of paragraphs as the server does for /101:4.2-3.  Every route
// of app.py is here, with its not-found messages and its redirects.  Search
// is app.py search() again, on SQLite's WebAssembly build, with the queries
// as they stand there, and search.html drawn as Jinja draws it.
(function (root) {
  'use strict';

  var HTML = 'text/html; charset=utf-8', TEXT = 'text/plain; charset=utf-8';
  // The interface's words (ubsite/l10n.js), which the worker and the check
  // load first: the same words, drawn the same way, as the templates'.
  var T = root.ubT;
  // What the server answers by the host it is asked at (app.py SITES): the
  // app's manifest, which names the site, and the touch icon.  The copy is made
  // once for every host, so it never answers these: from it, one site's
  // installed app could be told that it was the other's.
  var HOSTED = ['/manifest.webmanifest', '/apple-touch-icon.png'];
  // The page about the text API names the address it is read at (app.py
  // api_docs), and the copy is one for every host: it is kept with API_BASE
  // there (offline/pages.py API_HOST), and given the copy's own address.
  var API_BASE = 'https://ubsite.offline.invalid/';

  // markupsafe's escape, Jinja's autoescape.
  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
                    .replace(/"/g, '&#34;').replace(/'/g, '&#39;');
  }
  // Jinja's urlencode for a string: urllib's quote, with "/" safe.
  function quote(s) {
    var b = new TextEncoder().encode(String(s)), out = '';
    for (var i = 0; i < b.length; i++) {
      var c = String.fromCharCode(b[i]);
      out += /[A-Za-z0-9_.\-~\/]/.test(c) ? c : '%' + (b[i] < 16 ? '0' : '') + b[i].toString(16).toUpperCase();
    }
    return out;
  }
  // The first `at` in `s` replaced by `what`, taken as it is: String.replace
  // would read a $ in it.
  function put(s, at, what) {
    var i = s.indexOf(at);
    return i < 0 ? s : s.slice(0, i) + what + s.slice(i + at.length);
  }

  function compose(sh, t, h, q, b, s) {
    var p = sh.shell;
    return p[0] + t + p[1] + h + p[2] + q + p[3] + b + p[4] + s + p[5];
  }
  function stored(sh, rec, body) {
    return compose(sh, rec.t, rec.h, '', body === undefined ? rec.b : body, rec.s);
  }
  function html(status, body) { return { status: status, type: HTML, body: body }; }
  function text(status, body) { return { status: status, type: TEXT, body: body }; }
  function redirect(to, status) { return { status: status, location: to }; }

  // templates/notfound.html, around its message and the path it names.
  function missing(sh, msg, path) {
    var m = sh.missing;
    return html(404, compose(sh, m.t, m.h, '', m.b[0] + msg + m.b[1] + esc(path) + m.b[2], m.s));
  }
  var NOPAGE = T.k('There is no page at this address.');
  // templates/offline.html: an address the copy does not hold, read online.
  // Marked `away`, as a 404 is by its status: no answer of the copy's own,
  // which the worker gives only where the network has failed (sw.js).
  function away(sh, msg) {
    var a = sh.away, r = html(200, compose(sh, a.t, a.h, '', a.b[0] + msg + a.b[1], a.s));
    r.away = true;
    return r;
  }

  // A section's page from its paper's chunk: its rail put back, its section
  // marked there, and the paragraphs focus..last marked as the server marks
  // them (templates/_para.html: " hit" ends the class, and the id follows).
  function section(sh, d, paper, sec, focus, last) {
    var rec = d.sections[sec], here = paper + ':' + sec;
    // Wherever the rail has it: the Foreword's sections stand twice, under its
    // row on its own and under its row in Part I (templates/_rail.html).
    var rail = d.rail.split('<li><a href="/' + here + '">').join('<li class="here"><a href="/' + here + '">');
    var b = put(rec.b, '\u0000', rail);
    if (focus !== null)
      for (var k = focus; k <= last; k++) {
        var at = '"\n         id="' + here + '.' + k + '">';
        b = put(b, at, ' hit' + at);
      }
    return html(200, stored(sh, rec, b));
  }
  // The whole paper's page (templates/paper.html) from its paper's chunk: its
  // own text, with each section's, which the section's own page holds, put
  // in its hole (offline/pages.py holes), and the rail, which marks no
  // section.
  function whole(sh, d, paper) {
    var w = d.whole, b = w.b.map(function (x) {
      if (typeof x === 'string') return x;
      var r = d.sections[String(x[0])];
      return r.b.slice(r.sec[0], r.sec[1]);
    }).join('');
    return html(200, compose(sh, w.t, w.h, '', put(b, '\u0000', d.rail), w.s));
  }
  function go(ref) { return '<a href="/' + esc(ref) + '">' + esc(ref) + '</a>'; }

  var RE_REF = /^(\d+):(\d+)(?:\.(\d+)(?:-(\d+))?)?$/;

  // ---- The Bible (app.py bible_*, ubsite/bible.py) -------------------------
  // The KJV's pages, which carry each row's base line, in Base, as the book's
  // English is (Tigran, 2026-11-21: "Pages in Base, like the book"); the
  // Synodal a download of its own, as a translation is: its fragments, its own
  // books' pages and what /bible/rsb/ sends a reader on to.  The shell names the books, [abbr, its English name, the
  // KJV's name, the Synodal's name and abbreviation, its group, the last verse
  // an address may name on each page, whether the KJV has it, the Synodal's
  // chapters {c: [first, last]}, the KJV's reference name], or false where the
  // build has none; a copy made before has neither, and the network's failure
  // stands.  A page not kept is said to be read online (`away`, which the
  // worker answers only where the network has failed); redirects and the words
  // of a not-found page need only the shell, as on the server.
  function bibleKey(s) { return s.replace(/[\s_.\u00a0-]+/g, '').toLowerCase().replace(/ё/g, 'е'); }
  function bibleLoose(books, name) {
    var k = bibleKey(name);
    return books.filter(function (b) {
      return [b[0], b[1], b[2], b[3], b[4], b[9]].some(function (x) { return x && bibleKey(x) === k; });
    })[0] || null;
  }
  function bibleHref(b, c, v, w) {
    return '/bible/' + b[0] + (c != null ? '/' + c : '') + (v ? ':' + v + (w && w !== v ? '-' + w : '') : '');
  }
  function bibleGo(b, c, v, label) { return '<a href="' + esc(bibleHref(b, c, v)) + '">' + label + '</a>'; }
  // A chapter's page with the verses v..w marked, as the server marks them
  // (templates/_bible.html: " hit" ends the class, and the id follows).
  function bibleMark(page, v, w) {
    for (var n = v; v && n <= w; n++)
      page = page.replace(new RegExp('(<p class="kv(?: kt)?(?: newc)?(?: pil)?(?: opening)?)(" id="v' + n + '")'), '$1 hit$2');
    return page;
  }
  // Where a book's pages are: a book the KJV has, in Base, as the book's
  // English is (offline/pack.py); one only the Synodal has, in its download.
  function bibleChunk(b, kept) {
    return b[7] ? 'bible-' + b[0] : (kept || []).indexOf('rsb') >= 0 ? 'bible-rsb-' + b[0] : null;
  }
  // /bible/rsb/<Abbr>/<c>[:<v>], the Synodal's numbers (app.py bible_synodal):
  // sent on to its row, from its download's table (ubsite/bible.py
  // synodal_table), the address its numbers make where it names none.
  function bibleSynodal(sh, path, name, at, kept) {
    var b = sh.bible.filter(function (x) { return x[0] === name; })[0],
        m = /^([0-9]{1,3})(?::([0-9]{1,3})(?:-([0-9]{1,3}))?)?$/.exec(at);
    if (!b || !m || !b[3] || m[3] !== undefined) return { res: missing(sh, T(NOPAGE), path) };
    var c = parseInt(m[1], 10), v = m[2] !== undefined ? parseInt(m[2], 10) : null, span = b[8][String(c)];
    if (!span || (v !== null && !(v >= span[0] && v <= span[1]))) return { res: missing(sh, T(NOPAGE), path) };
    if ((kept || []).indexOf('rsb') < 0) return { res: away(sh, T('bible:notkept')) };
    return { chunk: 'bible-rsb-' + b[0], make: function (d) {
      var t = d.rsb;
      if (v === null) return redirect(bibleHref(b, t.pages[String(c)] || c), 301);
      return redirect(t.moved[c + ':' + v] || (b[7] ? bibleHref(b, c, v) + '#tr-rsb' : bibleHref(b, c) + '#v' + v), 301);
    } };
  }
  function biblePage(path, sh, origin, kept) {
    var books = sh.bible, m, b;
    if (books === undefined) return null;
    if (books === false) return { res: missing(sh, T(NOPAGE), path) };
    // With a slash after it the server sends on to it, by its whole address.
    if ((m = /^(\/bible(?:\/[^\/]+){0,3})\/$/.exec(path))) return { res: redirect(origin + m[1], 307) };
    if ((m = /^\/bible\/tr\/([^\/]+)\/([^\/]+)$/.exec(path))) {
      // A chapter's Synodal lines (app.py bible_tr_of), from its download.
      b = books.filter(function (x) { return x[0] === m[1]; })[0];
      var fc = /^[0-9]+$/.test(m[2]) ? parseInt(m[2], 10) : 0, fp = '/bible/tr/' + m[1] + '/' + fc;
      var none = { res: text(404, 'No other version has this chapter.\n') };
      if (!b || !b[7] || !b[3] || !(fc >= 1 && fc <= b[6].length)) return none;
      if ((kept || []).indexOf('rsb') < 0) return { res: away(sh, T('bible:notkept')) };
      return { chunk: 'bible-rsb-' + b[0], make: function (d) {
        return d.frags && d.frags[fp] !== undefined ? html(200, d.frags[fp]) : none.res;
      } };
    }
    if ((m = /^\/bible\/rsb\/([^\/]+)\/([^\/]+)$/.exec(path))) return bibleSynodal(sh, path, m[1], m[2], kept);
    if (!(m = /^\/bible(?:\/([^\/]+)(?:\/([^\/]+))?)?$/.exec(path))) return { res: missing(sh, T(NOPAGE), path) };
    var gone = { res: away(sh, T('bible:notkept')) };
    if (m[1] === undefined) return { chunk: 'bible-toc', make: function (d) {
      return html(200, stored(sh, d.pages['/bible']));
    } };
    b = books.filter(function (x) { return x[0] === m[1]; })[0];
    if (!b) {
      b = bibleLoose(books, m[1]);
      if (b) return { res: redirect(bibleHref(b) + (m[2] !== undefined ? '/' + m[2] : ''), 301) };
      return { res: missing(sh, T('The Bible has no book {b}.', { b: m[1] }), path) };
    }
    var ch = bibleChunk(b, kept);
    if (m[2] === undefined) return ch ? { chunk: ch, make: function (d) {
      return html(200, stored(sh, d.pages['/bible/' + b[0]]));
    } } : gone;
    var a = /^([0-9]{1,3})(?::([0-9]{1,3})(?:-([0-9]{1,3}))?)?$/.exec(m[2]);
    if (!a) return { res: missing(sh, T(NOPAGE), path) };
    var c = parseInt(a[1], 10), v = a[2] ? parseInt(a[2], 10) : null, w = a[3] ? parseInt(a[3], 10) : v,
        lasts = b[6];
    if (!(c >= 1 && c <= lasts.length))
      return { res: missing(sh, T('{book} has no chapter {c}: its chapters run from {a} to {b}.', {
        book: b[1], c: c, a: T.html(bibleGo(b, 1, null, 1)), b: T.html(bibleGo(b, lasts.length, null, lasts.length)) }), path) };
    var n = lasts[c - 1];
    if (v !== null) {
      var ends = [v, w];
      for (var i = 0; i < 2; i++)
        if (!(ends[i] >= 1 && ends[i] <= n))
          return { res: missing(sh, T('{ch} has no verse {v}: its verses run from {a} to {b}.', {
            ch: b[1] + ' ' + c, v: ends[i], a: T.html(bibleGo(b, c, 1, 1)), b: T.html(bibleGo(b, c, n, n)) }), path) };
      if (w < v)
        return { res: missing(sh, T('A range runs forwards, in the order of the book: {a}, not {b}.', {
          a: T.html('<a href="' + esc(bibleHref(b, c, w, v)) + '">' + c + ':' + w + '-' + v + '</a>'),
          b: c + ':' + v + '-' + w }), path) };
    }
    if (!ch) return gone;
    return { chunk: ch, make: function (d) {
      return html(200, bibleMark(stored(sh, d.pages['/bible/' + b[0] + '/' + c]), v, w));
    } };
  }
  // A Bible address typed in the search box (ubsite/bible.py jump): the
  // verse's address, or null where the words are no such address; the
  // Synodal's names and numbers its /bible/rsb/ address.
  var RE_JUMP = /^\s*([1-4I]{0,3}[\s-]*(?:я|е)?\s*[A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё .]*?)\.?\s+([0-9]{1,3})(?::([0-9]{1,3})(?:\s*[-–]\s*([0-9]{1,3}))?)?\s*$/;
  function bibleJump(sh, q) {
    var m = sh.bible ? RE_JUMP.exec(q) : null;
    if (!m) return null;
    var name = m[1].trim(), low = name.toLowerCase(),
        b = bibleLoose(sh.bible, low === 'psalm' ? 'Psalms' : ['псалом', 'псалмы', 'псалтирь'].indexOf(low) >= 0 ? 'Пс' : name);
    if (!b) return null;
    var c = parseInt(m[2], 10), v = m[3] ? parseInt(m[3], 10) : null, w = m[4] ? parseInt(m[4], 10) : null,
        russian = /[А-Яа-яЁё]/.test(name);
    if (russian && b[3]) {
      var cs = Object.keys(b[8]).filter(function (k) { return k !== '0'; });
      if (cs.length === 1 && v === null) { v = c; c = 1; }
      var span = b[8][String(c)];
      if (!span || (v !== null && !(v >= span[0] && v <= span[1]))) return null;
      return '/bible/rsb/' + b[0] + '/' + c + (v !== null ? ':' + v : '');
    }
    if (!b[7] && !russian) {
      if (!(c >= 1 && c <= b[6].length)) return null;
      return v ? bibleHref(b, c, v, w) : bibleHref(b, c);
    }
    if (b[7] && b[6].length === 1 && v === null) { v = c; c = 1; }
    if (!(c >= 1 && c <= b[6].length)) return null;
    return v ? bibleHref(b, c, v, w) : bibleHref(b, c);
  }
  // ubsite/bible.py hits: a version's verses whose words, or whose notes, the
  // search found, from its database, attached as its key (offline/searchdb.py
  // bible_db): the KJV's the copy's own, the Synodal's with its download.
  function bibleHits(db, sh, version, fq, whole, number) {
    var S = version, vt = 'bible_' + version + '_fts', nt = 'bible_' + version + '_note_fts';
    if (version === 'rsb') fq = fold(fq);
    var hit = 'SELECT rowid AS vid FROM ' + S + '.' + vt + ' WHERE ' + vt + ' MATCH ?' +
              ' UNION SELECT n.verse_id FROM ' + S + '.' + nt + ' JOIN ' + S + '.bible_note n ON n.id = ' + nt + '.rowid' +
              ' WHERE ' + nt + ' MATCH ?';
    var n = count(db, 'SELECT COUNT(*) FROM (' + hit + ')', [fq, fq]), w = window_(whole, version, number, n);
    var rs = rows(db, 'SELECT h.vid, b.abbr, b.ref_name, v.chapter, v.verse, v.alt, v.kind, v.rc, v.full FROM (' + hit + ') h' +
                      ' JOIN ' + S + '.bible_verse v ON v.id = h.vid JOIN ' + S + '.bible_book b ON b.id = v.book' +
                      ' ORDER BY b.id, v.rc, v.rv, v.rs, v.id LIMIT ? OFFSET ?', [fq, fq, w[0], w[1]]);
    var ids = rs.map(function (r) { return r.vid; }), within = ids.map(function () { return '?'; }).join(','),
        said = {}, noted = {};
    rows(db, 'SELECT rowid AS id, snippet(' + vt + ', 0, char(2), char(3), char(4), 24) AS s FROM ' + S + '.' + vt +
             ' WHERE ' + vt + ' MATCH ? AND rowid IN (' + within + ')', [fq].concat(ids))
      .forEach(function (r) { said[r.id] = r.s; });
    rows(db, 'SELECT n.verse_id AS id, n.text, snippet(' + nt + ', 0, char(2), char(3), char(4), 24) AS s FROM ' + S + '.' + nt +
             ' JOIN ' + S + '.bible_note n ON n.id = ' + nt + '.rowid WHERE ' + nt + ' MATCH ? AND n.verse_id IN (' + within + ')' +
             ' ORDER BY n.id', [fq].concat(ids))
      .forEach(function (r) { if (noted[r.id] === undefined) noted[r.id] = version === 'rsb' ? unfold(r.s, r.text) : r.s; });
    return hits(n, w[1], rs.map(function (r) {
      var b = sh.bible.filter(function (x) { return x[0] === r.abbr; })[0], ref, href, s = said[r.vid];
      if (version === 'kjv') {
        ref = r.kind === 'verse' ? r.ref_name + ' ' + r.chapter + ':' + r.verse : r.ref_name + ' ' + r.chapter;
        href = r.kind === 'verse' ? bibleHref(b, r.chapter, r.verse) : bibleHref(b, r.chapter) + '#v0';
      } else {
        ref = r.ref_name + ' ' + r.chapter + ':' + (r.alt ? '(' + r.verse + ')' : r.verse);
        href = r.alt ? bibleHref(b, r.rc) + '#x' + r.verse : '/bible/rsb/' + r.abbr + '/' + r.chapter + ':' + r.verse;
        if (s != null) s = unfold(s, r.full);
      }
      return { ref: ref, href: href, s: s != null ? snip(s, '', '') : '',
               note: noted[r.vid] != null ? snip(noted[r.vid], '', '') : '' };
    }));
  }

  // What the copy answers for a GET of `path` (decoded, as the server routes
  // it), in app.py's order: {res} now, {chunk, make(data)} from a chunk,
  // {chunks, make(datas)} from several, {search}, or null where the copy has no
  // say (the API, the recordings, the worker's own files), so the network's
  // failure stands.  `tr` marks the two whose answer is the server's only with
  // every translation kept, a section's translations and a search: the worker
  // answers those first only where the copy keeps every translation the
  // reader shows (sw.js covered()).  `origin` is where the copy is read, as location.origin
  // gives it; `kept`, the keys of the translations the reader keeps in it.
  function resolve(path, sh, origin, kept) {
    var m, d;
    if (sh.miscset === undefined) {
      sh.miscset = {};
      sh.misc.forEach(function (p) { sh.miscset[p] = true; });
    }
    if (path === '/api' && sh.miscset[path]) return { chunk: 'misc', make: function (d) {
      return html(200, stored(sh, d.pages[path]).split(API_BASE).join(origin + '/'));
    } };
    if (sh.miscset[path]) return { chunk: 'misc', make: function (d) { return html(200, stored(sh, d.pages[path])); } };
    if (path === '/search') return { search: true, tr: true };
    if ((m = /^\/speech\/([^\/]*[^\/0-9:][^\/]*)\/(.*)$/.exec(path))) {
      // A translation's, as the browser's voice reads it (app.py speech_tr),
      // from its own download, twenty papers to a chunk, if the reader keeps
      // it; if not, the network's failure stands, as for /rail/<key>.  A copy
      // made before 2026-10-27 has none.
      var tx = (sh.tr ? sh.tr.order : []).filter(function (x) { return x.key === m[1]; })[0],
          qm = /^([0-9]+):([0-9]+)$/.exec(m[2]), qp = qm && String(parseInt(qm[1], 10)), qs = qm && parseInt(qm[2], 10);
      if (sh.tr && (!tx || !qm || (tx.secs[qp] || []).indexOf(qs) < 0)) return { res: missing(sh, T(NOPAGE), path) };
      if (!tx || !tx.speech || (kept || []).indexOf(tx.key) < 0) return null;
      return { chunk: 'tr-' + tx.key + '-speech-' + Math.floor(+qp / 20), make: function (d) {
        return { status: 200, type: 'application/json', body: d[qp + ':' + qs] };
      } };
    }
    if ((m = /^\/speech\/(.*)$/.exec(path))) {
      // The text the browser's voice reads (app.py speech()), twenty papers to a
      // chunk (offline/pages.py SPOKEN).
      var sm = /^([0-9]+):([0-9]+)$/.exec(m[1]), sk = sm && parseInt(sm[1], 10) + ':' + parseInt(sm[2], 10);
      if (!sm || !sh.lasts[sk]) return { res: missing(sh, T(NOPAGE), path) };
      return { chunk: 'speech-' + Math.floor(parseInt(sm[1], 10) / 20), make: function (d) {
        return d[sk] === undefined ? missing(sh, T(NOPAGE), path) : { status: 200, type: 'application/json', body: d[sk] };
      } };
    }
    if ((m = /^\/tr\/(.*)$/.exec(path))) {
      // A section's translations (app.py translations_of), from those the
      // reader keeps, each a download of its own (Settings' Offline tab): each
      // one's headings, then each one's paragraphs, in Settings' order, inside
      // the fragment's frame (offline/pages.py).  With none of them kept, the
      // frame alone, which a fold reads as not in the copy.  A copy made before
      // 2026-10-26 keeps none, and leaves the network's failure standing.
      if (!sh.tr) return null;
      var tm = /^([0-9]+):([0-9]+)$/.exec(m[1]), tp = tm && String(parseInt(tm[1], 10)),
          ts = tm && parseInt(tm[2], 10), at = tp + ':' + ts;
      var has = !tm ? [] : sh.tr.order.filter(function (x) { return (x.secs[tp] || []).indexOf(ts) >= 0; });
      if (!has.length) return { res: text(404, 'No translation has this section.\n') };
      var mine = has.filter(function (x) { return (kept || []).indexOf(x.key) >= 0; });
      return { chunks: mine.map(function (x) { return 'tr-' + x.key + '-' + Math.floor(parseInt(tp, 10) / 20); }),
        tr: true, make: function (ds) {
          var f = sh.tr.frame;
          return html(200, f[0] + ds.map(function (d) { return d[at][0]; }).join('') +
                           ds.map(function (d) { return d[at][1]; }).join('') + f[1]);
        } };
    }
    if ((m = /^\/offline\/audio\/([a-z0-9-]+)\.json$/.exec(path))) {
      // A recording's files by paper (app.py offline_audio_list), which the
      // Offline tab draws its tree from and the worker keeps papers by
      // (sw.js): one chunk to a voice.  A copy made before 2026-11-04 has
      // none, and leaves the network's failure standing.
      if (!sh.audio) return null;
      if (sh.audio.indexOf(m[1]) < 0) return { res: text(404, 'No such recording.\n') };
      return { chunk: 'audio-' + m[1], make: function (d) { return { status: 200, type: 'application/json', body: d.json }; } };
    }
    // And the file Google's Search Console asks a site for (app.py
    // site_verification), which is the server's to answer, by host.
    if (/^\/(api\/|audio\/|offline\/|healthz$|sw\.js$|google[0-9a-f]+\.html$|quiz\/board\/|account\/)/.test(path) || HOSTED.indexOf(path) >= 0) return null;
    // A reader's account is the server's (ubsite/account.py): its page too.
    if (path === '/account') return { res: away(sh, T('This page is read online.')) };
    // A copy made before 2026-10-24 does not keep it.
    if (path === '/api') return { res: away(sh, T('The page about the text API is read online.')) };
    // And one made before 2026-11-06 keeps no Help.
    if (path === '/help') return { res: away(sh, T('The Help page is read online.')) };
    // Nor does one made before 2026-11-18 keep Privacy and Terms.
    if (path === '/privacy' || path === '/terms') return { res: away(sh, T('This page is read online.')) };
    if (path === '/stats') return { res: away(sh, T('This page is read online.')) };
    // The changelog's page, a page of the misc chunk from 2026-10-18 until
    // 2026-12-04, a copy from before keeping it still (above): the server
    // sends its address on to the file on GitHub (app.py CHANGELOG), and so
    // does this; with a slash after it the server sends on to it first, by
    // its whole address (Starlette's own redirect, as for the chart, below).
    if (path === '/changelog/') return { res: redirect(origin + '/changelog', 307) };
    if (path === '/changelog') return { res: redirect('https://github.com/The-Urantia-Book-Fellowship/ubsite/blob/main/ChangeLog.md', 301) };
    // The charts and Unit conversions (app.py charts, units_page), pages of the
    // misc chunk since 2026-11-22: a copy from before keeps neither.  With a
    // slash after it the server sends on to it, as for the chart (below).
    if (path === '/charts/' || path === '/units/') return { res: redirect(origin + path.slice(0, -1), 307) };
    if (path === '/charts' || path === '/units') return { res: away(sh, T('This page is read online.')) };
    // Search by meaning's page (app.py meaning_page), in the misc chunk since
    // 2026-11-24: a copy from before has it not.  What the page asks is a
    // POST, which the worker never sees, and the server's alone.
    if (path === '/meaning/') return { res: redirect(origin + path.slice(0, -1), 307) };
    if (path === '/meaning') return { res: away(sh, T('This page is read online.')) };
    if (path === '/quiz/board') return { res: away(sh, T('The quiz board is read online.')) };
    // The chart of the personalities (app.py cosmology_page), a chunk of its
    // own.  A copy made before 2026-11-13 has none, and the network's failure
    // stands; one made of a build with no chart says so, and the address is
    // no page's, as on the server.
    // With a slash after it the server sends on to it, by its whole address
    // (Starlette's own redirect, which no route of app.py makes).
    if (path === '/cosmology/') return { res: redirect(origin + '/cosmology', 307) };
    if (path === '/cosmology' && sh.cosmo !== false) {
      if (!sh.cosmo) return null;
      return { chunk: 'cosmo', make: function (d) { return html(200, stored(sh, d.pages[path])); } };
    }
    if (path === '/bible' || path.indexOf('/bible/') === 0) return biblePage(path, sh, origin, kept);
    if ((m = /^\/quiz(?:\/(.*))?$/.exec(path))) {
      // The quiz (app.py quiz_page, quiz_paper_page), a chunk of its own: /quiz,
      // and each paper's questions by its number, as the server reads it, 01
      // as 1.  A copy made before 2026-10-28 has none.
      if (!sh.quiz) return null;
      if (m[1] === undefined) return { chunk: 'quiz', make: function (d) { return html(200, stored(sh, d.pages['/quiz'])); } };
      if (m[1] === '') return { res: redirect('/quiz', 307) };
      if (!/^[0-9]+$/.test(m[1])) return { res: missing(sh, T(NOPAGE), path) };
      var qn = parseInt(m[1], 10);
      if (!sh.papers[String(qn)])
        return { res: missing(sh, T('There is no Paper {n}. The Foreword is Paper 0, and the papers run to 196.', { n: qn }), path) };
      if (sh.quiz.indexOf(qn) < 0)
        return { res: missing(sh, T('Paper {n} has no questions in the quiz: {quiz} lists those that have.', {
          n: qn, quiz: T.html('<a href="/quiz">/quiz</a>') }), path) };
      return { chunk: 'quiz', make: function (d) { return html(200, stored(sh, d.pages['/quiz/' + qn])); } };
    }
    if ((m = /^\/index\/([^\/]+)$/.exec(path))) {
      var L = m[1].toUpperCase();
      if (sh.letters.indexOf(L) < 0) return { res: missing(sh, T('The index has no section headed “{l}”.', { l: m[1] }), path) };
      return { chunk: 'index-' + L, make: function (d) { return html(200, stored(sh, d.page)); } };
    }
    if ((m = /^\/i\/([^\/]+)(\/read(\/theme)?)?$/.exec(path))) {
      var slug = m[1];
      if (!Object.prototype.hasOwnProperty.call(sh.slugs, slug))
        return { res: missing(sh, T('No headword in the index has this address.'), path) };
      if (!m[2]) return { chunk: 'index-' + sh.slugs[slug], make: function (d) { return html(200, stored(sh, d.heads[slug])); } };
      // A reading path: app.py _reading_path's redirects, then the page, from
      // the chunk the shell names: [chapters, chunk].  A copy made before
      // 2026-10-14 has the chapters alone, and no paths.
      var pth = sh.paths[slug], nch = typeof pth === 'number' ? pth : pth && pth[0];
      if (pth === undefined) return { res: redirect('/i/' + slug, 307) };
      if (m[3] && nch < 2) return { res: redirect('/i/' + slug + '/read', 307) };
      if (typeof pth === 'number')
        return { res: away(sh, T('offline:path', { s: slug })) };
      // Its Contents put back, which each chunk of the paths keeps once
      // (offline/pages.py lift_rail_bare): the whole book, nothing marked.
      var key = '/i/' + slug + (m[3] ? '/read/theme' : '/read');
      return { chunk: pth[1], make: function (d) { return html(200, stored(sh, d[key], put(d[key].b, '\u0000', d.rail))); } };
    }
    if ((m = /^\/appendix\/([^\/]+)$/.exec(path))) {
      var a = m[1];
      if (a.toUpperCase() !== a && a.length === 1) return { res: redirect('/appendix/' + a.toUpperCase(), 301) };
      return { res: missing(sh, T('The appendices are lettered A to F.'), path) };
    }
    // Compare's old address on a part's page goes to the page (app.py part_compare).
    if ((m = /^(\/part\/[0-9]+)\/compare$/.exec(path))) return { res: redirect(m[1], 301) };
    if ((m = /^\/part\/([0-9]+)$/.exec(path))) {
      var part = '/part/' + parseInt(m[1], 10);
      if (sh.miscset[part]) return { chunk: 'misc', make: function (d) { return html(200, stored(sh, d.pages[part])); } };
      return { res: missing(sh, T('There are four parts, I to IV.'), path) };
    }
    if ((m = /^\/rail\/([^\/0-9][^\/]*)$/.exec(path))) {
      // A translation's contents, for the left rail (app.py rail_toc), from its
      // download, if the reader keeps it; if not, the network's failure stands,
      // and the rail stays in English (ub.js tocApply).
      var tk = m[1];
      if (!sh.tr || !sh.tr.order.some(function (x) { return x.key === tk; }))
        return { res: text(404, 'No such translation.\n') };
      if ((kept || []).indexOf(tk) < 0) return null;
      return { chunk: 'tr-' + tk + '-toc', make: function (d) {
        return { status: 200, type: 'application/json', body: d.toc };
      } };
    }
    if ((m = /^\/rail\/([0-9]+)$/.exec(path))) {
      var pr = String(parseInt(m[1], 10));
      if (!sh.papers[pr]) return { res: text(404, 'No such paper.\n') };
      return { chunk: 'paper-' + pr, make: function (d) { return { status: 200, type: HTML, body: d.railsecs }; } };
    }
    // Compare's old address (app.py read_compare, paper_compare) goes to the
    // page's own, a setting since 2026-11-08; one that is no page of the book
    // is the 404 it was.  A paper's number is the whole paper (app.py
    // paper_page, since 2026-10-30); a copy from before it sends on to the
    // paper's first section, as the server did.
    var cm = /^\/([^\/]+)\/compare$/.exec(path), at = path;
    if (cm && (/^[0-9]+$/.test(cm[1]) || RE_REF.test(cm[1]))) return { res: redirect('/' + cm[1], 301) };
    if (cm) at = '/' + cm[1];
    if ((m = /^\/([0-9]+)$/.exec(at))) {
      var pn = parseInt(m[1], 10), secs = sh.papers[String(pn)];
      if (!secs) return { res: missing(sh, T('There is no Paper {n}. The Foreword is Paper 0, and the papers run to 196.', { n: pn }), path) };
      var first = redirect('/' + pn + ':' + Math.min.apply(null, secs), 307);
      return { chunk: 'paper-' + pn, make: function (d) { return d.whole ? whole(sh, d, pn) : first; } };
    }
    if ((m = /^\/([^\/]+)$/.exec(at))) {
      var r = RE_REF.exec(m[1]);
      if (!r) return { res: missing(sh, T(NOPAGE), path) };
      var paper = parseInt(r[1], 10), sec = parseInt(r[2], 10);
      var focus = r[3] ? parseInt(r[3], 10) : null, last = r[4] ? parseInt(r[4], 10) : focus;
      var ss = sh.papers[String(paper)];
      if (!ss) return { res: missing(sh, T('There is no Paper {n}. The Foreword is Paper 0, and the papers run to 196.', { n: paper }), path) };
      if (ss.indexOf(sec) < 0) return { res: missing(sh, T('Paper {n} has no section {s}.', { n: paper, s: sec }), path) };
      if (focus !== null) {
        var here = paper + ':' + sec, n = sh.lasts[here], ends = [focus, last];
        for (var i = 0; i < 2; i++)
          if (!(ends[i] >= 1 && ends[i] <= n))
            return { res: missing(sh, T('There is no paragraph {p}: {s} runs from {a} to {b}.', {
              p: here + '.' + ends[i], s: here, a: T.html(go(here + '.1')), b: T.html(go(here + '.' + n)) }), path) };
        if (last < focus)
          return { res: missing(sh, T('A range runs forwards, in the order of the book: {a}, not {b}.', {
            a: T.html(go(here + '.' + last + '-' + focus)), b: here + '.' + focus + '-' + last }), path) };
      }
      return { chunk: 'paper-' + paper, make: function (d) { return section(sh, d, paper, sec, focus, last); } };
    }
    return { res: missing(sh, T(NOPAGE), path) };
  }

  // ---- The citation grammar, as much of vendor/index/cite.py as the search
  // box uses: parse(), to open a citation typed into it, and diagnose(), to
  // suggest one for a citation mistyped.
  var EN = '–', ROMAN = { I: 1, II: 2, III: 3, IV: 4, V: 5, VI: 6, VII: 7, VIII: 8, IX: 9, X: 10, XI: 11, XII: 12 };
  var SPAN = '\\d+(?:[-' + EN + ']\\d+)?', SPANLIST = SPAN + '(?:,\\s*' + SPAN + ')*';
  var RE_PARA = new RegExp('^(\\d+|F):(\\d+|[IVX]+)\\.(' + SPANLIST + ')(\\?)?$');
  var RE_SEC = new RegExp('^(\\d+|F):(' + SPANLIST + ')(secs?)(\\?)?$');
  var PITEM = '\\d+(?:\\s*[-' + EN + ']\\s*\\d+)?';
  var RE_PAPER = new RegExp('^Papers?\\s+(' + PITEM + '(?:\\s*(?:,|and)\\s*' + PITEM + ')*)' +
                            '(?:\\s*,\\s*(prematter|title page))?(\\?)?$');
  var RE_LOOKS_LIKE = /^(?:Papers?\s+\d|F[:.]|\d+\s*[:.]\s*\d)/;

  function spans(t) {
    return t.split(',').map(function (part) {
      var m = new RegExp('^(\\d+)(?:[-' + EN + '](\\d+))?$').exec(part.trim());
      var lo = parseInt(m[1], 10);
      return [lo, m[2] ? parseInt(m[2], 10) : lo];
    });
  }
  function flatten(sp) {
    var out = [];
    sp.forEach(function (s) {
      if (s[1] >= s[0]) for (var n = s[0]; n <= s[1]; n++) out.push(n);
      else out.push(s[0], s[1]);
    });
    return out;
  }
  function parse(s) {
    s = s.trim();
    if (!s) return null;
    var m = RE_PARA.exec(s);
    if (m) {
      var sec = m[2] in ROMAN ? ROMAN[m[2]] : parseInt(m[2], 10);
      return { kind: 'para', paper: m[1] === 'F' ? 0 : parseInt(m[1], 10), sec: sec, spans: spans(m[3]) };
    }
    if ((m = RE_SEC.exec(s))) return { kind: 'sec', paper: m[1] === 'F' ? 0 : parseInt(m[1], 10), spans: spans(m[2]) };
    if ((m = RE_PAPER.exec(s))) {
      var papers = [];
      m[1].split(/\s*(?:,|and)\s*/).forEach(function (item) {
        item = item.trim();
        if (!item) return;
        var parts = item.split(new RegExp('\\s*[-' + EN + ']\\s*'));
        if (parts.length === 2) for (var p = parseInt(parts[0], 10); p <= parseInt(parts[1], 10); p++) papers.push(p);
        else papers.push(parseInt(item, 10));
      });
      return { kind: 'paper', papers: papers };
    }
    return null;
  }
  // app.py citable(): words whose ranges together span more than the book's
  // 14,586 paragraphs are no citation, and are searched for as words; parse()
  // and expand() make a list of every number a range names, and Papers
  // 0-99999999 held the worker in a loop.
  var RE_RANGE = new RegExp('([0-9]+)\\s*[-' + EN + ']\\s*([0-9]+)', 'g');
  function citable(q) {
    if (Array.from(q).length > 200) return false;
    var m, span = 0;
    RE_RANGE.lastIndex = 0;
    while ((m = RE_RANGE.exec(q)) !== null) {
      if (m[1].length > 6 || m[2].length > 6) return false;
      span += Math.max(parseInt(m[2], 10) - parseInt(m[1], 10), 0);
    }
    return span <= 14586;
  }
  function expand(c) {
    if (c.kind === 'paper') return c.papers.map(function (p) { return [p, null, null]; });
    if (c.kind === 'sec') return flatten(c.spans).map(function (s) { return [c.paper, s, null]; });
    return flatten(c.spans).map(function (n) { return [c.paper, c.sec, n]; });
  }
  var DEFECTS = [
    [/^(\d+)\.(\d+)(sec|secs)$/, '$1:$2$3'],
    [/^(\d+)\.(\d+)\.(\d+)$/, '$1:$2.$3'],
    [/^(\d+):(\d+):(\d+.*)$/, '$1:$2.$3'],
    [/^(\d+):(\d+)\.(secs?)$/, '$1:$2$3'],
    [/^(\d+:\d+secs?)\.$/, '$1'],
    [/^(\d+):(\d+)\.(\d+)secs$/, '$1:$2-$3secs'],
    [/^(\d+):(\d+)\.(\d+)\.(\d+)$/, '$1:$2.$3-$4'],
    [/^(\d+:\d+\.[\d,\s-]*\d)$/, null]
  ];
  function candidates(s) {
    var out = [], m;
    if ((m = new RegExp('^(\\d+):(\\d{2,})((?:[-,' + EN + ']\\d+)*)(\\?)?$').exec(s)))
      for (var i = 1; i < m[2].length; i++) out.push(m[1] + ':' + m[2].slice(0, i) + '.' + m[2].slice(i) + (m[3] || '') + (m[4] || ''));
    if ((m = new RegExp('^(\\d+):(\\d+(?:[-,' + EN + ']\\d+)+)(\\?)?$').exec(s))) out.push(m[1] + ':' + m[2] + 'secs' + (m[3] || ''));
    if ((m = /^(\d+):(\d+)\.(\d+)sec(\?)?$/.exec(s))) {
      out.push(m[1] + ':' + m[2] + '.' + m[3] + (m[4] || ''));
      out.push(m[1] + ':' + m[2] + 'sec' + (m[4] || ''));
    }
    return out.filter(function (c) { return parse(c) !== null; });
  }
  // The suggestions diagnose() makes, [] for none.
  function suggest(s) {
    s = s.trim();
    if (parse(s) !== null || !RE_LOOKS_LIKE.test(s)) return [];
    for (var i = 0; i < DEFECTS.length; i++) {
      var pat = DEFECTS[i][0];
      if (pat.test(s)) {
        var fixed = DEFECTS[i][1] === null ? s.replace(/,\s+/g, ',') : s.replace(pat, DEFECTS[i][1]);
        if (parse(fixed) !== null) return [fixed];
        break;
      }
    }
    return candidates(s);
  }

  // ---- Search: app.py search(), on db, which is the text's database with the
  // index's attached, and each translation's the copy keeps, as "tr-<key>"
  // (offline/searchdb.py).  mem() makes an empty in-memory database, for
  // marking the terms in what an index hit shows (app.py mark_terms).
  var RE_TERM = /"([^"]*)"?|(\S+)/g;
  var OVERVIEW = { index: 25, text: 40, notes: 10, study: 10, tr: 40, kjv: 10, rsb: 10 }, PER_PAGE = 100;
  var TOKENIZE = 'unicode61 remove_diacritics 2';
  var APP_OWN = " OR (e.scope IN ('B','C','D','E','F') AND e.id NOT IN (SELECT entry_id FROM appendix_head))";

  function terms(q) {
    var out = [], m;
    RE_TERM.lastIndex = 0;
    while ((m = RE_TERM.exec(q)) !== null) {
      var t = m[1], star = false;
      if (t === undefined) {
        t = m[2];
        if (/\*$/.test(t)) { t = t.replace(/\*+$/, ''); star = true; }
      }
      if (/[\p{L}\p{N}]/u.test(t)) out.push([t, star]);
    }
    return out;
  }
  function phrase(t, star) { return '"' + t.replace(/"/g, '""') + '"' + (star ? '*' : ''); }
  function ftsQuery(q) { return terms(q).map(function (t) { return phrase(t[0], t[1]); }).join(' ') || null; }
  // app.py _html: a stretch of a text from `base` on, as HTML: escaped, FTS5's
  // marks \x02 and \x03 as <mark>, a snippet's cut \x04 as an ellipsis, and the
  // text's superscripts (`at`, [[start, end], ...]) set as the page sets them.
  function supped(s, base, at) {
    var cs = Array.from(s), n = 0, opens = {}, closes = {}, any = false, out = '', i = 0;
    cs.forEach(function (c) { if ('\x02\x03\x04'.indexOf(c) < 0) n++; });
    at.forEach(function (r) {
      if (r[0] < base + n && r[1] > base) {
        opens[Math.max(r[0] - base, 0)] = true; closes[Math.min(r[1] - base, n)] = true; any = true;
      }
    });
    if (!any) return esc(s).replace(/\x02/g, '<mark>').replace(/\x03/g, '</mark>').replace(/\x04/g, '…');
    cs.forEach(function (c) {
      if (c === '\x02') out += '<mark>';
      else if (c === '\x03') out += '</mark>';
      else if (c === '\x04') out += '…';
      else {
        if (opens[i]) out += '<sup>';
        out += esc(c);
        i++;
        if (closes[i]) out += '</sup>';
      }
    });
    return out;
  }
  // app.py _snip: what highlight() or snippet() made of `text`, its
  // superscripts where `sups` (offline/searchdb.py, "start-end ...") puts them.
  function snip(s, text, sups) {
    var at = sups ? sups.split(' ').map(function (r) { return r.split('-').map(Number); }) : [], base = 0;
    if (at.length) {
      var core = s.replace(/[\x02\x03]/g, '').replace(/^\x04+|\x04+$/g, ''), k = text.indexOf(core);
      if (k < 0) throw new Error('a search hit is not in its text: ' + core.slice(0, 60));
      base = Array.from(text.slice(0, k)).length;
    }
    return supped(s, base, at);
  }

  // app.py fold and _unfold: ё read as е, as the translations' search reads
  // their text, and a snippet of it put back into the translation's own letters
  // by its place, the fold being one letter for one.
  function fold(s) { return s.replace(/ё/g, 'е').replace(/Ё/g, 'Е'); }
  function unfold(s, text) {
    if (!/[ёЁ]/.test(text)) return s;
    var core = s.replace(/[\x02\x03]/g, '').replace(/^\x04+|\x04+$/g, ''), k = fold(text).indexOf(core);
    if (k < 0) throw new Error('a search hit is not in its text: ' + core.slice(0, 60));
    var t = Array.from(text.slice(k)), i = 0;
    return Array.from(s).map(function (c) { return '\x02\x03\x04'.indexOf(c) >= 0 ? c : t[i++]; }).join('');
  }

  function markTerms(mem, texts, q, sups) {
    var ts = terms(q);
    if (!ts.length || !texts.length) return texts.map(function (t, i) { return snip(t, t, sups[i]); });
    var con = mem(), got = {};
    try {
      con.exec("CREATE VIRTUAL TABLE t USING fts5(x, tokenize='" + TOKENIZE + "')");
      texts.forEach(function (t, i) { con.exec({ sql: 'INSERT INTO t(rowid, x) VALUES (?, ?)', bind: [i, t] }); });
      var anyq = ts.map(function (t) { return phrase(t[0], t[1]); }).join(' OR ');
      con.exec({ sql: 'SELECT rowid, highlight(t, 0, char(2), char(3)) FROM t WHERE t MATCH ?', bind: [anyq],
                 rowMode: 'array', callback: function (r) { got[r[0]] = r[1]; } });
    } finally { con.close(); }
    return texts.map(function (t, i) { return snip(i in got ? got[i] : t, t, sups[i]); });
  }
  function rows(db, sql, bind) { return db.exec({ sql: sql, bind: bind, rowMode: 'object', returnValue: 'resultRows' }); }
  function count(db, sql, bind) { return db.selectValue(sql, bind); }
  function window_(whole, kind, number, n) {
    if (!whole) return [OVERVIEW[kind], 0];
    var last = Math.max(1, Math.ceil(n / PER_PAGE));
    return [PER_PAGE, (Math.min(number, last) - 1) * PER_PAGE];
  }
  function hits(n, off, rs) {
    return { n: n, rows: rs, first: off + 1, last: off + rs.length, page: Math.floor(off / PER_PAGE) + 1,
             more: off + rs.length < n };
  }

  // app.py _tr_hits: one translation's list, from its database, attached as
  // "tr-<key>": a line to each paragraph whose words or one of whose
  // translator's notes matched, by ours, in the order of the book.
  function trHits(db, key, tq, whole, number) {
    var S = '"tr-' + key + '"';
    var hit = 'SELECT t.paragraph_id AS pid FROM ' + S + '.tr_paragraph_fts f JOIN ' + S + '.tr_paragraph t ON t.id=f.rowid' +
              ' WHERE tr_paragraph_fts MATCH ?' +
              ' UNION SELECT n.paragraph_id FROM ' + S + '.tr_note_fts f JOIN ' + S + '.tr_note n ON n.id=f.rowid' +
              ' WHERE tr_note_fts MATCH ?';
    var n = count(db, 'SELECT COUNT(*) FROM (' + hit + ')', [tq, tq]), w = window_(whole, 'tr', number, n);
    var rs = rows(db, 'SELECT h.pid, p.ref FROM (' + hit + ') h JOIN paragraph p ON p.id=h.pid' +
                      ' ORDER BY p.ord LIMIT ? OFFSET ?', [tq, tq, w[0], w[1]]);
    var ids = rs.map(function (r) { return r.pid; }), within = ids.map(function () { return '?'; }).join(',');
    var said = {}, notes = {};
    rows(db, 'SELECT t.paragraph_id AS pid, t.text, t.sups,' +
             '  snippet(tr_paragraph_fts, 0, char(2), char(3), char(4), 24) AS s' +
             ' FROM ' + S + '.tr_paragraph_fts f JOIN ' + S + '.tr_paragraph t ON t.id=f.rowid' +
             ' WHERE tr_paragraph_fts MATCH ? AND t.paragraph_id IN (' + within + ')', [tq].concat(ids)).forEach(function (r) {
      said[r.pid] = snip(unfold(r.s, r.text), r.text, r.sups);
    });
    rows(db, 'SELECT n.paragraph_id AS pid, n.text, n.sups, n.pre, n.post,' +
             '  snippet(tr_note_fts, 0, char(2), char(3), char(4), 24) AS s' +
             ' FROM ' + S + '.tr_note_fts f JOIN ' + S + '.tr_note n ON n.id=f.rowid' +
             ' WHERE tr_note_fts MATCH ? AND n.paragraph_id IN (' + within + ') ORDER BY n.num', [tq].concat(ids)).forEach(function (r) {
      (notes[r.pid] = notes[r.pid] || []).push(r.pre + snip(unfold(r.s, r.text), r.text, r.sups) + r.post);
    });
    return hits(n, w[1], rs.map(function (r) { return { ref: r.ref, s: said[r.pid], notes: notes[r.pid] || [] }; }));
  }

  // params: a URLSearchParams; kept, the keys of the translations whose
  // databases are attached.  Returns a response: the results page, or the
  // redirect a citation typed into the box gets.
  function search(db, mem, sh, params, kept) {
    var lastOf = function (k, dflt) { var all = params.getAll(k); return all.length ? all[all.length - 1] : dflt; };
    var q = lastOf('q', '').trim(), scope = lastOf('in', ''), pageNo = lastOf('page', '1');
    var to = q ? bibleJump(sh, q) : null;
    if (to) return redirect(to, 303);
    var jump = q && citable(q) ? parse(q) : null;
    if (jump !== null) {
      var tg = expand(jump);
      if (tg.length) {
        var p = tg[0][0], s = tg[0][1], n = tg[0][2];
        if (jump.kind === 'para' && jump.spans[0][1] !== n) n = n + '-' + jump.spans[0][1];
        return redirect(s === null ? '/' + p : '/' + p + ':' + s + (n !== null ? '.' + n : ''), 303);
      }
    }
    var trs = (sh.tr && sh.tr.order) || [];
    scope = (scope === 'index' || scope === 'text' || scope === 'notes' || scope === 'study' || scope === 'kjv' || scope === 'rsb' ||
             trs.some(function (x) { return x.key === scope; })) ? scope : '';
    var number = /^[0-9]+$/.test(pageNo) && parseInt(pageNo, 10) > 0 ? parseInt(pageNo, 10) : 1;
    var fq = ftsQuery(q), heads = [], idx = null, txt = null, old = null, stu = null, bibs = [], found = [], w, where;
    if (q && (scope === '' || scope === 'index'))
      heads = rows(db,
        "SELECT e.id, e.slug, e.headword, e.headword_html, e.scope, e.anchor, a.title AS appendix," +
        "  (SELECT n_descendants FROM entry_stats WHERE entry_id=e.id) AS kids" +
        " FROM index_entry e LEFT JOIN appendix a ON a.letter=e.scope" +
        " WHERE (e.scope='az' AND e.level=1" + APP_OWN + ")" +
        "   AND (LOWER(RTRIM(e.headword,'.')) = LOWER(?)" +
        "        OR LOWER(e.headword) LIKE LOWER(?) || '%')" +
        " ORDER BY LOWER(RTRIM(e.headword,'.')) = LOWER(?) DESC," +
        "          e.scope<>'az', e.ord" +
        " LIMIT 12", [q, q, q]);
    if (fq && (scope === '' || scope === 'index')) {
      var shown = heads.map(function (h) { return h.id; });
      where = " FROM index_entry_fts f JOIN index_entry e ON e.id=f.rowid" +
              " WHERE index_entry_fts MATCH ? AND (e.scope IN ('az','A')" + APP_OWN + ")" +
              (shown.length ? ' AND e.id NOT IN (' + shown.map(function () { return '?'; }).join(',') + ')' : '');
      var ni = count(db, 'SELECT COUNT(*)' + where, [fq].concat(shown));
      w = window_(scope === 'index', 'index', number, ni);
      var ir = rows(db,
        "SELECT e.path_plain AS path, e.path_sups, e.level, e.anchor, e.scope," +
        "  (SELECT slug FROM index_entry WHERE id=e.root_id) AS rslug," +
        "  (SELECT title FROM appendix WHERE letter=e.scope) AS appendix," +
        "  (SELECT label FROM chronology_event WHERE entry_id=e.id) AS event," +
        "  (SELECT label_sups FROM chronology_event WHERE entry_id=e.id) AS event_sups" +
        where + " ORDER BY rank LIMIT ? OFFSET ?", [fq].concat(shown, [w[0], w[1]]));
      var mk = markTerms(mem, ir.map(function (r) { return r.event || r.path; }), q,
                         ir.map(function (r) { return r.event ? r.event_sups : r.path_sups; }));
      ir.forEach(function (r, i) { r.marked = mk[i]; });
      idx = hits(ni, w[1], ir);
    }
    if (fq && (scope === '' || scope === 'text')) {
      var nt = count(db, 'SELECT COUNT(*) FROM paragraph_fts WHERE paragraph_fts MATCH ?', [fq]);
      w = window_(scope === 'text', 'text', number, nt);
      txt = hits(nt, w[1], rows(db,
        "SELECT p.ref, p.text, p.sups, snippet(paragraph_fts, 0, char(2), char(3), char(4), 24) AS s" +
        " FROM paragraph_fts f JOIN paragraph p ON p.id=f.rowid" +
        " WHERE paragraph_fts MATCH ? ORDER BY p.ord LIMIT ? OFFSET ?", [fq, w[0], w[1]]).map(function (r) {
          return { ref: r.ref, s: snip(r.s, r.text, r.sups) };
        }));
    }
    if (fq && (scope === '' || scope === 'study')) {
      where = " FROM footnote_fts x JOIN footnote f ON f.id=x.rowid" +
              " JOIN paragraph p ON p.id=f.paragraph_id" +
              " WHERE footnote_fts MATCH ? AND f.kind='study'";
      var ns = count(db, 'SELECT COUNT(*)' + where, [fq]);
      w = window_(scope === 'study', 'study', number, ns);
      stu = hits(ns, w[1], rows(db,
        "SELECT snippet(footnote_fts, 0, char(2), char(3), char(4), 24) AS s, x.reading AS text," +
        "  h.pre, h.post, h.sups" + where.replace(' WHERE', ' JOIN study_html h ON h.id=f.id WHERE') +
        " ORDER BY p.ord, f.anchor, f.ord LIMIT ? OFFSET ?", [fq, w[0], w[1]]).map(function (r) {
          return r.pre + snip(r.s, r.text, r.sups) + r.post;
        }));
    }
    // The Bible, a list to each version, from its database: the KJV's the
    // copy's own, the Synodal's where the copy keeps it; where it does not,
    // its list says so, as a translation's does.
    if (fq && sh.bible) ['kjv', 'rsb'].forEach(function (k) {
      if (scope !== '' && scope !== k) return;
      if (k === 'rsb' && (kept || []).indexOf('rsb') < 0) return void bibs.push({ key: k, hits: null });
      var got = bibleHits(db, sh, k, fq, scope === k, number);
      if (got.n || scope) bibs.push({ key: k, hits: got });
    });
    // Each translation, from its database where the copy keeps it; where it
    // does not, its list says so, opened whole or on the overview of any search
    // with words in it, and shows where the reader shows the translation
    // (base.html ubTr), as the server's would.
    var tq = ftsQuery(fold(q));
    trs.forEach(function (x) {
      if (scope !== '' && scope !== x.key) return;
      if ((kept || []).indexOf(x.key) < 0) {
        if (tq || scope) found.push({ x: x, hits: null });
        return;
      }
      var got = tq ? trHits(db, x.key, tq, scope === x.key, number) : hits(0, 0, []);
      if (got.n || scope) found.push({ x: x, hits: got });
    });
    if (fq && (scope === '' || scope === 'notes')) {
      where = " FROM footnote_fts x JOIN footnote f ON f.id=x.rowid" +
              " JOIN paragraph p ON p.id=f.paragraph_id" +
              " WHERE footnote_fts MATCH ? AND f.kind='variant-1955'";
      var nn = count(db, 'SELECT COUNT(*)' + where, [fq]);
      w = window_(scope === 'notes', 'notes', number, nn);
      var nr = rows(db,
        "SELECT f.id, highlight(footnote_fts, 0, char(2), char(3)) AS reading," +
        "  snippet(footnote_fts, 1, char(2), char(3), char(4), 20) AS reasons," +
        "  x.reading AS reading_text, x.reasons AS reasons_text, h.reading_sups, h.reasons_sups," +
        "  h.pre, h.post, h.mid, h.tail, h.card" + where.replace(' WHERE', ' JOIN note_html h ON h.id=f.id WHERE') +
        " ORDER BY p.ord, f.ord LIMIT ? OFFSET ?", [fq, w[0], w[1]]);
      old = hits(nn, w[1], nr.map(function (r) {
        var line = r.pre + snip(r.reading, r.reading_text, r.reading_sups) +
                   (r.reasons.indexOf('\x02') >= 0
                    ? r.mid + snip(r.reasons, r.reasons_text, r.reasons_sups) + r.tail : r.post);
        return { line: line, card: r.card };
      }));
    }
    var body = draw(q, scope, heads, idx, txt, old, stu, bibs, found, q && citable(q) ? suggest(q) : []);
    // The title piece begins inside its tag (offline/pages.py cut): a search's
    // has no Russian of its own, being what was typed.
    return html(200, compose(sh, '>' + esc(q), sh.search.h, esc(q), body, sh.search.s));
  }

  // templates/search.html's body, whitespace and all.
  function draw(q, scope, heads, idx, txt, old, stu, bibs, found, didyou) {
    var uq = quote(q);
    function count(h) {
      return '<span>' + (h.first > 1 || h.more
        ? (scope ? T('({a:,}–{b:,} of {n:,})', { a: h.first, b: h.last, n: h.n }) : T('({b} of {n:,})', { b: h.last, n: h.n }))
        : T('({n:,})', { n: h.n })) + '</span>';
    }
    function more(h, name, all) {
      var mid;
      if (scope) mid = (h.first > 1 || h.more
        ? '<nav class="pager">\n  ' +
          (h.first > 1 ? '<a href="/search?q=' + uq + '&amp;in=' + name + '&amp;page=' + (h.page - 1) + '">' + T('Earlier') + '</a>' : '') + '\n  ' +
          (h.more ? '<a class="next" href="/search?q=' + uq + '&amp;in=' + name + '&amp;page=' + (h.page + 1) + '">' + T('Later') + '</a>' : '') +
          '\n</nav>' : '') + '\n';
      else mid = h.more ? '<p class="more"><a href="/search?q=' + uq + '&amp;in=' + name + '">' + T(all, { n: h.n }) + '</a></p>' : '';
      return '\n' + mid + '\n';
    }
    var o = '<main class="prose results">\n<h1>' + esc(q) + '</h1>\n' +
            '<p class="bymeaning"><a href="/meaning#q=' + uq + '">' + T('Search by meaning for these words') + '</a></p>\n';
    if (scope) o += '<p class="hint"><a href="/search?q=' + uq + '">' + T('All results for “{q}”', { q: q }) + '</a></p>';
    o += '\n';
    if (didyou.length)
      o += '<p class="didyou">' + T('Did you mean') + '\n  ' + didyou.map(function (c) {
        return '<a href="/search?q=' + quote(c) + '">' + esc(c) + '</a>';
      }).join(' ' + T('or') + ' ') + '?</p>';
    o += '\n';
    if (heads.length) {
      o += '<section' + (scope ? '' : ' class="byindex"') + '><h2>' + T('Headwords') + '</h2>\n<ul class="hits heads-hit">';
      heads.forEach(function (h) {
        o += '<li>';
        if (h.slug) o += '<a href="/i/' + esc(h.slug) + '">' + h.headword_html + '</a>\n  ' +
                         (h.kids ? '<span>' + T('{n} subentries', { n: h.kids }) + '</span>' : '');
        else o += '<a href="/appendix/' + esc(h.scope) + '#' + esc(h.anchor) + '">' + h.headword_html + '</a>\n  ' +
                  '<span>' + T('Appendix {x}, {title}', { x: h.scope, title: h.appendix }) + '</span>';
        o += '</li>';
      });
      o += '</ul></section>';
    }
    o += '\n';
    if (scope === '' || scope === 'index') {
      o += '<section' + (scope ? '' : ' class="byindex"') + '><h2>' + T('In the index') + ' ' + (idx ? count(idx) : '<span>(0)</span>') + '</h2>\n';
      if (idx && idx.rows.length) {
        o += '<ul class="hits">';
        idx.rows.forEach(function (e) {
          o += '<li>';
          if (e.rslug) o += '<a href="/i/' + esc(e.rslug) + (e.level > 1 ? '#' + esc(e.anchor) : '') + '">' + e.marked + '</a>';
          else o += '<a class="app" href="/appendix/' + esc(e.scope) + '#' + esc(e.anchor) + '"><span class="lbl">' +
                    esc(e.appendix) + '</span> ' + e.marked + '</a>';
          o += '</li>';
        });
        o += '</ul>\n' + more(idx, 'index', T.k('Show all {n:,} index entries')) + '\n';
      } else o += '<p class="none">' + T('nothing') + '</p>';
      o += '</section>';
    }
    o += '\n';
    if (scope === '' || scope === 'text') {
      o += '<section data-tr="up"><h2>' + T('In the text') + ' ' + (txt ? count(txt) : '<span>(0)</span>') + '</h2>\n';
      if (txt && txt.rows.length) {
        o += '<ul class="hits">';
        txt.rows.forEach(function (t) { o += '<li><a href="/' + esc(t.ref) + '">' + esc(t.ref) + '</a> ' + t.s + '</li>'; });
        o += '</ul>\n' + more(txt, 'text', T.k('Show all {n:,} paragraphs')) + '\n';
      } else o += '<p class="none">' + T('nothing') + '</p>';
      o += '</section>';
    }
    o += '\n';
    if (stu && stu.rows.length)
      o += '<section' + (scope ? '' : ' class="bystudy"') + '><h2>' + T('In the study notes') + ' ' + count(stu) + '</h2>\n' +
           '<ul class="hits stl">' + stu.rows.join('') + '</ul>\n' + more(stu, 'study', T.k('Show all {n:,} notes')) +
           '\n</section>';
    else if (scope === 'study')
      o += '<section><h2>' + T('In the study notes') + ' <span>(0)</span></h2><p class="none">' + T('nothing') + '</p></section>';
    // The Bible's lists, a version's each, as search.html draws them, with
    // nothing between them (its loop's {%- %}).
    bibs.forEach(function (x) {
      var head = x.key === 'kjv' ? T('In the King James Version') : T('In the Synodal translation'), h = x.hits;
      if (!h) {
        o += '<section data-bible="' + x.key + '"' + (scope ? '' : ' class="bybible"') + '><h2>' + head + '</h2>\n' +
             '<p class="none notkept">' + T('bible:notkept') + '</p></section>';
      } else if (h.rows.length) {
        o += '<section data-bible="' + x.key + '"' + (scope ? '' : ' class="bybible"') + '><h2>' + head + ' ' + count(h) + '</h2>\n' +
             '<ul class="hits kjvh"' + (x.key === 'rsb' ? ' lang="ru"' : '') + '>' + h.rows.map(function (r) {
               return '<li><a href="' + esc(r.href) + '">' + esc(r.ref) + '</a>' + (r.s ? ' ' + r.s : '') +
                      (r.note ? '<span class="kjvnote"><span class="lbl">' + (x.key === 'kjv' ? T('Translators’ note') : T('Note')) +
                                '</span> ' + r.note + '</span>' : '') + '</li>';
             }).join('') + '</ul>\n' + more(h, x.key, T.k('Show all {n:,} verses')) + '\n</section>';
      } else if (scope === x.key) {
        o += '<section data-bible="' + x.key + '"><h2>' + head + ' <span>(0)</span></h2><p class="none">' + T('nothing') + '</p></section>';
      }
    });
    o += '\n\n';
    // A translation's list, as search.html's tr_list draws it, or, where the
    // copy does not keep the translation, its heading and a line saying so.
    function trList(e) {
      var x = e.x, h = e.hits,
          s = '<section data-tr="' + x.key + '"><h2><bdi lang="' + x.lang + '">' + esc(x.title) + '</bdi> <span class="nobreak">(' + x.label + ')</span>';
      if (!h) return s + '</h2>\n<p class="none notkept">' + T('tr:notkept') + '</p></section>';
      s += ' ' + count(h) + '</h2>\n';
      if (h.rows.length)
        s += '<ul class="hits">' + h.rows.map(function (r) {
          return '<li><a href="/' + esc(r.ref) + '#tr-' + x.key + '">' + esc(r.ref) + '</a>' +
                 (r.s ? ' <span lang="' + x.lang + '">' + r.s + '</span>' : '') + r.notes.join('') + '</li>';
        }).join('') + '</ul>\n' + more(h, x.key, T.k('Show all {n:,} paragraphs')) + '\n';
      else s += '<p class="none">' + T('nothing') + '</p>';
      return s + '</section>';
    }
    if (scope && found.length) o += trList(found[0]);
    else if (found.length) o += '<div class="trhits">' + found.map(trList).join('') + '</div>';
    o += '\n';
    if (old && old.rows.length) {
      o += '<section' + (scope ? '' : ' class="by1955"') + '><h2>' + T('In the 1955 readings') + ' ' + count(old) + '</h2>\n' +
           '<ul class="hits old">' + old.rows.map(function (r) { return r.line; }).join('') + '</ul>\n' +
           more(old, 'notes', T.k('Show all {n:,} readings')) + '\n' +
           '<section class="notes" ' + T.a('aria-label', 'The 1955 readings') + '>\n      <h3>' + T('The 1955 readings') + '</h3>\n      ' +
           old.rows.map(function (r) { return r.card + '\n      '; }).join('') + '\n    </section>' + '\n</section>';
    } else if (scope === 'notes')
      o += '<section><h2>' + T('In the 1955 readings') + ' <span>(0)</span></h2><p class="none">' + T('nothing') + '</p></section>';
    return o + '\n</main>';
  }

  var api = { resolve: resolve, search: search, compose: compose, quote: quote, esc: esc, parse: parse, suggest: suggest,
              HOSTED: HOSTED };
  root.ubOffline = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof self !== 'undefined' ? self : globalThis);
