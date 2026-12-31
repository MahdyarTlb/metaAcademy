"""تست‌های مرحله ۲: منطق همزاد، XP، سطح، streak، کوییز، نشان‌ها و پیشنهاد."""
import datetime

from django.test import TestCase
from django.utils import timezone

from core import gamify as g
from core.models import (
    Bootcamp, Session, Student, Enrollment, Concept, Challenge, QuizQuestion,
    TwinSkill, GameProfile, XPEvent, Badge, EnrollmentBadge,
    ChallengeAttempt, QuizAttempt,
)
from core.quiz_schemas import EXAMPLES


def mk_student(n=1):
    return Student.objects.create(name=f'دانشجو {n}', age=20, phone_number=f'0912000000{n}')


class World:
    """یک دوره‌ی جاوااسکریپت با دو مفهوم، چند مأموریت و چند سوال."""

    def __init__(self):
        today = timezone.localdate()
        self.bootcamp = Bootcamp.objects.create(title='JS', slug='js', is_gamified=True)
        self.s1 = Session.objects.create(bootcamp=self.bootcamp, number=1, title='پایه',
                                         date=today - datetime.timedelta(days=10), quiz_count=2)
        self.s2 = Session.objects.create(bootcamp=self.bootcamp, number=2, title='توابع',
                                         date=today - datetime.timedelta(days=1), quiz_count=3)
        self.s3 = Session.objects.create(bootcamp=self.bootcamp, number=3, title='آینده',
                                         date=today + datetime.timedelta(days=5))
        self.vars = Concept.objects.create(bootcamp=self.bootcamp, name='متغیرها', slug='vars', order=1)
        self.funcs = Concept.objects.create(bootcamp=self.bootcamp, name='توابع', slug='funcs', order=2)
        self.clos = Concept.objects.create(bootcamp=self.bootcamp, name='Closure', slug='closure', order=3)
        self.clos.prerequisites.add(self.funcs)
        self.funcs.prerequisites.add(self.vars)

        self.c_vars = Challenge.objects.create(
            session=self.s1, concept=self.vars, title='تعریف متغیر', description='d',
            difficulty=1, xp=20)
        self.c_funcs_easy = Challenge.objects.create(
            session=self.s2, concept=self.funcs, title='جمع', description='d',
            difficulty=1, xp=30, order=1)
        self.c_funcs_hard = Challenge.objects.create(
            session=self.s2, concept=self.funcs, title='تابع بازگشتی', description='d',
            difficulty=3, xp=60, order=2)
        self.c_clos = Challenge.objects.create(
            session=self.s2, concept=self.clos, title='شمارنده', description='d',
            difficulty=2, xp=60)
        self.c_future = Challenge.objects.create(
            session=self.s3, concept=self.vars, title='آینده', description='d')

    def question(self, qtype, session=None, concept=None, **kw):
        return QuizQuestion.objects.create(
            session=session or self.s1, concept=concept or self.vars, qtype=qtype,
            prompt=f'سوال {qtype}', payload=EXAMPLES[qtype], explanation='توضیح', **kw)


def enroll(world, n=1):
    return Enrollment.objects.create(student=mk_student(n), bootcamp=world.bootcamp)


def set_skill(enr, concept, mastery, attempts=3, last=None):
    TwinSkill.objects.update_or_create(
        enrollment=enr, concept=concept,
        defaults={'mastery': mastery, 'attempts_count': attempts,
                  'last_practiced': last or timezone.now()})


def solve(enr, ch, **kw):
    kw.setdefault('passed', True)
    return g.record_challenge_attempt(enr, ch, **kw)


class FormulaTests(TestCase):
    def test_attempt_score(self):
        self.assertEqual(g.attempt_score(True, 0, 1), 1.0)
        self.assertAlmostEqual(g.attempt_score(True, 1, 2), 0.75)
        self.assertEqual(g.attempt_score(True, 10, 10), g.MIN_PASS_SCORE)
        self.assertEqual(g.attempt_score(False, 0, 1), 0.0)

    def test_next_mastery_matches_documented_examples(self):
        self.assertAlmostEqual(g.next_mastery(0.2, 1.0, 2), 0.48)
        self.assertAlmostEqual(g.next_mastery(0.2, 0.75, 2), 0.3925)
        self.assertAlmostEqual(g.next_mastery(0.2, 0.0, 2), 0.13)

    def test_next_mastery_is_clamped(self):
        self.assertEqual(g.next_mastery(1.0, 1.0, 3), 1.0)
        self.assertEqual(g.next_mastery(0.0, 0.0, 3), 0.0)
        self.assertLessEqual(g.next_mastery(0.99, 1.0, 3, factor=5), 1.0)

    def test_harder_questions_move_mastery_more(self):
        self.assertGreater(g.next_mastery(0.2, 1, 3), g.next_mastery(0.2, 1, 1))

    def test_effective_mastery_decay(self):
        now = timezone.now()
        self.assertEqual(g.effective_mastery(0.5, None, now), 0.5)
        self.assertEqual(g.effective_mastery(0.5, now, now), 0.5)
        week = now - datetime.timedelta(days=7)
        self.assertAlmostEqual(g.effective_mastery(0.48, week, now), 0.48 * 0.97 ** 7)
        # امروز عصر تمرین کردی، تغییر نمی‌کنه (روز کامل نگذشته)
        self.assertEqual(g.effective_mastery(0.5, now - datetime.timedelta(hours=23), now), 0.5)


class LevelStreakXPTests(TestCase):
    def test_level_info(self):
        self.assertEqual(g.level_info(0)['level'], 1)
        info = g.level_info(69)
        self.assertEqual((info['level'], info['percent'], info['xp_to_next']), (1, 98, 1))
        info = g.level_info(70)
        self.assertEqual((info['level'], info['title'], info['percent']), (2, 'جوینده', 0))
        self.assertEqual(g.level_info(160)['title'], 'کاوشگر')
        top = g.level_info(10 ** 6)
        self.assertTrue(top['is_max'])
        self.assertEqual((top['percent'], top['stage'], top['title'], top['icon']), (100, 20, 'جاودانه', '👑'))
        # هر ۴ سطح یک موجود
        self.assertEqual([g.stage_look(n)['tier'] for n in (1, 4, 5, 8, 9, 13, 17, 20)],
                         [1, 1, 2, 2, 3, 4, 5, 5])

    def test_level_settings_are_consistent(self):
        self.assertEqual(g.LEVEL_THRESHOLDS[0], 0)
        self.assertEqual(g.LEVEL_THRESHOLDS, sorted(set(g.LEVEL_THRESHOLDS)))
        self.assertEqual(sorted(g.LEVEL_TITLES), list(range(1, g.MAX_STAGE + 1)))
        self.assertGreaterEqual(len(g.LEVEL_THRESHOLDS), g.MAX_STAGE)

        self.assertEqual(g.level_info(-50)['xp'], 0)

    def test_streak_progression(self):
        p = GameProfile()
        d = datetime.date(2026, 3, 10)
        g.touch_streak(p, d)
        self.assertEqual((p.streak_days, p.best_streak), (1, 1))
        g.touch_streak(p, d)                                   # همان روز: بدون تغییر
        self.assertEqual(p.streak_days, 1)
        g.touch_streak(p, d + datetime.timedelta(days=1))
        g.touch_streak(p, d + datetime.timedelta(days=2))
        self.assertEqual((p.streak_days, p.best_streak), (3, 3))
        g.touch_streak(p, d + datetime.timedelta(days=5))      # شکست
        self.assertEqual((p.streak_days, p.best_streak), (1, 3))

    def test_current_streak_for_display(self):
        p = GameProfile(streak_days=4, last_active_date=datetime.date(2026, 3, 10))
        self.assertEqual(g.current_streak(p, datetime.date(2026, 3, 10)), 4)
        self.assertEqual(g.current_streak(p, datetime.date(2026, 3, 11)), 4)
        self.assertEqual(g.current_streak(p, datetime.date(2026, 3, 12)), 0)
        self.assertEqual(g.current_streak(GameProfile(), datetime.date(2026, 3, 12)), 0)

    def test_award_xp_never_negative_and_events_match(self):
        w = World(); enr = enroll(w)
        from django.db import transaction
        with transaction.atomic():
            self.assertEqual(g.award_xp(enr, 30, 'manual'), 30)
            self.assertEqual(g.award_xp(enr, -50, 'manual'), -30)   # فقط ۳۰ تا کم می‌شه
            self.assertEqual(g.award_xp(enr, -5, 'manual'), 0)      # چیزی ثبت نمی‌شه
        self.assertEqual(GameProfile.objects.get(enrollment=enr).xp_total, 0)
        self.assertEqual(sum(e.amount for e in XPEvent.objects.filter(enrollment=enr)), 0)
        self.assertEqual(XPEvent.objects.filter(enrollment=enr).count(), 2)


class ChallengeAttemptTests(TestCase):
    def setUp(self):
        self.w = World()
        self.enr = enroll(self.w)
        g.ensure_default_badges()

    def test_first_solve_gives_xp_mastery_streak(self):
        r = solve(self.enr, self.w.c_vars, tests_passed=3, tests_total=3)
        self.assertTrue(r['passed'] and r['first_solve'])
        self.assertEqual(r['xp_gained'], 20)
        self.assertAlmostEqual(r['mastery_after'], 0.25)       # lr=0.25، امتیاز ۱
        self.assertEqual(r['profile']['xp'], 20)
        self.assertEqual(r['profile']['streak_days'], 1)
        skill = TwinSkill.objects.get(enrollment=self.enr, concept=self.w.vars)
        self.assertEqual(skill.attempts_count, 1)
        self.assertIsNotNone(skill.last_practiced)

    def test_repeat_solve_no_xp_and_half_weight(self):
        solve(self.enr, self.w.c_vars)
        before = TwinSkill.objects.get(enrollment=self.enr, concept=self.w.vars).mastery
        r = solve(self.enr, self.w.c_vars)
        self.assertEqual(r['xp_gained'], 0)
        self.assertFalse(r['first_solve'])
        expected = g.next_mastery(before, 1.0, 1, g.REPEAT_FACTOR)
        self.assertAlmostEqual(r['mastery_after'], expected, places=3)
        self.assertEqual(ChallengeAttempt.objects.filter(enrollment=self.enr).count(), 2)

    def test_hints_do_not_reduce_reward_but_lower_mastery(self):
        # هزینه‌ی راهنما موقع گرفتنش کم می‌شود (buy_hint)، نه موقع پاداش
        r = solve(self.enr, self.w.c_funcs_easy, hints_used=1)
        self.assertEqual(r['xp_gained'], 30)
        enr2 = enroll(self.w, 2)
        clean = solve(enr2, self.w.c_funcs_easy, hints_used=0)
        self.assertEqual(clean['xp_gained'], 30)
        self.assertLess(r["mastery_after"], clean["mastery_after"])

    def test_failure_lowers_mastery_no_xp(self):
        solve(self.enr, self.w.c_vars)
        r = solve(self.enr, self.w.c_vars, passed=False, tests_passed=1, tests_total=3)
        self.assertEqual(r['xp_gained'], 0)
        self.assertLess(r['mastery_after'], r['mastery_before'])

    def test_attempt_numbers_count_since_last_pass(self):
        a = solve(self.enr, self.w.c_funcs_easy, passed=False)
        b = solve(self.enr, self.w.c_funcs_easy, passed=False)
        c = solve(self.enr, self.w.c_funcs_easy)
        self.assertEqual((a['attempt_no'], b['attempt_no'], c['attempt_no']), (1, 2, 3))
        d = solve(self.enr, self.w.c_funcs_easy)          # دور جدید بعد از موفقیت
        self.assertEqual(d['attempt_no'], 1)
        # تلاش سوم (دو شکست قبلش) امتیاز کمتری از تلاش اول دارد
        self.assertAlmostEqual(g.attempt_score(True, 0, 3), 0.8)

    def test_update_uses_decayed_mastery(self):
        now = timezone.now()
        TwinSkill.objects.create(enrollment=self.enr, concept=self.w.vars, mastery=0.8,
                                 last_practiced=now - datetime.timedelta(days=30), attempts_count=3)
        r = solve(self.enr, self.w.c_vars, now=now)
        self.assertAlmostEqual(r['mastery_before'], 0.8 * 0.97 ** 30, places=3)

    def test_validation(self):
        other = Bootcamp.objects.create(title='PY', slug='py')
        other_enr = Enrollment.objects.create(student=mk_student(5), bootcamp=other)
        with self.assertRaises(g.GamifyError):
            solve(other_enr, self.w.c_vars)                       # دوره‌ی دیگه
        with self.assertRaises(g.GamifyError):
            solve(self.enr, self.w.c_vars, tests_passed=1, tests_total=3)   # ناسازگار
        self.w.c_vars.is_active = False
        self.w.c_vars.save()
        with self.assertRaises(g.GamifyError):
            solve(self.enr, self.w.c_vars)                        # غیرفعال
        self.assertEqual(ChallengeAttempt.objects.count(), 0)     # چیزی ثبت نشده

    def test_inputs_are_clamped(self):
        r = solve(self.enr, self.w.c_vars, hints_used=999)
        a = ChallengeAttempt.objects.get(pk=r['attempt_id'])
        self.assertEqual(a.hints_used, 10)

    def test_first_quest_badge(self):
        r = solve(self.enr, self.w.c_vars)
        self.assertEqual([b['code'] for b in r['new_badges']], ['first-quest'])
        r2 = solve(self.enr, self.w.c_funcs_easy)
        self.assertTrue(r['new_badges'][0]['description'])         # برای مودال نشان
        self.assertEqual(r2['new_badges'], [])                    # دوباره داده نمی‌شه
        self.assertEqual(EnrollmentBadge.objects.filter(enrollment=self.enr).count(), 1)

    def test_no_hint_badge_needs_five_distinct_challenges(self):
        for i in range(5):
            ch = Challenge.objects.create(session=self.w.s1, concept=self.w.vars,
                                          title=f'x{i}', description='d')
            r = solve(self.enr, ch)
        self.assertIn('no-hint-5', [b['code'] for b in r['new_badges']])

    def test_streak_badge(self):
        base = timezone.now() - datetime.timedelta(days=6)
        for i in range(5):
            r = solve(self.enr, self.w.c_vars, now=base + datetime.timedelta(days=i))
        self.assertIn('streak-5', EnrollmentBadge.objects.filter(enrollment=self.enr)
                      .values_list('badge__code', flat=True))

    def test_xp_events_sum_equals_profile(self):
        solve(self.enr, self.w.c_vars)
        solve(self.enr, self.w.c_funcs_easy, hints_used=2)
        total = sum(e.amount for e in XPEvent.objects.filter(enrollment=self.enr))
        self.assertEqual(total, GameProfile.objects.get(enrollment=self.enr).xp_total)


class QuizSelectionTests(TestCase):
    def setUp(self):
        self.w = World()
        self.enr = enroll(self.w)

    def test_count_respects_quiz_count_and_pool(self):
        for t in ['fill_blank', 'order_lines', 'match_pairs']:
            self.w.question(t)
        self.assertEqual(len(g.select_quiz_questions(self.enr, self.w.s1)), 2)   # quiz_count=2
        self.w.s1.quiz_count = 10
        self.assertEqual(len(g.select_quiz_questions(self.enr, self.w.s1)), 3)   # بانک ۳ تا
        self.w.s1.quiz_count = 0
        self.assertEqual(g.select_quiz_questions(self.enr, self.w.s1), [])
        self.assertEqual(g.select_quiz_questions(self.enr, self.w.s2), [])        # بانک خالی

    def test_inactive_questions_are_excluded(self):
        q = self.w.question('fill_blank')
        q.is_active = False; q.save()
        self.assertEqual(g.select_quiz_questions(self.enr, self.w.s1), [])

    def test_stable_during_the_day_even_after_answering(self):
        qs_ = [self.w.question(t) for t in ['fill_blank', 'order_lines', 'match_pairs', 'find_bug']]
        first = g.select_quiz_questions(self.enr, self.w.s1)
        again = g.select_quiz_questions(self.enr, self.w.s1)
        self.assertEqual([q.id for q in first], [q.id for q in again])
        g.submit_quiz_answer(self.enr, first[0], _right_answer(first[0]))
        after = g.select_quiz_questions(self.enr, self.w.s1)
        self.assertEqual([q.id for q in first], [q.id for q in after])

    def test_next_day_prefers_unsolved(self):
        qs_ = [self.w.question(t) for t in ['fill_blank', 'order_lines', 'match_pairs', 'find_bug']]
        today_set = g.select_quiz_questions(self.enr, self.w.s1)
        for q in today_set:
            g.submit_quiz_answer(self.enr, q, _right_answer(q))
        # جواب‌ها را به «دیروز» ببریم
        QuizAttempt.objects.update(created_at=timezone.now() - datetime.timedelta(days=1))
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        next_set = g.select_quiz_questions(self.enr, self.w.s1, today=tomorrow)
        self.assertTrue({q.id for q in next_set}.isdisjoint({q.id for q in today_set}))

    def test_weaker_concept_comes_first(self):
        weak_q = self.w.question('fill_blank', concept=self.w.funcs)
        strong_q = self.w.question('order_lines', concept=self.w.vars)
        TwinSkill.objects.create(enrollment=self.enr, concept=self.w.vars, mastery=0.9,
                                 attempts_count=3, last_practiced=timezone.now())
        self.w.s1.quiz_count = 1
        self.assertEqual(g.select_quiz_questions(self.enr, self.w.s1)[0].id, weak_q.id)


def _right_answer(q):
    p = q.payload
    return {
        'fill_blank': lambda: {'blanks': p['answers']},
        'order_lines': lambda: {'order': p['lines']},
        'match_pairs': lambda: {'pairs': p['pairs']},
        'find_bug': lambda: {'line': p['bug_lines'][0]},
        'predict_output': lambda: {'choice': p['options'][p['answer']]},
        'true_false': lambda: {'value': p['answer']},
    }[q.qtype]()


def _wrong_answer(q):
    p = q.payload
    return {
        'fill_blank': lambda: {'blanks': list(reversed(p['answers'])) if len(set(p['answers'])) > 1 else ['x'] * len(p['answers'])},
        'order_lines': lambda: {'order': list(reversed(p['lines']))},
        'match_pairs': lambda: {'pairs': [[p['pairs'][0][0], p['pairs'][1][1]], [p['pairs'][1][0], p['pairs'][0][1]]]},
        'find_bug': lambda: {'line': 99},
        'predict_output': lambda: {'choice': p['options'][(p['answer'] + 1) % len(p['options'])]},
        'true_false': lambda: {'value': not p['answer']},
    }[q.qtype]()


class QuizGradingTests(TestCase):
    def setUp(self):
        self.w = World()

    def test_all_types_right_and_wrong(self):
        for qtype in EXAMPLES:
            q = self.w.question(qtype)
            with self.subTest(qtype=qtype, kind='right'):
                self.assertTrue(g.grade_answer(q, _right_answer(q))[0])
            with self.subTest(qtype=qtype, kind='wrong'):
                self.assertFalse(g.grade_answer(q, _wrong_answer(q))[0])

    def test_invalid_answer_formats(self):
        bad = {
            'fill_blank': [None, [], {}, {'blanks': 'x'}, {'blanks': [1, 2]}],
            'order_lines': [{'order': 'abc'}, {'order': [1]}],
            'match_pairs': [{'pairs': [['a']]}, {'pairs': 'x'}, {'pairs': [[1, 2]]}],
            'find_bug': [{'line': '1'}, {'line': True}, {}],
            'predict_output': [{'choice': 1}, {}],
            'true_false': [{'value': 'yes'}, {'value': 1}, {}],
        }
        for qtype, answers in bad.items():
            q = self.w.question(qtype)
            for ans in answers:
                with self.subTest(qtype=qtype, answer=ans):
                    with self.assertRaises(g.InvalidAnswer):
                        g.grade_answer(q, ans)

    def test_match_pairs_rejects_duplicate_padding(self):
        q = self.w.question('match_pairs')
        pairs = q.payload['pairs']
        self.assertFalse(g.grade_answer(q, {'pairs': pairs + [pairs[0]]})[0])
        self.assertFalse(g.grade_answer(q, {'pairs': pairs[:-1]})[0])

    def test_order_lines_distractor_makes_it_wrong(self):
        q = self.w.question('order_lines')
        ans = q.payload['lines'] + q.payload['distractors']
        self.assertFalse(g.grade_answer(q, {'order': ans})[0])

    def test_public_question_never_leaks_answers(self):
        enr = enroll(self.w)
        for qtype in EXAMPLES:
            q = self.w.question(qtype)
            data = g.public_question(q, enr)
            text = repr(data)
            for forbidden in ('answers', 'answer', 'bug_lines', 'distractors', 'pairs'):
                self.assertNotIn(f"'{forbidden}'", text, f'{qtype} leaks {forbidden}')
            self.assertEqual(data['id'], q.id)

    def test_public_question_shapes(self):
        enr = enroll(self.w)
        fb = g.public_question(self.w.question('fill_blank'), enr)
        self.assertEqual(fb['blanks'], 2)
        self.assertCountEqual(fb['options'], EXAMPLES['fill_blank']['options'])
        ol_q = self.w.question('order_lines')
        ol = g.public_question(ol_q, enr)
        self.assertEqual(ol['slots'], 4)
        self.assertEqual(len(ol['lines']), 5)                      # ۴ خط + ۱ فریبنده
        mp = g.public_question(self.w.question('match_pairs'), enr)
        self.assertCountEqual(mp['rights'], [p[1] for p in EXAMPLES['match_pairs']['pairs']])
        # ترتیب برای یک دانشجو در یک روز ثابته
        again = g.public_question(ol_q, enr)
        self.assertEqual(ol['lines'], again['lines'])


class QuizSubmitTests(TestCase):
    def setUp(self):
        self.w = World()
        self.enr = enroll(self.w)
        g.ensure_default_badges()
        self.questions = [self.w.question(t, xp=20) for t in ['fill_blank', 'order_lines']]
        self.set = g.select_quiz_questions(self.enr, self.w.s1)    # quiz_count=2 → هر دو

    def test_correct_first_try(self):
        q = self.set[0]
        r = g.submit_quiz_answer(self.enr, q, _right_answer(q))
        self.assertTrue(r['correct'])
        self.assertEqual((r['xp_gained'], r['bonus_xp']), (20, 0))
        self.assertIsNotNone(r['solution'])
        self.assertEqual(r['quiz']['done'], 1)
        self.assertFalse(r['quiz']['completed'])

    def test_wrong_hides_solution_and_gives_no_xp(self):
        q = self.set[0]
        r = g.submit_quiz_answer(self.enr, q, _wrong_answer(q))
        self.assertFalse(r['correct'])
        self.assertIsNone(r['solution'])
        self.assertEqual(r['xp_gained'], 0)
        self.assertEqual(r['explanation'], 'توضیح')
        self.assertEqual(r['quiz']['done'], 0)

    def test_retry_after_wrong_gives_half_xp(self):
        q = self.set[0]
        g.submit_quiz_answer(self.enr, q, _wrong_answer(q))
        r = g.submit_quiz_answer(self.enr, q, _right_answer(q))
        self.assertEqual((r['attempt_no'], r['xp_gained']), (2, 10))

    def test_no_xp_farming_on_repeat(self):
        q = self.set[0]
        g.submit_quiz_answer(self.enr, q, _right_answer(q))
        r = g.submit_quiz_answer(self.enr, q, _right_answer(q))
        self.assertEqual(r['xp_gained'], 0)

    def test_completion_bonus_once_and_badge(self):
        r1 = g.submit_quiz_answer(self.enr, self.set[0], _right_answer(self.set[0]))
        r2 = g.submit_quiz_answer(self.enr, self.set[1], _right_answer(self.set[1]))
        self.assertEqual(r2['bonus_xp'], g.QUIZ_BONUS_XP)
        self.assertTrue(r2['quiz']['completed'] and r2['quiz']['bonus_awarded'])
        self.assertIn('quiz-master', [b['code'] for b in r2['new_badges']])
        r3 = g.submit_quiz_answer(self.enr, self.set[1], _right_answer(self.set[1]))
        self.assertEqual(r3['bonus_xp'], 0)                          # فقط یک بار
        self.assertEqual(GameProfile.objects.get(enrollment=self.enr).xp_total, 20 + 20 + 50)

    def test_quiz_weight_is_lower_than_challenge(self):
        concept = self.set[0].concept
        r = g.submit_quiz_answer(self.enr, self.set[0], _right_answer(self.set[0]))
        diff_quiz = r['mastery_after'] - r['mastery_before']
        enr2 = enroll(self.w, 2)
        r2 = solve(enr2, self.w.c_vars)
        self.assertLess(diff_quiz, r2['mastery_after'] - r2['mastery_before'])

    def test_wrong_lowers_existing_mastery(self):
        solve(self.enr, self.w.c_vars)
        before = TwinSkill.objects.get(enrollment=self.enr, concept=self.w.vars).mastery
        q = self.set[0]
        g.submit_quiz_answer(self.enr, q, _wrong_answer(q))
        self.assertLess(TwinSkill.objects.get(enrollment=self.enr, concept=self.w.vars).mastery, before)

    def test_rejects_other_bootcamp_inactive_and_not_in_todays_set(self):
        outsider_bc = Bootcamp.objects.create(title='PY', slug='py')
        outsider = Enrollment.objects.create(student=mk_student(7), bootcamp=outsider_bc)
        with self.assertRaises(g.GamifyError):
            g.submit_quiz_answer(outsider, self.set[0], _right_answer(self.set[0]))
        extra = self.w.question('true_false')                          # جلسه ۱ ولی خارج از ۲ سوال امروز
        self.w.s1.quiz_count = 2
        if extra not in g.select_quiz_questions(self.enr, self.w.s1):
            with self.assertRaises(g.GamifyError):
                g.submit_quiz_answer(self.enr, extra, _right_answer(extra))
        self.assertEqual(QuizAttempt.objects.filter(enrollment=outsider).count(), 0)

    def test_invalid_answer_is_not_recorded(self):
        with self.assertRaises(g.InvalidAnswer):
            g.submit_quiz_answer(self.enr, self.set[0], {'blanks': 5})
        self.assertEqual(QuizAttempt.objects.count(), 0)

    def test_bug_hunter_badge(self):
        w = self.w
        w.s1.quiz_count = 20
        w.s1.save()
        for i in range(5):
            w.question('find_bug')
        s1 = Session.objects.get(pk=w.s1.pk)
        r = None
        for q in g.select_quiz_questions(self.enr, s1):
            if q.qtype == 'find_bug':
                r = g.submit_quiz_answer(self.enr, q, _right_answer(q))
        self.assertIn('bug-hunter', EnrollmentBadge.objects.filter(enrollment=self.enr)
                      .values_list('badge__code', flat=True))

    def test_quiz_state_without_answers(self):
        st = g.quiz_state(self.enr, self.w.s1)
        self.assertEqual((st['total'], st['done'], st['completed']), (2, 0, False))
        self.assertNotIn('payload', repr(st))


class TwinTests(TestCase):
    def setUp(self):
        self.w = World()
        self.enr = enroll(self.w)
        g.ensure_default_badges()

    def test_ensure_skills_idempotent(self):
        g.ensure_skills(self.enr); g.ensure_skills(self.enr)
        self.assertEqual(TwinSkill.objects.filter(enrollment=self.enr).count(), 3)

    def test_snapshot_statuses(self):
        now = timezone.now()
        TwinSkill.objects.create(enrollment=self.enr, concept=self.w.vars, mastery=0.9,
                                 attempts_count=4, last_practiced=now)
        TwinSkill.objects.create(enrollment=self.enr, concept=self.w.funcs, mastery=0.2,
                                 attempts_count=2, last_practiced=now)
        snap = {s['slug']: s for s in g.twin_snapshot(self.enr, now)}
        self.assertEqual(snap['vars']['status'], 'strong')
        self.assertEqual(snap['funcs']['status'], 'weak')
        self.assertEqual(snap['closure']['status'], 'new')
        self.assertEqual(snap['vars']['percent'], 90)

    def test_insight_for_new_student(self):
        ins = g.twin_insight(g.twin_snapshot(self.enr))
        self.assertIn('هنوز شکل نگرفته', ins['headline'])
        self.assertIsNone(ins['weakest'])

    def test_insight_mentions_weak_and_review(self):
        now = timezone.now()
        TwinSkill.objects.create(enrollment=self.enr, concept=self.w.vars, mastery=0.9,
                                 attempts_count=4, last_practiced=now - datetime.timedelta(days=20))
        TwinSkill.objects.create(enrollment=self.enr, concept=self.w.funcs, mastery=0.2,
                                 attempts_count=2, last_practiced=now)
        ins = g.twin_insight(g.twin_snapshot(self.enr, now))
        self.assertIn('توابع', ins['headline'])
        self.assertEqual(ins['weakest']['slug'], 'funcs')
        self.assertTrue(any('متغیرها' in l and 'تمرین نکردی' in l for l in ins['lines']))
        self.assertEqual([s['slug'] for s in ins['review']], ['vars'])


class RecommendTests(TestCase):
    def setUp(self):
        self.w = World()
        self.enr = enroll(self.w)

    def test_starts_with_first_open_concept_and_skips_future_sessions(self):
        rec = g.recommend_next(self.enr)
        self.assertEqual(rec['challenge'].concept_id, self.w.vars.id)   # funcs/closure قفل‌اند
        self.assertNotEqual(rec['challenge'].id, self.w.c_future.id)
        self.assertEqual(rec['reason'], 'weakest')
        self.assertIn('شروع', rec['message'])

    def test_prerequisite_gating(self):
        # vars هنوز حل نشده؛ funcs و closure نباید پیشنهاد بشن
        for _ in range(3):
            rec = g.recommend_next(self.enr)
            self.assertEqual(rec['concept'].id, self.w.vars.id)
        # بعد از تسلط کافی روی vars، funcs باز می‌شه
        set_skill(self.enr, self.w.vars, 0.8)
        ChallengeAttempt.objects.create(enrollment=self.enr, challenge=self.w.c_vars, passed=True)
        rec = g.recommend_next(self.enr)
        self.assertEqual(rec['concept'].id, self.w.funcs.id)

    def test_difficulty_matches_mastery(self):
        now = timezone.now()
        set_skill(self.enr, self.w.vars, 0.9, last=now)
        ChallengeAttempt.objects.create(enrollment=self.enr, challenge=self.w.c_vars, passed=True)
        # funcs تازه: تسلط ۰ → آسان
        self.assertEqual(g.recommend_next(self.enr, now)['challenge'].id, self.w.c_funcs_easy.id)
        # با تسلط بالا → مأموریت سخت
        set_skill(self.enr, self.w.funcs, 0.8, last=now)
        ChallengeAttempt.objects.create(enrollment=self.enr, challenge=self.w.c_funcs_easy, passed=True)
        # Closure هم تمام شده تا فقط مأموریت‌های funcs باقی بمونه
        set_skill(self.enr, self.w.clos, 0.95, last=now)
        ChallengeAttempt.objects.create(enrollment=self.enr, challenge=self.w.c_clos, passed=True)
        self.assertEqual(g.recommend_next(self.enr, now)['challenge'].id, self.w.c_funcs_hard.id)

    def test_weakest_concept_first(self):
        now = timezone.now()
        for concept, m in [(self.w.vars, 0.9), (self.w.funcs, 0.6), (self.w.clos, 0.1)]:
            TwinSkill.objects.create(enrollment=self.enr, concept=concept, mastery=m,
                                     attempts_count=2, last_practiced=now)
        rec = g.recommend_next(self.enr, now)
        self.assertEqual(rec['concept'].id, self.w.clos.id)
        self.assertIn('ضعیف', rec['message'])

    def test_review_when_everything_solved(self):
        now = timezone.now()
        for ch in Challenge.objects.filter(session__date__lte=timezone.localdate()):
            ChallengeAttempt.objects.create(enrollment=self.enr, challenge=ch, passed=True)
        for concept in (self.w.vars, self.w.funcs, self.w.clos):
            TwinSkill.objects.create(enrollment=self.enr, concept=concept, mastery=0.9,
                                     attempts_count=3, last_practiced=now)
        TwinSkill.objects.filter(concept=self.w.funcs).update(mastery=0.55)
        rec = g.recommend_next(self.enr, now)
        self.assertEqual(rec['reason'], 'review')
        self.assertEqual(rec['concept'].id, self.w.funcs.id)

    def test_none_when_no_challenges(self):
        empty = Bootcamp.objects.create(title='E', slug='e')
        enr = Enrollment.objects.create(student=mk_student(8), bootcamp=empty)
        self.assertIsNone(g.recommend_next(enr))

    def test_next_to_dict_is_json_friendly(self):
        import json
        d = g.next_to_dict(g.recommend_next(self.enr))
        json.dumps(d)
        self.assertEqual(set(d), {'challenge_id', 'title', 'session_number', 'concept',
                                  'difficulty', 'reason', 'message'})
        self.assertIsNone(g.next_to_dict(None))


class SummaryTests(TestCase):
    def test_profile_summary_and_badges_state(self):
        w = World(); enr = enroll(w)
        g.ensure_default_badges()
        solve(enr, w.c_vars)
        s = g.profile_summary(enr)
        self.assertEqual((s['xp'], s['solved_challenges'], s['streak_days']), (20, 1, 1))
        states = {b['code']: b for b in g.badges_state(enr)}
        self.assertTrue(states['first-quest']['earned'])
        self.assertFalse(states['streak-5']['earned'])

    def test_ensure_default_badges_keeps_admin_edits(self):
        g.ensure_default_badges()
        Badge.objects.filter(code='first-quest').update(title='عنوان ویرایش‌شده')
        g.ensure_default_badges()
        self.assertEqual(Badge.objects.get(code='first-quest').title, 'عنوان ویرایش‌شده')
        self.assertEqual(Badge.objects.count(), len(g.DEFAULT_BADGES))
