// Listening, on a section page.  Loaded only where the page carries #ub-audio.
//
// Every voice arrives in one shape: a list of files and a list of segments,
// [ref, file, start_ms, end_ms] in reading order, ref null for the spoken
// heading.  The readings have one file per section, its paragraphs stretches
// of it, but this plays a queue of segments and never needs to know how they
// are filed: consecutive segments in one file play straight through, and the
// next file is loaded when one ends.
//
// The browser's own voice has no files: the browser speaks the text itself
// (`speakFrom`), the spoken text of build/speech.py, fetched from
// /speech/<section> once that voice is chosen.  It plays the same list of
// segments, a paragraph each, so marking, "Next" and carrying on are shared.
//
// A translation is read by the browser's voice too (Tigran, 2026-10-27), from
// the ▶ in its column in Compare, where each is a text of its own, read on
// from there, or chosen in the bar's list of voices: "browser:<key>", its
// paragraphs those whose row's fold has it (.tf[data-has]), its words
// /speech/<key>/<section>, its voice the one Settings gives it in its
// language (trvoices).  Which text is heard is the ▶ pressed, never a
// setting: the English's ▶ reads the English.  Its line is marked in its
// column, or with Follow along in the paragraph's fold, which opens for it
// (ub.js ubTrRead).  Carrying on stops at a section it has none of.
//
// A translation may have a recording of its own (Григорий Войнер's of USGNY,
// 2026-11-12): a voice of the section like any other, with `tr`, the
// translation it reads, by which it is kept out of the English text's voices
// (`choose`) and marks that translation's lines, as the browser's voice
// reading it does.  It is what that translation's ▶ plays, and stands first
// under it in the bar's list, unless Settings names a browser's voice for it
// (`trKey`, ub.js trChoice).
//
// Playback stops at the end of the section, and "Next" offers the following
// one -- unless Settings says to carry on, when it goes on by itself, across
// papers, through the book.  Either way the next section is brought into this
// page rather than loaded as a new one (`carryOn`): a new page would need a
// tap of its own before a browser lets it play, iOS above all, and with the
// screen locked it would never load.
//
// With Follow along off, the reader may go anywhere on the site while it plays:
// while the bar is open the site's own links are followed in this page too
// (`visit`), so the page changes and the reading does not.  This page's section
// (`P`) and the section being heard (`D`) are then two different things.
//
// The whole paper's page (paper.html, Settings' Whole paper) is one unit here
// as a section is: its #ub-audio has the paper's every voice in a section's
// shape (app.py whole_audio), `section` null and `whole` true, each spoken
// heading's ref the section's own address, "15:3", which no paragraph's is
// (`isHead`), so that the heading marked is that section's (`heads`), and the
// spoken text is asked for section by section (`secOf`).  "Next" is the next
// paper, whole.
(function () {
  var data = document.getElementById('ub-audio');
  var S = window.ubSettings, T = window.ubT;   // T: the interface's words (ubsite/l10n.js)
  if (!data || !S) return;
  var P = JSON.parse(data.textContent);  // the section the page shows; null on any other page
  // The translations (base.html's #ub-translations): {key: {lang, label, language, ...}}.
  var TRS = {};
  // The recordings of a translation, by their keys: the translation each
  // reads (x.voices, app.py translations_json).
  var RECS = {};
  try {
    JSON.parse((document.getElementById('ub-translations') || {}).textContent || '[]')
      .forEach(function (x) {
        TRS[x.key] = x;
        (x.voices || []).forEach(function (r) { RECS[r.key] = x.key; });
      });
  } catch (e) {}
  var D = null;                          // the section being heard
  var RATES = [0.8, 0.9, 1, 1.1, 1.25, 1.5];
  var NS = 'http://www.w3.org/2000/svg';
  var ICON = { play: 'M4.5 2.5v11l9-5.5z', pause: 'M4 2.5h3v11H4zM9.5 2.5h3v11h-3z',
               prev: 'M3 2.5h2v11H3zM13.5 2.5v11L5.5 8z', next: 'M11 2.5h2v11h-2zM2.5 2.5v11l8-5.5z',
               sprev: 'M1 2.5h2v11H1zM9.25 2.5v11L3.5 8zM15 2.5v11L9.25 8z',
               snext: 'M13 2.5h2v11h-2zM6.75 2.5v11L12.5 8zM1 2.5v11L6.75 8z',
               close: 'M4 4l8 8M12 4l-8 8' };

  function icon(name) {
    var s = document.createElementNS(NS, 'svg'), p = document.createElementNS(NS, 'path');
    s.setAttribute('viewBox', '0 0 16 16');
    s.setAttribute('aria-hidden', 'true');
    s.setAttribute('focusable', 'false');
    p.setAttribute('d', ICON[name]);
    if (name === 'close') p.setAttribute('class', 'stroke');
    s.appendChild(p);
    return s;
  }
  // `label` a key of ru.toml, or its words made (T.tr()).
  function button(cls, label, name) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = cls;
    T.attr(b, 'aria-label', label);
    b.appendChild(icon(name));
    return b;
  }

  var audio = new Audio();
  audio.preload = 'none';
  var synth = window.speechSynthesis || null;
  var V = null, key = null;          // the voice being heard, and its key
  var PV = null, pkey = null;        // the voice the page's own controls start
  var k = -1, file = -1;             // the segment being heard, and its file
  var marked = null, bar = null, controls = [], shuts = [];
  var head, paras, heads;
  // A ref that names a section, "15:3", or null: a spoken heading's, never a
  // paragraph's, which has its number after a dot.
  function isHead(ref) { return !ref || ref.indexOf('.') < 0; }
  // The addresses of the paragraphs in root, in reading order, by the
  // English's lines, which the server set: a paragraph's address is the id
  // of its first text's line, the English's unless a reader put another
  // text first (ub.js ftxPut, 2026-11-20), when the English keeps it as
  // data-ref.
  function enLines(root) { return root.querySelectorAll('p.t:not(.rt)[id], p.t:not(.rt)[data-ref]'); }
  function ids(root) {
    return Array.prototype.map.call(enLines(root), function (p) { return p.id || p.dataset.ref; });
  }
  // Those each translation has, {key: [ids]}, by the folds under their rows.
  function trIds(root) {
    var out = {};
    Array.prototype.forEach.call(root.querySelectorAll('.tf[data-has]'), function (tf) {
      var lines = ids(tf.parentNode);
      tf.dataset.has.split(' ').forEach(function (kk) {
        out[kk] = (out[kk] || []).concat(lines);
      });
    });
    return out;
  }
  // The translation a voice reads, the browser's, "browser:ud", if the site
  // has it, or a recording of one; else null.
  function trOf(kk) {
    var m = /^browser:(.+)$/.exec(kk || '');
    return m ? (TRS[m[1]] ? m[1] : null) : RECS[kk] || null;
  }
  // The recordings of translation t that section d has.
  function recsOf(d, t) {
    return ((TRS[t] && TRS[t].voices) || []).filter(function (r) { return d.voices[r.key]; });
  }
  // The voice translation t is heard in, in section d: its recording, unless
  // Settings names a browser's voice for it and the browser can speak; with
  // no recording, the browser's.
  function trKey(d, t) {
    var r = recsOf(d, t)[0];
    return r && (!synth || !S.trChoice(t)) ? r.key : 'browser:' + t;
  }
  function ticked() { return String(S.get().translations || '').split(' ').filter(function (kk) { return TRS[kk]; }); }
  // The texts shown, in the reader's order, the English, "up", among them
  // where it is shown (Settings' Texts, base.html ubTexts; 2026-11-20).
  function textsShown() {
    var o = S.get(), ks = window.ubTexts ? window.ubTexts(o.translations, o.english) : ['up'].concat(ticked());
    return ks.filter(function (kk) { return kk === 'up' || TRS[kk]; });
  }
  function scan() {
    // The section's title, or over an introduction, which has none, the
    // paper's: what its spoken heading reads.
    head = document.querySelector('article > .papertop h2') || document.querySelector('.papertop h1');
    paras = {};
    Array.prototype.forEach.call(enLines(document), function (p) { paras[p.id || p.dataset.ref] = p; });
    // On the whole paper's page, each section's own title, by the section's
    // address; the introduction's is the paper's.
    heads = {};
    Array.prototype.forEach.call(document.querySelectorAll('article.whole > section[id]'), function (sec) {
      heads[sec.id] = sec.querySelector('.papertop h2') || head;
    });
    if (P) { P.ids = ids(document); P.tr = trIds(document); }
  }
  scan();
  // The heading a spoken heading's ref names, if this page has it.
  function headOf(ref) { return (ref && heads[ref]) || (same(P, D) ? head : null); }

  // The English text's voice: the one Settings asks for, else the first
  // section d has.  Never a translation's recording, which is its ▶'s.
  function choose(d) {
    var want = S.get().voice;
    if (S.get().listen === false) return null;
    if (want === 'browser' && synth) return want;
    if (want && d.voices[want] && !d.voices[want].tr) return want;
    for (var v in d.voices) if (!d.voices[v].tr) return v;
    return null;
  }
  // Offline a recording cannot be had: the voice Settings names is not changed
  // for another (Tigran, 2026-10-13), the bar says why it does not play once
  // it has failed (audio's error), and its voice menu stands beside the message.
  var NEEDS_NET = T.k('The recordings need a connection. Offline, your browser\u2019s voice can read it.');
  var NOT_KEPT = T.k('This paper\u2019s recording is not kept offline: Settings, in its Offline tab, keeps it. Your browser\u2019s voice can read it.');
  // A recording's compact copy (2026-11-22): Opus in WebM, an eighth to a
  // quarter of the MP3s' size, at each file's address with .webm for .mp3 (app.py
  // audio_file), where the voice has one (`compact`, app.py section_audio)
  // and this browser plays it; the MP3 itself where not, Safari before 17.4,
  // and once a copy fails to load online (audio's error), for the rest of the
  // page.  Never a choice, nor named: offline.js keeps the same form.
  var OPUS = (function () {
    try { return !!document.createElement('audio').canPlayType('audio/webm; codecs="opus"'); } catch (e) { return false; }
  })();
  function srcOf(v, i) {
    var u = v.files[i];
    return OPUS && v.compact ? u.replace(/\.mp3$/, '.webm') : u;
  }
  // Section d's voice kk; the browser's is made from its paragraphs, d.ids,
  // or a translation's, those it has.  A recording, the English's or a
  // translation's, is the section's own.
  function voiceOf(d, kk) {
    var t = RECS[kk] ? null : trOf(kk);
    return kk === 'browser' ? spoken(d, d.ids) : t ? spoken(d, d.tr[t] || [], t)
                            : kk ? d.voices[kk] || null : null;
  }
  // The page's address: a section's, or the whole paper's.
  function href(d) { return '/' + d.paper + (d.whole ? '' : ':' + d.section); }
  // The section a segment's ref belongs to, whose spoken text it is in
  // (/speech/<section>): a paragraph's by its address, a heading's its own,
  // and the one section's where its ref is null.
  function secOf(ref) { return ref ? '/' + ref.split('.')[0] : href(D); }
  function same(a, b) { return !!(a && b && a.paper === b.paper && a.section === b.section); }
  function rate() { var r = S.get().rate; return RATES.indexOf(r) < 0 ? 1 : r; }
  // What the bar and the lock screen call the voice, in each language: for
  // the browser's, the name of the one it speaks with, once the browser has
  // said, which is the same in both.
  // A translation's is named by its short name too: "Aivazian · Google
  // русский", "USGNY · Григорий Войнер".
  function vname() {
    var x = V.tr && TRS[V.tr], v = V.kind === 'browser' && S.voice(V.lang, V.tr);
    var name = V.kind !== 'browser' ? word(V.label) : v ? T.same(v.name) : T.tr('Your browser\u2019s voice');
    return x ? T.tr('{a} · {b}', { a: T.html(x.label), b: name }) : name;
  }
  // A name from the database (a voice's, its credit): its words where ru.toml
  // has them (app.py puts them in l10n.js), else as it is.
  function word(s) { return T.has(s) ? T.tr(s) : T.same(s); }

  // ---- controls in the page ------------------------------------------------
  // A play button beside each paragraph, the first paragraph's reading the
  // section's heading first.  Until 2026-10-18 a Listen button under the head
  // did that, and Tigran took it out as the first paragraph's twin.
  function build() {
    controls.forEach(function (c) { c.remove(); });
    controls = [];
    if (!P) return;
    pkey = choose(P);
    PV = voiceOf(P, pkey);
    if (!PV) return;
    // Boson's licence for the AI voice: its acknowledgment, wherever the voice
    // is offered or plays.  Under the head, where the Listen button stood.
    if (PV.credit) {
      var row = document.createElement('p'), c = document.createElement(PV.credit_url ? 'a' : 'span');
      row.className = 'voicecredit';
      c.innerHTML = T(word(PV.credit));
      if (PV.credit_url) { c.href = PV.credit_url; c.rel = 'noopener'; c.target = '_blank'; }
      row.appendChild(c);
      head.parentNode.appendChild(row);
      controls.push(row);
    }
    // `to`: the segment of the paragraph itself, where the reading is cut
    // at the paragraph, for the time it takes to hear.
    function place(p, i, label, to) {
      // Outside the stored text, and with no text of its own: copying the
      // paragraph still returns its words exactly (CLAUDE.md §6).
      var pb = button('playp', label, 'play');
      pb.addEventListener('click', function () { start(i); });
      // The time from where the button starts to the paragraph's end, its
      // heading's with it at a section's first: drawn by the stylesheet from
      // the attribute (ub.css .playp[data-t]), never text.  A recording's
      // alone, the browser's voice having no times.
      for (var ms = 0, j = i; to >= i && j <= to; j++) ms += (PV.segs[j][3] - PV.segs[j][2]) || 0;
      if (ms > 0) { pb.dataset.ms = ms; pb.dataset.t = clock(ms); }
      // Under the reference, in the stack at the paragraph's start (_para.html).
      var num = p.querySelector('.num'), stk = p.querySelector('.stk') || p;
      stk.insertBefore(pb, num ? num.nextSibling : stk.firstChild);
      controls.push(pb);
    }
    // A paragraph can be started only once the reading is aligned to them;
    // until then the first paragraph's button starts the section.
    if (PV.by !== 'paragraph') {
      var p0 = enLines(document)[0];
      if (p0) place(p0, 0, T.k('Listen to this section'));
      return;
    }
    // The first paragraph after a section's spoken heading starts from the
    // heading: on the whole paper's page, each section's.
    PV.segs.forEach(function (s, i) {
      var p = s[0] && paras[s[0]];
      if (!p) return;
      if (i > 0 && isHead(PV.segs[i - 1][0])) place(p, i - 1, T.k('Listen to this section, from its heading'), i);
      else place(p, i, T.tr('Listen from {r}', { r: s[0] }), i);
    });
  }
  // A paragraph's time, m:ss, at the speed chosen: what it takes to hear;
  // an hour or more, h:mm:ss.
  function clock(ms) {
    var n = Math.max(1, Math.round(ms / rate() / 1000));
    return (n >= 3600 ? Math.floor(n / 3600) + ':' + ('0' + Math.floor(n / 60) % 60).slice(-2)
                      : Math.floor(n / 60)) + ':' + ('0' + n % 60).slice(-2);
  }
  // The time left to the end of the section heard, or of the paper on the
  // whole paper's page, at the speed chosen, in the bar (Tigran, 2026-11-21:
  // "on the phone the second line looks empty -- why don't we put the
  // duration in there, to the left of the speed?").  A recording's alone:
  // the browser's voice has no times.
  function drawLeft() {
    var el = bar && bar.querySelector('.tleft');
    if (!el) return;
    var ms = 0;
    if (V && V.kind !== 'browser' && k >= 0) {
      var s = V.segs[k], t = s[1] === file ? audio.currentTime * 1000 : s[2];
      ms = s[3] - Math.max(s[2], Math.min(s[3], t));
      for (var j = k + 1; j < V.segs.length; j++) ms += (V.segs[j][3] - V.segs[j][2]) || 0;
    }
    el.hidden = !(ms > 0);
    // With no time, the buttons' room is measured all the same (leftFit).
    if (el.hidden) { if (el.dataset.fit !== 'off') leftFit(el); return; }
    var c = clock(ms), wide = el.dataset.t && el.dataset.t.length !== c.length;
    if (el.dataset.t !== c) { el.dataset.t = c; el.innerHTML = lcd(c) + '<span class="tnow">' + c + '</span>'; }
    if (el.dataset.of !== (D.whole ? 'p' : 's')) {
      el.dataset.of = D.whole ? 'p' : 's';
      T.attr(el, 'title', D.whole ? T.k('Time left in this paper') : T.k('Time left in this section'));
    }
    if (wide || !el.dataset.fit || el.dataset.fit === 'off') leftFit(el);
  }
  // The screen where the bar's row has room for it, else the time in plain
  // figures, else none: measured, as the header's controls are (ub.js ctlFit,
  // CLAUDE.md trap 68), what it needs growing with Interface text size and
  // with an hour's digits; at 125% the screen fits a phone from 376 px.  On
  // every screen since the same day (Tigran: "I want it on all platforms"),
  // and in a desk's one row, where the voice's name and the reference stand
  // beside it, it never takes their room: the name was what this began with.
  // Again as the window, the sizes or the language change, as a typeface
  // comes, as the name or the reference changes, and as the digits grow or
  // fall.
  // And the buttons drawn closer (.tight, ub.css), where the row needs it,
  // before the screen gives way, as the header's controls are drawn closer
  // before anything is left out: with ⏮⏮ and ⏭⏭ (2026-11-23) a phone's
  // row of buttons alone, no time at all, was wider than the bar at 320 px
  // from 112.5% and at 360 px at 125%.  With no time shown (the browser's
  // voice), the buttons alone, `off` noting that they were measured so.
  function leftFit(el) {
    el = el || (bar && bar.querySelector('.tleft'));
    if (!bar || !el) return;
    var name = bar.querySelector('.voice span'), where = bar.querySelector('.where');
    var room = function () { return [name.clientWidth, where.clientWidth]; };
    var shown = !el.hidden;
    el.dataset.fit = 'none';
    bar.classList.remove('tight');
    var had = room();
    // Over, where the first button or the last stands outside the bar's
    // padding (the bar's own width, which overflow would show, takes the
    // padding in, and the buttons came to its very edge), or where the name
    // or the reference has less room than with no time at all.
    var over = function () {
      var r = bar.getBoundingClientRect(), cs = getComputedStyle(bar), now = room(),
          a = bar.querySelector('.sprev').getBoundingClientRect(), z = bar.querySelector('.close').getBoundingClientRect();
      return a.left < r.left + parseFloat(cs.borderLeftWidth) + parseFloat(cs.paddingLeft) - 1 ||
             z.right > r.right - parseFloat(cs.borderRightWidth) - parseFloat(cs.paddingRight) + 1 ||
             now[0] < had[0] - 1 || now[1] < had[1] - 1;
    };
    var tries = shown ? [['lcd', false], ['lcd', true], ['plain', true], ['none', true]] : [['off', false], ['off', true]];
    for (var i = 0; i < tries.length; i++) {
      el.dataset.fit = tries[i][0];
      bar.classList.toggle('tight', tries[i][1]);
      if (!i && shown && getComputedStyle(el).display === 'none') return;
      if (!over()) return;
    }
  }
  // The bar's form: two rows, the reference and the voice a line over the
  // buttons (ub.css .player.two), under 34rem always, and above it wherever
  // one row would cut the voice's name or the reference, measured with no
  // time shown (Tigran, 2026-11-21: a small tablet's at the larger text
  // sizes cut "USGNY · Григорий Войнер" to 629 px; a fixed width makes such a
  // band, CLAUDE.md trap 68).  Then the time's room (leftFit).
  var PHONE = window.matchMedia ? matchMedia('(max-width: 34rem)') : null;
  function rows() {
    if (!bar) return;
    var t = bar.querySelector('.tleft'), f = t.dataset.fit;
    var cut = function (e) { return e.scrollWidth > e.clientWidth + 1; };
    bar.classList.remove('two');
    t.dataset.fit = 'none';
    var two = (PHONE && PHONE.matches) || cut(bar.querySelector('.voice span')) || cut(bar.querySelector('.where'));
    if (f) t.dataset.fit = f; else delete t.dataset.fit;
    bar.classList.toggle('two', !!two);
  }
  function fit() { rows(); leftFit(); }
  window.addEventListener('resize', function () { if (bar) fit(); });
  if (document.fonts) document.fonts.addEventListener('loadingdone', function () { if (bar) fit(); });
  // The time left as a watch's screen shows it (Tigran, 2026-11-21: "a nice
  // background 'screen' ... and segmented 'digital' digits"): seven segments
  // to a digit, slanted, those unlit drawn faint; under ten minutes the first
  // digit all unlit, so that the screen keeps its width as the minutes fall.
  // Each segment by its letter, a at the top, then clockwise, g the middle,
  // an attribute and never a class: `.a` is the index's entries, hidden with
  // the index folded on a phone, and every top segment with them (trap 58);
  // Help draws the same (templates/_chrome.html lcd_svg, tests/test_help.py).
  var SEG = { a: '1.25,1 2.25,0 7.75,0 8.75,1 7.75,2 2.25,2', b: '9,1.25 10,2.25 10,7.75 9,8.75 8,7.75 8,2.25',
              c: '9,9.25 10,10.25 10,15.75 9,16.75 8,15.75 8,10.25', d: '1.25,17 2.25,16 7.75,16 8.75,17 7.75,18 2.25,18',
              e: '1,9.25 2,10.25 2,15.75 1,16.75 0,15.75 0,10.25', f: '1,1.25 2,2.25 2,7.75 1,8.75 0,7.75 0,2.25',
              g: '1.25,9 2.25,8 7.75,8 8.75,9 7.75,10 2.25,10' };
  var LIT = ['abcdef', 'bc', 'abdeg', 'abcdg', 'bcfg', 'acdfg', 'acdefg', 'abc', 'abcdefg', 'abcdfg'];
  function lcd(c) {
    var s = /^\d:\d\d$/.test(c) ? ' ' + c : c, x = 2, out = '';
    s.split('').forEach(function (ch) {
      if (ch === ':') {
        out += '<rect class="on" x="' + (x + 1).toFixed(1) + '" y="4.7" width="1.6" height="1.6"/>' +
               '<rect class="on" x="' + (x + 1).toFixed(1) + '" y="11.7" width="1.6" height="1.6"/>';
        x += 3.6;
        return;
      }
      var lit = ch === ' ' ? '' : LIT[+ch];
      out += '<g transform="translate(' + x.toFixed(1) + ' 0)">' + 'abcdefg'.split('').map(function (k) {
        return '<polygon data-s="' + k + '"' + (lit.indexOf(k) >= 0 ? ' class="on"' : '') + ' points="' + SEG[k] + '"/>';
      }).join('') + '</g>';
      x += 12.2;
    });
    var w = (x - 1.8).toFixed(1);
    return '<svg viewBox="0 0 ' + w + ' 18" width="' + w + '" height="18" aria-hidden="true" focusable="false">' +
           '<g transform="skewX(-6)">' + out + '</g></svg>';
  }
  // A press on the page's own controls: what is heard becomes what the page
  // shows, in the page's voice, or with a translation's ▶ in that one, nv
  // (kk its key).
  function start(i, nv, kk) {
    nv = nv || PV;
    kk = kk || pkey;
    // A section on its way is left behind (carryOn).
    trip++;
    carrying = false;
    owe = oweP = 0;
    if (V && V.kind !== nv.kind) { hush(); audio.pause(); }
    // Another section's files, or another voice's: they are numbered afresh.
    if (!same(D, P) || key !== kk) file = -1;
    if (V && V.tr && !nv.tr && window.ubTrRead) window.ubTrRead(null);
    D = P; V = nv; key = kk;
    unmark();
    go(i);
  }
  // A translation's ▶, wherever the translation stands on the page: it reads
  // that translation from that paragraph, from the heading at the section's
  // first, as the English's does: in its recording, where it has one, else
  // in the browser's voice (`trKey`), and none where it has neither.  A
  // paragraph the voice does not read gives way to the next it does.
  // `line` is the translation's first line there; null where there is no ▶.
  function trButton(t, line) {
    var x = TRS[t];
    if (!P || !P.tr || !line || !x || !P.tr[t]) return null;
    if (!synth && !recsOf(P, t).length) return null;
    var ref = line.dataset.ref;
    var b = button('playp', T.tr('Listen to {l} from {r}', { l: T.html(x.label), r: ref }), 'play');
    b.addEventListener('click', function () {
      var kk = trKey(P, t), nv = voiceOf(P, kk), at = P.ids.indexOf(ref);
      // A reading not yet cut at the paragraph starts its section.
      var i = at > 0 && nv.by === 'paragraph' ? -1 : 0;
      for (var j = at; i < 0 && j < P.ids.length; j++)
        for (var q = 0; q < nv.segs.length; q++)
          if (nv.segs[q][0] === P.ids[j]) { i = q; break; }
      if (i >= 0) start(i, nv, kk);
    });
    return b;
  }
  // The first texts' buttons with a time (trPlay), and the folds' (foldPlay),
  // said again at another speed.
  var trTimes = [];
  // A text's ▶ at its paragraph, given the time it takes to hear, as the
  // English's ▶ has it, where a recording reads it: the English's in the
  // page's voice (t 'up'), a translation's in its own (Григорий Войнер's of
  // USGNY); drawn by the stylesheet from the attribute.
  function timed(b, t, ref) {
    var kk = t === 'up' ? pkey : trKey(P, t), ms = 0;
    var nv = t === 'up' ? (PV && PV.kind !== 'browser' ? PV : null) : RECS[kk] ? voiceOf(P, kk) : null;
    if (nv && nv.segs) nv.segs.forEach(function (s) { if (s[0] === ref) ms += (s[3] - s[2]) || 0; });
    if (ms > 0) { b.dataset.ms = ms; b.dataset.t = clock(ms); trTimes.push(b); }
  }
  // In Compare, in each of its cells (ub.js 'ub:cmp').  And where a
  // translation is a paragraph's first text, set where the English stood
  // (ub.js ftxPut; 2026-11-20), under its reference, as the English's is.
  // In each column since 2026-11-20 in the stack at its paragraph's start,
  // with its time, as the first column's (ub.js trLines); in the gap before
  // the cell where it has none.
  function trPlay(root) {
    Array.prototype.forEach.call(root.querySelectorAll('.rc[data-k]'), function (rc) {
      if (rc.querySelector('p.rt > .stk')) return;
      var b = !rc.querySelector(':scope > .playp') && trButton(rc.dataset.k, rc.querySelector('p.rt[data-ref]'));
      if (b) rc.appendChild(b);          // last: .who:first-child keeps its place (ub.css)
    });
    Array.prototype.forEach.call(root.querySelectorAll('p.t.rt[data-k][id], .rc[data-k] p.t.rt[data-ref]'), function (q) {
      var stk = q.querySelector(':scope > .stk'), num = stk && stk.querySelector(':scope > .num'),
          b = stk && !stk.querySelector(':scope > .playp') && trButton(q.dataset.k, q);
      if (!b) return;
      timed(b, q.dataset.k, q.dataset.ref);
      stk.insertBefore(b, num ? num.nextSibling : stk.firstChild);
    });
  }
  document.addEventListener('ub:cmp', function (ev) { trPlay(ev.detail); });
  // And in the fold under a paragraph, each time it is drawn (ub.js trDraw,
  // 'ub:trfold'; Tigran, 2026-11-13: "On the phone there is no play triangle
  // at all, except against English text", the fold being how a phone shows a
  // translation, and the columns alone having had one): at the start of each
  // line that names one translation (`data-play`), its tabs' row, or its own
  // name where all are shown or one alone is ticked.  A fold open before this
  // script ran, a search's hit's, has its own now.
  // The English is folded too, where another text is a paragraph's first
  // (2026-11-20): its ▶ there reads it in its own voice, from that paragraph.
  // With its time beside it, as a column's has (Tigran, 2026-11-21: "since we
  // take a whole line for that triangle and USGNY anyway, why not show next
  // to the triangle the duration of the current paragraph").
  function foldPlay(panel) {
    Array.prototype.forEach.call(panel.querySelectorAll('[data-play]'), function (at) {
      var t = at.dataset.play, line = panel.querySelector('p.rt[data-k="' + t + '"][data-ref]');
      var b = !at.querySelector(':scope > .playp') && (t === 'up' ? enButton(line) : trButton(t, line));
      if (!b) return;
      timed(b, t, line.dataset.ref);
      at.insertBefore(b, at.firstChild);
    });
  }
  // The English's ▶ where it stands in a fold: in the page's voice, the
  // English's, from the paragraph `line` is of, or the next it reads.
  function enButton(line) {
    if (!P || !PV || !line) return null;
    var ref = line.dataset.ref;
    var b = button('playp', T.tr('Listen from {r}', { r: ref }), 'play');
    b.addEventListener('click', function () {
      var at = P.ids.indexOf(ref), i = at > 0 && PV.by === 'paragraph' ? -1 : 0;
      for (var j = at; i < 0 && j < P.ids.length; j++)
        for (var q = 0; q < PV.segs.length; q++)
          if (PV.segs[q][0] === P.ids[j]) { i = q; break; }
      if (i >= 0) start(i, PV, pkey);
    });
    return b;
  }
  document.addEventListener('ub:trfold', function (ev) { foldPlay(ev.detail); });
  Array.prototype.forEach.call(document.querySelectorAll('.tf .tr'), foldPlay);
  // And what ub.js drew before this script ran, columns or a first text.
  trPlay(document);

  // ---- the bar ---------------------------------------------------------------
  var voiceMenu = null;
  function makeBar() {
    // Chrome on Android names its voices only a moment after a page first asks
    // for them, and with a recording playing nothing has: ask now, so that the
    // list of voices has them by the time it is opened (voiceschanged, below).
    if (synth) synth.getVoices();
    shuts = [];
    bar = document.createElement('div');
    bar.className = 'player' + (PHONE && PHONE.matches ? ' two' : '');   // a phone's from the first frame (rows)
    bar.setAttribute('role', 'region');
    T.attr(bar, 'aria-label', 'Listening');
    var prev = button('prev', T.k('Back to the start of this paragraph (twice: the one before)'), 'prev');
    T.attr(prev, 'title', 'Back to the start of this paragraph (twice: the one before)');
    var tog = button('toggle', T.k('Play'), 'play');
    var nxt = button('next', T.k('Next paragraph'), 'next');
    // And a section at a time, around the paragraph's (Tigran, 2026-11-23),
    // the same press with Whole paper on or off (secBack, secNext).
    var sprev = button('sprev', T.k('Back to the start of this section (twice: the one before)'), 'sprev');
    T.attr(sprev, 'title', 'Back to the start of this section (twice: the one before)');
    var snxt = button('snext', T.k('Next section'), 'snext');
    T.attr(snxt, 'title', 'Next section');
    // What is being read, and by whom.  A tap on the reference brings its
    // paragraph into view.
    var where = document.createElement('span');
    where.className = 'where';
    var at = document.createElement('button');
    at.type = 'button';
    at.className = 'at';
    T.attr(at, 'title', 'Show this paragraph');
    at.addEventListener('click', function () { toReading(true); });
    var who = document.createElement('span');
    who.className = 'who';
    where.appendChild(at);
    where.appendChild(who);
    // With the voice beside it, after a dot; on a phone, under it (ub.css).
    var mid = document.createElement('span');
    mid.className = 'mid';
    mid.appendChild(where);
    mid.appendChild(voiceMenu = voices());
    var spd = speeds();
    var on = document.createElement('a');
    on.className = 'onward';
    on.hidden = true;
    // A tap on "Next" brings the section in here too; the link remains for a
    // new tab, where #listen starts it.
    on.addEventListener('click', function (ev) {
      if (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.button) return;
      ev.preventDefault();
      carryOn(true);
    });
    var x = button('close', T.k('Stop and close'), 'close');
    prev.addEventListener('click', back);
    nxt.addEventListener('click', forward);
    sprev.addEventListener('click', secBack);
    snxt.addEventListener('click', secNext);
    tog.addEventListener('click', toggle);
    x.addEventListener('click', close);
    // The time left in what is heard, before the speed: shown on a phone,
    // whose bar has a row of buttons with room to spare (ub.css).
    var left = document.createElement('span');
    left.className = 'tleft';
    left.hidden = true;
    [sprev, prev, tog, nxt, snxt, mid, keepButton(), left, spd, on, x].forEach(function (e) { bar.appendChild(e); });
    document.body.appendChild(bar);
    document.body.classList.add('listening');
    drawKeep();
  }
  // ---- keeping the paper's recording offline ----------------------------------
  // A ↓ after the voice, for a recording only, never the browser's voice: the
  // paper being heard, to keep, downloading or kept, as its row in Settings'
  // Offline tab shows it, with the same four states and the same tap
  // (offline.js, window.ubOfflineUI.rec; Tigran, 2026-11-04).  Where Work
  // offline can run at all; its state is the worker's word, which offline.js
  // hands on (ub:audio).  With no copy kept yet, the copy comes first, and
  // offline.js with it, loaded as the Offline tab loads it (ub.js, ub:offtab).
  var KEEP_ICONS = {
    none: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3v7.5M4.5 7.5L8 11l3.5-3.5M3.5 13.5h9"/></svg>',
    busy: '<svg viewBox="0 0 16 16" aria-hidden="true"><path class="f" d="M5 5h6v6H5z"/></svg>',
    kept: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 6-6.5"/></svg>'
  };
  KEEP_ICONS.some = KEEP_ICONS.none;
  var recState = null;
  document.addEventListener('ub:audio', function (ev) { recState = ev.detail; drawKeep(); });
  function keepButton() {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'keep';
    b.dataset.st = 'none';
    b.hidden = true;
    b.addEventListener('click', keepTap);
    return b;
  }
  function drawKeep() {
    var b = bar && bar.querySelector('.keep');
    if (!b) return;
    var can = !!(V && D && V.kind !== 'browser' && 'serviceWorker' in navigator && window.isSecureContext);
    b.hidden = !can;
    if (!can) return;
    var n = D.paper, v = (recState && recState.voices && recState.voices[key]) || { kept: [], partial: {}, bytes: 0 };
    var queued = ((recState && recState.queue) || []).some(function (q) { return q.v === key && q.n === n; });
    var busy = recState && recState.busy && recState.busy.v === key && recState.busy.n === n ? recState.busy : null;
    var st = v.kept.indexOf(n) >= 0 ? 'kept' : queued ? 'busy' : v.partial[n] ? 'some' : 'none';
    b.dataset.st = st;
    if (b.dataset.icon !== st) { b.dataset.icon = st; b.innerHTML = KEEP_ICONS[st]; }
    b.style.setProperty('--p', busy && busy.total ? (busy.done / busy.total).toFixed(3) : '0');
    // Kept, the ✓ is a sign and no more: letting go is Settings' alone, which
    // asks first (Tigran, 2026-11-04, after a tap here deleted a paper).
    b.disabled = st === 'kept';
    // On the queue with no file of it under way yet, there is nothing to count.
    var words = st === 'busy' ? (busy ? T.k('Downloading: {a} of {b}; tap to stop') : T.k('Downloading…'))
              : st === 'kept' ? T.k('This paper\u2019s recording is kept offline')
              : st === 'some' ? T.k('This paper\u2019s recording is kept in part; tap to keep the rest')
              : T.k('Keep this paper\u2019s recording offline');
    var p = busy ? { a: T.tr('{x} MB', { x: Math.round(busy.done / 1e6) }), b: T.tr('{x} MB', { x: Math.round(busy.total / 1e6) }) } : {};
    T.attr(b, 'title', words, p);
    T.attr(b, 'aria-label', words, p);
  }
  function keepTap(ev) {
    ev.preventDefault();
    var b = ev.currentTarget, st = b.dataset.st, paper = D && D.paper, kk = key, tries = 0;
    if (paper === undefined || paper === null || st === 'kept') return;
    var go = function () { window.ubOfflineUI.rec(st, kk, paper); };
    if (window.ubOfflineUI && window.ubOfflineUI.rec) return go();
    document.dispatchEvent(new Event('ub:offtab'));
    var wait = setInterval(function () {
      if (window.ubOfflineUI && window.ubOfflineUI.rec) { clearInterval(wait); go(); }
      else if (++tries > 50) clearInterval(wait);
    }, 100);
  }
  // A button in the bar and the list a tap on it opens above the bar: the
  // speed, the voice.  entries() is asked each time it opens, so that what it
  // lists and which is checked are current: [{html, on, pick, note}, ...], each
  // its words as HTML (T()), with {group}, a key, for a heading over the
  // entries after it.  `label` a key.
  function dropup(boxCls, btnCls, menuCls, label, entries) {
    var box = document.createElement('span');
    box.className = boxCls;
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = btnCls;
    T.attr(btn, 'aria-label', label);
    btn.setAttribute('aria-haspopup', 'menu');
    btn.setAttribute('aria-expanded', 'false');
    var menu = document.createElement('div');
    menu.className = menuCls;
    menu.setAttribute('role', 'menu');
    T.attr(menu, 'aria-label', label);
    menu.hidden = true;
    var items = [];
    // The entries, drawn afresh; the index of the one checked.
    function fill() {
      menu.textContent = '';
      items = [];
      var into = menu, at = 0;
      entries().forEach(function (e) {
        if (e.group) {
          into = menu.appendChild(document.createElement('div'));
          into.setAttribute('role', 'group');
          T.attr(into, 'aria-label', e.group);
          var h = into.appendChild(document.createElement('div'));
          h.className = 'group';
          h.setAttribute('aria-hidden', 'true');
          h.innerHTML = T(e.group);
          return;
        }
        var b = into.appendChild(document.createElement('button'));
        b.type = 'button';
        b.setAttribute('role', 'menuitemradio');
        b.setAttribute('aria-checked', String(!!e.on));
        b.innerHTML = e.html;
        if (e.note) b.appendChild(document.createElement('small')).innerHTML = e.note;
        b.addEventListener('click', function () {
          shut(true);
          e.pick();
        });
        if (e.on) at = items.length;
        items.push(b);
      });
      return at;
    }
    function open() {
      var at = fill();
      menu.hidden = false;
      btn.setAttribute('aria-expanded', 'true');
      if (items.length) items[at].focus();
      document.addEventListener('pointerdown', away, true);
    }
    // Drawn again while open: the browser's voices can arrive after it opened.
    box.refill = function () {
      if (menu.hidden) return;
      var had = menu.contains(document.activeElement), at = fill();
      if (had && items.length) items[at].focus();
    };
    // Closed by a choice, a second tap on its button, Escape, or a tap elsewhere.
    function shut(refocus) {
      if (menu.hidden) return;
      menu.hidden = true;
      btn.setAttribute('aria-expanded', 'false');
      document.removeEventListener('pointerdown', away, true);
      if (refocus) btn.focus();
    }
    function away(ev) { if (!box.contains(ev.target)) shut(false); }
    btn.addEventListener('click', function () { if (menu.hidden) open(); else shut(true); });
    shuts.push(shut);
    menu.addEventListener('keydown', function (ev) {
      var i = items.indexOf(document.activeElement);
      if (ev.key === 'Escape') { ev.preventDefault(); shut(true); }
      else if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
        ev.preventDefault();
        items[(i + (ev.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length].focus();
      } else if (ev.key === 'Tab') shut(false);
    });
    box.appendChild(btn);
    box.appendChild(menu);
    return box;
  }
  function speeds() {
    return dropup('ratebox', 'rate', 'speeds', T.k('Speed'), function () {
      var now = rate();
      return RATES.map(function (r) {
        return { html: T('{r}×', { r: T.dec(r) }), on: r === now, pick: function () { S.set('rate', r); } };
      });
    });
  }
  // The voices the section being heard can be read in, as Settings lists
  // them: under each text, the English first, its recording and then each of
  // the browser's voices in its language by name, the one it speaks with
  // checked (Tigran, 2026-10-18, each of the browser's under its own).  Until
  // 2026-11-13 the English text's recordings stood alone at the top and the
  // browser's English voices under a heading, "Your browser's voice", where
  // a translation's recording stood with its voices (Tigran: "it separates
  // Merritt Horn from the browser's voices"); they are one list now, under
  // "English text" where a translation's follows, and under nothing where the
  // English is all there is.  "Your browser's voice" is an entry only until
  // the browser has listed any voice, for them all, as in Settings.
  function voices() {
    var box = dropup('voicebox', 'voice', 'voices', T.k('Voice'), function () {
      var en = [], tr = [];
      for (var kk in D.voices) (function (kk, v) {
        if (v.tr) return;
        en.push({ html: T(word(v.label)), on: key === kk, pick: function () { S.set('voice', kk); hear(kk); },
                  note: v.credit ? T(word(v.credit)) : v.kind === 'synthetic' ? T('an AI voice') : '' });
      })(kk, D.voices[kk]);
      var all = synth ? S.usable() : [], cur = key === 'browser' && S.voice();
      function browser() { S.set('voice', 'browser'); hear('browser'); }
      if (synth && !all.length)
        en.push({ html: T('Your browser’s voice'), on: key === 'browser', pick: browser });
      all.forEach(function (v) {
        en.push({ html: T.esc(v.name), on: !!cur && cur.name === v.name,
                  pick: function () { S.set('bvoice', v.name); browser(); } });
      });
      // Each text shown that the section has (Tigran, 2026-11-20: "the voice
      // list should follow the Texts"), the English first where it is shown
      // ("In the list of voices English should be the first"), then the
      // translations by language, and within one by short name ("in some
      // canonical (alphabetical by label?) order, not necessarily matching
      // the 'show' order", "but grouped by language!"), as Settings'
      // Listening has them: a translation's recording first, where it has
      // one, then the browser's voices in its language; none of those, where
      // the browser has listed voices and none of them in it.  A browser that
      // cannot speak has the recordings.
      var listed = synth ? synth.getVoices().length : 0, out = [], groups = 0,
          order = textsShown().sort(function (a, b) {
            if (a === 'up' || b === 'up') return (b === 'up') - (a === 'up');
            var x = TRS[a], y = TRS[b];
            return x.lang < y.lang ? -1 : x.lang > y.lang ? 1 : x.label.localeCompare(y.label, 'en');
          });
      order.forEach(function (t) {
        if (t === 'up') {
          if (en.length) { out.push({ group: T.k('English text') }); groups++; }
          out = out.concat(en);
          return;
        }
        tr = [];
        var x = TRS[t], kk = 'browser:' + t, them = synth ? S.usable(x.lang) : [];
        var now = key === kk && S.voice(x.lang, t), recs = D.tr && D.tr[t] ? recsOf(D, t) : [];
        function pick() { hear(kk); }
        if (!D.tr || !D.tr[t]) return;
        if (!recs.length && (!synth || (listed && !them.length))) return;
        tr.push({ group: T.tr('{a} · {b}', { a: T.html(x.label), b: x.language }) });
        groups++;
        recs.forEach(function (r) {
          tr.push({ html: T(word(r.label)), on: key === r.key,
                    pick: function () { S.setTrVoice(t, ''); hear(r.key); } });
        });
        if (synth && !them.length && !listed)
          tr.push({ html: T('Your browser’s voice'), on: key === kk,
                    pick: function () { if (recs.length) S.setTrVoice(t, 'browser'); pick(); } });
        them.forEach(function (v) {
          tr.push({ html: T.esc(v.name), on: !!now && now.name === v.name,
                    pick: function () { S.setTrVoice(t, v.name); pick(); } });
        });
        out = out.concat(tr);
      });
      // The English alone has no heading over its voices, as before.
      return groups === 1 && out[0] && out[0].group && order[0] === 'up' && en.length ? out.slice(1) : out;
    });
    // The name in a span of its own, which a long one runs out of (ub.css).
    box.firstChild.appendChild(document.createElement('span'));
    return box;
  }
  // The heading or paragraph being read, if this page has it.  A reference is
  // unique in the book, so on another page paras[ref] is simply not there.
  function reading() {
    var s = k >= 0 ? V.segs[k] : null;
    return !s ? null : isHead(s[0]) ? headOf(s[0]) : paras[s[0]] || null;
  }
  // A message in the bar in place of what is being read, until something is
  // played again, as HTML (T()).  Kept, not only written: a recording that cannot be loaded
  // fires its error, then rejects play(), whose catch renders the bar, and the
  // message went with it.
  var trouble = null;
  function tell(msg) {
    trouble = msg;
    if (!bar) return;
    bar.querySelector('.at').hidden = true;
    bar.querySelector('.who').innerHTML = msg;
  }
  function render() {
    if (!bar || carrying) return;
    var tog = bar.querySelector('.toggle'), paused = !playing();
    tog.replaceChild(icon(paused ? 'play' : 'pause'), tog.firstChild);
    T.attr(tog, 'aria-label', paused ? T.k('Play') : T.k('Pause'));
    bar.querySelector('.rate').innerHTML = T('{r}×', { r: T.dec(rate()) });
    var s = k >= 0 ? V.segs[k] : null, at = bar.querySelector('.at');
    at.hidden = !s;
    if (s) at.textContent = s[0] || D.paper + ':' + D.section;
    bar.querySelector('.who').innerHTML = s ? '' : D.whole ? T('End of the paper') : T('End of the section');
    bar.querySelector('.voice span').innerHTML = T(vname());
    // The name and the reference as they now stand: changed, the time's
    // room is measured again (leftFit, by drawLeft below).
    var tl = bar.querySelector('.tleft'), sig = bar.querySelector('.mid').textContent;
    if (tl.dataset.sig !== sig) { tl.dataset.sig = sig; rows(); delete tl.dataset.fit; }
    // ⏭⏭ with no section after this one, at the book's end.
    var st = V ? secStarts() : [];
    bar.querySelector('.snext').disabled = !D.next && !(k >= 0 && secHere(st) + 1 < st.length);
    var on = bar.querySelector('.onward');
    on.hidden = !(k < 0 && D.next);
    // The next section's name, as app.py makes it in each language.
    if (D.next) {
      on.href = D.next.href + '#listen';
      on.innerHTML = T('Next: {l} ›', { l: { en: T.esc(D.next.label), ru: T.esc(D.next.label_ru || D.next.label) } });
    }
    if (trouble) {
      at.hidden = true;
      bar.querySelector('.who').innerHTML = trouble;
    }
    drawKeep();
    drawLeft();
    if ('mediaSession' in navigator) navigator.mediaSession.playbackState = paused ? 'paused' : 'playing';
  }

  // ---- playing ---------------------------------------------------------------
  // Segment i, played -- or with `quiet`, made ready, for play() to start;
  // `wasQuiet` which it was, for the MP3 tried after a compact copy failed.
  var wasQuiet = false;
  function go(i, quiet) {
    // Nothing of the section being left while the next one comes (carryOn):
    // ⏵ or ⏮ pressed then would start it again.
    if (!V || carrying || i < 0 || i >= V.segs.length) return;
    trouble = null;
    if (!bar) {
      makeBar();
      // The paragraph the page was opened at has served its purpose: from now
      // on the mark is what is being read.
      Array.prototype.forEach.call(document.querySelectorAll('p.t.hit, .rc p.rt.hit'),
                                   function (p) { p.classList.remove('hit'); });
    }
    k = i;
    if (V.kind === 'browser') {
      mark();
      meta();
      // The last paragraph, with the next section to come: fetch it now.
      if (i === V.segs.length - 1 && S.get().onward) fetchNext();
      if (!quiet) return speakFrom(0);
      said.n = 0;
      return render();
    }
    // Tried even where the browser says it is offline, which Chrome can say
    // with the network working (2026-10-27): offline indeed, the recording
    // fails at once, and the error below says it needs a connection.
    var s = V.segs[i], t = s[2] / 1000;
    if (file !== s[1]) {
      file = s[1];
      audio.src = srcOf(V, file);
      audio.preload = 'auto';
    }
    wasQuiet = !!quiet;
    audio.defaultPlaybackRate = audio.playbackRate = rate();
    // Before the metadata is in, currentTime cannot be set everywhere; seek
    // once it arrives.
    if (audio.readyState >= 1) audio.currentTime = t;
    else audio.addEventListener('loadedmetadata', function f() {
      audio.removeEventListener('loadedmetadata', f);
      audio.currentTime = t;
    });
    mark();
    meta();
    var p = quiet ? null : audio.play();
    if (p && p.catch) p.catch(render);   // autoplay refused: the bar waits for a tap
    render();
  }
  function playing() { return V && V.kind === 'browser' ? said.on : !audio.paused; }
  function play() {
    if (k < 0) return go(0);
    if (V.kind === 'browser') { if (!said.on) speakFrom(said.n); } else audio.play();
  }
  function pause() { if (V && V.kind === 'browser') hush(); else audio.pause(); }
  function toggle() { if (k >= 0 && playing()) pause(); else play(); }
  // Once: this paragraph again, from its beginning, wherever in it the reading
  // is.  Twice in quick succession: the one before -- and each further quick
  // press one more.  Timed here, since a double tap is not reliably a dblclick
  // on a touch screen.
  // Before the first thing heard here, a paper's title on the whole paper's
  // page or a section's on a section's, the one before is the last paragraph
  // of the page before, brought in as ⏮⏮ brings it (Tigran, 2026-11-23:
  // "when it reads the title of a paper and I double-tap the paragraph I
  // expect it to go back to the last paragraph of the previous paper"); a
  // press made while it comes is counted (`oweP`, settle), back less one.
  var lastBack = 0;
  function back() {
    var now = Date.now(), again = now - lastBack < 400;
    lastBack = now;
    if (!V) return;
    if (carrying) { if (again) oweP--; return; }
    if (k < 0) return go(V.segs.length - 1);
    if (again) paraBack(); else go(k);
  }
  // The paragraph before the one being heard, here or on the page before.
  // False where there is none, at 0:0.
  function paraBack() {
    if (k > 0) { go(k - 1); return true; }
    if (!D.prev) return false;
    carryOn(true, true, true);
    return true;
  }
  // Ten seconds either way from the headphones; a sentence, for the browser's voice.
  function skip(d) {
    if (V && V.kind === 'browser') {
      if (k >= 0) speakFrom(Math.max(0, Math.min(said.n + d, said.parts.length - 1)));
    } else audio.currentTime = Math.max(0, audio.currentTime + 10 * d);
  }
  // The next paragraph; after the last here, the next page's first thing
  // heard, its title, brought in as "Next" brings it, and at the end of a
  // section the same (Tigran, 2026-11-23: "likewise the next paragraph
  // button when reading the last paragraph of a paper should cross into the
  // next paper").
  function forward() {
    if (!V) return;
    if (carrying) { oweP++; return; }
    paraOn();
  }
  function paraOn() {
    if (k >= 0 && k + 1 < V.segs.length) { go(k + 1); return true; }
    if (!D.next) return false;
    carryOn(true);
    return true;
  }
  // ---- a section at a time -----------------------------------------------------
  // ⏮⏮ and ⏭⏭, around ⏮ and ⏭ (Tigran, 2026-11-23: "single tap or click on
  // the left one should seek to the start of the current section, while the
  // double-click or double-tap on it should seek to the start of the previous
  // section"), the same press with Whole paper on or off.  On a section's
  // page the queue is that section, and its neighbours are brought into the
  // page as "Next" brings the next (carryOn); on the whole paper's page each
  // section is a stretch of the queue, and the papers before and after are
  // brought in at its ends.  A section starts at its first segment, its
  // spoken heading where the voice has one.
  // The section segment i is in: a paragraph's address to its dot, a
  // heading's its own on the whole paper's page, "15:3", and on a section's,
  // where it is null, that section.
  function secAt(i) { var r = V.segs[i][0]; return r ? r.split('.')[0] : D.paper + ':' + D.section; }
  // The first segment of each section the voice reads here, in order.
  function secStarts() {
    var out = [];
    for (var i = 0; i < V.segs.length; i++) if (!i || secAt(i) !== secAt(i - 1)) out.push(i);
    return out;
  }
  // Which of them holds the segment being heard; at the end, the last.
  function secHere(st) {
    var j = st.length - 1;
    while (k >= 0 && j > 0 && st[j] > k) j--;
    return j;
  }
  // Once: this section again, from its start.  Twice in quick succession:
  // the one before, and each further quick press one more, as ⏮ goes.
  var lastSec = 0;
  function secBack() {
    var now = Date.now(), again = now - lastSec < 400;
    lastSec = now;
    if (!V) return;
    if (carrying) { if (again) owe--; return; }
    if (again) return void secStep(-1);
    var st = secStarts();
    go(st[secHere(st)]);
  }
  function secNext() {
    if (!V) return;
    if (carrying) { owe++; return; }
    secStep(1);
  }
  // One section on (d 1) or back (-1) from the one being heard: in the queue,
  // or the next or the previous page's.  At the end of the section the one
  // after it is the next.  False where there is none.
  function secStep(d) {
    var st = secStarts(), j = secHere(st) + d;
    if (j >= 0 && j < st.length) { go(st[j]); return true; }
    if (!(d < 0 ? D.prev : D.next)) return false;
    carryOn(true, d < 0);
    return true;
  }
  // The presses made while a section was being fetched, taken one at a time
  // once it is in: a third quick ⏮⏮ across a page goes one more back, as it
  // does within the whole paper; and ⏮'s and ⏭'s (`oweP`) first.
  // Each until they are spent or one fetches another page, whose landing
  // takes the rest: left over, they would be taken at some later carry.
  function settle() {
    while ((oweP || owe) && !carrying) {
      var d;
      if (oweP) {
        d = oweP < 0 ? -1 : 1;
        oweP -= d;
        if (!(d < 0 ? paraBack() : paraOn())) oweP = 0;
      } else {
        d = owe < 0 ? -1 : 1;
        owe -= d;
        if (!secStep(d)) owe = 0;
      }
    }
  }
  function finish() {
    owe = oweP = 0;
    k = -1;
    mark();
    render();
  }
  // The end of the section: stop, or carry on if Settings says so.
  function done() {
    if (S.get().onward && D.next) carryOn(); else finish();
  }

  // ---- on into the next section, in this page --------------------------------
  // Or back into the previous one, by ⏮⏮ (`back`; 2026-11-23): D.prev, the
  // section before, across a paper's edge, or on the whole paper's page the
  // paper before, whole (app.py read, paper_page).
  var pending = null;                // {href, html}: the next section's page, coming
  // A page fetched for listening: the next, kept in `pending` as it is
  // fetched ahead, or another, fetched as it is asked for.  X-UB-Fetch tells
  // the visit counter a page fetched from one loaded.
  function fetchPage(to) {
    if (pending && pending.href === to.href) return pending.html;
    var html = fetch(to.href, { credentials: 'same-origin', headers: { 'X-UB-Fetch': 'next' } }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.text();
    });
    html.catch(function () {});
    // The browser's voice's words for it, a section's; a whole paper's are
    // asked for section by section as it is read (spoken).
    if (V && V.kind === 'browser' && to.href.indexOf(':') >= 0) words(to.href, V.tr);
    return html;
  }
  function fetchNext() {
    var to = D.next;
    if (!to) return null;
    if (!pending || pending.href !== to.href) pending = { href: to.href, html: fetchPage(to) };
    return pending.html;
  }
  // `tapped`: "Next", or ⏭⏭ or ⏮⏮, which go on into a section a translation
  // being read has none of, where carrying on by itself stops (Tigran,
  // 2026-10-27).  While the page comes, `carrying`: the bar stays as it was
  // (render), and the section buttons' presses are counted (`owe`, settle).
  // `trip` numbers each: × or a ▶ in the page while one comes leaves it
  // behind (close, start), and what it brings is then dropped.
  var carrying = false, owe = 0, oweP = 0, trip = 0;
  // `last`: from the page's last paragraph, ⏮ pressed twice before its first.
  function carryOn(tapped, back, last) {
    var to = back ? D.prev : D.next;
    if (!to) return finish();
    if (carrying) return;
    carrying = true;
    var mine = ++trip;
    // What is heard stops: a section button is pressed in the middle of one.
    hush();
    audio.pause();
    k = -1;                            // nothing more to hear here
    (back ? fetchPage(to) : fetchNext()).then(function (html) {
      if (mine !== trip) return;
      carrying = false;
      var doc = new DOMParser().parseFromString(html, 'text/html');
      var json = doc.getElementById('ub-audio');
      if (!doc.querySelector('main.reader') || !json) throw new Error('not a section page');
      if (!tapped && V && V.tr && !doc.querySelector('.tf[data-has~="' + V.tr + '"]')) {
        finish();
        return tell(T('The next section is not in {l}.', { l: T.html(TRS[V.tr].label) }));
      }
      if (!back) pending = null;
      // The new section's files are numbered from 0 again: forget the old one.
      file = -1;
      // A translation goes on where the next section has it; else the English.
      // In the voice Settings asks for there (`trKey`): a recording lacks a
      // section now and then (Войнер's has no 19:0), which the browser's
      // voice then reads, and the recording goes on from the one after.
      var t = trOf(key), kk = null, here = same(P, D);
      if (here) {
        // The page shows the section that has ended: the next one takes its place.
        push(to.href);
        swap(doc);
        scrollTo(0, 0);
        D = P;
        kk = t && D.tr[t] ? trKey(D, t) : null;
        // Never into a text the reader has hidden: the English, where the
        // section has not the translation and a tap on Next asked for it.
        if (!kk && t && textsShown().indexOf('up') < 0) { finish(); return tell(T('The next section is not in {l}.', { l: T.html(TRS[t].label) })); }
        if (kk) { key = kk; V = voiceOf(D, kk); } else { V = PV; key = pkey; }
      } else {
        // The reader is elsewhere: what is heard moves on, and the page stays.
        D = JSON.parse(json.textContent);
        D.ids = ids(doc);
        D.tr = trIds(doc);
        if (t && !D.tr[t] && textsShown().indexOf('up') < 0) { finish(); return tell(T('The next section is not in {l}.', { l: T.html(TRS[t].label) })); }
        key = t && D.tr[t] ? trKey(D, t) : choose(D);
        V = voiceOf(D, key);
      }
      // With no recording of the section and no voice of the browser's to
      // read it, the next section is tried: nothing here can be heard.
      if (V && V.kind === 'browser' && !synth) { (back ? D.prev : D.next) ? carryOn(tapped, back, last) : finish(); return; }
      if (!V) return finish();
      // Back into a whole paper, from its last section's start, or from the
      // page's last paragraph, brought into view where the page is the one
      // heard.
      var st = back ? secStarts() : [0], i = last ? V.segs.length - 1 : st[st.length - 1];
      go(i);
      if (here && i > 0) toReading(true);
      settle();
    }).catch(function () {
      if (mine !== trip) return;
      // Offline, or the page changed shape: the link still works.
      carrying = false;
      if (!back) pending = null;
      finish();
    });
  }

  // ---- moving about while listening -------------------------------------------
  // Leaving the page would stop the reading, so while the bar is open and Follow
  // along is off, the site's own pages are fetched and swapped in instead
  // (every page has one <main>).  With Follow along on, a link loads its page
  // as ever, and playing stops.  Anything that goes wrong falls back to that.
  function addr(path, search) { return path + search; }
  var moved = false, visiting = 0, shown = addr(location.pathname, location.search);
  function roaming() { return !!bar && !S.get().follow; }
  // The address for what is now to be shown.  The page being left keeps its
  // scroll position, for Back.
  function push(url) {
    history.replaceState({ y: scrollY }, '');
    history.pushState(null, '', url);
    history.scrollRestoration = 'manual';
    moved = true;
    shown = addr(location.pathname, location.search);
  }
  // Leaving the page, its entry's scroll is the browser's again: a reload, or
  // Back to it after the page cache has let it go, puts back its place.  The
  // manual push() sets stayed on the entry, and the page opened at its top;
  // ub.js reset it with Compare's code until 2026-11-08 (review of 2026-11-09).
  addEventListener('pagehide', function () { history.scrollRestoration = 'auto'; });
  function swap(doc) {
    document.querySelector('main').replaceWith(document.adoptNode(doc.querySelector('main')));
    // The tab's title, its element whole, with its Russian (base.html), and in
    // the reader's language (ubLang).
    var nt = doc.querySelector('title'), ot = document.querySelector('title');
    if (nt && ot) ot.replaceWith(document.adoptNode(nt));
    else document.title = doc.title;
    if (window.ubTitle) window.ubTitle();
    var q = document.querySelector('.find input'), nq = doc.querySelector('.find input');
    if (q && nq) q.value = nq.value;
    var json = doc.getElementById('ub-audio');
    P = json ? JSON.parse(json.textContent) : null;
    if (json) data.textContent = json.textContent;
    scan();
    marked = line = null;
    build();
    mark();
    document.dispatchEvent(new CustomEvent('ub:swap'));   // ub.js: the rail's place
  }
  // Show url in this page: pushed as a new address, or (from Back) restored to y.
  // `then` runs once it is in.
  function visit(url, isNew, y, then) {
    // In the reader's unit (base.html ubUnit): the rail's /101 is its first
    // section's page to one reader and the whole paper's to another.  It
    // takes the path and the hash alone, so the query, a search's, is put
    // back after: until 2026-11-06 it was lost, and a search typed while
    // listening with Follow along off showed the search page empty.
    var u = new URL(url, location.href), at = u.pathname + u.hash;
    if (window.ubUnit) at = window.ubUnit(at);
    u = new URL(at.replace(/#.*$/, '') + u.search + at.replace(/^[^#]*/, ''), location.href);
    url = u.href;
    var n = ++visiting, hash = u.hash;
    fetch(url, { credentials: 'same-origin', headers: { 'X-UB-Fetch': 'swap' } }).then(function (r) {
      if (!/text\/html/.test(r.headers.get('content-type') || '')) throw new Error('not a page');
      return r.text().then(function (html) { return { url: r.url || url, html: html }; });
    }).then(function (got) {
      if (n !== visiting) return;      // overtaken by a later one
      var doc = new DOMParser().parseFromString(got.html, 'text/html');
      if (!doc.querySelector('main')) throw new Error('not a page');
      // A redirect (a citation searched for) lands at its real address.
      if (isNew) push(got.url.split('#')[0] + hash);
      else shown = addr(location.pathname, location.search);
      swap(doc);
      if (y != null) scrollTo(0, y);
      else {
        scrollTo(0, 0);
        document.dispatchEvent(new CustomEvent('ub:page'));   // ub.js: to the paragraph cited
      }
      if (then) then();
    }).catch(function () {
      if (n !== visiting) return;
      history.scrollRestoration = 'auto';
      if (isNew) location.href = url; else location.reload();
    });
  }
  // A quiz's page runs quiz.js, which a swapped <main> would leave unrun: it
  // loads as ever, and the reading stops.
  // And Help, whose buttons help.js binds only on a page loaded there
  // (review of 2026-11-09: swapped in, they did nothing).
  var SKIP = /^\/(static|audio|speech|healthz|favicon|apple-touch-icon|quiz|help)\b/;
  document.addEventListener('click', function (ev) {
    if (!roaming() || ev.defaultPrevented || ev.button || ev.metaKey || ev.ctrlKey ||
        ev.shiftKey || ev.altKey) return;
    var a = ev.target.closest && ev.target.closest('a[href]');
    if (!a || a.target || a.hasAttribute('download')) return;
    var u = new URL(a.href, location.href);
    if (u.origin !== location.origin || SKIP.test(u.pathname)) return;
    if (addr(u.pathname, u.search) === shown && u.hash) return;   // a place on this page
    ev.preventDefault();
    visit(u.href, true);
  });
  document.addEventListener('submit', function (ev) {
    var f = ev.target;
    if (!roaming() || ev.defaultPrevented || !f.matches || !f.matches('form.find')) return;
    ev.preventDefault();
    visit(f.action + '?' + new URLSearchParams(new FormData(f)), true);
  });
  // Back and Forward: the address has changed, so the page must too -- in the
  // page while listening, else by loading it.
  addEventListener('popstate', function (ev) {
    if (!moved || addr(location.pathname, location.search) === shown) return;
    if (bar) visit(location.href, false, ev.state ? ev.state.y : null);
    else { history.scrollRestoration = 'auto'; location.reload(); }
  });
  // What is being read, into view: from its own page, fetched, if this is
  // another.  Only if it is leaving the screen, unless `always`.
  function toReading(always) {
    touched = 0;                       // and Follow along takes over again
    if (k < 0) return;
    var el = line && line.isConnected && line.getClientRects().length ? line : reading();
    if (!el) return visit(href(D), true, null, function () { var e = reading(); if (e) show(e); });
    var r = el.getBoundingClientRect();
    if (always || r.top < 40 || r.bottom > innerHeight - clearOf()) show(el);
  }
  function close() {
    trip++;
    carrying = false;
    owe = oweP = 0;
    hush();
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    file = k = -1;
    mark();
    if (window.ubTrRead) window.ubTrRead(null);
    shuts.forEach(function (f) { f(false); });
    if (bar) { bar.remove(); bar = null; }
    document.body.classList.remove('listening');
  }

  // Another voice, chosen in the bar's list or in Settings: what is being heard
  // goes on in it from the start of the same paragraph, playing if it was, or
  // if it was asked to and could not.  A paragraph the new voice does not read
  // (Merritt Horn's leaves a few out, data/audio/mh-unread.tsv) gives way to
  // the next one it does.  Until 2026-10-18 a new voice closed the bar.
  // `want`: the voice to go on in, else the one Settings asks for.
  function revoice(want) {
    build();
    if (!bar) return;
    var nk = want || choose(D);
    if (!nk) return close();
    if (nk === key) return render();
    var was = k >= 0 && (playing() || !!trouble), rest = k >= 0 ? V.segs.slice(k) : [];
    hush();
    audio.pause();
    if (nk === 'browser') { audio.removeAttribute('src'); audio.load(); }
    file = -1;
    V = same(D, P) && nk === pkey ? PV : voiceOf(D, nk);
    key = nk;
    // Marked again in the new voice: a translation's line, or none.
    unmark();
    if (!V.tr && window.ubTrRead) window.ubTrRead(null);
    if (k < 0) return render();
    for (var j = 0; j < rest.length; j++)
      for (var i = 0; i < V.segs.length; i++)
        if (V.segs[i][0] === rest[j][0]) return go(i, !was);
    finish();
  }

  // The segment that holds the playhead, within the file now loaded.
  function locate() {
    var t = audio.currentTime * 1000;
    for (var i = 0; i < V.segs.length; i++) {
      var s = V.segs[i];
      if (s[1] === file && t >= s[2] && t < s[3]) return i;
    }
    return k;
  }
  audio.addEventListener('timeupdate', function () {
    if (k < 0 || !V) return;
    var i = locate();
    if (i !== k) { k = i; mark(); render(); }
    else drawLeft();
    // Past the last paragraph a file holds: a recording may run on into
    // silence, or into a second reading of the next section.  Move on.
    var s = V.segs[k], nx = V.segs[k + 1];
    if (audio.currentTime * 1000 >= s[3] && (!nx || nx[1] !== file)) {
      if (nx) go(k + 1);
      else { audio.pause(); done(); }
      return;
    }
    // Into the last paragraph, with the next section to come: fetch it now.
    if (!nx && S.get().onward) fetchNext();
  });
  audio.addEventListener('ended', function () {
    if (k < 0) return;
    if (k + 1 < V.segs.length && V.segs[k + 1][1] !== file) go(k + 1);
    else done();
  });
  audio.addEventListener('play', render);
  audio.addEventListener('pause', render);
  // Offline with a worker, the recording is one not kept (sw.js answers a kept
  // one, online or not): the bar says where it is kept (2026-11-04).
  audio.addEventListener('error', function () {
    // A compact copy that did not load, online: a browser that said it plays
    // Opus and does not, or a host without the copy.  The MP3s from here on,
    // this paragraph again from its start.  Offline it is a copy not kept,
    // which the MP3 would not be either.
    var e = audio.error;
    if (OPUS && V && k >= 0 && /\.webm$/.test(audio.getAttribute('src') || '') && navigator.onLine !== false &&
        e && (e.code === 3 || e.code === 4)) {
      OPUS = false;
      file = -1;
      return go(k, wasQuiet);
    }
    if (audio.getAttribute('src'))
      tell(navigator.onLine === false ? (navigator.serviceWorker && navigator.serviceWorker.controller ? T(NOT_KEPT) : T(NEEDS_NET))
                                      : T('The recording could not be loaded. Your browser\u2019s voice can read without it.'));
  });

  // ---- the browser's own voice -----------------------------------------------
  // It reads the spoken text (build/speech.py: numbers in words, list marks
  // spoken, brackets gone), a sentence at a time: Chrome's online voices fall
  // silent partway through a long utterance, and a sentence is where pausing
  // resumes.  Pausing is cancelling -- pause() does nothing on Android -- and
  // `gen` tells a cancelled utterance's late events from the live one's.
  var said = { parts: [], n: 0, on: false, gen: 0, u: null };
  // Section h's spoken text, the English's, or translation t's.
  function fetchWords(href, t) {
    var p = fetch('/speech' + (t ? '/' + t : '') + href, { credentials: 'same-origin' }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (j) {
      var m = {};
      j.segs.forEach(function (s) { m[s[0] || ''] = s[1]; });   // '' the heading
      return m;
    });
    p.catch(function () {});
    return p;
  }
  // A section's spoken text, {map, wait}, in the English or translation tr,
  // kept for the last few: the one being heard, the one on the page, and the
  // next.
  var texts = {};
  function words(h, tr) {
    var at = (tr || '') + h, t = texts[at];
    if (t) return t;
    var old = Object.keys(texts);
    if (old.length >= 4) delete texts[old[0]];
    t = texts[at] = { map: null, wait: fetchWords(h, tr) };
    t.wait.then(function (m) { t.map = m; }, function () { if (texts[at] === t) delete texts[at]; });
    return t;
  }
  // The heading, then every paragraph of section d, ids, in the English or
  // translation tr; on the whole paper's page each section's heading, by its
  // address, then its paragraphs.  The first section's text is fetched now,
  // so that a tap starts it at once: iOS speaks only in answer to one.  A
  // paragraph or heading it has no words for is passed over.
  function spoken(d, ids, tr) {
    var segs = [], sec = null;
    ids.forEach(function (id) {
      var at = id.split('.')[0];
      if (at !== sec) { sec = at; segs.push([d.whole ? at : null]); }
      segs.push([id]);
    });
    if (!segs.length) segs.push([null]);
    words(ids.length ? '/' + ids[0].split('.')[0] : href(d), tr);
    return { label: 'Your browser\u2019s voice', kind: 'browser', by: 'paragraph', segs: segs,
             tr: tr || null, lang: tr ? TRS[tr].lang : 'en' };
  }
  // Pieces of a sentence or so, none longer than LONG characters (about ten
  // seconds): short sentences together, a longer one cut after the comma,
  // semicolon or dash nearest its middle.  A sentence ends where a capital
  // follows, Latin or Cyrillic, so "A.D. the" is not cut.
  var LONG = 160;
  function pieces(t) {
    var out = [], from = 0, re = /[.!?\u2026]+["'\u201d\u2019\u201c\u00bb)]*\s+(?=["'\u201c\u2018\u00ab\u201e(]?[A-Z\u0410-\u042f\u0401])/g, m, all = [];
    while ((m = re.exec(t))) { all.push(t.slice(from, m.index + m[0].length)); from = re.lastIndex; }
    all.push(t.slice(from));
    all.forEach(function cut(s) {
      s = s.trim();
      if (!s) return;
      if (s.length <= LONG) return void out.push(s);
      var mid = s.length / 2, at = -1, re = /[,;:\u2014\u2013] ?/g, m;
      while ((m = re.exec(s)))
        if (m.index > 20 && m.index < s.length - 20 &&
            (at < 0 || Math.abs(m.index - mid) < Math.abs(at - mid))) at = m.index + 1;
      if (at < 0) at = s.lastIndexOf(' ', mid);
      if (at < 20) return void out.push(s);
      cut(s.slice(0, at));
      cut(s.slice(at));
    });
    return out.reduce(function (a, s) {
      var n = a.length;
      if (n && a[n - 1].length + 1 + s.length <= LONG) a[n - 1] += ' ' + s; else a.push(s);
      return a;
    }, []);
  }
  // Paragraph k, from its nth piece.
  function speakFrom(n) {
    var gen = ++said.gen;
    said.on = true;
    said.n = n;
    hold(true);
    render();
    var t = words(secOf(V.segs[k][0]), V.tr);
    if (t.map) return begin(gen, t.map);
    t.wait.then(function (m) { if (gen === said.gen) begin(gen, m); }, function () {
      if (gen !== said.gen) return;
      hush();
      // Offline, a translation is read from its own download (Settings' Offline tab).
      tell(navigator.onLine !== false ? T('The text could not be loaded.')
           : V.tr ? T('tr:notkept') : T('Offline, this needs Work offline: the cloud at the top of the page.'));
    });
  }
  function begin(gen, m) {
    said.parts = pieces(m[isHead(V.segs[k][0]) ? '' : V.segs[k][0]] || '');
    if (synth.speaking || synth.pending) {
      // Safari can drop an utterance spoken straight after a cancel.
      synth.cancel();
      setTimeout(function () { if (gen === said.gen) utter(gen); }, 50);
    } else utter(gen);
  }
  function utter(gen) {
    if (said.n >= said.parts.length) {               // the paragraph is done
      if (k + 1 < V.segs.length) return go(k + 1);
      hush();
      return done();
    }
    var u = new SpeechSynthesisUtterance(said.parts[said.n]), v = S.voice(V.lang, V.tr);
    // A browser that has said what voices it has, and has none in a
    // translation's language, would read it in another's.
    if (!v && V.tr && synth.getVoices().length) {
      hush();
      return tell(T('This browser has no voice for {l}.', { l: T.html(TRS[V.tr].label) }));
    }
    if (v) u.voice = v;
    u.lang = v ? v.lang : V.tr ? TRS[V.tr].lang : 'en-US';
    u.rate = rate();
    // A browser that names no voice and has not begun in five seconds has
    // none to speak with: the bar says so, where it stood silent with ⏸ shown
    // (Tigran's tablet, 2026-11-21, with no speech engine Chrome could use,
    // until he installed Google's).  A slow voice of a browser that has
    // named its voices is waited for, however long.
    var mute = setTimeout(function () {
      if (gen !== said.gen || said.u !== u || u.started || synth.getVoices().length) return;
      hush();
      tell(T('This browser has no voice to read with.'));
    }, 5000);
    u.onstart = function () { u.started = true; };
    u.onend = function () {
      clearTimeout(mute);
      if (gen !== said.gen) return;
      said.n++;
      utter(gen);
    };
    u.onerror = function (e) {
      clearTimeout(mute);
      if (gen !== said.gen || e.error === 'interrupted' || e.error === 'canceled') return;
      hush();
      // Refused before a tap (arriving by "#listen"): the bar waits for one.
      if (e.error === 'not-allowed') return;
      // Chrome's Google voices and Edge's Natural ones are spoken by a server.
      var bv = S.voice(V.lang, V.tr);
      tell(navigator.onLine === false && bv && !bv.localService
           ? T('{v} needs a connection, and this browser has no voice of its own.', { v: bv.name })
           : T('Your browser could not speak ({e}).', { e: e.error }));
    };
    said.u = u;                     // Chrome drops the events of an utterance nothing holds
    synth.speak(u);
  }
  function hush() {
    said.gen++;
    said.on = false;
    if (synth && (synth.speaking || synth.pending)) synth.cancel();
    hold(false);
    render();
  }
  // The screen stays on while the browser speaks: a phone that locks it stops
  // the speech, which, unlike a recording, cannot play on with it off.
  var lock = null;                  // a promise of the screen wake lock
  function hold(on) {
    if (on && !lock && navigator.wakeLock && document.visibilityState === 'visible') {
      var p = lock = navigator.wakeLock.request('screen');
      p.then(function (l) {
        l.addEventListener('release', function () { if (lock === p) lock = null; });
      }, function () { if (lock === p) lock = null; });
    } else if (!on && lock) {
      var q = lock;
      lock = null;
      q.then(function (l) { l.release(); }, function () {});
    }
  }
  // Out of sight, a phone may silence the speech and drop the wake lock; back
  // in sight, take up the sentence again.
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState !== 'visible' || !said.on) return;
    hold(true);
    if (!synth.speaking && !synth.pending) speakFrom(said.n);
  });
  // The browser names its voices only once it has them.
  function relabel() {
    if (voiceMenu) voiceMenu.refill();
    if (!V || V.kind !== 'browser') return;
    render();
    if (k >= 0) meta();
  }
  if (synth && synth.addEventListener) synth.addEventListener('voiceschanged', relabel);

  // ---- following along -------------------------------------------------------
  var touched = 0;
  ['wheel', 'touchmove', 'keydown'].forEach(function (e) {
    addEventListener(e, function () { touched = Date.now(); }, { passive: true });
  });
  // A translation's line being read is marked as well, where the page shows
  // it: in its fold, which Follow along opens, or its column (ub.js
  // ubTrRead), and it is what is kept in view.
  var line = null;
  function lineMark(el) {
    if (line) line.classList.remove('now');
    line = el;
    if (el) el.classList.add('now');
  }
  function unmark() {
    if (marked) marked.classList.remove('now');
    marked = null;
    lineMark(null);
  }
  // Another text heard, from the bar's list: from the start of the same paragraph.
  function hear(kk) { if (bar && kk !== key) revoice(kk); }
  function mark() {
    var el = reading();
    if (el === marked) return;
    if (marked) marked.classList.remove('now');
    marked = el;
    lineMark(null);
    if (!el) return;
    // Not while the reader is scrolling on their own, and only when it is
    // actually leaving the screen.
    var follow = S.get().follow && Date.now() - touched >= 4000;
    // What is read is what is marked: a translation's line, or where the page
    // does not show it, its paragraph, never both (Tigran, 2026-10-27).  And
    // the English's, where it is not a paragraph's first text (2026-11-20):
    // in its fold, its column, or where it is shown nowhere, the paragraph's
    // first text, which is what the reader has of it.
    if (window.ubTrRead && ((V && V.tr) || !el.getClientRects().length))
      return void window.ubTrRead(V.segs[k][0], (V && V.tr) || 'up', S.get().follow).then(function (got) {
        if (marked !== el) return;                 // moved on meanwhile
        if (got) lineMark(got); else el.classList.add('now');
        if (follow) into(got || el);
      });
    el.classList.add('now');
    if (follow) into(el);
  }
  function into(el) {
    var r = el.getBoundingClientRect();
    if (r.top < 40 || r.bottom > innerHeight - clearOf()) show(el);
  }
  // How far above the window's foot what is read must end to be in view: the
  // bar's top and a little more, and never less than 80 px, which it was
  // until 2026-11-21, when a phone's bar went to two rows, up to 100 px
  // from the foot (ub.css); and over the foot bar where that is up.
  function clearOf() {
    var b = bar && bar.isConnected && bar.getBoundingClientRect();
    return b && b.height ? Math.max(80, innerHeight - b.top + 16) : 80;
  }
  // A paragraph taller than most of the screen is brought in by its first line;
  // centred, its beginning would be off the top.  At once where nothing is to
  // move by itself (ub.js ubCalm).
  function show(el) {
    el.scrollIntoView({ block: el.getBoundingClientRect().height > innerHeight * 0.6 ? 'start' : 'center',
                        behavior: window.ubCalm && window.ubCalm() ? 'instant' : 'smooth' });
  }

  // ---- the lock screen and headphones --------------------------------------
  function meta() {
    if (!('mediaSession' in navigator) || !window.MediaMetadata) return;
    navigator.mediaSession.metadata = new MediaMetadata({
      title: D.title, artist: T.plain(vname()[T.lang()]), album: T.text('The Urantia Book'),
      artwork: [{ src: '/apple-touch-icon.png', sizes: '180x180', type: 'image/png' }]
    });
  }
  if ('mediaSession' in navigator) {
    var ms = navigator.mediaSession;
    [['play', play], ['pause', pause],
     ['previoustrack', back], ['nexttrack', forward], ['stop', close],
     ['seekbackward', function () { skip(-1); }], ['seekforward', function () { skip(1); }]
    ].forEach(function (h) { try { ms.setActionHandler(h[0], h[1]); } catch (e) {} });
  }

  document.addEventListener('ub:settings', function (ev) {
    var what = ev.detail.key;
    if ((what === 'uisize' || what === 'lang') && bar) fit();
    if (what === 'rate') {
      audio.playbackRate = audio.defaultPlaybackRate = rate();
      if (said.on) speakFrom(said.n);             // the sentence again, at the new speed
      render();
      // And each paragraph's time beside its ▶.
      trTimes = trTimes.filter(function (c) { return c.isConnected; });
      controls.concat(trTimes).forEach(function (c) { if (c.dataset.ms) c.dataset.t = clock(+c.dataset.ms); });
    }
    // A translation's voice changed while it is heard, its recording for a
    // browser's or back: it goes on in the one now chosen.
    var mine = what === 'trvoices' && bar && trOf(key) ? trKey(D, trOf(key)) : null;
    if (mine && mine !== key) { revoice(mine); relabel(); }
    else if (what === 'bvoice' || what === 'trvoices') { relabel(); if (said.on) speakFrom(said.n); }
    // The English's voice: a translation being heard goes on in its own.
    if (what === 'voice') { if (trOf(key)) build(); else revoice(); }
    // Listening turned off stops whatever is heard, the English or a translation.
    if (what === 'listen') revoice();
    // The text being heard hidden in Settings' Texts, or by its column's ×,
    // the English or a translation: the player stops, and what to hear next
    // is the reader's to choose (Tigran, 2026-11-20: "If one hides the
    // English text while it is playing, I think one should stop the player
    // completely instead of switching to playing the first available text.
    // It is up to the user to decide whether to play anything or not").
    // Until then a translation unticked gave way to the English.
    if ((what === 'translations' || what === 'english') && bar && textsShown().indexOf(trOf(key) || 'up') < 0) close();
    // Following again, from another page: back to the reading.
    if (what === 'follow' && S.get().follow) toReading(false);
  });

  build();
  // Arrived from "Next" at the end of the previous section: carry on.
  if (location.hash === '#listen') {
    history.replaceState(null, '', location.pathname + location.search);
    if (PV) start(0);
  }
})();
