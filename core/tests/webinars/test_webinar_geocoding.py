import datetime
from decimal import Decimal

from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from core import geocoding
from core.admin_webinar import resolve_coordinates
from core.models import Webinar

ADDR = 'تهران، خیابان انقلاب، نبش خیابان ۱۲ فروردین، پلاک ۱۲۳۴، طبقه سوم'


def mk(slug='g1', **kw):
    data = dict(title='وبینار ' + slug, slug=slug, summary='خلاصه', description='توضیح', kind='in_person',
                venue_name='سالن', venue_address=ADDR,
                starts_at=timezone.now() + datetime.timedelta(days=5), capacity=10, price=0)
    data.update(kw)
    return Webinar.objects.create(**data)


class GeocodingTests(SimpleTestCase):
    def test_candidate_queries_go_from_specific_to_general(self):
        qs = geocoding.candidate_queries(ADDR, 'سالن همایش')
        self.assertEqual(qs[0], 'تهران، خیابان انقلاب، نبش خیابان ۱۲ فروردین، پلاک ۱۲۳۴، طبقه سوم')
        self.assertIn('سالن همایش، تهران', qs)
        self.assertLessEqual(len(qs), geocoding.MAX_QUERIES)

    def test_first_hit_is_exact_and_stops(self):
        calls = []

        def fetch(q):
            calls.append(q)
            return {'lat': '35.70123456', 'lon': '51.39', 'display_name': 'جایی'}
        r = geocoding.geocode_address(ADDR, fetch=fetch, sleep=lambda s: None)
        self.assertEqual(len(calls), 1)
        self.assertTrue(r['exact'])
        self.assertEqual(r['lat'], Decimal('35.701235'))

    def test_falls_back_to_shorter_address(self):
        def fetch(q):
            return {'lat': '35.7', 'lon': '51.4', 'display_name': 'x'} if q.count('،') <= 1 else None
        r = geocoding.geocode_address(ADDR, fetch=fetch, sleep=lambda s: None)
        self.assertFalse(r['exact'])

    def test_network_error_returns_none(self):
        def boom(q):
            raise OSError('no network')
        self.assertIsNone(geocoding.geocode_address(ADDR, fetch=boom, sleep=lambda s: None))


class ResolveCoordinatesTests(TestCase):
    found = {'lat': Decimal('35.1'), 'lng': Decimal('51.2'), 'label': 'x', 'query': 'q', 'exact': True}

    def test_changed_address_replaces_stale_coordinates(self):
        w = mk(venue_lat=Decimal('35.7008'), venue_lng=Decimal('51.3913'))
        status, _ = resolve_coordinates(w, ['venue_address'], geocode=lambda a, n: self.found)
        self.assertEqual(status, 'found')
        self.assertEqual((w.venue_lat, w.venue_lng), (Decimal('35.1'), Decimal('51.2')))

    def test_changed_address_with_no_result_clears_old_pin(self):
        w = mk(venue_lat=Decimal('35.7008'), venue_lng=Decimal('51.3913'))
        status, _ = resolve_coordinates(w, ['venue_address'], geocode=lambda a, n: None)
        self.assertEqual(status, 'cleared')
        self.assertFalse(w.has_map_point)

    def test_manually_edited_coordinates_are_kept(self):
        w = mk(venue_lat=Decimal('35.7008'), venue_lng=Decimal('51.3913'))
        called = []
        status, _ = resolve_coordinates(w, ['venue_address', 'venue_lat'],
                                        geocode=lambda a, n: called.append(1))
        self.assertEqual(status, 'skip')
        self.assertFalse(called)
        self.assertEqual(w.venue_lat, Decimal('35.7008'))

    def test_unchanged_address_with_pin_does_nothing(self):
        w = mk(venue_lat=Decimal('35.7008'), venue_lng=Decimal('51.3913'))
        status, _ = resolve_coordinates(w, ['title'], geocode=lambda a, n: self.found)
        self.assertEqual(status, 'skip')

    def test_online_webinar_is_skipped(self):
        w = mk(kind='online', venue_address='', live_url='https://x.ir')
        status, _ = resolve_coordinates(w, ['venue_address'], geocode=lambda a, n: self.found)
        self.assertEqual(status, 'skip')

    def test_missing_pin_is_looked_up(self):
        w = mk()
        status, _ = resolve_coordinates(w, ['title'], geocode=lambda a, n: self.found)
        self.assertEqual(status, 'found')


class MapEmbedTests(TestCase):
    def test_embed_url_has_marker_and_bbox(self):
        w = mk(venue_lat=Decimal('35.7008'), venue_lng=Decimal('51.3913'))
        w.refresh_from_db()
        self.assertIn('openstreetmap.org/export/embed.html', w.osm_embed_url)
        self.assertIn('marker=35.700800,51.391300', w.osm_embed_url)

    def test_detail_never_renders_a_map_iframe(self):
        """نقشه‌ی داخل صفحه حذف شده؛ فقط دکمه‌ی «مسیریابی با نشان» می‌ماند (و فقط وقتی لینک/مختصات هست)."""
        w = mk(venue_lat=Decimal('35.7008'), venue_lng=Decimal('51.3913'))
        r = self.client.get(reverse('core:webinar_detail', args=[w.slug]))
        self.assertNotContains(r, '<iframe')
        self.assertContains(r, 'مسیریابی با نشان')
        w2 = mk('g2')
        r2 = self.client.get(reverse('core:webinar_detail', args=[w2.slug]))
        self.assertNotContains(r2, '<iframe')
        self.assertNotContains(r2, 'مسیریابی با نشان')
