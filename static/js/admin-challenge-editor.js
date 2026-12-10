/* ادمین مأموریت: ادیتور کد (CodeMirror)، نوار ابزار + پیش‌نمایش زنده‌ی صورت مأموریت،
   نمایش فقط فیلدهای مربوط به «نوع تست»، و بررسی زنده‌ی JSON. */
(function () {
  'use strict';

  // ── ادیتور کد ──
  function codeEditor(area) {
    if (!window.PXEditor || area.dataset.pxDone || /__prefix__/.test(area.id)) return;
    area.dataset.pxDone = '1';
    var wrap = document.createElement('div');
    wrap.className = 'px-cm';
    wrap.setAttribute('dir', 'ltr');
    area.parentNode.insertBefore(wrap, area);
    area.style.display = 'none';
    var rows = parseInt(area.getAttribute('rows') || '6', 10);
    wrap.style.setProperty('--px-min', (rows * 25 + 28) + 'px');
    window.PXEditor.create(wrap, {
      doc: area.value,
      onChange: function (v) { area.value = v; },
    });
  }

  // ── توضیح مأموریت: نوار ابزار + پیش‌نمایش ──
  function wrapSel(area, before, after, placeholder) {
    var s = area.selectionStart, e = area.selectionEnd, v = area.value;
    var mid = v.slice(s, e) || placeholder;
    area.value = v.slice(0, s) + before + mid + after + v.slice(e);
    area.focus();
    area.setSelectionRange(s + before.length, s + before.length + mid.length);
    area.dispatchEvent(new Event('input', { bubbles: true }));
  }
  function prefixLines(area, prefix) {
    var s = area.selectionStart, e = area.selectionEnd, v = area.value;
    var a = v.lastIndexOf('\n', s - 1) + 1;
    var chunk = v.slice(a, e) || 'مورد';
    var n = 0;
    chunk = chunk.split('\n').map(function (l) { n++; return (prefix === '1.' ? n + '. ' : prefix + ' ') + l; }).join('\n');
    area.value = v.slice(0, a) + chunk + v.slice(e);
    area.focus();
    area.dispatchEvent(new Event('input', { bubbles: true }));
  }
  function richField(area) {
    if (!window.PXRich || area.dataset.pxDone) return;
    area.dataset.pxDone = '1';
    area.setAttribute('dir', 'rtl');
    var bar = document.createElement('div');
    bar.className = 'px-toolbar';
    [
      ['B', 'پررنگ', function () { wrapSel(area, '**', '**', 'متن'); }],
      ['</>', 'کد درون‌خطی', function () { wrapSel(area, '`', '`', 'code'); }],
      ['{ }', 'بلوک کد', function () { wrapSel(area, '\n```\n', '\n```\n', 'کد'); }],
      ['•', 'فهرست نقطه‌ای', function () { prefixLines(area, '-'); }],
      ['۱.', 'فهرست شماره‌دار', function () { prefixLines(area, '1.'); }],
    ].forEach(function (b) {
      var btn = document.createElement('button');
      btn.type = 'button'; btn.textContent = b[0]; btn.title = b[1];
      btn.addEventListener('click', b[2]);
      bar.appendChild(btn);
    });
    var hint = document.createElement('span');
    hint.className = 'px-toolbar-hint';
    hint.textContent = 'برای کد از بک‌تیک ` استفاده کنید؛ متن ذخیره‌شده تغییر نمی‌کند.';
    bar.appendChild(hint);
    var prev = document.createElement('div');
    prev.className = 'px-preview';
    prev.setAttribute('dir', 'rtl');
    var label = document.createElement('div');
    label.className = 'px-preview-label';
    label.textContent = 'پیش‌نمایش (همان‌طور که دانشجو می‌بیند)';
    area.parentNode.insertBefore(bar, area);
    area.parentNode.insertBefore(label, area.nextSibling);
    area.parentNode.insertBefore(prev, label.nextSibling);
    var t;
    function draw() { prev.innerHTML = window.PXRich.render(area.value) || '<em>—</em>'; }
    area.addEventListener('input', function () { clearTimeout(t); t = setTimeout(draw, 120); });
    draw();
  }

  // ── تست‌ها: نوع + اعتبارسنجی JSON ──
  function testInline(box) {
    if (box.dataset.pxDone || /__prefix__/.test(box.id || '')) return;
    var kind = box.querySelector('select[name$="-kind"]');
    if (!kind) return;
    box.dataset.pxDone = '1';
    var code = box.querySelector('.px-kind-code');
    var simple = box.querySelector('.px-kind-simple');
    function sync() {
      var isCode = kind.value === 'code';
      if (code) code.style.display = isCode ? '' : 'none';
      if (simple) simple.style.display = isCode ? 'none' : '';
    }
    kind.addEventListener('change', sync); sync();
    var fn = box.querySelector('input[name$="-func_name"]');
    var args = box.querySelector('input[name$="-args_json"]');
    var exp = box.querySelector('input[name$="-expected_json"]');
    if (!args || !exp) return;
    var note = document.createElement('div');
    note.className = 'px-test-preview';
    note.setAttribute('dir', 'ltr');
    exp.closest('.form-row').appendChild(note);
    function ok(inp, needList) {
      if (!inp.value.trim()) { inp.classList.remove('px-bad'); return needList ? [] : undefined; }
      try {
        var v = JSON.parse(inp.value);
        if (needList && !Array.isArray(v)) throw 0;
        inp.classList.remove('px-bad'); return v;
      } catch (e) { inp.classList.add('px-bad'); return null; }
    }
    function check() {
      var a = ok(args, true), e = ok(exp, false);
      if (a && e !== null && fn.value && exp.value.trim()) {
        note.textContent = 'expect(' + fn.value + '(...' + JSON.stringify(a) + '), ' + JSON.stringify(e) + ');';
      } else { note.textContent = ''; }
    }
    [fn, args, exp].forEach(function (i) { i.addEventListener('input', check); });
    check();
  }

  function initAll(root) {
    root = root || document;
    ['id_starter_code', 'id_solution_code'].forEach(function (id) {
      var a = document.getElementById(id); if (a) codeEditor(a);
    });
    root.querySelectorAll('textarea[name$="-code"]').forEach(codeEditor);
    ['id_description', 'id_hint'].forEach(function (id) {
      var a = document.getElementById(id); if (a) richField(a);
    });
    root.querySelectorAll('.inline-related').forEach(testInline);
  }

  document.addEventListener('DOMContentLoaded', function () { initAll(); });
  document.addEventListener('formset:added', function (ev) { initAll(ev.target.parentNode || document); });
})();
