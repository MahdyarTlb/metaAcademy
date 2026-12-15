/* ادمین نشان‌ها: فیلدهای بی‌ربط به «شرط دریافت» انتخاب‌شده پنهان می‌شوند. */
(function () {
  'use strict';
  function row(name) { return document.querySelector('.form-row.field-' + name); }
  function sync() {
    var rule = document.getElementById('id_rule');
    if (!rule) return;
    var quiz = rule.value === 'quiz_correct';
    var mastery = rule.value === 'mastery';
    var q = row('qtype'), c = row('concept');
    if (q) q.style.display = quiz ? '' : 'none';
    if (c) c.style.display = mastery ? '' : 'none';
  }
  document.addEventListener('DOMContentLoaded', function () {
    var rule = document.getElementById('id_rule');
    if (!rule) return;
    rule.addEventListener('change', sync);
    sync();
  });
})();
