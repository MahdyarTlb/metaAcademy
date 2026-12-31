"""تست‌های مرحله ۴: صفحه‌ی جلسه با تب‌ها و نوار وضعیت (اسکلت فرانت‌اند)."""
import json
import re

from django.contrib.staticfiles import finders
from django.urls import reverse

from core.tests.gamify.test_logic import solve
from core.tests.gamify.test_views import BaseViewTest


def game_config(response):
    match = re.search(r'<script id="game-config" type="application/json">(.*?)</script>',
                      response.content.decode(), re.S)
    assert match, 'game-config script not found'
    return json.loads(match.group(1))


class GamifiedPageTests(BaseViewTest):
    def setUp(self):
        super().setUp()
        from core.models import ChallengeAttempt
        ChallengeAttempt.objects.create(enrollment=self.enr, challenge=self.w.c_vars,
                                        passed=True)

    def get(self, number=2):
        return self.client.get(reverse('core:session_detail', args=[self.slug, number]))

    def test_tabs_strip_and_assets_present(self):
        html = self.get().content.decode()
        for tab in ('video', 'missions', 'quiz', 'twin'):
            self.assertIn(f'data-tab="{tab}"', html)
            self.assertIn(f'data-panel="{tab}"', html)
            self.assertIn(f'aria-controls="gm-panel-{tab}"', html)
        self.assertIn('css/gamify.css', html)
        self.assertIn('js/gamify.js', html)
        self.assertIn('class="gm-strip"', html)
        self.assertIn('csrfmiddlewaretoken', html)          # کوکی CSRF برای درخواست‌های POST

    def test_quiz_assets_wired(self):
        html = self.get().content.decode()
        self.assertIn('css/gamify-quiz.css', html)
        self.assertIn('js/gamify-quiz.js', html)
        cfg = game_config(self.get())
        self.assertIn('Sortable.min.js', cfg['assets']['sortable'])
        for path in ('js/gamify-quiz.js', 'css/gamify-quiz.css', 'js/vendor/Sortable.min.js'):
            self.assertIsNotNone(finders.find(path), path)

    def test_levelup_modal_wired(self):
        js = open(finders.find('js/gamify.js'), encoding='utf-8').read()
        self.assertIn('showLevelUp', js)
        self.assertIn("emit('levelup'", js)
        # افت سطح: مودال غمگین با باران، رویداد و استایل جدا
        self.assertIn('showLevelDown', js)
        self.assertIn("emit('leveldown'", js)
        self.assertIn("openModal('down'", js)
        self.assertIn('.gm-modal.is-down', open(finders.find('css/gamify.css'), encoding='utf-8').read())
        css = open(finders.find('css/gamify.css'), encoding='utf-8').read()
        self.assertIn('.gm-modal-overlay', css)

    def test_twin_api_has_no_speed(self):
        data = self.client.get(self.u('game_twin')).json()
        self.assertNotIn('speed', data)

    def test_missions_tab_hidden_when_session_has_no_mission(self):
        self.w.s2.challenges.update(is_active=False)
        html = self.get().content.decode()
        self.assertNotIn('data-tab="missions"', html)
        self.assertNotIn('data-panel="missions"', html)
        for tab in ('video', 'quiz', 'twin'):
            self.assertIn(f'data-tab="{tab}"', html)

    def test_twin_assets_and_layout_wired(self):
        html = self.get().content.decode()
        self.assertIn('css/gamify-twin.css', html)
        self.assertIn('js/gamify-twin.js', html)
        self.assertIn('data-gm-twin-summary', html)
        video = html.split('data-panel="video"', 1)[1].split('data-panel="missions"', 1)[0]
        self.assertIn('data-gm-twin-summary', video)         # کارت خلاصه داخل پنل ویدیو
        self.assertIn('sd-stage', video)
        self.assertEqual(game_config(self.get())['session_number'], 2)
        for path in ('js/gamify-twin.js', 'css/gamify-twin.css'):
            self.assertIsNotNone(finders.find(path), path)

    def test_quiz_count_in_config_is_capped_by_available_questions(self):
        self.w.question('true_false', session=self.w.s2)
        self.w.s2.quiz_count = 10
        self.w.s2.save()
        self.assertEqual(game_config(self.get())['quiz_count'], 1)

    def test_icons_and_badge_modal_wired(self):
        html = self.get().content.decode()
        self.assertLess(html.index('js/gamify-icons.js'), html.index('js/gamify.js'))   # آیکون‌ها قبل از هسته
        icons = open(finders.find('js/gamify-icons.js'), encoding='utf-8').read()
        for emoji in ('🧭', '🔍', '🛠', '🏆', '👑', '🏅', '✓', '←'):
            self.assertIn(emoji, icons)                      # نگاشت ایموجی → آیکون
        core = open(finders.find('js/gamify.js'), encoding='utf-8').read()
        self.assertIn('showBadges', core)
        self.assertIn("on('quiz', celebrateBadges)", core)
        self.assertIn("on('attempt', celebrateBadges)", core)

    def test_code_font_falls_back_to_persian_font(self):
        # JetBrains حروف و ارقام فارسی ندارد؛ پشته‌ی فونت باید یکان‌بخش را هم داشته باشد
        css = open(finders.find('css/gamify.css'), encoding='utf-8').read()
        self.assertIn("--gm-font-code: 'JetBrains Mono', var(--font-body)", css)
        for name in ('gamify-missions', 'gamify-quiz', 'gamify-twin'):
            text = open(finders.find('css/%s.css' % name), encoding='utf-8').read()
            self.assertNotIn('var(--font-mono)', text, name)

    def test_rate_limit_modal_wired(self):
        core = open(finders.find('js/gamify.js'), encoding='utf-8').read()
        self.assertIn('showRateLimit', core)
        self.assertIn("failure.code === 'rate_limited'", core)
        self.assertIn('retry_after', core)

    def test_unstarted_concept_is_red_in_radar(self):
        js = open(finders.find('js/gamify-twin.js'), encoding='utf-8').read()
        self.assertRegex(js, r"""s\.status === ['"]weak['"] \|\| s\.status === ['"]new['"]""")

    def test_video_tab_is_default_and_other_panels_hidden(self):
        html = self.get().content.decode()
        self.assertRegex(html, r'data-tab="video"[^>]*aria-selected="true"')
        for tab in ('missions', 'quiz', 'twin'):
            self.assertRegex(html, rf'data-panel="{tab}"[^>]*hidden')
        self.assertNotRegex(html, r'data-panel="video"[^>]*hidden')

    def test_existing_video_content_still_inside_video_panel(self):
        self.w.s2.description = 'توضیح جلسه‌ی دو'
        self.w.s2.save()
        html = self.get().content.decode()
        video = html.split('data-panel="video"', 1)[1].split('data-panel="missions"', 1)[0]
        self.assertIn('sd-stage', video)
        self.assertIn('توضیح جلسه‌ی دو', video)
        self.assertNotIn('sd-nav', video)                    # ناوبری جلسه‌ها بیرون از پنل‌ها می‌ماند
        self.assertIn('sd-nav', html.split('data-panel="twin"', 1)[1])

    def test_config_json_is_valid_and_contains_urls(self):
        cfg = game_config(self.get())
        self.assertTrue(cfg['enabled'] and cfg['session_open'])
        self.assertEqual(cfg['urls']['state'], self.u('game_session_state', 2))
        self.assertEqual(cfg['profile']['level'], 1)
        self.assertEqual(cfg['enrollment_id'], self.enr.id)

    def test_strip_shows_profile_in_persian_digits(self):
        from core.models import ChallengeAttempt
        ChallengeAttempt.objects.filter(enrollment=self.enr).delete()
        solve(self.enr, self.w.c_vars)                      # ۲۰ XP
        html = self.get().content.decode()
        self.assertIn('۲۰ / ۱۰۰ XP', html)
        self.assertIn('۵۰ XP تا سطح ۲', html)
        self.assertIn('سطح ۱ — آغازگر', html)
        self.assertIn('🧭', html)
        cfg = game_config(self.get())
        self.assertEqual(cfg['profile']['xp'], 20)

    def test_future_session_is_flagged_closed_in_config(self):
        from unittest import mock
        from core import gamify as g

        # قفل ترتیبی جلسه‌ها را خاموش می‌کنیم تا فقط پرچم session_open سنجیده شود
        with mock.patch.object(g, 'first_incomplete_prerequisite_session', return_value=None):
            cfg = game_config(self.get(3))
        self.assertFalse(cfg['session_open'])

    def test_locked_session_redirects_to_previous_session(self):
        # جلسه‌ی ۲ کامل نشده، پس ورود به جلسه‌ی ۳ به جلسه‌ی ۲ برمی‌گردد
        r = self.get(3)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], reverse('core:session_detail', args=[self.slug, 2]))
    
    def test_static_files_exist(self):
        self.assertIsNotNone(finders.find('css/gamify.css'))
        self.assertIsNotNone(finders.find('js/gamify.js'))


class NonGamifiedPageTests(BaseViewTest):
    """دوره‌ی بدون is_gamified باید دقیقاً مثل قبل بماند."""

    def test_page_is_unchanged_without_game_ui(self):
        self.w.bootcamp.is_gamified = False
        self.w.bootcamp.save()
        r = self.client.get(reverse('core:session_detail', args=[self.slug, 2]))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        for marker in ('gm-root', 'gm-tab', 'gamify.css', 'gamify.js', 'game-config'):
            self.assertNotIn(marker, html)
        self.assertIn('sd-stage', html)
        self.assertIn('sd-nav', html)
