from django.contrib import admin
from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase
from django.urls import reverse

from core.admin import CertPaymentApprovalFilter, EnrollmentCertPaymentFilter
from core.models import Bootcamp, Enrollment, PaymentRequest, Student


def mk_enrollment(n, certified=False, tracking=None, amount=None):
    st = Student.objects.create(name=f'دانشجو {n}', age=22, phone_number=f'0913111{n:04d}',
                                national_code=f'00987654{n:02d}', reshte='x')
    bc = Bootcamp.objects.get_or_create(slug='cp1', defaults=dict(title='دوره', summary='s', description='d',
                                                                  price=1000, is_active=True))[0]
    enr = Enrollment.objects.create(student=st, bootcamp=bc, is_certified=certified)
    if tracking:
        PaymentRequest.objects.create(enrollment=enr, tracking_code=tracking, amount_due=amount)
    return enr


class CertPaymentAdminTests(TestCase):
    def setUp(self):
        self.rf = RequestFactory()
        self.pending = mk_enrollment(1, tracking='TRK-PENDING', amount=250000)
        self.done = mk_enrollment(2, certified=True, tracking='TRK-DONE', amount=100000)
        self.none = mk_enrollment(3)

    def test_model_names_say_certificate_payment(self):
        self.assertEqual(PaymentRequest._meta.verbose_name_plural, 'پرداخت‌های مدرک')

    def test_str_survives_missing_enrollment(self):
        self.assertIn('TRK-X', str(PaymentRequest(tracking_code='TRK-X')))

    def test_enrollment_admin_shows_certificate_payment_columns(self):
        ma = admin.site._registry[Enrollment]
        self.assertIn('cert_payment_code', ma.list_display)
        self.assertEqual(ma.cert_payment_code(self.pending), 'TRK-PENDING')
        self.assertEqual(ma.cert_payment_amount(self.pending), '250,000')
        self.assertEqual(ma.cert_payment_code(self.none), '—')
        self.assertEqual(ma.cert_payment_amount(self.none), '—')

    def _flt(self, cls, model, value):
        ma = admin.site._registry[model]
        f = cls(self.rf.get('/'), {cls.parameter_name: [value]} if value else {}, model, ma)
        return f.queryset(self.rf.get('/'), model.objects.all())

    def test_payment_filter_pending_and_done(self):
        pend = self._flt(CertPaymentApprovalFilter, PaymentRequest, 'pending')
        done = self._flt(CertPaymentApprovalFilter, PaymentRequest, 'done')
        self.assertEqual([p.tracking_code for p in pend], ['TRK-PENDING'])
        self.assertEqual([p.tracking_code for p in done], ['TRK-DONE'])
        self.assertEqual(self._flt(CertPaymentApprovalFilter, PaymentRequest, None).count(), 2)

    def test_enrollment_filter_states(self):
        self.assertEqual(list(self._flt(EnrollmentCertPaymentFilter, Enrollment, 'pending')), [self.pending])
        self.assertEqual(list(self._flt(EnrollmentCertPaymentFilter, Enrollment, 'approved')), [self.done])
        self.assertEqual(list(self._flt(EnrollmentCertPaymentFilter, Enrollment, 'none')), [self.none])

    def test_changelists_render_search_and_filters(self):
        User.objects.create_superuser('boss', 'b@x.ir', 'pw')
        self.client.login(username='boss', password='pw')
        for url, q in ((reverse('admin:core_paymentrequest_changelist'), '?approval=pending'),
                       (reverse('admin:core_enrollment_changelist'), '?cert_payment=pending'),
                       (reverse('admin:core_enrollment_changelist'), '?q=TRK-PENDING')):
            r = self.client.get(url + q)
            self.assertEqual(r.status_code, 200, url + q)
        r = self.client.get(reverse('admin:core_enrollment_changelist') + '?q=TRK-PENDING')
        self.assertContains(r, 'TRK-PENDING')
        self.assertNotContains(r, 'TRK-DONE')
