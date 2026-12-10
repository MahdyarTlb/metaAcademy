"""
یکسان‌بودن منطق مقایسه‌ی runner مرورگر (static/js/gamify-runner.js) با sandbox سرور.
اگر این دو از هم فاصله بگیرند، دانشجو در مرورگر «موفق» می‌بیند ولی سرور رد می‌کند (یا برعکس).
"""
from pathlib import Path

from django.test import SimpleTestCase

from core import sandbox

RUNNER = Path(__file__).resolve().parents[3] / 'static' / 'js' / 'gamify-runner.js'

# (کد دانشجو، کد تست) — بدون وابستگی به نتیجه‌ی مورد انتظار؛ فقط دو موتور باید یکسان جواب بدهند
CASES = [
    ('const sum = (a, b) => a + b;', 'expect(sum(2, 3), 5);'),
    ('const sum = (a, b) => a + b;', 'expect(sum(2, 3), 6);'),
    ('', 'expect(NaN, NaN);'),
    ('', 'expect(0, -0);'),
    ('', 'expect(1, "1");'),
    ('', 'expect([], {});'),
    ('', 'expect([1, [2, {a: 3}]], [1, [2, {a: 3}]]);'),
    ('', 'expect([1, [2, {a: 3}]], [1, [2, {a: 4}]]);'),
    ('', 'expect({a: 1, b: 2}, {a: 1});'),
    ('', 'expect({a: 1}, {a: 1, b: undefined});'),
    ('', 'expect(new Date(5), new Date(5));'),
    ('', 'expect(new Date(5), new Date(6));'),
    ('', 'expect(new Map([[1, 2]]), new Map([[1, 2]]));'),
    ('', 'expect(new Map([[1, 2]]), new Map([[1, 3]]));'),
    ('', 'expect(new Set([1, 2]), new Set([1, 2]));'),
    ('', 'expect(new Set([1, 2]), new Set([1, 3]));'),
    ('', 'expect(null, undefined);'),
    ('', 'expect(null, null);'),
    ('', 'expect("a", "a");'),
    ('', 'expect(() => 1, () => 1);'),
    ('', 'throw new TypeError("boom");'),
    ('', 'expect(undefinedVariable, 1);'),
]


class RunnerParityTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not sandbox.SANDBOX_AVAILABLE:
            return
        cls.source = RUNNER.read_text(encoding='utf-8')

    def setUp(self):
        if not sandbox.SANDBOX_AVAILABLE:
            self.fail('mini-racer نصب نیست (python -m pip install -r requirements.txt)')
        self.assertTrue(RUNNER.exists(), RUNNER)

    def browser_result(self, student_code, test_js):
        """runner را در یک V8 جدا لود می‌کند و یک تست را اجرا می‌کند (مثل Worker، با هم‌دامنه‌ی کد دانشجو)."""
        import json
        from py_mini_racer import MiniRacer
        ctx = MiniRacer()
        try:
            ctx.eval(self.source)
            ctx.eval(student_code)
            return json.loads(ctx.eval(f'JSON.stringify(PXRunner.runTest({json.dumps(test_js)}))'))
        finally:
            ctx.close()

    def test_same_verdict_and_message_as_server(self):
        for student_code, test_js in CASES:
            with self.subTest(test=test_js):
                server = sandbox.run_tests(student_code, [{'description': 'd', 'js': test_js, 'hidden': False}])[0]
                browser = self.browser_result(student_code, test_js)
                self.assertEqual(browser['ok'], server['passed'])
                self.assertEqual(browser['message'], server['message'])

    def test_runner_has_worker_entry_point(self):
        self.assertIn('importScripts', self.source)
        self.assertIn('root.onmessage', self.source)
