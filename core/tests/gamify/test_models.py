"""تست‌های مرحله ۱: مدل‌ها، اعتبارسنجی سوال‌ها و ادمین گیمیفیکیشن."""
import datetime

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from core.models import (
    Bootcamp, Session, Student, Enrollment, Concept, Challenge, ChallengeTest,
    QuizQuestion, TwinSkill, GameProfile, Badge, EnrollmentBadge,
)
from core.quiz_schemas import EXAMPLES, validate_quiz_payload, QUIZ_TYPE_CHOICES


def make_world():
    bootcamp = Bootcamp.objects.create(title='JavaScript', slug='js', is_gamified=True)
    other = Bootcamp.objects.create(title='Python', slug='py')
    session = Session.objects.create(
        bootcamp=bootcamp, number=4, title='توابع', date=datetime.date(2026, 1, 1))
    concept = Concept.objects.create(bootcamp=bootcamp, name='Closure', slug='closure')
    foreign = Concept.objects.create(bootcamp=other, name='Loops', slug='loops')
    return bootcamp, session, concept, foreign


class QuizSchemaTests(TestCase):
    def test_all_examples_are_valid(self):
        for qtype, _ in QUIZ_TYPE_CHOICES:
            validate_quiz_payload(qtype, EXAMPLES[qtype])

    def test_every_type_has_example(self):
        self.assertEqual({t for t, _ in QUIZ_TYPE_CHOICES}, set(EXAMPLES))

    def test_invalid_payloads(self):
        bad = [
            ('fill_blank', {'template': 'a ___ b ___', 'answers': ['x'], 'options': ['x', 'y']}),
            ('fill_blank', {'template': 'a ___', 'answers': ['x'], 'options': ['y', 'z']}),
            ('order_lines', {'lines': ['only one']}),
            ('match_pairs', {'pairs': [['a', 'b'], ['a', 'c']]}),
            ('match_pairs', {'pairs': [['a', 'b']]}),
            ('find_bug', {'code_lines': ['a', 'b'], 'bug_lines': [3]}),
            ('find_bug', {'code_lines': ['a', 'b'], 'bug_lines': []}),
            ('predict_output', {'code': 'x', 'options': ['1', '2'], 'answer': 2}),
            ('predict_output', {'code': 'x', 'options': ['1', '2'], 'answer': True}),
            ('true_false', {'statement': 's', 'answer': 'yes'}),
            ('nonexistent', {}),
            ('true_false', []),
        ]
        for qtype, payload in bad:
            with self.subTest(qtype=qtype, payload=payload):
                with self.assertRaises(ValidationError):
                    validate_quiz_payload(qtype, payload)

    def test_fill_blank_allows_duplicate_answers_only_if_in_options_twice(self):
        validate_quiz_payload('fill_blank', {
            'template': '___ ___', 'answers': ['x', 'x'], 'options': ['x', 'x', 'y']})
        with self.assertRaises(ValidationError):
            validate_quiz_payload('fill_blank', {
                'template': '___ ___', 'answers': ['x', 'x'], 'options': ['x', 'y']})


class ModelTests(TestCase):
    def setUp(self):
        self.bootcamp, self.session, self.concept, self.foreign = make_world()

    def test_defaults(self):
        self.assertEqual(self.session.quiz_count, 3)
        self.assertFalse(Bootcamp.objects.get(slug='py').is_gamified)
        self.assertTrue(self.bootcamp.is_gamified)

    def test_challenge_concept_must_match_bootcamp(self):
        c = Challenge(session=self.session, concept=self.foreign, title='t', description='d')
        with self.assertRaises(ValidationError):
            c.full_clean()
        c.concept = self.concept
        c.full_clean()

    def test_quiz_question_clean(self):
        q = QuizQuestion(session=self.session, concept=self.concept, qtype='true_false',
                         prompt='p', payload={'statement': 's', 'answer': True})
        q.full_clean()
        q.payload = {'statement': 's', 'answer': 'نه'}
        with self.assertRaises(ValidationError):
            q.full_clean()

    def test_challenge_test_simple_builds_js(self):
        t = ChallengeTest(kind='simple', description='sum', func_name='sum',
                          args_json='[2, 3]', expected_json='5')
        t.clean()
        self.assertEqual(t.build_js(), 'expect(sum(...[2, 3]), 5);')
        t.expected_json = '"ab"'
        self.assertEqual(t.build_js(), 'expect(sum(...[2, 3]), "ab");')

    def test_challenge_test_validation(self):
        bad = [
            dict(kind='simple', func_name='1bad', args_json='[]', expected_json='1'),
            dict(kind='simple', func_name='f', args_json='{', expected_json='1'),
            dict(kind='simple', func_name='f', args_json='a b', expected_json='1'),
            dict(kind='simple', func_name='f', args_json='[]', expected_json='nope', value_type='json'),
            dict(kind='code', code='   '),
        ]
        for kwargs in bad:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValidationError):
                    ChallengeTest(description='d', **kwargs).clean()

    def test_challenge_test_code_kind_returns_code(self):
        t = ChallengeTest(kind='code', description='d', code='expect(1, 1);')
        t.clean()
        self.assertEqual(t.build_js(), 'expect(1, 1);')

    def test_twinskill_unique_per_enrollment_concept(self):
        student = Student.objects.create(name='علی', age=20, phone_number='09120000000')
        enr = Enrollment.objects.create(student=student, bootcamp=self.bootcamp)
        TwinSkill.objects.create(enrollment=enr, concept=self.concept)
        with self.assertRaises(IntegrityError), transaction.atomic():
            TwinSkill.objects.create(enrollment=enr, concept=self.concept)

    def test_badge_unique_and_gameprofile_one_to_one(self):
        student = Student.objects.create(name='علی', age=20, phone_number='09120000000')
        enr = Enrollment.objects.create(student=student, bootcamp=self.bootcamp)
        badge = Badge.objects.create(code='first', title='اولین')
        EnrollmentBadge.objects.create(enrollment=enr, badge=badge)
        with self.assertRaises(IntegrityError), transaction.atomic():
            EnrollmentBadge.objects.create(enrollment=enr, badge=badge)
        GameProfile.objects.create(enrollment=enr)
        self.assertEqual(enr.game_profile.xp_total, 0)

    def test_prerequisites(self):
        other = Concept.objects.create(bootcamp=self.bootcamp, name='Functions', slug='functions')
        self.concept.prerequisites.add(other)
        self.assertIn(other, self.concept.prerequisites.all())
        self.assertIn(self.concept, other.unlocks.all())


class AdminSmokeTests(TestCase):
    """همه‌ی صفحه‌های ادمین جدید بدون خطا باز بشن."""

    def setUp(self):
        self.bootcamp, self.session, self.concept, _ = make_world()
        self.ch = Challenge.objects.create(
            session=self.session, concept=self.concept, title='شمارنده', description='d')
        ChallengeTest.objects.create(challenge=self.ch, description='t', code='expect(1,1);')
        self.q = QuizQuestion.objects.create(
            session=self.session, concept=self.concept, qtype='true_false',
            prompt='p', payload=EXAMPLES['true_false'])
        User.objects.create_superuser('root', 'r@example.com', 'pw')
        self.client.login(username='root', password='pw')

    def test_changelists_and_forms(self):
        names = ['concept', 'challenge', 'quizquestion', 'badge', 'challengeattempt',
                 'quizattempt', 'twinskill', 'gameprofile', 'xpevent', 'enrollmentbadge']
        for name in names:
            with self.subTest(page=f'{name} changelist'):
                r = self.client.get(reverse(f'admin:core_{name}_changelist'))
                self.assertEqual(r.status_code, 200)
        for name in ['concept', 'challenge', 'quizquestion', 'badge']:
            with self.subTest(page=f'{name} add'):
                r = self.client.get(reverse(f'admin:core_{name}_add'))
                self.assertEqual(r.status_code, 200)

    def test_change_pages(self):
        pages = [
            reverse('admin:core_challenge_change', args=[self.ch.pk]),
            reverse('admin:core_quizquestion_change', args=[self.q.pk]),
            reverse('admin:core_session_change', args=[self.session.pk]),
            reverse('admin:core_bootcamp_change', args=[self.bootcamp.pk]),
            reverse('admin:core_concept_change', args=[self.concept.pk]),
        ]
        for url in pages:
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 200)

    def test_session_page_has_quick_links_and_quiz_count(self):
        r = self.client.get(reverse('admin:core_session_change', args=[self.session.pk]))
        self.assertContains(r, 'quiz_count')
        self.assertContains(r, f'?session={self.session.pk}')

    def test_add_prefill_from_query(self):
        r = self.client.get(reverse('admin:core_quizquestion_add') + f'?session={self.session.pk}')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'fill_blank')   # مثال اولیه‌ی payload

    def test_save_quiz_with_bad_payload_is_rejected(self):
        url = reverse('admin:core_quizquestion_add')
        r = self.client.post(url, {
            'session': self.session.pk, 'concept': self.concept.pk,
            'qtype': 'predict_output', 'prompt': 'p', 'difficulty': 1, 'xp': 20,
            'is_active': 'on', 'payload': '{"code": "x", "options": ["a","b"], "answer": 9}',
            'explanation': '',
        })
        self.assertEqual(r.status_code, 200)               # برگشت به فرم با خطا
        self.assertEqual(QuizQuestion.objects.count(), 1)  # چیزی ذخیره نشده

    def test_save_valid_quiz_via_admin(self):
        url = reverse('admin:core_quizquestion_add')
        r = self.client.post(url, {
            'session': self.session.pk, 'concept': self.concept.pk,
            'qtype': 'predict_output', 'prompt': 'خروجی؟', 'difficulty': 1, 'xp': 20,
            'is_active': 'on', 'payload': '{"code": "x", "options": ["a","b"], "answer": 1}',
            'explanation': '',
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(QuizQuestion.objects.count(), 2)
