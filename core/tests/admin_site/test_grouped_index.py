from django.contrib.auth.models import Permission, User
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from core.admin_groups import GROUPS, MISC, group_app_list


def _model(name):
    return {'name': name, 'object_name': name, 'admin_url': f'/admin/core/{name.lower()}/', 'perms': {}}


class GroupAppListTests(SimpleTestCase):
    def test_groups_in_order_and_unknown_goes_to_misc(self):
        core = {'name': 'Core', 'app_label': 'core', 'app_url': '/admin/core/', 'has_module_perms': True,
                'models': [_model('Webinar'), _model('Bootcamp'), _model('BrandNewModel')]}
        auth = {'name': 'Authentication and Authorization', 'app_label': 'auth', 'app_url': '/admin/auth/',
                'has_module_perms': True, 'models': [_model('User')]}
        out = group_app_list([auth, core])
        self.assertEqual([a['app_label'] for a in out], ['grp_courses', 'grp_webinars', MISC[0], 'auth'])
        self.assertEqual([m['object_name'] for m in out[2]['models']], ['BrandNewModel'])
        self.assertIn('کاربران', out[-1]['name'])

    def test_empty_groups_are_hidden(self):
        core = {'name': 'Core', 'app_label': 'core', 'app_url': '/', 'has_module_perms': True, 'models': [_model('Bootcamp')]}
        self.assertEqual([a['app_label'] for a in group_app_list([core])], ['grp_courses'])

    def test_every_model_listed_once(self):
        names = [n for _, _, ns in GROUPS for n in ns]
        self.assertEqual(len(names), len(set(names)))


class GroupedIndexTests(TestCase):
    def test_superuser_sees_all_groups_with_css_hooks(self):
        User.objects.create_superuser('boss', 'b@x.ir', 'pw')
        self.client.login(username='boss', password='pw')
        r = self.client.get(reverse('admin:index'))
        self.assertEqual(r.status_code, 200)
        for key in ('grp_courses', 'grp_students', 'grp_webinars', 'grp_discounts', 'grp_assoc', 'grp_game'):
            self.assertContains(r, f'app-{key}')
        self.assertContains(r, 'css/admin-groups.css')

    def test_staff_with_one_permission_sees_only_that_group(self):
        u = User.objects.create_user('edu', 'e@x.ir', 'pw', is_staff=True)
        u.user_permissions.add(Permission.objects.get(codename='view_bootcamp'))
        self.client.login(username='edu', password='pw')
        r = self.client.get(reverse('admin:index'))
        self.assertContains(r, 'app-grp_courses')
        self.assertNotContains(r, 'app-grp_students')
        self.assertNotContains(r, 'app-grp_webinars')

    def test_app_index_page_still_works(self):
        User.objects.create_superuser('boss', 'b@x.ir', 'pw')
        self.client.login(username='boss', password='pw')
        self.assertEqual(self.client.get(reverse('admin:app_list', kwargs={'app_label': 'core'})).status_code, 200)
