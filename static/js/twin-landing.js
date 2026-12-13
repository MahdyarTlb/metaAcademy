/* صفحه‌ی ارائه‌ی همزاد دیجیتال: ناوبری، افکت ظاهرشدن، دموی فراموشی و نقشه‌ی مهارت */
(function () {
  'use strict';
  var cfgEl = document.getElementById('twin-config');
  var CFG = cfgEl ? JSON.parse(cfgEl.textContent) : { decay: 0.97, strong: 0.7, mid: 0.4, prereq: 0.5, review_days: 7 };
  var NS = 'http://www.w3.org/2000/svg';
  var fa = function (n) { return String(n).replace(/\d/g, function (d) { return '۰۱۲۳۴۵۶۷۸۹'[d]; }); };
  var el = function (name, attrs, parent) {
    var e = document.createElementNS(NS, name);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(e);
    return e;
  };
  var status = function (m, attempts) {
    if (attempts === 0) return 'new';
    return m >= CFG.strong ? 'strong' : m >= CFG.mid ? 'mid' : 'weak';
  };
  var LABEL = { strong: 'قوی', mid: 'متوسط', weak: 'ضعیف', new: 'شروع‌نشده' };

  /* ── ناوبری اسلایدها + ظاهرشدن ── */
  var slides = [].slice.call(document.querySelectorAll('[data-slide]'));
  var dotsBox = document.getElementById('tlDots');
  var bar = document.querySelector('.tl-progress i');
  if (dotsBox) {
    slides.forEach(function (s, i) {
      if (!s.id) s.id = 'slide-' + (i + 1);
      var a = document.createElement('a');
      a.href = '#' + s.id; a.setAttribute('aria-label', s.getAttribute('data-title') || ('اسلاید ' + (i + 1)));
      a.innerHTML = '<span>' + (s.getAttribute('data-title') || '') + '</span>';
      dotsBox.appendChild(a);
    });
  }
  var dots = dotsBox ? [].slice.call(dotsBox.children) : [];
  if ('IntersectionObserver' in window) {
    var spy = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (e.isIntersecting) { var i = slides.indexOf(e.target); dots.forEach(function (d, j) { d.classList.toggle('on', i === j); }); }
      });
    }, { rootMargin: '-45% 0px -45% 0px' });
    slides.forEach(function (s) { spy.observe(s); });
    var rv = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); rv.unobserve(e.target); } });
    }, { threshold: 0.12 });
    document.querySelectorAll('.rv').forEach(function (n) { rv.observe(n); });
  } else {
    document.querySelectorAll('.rv').forEach(function (n) { n.classList.add('in'); });
  }
  window.addEventListener('scroll', function () {
    if (!bar) return;
    var h = document.documentElement; var p = h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight);
    bar.style.width = Math.min(100, Math.max(0, p * 100)) + '%';
  }, { passive: true });

  /* ── دموی فراموشی ── */
  var dcSvg = document.getElementById('dcSvg');
  if (dcSvg) {
    var X0 = 44, X1 = 500, Y0 = 18, Y1 = 214, DMAX = 30;
    var sx = function (d) { return X0 + (d / DMAX) * (X1 - X0); };
    var sy = function (m) { return Y0 + (1 - m) * (Y1 - Y0); };
    var defs = el('defs', {}, dcSvg);
    var g = el('linearGradient', { id: 'dcG', x1: 0, x2: 1, y1: 0, y2: 0 }, defs);
    el('stop', { offset: 0, 'stop-color': '#5eead4' }, g); el('stop', { offset: 1, 'stop-color': '#ff8a5c' }, g);
    var ga = el('linearGradient', { id: 'dcA', x1: 0, x2: 0, y1: 0, y2: 1 }, defs);
    el('stop', { offset: 0, 'stop-color': '#5eead4', 'stop-opacity': .25 }, ga); el('stop', { offset: 1, 'stop-color': '#5eead4', 'stop-opacity': 0 }, ga);
    [[CFG.strong, 'قوی', '#5eead4'], [CFG.mid, 'متوسط', '#ffc857']].forEach(function (t) {
      el('line', { x1: X0, x2: X1, y1: sy(t[0]), y2: sy(t[0]), stroke: t[2], 'stroke-opacity': .45, 'stroke-dasharray': '4 6' }, dcSvg);
      var tx = el('text', { x: X0 - 8, y: sy(t[0]) + 4, 'text-anchor': 'end', class: 'dc-lbl' }, dcSvg); tx.textContent = t[1];
    });
    el('line', { x1: X0, x2: X1, y1: Y1, y2: Y1, class: 'dc-axis' }, dcSvg);
    [0, 7, 14, 21, 30].forEach(function (d) {
      var t = el('text', { x: sx(d), y: Y1 + 18, 'text-anchor': 'middle', class: 'dc-lbl' }, dcSvg); t.textContent = fa(d) + ' روز';
    });
    var area = el('path', { class: 'dc-area' }, dcSvg), line = el('path', { class: 'dc-line' }, dcSvg);
    var rvLine = el('line', { y1: Y0, y2: Y1, stroke: '#ffc857', 'stroke-opacity': .6, 'stroke-dasharray': '3 5' }, dcSvg);
    var mark = el('circle', { r: 7, fill: '#ff8a5c', stroke: '#15162a', 'stroke-width': 3 }, dcSvg);
    var m0In = document.getElementById('dcM0'), dIn = document.getElementById('dcDays');
    var out = { m0: document.getElementById('dcM0v'), d: document.getElementById('dcDv'), now: document.getElementById('dcNow'),
                st: document.getElementById('dcSt'), note: document.getElementById('dcNote') };
    var drawDecay = function () {
      var m0 = +m0In.value / 100, days = +dIn.value, pts = [];
      for (var d = 0; d <= DMAX; d++) pts.push([sx(d), sy(m0 * Math.pow(CFG.decay, d))]);
      var path = 'M' + pts.map(function (p) { return p[0].toFixed(1) + ' ' + p[1].toFixed(1); }).join(' L');
      line.setAttribute('d', path); area.setAttribute('d', path + ' L' + X1 + ' ' + Y1 + ' L' + X0 + ' ' + Y1 + ' Z');
      var m = m0 * Math.pow(CFG.decay, days);
      mark.setAttribute('cx', sx(days)); mark.setAttribute('cy', sy(m));
      rvLine.setAttribute('x1', sx(CFG.review_days)); rvLine.setAttribute('x2', sx(CFG.review_days));
      var st = status(m, 1);
      out.m0.textContent = fa(Math.round(m0 * 100)) + '٪'; out.d.textContent = fa(days) + ' روز';
      out.now.textContent = fa(Math.round(m * 100)) + '٪';
      out.st.textContent = LABEL[st]; out.st.className = 'tl-st st-' + st;
      var needReview = days >= CFG.review_days && (m0 - m) >= 0.05;
      out.note.textContent = needReview
        ? 'همزاد پیشنهاد مرور می‌دهد: از آخرین تمرین ' + fa(days) + ' روز گذشته و تسلط افت کرده است.'
        : days === 0 ? 'همین الان تمرین کرده‌ای؛ تسلط روی مقدار ثبت‌شده است.' : 'هنوز زود است؛ مرور بعد از ' + fa(CFG.review_days) + ' روز بدون تمرین پیشنهاد می‌شود.';
    };
    m0In.addEventListener('input', drawDecay); dIn.addEventListener('input', drawDecay); drawDecay();
  }

  /* ── نقشه‌ی مهارت (نمونه‌ی ساده‌شده‌ی منطق پیش‌نیاز) ── */
  var skSvg = document.getElementById('skSvg');
  if (skSvg) {
    var NODES = [
      { id: 'var', t: 'متغیر', x: 70, y: 150, pre: [] },
      { id: 'if', t: 'شرط', x: 190, y: 70, pre: ['var'] },
      { id: 'loop', t: 'حلقه', x: 190, y: 230, pre: ['var'] },
      { id: 'fn', t: 'تابع', x: 320, y: 150, pre: ['if', 'loop'] },
      { id: 'list', t: 'لیست', x: 320, y: 270, pre: ['loop'] },
      { id: 'cls', t: 'کلاس', x: 450, y: 80, pre: ['fn'] },
      { id: 'clo', t: 'Closure', x: 450, y: 220, pre: ['fn'] }
    ];
    var by = {}; NODES.forEach(function (n) { n.x = 520 - n.x; n.m = 0; n.a = 0; by[n.id] = n; });   // جریان راست‌به‌چپ
    var edgeLayer = el('g', {}, skSvg), nodeLayer = el('g', {}, skSvg);
    var edges = [];
    NODES.forEach(function (n) { n.pre.forEach(function (p) {
      var dir = n.x >= by[p].x ? 1 : -1;
      edges.push({ from: by[p], to: n, e: el('path', { class: 'sk-edge', d: 'M' + by[p].x + ' ' + by[p].y + ' C' + (by[p].x + 60 * dir) + ' ' + by[p].y + ' ' + (n.x - 60 * dir) + ' ' + n.y + ' ' + n.x + ' ' + n.y }, edgeLayer) });
    }); });
    var msg = document.getElementById('skMsg');
    var hexPts = function (r) { var s = []; for (var k = 0; k < 6; k++) { var a = (Math.PI / 180) * (60 * k - 90); s.push((r * Math.cos(a)).toFixed(1) + ',' + (r * Math.sin(a)).toFixed(1)); } return s.join(' '); };
    var unlocked = function (n) { return n.pre.every(function (p) { return by[p].m >= CFG.prereq; }); };
    NODES.forEach(function (n) {
      var g2 = el('g', { class: 'sk-node', transform: 'translate(' + n.x + ' ' + n.y + ')', tabindex: 0, role: 'button' }, nodeLayer);
      el('polygon', { class: 'hexa-bg', points: hexPts(34) }, g2);
      el('polygon', { class: 'hexa', points: hexPts(34) }, g2);
      var t1 = el('text', { y: -2, 'text-anchor': 'middle' }, g2); t1.textContent = n.t;
      var t2 = el('text', { y: 14, 'text-anchor': 'middle', class: 'pc' }, g2);
      n.g = g2; n.pc = t2;
      var act = function () { practice(n); };
      g2.addEventListener('click', act);
      g2.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); act(); } });
    });
    var say = function (html) { msg.innerHTML = html; };
    var render = function () {
      NODES.forEach(function (n) {
        var st = status(n.m, n.a), ok = unlocked(n);
        n.g.setAttribute('class', 'sk-node s-' + st + (ok ? '' : ' locked'));
        n.g.setAttribute('aria-label', n.t + ' — ' + LABEL[st] + (ok ? '' : ' (قفل: پیش‌نیاز کافی نیست)'));
        n.pc.textContent = n.a ? fa(Math.round(n.m * 100)) + '٪' : (ok ? '—' : '🔒');
      });
      edges.forEach(function (ed) { ed.e.setAttribute('class', 'sk-edge' + (ed.from.m >= CFG.prereq ? ' on' : '')); });
    };
    var practice = function (n) {
      if (!unlocked(n)) {
        n.g.classList.remove('shake'); void n.g.getBoundingClientRect(); n.g.classList.add('shake');
        var need = n.pre.filter(function (p) { return by[p].m < CFG.prereq; }).map(function (p) { return '«' + by[p].t + '»'; }).join(' و ');
        say('همزاد می‌گوید: برای «<b>' + n.t + '</b>» اول باید در ' + need + ' به تسلط ' + fa(Math.round(CFG.prereq * 100)) + '٪ برسی.');
        return;
      }
      n.a += 1; n.m = Math.min(1, n.m + 0.3);
      render();
      var st = status(n.m, n.a);
      var nextOpen = NODES.filter(function (x) { return x.a === 0 && unlocked(x) && x.pre.indexOf(n.id) > -1; });
      say('«<b>' + n.t + '</b>» الان ' + fa(Math.round(n.m * 100)) + '٪ (' + LABEL[st] + ').' + (nextOpen.length ? ' قفل «' + nextOpen.map(function (x) { return x.t; }).join('، ') + '» باز شد.' : ''));
    };
    document.getElementById('skReset').addEventListener('click', function () {
      NODES.forEach(function (n) { n.m = 0; n.a = 0; }); render(); say('نقشه از نو شروع شد. روی «متغیر» بزن.');
    });
    render(); say('روی یک مفهوم بزن تا تمرینش کنی؛ قفل‌ها بر اساس پیش‌نیاز باز می‌شوند.');
  }
})();
