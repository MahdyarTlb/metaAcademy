import datetime
import json

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core import gamify
from core.models import Webinar
from core.views import home_webinars


def mk(slug, days, **kw):
    data = dict(title='وبینار ' + slug, slug=slug, summary='خلاصه', description='توضیح', kind='online',
                starts_at=timezone.now() + datetime.timedelta(days=days), duration_minutes=60,
                capacity=10, price=0, live_url='https://www.aparat.com/v/x')
    data.update(kw)
    return Webinar.objects.create(**data)


class HomeWebinarsTests(TestCase):
    def test_upcoming_first_nearest_first(self):
        far, near, mid = mk('far', 30), mk('near', 2), mk('mid', 10)
        self.assertEqual([w.slug for w in home_webinars()], ['near', 'mid', 'far'])
        self.assertTrue(home_webinars()[0].home_is_next)

    def test_limit_and_filled_with_latest_past(self):
        mk('up1', 3)
        mk('past-old', -40)
        mk('past-new', -5)
        mk('past-older', -90)
        slugs = [w.slug for w in home_webinars()]
        self.assertEqual(slugs, ['up1', 'past-new', 'past-old'])

    def test_inactive_hidden(self):
        mk('hidden', 3, is_active=False)
        self.assertEqual(home_webinars(), [])

    def test_home_page_shows_cards_and_links(self):
        w = mk('hw1', 3, title='وبینار ویژه‌ی خانه')
        r = self.client.get(reverse('core:home'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'وبینار ویژه‌ی خانه')
        self.assertContains(r, reverse('core:webinar_detail', args=[w.slug]))
        self.assertContains(r, reverse('core:webinar_list'))
        self.assertContains(r, 'نزدیک‌ترین رویداد')

    def test_home_page_without_webinars_still_renders(self):
        r = self.client.get(reverse('core:home'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'فعلاً وبینار فعالی ثبت نشده است')

    def test_home_hero_promotes_digital_twin(self):
        r = self.client.get(reverse('core:home'))
        self.assertContains(r, reverse('core:digital_twin'))
        self.assertContains(r, 'data-twin-stage')
        self.assertNotContains(r, 'ParseX Engine')


class DigitalTwinPageTests(TestCase):
    def test_public_page_renders_all_slides(self):
        r = self.client.get(reverse('core:digital_twin'))
        self.assertEqual(r.status_code, 200)
        for sid in ('slide-1', 'slide-2', 'slide-3', 'slide-4', 'slide-5', 'slide-6', 'slide-7'):
            self.assertContains(r, f'id="{sid}"')
        self.assertContains(r, 'id="dcSvg"')
        self.assertContains(r, 'id="skSvg"')

    def test_config_matches_real_gamify_constants(self):
        r = self.client.get(reverse('core:digital_twin'))
        cfg = r.context['twin_config']
        self.assertEqual(cfg['decay'], gamify.DECAY_PER_DAY)
        self.assertEqual(cfg['strong'], gamify.STRONG_THRESHOLD)
        self.assertEqual(cfg['mid'], gamify.MID_THRESHOLD)
        self.assertEqual(cfg['prereq'], gamify.PREREQ_THRESHOLD)
        self.assertEqual(cfg['review_days'], gamify.REVIEW_AFTER_DAYS)
        html = r.content.decode()
        start = html.index('id="twin-config"')
        payload = html[html.index('>', start) + 1: html.index('</script>', start)]
        self.assertEqual(json.loads(payload)['decay'], gamify.DECAY_PER_DAY)
