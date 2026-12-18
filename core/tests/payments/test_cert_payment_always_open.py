"""پرداخت پول مدرک تا پایان دوره باز است (فقط صدور مدرک قفل است)؛ بسته‌شدن ثبت‌نام آن را می‌بندد."""
import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import Bootcamp, Enrollment, PaymentRequest, Session, Student

CERT = 300_000


class CertPaymentAlwaysOpenTests(TestCase):
    def setUp(self):
        self.bc = Bootcamp.objects.create(title='دوره', slug='cert-open', price=0,
                                          certificate_fee=CERT, is_active=True)
        # یک جلسه‌ی آینده → دوره هنوز تمام نشده
        Session.objects.create(
            bootcamp=self.bc, number=1, title='جلسه', session_type='online',
            date=timezone.localdate() + datetime.timedelta(days=10),
        )
        self.student = Student.objects.create(name='ش', age=20, phone_number='09120001234')
        self.enr = Enrollment.objects.create(student=self.student, bootcamp=self.bc,
                                             with_certificate=True, is_active=True)
        s = self.client.session
        s['auth_student_id'] = self.student.pk
        s.save()
        self.panel = reverse('core:bootcamp_panel', args=['cert-open'])
        self.pay = reverse('core:certificate_payment', args=['cert-open'])

    # ── باگ اصلی: با مدرک ثبت‌نام کرده، صفحه‌ی پرداخت را بسته و برگشته ──
    def test_with_certificate_unpaid_panel_links_to_payment_before_course_ends(self):
        self.assertEqual(self.enr.certificate_state, 'pay')
        r = self.client.get(self.panel)
        self.assertEqual(r.context['cert_state'], 'pay')
        self.assertContains(r, self.pay)

    def test_without_certificate_unpaid_panel_links_to_payment(self):
        Enrollment.objects.filter(pk=self.enr.pk).update(with_certificate=False)
        r = self.client.get(self.panel)
        self.assertContains(r, self.pay)

    def test_payment_page_opens_before_course_ends(self):
        self.assertEqual(self.client.get(self.pay).status_code, 200)

    def test_submitting_tracking_code_moves_to_pending_and_panel_stops_offering_payment(self):
        r = self.client.post(self.pay, {'tracking_code': '123456'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(PaymentRequest.objects.filter(enrollment=self.enr).exists())
        self.enr.refresh_from_db()
        self.assertEqual(self.enr.certificate_state, 'pending')
        self.assertNotContains(self.client.get(self.panel), self.pay)

    # ── بسته‌شدن ثبت‌نام: پرداخت مدرک هم بسته می‌شود ──
    def test_registration_closed_blocks_certificate_payment(self):
        Bootcamp.objects.filter(pk=self.bc.pk).update(is_registration_open=False)
        self.assertEqual(Enrollment.objects.get(pk=self.enr.pk).certificate_state, 'closed')
        self.assertEqual(self.client.get(self.pay).status_code, 302)
        r = self.client.post(self.pay, {'tracking_code': '123456'})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(PaymentRequest.objects.exists())
        self.assertNotContains(self.client.get(self.panel), self.pay)

    # ── مدرک پرداخت‌شده: فقط صدور تا پایان دوره قفل است ──
    def test_paid_certificate_waits_for_course_end(self):
        Enrollment.objects.filter(pk=self.enr.pk).update(is_certified=True)
        self.enr.refresh_from_db()
        self.assertEqual(self.enr.certificate_state, 'waiting')
        self.assertNotContains(self.client.get(self.panel), self.pay)

    def test_certificate_page_shows_pay_button_when_unpaid_and_registration_closed_hides_it(self):
        page = reverse('core:certificate', args=['cert-open'])
        Bootcamp.objects.filter(pk=self.bc.pk).update(is_registration_open=False)
        r = self.client.get(page)
        self.assertEqual(r.context['mode'], 'pay_closed')
