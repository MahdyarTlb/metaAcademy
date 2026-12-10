"""فیلترهای کوچک ظاهری بخش انجمن‌ها (آواتار بدون لوگو)."""
from django import template

register = template.Library()

_GENERIC_WORDS = {"انجمن", "علمی"}
HUES = 6


@register.filter
def hue(value):
    """شماره‌ی رنگ (۰ تا ۵) پایدار برای هر انجمن؛ از pk."""
    try:
        return int(value) % HUES
    except (TypeError, ValueError):
        return 0


@register.filter
def monogram(association):
    """اولین حرف اولین کلمه‌ی معنادار نام انجمن (بدون «انجمن» و «علمی»)."""
    name = getattr(association, "name", "") or str(association or "")
    for word in name.split():
        if word not in _GENERIC_WORDS:
            return word[0]
    return name[:1] or "؟"
