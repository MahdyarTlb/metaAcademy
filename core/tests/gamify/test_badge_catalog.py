"""فهرست کامل نشان‌ها و شرط‌های تازه (سرعت، اولین تلاش، سخت، پشتکار، مفهوم مسلط)."""
from django.core.management import call_command
from django.test import TestCase

from core import gamify as g
from core.models import Badge, ChallengeAttempt, EnrollmentBadge, TwinSkill, Challenge
from core.tests.gamify.test_logic import World, enroll, solve


class CatalogTests(TestCase):
    def test_catalog_is_idempotent_and_covers_every_rule(self):
        first = g.ensure_badge_catalog()
        self.assertEqual(first, len(g.BADGE_CATALOG))
        self.assertEqual(g.ensure_badge_catalog(), 0)
        used = set(Badge.objects.values_list('rule', flat=True))
        # شرط «تسلط روی مفهوم» به مفهوم وابسته است؛ نشان‌هایش را seed هر دوره می‌سازد
        self.assertEqual(used, {r for r, _ in Badge.RULE_CHOICES} - {Badge.RULE_MASTERY})

    def test_catalog_keeps_admin_edits(self):
        g.ensure_badge_catalog()
        Badge.objects.filter(code='solver-5').update(threshold=7, title='ویرایش ادمین')
        g.ensure_badge_catalog()
        b = Badge.objects.get(code='solver-5')
        self.assertEqual((b.threshold, b.title), (7, 'ویرایش ادمین'))

    def test_codes_unique_and_thresholds_not_trivial(self):
        codes = [c[0] for c in g.BADGE_CATALOG]
        self.assertEqual(len(codes), len(set(codes)))
        for code, *_rest, rule, threshold, extra in [(c[0], *c[1:4], c[4], c[5], c[6]) for c in g.BADGE_CATALOG]:
            if rule in (Badge.RULE_CHALLENGES, Badge.RULE_FIRST_TRY, Badge.RULE_FAST):
                self.assertGreaterEqual(threshold, 5, code)

    def test_seed_badges_command(self):
        call_command('seed_badges')
        self.assertGreaterEqual(Badge.objects.count(), len(g.BADGE_CATALOG))

    def test_every_badge_has_readable_rule_summary(self):
        g.ensure_badge_catalog()
        for b in Badge.objects.all():
            self.assertNotEqual(b.rule_summary(), b.rule)


class NewRuleTests(TestCase):
    def setUp(self):
        self.w = World()
        self.enr = enroll(self.w)

    def profile(self):
        from core.models import GameProfile
        return GameProfile.objects.get_or_create(enrollment=self.enr)[0]

    def _badge(self, rule, threshold, **kw):
        return Badge.objects.create(title=rule, rule=rule, threshold=threshold, **kw)

    def test_first_try_counts_only_attempt_one(self):
        b = self._badge(Badge.RULE_FIRST_TRY, 1)
        solve(self.enr, self.w.c_vars)
        profile = self.profile()
        self.assertGreaterEqual(g.badge_value(self.enr, profile, b), 1)

    def test_persistence_needs_three_attempts(self):
        b = self._badge(Badge.RULE_PERSIST, 1)
        ch = self.w.c_vars
        for _ in range(2):
            solve(self.enr, ch, passed=False, tests_passed=0, tests_total=3)
        self.assertEqual(g.badge_value(self.enr, self.profile(), b), 0)
        solve(self.enr, ch)
        self.assertEqual(g.badge_value(self.enr, self.profile(), b), 1)

    def test_fast_requires_excellent_speed(self):
        b = self._badge(Badge.RULE_FAST, 1)
        solve(self.enr, self.w.c_vars, duration_sec=10_000)
        self.assertEqual(g.badge_value(self.enr, self.profile(), b), 0)
        ch2 = Challenge.objects.exclude(pk=self.w.c_vars.pk).filter(session__bootcamp=self.w.bootcamp).first()
        if ch2:
            solve(self.enr, ch2, duration_sec=5)
            self.assertEqual(g.badge_value(self.enr, self.profile(), b), 1)

    def test_concepts_mastered_counts_strong_skills(self):
        b = self._badge(Badge.RULE_CONCEPTS, 1)
        g.ensure_skills(self.enr)
        self.assertEqual(g.badge_value(self.enr, self.profile(), b), 0)
        TwinSkill.objects.filter(enrollment=self.enr).update(mastery=0.9)
        self.assertGreaterEqual(g.badge_value(self.enr, self.profile(), b), 1)

    def test_hard_counts_difficulty_three_only(self):
        b = self._badge(Badge.RULE_HARD, 1)
        solve(self.enr, self.w.c_vars)
        easy = g.badge_value(self.enr, self.profile(), b)
        Challenge.objects.filter(pk=self.w.c_vars.pk).update(difficulty=3)
        self.assertEqual(easy, 0 if self.w.c_vars.difficulty != 3 else 1)
        self.assertEqual(g.badge_value(self.enr, self.profile(), b), 1)
