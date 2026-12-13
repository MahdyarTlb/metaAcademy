import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core import admin_webinar as aw
from core.models import Student, Webinar, WebinarRegistration, WebinarSpeaker, speaker_initial


def mk_student(n=1):
    return Student.objects.create(name=f'کاربر {n}', age=22, phone_number=f'0913000{n:04d}',
                                  national_code=f'00223456{n:02d}', reshte='x')


def mk_webinar(slug='sp1', days=5, **kw):
    data = dict(title='وبینار ' + slug, slug=slug, summary='خلاصه', description='توضیح', kind='online',
                starts_at=timezone.now() + datetime.timedelta(days=days),
                capacity=10, price=0, live_url='https://www.aparat.com/v/abc')
    data.update(kw)
    return Webinar.objects.create(**data)


class SpeakerModelTests(TestCase):
    def test_multiple_speakers_in_order(self):
        w = mk_webinar()
        WebinarSpeaker.objects.create(webinar=w, name='ب', order=2)
        WebinarSpeaker.objects.create(webinar=w, name='الف', order=1)
        WebinarSpeaker.objects.create(webinar=w, name='ج', order=3)
        self.assertEqual([s.name for s in w.get_speakers()], ['الف', 'ب', 'ج'])
        self.assertEqual(w.speakers_text, 'الف، ب، ج')

    def test_speakers_line_includes_titles(self):
        w = mk_webinar()
        WebinarSpeaker.objects.create(webinar=w, name='دکتر احمدی', title='مدیر فنی', order=0)
        WebinarSpeaker.objects.create(webinar=w, name='مهندس کریمی', order=1)
        self.assertEqual(w.speakers_line, 'دکتر احمدی — مدیر فنی؛ مهندس کریمی')

    def test_legacy_single_speaker_fallback(self):
        w = mk_webinar(speaker_name='استاد قدیمی', speaker_title='سمت')
        sps = w.get_speakers()
        self.assertEqual(len(sps), 1)
        self.assertEqual(sps[0].name, 'استاد قدیمی')
        self.assertEqual(sps[0].title, 'سمت')

    def test_new_speakers_win_over_legacy_fields(self):
        w = mk_webinar(speaker_name='قدیمی')
        WebinarSpeaker.objects.create(webinar=w, name='جدید')
        self.assertEqual([s.name for s in w.get_speakers()], ['جدید'])

    def test_no_speaker_returns_empty(self):
        w = mk_webinar()
        self.assertEqual(w.get_speakers(), [])
        self.assertEqual(w.speakers_text, '')

    def test_deleting_webinar_deletes_speakers(self):
        w = mk_webinar()
        WebinarSpeaker.objects.create(webinar=w, name='x')
        w.delete()
        self.assertEqual(WebinarSpeaker.objects.count(), 0)

    def test_initial_skips_honorifics(self):
        self.assertEqual(speaker_initial('دکتر سارا احمدی'), 'س')
        self.assertEqual(speaker_initial('مهندس علی'), 'ع')
        self.assertEqual(speaker_initial(''), '؟')

    def test_google_calendar_url(self):
        w = mk_webinar()
        url = w.google_calendar_url
        self.assertTrue(url.startswith('https://calendar.google.com/calendar/render?'))
        self.assertIn('action=TEMPLATE', url)
        self.assertIn('dates=', url)


class SpeakerPageTests(TestCase):
    def setUp(self):
        self.student = mk_student()
        s = self.client.session
        s['auth_student_id'] = self.student.pk
        s.save()

    def detail(self, slug):
        return self.client.get(reverse('core:webinar_detail', args=[slug]))

    def test_detail_shows_all_speakers(self):
        w = mk_webinar()
        WebinarSpeaker.objects.create(webinar=w, name='استاد اول', title='سمت اول', bio='بیوی اول', order=0)
        WebinarSpeaker.objects.create(webinar=w, name='استاد دوم', title='سمت دوم', order=1)
        r = self.detail(w.slug)
        self.assertEqual(r.status_code, 200)
        for text in ('استاد اول', 'سمت اول', 'بیوی اول', 'استاد دوم', 'سمت دوم'):
            self.assertContains(r, text)

    def test_detail_legacy_speaker_still_shown(self):
        w = mk_webinar(speaker_name='استاد قدیمی')
        self.assertContains(self.detail(w.slug), 'استاد قدیمی')

    def test_detail_without_speakers_has_no_speakers_section(self):
        w = mk_webinar()
        self.assertNotContains(self.detail(w.slug), 'id="speakers"')

    def test_live_link_hidden_until_confirmed(self):
        w = mk_webinar()
        self.assertNotContains(self.detail(w.slug), 'https://www.aparat.com/v/abc')
        reg = WebinarRegistration.objects.create(webinar=w, student=self.student, amount_due=0)
        reg.confirm()
        r = self.detail(w.slug)
        self.assertContains(r, 'https://www.aparat.com/v/abc')
        self.assertContains(r, reg.reservation_code)

    def test_list_card_shows_speakers(self):
        w = mk_webinar()
        WebinarSpeaker.objects.create(webinar=w, name='استاد اول', order=0)
        WebinarSpeaker.objects.create(webinar=w, name='استاد دوم', order=1)
        r = self.client.get(reverse('core:webinar_list'))
        self.assertContains(r, 'استاد اول')
        self.assertContains(r, 'استاد دوم')

    def test_list_card_collapses_many_speakers(self):
        w = mk_webinar()
        for i, n in enumerate(['الف', 'ب', 'ج', 'د']):
            WebinarSpeaker.objects.create(webinar=w, name=f'استاد {n}', order=i)
        r = self.client.get(reverse('core:webinar_list'))
        self.assertContains(r, 'استاد الف')
        self.assertContains(r, 'استاد دیگر')

    def test_invoice_rows_list_all_speakers(self):
        from core import webinar_invoice
        w = mk_webinar()
        WebinarSpeaker.objects.create(webinar=w, name='استاد اول', order=0)
        WebinarSpeaker.objects.create(webinar=w, name='استاد دوم', order=1)
        reg = WebinarRegistration.objects.create(webinar=w, student=self.student, amount_due=0)
        reg.confirm()
        flat = str(webinar_invoice.build_rows(reg))
        self.assertIn('استاد اول', flat)
        self.assertIn('استاد دوم', flat)


class SpeakerAdminTests(TestCase):
    def test_admin_has_speaker_inline_and_no_legacy_fields(self):
        names = [i.__name__ for i in aw.WebinarAdmin.inlines]
        self.assertIn('WebinarSpeakerInline', names)
        flat = [f for _, opts in aw.WebinarAdmin.fieldsets for f in opts['fields']]
        self.assertNotIn('speaker_name', flat)
        self.assertEqual(aw.WebinarSpeakerInline.min_num, 1)
