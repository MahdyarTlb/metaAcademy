"""نشان‌ها از ادمین تعریف می‌شوند: هر نشان یک قاعده + مقدار دارد."""
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction
from django.test import TestCase
from django.urls import reverse

from core import gamify as g
from core import quiz_schemas as qs
from core.models import Badge, Bootcamp, Concept, EnrollmentBadge, TwinSkill
from core.tests.gamify.test_logic import World, enroll, solve, _right_answer
from core.tests.gamify.test_global_level import second_course


def mk(rule, threshold, **kw):
    return Badge.objects.create(title=f'{rule}-{threshold}', rule=rule, threshold=threshold, **kw)


def earned(enr):
    return set(EnrollmentBadge.objects.filter(enrollment=enr).values_list('badge__title', flat=True))


class RuleTests(TestCase):
    def setUp(self):
        self.w = World()
        self.enr = enroll(self.w)

    def test_new_badge_without_code_is_awarded(self):
        b = mk(Badge.RULE_CHALLENGES, 1)
        self.assertTrue(b.code.startswith('badge-'))
        solve(self.enr, self.w.c_vars)
        self.assertIn(b.title, earned(self.enr))

    def test_threshold_is_respected(self):
        b = mk(Badge.RULE_CHALLENGES, 2)
        solve(self.enr, self.w.c_vars)
        self.assertNotIn(b.title, earned(self.enr))
        solve(self.enr, self.w.c_funcs_easy)
        self.assertIn(b.title, earned(self.enr))

    def test_same_challenge_twice_counts_once(self):
        b = mk(Badge.RULE_CHALLENGES, 2)
        solve(self.enr, self.w.c_vars)
        solve(self.enr, self.w.c_vars)
        self.assertNotIn(b.title, earned(self.enr))

    def test_no_hint_rule(self):
        b = mk(Badge.RULE_NO_HINT, 1)
        solve(self.enr, self.w.c_vars, hints_used=1)
        self.assertNotIn(b.title, earned(self.enr))
        solve(self.enr, self.w.c_funcs_easy)
        self.assertIn(b.title, earned(self.enr))

    def test_streak_rule(self):
        b = mk(Badge.RULE_STREAK, 1)
        solve(self.enr, self.w.c_vars)
        self.assertIn(b.title, earned(self.enr))

    def test_total_xp_and_level_rules_are_global(self):
        xp = mk(Badge.RULE_TOTAL_XP, 100)
        lvl = mk(Badge.RULE_LEVEL, 2)
        enr2, ch2 = second_course(self.enr.student)
        solve(self.enr, self.w.c_vars)                    # 20 XP
        self.assertEqual(earned(self.enr), set())
        solve(enr2, ch2)                                  # +80 → 100 (سطح ۲)
        self.assertEqual(earned(enr2), {xp.title, lvl.title})

    def test_quiz_correct_with_and_without_type(self):
        anyq = mk(Badge.RULE_QUIZ_CORRECT, 1)
        bug = mk(Badge.RULE_QUIZ_CORRECT, 1, qtype=qs.FIND_BUG)
        tf = self.w.question('true_false')
        with transaction.atomic():
            g.submit_quiz_answer(self.enr, tf, _right_answer(tf))
        self.assertEqual(earned(self.enr), {anyq.title})
        bq = self.w.question('find_bug')
        with transaction.atomic():
            g.submit_quiz_answer(self.enr, bq, _right_answer(bq))
        self.assertEqual(earned(self.enr), {anyq.title, bug.title})

    def test_mastery_rule(self):
        concept = self.w.c_vars.concept
        b = mk(Badge.RULE_MASTERY, 10, concept=concept)
        solve(self.enr, self.w.c_vars)
        skill = TwinSkill.objects.get(enrollment=self.enr, concept=concept)
        self.assertGreaterEqual(round(skill.mastery * 100), 10)
        self.assertIn(b.title, earned(self.enr))

    def test_mastery_badge_without_concept_is_never_awarded(self):
        b = mk(Badge.RULE_MASTERY, 1)
        solve(self.enr, self.w.c_vars)
        self.assertNotIn(b.title, earned(self.enr))

    def test_inactive_badge_not_awarded(self):
        b = mk(Badge.RULE_CHALLENGES, 1, is_active=False)
        solve(self.enr, self.w.c_vars)
        self.assertNotIn(b.title, earned(self.enr))

    def test_not_awarded_twice(self):
        mk(Badge.RULE_CHALLENGES, 1)
        solve(self.enr, self.w.c_vars)
        solve(self.enr, self.w.c_funcs_easy)
        self.assertEqual(EnrollmentBadge.objects.filter(enrollment=self.enr).count(), 1)


class ScopeTests(TestCase):
    def setUp(self):
        self.w = World()
        self.enr = enroll(self.w)
        self.enr2, self.ch2 = second_course(self.enr.student)

    def test_bootcamp_scoped_badge_only_for_that_course(self):
        b = mk(Badge.RULE_CHALLENGES, 1, bootcamp=self.enr2.bootcamp)
        solve(self.enr, self.w.c_vars)
        self.assertNotIn(b.title, earned(self.enr))
        solve(self.enr2, self.ch2)
        self.assertIn(b.title, earned(self.enr2))

    def test_badges_state_lists_only_applicable_badges(self):
        mk(Badge.RULE_CHALLENGES, 1, bootcamp=self.enr2.bootcamp)
        g.ensure_default_badges()
        codes1 = {b['code'] for b in g.badges_state(self.enr)}
        codes2 = {b['code'] for b in g.badges_state(self.enr2)}
        self.assertEqual(len(codes2) - len(codes1), 1)

    def test_mastery_concept_from_other_course_is_not_awarded(self):
        other_concept = Concept.objects.get(bootcamp=self.enr2.bootcamp)
        b = mk(Badge.RULE_MASTERY, 1, concept=other_concept)
        solve(self.enr, self.w.c_vars)
        self.assertNotIn(b.title, earned(self.enr))


class DefaultsAndValidationTests(TestCase):
    def test_default_badges_have_rules(self):
        g.ensure_default_badges()
        rules = {b.code: (b.rule, b.threshold, b.qtype) for b in Badge.objects.all()}
        self.assertEqual(rules['first-quest'], ('challenges_solved', 1, ''))
        self.assertEqual(rules['streak-5'], ('streak', 5, ''))
        self.assertEqual(rules['no-hint-5'], ('challenges_no_hint', 5, ''))
        self.assertEqual(rules['bug-hunter'], ('quiz_correct', 5, qs.FIND_BUG))
        self.assertEqual(rules['quiz-master'], ('quiz_completed', 1, ''))

    def test_validation(self):
        with self.assertRaises(ValidationError):
            Badge(title='x', rule='mastery', threshold=50).full_clean()          # بدون مفهوم
        with self.assertRaises(ValidationError):
            Badge(title='x', rule='streak', threshold=3, qtype=qs.FIND_BUG).full_clean()
        with self.assertRaises(ValidationError):
            Badge(title='x', rule='streak', threshold=0).full_clean()
        Badge(title='x', rule='streak', threshold=3).full_clean()

    def test_rule_summary_is_readable(self):
        b = Badge(title='x', rule='quiz_correct', threshold=5, qtype=qs.FIND_BUG)
        self.assertIn('5', b.rule_summary())
        self.assertIn('کوییز', b.rule_summary())


class AdminTests(TestCase):
    def setUp(self):
        User.objects.create_superuser('root', 'r@x.ir', 'pw')
        self.client.login(username='root', password='pw')

    def test_changelist_and_add_page(self):
        g.ensure_default_badges()
        r = self.client.get(reverse('admin:core_badge_changelist'))
        self.assertContains(r, 'حل 1 مأموریت')
        r = self.client.get(reverse('admin:core_badge_add'))
        self.assertContains(r, 'شرط دریافت')
        self.assertContains(r, 'admin-badge-rule.js')

    def test_admin_can_create_badge_without_code(self):
        r = self.client.post(reverse('admin:core_badge_add'), {
            'title': 'ده مأموریت', 'description': 'd', 'icon': '🏆', 'order': 9, 'is_active': 'on',
            'rule': 'challenges_solved', 'threshold': 10, 'qtype': '', 'code': ''})
        self.assertEqual(r.status_code, 302)
        b = Badge.objects.get(title='ده مأموریت')
        self.assertTrue(b.code)
        self.assertEqual((b.rule, b.threshold), ('challenges_solved', 10))

    def test_admin_rejects_mastery_without_concept(self):
        r = self.client.post(reverse('admin:core_badge_add'), {
            'title': 'تسلط', 'icon': '🎯', 'order': 1, 'rule': 'mastery', 'threshold': 80,
            'qtype': '', 'code': ''})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'مفهوم را انتخاب کن')
        self.assertEqual(Badge.objects.count(), 0)
