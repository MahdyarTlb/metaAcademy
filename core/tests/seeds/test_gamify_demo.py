"""تست دستور seed_gamify_demo (دوره‌ی نمونه برای بررسی دستی صفحه‌ی جلسه)."""
import io

from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import Badge, Bootcamp, Concept, Challenge, QuizQuestion, Student, Enrollment, ChallengeTest
from core import sandbox


def seed(**kw):
    out = io.StringIO()
    call_command('seed_gamify_demo', stdout=out, **kw)
    return out.getvalue()


@override_settings(DEBUG=True)
class SeedDemoTests(TestCase):
    def test_creates_course_with_all_content(self):
        out = seed()
        b = Bootcamp.objects.get(slug='js-demo')
        self.assertTrue(b.is_gamified)
        self.assertEqual(b.sessions.count(), 10)
        self.assertEqual(Challenge.objects.filter(session__bootcamp=b).count(), 40)
        self.assertEqual(QuizQuestion.objects.filter(session__bootcamp=b).count(), 80)
        self.assertEqual(Concept.objects.filter(bootcamp=b).count(), 10)
        self.assertEqual(Badge.objects.filter(bootcamp=b).count(), 10)
        self.assertGreaterEqual(Badge.objects.filter(bootcamp__isnull=True).count(), 37)
        qtypes = set(QuizQuestion.objects.filter(session__bootcamp=b).values_list('qtype', flat=True))
        self.assertEqual(qtypes, {'fill_blank', 'order_lines', 'match_pairs', 'find_bug',
                                  'predict_output', 'true_false'})
        self.assertTrue(Enrollment.objects.filter(bootcamp=b, student__phone_number='09120000000').exists())
        self.assertIn('/panel/js-demo/sessions/6/', out)
        self.assertNotIn('✗', out)

    def test_reference_solutions_pass_their_own_tests(self):
        seed()
        for ch in Challenge.objects.filter(session__bootcamp__slug='js-demo'):
            results = sandbox.run_tests(ch.solution_code, sandbox.tests_from_models(ch.tests.all()))
            self.assertTrue(all(r['passed'] for r in results), ch.title)
            self.assertTrue(any(t.is_hidden for t in ch.tests.all()) or ch.tests.count() == 1, ch.title)

    def test_starter_code_does_not_pass(self):
        seed()
        for ch in Challenge.objects.filter(session__bootcamp__slug='js-demo'):
            results = sandbox.run_tests(ch.starter_code, sandbox.tests_from_models(ch.tests.all()))
            self.assertFalse(all(r['passed'] for r in results), ch.title)

    def test_second_run_without_reset_changes_nothing(self):
        seed()
        out = seed()
        self.assertIn('از قبل هست', out)
        self.assertEqual(Bootcamp.objects.filter(slug='js-demo').count(), 1)

    def test_reset_rebuilds_without_touching_other_data(self):
        other = Bootcamp.objects.create(title='پایتون', slug='python')
        other_student = Student.objects.create(name='x', age=20, phone_number='09121111111')
        seed()
        seed(reset=True)
        self.assertEqual(Bootcamp.objects.filter(slug='js-demo').count(), 1)
        self.assertEqual(Student.objects.filter(phone_number='09120000000').count(), 1)
        self.assertTrue(Bootcamp.objects.filter(pk=other.pk).exists())
        self.assertTrue(Student.objects.filter(pk=other_student.pk).exists())

    def test_demo_student_can_open_session_pages(self):
        seed()
        student = Student.objects.get(phone_number='09120000000')
        session = self.client.session
        session['auth_student_id'] = student.pk
        session.save()
        for number, expect_open in ((1, True), (6, True), (7, False)):
            r = self.client.get(reverse('core:session_detail', args=['js-demo', number]))
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.context['game_config']['session_open'], expect_open)

        # جلسه‌ی ۱۰ پشت جلسه‌ی ۷ِ آینده قفل است و باید به اولین پیش‌نیاز برگردد.
        blocked = self.client.get(reverse('core:session_detail', args=['js-demo', 10]))
        self.assertEqual(blocked.status_code, 302)
        self.assertEqual(blocked.url, reverse('core:session_detail', args=['js-demo', 7]))

        state = self.client.get(reverse('core:game_session_state', args=['js-demo', 2])).json()
        self.assertEqual(len(state['challenges']), 4)


class SeedSafetyTests(TestCase):
    @override_settings(DEBUG=False)
    def test_refuses_to_run_in_production(self):
        with self.assertRaises(CommandError):
            seed()
        self.assertFalse(Bootcamp.objects.filter(slug='js-demo').exists())


@override_settings(DEBUG=True)
class JsCourseContentTests(TestCase):
    """کیفیت محتوای دوره‌ی نمونه: هر جلسه مأموریت و کوییز کافی دارد و همه‌ی سوال‌ها معتبرند."""

    def test_every_session_has_enough_content(self):
        seed()
        for s in Bootcamp.objects.get(slug='js-demo').sessions.all():
            self.assertEqual(s.challenges.count(), 4, s.number)
            self.assertGreaterEqual(s.quiz_questions.count(), s.quiz_count, s.number)

    def test_all_quiz_payloads_valid(self):
        seed()
        for q in QuizQuestion.objects.filter(session__bootcamp__slug='js-demo'):
            q.full_clean()

    def test_all_six_question_types_present(self):
        seed()
        types = set(QuizQuestion.objects.filter(session__bootcamp__slug='js-demo')
                    .values_list('qtype', flat=True))
        self.assertEqual(len(types), 6)

    def test_every_challenge_has_a_hidden_test_or_single_test(self):
        seed()
        for ch in Challenge.objects.filter(session__bootcamp__slug='js-demo'):
            self.assertTrue(ch.tests.count() >= 2, ch.title)
            self.assertTrue(any(t.is_hidden for t in ch.tests.all()), ch.title)
