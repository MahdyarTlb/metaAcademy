"""مرحله ۱۴: تجربه‌ی ادمین مأموریت‌ها (ادیتور کد، پیش‌نمایش، اعتبارسنجی) و رندر امن متن."""
import datetime
import shutil
import subprocess

from django.contrib.staticfiles import finders
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model

from core.models import Bootcamp, Session, Concept, Challenge
from core.admin_gamify import ChallengeAdmin, ChallengeAdminForm
from django.contrib import admin


class AdminEditorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin_user = User.objects.create_superuser('boss', 'b@x.ir', 'pw12345!')
        cls.bc = Bootcamp.objects.create(title='ج', slug='js-x')
        cls.session = Session.objects.create(bootcamp=cls.bc, number=1, title='س', date=datetime.date(2026, 1, 1))
        cls.concept = Concept.objects.create(bootcamp=cls.bc, name='م', slug='m')

    def test_static_files_exist(self):
        for f in ('js/px-rich.js', 'js/admin-challenge-editor.js', 'css/admin-challenge-editor.css'):
            self.assertIsNotNone(finders.find(f), f)

    def test_media_declared(self):
        media = str(ChallengeAdmin(Challenge, admin.site).media)
        for f in ('px-rich.js', 'codemirror-js.bundle.js', 'admin-challenge-editor.js',
                  'admin-challenge-editor.css'):
            self.assertIn(f, media)

    def test_newlines_normalized(self):
        form = ChallengeAdminForm(data={
            'session': self.session.pk, 'concept': self.concept.pk, 'title': 'ت',
            'description': 'a\r\nb\rc', 'starter_code': 'x\r\ny', 'solution_code': '',
            'hint': 'h\r\n', 'difficulty': 1, 'xp': 10, 'order': 0, 'is_active': 'on',
        })
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['description'], 'a\nb\nc')
        self.assertNotIn('\r', form.cleaned_data['starter_code'])

    def test_change_page_renders_with_kind_classes(self):
        ch = Challenge.objects.create(session=self.session, concept=self.concept, title='ت',
                                      description='`x`')
        c = Client(); c.force_login(self.admin_user)
        r = c.get(reverse('admin:core_challenge_change', args=[ch.pk]))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn('field-sample_calls', html)
        self.assertIn('extra_solutions', html)
        self.assertIn('admin-challenge-editor.js', html)

    def test_site_template_loads_renderer(self):
        src = open(finders.find('js/gamify-missions.js'), encoding='utf8').read()
        self.assertIn('PXRich', src)
        tpl = open(finders.find('css/gamify-missions.css'), encoding='utf8').read()
        self.assertIn('unicode-bidi: isolate', tpl)


class RendererJsTests(TestCase):
    """رندر را با node اجرا می‌کند (اگر node نصب نبود، رد می‌شود)."""

    def run_js(self, text):
        # متن از stdin و به‌صورت بایت UTF-8 رد می‌شود (argv در ویندوز فارسی را خراب می‌کند)
        path = finders.find('js/px-rich.js')
        script = ("global.window={};require(process.argv[1]);"
                  "const fs=require('fs');const t=fs.readFileSync(0,'utf8');"
                  "process.stdout.write(Buffer.from(window.PXRich.render(t),'utf8'));")
        res = subprocess.run(['node', '-e', script, path], input=text.encode('utf-8'),
                             capture_output=True, check=True)
        return res.stdout.decode('utf-8')

    def setUp(self):
        if not shutil.which('node'):
            self.skipTest('node نصب نیست')

    def test_inline_code_and_bold(self):
        out = self.run_js('تابع `kind(x)` را بنویس **حتما**')
        self.assertIn('<code dir="ltr">kind(x)</code>', out)
        self.assertIn('<strong>', out)

    def test_latin_words_stay_in_one_isolate(self):
        out = self.run_js('و امروز تو Ali Arezoomandi میتونی')
        self.assertIn('<bdi dir="ltr">Ali Arezoomandi</bdi>', out)

    def test_html_escaped(self):
        out = self.run_js('<script>alert(1)</script>')
        self.assertNotIn('<script>', out)

    def test_fenced_block_and_list(self):
        out = self.run_js('مثال:\n```\nif (a<b) {\n  x();\n}\n```\n- یک\n- دو')
        self.assertIn('<pre class="px-code" dir="ltr">', out)
        self.assertIn('a&lt;b', out)
        self.assertIn('<ul><li>یک</li><li>دو</li></ul>', out)

    def test_unclosed_backtick_literal(self):
        out = self.run_js('باز `کد')
        self.assertIn('`', out)
        self.assertNotIn('<code', out)
