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
  var loadLogs = [], sink = loadLogs, shown = [];

  // نمایش مقدارها شبیه console مرورگر (فقط برای پنل «خروجی کد»)
  function show(v, depth, seen) {
    try {
      if (typeof v === 'string') return depth ? stringify(v) : v;
      if (typeof v === 'function') return 'function ' + (v.name || '') + '()';
      if (typeof v === 'bigint') return S(v) + 'n';
      if (v === null || typeof v !== 'object') return S(v);
      if (typeof v.__pxHTML === 'string') return v.__pxHTML.slice(0, 300);
      var t = tag(v);
      if (t === '[object Error]') return v.name + ': ' + v.message;
      if (t === '[object Date]') return S(v);
      seen = seen || [];
      if (seen.indexOf(v) >= 0 || depth > 5) return '…';
      seen.push(v);
      var inner = function (x) { return show(x, depth + 1, seen); };
      var out;
      if (isArr(v)) out = '[' + v.slice(0, 50).map(inner).join(', ') + (v.length > 50 ? ', …' : '') + ']';
      else if (t === '[object Set]') out = 'Set {' + arrFrom(setValues(v)).slice(0, 50).map(inner).join(', ') + '}';
      else if (t === '[object Map]') out = 'Map {' + arrFrom(mapEntries(v)).slice(0, 50).map(function (e) { return inner(e[0]) + ' => ' + inner(e[1]); }).join(', ') + '}';
      else out = '{' + keys(v).slice(0, 50).map(function (k) { return k + ': ' + inner(v[k]); }).join(', ') + '}';
      seen.pop();
      return out;
    } catch (e) { return '[object]'; }
  }

  function record() {
    if (sink.length >= 200) return;
    if (sink === loadLogs) shown.push(A.prototype.map.call(arguments, function (x) { return show(x, 0); }).join(' '));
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

  // اسم‌هایی که کد دانشجو خودش می‌سازد (قبل از اجرا وجود ندارند)
  function newNames(code) {
    var bare = stripNoise(code), found = bare.match(/(?<![\w$.])[A-Za-z_$][\w$]*/g) || [];
    return found.filter(function (n, i) {
      if (found.indexOf(n) !== i) return false;
      try { return (0, eval)('typeof ' + n) === 'undefined'; } catch (e) { return false; }
    });
  }

  function variables(names) {
    var out = [];
    names.forEach(function (name) {
      try {
        if ((0, eval)('typeof ' + name) === 'undefined') return;
        var value = (0, eval)(name);
        if (typeof value !== 'function') out.push({ name: name, value: show(value, 1) });
      } catch (e) { /* تعریف نشده */ }
    });
    return out.slice(0, 30);
  }

  // ورودی‌های نمونه‌ی تابع: مقدار برگشتی و چاپ‌های هر فراخوانی
  function runCall(call) {
    var before = shown.length, item = { call: call, value: null, error: null };
    try {
      var value = (0, eval)('(\n' + call + '\n)');
      if (value !== undefined) item.value = show(value, 1);
    } catch (e) { item.error = errorMessage(e); }
    item.logs = shown.splice(before);
    return item;
  }

  // ─── حالت Worker ───
  // پیام ورودی: {code, calls, tests: [{js}]} ← خروجی: {loadError, logs, calls, vars, results}
  if (typeof importScripts === 'function' && typeof root.postMessage === 'function') {
    root.onmessage = function (event) {
      var data = event.data || {};
      var tests = data.tests || [];
      var loadError = null, names = [];
      loadLogs.length = 0;
      shown.length = 0;
      sink = loadLogs;
      root.console = {
        log: record, info: record, warn: record, error: record, table: record, dir: record,
        debug: function () {}, group: function () { if (arguments.length) record.apply(null, arguments); },
        groupEnd: function () {}
      };
      try {
        importScripts(new URL('gamify-dom.js?v=1', root.location.href).href);
        names = newNames(data.code);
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
      var logs = shown.slice();
      var calls = loadError ? [] : (data.calls || []).map(runCall);
      root.postMessage({
        id: data.id, loadError: loadError, results: results, logs: logs,
        calls: calls, vars: loadError ? [] : variables(names)
      });
    };
  }
})(typeof self !== 'undefined' ? self : globalThis);
