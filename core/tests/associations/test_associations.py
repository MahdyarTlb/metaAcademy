"""انجمن‌ها — مرحله ۱: مدل، اختصاص کد تخفیف یکتا (دوره/وبینار) و ادمین."""

import datetime
import io
import itertools
import shutil
import tempfile
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db import connection
from django.db.models import Count, ProtectedError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.contrib.messages import get_messages
from django.test import Client, override_settings
from django.test import TestCase as DjangoTestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from core import association_stats, discounts
from core.seeds import community_demo as cd
from core.templatetags.association_ui import hue, monogram
from core.templatetags.persian import fa_date
from core.views_association import COMING_SOON_MESSAGE, get_features
from core.templatetags.persian import price_fa
from core.seeds.association_demo import DEMO_CODES, DEMO_NAMES
from core.models import (
    Association,
    DiscountCode,
    DiscountRedemption,
    Enrollment,
    Bootcamp,
    AssociationCollaborationRequest,
    AssociationHubSettings,
    AssociationJoinRequest,
    AssociationPost,
    AssociationPostComment,
    Student,
    Webinar,
    WebinarRegistration,
)


def mk_assoc(name="انجمن علمی کامپیوتر", **kw):
    return Association.objects.create(name=name, **kw)


def mk_code(assoc=None, code="ANJ1", scope="course", **kw):
    kw.setdefault("kind", "percent")
    kw.setdefault("value", 20)
    kw.setdefault("max_uses", 5)
    return DiscountCode.objects.create(code=code, scope=scope, association=assoc, **kw)


def turn_on_features(**extra):
    """پوستر، گفت‌وگو و درخواست همکاری را روشن می‌کند (به‌همراه تنظیمات اضافه‌ی دلخواه)."""
    hub = AssociationHubSettings.current() or AssociationHubSettings()
    hub.posts_enabled = hub.comments_enabled = hub.collab_enabled = True
    for key, value in extra.items():
        setattr(hub, key, value)
    hub.save()
    return hub


class TestCase(DjangoTestCase):
    """
    پایه‌ی تست‌های این فایل: به‌صورت پیش‌فرض قابلیت‌های «به‌زودی» (پوستر، گفت‌وگو، درخواست همکاری)
    روشن‌اند تا تست‌های عملکردی کار کنند؛ برای حالت پیش‌فرض واقعی (خاموش) with_features=False بگذارید.
    """

    with_features = True

    def _pre_setup(self):
        super()._pre_setup()
        if self.with_features:
            turn_on_features()


class AssociationModelTests(TestCase):
    def test_str_and_defaults(self):
        a = mk_assoc()
        self.assertEqual(str(a), "انجمن علمی کامپیوتر")
        self.assertTrue(a.is_active)
        self.assertIsNone(a.contact_phone)

    def test_name_unique(self):
        mk_assoc("الف")
        with self.assertRaises(IntegrityError), transaction.atomic():
            mk_assoc("الف")

    def test_blank_phone_is_not_unique_clash(self):
        mk_assoc("الف")
        mk_assoc("ب")  # هر دو بدون موبایل
        mk_assoc("ج", contact_phone="09120000001")
        with self.assertRaises(IntegrityError), transaction.atomic():
            mk_assoc("د", contact_phone="09120000001")

    def test_code_for_scope(self):
        a = mk_assoc()
        c = mk_code(a, "CRS", "course")
        w = mk_code(a, "WEB", "webinar")
        self.assertEqual(a.course_code, c)
        self.assertEqual(a.webinar_code, w)
        self.assertIsNone(mk_assoc("خالی").course_code)

    def test_one_code_per_scope_per_association(self):
        a = mk_assoc()
        mk_code(a, "C1", "course")
        with self.assertRaises(IntegrityError), transaction.atomic():
            mk_code(a, "C2", "course")
        mk_code(a, "W1", "webinar")  # بخش دیگر مجاز است

    def test_other_association_may_have_same_scope(self):
        mk_code(mk_assoc("الف"), "C1", "course")
        mk_code(mk_assoc("ب"), "C2", "course")

    def test_codes_without_association_are_unconstrained(self):
        mk_code(None, "G1", "course")
        mk_code(None, "G2", "course")

    def test_code_stays_globally_unique(self):
        mk_code(mk_assoc("الف"), "SAME", "course")
        with self.assertRaises(IntegrityError), transaction.atomic():
            mk_code(mk_assoc("ب"), "SAME", "webinar")

    def test_cannot_delete_association_with_codes(self):
        a = mk_assoc()
        mk_code(a)
        with self.assertRaises(ProtectedError):
            a.delete()

    def test_total_uses_counts_redemptions(self):
        a = mk_assoc()
        code = mk_code(a, "W", "webinar")
        self.assertEqual(a.total_uses, 0)
        w = Webinar.objects.create(
            title="w",
            slug="w",
            summary="s",
            description="d",
            speaker_name="x",
            starts_at=timezone.now() + datetime.timedelta(days=3),
            capacity=5,
            price=100_000,
        )
        st = Student.objects.create(
            name="a", age=20, phone_number="09130000001", reshte="x"
        )
        reg = WebinarRegistration.objects.create(
            webinar=w, student=st, amount_due=100_000
        )
        discounts.redeem("w", reg)
        self.assertEqual(a.total_uses, 1)
        self.assertEqual(code.used_count, 1)


class AssociationCodeWorksInCheckoutTests(TestCase):
    """کد اختصاصی انجمن همان منطق کد تخفیف فعلی را دارد (دامنه، ظرفیت، یک‌بار برای هر نفر)."""

    def setUp(self):
        cache.clear()
        self.a = mk_assoc()
        self.st = Student.objects.create(
            name="a", age=20, phone_number="09130000002", reshte="x"
        )
        self.w = Webinar.objects.create(
            title="w",
            slug="w2",
            summary="s",
            description="d",
            speaker_name="x",
            starts_at=timezone.now() + datetime.timedelta(days=3),
            capacity=5,
            price=200_000,
        )
        self.reg = WebinarRegistration.objects.create(
            webinar=self.w, student=self.st, amount_due=200_000
        )

    def test_webinar_code_discounts_webinar(self):
        mk_code(self.a, "ANJW", "webinar", value=25)
        q = discounts.quote("anjw", self.reg)
        self.assertEqual(
            (q["total"], q["discount"], q["final"]), (200_000, 50_000, 150_000)
        )

    def test_course_code_rejected_for_webinar(self):
        mk_code(self.a, "ANJC", "course")
        with self.assertRaises(discounts.DiscountError) as e:
            discounts.quote("ANJC", self.reg)
        self.assertEqual(str(e.exception), discounts.MSG_COURSE_ONLY)


RED = {
    "redemptions-TOTAL_FORMS": 0,
    "redemptions-INITIAL_FORMS": 0,
    "redemptions-MIN_NUM_FORMS": 0,
    "redemptions-MAX_NUM_FORMS": 1000,
}  # اینلاین استفاده‌ها


class AssociationAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser("root", "r@x.ir", "pw12345!")

    def setUp(self):
        self.client.force_login(self.su)

    def test_pages_render(self):
        a = mk_assoc()
        mk_code(a, "A1", "course")
        mk_code(a, "A2", "webinar")
        for name, args in [("changelist", []), ("add", []), ("change", [a.pk])]:
            r = self.client.get(reverse(f"admin:core_association_{name}", args=args))
            self.assertEqual(r.status_code, 200, name)
        r = self.client.get(reverse("admin:core_association_changelist"))
        self.assertContains(r, "A1")
        self.assertContains(r, "A2")

    def _post_assoc(self, codes, name="انجمن جدید", pk=None):
        data = {
            "name": name,
            "organization": "دانشگاه خوارزمی",
            "city": "تهران",
            "is_active": "on",
            "contact_name": "",
            "contact_phone": "",
            "contact_email": "",
            "note": "",
            "discount_codes-TOTAL_FORMS": len(codes),
            "discount_codes-INITIAL_FORMS": 0,
            "discount_codes-MIN_NUM_FORMS": 0,
            "discount_codes-MAX_NUM_FORMS": 2,
        }
        for i, c in enumerate(codes):
            for k, v in c.items():
                data[f"discount_codes-{i}-{k}"] = v
        return self.client.post(reverse("admin:core_association_add"), data)

    def _code(self, scope, code, **kw):
        d = {
            "scope": scope,
            "code": code,
            "kind": "percent",
            "value": 15,
            "max_uses": 10,
            "is_active": "on",
        }
        d.update(kw)
        return d

    def test_create_with_both_codes_inline(self):
        r = self._post_assoc(
            [self._code("course", "khu-course"), self._code("webinar", "khu-web")]
        )
        self.assertEqual(
            r.status_code,
            302,
            getattr(r, "context", None) and r.context["adminform"].form.errors,
        )
        a = Association.objects.get(name="انجمن جدید")
        self.assertEqual(a.course_code.code, "KHU-COURSE")  # نرمال‌سازی حروف بزرگ
        self.assertEqual(a.webinar_code.code, "KHU-WEB")

    def test_inline_rejects_two_codes_same_scope(self):
        r = self._post_assoc([self._code("course", "X1"), self._code("course", "X2")])
        self.assertEqual(r.status_code, 200)  # فرم دوباره با خطا، نه ۵۰۰
        self.assertContains(r, "فقط یک کد دوره و یک کد وبینار")
        self.assertFalse(Association.objects.exists())

    def test_course_admin_assign_association_and_clash(self):
        a = mk_assoc()
        mk_code(a, "OLD", "course")
        url = reverse("admin:core_coursediscountcode_add")
        base = {
            "code": "NEW1",
            "is_active": "on",
            "kind": "percent",
            "value": 10,
            "max_uses": 3,
            "association": a.pk,
        }
        r = self.client.post(url, dict(base, **RED))
        self.assertEqual(r.status_code, 200)  # خطای فرم، نه ۵۰۰
        self.assertContains(r, "از قبل کد تخفیف دارد")
        self.assertFalse(DiscountCode.objects.filter(code="NEW1").exists())
        # برای وبینار همین انجمن مجاز است
        r = self.client.post(
            reverse("admin:core_webinardiscountcode_add"),
            dict(base, code="NEW2", **RED),
        )
        self.assertEqual(r.status_code, 302)
        self.assertEqual(DiscountCode.objects.get(code="NEW2").scope, "webinar")

    def test_editing_existing_code_does_not_clash_with_itself(self):
        a = mk_assoc()
        c = mk_code(a, "KEEP", "course")
        r = self.client.post(
            reverse("admin:core_coursediscountcode_change", args=[c.pk]),
            {
                "code": "KEEP",
                "is_active": "on",
                "kind": "percent",
                "value": 30,
                "max_uses": 3,
                "association": a.pk,
                **RED,
            },
        )
        self.assertEqual(r.status_code, 302)
        c.refresh_from_db()
        self.assertEqual(c.value, 30)

    def test_discount_lists_render_with_association_filter(self):
        a = mk_assoc()
        mk_code(a, "LST", "course")
        for name in [
            "core_coursediscountcode_changelist",
            "core_webinardiscountcode_changelist",
            "core_coursediscountredemption_changelist",
            "core_webinardiscountredemption_changelist",
        ]:
            self.assertEqual(
                self.client.get(reverse("admin:" + name)).status_code, 200, name
            )


class AssociationPanelTests(TestCase):
    def setUp(self):
        cache.clear()
        self.assoc = Association.objects.create(
            name="انجمن علمی کامپیوتر خوارزمی",
            organization="دانشگاه خوارزمی",
            city="تهران",
            contact_name="علی رضایی",
            contact_phone="09121112233",
            is_active=True,
        )
        self.course_code = DiscountCode.objects.create(
            code="KHU-CRS-20",
            scope=DiscountCode.SCOPE_COURSE,
            kind=DiscountCode.KIND_PERCENT,
            value=20,
            max_uses=50,
            association=self.assoc,
        )
        self.webinar_code = DiscountCode.objects.create(
            code="KHU-WEB-30",
            scope=DiscountCode.SCOPE_WEBINAR,
            kind=DiscountCode.KIND_PERCENT,
            value=30,
            max_uses=100,
            association=self.assoc,
        )

    def test_login_and_view_panel_with_scoped_codes(self):
        resp = self.client.post(
            reverse("core:association_login"), {"phone": "09121112233"}
        )
        self.assertRedirects(resp, reverse("core:association_panel"))

        panel = self.client.get(reverse("core:association_panel"))
        self.assertEqual(panel.status_code, 200)
        self.assertContains(panel, "KHU-CRS-20")
        self.assertContains(panel, "KHU-WEB-30")
        self.assertContains(panel, "کد تخفیف دوره و بوت‌کمپ")
        self.assertContains(panel, "کد تخفیف وبینار، رویداد و کارگاه")

    def test_inactive_association_cannot_login(self):
        self.assoc.is_active = False
        self.assoc.save()
        resp = self.client.post(
            reverse("core:association_login"), {"phone": "09121112233"}
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "غیرفعال")

    def test_create_post_and_collaboration_request_from_panel(self):
        self.client.post(reverse("core:association_login"), {"phone": "09121112233"})

        r_post = self.client.post(
            reverse("core:association_panel"),
            {
                "action": "save_post",
                "kind": AssociationPost.KIND_POSTER,
                "title": "پوستر کارگاه پایتون",
                "body": "ثبت‌نام دانشجویان آغاز شد.",
                "external_url": "",
            },
        )
        self.assertRedirects(r_post, reverse("core:association_panel"))
        self.assertEqual(
            AssociationPost.objects.get(association=self.assoc).status,
            AssociationPost.MODERATION_PENDING,
        )
        self.assertEqual(
            AssociationPost.objects.filter(association=self.assoc).count(), 1
        )

        r_collab = self.client.post(
            reverse("core:association_panel"),
            {
                "action": "create_collab",
                "topic": AssociationCollaborationRequest.TOPIC_GAMIFICATION_WORKSHOP,
                "title": "کارگاه گیمیفیکیشن ویژه اعضای انجمن",
                "description": "برگزاری کارگاه تعاملی در بهمن‌ماه",
            },
        )
        self.assertRedirects(r_collab, reverse("core:association_panel"))
        self.assertEqual(
            AssociationCollaborationRequest.objects.filter(
                association=self.assoc
            ).count(),
            1,
        )

    def test_redemption_updates_association_total_uses(self):
        import datetime
        from django.core.cache import cache
        from django.core.management import call_command
        from django.utils import timezone
        from core import discounts
        from core.models import Student, Webinar, WebinarRegistration

        cache.clear()
        student = Student.objects.create(
            name="دانشجوی تست", age=21, phone_number="09129998877", reshte="کامپیوتر"
        )
        webinar = Webinar.objects.create(
            title="وبینار تست انجمن",
            slug="webinar-assoc-test",
            summary="خلاصه",
            description="توضیحات",
            speaker_name="مدرس تست",
            starts_at=timezone.now() + datetime.timedelta(days=5),
            capacity=20,
            price=100_000,
        )
        webinar.associations.add(self.assoc)
        reg = WebinarRegistration.objects.create(
            webinar=webinar, student=student, amount_due=100_000
        )
        discounts.redeem(self.webinar_code.code, reg)

        self.assertEqual(self.assoc.total_uses, 1)
        self.client.post(reverse("core:association_login"), {"phone": "09121112233"})
        panel = self.client.get(reverse("core:association_panel"))
        self.assertContains(panel, webinar.title)


def _png_bytes():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (20, 20), "red").save(buf, "PNG")
    return buf.getvalue()


class AssociationStage1HardeningTests(TestCase):
    """مرحله ۱: رفع باگ‌ها، تفکیک دسترسی، ورود امن‌تر و مدیریت پست."""

    PHONE_A = "09121112233"
    PHONE_B = "09124445566"

    def setUp(self):
        cache.clear()
        self.a1 = mk_assoc("انجمن الف", contact_phone=self.PHONE_A)
        self.a2 = mk_assoc("انجمن ب", contact_phone=self.PHONE_B)

    def _login(self, phone=None):
        return self.client.post(
            reverse("core:association_login"), {"phone": phone or self.PHONE_A}
        )

    def _post(self, assoc, title="پست", **kw):
        kw.setdefault("kind", AssociationPost.KIND_POSTER)
        kw.setdefault("body", "متن")
        return AssociationPost.objects.create(association=assoc, title=title, **kw)

    # ---- ویرایش پست (قبلاً NameError می‌داد) ----
    def test_edit_post_flow(self):
        post = self._post(self.a1, "عنوان قدیمی")
        self._login()
        panel = self.client.get(reverse("core:association_panel"), {"edit_post": post.pk})
        self.assertEqual(panel.status_code, 200)
        self.assertContains(panel, "عنوان قدیمی")

        resp = self.client.post(
            reverse("core:association_panel"),
            {
                "action": "save_post",
                "post_id": post.pk,
                "kind": AssociationPost.KIND_ANNOUNCEMENT,
                "title": "عنوان جدید",
                "body": "متن جدید",
                "external_url": "",
            },
        )
        self.assertRedirects(resp, reverse("core:association_panel"))
        post.refresh_from_db()
        self.assertEqual(post.title, "عنوان جدید")
        self.assertEqual(post.association, self.a1)
        self.assertEqual(AssociationPost.objects.filter(association=self.a1).count(), 1)

    def test_toggle_and_delete_own_post(self):
        post = self._post(self.a1)
        self._login()
        url = reverse("core:association_panel")

        self.client.post(url, {"action": "toggle_post", "post_id": post.pk})
        post.refresh_from_db()
        self.assertFalse(post.is_published)

        self.client.post(url, {"action": "toggle_post", "post_id": post.pk})
        post.refresh_from_db()
        self.assertTrue(post.is_published)

        self.client.post(url, {"action": "delete_post", "post_id": post.pk})
        self.assertFalse(AssociationPost.objects.filter(pk=post.pk).exists())

    def test_cannot_touch_other_associations_post(self):
        other = self._post(self.a2, "پست انجمن ب")
        self._login()
        url = reverse("core:association_panel")

        self.assertEqual(self.client.get(url, {"edit_post": other.pk}).status_code, 404)
        for action in ("toggle_post", "delete_post"):
            r = self.client.post(url, {"action": action, "post_id": other.pk})
            self.assertEqual(r.status_code, 404, action)
        r = self.client.post(
            url,
            {
                "action": "save_post",
                "post_id": other.pk,
                "kind": AssociationPost.KIND_POSTER,
                "title": "هک",
                "body": "x",
            },
        )
        self.assertEqual(r.status_code, 404)
        other.refresh_from_db()
        self.assertEqual(other.title, "پست انجمن ب")
        self.assertTrue(other.is_published)

    # ---- ورود امن‌تر ----
    def test_login_message_is_same_for_unknown_and_inactive(self):
        self.a2.is_active = False
        self.a2.save()
        unknown = self._login("09127778899")
        inactive = self._login(self.PHONE_B)
        for resp in (unknown, inactive):
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, "غیرفعال")
        self.assertIsNone(self.client.session.get("association_id"))

    def test_login_is_rate_limited_after_repeated_failures(self):
        from core import views_association as va

        for _ in range(va.LOGIN_MAX_FAILURES):
            self.assertEqual(self._login("09127778899").status_code, 200)

        blocked = self._login(self.PHONE_A)  # حتی شماره‌ی درست هم بلاک است
        self.assertEqual(blocked.status_code, 429)
        self.assertIsNone(self.client.session.get("association_id"))

    def test_login_rotates_session_key(self):
        session = self.client.session
        session["probe"] = 1
        session.save()
        before = self.client.session.session_key

        self._login()
        after = self.client.session.session_key
        self.assertEqual(self.client.session.get("association_id"), self.a1.pk)
        self.assertNotEqual(before, after)

    # ---- تصویر پوستر ----
    def test_poster_image_size_limit(self):
        self._login()
        with mock.patch("core.views_association.MAX_POSTER_BYTES", 10):
            resp = self.client.post(
                reverse("core:association_panel"),
                {
                    "action": "save_post",
                    "kind": AssociationPost.KIND_POSTER,
                    "title": "پوستر بزرگ",
                    "body": "متن",
                    "external_url": "",
                    "poster_image": SimpleUploadedFile(
                        "p.png", _png_bytes(), content_type="image/png"
                    ),
                },
            )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "حجم تصویر")
        self.assertFalse(AssociationPost.objects.filter(association=self.a1).exists())



class PurgeAssociationDemoTests(TestCase):
    """دستور purge_association_demo فقط داده‌های نمونه را پاک می‌کند و فقط در DEBUG کار می‌کند."""

    def setUp(self):
        self.demo = mk_assoc(DEMO_NAMES[0])
        mk_code(self.demo, DEMO_CODES[0], "course")
        self.real = mk_assoc("انجمن واقعی")
        mk_code(self.real, "REAL-CODE", "course")

    @override_settings(DEBUG=True)
    def test_purge_removes_only_demo_data(self):
        call_command("purge_association_demo")
        self.assertFalse(Association.objects.filter(pk=self.demo.pk).exists())
        self.assertFalse(DiscountCode.objects.filter(code=DEMO_CODES[0]).exists())
        self.assertTrue(Association.objects.filter(pk=self.real.pk).exists())
        self.assertTrue(DiscountCode.objects.filter(code="REAL-CODE").exists())

    @override_settings(DEBUG=False)
    def test_purge_refuses_outside_debug(self):
        with self.assertRaises(CommandError):
            call_command("purge_association_demo")
        self.assertTrue(Association.objects.filter(pk=self.demo.pk).exists())


# ═══════════════════════════════════════════════════════════════
#  مرحله ۲: تأیید ادمین برای پست‌ها، هاب نمایندگان، پروفایل انجمن
# ═══════════════════════════════════════════════════════════════

PENDING = AssociationPost.MODERATION_PENDING
APPROVED = AssociationPost.MODERATION_APPROVED
REJECTED = AssociationPost.MODERATION_REJECTED


class AssociationModerationTests(TestCase):
    """هیچ پستی بدون تأیید مدیر سایت نمایش عمومی ندارد."""

    PHONE = "09121112233"

    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser("modroot", "m@x.ir", "pw12345!x")

    def setUp(self):
        cache.clear()
        self.assoc = mk_assoc("انجمن الف", contact_phone=self.PHONE)
        self.panel = reverse("core:association_panel")
        self.board = reverse("core:association_list")

    def _login(self):
        self.client.post(reverse("core:association_login"), {"phone": self.PHONE})

    def _post(self, title="پست", status=APPROVED, **kw):
        kw.setdefault("kind", AssociationPost.KIND_POSTER)
        kw.setdefault("body", "متن")
        return AssociationPost.objects.create(
            association=self.assoc, title=title, status=status, **kw
        )

    def _save(self, post=None, **over):
        data = {
            "action": "save_post",
            "kind": AssociationPost.KIND_POSTER,
            "title": "عنوان",
            "body": "متن",
            "external_url": "",
        }
        if post is not None:
            data.update(post_id=post.pk, kind=post.kind, title=post.title, body=post.body)
        data.update(over)
        return self.client.post(self.panel, data)

    def test_new_post_is_pending_and_hidden_from_public(self):
        self._login()
        resp = self._save(title="پوستر جدید")
        self.assertRedirects(resp, self.panel)
        post = AssociationPost.objects.get(association=self.assoc)
        self.assertEqual(post.status, PENDING)
        self.assertFalse(post.is_public)
        self.assertNotContains(Client().get(self.board), "پوستر جدید")
        self.assertContains(self.client.get(self.panel), "در انتظار تأیید")

    def test_only_approved_and_published_posts_are_public(self):
        self._post("پست تأییدشده")
        self._post("پست در انتظار", status=PENDING)
        self._post("پست ردشده", status=REJECTED)
        self._post("پست مخفی", is_published=False)
        guest = Client().get(self.board)
        self.assertEqual(guest.status_code, 200)
        self.assertContains(guest, "پست تأییدشده")
        for hidden in ("پست در انتظار", "پست ردشده", "پست مخفی"):
            self.assertNotContains(guest, hidden)

    def test_public_board_filter_by_kind(self):
        self._post("پوستر عمومی", kind=AssociationPost.KIND_POSTER)
        self._post("اطلاعیه عمومی", kind=AssociationPost.KIND_ANNOUNCEMENT)
        filtered = Client().get(self.board, {"kind": AssociationPost.KIND_POSTER})
        self.assertContains(filtered, "پوستر عمومی")
        self.assertNotContains(filtered, "اطلاعیه عمومی")

    def test_posts_of_inactive_association_are_not_public(self):
        self._post("پست انجمن غیرفعال")
        self.assoc.is_active = False
        self.assoc.save()
        self.assertNotContains(Client().get(self.board), "پست انجمن غیرفعال")

    def test_posts_count_counts_only_public_posts(self):
        self._post("الف")
        self._post("ب", status=PENDING)
        self._post("ج", is_published=False)
        resp = Client().get(self.board)
        row = [a for a in resp.context["associations"] if a.pk == self.assoc.pk][0]
        self.assertEqual(row.posts_count, 1)

    def test_public_queryset_and_property(self):
        ok = self._post("ok")
        self._post("p", status=PENDING)
        self._post("r", status=REJECTED)
        self._post("h", is_published=False)
        self.assertEqual(list(AssociationPost.public()), [ok])
        self.assertTrue(ok.is_public)

    def test_editing_approved_post_requires_new_approval(self):
        post = self._post(
            "عنوان تأییدشده", reviewed_at=timezone.now(), reviewed_by=self.su
        )
        self._login()
        self._save(post, title="عنوان ویرایش‌شده")
        post.refresh_from_db()
        self.assertEqual(post.title, "عنوان ویرایش‌شده")
        self.assertEqual(post.status, PENDING)
        self.assertIsNone(post.reviewed_by)
        self.assertIsNone(post.reviewed_at)
        self.assertNotContains(Client().get(self.board), "عنوان ویرایش‌شده")

    def test_resubmitting_unchanged_post_keeps_approval(self):
        post = self._post("بدون تغییر")
        self._login()
        self._save(post)
        post.refresh_from_db()
        self.assertEqual(post.status, APPROVED)

    def test_rejected_post_shows_reason_and_resubmit_goes_pending(self):
        post = self._post("پست ردشده", status=REJECTED, rejection_reason="تصویر نامناسب")
        self._login()
        self.assertContains(self.client.get(self.panel), "دلیل رد: تصویر نامناسب")
        self._save(post, title="پست اصلاح‌شده")
        post.refresh_from_db()
        self.assertEqual(post.status, PENDING)
        self.assertEqual(post.rejection_reason, "")

    def test_hide_and_republish_does_not_bypass_approval(self):
        post = self._post("پست در انتظار", status=PENDING)
        self._login()
        for _ in range(2):
            self.client.post(self.panel, {"action": "toggle_post", "post_id": post.pk})
        post.refresh_from_db()
        self.assertTrue(post.is_published)
        self.assertEqual(post.status, PENDING)
        self.assertFalse(post.is_public)

    def test_representative_cannot_set_status_through_the_form(self):
        self._login()
        self._save(title="تلاش برای دور زدن", status=APPROVED, is_published="on")
        post = AssociationPost.objects.get(association=self.assoc)
        self.assertEqual(post.status, PENDING)


class AssociationPostAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser("admroot", "a@x.ir", "pw12345!x")

    def setUp(self):
        cache.clear()
        self.client.force_login(self.su)
        self.assoc = mk_assoc("انجمن الف")
        self.changelist = reverse("admin:core_associationpost_changelist")

    def _post(self, title, status=PENDING):
        return AssociationPost.objects.create(
            association=self.assoc,
            title=title,
            body="متن",
            kind=AssociationPost.KIND_POSTER,
            status=status,
        )

    def test_pages_render(self):
        post = self._post("پست ادمین")
        self.assertEqual(self.client.get(self.changelist).status_code, 200)
        change = reverse("admin:core_associationpost_change", args=[post.pk])
        self.assertEqual(self.client.get(change).status_code, 200)

    def test_approve_action_publishes_and_records_reviewer(self):
        p1, p2 = self._post("پست یک"), self._post("پست دو")
        resp = self.client.post(
            self.changelist,
            {"action": "approve_posts", "_selected_action": [p1.pk, p2.pk]},
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        for p in (p1, p2):
            p.refresh_from_db()
            self.assertEqual(p.status, APPROVED)
            self.assertEqual(p.reviewed_by, self.su)
            self.assertIsNotNone(p.reviewed_at)
        guest = Client().get(reverse("core:association_list"))
        self.assertContains(guest, "پست یک")
        self.assertContains(guest, "پست دو")

    def test_reject_action_keeps_post_private(self):
        post = self._post("پست ردشونده")
        self.client.post(
            self.changelist,
            {"action": "reject_posts", "_selected_action": [post.pk]},
            follow=True,
        )
        post.refresh_from_db()
        self.assertEqual(post.status, REJECTED)
        self.assertNotContains(Client().get(reverse("core:association_list")), "پست ردشونده")

    def test_status_change_in_form_records_reviewer(self):
        post = self._post("پست فرم")
        change = reverse("admin:core_associationpost_change", args=[post.pk])
        resp = self.client.post(
            change,
            {
                "association": self.assoc.pk,
                "kind": post.kind,
                "title": post.title,
                "body": post.body,
                "external_url": "",
                "status": APPROVED,
                "rejection_reason": "",
                "is_published": "on",
            },
        )
        self.assertEqual(resp.status_code, 302)
        post.refresh_from_db()
        self.assertEqual(post.status, APPROVED)
        self.assertEqual(post.reviewed_by, self.su)


class AssociationHubAndProfileTests(TestCase):
    with_features = False
    PHONE = "09121112233"

    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser("hubroot", "h@x.ir", "pw12345!x")

    def setUp(self):
        cache.clear()
        self.assoc = mk_assoc(
            "انجمن الف",
            contact_phone=self.PHONE,
            description="توضیح ویژه انجمن الف",
            telegram_url="https://t.me/anjoman_alef",
        )

    def _hub(self, **kw):
        hub = AssociationHubSettings(**kw)
        hub.save()
        return hub

    def test_login_page_without_hub_has_no_group_box(self):
        resp = self.client.get(reverse("core:association_login"))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "گروه نمایندگان")

    def test_login_and_panel_show_reps_group_links(self):
        self._hub(
            reps_bale_url="https://ble.ir/join/reps",
            reps_telegram_url="https://t.me/+repsgroup",
            welcome_text="خوش آمدید نمایندگان عزیز",
        )
        login = self.client.get(reverse("core:association_login"))
        for text in ("https://ble.ir/join/reps", "https://t.me/+repsgroup", "خوش آمدید نمایندگان عزیز"):
            self.assertContains(login, text)

        self.client.post(reverse("core:association_login"), {"phone": self.PHONE})
        panel = self.client.get(reverse("core:association_panel"))
        self.assertContains(panel, "https://ble.ir/join/reps")
        self.assertContains(panel, "https://t.me/+repsgroup")

    def test_hub_is_singleton(self):
        self._hub(reps_bale_url="https://ble.ir/join/one")
        self._hub(reps_bale_url="https://ble.ir/join/two")
        self.assertEqual(AssociationHubSettings.objects.count(), 1)
        self.assertEqual(
            AssociationHubSettings.current().reps_bale_url, "https://ble.ir/join/two"
        )

    def test_hub_admin_add_only_when_empty(self):
        self.client.force_login(self.su)
        add = reverse("admin:core_associationhubsettings_add")
        self.assertEqual(self.client.get(add).status_code, 200)
        self._hub(reps_bale_url="https://ble.ir/join/one")
        self.assertEqual(self.client.get(add).status_code, 403)
        changelist = reverse("admin:core_associationhubsettings_changelist")
        self.assertEqual(self.client.get(changelist).status_code, 200)

    def test_directory_shows_profile_description_and_links(self):
        resp = Client().get(reverse("core:association_list"))
        self.assertContains(resp, "توضیح ویژه انجمن الف")
        self.assertContains(resp, "https://t.me/anjoman_alef")

    def test_new_collaboration_topics_are_accepted(self):
        turn_on_features()
        self.client.post(reverse("core:association_login"), {"phone": self.PHONE})
        for topic in (
            AssociationCollaborationRequest.TOPIC_STARTUP_WEEKEND,
            AssociationCollaborationRequest.TOPIC_PERK_REQUEST,
        ):
            self.client.post(
                reverse("core:association_panel"),
                {
                    "action": "create_collab",
                    "topic": topic,
                    "title": f"درخواست {topic}",
                    "description": "جزئیات",
                },
            )
        self.assertEqual(
            AssociationCollaborationRequest.objects.filter(association=self.assoc).count(), 2
        )


# ═══════════════════════════════════════════════════════════════
#  مرحله ۳: همکاری مشترک (چندبه‌چند)، نوع رویداد و رویداد چندروزه
# ═══════════════════════════════════════════════════════════════


class JointCollaborationTests(TestCase):
    PHONE = "09121112233"

    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser("jointroot", "j@x.ir", "pw12345!x")

    def setUp(self):
        cache.clear()
        self.a1 = mk_assoc("انجمن الف", contact_phone=self.PHONE)
        self.a2 = mk_assoc("انجمن ب")
        self.a3 = mk_assoc("انجمن غیرفعال", is_active=False)
        self.bootcamp = Bootcamp.objects.create(
            title="بوت‌کمپ مشترک",
            slug="joint-bc",
            summary="s",
            description="d",
            is_active=True,
        )
        self.webinar = Webinar.objects.create(
            title="رویداد مشترک",
            slug="joint-w",
            summary="s",
            description="d",
            speaker_name="x",
            starts_at=timezone.now() + datetime.timedelta(days=3),
            duration_minutes=2880,
            event_type=Webinar.EVENT_STARTUP_WEEKEND,
            capacity=5,
            is_active=True,
        )
        self.bootcamp.associations.add(self.a1, self.a2, self.a3)
        self.webinar.associations.add(self.a1, self.a2)

    def _student_session(self):
        st = Student.objects.create(
            name="s", age=20, phone_number="09130000009", reshte="x"
        )
        session = self.client.session
        session["auth_student_id"] = st.pk
        session.save()

    # ---- مدل ----
    def test_many_to_many_in_both_directions(self):
        self.assertEqual(self.bootcamp.associations.count(), 3)
        self.assertEqual(list(self.a1.bootcamps.all()), [self.bootcamp])
        self.assertEqual(list(self.a2.bootcamps.all()), [self.bootcamp])
        self.assertEqual(list(self.a2.webinars.all()), [self.webinar])
        self.assertEqual(self.a3.webinars.count(), 0)

    def test_partner_associations_exclude_inactive(self):
        names = {a.name for a in self.bootcamp.partner_associations()}
        self.assertEqual(names, {"انجمن الف", "انجمن ب"})
        names = {a.name for a in self.webinar.partner_associations()}
        self.assertEqual(names, {"انجمن الف", "انجمن ب"})

    # ---- صفحات عمومی ----
    def test_bootcamp_pages_show_partner_associations(self):
        urls = [
            reverse("core:home"),
            reverse("core:bootcamp_list"),
            reverse("core:bootcamp_detail", args=[self.bootcamp.slug]),
        ]
        for url in urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, url)
            self.assertContains(resp, "با همکاری", msg_prefix=url)
            self.assertContains(resp, "انجمن الف", msg_prefix=url)
            self.assertContains(resp, "انجمن ب", msg_prefix=url)
            self.assertNotContains(resp, "انجمن غیرفعال", msg_prefix=url)

    def test_webinar_pages_show_partners_type_and_date_range(self):
        self._student_session()
        lst = self.client.get(reverse("core:webinar_list"))
        self.assertContains(lst, "انجمن الف")
        self.assertContains(lst, "استارتاپ‌ویکند")
        self.assertContains(lst, self.webinar.date_range_text)

        detail = self.client.get(reverse("core:webinar_detail", args=[self.webinar.slug]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "انجمن ب")
        self.assertContains(detail, "نوع رویداد")
        self.assertContains(detail, "۲ روز")

    def test_plain_webinar_has_no_type_badge_or_partners(self):
        plain = Webinar.objects.create(
            title="وبینار ساده",
            slug="plain-w",
            summary="s",
            description="d",
            speaker_name="x",
            starts_at=timezone.now() + datetime.timedelta(days=5),
            capacity=5,
        )
        self.assertEqual(plain.event_type, Webinar.EVENT_WEBINAR)
        self.assertEqual(plain.partner_associations(), [])
        self.webinar.is_active = False
        self.webinar.save()
        self._student_session()
        lst = self.client.get(reverse("core:webinar_list"))
        self.assertContains(lst, "وبینار ساده")
        self.assertNotContains(lst, '<span class="wb-type">')
        self.assertNotContains(lst, 'class="partner-chip"')

    # ---- رویداد چندروزه ----
    def _w(self, minutes):
        start = timezone.make_aware(datetime.datetime(2026, 12, 10, 10, 0))
        return Webinar(starts_at=start, duration_minutes=minutes)

    def test_duration_text(self):
        self.assertEqual(self._w(90).duration_text, "90 دقیقه")
        self.assertEqual(self._w(1439).duration_text, "1439 دقیقه")
        self.assertEqual(self._w(2880).duration_text, "2 روز")
        self.assertEqual(self._w(3000).duration_text, "2 روز و 2 ساعت")
        self.assertEqual(self._w(1470).duration_text, "1 روز و 30 دقیقه")

    def test_multi_day_flag_and_range(self):
        short, long_ = self._w(90), self._w(2880)
        self.assertFalse(short.is_multi_day)
        self.assertTrue(long_.is_multi_day)
        self.assertIn(" تا ", long_.date_range_text)
        self.assertIn(long_.jalali_date, long_.date_range_text)

    # ---- پنل و فهرست انجمن‌ها ----
    def test_panel_and_directory_count_joint_events(self):
        self.client.post(reverse("core:association_login"), {"phone": self.PHONE})
        panel = self.client.get(reverse("core:association_panel"))
        self.assertContains(panel, "بوت‌کمپ مشترک")
        self.assertContains(panel, "رویداد مشترک")

        resp = Client().get(reverse("core:association_list"))
        row = [a for a in resp.context["associations"] if a.pk == self.a1.pk][0]
        self.assertEqual(row.active_bootcamps_count, 1)
        self.assertEqual(row.active_webinars_count, 1)

    # ---- ادمین ----
    def test_admin_pages_expose_associations_field(self):
        self.client.force_login(self.su)
        for name, obj in (("bootcamp", self.bootcamp), ("webinar", self.webinar)):
            change = reverse(f"admin:core_{name}_change", args=[obj.pk])
            resp = self.client.get(change)
            self.assertEqual(resp.status_code, 200, name)
            self.assertContains(resp, "انجمن‌های همکار", msg_prefix=name)
            self.assertEqual(
                self.client.get(reverse(f"admin:core_{name}_changelist")).status_code,
                200,
                name,
            )


class AssociationDemoSeedTests(TestCase):
    """seed_association_demo / purge_association_demo با رابطه‌ی چندبه‌چند کار می‌کنند."""

    def setUp(self):
        self.bootcamp = Bootcamp.objects.create(
            title="b", slug="seed-b", summary="s", description="d", is_active=True
        )
        self.webinar = Webinar.objects.create(
            title="w",
            slug="seed-w",
            summary="s",
            description="d",
            speaker_name="x",
            starts_at=timezone.now() + datetime.timedelta(days=3),
            is_active=True,
        )

    @override_settings(DEBUG=True)
    def test_seed_links_demo_association_then_purge_unlinks(self):
        call_command("seed_association_demo")
        demo = Association.objects.get(name=DEMO_NAMES[0])
        self.assertEqual(list(self.bootcamp.associations.all()), [demo])
        self.assertEqual(list(self.webinar.associations.all()), [demo])
        self.assertTrue(
            AssociationPost.public().filter(association=demo).exists()
        )  # پست‌های دمو «تأیید شده» ساخته می‌شوند

        call_command("purge_association_demo")
        self.assertEqual(self.bootcamp.associations.count(), 0)
        self.assertEqual(self.webinar.associations.count(), 0)
        self.assertFalse(Association.objects.filter(name__in=DEMO_NAMES).exists())

    @override_settings(DEBUG=True)
    def test_seed_reset_is_repeatable(self):
        call_command("seed_association_demo")
        call_command("seed_association_demo", "--reset")
        self.assertEqual(Association.objects.filter(name__in=DEMO_NAMES).count(), 2)
        self.assertEqual(self.bootcamp.associations.count(), 1)


# ═══════════════════════════════════════════════════════════════
#  مرحله ۴: slug و صفحه‌ی عمومی انجمن، فرم عضویت، اطلاع‌رسانی ایمیلی
# ═══════════════════════════════════════════════════════════════


class AssociationSlugTests(TestCase):
    def test_slug_generated_from_persian_name(self):
        a = mk_assoc("انجمن علمی کامپیوتر")
        self.assertTrue(a.slug)
        self.assertEqual(a.slug, slugify("انجمن علمی کامپیوتر", allow_unicode=True))
        self.assertNotIn(" ", a.slug)

    def test_duplicate_slug_gets_numeric_suffix(self):
        first = mk_assoc("انجمن A")
        second = mk_assoc("انجمن a")
        self.assertNotEqual(first.slug, second.slug)
        self.assertTrue(second.slug.endswith("-2"))

    def test_reserved_names_do_not_shadow_fixed_urls(self):
        for name in ("login", "panel", "join", "logout"):
            self.assertEqual(mk_assoc(name).slug, f"{name}-assoc")

    def test_manual_reserved_slug_fails_validation(self):
        a = Association(name="x", slug="panel")
        with self.assertRaises(ValidationError):
            a.full_clean()

    def test_explicit_slug_is_kept(self):
        a = mk_assoc("انجمن دستی", slug="my-custom-slug")
        self.assertEqual(a.slug, "my-custom-slug")

    def test_get_absolute_url_resolves(self):
        a = mk_assoc("انجمن آدرس")
        url = a.get_absolute_url()
        self.assertEqual(url, reverse("core:association_detail", args=[a.slug]))
        self.assertEqual(Client().get(url).status_code, 200)

    def test_populate_migration_function_fills_missing_slugs(self):
        import importlib

        from django.apps import apps

        mod = importlib.import_module("core.migrations.0030_association_slug_populate")
        a = mk_assoc("انجمن بدون اسلاگ")
        b = mk_assoc("انجمن بدون اسلاگ B")
        Association.objects.filter(pk__in=[a.pk, b.pk]).update(slug=None)
        mod.populate_slugs(apps, None)
        a.refresh_from_db()
        b.refresh_from_db()
        self.assertTrue(a.slug)
        self.assertTrue(b.slug)
        self.assertNotEqual(a.slug, b.slug)


class AssociationDetailPageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.assoc = mk_assoc(
            "انجمن صفحه‌دار",
            description="معرفی ویژه‌ی انجمن صفحه‌دار",
            telegram_url="https://t.me/page_assoc",
            organization="دانشگاه نمونه",
        )
        self.inactive = mk_assoc("انجمن غیرفعال صفحه", is_active=False)

    def _post(self, title, status=AssociationPost.MODERATION_APPROVED, **kw):
        kw.setdefault("kind", AssociationPost.KIND_POSTER)
        return AssociationPost.objects.create(
            association=self.assoc, title=title, body="متن", status=status, **kw
        )

    def _url(self):
        return self.assoc.get_absolute_url()

    def test_shows_profile_and_only_public_posts(self):
        self._post("پست تأییدشده صفحه")
        self._post("پست در انتظار صفحه", status=AssociationPost.MODERATION_PENDING)
        self._post("پست مخفی صفحه", is_published=False)
        resp = Client().get(self._url())
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "معرفی ویژه‌ی انجمن صفحه‌دار")
        self.assertContains(resp, "https://t.me/page_assoc")
        self.assertContains(resp, "پست تأییدشده صفحه")
        self.assertNotContains(resp, "پست در انتظار صفحه")
        self.assertNotContains(resp, "پست مخفی صفحه")

    def test_shows_joint_bootcamps_and_webinars_but_only_active(self):
        active = Bootcamp.objects.create(
            title="دوره مشترک فعال", slug="d-act", summary="s", description="d", is_active=True
        )
        off = Bootcamp.objects.create(
            title="دوره مشترک غیرفعال", slug="d-off", summary="s", description="d", is_active=False
        )
        web = Webinar.objects.create(
            title="رویداد مشترک صفحه",
            slug="w-page",
            summary="s",
            description="d",
            speaker_name="x",
            starts_at=timezone.now() + datetime.timedelta(days=3),
            capacity=5,
            is_active=True,
        )
        for obj in (active, off, web):
            obj.associations.add(self.assoc)
        resp = Client().get(self._url())
        self.assertContains(resp, "دوره مشترک فعال")
        self.assertContains(resp, "رویداد مشترک صفحه")
        self.assertNotContains(resp, "دوره مشترک غیرفعال")

    def test_private_discount_codes_are_never_public(self):
        mk_code(self.assoc, "SECRET-XYZ", "course")
        resp = Client().get(self._url())
        self.assertNotContains(resp, "SECRET-XYZ")

    def test_inactive_and_unknown_slugs_are_404(self):
        self.assertEqual(Client().get(self.inactive.get_absolute_url()).status_code, 404)
        self.assertEqual(
            Client().get(reverse("core:association_detail", args=["no-such-assoc"])).status_code,
            404,
        )

    def test_kind_filter(self):
        self._post("پوستر صفحه", kind=AssociationPost.KIND_POSTER)
        self._post("اطلاعیه صفحه", kind=AssociationPost.KIND_ANNOUNCEMENT)
        resp = Client().get(self._url(), {"kind": AssociationPost.KIND_POSTER})
        self.assertContains(resp, "پوستر صفحه")
        self.assertNotContains(resp, "اطلاعیه صفحه")

    def test_directory_and_partner_chips_link_to_detail(self):
        self.assertContains(Client().get(reverse("core:association_list")), self._url())
        bootcamp = Bootcamp.objects.create(
            title="دوره چیپ", slug="chip-b", summary="s", description="d", is_active=True
        )
        bootcamp.associations.add(self.assoc)
        self.assertContains(Client().get(reverse("core:bootcamp_list")), self._url())


class AssociationJoinTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser("joinroot", "team@x.ir", "pw12345!x")

    def setUp(self):
        cache.clear()
        self.url = reverse("core:association_join")

    def _data(self, name="انجمن تازه", phone="09125550001", **kw):
        data = {
            "name": name,
            "organization": "دانشگاه نمونه",
            "city": "تهران",
            "contact_name": "نماینده",
            "contact_phone": phone,
            "contact_email": "rep@x.ir",
            "description": "معرفی",
            "telegram_url": "",
        }
        data.update(kw)
        return data

    def test_form_page_and_login_page_link(self):
        self.assertContains(Client().get(self.url), "ثبت‌نام انجمن")
        self.assertContains(
            Client().get(reverse("core:association_login")), self.url
        )

    def test_valid_submission_creates_pending_request_only(self):
        resp = self.client.post(self.url, self._data())
        self.assertRedirects(resp, reverse("core:association_list"))
        join = AssociationJoinRequest.objects.get()
        self.assertEqual(join.status, AssociationJoinRequest.STATUS_PENDING)
        self.assertFalse(Association.objects.filter(name="انجمن تازه").exists())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["team@x.ir"])
        self.assertIn("انجمن تازه", mail.outbox[0].subject)

    def test_invalid_phone_is_rejected(self):
        resp = self.client.post(self.url, self._data(phone="123"))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(AssociationJoinRequest.objects.exists())

    def test_duplicate_name_or_phone_of_existing_association_is_rejected(self):
        mk_assoc("انجمن موجود", contact_phone="09125550002")
        r1 = self.client.post(self.url, self._data(name="انجمن موجود", phone="09125550003"))
        self.assertEqual(r1.status_code, 200)
        r2 = self.client.post(self.url, self._data(name="انجمن دیگر", phone="09125550002"))
        self.assertEqual(r2.status_code, 200)
        self.assertFalse(AssociationJoinRequest.objects.exists())

    def test_duplicate_pending_request_is_rejected(self):
        self.client.post(self.url, self._data())
        again = self.client.post(self.url, self._data(phone="09125550009"))
        self.assertEqual(again.status_code, 200)
        same_phone = self.client.post(self.url, self._data(name="نام دیگر"))
        self.assertEqual(same_phone.status_code, 200)
        self.assertEqual(AssociationJoinRequest.objects.count(), 1)

    def test_submissions_are_rate_limited(self):
        from core import views_association as va

        for i in range(va.JOIN_MAX_PER_HOUR):
            r = self.client.post(
                self.url, self._data(name=f"انجمن شماره {i}", phone=f"091255510{i:02d}")
            )
            self.assertEqual(r.status_code, 302, i)
        blocked = self.client.post(self.url, self._data(name="انجمن اضافه", phone="09125559999"))
        self.assertEqual(blocked.status_code, 429)
        self.assertFalse(AssociationJoinRequest.objects.filter(name="انجمن اضافه").exists())


class AssociationJoinAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser("jadmin", "boss@x.ir", "pw12345!x")

    def setUp(self):
        cache.clear()
        self.client.force_login(self.su)
        self.changelist = reverse("admin:core_associationjoinrequest_changelist")

    def _join(self, **kw):
        data = dict(
            name="انجمن درخواستی",
            organization="دانشگاه نمونه",
            city="شیراز",
            contact_name="نماینده",
            contact_phone="09125551111",
            contact_email="rep@x.ir",
            description="معرفی درخواستی",
        )
        data.update(kw)
        return AssociationJoinRequest.objects.create(**data)

    def _act(self, action, *joins):
        return self.client.post(
            self.changelist,
            {"action": action, "_selected_action": [j.pk for j in joins]},
            follow=True,
        )

    def test_pages_render_and_add_is_forbidden(self):
        join = self._join()
        self.assertEqual(self.client.get(self.changelist).status_code, 200)
        change = reverse("admin:core_associationjoinrequest_change", args=[join.pk])
        self.assertEqual(self.client.get(change).status_code, 200)
        add = reverse("admin:core_associationjoinrequest_add")
        self.assertEqual(self.client.get(add).status_code, 403)

    def test_approve_creates_active_association_and_notifies_rep(self):
        join = self._join()
        self._act("approve_requests", join)
        join.refresh_from_db()
        self.assertEqual(join.status, AssociationJoinRequest.STATUS_APPROVED)
        self.assertEqual(join.reviewed_by, self.su)
        assoc = join.association
        self.assertIsNotNone(assoc)
        self.assertTrue(assoc.is_active)
        self.assertTrue(assoc.slug)
        self.assertEqual(assoc.contact_phone, "09125551111")
        self.assertEqual(assoc.city, "شیراز")
        self.assertEqual(assoc.description, "معرفی درخواستی")
        self.assertTrue(any(m.to == ["rep@x.ir"] for m in mail.outbox))

        rep = Client()
        rep.post(reverse("core:association_login"), {"phone": "09125551111"})
        self.assertEqual(rep.get(reverse("core:association_panel")).status_code, 200)

    def test_approve_skips_name_or_phone_clash(self):
        mk_assoc("انجمن درخواستی")  # نام تکراری
        join = self._join()
        self._act("approve_requests", join)
        join.refresh_from_db()
        self.assertEqual(join.status, AssociationJoinRequest.STATUS_PENDING)
        self.assertIsNone(join.association)

        join2 = self._join(name="نام کاملاً دیگر", contact_phone="09125552222")
        mk_assoc("انجمن با شماره", contact_phone="09125552222")
        self._act("approve_requests", join2)
        join2.refresh_from_db()
        self.assertEqual(join2.status, AssociationJoinRequest.STATUS_PENDING)

    def test_reject_marks_rejected_and_notifies_rep(self):
        join = self._join()
        self._act("reject_requests", join)
        join.refresh_from_db()
        self.assertEqual(join.status, AssociationJoinRequest.STATUS_REJECTED)
        self.assertIsNone(join.association)
        self.assertFalse(Association.objects.filter(name="انجمن درخواستی").exists())
        self.assertTrue(any(m.to == ["rep@x.ir"] for m in mail.outbox))

    def test_already_reviewed_requests_are_not_processed_twice(self):
        join = self._join()
        self._act("approve_requests", join)
        count_after_first = Association.objects.count()
        self._act("approve_requests", join)
        self._act("reject_requests", join)
        join.refresh_from_db()
        self.assertEqual(join.status, AssociationJoinRequest.STATUS_APPROVED)
        self.assertEqual(Association.objects.count(), count_after_first)


class AssociationNotificationTests(TestCase):
    PHONE = "09121112233"

    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser("nroot", "boss@x.ir", "pw12345!x")

    def setUp(self):
        cache.clear()
        self.assoc = mk_assoc(
            "انجمن اعلان", contact_phone=self.PHONE, contact_email="rep@x.ir"
        )
        self.panel = reverse("core:association_panel")

    def _login(self):
        self.client.post(reverse("core:association_login"), {"phone": self.PHONE})

    def _subjects(self):
        return [m.subject for m in mail.outbox]

    def test_new_post_notifies_admins(self):
        self._login()
        self.client.post(
            self.panel,
            {
                "action": "save_post",
                "kind": AssociationPost.KIND_POSTER,
                "title": "عنوان اعلان‌شده",
                "body": "متن",
                "external_url": "",
            },
        )
        self.assertTrue(any("عنوان اعلان‌شده" in s for s in self._subjects()))
        self.assertTrue(all(m.to == ["boss@x.ir"] for m in mail.outbox))

    def test_unchanged_resubmit_does_not_notify(self):
        post = AssociationPost.objects.create(
            association=self.assoc,
            kind=AssociationPost.KIND_POSTER,
            title="ثابت",
            body="متن",
            status=AssociationPost.MODERATION_APPROVED,
        )
        self._login()
        self.client.post(
            self.panel,
            {
                "action": "save_post",
                "post_id": post.pk,
                "kind": post.kind,
                "title": post.title,
                "body": post.body,
                "external_url": "",
            },
        )
        self.assertEqual(mail.outbox, [])

    def test_collaboration_request_notifies_admins(self):
        self._login()
        self.client.post(
            self.panel,
            {
                "action": "create_collab",
                "topic": AssociationCollaborationRequest.TOPIC_JOINT_COURSE,
                "title": "پیشنهاد اعلان‌شده",
                "description": "جزئیات",
            },
        )
        self.assertTrue(any("پیشنهاد اعلان‌شده" in s for s in self._subjects()))

    @override_settings(ASSOCIATION_NOTIFY_EMAILS=["team@x.ir", "ops@x.ir"])
    def test_configured_recipients_override_superusers(self):
        self._login()
        self.client.post(
            self.panel,
            {
                "action": "create_collab",
                "topic": AssociationCollaborationRequest.TOPIC_JOINT_COURSE,
                "title": "پیشنهاد دوم",
                "description": "جزئیات",
            },
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["team@x.ir", "ops@x.ir"])

    def test_no_recipients_means_no_mail_and_no_error(self):
        User.objects.filter(is_superuser=True).update(email="")
        self._login()
        resp = self.client.post(
            self.panel,
            {
                "action": "create_collab",
                "topic": AssociationCollaborationRequest.TOPIC_JOINT_COURSE,
                "title": "بدون گیرنده",
                "description": "جزئیات",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(mail.outbox, [])

    # ---- اعلان به نماینده ----
    def _post(self, title="پست بررسی", status=AssociationPost.MODERATION_PENDING):
        return AssociationPost.objects.create(
            association=self.assoc,
            kind=AssociationPost.KIND_POSTER,
            title=title,
            body="متن",
            status=status,
        )

    def test_approving_post_notifies_representative(self):
        self.client.force_login(self.su)
        post = self._post("پست تأییدشونده")
        self.client.post(
            reverse("admin:core_associationpost_changelist"),
            {"action": "approve_posts", "_selected_action": [post.pk]},
            follow=True,
        )
        self.assertTrue(
            any(m.to == ["rep@x.ir"] and "تأیید شد" in m.subject for m in mail.outbox)
        )

    def test_rejecting_post_with_reason_includes_reason(self):
        self.client.force_login(self.su)
        post = self._post("پست ردشونده")
        self.client.post(
            reverse("admin:core_associationpost_change", args=[post.pk]),
            {
                "association": self.assoc.pk,
                "kind": post.kind,
                "title": post.title,
                "body": post.body,
                "external_url": "",
                "status": AssociationPost.MODERATION_REJECTED,
                "rejection_reason": "کیفیت تصویر پایین است",
                "is_published": "on",
            },
        )
        rep_mails = [m for m in mail.outbox if m.to == ["rep@x.ir"]]
        self.assertEqual(len(rep_mails), 1)
        self.assertIn("کیفیت تصویر پایین است", rep_mails[0].body)

    def test_no_email_to_representative_without_contact_email(self):
        self.assoc.contact_email = ""
        self.assoc.save()
        self.client.force_login(self.su)
        post = self._post("پست بدون ایمیل")
        self.client.post(
            reverse("admin:core_associationpost_changelist"),
            {"action": "approve_posts", "_selected_action": [post.pk]},
            follow=True,
        )
        self.assertEqual(mail.outbox, [])

    def test_collaboration_reply_notifies_representative(self):
        self.client.force_login(self.su)
        req = AssociationCollaborationRequest.objects.create(
            association=self.assoc,
            topic=AssociationCollaborationRequest.TOPIC_JOINT_COURSE,
            title="درخواست پاسخ‌داده",
            description="جزئیات",
        )
        self.client.post(
            reverse("admin:core_associationcollaborationrequest_change", args=[req.pk]),
            {
                "association": self.assoc.pk,
                "topic": req.topic,
                "title": req.title,
                "description": req.description,
                "status": AssociationCollaborationRequest.STATUS_APPROVED,
                "admin_reply": "هفته‌ی آینده تماس می‌گیریم",
            },
        )
        rep_mails = [m for m in mail.outbox if m.to == ["rep@x.ir"]]
        self.assertEqual(len(rep_mails), 1)
        self.assertIn("هفته‌ی آینده تماس می‌گیریم", rep_mails[0].body)


# ═══════════════════════════════════════════════════════════════
#  مرحله ۵: صفحه‌ی پست و گفت‌وگوی نمایندگان انجمن‌ها
# ═══════════════════════════════════════════════════════════════

APPROVED_ = AssociationPost.MODERATION_APPROVED
PENDING_ = AssociationPost.MODERATION_PENDING
REJECTED_ = AssociationPost.MODERATION_REJECTED


class AssociationCommentTests(TestCase):
    PHONE1 = "09121110001"
    PHONE2 = "09121110002"

    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser("croot", "boss@x.ir", "pw12345!x")

    def setUp(self):
        cache.clear()
        self.a1 = mk_assoc("انجمن مالک", contact_phone=self.PHONE1, contact_email="owner@x.ir")
        self.a2 = mk_assoc("انجمن نظردهنده", contact_phone=self.PHONE2)
        self.post = self._post()
        self.url = reverse("core:association_post_detail", args=[self.post.pk])
        self.rep1 = Client()
        self.rep2 = Client()
        self.rep1.post(reverse("core:association_login"), {"phone": self.PHONE1})
        self.rep2.post(reverse("core:association_login"), {"phone": self.PHONE2})

    def _post(self, title="پست گفت‌وگو", status=APPROVED_, assoc=None, **kw):
        return AssociationPost.objects.create(
            association=assoc or self.a1,
            kind=AssociationPost.KIND_POSTER,
            title=title,
            body="متن پست",
            status=status,
            **kw,
        )

    def _comment(self, author=None, body="نظر آزمایشی", status=APPROVED_):
        return AssociationPostComment.objects.create(
            post=self.post, author=author or self.a2, body=body, status=status
        )

    def _add(self, client, body="سلام، پیشنهاد همکاری داریم"):
        return client.post(self.url, {"action": "add_comment", "body": body})

    # ---- دسترسی صفحه ----
    def test_public_post_page_renders_for_guest_without_comments(self):
        self._comment(body="متن محرمانه‌ی نظر")
        resp = Client().get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "پست گفت‌وگو")
        self.assertContains(resp, "فقط برای نمایندگان")
        self.assertNotContains(resp, "متن محرمانه‌ی نظر")

    def test_comments_visible_to_logged_in_representative(self):
        self._comment(body="نظر برای نمایندگان")
        self.assertContains(self.rep1.get(self.url), "نظر برای نمایندگان")

    def test_non_public_posts_are_404_for_get_and_post(self):
        for status, kw in (
            (PENDING_, {}),
            (REJECTED_, {}),
            (APPROVED_, {"is_published": False}),
        ):
            p = self._post("غیرعمومی", status=status, **kw)
            url = reverse("core:association_post_detail", args=[p.pk])
            self.assertEqual(self.rep2.get(url).status_code, 404)
            self.assertEqual(
                self.rep2.post(url, {"action": "add_comment", "body": "سلام سلام"}).status_code,
                404,
            )
        self.assertEqual(
            Client().get(reverse("core:association_post_detail", args=[999999])).status_code, 404
        )

    def test_inactive_association_post_is_404(self):
        self.a1.is_active = False
        self.a1.save()
        self.assertEqual(Client().get(self.url).status_code, 404)

    # ---- ثبت نظر ----
    def test_representative_can_comment_and_owner_is_emailed(self):
        resp = self._add(self.rep2, "نظر تازه‌ی انجمن دوم")
        self.assertEqual(resp.status_code, 302)
        c = AssociationPostComment.objects.get()
        self.assertEqual(c.author, self.a2)
        self.assertEqual(c.status, APPROVED_)
        self.assertContains(self.rep1.get(self.url), "نظر تازه‌ی انجمن دوم")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["owner@x.ir"])

    def test_commenting_on_own_post_sends_no_email(self):
        self._add(self.rep1, "جواب خودم")
        self.assertEqual(AssociationPostComment.objects.count(), 1)
        self.assertEqual(mail.outbox, [])

    def test_guest_cannot_comment(self):
        resp = Client().post(self.url, {"action": "add_comment", "body": "نظر مهمان"})
        self.assertRedirects(
            resp, reverse("core:association_login"), fetch_redirect_response=False
        )
        self.assertFalse(AssociationPostComment.objects.exists())

    def test_empty_or_too_long_comment_is_rejected(self):
        from core import views_association as va

        self.assertEqual(self._add(self.rep2, " ").status_code, 200)
        too_long = "ا" * (va.COMMENT_MAX_LENGTH + 1)
        self.assertEqual(self._add(self.rep2, too_long).status_code, 200)
        self.assertFalse(AssociationPostComment.objects.exists())

    def test_comments_are_rate_limited_per_association(self):
        from core import views_association as va

        for i in range(va.COMMENT_MAX_PER_HOUR):
            self._add(self.rep2, f"نظر شماره {i}")
        self._add(self.rep2, "نظر اضافه")
        self.assertEqual(AssociationPostComment.objects.count(), va.COMMENT_MAX_PER_HOUR)
        # انجمن دیگر محدود نشده است
        self._add(self.rep1, "نظر انجمن اول")
        self.assertEqual(
            AssociationPostComment.objects.count(), va.COMMENT_MAX_PER_HOUR + 1
        )

    def test_comment_html_is_escaped(self):
        self._add(self.rep2, "<script>alert(1)</script> سلام")
        page = self.rep1.get(self.url)
        self.assertNotContains(page, "<script>alert(1)</script>")
        self.assertContains(page, "&lt;script&gt;")

    # ---- حذف ----
    def test_author_can_delete_own_comment_only(self):
        mine = self._comment(author=self.a2, body="نظر من")
        r = self.rep2.post(self.url, {"action": "delete_comment", "comment_id": mine.pk})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(AssociationPostComment.objects.filter(pk=mine.pk).exists())

        other = self._comment(author=self.a2, body="نظر انجمن دوم")
        r = self.rep1.post(self.url, {"action": "delete_comment", "comment_id": other.pk})
        self.assertEqual(r.status_code, 404)
        self.assertTrue(AssociationPostComment.objects.filter(pk=other.pk).exists())

    # ---- تأیید ادمین (اختیاری) ----
    def _require_approval(self):
        turn_on_features(comments_require_approval=True)

    def test_with_approval_required_comment_is_pending_and_hidden_from_others(self):
        self._require_approval()
        self._add(self.rep2, "نظر منتظر تأیید")
        c = AssociationPostComment.objects.get()
        self.assertEqual(c.status, PENDING_)
        self.assertContains(self.rep2.get(self.url), "نظر منتظر تأیید")  # نویسنده می‌بیند
        self.assertNotContains(self.rep1.get(self.url), "نظر منتظر تأیید")
        # به ادمین اعلان می‌رود، نه به مالک پست
        self.assertEqual([m.to for m in mail.outbox], [["boss@x.ir"]])

    def test_admin_approve_and_hide_actions(self):
        c = self._comment(status=PENDING_, body="نظر برای بررسی")
        self.client.force_login(self.su)
        changelist = reverse("admin:core_associationpostcomment_changelist")
        self.client.post(
            changelist, {"action": "approve_comments", "_selected_action": [c.pk]}, follow=True
        )
        c.refresh_from_db()
        self.assertEqual(c.status, APPROVED_)
        self.assertContains(self.rep1.get(self.url), "نظر برای بررسی")

        self.client.post(
            changelist, {"action": "hide_comments", "_selected_action": [c.pk]}, follow=True
        )
        c.refresh_from_db()
        self.assertEqual(c.status, REJECTED_)
        self.assertNotContains(self.rep1.get(self.url), "نظر برای بررسی")

    def test_staff_sees_all_comments_including_hidden(self):
        self._comment(status=REJECTED_, body="نظر مخفی برای ادمین")
        staff = User.objects.create_user("stf", "s@x.ir", "pw12345!x", is_staff=True)
        c = Client()
        c.force_login(staff)
        self.assertContains(c.get(self.url), "نظر مخفی برای ادمین")

    def test_hidden_comment_not_shown_to_author_or_others(self):
        self._comment(author=self.a2, status=REJECTED_, body="نظر رد شده")
        self.assertNotContains(self.rep1.get(self.url), "نظر رد شده")
        self.assertNotContains(self.rep2.get(self.url), "نظر رد شده")

    # ---- لینک‌ها و ادمین ----
    def test_board_and_society_pages_link_to_post_page(self):
        self.assertContains(Client().get(reverse("core:association_list")), self.url)
        self.assertContains(Client().get(self.a1.get_absolute_url()), self.url)

    def test_admin_pages_render(self):
        c = self._comment()
        self.client.force_login(self.su)
        self.assertEqual(
            self.client.get(reverse("admin:core_associationpostcomment_changelist")).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                reverse("admin:core_associationpostcomment_change", args=[c.pk])
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse("admin:core_associationpostcomment_add")).status_code, 403
        )

    def test_deleting_post_or_association_cascades_comments(self):
        self._comment()
        self.post.delete()
        self.assertFalse(AssociationPostComment.objects.exists())


# ═══════════════════════════════════════════════════════════════
#  مرحله ۶: محدودیت کد به دوره/وبینار مشخص، آمار ریز، رفع N+1
# ═══════════════════════════════════════════════════════════════

_student_seq = itertools.count(1)


def mk_student():
    n = next(_student_seq)
    return Student.objects.create(
        name=f"دانشجوی شماره {n}", age=20, phone_number=f"0914{n:07d}", reshte="x"
    )


def mk_bootcamp(title, slug, price=1_000_000):
    return Bootcamp.objects.create(
        title=title, slug=slug, summary="s", description="d", price=price, is_active=True
    )


def mk_webinar(title, slug, price=200_000):
    return Webinar.objects.create(
        title=title,
        slug=slug,
        summary="s",
        description="d",
        speaker_name="x",
        starts_at=timezone.now() + datetime.timedelta(days=3),
        capacity=100,
        price=price,
        is_active=True,
    )


class DiscountRestrictionTests(TestCase):
    def setUp(self):
        self.bc_a = mk_bootcamp("دوره الف", "r-bc-a")
        self.bc_b = mk_bootcamp("دوره ب", "r-bc-b")
        self.w_a = mk_webinar("وبینار الف", "r-w-a")
        self.w_b = mk_webinar("وبینار ب", "r-w-b")
        self.st = mk_student()
        self.enr_a = Enrollment.objects.create(student=self.st, bootcamp=self.bc_a)
        self.enr_b = Enrollment.objects.create(student=self.st, bootcamp=self.bc_b)
        self.reg_a = WebinarRegistration.objects.create(
            webinar=self.w_a, student=self.st, amount_due=200_000
        )
        self.reg_b = WebinarRegistration.objects.create(
            webinar=self.w_b, student=self.st, amount_due=200_000
        )

    def test_unrestricted_code_works_for_every_course_and_webinar(self):
        mk_code(None, "OPEN-C", "course")
        mk_code(None, "OPEN-W", "webinar")
        self.assertEqual(discounts.quote("OPEN-C", self.enr_a)["discount"], 200_000)
        self.assertEqual(discounts.quote("OPEN-C", self.enr_b)["discount"], 200_000)
        self.assertEqual(discounts.quote("OPEN-W", self.reg_a)["discount"], 40_000)
        self.assertEqual(discounts.quote("OPEN-W", self.reg_b)["discount"], 40_000)

    def test_restricted_course_code_only_for_selected_courses(self):
        code = mk_code(None, "ONLY-A", "course")
        code.allowed_bootcamps.add(self.bc_a)
        self.assertEqual(discounts.quote("ONLY-A", self.enr_a)["final"], 800_000)
        with self.assertRaises(discounts.DiscountError) as e:
            discounts.quote("ONLY-A", self.enr_b)
        self.assertEqual(str(e.exception), discounts.MSG_NOT_FOR_COURSE)

    def test_code_can_allow_several_courses(self):
        code = mk_code(None, "A-AND-B", "course")
        code.allowed_bootcamps.add(self.bc_a, self.bc_b)
        discounts.quote("A-AND-B", self.enr_a)
        discounts.quote("A-AND-B", self.enr_b)

    def test_restricted_webinar_code_only_for_selected_webinars(self):
        code = mk_code(None, "ONLY-WA", "webinar")
        code.allowed_webinars.add(self.w_a)
        self.assertEqual(discounts.quote("ONLY-WA", self.reg_a)["discount"], 40_000)
        with self.assertRaises(discounts.DiscountError) as e:
            discounts.quote("ONLY-WA", self.reg_b)
        self.assertEqual(str(e.exception), discounts.MSG_NOT_FOR_WEBINAR)

    def test_redeem_enforces_restriction_and_records_nothing(self):
        code = mk_code(None, "ONLY-A2", "course")
        code.allowed_bootcamps.add(self.bc_a)
        with self.assertRaises(discounts.DiscountError):
            discounts.redeem("ONLY-A2", self.enr_b)
        self.assertEqual(DiscountRedemption.objects.count(), 0)
        discounts.redeem("ONLY-A2", self.enr_a)
        self.assertEqual(DiscountRedemption.objects.count(), 1)

    def test_webinar_restriction_on_a_course_code_is_ignored(self):
        code = mk_code(None, "COURSE-X", "course")
        code.allowed_webinars.add(self.w_a)  # بی‌معنی برای کد دوره
        discounts.quote("COURSE-X", self.enr_b)

    def test_restriction_titles_and_annotated_used_count(self):
        code = mk_code(None, "TITLES", "course")
        self.assertEqual(code.restriction_titles(), [])
        code.allowed_bootcamps.add(self.bc_a)
        self.assertEqual(code.restriction_titles(), ["دوره الف"])
        discounts.redeem("TITLES", self.enr_a)
        annotated = DiscountCode.objects.annotate(
            redemptions_total=Count("redemptions")
        ).get(pk=code.pk)
        with self.assertNumQueries(0):
            self.assertEqual(annotated.used_count, 1)
        self.assertEqual(DiscountCode.objects.get(pk=code.pk).used_count, 1)


class DiscountAdminRestrictionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser("dadmin", "d@x.ir", "pw12345!x")

    def setUp(self):
        self.client.force_login(self.su)
        self.bc = mk_bootcamp("دوره ادمین", "adm-bc")
        self.w = mk_webinar("وبینار ادمین", "adm-w")

    def test_course_admin_shows_only_course_restriction_field(self):
        code = mk_code(None, "ADM-C", "course")
        resp = self.client.get(
            reverse("admin:core_coursediscountcode_change", args=[code.pk])
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "فقط برای این دوره‌ها")
        self.assertNotContains(resp, "فقط برای این وبینارها")

    def test_webinar_admin_shows_only_webinar_restriction_field(self):
        code = mk_code(None, "ADM-W", "webinar")
        resp = self.client.get(
            reverse("admin:core_webinardiscountcode_change", args=[code.pk])
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "فقط برای این وبینارها")
        self.assertNotContains(resp, "فقط برای این دوره‌ها")

    def test_create_restricted_course_code_via_admin(self):
        data = {
            "code": "NEWRESTRICT",
            "is_active": "on",
            "association": "",
            "kind": "percent",
            "value": "10",
            "max_uses": "5",
            "allowed_bootcamps": [self.bc.pk],
            **RED,
        }
        resp = self.client.post(reverse("admin:core_coursediscountcode_add"), data)
        self.assertEqual(resp.status_code, 302)
        code = DiscountCode.objects.get(code="NEWRESTRICT")
        self.assertEqual(code.scope, DiscountCode.SCOPE_COURSE)
        self.assertEqual(list(code.allowed_bootcamps.all()), [self.bc])

    def test_changelists_show_restriction_column(self):
        c1 = mk_code(None, "LIST-C", "course")
        c1.allowed_bootcamps.add(self.bc)
        mk_code(None, "LIST-W", "webinar")
        resp = self.client.get(reverse("admin:core_coursediscountcode_changelist"))
        self.assertContains(resp, "دوره ادمین")
        resp = self.client.get(reverse("admin:core_webinardiscountcode_changelist"))
        self.assertContains(resp, "LIST-W")


class AssociationCodeStatsTests(TestCase):
    PHONE = "09121112299"

    def setUp(self):
        cache.clear()
        self.assoc = mk_assoc("انجمن آمار", contact_phone=self.PHONE)
        self.code = mk_code(self.assoc, "STATS1", "course", max_uses=10)
        self.bc1 = mk_bootcamp("دوره الف", "s-bc1")
        self.bc2 = mk_bootcamp("دوره ب", "s-bc2")
        self.students = [mk_student() for _ in range(3)]
        for st, bc in zip(self.students, (self.bc1, self.bc1, self.bc2)):
            enr = Enrollment.objects.create(student=st, bootcamp=bc)
            discounts.redeem("STATS1", enr)

    def test_code_stats_numbers(self):
        s = association_stats.code_stats(self.code)
        self.assertEqual(s["used"], 3)
        self.assertEqual(s["discount_total"], 600_000)
        self.assertEqual(s["final_total"], 2_400_000)
        self.assertEqual(s["last_7_days"], 3)
        self.assertEqual(s["last_30_days"], 3)
        self.assertIsNotNone(s["last_use"])
        self.assertEqual(
            [(r["title"], r["n"]) for r in s["by_target"]],
            [("دوره الف", 2), ("دوره ب", 1)],
        )

    def test_old_redemptions_leave_recent_windows(self):
        old = DiscountRedemption.objects.filter(code=self.code).first()
        DiscountRedemption.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - datetime.timedelta(days=40)
        )
        s = association_stats.code_stats(self.code)
        self.assertEqual(s["used"], 3)
        self.assertEqual(s["last_7_days"], 2)
        self.assertEqual(s["last_30_days"], 2)

    def test_empty_code_stats(self):
        empty = mk_code(self.assoc, "STATS-W", "webinar")
        s = association_stats.code_stats(empty)
        self.assertEqual(s["used"], 0)
        self.assertEqual(s["discount_total"], 0)
        self.assertEqual(s["by_target"], [])
        self.assertIsNone(s["last_use"])

    def test_webinar_code_stats_group_by_webinar(self):
        wcode = mk_code(self.assoc, "STATS-W2", "webinar", value=50)
        w = mk_webinar("وبینار آمار", "s-w1")
        reg = WebinarRegistration.objects.create(
            webinar=w, student=mk_student(), amount_due=200_000
        )
        discounts.redeem("STATS-W2", reg)
        s = association_stats.code_stats(wcode)
        self.assertEqual(s["used"], 1)
        self.assertEqual(s["discount_total"], 100_000)
        self.assertEqual([(r["title"], r["n"]) for r in s["by_target"]], [("وبینار آمار", 1)])

    def _panel(self):
        c = Client()
        c.post(reverse("core:association_login"), {"phone": self.PHONE})
        return c.get(reverse("core:association_panel"))

    def test_panel_shows_breakdown_and_totals_without_personal_data(self):
        resp = self._panel()
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "دوره الف")
        self.assertContains(resp, "دوره ب")
        self.assertContains(resp, price_fa(600_000))
        self.assertContains(resp, price_fa(2_400_000))
        self.assertContains(resp, "همه‌ی دوره‌ها و بوت‌کمپ‌ها")
        for st in self.students:
            self.assertNotContains(resp, st.phone_number)
            self.assertNotContains(resp, st.name)

    def test_panel_shows_restriction(self):
        self.code.allowed_bootcamps.add(self.bc1)
        self.assertContains(self._panel(), "فقط برای «دوره الف»")

    def test_panel_for_unused_code(self):
        DiscountRedemption.objects.all().delete()
        self.assertContains(self._panel(), "هنوز کسی از این کد استفاده نکرده است")


class DiscountQueryCountTests(TestCase):
    """تعداد کوئری لیست‌های ادمین با زیاد شدن ردیف‌ها زیاد نشود (رفع N+1)."""

    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser("qroot", "q@x.ir", "pw12345!x")

    def setUp(self):
        self.client.force_login(self.su)
        self.webinar = mk_webinar("وبینار کوئری", "q-w")
        self._i = 0

    def _build(self, n):
        for _ in range(n):
            self._i += 1
            assoc = mk_assoc(f"انجمن کوئری {self._i}")
            code = mk_code(assoc, f"QC{self._i}", "webinar")
            code.allowed_webinars.add(self.webinar)
            reg = WebinarRegistration.objects.create(
                webinar=self.webinar, student=mk_student(), amount_due=200_000
            )
            discounts.redeem(code.code, reg)

    def _queries(self, url):
        with CaptureQueriesContext(connection) as ctx:
            resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        return len(ctx)

    def test_association_changelist_query_count_is_constant(self):
        url = reverse("admin:core_association_changelist")
        self._build(2)
        few = self._queries(url)
        self._build(5)
        many = self._queries(url)
        self.assertEqual(few, many)

    def test_webinar_discount_changelist_query_count_is_constant(self):
        url = reverse("admin:core_webinardiscountcode_changelist")
        self._build(2)
        few = self._queries(url)
        self._build(5)
        many = self._queries(url)
        self.assertEqual(few, many)

    def test_association_changelist_shows_total_uses(self):
        self._build(1)
        resp = self.client.get(reverse("admin:core_association_changelist"))
        self.assertContains(resp, "انجمن کوئری 1")


# ═══════════════════════════════════════════════════════════════
#  داده‌ی نمونه‌ی هم‌زمان (seed_community_demo) + تست دود روی همه‌ی صفحه‌ها
# ═══════════════════════════════════════════════════════════════


class CommunityDemoSeedTests(TestCase):
    """seed را یک بار اجرا می‌کند و روی داده‌ی واقعی‌اش همه‌ی صفحه‌ها را می‌سنجد."""

    with_features = False  # هاب را خود seed می‌سازد (با --features)

    @classmethod
    def setUpClass(cls):
        cls._media_dir = tempfile.mkdtemp(prefix="parsex-media-")
        cls._override = override_settings(MEDIA_ROOT=cls._media_dir, DEBUG=True)
        cls._override.enable()
        try:
            super().setUpClass()
        except Exception:
            cls._override.disable()
            shutil.rmtree(cls._media_dir, ignore_errors=True)
            raise

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._override.disable()
        shutil.rmtree(cls._media_dir, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        call_command("seed_community_demo", "--features")
        cls.su = User.objects.create_superuser("seedroot", "seed@x.ir", "pw12345!x")

    def setUp(self):
        cache.clear()

    # ---- شمارش داده ----
    def test_counts(self):
        assocs = Association.objects.filter(note=cd.MARKER)
        self.assertEqual(assocs.count(), len(cd.ASSOCIATIONS))
        self.assertEqual(assocs.filter(is_active=True).count(), 6)
        self.assertEqual(Bootcamp.objects.filter(slug__startswith=cd.PREFIX).count(), 3)
        self.assertEqual(Webinar.objects.filter(slug__startswith=cd.PREFIX).count(), 8)
        self.assertEqual(DiscountCode.objects.filter(code__startswith=cd.CODE_PREFIX).count(), 9)
        self.assertEqual(Student.objects.filter(phone_number__startswith=cd.STUDENT_PHONE_PREFIX).count(), 12)
        self.assertEqual(AssociationPost.objects.filter(association__note=cd.MARKER).count(), 15)
        self.assertEqual(AssociationPostComment.objects.filter(post__association__note=cd.MARKER).count(), 8)
        self.assertEqual(AssociationJoinRequest.objects.filter(contact_phone__startswith="0916000330").count(), 3)
        self.assertIsNotNone(AssociationHubSettings.current())

    def test_post_statuses_and_public_visibility(self):
        qs = AssociationPost.objects.filter(association__note=cd.MARKER)
        self.assertEqual(qs.filter(status=PENDING_).count(), 2)
        self.assertEqual(qs.filter(status=REJECTED_).count(), 1)
        self.assertEqual(qs.filter(status=APPROVED_, is_published=False).count(), 1)
        self.assertEqual(AssociationPost.public().filter(association__note=cd.MARKER).count(), 11)

    def test_discount_scenarios(self):
        khu = DiscountCode.objects.get(code="CD-KHU-C")
        self.assertEqual(khu.used_count, 5)
        iut = DiscountCode.objects.get(code="CD-IUT-C")
        self.assertEqual(iut.used_count, iut.max_uses)  # ظرفیت پر
        expired = DiscountCode.objects.get(code="CD-TBZ-W")
        self.assertLess(expired.expires_at, timezone.now())
        restricted = DiscountCode.objects.get(code="CD-KHU-W")
        self.assertEqual(
            {w.slug for w in restricted.allowed_webinars.all()},
            {cd.PREFIX + "gamification-workshop", cd.PREFIX + "startup-weekend"},
        )
        # کد محدودشده روی وبینار دیگر رد می‌شود
        reg = WebinarRegistration.objects.create(
            webinar=Webinar.objects.get(slug=cd.PREFIX + "data-workshop"),
            student=mk_student(),
            amount_due=80_000,
        )
        with self.assertRaises(discounts.DiscountError) as e:
            discounts.quote("CD-KHU-W", reg)
        self.assertEqual(str(e.exception), discounts.MSG_NOT_FOR_WEBINAR)

    def test_webinar_scenarios(self):
        weekend = Webinar.objects.get(slug=cd.PREFIX + "startup-weekend")
        self.assertTrue(weekend.is_multi_day)
        self.assertEqual(weekend.associations.count(), 3)
        full = Webinar.objects.get(slug=cd.PREFIX + "full-capacity")
        self.assertEqual(full.registrations.filter(status="confirmed").count(), full.capacity)
        past = Webinar.objects.get(slug=cd.PREFIX + "past-joint")
        self.assertTrue(past.recording_url)
        self.assertTrue(past.certificate_template)
        self.assertFalse(Webinar.objects.get(slug=cd.PREFIX + "no-association").associations.exists())
        self.assertFalse(Webinar.objects.get(slug=cd.PREFIX + "inactive-joint").is_active)

    def test_stats_for_panel(self):
        khu = DiscountCode.objects.get(code="CD-KHU-C")
        s = association_stats.code_stats(khu)
        self.assertEqual(s["used"], 5)
        self.assertEqual(s["last_7_days"], 3)
        self.assertEqual(s["last_30_days"], 5)

    # ---- تست دود روی همه‌ی صفحه‌های عمومی و پنل ----
    def test_public_pages_render(self):
        c = Client()
        resp = c.get(reverse("core:association_list"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["stats"]["associations"], 6)
        self.assertNotContains(resp, "انجمن علمی نمونه‌ی غیرفعال")
        for spec in cd.ASSOCIATIONS:
            a = Association.objects.get(name=spec["name"])
            r = c.get(a.get_absolute_url())
            if spec.get("active", True):
                self.assertEqual(r.status_code, 200, spec["name"])
                self.assertContains(resp, spec["name"])
            else:
                self.assertEqual(r.status_code, 404)
        for url in ("association_join", "association_login"):
            self.assertEqual(c.get(reverse(f"core:{url}")).status_code, 200, url)

    def test_post_pages(self):
        c = Client()
        for p in AssociationPost.objects.filter(association__note=cd.MARKER):
            r = c.get(reverse("core:association_post_detail", args=[p.pk]))
            self.assertEqual(r.status_code, 200 if p.is_public else 404, p.title)

    def test_course_and_webinar_pages_show_partners(self):
        c = Client()
        for name in ("home", "bootcamp_list"):
            self.assertContains(c.get(reverse(f"core:{name}")), "با همکاری")
        py = c.get(reverse("core:bootcamp_detail", args=[cd.PREFIX + "python-basic"]))
        self.assertContains(py, "با همکاری")
        solo = c.get(reverse("core:bootcamp_detail", args=[cd.PREFIX + "solo-course"]))
        self.assertNotContains(solo, 'class="partner-chip"')

        student = Student.objects.get(phone_number=f"{cd.STUDENT_PHONE_PREFIX}0001")
        session = self.client.session
        session["auth_student_id"] = student.pk
        session.save()
        lst = self.client.get(reverse("core:webinar_list"))
        self.assertEqual(lst.status_code, 200)
        self.assertContains(lst, "استارتاپ‌ویکند")
        self.assertNotContains(lst, "وبینار غیرفعال (نباید دیده شود)")
        for w in Webinar.objects.filter(slug__startswith=cd.PREFIX, is_active=True):
            self.assertEqual(
                self.client.get(reverse("core:webinar_detail", args=[w.slug])).status_code, 200, w.slug
            )

    def test_every_active_rep_can_open_panel_inactive_cannot(self):
        for spec in cd.ASSOCIATIONS:
            c = Client()
            c.post(reverse("core:association_login"), {"phone": spec["phone"]})
            panel = c.get(reverse("core:association_panel"))
            if spec.get("active", True):
                self.assertEqual(panel.status_code, 200, spec["name"])
                self.assertContains(panel, spec["name"])
            else:
                self.assertEqual(panel.status_code, 302)

    def test_panel_context_and_codes(self):
        c = Client()
        c.post(reverse("core:association_login"), {"phone": "09160002201"})
        panel = c.get(reverse("core:association_panel"))
        self.assertContains(panel, "CD-KHU-C")
        self.assertContains(panel, "CD-KHU-W")
        self.assertEqual(panel.context["joint_total"], 4)  # 2 دوره + 2 وبینار فعال
        self.assertEqual(panel.context["post_stats"]["total"], 3)

        c2 = Client()
        c2.post(reverse("core:association_login"), {"phone": "09160002204"})  # اصفهان: کد پر
        panel2 = c2.get(reverse("core:association_panel"))
        self.assertEqual(panel2.context["course_code_info"]["percent"], 100)
        self.assertEqual(panel2.context["course_code_info"]["remaining_uses"], 0)
        self.assertContains(panel2, "دلیل رد: تصویر خارج از چارچوب")

    def test_comment_and_join_data_visible_in_ui(self):
        post = AssociationPost.objects.get(title="ثبت‌نام کارگاه گیمیفیکیشن آغاز شد")
        c = Client()
        c.post(reverse("core:association_login"), {"phone": "09160002202"})
        page = c.get(reverse("core:association_post_detail", args=[post.pk]))
        self.assertContains(page, "سخنران مهمان از تبریز")
        self.assertEqual(page.context["approved_count"], 3)

    def test_admin_changelists_render(self):
        self.client.force_login(self.su)
        for name in (
            "association", "associationpost", "associationpostcomment", "associationjoinrequest",
            "associationcollaborationrequest", "associationhubsettings",
            "coursediscountcode", "webinardiscountcode", "webinar", "bootcamp",
        ):
            r = self.client.get(reverse(f"admin:core_{name}_changelist"))
            self.assertEqual(r.status_code, 200, name)

    # ---- ایمنی و چرخه‌ی عمر ----
    def test_second_run_without_reset_does_not_duplicate(self):
        before = Association.objects.filter(note=cd.MARKER).count()
        call_command("seed_community_demo")
        self.assertEqual(Association.objects.filter(note=cd.MARKER).count(), before)

    def test_reset_rebuilds_and_purge_removes_everything(self):
        call_command("seed_community_demo", "--reset")
        self.assertEqual(Association.objects.filter(note=cd.MARKER).count(), len(cd.ASSOCIATIONS))
        self.assertEqual(Webinar.objects.filter(slug__startswith=cd.PREFIX).count(), 8)
        call_command("seed_community_demo", "--purge")
        self.assertFalse(Association.objects.filter(note=cd.MARKER).exists())
        self.assertFalse(Bootcamp.objects.filter(slug__startswith=cd.PREFIX).exists())
        self.assertFalse(Webinar.objects.filter(slug__startswith=cd.PREFIX).exists())
        self.assertFalse(DiscountCode.objects.filter(code__startswith=cd.CODE_PREFIX).exists())
        self.assertFalse(Student.objects.filter(phone_number__startswith=cd.STUDENT_PHONE_PREFIX).exists())
        self.assertFalse(AssociationJoinRequest.objects.filter(contact_phone__startswith="0916000330").exists())
        self.assertIsNone(AssociationHubSettings.current())

    def test_seed_without_features_flag_leaves_everything_coming_soon(self):
        self.assertEqual(get_features(), {"posts": True, "comments": True, "collab": True})
        call_command("seed_community_demo", "--reset")
        self.assertEqual(get_features(), {"posts": False, "comments": False, "collab": False})
        resp = Client().get(reverse("core:association_list"))
        self.assertContains(resp, "ax-soon")
        self.assertNotContains(resp, "ثبت‌نام کارگاه گیمیفیکیشن آغاز شد")

    @override_settings(DEBUG=False)
    def test_refuses_outside_debug(self):
        with self.assertRaises(CommandError):
            call_command("seed_community_demo", "--reset")
        self.assertTrue(Association.objects.filter(note=cd.MARKER).exists())


class AssociationUiHelpersTests(TestCase):
    def test_hue_is_stable_and_in_range(self):
        for pk in range(0, 30):
            self.assertIn(hue(pk), range(6))
        self.assertEqual(hue(7), hue(7))
        self.assertEqual(hue("bad"), 0)
        self.assertEqual(hue(None), 0)

    def test_monogram_skips_generic_words(self):
        self.assertEqual(monogram(Association(name="انجمن علمی مهندسی کامپیوتر")), "م")
        self.assertEqual(monogram(Association(name="انجمن علمی هوش مصنوعی")), "ه")
        self.assertEqual(monogram(Association(name="انجمن علمی")), "ا")
        self.assertEqual(monogram(Association(name="")), "؟")

    def test_avatar_shows_logo_or_monogram(self):
        a = mk_assoc("انجمن علمی مهندسی نرم‌افزار")
        resp = Client().get(a.get_absolute_url())
        self.assertContains(resp, "ax-avatar")
        self.assertContains(resp, ">م<")


class DirectoryAndPanelContextTests(TestCase):
    PHONE = "09121112244"

    def test_directory_stats_context(self):
        a = mk_assoc("انجمن آماری")
        bc = mk_bootcamp("دوره آماری", "ctx-bc")
        bc.associations.add(a)
        AssociationPost.objects.create(
            association=a, kind=AssociationPost.KIND_POSTER, title="پست آماری", body="x", status=APPROVED_
        )
        stats = Client().get(reverse("core:association_list")).context["stats"]
        self.assertEqual(stats, {"associations": 1, "joint": 1, "posts": 1})

    def test_panel_post_stats_and_percent(self):
        a = mk_assoc("انجمن پنل", contact_phone=self.PHONE)
        for status in (APPROVED_, PENDING_, PENDING_, REJECTED_):
            AssociationPost.objects.create(
                association=a, kind=AssociationPost.KIND_POSTER, title="p", body="x", status=status
            )
        code = mk_code(a, "PCT-1", "course", max_uses=4)
        for _ in range(3):
            discounts.redeem(
                "PCT-1",
                Enrollment.objects.create(student=mk_student(), bootcamp=mk_bootcamp(f"b{_}", f"pct-{_}")),
            )
        c = Client()
        c.post(reverse("core:association_login"), {"phone": self.PHONE})
        ctx = c.get(reverse("core:association_panel")).context
        self.assertEqual(
            ctx["post_stats"], {"total": 4, "approved": 1, "pending": 2, "rejected": 1}
        )
        self.assertEqual(ctx["course_code_info"]["percent"], 75)


# ═══════════════════════════════════════════════════════════════
#  حالت «به‌زودی»: پوستر/اطلاعیه، گفت‌وگو و درخواست همکاری فعلاً غیرفعال
# ═══════════════════════════════════════════════════════════════


class ComingSoonTests(TestCase):
    with_features = False
    PHONE = "09121112255"
    OTHER = "09121112256"

    @classmethod
    def setUpTestData(cls):
        cls.su = User.objects.create_superuser("soonroot", "soon@x.ir", "pw12345!x")

    def setUp(self):
        cache.clear()
        self.a1 = mk_assoc("انجمن بزودی", contact_phone=self.PHONE, contact_email="soon@example.com")
        self.a2 = mk_assoc("انجمن دوم", contact_phone=self.OTHER)
        self.post = AssociationPost.objects.create(
            association=self.a1, kind=AssociationPost.KIND_POSTER, title="پست آرشیوشده",
            body="متن", status=APPROVED_,
        )
        self.comment = AssociationPostComment.objects.create(
            post=self.post, author=self.a2, body="نظر قدیمی", status=APPROVED_
        )
        self.collab = AssociationCollaborationRequest.objects.create(
            association=self.a1, topic=AssociationCollaborationRequest.TOPIC_JOINT_COURSE,
            title="درخواست قدیمی", description="شرح",
        )
        self.panel = reverse("core:association_panel")

    def _login(self, phone=None):
        c = Client()
        c.post(reverse("core:association_login"), {"phone": phone or self.PHONE})
        return c

    # ---- پیش‌فرض ----
    def test_without_hub_everything_is_off(self):
        self.assertEqual(get_features(), {"posts": False, "comments": False, "collab": False})
        turn_on_features()
        self.assertEqual(get_features(), {"posts": True, "comments": True, "collab": True})

    # ---- صفحه‌های عمومی ----
    def test_directory_shows_teaser_instead_of_board(self):
        resp = Client().get(reverse("core:association_list"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "به‌زودی")
        self.assertContains(resp, "ax-soon")
        self.assertNotContains(resp, "پست آرشیوشده")
        self.assertNotContains(resp, "ax-chip")  # فیلتر بورد نیست
        self.assertContains(resp, "انجمن بزودی")  # خود انجمن‌ها همچنان دیده می‌شوند

    def test_association_page_keeps_events_but_hides_posts(self):
        bc = mk_bootcamp("دوره‌ی مشترک بزودی", "soon-bc")
        bc.associations.add(self.a1)
        resp = Client().get(self.a1.get_absolute_url())
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "دوره‌ی مشترک بزودی")
        self.assertContains(resp, "ax-soon")
        self.assertNotContains(resp, "پست آرشیوشده")

    def test_post_page_is_404_and_data_is_preserved(self):
        url = reverse("core:association_post_detail", args=[self.post.pk])
        self.assertEqual(Client().get(url).status_code, 404)
        self.assertEqual(self._login().get(url).status_code, 404)
        self.assertTrue(AssociationPost.objects.filter(pk=self.post.pk).exists())
        turn_on_features()
        self.assertEqual(Client().get(url).status_code, 200)

    def test_login_and_join_pages_show_soon_pills_only_when_off(self):
        for name in ("association_login", "association_join"):
            self.assertContains(Client().get(reverse(f"core:{name}")), "ax-soon-pill")
        turn_on_features()
        for name in ("association_login", "association_join"):
            self.assertNotContains(Client().get(reverse(f"core:{name}")), "ax-soon-pill")

    # ---- پنل ----
    def test_panel_marks_tabs_soon_and_keeps_codes_and_stats(self):
        code = mk_code(self.a1, "SOON-C", "course")
        panel = self._login().get(self.panel)
        self.assertEqual(panel.status_code, 200)
        self.assertContains(panel, "ax-tab--soon")
        self.assertContains(panel, "ax-soon__badge")
        self.assertContains(panel, code.code)
        self.assertContains(panel, "هنوز کسی از این کد استفاده نکرده است")
        self.assertNotContains(panel, "پست منتشرشده")
        self.assertNotContains(panel, "پست آرشیوشده")
        self.assertNotContains(panel, "درخواست قدیمی")
        self.assertNotContains(panel, "درخواست کد تخفیف ←")

    def test_panel_blocks_posting_editing_and_collab_requests(self):
        c = self._login()
        before_posts = AssociationPost.objects.count()
        before_collabs = AssociationCollaborationRequest.objects.count()

        resp = c.post(self.panel, {"action": "save_post", "kind": AssociationPost.KIND_POSTER,
                                   "title": "پست جدید ممنوع", "body": "x", "external_url": ""})
        self.assertRedirects(resp, self.panel + "#posts", fetch_redirect_response=False)
        self.assertTrue(any(COMING_SOON_MESSAGE in str(m) for m in get_messages(resp.wsgi_request)))

        c.post(self.panel, {"action": "toggle_post", "post_id": self.post.pk})
        c.post(self.panel, {"action": "delete_post", "post_id": self.post.pk})
        resp = c.post(self.panel, {"action": "create_collab",
                                   "topic": AssociationCollaborationRequest.TOPIC_JOINT_COURSE,
                                   "title": "درخواست ممنوع", "description": "x"})
        self.assertRedirects(resp, self.panel + "#collab", fetch_redirect_response=False)

        self.assertEqual(AssociationPost.objects.count(), before_posts)
        self.assertEqual(AssociationCollaborationRequest.objects.count(), before_collabs)
        self.post.refresh_from_db()
        self.assertTrue(self.post.is_published)

    def test_edit_post_param_is_ignored_when_posts_off(self):
        resp = self._login().get(self.panel, {"edit_post": self.post.pk})
        self.assertEqual(resp.status_code, 200)
        self.assertIsNone(resp.context["editing_post"])

    def test_admin_notifications_not_sent_for_blocked_actions(self):
        self._login().post(self.panel, {"action": "create_collab",
                                        "topic": AssociationCollaborationRequest.TOPIC_JOINT_COURSE,
                                        "title": "درخواست ممنوع", "description": "x"})
        self.assertEqual(mail.outbox, [])

    # ---- مستقل‌بودن کلیدها ----
    def test_comments_flag_is_independent_of_posts(self):
        turn_on_features(comments_enabled=False, collab_enabled=False)  # فقط پوستر روشن
        url = reverse("core:association_post_detail", args=[self.post.pk])
        c = self._login(self.OTHER)
        page = c.get(url)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "ax-soon")
        self.assertNotContains(page, "نظر قدیمی")
        c.post(url, {"action": "add_comment", "body": "نظر ممنوع"})
        self.assertFalse(AssociationPostComment.objects.filter(body="نظر ممنوع").exists())
        c.post(url, {"action": "delete_comment", "comment_id": self.comment.pk})
        self.assertTrue(AssociationPostComment.objects.filter(pk=self.comment.pk).exists())

    def test_collab_flag_is_independent_of_posts(self):
        turn_on_features(collab_enabled=False)  # پوستر و نظر روشن، همکاری خاموش
        c = self._login()
        c.post(self.panel, {"action": "create_collab",
                            "topic": AssociationCollaborationRequest.TOPIC_JOINT_COURSE,
                            "title": "همکاری ممنوع", "description": "x"})
        self.assertFalse(AssociationCollaborationRequest.objects.filter(title="همکاری ممنوع").exists())
        c.post(self.panel, {"action": "save_post", "kind": AssociationPost.KIND_POSTER,
                            "title": "پست مجاز", "body": "x", "external_url": ""})
        self.assertTrue(AssociationPost.objects.filter(title="پست مجاز").exists())

    def test_turning_features_on_restores_existing_content(self):
        turn_on_features()
        board = Client().get(reverse("core:association_list"))
        self.assertContains(board, "پست آرشیوشده")
        self.assertNotContains(board, "ax-soon__badge")
        page = self._login(self.OTHER).get(reverse("core:association_post_detail", args=[self.post.pk]))
        self.assertContains(page, "نظر قدیمی")
        panel = self._login().get(self.panel)
        self.assertContains(panel, "درخواست قدیمی")
        self.assertNotContains(panel, "ax-tab--soon")

    # ---- ادمین ----
    def test_hub_admin_exposes_feature_switches(self):
        hub = turn_on_features()
        self.client.force_login(self.su)
        resp = self.client.get(reverse("admin:core_associationhubsettings_change", args=[hub.pk]))
        self.assertEqual(resp.status_code, 200)
        for field in ("posts_enabled", "comments_enabled", "collab_enabled"):
            self.assertContains(resp, f'name="{field}"')

    # ---- تاریخ شمسی کارت کد تخفیف ----
    def test_code_expiry_is_shown_in_jalali(self):
        code = mk_code(self.a1, "JAL-C", "course")
        when = timezone.make_aware(datetime.datetime(2026, 3, 21, 12, 0))
        DiscountCode.objects.filter(pk=code.pk).update(expires_at=when)
        code.refresh_from_db()
        panel = self._login().get(self.panel)
        self.assertContains(panel, fa_date(code.expires_at, "fa"))
        self.assertNotContains(panel, "2026/03/21")
        self.assertNotContains(panel, "2026-03-21")

    def test_webinar_code_expiry_is_shown_in_jalali(self):
        code = mk_code(self.a1, "JAL-W", "webinar")
        when = timezone.make_aware(datetime.datetime(2026, 9, 23, 12, 0))
        DiscountCode.objects.filter(pk=code.pk).update(expires_at=when)
        code.refresh_from_db()
        panel = self._login().get(self.panel)
        self.assertContains(panel, fa_date(code.expires_at, "fa"))
        self.assertNotContains(panel, "2026/09/23")
