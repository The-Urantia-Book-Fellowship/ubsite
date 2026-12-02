// The quiz, asked (ARCHITECTURE.md, The quiz): the British Study Edition's
// questions, one at a time, on a paper's page (/quiz/N, quiz_paper.html) and
// ten at random on the quiz's own (/quiz, quiz.html), from the questions the
// page carries in #ub-quiz (queries.quiz): each its id and the layout of its
// answers (v), the right answers as bits (m), the question and its answers as
// HTML, and what answers it (s), where the review has said.  Everything is in
// the page, so it works offline as the rest of the site does.
//
// A paper's questions are asked in a new order each time (Tigran, 2026-11-22:
// "Yes, it would be nice to shuffle"), and each question's answers too ("why
// not also shuffle the answers of each question?"), but where their order
// means something, yes and no, rising numbers, the days, an answer naming the
// others (`f`, build/quiz.py fixed_order).  An answer is kept by the question's
// id and its place as written, `data-k`, so neither order is anything to it;
// ① ② ③ and the keys 1 to 9 are the places as shown (R.order).  A question with
// one right answer is answered by a tap on it; one with more says so, and is
// answered with Check, right only if the answers chosen are exactly the right
// ones (Tigran, 2026-10-28).  After each, the right answers are marked, and
// below them the paragraph or the study note that answers it.  At the end, the
// score, and what to read again, in the order the page lists the questions.
//
// The browser keeps, under ub_quiz beside the settings and apart from them, so
// that ↺ never clears it: the first answer it gave each question, by id and
// layout, `first` {"366.1": mask}, whatever quiz it came in; and the best score
// at one sitting of each paper, `best`, which /quiz shows beside the paper.
//
// The board (ubsite/board.py): one at both of the site's addresses, a line the
// account's, under the name and the picture Google gives it (Tigran,
// 2026-12-02; a browser's until then, by a token made here, under a name its
// reader typed).  After a quiz a reader signed in is offered to put their
// results on it, which they may leave unanswered, and a reader signed out a
// line that leads to signing in; on a host with no accounts, nothing.  A
// reader who takes the offer has every first answer sent, in parts; after each
// later quiz, those not yet sent (`sent`).  The board marks them itself.
// Nothing is sent before a reader asks: after a quiz the board is asked only
// whether this reader's line is on it, and the answers go once it is.
//
// `sent` is for one account and one putting on of its line: `on`, the
// account's id and its host's database as the browser keeps them (ub_who) and
// the putting on the server last answered with (`e`).  Where that is another,
// a second reader on this browser or a line taken off and put on again from
// another device, nothing has been sent, and every first answer goes again;
// the browser compares at every contact, after each quiz, where it asks even
// with nothing new, and on the board's page.  The first answers themselves
// are the browser's, not the account's.  Offline, or with the browser wrongly
// saying so (trap 40), the send is simply tried, and what is not sent waits
// for the next quiz.  /quiz/board draws the board, each line with its picture
// from this site's own copy of it, and under it what this reader may do: put
// their results on it, or take them off again.
//
// A reader sees their own results before anyone else does (Tigran,
// 2026-12-02: "to see them, to anticipate what I am about to put on the quiz
// board"): the offer shows their whole line as it will stand, what this
// browser keeps counted as the board counts.  Counted here, against the right
// answers /quiz carries for every question and /quiz/board/key gives
// elsewhere: no answer is sent to be counted.  And they can start afresh ("I
// see no way to reset my quiz results completely"): Reset my results, a
// button beside Put me on the board in the offer, and beside Take me off the
// board under it for a reader who is on it (his design, the same day, in
// place of a line on /quiz: "just add another blue button"), forgets all that
// this browser keeps for the quiz, and for a reader on the board takes the
// line off first, the answers kept for it deleted.
(function () {
  'use strict';
  var main = document.querySelector('main.quiz');
  if (!main) return;
  var T = window.ubT;
  var json = document.getElementById('ub-quiz');
  var D = json ? JSON.parse(json.textContent) : null;
  var run = main.querySelector('.quizrun');
  var CIRC = '①②③④⑤⑥⑦⑧⑨';
  var KEY = 'ub_quiz';

  // ---- what the browser keeps ------------------------------------------------
  function load() {
    try {
      var s = JSON.parse(localStorage.getItem(KEY) || 'null');
      if (s && s.v === 1 && s.first && s.best) {
        if (!s.sent) s.sent = {};
        // What the board before 2026-12-02 kept here: its line was this browser's.
        delete s.token; delete s.line; delete s.name; delete s.pending;
        return s;
      }
    } catch (e) { /* storage blocked or cleared: the quiz still runs */ }
    return { v: 1, first: {}, best: {}, sent: {} };
  }
  function save(s) {
    try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* as above */ }
  }

  function bits(m) { var n = 0; for (; m; m &= m - 1) n++; return n; }
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;'); }
  function el(tag, cls, html) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    return e;
  }

  // ---- a run: the questions asked, one at a time -------------------------------
  // R: {qs, i, res: [true|false], chosen: mask, done: answered, paper: n or
  // null for ten at random, order: the answers' places as written, in the
  // order shown}.
  var R = null;

  function start(qs, paper) {
    R = { qs: qs, i: 0, res: [], chosen: 0, done: false, paper: paper };
    main.classList.add('running');
    ask();
  }

  function ask() {
    var q = R.qs[R.i], multi = bits(q.m) > 1;
    R.chosen = 0;
    R.done = false;
    run.innerHTML = '';
    var head = el('div', 'qhead');
    head.appendChild(el('span', null, T('Question {i} of {n}', { i: R.i + 1, n: R.qs.length })));
    var dots = el('span', 'qdots');
    dots.setAttribute('aria-hidden', 'true');
    R.qs.forEach(function (x, k) {
      dots.appendChild(el('i', k < R.res.length ? (R.res[k] ? 'r' : 'w') : k === R.i ? 'c' : ''));
    });
    head.appendChild(dots);
    run.appendChild(head);
    if (R.paper === null)
      run.appendChild(el('p', 'qof', '<a href="/' + q.p + '">' + T('Paper {n}', { n: q.p }) + '</a>'));
    var qq = el('p', 'qq', q.q);
    qq.tabIndex = -1;
    run.appendChild(qq);
    if (multi) run.appendChild(el('p', 'qhint', T('Choose every right answer, then Check.')));
    var ol = el('ol', 'qopts');
    R.order = q.a.map(function (a, k) { return k; });
    if (!q.f) shuffle(R.order);
    R.order.forEach(function (k, n) {
      var b = el('button', 'qopt', '<span class="qn">' + CIRC[n] + '</span><span class="tx">' + q.a[k] +
                 '</span><span class="mk" aria-hidden="true"></span>');
      b.type = 'button';
      b.dataset.k = k;
      if (multi) b.setAttribute('aria-pressed', 'false');
      var li = el('li');
      li.appendChild(b);
      ol.appendChild(li);
    });
    run.appendChild(ol);
    run.appendChild(el('div', 'qafter'));
    var acts = el('p', 'qacts');
    if (multi) {
      var check = el('button', 'pill solid qcheck', T('Check'));
      check.type = 'button';
      check.disabled = true;
      acts.appendChild(check);
    }
    run.appendChild(acts);
    qq.focus({ preventScroll: true });
    if (run.getBoundingClientRect().top < 0) run.scrollIntoView();
  }

  function choose(k) {
    if (R.done) return;
    var q = R.qs[R.i];
    if (bits(q.m) < 2) { R.chosen = 1 << k; judge(); return; }
    R.chosen ^= 1 << k;
    var b = run.querySelector('.qopt[data-k="' + k + '"]');
    b.setAttribute('aria-pressed', String(!!(R.chosen >> k & 1)));
    run.querySelector('.qcheck').disabled = !R.chosen;
  }

  function judge() {
    var q = R.qs[R.i], right = R.chosen === q.m;
    R.done = true;
    R.res.push(right);
    var s = load(), id = q.id + '.' + q.v;
    if (!(id in s.first)) { s.first[id] = R.chosen; save(s); }
    run.querySelectorAll('.qopt').forEach(function (b) {
      var k = +b.dataset.k, isR = q.m >> k & 1, was = R.chosen >> k & 1;
      b.disabled = true;
      b.classList.add(isR ? 'ok' : was ? 'bad' : 'dim');
      b.querySelector('.mk').textContent = isR ? '✓' : was ? '✗' : '';
    });
    var dot = run.querySelectorAll('.qdots i')[R.i];
    if (dot) dot.className = right ? 'r' : 'w';
    var after = run.querySelector('.qafter');
    after.appendChild(el('p', 'qverdict ' + (right ? 'r' : 'w'),
      right ? T('Right.') : bits(q.m) > 1 ? T('Not quite: the right answers are marked.')
                                          : T('Not quite: the right answer is marked.')));
    if (q.s) after.appendChild(source(q.s));
    var acts = run.querySelector('.qacts'), check = acts.querySelector('.qcheck');
    if (check) check.remove();
    // Each key a literal, as l10n.py finds them (RE_SCRIPT_KEY).
    var next = el('button', 'pill solid qnext', R.i + 1 < R.qs.length ? T('Next question') : T('See the score'));
    next.type = 'button';
    acts.appendChild(next);
    next.focus({ preventScroll: true });
  }

  // A reference, linked: a run of paragraphs, "0:3.2-8", reads 0:3.2–8.
  function refLink(ref) {
    return '<a class="qref" href="/' + esc(ref) + '">' + esc(ref).replace('-', '–') + '</a>';
  }

  // What answers a question: the passages of the text, each a paragraph's
  // words or a run of paragraphs whole, in the order ruled; a study note; or
  // (a note whose paper's notes are not yet reviewed) the paragraph.  The
  // book's words are set as the text is (.qbook, --text).
  function source(s) {
    var d = el('div', 'qsrc');
    // A note's heading names its paragraph, linked; the book's words begin with it.
    if (s.k === 'note') {
      d.appendChild(el('p', 'qk', T('Study note at {ref}', { ref: T.html(refLink(s.ref)) })));
      d.appendChild(el('p', null, '<span class="qnote">' + s.h + '</span>'));
    } else (s.p || [s]).forEach(function (x) {
      d.appendChild(el('p', null, refLink(x.ref) + ' <span class="qbook">' + x.h + '</span>'));
    });
    return d;
  }

  function next() {
    if (R.i + 1 < R.qs.length) { R.i++; ask(); } else score();
  }

  function score() {
    var r = R.res.filter(Boolean).length, n = R.qs.length;
    if (R.paper !== null) {
      var s = load();
      if (!(s.best[R.paper] >= r)) { s.best[R.paper] = r; save(s); }
    }
    run.innerHTML = '';
    var sc = el('div', 'qscore');
    sc.appendChild(el('p', 'qbig', String(r)));
    sc.appendChild(el('p', null, T('{r} of {n} right', { r: r, n: n })));
    var marks = el('p', 'qmarks');
    marks.setAttribute('aria-hidden', 'true');
    R.res.forEach(function (x) { marks.appendChild(el('span', x ? 'r' : 'w', x ? '✓' : '✗')); });
    sc.appendChild(marks);
    run.appendChild(sc);
    // What to read again in the page's own order, the paper's file's (for
    // Paper 1, the text's), not the order the questions came in.
    var at = {};
    D.q.forEach(function (q, k) { at[q.id] = k; });
    var missed = R.qs.filter(function (q, k) { return !R.res[k]; })
                     .sort(function (a, b) { return at[a.id] - at[b.id]; });
    if (!missed.length) run.appendChild(el('p', 'qall', T('Every one right.')));
    else {
      run.appendChild(el('h2', null, T('To read again')));
      var ul = el('ul', 'qmissed');
      missed.forEach(function (q) {
        ul.appendChild(el('li', null, (q.s ? refLink(q.s.ref) + ' '
                                           : '<a class="qref" href="/' + q.p + '">' + T('Paper {n}', { n: q.p }) + '</a> ') +
                                      '<span>' + q.q + '</span>'));
      });
      run.appendChild(ul);
    }
    var acts = el('p', 'qacts qend'), again = el('button', 'pill qagain', T('Again'));
    again.type = 'button';
    acts.appendChild(again);
    if (R.paper !== null) {
      acts.appendChild(el('a', 'pill', T('Back to the paper'))).href = '/' + R.paper;
      if (D.next)
        acts.appendChild(el('a', 'pill solid', T('quiz:next', { p: D.next.n, n: D.next.count }))).href = '/quiz/' + D.next.n;
    }
    acts.appendChild(el('a', 'qhome', T('All the quizzes'))).href = '/quiz';
    run.appendChild(acts);
    if (boardOn()) toBoard();
    run.querySelector('.qbig').tabIndex = -1;
    run.querySelector('.qbig').focus({ preventScroll: true });
    if (run.getBoundingClientRect().top < 0) run.scrollIntoView();
  }

  // ---- the board ------------------------------------------------------------------------
  // Offered after every quiz but with Quiz off, when a quiz is run only by a
  // reader who asked for its address, and the links to the board are hidden
  // too (ub.css .qboard).
  var PART = 400;                    // first answers to a request: the whole quiz in a few, whatever it grows to
  function boardOn() {
    var g = window.ubSettings ? window.ubSettings.get() : {};
    return g.quiz !== false;
  }
  function hasAccounts() { return document.documentElement.classList.contains('hasacct'); }
  // Who is signed in, as the browser keeps it (base.html ubMe, ub_who): its
  // id and its host's database, its name, its picture; null for no one, and
  // on a host that has no accounts.
  function who() {
    var me = null;
    try { if (hasAccounts()) me = JSON.parse(localStorage.getItem('ub_who') || 'null'); } catch (e) { /* as load() */ }
    return me && typeof me === 'object' && typeof me.name === 'string' && me.name && me.id ? me : null;
  }
  // The board asked, as the reader signed in: with the session's cookie.
  function site(path, body) {
    var o = { credentials: 'same-origin', headers: {} };
    if (body) { o.method = 'POST'; o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify(body); }
    return fetch(path, o).then(function (r) { return r.json().then(function (j) { return { status: r.status, j: j }; }); });
  }
  // The first answers the board has not had: [id, v, mask] each.
  function unsent(s) {
    return Object.keys(s.first).filter(function (k) { return !s.sent[k]; }).map(function (k) {
      var iv = k.split('.');
      return [+iv[0], +iv[1], s.first[k]];
    });
  }
  function tag(me, e) { return me.id + '/' + me.db + '/' + e; }
  // Every first answer the board has not had, a part to a request: to `path`
  // first, the putting on or the answers of a line that is on, and the rest as
  // answers.  The last answer of the board's; one that is not a 200 ends it.
  function give(me, path) {
    var part = unsent(load()).slice(0, PART);
    return site(path, { a: part }).then(function (r) {
      if (r.status !== 200) return r;
      var k = load(), t = tag(me, r.j.e);
      if (k.on !== t) { k.on = t; k.sent = {}; }           // another account's, or a line put on again: nothing of it was sent
      part.forEach(function (a) { k.sent[a[0] + '.' + a[1]] = 1; });
      save(k);
      return unsent(k).length ? give(me, '/quiz/board/answers') : r;
    });
  }
  // A line's picture: this site's copy of it, by its key or, for the reader's
  // own before it is on the board, as the browser keeps it; with none, the
  // name's first letter, as the account's menu draws it (base.html ubMe).
  function pic(src, name) {
    var e;
    if (src) {
      e = el('img', 'qpic');
      e.src = src;
      e.alt = '';
      e.width = e.height = 32;
      e.loading = 'lazy';
      e.decoding = 'async';
    } else {
      e = el('span', 'qpic qinit');
      e.textContent = String.fromCodePoint(String(name).trim().codePointAt(0) || 63).toUpperCase();
      e.setAttribute('aria-hidden', 'true');
    }
    return e;
  }
  function named(src, name) {
    var w = el('span', 'qwho');
    w.appendChild(pic(src, name));
    w.appendChild(el('span', null, esc(name)));
    return w;
  }
  // The board's table, of these lines: each {n, src, name, right, answered,
  // papers, you}.  The offer shows one, the reader's own, with no place yet.
  function table(lines) {
    var wrap = el('div', 'qtable'), t = el('table');
    t.innerHTML = '<thead><tr><th>#</th><th>' + T('Name') + '</th><th>' + T('Right the first time') +
                  '</th><th class="nar">' + T('Answered') + '</th><th class="nar">' + T('Papers') + '</th></tr></thead>';
    var tb = el('tbody');
    lines.forEach(function (x) {
      var tr = el('tr', x.you ? 'you' : null);
      tr.appendChild(el('td', null, String(x.n)));
      tr.appendChild(el('td')).appendChild(named(x.src, x.name));
      tr.appendChild(el('td', null, String(x.right)));
      tr.appendChild(el('td', 'nar', String(x.answered)));
      tr.appendChild(el('td', 'nar', String(x.papers)));
      tb.appendChild(tr);
    });
    t.appendChild(tb);
    wrap.appendChild(t);
    return wrap;
  }
  // The right answers of every question the quiz asks, [id, v, mask, paper]
  // each: this page's own where it carries them all (/quiz), and the board's
  // key elsewhere, which is the same and names no reader.
  function keyOf() {
    if (D && D.q && !('paper' in D)) return Promise.resolve(D.q.map(function (q) { return [q.id, q.v, q.m, q.p]; }));
    return fetch('/quiz/board/key', { credentials: 'omit' }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (j) { return j.q; });
  }
  // What this browser keeps, counted as the board counts a line: the
  // questions right the first time, those answered, and the papers whose
  // every question was, each under the layout it has now.
  function tally(key, s) {
    var right = 0, answered = 0, all = {}, got = {};
    key.forEach(function (q) {
      all[q[3]] = (all[q[3]] || 0) + 1;
      var a = s.first[q[0] + '.' + q[1]];
      if (a === undefined) return;
      answered++;
      if (a === q[2]) right++;
      got[q[3]] = (got[q[3]] || 0) + 1;
    });
    return { right: right, answered: answered,
             papers: Object.keys(got).filter(function (p) { return got[p] === all[p]; }).length };
  }
  // Asked once more, in `box`: the words, a button that does it (`act`, which
  // gives a promise) and one that does not (`back`).
  function sure(box, words, label, keep, act, back) {
    box.innerHTML = '';
    var f = el('div', 'qjoin');
    f.appendChild(el('p', null, words));
    var row = el('p', 'qacts'), yes = el('button', 'pill solid', label), no = el('button', 'pill', keep);
    yes.type = no.type = 'button';
    row.appendChild(yes);
    row.appendChild(no);
    f.appendChild(row);
    var msg = el('p', 'qmsg');
    msg.setAttribute('aria-live', 'polite');
    f.appendChild(msg);
    box.appendChild(f);
    no.addEventListener('click', back);
    yes.addEventListener('click', function () {
      yes.disabled = true;
      act().catch(function () {
        yes.disabled = false;
        msg.innerHTML = T('The board could not be reached.');
      });
    });
    yes.focus();
  }
  function button(words, act) {
    var b = el('button', 'pill solid', words);
    b.type = 'button';
    b.addEventListener('click', act);
    return b;
  }
  // The reader's line taken off the board, and with it the answers kept for it.
  function offBoard() {
    return site('/quiz/board/leave', {}).then(function (r) {
      if (r.status !== 200 && r.status !== 404) throw new Error(r.status);
      var k = load();
      k.sent = {};
      delete k.on;
      save(k);
    });
  }
  // Starting afresh: for a reader on the board the line off first, and only
  // then, so that nothing is half done, all that this browser keeps for the quiz.
  function reset(onBoard) {
    return (onBoard ? offBoard() : Promise.resolve()).then(function () {
      try { localStorage.removeItem(KEY); } catch (e) { /* as load() */ }
    });
  }
  // Reset my results, asked once more in `box`; `then` once it is done,
  // `back` if it is not to be.  Whether the reader's line is on the board is
  // asked as the link is taken, and not before.
  function resetting(box, then, back) {
    var me = who();
    (me ? site('/quiz/board/me').catch(function () { return null; }) : Promise.resolve(null)).then(function (r) {
      var on = !!(r && r.status === 200 && r.j.on);
      sure(box, T('quiz:reset') + (on ? ' ' + T('quiz:reset:board') : ''), T('Reset'), T('Keep them'),
           function () { return reset(on).then(then); }, back);
    });
  }
  function placed(box, j) {
    box.innerHTML = '';
    box.appendChild(el('p', 'qplace', (j.place ? T('{name} is on the board, in place {p} of {n}.',
                                                    { name: j.name, p: j.place, n: j.of })
                                                : T('{name} is on the board.', { name: j.name })) +
                                       ' <a href="/quiz/board">' + T('See the board') + '</a>'));
  }
  function unreached(box) {
    box.appendChild(el('p', 'qmsg', T('The board could not be reached. Your answers are kept, and go with the next quiz you finish.')));
  }
  // A reader signed out: where signing in leads to the board, and its offer.
  function signIn(box) {
    box.innerHTML = '';
    box.appendChild(el('p', 'qsign', '<a href="/account/login?next=%2Fquiz%2Fboard">' +
                                     T('Sign in to put your results on the quiz board.') + '</a>'));
  }
  // The offer: what the board will show, the reader's own line as it will
  // stand, and two buttons, Put me on the board and Reset my results.  `then`
  // is told the board's answer once they are on; `gone` is for a reset.
  function offer(box, me, then, gone) {
    box.innerHTML = '';
    var f = el('form', 'qjoin');
    f.appendChild(el('h2', null, T('Put your results on the board?')));
    f.appendChild(el('p', null, T('quiz:offer')));
    var photo = typeof me.photo === 'string' && /^data:image\/(jpeg|png|webp|gif);base64,[A-Za-z0-9+\/=]+$/.test(me.photo);
    var mine = f.appendChild(el('div', 'qmine'));
    mine.appendChild(named(photo ? me.photo : '', me.name));
    // The whole line, counted here from what this browser keeps; with the key
    // not to be had, the name and the picture alone.
    keyOf().then(function (key) {
      var n = tally(key, load());
      mine.innerHTML = '';
      mine.appendChild(table([{ n: '', src: photo ? me.photo : '', name: me.name, right: n.right, answered: n.answered,
                                papers: n.papers, you: true }]));
    }).catch(function () { /* as it stands */ });
    var row = el('p', 'qacts'), add = el('button', 'pill solid', T('Put me on the board'));
    add.type = 'submit';
    row.appendChild(add);
    row.appendChild(button(T('Reset my results'), function () {
      resetting(box, gone, function () { offer(box, me, then, gone); });
    }));
    f.appendChild(row);
    f.appendChild(el('p', 'qsmall', T('quiz:kept')));
    var msg = el('p', 'qmsg');
    msg.setAttribute('aria-live', 'polite');
    f.appendChild(msg);
    box.appendChild(f);
    f.addEventListener('submit', function (ev) {
      ev.preventDefault();
      add.disabled = true;
      msg.innerHTML = '';
      give(me, '/quiz/board/join').then(function (r) {
        if (r.status !== 200) throw new Error(r.status);
        then(r.j);
      }).catch(function () { add.disabled = false; msg.innerHTML = ''; unreached(msg); });
    });
  }
  function toBoard() {
    if (!hasAccounts()) return;
    var box = el('div', 'qjoinbox qboard'), me = who();
    run.appendChild(box);
    if (!me) { signIn(box); return; }
    // Whether the line is on the board, and nothing else, is asked first: no
    // answer leaves the browser for a reader who has not put them there.
    site('/quiz/board/me').then(function (r) {
      if (r.status === 401) { signIn(box); return null; }          // the session has ended, whatever the browser kept
      if (r.status !== 200) throw new Error(r.status);
      var on = function (j) { placed(box, j); }, gone = function () { box.remove(); };
      if (!r.j.on) { offer(box, me, on, gone); return null; }
      return give(me, '/quiz/board/answers').then(function (g) {
        if (g.status === 404) offer(box, me, on, gone);                                // taken off a moment ago, elsewhere
        else if (g.status !== 200) throw new Error(g.status);
        else placed(box, g.j);
      });
    }).catch(function () { unreached(box); });
  }
  // /quiz/board: the board, the reader's own line marked, and under it what
  // this reader may do.
  var caughtUp = false;              // the board's page has sent what this browser had, once
  function drawBoard() {
    var box = main.querySelector('.boardrun'), me = who();
    // The reader's own line first: asked for it, the host asks the site's
    // other host what is new (app.py quiz_board_me), and the lines asked for
    // after it have that in them.
    (me ? site('/quiz/board/me').catch(function () { return null; }) : Promise.resolve(null)).then(function (own) {
      return fetch('/quiz/board/lines', { credentials: 'omit' }).then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      }).then(function (j) { return [j, own]; });
    }).then(function (got) {
      var j = got[0], mine = got[1] && got[1].status === 200 ? got[1].j : null,
          out = got[1] && got[1].status === 401, k = load();
      if (mine && mine.on && !caughtUp && (k.on !== tag(me, mine.e) || unsent(k).length)) {
        // Put on from another device, or again since this browser last sent:
        // what it has is sent, once to a page, and the board drawn with it
        // if it went.  Never again and again: an answer the board will not
        // take, or a store that cannot be written, would have no end.
        caughtUp = true;
        give(me, '/quiz/board/answers').then(function (r) {
          if (r.status === 200) drawBoard(); else show(j, mine, out);
        }, function () { show(j, mine, out); });
        return;
      }
      show(j, mine, out);
    }).catch(function () {
      box.innerHTML = '';
      box.appendChild(el('p', 'qmsg', T('The board could not be reached.')));
    });
    function show(j, mine, out) {
      box.innerHTML = '';
      if (!j.lines.length) box.appendChild(el('p', null, T('No one is on the board yet.')));
      else box.appendChild(table(j.lines.map(function (x, i) {
        return { n: i + 1, src: /^[0-9a-f]{20}$/.test(x.pic) ? '/quiz/board/photo/' + x.pic : '', name: x.name,
                 right: x.right, answered: x.answered, papers: x.papers,
                 you: !!(mine && mine.on && mine.key === x.key) };                 // by its key, never its place
      })));
      if (!hasAccounts()) return;
      // A reader on the board can take their line off whatever Settings'
      // Quiz says; the offers are made only with it on.
      var foot = el('div', 'qjoinbox qfoot'), has = boardOn() && Object.keys(load().first).length > 0;
      if (mine && mine.on) own(foot);
      else if (mine && has) offer(foot, me, drawBoard, drawBoard);
      else if ((!me || out) && has) signIn(foot);
      else return;
      box.appendChild(foot);
    }
    // A reader on the board: Take me off the board, or Reset my results,
    // each asked once more before it is done.
    function own(foot) {
      foot.innerHTML = '';
      var p = el('p', 'qacts qown'), back = function () { own(foot); };
      p.appendChild(button(T('Take me off the board'), function () {
        sure(foot, T('quiz:leave'), T('Take me off'), T('Keep me on'), function () { return offBoard().then(drawBoard); }, back);
      }));
      p.appendChild(button(T('Reset my results'), function () { resetting(foot, drawBoard, back); }));
      foot.appendChild(p);
    }
  }

  // ---- ten at random, and each paper's best (/quiz) -------------------------------
  // In place, every order as likely (Fisher-Yates): ten at random, and a
  // paper's questions at each run.
  function shuffle(a) {
    for (var i = a.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1)), t = a[i];
      a[i] = a[j];
      a[j] = t;
    }
    return a;
  }
  // Settings' Foreword in Part I (settings.py `foreword`, on by default): on,
  // the Foreword's questions are Part I's and its own choice in the list goes;
  // off, it is a choice of its own, as its row among the papers is (quiz.html,
  // where it stands both ways and the CSS shows one).  Taken out and put back,
  // never hidden: Safari shows a hidden option.
  function fwIn() { return document.documentElement.dataset.foreword !== 'off'; }
  var fwSel = main.querySelector('#quizfrom'), fwOpt = fwSel && fwSel.querySelector('option[value="0"]'),
      fwBefore = fwOpt && fwOpt.previousElementSibling;
  function fwSync() {
    if (!fwOpt) return;
    if (fwIn() && fwOpt.parentNode) {
      if (fwSel.value === '0') fwSel.value = '';
      fwSel.removeChild(fwOpt);
    } else if (!fwIn() && !fwOpt.parentNode) {
      fwSel.insertBefore(fwOpt, fwBefore ? fwBefore.nextSibling : fwSel.firstChild);
    }
  }
  fwSync();
  document.addEventListener('ub:settings', function (ev) { if (ev.detail.key === 'foreword') fwSync(); });
  function draw() {
    var from = main.querySelector('#quizfrom').value, part = {};
    D.papers.forEach(function (p) { part[p.n] = p.part || (fwIn() ? 1 : 0); });
    var pool = D.q.filter(function (q) { return from === '' || String(part[q.p]) === from; });
    return shuffle(pool.slice()).slice(0, 10);
  }
  function progress() {
    var s = load();
    D.papers.forEach(function (p) {
      if (!(p.n in s.best)) return;
      // The Foreword's row stands twice (quiz.html).
      Array.prototype.forEach.call(main.querySelectorAll('.qtoc li[data-n="' + p.n + '"] i'), function (i) {
        i.innerHTML = T('{r} of {n}', { r: s.best[p.n], n: p.count });
        i.classList.toggle('done', s.best[p.n] === p.count);
      });
    });
  }

  // ---- taps and keys ----------------------------------------------------------------
  if (run) run.addEventListener('click', function (ev) {
    var b = ev.target.closest('button');
    if (!b || !R) return;
    if (b.classList.contains('qopt')) choose(+b.dataset.k);
    else if (b.classList.contains('qcheck')) { if (R.chosen) judge(); }
    else if (b.classList.contains('qnext')) next();
    else if (b.classList.contains('qagain')) start(R.paper === null ? draw() : shuffle(D.q.slice()), R.paper);
  });
  // 1 to 9 choose an answer; Enter checks, or goes on.
  document.addEventListener('keydown', function (ev) {
    if (!R || ev.ctrlKey || ev.metaKey || ev.altKey || /^(INPUT|SELECT|TEXTAREA)$/.test(ev.target.tagName) ||
        ev.target.closest('dialog')) return;
    var k = '123456789'.indexOf(ev.key);
    if (k >= 0 && !R.done && R.qs[R.i] && k < R.qs[R.i].a.length) { ev.preventDefault(); choose(R.order[k]); }
    else if (ev.key === 'Enter' && ev.target.tagName !== 'A' && ev.target.tagName !== 'BUTTON') {
      if (!R.done && R.chosen && R.qs[R.i] && bits(R.qs[R.i].m) > 1) { ev.preventDefault(); judge(); }
      else if (R.done && run.querySelector('.qnext')) { ev.preventDefault(); next(); }
    }
  });

  if (main.classList.contains('quizboard')) { drawBoard(); return; }
  if (!D) return;
  if ('paper' in D) start(shuffle(D.q.slice()), D.paper);
  else {
    progress();
    main.querySelector('#quizrnd').addEventListener('submit', function (ev) {
      ev.preventDefault();
      start(draw(), null);
    });
  }
})();
