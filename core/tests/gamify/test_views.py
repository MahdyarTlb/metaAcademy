"""تست‌های مرحله ۳: API های JSON و صفحه‌ی جلسه."""

import json
from unittest import mock

from django.core.cache import cache
from django.db import transaction
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.test import TestCase, Client
from django.urls import reverse

from core import gamify as g
from core import views_gamify
from core.models import (
    Bootcamp,
    Enrollment,
    Challenge,
    ChallengeTest,
    QuizQuestion,
    TwinSkill,
    GameProfile,
    ChallengeAttempt,
    QuizAttempt,
)
from core.tests.gamify.test_logic import (
    World,
    mk_student,
    enroll,
    _right_answer,
    _wrong_answer,
)


def login(client, enrollment):
    session = client.session
    session["auth_student_id"] = enrollment.student_id
    session.save()


def post_json(client, url, data):
    return client.post(url, data=json.dumps(data), content_type="application/json")


GOOD = "const answer = 42;"
BAD = "const answer = 0;"


def add_answer_test(challenge, hidden=False, description="جواب ۴۲ است"):
    return ChallengeTest.objects.create(
        challenge=challenge,
        description=description,
        code="expect(answer, 42);",
        is_hidden=hidden,
    )


class BaseViewTest(TestCase):
    def setUp(self):
        cache.clear()
        self.w = World()
        self.enr = enroll(self.w)
        g.ensure_default_badges()
        login(self.client, self.enr)
        self.slug = self.w.bootcamp.slug
        add_answer_test(self.w.c_vars)  # تا مأموریت قابل تأیید روی سرور باشد

    def u(self, name, *args):
        return reverse(f"core:{name}", args=[self.slug, *args])


class AuthTests(BaseViewTest):
    def endpoints(self):
        ch = self.w.c_vars.id
        q = self.w.question("true_false").id
        return [
            ("get", self.u("game_session_state", 2)),
            ("get", self.u("game_quiz", 1)),
            ("get", self.u("game_twin")),
            ("post", self.u("game_challenge_attempt", ch)),
            ("post", self.u("game_challenge_hint", ch)),
            ("post", self.u("game_quiz_answer", q)),
        ]

    def test_unauthenticated_gets_401_json(self):
        anon = Client()
        for method, url in self.endpoints():
            with self.subTest(url=url):
                r = getattr(anon, method)(url)
                self.assertEqual(r.status_code, 401)
                self.assertEqual(r.json()["error"], "login_required")

    def test_non_gamified_bootcamp_is_404(self):
        self.w.bootcamp.is_gamified = False
        self.w.bootcamp.save()
        for method, url in self.endpoints():
            with self.subTest(url=url):
                self.assertEqual(getattr(self.client, method)(url).status_code, 404)

    def test_not_enrolled_is_403(self):
        outsider = Client()
        login(
            outsider,
            Enrollment.objects.create(
                student=mk_student(9),
                bootcamp=Bootcamp.objects.create(title="X", slug="x"),
            ),
        )
        r = outsider.get(self.u("game_twin"))
        self.assertEqual((r.status_code, r.json()["error"]), (403, "not_enrolled"))

    def test_inactive_enrollment_is_403(self):
        self.enr.is_active = False
        self.enr.save()
        r = self.client.get(self.u("game_twin"))
        self.assertEqual((r.status_code, r.json()["error"]), (403, "payment_required"))

    def test_unknown_bootcamp_slug_is_404(self):
        r = self.client.get(reverse("core:game_twin", args=["nope"]))
        self.assertEqual(r.status_code, 404)

    def test_wrong_http_method_is_405(self):
        self.assertEqual(
            self.client.post(self.u("game_session_state", 2)).status_code, 405
        )
        self.assertEqual(
            self.client.get(
                self.u("game_challenge_attempt", self.w.c_vars.id)
            ).status_code,
            405,
        )

    def test_csrf_is_enforced_on_post(self):
        strict = Client(enforce_csrf_checks=True)
        login(strict, self.enr)
        r = strict.post(
            self.u("game_challenge_attempt", self.w.c_vars.id),
            data=json.dumps({"code": BAD}),
            content_type="application/json",
        )
        self.assertEqual(r.status_code, 403)
        self.assertEqual(ChallengeAttempt.objects.count(), 0)

    def test_responses_are_not_cached(self):
        r = self.client.get(self.u("game_twin"))
        self.assertEqual(r["Cache-Control"], "no-store")


class SessionStateTests(BaseViewTest):
    def setUp(self):
        super().setUp()
        # These tests exercise session 2 itself; mark the only active mission
        # in session 1 complete so the new sequential gate does not mask them.
        ChallengeAttempt.objects.create(
            enrollment=self.enr, challenge=self.w.c_vars, passed=True
        )
        g.ensure_skills(self.enr)
        from core.models import TwinSkill

        TwinSkill.objects.filter(enrollment=self.enr, concept=self.w.vars).update(
            mastery=g.PREREQ_THRESHOLD, attempts_count=1
        )

    def test_state_content_and_no_solution_leak(self):
        self.w.c_funcs_easy.solution_code = "const add = (a, b) => a + b; // SECRET_SOLUTION_123"
        self.w.c_funcs_easy.hint = "SECRET_HINT_456"
        self.w.c_funcs_easy.save()
        ChallengeTest.objects.create(
            challenge=self.w.c_funcs_easy,
            kind="simple",
            description="جمع",
            func_name="add",
            args_json="[2, 3]",
            expected_json="5",
        )
        r = self.client.get(self.u("game_session_state", 2))
        self.assertEqual(r.status_code, 200)
        body = r.content.decode()
        self.assertNotIn("SECRET_SOLUTION_123", body)
        self.assertNotIn("SECRET_HINT_456", body)  # تا درخواست نشده، راهنما لو نمی‌ره
        data = r.json()
        self.assertEqual(
            {c["title"] for c in data["challenges"]}, {"جمع", "تابع بازگشتی", "شمارنده"}
        )
        easy = next(c for c in data["challenges"] if c["title"] == "جمع")
        self.assertTrue(easy["has_hint"])
        self.assertIsNone(easy["hint"])
        self.assertEqual(
            easy["tests"],
            [
                {
                    "description": "جمع",
                    "hidden": False,
                    "code": "expect(add(...[2, 3]), 5);",
                }
            ],
        )
        self.assertEqual(data["profile"]["xp"], 0)
        self.assertIn("quiz", data)
        self.assertEqual(data["next"]["reason"], "weakest")

    def test_hidden_test_code_never_sent(self):
        add_answer_test(self.w.c_funcs_easy, hidden=True, description="مخفی")
        ChallengeTest.objects.filter(challenge=self.w.c_funcs_easy).update(
            code="expect(SECRET_TEST_BODY, 1);"
        )
        r = self.client.get(self.u("game_session_state", 2))
        self.assertNotIn("SECRET_TEST_BODY", r.content.decode())
        easy = next(
            c for c in r.json()["challenges"] if c["id"] == self.w.c_funcs_easy.id
        )
        self.assertEqual(
            easy["tests"], [{"description": "مخفی", "hidden": True, "code": None}]
        )

    def test_future_session_is_locked(self):
        r = self.client.get(self.u("game_session_state", 3))
        self.assertEqual((r.status_code, r.json()["error"]), (403, "session_locked"))

    def test_unknown_session_is_404(self):
        self.assertEqual(
            self.client.get(self.u("game_session_state", 99)).status_code, 404
        )

    def test_inactive_challenges_hidden(self):
        self.w.c_clos.is_active = False
        self.w.c_clos.save()
        titles = {
            c["title"]
            for c in self.client.get(self.u("game_session_state", 2)).json()[
                "challenges"
            ]
        }
        self.assertNotIn("شمارنده", titles)


class HintAndAttemptTests(BaseViewTest):
    def complete_prerequisite(self):
        ChallengeAttempt.objects.create(
            enrollment=self.enr, challenge=self.w.c_vars, passed=True
        )

    def attempt(self, ch, **data):
        payload = {"code": GOOD, "duration_sec": 12}
        payload.update(data)
        return post_json(self.client, self.u("game_challenge_attempt", ch.id), payload)

    def test_successful_attempt(self):
        r = self.attempt(self.w.c_vars)
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertTrue(d["passed"] and d["first_solve"])
        self.assertEqual(d["xp_gained"], 20)
        self.assertEqual(d["profile"]["xp"], 20)
        self.assertEqual([b["code"] for b in d["new_badges"]], ["first-quest"])
        self.assertEqual(
            d["tests"],
            [
                {
                    "description": "جواب ۴۲ است",
                    "hidden": False,
                    "passed": True,
                    "message": "",
                }
            ],
        )
        att = ChallengeAttempt.objects.get()
        self.assertEqual((att.code, att.tests_passed, att.tests_total), (GOOD, 1, 1))

    def test_failed_attempt_is_decided_by_server(self):
        d = self.attempt(self.w.c_vars, code=BAD).json()
        self.assertFalse(d["passed"])
        self.assertEqual(d["xp_gained"], 0)
        self.assertEqual(
            d["tests"][0]["message"], "انتظار می\u200cرفت 42 باشد، ولی 0 شد"
        )
        att = ChallengeAttempt.objects.get()
        self.assertEqual((att.passed, att.tests_passed, att.tests_total), (False, 0, 1))

    def test_client_cannot_fake_a_pass(self):
        """DevTools: کلاینت هر مقداری بفرستد، فقط اجرای کد روی سرور حساب است."""
        for extra in [
            {"passed": True},
            {"passed": True, "tests_passed": 1, "tests_total": 1},
            {"passed": True, "tests_passed": 99, "tests_total": 0},
        ]:
            with self.subTest(extra=extra):
                d = self.attempt(self.w.c_vars, code=BAD, **extra).json()
                self.assertFalse(d["passed"])
                self.assertEqual(d["xp_gained"], 0)
        self.assertFalse(ChallengeAttempt.objects.filter(passed=True).exists())
        self.assertEqual(g.profile_summary(self.enr)["xp"], 0)

    def test_hardcoding_visible_answers_fails_hidden_tests(self):
        self.complete_prerequisite()
        ch = self.w.c_funcs_easy
        ChallengeTest.objects.create(
            challenge=ch, description="دو برابر ۲", code="expect(double(2), 4);"
        )
        ChallengeTest.objects.create(
            challenge=ch,
            description="مخفی",
            code="expect(double(5), 10);",
            is_hidden=True,
        )
        cheat = self.attempt(ch, code="const double = n => 4;").json()
        self.assertFalse(cheat["passed"])
        self.assertEqual([t["passed"] for t in cheat["tests"]], [True, False])
        self.assertEqual(cheat["tests"][1]["message"], "")  # جواب مخفی لو نمی‌رود
        honest = self.attempt(ch, code="function double(n) { return n * 2; }").json()
        self.assertTrue(honest["passed"])

    def test_no_tests_defined_cannot_be_attempted(self):
        self.complete_prerequisite()
        r = self.attempt(self.w.c_funcs_easy)
        self.assertEqual((r.status_code, r.json()["error"]), (409, "no_tests"))
        self.assertFalse(
            ChallengeAttempt.objects.filter(challenge=self.w.c_funcs_easy).exists()
        )

    def give_xp(self, amount=50):
        with transaction.atomic():
            g.award_xp(self.enr, amount, "manual")

    def test_hint_endpoint_and_server_side_penalty(self):
        self.complete_prerequisite()
        add_answer_test(self.w.c_funcs_easy)
        self.w.c_funcs_easy.hint = "یه راهنما"
        self.w.c_funcs_easy.save()
        self.give_xp()
        r = post_json(
            self.client, self.u("game_challenge_hint", self.w.c_funcs_easy.id), {}
        )
        self.assertEqual(r.json()["hint"], "یه راهنما")
        # بعد از درخواست راهنما، state هم متنش رو نشون می‌ده
        state = self.client.get(self.u("game_session_state", 2)).json()
        easy = next(c for c in state["challenges"] if c["id"] == self.w.c_funcs_easy.id)
        self.assertEqual(easy["hint"], "یه راهنما")
        # کلاینت دروغ می‌گه hints_used=0 ولی سرور ۱ راهنما می‌شمره (روی تسلط اثر دارد)
        d = self.attempt(self.w.c_funcs_easy, hints_used=0).json()
        self.assertEqual(d["xp_gained"], 30)
        self.assertEqual(
            ChallengeAttempt.objects.get(challenge=self.w.c_funcs_easy).hints_used, 1
        )

    def test_hint_counter_resets_after_first_solve(self):
        self.complete_prerequisite()
        add_answer_test(self.w.c_funcs_easy)
        self.w.c_funcs_easy.hint = "h"
        self.w.c_funcs_easy.save()
        self.give_xp()
        post_json(
            self.client, self.u("game_challenge_hint", self.w.c_funcs_easy.id), {}
        )
        self.attempt(self.w.c_funcs_easy)
        state = self.client.get(self.u("game_session_state", 2)).json()
        easy = next(c for c in state["challenges"] if c["id"] == self.w.c_funcs_easy.id)
        self.assertIsNone(easy["hint"])
        self.assertTrue(easy["solved"])

    def test_hint_requires_existing_hint(self):
        r = post_json(self.client, self.u("game_challenge_hint", self.w.c_vars.id), {})
        self.assertEqual((r.status_code, r.json()["error"]), (400, "no_hint"))

    def test_invalid_payloads_rejected(self):
        url = self.u("game_challenge_attempt", self.w.c_vars.id)
        bad = [
            {"code": 123},
            {"code": None},
            {"code": ["a"]},
            {"code": GOOD, "duration_sec": -1},
            {"code": GOOD, "duration_sec": "a"},
            {"code": GOOD, "duration_sec": 10**9},
            {"code": "x" * 20_001},
        ]
        for payload in bad:
            with self.subTest(payload=str(payload)[:60]):
                r = post_json(self.client, url, payload)
                self.assertEqual(r.status_code, 400)
        self.assertEqual(ChallengeAttempt.objects.count(), 0)

    def test_missing_code_counts_as_failed_attempt(self):
        d = post_json(
            self.client, self.u("game_challenge_attempt", self.w.c_vars.id), {}
        ).json()
        self.assertFalse(d["passed"])

    def test_malformed_bodies(self):
        url = self.u("game_challenge_attempt", self.w.c_vars.id)
        for body in ["not json", "[]", '"s"', "\xff"]:
            with self.subTest(body=body):
                r = self.client.post(url, data=body, content_type="application/json")
                self.assertEqual(
                    (r.status_code, r.json()["error"]), (400, "invalid_json")
                )
        big = self.client.post(
            url, data='{"x":"' + "a" * 100_001 + '"}', content_type="application/json"
        )
        self.assertEqual(big.status_code, 413)

    def test_other_bootcamp_and_future_challenges(self):
        self.assertEqual(self.attempt(self.w.c_future).status_code, 403)
        other = Bootcamp.objects.create(title="PY", slug="py", is_gamified=True)
        from core.models import Session, Concept
        import datetime

        s = Session.objects.create(
            bootcamp=other, number=1, title="x", date=datetime.date(2020, 1, 1)
        )
        c = Concept.objects.create(bootcamp=other, name="c", slug="c")
        foreign = Challenge.objects.create(
            session=s, concept=c, title="f", description="d"
        )
        self.assertEqual(self.attempt(foreign).status_code, 404)
        self.assertEqual(ChallengeAttempt.objects.count(), 0)

    def test_nonexistent_and_inactive_challenge(self):
        url = reverse("core:game_challenge_attempt", args=[self.slug, 99999])
        self.assertEqual(post_json(self.client, url, {"code": GOOD}).status_code, 404)
        self.w.c_vars.is_active = False
        self.w.c_vars.save()
        self.assertEqual(self.attempt(self.w.c_vars).status_code, 404)

    def test_infinite_loop_is_a_failed_attempt_not_a_hang(self):
        d = self.attempt(self.w.c_vars, code="while (true) {}").json()
        self.assertFalse(d["passed"])
        self.assertIn("طول کشید", d["tests"][0]["message"])

    def test_sandbox_unavailable_is_503_and_nothing_recorded(self):
        with mock.patch.object(views_gamify.sandbox, "SANDBOX_AVAILABLE", False):
            r = self.attempt(self.w.c_vars)
        self.assertEqual(
            (r.status_code, r.json()["error"]), (503, "sandbox_unavailable")
        )
        self.assertEqual(ChallengeAttempt.objects.count(), 0)


class RateLimitTests(BaseViewTest):
    def submit(self, client=None, code=BAD):
        return post_json(
            client or self.client,
            self.u("game_challenge_attempt", self.w.c_vars.id),
            {"code": code},
        )

    def test_limit_applies_per_student(self):
        with mock.patch.object(views_gamify, "RUN_LIMIT_PER_MINUTE", 2):
            codes = [self.submit().status_code, self.submit().status_code]
            blocked = self.submit()
        self.assertEqual(codes, [200, 200])
        self.assertEqual(
            (blocked.status_code, blocked.json()["error"]), (429, "rate_limited")
        )
        self.assertEqual(ChallengeAttempt.objects.count(), 2)  # ثبت سوم انجام نشد

    def test_other_students_are_not_affected(self):
        other = Client()
        login(other, enroll(self.w, 2))
        with mock.patch.object(views_gamify, "RUN_LIMIT_PER_MINUTE", 1):
            self.assertEqual(self.submit().status_code, 200)
            self.assertEqual(self.submit().status_code, 429)
            self.assertEqual(self.submit(other).status_code, 200)

    def test_run_endpoint_is_gone(self):
        from django.urls import NoReverseMatch

        with self.assertRaises(NoReverseMatch):
            reverse("core:game_challenge_run", args=[self.slug, self.w.c_vars.id])


class QuizViewTests(BaseViewTest):
    def setUp(self):
        super().setUp()
        for t in ["fill_blank", "order_lines", "predict_output"]:
            self.w.question(t)

    def get_quiz(self):
        return self.client.get(self.u("game_quiz", 1)).json()

    def test_quiz_returns_public_questions_only(self):
        r = self.client.get(self.u("game_quiz", 1))
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(len(data["questions"]), 2)  # quiz_count=2
        self.assertEqual(data["quiz"]["total"], 2)
        text = r.content.decode()
        for forbidden in (
            '"answers"',
            '"answer"',
            '"distractors"',
            '"bug_lines"',
            "payload",
            "explanation",
        ):
            self.assertNotIn(forbidden, text)
        self.assertTrue(all("done" in q for q in data["questions"]))

    def test_answer_flow(self):
        data = self.get_quiz()
        by_id = {q.id: q for q in QuizQuestion.objects.all()}
        first = by_id[data["questions"][0]["id"]]
        wrong = post_json(
            self.client,
            self.u("game_quiz_answer", first.id),
            {"answer": _wrong_answer(first)},
        )
        self.assertEqual(wrong.status_code, 200)
        self.assertFalse(wrong.json()["correct"])
        self.assertIsNone(wrong.json()["solution"])
        right = post_json(
            self.client,
            self.u("game_quiz_answer", first.id),
            {"answer": _right_answer(first), "duration_sec": 5},
        ).json()
        self.assertTrue(right["correct"])
        self.assertEqual(right["xp_gained"], first.xp // 2)  # تلاش دوم نصف XP
        self.assertEqual(right["quiz"]["done"], 1)
        self.assertIsNotNone(right["solution"])

    def test_completion_bonus_through_api(self):
        data = self.get_quiz()
        by_id = {q.id: q for q in QuizQuestion.objects.all()}
        last = None
        for item in data["questions"]:
            q = by_id[item["id"]]
            last = post_json(
                self.client,
                self.u("game_quiz_answer", q.id),
                {"answer": _right_answer(q)},
            ).json()
        self.assertEqual(last["bonus_xp"], g.QUIZ_BONUS_XP)
        self.assertTrue(last["quiz"]["completed"])
        self.assertIn("quiz-master", [b["code"] for b in last["new_badges"]])

    def test_invalid_answers_rejected(self):
        q = QuizQuestion.objects.get(qtype="fill_blank")
        url = self.u("game_quiz_answer", q.id)
        for payload in [
            {},
            {"answer": "x"},
            {"answer": []},
            {"answer": {"blanks": 5}},
            {"answer": {"blanks": ["a"]}, "duration_sec": "x"},
        ]:
            with self.subTest(payload=str(payload)):
                r = post_json(self.client, url, payload)
                self.assertEqual(r.status_code, 400)
        self.assertEqual(QuizAttempt.objects.count(), 0)

    def test_question_outside_todays_set_rejected(self):
        todays = {q["id"] for q in self.get_quiz()["questions"]}
        outside = QuizQuestion.objects.exclude(id__in=todays).first()
        r = post_json(
            self.client,
            self.u("game_quiz_answer", outside.id),
            {"answer": _right_answer(outside)},
        )
        self.assertEqual(r.status_code, 400)
        self.assertEqual(QuizAttempt.objects.count(), 0)

    def test_future_session_quiz_locked(self):
        self.assertEqual(self.client.get(self.u("game_quiz", 3)).status_code, 403)
        q = self.w.question("true_false", session=self.w.s3)
        r = post_json(
            self.client, self.u("game_quiz_answer", q.id), {"answer": {"value": True}}
        )
        self.assertEqual((r.status_code, r.json()["error"]), (403, "session_locked"))

    def test_other_bootcamp_question_404(self):
        other = Bootcamp.objects.create(title="PY", slug="py", is_gamified=True)
        from core.models import Session, Concept
        import datetime

        s = Session.objects.create(
            bootcamp=other, number=1, title="x", date=datetime.date(2020, 1, 1)
        )
        c = Concept.objects.create(bootcamp=other, name="c", slug="c")
        q = QuizQuestion.objects.create(
            session=s,
            concept=c,
            qtype="true_false",
            prompt="p",
            payload={"statement": "s", "answer": True},
        )
        r = post_json(
            self.client, self.u("game_quiz_answer", q.id), {"answer": {"value": True}}
        )
        self.assertEqual(r.status_code, 404)


class TwinViewTests(BaseViewTest):
    def test_new_student(self):
        d = self.client.get(self.u("game_twin")).json()
        self.assertEqual(d["profile"]["level"], 1)
        self.assertEqual({s["slug"] for s in d["skills"]}, {"vars", "funcs", "closure"})
        self.assertTrue(all(s["status"] == "new" for s in d["skills"]))
        self.assertIn("هنوز شکل نگرفته", d["insight"]["headline"])
        self.assertEqual([s["stage"] for s in d["stages"]], [1, 2, 3, 4, 5])
        self.assertTrue(d["stages"][0]["current"])
        self.assertEqual(len(d["badges"]), len(g.DEFAULT_BADGES))
        self.assertFalse(any(b["earned"] for b in d["badges"]))

    def test_after_progress(self):
        post_json(
            self.client,
            self.u("game_challenge_attempt", self.w.c_vars.id),
            {"code": GOOD},
        )
        d = self.client.get(self.u("game_twin")).json()
        vars_skill = next(s for s in d["skills"] if s["slug"] == "vars")
        self.assertEqual(vars_skill["attempts"], 1)
        self.assertGreater(vars_skill["percent"], 0)
        self.assertEqual(d["profile"]["xp"], 20)
        self.assertTrue(
            next(b for b in d["badges"] if b["code"] == "first-quest")["earned"]
        )

    def test_students_are_isolated(self):
        other_enr = enroll(self.w, 2)
        other = Client()
        login(other, other_enr)
        post_json(
            self.client,
            self.u("game_challenge_attempt", self.w.c_vars.id),
            {"code": GOOD},
        )
        d = other.get(self.u("game_twin")).json()
        self.assertEqual(d["profile"]["xp"], 0)
        self.assertTrue(all(s["attempts"] == 0 for s in d["skills"]))


class SessionPageTests(BaseViewTest):
    def setUp(self):
        super().setUp()
        # Session 2 page behavior is tested independently of session 1 gating.
        for challenge in (
            self.w.c_vars,
            self.w.c_funcs_easy,
            self.w.c_funcs_hard,
            self.w.c_clos,
        ):
            ChallengeAttempt.objects.create(
                enrollment=self.enr, challenge=challenge, passed=True
            )

    def test_page_renders_with_game_config(self):
        r = self.client.get(reverse("core:session_detail", args=[self.slug, 2]))
        self.assertEqual(r.status_code, 200)
        cfg = r.context["game_config"]
        self.assertTrue(r.context["game_enabled"] and cfg["enabled"])
        self.assertTrue(cfg["session_open"])
        self.assertEqual(cfg["challenges_count"], 3)
        self.assertEqual(cfg["quiz_count"], 0)  # سوالی در جلسه نیست
        self.assertEqual(cfg["urls"]["state"], self.u("game_session_state", 2))
        self.assertEqual(
            cfg["urls"]["attempt"], f"/panel/{self.slug}/challenges/{{id}}/attempt/"
        )
        self.assertNotIn("run", cfg["urls"])
        self.assertIn("js/gamify-runner.js", cfg["assets"]["runner"])
        self.assertTrue(
            cfg["assets"]["editor"].endswith("js/vendor/codemirror-js.bundle.js")
        )
        self.assertEqual(
            cfg["urls"]["answer"], f"/panel/{self.slug}/quiz/{{id}}/answer/"
        )
        for url in cfg["urls"].values():
            self.assertNotIn("987654321", url)

    def test_upcoming_session_flagged_closed(self):
        r = self.client.get(reverse("core:session_detail", args=[self.slug, 3]))
        self.assertFalse(r.context["game_config"]["session_open"])

    def test_non_gamified_course_unchanged(self):
        self.w.bootcamp.is_gamified = False
        self.w.bootcamp.save()
        r = self.client.get(reverse("core:session_detail", args=[self.slug, 2]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["game_config"], {"enabled": False})
        self.assertFalse(r.context["game_enabled"])

    def test_anonymous_is_redirected_to_login(self):
        r = Client().get(reverse("core:session_detail", args=[self.slug, 2]))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r["Location"])

    def test_existing_url_names_still_resolve(self):
        for name, args in [
            ("session_detail", [self.slug, 1]),
            ("bootcamp_panel", [self.slug]),
            ("dashboard", []),
        ]:
            reverse(f"core:{name}", args=args)


class SequentialSessionGateTests(BaseViewTest):
    def test_next_session_is_blocked_until_previous_missions_are_solved(self):
        response = self.client.get(self.u("game_session_state", 2))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"], "session_prerequisite")
        self.assertEqual(response.json()["required_session"], 1)

    def test_session_page_redirects_to_first_incomplete_session(self):
        response = self.client.get(reverse("core:session_detail", args=[self.slug, 2]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.url, reverse("core:session_detail", args=[self.slug, 1])
        )

    def test_direct_mission_and_quiz_endpoints_cannot_bypass_gate(self):
        mission_response = post_json(
            self.client,
            self.u("game_challenge_attempt", self.w.c_funcs_easy.id),
            {"code": GOOD},
        )
        self.assertEqual(
            (mission_response.status_code, mission_response.json()["error"]),
            (403, "session_prerequisite"),
        )

        question = self.w.question("true_false", session=self.w.s2)
        quiz_response = post_json(
            self.client,
            self.u("game_quiz_answer", question.id),
            {"answer": {"value": True}},
        )
        self.assertEqual(
            (quiz_response.status_code, quiz_response.json()["error"]),
            (403, "session_prerequisite"),
        )

    def test_quiz_and_missions_both_required(self):
        # Finish the previous session's mission, but leave its quiz unfinished.
        ChallengeAttempt.objects.create(
            enrollment=self.enr, challenge=self.w.c_vars, passed=True
        )
        question = self.w.question("true_false", session=self.w.s1)
        self.w.s1.quiz_count = 1
        self.w.s1.save(update_fields=["quiz_count"])
        response = self.client.get(self.u("game_session_state", 2))
        self.assertEqual(
            (response.status_code, response.json()["error"]),
            (403, "session_prerequisite"),
        )

        QuizAttempt.objects.create(enrollment=self.enr, question=question, correct=True)
        response = self.client.get(self.u("game_session_state", 2))
        self.assertEqual(response.status_code, 200)

    def test_every_active_mission_must_be_solved(self):
        ChallengeAttempt.objects.create(
            enrollment=self.enr, challenge=self.w.c_vars, passed=True
        )
        second = Challenge.objects.create(
            session=self.w.s1, concept=self.w.vars, title="مأموریت دوم", description="d"
        )
        response = self.client.get(self.u("game_session_state", 2))
        self.assertEqual(
            (response.status_code, response.json()["error"]),
            (403, "session_prerequisite"),
        )
        ChallengeAttempt.objects.create(
            enrollment=self.enr, challenge=second, passed=True
        )
        self.assertEqual(
            self.client.get(self.u("game_session_state", 2)).status_code, 200
        )


class QuizThrottleAndQueryTests(BaseViewTest):
    def setUp(self):
        super().setUp()
        ChallengeAttempt.objects.create(
            enrollment=self.enr, challenge=self.w.c_vars, passed=True
        )
        self.q = self.w.question("true_false")
        QuizAttempt.objects.create(enrollment=self.enr, question=self.q, correct=True)

    def answer(self, value=False):
        return post_json(
            self.client,
            self.u("game_quiz_answer", self.q.id),
            {"answer": {"value": value}},
        )

    def test_quiz_answers_are_throttled_per_student(self):
        with mock.patch.object(views_gamify, "QUIZ_LIMIT_PER_MINUTE", 2):
            first, second, blocked = self.answer(), self.answer(), self.answer()
        self.assertEqual([first.status_code, second.status_code], [200, 200])
        self.assertEqual(
            (blocked.status_code, blocked.json()["error"]), (429, "rate_limited")
        )

    def test_quiz_throttle_is_separate_from_code_runs(self):
        with mock.patch.object(
            views_gamify, "RUN_LIMIT_PER_MINUTE", 1
        ), mock.patch.object(views_gamify, "QUIZ_LIMIT_PER_MINUTE", 5):
            post_json(
                self.client,
                self.u("game_challenge_attempt", self.w.c_vars.id),
                {"code": BAD},
            )
            self.assertEqual(self.answer().status_code, 200)

    def test_limit_values_are_ten_per_minute(self):
        self.assertEqual(views_gamify.RUN_LIMIT_PER_MINUTE, 10)
        self.assertEqual(views_gamify.QUIZ_LIMIT_PER_MINUTE, 10)

    def test_blocked_response_tells_how_long_to_wait(self):
        with mock.patch.object(views_gamify, "QUIZ_LIMIT_PER_MINUTE", 1):
            self.answer()
            blocked = self.answer().json()
        self.assertEqual(blocked["error"], "rate_limited")
        self.assertEqual(blocked["limit"], 1)
        self.assertTrue(1 <= blocked["retry_after"] <= 60)
        from core.templatetags.persian import to_fa_digits

        self.assertIn(to_fa_digits(str(blocked["retry_after"])), blocked["message"])

    def test_read_endpoints_use_bounded_queries(self):
        # شمارنده‌ها حد بالاست تا N+1 جدید جلوی چشم باشد
        for name, args, limit in (
            # جلسه‌ی ۲ یک جلسه‌ی قبلی دارد و قفل ترتیبی جلسه‌ها حدود ۵ کوئری اضافه می‌کند
            ("game_session_state", (2,), 32),
            ("game_quiz", (1,), 27),
            ("game_twin", (), 27),
        ):
            with self.subTest(name):
                with CaptureQueriesContext(connection) as ctx:
                    self.assertEqual(
                        self.client.get(self.u(name, *args)).status_code, 200
                    )
                self.assertLessEqual(
                    len(ctx), limit, [q["sql"][:80] for q in ctx.captured_queries]
                )


class QuizAnswerLockTests(BaseViewTest):
    """Regression: the lock call in GameQuizAnswerView once had no arguments and returned a 500."""

    def _open_question(self):
        import datetime
        from django.utils import timezone
        from core.models import Session

        q = self.w.question("true_false")
        Session.objects.filter(pk=q.session_id).update(
            date=timezone.localdate() - datetime.timedelta(days=1)
        )
        return q

    def test_blocked_by_previous_session_returns_403(self):
        from unittest import mock
        from core import gamify as g
        from core.models import Session

        q = self._open_question()
        blocker = (
            Session.objects.filter(bootcamp=self.w.bootcamp).order_by("number").first()
        )
        # autospec makes the mock reject a call with the wrong arguments (the old bug)
        with mock.patch.object(
            g,
            "first_incomplete_prerequisite_session",
            autospec=True,
            return_value=blocker,
        ) as lock:
            r = self.client.post(
                self.u("game_quiz_answer", q.id),
                data="{}",
                content_type="application/json",
            )
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "session_prerequisite")
        args = lock.call_args.args
        self.assertEqual(args[0].pk, self.enr.pk)
        self.assertEqual(args[1].pk, q.session_id)

    def test_lock_check_runs_with_real_function(self):
        q = self._open_question()
        r = self.client.post(
            self.u("game_quiz_answer", q.id), data="{}", content_type="application/json"
        )
        self.assertIn(r.status_code, (400, 403))  # never a 500
