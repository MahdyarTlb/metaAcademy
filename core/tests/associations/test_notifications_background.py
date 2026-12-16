import threading
import time
from unittest import mock

from django.core import mail
from django.test import SimpleTestCase, override_settings

from core import association_notifications as notify

SMTP = 'django.core.mail.backends.smtp.EmailBackend'


class NotificationsDoNotBlockRequestsTests(SimpleTestCase):
    """ارسال SMTP کند/خراب نباید صفحه‌ی ثبت درخواست و تأیید انجمن را معطل کند."""

    @override_settings(EMAIL_BACKEND=SMTP)
    def test_slow_smtp_returns_immediately_and_still_sends(self):
        done = threading.Event()

        def slow_send(*args, **kwargs):
            time.sleep(0.8)
            done.set()

        with mock.patch.object(notify, 'send_mail', side_effect=slow_send):
            started = time.monotonic()
            ok = notify.notify_representative('rep@x.ir', 'موضوع', 'متن')
            elapsed = time.monotonic() - started
            self.assertTrue(ok)
            self.assertLess(elapsed, 0.4)          # قبلاً ≥ ۰٫۸ ثانیه (و در واقعیت گاهی دقیقه‌ها) معطل می‌شد
            self.assertTrue(done.wait(3))          # ولی ایمیل در پس‌زمینه ارسال می‌شود

    @override_settings(EMAIL_BACKEND=SMTP)
    def test_smtp_error_is_logged_not_raised(self):
        done = threading.Event()

        def broken_send(*args, **kwargs):
            done.set()
            raise OSError('smtp down')

        with mock.patch.object(notify, 'send_mail', side_effect=broken_send):
            with self.assertLogs(notify.logger, level='ERROR') as logs:
                self.assertTrue(notify.notify_representative('rep@x.ir', 's', 'b'))
                self.assertTrue(done.wait(3))
                deadline = time.monotonic() + 3
                while not logs.records and time.monotonic() < deadline:
                    time.sleep(0.02)
        self.assertTrue(any('association notification failed' in r.getMessage() for r in logs.records))

    def test_test_backend_stays_synchronous(self):
        # در تست‌ها (locmem) ارسال هم‌زمان است تا mail.outbox بلافاصله پر شود
        mail.outbox.clear()
        notify.notify_representative('rep@x.ir', 'موضوع', 'متن')
        self.assertEqual(len(mail.outbox), 1)

    def test_no_recipients_is_a_noop(self):
        self.assertFalse(notify._send('s', 'b', ['', None]))
