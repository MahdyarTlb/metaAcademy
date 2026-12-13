"""صدور مدرک وبینار (همیشه رایگان) روی قالبی که ادمین برای هر وبینار آپلود کرده."""
from django.utils import timezone

from .certificate_render import render_certificate
from .utils import generate_unique_tracking_code


def render(registration):
    """همان رندرِ مدرک دوره‌ها (certificate_render.py) روی قالب مدرک این وبینار."""
    webinar = registration.webinar
    return render_certificate(
        webinar.certificate_template.path,
        registration.certificate_name,
        registration.student.national_code,
        registration.certificate_tracking_code,
        f'webinar_cert_{webinar.slug}_{registration.pk}.webp',
    )


def issue(registration, name):
    if not registration.certificate_tracking_code:
        registration.certificate_tracking_code = generate_unique_tracking_code()
    registration.certificate_name = name
    content = render(registration)
    registration.certificate_file.save(content.name, content, save=False)
    registration.certificate_issued_at = timezone.now()
    registration.save(update_fields=['certificate_name', 'certificate_file',
                                     'certificate_tracking_code', 'certificate_issued_at'])
