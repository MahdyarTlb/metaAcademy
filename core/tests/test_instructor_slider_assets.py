from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse


class InstructorSliderAssetsTests(TestCase):
    def test_static_files_exist(self):
        self.assertTrue(finders.find('css/instructor-slider.css'))
        self.assertTrue(finders.find('js/instructor-swipe.js'))

    def test_home_loads_slider_assets_after_the_slider(self):
        html = self.client.get(reverse('core:home')).content.decode()
        self.assertIn('css/instructor-slider.css', html)
        self.assertIn('js/instructor-swipe.js', html)
        # باید بعد از خودِ اسلایدر بیایند تا قواعد قبلی را بازنویسی کنند
        self.assertGreater(html.index('css/instructor-slider.css'), html.index('instructorTrack'))
