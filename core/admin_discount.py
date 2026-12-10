"""ادمین کدهای تخفیف ثبت‌نام (ساخت کد، سقف تعداد استفاده و فهرست استفاده‌کننده‌ها)."""
from django import forms
from django.contrib import admin
from django.db.models import Count
from django.utils.html import format_html

from .templatetags.persian import to_fa_digits

from .models import (DiscountCode, DiscountRedemption, CourseDiscountCode, WebinarDiscountCode,
                     CourseDiscountRedemption, WebinarDiscountRedemption)


class CourseRedemptionInline(admin.TabularInline):
    model = DiscountRedemption
    extra = 0
    can_delete = False
    fields = ['student', 'enrollment', 'original_amount', 'discount_amount', 'final_amount', 'created_at']
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


class WebinarRedemptionInline(CourseRedemptionInline):
    fields = ['student', 'webinar_registration', 'original_amount', 'discount_amount', 'final_amount', 'created_at']
    readonly_fields = fields


class ScopedDiscountForm(forms.ModelForm):
    """scope در فرم ادمین نیست (از روی ادمین تعیین می‌شود)؛ پس یکتایی «انجمن + بخش» را اینجا چک می‌کنیم."""
    admin_scope = None

    def clean(self):
        cleaned = super().clean()
        association = cleaned.get('association')
        if association and self.admin_scope:
            clash = (DiscountCode.objects
                     .filter(association=association, scope=self.admin_scope)
                     .exclude(pk=self.instance.pk))
            if clash.exists():
                self.add_error('association', 'این انجمن برای این بخش (دوره/وبینار) از قبل کد تخفیف دارد.')
        return cleaned


class BaseDiscountCodeAdmin(admin.ModelAdmin):
    """کد تخفیف؛ هر زیرکلاس فقط یک «دامنه» (دوره یا وبینار) را نشان می‌دهد و ذخیره می‌کند."""
    scope = None
    restriction_field = None   # allowed_bootcamps / allowed_webinars (در زیرکلاس‌ها)
    list_display = ['code', 'association', 'value_display', 'usage_display', 'restriction_display',
                    'is_active', 'expires_at', 'created_at']
    list_filter = ['is_active', 'kind', 'association']
    search_fields = ['code', 'association__name']
    readonly_fields = ['created_at', 'usage_display']
    autocomplete_fields = ['association']
    list_select_related = ['association']
    fieldsets = (
        ('کد', {'fields': ('code', 'is_active')}),
        ('انجمن', {
            'fields': ('association',),
            'description': 'اختیاری. برای کد اختصاصی یک انجمن، همان انجمن را انتخاب کنید.',
        }),
        ('مقدار تخفیف', {'fields': ('kind', 'value')}),
        ('محدودیت', {
            'fields': ('max_uses', 'usage_display', 'expires_at'),
            'description': 'هر نفر فقط یک بار می‌تواند از هر کد استفاده کند.',
        }),
        ('اطلاعات', {'fields': ('created_at',)}),
    )

    def get_queryset(self, request):
        # annotate: تعداد استفاده بدون کوئری جداگانه برای هر ردیف (رفع N+1)
        return (super().get_queryset(request)
                .filter(scope=self.scope)
                .annotate(redemptions_total=Count('redemptions'))
                .prefetch_related(self.restriction_field))

    def get_fieldsets(self, request, obj=None):
        fieldsets = list(super().get_fieldsets(request, obj))
        restriction = ('محدود به دوره/وبینار مشخص', {
            'fields': (self.restriction_field,),
            'description': 'اختیاری. اگر چیزی انتخاب نشود کد برای همه معتبر است؛ '
                           'در غیر این صورت فقط برای موارد انتخاب‌شده کار می‌کند.',
        })
        fieldsets.insert(2, restriction)
        return fieldsets

    def save_model(self, request, obj, form, change):
        obj.scope = self.scope
        super().save_model(request, obj, form, change)

    @admin.display(description='محدود به')
    def restriction_display(self, obj):
        titles = obj.restriction_titles()
        return '، '.join(titles) if titles else 'همه'

    @admin.display(description='تخفیف')
    def value_display(self, obj):
        if obj.kind == DiscountCode.KIND_PERCENT:
            return f'{obj.value}٪'
        return f'{obj.value:,} تومان'

    @admin.display(description='استفاده‌شده / ظرفیت')
    def usage_display(self, obj):
        if not obj.pk:
            return 'بعد از ذخیره نمایش داده می‌شود'
        used = obj.used_count
        left = max(0, obj.max_uses - used)
        if left == 0:
            color, note = '#b91c1c', 'ظرفیت پر شد'
        else:
            color, note = '#047857', f'{to_fa_digits(left)} نفر باقی‌مانده'
        return format_html(
            '<span dir="rtl" style="color:{}"><b>{} نفر استفاده کرده</b> از {} نفر ظرفیت · {}</span>',
            color, to_fa_digits(used), to_fa_digits(obj.max_uses), note)


class CourseDiscountForm(ScopedDiscountForm):
    admin_scope = DiscountCode.SCOPE_COURSE


class WebinarDiscountForm(ScopedDiscountForm):
    admin_scope = DiscountCode.SCOPE_WEBINAR


@admin.register(CourseDiscountCode)
class CourseDiscountCodeAdmin(BaseDiscountCodeAdmin):
    scope = DiscountCode.SCOPE_COURSE
    restriction_field = 'allowed_bootcamps'
    filter_horizontal = ['allowed_bootcamps']
    form = CourseDiscountForm
    inlines = [CourseRedemptionInline]


@admin.register(WebinarDiscountCode)
class WebinarDiscountCodeAdmin(BaseDiscountCodeAdmin):
    scope = DiscountCode.SCOPE_WEBINAR
    restriction_field = 'allowed_webinars'
    filter_horizontal = ['allowed_webinars']
    form = WebinarDiscountForm
    inlines = [WebinarRedemptionInline]


class BaseRedemptionAdmin(admin.ModelAdmin):
    scope = None
    list_filter = ['code', 'code__association']
    search_fields = ['code__code', 'student__name', 'student__phone_number']

    def get_queryset(self, request):
        return super().get_queryset(request).filter(code__scope=self.scope)

    def has_add_permission(self, request):
        return False


@admin.register(CourseDiscountRedemption)
class CourseDiscountRedemptionAdmin(BaseRedemptionAdmin):
    scope = DiscountCode.SCOPE_COURSE
    list_display = ['code', 'student', 'enrollment', 'original_amount', 'discount_amount', 'final_amount', 'created_at']
    readonly_fields = ['code', 'student', 'enrollment', 'original_amount',
                       'discount_amount', 'final_amount', 'created_at']
    fields = readonly_fields


@admin.register(WebinarDiscountRedemption)
class WebinarDiscountRedemptionAdmin(BaseRedemptionAdmin):
    scope = DiscountCode.SCOPE_WEBINAR
    list_display = ['code', 'student', 'webinar_registration', 'original_amount', 'discount_amount', 'final_amount', 'created_at']
    readonly_fields = ['code', 'student', 'webinar_registration', 'original_amount',
                       'discount_amount', 'final_amount', 'created_at']
    fields = readonly_fields
