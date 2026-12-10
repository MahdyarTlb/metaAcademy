"""مدرک انگلیسی: ساخت تصویر، view صدور، فرم نام لاتین، ادمین."""
import shutil
import tempfile

from django.contrib.admin.sites import AdminSite
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from core import admin as core_admin
from core import certificates_en as ce
from core.forms import EnglishCertificateForm
from core.models import Enrollment, Student

TMP = tempfile.mkdtemp(prefix='cert_en_test_')


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


class NameValidationTests(TestCase):
    def test_latin_names(self):
        for ok in ('Ali Rezaei', "Mary-Jane O'Neil", 'A. B'):
            self.assertTrue(ce.is_valid_latin_name(ok), ok)
        for bad in ('', 'علی', 'Ali1', 'A', '<b>x</b>', ' ' * 3):
            self.assertFalse(ce.is_valid_latin_name(bad), bad)

    def test_form_normalizes_spaces_and_rejects_persian(self):
        f = EnglishCertificateForm({'name_en': '  Ali    Rezaei '})
        self.assertTrue(f.is_valid())
        self.assertEqual(f.cleaned_data['name_en'], 'Ali Rezaei')
        self.assertFalse(EnglishCertificateForm({'name_en': 'علی'}).is_valid())


@override_settings(DEBUG=True, MEDIA_ROOT=TMP)
class EnglishCertificateTests(TestCase):
    PASSWORD = 'demo1234'

    def setUp(self):
        from io import StringIO
        call_command('seed_certificate_demo', stdout=StringIO())
        self.both = Enrollment.objects.get(student__phone_number='09120000011')
        self.fa_only = Enrollment.objects.get(student__phone_number='09120000012')
        self.none = Enrollment.objects.get(student__phone_number='09120000013')
        self.url = reverse('core:certificate_english', args=['cert-demo'])
        self.page = reverse('core:certificate', args=['cert-demo'])

    def login(self, enrollment):
        s = self.client.session
        s['auth_student_id'] = enrollment.student_id
        s.save()

    # ── ساخت تصویر ──
    def test_seed_issues_both_files_with_expected_size(self):
        self.assertTrue(self.both.certificate_file and self.both.certificate_file_en)
        with Image.open(self.both.certificate_file_en.path) as im:
            self.assertEqual(im.size, (1403, 992))
        self.assertTrue(self.fa_only.certificate_file)
        self.assertFalse(self.fa_only.certificate_file_en)

    def test_generate_requires_title_and_valid_name(self):
        e = self.fa_only
        with self.assertRaises(ValueError):
            ce.generate_certificate_en(e, 'علی')
        e.bootcamp.title_en = ''
        with self.assertRaises(ValueError):
            ce.generate_certificate_en(e, 'Sara Mohammadi')
        self.assertFalse(ce.can_issue_english(e))

    def test_long_name_still_fits(self):
        content = ce.generate_certificate_en(self.fa_only, 'Alexandria Montgomery-Fitzgerald Wellington')
        self.assertGreater(content.size, 10_000)

    # ── صفحه و view ──
    def test_page_shows_english_tab_and_form(self):
        self.login(self.fa_only)
        r = self.client.get(self.page)
        self.assertContains(r, 'data-tab="en"')
        self.assertContains(r, self.url)
        self.assertContains(r, 'name_en')

    def test_page_shows_download_when_issued(self):
        self.login(self.both)
        r = self.client.get(self.page)
        self.assertContains(r, reverse('core:certificate_image', args=['cert-demo', 'en']))

    def test_post_issues_and_saves_name(self):
        self.login(self.fa_only)
        r = self.client.post(self.url, {'name_en': 'Sara Mohammadi'})
        self.assertRedirects(r, self.page + '?lang=en')
        self.fa_only.refresh_from_db()
        self.assertTrue(self.fa_only.certificate_file_en)
        self.assertEqual(Student.objects.get(pk=self.fa_only.student_id).name_en, 'Sara Mohammadi')

    def test_post_invalid_name_rerenders_form(self):
        self.login(self.fa_only)
        r = self.client.post(self.url, {'name_en': 'سارا'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'cert-error')
        self.fa_only.refresh_from_db()
        self.assertFalse(self.fa_only.certificate_file_en)

    def test_cannot_issue_without_persian_certificate(self):
        self.login(self.none)
        self.client.post(self.url, {'name_en': 'Reza Karimi'})
        self.none.refresh_from_db()
        self.assertFalse(self.none.certificate_file_en)

    def test_cannot_issue_twice(self):
        self.login(self.both)
        old = self.both.certificate_file_en.name
        self.client.post(self.url, {'name_en': 'Someone Else'})
        self.both.refresh_from_db()
        self.assertEqual(self.both.certificate_file_en.name, old)
        self.assertEqual(self.both.student.name_en, 'Ali Rezaei')

    def test_no_english_title_blocks_issue(self):
        b = self.fa_only.bootcamp
        b.title_en = ''
        b.save()
        self.login(self.fa_only)
        self.client.post(self.url, {'name_en': 'Sara Mohammadi'})
        self.fa_only.refresh_from_db()
        self.assertFalse(self.fa_only.certificate_file_en)
        self.assertContains(self.client.get(self.page), 'هنوز ثبت نشده')

    def test_anonymous_cannot_post(self):
        r = self.client.post(self.url, {'name_en': 'Sara Mohammadi'})
        self.assertNotEqual(r.status_code, 200)
        self.fa_only.refresh_from_db()
        self.assertFalse(self.fa_only.certificate_file_en)

    # ── ادمین ──
    def _admin_request(self):
        req = RequestFactory().post('/')
        req.session = {}
        req._messages = FallbackStorage(req)
        return req

    def test_admin_regenerate_updates_english_too(self):
        old = self.both.certificate_file_en.name
        core_admin.regenerate_certificates(None, self._admin_request(),
                                           Enrollment.objects.filter(pk=self.both.pk))
        self.both.refresh_from_db()
        self.assertTrue(self.both.certificate_file_en)
        self.assertTrue(self.both.certificate_file)
        self.assertNotEqual(old, '')

    def test_admin_revoke_removes_both_files(self):
        core_admin.revoke_certificate(None, self._admin_request(),
                                      Enrollment.objects.filter(pk=self.both.pk))
        self.both.refresh_from_db()
        self.assertFalse(self.both.certificate_file)
        self.assertFalse(self.both.certificate_file_en)
        self.assertFalse(self.both.is_certified)
