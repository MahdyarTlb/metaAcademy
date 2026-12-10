"""تست‌های سرعت: تایمر کوییز/مأموریت روی همزاد اثر می‌گذارد."""
from django.test import TestCase

from core import gamify as g
from core.models import TwinSkill
from core.tests.gamify.test_logic import World, enroll, solve, _right_answer


class SpeedScoreTests(TestCase):
    def test_full_score_until_expected_time(self):
        self.assertEqual(g.speed_score(10, 1, g.SPEED_EXPECTED_QUIZ), 1.0)
        self.assertEqual(g.speed_score(30, 1, g.SPEED_EXPECTED_QUIZ), 1.0)

    def test_decays_to_zero_at_three_times(self):
        self.assertAlmostEqual(g.speed_score(60, 1, g.SPEED_EXPECTED_QUIZ), 0.5)
        self.assertEqual(g.speed_score(90, 1, g.SPEED_EXPECTED_QUIZ), 0.0)
        self.assertEqual(g.speed_score(900, 1, g.SPEED_EXPECTED_QUIZ), 0.0)

    def test_harder_question_gets_more_time(self):
        easy = g.speed_score(60, 1, g.SPEED_EXPECTED_QUIZ)
        hard = g.speed_score(60, 3, g.SPEED_EXPECTED_QUIZ)
        self.assertGreater(hard, easy)

    def test_missing_duration_is_ignored(self):
        self.assertIsNone(g.speed_score(0, 1, g.SPEED_EXPECTED_QUIZ))

    def test_labels(self):
        self.assertEqual(g.speed_label(0.95)[0], 'excellent')
        self.assertEqual(g.speed_label(0.7)[0], 'good')
        self.assertEqual(g.speed_label(0.5)[0], 'average')
        self.assertEqual(g.speed_label(0.1)[0], 'slow')


class QuizSpeedTests(TestCase):
    def setUp(self):
        self.w = World()
        g.ensure_default_badges()
        self.q = self.w.question('true_false', xp=20, difficulty=1)

    def answer(self, enr, duration):
        q = g.select_quiz_questions(enr, self.w.s1)[0]
        return g.submit_quiz_answer(enr, q, _right_answer(q), duration_sec=duration)

    def test_slow_answer_lowers_mastery_gain_but_not_xp(self):
        fast_enr, slow_enr = enroll(self.w, 1), enroll(self.w, 2)
        fast = self.answer(fast_enr, 5)
        slow = self.answer(slow_enr, 500)
        self.assertEqual(fast['xp_gained'], slow['xp_gained'])
        self.assertGreater(fast['mastery_after'], slow['mastery_after'])
        self.assertEqual(fast['speed']['key'], 'excellent')
        self.assertEqual(slow['speed']['key'], 'slow')

    def test_penalty_is_bounded(self):
        slow = self.answer(enroll(self.w, 1), 5000)
        fast = self.answer(enroll(self.w, 2), 1)
        # حتی کندترین جواب درست حداقل ۸۵٪ دستاورد سریع‌ترین را می‌گیرد
        self.assertGreaterEqual(slow['mastery_after'], fast['mastery_after'] * 0.84)

    def test_no_duration_means_no_penalty(self):
        r = self.answer(enroll(self.w), 0)
        self.assertIsNone(r['speed'])

    def test_wrong_answer_has_no_speed(self):
        enr = enroll(self.w)
        q = g.select_quiz_questions(enr, self.w.s1)[0]
        r = g.submit_quiz_answer(enr, q, {'value': not _right_answer(q)['value']}, duration_sec=5)
        self.assertFalse(r['correct'])
        self.assertIsNone(r['speed'])

    def test_repeat_of_solved_question_has_no_speed(self):
        enr = enroll(self.w)
        self.answer(enr, 5)
        self.assertIsNone(self.answer(enr, 5)['speed'])


class SpeedProfileTests(TestCase):
    def setUp(self):
        self.w = World()
        self.enr = enroll(self.w)

    def test_not_ready_with_few_samples(self):
        solve(self.enr, self.w.c_vars, duration_sec=60)
        p = g.speed_profile(self.enr)
        self.assertFalse(p['ready'])
        self.assertEqual(p['key'], 'unknown')

    def test_average_speed_from_challenges(self):
        # مأموریت‌های سختی ۱ (۲۴۰ث): ۳۶۰ث → امتیاز ۰٫۷۵
        for ch in (self.w.c_vars, self.w.c_funcs_easy):
            solve(self.enr, ch, duration_sec=360)
        solve(self.enr, self.w.c_clos, duration_sec=720)      # سختی ۲ (۴۸۰ث) → ۰٫۷۵
        p = g.speed_profile(self.enr)
        self.assertTrue(p['ready'])
        self.assertAlmostEqual(p['score'], 0.75, places=2)
        self.assertEqual(p['key'], 'good')

    def test_repeat_solves_do_not_inflate(self):
        solve(self.enr, self.w.c_vars, duration_sec=900)      # کند
        for _ in range(5):
            solve(self.enr, self.w.c_vars, duration_sec=1)    # تکرار سریع نباید حساب شود
        solve(self.enr, self.w.c_funcs_easy, duration_sec=900)
        solve(self.enr, self.w.c_clos, duration_sec=1500)
        p = g.speed_profile(self.enr)
        self.assertEqual(p['key'], 'slow')

    def test_insight_mentions_average_speed(self):
        for ch in (self.w.c_vars, self.w.c_funcs_easy):
            solve(self.enr, ch, duration_sec=480)             # امتیاز ۰٫۵
        solve(self.enr, self.w.c_clos, duration_sec=960)      # امتیاز ۰٫۵
        speed = g.speed_profile(self.enr)
        self.assertEqual(speed['key'], 'average')
        ins = g.twin_insight(g.twin_snapshot(self.enr), speed)
        self.assertTrue(any('سرعتت متوسطه' in line for line in ins['lines']))
