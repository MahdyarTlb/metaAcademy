"""منطق کد تخفیف ثبت‌نام: اعتبارسنجی، محاسبه و ثبت استفاده."""
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import DiscountCode, DiscountRedemption, WebinarRegistration


class DiscountError(Exception):
    """کد قابل استفاده نیست؛ str(error) پیام فارسی مناسب نمایش است."""


MSG_EMPTY = 'کد تخفیف را وارد کنید.'
MSG_INVALID = 'کد تخفیف نامعتبر است.'
MSG_INACTIVE = 'این کد تخفیف غیرفعال است.'
MSG_EXPIRED = 'مهلت استفاده از این کد تخفیف تمام شده است.'
MSG_USED_BY_YOU = 'شما قبلاً از این کد تخفیف استفاده کرده‌اید.'
MSG_FULL = 'ظرفیت استفاده از این کد تخفیف تکمیل شده است.'
MSG_COURSE_ONLY = 'این کد تخفیف مخصوص دوره‌هاست و برای وبینار قابل استفاده نیست.'
MSG_WEBINAR_ONLY = 'این کد تخفیف مخصوص وبینارهاست و برای دوره قابل استفاده نیست.'
MSG_NOT_FOR_COURSE = 'این کد تخفیف برای این دوره معتبر نیست.'
MSG_NOT_FOR_WEBINAR = 'این کد تخفیف برای این وبینار / رویداد معتبر نیست.'


STAGE_REGISTRATION = 'registration'     # پرداخت ثبت‌نام (دوره‌ی پولی)
STAGE_CERTIFICATE = 'certificate'       # پرداخت مدرک (دوره‌ی رایگان با مدرک پولی)
STAGE_WEBINAR = 'webinar'               # پرداخت هزینه‌ی وبینار


def _is_webinar(subject):
    return isinstance(subject, WebinarRegistration)


def _scope_of(subject):
    return DiscountCode.SCOPE_WEBINAR if _is_webinar(subject) else DiscountCode.SCOPE_COURSE


def _target_field(subject):
    return 'webinar_registration' if _is_webinar(subject) else 'enrollment'


def registration_total(enrollment):
    """مبلغ کل ثبت‌نام: قیمت دوره + (هزینه‌ی مدرک اگر با مدرک ثبت‌نام کرده)."""
    bootcamp = enrollment.bootcamp
    total = bootcamp.price
    if enrollment.with_certificate:
        total += bootcamp.certificate_fee
    return total


def stage_total(enrollment, stage):
    """مبلغ قابل پرداخت در هر مرحله (enrollment می‌تواند ثبت‌نام وبینار هم باشد)."""
    if _is_webinar(enrollment):
        return enrollment.webinar.price
    if stage == STAGE_CERTIFICATE:
        return enrollment.bootcamp.certificate_fee
    return registration_total(enrollment)


def check_code(raw, enrollment, total, *, lock=False, now=None):
    """
    کد را برای این ثبت‌نام می‌سنجد و (code, discount_amount) برمی‌گرداند.
    اگر قابل استفاده نباشد DiscountError با پیام مناسب می‌دهد.
    استفاده‌ی قبلیِ همین ثبت‌نام (مثلاً بعد از ریست کد پیگیری) جزو ظرفیت حساب نمی‌شود.
    lock=True → ردیف کد قفل می‌شود (داخل transaction.atomic)، برای جلوگیری از رقابت.
    """
    normalized = DiscountCode.normalize(raw)
    if not normalized:
        raise DiscountError(MSG_EMPTY)

    qs = DiscountCode.objects.select_for_update() if lock else DiscountCode.objects
    code = qs.filter(code=normalized).first()
    if code is None:
        raise DiscountError(MSG_INVALID)
    if not code.is_active:
        raise DiscountError(MSG_INACTIVE)
    if code.expires_at and code.expires_at <= (now or timezone.now()):
        raise DiscountError(MSG_EXPIRED)

    if code.scope != _scope_of(enrollment):
        raise DiscountError(MSG_WEBINAR_ONLY if code.scope == DiscountCode.SCOPE_WEBINAR else MSG_COURSE_ONLY)

    # محدودیت به دوره/وبینار مشخص (خالی = همه)
    if _is_webinar(enrollment):
        allowed = set(code.allowed_webinars.values_list('pk', flat=True))
        if allowed and enrollment.webinar_id not in allowed:
            raise DiscountError(MSG_NOT_FOR_WEBINAR)
    else:
        allowed = set(code.allowed_bootcamps.values_list('pk', flat=True))
        if allowed and enrollment.bootcamp_id not in allowed:
            raise DiscountError(MSG_NOT_FOR_COURSE)

    others = code.redemptions.exclude(**{_target_field(enrollment): enrollment})
    if others.filter(student=enrollment.student).exists():
        raise DiscountError(MSG_USED_BY_YOU)
    if others.count() >= code.max_uses:
        raise DiscountError(MSG_FULL)

    return code, code.discount_for(total)


def quote(raw, enrollment, stage=STAGE_REGISTRATION):
    if _is_webinar(enrollment):
        stage = STAGE_WEBINAR
    """پیش‌نمایش (بدون ثبت): dict شامل کل، تخفیف و مبلغ نهایی."""
    total = stage_total(enrollment, stage)
    code, discount = check_code(raw, enrollment, total)
    return {'code': code.code, 'total': total, 'discount': discount, 'final': total - discount}


@transaction.atomic
def redeem(raw, enrollment, stage=STAGE_REGISTRATION):
    """
    استفاده را قطعی ثبت می‌کند (قفل روی کد). اگر این ثبت‌نام قبلاً استفاده‌ای داشته،
    جایگزین می‌شود. DiscountError می‌دهد اگر کد دیگر معتبر نباشد.
    """
    total = stage_total(enrollment, stage)
    code, discount = check_code(raw, enrollment, total, lock=True)
    field = _target_field(enrollment)
    DiscountRedemption.objects.filter(**{field: enrollment}).delete()
    try:
        with transaction.atomic():
            DiscountRedemption.objects.create(
                code=code, student=enrollment.student, **{field: enrollment},
                original_amount=total, discount_amount=discount,
                final_amount=total - discount,
            )
    except IntegrityError:
        raise DiscountError(MSG_USED_BY_YOU)
    return {'code': code.code, 'total': total, 'discount': discount, 'final': total - discount}
