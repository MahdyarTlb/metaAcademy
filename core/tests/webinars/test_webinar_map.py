import datetime
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import Student, Webinar


def mk(slug='m1', **kw):
    data = dict(title='وبینار ' + slug, slug=slug, summary='خلاصه', description='توضیح', kind='in_person',
                venue_name='سالن', venue_address='تهران، خیابان آزادی',
                starts_at=timezone.now() + datetime.timedelta(days=5), capacity=10, price=0)
    data.update(kw)
    return Webinar.objects.create(**data)


class NeshanLinkTests(TestCase):
    def test_urls_built_from_coordinates(self):
        w = mk(venue_lat=Decimal('35.700800'), venue_lng=Decimal('51.391300'))
        w.refresh_from_db()
        self.assertEqual(w.neshan_url, 'https://nshn.ir/?lat=35.700800&lng=51.391300')
        self.assertEqual(w.neshan_ios_url, 'neshan://?ll=35.700800,51.391300')

    def test_no_coordinates_no_url(self):
        w = mk()
        self.assertEqual(w.neshan_url, '')
        self.assertEqual(w.neshan_ios_url, '')

    def test_clean_requires_both_coordinates(self):
        w = mk(venue_lat=Decimal('35.7'))
        with self.assertRaises(ValidationError) as cm:
            w.clean()
        self.assertIn('venue_lng', cm.exception.message_dict)

    def test_detail_shows_neshan_button_and_not_google_maps(self):
        w = mk(venue_lat=Decimal('35.7008'), venue_lng=Decimal('51.3913'))
        r = self.client.get(reverse('core:webinar_detail', args=[w.slug]))
        self.assertContains(r, 'مسیریابی با نشان')
        self.assertContains(r, 'https://nshn.ir/?lat=35.700800&amp;lng=51.391300')
        self.assertNotContains(r, 'google.com/maps')

    def test_detail_without_coordinates_has_no_button(self):
        w = mk()
        r = self.client.get(reverse('core:webinar_detail', args=[w.slug]))
        self.assertNotContains(r, 'مسیریابی با نشان')
        self.assertContains(r, w.venue_address)
