"""کد تخفیف ثبت‌نام: منطق، صفحه‌ی پرداخت، محدودیت‌ها و مرحله‌ی مدرک."""
import datetime

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core import discounts
from core.models import Bootcamp, DiscountCode, DiscountRedemption, Enrollment, Student

PRICE, CERT = 1_000_000, 300_000


def mk_student(n):
    return Student.objects.create(name=f'ش{n}', age=20, phone_number=f'0912000{n:04d}')


def mk_code(code='OFF20', **kw):
    kw.setdefault('kind', 'percent')
    kw.setdefault('value', 20)
    kw.setdefault('max_uses', 10)
    return DiscountCode.objects.create(code=code, **kw)


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.bc = Bootcamp.objects.create(title='دوره', slug='paid', price=PRICE,
                                          certificate_fee=CERT, is_active=True)

    def enroll(self, n=1, cert=False, **kw):
        return Enrollment.objects.create(student=mk_student(n), bootcamp=self.bc,
                                         with_certificate=cert, is_active=False, **kw)

    def login(self, enr):
        s = self.client.session
        s['auth_student_id'] = enr.student_id
        s.save()

    def url(self):
        return reverse('core:registration_payment', args=['paid'])

    def apply_url(self):
        return reverse('core:registration_discount', args=['paid'])


class DiscountModelTests(Base):
    def test_code_is_normalized(self):
        c = mk_code(' nowruz ۱۴۰۵ ')
        self.assertEqual(c.code, 'NOWRUZ1405')
        self.assertEqual(DiscountCode.normalize('off٢٠'), 'OFF20')

    def test_percent_and_fixed(self):
        self.assertEqual(mk_code('P', value=25).discount_for(1_000), 250)
        self.assertEqual(mk_code('F', kind='fixed', value=50_000).discount_for(200_000), 50_000)

    def test_discount_never_exceeds_total(self):
        self.assertEqual(mk_code('BIG', kind='fixed', value=9_999_999).discount_for(1_000), 1_000)

    def test_validation_rules(self):
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            DiscountCode(code='X', kind='percent', value=101).full_clean()
        with self.assertRaises(ValidationError):
            DiscountCode(code='X', kind='percent', value=0).full_clean()
        with self.assertRaises(ValidationError):
            DiscountCode(code='X', kind='fixed', value=0).full_clean()
        with self.assertRaises(ValidationError):
            DiscountCode(code='X', kind='fixed', value=5, max_uses=0).full_clean()


class DiscountLogicTests(Base):
    def test_total_includes_certificate_only_when_chosen(self):
        self.assertEqual(discounts.registration_total(self.enroll(1, cert=False)), PRICE)
        self.assertEqual(discounts.registration_total(self.enroll(2, cert=True)), PRICE + CERT)

    def test_quote_percent_on_course_plus_certificate(self):
        mk_code('OFF20', value=20)
        q = discounts.quote('off20', self.enroll(1, cert=True))
        self.assertEqual((q['total'], q['discount'], q['final']),
                         (PRICE + CERT, (PRICE + CERT) // 5, (PRICE + CERT) * 4 // 5))

    def test_errors(self):
        enr = self.enroll()
        with self.assertRaisesMessage(discounts.DiscountError, discounts.MSG_EMPTY):
            discounts.quote('  ', enr)
        with self.assertRaisesMessage(discounts.DiscountError, discounts.MSG_INVALID):
            discounts.quote('NOPE', enr)
        mk_code('OFF', is_active=False)
        with self.assertRaisesMessage(discounts.DiscountError, discounts.MSG_INACTIVE):
            discounts.quote('OFF', enr)
        mk_code('OLD', expires_at=timezone.now() - datetime.timedelta(minutes=1))
        with self.assertRaisesMessage(discounts.DiscountError, discounts.MSG_EXPIRED):
            discounts.quote('OLD', enr)

    def test_max_uses_enforced(self):
        mk_code('TWO', max_uses=2)
        for n in (1, 2):
            discounts.redeem('TWO', self.enroll(n))
        with self.assertRaisesMessage(discounts.DiscountError, discounts.MSG_FULL):
            discounts.redeem('TWO', self.enroll(3))
        self.assertEqual(DiscountRedemption.objects.count(), 2)

    def test_one_use_per_student_across_enrollments(self):
        mk_code('ONE')
        enr = self.enroll(1)
        discounts.redeem('ONE', enr)
        other_course = Bootcamp.objects.create(title='دیگر', slug='other', price=500, is_active=True)
        enr2 = Enrollment.objects.create(student=enr.student, bootcamp=other_course, is_active=False)
        with self.assertRaisesMessage(discounts.DiscountError, discounts.MSG_USED_BY_YOU):
            discounts.redeem('ONE', enr2)

    def test_same_enrollment_can_redeem_again_without_using_extra_slot(self):
        mk_code('ONE', max_uses=1)
        enr = self.enroll(1)
        discounts.redeem('ONE', enr)
        discounts.redeem('ONE', enr)          # بعد از ریست کد پیگیری
        self.assertEqual(DiscountRedemption.objects.count(), 1)


class RegistrationPageTests(Base):
    def test_page_shows_discount_input_and_breakdown(self):
        enr = self.enroll(1, cert=True)
        self.login(enr)
        r = self.client.get(self.url())
        self.assertContains(r, 'name="discount_code"')
        self.assertContains(r, 'هزینه‌ی مدرک')
        self.assertEqual(r.context['total'], PRICE + CERT)

    def test_page_without_certificate_has_no_certificate_row(self):
        enr = self.enroll(1, cert=False)
        self.login(enr)
        r = self.client.get(self.url())
        self.assertNotContains(r, 'هزینه‌ی مدرک')
        self.assertEqual(r.context['total'], PRICE)

    def test_preview_endpoint(self):
        mk_code('OFF20', value=20)
        enr = self.enroll(1, cert=True)
        self.login(enr)
        r = self.client.post(self.apply_url(), {'discount_code': 'off20'})
        d = r.json()
        self.assertTrue(d['ok'])
        self.assertEqual(d['final'], (PRICE + CERT) * 4 // 5)
        self.assertEqual(DiscountRedemption.objects.count(), 0)       # پیش‌نمایش چیزی ثبت نمی‌کند

    def test_preview_invalid_code(self):
        enr = self.enroll(1)
        self.login(enr)
        r = self.client.post(self.apply_url(), {'discount_code': 'NOPE'})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['message'], discounts.MSG_INVALID)

    def test_submit_with_code_records_amount_and_redemption(self):
        mk_code('OFF20', value=20)
        enr = self.enroll(1, cert=True)
        self.login(enr)
        r = self.client.post(self.url(), {'tracking_code': '123456', 'discount_code': 'off20'})
        self.assertEqual(r.status_code, 302)
        enr.refresh_from_db()
        due = (PRICE + CERT) * 4 // 5
        self.assertEqual(enr.registration_amount_due, due)
        self.assertTrue(enr.registration_payment_submitted)
        self.assertTrue(enr.certificate_in_registration)
        self.assertFalse(enr.is_active)
        red = DiscountRedemption.objects.get()
        self.assertEqual((red.final_amount, red.discount_amount), (due, PRICE + CERT - due))

    def test_submit_without_code_works_as_before(self):
        enr = self.enroll(1)
        self.login(enr)
        self.client.post(self.url(), {'tracking_code': '123456'})
        enr.refresh_from_db()
        self.assertEqual(enr.registration_amount_due, PRICE)
        self.assertFalse(enr.certificate_in_registration)
        self.assertEqual(DiscountRedemption.objects.count(), 0)

    def test_invalid_code_blocks_submit_and_shows_warning(self):
        enr = self.enroll(1)
        self.login(enr)
        r = self.client.post(self.url(), {'tracking_code': '123456', 'discount_code': 'NOPE'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, discounts.MSG_INVALID)
        enr.refresh_from_db()
        self.assertFalse(enr.registration_payment_submitted)

    def test_capacity_exhausted_shows_warning(self):
        mk_code('TEN', max_uses=1)
        first = self.enroll(1)
        self.login(first)
        self.client.post(self.url(), {'tracking_code': '123456', 'discount_code': 'TEN'})
        second = self.enroll(2)
        self.login(second)
        r = self.client.post(self.url(), {'tracking_code': '654321', 'discount_code': 'TEN'})
        self.assertContains(r, discounts.MSG_FULL)
        second.refresh_from_db()
        self.assertFalse(second.registration_payment_submitted)

    def test_same_student_second_use_shows_warning(self):
        mk_code('ONE', max_uses=5)
        enr = self.enroll(1)
        other = Bootcamp.objects.create(title='دیگر', slug='other', price=500, is_active=True)
        enr2 = Enrollment.objects.create(student=enr.student, bootcamp=other, is_active=False)
        self.login(enr)
        self.client.post(self.url(), {'tracking_code': '123456', 'discount_code': 'ONE'})
        r = self.client.post(reverse('core:registration_payment', args=['other']),
                             {'tracking_code': '123456', 'discount_code': 'ONE'})
        self.assertContains(r, discounts.MSG_USED_BY_YOU)
        enr2.refresh_from_db()
        self.assertFalse(enr2.registration_payment_submitted)

    def test_tracking_code_still_required_when_amount_positive(self):
        mk_code('OFF20')
        enr = self.enroll(1)
        self.login(enr)
        self.client.post(self.url(), {'tracking_code': '', 'discount_code': 'OFF20'})
        enr.refresh_from_db()
        self.assertFalse(enr.registration_payment_submitted)
        self.assertEqual(DiscountRedemption.objects.count(), 0)

    def test_full_discount_activates_without_tracking_code(self):
        mk_code('FREE', value=100)
        self.bc.remaining_capacity = 3
        self.bc.save()
        enr = self.enroll(1)
        self.login(enr)
        self.client.post(self.url(), {'discount_code': 'FREE'})
        enr.refresh_from_db()
        self.bc.refresh_from_db()
        self.assertTrue(enr.is_active)
        self.assertEqual(enr.registration_amount_due, 0)
        self.assertEqual(self.bc.remaining_capacity, 2)

    def test_full_discount_with_full_course_is_rejected_and_not_consumed(self):
        mk_code('FREE', value=100)
        self.bc.remaining_capacity = 0
        self.bc.save()
        enr = self.enroll(1)
        self.login(enr)
        r = self.client.post(self.url(), {'discount_code': 'FREE'})
        self.assertContains(r, 'ظرفیت')
        self.assertEqual(DiscountRedemption.objects.count(), 0)
        enr.refresh_from_db()
        self.assertFalse(enr.is_active)

    def test_reset_then_resubmit_does_not_double_count(self):
        mk_code('ONE', max_uses=1)
        enr = self.enroll(1)
        self.login(enr)
        self.client.post(self.url(), {'tracking_code': '123456', 'discount_code': 'ONE'})
        Enrollment.objects.filter(pk=enr.pk).update(registration_payment_submitted=False)
        r = self.client.post(self.url(), {'tracking_code': '777777', 'discount_code': 'ONE'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(DiscountRedemption.objects.count(), 1)

    def test_attempts_are_throttled(self):
        enr = self.enroll(1)
        self.login(enr)
        codes = [self.client.post(self.apply_url(), {'discount_code': f'X{i}'}).status_code
                 for i in range(12)]
        self.assertEqual(codes[:10], [400] * 10)
        self.assertEqual(codes[10:], [429, 429])


class CertificateStepTests(Base):
    def _activate(self, enr):
        enr.is_active = True
        enr.save()

    def test_prepaid_certificate_skips_separate_payment_page(self):
        enr = self.enroll(1, cert=True, certificate_in_registration=True)
        self._activate(enr)
        self.login(enr)
        r = self.client.get(reverse('core:certificate_payment', args=['paid']))
        self.assertRedirects(r, reverse('core:certificate', args=['paid']), fetch_redirect_response=False)
        r = self.client.get(reverse('core:certificate', args=['paid']))
        self.assertEqual(r.status_code, 200)          # بدون ریدایرکت به صفحه‌ی پرداخت

    def test_unpaid_certificate_still_redirects_to_payment(self):
        enr = self.enroll(1, cert=True)
        self._activate(enr)
        self.login(enr)
        r = self.client.get(reverse('core:certificate', args=['paid']))
        self.assertRedirects(r, reverse('core:certificate_payment', args=['paid']),
                             fetch_redirect_response=False)

    def test_prepaid_post_to_certificate_payment_does_nothing(self):
        enr = self.enroll(1, cert=True, certificate_in_registration=True)
        self._activate(enr)
        self.login(enr)
        self.client.post(reverse('core:certificate_payment', args=['paid']),
                         {'name': 'x', 'national_code': '0012345678', 'tracking_code': '999999'})
        from core.models import PaymentRequest
        self.assertEqual(PaymentRequest.objects.count(), 0)


class AdminTests(Base):
    def test_admin_pages_load(self):
        from django.contrib.auth.models import User
        User.objects.create_superuser('root', 'r@x.ir', 'pw')
        self.client.login(username='root', password='pw')
        c = mk_code('OFF20')
        discounts.redeem('OFF20', self.enroll(1))
        for name, args in (('admin:core_coursediscountcode_changelist', ()),
                           ('admin:core_coursediscountcode_add', ()),
                           ('admin:core_coursediscountcode_change', (c.pk,)),
                           ('admin:core_coursediscountredemption_changelist', ())):
            r = self.client.get(reverse(name, args=args))
            self.assertEqual(r.status_code, 200, name)
        self.assertContains(self.client.get(reverse('admin:core_coursediscountcode_changelist')), '۱ نفر استفاده کرده')

    def test_admin_can_create_code(self):
        from django.contrib.auth.models import User
        User.objects.create_superuser('root', 'r@x.ir', 'pw')
        self.client.login(username='root', password='pw')
        r = self.client.post(reverse('admin:core_coursediscountcode_add'), {
            'code': 'spring', 'kind': 'percent', 'value': 15, 'max_uses': 10, 'is_active': 'on',
            'redemptions-TOTAL_FORMS': 0, 'redemptions-INITIAL_FORMS': 0,
            'redemptions-MIN_NUM_FORMS': 0, 'redemptions-MAX_NUM_FORMS': 1000})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(DiscountCode.objects.get().code, 'SPRING')


# ─────────────────────────────────────────────────────────────
#  مدل کسب‌وکار: «دوره رایگان + مدرک پولی» یا «دوره پولی + مدرک رایگان»
# ─────────────────────────────────────────────────────────────
class FreeCourseCertificateTests(TestCase):
    CERT_FEE = 400_000
    FORM = {}   # صفحه‌ی پرداخت نام و کد ملی نمی‌گیرد؛ آن‌ها در صفحه‌ی مدرک وارد می‌شوند

    def setUp(self):
        cache.clear()
        self.bc = Bootcamp.objects.create(title='رایگان', slug='free', price=0,
                                          certificate_fee=self.CERT_FEE, is_active=True)
        self.student = mk_student(1)
        self.enr = Enrollment.objects.create(student=self.student, bootcamp=self.bc,
                                             with_certificate=True, is_active=True)
        s = self.client.session
        s['auth_student_id'] = self.student.pk
        s.save()
        self.url = reverse('core:certificate_payment', args=['free'])
        self.apply = reverse('core:certificate_discount', args=['free'])

    def post(self, **extra):
        data = dict(self.FORM, **extra)
        return self.client.post(self.url, data)

    def test_page_has_discount_field_and_full_amount(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'name="discount_code"')
        self.assertEqual(r.context['final'], self.CERT_FEE)

    def test_preview_applies_on_certificate_fee(self):
        mk_code('OFF25', value=25)
        d = self.client.post(self.apply, {'discount_code': 'off25'}).json()
        self.assertTrue(d['ok'])
        self.assertEqual((d['total'], d['final']), (self.CERT_FEE, self.CERT_FEE * 3 // 4))

    def test_submit_with_code_stores_discounted_amount(self):
        mk_code('OFF25', value=25)
        r = self.post(tracking_code='555555', discount_code='OFF25')
        self.assertEqual(r.status_code, 302)
        from core.models import PaymentRequest
        pr = PaymentRequest.objects.get(enrollment=self.enr)
        self.assertEqual(pr.amount_due, self.CERT_FEE * 3 // 4)
        self.assertEqual(DiscountRedemption.objects.get().final_amount, self.CERT_FEE * 3 // 4)

    def test_submit_without_code_stores_full_amount(self):
        self.post(tracking_code='555555')
        from core.models import PaymentRequest
        self.assertEqual(PaymentRequest.objects.get().amount_due, self.CERT_FEE)

    def test_invalid_code_shows_warning_and_saves_nothing(self):
        r = self.post(tracking_code='555555', discount_code='NOPE')
        self.assertContains(r, discounts.MSG_INVALID)
        from core.models import PaymentRequest
        self.assertEqual(PaymentRequest.objects.count(), 0)

    def test_limits_apply_to_certificate_stage_too(self):
        mk_code('ONE', max_uses=1)
        self.post(tracking_code='555555', discount_code='ONE')
        other = mk_student(2)
        Enrollment.objects.create(student=other, bootcamp=self.bc, with_certificate=True, is_active=True)
        s = self.client.session
        s['auth_student_id'] = other.pk
        s.save()
        r = self.post(tracking_code='666666', discount_code='ONE')
        self.assertContains(r, discounts.MSG_FULL)

    def test_full_discount_needs_no_payment_and_skips_payment_page(self):
        mk_code('FREE', value=100)
        r = self.post(discount_code='FREE')
        self.assertRedirects(r, reverse('core:certificate', args=['free']), fetch_redirect_response=False)
        self.enr.refresh_from_db()
        self.assertTrue(self.enr.certificate_in_registration)
        from core.models import PaymentRequest
        self.assertEqual(PaymentRequest.objects.count(), 0)
        self.student.refresh_from_db()
        self.assertIsNone(self.student.national_code)      # صفحه‌ی پرداخت دیگر نام/کد ملی نمی‌گیرد
        r = self.client.get(self.url)
        self.assertRedirects(r, reverse('core:certificate', args=['free']), fetch_redirect_response=False)

    def test_full_discount_for_enrollment_without_certificate_enables_it(self):
        Enrollment.objects.filter(pk=self.enr.pk).update(with_certificate=False)
        mk_code('FREE', value=100)
        self.post(discount_code='FREE')
        self.enr.refresh_from_db()
        self.assertTrue(self.enr.with_certificate)

    def test_preview_blocked_after_payment_submitted(self):
        self.post(tracking_code='555555')
        r = self.client.post(self.apply, {'discount_code': 'X'})
        self.assertEqual(r.status_code, 409)


class PaidCourseFreeCertificateTests(Base):
    def test_free_certificate_has_no_extra_charge(self):
        self.bc.certificate_fee = 0
        self.bc.save()
        enr = self.enroll(1, cert=True)
        self.login(enr)
        mk_code('OFF20', value=20)
        d = self.client.post(self.apply_url(), {'discount_code': 'OFF20'}).json()
        self.assertEqual((d['total'], d['final']), (PRICE, PRICE * 4 // 5))
        self.client.post(self.url(), {'tracking_code': '123456', 'discount_code': 'OFF20'})
        enr.refresh_from_db()
        self.assertFalse(enr.certificate_in_registration)      # مدرک رایگان؛ مرحله‌ی جدا لازم نیست
        self.assertEqual(enr.registration_amount_due, PRICE * 4 // 5)


class NavAndDashboardTests(Base):
    def _dash(self):
        enr = self.enroll(1)
        enr.is_active = True
        enr.save()
        self.login(enr)
        return self.client.get(reverse('core:dashboard'))

    def test_panel_nav_link_is_active_on_dashboard(self):
        r = self._dash()
        self.assertRegex(r.content.decode(),
                         r'href="/panel/"\s+class="nav-link is-active"')

    def test_other_nav_links_not_active_on_dashboard(self):
        html = self._dash().content.decode()
        self.assertNotRegex(html, r'href="/"\s+class="nav-link is-active"')

    def test_panel_nav_link_active_on_inner_panel_pages(self):
        enr = self.enroll(1)
        enr.is_active = True
        enr.save()
        self.login(enr)
        r = self.client.get(reverse('core:bootcamp_panel', args=['paid']))
        self.assertRegex(r.content.decode(), r'href="/panel/"\s+class="nav-link is-active"')

    def test_nav_link_not_active_on_home(self):
        r = self.client.get(reverse('core:home'))
        self.assertNotRegex(r.content.decode(), r'href="/panel/"\s+class="nav-link is-active"')
