import os
import tempfile

from django.test import SimpleTestCase
from PIL import Image

from core import certificate_render as cr


def _template(size):
    f = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
    Image.new('RGB', size, 'white').save(f.name)
    f.close()
    return f.name


def _ink_in_box(img, box):
    x0, y0, x1, y1 = [int(v) for v in box]
    px = img.load()
    return any(sum(px[x, y]) < 600 for x in range(x0, x1, 2) for y in range(y0, y1, 2))


class SharedCertificateRenderTests(SimpleTestCase):
    def test_draws_name_code_and_tracking_at_course_coordinates(self):
        path = _template(cr.BASE_SIZE)
        try:
            content = cr.render_certificate(path, 'سارا محمدی', '0012345678', 'ABC123', 'x.webp')
        finally:
            os.unlink(path)
        content.open('rb')
        img = Image.open(content).convert('RGB')
        self.assertEqual(img.size, cr.BASE_SIZE)
        nx, ny = cr.NAME_POS
        cx, cy = cr.CODE_POS
        tx, ty = cr.TRACK_POS
        self.assertTrue(_ink_in_box(img, (nx - 250, ny, nx + 250, ny + 80)))
        self.assertTrue(_ink_in_box(img, (cx - 100, cy, cx + 100, cy + 30)))
        self.assertTrue(_ink_in_box(img, (tx - 100, ty, tx + 100, ty + 25)))
        # جایی که چیزی نباید نوشته شود سفید می‌ماند
        self.assertFalse(_ink_in_box(img, (20, 400, 200, 440)))

    def test_scales_for_other_template_sizes(self):
        w, h = cr.BASE_SIZE[0] * 2, cr.BASE_SIZE[1] * 2
        path = _template((w, h))
        try:
            content = cr.render_certificate(path, 'سارا محمدی', '0012345678', '', 'x.webp')
        finally:
            os.unlink(path)
        content.open('rb')
        img = Image.open(content).convert('RGB')
        nx, ny = cr.NAME_POS
        self.assertTrue(_ink_in_box(img, (2 * (nx - 250), 2 * ny, 2 * (nx + 250), 2 * (ny + 80))))

    def test_both_generators_use_the_shared_renderer(self):
        import inspect
        from core import utils, webinar_certificate
        self.assertIn('render_certificate', inspect.getsource(utils.generate_certificate_for_student))
        self.assertIn('render_certificate', inspect.getsource(webinar_certificate.render))
