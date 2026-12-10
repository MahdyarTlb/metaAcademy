"""آمار استفاده از کدهای تخفیف انجمن برای پنل نماینده (بدون هیچ اطلاعات شخصی دانشجو)."""
import datetime

from django.db.models import Count, F, Max, Sum
from django.utils import timezone

from .models import DiscountCode, DiscountRedemption

TOP_TARGETS = 5


def code_stats(code, now=None):
    """
    آمار یک کد: تعداد استفاده، مجموع تخفیف و پرداختی نهایی، ۷/۳۰ روز اخیر،
    آخرین استفاده و پرتکرارترین دوره‌ها/وبینارها (فقط عنوان و تعداد).
    """
    now = now or timezone.now()
    reds = DiscountRedemption.objects.filter(code=code)
    agg = reds.aggregate(
        used=Count("id"),
        discount_total=Sum("discount_amount"),
        final_total=Sum("final_amount"),
        last_use=Max("created_at"),
    )
    title_path = (
        "webinar_registration__webinar__title"
        if code.scope == DiscountCode.SCOPE_WEBINAR
        else "enrollment__bootcamp__title"
    )
    by_target = list(
        reds.exclude(**{f"{title_path}__isnull": True})
        .values(title=F(title_path))
        .annotate(n=Count("id"))
        .order_by("-n", "title")[:TOP_TARGETS]
    )
    return {
        "used": agg["used"] or 0,
        "discount_total": agg["discount_total"] or 0,
        "final_total": agg["final_total"] or 0,
        "last_use": agg["last_use"],
        "last_7_days": reds.filter(created_at__gte=now - datetime.timedelta(days=7)).count(),
        "last_30_days": reds.filter(created_at__gte=now - datetime.timedelta(days=30)).count(),
        "by_target": by_target,
    }
