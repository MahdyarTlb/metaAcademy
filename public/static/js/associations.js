/* بخش انجمن‌ها — تعامل‌های سبک (بدون وابستگی). بدون JS هم همه‌ی محتوا قابل‌دسترس است. */
(function () {
  'use strict';

  /* تب‌های پنل: <div data-ax-tabs data-initial="posts"> + [role=tab][data-target] + .ax-tabpanel[id] */
  function initTabs() {
    var wrap = document.querySelector('[data-ax-tabs]');
    if (!wrap) return;
    var tabs = [].slice.call(wrap.querySelectorAll('[role="tab"]'));
    var panels = [].slice.call(document.querySelectorAll('.ax-tabpanel'));
    if (!tabs.length || !panels.length) return;

    function show(id, push) {
      var found = false;
      panels.forEach(function (p) {
        var on = p.id === id;
        p.classList.toggle('is-active', on);
        if (on) found = true;
      });
      if (!found) return false;
      tabs.forEach(function (t) {
        t.setAttribute('aria-selected', t.getAttribute('data-target') === id ? 'true' : 'false');
      });
      if (push && history.replaceState) history.replaceState(null, '', '#' + id);
      return true;
    }

    tabs.forEach(function (t) {
      t.addEventListener('click', function () { show(t.getAttribute('data-target'), true); });
      t.addEventListener('keydown', function (e) {
        var i = tabs.indexOf(t);
        if (e.key === 'ArrowLeft') { tabs[(i + 1) % tabs.length].focus(); }   // RTL: چپ = بعدی
        if (e.key === 'ArrowRight') { tabs[(i - 1 + tabs.length) % tabs.length].focus(); }
      });
    });

    [].forEach.call(document.querySelectorAll('[data-ax-goto]'), function (a) {
      a.addEventListener('click', function (e) { e.preventDefault(); show(a.getAttribute('data-ax-goto'), true); window.scrollTo({ top: wrap.offsetTop - 80, behavior: 'smooth' }); });
    });

    var initial = wrap.getAttribute('data-initial') || '';
    var hash = (location.hash || '').replace('#', '');
    if (!(hash && show(hash, false))) {
      if (!(initial && show(initial, false))) show(tabs[0].getAttribute('data-target'), false);
    }
  }

  /* کپی کد تخفیف */
  function initCopy() {
    [].forEach.call(document.querySelectorAll('[data-copy]'), function (btn) {
      btn.addEventListener('click', function () {
        var text = btn.getAttribute('data-copy');
        if (!text) return;
        var done = function () {
          var old = btn.textContent;
          btn.textContent = 'کپی شد ✓';
          setTimeout(function () { btn.textContent = old; }, 1500);
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(done);
        } else {
          var ta = document.createElement('textarea');
          ta.value = text; document.body.appendChild(ta); ta.select();
          try { document.execCommand('copy'); done(); } catch (e) { /* noop */ }
          document.body.removeChild(ta);
        }
      });
    });
  }

  /* تأیید قبل از ارسال فرم‌های حساس */
  function initConfirm() {
    [].forEach.call(document.querySelectorAll('form[data-confirm]'), function (f) {
      f.addEventListener('submit', function (e) {
        if (!window.confirm(f.getAttribute('data-confirm'))) e.preventDefault();
      });
    });
  }

  /* پیش‌نمایش تصویر پوستر */
  function initPreview() {
    var input = document.querySelector('input[type="file"][name="poster_image"]');
    var wrap = document.getElementById('poster-preview-wrap');
    var img = document.getElementById('poster-preview-img');
    if (!input || !wrap || !img) return;
    input.addEventListener('change', function () {
      var file = input.files && input.files[0];
      if (!file) return;
      img.src = URL.createObjectURL(file);
      wrap.hidden = false;
    });
  }

  /* شمارنده‌ی کاراکتر برای textareaهای دارای maxlength */
  function initCounters() {
    [].forEach.call(document.querySelectorAll('textarea[maxlength]'), function (ta) {
      var max = parseInt(ta.getAttribute('maxlength'), 10);
      if (!max) return;
      var c = document.createElement('div');
      c.className = 'ax-counter';
      ta.parentNode.appendChild(c);
      var upd = function () { c.textContent = ta.value.length + ' / ' + max; };
      ta.addEventListener('input', upd); upd();
    });
  }

  /* جستجو و فیلتر شهر در فهرست انجمن‌ها */
  function initDirectoryFilter() {
    var list = document.getElementById('ax-assoc-grid');
    if (!list) return;
    var cards = [].slice.call(list.querySelectorAll('[data-search]'));
    var q = document.getElementById('ax-search');
    var city = document.getElementById('ax-city');
    var count = document.getElementById('ax-count');
    var empty = document.getElementById('ax-filter-empty');

    if (city) {
      var cities = {};
      cards.forEach(function (c) { var v = (c.getAttribute('data-city') || '').trim(); if (v) cities[v] = true; });
      Object.keys(cities).sort(function (a, b) { return a.localeCompare(b, 'fa'); }).forEach(function (v) {
        var o = document.createElement('option'); o.value = v; o.textContent = v; city.appendChild(o);
      });
    }
    function norm(s) { return (s || '').toLowerCase().replace(/ي/g, 'ی').replace(/ك/g, 'ک').replace(/\u200c/g, ' '); }
    function apply() {
      var term = norm(q ? q.value.trim() : '');
      var cv = city ? city.value : '';
      var shown = 0;
      cards.forEach(function (c) {
        var ok = (!term || norm(c.getAttribute('data-search')).indexOf(term) !== -1) &&
                 (!cv || c.getAttribute('data-city') === cv);
        c.hidden = !ok;
        if (ok) shown += 1;
      });
      if (count) count.textContent = String(shown).replace(/\d/g, function (d) { return '۰۱۲۳۴۵۶۷۸۹'.charAt(d); });
      if (empty) empty.hidden = shown !== 0;
    }
    if (q) q.addEventListener('input', apply);
    if (city) city.addEventListener('change', apply);
  }

  /* نمایش نرم کارت‌ها هنگام اسکرول */
  function initReveal() {
    var items = [].slice.call(document.querySelectorAll('.ax-reveal'));
    if (!items.length) return;
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce || !('IntersectionObserver' in window)) {
      items.forEach(function (i) { i.classList.add('is-in'); });
      return;
    }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); }
      });
    }, { rootMargin: '0px 0px -40px 0px' });
    items.forEach(function (i) { io.observe(i); });
  }

  function init() {
    initTabs(); initCopy(); initConfirm(); initPreview(); initCounters(); initDirectoryFilter(); initReveal();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
