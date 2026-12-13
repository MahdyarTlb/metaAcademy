import datetime
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.admin_webinar import resolve_coordinates
from core.models import Webinar

LINK = 'https://nshn.ir/65_bvFCTIx15QI'
LINK2 = 'https://nshn.ir/ee_bvFZZOx1Lx5'


def mk(slug='n1', **kw):
    data = dict(title='وبینار ' + slug, slug=slug, summary='خلاصه', description='توضیح', kind='in_person',
                venue_name='سالن', venue_address='تهران، خیابان آزادی',
                starts_at=timezone.now() + datetime.timedelta(days=5), capacity=10, price=0)
    data.update(kw)
    return Webinar.objects.create(**data)


class NeshanManualLinkTests(TestCase):
    def test_manual_link_wins_over_coordinates(self):
        w = mk(neshan_link=LINK, venue_lat=Decimal('35.7'), venue_lng=Decimal('51.4'))
        self.assertEqual(w.neshan_url, LINK)
        self.assertEqual(w.neshan_ios_url, '')
        self.assertEqual(w.map_embed_url, LINK)

    def test_embed_url_overrides_iframe_only(self):
        embed = 'https://neshan.org/maps/embed/abc'
        w = mk(neshan_link=LINK, neshan_embed_url=embed)
        self.assertEqual(w.map_embed_url, embed)
        self.assertEqual(w.neshan_url, LINK)

    def test_falls_back_to_coordinates_then_nothing(self):
        w = mk(venue_lat=Decimal('35.7'), venue_lng=Decimal('51.4'))
        self.assertTrue(w.neshan_url.startswith('https://nshn.ir/?lat='))
        self.assertIn('openstreetmap.org', w.map_embed_url)
        self.assertEqual(mk('n2').map_embed_url, '')

    def test_only_neshan_https_links_are_valid(self):
        for bad in ('http://nshn.ir/abc', 'https://evil.example/x', 'javascript:alert(1)',
                    'https://nshn.ir.evil.com/x'):
            with self.assertRaises(ValidationError, msg=bad) as cm:
                mk(f'bad{abs(hash(bad))}', neshan_link=bad).clean()
            self.assertIn('neshan_link', cm.exception.message_dict)
        for good in (LINK, LINK2, 'https://neshan.org/maps/@35.7,51.4,15z'):
            mk(f'ok{abs(hash(good))}', neshan_link=good).clean()

    def test_embed_url_is_validated_too(self):
        w = mk(neshan_embed_url='https://evil.example/frame')
        with self.assertRaises(ValidationError) as cm:
            w.clean()
        self.assertIn('neshan_embed_url', cm.exception.message_dict)

    def test_detail_button_and_iframe_use_the_admin_link(self):
        w = mk(neshan_link=LINK)
        r = self.client.get(reverse('core:webinar_detail', args=[w.slug]))
        self.assertContains(r, f'href="{LINK}"')
        self.assertContains(r, f'<iframe src="{LINK}"')
        self.assertNotContains(r, 'openstreetmap.org')

    def test_two_webinars_open_two_different_places(self):
        a, b = mk('a1', neshan_link=LINK), mk('b1', neshan_link=LINK2)
        ra = self.client.get(reverse('core:webinar_detail', args=[a.slug]))
        rb = self.client.get(reverse('core:webinar_detail', args=[b.slug]))
        self.assertContains(ra, LINK)
        self.assertNotContains(ra, LINK2)
        self.assertContains(rb, LINK2)
        self.assertNotContains(rb, LINK)

    def test_no_auto_geocoding_when_link_is_set(self):
        w = mk(neshan_link=LINK)
        called = []
        status, _ = resolve_coordinates(w, ['venue_address'], geocode=lambda a, n: called.append(1))
        self.assertEqual(status, 'skip')
        self.assertFalse(called)
