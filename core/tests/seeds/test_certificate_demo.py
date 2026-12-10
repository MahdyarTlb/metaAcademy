"""تست دستور seed_certificate_demo و seed_all."""
import io
import shutil
import tempfile

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from core.models import Bootcamp, Enrollment, Student

TMP = tempfile.mkdtemp(prefix='cert_seed_test_')


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def run(name, **kw):
    out = io.StringIO()
    call_command(name, stdout=out, **kw)
    return out.getvalue()


@override_settings(DEBUG=True, MEDIA_ROOT=TMP)
class CertificateSeedTests(TestCase):
    def test_creates_three_states(self):
        out = run('seed_certificate_demo')
        b = Bootcamp.objects.get(slug='cert-demo')
        self.assertEqual(b.title_en, 'Introductory Python')
        states = {e.student.phone_number: (bool(e.certificate_file), bool(e.certificate_file_en))
                  for e in Enrollment.objects.filter(bootcamp=b)}
        self.assertEqual(states, {'09120000011': (True, True),
                                  '09120000012': (True, False),
                                  '09120000013': (False, False)})
        self.assertIn('/panel/cert-demo/certificate/', out)
        self.assertTrue(all(e.is_completed for e in Enrollment.objects.filter(bootcamp=b)))

    def test_second_run_is_noop_and_reset_rebuilds(self):
        run('seed_certificate_demo')
        out = run('seed_certificate_demo')
        self.assertIn('--reset', out)
        self.assertEqual(Student.objects.filter(phone_number__startswith='091200000').count(), 3)
        run('seed_certificate_demo', reset=True)
        self.assertEqual(Bootcamp.objects.filter(slug='cert-demo').count(), 1)
        self.assertEqual(Enrollment.objects.filter(bootcamp__slug='cert-demo').count(), 3)

    @override_settings(DEBUG=False)
    def test_refuses_outside_debug(self):
        with self.assertRaises(CommandError):
            run('seed_certificate_demo')
        with self.assertRaises(CommandError):
            run('seed_all')
        self.assertFalse(Bootcamp.objects.filter(slug='cert-demo').exists())

    def test_seed_all_runs_everything(self):
        run('seed_all')
        self.assertTrue(Bootcamp.objects.filter(slug='js-demo').exists())
        self.assertTrue(Bootcamp.objects.filter(slug='cert-demo').exists())
