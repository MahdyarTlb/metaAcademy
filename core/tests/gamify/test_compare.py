"""تصحیح مأموریت با مقایسه‌ی نتیجه‌ی اجرا با راه‌حل مرجع."""
from django.test import SimpleTestCase

from core import sandbox


class CompareTests(SimpleTestCase):
    def passed(self, code, solutions, calls=()):
        return all(c['passed'] for c in sandbox.compare_with_solutions(code, solutions, calls))

    def test_same_result_different_text(self):
        self.assertTrue(self.passed('let total=5\nconsole.log( total )',
                                    ['const total = 2 + 3; console.log(total);']))

    def test_wrong_output(self):
        self.assertFalse(self.passed('console.log("5");', ['console.log(5);']))

    def test_any_solution_is_accepted(self):
        self.assertTrue(self.passed('console.log("b")', ['console.log("a")', 'console.log("b")']))

    def test_function_calls(self):
        ref = ['function sum(a, b) { return a + b; }']
        self.assertTrue(self.passed('const sum = (x, y) => y + x;', ref, ['sum(2, 3)']))
        self.assertFalse(self.passed('const sum = () => 5;', ref, ['sum(2, 3)', 'sum(1, 1)']))

    def test_functions_without_calls_are_rejected(self):
        with self.assertRaises(sandbox.NoReference):
            self.passed('function f(){}', ['function f() { return 1; }'])

    def test_helper_variables_are_not_required(self):
        self.assertTrue(self.passed('console.log(6)', ['let temp = 3; console.log(temp * 2)']))

    def test_multiple_args_equal_one_string(self):
        self.assertTrue(self.passed('console.log(`age: ${20}`)', ['console.log("age:", 20)']))

    def test_float_rounding(self):
        self.assertTrue(self.passed('console.log(0.3)', ['console.log(0.1 + 0.2)']))

    def test_named_variable_is_required(self):
        ref = ['const total = 5; console.log(total)']
        checks = sandbox.compare_with_solutions('console.log(5)', ref, public='متغیر `total` را بساز')
        self.assertFalse(sandbox.summarize(checks)['passed'])

    def test_reports_both_actual_and_expected(self):
        checks = sandbox.compare_with_solutions('console.log("x")', ['console.log("y")'])
        self.assertEqual((checks[0]['yours'], checks[0]['expected']), ('x', 'y'))


class BrowserEnvironmentTests(SimpleTestCase):
    """مأموریت‌های DOM، رویداد و localStorage روی مرورگر شبیه‌سازی‌شده."""

    def passed(self, code, solution, calls):
        return all(c['passed'] for c in sandbox.compare_with_solutions(code, [solution], calls))

    def test_dom_events_and_storage(self):
        setup = 'document.body.innerHTML = \'<button id="b">0</button>\';\n'
        ref = setup + ('let n = 0;\nconst b = document.querySelector("#b");\n'
                       'b.addEventListener("click", () => { n++; b.textContent = n; '
                       'localStorage.setItem("n", n); });')
        mine = setup + ('let c = 0;\ndocument.getElementById("b").onclick = function () { c += 1; '
                        'this.innerText = String(c); localStorage.setItem("n", String(c)); };')
        calls = ['$click("#b")', '$click("#b")', '$text("#b")', 'localStorage.getItem("n")']
        self.assertTrue(self.passed(mine, ref, calls))
        self.assertFalse(self.passed(setup, ref, calls))

    def test_every_run_has_a_fresh_page_and_storage(self):
        code = 'console.log(localStorage.getItem("k")); localStorage.setItem("k", "1");'
        for _ in range(2):
            self.assertTrue(self.passed(code, 'console.log(null); localStorage.length;', ()))
