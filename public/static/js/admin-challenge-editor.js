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

  // ── تست‌ها: فقط فیلدهای مربوط به نوع انتخاب‌شده دیده می‌شوند ──
  var TEST_FIELDS = ['func_name', 'prop_name', 'position', 'args_json', 'value_type',
                     'expected_json', 'type_name', 'keyword', 'code'];
  var KINDS = {
    log_line: [['position', 'value_type', 'expected_json'], 'مثال: خط ۱ برابر Hello'],
    log_has: [['value_type', 'expected_json'], 'ترتیب خط‌ها مهم نیست.'],
    log_count: [['expected_json'], 'مثال: 3'],
    var: [['func_name', 'value_type', 'expected_json'], 'مثال: stationName برابر Alpha-7'],
    var_type: [['func_name', 'type_name'], 'مثال: temperature از نوع عدد'],
    prop: [['func_name', 'prop_name', 'value_type', 'expected_json'], 'مثال: user و ویژگی name'],
    length: [['func_name', 'expected_json'], 'مثال: آرایه‌ی items با طول 3'],
    includes: [['func_name', 'value_type', 'expected_json'], 'برای عدد و متن. مثال: fruits شامل apple'],
    simple: [['func_name', 'args_json', 'value_type', 'expected_json'], 'مثال: sum با ورودی 2, 3 برابر 5'],
    func_type: [['func_name', 'args_json', 'type_name'], 'مثال: خروجی sum از نوع عدد'],
    func_exists: [['func_name'], 'فقط بررسی می‌کند تابع تعریف شده باشد.'],
    throws: [['func_name', 'args_json'], 'مثال: divide با ورودی 1, 0 باید خطا بدهد'],
    uses: [['keyword'], 'کامنت‌ها و متن داخل رشته‌ها حساب نمی‌شوند.'],
    not_uses: [['keyword'], 'کامنت‌ها و متن داخل رشته‌ها حساب نمی‌شوند.'],
    code: [['code'], 'در دسترس: expect و logs و source']
  };

  function testInline(box) {
    if (box.dataset.pxDone || /__prefix__/.test(box.id || '')) return;
    var kind = box.querySelector('select[name$="-kind"]');
    if (!kind) return;
    box.dataset.pxDone = '1';
    var note = document.createElement('div');
    note.className = 'px-test-preview';
    note.setAttribute('dir', 'rtl');
    kind.parentNode.appendChild(note);
    function sync() {
      var info = KINDS[kind.value] || KINDS.code;
      TEST_FIELDS.forEach(function (name) {
        var row = box.querySelector('.form-row.field-' + name);
        if (row) row.style.display = info[0].indexOf(name) === -1 ? 'none' : '';
      });
      note.textContent = info[1];
    }
    kind.addEventListener('change', sync);
    sync();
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
