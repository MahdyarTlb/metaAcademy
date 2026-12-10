"""تاریخ مدرک پویاست: هر بار دیدن/دانلود/چاپ، تاریخ همان لحظه روی تصویر می‌نشیند."""
import shutil
import tempfile
from datetime import datetime, timezone as dt_tz
from io import BytesIO, StringIO

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image, ImageChops

from core import certificate_dates as cd
from core.models import Enrollment

TMP = tempfile.mkdtemp(prefix='cert_date_test_')
BOX = cd.DATE_BOX


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def utc(y, m, d, h=12):
    return datetime(y, m, d, h, 0, tzinfo=dt_tz.utc)


class FormatTests(SimpleTestCase):
    def test_persian_date_is_jalali_with_persian_digits(self):
        self.assertEqual(cd.format_date('fa', utc(2026, 12, 2)), '۱۴۰۵/۰۹/۱۱')

    def test_english_date_is_gregorian_iso(self):
        self.assertEqual(cd.format_date('en', utc(2026, 12, 2)), '2026-12-02')

    def test_uses_tehran_day_not_utc_day(self):
        # ۲۲:۳۰ UTC یعنی ۲:۰۰ بامدادِ روز بعد در تهران
        self.assertEqual(cd.format_date('en', utc(2026, 12, 2, 22)), '2026-12-03')
        self.assertEqual(cd.format_date('fa', utc(2026, 12, 2, 22)), '۱۴۰۵/۰۹/۱۲')


class StampTests(SimpleTestCase):
    def blank(self):
        return Image.new('RGB', cd.BASE_SIZE, 'white')

    def box(self, img):
        return img.crop(BOX)

    def test_different_days_give_different_pixels(self):
        a, b = self.blank(), self.blank()
        cd.stamp_issue_date(a, 'en', utc(2026, 12, 2))
        cd.stamp_issue_date(b, 'en', utc(2026, 12, 9))
        self.assertIsNotNone(ImageChops.difference(self.box(a), self.box(b)).getbbox())

    def test_same_day_is_deterministic(self):
        a, b = self.blank(), self.blank()
        cd.stamp_issue_date(a, 'fa', utc(2026, 12, 2))
        cd.stamp_issue_date(b, 'fa', utc(2026, 12, 2))
        self.assertIsNone(ImageChops.difference(a, b).getbbox())

    def test_only_the_date_box_changes(self):
        img = self.blank()
        cd.stamp_issue_date(img, 'fa', utc(2026, 12, 2))
        outside = ImageChops.difference(img, self.blank())
        x0, y0, x1, y1 = BOX
        for box in ((0, 0, cd.BASE_SIZE[0], y0), (0, y1, cd.BASE_SIZE[0], cd.BASE_SIZE[1]),
                    (0, 0, x0, cd.BASE_SIZE[1]), (x1, 0, cd.BASE_SIZE[0], cd.BASE_SIZE[1])):
            self.assertIsNone(outside.crop(box).getbbox(), box)
        self.assertIsNotNone(outside.crop(BOX).getbbox())

    def test_old_static_date_is_erased(self):
        img = self.blank()
        from PIL import ImageDraw
        ImageDraw.Draw(img).rectangle((110, 50, 300, 72), fill='black')   # تاریخ ثابتِ قدیمی
        cd.stamp_issue_date(img, 'en', utc(2026, 12, 2))
        # وسط جعبه دیگر یک مستطیل پر مشکی نیست
        px = [img.getpixel((x, 61)) for x in range(110, 300)]
        self.assertGreater(sum(1 for p in px if p == (255, 255, 255)), 20)

    def test_works_on_scaled_images(self):
        img = Image.new('RGB', (cd.BASE_SIZE[0] * 2, cd.BASE_SIZE[1] * 2), 'white')
        cd.stamp_issue_date(img, 'en', utc(2026, 12, 2))
        self.assertIsNotNone(img.crop((200, 92, 624, 160)).getbbox() and
                             ImageChops.invert(img.crop((200, 92, 624, 160))).getbbox())


@override_settings(DEBUG=True, MEDIA_ROOT=TMP)
class ImageViewTests(TestCase):
    def setUp(self):
        call_command('seed_certificate_demo', stdout=StringIO())
        self.both = Enrollment.objects.get(student__phone_number='09120000011')
        self.none = Enrollment.objects.get(student__phone_number='09120000013')

    def login(self, enrollment):
        s = self.client.session
        s['auth_student_id'] = enrollment.student_id
        s.save()

    def url(self, lang):
        return reverse('core:certificate_image', args=['cert-demo', lang])

    def test_serves_jpeg_without_caching(self):
        self.login(self.both)
        for lang in ('fa', 'en'):
            r = self.client.get(self.url(lang))
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r['Content-Type'], 'image/jpeg')
            self.assertIn('no-store', r['Cache-Control'])
            self.assertEqual(Image.open(BytesIO(r.content)).size, cd.BASE_SIZE)

    def test_date_follows_the_clock_not_the_stored_file(self):
        from unittest import mock
        self.login(self.both)
        from datetime import date
        with mock.patch.object(cd, 'today_local', return_value=date(2026, 12, 2)):
            a = self.client.get(self.url('en')).content
        with mock.patch.object(cd, 'today_local', return_value=date(2027, 3, 9)):
            b = self.client.get(self.url('en')).content
        ia, ib = Image.open(BytesIO(a)), Image.open(BytesIO(b))
        self.assertIsNotNone(ImageChops.difference(ia.crop(BOX), ib.crop(BOX)).getbbox())
        # بقیه‌ی مدرک (نام، کد ملی…) تغییر نمی‌کند
        self.assertIsNone(ImageChops.difference(ia.crop((0, 100, 1403, 992)),
                                                ib.crop((0, 100, 1403, 992))).getbbox())

    def test_download_flag_sets_attachment(self):
        self.login(self.both)
        r = self.client.get(self.url('fa') + '?download=1')
        self.assertIn('attachment', r['Content-Disposition'])
        self.assertNotIn('Content-Disposition', self.client.get(self.url('fa')))

    def test_bad_lang_and_missing_certificate_are_404(self):
        self.login(self.both)
        self.assertEqual(self.client.get(self.url('de')).status_code, 404)
        self.login(self.none)
        self.assertEqual(self.client.get(self.url('fa')).status_code, 404)

    def test_requires_login(self):
        r = self.client.get(self.url('fa'))
        self.assertNotEqual(r.status_code, 200)

    def test_page_points_to_dynamic_urls(self):
        self.login(self.both)
        r = self.client.get(reverse('core:certificate', args=['cert-demo']))
        self.assertContains(r, self.url('fa'))
        self.assertContains(r, self.url('en') + '?download=1')
