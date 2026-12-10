"""نام روی مدرک از پروفایل پر نمی‌شود (دوباره پرسیده می‌شود)؛ کد ملی از پروفایل می‌آید."""
import shutil
import tempfile
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from core.certificates_en import is_valid_persian_name
from core.forms import CertificateForm, EnglishCertificateForm
from core.models import Enrollment, Student

TMP = tempfile.mkdtemp(prefix='cert_names_test_')


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


class FormTests(TestCase):
    def test_name_is_never_prefilled_and_code_hidden_when_in_profile(self):
        f = CertificateForm(profile_code='0012345678')
        self.assertNotIn('national_code', f.fields)
        self.assertIsNone(f['name'].value())
        self.assertEqual(f.profile_code, '0012345678')

    def test_code_field_shown_when_profile_has_none_or_invalid(self):
        for bad in (None, '', '123', 'abcdefghij'):
            f = CertificateForm(profile_code=bad)
            self.assertIn('national_code', f.fields, bad)
            self.assertIsNone(f.profile_code)

    def test_english_form_starts_empty(self):
        self.assertIsNone(EnglishCertificateForm()['name_en'].value())


@override_settings(DEBUG=True, MEDIA_ROOT=TMP)
class FlowTests(TestCase):
    def setUp(self):
        call_command('seed_certificate_demo', stdout=StringIO())
        self.fa_only = Enrollment.objects.get(student__phone_number='09120000012')
        self.none = Enrollment.objects.get(student__phone_number='09120000013')
        self.page = reverse('core:certificate', args=['cert-demo'])

    def login(self, e):
        s = self.client.session
        s['auth_student_id'] = e.student_id
        s.save()

    def test_form_page_does_not_prefill_profile_name(self):
        self.login(self.none)
        r = self.client.get(self.page)
        self.assertEqual(r.context['mode'], 'form')
        self.assertNotContains(r, 'value="رضا کریمی"')
        self.assertContains(r, '0034567891')            # کد ملی پروفایل نمایش داده می‌شود
        self.assertNotIn('national_code', r.context['form'].fields)

    def test_persian_name_saved_on_enrollment_not_profile(self):
        self.login(self.none)
        self.client.post(self.page, {'name': 'رضا کریمی‌نژاد'})
        self.none.refresh_from_db()
        self.assertTrue(self.none.is_certified)
        self.assertEqual(self.none.certificate_name, 'رضا کریمی‌نژاد')
        self.assertEqual(Student.objects.get(pk=self.none.student_id).name, 'رضا کریمی')
        self.assertEqual(Student.objects.get(pk=self.none.student_id).national_code, '0034567891')

    def test_name_is_required(self):
        self.login(self.none)
        r = self.client.post(self.page, {'name': ''})
        self.none.refresh_from_db()
        self.assertFalse(self.none.is_certified)
        self.assertTrue(r.context['form'].errors)

    def test_posted_code_cannot_override_profile_code(self):
        self.login(self.none)
        self.client.post(self.page, {'name': 'رضا', 'national_code': '1111111111'})
        self.assertEqual(Student.objects.get(pk=self.none.student_id).national_code, '0034567891')

    def test_missing_profile_code_is_asked_and_saved(self):
        Student.objects.filter(pk=self.none.student_id).update(national_code=None)
        self.login(self.none)
        r = self.client.get(self.page)
        self.assertIn('national_code', r.context['form'].fields)
        self.client.post(self.page, {'name': 'رضا', 'national_code': '1234567890'})
        self.assertEqual(Student.objects.get(pk=self.none.student_id).national_code, '1234567890')

    def test_english_form_not_prefilled_and_name_stored_per_enrollment(self):
        Student.objects.filter(pk=self.fa_only.student_id).update(name_en='Old Profile Name')
        self.login(self.fa_only)
        r = self.client.get(self.page)
        self.assertIsNone(r.context['en_form']['name_en'].value())
        self.client.post(reverse('core:certificate_english', args=['cert-demo']),
                         {'name_en': 'Sara M Mohammadi'})
        self.fa_only.refresh_from_db()
        self.assertEqual(self.fa_only.certificate_name_en, 'Sara M Mohammadi')
        self.assertTrue(self.fa_only.certificate_file_en)

    def test_fallbacks_for_old_rows(self):
        self.assertEqual(self.fa_only.cert_name_fa, 'سارا محمدی')       # certificate_name خالی → نام پروفایل
        self.fa_only.certificate_name = 'نام دیگر'
        self.assertEqual(self.fa_only.cert_name_fa, 'نام دیگر')


class PersianNameLanguageTests(TestCase):
    def test_valid_persian_names(self):
        for n in ['علی رضایی', 'سارا کریمی‌نژاد', 'پژمان گچی', 'ژاله', 'عبدالله']:
            self.assertTrue(is_valid_persian_name(n), n)

    def test_latin_digits_and_symbols_rejected(self):
        for n in ['Ali Rezaei', 'علی Ali', 'علی۱', 'علی 2', 'علی_رضا', 'a', '', ' ', 'ع']:
            self.assertFalse(is_valid_persian_name(n), n)

    def test_form_rejects_english_name_and_normalizes_arabic_letters(self):
        self.assertFalse(CertificateForm({'name': 'Ali Rezaei'}, profile_code='0012345678').is_valid())
        f = CertificateForm({'name': '  عليِ   كريمي '.replace('ِ', '')}, profile_code='0012345678')
        self.assertTrue(f.is_valid(), f.errors)
        self.assertEqual(f.cleaned_data['name'], 'علی کریمی')


@override_settings(DEBUG=True, MEDIA_ROOT=TMP)
class PaidCourseFlowTests(TestCase):
    """دوره‌ی پولی باید دقیقاً مثل رایگان باشد: نام را دانشجو در صفحه‌ی مدرک وارد می‌کند."""

    def setUp(self):
        call_command('seed_certificate_demo', stdout=StringIO())
        from core.models import Bootcamp, PaymentRequest
        Bootcamp.objects.filter(slug='cert-demo').update(certificate_fee=400000)
        self.e = Enrollment.objects.get(student__phone_number='09120000013')
        Enrollment.objects.filter(pk=self.e.pk).update(with_certificate=True)
        self.e.refresh_from_db()
        PaymentRequest.objects.create(enrollment=self.e, tracking_code='123456', amount_due=400000)
        self.page = reverse('core:certificate', args=['cert-demo'])
        s = self.client.session
        s['auth_student_id'] = self.e.student_id
        s.save()

    def verify(self):
        from django.contrib import admin
        from django.test import RequestFactory
        from core.admin import verify_payment_and_issue_certificate
        from core.models import PaymentRequest
        from django.contrib.messages.storage.fallback import FallbackStorage
        req = RequestFactory().post('/')
        req.session = {}
        req._messages = FallbackStorage(req)
        verify_payment_and_issue_certificate(None, req, PaymentRequest.objects.all())

    def test_payment_page_has_no_name_field(self):
        r = self.client.get(reverse('core:certificate_payment', args=['cert-demo']))
        self.assertEqual(r.status_code, 302)               # پرداخت ثبت شده → برگشت به صفحه‌ی مدرک
        from core.models import PaymentRequest
        PaymentRequest.objects.all().delete()
        r = self.client.get(reverse('core:certificate_payment', args=['cert-demo']))
        self.assertNotContains(r, 'name="name"')
        self.assertNotContains(r, 'name="national_code"')

    def test_pending_until_verified(self):
        self.assertEqual(self.client.get(self.page).context['mode'], 'pending')

    def test_admin_verification_does_not_create_certificate(self):
        self.verify()
        self.e.refresh_from_db()
        self.assertTrue(self.e.is_certified)
        self.assertFalse(self.e.certificate_file)
        self.assertEqual(self.client.get(self.page).context['mode'], 'form')

    def test_student_enters_name_then_certificate_is_issued(self):
        self.verify()
        r = self.client.post(self.page, {'name': 'رضا کریمی‌نژاد'})
        self.e.refresh_from_db()
        self.assertTrue(self.e.certificate_file)
        self.assertEqual(self.e.certificate_name, 'رضا کریمی‌نژاد')
        self.assertEqual(self.client.get(self.page).context['mode'], 'download')

    def test_english_name_rejected_on_persian_certificate(self):
        self.verify()
        self.client.post(self.page, {'name': 'Reza Karimi'})
        self.e.refresh_from_db()
        self.assertFalse(self.e.certificate_file)

    def test_cannot_post_form_without_paying(self):
        from core.models import PaymentRequest
        PaymentRequest.objects.all().delete()
        self.client.post(self.page, {'name': 'رضا کریمی'})
        self.e.refresh_from_db()
        self.assertFalse(self.e.certificate_file)
        self.assertFalse(self.e.is_certified)


@override_settings(DEBUG=True, MEDIA_ROOT=TMP)
class NotCompletedAndActionNamesTests(TestCase):
    def setUp(self):
        call_command('seed_certificate_demo', stdout=StringIO())
        from core.models import Session
        from django.utils import timezone
        import datetime
        self.e = Enrollment.objects.get(student__phone_number='09120000013')
        Enrollment.objects.filter(pk=self.e.pk).update(is_certified=True, with_certificate=True)
        last = Session.objects.filter(bootcamp=self.e.bootcamp).order_by('-number').first()
        Session.objects.filter(pk=last.pk).update(date=timezone.localdate() + datetime.timedelta(days=5))
        s = self.client.session
        s['auth_student_id'] = self.e.student_id
        s.save()
        self.page = reverse('core:certificate', args=['cert-demo'])

    def test_verified_but_course_not_finished_shows_not_ready_with_payment_note(self):
        r = self.client.get(self.page)
        self.assertEqual(r.context['mode'], 'not_ready')
        self.assertContains(r, 'پرداخت شما تأیید شده')

    def test_post_before_course_ends_is_refused_with_clear_reason(self):
        r = self.client.post(self.page, {'name': 'رضا کریمی'}, follow=True)
        self.e.refresh_from_db()
        self.assertFalse(self.e.certificate_file)
        self.assertContains(r, 'همه‌ی جلسات دوره برگزار نشده')

    def test_admin_action_names_say_which_fee(self):
        from core import admin as a
        self.assertIn('پول مدرک', a.verify_payment_and_issue_certificate.short_description)
        self.assertIn('پول دوره', a.approve_registration_payment.short_description)
