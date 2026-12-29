"""تست دستور seed_gamify_demo (دوره‌ی نمونه برای بررسی دستی صفحه‌ی جلسه)."""
import io

from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import (
    Badge, Bootcamp, Concept, Challenge, QuizQuestion, Student, Enrollment,
    challenge_solutions, uses_comparison,
)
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
        self.assertEqual(b.sessions.count(), 44)
        self.assertEqual(Challenge.objects.filter(session__bootcamp=b).count(), 132)
        self.assertEqual(QuizQuestion.objects.filter(session__bootcamp=b).count(), 88)
        self.assertEqual(Concept.objects.filter(bootcamp=b).count(), 44)
        self.assertEqual(Badge.objects.filter(bootcamp=b).count(), 44)
        self.assertGreaterEqual(Badge.objects.filter(bootcamp__isnull=True).count(), 37)
        qtypes = set(QuizQuestion.objects.filter(session__bootcamp=b).values_list('qtype', flat=True))
        self.assertEqual(qtypes, {'fill_blank', 'order_lines', 'match_pairs', 'find_bug',
                                  'predict_output', 'true_false'})
        self.assertTrue(Enrollment.objects.filter(bootcamp=b, student__phone_number='09120000000').exists())
        self.assertIn('/panel/js-demo/sessions/1/', out)
        self.assertNotIn('✗', out)

    def test_reference_solutions_are_accepted(self):
        seed()
        for ch in Challenge.objects.filter(session__bootcamp__slug='js-demo'):
            self.assertTrue(uses_comparison(ch), ch.title)
            calls = sandbox.parse_calls(ch.sample_calls)
            solutions = challenge_solutions(ch)
            for code in solutions:
                results = sandbox.compare_with_solutions(code, solutions, calls)
                self.assertTrue(all(r['passed'] for r in results), ch.title)

    def test_starter_code_does_not_pass(self):
        seed()
        for ch in Challenge.objects.filter(session__bootcamp__slug='js-demo'):
            results = sandbox.compare_with_solutions(
                ch.starter_code, challenge_solutions(ch), sandbox.parse_calls(ch.sample_calls))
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
        seed(done=5)
        student = Student.objects.get(phone_number='09120000000')
        session = self.client.session
        session['auth_student_id'] = student.pk
        session.save()
        for number in (1, 6):
            r = self.client.get(reverse('core:session_detail', args=['js-demo', number]))
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.context['game_config']['session_open'])

        # جلسه‌ی ۱۰ پشت جلسه‌ی ۶ِ حل‌نشده قفل است و باید به اولین پیش‌نیاز برگردد.
        blocked = self.client.get(reverse('core:session_detail', args=['js-demo', 10]))
        self.assertEqual(blocked.status_code, 302)
        self.assertEqual(blocked.url, reverse('core:session_detail', args=['js-demo', 6]))

        state = self.client.get(reverse('core:game_session_state', args=['js-demo', 2])).json()
        self.assertEqual(len(state['challenges']), 3)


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
            self.assertEqual(s.challenges.count(), 3, s.number)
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

    def test_every_function_challenge_has_several_calls(self):
        seed()
        for ch in Challenge.objects.filter(session__bootcamp__slug='js-demo'):
            # مأموریت‌های خروجی‌محور (console.log) ورودی نمونه لازم ندارند
            if sandbox.defines_function(ch.solution_code) and ch.sample_calls:
                self.assertGreaterEqual(len(sandbox.parse_calls(ch.sample_calls)), 2, ch.title)
