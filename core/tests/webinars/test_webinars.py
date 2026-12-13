import datetime
import re
from io import BytesIO

from django.contrib import messages as dj_messages
from django.contrib.messages.storage.fallback import FallbackStorage
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from core import admin_webinar as aw
from core.models import (RESERVATION_ALPHABET, Student, Webinar, WebinarRegistration,
                         generate_reservation_code)


def mk_student(n, **kw):
    return Student.objects.create(name=f'کاربر {n}', age=22, phone_number=f'0912000{n:04d}',
                                  national_code=f'00123456{n:02d}', reshte='x', **kw)


def mk_webinar(slug='w1', days=5, **kw):
    data = dict(title='وبینار ' + slug, slug=slug, summary='خلاصه', description='توضیح', kind='online',
                speaker_name='استاد', starts_at=timezone.now() + datetime.timedelta(days=days),
                capacity=2, price=0, live_url='https://www.aparat.com/v/abc')
    data.update(kw)
    return Webinar.objects.create(**data)


class Base(TestCase):
    def setUp(self):
        self.s1, self.s2, self.s3 = mk_student(1), mk_student(2), mk_student(3)

    def login(self, student):
        s = self.client.session
        s['auth_student_id'] = student.pk
        s.save()

    def url(self, name, slug='w1'):
        return reverse(f'core:{name}', args=[slug])


class ModelTests(Base):
    def test_reservation_code_charset_length_unique(self):
        codes = {generate_reservation_code() for _ in range(300)}
        for c in codes:
            self.assertRegex(c, r'^[A-Z2-9]{8}$')
            self.assertFalse(set(c) & set('OI01'))
        self.assertTrue(set(RESERVATION_ALPHABET) >= set(''.join(codes)))

    def test_jalali_weekday_and_time(self):
        tehran = timezone.get_fixed_timezone(210)
        w = mk_webinar(starts_at=datetime.datetime(2026, 12, 5, 18, 30, tzinfo=tehran))   # شنبه ۱۴ آذر ۱۴۰۵
        self.assertEqual(w.jalali_date, '1405/09/14')
        self.assertEqual(w.weekday_fa, 'شنبه')
        self.assertEqual(w.time_text, '18:30')
        self.assertEqual(w.when_text, 'شنبه 1405/09/14 — ساعت 18:30')

    def test_capacity_counts_pending_and_confirmed_not_cancelled(self):
        w = mk_webinar(capacity=2)
        r1 = WebinarRegistration.objects.create(webinar=w, student=self.s1)
        r2 = WebinarRegistration.objects.create(webinar=w, student=self.s2)
        self.assertTrue(w.is_full)
        r2.cancel()
        self.assertEqual(w.seats_left, 1)
        self.assertFalse(w.is_full)

    def test_cancel_clears_code_and_confirm_issues_one(self):
        w = mk_webinar()
        r = WebinarRegistration.objects.create(webinar=w, student=self.s1)
        r.confirm()
        self.assertEqual(len(r.reservation_code), 8)
        r.cancel()
        self.assertIsNone(r.reservation_code)

    def test_in_person_requires_address(self):
        from django.core.exceptions import ValidationError
        w = Webinar(title='t', slug='t', summary='s', description='d', kind='in_person',
                    speaker_name='x', starts_at=timezone.now())
        with self.assertRaises(ValidationError):
            w.full_clean()

    def test_hybrid_requires_both_physical_address_and_live_url(self):
        from django.core.exceptions import ValidationError
        w = Webinar(
            title='ترکیبی', slug='hybrid', summary='s', description='d',
            kind=Webinar.KIND_HYBRID, speaker_name='x', starts_at=timezone.now(),
            live_url='',
        )
        with self.assertRaises(ValidationError) as exc:
            w.full_clean()
        self.assertIn('venue_address', exc.exception.message_dict)
        self.assertIn('live_url', exc.exception.message_dict)

        w.venue_address = 'تهران، سالن همایش'
        with self.assertRaises(ValidationError) as exc:
            w.full_clean()
        self.assertIn('live_url', exc.exception.message_dict)

        w.live_url = 'https://www.aparat.com/v/hybrid'
        w.full_clean()

    def test_hybrid_exposes_both_attendance_modes_and_place(self):
        w = mk_webinar(
            'hybrid-place', kind=Webinar.KIND_HYBRID,
            venue_name='سالن مرکزی', venue_address='تهران',
            live_url='https://www.aparat.com/v/hybrid',
        )
        self.assertTrue(w.is_hybrid)
        self.assertTrue(w.is_online)
        self.assertTrue(w.is_in_person)
        self.assertIn('سالن مرکزی', w.place_text)
        self.assertIn('تهران', w.place_text)
        self.assertIn('آنلاین', w.place_text)


class AccessTests(Base):
    def test_list_and_detail_are_public(self):
        mk_webinar()
        for name, args in (('webinar_list', []), ('webinar_detail', ['w1'])):
            r = self.client.get(reverse(f'core:{name}', args=args))
            self.assertEqual(r.status_code, 200)

    def test_guest_detail_shows_login_cta_and_no_live_link(self):
        w = mk_webinar()
        r = self.client.get(reverse('core:webinar_detail', args=[w.slug]))
        self.assertContains(r, f"{reverse('core:check_view')}?next={reverse('core:webinar_detail', args=[w.slug])}")
        self.assertNotContains(r, reverse('core:webinar_register', args=[w.slug]))
        if w.live_url:
            self.assertNotContains(r, w.live_url)

    def test_guest_register_redirects_to_login_then_back_to_detail(self):
        w = mk_webinar()
        for method in (self.client.post, self.client.get):
            r = method(reverse('core:webinar_register', args=[w.slug]))
            self.assertEqual(r.status_code, 302)
            self.assertIn(reverse('core:check_view'), r['Location'])
            self.assertIn(f"next={reverse('core:webinar_detail', args=[w.slug])}", r['Location'])
        self.assertEqual(WebinarRegistration.objects.count(), 0)

    def test_guest_cannot_use_other_webinar_actions(self):
        w = mk_webinar()
        for name in ('webinar_payment', 'webinar_certificate', 'webinar_invoice'):
            r = self.client.get(reverse(f'core:{name}', args=[w.slug]))
            self.assertEqual(r.status_code, 302)
            self.assertIn(reverse('core:check_view'), r['Location'])

    def test_bootcamp_list_is_public(self):
        r = self.client.get(reverse('core:bootcamp_list'))
        self.assertEqual(r.status_code, 200)

    def test_header_has_webinar_link(self):
        r = self.client.get(reverse('core:home'))
        self.assertContains(r, reverse('core:webinar_list'))

    def test_list_shows_upcoming_and_past_and_hides_inactive(self):
        mk_webinar('up')
        mk_webinar('old', days=-5)
        mk_webinar('hidden', is_active=False)
        self.login(self.s1)
        r = self.client.get(reverse('core:webinar_list'))
        self.assertContains(r, 'وبینار up')
        self.assertContains(r, 'وبینار old')
        self.assertNotContains(r, 'وبینار hidden')
        self.assertContains(r, 'wb-card')
        self.assertEqual(self.client.get(self.url('webinar_detail', 'hidden')).status_code, 404)


class FreeRegistrationTests(Base):
    def setUp(self):
        super().setUp()
        self.w = mk_webinar()
        self.login(self.s1)

    def test_register_free_confirms_with_code_and_invoice(self):
        r = self.client.post(self.url('webinar_register'))
        reg = WebinarRegistration.objects.get()
        self.assertTrue(reg.is_confirmed)
        self.assertRegex(reg.reservation_code, r'^[A-Z2-9]{8}$')
        page = self.client.get(self.url('webinar_detail'))
        self.assertContains(page, reg.reservation_code)
        self.assertContains(page, 'https://www.aparat.com/v/abc')        # لینک پخش فقط بعد از ثبت‌نام
        inv = self.client.get(self.url('webinar_invoice'))
        self.assertEqual(inv.status_code, 200)
        self.assertEqual(inv['Content-Type'], 'image/jpeg')
        self.assertEqual(Image.open(BytesIO(inv.content)).size, (1240, 1754))
        self.assertIn('attachment', self.client.get(self.url('webinar_invoice') + '?download=1')['Content-Disposition'])

    def test_live_link_hidden_before_registration(self):
        self.assertNotContains(self.client.get(self.url('webinar_detail')), 'https://www.aparat.com/v/abc')

    def test_double_register_keeps_single_row(self):
        self.client.post(self.url('webinar_register'))
        self.client.post(self.url('webinar_register'))
        self.assertEqual(WebinarRegistration.objects.count(), 1)

    def test_capacity_full_blocks_third_user(self):
        self.client.post(self.url('webinar_register'))
        self.login(self.s2)
        self.client.post(self.url('webinar_register'))
        self.login(self.s3)
        self.client.post(self.url('webinar_register'))
        self.assertEqual(WebinarRegistration.objects.count(), 2)
        self.assertContains(self.client.get(self.url('webinar_detail')), 'ظرفیت این وبینار تکمیل شده است')

    def test_cancel_frees_seat_and_allows_reregister_with_new_code(self):
        self.client.post(self.url('webinar_register'))
        old = WebinarRegistration.objects.get().reservation_code
        self.client.post(self.url('webinar_cancel'))
        reg = WebinarRegistration.objects.get()
        self.assertTrue(reg.is_cancelled)
        self.assertEqual(self.w.seats_left, 2)
        self.assertEqual(self.client.get(self.url('webinar_invoice')).status_code, 404)
        self.client.post(self.url('webinar_register'))
        reg.refresh_from_db()
        self.assertTrue(reg.is_confirmed)
        self.assertEqual(WebinarRegistration.objects.count(), 1)
        self.assertNotEqual(reg.reservation_code, None)

    def test_cannot_register_or_cancel_after_start(self):
        started = mk_webinar('started', days=0, starts_at=timezone.now() - datetime.timedelta(minutes=5))
        self.client.post(self.url('webinar_register', 'started'))
        self.assertEqual(WebinarRegistration.objects.filter(webinar=started).count(), 0)
        reg = WebinarRegistration.objects.create(webinar=started, student=self.s1)
        reg.confirm()
        self.client.post(self.url('webinar_cancel', 'started'))
        reg.refresh_from_db()
        self.assertTrue(reg.is_confirmed)

    def test_invoice_requires_confirmed(self):
        self.assertEqual(self.client.get(self.url('webinar_invoice')).status_code, 404)

    def test_other_user_cannot_get_my_invoice(self):
        self.client.post(self.url('webinar_register'))
        self.login(self.s2)
        self.assertEqual(self.client.get(self.url('webinar_invoice')).status_code, 404)

    def test_dashboard_lists_my_webinars(self):
        self.client.post(self.url('webinar_register'))
        r = self.client.get(reverse('core:dashboard'))
        self.assertContains(r, 'وبینارهای من')
        self.assertContains(r, 'وبینار w1')


class PaidRegistrationTests(Base):
    def setUp(self):
        super().setUp()
        self.w = mk_webinar('paid', price=120000)
        self.login(self.s1)

    def reg(self):
        return WebinarRegistration.objects.get()

    def test_paid_flow_pending_payment_admin_confirm_invoice(self):
        r = self.client.post(self.url('webinar_register', 'paid'))
        self.assertRedirects(r, self.url('webinar_payment', 'paid'), fetch_redirect_response=False)
        reg = self.reg()
        self.assertTrue(reg.is_pending)
        self.assertIsNone(reg.reservation_code)
        self.assertEqual(reg.amount_due, 120000)
        self.assertEqual(self.client.get(self.url('webinar_invoice', 'paid')).status_code, 404)

        page = self.client.get(self.url('webinar_payment', 'paid'))
        self.assertContains(page, '6219-8619-9587-9706')
        self.client.post(self.url('webinar_payment', 'paid'), {'tracking_code': '12'})        # کوتاه
        self.assertEqual(self.reg().tracking_code, '')
        self.client.post(self.url('webinar_payment', 'paid'), {'tracking_code': '987654321'})
        self.assertEqual(self.reg().tracking_code, '987654321')

        self.admin_confirm()
        reg = self.reg()
        self.assertTrue(reg.is_confirmed)
        self.assertEqual(self.client.get(self.url('webinar_invoice', 'paid')).status_code, 200)

    def admin_confirm(self):
        req = RequestFactory().post('/')
        req.session = {}
        req._messages = FallbackStorage(req)
        aw.confirm_webinar_payment(None, req, WebinarRegistration.objects.all())

    def test_pending_holds_seat_and_cancel_releases(self):
        self.client.post(self.url('webinar_register', 'paid'))
        self.assertEqual(self.w.seats_taken, 1)
        self.client.post(self.url('webinar_cancel', 'paid'))
        self.assertEqual(self.w.seats_taken, 0)

    def test_confirm_action_skips_non_pending(self):
        self.client.post(self.url('webinar_register', 'paid'))
        self.admin_confirm()
        code = self.reg().reservation_code
        self.admin_confirm()
        self.assertEqual(self.reg().reservation_code, code)

    def test_cancel_paid_mentions_refund(self):
        self.client.post(self.url('webinar_register', 'paid'))
        self.client.post(self.url('webinar_payment', 'paid'), {'tracking_code': '55555'})
        r = self.client.post(self.url('webinar_cancel', 'paid'), follow=True)
        self.assertContains(r, 'بازگشت هزینه')

    def test_payment_page_redirects_when_free_or_unregistered(self):
        mk_webinar('free')
        self.assertEqual(self.client.get(self.url('webinar_payment', 'free')).status_code, 302)
        self.assertEqual(self.client.get(self.url('webinar_payment', 'paid')).status_code, 302)   # هنوز ثبت‌نام نکرده


class AdminExportTests(Base):
    def test_export_excel_and_admin_pages_load(self):
        from django.contrib.auth.models import User
        w = mk_webinar()
        WebinarRegistration.objects.create(webinar=w, student=self.s1).confirm()
        User.objects.create_superuser('a', 'a@a.com', 'pw')
        self.client.login(username='a', password='pw')
        for name in ('core_webinar_changelist', 'core_webinarregistration_changelist'):
            self.assertEqual(self.client.get(reverse(f'admin:{name}')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:core_webinar_change', args=[w.pk])).status_code, 200)
        r = self.client.post(reverse('admin:core_webinarregistration_changelist'),
                             {'action': 'export_registrations_excel',
                              '_selected_action': [WebinarRegistration.objects.get().pk]})
        self.assertEqual(r.status_code, 200)
        self.assertIn('spreadsheetml', r['Content-Type'])


class InvoiceRenderTests(Base):
    def test_invoice_renders_for_online_free_and_in_person_paid(self):
        from core import webinar_invoice
        online = mk_webinar('o')
        inp = mk_webinar('i', kind='in_person', venue_name='سالن', venue_address='تهران، خیابان آزادی، پلاک ۱۰', price=50000)
        for w in (online, inp):
            reg = WebinarRegistration.objects.create(webinar=w, student=self.s1, amount_due=w.price,
                                                     tracking_code='TR12345' if w.price else '')
            reg.confirm()
            img = Image.open(BytesIO(webinar_invoice.render_invoice(reg)))
            self.assertEqual(img.size, (1240, 1754))
            self.assertIsNotNone(img.getbbox())
