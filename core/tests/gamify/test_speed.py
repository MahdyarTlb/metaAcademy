"""تایمر حذف شده: سرعت حل نه ثبت می‌شود و نه روی همزاد اثر دارد."""
from django.test import TestCase

from core import gamify as g
from core.models import Badge, ChallengeAttempt, QuizAttempt
from core.tests.gamify.test_logic import World, enroll, solve, _right_answer


class NoTimerTests(TestCase):
    def setUp(self):
        self.w = World()
        self.enr = enroll(self.w)

    def test_attempt_models_have_no_duration(self):
        for model in (ChallengeAttempt, QuizAttempt):
            self.assertNotIn('duration_sec', [f.name for f in model._meta.get_fields()])

    def test_results_have_no_speed(self):
        self.assertNotIn('speed', solve(self.enr, self.w.c_vars))
        self.w.question('true_false')
        q = g.select_quiz_questions(self.enr, self.w.s1)[0]
        self.assertNotIn('speed', g.submit_quiz_answer(self.enr, q, _right_answer(q)))

    def test_no_speed_badges(self):
        g.ensure_badge_catalog()
        self.assertFalse(Badge.objects.filter(rule='fast_solves').exists())
