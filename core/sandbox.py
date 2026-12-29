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
from pathlib import Path

try:  # pragma: no cover - بسته به نصب بودن پکیج
    from py_mini_racer import MiniRacer, JSEvalException, JSOOMException, JSTimeoutException
    SANDBOX_AVAILABLE = True
except ImportError:  # pragma: no cover
    SANDBOX_AVAILABLE = False

CODE_TIMEOUT_SEC = 2.0      # اجرای خود کد دانشجو (تعریف توابع و …)
TEST_TIMEOUT_SEC = 1.5      # هر تست
MEMORY_LIMIT_BYTES = 64 * 1024 * 1024
MAX_MESSAGE_CHARS = 300
MAX_VALUE_CHARS = 600       # خروجی تو / خروجی مورد انتظار

# مرورگر شبیه‌سازی‌شده (document، رویدادها، localStorage)؛ Web Worker هم همین فایل را اجرا می‌کند
_DOM_JS = Path(__file__).resolve().parent.parent / 'static' / 'js' / 'gamify-dom.js'
_USES_BROWSER = re.compile(
    r'\b(?:document|window|localStorage|addEventListener|alert|Event)\b|'
    r'\$(?:click|type|check|submit|key|fire|resize|texts?|html|count|classes)\b')


def _install_browser(ctx, *sources):
    """فقط وقتی کد یا ورودی‌های نمونه سراغ مرورگر می‌روند، محیط آن ساخته می‌شود."""
    if any(_USES_BROWSER.search(source or '') for source in sources):
        ctx.eval(_DOM_JS.read_text(encoding='utf-8'))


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
  var toNum = Number, precise = uncurry(Number.prototype.toPrecision);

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
  var loadLogs = [], sink = loadLogs, printed = [];

  // متنی که واقعاً چاپ می‌شود: console.log('a', 5) و console.log(`a 5`) یکی هستند
  function printLine(args) {
    if (args.length === 1) return toText(args[0]);
    var line = '', i;
    for (i = 0; i < args.length; i++) {
      line += (i ? ' ' : '') + (typeof args[i] === 'string' ? args[i] : fmt(args[i]));
    }
    return toText(line);
  }

  function record() {
    if (sink.length >= 200) return;
    if (sink === loadLogs) printed[printed.length] = printLine(arguments);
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
    var out;
    try {
      // هر تست نسخه‌ی خودش از لاگ‌های کد دانشجو را می‌گیرد
      sink = A.prototype.slice.call(loadLogs);
      new F('expect', 'logs', 'source', js)(expect, sink, stripNoise(source));
      out = {ok: true, message: ''};
    } catch (e) {
      out = {ok: false, message: errorMessage(e)};
    }
    return stringify(out);
  }

  // ─── مقایسه با راه‌حل مرجع: هر مقدار به یک متن یکتا تبدیل می‌شود ───
  var sortKeys = uncurry(A.prototype.sort);
  function canon(v, depth) {
    var t = typeof v, i, out, list, ks;
    if (v === null || t === 'string' || t === 'boolean') return v;
    // گرد کردن تا ۱۲ رقم: 0.1 + 0.2 همان 0.3 حساب می‌شود
    if (t === 'number') return (v !== v || v === Infinity || v === -Infinity) ? {num: S(v)} : toNum(precise(v, 12));
    if (t === 'undefined') return {undef: 1};
    if (t === 'function') return {func: 1};
    if (t !== 'object') return {other: S(v)};
    if (depth > 20) return {deep: 1};
    if (typeof v.__pxHTML === 'string') return {el: v.__pxHTML};   // عنصر صفحه
    if (isArr(v)) {
      out = [];
      for (i = 0; i < v.length; i++) out[i] = canon(v[i], depth + 1);
      return out;
    }
    if (tag(v) === '[object Date]') return {date: dateTime(v)};
    if (tag(v) === '[object Map]') return {map: canon(arrFrom(mapEntries(v)), depth + 1)};
    if (tag(v) === '[object Set]') return {set: canon(arrFrom(setValues(v)), depth + 1)};
    ks = sortKeys(keys(v));
    list = [];
    for (i = 0; i < ks.length; i++) list[i] = [ks[i], canon(v[ks[i]], depth + 1)];
    return {obj: list};
  }
  function toText(v) { return stringify(canon(v, 0)); }
  function logsText() { return stringify(printed); }
  O.defineProperty(globalThis, '__px_text', {value: toText});
  O.defineProperty(globalThis, '__px_logs', {value: logsText});

  O.defineProperty(globalThis, '__px_run', {value: runTest});
  O.defineProperty(globalThis, 'console', {
    value: {log: record, info: record, warn: record, error: record, table: record, dir: record,
            debug: function () {}, group: function () { if (arguments.length) record.apply(null, arguments); },
            groupEnd: function () {}},
    writable: true, configurable: true
  });
})();
"""


def _clip(text, limit=MAX_MESSAGE_CHARS):
    text = str(text)
    return text if len(text) <= limit else text[:limit] + '…'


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
        _install_browser(ctx, code, *(t['js'] for t in tests))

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
                raw = ctx.eval(f"__px_run({json.dumps(test['js'])}, {json.dumps(code)})", timeout_sec=TEST_TIMEOUT_SEC)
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


def summarize(results):
    passed = sum(1 for r in results if r['passed'])
    return {'passed': bool(results) and passed == len(results),
            'tests_passed': passed, 'tests_total': len(results)}


def tests_from_models(challenge_tests):
    return [{'description': t.description, 'js': t.build_js(), 'hidden': t.is_hidden}
            for t in challenge_tests]


# ═══════════════════════════════════════════════════════
#  تصحیح با مقایسه‌ی «نتیجه‌ی اجرا» با راه‌حل مرجع
# ═══════════════════════════════════════════════════════
_NOISE = re.compile(
    r'''//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`''')
_IDENTIFIER = re.compile(r'(?<![\w$.])[A-Za-z_$][\w$]*')
_LOOP_VAR = re.compile(r'\bfor\s*\(\s*var\s+([A-Za-z_$][\w$]*)')
_DEFINES_FUNCTION = re.compile(
    r'\bfunction\b|\bclass\b|'
    r'\b(?:const|let|var)\s+[\w$]+\s*=\s*(?:async\s*)?(?:\([^()]*\)|[\w$]+)\s*=>')
THROWS = 'throws'


class NoReference(Exception):
    """راه‌حل مرجع قابل استفاده نیست (خطا دارد یا چیزی برای مقایسه نمی‌سازد)."""


def defines_function(code):
    return bool(_DEFINES_FUNCTION.search(_NOISE.sub(' ', code or '')))


def parse_calls(text):
    lines = [line.strip().rstrip(';').strip() for line in (text or '').splitlines()]
    return [line for line in lines if line and not line.startswith('//')]


def _try_eval(ctx, source):
    try:
        return ctx.eval(source, timeout_sec=TEST_TIMEOUT_SEC)
    except JSEvalException:
        return None


def observe(code, calls=(), names=None):
    """
    کد را اجرا می‌کند و چیزهای قابل مشاهده را برمی‌گرداند.
    names=None یعنی (برای راه‌حل مرجع) متغیرهای سطح بالا خودکار پیدا شوند.
    """
    if not SANDBOX_AVAILABLE:
        raise SandboxUnavailable('mini-racer نصب نیست.')
    try:
        ctx = MiniRacer()
        ctx.set_hard_memory_limit(MEMORY_LIMIT_BYTES)
    except Exception as e:  # pragma: no cover
        raise SandboxUnavailable(str(e))

    seen = {'error': None, 'logs': [], 'vars': {}, 'calls': []}
    try:
        ctx.eval(_PRELUDE)
        _install_browser(ctx, code, *calls)
        if names is None:
            bare = _NOISE.sub(' ', code)
            skip = set(_LOOP_VAR.findall(bare))
            candidates = [
                n for n in dict.fromkeys(_IDENTIFIER.findall(bare))
                if n not in skip and not n.startswith('__px')
                # چیزهایی که از قبل در JavaScript هستند متغیر دانشجو نیستند
                and _try_eval(ctx, f'typeof {n}') == 'undefined'
            ]
        else:
            candidates = list(names)

        try:
            ctx.eval(code, timeout_sec=CODE_TIMEOUT_SEC)
            seen['logs'] = json.loads(ctx.eval('__px_logs()'))
            for name in candidates:
                value = _try_eval(
                    ctx, f"typeof {name} === 'undefined' ? null : __px_text({name})")
                if value is not None:
                    seen['vars'][name] = value
            for call in calls:
                before = len(json.loads(ctx.eval('__px_logs()')))
                value = _try_eval(ctx, f'__px_text((\n{call}\n))')
                logs = json.loads(ctx.eval('__px_logs()'))[before:]
                seen['calls'].append({'value': THROWS if value is None else value, 'logs': logs})
        except JSTimeoutException:
            seen['error'] = 'اجرای کد خیلی طول کشید (حلقه‌ی بی‌پایان؟).'
        except JSOOMException:
            seen['error'] = 'کد بیش از حد حافظه مصرف کرد.'
        except JSEvalException as e:
            seen['error'] = f'خطا در کد: {_clean_error(e)}'
        return seen
    finally:
        try:
            ctx.close()
        except Exception:  # pragma: no cover
            pass


# ی و ک عربی/فارسی در خروجی یکی حساب می‌شوند (بسته به کیبورد دانشجو فرق می‌کند)
_PERSIAN = str.maketrans({'ي': 'ی', 'ك': 'ک'})
_FUNCTION = '{"func":1}'
MAX_LINE_CHECKS = 20


def _norm(text):
    if text is None:
        return None
    text = text.translate(_PERSIAN)
    if text.startswith('"'):  # فاصله‌ی اضافه‌ی انتهای متن مهم نیست
        text = re.sub(r'[ \t]+"$', '"', text)
    return text


def _decode(value):
    """خروجی canon (داخل JS) را به مقدار قابل‌خواندن برمی‌گرداند: (نوع، متن)."""
    if isinstance(value, list):
        return 'آرایه', '[' + ', '.join(_literal(v) for v in value) + ']'
    if isinstance(value, dict):
        if 'obj' in value:
            body = ', '.join(f'{k}: {_literal(v)}' for k, v in value['obj'])
            return 'آبجکت', '{' + body + '}'
        if 'func' in value:
            return 'تابع', 'function'
        if 'undef' in value:
            return 'undefined', 'undefined'
        if 'num' in value:
            return 'عدد', value['num']
        if 'el' in value:
            return 'عنصر صفحه', value['el']
        if 'set' in value:
            return 'Set', 'Set ' + _literal(value['set'])
        if 'map' in value:
            return 'Map', 'Map ' + _literal(value['map'])
        if 'date' in value:
            return 'تاریخ', 'Date'
        return 'مقدار خاص', next(iter(value))
    if value is None:
        return 'null', 'null'
    if isinstance(value, bool):
        return 'بولین', 'true' if value else 'false'
    if isinstance(value, str):
        return 'رشته (متن)', value
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return 'عدد', str(value)


def _literal(value):
    kind, text = _decode(value)
    return json.dumps(text, ensure_ascii=False) if isinstance(value, str) else text


def _describe(text):
    if text == THROWS:
        return 'خطا', 'خطا داد'
    return _decode(json.loads(text))


def _mismatch(expected, actual):
    """راهنمایی بدون لو دادن جواب: فقط نوعِ درست گفته می‌شود."""
    want, got = _describe(expected)[0], _describe(actual)[0]
    if want != got:
        return f'نوع درست نیست: باید {want} باشد، ولی {got} است.'
    return 'نوعش درست است، ولی مقدارش نه.'


def observe_reference(code, calls=(), public=''):
    """
    راه‌حل مرجع را اجرا می‌کند و مشخص می‌کند چه چیزهایی از دانشجو بررسی شود.

    فقط متغیرها و تابع‌هایی اجباری‌اند که اسمشان در صورت مأموریت / کد اولیه /
    ورودی‌های نمونه (public) آمده باشد؛ متغیرهای کمکیِ راه‌حل مرجع مهم نیستند.
    """
    ref = observe(code, calls)
    if ref['error']:
        raise NoReference(f"راه‌حل مرجع اجرا نشد: {ref['error']}")
    mentioned = set(_IDENTIFIER.findall(public or ''))
    required = [n for n in ref['vars'] if n in mentioned]
    if not required and not ref['logs'] and not calls:
        required = [n for n, v in ref['vars'].items() if v != _FUNCTION]
    if not calls and not ref['logs']:
        if not required or any(ref['vars'][n] == _FUNCTION for n in required):
            raise NoReference(
                'رفتار تابع قابل بررسی نیست. «ورودی‌های نمونه‌ی تابع» را پر کنید.')
    ref['required'] = required
    return ref


def _check(description, passed, message='', yours=None, expected=None):
    return {'description': description, 'hidden': False, 'passed': passed,
            'message': '' if passed else _clip(message),
            'yours': None if yours is None else _clip(yours, MAX_VALUE_CHARS),
            'expected': None if expected is None else _clip(expected, MAX_VALUE_CHARS)}


def _shown(value):
    """مقدار متغیر یا خروجی فراخوانی، مثل console: رشته‌ها داخل کوتیشن."""
    if value == THROWS:
        return 'خطا داد'
    if value == _FUNCTION:
        return None          # خودِ تابع قابل مقایسه‌ی متنی نیست
    return _literal(json.loads(value))


def _call_output(value, logs):
    """آنچه یک فراخوانی تولید کرده: چاپ‌ها و مقدار برگشتی."""
    lines = [_describe(line)[1] for line in logs]
    returned = _shown(value)
    if returned is not None and not (lines and returned == 'undefined'):
        lines.append(returned)
    return '\n'.join(lines) if lines else returned


def _compare(ref, got, calls):
    if got['error']:
        return [_check('اجرای کد', False, got['error'])]
    checks = []

    expected = [_norm(line) for line in ref['logs']]
    actual = [_norm(line) for line in got['logs']]
    if expected:
        for index, line in enumerate(expected[:MAX_LINE_CHECKS]):
            label = f'خط {index + 1} خروجی console.log'
            wanted = _describe(line)[1]
            if index >= len(actual):
                checks.append(_check(label, False, 'این خط چاپ نشده است.', expected=wanted))
                continue
            checks.append(_check(label, line == actual[index], _mismatch(line, actual[index]),
                                 _describe(actual[index])[1], wanted))
        if len(actual) > len(expected):
            extra = '\n'.join(_describe(line)[1] for line in actual[len(expected):][:MAX_LINE_CHECKS])
            checks.append(_check('تعداد خط‌های خروجی', False,
                                 f'{len(actual) - len(expected)} خط اضافه چاپ کرده‌ای.', extra))
        elif expected[MAX_LINE_CHECKS:] != actual[MAX_LINE_CHECKS:]:
            checks.append(_check('ادامه‌ی خروجی', False, 'خط‌های بعدی خروجی فرق دارند.'))

    for name in ref['required']:
        value = _norm(ref['vars'][name])
        mine = _norm(got['vars'].get(name))
        label = f'{"تابع" if value == _FUNCTION else "متغیر"} {name}'
        if mine is None:
            checks.append(_check(label, False, f'{name} تعریف نشده است. اسمش را دقیق بنویس.',
                                 expected=_shown(value)))
            continue
        checks.append(_check(label, mine == value, _mismatch(value, mine),
                             None if value == _FUNCTION else _shown(mine), _shown(value)))

    for index, call in enumerate(calls):
        ref_call, my_call = ref['calls'][index], got['calls'][index]
        value, mine = _norm(ref_call['value']), _norm(my_call['value'])
        ref_logs = [_norm(x) for x in ref_call['logs']]
        my_logs = [_norm(x) for x in my_call['logs']]
        passed = value == mine and ref_logs == my_logs
        message = (_mismatch(value, mine) if value != mine
                   else 'خروجی console.log داخل این فراخوانی درست نیست.')
        # فراخوانی‌هایی که فقط کاری انجام می‌دهند (مثل $click) چیزی برای نمایش ندارند
        action = value == mine == '{"undef":1}' and not ref_logs and not my_logs
        checks.append(_check(call, passed, message,
                             None if action else _call_output(mine, my_logs),
                             None if action else _call_output(value, ref_logs)))

    return checks or [_check('اجرای کد بدون خطا', True)]


def compare_with_solutions(code, solutions, calls=(), public=''):
    """قبول است اگر نتیجه‌ی کد دانشجو با یکی از راه‌حل‌ها یکی باشد."""
    best, best_score = None, -1.0
    problem = 'راه‌حل مرجعی ثبت نشده است.'
    for solution in solutions:
        try:
            ref = observe_reference(solution, calls, public)
        except NoReference as e:
            problem = str(e)
            continue
        checks = _compare(ref, observe(code, calls, names=ref['vars']), calls)
        score = sum(c['passed'] for c in checks) / len(checks)
        if score == 1:
            return checks
        if score > best_score:
            best, best_score = checks, score
    if best is None:
        raise NoReference(problem)
    return best
