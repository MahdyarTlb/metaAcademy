/* ═══════════════════════════════════════════════════════
   اجرای تست مأموریت‌ها داخل مرورگر (Web Worker)

   - فقط برای بازخورد فوری به دانشجو است. نتیجه‌ی رسمی را همیشه سرور با اجرای
     دوباره‌ی کد روی همه‌ی تست‌ها (از جمله مخفی‌ها) تعیین می‌کند (core/sandbox.py).
   - منطق مقایسه (expect) باید با core/sandbox.py یکسان بماند؛ تست
     core/tests_gamify_runner.py این یکسانی را بررسی می‌کند.
   - این فایل هم داخل Worker و هم در هر موتور JS دیگری قابل اجراست.
   ═══════════════════════════════════════════════════════ */
(function (root) {
  'use strict';

  var F = Function, O = Object, A = Array, J = JSON, E = Error, S = String, M = Map, St = Set;
  var isArr = A.isArray, keys = O.keys, getProto = O.getPrototypeOf;
  var stringify = J.stringify;
  var call = F.prototype.call, bind = F.prototype.bind;
  var uncurry = bind.bind(call);
  var tag = uncurry(O.prototype.toString);
  var hasOwn = uncurry(O.prototype.hasOwnProperty);
  var dateTime = uncurry(Date.prototype.getTime);
  var mapEntries = uncurry(M.prototype.entries), setValues = uncurry(St.prototype.values);
  var arrFrom = A.from;

  function fmt(v) {
    try {
      if (v === undefined) return 'undefined';
      if (typeof v === 'number' && v !== v) return 'NaN';
      if (typeof v === 'function') return 'function';
      if (typeof v === 'symbol' || typeof v === 'bigint') return S(typeof v);
      var s = stringify(v);
      if (s === undefined) return S(typeof v);
      return s.length > 150 ? s.slice(0, 150) + '…' : s;
    } catch (e) { return '[object]'; }
  }

  function eq(a, b, depth) {
    if (depth > 40) return false;
    if (typeof a === 'number' && typeof b === 'number') return a === b || (a !== a && b !== b);
    if (a === b) return true;
    if (typeof a !== 'object' || typeof b !== 'object' || a === null || b === null) return false;
    if (isArr(a) !== isArr(b)) return false;
    var ta = tag(a), tb = tag(b);
    if (ta !== tb) return false;
    var i;
    if (isArr(a)) {
      if (a.length !== b.length) return false;
      for (i = 0; i < a.length; i++) if (!eq(a[i], b[i], depth + 1)) return false;
      return true;
    }
    if (ta === '[object Date]') return dateTime(a) === dateTime(b);
    if (ta === '[object Map]') return eq(arrFrom(mapEntries(a)), arrFrom(mapEntries(b)), depth + 1);
    if (ta === '[object Set]') return eq(arrFrom(setValues(a)), arrFrom(setValues(b)), depth + 1);
    if (getProto(a) !== getProto(b)) return false;
    var ka = keys(a), kb = keys(b);
    if (ka.length !== kb.length) return false;
    for (i = 0; i < ka.length; i++) {
      if (!hasOwn(b, ka[i]) || !eq(a[ka[i]], b[ka[i]], depth + 1)) return false;
    }
    return true;
  }

  function expect(actual, expected) {
    if (!eq(actual, expected, 0)) {
      throw new E('انتظار می‌رفت ' + fmt(expected) + ' باشد، ولی ' + fmt(actual) + ' شد');
    }
  }

  function errorMessage(e) {
    try {
      if (e && typeof e.message === 'string') {
        var name = (typeof e.name === 'string' && e.name !== 'Error') ? e.name + ': ' : '';
        return name + e.message;
      }
      return S(e);
    } catch (x) { return 'خطا'; }
  }

  // خروجی console.log ثبت می‌شود تا تست‌ها بتوانند آن را در آرایه‌ی logs بررسی کنند.
  // یک ورودی → همان مقدار؛ چند ورودی → آرایه‌ای از مقدارها.
  var loadLogs = [], sink = loadLogs;
  function record() {
    if (sink.length >= 200) return;
    sink[sink.length] = arguments.length === 1 ? arguments[0] : A.prototype.slice.call(arguments);
  }

  var replaceText = uncurry(S.prototype.replace);
  var NOISE = /\/\/[^\n]*|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`/g;

  // کد دانشجو بدون کامنت و محتوای رشته‌ها، برای بررسی ساختار کد
  function stripNoise(src) {
    return replaceText(S(src || ''), NOISE, function (m) {
      var c = m[0];
      return c === '/' ? ' ' : (c === '`' ? '``' : '""');
    });
  }

  function runTest(js, source) {
    try {
      sink = A.prototype.slice.call(loadLogs);
      new F('expect', 'logs', 'source', js)(expect, sink, stripNoise(source));
      return { ok: true, message: '' };
    } catch (e) {
      return { ok: false, message: errorMessage(e) };
    }
  }

  root.PXRunner = { runTest: runTest, errorMessage: errorMessage };

  // ─── حالت Worker ───
  // پیام ورودی: {code, tests: [{js}]} ← خروجی: {loadError, results: [{ok, message}]}
  if (typeof importScripts === 'function' && typeof root.postMessage === 'function') {
    root.onmessage = function (event) {
      var data = event.data || {};
      var tests = data.tests || [];
      var loadError = null;
      loadLogs.length = 0;
      sink = loadLogs;
      root.console = { log: record, info: record, warn: function () {}, error: function () {}, debug: function () {} };
      try {
        // فقط کامپایل (اجرا نمی‌شود) تا پیام دقیق خطای نحوی را بگیریم؛ importScripts پیام کلی می‌دهد
        new F(S(data.code || ''));
        // کد دانشجو به‌صورت اسکریپت جدا بارگذاری می‌شود تا const/let بالاترین سطح برای تست‌ها دیده شود
        importScripts(URL.createObjectURL(new Blob([S(data.code || '')], { type: 'text/javascript' })));
      } catch (e) {
        loadError = errorMessage(e);
      }
      var results = [];
      for (var i = 0; i < tests.length; i++) {
        results.push(loadError ? { ok: false, message: 'خطا در کد: ' + loadError } : runTest(S(tests[i].js), data.code));
      }
      var logs = [];
      for (var j = 0; j < loadLogs.length; j++) {
        var v = loadLogs[j];
        logs.push(typeof v === 'string' ? v : (isArr(v) ? v.map(function (x) { return typeof x === 'string' ? x : fmt(x); }).join(' ') : fmt(v)));
      }
      root.postMessage({ id: data.id, loadError: loadError, results: results, logs: logs });
    };
  }
})(typeof self !== 'undefined' ? self : globalThis);
