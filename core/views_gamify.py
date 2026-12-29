"""
ویوهای گیمیفیکیشن و همزاد دیجیتال (مرحله ۳).

- GamifiedSessionDetailView: همان صفحه‌ی جلسه، با داده‌های اضافه برای تب‌های جدید
- API های JSON برای مأموریت‌ها، کوییز و همزاد (فقط برای دانشجوی لاگین‌کرده و ثبت‌نام‌شده)

منطق اصلی در core/gamify.py است؛ اینجا فقط احراز هویت، اعتبارسنجی ورودی و JSON.
"""
import json
import math
import time

from django.core.cache import cache
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.views.generic import View

from . import gamify as g
from . import sandbox
from .models import Bootcamp, Challenge, Enrollment, QuizQuestion, Session
from .models import challenge_public_text, challenge_solutions, uses_comparison
from .templatetags.persian import to_fa_digits
from .views import SessionDetailView, StudentSessionRequiredMixin

MAX_BODY_BYTES = 100_000
MAX_CODE_CHARS = 20_000
RUN_LIMIT_PER_MINUTE = 10   # ثبت نهایی کد (اجرا روی سرور) برای هر دانشجو
QUIZ_LIMIT_PER_MINUTE = 10  # پاسخ به سوال‌های کوییز؛ جلوی حدس‌زدن پشت‌سرهم را می‌گیرد
THROTTLE_WINDOW_SEC = 60
URL_PLACEHOLDER = 987654321


class ApiError(Exception):
    def __init__(self, code, message, status=400, extra=None):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status
        self.extra = extra or {}


def json_ok(data, status=200):
    response = JsonResponse(data, status=status, json_dumps_params={'ensure_ascii': False})
    response['Cache-Control'] = 'no-store'
    return response


def json_error(code, message, status=400, extra=None):
    payload = {'error': code, 'message': message}
    payload.update(extra or {})
    return json_ok(payload, status=status)


def parse_json_body(request):
    if len(request.body) > MAX_BODY_BYTES:
        raise ApiError('too_large', 'درخواست خیلی بزرگ است.', 413)
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        raise ApiError('invalid_json', 'قالب درخواست نامعتبر است.')
    if not isinstance(data, dict):
        raise ApiError('invalid_json', 'قالب درخواست نامعتبر است.')
    return data


def get_int(data, key, default=0, low=0, high=10 ** 9):
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ApiError('invalid_field', f'«{key}» باید عدد صحیح باشد.')
    if not (low <= value <= high):
        raise ApiError('invalid_field', f'«{key}» خارج از محدوده است.')
    return value


# ═══════════════════════════════════════════════════════
#  احراز هویت API (به‌جای ریدایرکت، JSON با کد خطا برمی‌گردونه)
# ═══════════════════════════════════════════════════════

class GameAPIMixin(StudentSessionRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        try:
            self.authorize(request, kwargs.get('slug'))
            # View.dispatch (متدهای غیرمجاز → ۴۰۵)
            return super(StudentSessionRequiredMixin, self).dispatch(request, *args, **kwargs)
        except ApiError as e:
            return json_error(e.code, e.message, e.status, e.extra)
        except g.GamifyError as e:
            return json_error('bad_request', str(e), 400)
        except Http404:
            return json_error('not_found', 'پیدا نشد.', 404)

    def authorize(self, request, slug):
        student = self.get_authenticated_student(request)
        if not student:
            raise ApiError('login_required', 'برای ادامه وارد شوید.', 401)
        bootcamp = Bootcamp.objects.filter(slug=slug, is_active=True).first()
        if not bootcamp or not bootcamp.is_gamified:
            raise ApiError('not_found', 'این بخش برای این دوره فعال نیست.', 404)
        enrollment = Enrollment.objects.filter(student=student, bootcamp=bootcamp).first()
        if not enrollment:
            raise ApiError('not_enrolled', 'ابتدا در این دوره ثبت‌نام کنید.', 403)
        if not enrollment.is_active:
            raise ApiError('payment_required', 'ثبت‌نام شما هنوز تأیید نشده است.', 403)
        request.student, request.bootcamp, request.enrollment = student, bootcamp, enrollment

    # ─── کمکی‌ها ───
    def open_session(self, number):
        """جلسه‌ی برگزارشده/امروز. جلسه‌های آینده قفل‌اند."""
        session = get_object_or_404(Session, bootcamp=self.request.bootcamp, number=number)
        if session.date > timezone.localdate():
            raise ApiError('session_locked', 'این جلسه هنوز باز نشده است.', 403)
        if self.request.bootcamp.is_gamified:
            blocked_by = g.first_incomplete_prerequisite_session(
                self.request.enrollment, session
            )
            if blocked_by:
                raise ApiError(
                    'session_prerequisite',
                    f'برای ورود به این جلسه، ابتدا مأموریت‌ها و کوییز سریع جلسه {blocked_by.number} را کامل کنید.',
                    403, {'required_session': blocked_by.number},
                )
        return session

    def open_challenge(self, challenge_id):
        challenge = get_object_or_404(
            Challenge.objects.select_related('session', 'concept'),
            pk=challenge_id, is_active=True,
            session__bootcamp=self.request.bootcamp)
        if challenge.session.date > timezone.localdate():
            raise ApiError('session_locked', 'این مأموریت هنوز باز نشده است.', 403)
        if self.request.bootcamp.is_gamified:
            blocked_by = g.first_incomplete_prerequisite_session(
                self.request.enrollment, challenge.session
            )
            if blocked_by:
                raise ApiError(
                    'session_prerequisite',
                    f'برای دسترسی به این مأموریت، ابتدا مأموریت‌ها و کوییز سریع جلسه {blocked_by.number} را کامل کنید.',
                    403, {'required_session': blocked_by.number},
                )
        return challenge

    # ─── محدودیت تعداد اجرا (اجرای کد روی سرور CPU مصرف می‌کنه) ───
    def throttle_runs(self, scope='run', limit=None):
        """
        سقف تعداد در پنجره‌ی ۶۰ ثانیه‌ای (هر ثبت‌نام، هر scope جدا).
        اگر رد شد، پیام و «retry_after» (ثانیه‌ی باقی‌مانده تا پایان پنجره) برمی‌گردد.
        """
        limit = RUN_LIMIT_PER_MINUTE if limit is None else limit
        key = f'game-{scope}:{self.request.enrollment.id}'
        started_key = key + ':t'
        now = time.time()
        cache.add(started_key, now, THROTTLE_WINDOW_SEC)
        cache.add(key, 0, THROTTLE_WINDOW_SEC)
        try:
            count = cache.incr(key)
        except ValueError:  # کلید بین add و incr منقضی شد
            cache.set(key, 1, THROTTLE_WINDOW_SEC)
            cache.set(started_key, now, THROTTLE_WINDOW_SEC)
            count = 1
        if count > limit:
            started = cache.get(started_key) or now
            wait = max(1, min(THROTTLE_WINDOW_SEC, math.ceil(started + THROTTLE_WINDOW_SEC - now)))
            raise ApiError(
                'rate_limited',
                to_fa_digits(f'از سقف مجاز {limit} بار در دقیقه عبور کردی؛ {wait} ثانیه صبر کن و دوباره تلاش کن.'),
                429, extra={'retry_after': wait, 'limit': limit})

    def run_challenge_code(self, challenge, code):
        """کد دانشجو را روی سرور با تست‌های ادمین اجرا می‌کند (تنها مرجع قبول/رد)."""
        if not isinstance(code, str) or len(code) > MAX_CODE_CHARS:
            raise ApiError('invalid_field', 'کد ارسالی نامعتبر یا خیلی بلند است.')
        compare = uses_comparison(challenge)
        solutions = challenge_solutions(challenge) if compare else []
        if compare and not solutions:
            raise ApiError('no_tests', 'برای این مأموریت هنوز راه‌حل مرجع ثبت نشده است.', 409)
        self.throttle_runs()
        try:
            if compare:
                results = sandbox.compare_with_solutions(
                    code, solutions, sandbox.parse_calls(challenge.sample_calls),
                    public=challenge_public_text(challenge))
            else:
                results = sandbox.run_tests(
                    code, sandbox.tests_from_models(challenge.tests.all()))
        except sandbox.NoReference:
            raise ApiError('no_tests', 'راه‌حل مرجع این مأموریت مشکل دارد؛ به مدرس خبر بده.', 409)
        except sandbox.SandboxUnavailable:
            raise ApiError('sandbox_unavailable', 'اجرای کد روی سرور فعلاً در دسترس نیست.', 503)
        return results, sandbox.summarize(results)

    # ─── شمارنده‌ی راهنما در سشن (تا سمت کلاینت قابل دستکاری نباشه) ───
    def _hint_key(self, challenge):
        return f'{self.request.enrollment.id}:{challenge.id}'

    def hints_used(self, challenge):
        return int(self.request.session.get('game_hints', {}).get(self._hint_key(challenge), 0))

    def mark_hint(self, challenge):
        hints = self.request.session.get('game_hints', {})
        hints[self._hint_key(challenge)] = 1
        self.request.session['game_hints'] = hints
        self.request.session.modified = True

    def clear_hint(self, challenge):
        hints = self.request.session.get('game_hints', {})
        if hints.pop(self._hint_key(challenge), None) is not None:
            self.request.session['game_hints'] = hints
            self.request.session.modified = True


# ═══════════════════════════════════════════════════════
#  وضعیت جلسه: مأموریت‌ها + خلاصه کوییز
# ═══════════════════════════════════════════════════════

class GameSessionStateView(GameAPIMixin, View):
    http_method_names = ['get']

    def get(self, request, slug, number):
        session = self.open_session(number)
        enrollment = request.enrollment

        challenges = list(
            Challenge.objects.filter(session=session, is_active=True)
            .select_related('concept').prefetch_related('tests', 'extra_solutions').order_by('order', 'id'))
        solved, attempts = set(), {}
        for cid, passed in enrollment.challenge_attempts.values_list('challenge_id', 'passed'):
            attempts[cid] = attempts.get(cid, 0) + 1
            if passed:
                solved.add(cid)

        items = []
        for ch in challenges:
            hint_used = self.hints_used(ch) > 0
            items.append({
                'id': ch.id,
                'title': ch.title,
                'description': ch.description,
                'starter_code': ch.starter_code,
                'difficulty': ch.difficulty,
                'xp': ch.xp,
                'concept': ch.concept.name,
                'solved': ch.id in solved,
                'attempts': attempts.get(ch.id, 0),
                'has_hint': bool(ch.hint),
                'hint': ch.hint if hint_used else None,
                'hint_cost': g.HINT_XP_COST,
                # فقط توضیح تست‌ها؛ کد تست‌های مخفی و راه‌حل مرجع هرگز ارسال نمی‌شه.
                # قبول/رد را فقط سرور تعیین می‌کند (GameChallengeAttemptView).
                'compare': uses_comparison(ch),
                'calls': sandbox.parse_calls(ch.sample_calls) if uses_comparison(ch) else [],
                'tests': [] if uses_comparison(ch) else [
                    {'description': t.description, 'hidden': t.is_hidden,
                     'code': None if t.is_hidden else t.build_js()}
                    for t in ch.tests.all()],
            })

        return json_ok({
            'session': {'number': session.number, 'title': session.title},
            'profile': g.profile_summary(enrollment),
            'challenges': items,
            'quiz': g.quiz_state(enrollment, session),
            'next': g.next_to_dict(g.recommend_next(enrollment)),
        })


class GameChallengeHintView(GameAPIMixin, View):
    http_method_names = ['post']

    def post(self, request, slug, challenge_id):
        challenge = self.open_challenge(challenge_id)
        if not challenge.hint:
            raise ApiError('no_hint', 'این مأموریت راهنما ندارد.')
        try:
            result = g.buy_hint(request.enrollment, challenge)
        except g.NotEnoughXP as e:
            raise ApiError(
                'not_enough_xp',
                f'برای گرفتن راهنما {to_fa_digits(e.need)} XP لازم است، ولی الان فقط '
                f'{to_fa_digits(e.have)} XP داری. با حل مأموریت‌ها و کوییز XP جمع کن.',
                409, {'xp': e.have, 'needed': e.need})
        self.mark_hint(challenge)
        return json_ok({'hint': challenge.hint, 'xp_cost': g.HINT_XP_COST,
                        'charged': result['charged'], 'profile': result['profile']})


class GameChallengeAttemptView(GameAPIMixin, View):
    """
    ثبت تلاش نهایی. نتیجه را سرور خودش با اجرای کد تعیین می‌کند؛ هر مقداری مثل
    passed/tests_passed که کلاینت بفرستد نادیده گرفته می‌شود.
    """
    http_method_names = ['post']

    def post(self, request, slug, challenge_id):
        challenge = self.open_challenge(challenge_id)
        data = parse_json_body(request)
        code = data.get('code', '')
        duration = get_int(data, 'duration_sec', high=86400)

        results, summary = self.run_challenge_code(challenge, code)

        result = g.record_challenge_attempt(
            request.enrollment, challenge,
            passed=summary['passed'], tests_passed=summary['tests_passed'],
            tests_total=summary['tests_total'],
            hints_used=self.hints_used(challenge),
            duration_sec=duration, code=code)

        if result['first_solve']:
            self.clear_hint(challenge)
        result['tests'] = results
        return json_ok(result)


# ═══════════════════════════════════════════════════════
#  کوییز
# ═══════════════════════════════════════════════════════

class GameQuizView(GameAPIMixin, View):
    http_method_names = ['get']

    def get(self, request, slug, number):
        session = self.open_session(number)
        enrollment = request.enrollment
        questions = g.select_quiz_questions(enrollment, session)
        state = g.quiz_state(enrollment, session, questions=questions)
        done = {q['id']: q['done'] for q in state['questions']}
        items = []
        for q in questions:
            item = g.public_question(q, enrollment)
            item['done'] = done.get(q.id, False)
            items.append(item)
        return json_ok({'quiz': state, 'questions': items})


class GameQuizAnswerView(GameAPIMixin, View):
    http_method_names = ['post']

    def post(self, request, slug, question_id):
        question = get_object_or_404(
            QuizQuestion.objects.select_related('session', 'concept'),
            pk=question_id, is_active=True, session__bootcamp=request.bootcamp)
        if question.session.date > timezone.localdate():
            raise ApiError('session_locked', 'این سوال هنوز باز نشده است.', 403)
        if request.bootcamp.is_gamified:
            blocked_by = g.first_incomplete_prerequisite_session(
                request.enrollment, question.session
            )
            if blocked_by:
                raise ApiError(
                    'session_prerequisite',
                    f'برای پاسخ به این کوییز، ابتدا مأموریت‌ها و کوییز سریع جلسه {blocked_by.number} را کامل کنید.',
                    403, {'required_session': blocked_by.number},
                )
        data = parse_json_body(request)
        answer = data.get('answer')
        if not isinstance(answer, dict):
            raise ApiError('invalid_field', '«answer» باید یک شیء باشد.')
        duration = get_int(data, 'duration_sec', high=86400)
        self.throttle_runs('quiz', QUIZ_LIMIT_PER_MINUTE)  # در لحظه‌ی فراخوانی خوانده می‌شود
        result = g.submit_quiz_answer(request.enrollment, question, answer,
                                      duration_sec=duration)
        return json_ok(result)


# ═══════════════════════════════════════════════════════
#  همزاد من
# ═══════════════════════════════════════════════════════

class GameTwinView(GameAPIMixin, View):
    http_method_names = ['get']

    def get(self, request, slug):
        enrollment = request.enrollment
        profile = g.profile_summary(enrollment)
        snapshot = g.twin_snapshot(enrollment)
        speed = g.speed_profile(enrollment)
        return json_ok({
            'profile': profile,
            'skills': snapshot,
            'speed': speed,
            'insight': g.twin_insight(snapshot, speed),
            'badges': g.badges_state(enrollment),
            'next': g.next_to_dict(g.recommend_next(enrollment)),
            'stages': [
                {'stage': stage, 'title': title,
                 'reached': stage <= profile['stage'], 'current': stage == profile['stage']}
                for stage, title in sorted(g.LEVEL_TITLES.items())
            ],
        })


# ═══════════════════════════════════════════════════════
#  صفحه‌ی جلسه (با داده‌های تب‌های جدید)
# ═══════════════════════════════════════════════════════

def build_game_urls(slug, number):
    def with_id(name):
        return reverse(name, args=[slug, URL_PLACEHOLDER]).replace(str(URL_PLACEHOLDER), '{id}')
    return {
        'state': reverse('core:game_session_state', args=[slug, number]),
        'quiz': reverse('core:game_quiz', args=[slug, number]),
        'twin': reverse('core:game_twin', args=[slug]),
        'attempt': with_id('core:game_challenge_attempt'),
        'hint': with_id('core:game_challenge_hint'),
        'answer': with_id('core:game_quiz_answer'),
    }


class GamifiedSessionDetailView(SessionDetailView):
    """همان صفحه‌ی جلسه؛ برای دوره‌های گیمیفای‌شده داده‌ی تب‌ها هم اضافه می‌شه."""

    def get(self, request, *args, **kwargs):
        if request.bootcamp.is_gamified:
            session = get_object_or_404(
                Session, bootcamp=request.bootcamp, number=kwargs.get('number')
            )
            blocked_by = g.first_incomplete_prerequisite_session(
                request.enrollment, session
            )
            if blocked_by:
                from django.contrib import messages
                from django.shortcuts import redirect
                messages.warning(
                    request,
                    f'برای ورود به جلسه {session.number}، ابتدا مأموریت‌ها و کوییز سریع جلسه {blocked_by.number} را کامل کنید.'
                )
                return redirect('core:session_detail', slug=request.bootcamp.slug,
                                number=blocked_by.number)
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        bootcamp = context['bootcamp']
        session = context['session']
        enabled = bool(bootcamp.is_gamified)
        config = {'enabled': enabled}
        if enabled:
            enrollment = self.request.enrollment
            config.update({
                'urls': build_game_urls(bootcamp.slug, session.number),
                'session_open': session.date <= timezone.localdate(),
                'enrollment_id': enrollment.id,
                'session_number': session.number,
                'profile': g.profile_summary(enrollment),
                'challenges_count': session.challenges.filter(is_active=True).count(),
                'quiz_count': min(session.quiz_count, session.quiz_questions.filter(is_active=True).count()),
                'assets': {
                    'runner': static('js/gamify-runner.js') + '?v=6',
                    'editor': static('js/vendor/codemirror-js.bundle.js'),
                    'sortable': static('js/vendor/Sortable.min.js'),
                },
            })
        context['game_enabled'] = enabled
        context['game_config'] = config
        return context
