"""مفهوم‌ها، جلسه‌ها و سازنده‌های کوتاه برای نوشتن مأموریت و سوال."""

# (slug, نام, پیش‌نیازها)
CONCEPTS = [
    ('vars', 'متغیرها و انواع داده', []),
    ('cond', 'شرط‌ها و عملگرها', ['vars']),
    ('loops', 'حلقه‌ها', ['cond']),
    ('funcs', 'توابع', ['loops']),
    ('arrays', 'آرایه‌ها', ['funcs']),
    ('strings', 'رشته‌ها', ['cond']),
    ('objects', 'اشیاء', ['arrays']),
    ('hof', 'توابع مرتبه‌بالا', ['arrays', 'funcs']),
    ('closures', 'Scope، Closure و بازگشت', ['funcs']),
    ('es6', 'ES6+ مدرن', ['objects', 'hof']),
]

# (شماره، عنوان، توضیح، روز نسبت به امروز)
SESSIONS = [
    (1, '🛰️ ایستگاه فضایی: متغیرها و انواع داده', 'let و const، عددها و رشته‌ها، تله‌های typeof و تبدیل نوع.', -35),
    (2, '🏰 نگهبان قلعه: شرط‌ها و عملگرها', 'if/else، مقایسه‌ی سخت و نرم، truthy/falsy و عملگر ??.', -28),
    (3, '🌙 بازار شب: حلقه‌ها', 'for، while، for…of، break/continue و الگوهای تکرار.', -21),
    (4, '🏭 کارخانه‌ی توابع', 'پارامتر پیش‌فرض، rest، arrow function و ترکیب توابع.', -14),
    (5, '📦 انبار بزرگ: آرایه‌ها', 'push/pop، slice، sort، حذف تکراری‌ها و برش آرایه.', -7),
    (6, '🔐 مترجم رمز: رشته‌ها', 'متدهای رشته، پالیندروم، رمز سزار و قالب‌بندی.', 0),
    (7, '🎴 کارت بازیکن: اشیاء', 'کلید و مقدار، شمارش، ادغام بدون تغییر و گروه‌بندی.', 7),
    (8, '🧪 کارگاه داده: map / filter / reduce', 'تبدیل و فیلتر و جمع‌بندی داده بدون حلقه‌ی دستی.', 14),
    (9, '🪞 تالار آینه‌ها: Closure و بازگشت', 'متغیر خصوصی، once، توان بازگشتی و flatten.', 21),
    (10, '🚀 پروژه‌ی پایانی: ES6+ و گزارش فروش', 'destructuring، Set/Map، spread و یک گزارش واقعی.', 28),
]

_XP_CH = {1: 20, 2: 40, 3: 70}
_XP_Q = {1: 15, 2: 25, 3: 40}


def S(func, args, expected, desc, hidden=False):
    """تست ساده: صدا زدن تابع با args و مقایسه با expected (هر دو JSON)."""
    return ('simple', desc, hidden, dict(func=func, args=args, expected=expected))


def K(desc, code, hidden=False):
    """تست کدی: با expect(actual, expected)."""
    return ('code', desc, hidden, code)


def CH(session, concept, title, description, starter, solution, hint, difficulty, tests):
    return dict(session=session, concept=concept, title=title, description=description,
                starter=starter, solution=solution, hint=hint, difficulty=difficulty,
                xp=_XP_CH[difficulty], tests=tests)


def _q(session, concept, qtype, difficulty, prompt, payload, explanation):
    return dict(session=session, concept=concept, qtype=qtype, difficulty=difficulty,
                xp=_XP_Q[difficulty], prompt=prompt, payload=payload, explanation=explanation)


def TF(session, concept, d, prompt, statement, answer, explanation, code=''):
    payload = {'statement': statement, 'answer': answer}
    if code:
        payload['code'] = code
    return _q(session, concept, 'true_false', d, prompt, payload, explanation)


def PO(session, concept, d, prompt, code, options, answer, explanation):
    return _q(session, concept, 'predict_output', d, prompt,
              {'code': code, 'options': options, 'answer': answer}, explanation)


def FB(session, concept, d, prompt, template, answers, options, explanation):
    return _q(session, concept, 'fill_blank', d, prompt,
              {'template': template, 'answers': answers, 'options': options}, explanation)


def OL(session, concept, d, prompt, lines, distractors, explanation):
    return _q(session, concept, 'order_lines', d, prompt,
              {'lines': lines, 'distractors': distractors}, explanation)


def MP(session, concept, d, prompt, pairs, explanation):
    return _q(session, concept, 'match_pairs', d, prompt, {'pairs': pairs}, explanation)


def FBUG(session, concept, d, prompt, code_lines, bug_lines, explanation):
    return _q(session, concept, 'find_bug', d, prompt,
              {'code_lines': code_lines, 'bug_lines': bug_lines}, explanation)
