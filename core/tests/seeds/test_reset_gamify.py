"""تست دستور reset_gamify."""
import io

from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings

from core import gamify
from core.models import (
    Badge, Bootcamp, Challenge, ChallengeAttempt, ChallengeTest, Concept, Enrollment,
    EnrollmentBadge, GameProfile, QuizAttempt, QuizQuestion, Session, Student, TwinSkill, XPEvent,
)
from core.tests.gamify.test_logic import _right_answer


def run(*args, **kw):
    out = io.StringIO()
    call_command('reset_gamify', *args, stdout=out, **kw)
    return out.getvalue()


@override_settings(DEBUG=True)
class ResetGamifyTests(TestCase):
    def setUp(self):
        call_command('seed_gamify_demo', stdout=io.StringIO())
        self.b = Bootcamp.objects.get(slug='js-demo')
        self.enr = Enrollment.objects.get(bootcamp=self.b)
        from django.utils import timezone
        session = self.b.sessions.order_by('number').first()
        today = timezone.localdate()
        for q in list(gamify.select_quiz_questions(self.enr, session, today))[:3]:
            gamify.submit_quiz_answer(self.enr, q, _right_answer(q))
        ch = Challenge.objects.filter(session__bootcamp=self.b).first()
        gamify.record_challenge_attempt(self.enr, ch, passed=True, tests_passed=1, tests_total=1)
        # دوره‌ی دیگر با داده‌ی خودش
        self.other = Bootcamp.objects.create(title='پایتون', slug='py', is_gamified=True)
        self.other_concept = Concept.objects.create(bootcamp=self.other, name='x', slug='x')
        self.student = Student.objects.create(name='y', age=20, phone_number='09121111111')
        self.other_enr = Enrollment.objects.create(student=self.student, bootcamp=self.other)
        gamify.award_xp(self.other_enr, 10, 'test')

    def test_no_scope_is_error(self):
        with self.assertRaises(CommandError):
            run()

    def test_dry_run_changes_nothing(self):
        before = (QuizAttempt.objects.count(), XPEvent.objects.count(), Challenge.objects.count())
        out = run('--all')
        self.assertIn('چیزی پاک نشد', out)
        self.assertEqual(before, (QuizAttempt.objects.count(), XPEvent.objects.count(),
                                  Challenge.objects.count()))

    def test_progress_only_keeps_content_and_users(self):
        run('--progress', '--yes')
        for model in (ChallengeAttempt, QuizAttempt, TwinSkill, XPEvent, GameProfile, EnrollmentBadge):
            self.assertEqual(model.objects.count(), 0, model.__name__)
        self.assertTrue(Challenge.objects.filter(session__bootcamp=self.b).exists())
        self.assertTrue(QuizQuestion.objects.filter(session__bootcamp=self.b).exists())
        self.assertTrue(Concept.objects.filter(bootcamp=self.b).exists())
        self.assertTrue(Enrollment.objects.filter(pk=self.enr.pk).exists())
        self.assertTrue(Student.objects.filter(phone_number='09120000000').exists())

    def test_progress_can_be_rebuilt_after_reset(self):
        run('--progress', '--yes')
        q = QuizQuestion.objects.filter(session__bootcamp=self.b).first()
        r = gamify.submit_quiz_answer(self.enr, q, _right_answer(q))
        self.assertTrue(r['correct'])

    def test_content_removes_content_and_progress(self):
        run('--content', '--yes')
        self.assertEqual(Challenge.objects.count(), 0)
        self.assertEqual(ChallengeTest.objects.count(), 0)
        self.assertEqual(QuizQuestion.objects.count(), 0)
        self.assertEqual(Concept.objects.count(), 0)
        self.assertEqual(XPEvent.objects.count(), 0)
        self.assertEqual(GameProfile.objects.count(), 0)
        self.assertTrue(Bootcamp.objects.filter(slug='js-demo').exists())
        self.assertEqual(Session.objects.filter(bootcamp=self.b).count(), 44)
        self.assertTrue(Enrollment.objects.filter(pk=self.enr.pk).exists())

    def test_bootcamp_scope_leaves_other_course(self):
        run('--content', '--bootcamp', 'js-demo', '--yes')
        self.assertEqual(Concept.objects.filter(bootcamp=self.b).count(), 0)
        self.assertTrue(Concept.objects.filter(pk=self.other_concept.pk).exists())
        self.assertEqual(XPEvent.objects.filter(enrollment=self.enr).count(), 0)
        self.assertEqual(XPEvent.objects.filter(enrollment=self.other_enr).count(), 1)

    def test_badges_recreated_with_defaults(self):
        gamify.ensure_default_badges()
        Badge.objects.create(code='custom', title='سفارشی', description='d', icon='x')
        run('--badges', '--yes')
        self.assertFalse(Badge.objects.filter(code='custom').exists())
        self.assertEqual(Badge.objects.count(), len(gamify.DEFAULT_BADGES))

    def test_badges_with_bootcamp_is_error(self):
        with self.assertRaises(CommandError):
            run('--badges', '--bootcamp', 'js-demo', '--yes')

    def test_unknown_bootcamp_is_error(self):
        with self.assertRaises(CommandError):
            run('--progress', '--bootcamp', 'nope')

    @override_settings(DEBUG=False)
    def test_refuses_when_not_debug_without_force(self):
        with self.assertRaises(CommandError):
            run('--progress', '--yes')
        self.assertTrue(XPEvent.objects.exists())

    @override_settings(DEBUG=False)
    def test_force_flag_allows_production(self):
        run('--progress', '--yes', '--i-know-this-is-production')
        self.assertEqual(XPEvent.objects.count(), 0)

    def test_seed_reset_works_after_all_reset(self):
        run('--all', '--yes')
        call_command('seed_gamify_demo', reset=True, stdout=io.StringIO())
        self.assertEqual(Challenge.objects.filter(session__bootcamp__slug="js-demo").count(), 132)
