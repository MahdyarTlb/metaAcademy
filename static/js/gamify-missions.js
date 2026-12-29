/* ═══════════════════════════════════════════════════════
   تب «مأموریت‌ها»: ویرایشگر کد، اجرای تست، راهنما، ثبت پاسخ

   جریان کار:
   ۱) «اجرا و تست»: کد داخل Web Worker مرورگر روی تست‌های دیدنی اجرا می‌شود
      (فوری و بدون بار روی سرور، هیچ‌چیز ثبت نمی‌شود).
   ۲) «ثبت پاسخ»: فقط بعد از موفقیت در مرحله‌ی ۱ فعال می‌شود. سرور کد را روی
      همه‌ی تست‌ها (از جمله مخفی‌ها) اجرا می‌کند و فقط نتیجه‌ی سرور حساب می‌شود.

   وابسته به gamify.js (ParseXGame). همه‌ی متن‌ها با textContent درج می‌شوند.
   ═══════════════════════════════════════════════════════ */
(function () {
  'use strict';

  var G = window.ParseXGame;
  if (!G) return;
  var config = G.config;
  var el = G.el, clear = G.clear, fa = G.fa;

  var RUN_TIMEOUT_MS = 2500;
  var DIFFICULTY = ['', 'آسان', 'متوسط', 'سخت'];

  var view = null;        // ارجاع به عناصر رابط فعلی
  var selectedId = null;
  var editor = null;
  var lastRun = {};       // challengeId → {code, results, passed}
  var submitState = {};   // challengeId → {result, error}
  var openedAt = 0;
  var workerBroken = false;

  // ─── ابزارها ───
  function storageKey(id) { return 'px-draft:' + config.enrollment_id + ':' + id; }

  function readDraft(id) {
    try { return window.localStorage.getItem(storageKey(id)); } catch (e) { return null; }
  }
  function writeDraft(id, code) {
    try { window.localStorage.setItem(storageKey(id), code); } catch (e) { /* حالت خصوصی */ }
  }
  function removeDraft(id) {
    try { window.localStorage.removeItem(storageKey(id)); } catch (e) { /* ignore */ }
  }

  function challengeById(id) {
    return (G.state ? G.state.challenges : []).filter(function (c) { return c.id === id; })[0] || null;
  }

  // متن مأموریت: نشانه‌گذاری امن (بک‌تیک، بلوک کد، پررنگ، فهرست) با ایزوله‌سازی جهت RTL/LTR.
  // رندر اصلی در px-rich.js است؛ اگر بارگذاری نشد، همان رفتار ساده‌ی قبلی.
  function richText(container, text) {
    if (window.PXRich) { container.innerHTML = window.PXRich.render(text); return; }
    String(text || '').split('\n').forEach(function (line) {
      if (!line.trim()) return;
      var p = el('p');
      line.split('`').forEach(function (part, i) {
        if (!part) return;
        p.appendChild(i % 2 ? el('code', null, part) : document.createTextNode(part));
      });
      container.appendChild(p);
    });
  }

  // ─── ویرایشگر (بارگذاری تنبل؛ در صورت خطا textarea ساده) ───
  var editorLoader = null;
  function loadEditorLib() {
    if (window.PXEditor) return Promise.resolve();
    if (!editorLoader) {
      editorLoader = new Promise(function (resolve, reject) {
        var script = document.createElement('script');
        script.src = config.assets.editor;
        script.onload = resolve;
        script.onerror = function () { reject(new Error('editor')); };
        document.head.appendChild(script);
      });
    }
    return editorLoader;
  }

  function textareaEditor(parent, options) {
    var area = document.createElement('textarea');
    area.className = 'gm-fallback-editor';
    area.spellcheck = false;
    area.value = options.doc || '';
    area.setAttribute('aria-label', 'ویرایشگر کد جاوااسکریپت');
    area.addEventListener('input', function () { if (options.onChange) options.onChange(area.value); });
    area.addEventListener('keydown', function (event) {
      if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
        event.preventDefault();
        if (options.onRun) options.onRun();
      }
    });
    parent.appendChild(area);
    return {
      getValue: function () { return area.value; },
      setValue: function (text) { area.value = text; if (options.onChange) options.onChange(text); },
      focus: function () { area.focus(); },
      destroy: function () { if (area.parentNode) area.parentNode.removeChild(area); },
      setReadOnly: function (flag) { area.readOnly = !!flag; }
    };
  }

  function mountEditor(parent, options) {
    return loadEditorLib().then(function () {
      return window.PXEditor.create(parent, options);
    }, function () {
      return textareaEditor(parent, options);
    });
  }

  // ─── اجرا در Web Worker ───
  function runInWorker(code, tests, calls) {
    return new Promise(function (resolve) {
      var worker;
      try {
        worker = new Worker(config.assets.runner);
      } catch (e) {
        workerBroken = true;
        return resolve({ broken: true });
      }
      var done = false;
      var finish = function (payload) {
        if (done) return;
        done = true;
        clearTimeout(timer);
        worker.terminate();
        resolve(payload);
      };
      var timer = setTimeout(function () {
        finish({ timeout: true });
      }, RUN_TIMEOUT_MS);
      worker.onmessage = function (event) { finish(event.data); };
      worker.onerror = function () { workerBroken = true; finish({ broken: true }); };
      worker.postMessage({ id: 1, code: code, calls: calls || [], tests: tests.map(function (t) { return { js: t.code }; }) });
    });
  }

  // ═══════════════════════════════════════════════════════
  //  پنل
  // ═══════════════════════════════════════════════════════
  // مأموریتی که از تب همزاد/کارت کناری ویدیو پیشنهاد شده
  function takePending() {
    var id = G.pendingChallenge;
    G.pendingChallenge = null;
    return id ? challengeById(id) : null;
  }

  G.registerPanel('missions', {
    init: function (container) {
      if (!config.session_open) return G.closedMessage(container);
      load(container);
    },
    show: function () {
      if (!view || !G.state) return;
      var wanted = takePending();
      if (wanted) select(wanted.id);
    }
  });

  function load(container) {
    G.showLoading(container);
    G.request(G.urlFor('state')).then(function (data) {
      G.state = data;
      G.renderProfile(data.profile);
      updateTabCount();
      if (!data.challenges.length) {
        clear(container).appendChild(G.stateBox('🧩', 'برای این جلسه هنوز مأموریتی تعریف نشده', 'به‌زودی اضافه می‌شود.'));
        return;
      }
      build(container);
      var first = takePending() || data.challenges.filter(function (c) { return !c.solved; })[0] || data.challenges[0];
      select(first.id);
    }).catch(function (error) {
      G.showError(container, error, function () { load(container); });
    });
  }

  function updateTabCount() {
    var list = G.state.challenges;
    var solved = list.filter(function (c) { return c.solved; }).length;
    G.setTabCount('missions', list.length ? fa(solved) + ' از ' + fa(list.length) : '');
  }

  function build(container) {
    clear(container);
    var layout = el('div', 'gm-quest');
    var main = el('div', 'gm-quest-main');
    var side = el('div', 'gm-quest-side');
    layout.appendChild(main);
    layout.appendChild(side);
    container.appendChild(layout);

    var listCard = el('div', 'gm-card');
    var head = el('div', 'gm-head');
    head.appendChild(el('h2', null, '📋 مأموریت‌های این جلسه'));
    listCard.appendChild(head);
    var list = el('ul', 'gm-quest-list');
    listCard.appendChild(list);
    var impact = el('div', 'gm-card gm-impact');
    impact.hidden = true;
    side.appendChild(listCard);
    side.appendChild(impact);

    view = { main: main, list: list, impact: impact };
    renderList();
  }

  function renderList() {
    clear(view.list);
    G.state.challenges.forEach(function (c, index) {
      var item = el('li');
      var button = el('button', 'gm-quest-item' + (c.id === selectedId ? ' is-active' : '') + (c.solved ? ' is-done' : ''));
      button.type = 'button';
      button.setAttribute('aria-current', c.id === selectedId ? 'true' : 'false');
      var info = el('div', 'gm-quest-item-info');
      info.appendChild(el('div', 'gm-item-title', c.title));
      info.appendChild(el('div', 'gm-item-sub', DIFFICULTY[c.difficulty] || ''));
      button.appendChild(info);
      button.appendChild(el('span', 'gm-quest-xp', '+' + fa(c.xp) + ' XP'));
      button.appendChild(el('span', 'gm-quest-dot', c.solved ? '✓' : ''));
      button.addEventListener('click', function () { select(c.id); });
      item.appendChild(button);
      view.list.appendChild(item);
    });
  }

  // ─── انتخاب مأموریت ───
  function select(id) {
    var challenge = challengeById(id);
    if (!challenge) return;
    selectedId = id;
    openedAt = Date.now();
    if (editor) { editor.destroy(); editor = null; }
    renderList();
    view.impact.hidden = !(submitState[id] && submitState[id].result);
    if (!view.impact.hidden) renderImpact(submitState[id].result);

    var index = G.state.challenges.indexOf(challenge) + 1;
    var main = clear(view.main);

    // سربرگ مأموریت
    var head = el('div', 'gm-card gm-mission-head');
    var title = el('div', 'gm-mission-title');
    title.appendChild(el('h2', null, '⚔️ مأموریت ' + fa(index) + ': ' + challenge.title));
    title.appendChild(el('span', 'gm-pill gm-diff-' + challenge.difficulty, DIFFICULTY[challenge.difficulty] || ''));
    title.appendChild(el('span', 'gm-pill gm-pill-xp', '+' + fa(challenge.xp) + ' XP'));
    head.appendChild(title);
    var desc = el('div', 'gm-mission-desc');
    richText(desc, challenge.description);
    head.appendChild(desc);
    main.appendChild(head);

    // ویرایشگر
    var card = el('div', 'gm-editor-card');
    var chrome = el('div', 'gm-editor-chrome');
    chrome.appendChild(el('span', 'gm-dots'));
    chrome.appendChild(el('span', 'gm-filename', 'challenge-' + index + '.js'));
    card.appendChild(chrome);
    var mount = el('div', 'gm-editor-mount');
    mount.setAttribute('dir', 'ltr');
    card.appendChild(mount);
    main.appendChild(card);

    // دکمه‌ها
    var actions = el('div', 'gm-actions');
    var runBtn = button(challenge.compare ? '▶ اجرای کد' : '▶ اجرا و تست', 'gm-btn gm-btn-primary');
    var submitBtn = button(challenge.compare ? '✓ ثبت و بررسی' : '✓ ثبت پاسخ', 'gm-btn gm-btn-submit');
    var hintBtn = button('', 'gm-btn gm-btn-ghost gm-btn-hint');
    var resetBtn = button('↺ بازنشانی', 'gm-btn gm-btn-ghost');
    var info = el('span', 'gm-actions-info');
    actions.appendChild(runBtn);
    actions.appendChild(submitBtn);
    if (challenge.has_hint) actions.appendChild(hintBtn);
    actions.appendChild(resetBtn);
    actions.appendChild(info);
    main.appendChild(actions);

    var hintBox = el('div', 'gm-hint-box');
    main.appendChild(hintBox);
    var banner = el('div', 'gm-banner');
    banner.setAttribute('role', 'status');
    banner.hidden = true;
    main.appendChild(banner);
    var results = el('div', 'gm-card gm-results');
    main.appendChild(results);

    var ui = {
      challenge: challenge, runBtn: runBtn, submitBtn: submitBtn, hintBtn: hintBtn, resetBtn: resetBtn,
      info: info, hintBox: hintBox, banner: banner, results: results, busy: false
    };
    view.ui = ui;

    runBtn.addEventListener('click', function () { runLocal(ui); });
    submitBtn.addEventListener('click', function () { submit(ui); });
    hintBtn.addEventListener('click', function () { askHint(ui); });
    resetBtn.addEventListener('click', function () {
      if (!window.confirm('کد به حالت اولیه برمی‌گردد. مطمئنی؟')) return;
      removeDraft(challenge.id);
      if (editor) editor.setValue(challenge.starter_code || '');
      delete lastRun[challenge.id];
      renderResults(ui);
      refreshButtons(ui);
    });

    renderHint(ui);
    renderResults(ui);
    renderBanner(ui);
    refreshButtons(ui);

    var draft = readDraft(challenge.id);
    var token = selectedId;
    mountEditor(mount, {
      doc: draft !== null ? draft : (challenge.starter_code || ''),
      onChange: function (code) {
        if (token !== selectedId) return;
        writeDraft(challenge.id, code);
        refreshButtons(ui);
      },
      onRun: function () { runLocal(ui); }
    }).then(function (instance) {
      if (token !== selectedId) { instance.destroy(); return; }
      editor = instance;
      refreshButtons(ui);
    });
  }

  function button(text, className) {
    var b = el('button', className, text);
    b.type = 'button';
    return b;
  }

  function currentCode() { return editor ? editor.getValue() : ''; }

  // ─── وضعیت دکمه‌ها ───
  function refreshButtons(ui) {
    var c = ui.challenge;
    var run = lastRun[c.id];
    var passedNow = !!(run && run.passed && run.code === currentCode());
    ui.runBtn.disabled = ui.busy || !editor;
    ui.submitBtn.disabled = ui.busy || !editor || !(c.compare || passedNow || workerBroken);
    ui.submitBtn.title = ui.submitBtn.disabled && !ui.busy ? 'اول «اجرا و تست» را بزن و همه‌ی تست‌ها را رد کن.' : '';
    ui.resetBtn.disabled = ui.busy;
    ui.hintBtn.disabled = ui.busy || !!c.hint;
    ui.hintBtn.textContent = c.hint
      ? '💡 راهنما دریافت شد'
      : (c.solved ? '💡 راهنما (رایگان)' : '💡 راهنما (' + fa(c.hint_cost) + ' XP)');
    var parts = [];
    parts.push(c.solved ? 'حل شده ✓' : 'تلاش ' + fa(c.attempts + 1));
    parts.push(c.hint ? 'با راهنما' : 'بدون راهنما');
    ui.info.textContent = parts.join(' · ');
  }

  function setBusy(ui, busy) {
    ui.busy = busy;
    ui.runBtn.classList.toggle('is-loading', busy);
    refreshButtons(ui);
  }

  // ─── اجرای محلی ───
  function visibleTests(c) { return c.tests.filter(function (t) { return !t.hidden && t.code; }); }

  function runLocal(ui) {
    if (ui.busy || !editor) return;
    var c = ui.challenge;
    var code = currentCode();
    var tests = visibleTests(c);
    submitState[c.id] = submitState[c.id] || {};
    submitState[c.id].error = null;
    submitState[c.id].showServer = false;
    setBusy(ui, true);
    runInWorker(code, tests, c.calls).then(function (outcome) {
      var entry = { code: code, passed: false, results: null, note: null };
      if (outcome.broken) {
        entry.note = 'اجرای آزمایشی در این مرورگر ممکن نیست؛ می‌توانی مستقیم ثبت کنی.';
      } else if (outcome.timeout) {
        entry.note = 'اجرا خیلی طول کشید (حلقه‌ی بی‌پایان؟).';
        entry.results = tests.map(function () { return { ok: false, message: entry.note }; });
      } else {
        entry.logs = outcome.logs || [];
        entry.calls = outcome.calls || [];
        entry.vars = outcome.vars || [];
        entry.loadError = outcome.loadError;
        entry.results = outcome.results;
        entry.passed = outcome.results.every(function (r) { return r.ok; });
      }
      lastRun[c.id] = entry;
      if (selectedId === c.id) {
        setBusy(ui, false);
        renderResults(ui);
        ui.banner.hidden = true;
      }
    });
  }

  // ─── نتیجه‌ی تست‌ها ───
  function testRow(description, status, detail, mono) {
    var row = el('div', 'gm-test is-' + status);
    var icon = { pass: '✓', fail: '✗', pending: '○', hidden: '🔒' }[status];
    row.appendChild(el('span', 'gm-test-icon', icon));
    var body = el('div', 'gm-test-body');
    body.appendChild(el('div', 'gm-test-desc', description));
    if (mono) body.appendChild(el('code', 'gm-test-code', mono));
    if (detail) body.appendChild(el('div', 'gm-test-detail', detail));
    row.appendChild(body);
    return row;
  }

  function shortCode(code) {
    if (!code) return '';
    var oneLine = code.replace(/\s+/g, ' ').trim();
    return oneLine.length > 90 ? oneLine.slice(0, 90) + '…' : oneLine;
  }

  function renderResults(ui) {
    var c = ui.challenge;
    var box = clear(ui.results);
    var server = submitState[c.id] && submitState[c.id].result && submitState[c.id].showServer
      ? submitState[c.id].result.tests : null;
    var local = lastRun[c.id];
    var head = el('div', 'gm-results-head');
    head.appendChild(el('h3', null, 'نتیجه تست‌ها'));
    var summary = el('span', 'gm-results-summary');
    head.appendChild(summary);
    box.appendChild(head);

    var rows = el('div', 'gm-tests');
    box.appendChild(rows);

    // مأموریت‌های مقایسه‌ای: بعد از ثبت، نتیجه‌ی تک‌تک موردها
    if (c.compare && server) {
      renderChecks(head, summary, box, rows, server);
      return;
    }

    // قبل از ثبت فقط خروجی کد نشان داده می‌شود
    if (c.compare && !server) {
      head.firstChild.textContent = 'خروجی کد';
      if (!local) {
        box.appendChild(el('p', 'gm-note', '«اجرای کد» خروجی را نشان می‌دهد و «ثبت و بررسی» آن را تصحیح می‌کند. (Ctrl+Enter)'));
        return;
      }
      renderOutput(box, rows, local);
      return;
    }

    if (server) {
      var okCount = server.filter(function (t) { return t.passed; }).length;
      summary.textContent = fa(okCount) + ' از ' + fa(server.length) + ' موفق (نتیجه‌ی سرور)';
      summary.className = 'gm-results-summary ' + (okCount === server.length ? 'is-ok' : 'is-bad');
      server.forEach(function (t, i) {
        var original = c.tests[i];
        var status = t.passed ? 'pass' : 'fail';
        var detail = t.passed ? '' : (t.hidden ? 'این تست مخفی است؛ کد را با شرایط دیگر هم بررسی کن.' : t.message);
        var label = (t.hidden ? '🔒 ' : '') + t.description;
        rows.appendChild(testRow(label, status, detail, t.hidden ? '' : shortCode(original && original.code)));
      });
      return;
    }

    var visible = visibleTests(c);
    var localByTest = {};
    if (local && local.results) visible.forEach(function (t, i) { localByTest[c.tests.indexOf(t)] = local.results[i]; });
    var done = local && local.results ? local.results.filter(function (r) { return r.ok; }).length : 0;
    if (local && local.results) {
      summary.textContent = fa(done) + ' از ' + fa(visible.length) + ' موفق';
      summary.className = 'gm-results-summary ' + (local.passed ? 'is-ok' : 'is-bad');
    } else {
      summary.textContent = fa(c.tests.length) + ' تست';
    }
    c.tests.forEach(function (t, i) {
      if (t.hidden) {
        rows.appendChild(testRow('🔒 ' + t.description, 'hidden', 'بعد از «ثبت پاسخ» بررسی می‌شود.'));
        return;
      }
      var r = localByTest[i];
      if (!r) { rows.appendChild(testRow(t.description, 'pending', '', shortCode(t.code))); return; }
      rows.appendChild(testRow(t.description, r.ok ? 'pass' : 'fail', r.ok ? '' : r.message, shortCode(t.code)));
    });
    if (local && local.note) box.appendChild(el('p', 'gm-note', local.note));
    if (!local) box.appendChild(el('p', 'gm-note', 'کدت را بنویس و «اجرا و تست» را بزن. (Ctrl+Enter)'));
  }

  // ─── خروجی «اجرای کد» ───
  function outputSection(rows, title, lines) {
    var section = el('div', 'gm-out');
    section.appendChild(el('div', 'gm-out-title', title));
    var pre = el('div', 'gm-console');
    pre.setAttribute('dir', 'ltr');
    lines.forEach(function (line) {
      // علامت‌های › و ← همیشه سمت چپ می‌مانند؛ متن (حتی فارسی) جدا جهت می‌گیرد
      var row = el('div', 'gm-console-line' + (line.bad ? ' is-bad' : ''), line.mark || '');
      row.appendChild(el('bdi', null, line.text === '' ? ' ' : line.text));
      pre.appendChild(row);
    });
    section.appendChild(pre);
    rows.appendChild(section);
  }

  function renderOutput(box, rows, run) {
    if (run.note) { box.appendChild(el('p', 'gm-note', run.note)); return; }
    var logs = run.logs || [], calls = run.calls || [], vars = run.vars || [];
    if (logs.length) outputSection(rows, 'console', logs.map(function (t) { return { text: t }; }));
    if (run.loadError) {
      outputSection(rows, 'خطا', [{ text: run.loadError, bad: true }]);
      return;
    }
    if (calls.length) {
      var lines = [];
      calls.forEach(function (c) {
        lines.push({ mark: '› ', text: c.call });
        c.logs.forEach(function (t) { lines.push({ mark: '  ', text: t }); });
        if (c.error) lines.push({ mark: '  ✗ ', text: c.error, bad: true });
        else if (c.value !== null) lines.push({ mark: '  ← ', text: c.value });
      });
      outputSection(rows, 'اجرای کد تو با ورودی‌های نمونه', lines);
    }
    if (vars.length) {
      outputSection(rows, 'متغیرها', vars.map(function (v) { return { text: v.name + ' = ' + v.value }; }));
    }
    if (!logs.length && !calls.length && !vars.length) {
      box.appendChild(el('p', 'gm-note', 'کد بدون خطا اجرا شد، ولی چیزی برای نمایش نیست. برای دیدن نتیجه از console.log استفاده کن.'));
    } else {
      box.appendChild(el('p', 'gm-note', 'برای اینکه درستیِ جواب بررسی شود «ثبت و بررسی» را بزن.'));
    }
  }

  function renderChecks(head, summary, box, rows, checks) {
    var ok = checks.filter(function (t) { return t.passed; }).length;
    var all = ok === checks.length;
    head.firstChild.textContent = 'نتیجه‌ی بررسی';
    summary.textContent = fa(ok) + ' از ' + fa(checks.length) + ' مورد درست';
    summary.className = 'gm-results-summary ' + (all ? 'is-ok' : 'is-bad');
    var meter = el('div', 'gm-meter' + (all ? ' is-ok' : ''));
    var fill = el('i');
    fill.style.width = Math.round(ok * 100 / checks.length) + '%';
    meter.appendChild(fill);
    box.insertBefore(meter, rows);
    checks.forEach(function (t) {
      var row = testRow(t.description, t.passed ? 'pass' : 'fail', t.message);
      [['پاسخ تو', t.yours, 'is-yours'], ['مورد انتظار', t.expected, 'is-expected']].forEach(function (pair) {
        var missing = pair[1] === null || pair[1] === undefined;
        // اگر هیچ‌کدام قابل نمایش نیست (مثلاً خودِ تابع) چیزی اضافه نمی‌شود
        if (missing && (pair[2] === 'is-expected' || t.expected === null || t.expected === undefined)) return;
        var line = el('div', 'gm-yours ' + pair[2]);
        line.appendChild(el('span', 'gm-yours-label', pair[0]));
        var value = el('code', null, missing ? '(چیزی نیست)' : (pair[1] === '' ? '(خالی)' : pair[1]));
        value.setAttribute('dir', 'auto');
        line.appendChild(value);
        row.lastChild.appendChild(line);
      });
      rows.appendChild(row);
    });
  }

  // ─── راهنما ───
  function renderHint(ui) {
    var c = ui.challenge;
    clear(ui.hintBox);
    ui.hintBox.hidden = !c.hint;
    if (!c.hint) return;
    ui.hintBox.appendChild(el('strong', null, '💡 راهنما: '));
    var hintBody = el('span', 'gm-hint-body');
    richText(hintBody, c.hint);
    ui.hintBox.appendChild(hintBody);
  }

  function askHint(ui) {
    var c = ui.challenge;
    if (ui.busy || c.hint) return;
    setBusy(ui, true);
    G.request(G.urlFor('hint', c.id), { method: 'POST', body: {} }).then(function (data) {
      c.hint = data.hint;
      // اگر اخطار «XP کافی نیست» از قبل مانده، پاکش کن (بنر نتیجه دست نمی‌خورد)
      if (ui.hintError && ui.banner.textContent === ui.hintError) {
        clear(ui.banner);
        ui.banner.hidden = true;
      }
      ui.hintError = null;
      renderHint(ui);
      if (data.profile) G.renderProfile(data.profile);
      G.emit('hint', data);
    }).catch(function (error) {
      ui.hintError = error.message;
      showBanner(ui, 'bad', error.message);
    }).then(function () {
      if (selectedId === c.id) setBusy(ui, false);
    });
  }

  // ─── ثبت پاسخ ───
  function showBanner(ui, kind, text, extras) {
    var banner = clear(ui.banner);
    banner.hidden = false;
    banner.className = 'gm-banner is-' + kind;
    banner.appendChild(el('div', 'gm-banner-text', text));
    (extras || []).forEach(function (node) { banner.appendChild(node); });
  }

  function renderBanner(ui) {
    var s = submitState[ui.challenge.id];
    if (!s) return;
    if (s.error) showBanner(ui, 'bad', s.error);
    else if (s.result) showResultBanner(ui, s.result);
  }

  function showResultBanner(ui, result) {
    var extras = [];
    if (result.new_badges && result.new_badges.length) {
      var chips = el('div', 'gm-chips');
      result.new_badges.forEach(function (b) { chips.appendChild(el('span', 'gm-pill gm-pill-ok', (b.icon || '🏅') + ' ' + b.title)); });
      extras.push(chips);
    }
    if (result.speed) {
      var icons = { excellent: '⚡', good: '👍', average: '⏱', slow: '🐢' };
      extras.push(el('div', 'gm-banner-sub', (icons[result.speed.key] || '⏱') + ' سرعت حل: ' + result.speed.label));
    }
    if (result.passed) {
      var text = result.first_solve
        ? '✓ آفرین! مأموریت حل شد. +' + fa(result.xp_gained) + ' XP'
        : '✓ دوباره درست حل شد (تمرین؛ XP تکراری داده نمی‌شود).';
      showBanner(ui, 'ok', text, extras);
    } else {
      var total = result.tests ? result.tests.length : 0;
      var good = total ? result.tests.filter(function (t) { return t.passed; }).length : 0;
      var score = good ? ' ' + fa(good) + ' از ' + fa(total) + ' مورد درست است.' : '';
      showBanner(ui, 'bad', '✗ هنوز درست نیست.' + score + ' موردهای قرمز پایین را ببین و دوباره تلاش کن.', extras);
    }
  }

  function submit(ui) {
    var c = ui.challenge;
    if (ui.busy || ui.submitBtn.disabled) return;
    var code = currentCode();
    var duration = Math.min(86400, Math.max(0, Math.round((Date.now() - openedAt) / 1000)));
    var previousLevel = config.profile ? config.profile.level : 0;
    setBusy(ui, true);
    G.request(G.urlFor('attempt', c.id), { method: 'POST', body: { code: code, duration_sec: duration } })
      .then(function (result) {
        result.leveled_up = result.profile.level > previousLevel;
        submitState[c.id] = { result: result, error: null, showServer: true };
        c.attempts += 1;
        if (result.passed) { c.solved = true; c.hint = null; }
        G.renderProfile(result.profile);
        updateTabCount();
        G.emit('attempt', result);
        if (selectedId === c.id) {
          renderList();
          renderHint(ui);
          renderResults(ui);
          showResultBanner(ui, result);
          renderImpact(result);
          view.impact.hidden = false;
          ui.banner.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
      })
      .catch(function (error) {
        submitState[c.id] = { result: null, error: error.message };
        if (selectedId === c.id) showBanner(ui, 'bad', error.message);
      })
      .then(function () {
        if (selectedId === c.id) setBusy(ui, false);
      });
  }

  // ─── اثر روی همزاد + پیشنهاد بعدی ───
  function renderImpact(result) {
    var box = clear(view.impact);
    var head = el('div', 'gm-head');
    head.appendChild(el('h2', null, '🧬 اثر روی همزاد'));
    box.appendChild(head);
    var before = Math.round(result.mastery_before * 100);
    var after = Math.round(result.mastery_after * 100);
    var line = el('div', 'gm-impact-line');
    line.appendChild(el('span', null, result.concept.name));
    line.appendChild(el('span', 'gm-muted', 'از ٪' + fa(before) + ' به ٪' + fa(after)));
    box.appendChild(line);
    var bar = el('div', 'gm-skill-bar gm-impact-bar ' + (after >= before ? 'is-up' : 'is-down'));
    var fill = el('i');
    fill.style.width = Math.max(0, Math.min(100, after)) + '%';
    bar.appendChild(fill);
    box.appendChild(bar);
    box.appendChild(el('p', 'gm-note', after >= before
      ? 'با این حل، تسلط تو در «' + result.concept.name + '» بالا رفت.'
      : 'این تلاش روی تسلط «' + result.concept.name + '» اثر منفی داشت؛ مرور کن و دوباره بزن.'));
    if (result.next) {
      var next = el('div', 'gm-next');
      next.appendChild(el('div', 'gm-muted', 'پیشنهاد همزاد'));
      next.appendChild(el('div', 'gm-item-title', result.next.title));
      next.appendChild(el('div', 'gm-item-sub', 'جلسه ' + fa(result.next.session_number) + ' · ' + result.next.concept));
      var local = challengeById(result.next.challenge_id);
      if (local) {
        var go = button('برو به این مأموریت ←', 'gm-btn gm-btn-ghost gm-btn-block');
        go.addEventListener('click', function () { select(local.id); });
        next.appendChild(go);
      }
      box.appendChild(next);
    }
  }
})();
