"""سطح سراسری: XP همه‌ی دوره‌های بازی‌وار جمع می‌شود و سطح یکی است."""
import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core import gamify as g
from core.models import Bootcamp, Concept, Enrollment, Session, Student, Challenge
from core.tests.gamify.test_logic import World, enroll, mk_student, solve


def second_course(student):
    b = Bootcamp.objects.create(title='پایتون', slug='py', is_gamified=True)
    s = Session.objects.create(bootcamp=b, number=1, title='پایه',
                               date=timezone.localdate() - datetime.timedelta(days=1))
    concept = Concept.objects.create(bootcamp=b, name='حلقه', slug='loop')
    ch = Challenge.objects.create(session=s, concept=concept, title='حلقه', description='d',
                                  difficulty=1, xp=80)
    return Enrollment.objects.create(student=student, bootcamp=b), ch


class GlobalLevelTests(TestCase):
    def setUp(self):
        self.w = World()
        self.enr1 = enroll(self.w)
        self.enr2, self.ch2 = second_course(self.enr1.student)

    def test_xp_from_two_courses_adds_up(self):
        solve(self.enr1, self.w.c_vars)      # 20 XP
        solve(self.enr2, self.ch2)           # 80 XP
        total = g.student_total_xp(self.enr1.student_id)
        self.assertEqual(total, 100)
        self.assertEqual(g.student_level(self.enr1.student_id)['level'], 2)

    def test_both_courses_show_same_level(self):
        solve(self.enr1, self.w.c_vars)
        solve(self.enr2, self.ch2)
        a = g.profile_summary(self.enr1)
        b = g.profile_summary(self.enr2)
        for key in ('level', 'xp', 'title', 'stage', 'percent', 'next_level_xp'):
            self.assertEqual(a[key], b[key], key)
        self.assertEqual(a['level'], 2)

    def test_course_xp_is_per_course(self):
        solve(self.enr1, self.w.c_vars)
        solve(self.enr2, self.ch2)
        self.assertEqual(g.profile_summary(self.enr1)['course_xp'], 20)
        self.assertEqual(g.profile_summary(self.enr2)['course_xp'], 80)

    def test_other_student_not_counted(self):
        other = enroll(self.w, n=2)
        solve(other, self.w.c_vars)
        solve(self.enr1, self.w.c_vars)
        self.assertEqual(g.student_total_xp(self.enr1.student_id), 20)

    def test_levelup_is_reported_when_other_course_pushes_over_threshold(self):
        solve(self.enr1, self.w.c_vars)                      # 20
        before = g.profile_summary(self.enr1)['level']
        result = solve(self.enr2, self.ch2)                  # +80 → 100
        self.assertEqual(before, 1)
        self.assertEqual(result['profile']['level'], 2)

    def test_new_student_without_xp_is_level_one(self):
        self.assertEqual(g.student_level(self.enr1.student_id)['level'], 1)


class DashboardLevelTests(TestCase):
    def setUp(self):
        self.w = World()
        self.enr = enroll(self.w)

    def _get(self):
        s = self.client.session
        s['auth_student_id'] = self.enr.student_id
        s.save()
        return self.client.get(reverse('core:dashboard'))

    def test_dashboard_shows_global_level(self):
        solve(self.enr, self.w.c_vars)
        r = self._get()
        self.assertContains(r, 'data-testid="global-level"')
        self.assertContains(r, 'مشترک')
        self.assertEqual(r.context['game_level']['level'], 1)

    def test_dashboard_shows_creature_not_number(self):
        r = self._get()
        html = r.content.decode()
        self.assertContains(r, 'class="gm-avatar dash-level-avatar"')
        self.assertIn('🧭', html)
        self.assertContains(r, 'js/gamify-icons.js')
        self.assertNotContains(r, 'dash-level-badge')

    def test_dashboard_creature_follows_stage(self):
        for _ in range(3):
            pass
        from core.models import GameProfile
        GameProfile.objects.create(enrollment=self.enr, xp_total=1500)   # سطح ۹ → ابزار
        self.assertIn('🛠', self._get().content.decode().split('dash-level-avatar')[1][:80])

    def test_dashboard_hides_level_without_gamified_course(self):
        Bootcamp.objects.update(is_gamified=False)
        r = self._get()
        self.assertNotContains(r, 'data-testid="global-level"')
        self.assertIsNone(r.context['game_level'])

    def test_dashboard_ignores_inactive_enrollment(self):
        Enrollment.objects.update(is_active=False)
        self.assertIsNone(self._get().context['game_level'])
