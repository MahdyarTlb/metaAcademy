"""راهنما هزینه دارد: بدون XP کافی داده نمی‌شود و هیچ اتفاقی نمی‌افتد."""
from django.db import transaction

from core import gamify as g
from core.models import ChallengeAttempt, Enrollment, GameProfile, XPEvent
from core.tests.gamify.test_views import BaseViewTest, GOOD, post_json, add_answer_test
from core.tests.gamify.test_global_level import second_course


class HintCostTests(BaseViewTest):
    def setUp(self):
        super().setUp()
        self.ch = self.w.c_funcs_easy
        ChallengeAttempt.objects.create(enrollment=self.enr, challenge=self.w.c_vars,
                                        passed=True)
        self.ch.hint = 'راهنمای مخفی'
        self.ch.save()
        add_answer_test(self.ch)
        self.url = self.u('game_challenge_hint', self.ch.id)

    def give(self, amount, enr=None):
        with transaction.atomic():
            g.award_xp(enr or self.enr, amount, 'manual')

    def attempt(self, ch, **data):
        payload = {'code': GOOD, 'duration_sec': 12}
        payload.update(data)
        return post_json(self.client, self.u('game_challenge_attempt', ch.id), payload)

    def xp(self):
        return g.student_total_xp(self.enr.student_id)

    def ask(self):
        return post_json(self.client, self.url, {})

    def assertRefused(self, r, have):
        self.assertEqual((r.status_code, r.json()['error']), (409, 'not_enough_xp'))
        body = r.json()
        self.assertEqual((body['xp'], body['needed']), (have, g.HINT_XP_COST))
        self.assertIn('XP', body['message'])
        self.assertNotIn('راهنمای مخفی', r.content.decode())

    def test_zero_xp_is_refused_and_nothing_happens(self):
        r = self.ask()
        self.assertRefused(r, 0)
        self.assertEqual(XPEvent.objects.filter(reason='hint').count(), 0)
        state = self.client.get(self.u('game_session_state', 2)).json()
        easy = next(c for c in state['challenges'] if c['id'] == self.ch.id)
        self.assertIsNone(easy['hint'])
        d = self.attempt(self.ch).json()           # حل می‌شود، ولی راهنما حساب نشده
        self.assertTrue(d['passed'])
        self.assertEqual(ChallengeAttempt.objects.get(challenge=self.ch).hints_used, 0)

    def test_less_than_cost_is_refused_and_xp_unchanged(self):
        self.give(g.HINT_XP_COST - 1)
        self.assertRefused(self.ask(), g.HINT_XP_COST - 1)
        self.assertEqual(self.xp(), g.HINT_XP_COST - 1)

    def test_exact_cost_is_accepted_and_charged_once(self):
        self.give(g.HINT_XP_COST)
        r = self.ask()
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual((d['hint'], d['charged']), ('راهنمای مخفی', g.HINT_XP_COST))
        self.assertEqual(d['profile']['xp'], 0)
        self.assertEqual(self.xp(), 0)
        ev = XPEvent.objects.get(reason='hint')
        self.assertEqual((ev.amount, ev.challenge_id), (-g.HINT_XP_COST, self.ch.id))

    def test_asking_again_is_free(self):
        self.give(30)
        self.ask()
        r = self.ask()
        self.assertEqual(r.json()['charged'], 0)
        self.assertEqual(self.xp(), 20)

    def test_new_session_does_not_charge_again(self):
        self.give(30)
        self.ask()
        s = self.client.session
        s.pop('game_hints', None)
        s.save()
        r = self.ask()
        self.assertEqual((r.status_code, r.json()['charged']), (200, 0))
        self.assertEqual(self.xp(), 20)

    def test_solved_challenge_hint_is_free_even_with_zero_xp(self):
        self.attempt(self.ch)                       # حل می‌شود و XP می‌گیرد
        XPEvent.objects.all().delete()
        GameProfile.objects.update(xp_total=0)
        r = self.ask()
        self.assertEqual((r.status_code, r.json()['charged']), (200, 0))

    def test_hint_without_text_does_not_charge(self):
        self.give(30)
        r = post_json(self.client, self.u('game_challenge_hint', self.w.c_vars.id), {})
        self.assertEqual(r.json()['error'], 'no_hint')
        self.assertEqual(self.xp(), 30)

    def test_hint_cost_exposed_in_state(self):
        state = self.client.get(self.u('game_session_state', 2)).json()
        self.assertTrue(all(c['hint_cost'] == g.HINT_XP_COST for c in state['challenges']))

    def test_reward_is_not_reduced_after_paying(self):
        self.give(30)
        self.ask()
        d = self.attempt(self.ch).json()
        self.assertEqual(d['xp_gained'], self.ch.xp)
        self.assertEqual(ChallengeAttempt.objects.get(challenge=self.ch).hints_used, 1)


class HintLevelDropTests(HintCostTests):
    """هزینه‌ی راهنما می‌تواند سطح را پایین بیاورد؛ بک‌اند سطح جدید را در profile برمی‌گرداند."""

    def test_paying_for_hint_can_drop_a_level(self):
        threshold = g.LEVEL_THRESHOLDS[2]                     # آستانه‌ی سطح ۳
        self.give(threshold)
        self.assertEqual(g.student_level(self.enr.student_id)['level'], 3)
        d = self.ask().json()
        self.assertEqual(d['profile']['xp'], threshold - g.HINT_XP_COST)
        self.assertEqual(d['profile']['level'], 2)

    def test_level_unchanged_when_still_above_threshold(self):
        self.give(g.LEVEL_THRESHOLDS[2] + g.HINT_XP_COST)
        self.assertEqual(self.ask().json()['profile']['level'], 3)


class HintAcrossCoursesTests(HintCostTests):
    """XP کل سراسری است: اول از همین دوره کم می‌شود، بعد از دوره‌های دیگر."""

    def setUp(self):
        super().setUp()
        self.enr2, _ = second_course(self.enr.student)

    def test_xp_from_other_course_can_pay(self):
        self.give(25, self.enr2)
        d = self.ask().json()
        self.assertEqual(d['charged'], g.HINT_XP_COST)
        self.assertEqual(GameProfile.objects.get(enrollment=self.enr2).xp_total, 15)

    def test_split_between_courses_current_first(self):
        self.give(4, self.enr)
        self.give(20, self.enr2)
        self.ask()
        self.assertEqual(GameProfile.objects.get(enrollment=self.enr).xp_total, 0)
        self.assertEqual(GameProfile.objects.get(enrollment=self.enr2).xp_total, 14)
        self.assertEqual(sorted(XPEvent.objects.filter(reason='hint').values_list('amount', flat=True)),
                         [-6, -4])

    def test_total_below_cost_refused_across_courses(self):
        self.give(4, self.enr)
        self.give(5, self.enr2)
        self.assertRefused(self.ask(), 9)
        self.assertEqual(self.xp(), 9)
