from django.test import SimpleTestCase
from PIL import Image, ImageDraw

from core import certificates_en as en


def _ink(img, box):
    x0, y0, x1, y1 = box
    px = img.load()
    return any(sum(px[x, y]) < 500 for x in range(x0, x1) for y in range(y0, y1))


class EnglishNationalIdPlacementTests(SimpleTestCase):
    def test_code_sits_in_the_blank_after_with_national_id(self):
        img = Image.new('RGB', (en.W, en.H), 'white')
        en.draw_en_national_id(ImageDraw.Draw(img), '0012345678')
        # داخل جای خالی (x از ۴۷۳ تا ۶۴۹ و روی خط متن)
        self.assertTrue(_ink(img, (473, 668, 649, 696)))
        # ولی نه روی «has successfully completed» (جایی که قبلاً می‌افتاد) و نه خارج از خط
        self.assertFalse(_ink(img, (650, 640, 1100, 720)))
        self.assertFalse(_ink(img, (250, 640, 472, 720)))
        self.assertFalse(_ink(img, (473, 560, 649, 660)))

    def test_code_stays_inside_blank_width(self):
        img = Image.new('RGB', (en.W, en.H), 'white')
        en.draw_en_national_id(ImageDraw.Draw(img), '1234567890')
        px, xs = img.load(), []
        for x in range(en.W):
            if any(sum(px[x, y]) < 500 for y in range(650, 710)):
                xs.append(x)
        self.assertGreaterEqual(min(xs), 473)
        self.assertLessEqual(max(xs), 649)

    def test_scales_with_template_size(self):
        img = Image.new('RGB', (en.W * 2, en.H * 2), 'white')
        en.draw_en_national_id(ImageDraw.Draw(img), '0012345678', 2.0, 2.0)
        self.assertTrue(_ink(img, (946, 1336, 1298, 1392)))
