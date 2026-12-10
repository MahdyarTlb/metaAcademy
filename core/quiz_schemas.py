"""
اعتبارسنجی ساختار JSON سوال‌های کوییز (QuizQuestion.payload).

هر نوع سوال یک ساختار مشخص داره. این ماژول هم موقع ذخیره در ادمین استفاده می‌شه
(تا مربی JSON اشتباه ذخیره نکنه) و هم مرحله‌های بعد (تصحیح پاسخ) ازش استفاده می‌کنن.
"""
import json

from django.core.exceptions import ValidationError

FILL_BLANK = 'fill_blank'
ORDER_LINES = 'order_lines'
MATCH_PAIRS = 'match_pairs'
FIND_BUG = 'find_bug'
PREDICT_OUTPUT = 'predict_output'
TRUE_FALSE = 'true_false'

QUIZ_TYPE_CHOICES = [
    (FILL_BLANK, 'تکمیل کد با کشیدن'),
    (ORDER_LINES, 'مرتب‌سازی خطوط کد'),
    (MATCH_PAIRS, 'جفت‌کردن'),
    (FIND_BUG, 'باگ‌یاب'),
    (PREDICT_OUTPUT, 'خروجی چیه؟'),
    (TRUE_FALSE, 'درست / غلط'),
]

BLANK_MARK = '___'

# مثال هر نوع (در راهنمای ادمین نمایش داده می‌شه)
EXAMPLES = {
    FILL_BLANK: {
        'template': 'function ___ add(a, b) {\n  ___ a + b;\n}',
        'answers': ['function', 'return'],
        'options': ['function', 'return', 'print', 'var'],
    },
    ORDER_LINES: {
        'lines': [
            'function factorial(n) {',
            '  if (n <= 1) return 1;',
            '  return n * factorial(n - 1);',
            '}',
        ],
        'distractors': ['  return n + factorial(n - 1);'],
    },
    MATCH_PAIRS: {
        'pairs': [['typeof 5', '"number"'], ['typeof "a"', '"string"'], ['typeof true', '"boolean"']],
    },
    FIND_BUG: {
        'code_lines': [
            'for (let i = 0; i <= arr.length; i++) {',
            '  sum += arr[i];',
            '}',
            'return sum;',
        ],
        'bug_lines': [1],
    },
    PREDICT_OUTPUT: {
        'code': 'console.log([1, 2, 3].map(x => x * 2))',
        'options': ['[1, 2, 3]', '[2, 4, 6]', '6'],
        'answer': 1,
    },
    TRUE_FALSE: {
        'statement': 'این کد خطا می‌دهد؟',
        'code': 'const x = 5;\nx = 6;',
        'answer': True,
    },
}


def examples_as_text():
    """متن راهنما برای ادمین: مثال JSON هر نوع."""
    parts = []
    labels = dict(QUIZ_TYPE_CHOICES)
    for qtype, example in EXAMPLES.items():
        parts.append(f'{labels[qtype]} ({qtype}):\n'
                     + json.dumps(example, ensure_ascii=False, indent=2))
    return '\n\n'.join(parts)


# ─── ابزارهای کمکی ───

def _fail(msg):
    raise ValidationError(msg)


def _str_list(payload, key, *, min_len=1, max_len=30, required=True):
    value = payload.get(key)
    if value is None and not required:
        return []
    if not isinstance(value, list):
        _fail(f'«{key}» باید یک لیست باشد.')
    if not (min_len <= len(value) <= max_len):
        _fail(f'«{key}» باید بین {min_len} تا {max_len} مورد داشته باشد.')
    if not all(isinstance(v, str) and v.strip() for v in value):
        _fail(f'همه‌ی موارد «{key}» باید متن غیرخالی باشند.')
    return value


def _validate_fill_blank(p):
    template = p.get('template')
    if not isinstance(template, str) or not template.strip():
        _fail('«template» باید متن کد باشد و جای خالی‌ها با ___ مشخص شوند.')
    answers = _str_list(p, 'answers', max_len=8)
    options = _str_list(p, 'options', min_len=len(answers), max_len=14)
    if template.count(BLANK_MARK) != len(answers):
        _fail(f'تعداد ___ در template ({template.count(BLANK_MARK)}) '
              f'با تعداد answers ({len(answers)}) برابر نیست.')
    pool = list(options)
    for ans in answers:
        if ans not in pool:
            _fail(f'جواب «{ans}» در options وجود ندارد.')
        pool.remove(ans)


def _validate_order_lines(p):
    _str_list(p, 'lines', min_len=2, max_len=15)
    _str_list(p, 'distractors', min_len=0, max_len=6, required=False)


def _validate_match_pairs(p):
    pairs = p.get('pairs')
    if not isinstance(pairs, list) or not (2 <= len(pairs) <= 6):
        _fail('«pairs» باید لیستی از ۲ تا ۶ جفت باشد.')
    lefts, rights = [], []
    for pair in pairs:
        if (not isinstance(pair, list) or len(pair) != 2
                or not all(isinstance(x, str) and x.strip() for x in pair)):
            _fail('هر جفت باید دقیقاً دو متن غیرخالی باشد: ["چپ", "راست"].')
        lefts.append(pair[0])
        rights.append(pair[1])
    if len(set(lefts)) != len(lefts) or len(set(rights)) != len(rights):
        _fail('موارد سمت چپ یا سمت راست نباید تکراری باشند.')


def _validate_find_bug(p):
    lines = _str_list(p, 'code_lines', min_len=2, max_len=25)
    bug_lines = p.get('bug_lines')
    if not isinstance(bug_lines, list) or not bug_lines:
        _fail('«bug_lines» باید لیست شماره خط‌های دارای باگ باشد (از ۱ شروع می‌شود).')
    for n in bug_lines:
        if not isinstance(n, int) or isinstance(n, bool) or not (1 <= n <= len(lines)):
            _fail(f'شماره خط {n!r} در محدوده‌ی code_lines نیست.')


def _validate_predict_output(p):
    code = p.get('code')
    if not isinstance(code, str) or not code.strip():
        _fail('«code» باید متن کد باشد.')
    options = _str_list(p, 'options', min_len=2, max_len=6)
    answer = p.get('answer')
    if not isinstance(answer, int) or isinstance(answer, bool) or not (0 <= answer < len(options)):
        _fail('«answer» باید شماره‌ی گزینه‌ی درست باشد (از ۰ شروع می‌شود).')


def _validate_true_false(p):
    statement = p.get('statement')
    if not isinstance(statement, str) or not statement.strip():
        _fail('«statement» باید متن گزاره باشد.')
    code = p.get('code', '')
    if code is not None and not isinstance(code, str):
        _fail('«code» باید متن باشد.')
    if not isinstance(p.get('answer'), bool):
        _fail('«answer» باید true یا false باشد.')


_VALIDATORS = {
    FILL_BLANK: _validate_fill_blank,
    ORDER_LINES: _validate_order_lines,
    MATCH_PAIRS: _validate_match_pairs,
    FIND_BUG: _validate_find_bug,
    PREDICT_OUTPUT: _validate_predict_output,
    TRUE_FALSE: _validate_true_false,
}


def validate_quiz_payload(qtype, payload):
    """اگه ساختار JSON با نوع سوال نخونه، ValidationError می‌ده."""
    validator = _VALIDATORS.get(qtype)
    if validator is None:
        _fail(f'نوع سوال «{qtype}» ناشناخته است.')
    if not isinstance(payload, dict):
        _fail('محتوای سوال باید یک شیء JSON باشد.')
    validator(payload)
