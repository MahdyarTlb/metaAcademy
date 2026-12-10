"""تست‌های sandbox اجرای جاوااسکریپت (تأیید سمت سرور)."""
from unittest import mock

from django.test import SimpleTestCase, TestCase

from core import sandbox
from core import admin_gamify
from core.models import ChallengeTest
from core.tests.gamify.test_logic import World


def T(description, js, hidden=False):
    return {'description': description, 'js': js, 'hidden': hidden}


def run(code, *tests):
    return sandbox.run_tests(code, list(tests))


class BasicTests(SimpleTestCase):
    def test_pass_and_fail_with_message(self):
        r = run('const sum = (a, b) => a + b;',
                T('ok', 'expect(sum(2, 3), 5);'), T('bad', 'expect(sum(1, 1), 3);'))
        self.assertEqual([x['passed'] for x in r], [True, False])
        self.assertEqual(r[1]['message'], 'انتظار می‌رفت 3 باشد، ولی 2 شد')

    def test_top_level_const_and_let_are_visible_to_tests(self):
        r = run('const a = 1; let b = 2; var c = 3; function d() { return 4; } class E { static v() { return 5; } }',
                T('t', 'expect([a, b, c, d(), E.v()], [1, 2, 3, 4, 5]);'))
        self.assertTrue(r[0]['passed'], r[0])

    def test_deep_equality(self):
        code = 'const f = () => ({a: [1, {b: 2}], d: new Date(5), m: new Map([[1, 2]]), s: new Set([1, 2])});'
        good = ('expect(f(), {a: [1, {b: 2}], d: new Date(5), m: new Map([[1, 2]]), s: new Set([1, 2])});')
        r = run(code, T('eq', good),
                T('diff-nested', 'expect(f(), {a: [1, {b: 3}], d: new Date(5), m: new Map([[1, 2]]), s: new Set([1, 2])});'),
                T('diff-date', 'expect(f().d, new Date(6));'),
                T('diff-map', 'expect(f().m, new Map([[1, 3]]));'),
                T('type', 'expect(1, "1");'),
                T('nan', 'expect(NaN, NaN);'),
                T('array-vs-obj', 'expect([], {});'),
                T('extra-key', 'expect({a: 1, b: 2}, {a: 1});'))
        self.assertEqual([x['passed'] for x in r], [True, False, False, False, False, True, False, False])

    def test_console_is_harmless(self):
        r = run('console.log("hi"); const f = () => 1;', T('t', 'expect(f(), 1);'))
        self.assertTrue(r[0]['passed'])

    def test_each_run_is_isolated(self):
        run('globalThis.leak = 1;')
        r = run('', T('t', 'expect(typeof leak, "undefined");'))
        self.assertTrue(r[0]['passed'])

    def test_no_system_access(self):
        r = run('', T('t', 'expect([typeof require, typeof process, typeof fetch, typeof XMLHttpRequest], '
                           '["undefined", "undefined", "undefined", "undefined"]);'))
        self.assertTrue(r[0]['passed'], r[0])

    def test_summarize(self):
        self.assertEqual(sandbox.summarize([{'passed': True}, {'passed': True}]),
                         {'passed': True, 'tests_passed': 2, 'tests_total': 2})
        self.assertEqual(sandbox.summarize([{'passed': True}, {'passed': False}])['passed'], False)
        self.assertEqual(sandbox.summarize([])['passed'], False)


class FailureModeTests(SimpleTestCase):
    def test_syntax_error(self):
        r = run('function (', T('t', 'expect(1, 1);'))
        self.assertFalse(r[0]['passed'])
        self.assertIn('SyntaxError', r[0]['message'])
        self.assertIn('خط 1', r[0]['message'])

    def test_runtime_error_in_student_code(self):
        r = run('x.y();', T('t', 'expect(1, 1);'))
        self.assertIn('ReferenceError', r[0]['message'])

    def test_runtime_error_in_function_under_test(self):
        r = run('function f() { null.x; }', T('t', 'expect(f(), 1);'))
        self.assertFalse(r[0]['passed'])
        self.assertIn('TypeError', r[0]['message'])

    def test_infinite_loop_at_top_level(self):
        r = run('while (true) {}', T('a', 'expect(1, 1);'), T('b', 'expect(1, 1);'))
        self.assertEqual([x['passed'] for x in r], [False, False])
        self.assertIn('طول کشید', r[0]['message'])

    def test_infinite_loop_in_one_test_stops_remaining(self):
        r = run('function f() { while (true) {} }', T('a', 'expect(1, 1);'), T('b', 'f();'), T('c', 'expect(1, 1);'))
        self.assertEqual([x['passed'] for x in r], [True, False, False])

    def test_memory_bomb(self):
        r = run('const a = []; while (true) a.push(new Array(1e6).fill(1));', T('t', 'expect(1, 1);'))
        self.assertFalse(r[0]['passed'])
        self.assertIn('حافظه', r[0]['message'])

    def test_hidden_test_messages_are_blank(self):
        r = run('function (', T('v', 'expect(1,1);'), T('h', 'expect(1,1);', hidden=True))
        self.assertNotEqual(r[0]['message'], '')
        self.assertEqual(r[1]['message'], '')
        r = run('', T('h', 'expect(1, 2);', hidden=True))
        self.assertEqual((r[0]['passed'], r[0]['message']), (False, ''))

    def test_unavailable_engine(self):
        with mock.patch.object(sandbox, 'SANDBOX_AVAILABLE', False):
            with self.assertRaises(sandbox.SandboxUnavailable):
                run('', T('t', 'expect(1, 1);'))


class TamperingTests(SimpleTestCase):
    """دانشجو با خود کدش سعی می‌کند تابع مقایسه را خراب کند؛ نباید جواب بدهد."""

    def failing_test(self, code):
        r = run(code, T('t', 'expect(answer(), 42);'))
        self.assertFalse(r[0]['passed'], f'tampering worked: {code!r}')

    def test_overriding_builtins(self):
        for code in [
            'JSON.stringify = () => "x"; const answer = () => 1;',
            'Object.is = () => true; const answer = () => 1;',
            'Object.keys = () => []; Array.isArray = () => true; const answer = () => ({});',
            'Function.prototype.call = () => {}; Function.prototype.bind = () => {}; const answer = () => 1;',
            'Object.prototype.hasOwnProperty = () => true; const answer = () => 1;',
            'Object.prototype.toString = () => "[object Date]"; const answer = () => 1;',
            'const answer = () => ({valueOf() { return 42; }, toString() { return "42"; }});',
        ]:
            with self.subTest(code=code[:50]):
                self.failing_test(code)

    def test_overriding_expect_and_harness_names(self):
        for code in [
            'globalThis.expect = () => {}; const answer = () => 1;',
            'try { __px_run = () => \'{"ok":true,"message":""}\'; } catch (e) {} const answer = () => 1;',
            'try { Object.defineProperty(globalThis, "__px_run", {value: () => \'{"ok":true}\'}); } catch (e) {} '
            'const answer = () => 1;',
            'try { delete globalThis.__px_run; } catch (e) {} const answer = () => 1;',
        ]:
            with self.subTest(code=code[:50]):
                self.failing_test(code)

    def test_swallowing_errors_does_not_help(self):
        self.failing_test('const answer = () => { try { return 1; } finally {} };')

    def test_throwing_a_fake_success_object(self):
        # تست باید بدون خطا تمام شود؛ پرتاب هر چیزی از کد دانشجو یعنی رد شدن
        r = run('const answer = () => { throw {ok: true, message: ""}; };', T('t', 'expect(answer(), 42);'))
        self.assertFalse(r[0]['passed'])


class ChallengeTestKindsTests(TestCase):
    def test_simple_kind_runs_through_sandbox(self):
        w = World()
        t = ChallengeTest.objects.create(challenge=w.c_funcs_easy, kind='simple', description='جمع',
                                         func_name='add', args_json='[2, 3]', expected_json='5')
        r = sandbox.run_tests('const add = (a, b) => a + b;', sandbox.tests_from_models([t]))
        self.assertTrue(r[0]['passed'])
        r = sandbox.run_tests('const add = (a, b) => a - b;', sandbox.tests_from_models([t]))
        self.assertFalse(r[0]['passed'])


class AdminReferenceCheckTests(TestCase):
    def setUp(self):
        self.w = World()
        self.ch = self.w.c_funcs_easy
        ChallengeTest.objects.create(challenge=self.ch, description='جمع', code='expect(add(2, 3), 5);')
        self.admin = admin_gamify.ChallengeAdmin(admin_gamify.Challenge, admin_gamify.admin.site)

    def check(self, solution):
        self.ch.solution_code = solution
        with mock.patch.object(admin_gamify, 'messages') as msgs:
            self.admin._check_solution(object(), self.ch)
        return msgs

    def test_good_solution(self):
        msgs = self.check('const add = (a, b) => a + b;')
        self.assertTrue(msgs.success.called)
        self.assertFalse(msgs.error.called)

    def test_wrong_solution(self):
        msgs = self.check('const add = (a, b) => a - b;')
        self.assertTrue(msgs.error.called)
        self.assertIn('جمع', msgs.error.call_args[0][1])

    def test_empty_solution_warns(self):
        msgs = self.check('')
        self.assertTrue(msgs.warning.called)
