"""سازنده‌های کوتاه برای نوشتن جلسه، مأموریت و سوال کوییز."""

_XP_CH = {1: 20, 2: 40, 3: 70}
_XP_Q = {1: 15, 2: 25, 3: 40}


def lesson(slug, title, blurb, missions, quiz):
    """یک جلسه = یک مفهوم. شماره‌ی جلسه از ترتیب لیست در __init__ مشخص می‌شود."""
    return dict(slug=slug, title=title, blurb=blurb, missions=missions, quiz=quiz)


def M(title, description, starter, solution, hint, difficulty=1, calls=(), alternatives=()):
    return dict(title=title, description=description, starter=starter, solution=solution,
                hint=hint, difficulty=difficulty, xp=_XP_CH[difficulty],
                calls='\n'.join(calls), alternatives=list(alternatives))


def _q(qtype, difficulty, prompt, payload, explanation):
    return dict(qtype=qtype, difficulty=difficulty, xp=_XP_Q[difficulty], prompt=prompt,
                payload=payload, explanation=explanation)


def TF(prompt, statement, answer, explanation, code='', d=1):
    payload = {'statement': statement, 'answer': answer}
    if code:
        payload['code'] = code
    return _q('true_false', d, prompt, payload, explanation)


def PO(prompt, code, options, answer, explanation, d=1):
    return _q('predict_output', d, prompt, {'code': code, 'options': options, 'answer': answer}, explanation)


def FB(prompt, template, answers, options, explanation, d=1):
    return _q('fill_blank', d, prompt, {'template': template, 'answers': answers, 'options': options},
              explanation)


def OL(prompt, lines, distractors, explanation, d=2):
    return _q('order_lines', d, prompt, {'lines': lines, 'distractors': distractors}, explanation)


def MP(prompt, pairs, explanation, d=1):
    return _q('match_pairs', d, prompt, {'pairs': pairs}, explanation)


def FBUG(prompt, code_lines, bug_lines, explanation, d=2):
    return _q('find_bug', d, prompt, {'code_lines': code_lines, 'bug_lines': bug_lines}, explanation)
