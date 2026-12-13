import datetime
import shutil
import tempfile
from io import BytesIO

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from core import discounts
from core.models import (Bootcamp, DiscountCode, DiscountRedemption, Enrollment, Student, Webinar,
                         WebinarDiscountCode, WebinarRegistration, CourseDiscountCode)

PRICE = 200_000
MEDIA = tempfile.mkdtemp()


def mk_student(n, code='0012345678'):
    return Student.objects.create(name=f'کاربر {n}', age=22, phone_number=f'0913000{n:04d}',
                                  national_code=code, reshte='x')


def tpl():
    b = BytesIO()
    Image.new('RGB', (1403, 992), 'white').save(b, 'JPEG')
    return SimpleUploadedFile('t.webp', b.getvalue(), content_type='image/jpeg')


def mk_webinar(slug='w1', days=5, price=PRICE, **kw):
    d = dict(title='وبینار ' + slug, slug=slug, summary='s', description='d', kind='online',
             speaker_name='استاد', starts_at=timezone.now() + datetime.timedelta(days=days),
             capacity=5, price=price)
    d.update(kw)
    return Webinar.objects.create(**d)


def mk_code(code='WOFF', scope='webinar', **kw):
    kw.setdefault('kind', 'percent'); kw.setdefault('value', 50); kw.setdefault('max_uses', 5)
    return DiscountCode.objects.create(code=code, scope=scope, **kw)


@override_settings(MEDIA_ROOT=MEDIA)
class Base(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.s = mk_student(1)
        self.w = mk_webinar()
        self.reg = WebinarRegistration.objects.create(webinar=self.w, student=self.s, amount_due=PRICE)

    def login(self, st=None):
        sess = self.client.session
        sess['auth_student_id'] = (st or self.s).pk
        sess.save()

    def pay_url(self):
        return reverse('core:webinar_payment', args=[self.w.slug])


class ScopeTests(Base):
    def test_default_scope_is_course_and_proxies_filter(self):
        c = DiscountCode.objects.create(code='C1', kind='percent', value=10)
        mk_code('W1')
        self.assertEqual(c.scope, 'course')
        self.assertEqual(list(CourseDiscountCode.objects.values_list('code', flat=True)), ['C1'])
        self.assertEqual(list(WebinarDiscountCode.objects.values_list('code', flat=True)), ['W1'])

    def test_course_code_rejected_for_webinar_and_vice_versa(self):
        mk_code('CC', scope='course')
        with self.assertRaises(discounts.DiscountError) as e:
            discounts.quote('CC', self.reg)
        self.assertEqual(str(e.exception), discounts.MSG_COURSE_ONLY)
        mk_code('WW')
        bc = Bootcamp.objects.create(title='د', slug='d', price=1000, is_active=True)
        enr = Enrollment.objects.create(student=mk_student(2), bootcamp=bc, is_active=False)
        with self.assertRaises(discounts.DiscountError) as e:
            discounts.quote('WW', enr)
        self.assertEqual(str(e.exception), discounts.MSG_WEBINAR_ONLY)

    def test_webinar_quote_and_redeem(self):
        mk_code('WW', value=25)
        q = discounts.quote('ww', self.reg)
        self.assertEqual((q['total'], q['discount'], q['final']), (PRICE, 50_000, 150_000))
        discounts.redeem('WW', self.reg)
        self.assertEqual(self.reg.discount_redemption.final_amount, 150_000)

    def test_admin_pages_and_scope_saved(self):
        from django.contrib.auth.models import User
        User.objects.create_superuser('a', 'a@a.a', 'p')
        self.client.login(username='a', password='p')
        for n in ('coursediscountcode', 'webinardiscountcode', 'coursediscountredemption',
                  'webinardiscountredemption'):
            self.assertEqual(self.client.get(reverse(f'admin:core_{n}_changelist')).status_code, 200)
        r = self.client.post(reverse('admin:core_webinardiscountcode_add'),
                             {'code': 'new1', 'is_active': 'on', 'kind': 'percent', 'value': 10,
                              'max_uses': 3, 'redemptions-TOTAL_FORMS': 0, 'redemptions-INITIAL_FORMS': 0})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(DiscountCode.objects.get(code='NEW1').scope, 'webinar')
        r = self.client.get(reverse('admin:core_coursediscountcode_changelist'))
        self.assertEqual(r.context['cl'].result_count, 0)
        r = self.client.get(reverse('admin:core_webinardiscountcode_changelist'))
        self.assertEqual(r.context['cl'].result_count, 1)


class PaymentTests(Base):
    def post(self, **data):
        self.login()
        return self.client.post(self.pay_url(), data)

    def test_preview_json(self):
        mk_code('WW')
        self.login()
        r = self.client.post(reverse('core:webinar_discount', args=[self.w.slug]), {'discount_code': 'ww'})
        j = r.json()
        self.assertTrue(j['ok']); self.assertEqual(j['final'], 100_000)
        self.assertFalse(DiscountRedemption.objects.exists())

    def test_preview_wrong_scope(self):
        mk_code('CC', scope='course')
        self.login()
        r = self.client.post(reverse('core:webinar_discount', args=[self.w.slug]), {'discount_code': 'CC'})
        self.assertEqual(r.status_code, 400)

    def test_paid_with_discount(self):
        mk_code('WW')
        self.post(discount_code='WW', tracking_code='123456')
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.amount_due, 100_000)
        self.assertEqual(self.reg.tracking_code, '123456')
        self.assertTrue(self.reg.is_pending)
        self.assertEqual(DiscountRedemption.objects.count(), 1)

    def test_full_discount_confirms_without_tracking(self):
        mk_code('FREE', value=100)
        self.post(discount_code='FREE')
        self.reg.refresh_from_db()
        self.assertTrue(self.reg.is_confirmed)
        self.assertEqual(len(self.reg.reservation_code), 8)
        self.assertEqual(self.reg.amount_due, 0)

    def test_no_code_requires_tracking(self):
        self.post(tracking_code='')
        self.reg.refresh_from_db()
        self.assertFalse(self.reg.tracking_code)

    def test_course_code_blocked_on_post(self):
        mk_code('CC', scope='course')
        r = self.post(discount_code='CC', tracking_code='123456')
        self.assertContains(r, 'مخصوص دوره')
        self.reg.refresh_from_db()
        self.assertFalse(self.reg.tracking_code)

    def test_capacity_of_code(self):
        mk_code('ONE', max_uses=1)
        s2 = mk_student(2)
        r2 = WebinarRegistration.objects.create(webinar=self.w, student=s2, amount_due=PRICE)
        discounts.redeem('ONE', r2)
        r = self.post(discount_code='ONE', tracking_code='123456')
        self.assertContains(r, 'ظرفیت')

    def test_cancel_releases_redemption(self):
        mk_code('WW')
        self.post(discount_code='WW', tracking_code='123456')
        self.client.post(reverse('core:webinar_cancel', args=[self.w.slug]))
        self.assertFalse(DiscountRedemption.objects.exists())

    def test_page_has_discount_box(self):
        self.login()
        self.assertContains(self.client.get(self.pay_url()), 'id="applyDiscount"')


class CertificateTests(Base):
    def setUp(self):
        super().setUp()
        self.reg.confirm()
        self.w.certificate_template = tpl()
        self.w.starts_at = timezone.now() - datetime.timedelta(days=2)
        self.w.save()
        self.url = reverse('core:webinar_certificate', args=[self.w.slug])
        self.login()

    def test_form_then_issue_free(self):
        self.assertContains(self.client.get(self.url), 'name="name"')
        r = self.client.post(self.url, {'name': 'علی رضایی'})
        self.assertEqual(r.status_code, 302)
        self.reg.refresh_from_db()
        self.assertTrue(self.reg.has_certificate)
        self.assertRegex(self.reg.certificate_tracking_code, r'^\d{7}$')
        img = self.client.get(reverse('core:webinar_certificate_image', args=[self.w.slug]))
        self.assertEqual(img['Content-Type'], 'image/jpeg')
        self.assertIn('attachment', self.client.get(
            reverse('core:webinar_certificate_image', args=[self.w.slug]) + '?download=1')['Content-Disposition'])

    def test_english_name_rejected(self):
        r = self.client.post(self.url, {'name': 'Ali Rezaei'})
        self.assertEqual(r.status_code, 200)
        self.reg.refresh_from_db()
        self.assertFalse(self.reg.has_certificate)

    def test_not_ready_before_webinar_ends(self):
        self.w.starts_at = timezone.now() + datetime.timedelta(days=3)
        self.w.save()
        self.client.post(self.url, {'name': 'علی رضایی'})
        self.reg.refresh_from_db()
        self.assertFalse(self.reg.has_certificate)

    def test_no_template_no_certificate(self):
        self.w.certificate_template = None
        self.w.save()
        self.client.post(self.url, {'name': 'علی رضایی'})
        self.reg.refresh_from_db()
        self.assertFalse(self.reg.has_certificate)

    def test_pending_registration_has_no_access(self):
        self.reg.status = 'pending'; self.reg.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_missing_profile_code_is_asked_and_saved(self):
        self.s.national_code = ''; self.s.save()
        self.assertContains(self.client.get(self.url), 'name="national_code"')
        self.client.post(self.url, {'name': 'علی رضایی', 'national_code': '0012345678'})
        self.s.refresh_from_db()
        self.assertEqual(self.s.national_code, '0012345678')

    def test_verify_page_finds_webinar_certificate(self):
        self.client.post(self.url, {'name': 'علی رضایی'})
        self.reg.refresh_from_db()
        r = self.client.post(reverse('core:certificate_verify'),
                             {'tracking_code': self.reg.certificate_tracking_code})
        self.assertContains(r, 'علی رضایی')
        self.assertContains(r, self.w.title)

    def test_detail_links_to_certificate(self):
        self.assertContains(self.client.get(reverse('core:webinar_detail', args=[self.w.slug])), self.url)
