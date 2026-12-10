"""تست‌های رگرسیون برای باگ‌های پیدا شده حین توسعه."""
from django.test import TestCase
from django.urls import reverse

from core.models import Bootcamp


class BootcampWithoutCoverImageTests(TestCase):
    """دوره‌ی بدون عکس کاور نباید صفحه‌ها را با ValueError خراب کند."""

    def setUp(self):
        self.bootcamp = Bootcamp.objects.create(title='پایتون', slug='python', is_active=True)
        self.assertFalse(self.bootcamp.cover_image)

    def test_detail_page_renders(self):
        r = self.client.get(reverse('core:bootcamp_detail', args=['python']))
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("url('')", r.content.decode())

    def test_list_and_home_render(self):
        for name in ('core:bootcamp_list', 'core:home'):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)


class AssociationSessionIsolationTests(TestCase):
    def setUp(self):
        from core.models import Association
        self.association = Association.objects.create(
            name='انجمن تست', contact_phone='09120000000', is_active=True
        )

    def test_association_login_replaces_student_session(self):
        session = self.client.session
        session['auth_student_id'] = 999
        session['student_name'] = 'کاربر عادی'
        session['account_role'] = 'student'
        session.save()

        response = self.client.post(
            reverse('core:association_login'), {'phone': '09120000000'}
        )

        self.assertEqual(response.status_code, 302)
        current = self.client.session
        self.assertEqual(current.get('account_role'), 'association')
        self.assertEqual(current.get('association_id'), self.association.pk)
        self.assertNotIn('auth_student_id', current)
        self.assertNotIn('student_name', current)

    def test_association_id_without_association_role_is_not_authorized(self):
        session = self.client.session
        session['association_id'] = self.association.pk
        session['auth_student_id'] = 999
        session['account_role'] = 'student'
        session.save()

        response = self.client.get(reverse('core:association_panel'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('core:association_login'), response.url)
