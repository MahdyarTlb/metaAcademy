"""
اجرای امن کد جاوااسکریپت دانشجو روی سرور (برای تأیید نتیجه‌ی مأموریت‌ها).

چرا سمت سرور؟ هرچیزی که مرورگر بفرسته قابل دستکاری است (DevTools). پس «قبول شد/نشد»
را فقط سرور تعیین می‌کند: کد دانشجو + تست‌های ادمین در یک موتور V8 ایزوله اجرا می‌شود.

امنیت و محدودیت‌ها:
- موتور V8 (پکیج mini-racer): بدون دسترسی به فایل، شبکه، process و require.
- سقف زمان برای هر مرحله و سقف حافظه‌ی سخت.
- هر اجرا یک موتور تازه است؛ هیچ حالتی بین دانشجوها یا اجراها نمی‌ماند.
- تابع مقایسه (expect) قبل از اجرای کد دانشجو ساخته و ایزوله می‌شود؛ دانشجو با
  بازنویسی expect، JSON.stringify، Object.is و … نمی‌تواند نتیجه را جعل کند.
"""
import json
import re

try:  # pragma: no cover - بسته به نصب بودن پکیج
    from py_mini_racer import MiniRacer, JSEvalException, JSOOMException, JSTimeoutException
    SANDBOX_AVAILABLE = True
except ImportError:  # pragma: no cover
    SANDBOX_AVAILABLE = False

CODE_TIMEOUT_SEC = 2.0      # اجرای خود کد دانشجو (تعریف توابع و …)
TEST_TIMEOUT_SEC = 1.5      # هر تست
MEMORY_LIMIT_BYTES = 64 * 1024 * 1024
MAX_MESSAGE_CHARS = 300


class SandboxUnavailable(Exception):
    """پکیج mini-racer نصب نیست یا موتور بالا نیامد."""


# این پیش‌کد قبل از کد دانشجو اجرا می‌شود. همه‌ی ابزارهای لازم داخل closure گرفته
# می‌شود و تنها چیزی که بیرون می‌ماند یک تابع غیرقابل‌بازنویسی است.
_PRELUDE = r"""
(function () {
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

  function runTest(js) {
    var out;
    try {
      new F('expect', js)(expect);
      out = {ok: true, message: ''};
    } catch (e) {
      out = {ok: false, message: errorMessage(e)};
    }
    return stringify(out);
  }

  O.defineProperty(globalThis, '__px_run', {value: runTest});
  O.defineProperty(globalThis, 'console', {
    value: {log: function () {}, info: function () {}, warn: function () {}, error: function () {}, debug: function () {}},
    writable: true, configurable: true
  });
})();
"""


def _clip(text):
    text = str(text)
    return text if len(text) <= MAX_MESSAGE_CHARS else text[:MAX_MESSAGE_CHARS] + '…'


def _clean_error(exc):
    """'<anonymous>:3: TypeError: x is not a function\\n<کد>\\n^^^' → 'TypeError: x is not a function (خط ۳)'"""
    first = str(exc).strip().splitlines()[0] if str(exc).strip() else 'خطا'
    match = re.match(r'^<anonymous>:(\d+):\s*(.*)$', first)
    if match:
        return f'{match.group(2)} (خط {match.group(1)})'
    return first


def _result(test, passed, message=''):
    return {
        'description': test['description'],
        'hidden': bool(test.get('hidden')),
        'passed': passed,
        'message': _clip(message) if message else '',
    }


def _fail_all(tests, message):
    return [_result(t, False, message) for t in tests]


def run_tests(code, tests):
    """
    tests: لیستی از {'description', 'js', 'hidden'}.
    خروجی: لیستی هم‌ترتیب با ورودی از {'description', 'hidden', 'passed', 'message'}.
    «message» برای تست‌های مخفی همیشه خالی می‌شود (تا جواب لو نره).
    """
    if not SANDBOX_AVAILABLE:
        raise SandboxUnavailable('mini-racer نصب نیست.')

    try:
        ctx = MiniRacer()
        ctx.set_hard_memory_limit(MEMORY_LIMIT_BYTES)
    except Exception as e:  # pragma: no cover
        raise SandboxUnavailable(str(e))

    results = []
    try:
        ctx.eval(_PRELUDE)

        try:
            ctx.eval(code, timeout_sec=CODE_TIMEOUT_SEC)
        except JSTimeoutException:
            results = _fail_all(tests, 'اجرای کد خیلی طول کشید (حلقه‌ی بی‌پایان؟).')
        except JSOOMException:
            results = _fail_all(tests, 'کد بیش از حد حافظه مصرف کرد.')
        except JSEvalException as e:
            results = _fail_all(tests, f'خطا در کد: {_clean_error(e)}')
        if results:
            return _hide(results)

        stop_message = None
        for test in tests:
            if stop_message:
                results.append(_result(test, False, stop_message))
                continue
            try:
                raw = ctx.eval(f"__px_run({json.dumps(test['js'])})", timeout_sec=TEST_TIMEOUT_SEC)
                outcome = json.loads(raw)
                results.append(_result(test, bool(outcome['ok']), outcome.get('message', '')))
            except JSTimeoutException:
                stop_message = 'اجرا خیلی طول کشید (حلقه‌ی بی‌پایان؟).'
                results.append(_result(test, False, stop_message))
            except JSOOMException:
                stop_message = 'کد بیش از حد حافظه مصرف کرد.'
                results.append(_result(test, False, stop_message))
            except (JSEvalException, ValueError, KeyError, TypeError) as e:
                results.append(_result(test, False, f'خطا: {e}'))
        return _hide(results)
    finally:
        try:
            ctx.close()
        except Exception:  # pragma: no cover
            pass


def _hide(results):
    for r in results:
        if r['hidden']:
            r['message'] = ''
    return results


def tests_from_models(challenge_tests):
    return [{'description': t.description, 'js': t.build_js(), 'hidden': t.is_hidden}
            for t in challenge_tests]


def summarize(results):
    passed = sum(1 for r in results if r['passed'])
    return {'passed': bool(results) and passed == len(results),
            'tests_passed': passed, 'tests_total': len(results)}
