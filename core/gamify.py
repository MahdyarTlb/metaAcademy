"""
منطق همزاد دیجیتال (Learning Twin) و گیمیفیکیشن.

این ماژول هیچ‌چیز از HTTP نمی‌دونه (ویوها در مرحله‌ی بعد صداش می‌زنن) و شامل:
  ۱) فرمول تسلط (امتیاز تلاش، به‌روزرسانی، فراموشی)
  ۲) XP، سطح و streak
  ۳) ثبت تلاش مأموریت و کوییز
  ۴) انتخاب سوال‌های کوییز، آماده‌سازی برای کلاینت (بدون جواب) و تصحیح
  ۵) نشان‌ها
  ۶) تصویر همزاد، تحلیل متنی و پیشنهاد مأموریت بعدی

ثابت‌های بالای فایل عددهای «اکتشافی» هستن و باید با داده‌ی واقعی تنظیم بشن.
"""
import random
from datetime import timedelta

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from .models import (
    Concept, Challenge, ChallengeAttempt, QuizAttempt, TwinSkill,
    GameProfile, XPEvent, Badge, EnrollmentBadge, QuizQuestion, Session,
)
from . import quiz_schemas as qs

# ─────────────────────────────────────────────────────────────
#  ثابت‌های قابل تنظیم
# ─────────────────────────────────────────────────────────────
HINT_PENALTY_PER_USE = 0.15      # کسر امتیاز تلاش بابت هر راهنما
RETRY_PENALTY = 0.10             # کسر امتیاز بابت هر تلاش اضافه (مأموریت)
QUIZ_RETRY_PENALTY = 0.20        # کسر امتیاز بابت هر تلاش اضافه (کوییز)
MIN_PASS_SCORE = 0.4             # حداقل امتیاز یک حل موفق

BASE_LEARNING_RATE = 0.15        # lr = BASE + PER_DIFFICULTY × سختی
LEARNING_RATE_PER_DIFFICULTY = 0.10
REPEAT_FACTOR = 0.5              # وزن تلاش روی مأموریت/سوالی که قبلاً حل شده
QUIZ_FACTOR = 0.5                # وزن کوییز نسبت به مأموریت کدنویسی
DECAY_PER_DAY = 0.97             # افت تسلط به‌ازای هر روز بدون تمرین

HINT_XP_COST = 10                # هزینه‌ی گرفتن راهنما (همان لحظه از XP کم می‌شود؛ بدون XP کافی راهنما داده نمی‌شود)
QUIZ_BONUS_XP = 50               # جایزه‌ی تکمیل کوییز یک جلسه

# سرعت: زمان «مورد انتظار» (ثانیه) بر اساس سختی. تا همین زمان امتیاز سرعت کامل است؛
# تا ۳ برابرش کم می‌شود و بعدش صفر است.
SPEED_EXPECTED_QUIZ = {1: 30, 2: 60, 3: 100}
SPEED_EXPECTED_CHALLENGE = {1: 240, 2: 480, 3: 840}
SPEED_SLOW_FACTOR = 3.0
SPEED_MASTERY_WEIGHT = 0.15     # حداکثر کسر امتیاز تسلط بابت کندی (فقط برای پاسخ درست)
SPEED_WINDOW = 20               # میانگین سرعت روی آخرین N حل
SPEED_MIN_SAMPLES = 3           # کمتر از این، «هنوز مشخص نیست»

STRONG_THRESHOLD = 0.7
MID_THRESHOLD = 0.4
PREREQ_THRESHOLD = 0.5           # تسلط لازم در پیش‌نیاز برای پیشنهاد مفهوم بعدی
REVIEW_AFTER_DAYS = 7

LEVEL_THRESHOLDS = [0, 100, 300, 600, 1000, 1500, 2100, 2800, 3600, 4500]
LEVEL_TITLES = {1: 'سطح پایه', 2: 'نوزاد مار', 3: 'مار جوان', 4: 'اژدها', 5: 'پادشاه'}
MAX_STAGE = 5


class GamifyError(Exception):
    """ورودی نامعتبر یا دسترسی نادرست (ویو اون رو به خطای ۴۰۰ تبدیل می‌کنه)."""


class NotEnoughXP(GamifyError):
    """XP کافی برای این کار نیست؛ have = XP فعلی، need = هزینه."""

    def __init__(self, have, need):
        super().__init__(f'XP کافی نیست: {have} از {need}')
        self.have = have
        self.need = need


class InvalidAnswer(GamifyError):
    """قالب پاسخ کوییز درست نیست."""


# ─────────────────────────────────────────────────────────────
#  ۱) فرمول تسلط
# ─────────────────────────────────────────────────────────────

def attempt_score(passed, hints_used, attempt_no):
    """امتیاز یک تلاش بین ۰ تا ۱."""
    if not passed:
        return 0.0
    score = 1.0 - HINT_PENALTY_PER_USE * hints_used - RETRY_PENALTY * (attempt_no - 1)
    return max(MIN_PASS_SCORE, min(1.0, score))


def learning_rate(difficulty, factor=1.0):
    return (BASE_LEARNING_RATE + LEARNING_RATE_PER_DIFFICULTY * difficulty) * factor


def next_mastery(mastery, score, difficulty, factor=1.0):
    """تسلط جدید = قبلی + lr × (امتیاز − قبلی)"""
    new = mastery + learning_rate(difficulty, factor) * (score - mastery)
    return round(min(1.0, max(0.0, new)), 6)


def effective_mastery(mastery, last_practiced, now=None):
    """تسلط با احتساب فراموشی (هر روز کامل بدون تمرین = ضرب در DECAY_PER_DAY)."""
    if not last_practiced:
        return mastery
    now = now or timezone.now()
    days = max(0, int((now - last_practiced).total_seconds() // 86400))
    return mastery * (DECAY_PER_DAY ** days)


# ─────────────────────────────────────────────────────────────
#  ۲) XP، سطح، streak
# ─────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────
#  سرعت (تایمر روی همزاد اثر دارد)
# ─────────────────────────────────────────────────────────────

SPEED_LABELS = [
    (0.8, 'excellent', 'عالی'),
    (0.6, 'good', 'خوب'),
    (0.35, 'average', 'متوسط'),
    (0.0, 'slow', 'نیازمند تمرین'),
]


def speed_score(duration_sec, difficulty, expected_table):
    """امتیاز سرعت ۰..۱؛ اگه زمان ثبت نشده (۰) None برمی‌گردونه."""
    if not duration_sec or duration_sec <= 0:
        return None
    expected = expected_table.get(difficulty) or expected_table[max(expected_table)]
    ratio = duration_sec / expected
    if ratio <= 1:
        return 1.0
    if ratio >= SPEED_SLOW_FACTOR:
        return 0.0
    return round(1.0 - (ratio - 1) / (SPEED_SLOW_FACTOR - 1), 4)


def speed_label(score):
    for threshold, key, text in SPEED_LABELS:
        if score >= threshold:
            return key, text
    return SPEED_LABELS[-1][1], SPEED_LABELS[-1][2]


def _speed_dict(score):
    if score is None:
        return None
    key, text = speed_label(score)
    return {'score': round(score, 3), 'key': key, 'label': text}


def _apply_speed(score, speed):
    """کندی، امتیاز تسلطِ یک پاسخ درست را حداکثر ۱۵٪ کم می‌کند (روانی در حل)."""
    if speed is None:
        return score
    return max(MIN_PASS_SCORE, score * (1.0 - SPEED_MASTERY_WEIGHT * (1.0 - speed)))


def speed_profile(enrollment):
    """
    میانگین سرعت دانشجو روی آخرین حل‌های درست (کوییز + مأموریت).
    فقط «اولین حل درست» هر سوال/مأموریت حساب می‌شه تا تکرار، آمار رو خراب نکنه.
    """
    samples = []   # (زمان, امتیاز)
    seen = set()
    for a in (QuizAttempt.objects.filter(enrollment=enrollment, correct=True, duration_sec__gt=0)
              .select_related('question').order_by('created_at', 'id')):
        if ('q', a.question_id) in seen:
            continue
        seen.add(('q', a.question_id))
        samples.append((a.created_at, speed_score(a.duration_sec, a.question.difficulty,
                                                 SPEED_EXPECTED_QUIZ)))
    for a in (ChallengeAttempt.objects.filter(enrollment=enrollment, passed=True, duration_sec__gt=0)
              .select_related('challenge').order_by('created_at', 'id')):
        if ('c', a.challenge_id) in seen:
            continue
        seen.add(('c', a.challenge_id))
        samples.append((a.created_at, speed_score(a.duration_sec, a.challenge.difficulty,
                                                 SPEED_EXPECTED_CHALLENGE)))
    samples.sort(key=lambda x: x[0])
    recent = [sc for _, sc in samples[-SPEED_WINDOW:] if sc is not None]
    if len(recent) < SPEED_MIN_SAMPLES:
        return {'ready': False, 'samples': len(recent), 'score': None, 'percent': None,
                'key': 'unknown', 'label': 'هنوز مشخص نیست'}
    avg = sum(recent) / len(recent)
    key, text = speed_label(avg)
    return {'ready': True, 'samples': len(recent), 'score': round(avg, 3),
            'percent': int(round(avg * 100)), 'key': key, 'label': text}


def level_info(xp):
    xp = max(0, int(xp))
    level = 1
    for i, threshold in enumerate(LEVEL_THRESHOLDS, start=1):
        if xp >= threshold:
            level = i
    is_max = level >= len(LEVEL_THRESHOLDS)
    start = LEVEL_THRESHOLDS[level - 1]
    if is_max:
        next_xp, percent, to_next = None, 100, 0
    else:
        next_xp = LEVEL_THRESHOLDS[level]
        percent = int((xp - start) * 100 / (next_xp - start))
        to_next = next_xp - xp
    stage = min(level, MAX_STAGE)
    return {
        'level': level,
        'stage': stage,
        'title': LEVEL_TITLES[stage],
        'xp': xp,
        'level_start_xp': start,
        'next_level_xp': next_xp,
        'xp_to_next': to_next,
        'percent': percent,
        'is_max': is_max,
    }


def touch_streak(profile, today=None):
    """ثبت فعالیت امروز. (ذخیره‌ی پروفایل با خود فراخواننده است.)"""
    today = today or timezone.localdate()
    last = profile.last_active_date
    if last == today:
        return
    if last == today - timedelta(days=1):
        profile.streak_days += 1
    else:
        profile.streak_days = 1
    profile.best_streak = max(profile.best_streak, profile.streak_days)
    profile.last_active_date = today


def current_streak(profile, today=None):
    """streak برای نمایش: اگه دیروز و امروز فعالیت نبوده، صفر."""
    today = today or timezone.localdate()
    last = profile.last_active_date
    if last is None or last < today - timedelta(days=1):
        return 0
    return profile.streak_days


def _locked_profile(enrollment):
    GameProfile.objects.get_or_create(enrollment=enrollment)
    return GameProfile.objects.select_for_update().get(enrollment=enrollment)


def _locked_skill(enrollment, concept):
    TwinSkill.objects.get_or_create(enrollment=enrollment, concept=concept)
    return TwinSkill.objects.select_for_update().get(enrollment=enrollment, concept=concept)


def award_xp(enrollment, amount, reason, *, challenge=None, question=None, profile=None):
    """
    XP می‌ده (یا کم می‌کنه). مجموع XP هیچ‌وقت منفی نمی‌شه و مقدار ثبت‌شده در
    XPEvent همون مقدار واقعاً اعمال‌شده‌ست؛ پس جمع رویدادها همیشه با xp_total برابره.
    باید داخل transaction.atomic صدا زده بشه. مقدار اعمال‌شده برمی‌گرده.
    """
    profile = profile or _locked_profile(enrollment)
    applied = max(int(amount), -profile.xp_total)
    if applied == 0:
        return 0
    XPEvent.objects.create(
        enrollment=enrollment, amount=applied, reason=reason,
        challenge=challenge, question=question,
    )
    profile.xp_total += applied
    profile.save(update_fields=['xp_total'])
    return applied


@transaction.atomic
def buy_hint(enrollment, challenge):
    """
    هزینه‌ی راهنما را از XP کم می‌کند. XP کافی نباشد → NotEnoughXP و هیچ اتفاقی نمی‌افتد.
    رایگان است (charged=0) اگر مأموریت قبلاً حل شده یا این راهنما را قبلاً خریده باشد.
    هزینه از XP همین دوره کم می‌شود و اگر کم بود، از دوره‌های دیگر دانشجو (XP کل سراسری است).
    """
    _locked_profile(enrollment)          # مطمئن شو پروفایل این دوره هست
    solved = ChallengeAttempt.objects.filter(
        enrollment=enrollment, challenge=challenge, passed=True).exists()
    bought = XPEvent.objects.filter(
        enrollment__student_id=enrollment.student_id, challenge=challenge, reason='hint').exists()
    charged = 0
    if not (solved or bought):
        profiles = list(GameProfile.objects.select_for_update()
                        .filter(enrollment__student_id=enrollment.student_id)
                        .select_related('enrollment'))
        have = sum(p.xp_total for p in profiles)
        if have < HINT_XP_COST:
            raise NotEnoughXP(have, HINT_XP_COST)
        profiles.sort(key=lambda p: (p.enrollment_id != enrollment.id, -p.xp_total))
        remaining = HINT_XP_COST
        for p in profiles:
            take = min(p.xp_total, remaining)
            if take:
                award_xp(p.enrollment, -take, 'hint', challenge=challenge, profile=p)
                remaining -= take
            if not remaining:
                break
        charged = HINT_XP_COST
    return {'charged': charged, 'profile': profile_summary(enrollment)}


def student_total_xp(student_id):
    """XP کل دانشجو در همه‌ی دوره‌های گیمیفای‌شده (سطح یک‌بار برای کل حساب است)."""
    return (GameProfile.objects.filter(enrollment__student_id=student_id)
            .aggregate(total=Sum('xp_total'))['total'] or 0)


def student_level(student_id):
    """سطح سراسری دانشجو (مستقل از دوره)."""
    return level_info(student_total_xp(student_id))


def profile_summary(enrollment, today=None):
    """
    خلاصه‌ی وضعیت بازیکن برای نوار بالای صفحه.
    سطح، مرحله و xp سراسری‌اند (جمع همه‌ی دوره‌ها)؛ course_xp سهم همین دوره است.
    streak هنوز مخصوص هر دوره است.
    """
    profile, _ = GameProfile.objects.get_or_create(enrollment=enrollment)
    info = level_info(student_total_xp(enrollment.student_id))
    info.update({
        'course_xp': profile.xp_total,
        'streak_days': current_streak(profile, today),
        'best_streak': profile.best_streak,
        'solved_challenges': (ChallengeAttempt.objects
                              .filter(enrollment=enrollment, passed=True)
                              .values('challenge').distinct().count()),
        'quiz_correct': (QuizAttempt.objects
                         .filter(enrollment=enrollment, correct=True)
                         .values('question').distinct().count()),
    })
    return info


# ─────────────────────────────────────────────────────────────
#  ۳) ثبت تلاش مأموریت
# ─────────────────────────────────────────────────────────────

def _clamp(value, low, high):
    return max(low, min(high, int(value)))


def _attempt_number(prev_qs, success_field):
    """شماره‌ی تلاش در «دور فعلی»: تلاش‌های بعد از آخرین موفقیت + ۱."""
    last_ok = prev_qs.filter(**{success_field: True}).order_by('-id').first()
    since = prev_qs.filter(id__gt=last_ok.id) if last_ok else prev_qs
    return since.count() + 1


@transaction.atomic
def record_challenge_attempt(enrollment, challenge, *, passed, tests_passed=0,
                             tests_total=0, hints_used=0, duration_sec=0,
                             code='', now=None):
    """
    ثبت نتیجه‌ی یک تلاش روی مأموریت: Attempt + تسلط همزاد + XP + streak + نشان.
    XP فقط بار اول حل می‌شه (حل مجدد فقط تمرینه: تسلط با نصف وزن، بدون XP).
    """
    now = now or timezone.now()
    today = timezone.localdate(now)

    if not challenge.is_active or challenge.session.bootcamp_id != enrollment.bootcamp_id:
        raise GamifyError('این مأموریت برای این دوره در دسترس نیست.')
    tests_passed = _clamp(tests_passed, 0, 1000)
    tests_total = _clamp(tests_total, 0, 1000)
    if passed and tests_total and tests_passed != tests_total:
        raise GamifyError('نتیجه‌ی تست‌ها با وضعیت «موفق» نمی‌خونه.')
    hints_used = _clamp(hints_used, 0, 10)
    duration_sec = _clamp(duration_sec, 0, 86400)

    prev = ChallengeAttempt.objects.filter(enrollment=enrollment, challenge=challenge)
    solved_before = prev.filter(passed=True).exists()
    attempt_no = _attempt_number(prev, 'passed')

    attempt = ChallengeAttempt.objects.create(
        enrollment=enrollment, challenge=challenge, code=code or '',
        passed=bool(passed), tests_passed=tests_passed, tests_total=tests_total,
        hints_used=hints_used, attempt_no=attempt_no, duration_sec=duration_sec,
    )

    # تسلط همزاد
    skill = _locked_skill(enrollment, challenge.concept)
    before = effective_mastery(skill.mastery, skill.last_practiced, now)
    score = attempt_score(passed, hints_used, attempt_no)
    speed = None
    if passed and not solved_before:
        speed = speed_score(duration_sec, challenge.difficulty, SPEED_EXPECTED_CHALLENGE)
        score = _apply_speed(score, speed)
    skill.mastery = next_mastery(
        before, score, challenge.difficulty,
        REPEAT_FACTOR if solved_before else 1.0)
    skill.attempts_count += 1
    skill.last_practiced = now
    skill.save(update_fields=['mastery', 'attempts_count', 'last_practiced', 'updated_at'])

    # XP و streak
    profile = _locked_profile(enrollment)
    touch_streak(profile, today)
    xp_gained = 0
    if passed and not solved_before:
        xp_gained = award_xp(enrollment, challenge.xp, 'challenge',
                             challenge=challenge, profile=profile)
    profile.save(update_fields=['streak_days', 'best_streak', 'last_active_date'])

    new_badges = check_badges(enrollment, profile)

    return {
        'attempt_id': attempt.id,
        'passed': bool(passed),
        'attempt_no': attempt_no,
        'first_solve': bool(passed and not solved_before),
        'speed': _speed_dict(speed),
        'xp_gained': xp_gained,
        'concept': {'id': challenge.concept_id, 'name': challenge.concept.name},
        'mastery_before': round(before, 4),
        'mastery_after': round(skill.mastery, 4),
        'profile': profile_summary(enrollment, today),
        'new_badges': new_badges,
        'next': next_to_dict(recommend_next(enrollment, now)),
    }


# ─────────────────────────────────────────────────────────────
#  ۴) کوییز
# ─────────────────────────────────────────────────────────────

def _quiz_rng(enrollment, session, today, salt=''):
    return random.Random(f'{enrollment.id}-{session.id}-{today.isoformat()}-{salt}')


def select_quiz_questions(enrollment, session, today=None):
    """
    سوال‌های کوییز امروز این دانشجو در این جلسه.
    - تعداد = session.quiz_count (یا کمتر، اگه بانک سوال کوچیکه)
    - اولویت با سوال‌هایی که تا قبل از امروز درست جواب نداده، و مفهوم‌های ضعیف‌تر
    - در طول یک روز ثابته (بعد از جواب دادن هم عوض نمی‌شه)
    """
    n = session.quiz_count
    if n <= 0:
        return []
    today = today or timezone.localdate()
    pool = list(session.quiz_questions.filter(is_active=True).select_related('concept'))
    if not pool:
        return []

    solved_before_today = set(
        QuizAttempt.objects
        .filter(enrollment=enrollment, question__session=session,
                correct=True, created_at__date__lt=today)
        .values_list('question_id', flat=True))
    now = timezone.now()
    mastery = {
        s.concept_id: effective_mastery(s.mastery, s.last_practiced, now)
        for s in TwinSkill.objects.filter(enrollment=enrollment)
    }

    rng = _quiz_rng(enrollment, session, today)
    fresh = [q for q in pool if q.id not in solved_before_today]
    done = [q for q in pool if q.id in solved_before_today]
    rng.shuffle(fresh)
    fresh.sort(key=lambda q: mastery.get(q.concept_id, 0.0))   # ضعیف‌ترین اول (پایدار)
    rng.shuffle(done)
    return (fresh + done)[:n]


def public_question(question, enrollment=None, today=None):
    """
    سوال به شکلی که به مرورگر فرستاده می‌شه: بدون جواب درست.
    ترتیب گزینه‌ها بهم‌ریخته (ولی در طول روز برای هر دانشجو ثابت).
    """
    p = question.payload
    today = today or timezone.localdate()
    rng = random.Random(f'{enrollment.id if enrollment else 0}-{question.id}-{today.isoformat()}')
    data = {
        'id': question.id,
        'qtype': question.qtype,
        'prompt': question.prompt,
        'xp': question.xp,
        'difficulty': question.difficulty,
        'concept': question.concept.name,
    }
    t = question.qtype
    if t == qs.FILL_BLANK:
        options = list(p['options'])
        rng.shuffle(options)
        data.update(template=p['template'], blanks=len(p['answers']), options=options)
    elif t == qs.ORDER_LINES:
        lines = list(p['lines']) + list(p.get('distractors') or [])
        rng.shuffle(lines)
        data.update(lines=lines, slots=len(p['lines']))
    elif t == qs.MATCH_PAIRS:
        lefts = [pair[0] for pair in p['pairs']]
        rights = [pair[1] for pair in p['pairs']]
        rng.shuffle(rights)
        data.update(lefts=lefts, rights=rights)
    elif t == qs.FIND_BUG:
        data.update(code_lines=list(p['code_lines']))
    elif t == qs.PREDICT_OUTPUT:
        data.update(code=p['code'], options=list(p['options']))
    elif t == qs.TRUE_FALSE:
        data.update(statement=p['statement'], code=p.get('code') or '')
    return data


def grade_answer(question, answer):
    """
    پاسخ رو تصحیح می‌کنه. خروجی: (درست؟, جواب درست برای نمایش).
    اگه قالب پاسخ غلط باشه InvalidAnswer می‌ده.

    قالب پاسخ هر نوع:
      fill_blank     {"blanks": ["function", "return"]}
      order_lines    {"order": ["خط۱", "خط۲", ...]}
      match_pairs    {"pairs": [["چپ", "راست"], ...]}
      find_bug       {"line": 2}              (از ۱)
      predict_output {"choice": "متن گزینه"}
      true_false     {"value": true}
    """
    if not isinstance(answer, dict):
        raise InvalidAnswer('قالب پاسخ نامعتبر است.')
    p = question.payload
    t = question.qtype

    def str_list(key):
        value = answer.get(key)
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
            raise InvalidAnswer(f'«{key}» باید لیستی از متن باشد.')
        return value

    if t == qs.FILL_BLANK:
        given = str_list('blanks')
        return given == p['answers'], {'blanks': p['answers']}

    if t == qs.ORDER_LINES:
        given = str_list('order')
        return given == p['lines'], {'order': p['lines']}

    if t == qs.MATCH_PAIRS:
        raw = answer.get('pairs')
        if (not isinstance(raw, list)
                or not all(isinstance(x, list) and len(x) == 2
                           and all(isinstance(y, str) for y in x) for x in raw)):
            raise InvalidAnswer('«pairs» باید لیستی از جفت‌های متنی باشد.')
        given = {tuple(x) for x in raw}
        expected = {tuple(x) for x in p['pairs']}
        return (given == expected and len(raw) == len(expected)), {'pairs': p['pairs']}

    if t == qs.FIND_BUG:
        line = answer.get('line')
        if not isinstance(line, int) or isinstance(line, bool):
            raise InvalidAnswer('«line» باید عدد باشد.')
        return line in p['bug_lines'], {'lines': p['bug_lines']}

    if t == qs.PREDICT_OUTPUT:
        choice = answer.get('choice')
        if not isinstance(choice, str):
            raise InvalidAnswer('«choice» باید متن گزینه باشد.')
        correct_text = p['options'][p['answer']]
        return choice == correct_text, {'choice': correct_text}

    if t == qs.TRUE_FALSE:
        value = answer.get('value')
        if not isinstance(value, bool):
            raise InvalidAnswer('«value» باید true یا false باشد.')
        return value == p['answer'], {'value': p['answer']}

    raise InvalidAnswer('نوع سوال ناشناخته است.')


def session_stages_completed(enrollment, session):
    """Return whether the required mission and quick-quiz stages are complete.

    Video and the learning twin are intentionally not part of the gate. A stage
    with no active items is treated as having nothing to complete.
    """
    active_challenge_ids = set(
        Challenge.objects.filter(session=session, is_active=True)
        .values_list('id', flat=True)
    )
    if active_challenge_ids:
        solved_challenge_ids = set(
            ChallengeAttempt.objects.filter(
                enrollment=enrollment, challenge_id__in=active_challenge_ids,
                passed=True,
            ).values_list('challenge_id', flat=True).distinct()
        )
        if not active_challenge_ids.issubset(solved_challenge_ids):
            return False

    active_question_ids = list(
        QuizQuestion.objects.filter(session=session, is_active=True)
        .values_list('id', flat=True)
    )
    required_quiz_count = min(session.quiz_count, len(active_question_ids))
    if required_quiz_count:
        correct_question_count = (
            QuizAttempt.objects.filter(
                enrollment=enrollment, question_id__in=active_question_ids,
                correct=True,
            ).values('question_id').distinct().count()
        )
        if correct_question_count < required_quiz_count:
            return False

    return True


def first_incomplete_prerequisite_session(enrollment, session):
    """Earliest earlier session whose required stages are not yet complete."""
    for previous in Session.objects.filter(
        bootcamp_id=session.bootcamp_id, number__lt=session.number
    ).order_by('number'):
        if not session_stages_completed(enrollment, previous):
            return previous
    return None


def quiz_state(enrollment, session, today=None):
    """وضعیت کوییز امروز: هر سوال انجام شده یا نه + جایزه."""
    questions = select_quiz_questions(enrollment, session, today)
    correct_ids = set(
        QuizAttempt.objects.filter(enrollment=enrollment, question__in=questions, correct=True)
        .values_list('question_id', flat=True))
    return {
        'total': len(questions),
        'done': len(correct_ids),
        'completed': bool(questions) and len(correct_ids) == len(questions),
        'bonus_awarded': XPEvent.objects.filter(
            enrollment=enrollment, reason='quiz_bonus', question__session=session).exists(),
        'bonus_xp': QUIZ_BONUS_XP,
        'questions': [
            {'id': q.id, 'qtype': q.qtype, 'prompt': q.prompt, 'xp': q.xp,
             'done': q.id in correct_ids}
            for q in questions
        ],
    }


@transaction.atomic
def submit_quiz_answer(enrollment, question, answer, *, duration_sec=0, now=None):
    """
    تصحیح و ثبت پاسخ کوییز.
    - XP: بار اول درست = کامل، تلاش‌های بعدی = نصف، تکرار سوال حل‌شده = صفر
    - جواب درست فقط وقتی لو می‌ره که دانشجو درست جواب داده باشه
    - تسلط همزاد با وزن کمتر از مأموریت کدنویسی به‌روز می‌شه
    """
    now = now or timezone.now()
    today = timezone.localdate(now)

    session = question.session
    if not question.is_active or session.bootcamp_id != enrollment.bootcamp_id:
        raise GamifyError('این سوال برای این دوره در دسترس نیست.')
    if question not in select_quiz_questions(enrollment, session, today):
        raise GamifyError('این سوال در کوییز امروز شما نیست.')

    correct, solution = grade_answer(question, answer)   # ممکنه InvalidAnswer بده
    duration_sec = _clamp(duration_sec, 0, 86400)

    prev = QuizAttempt.objects.filter(enrollment=enrollment, question=question)
    solved_before = prev.filter(correct=True).exists()
    attempt_no = _attempt_number(prev, 'correct')

    QuizAttempt.objects.create(
        enrollment=enrollment, question=question, answer=answer, correct=correct,
        attempt_no=attempt_no, duration_sec=duration_sec,
    )

    skill = _locked_skill(enrollment, question.concept)
    before = effective_mastery(skill.mastery, skill.last_practiced, now)
    speed = None
    if correct:
        score = max(MIN_PASS_SCORE, 1.0 - QUIZ_RETRY_PENALTY * (attempt_no - 1))
        if not solved_before:
            speed = speed_score(duration_sec, question.difficulty, SPEED_EXPECTED_QUIZ)
            score = _apply_speed(score, speed)
    else:
        score = 0.0
    factor = QUIZ_FACTOR * (REPEAT_FACTOR if solved_before else 1.0)
    skill.mastery = next_mastery(before, score, question.difficulty, factor)
    skill.attempts_count += 1
    skill.last_practiced = now
    skill.save(update_fields=['mastery', 'attempts_count', 'last_practiced', 'updated_at'])

    profile = _locked_profile(enrollment)
    touch_streak(profile, today)
    xp_gained = bonus_xp = 0
    if correct and not solved_before:
        xp = question.xp if attempt_no == 1 else max(1, question.xp // 2)
        xp_gained = award_xp(enrollment, xp, 'quiz', question=question, profile=profile)
    profile.save(update_fields=['streak_days', 'best_streak', 'last_active_date'])

    state = quiz_state(enrollment, session, today)
    if correct and state['completed'] and not state['bonus_awarded']:
        bonus_xp = award_xp(enrollment, QUIZ_BONUS_XP, 'quiz_bonus',
                            question=question, profile=profile)
        state = quiz_state(enrollment, session, today)

    new_badges = check_badges(enrollment, profile)

    return {
        'correct': correct,
        'attempt_no': attempt_no,
        'xp_gained': xp_gained,
        'speed': _speed_dict(speed),
        'bonus_xp': bonus_xp,
        'explanation': question.explanation,
        'solution': solution if correct else None,
        'concept': {'id': question.concept_id, 'name': question.concept.name},
        'mastery_before': round(before, 4),
        'mastery_after': round(skill.mastery, 4),
        'quiz': state,
        'profile': profile_summary(enrollment, today),
        'new_badges': new_badges,
    }


# ─────────────────────────────────────────────────────────────
#  ۵) نشان‌ها
# ─────────────────────────────────────────────────────────────

DEFAULT_BADGES = [
    {'code': 'first-quest', 'title': 'اولین مأموریت', 'icon': '🚀', 'order': 1,
     'description': 'اولین مأموریت کدنویسی رو حل کردی',
     'rule': Badge.RULE_CHALLENGES, 'threshold': 1},
    {'code': 'streak-5', 'title': '۵ روز پیاپی', 'icon': '🔥', 'order': 2,
     'description': '۵ روز پشت‌سر‌هم تمرین کردی',
     'rule': Badge.RULE_STREAK, 'threshold': 5},
    {'code': 'no-hint-5', 'title': 'بدون راهنما × ۵', 'icon': '🧠', 'order': 3,
     'description': '۵ مأموریت مختلف رو بدون راهنما حل کردی',
     'rule': Badge.RULE_NO_HINT, 'threshold': 5},
    {'code': 'bug-hunter', 'title': 'شکارچی باگ', 'icon': '🐞', 'order': 4,
     'description': '۵ سوال باگ‌یاب رو درست جواب دادی',
     'rule': Badge.RULE_QUIZ_CORRECT, 'threshold': 5, 'qtype': qs.FIND_BUG},
    {'code': 'quiz-master', 'title': 'کوییزباز', 'icon': '🏅', 'order': 5,
     'description': 'همه‌ی سوال‌های یک کوییز رو درست زدی',
     'rule': Badge.RULE_QUIZ_COMPLETED, 'threshold': 1},
]


# فهرست کامل نشان‌ها (سراسری): برای هر قابلیتِ سایت حداقل یک نشان.
# عددها عمداً سخت‌گیرانه‌اند؛ ادمین می‌تواند از پنل تغییرشان بدهد.
BADGE_CATALOG = [
    # مأموریت
    ('solver-5', 'برنامه‌نویس نوپا', '💻', 'حل ۵ مأموریت', Badge.RULE_CHALLENGES, 5, {}),
    ('solver-15', 'کدنویس جدی', '⌨️', 'حل ۱۵ مأموریت', Badge.RULE_CHALLENGES, 15, {}),
    ('solver-30', 'ماشین حل مسئله', '🤖', 'حل ۳۰ مأموریت', Badge.RULE_CHALLENGES, 30, {}),
    ('no-hint-15', 'ذهن مستقل', '🦉', 'حل ۱۵ مأموریت بدون هیچ راهنمایی', Badge.RULE_NO_HINT, 15, {}),
    ('first-try-5', 'یک‌ضرب', '🎯', '۵ مأموریت را در اولین تلاش حل کردی', Badge.RULE_FIRST_TRY, 5, {}),
    ('first-try-15', 'تک‌تیرانداز', '🏹', '۱۵ مأموریت را در اولین تلاش حل کردی', Badge.RULE_FIRST_TRY, 15, {}),
    ('hard-1', 'چالش‌پذیر', '🧗', 'اولین مأموریت سخت را حل کردی', Badge.RULE_HARD, 1, {}),
    ('hard-6', 'شکارچی غول‌ها', '🐉', '۶ مأموریت سخت را حل کردی', Badge.RULE_HARD, 6, {}),
    ('persist-1', 'سمج', '🪨', 'مأموریتی را بعد از ۳ تلاش یا بیشتر حل کردی', Badge.RULE_PERSIST, 1, {}),
    ('persist-5', 'نمی‌میرم تا بفهمم', '🔥', '۵ مأموریت را بعد از چند تلاش حل کردی', Badge.RULE_PERSIST, 5, {}),
    # سرعت
    ('fast-5', 'برق‌آسا', '⚡', '۵ پاسخ درست با سرعت «عالی»', Badge.RULE_FAST, 5, {}),
    ('fast-25', 'سریع‌تر از صدا', '🚀', '۲۵ پاسخ درست با سرعت «عالی»', Badge.RULE_FAST, 25, {}),
    # کوییز
    ('quiz-25', 'کوییزباز', '❓', '۲۵ سوال کوییز را درست جواب دادی', Badge.RULE_QUIZ_CORRECT, 25, {}),
    ('quiz-60', 'دانشنامه', '📚', '۶۰ سوال کوییز را درست جواب دادی', Badge.RULE_QUIZ_CORRECT, 60, {}),
    ('quiz-perfect-5', 'بی‌نقص', '💎', '۵ بار یک کوییز را کامل درست زدی', Badge.RULE_QUIZ_COMPLETED, 5, {}),
    ('order-master', 'نظم‌دهنده', '🧩', '۶ سوال مرتب‌سازی خطوط را درست زدی', Badge.RULE_QUIZ_CORRECT, 6, {'qtype': qs.ORDER_LINES}),
    ('pair-matcher', 'جفت‌یاب', '🔗', '۶ سوال جفت‌کردن را درست زدی', Badge.RULE_QUIZ_CORRECT, 6, {'qtype': qs.MATCH_PAIRS}),
    ('blank-filler', 'تکمیل‌کننده', '✍️', '۶ سوال تکمیل کد را درست زدی', Badge.RULE_QUIZ_CORRECT, 6, {'qtype': qs.FILL_BLANK}),
    ('fortune-teller', 'پیشگو', '🔮', '۱۵ سوال «خروجی چیه؟» را درست زدی', Badge.RULE_QUIZ_CORRECT, 15, {'qtype': qs.PREDICT_OUTPUT}),
    ('judge', 'قاضی', '⚖️', '۶ سوال درست/غلط را درست زدی', Badge.RULE_QUIZ_CORRECT, 6, {'qtype': qs.TRUE_FALSE}),
    ('bug-hunter-12', 'گروهبان باگ', '🕷️', '۱۲ سوال باگ‌یاب را درست زدی', Badge.RULE_QUIZ_CORRECT, 12, {'qtype': qs.FIND_BUG}),
    # استمرار
    ('streak-3', 'گرم‌شدن', '🌡️', '۳ روز پیاپی تمرین', Badge.RULE_STREAK, 3, {}),
    ('streak-10', 'ده‌روزه', '📅', '۱۰ روز پیاپی تمرین', Badge.RULE_STREAK, 10, {}),
    ('streak-21', 'عادت ساز', '🏔️', '۲۱ روز پیاپی تمرین', Badge.RULE_STREAK, 21, {}),
    # XP و سطح
    ('xp-500', 'پانصدتایی', '⭐', 'رسیدن به ۵۰۰ XP', Badge.RULE_TOTAL_XP, 500, {}),
    ('xp-2000', 'دوهزارتایی', '🌟', 'رسیدن به ۲۰۰۰ XP', Badge.RULE_TOTAL_XP, 2000, {}),
    ('level-3', 'مار جوان', '🐍', 'رسیدن به سطح ۳', Badge.RULE_LEVEL, 3, {}),
    ('level-5', 'اژدها', '🐲', 'رسیدن به سطح ۵', Badge.RULE_LEVEL, 5, {}),
    ('level-8', 'پادشاه', '👑', 'رسیدن به سطح ۸', Badge.RULE_LEVEL, 8, {}),
    # تسلط
    ('concepts-1', 'اولین تسلط', '🎓', 'تسلط ۷۰٪ روی یک مفهوم', Badge.RULE_CONCEPTS, 1, {}),
    ('concepts-5', 'نیمه‌ی راه', '🧠', 'تسلط ۷۰٪ روی ۵ مفهوم', Badge.RULE_CONCEPTS, 5, {}),
    ('concepts-10', 'استاد کامل', '🏆', 'تسلط ۷۰٪ روی ۱۰ مفهوم', Badge.RULE_CONCEPTS, 10, {}),
]


def ensure_badge_catalog(start_order=100):
    """فهرست کامل نشان‌ها را (به‌علاوه‌ی پیش‌فرض‌ها) می‌سازد؛ نشان‌های موجود را دست نمی‌زند."""
    ensure_default_badges()
    created = 0
    for i, (code, title, icon, desc, rule, threshold, extra) in enumerate(BADGE_CATALOG):
        _, made = Badge.objects.get_or_create(code=code, defaults=dict(
            title=title, icon=icon, description=desc, rule=rule, threshold=threshold,
            order=start_order + i, **extra))
        created += int(made)
    return created


def ensure_default_badges():
    """نشان‌های پیش‌فرض رو می‌سازه (اگه ادمین ویرایششون کرده، دست نمی‌زنه)."""
    for data in DEFAULT_BADGES:
        defaults = {k: v for k, v in data.items() if k != 'code'}
        Badge.objects.get_or_create(code=data['code'], defaults=defaults)


FAST_BADGE_SCORE = 0.8      # همان آستانه‌ی برچسب «عالی»


def _fast_solves(enrollment):
    """تعداد سوال/مأموریتی که اولین حل درستش سریع بوده (هر کدام یک بار)."""
    count, seen = 0, set()
    for a in (QuizAttempt.objects.filter(enrollment=enrollment, correct=True, duration_sec__gt=0)
              .select_related('question').order_by('created_at', 'id')):
        if ('q', a.question_id) in seen:
            continue
        seen.add(('q', a.question_id))
        s = speed_score(a.duration_sec, a.question.difficulty, SPEED_EXPECTED_QUIZ)
        count += 1 if s is not None and s >= FAST_BADGE_SCORE else 0
    for a in (ChallengeAttempt.objects.filter(enrollment=enrollment, passed=True, duration_sec__gt=0)
              .select_related('challenge').order_by('created_at', 'id')):
        if ('c', a.challenge_id) in seen:
            continue
        seen.add(('c', a.challenge_id))
        s = speed_score(a.duration_sec, a.challenge.difficulty, SPEED_EXPECTED_CHALLENGE)
        count += 1 if s is not None and s >= FAST_BADGE_SCORE else 0
    return count


def badge_value(enrollment, profile, badge):
    """مقدار فعلی این دانشجو برای شرطِ نشان (با badge.threshold مقایسه می‌شود)."""
    rule = badge.rule
    if rule == Badge.RULE_CHALLENGES:
        return (ChallengeAttempt.objects.filter(enrollment=enrollment, passed=True)
                .values('challenge').distinct().count())
    if rule == Badge.RULE_NO_HINT:
        return (ChallengeAttempt.objects
                .filter(enrollment=enrollment, passed=True, hints_used=0)
                .values('challenge').distinct().count())
    if rule == Badge.RULE_QUIZ_CORRECT:
        attempts = QuizAttempt.objects.filter(enrollment=enrollment, correct=True)
        if badge.qtype:
            attempts = attempts.filter(question__qtype=badge.qtype)
        return attempts.values('question').distinct().count()
    if rule == Badge.RULE_QUIZ_COMPLETED:
        return XPEvent.objects.filter(enrollment=enrollment, reason='quiz_bonus').count()
    if rule == Badge.RULE_STREAK:
        return profile.best_streak
    if rule == Badge.RULE_TOTAL_XP:
        return student_total_xp(enrollment.student_id)
    if rule == Badge.RULE_LEVEL:
        return student_level(enrollment.student_id)['level']
    if rule == Badge.RULE_FIRST_TRY:
        return (ChallengeAttempt.objects.filter(enrollment=enrollment, passed=True, attempt_no=1)
                .values('challenge').distinct().count())
    if rule == Badge.RULE_HARD:
        return (ChallengeAttempt.objects
                .filter(enrollment=enrollment, passed=True, challenge__difficulty=3)
                .values('challenge').distinct().count())
    if rule == Badge.RULE_PERSIST:
        return (ChallengeAttempt.objects
                .filter(enrollment=enrollment, passed=True, attempt_no__gte=3)
                .values('challenge').distinct().count())
    if rule == Badge.RULE_CONCEPTS:
        return TwinSkill.objects.filter(enrollment=enrollment,
                                        mastery__gte=STRONG_THRESHOLD).count()
    if rule == Badge.RULE_FAST:
        return _fast_solves(enrollment)
    if rule == Badge.RULE_MASTERY:
        concept = badge.concept
        if concept is None or concept.bootcamp_id != enrollment.bootcamp_id:
            return 0
        skill = TwinSkill.objects.filter(enrollment=enrollment, concept=concept).first()
        return int(round(skill.mastery * 100)) if skill else 0
    return 0


def _badges_for(enrollment):
    """نشان‌های فعالِ قابل‌اعمال روی این ثبت‌نام (سراسری یا مخصوص همین دوره)."""
    return (Badge.objects.filter(is_active=True)
            .filter(Q(bootcamp__isnull=True) | Q(bootcamp_id=enrollment.bootcamp_id))
            .select_related('concept').order_by('order', 'id'))


def check_badges(enrollment, profile=None):
    """نشان‌های تازه‌کسب‌شده رو ثبت می‌کنه و فهرستشون رو برمی‌گردونه."""
    profile = profile or GameProfile.objects.get_or_create(enrollment=enrollment)[0]
    earned = set(EnrollmentBadge.objects.filter(enrollment=enrollment)
                 .values_list('badge_id', flat=True))
    new = []
    for badge in _badges_for(enrollment):
        if badge.id in earned:
            continue
        if badge_value(enrollment, profile, badge) >= badge.threshold:
            EnrollmentBadge.objects.get_or_create(enrollment=enrollment, badge=badge)
            new.append({'code': badge.code, 'title': badge.title, 'icon': badge.icon,
                        'description': badge.description})
    return new


def badges_state(enrollment):
    """همه‌ی نشان‌های فعال + کدوم‌ها کسب شده (برای تب همزاد)."""
    earned = {eb.badge_id: eb.earned_at for eb in
              EnrollmentBadge.objects.filter(enrollment=enrollment)}
    return [
        {'code': b.code, 'title': b.title, 'icon': b.icon, 'description': b.description,
         'earned': b.id in earned,
         'earned_at': earned[b.id].isoformat() if b.id in earned else None}
        for b in _badges_for(enrollment)
    ]


# ─────────────────────────────────────────────────────────────
#  ۶) همزاد: تصویر، تحلیل، پیشنهاد
# ─────────────────────────────────────────────────────────────

def ensure_skills(enrollment):
    """برای هر مفهوم دوره یه ردیف تسلط (با صفر) می‌سازه. چندبار صدا زدنش بی‌ضرره."""
    existing = set(TwinSkill.objects.filter(enrollment=enrollment)
                   .values_list('concept_id', flat=True))
    missing = Concept.objects.filter(bootcamp_id=enrollment.bootcamp_id).exclude(id__in=existing)
    TwinSkill.objects.bulk_create(
        [TwinSkill(enrollment=enrollment, concept=c) for c in missing],
        ignore_conflicts=True)


def _status(mastery, attempts):
    if attempts == 0:
        return 'new'
    if mastery >= STRONG_THRESHOLD:
        return 'strong'
    if mastery >= MID_THRESHOLD:
        return 'mid'
    return 'weak'


def twin_snapshot(enrollment, now=None):
    """وضعیت تسلط همه‌ی مفهوم‌های دوره (با فراموشی)."""
    now = now or timezone.now()
    ensure_skills(enrollment)
    skills = (TwinSkill.objects.filter(enrollment=enrollment)
              .select_related('concept').order_by('concept__order', 'concept_id'))
    items = []
    for s in skills:
        eff = effective_mastery(s.mastery, s.last_practiced, now)
        items.append({
            'concept_id': s.concept_id,
            'slug': s.concept.slug,
            'name': s.concept.name,
            'mastery': round(eff, 4),
            'stored_mastery': round(s.mastery, 4),
            'percent': int(round(eff * 100)),
            'status': _status(eff, s.attempts_count),
            'attempts': s.attempts_count,
            'last_practiced': s.last_practiced.isoformat() if s.last_practiced else None,
            'days_since': ((now - s.last_practiced).days if s.last_practiced else None),
        })
    return items


def twin_insight(snapshot, speed=None):
    """تحلیل متنی همزاد (مبتنی بر قالب؛ بدون هوش مصنوعی)."""
    started = [s for s in snapshot if s['attempts'] > 0]
    if not started:
        return {
            'headline': 'همزاد تو هنوز شکل نگرفته. با اولین مأموریت یا کوییز شروع کن.',
            'lines': [], 'strongest': None, 'weakest': None, 'review': [],
        }
    strong = sorted((s for s in started if s['status'] == 'strong'),
                    key=lambda s: -s['mastery'])
    weak = sorted((s for s in started if s['status'] in ('weak', 'mid')),
                  key=lambda s: s['mastery'])
    untouched = [s for s in snapshot if s['attempts'] == 0]
    review = [s for s in started
              if (s['days_since'] or 0) >= REVIEW_AFTER_DAYS
              and s['stored_mastery'] - s['mastery'] >= 0.05]

    lines = []
    if strong:
        lines.append('در ' + '، '.join(s['name'] for s in strong[:3]) + ' قوی هستی.')
    if weak:
        lines.append('در ' + '، '.join(s['name'] for s in weak[:3]) + ' هنوز جای پیشرفت داری.')
    if untouched:
        lines.append('هنوز سراغ ' + '، '.join(s['name'] for s in untouched[:3]) + ' نرفتی.')
    for s in review[:2]:
        lines.append(f'چند روزه «{s["name"]}» رو تمرین نکردی؛ یه مرور خوبه.')

    if speed and speed.get('ready'):
        if speed['key'] == 'excellent':
            lines.append('سرعتت عالیه؛ سوال‌ها رو سریع و درست حل می‌کنی.')
        elif speed['key'] == 'good':
            lines.append('سرعت خوبی داری؛ با کمی تمرین بیشتر می‌تونی عالی بشی.')
        elif speed['key'] == 'average':
            lines.append('سرعتت متوسطه (عالی نیست)؛ با تمرین بیشتر سریع‌تر می‌شی.')
        else:
            lines.append('حل سوال‌ها برات زمان‌بره؛ مرور مفهوم‌ها و تمرین بیشتر کمکت می‌کنه.')

    if weak:
        headline = f'مهم‌ترین نقطه‌ی رشدت الان «{weak[0]["name"]}» هست.'
    elif strong:
        headline = 'عالی پیش می‌ری! مفهوم‌های بعدی رو شروع کن.'
    else:
        headline = 'ادامه بده؛ همزادت داره شکل می‌گیره.'
    return {
        'headline': headline,
        'lines': lines,
        'strongest': strong[0] if strong else None,
        'weakest': weak[0] if weak else None,
        'review': review,
    }


def _desired_difficulty(mastery):
    return 1 if mastery < MID_THRESHOLD else 2 if mastery < STRONG_THRESHOLD else 3


def recommend_next(enrollment, now=None):
    """
    مأموریت پیشنهادی بعدی. خروجی None یا:
      {'challenge': Challenge, 'concept': Concept, 'reason': 'weakest'|'review', 'message': str}
    قانون‌ها: فقط جلسه‌های برگزارشده/امروز، پیش‌نیازها باید حداقل PREREQ_THRESHOLD باشن،
    ضعیف‌ترین مفهوم اول، سختی مناسب با تسلط؛ اگه چیزی حل‌نشده نمونده، مرور.
    """
    now = now or timezone.now()
    today = timezone.localdate(now)
    ensure_skills(enrollment)

    skills = {s.concept_id: s for s in TwinSkill.objects.filter(enrollment=enrollment)}
    eff = {cid: effective_mastery(s.mastery, s.last_practiced, now) for cid, s in skills.items()}

    challenges = list(
        Challenge.objects
        .filter(session__bootcamp_id=enrollment.bootcamp_id, is_active=True,
                session__date__lte=today)
        .select_related('concept', 'session')
        .order_by('session__number', 'order', 'id'))
    if not challenges:
        return None

    solved = set(ChallengeAttempt.objects.filter(enrollment=enrollment, passed=True)
                 .values_list('challenge_id', flat=True))
    prereqs = {c.id: [p.id for p in c.prerequisites.all()]       # یک کوئری برای همه‌ی پیش‌نیازها
               for c in Concept.objects.filter(bootcamp_id=enrollment.bootcamp_id).prefetch_related('prerequisites')}

    by_concept = {}
    for ch in challenges:
        by_concept.setdefault(ch.concept_id, []).append(ch)

    def unlocked(concept_id):
        return all(eff.get(pid, 0.0) >= PREREQ_THRESHOLD for pid in prereqs.get(concept_id, []))

    order = sorted(by_concept, key=lambda cid: (eff.get(cid, 0.0), cid))

    # ۱) ضعیف‌ترین مفهومِ باز، که مأموریت حل‌نشده داره
    for cid in order:
        if not unlocked(cid):
            continue
        pending = [c for c in by_concept[cid] if c.id not in solved]
        if not pending:
            continue
        want = _desired_difficulty(eff.get(cid, 0.0))
        pick = min(pending, key=lambda c: (abs(c.difficulty - want), c.difficulty))
        concept = pick.concept
        m = eff.get(cid, 0.0)
        skill = skills.get(cid)
        if skill is None or skill.attempts_count == 0:
            msg = f'بیا با «{concept.name}» شروع کنیم: مأموریت «{pick.title}».'
        elif m < MID_THRESHOLD:
            msg = f'در «{concept.name}» هنوز ضعیفی. مأموریت «{pick.title}» رو امتحان کن.'
        else:
            msg = f'برای تثبیت «{concept.name}» مأموریت «{pick.title}» خوبه.'
        return {'challenge': pick, 'concept': concept, 'reason': 'weakest', 'message': msg}

    # ۲) همه حل شده → مرور مفهومی که تسلطش از همه کمتره
    for cid in order:
        if not unlocked(cid):
            continue
        last_try = {}
        for a in (ChallengeAttempt.objects
                  .filter(enrollment=enrollment, challenge__in=by_concept[cid], passed=True)
                  .order_by('created_at')):
            last_try[a.challenge_id] = a.created_at
        pick = min(by_concept[cid], key=lambda c: last_try.get(c.id, now))
        return {
            'challenge': pick, 'concept': pick.concept, 'reason': 'review',
            'message': f'همه‌ی مأموریت‌ها حل شدن. برای مرور «{pick.concept.name}» دوباره «{pick.title}» رو بزن.',
        }
    return None


def next_to_dict(rec):
    """قابل‌ارسال به صورت JSON."""
    if not rec:
        return None
    ch = rec['challenge']
    return {
        'challenge_id': ch.id,
        'title': ch.title,
        'session_number': ch.session.number,
        'concept': rec['concept'].name,
        'difficulty': ch.difficulty,
        'reason': rec['reason'],
        'message': rec['message'],
    }
