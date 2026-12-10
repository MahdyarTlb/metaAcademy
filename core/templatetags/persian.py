from django import template

register = template.Library()


@register.filter
def price_fa(value):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return value
    formatted = f"{n:,}".replace(',', '،')
    return formatted.translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹'))

@register.filter
def to_fa_digits(value):
    return str(value).translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹'))

JALALI_MONTHS = ['فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور',
                 'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند']


@register.filter
def fa_date(value, style=''):
    """
    تاریخ شمسی با نام فارسی ماه (مستقل از زبان سرور):  12 آبان 1405
    style='short' → بدون سال (12 آبان)،  style='fa' → با ارقام فارسی (۱۲ آبان ۱۴۰۵).
    datetime آگاه از منطقه‌ی زمانی به وقت محلی (تهران) تبدیل می‌شود.
    """
    import datetime
    import jdatetime
    from django.utils import timezone
    if not value:
        return ''
    if isinstance(value, datetime.datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        value = value.date()
    if not isinstance(value, datetime.date):
        return value
    j = jdatetime.date.fromgregorian(date=value)
    parts = [str(j.day), JALALI_MONTHS[j.month - 1]]
    if 'short' not in str(style):
        parts.append(str(j.year))
    text = ' '.join(parts)
    return text.translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')) if 'fa' in str(style) else text
