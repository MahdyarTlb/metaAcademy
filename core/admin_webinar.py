"""ادمین وبینارها و ثبت‌نام‌های وبینار."""
from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils import timezone
from django.utils.html import format_html

from .models import Webinar, WebinarRegistration, WebinarSpeaker


class WebinarRegistrationInline(admin.TabularInline):
    model = WebinarRegistration
    extra = 0
    can_delete = False
    fields = ['student', 'status', 'reservation_code', 'amount_due', 'tracking_code', 'created_at']
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


class WebinarSpeakerInline(admin.StackedInline):
    """چند استاد برای هر وبینار؛ ترتیب نمایش با فیلد «ترتیب نمایش» تعیین می‌شود."""
    model = WebinarSpeaker
    extra = 0
    min_num = 1
    validate_min = True
    fields = [('name', 'title'), 'bio', ('photo', 'order')]
    verbose_name = 'استاد'
    verbose_name_plural = '👤 اساتید (حداقل یک نفر؛ برای افزودن استاد بعدی روی «افزودن استاد» بزنید)'


@admin.register(Webinar)
class WebinarAdmin(admin.ModelAdmin):
    list_display = ['title', 'event_type', 'kind', 'when_display', 'speakers_display', 'seats_display', 'price_display', 'is_active']
    list_filter = ['event_type', 'kind', 'is_active', 'associations']
    filter_horizontal = ['associations']
    search_fields = ['title', 'speakers__name', 'speaker_name', 'slug']
    prepopulated_fields = {'slug': ('title',)}
    inlines = [WebinarSpeakerInline, WebinarRegistrationInline]
    fieldsets = [
        ('اطلاعات اصلی', {'fields': ['title', 'slug', 'summary', 'description', 'cover_image', 'is_active']}),
        ('زمان و نوع برگزاری', {
            'fields': ['event_type', 'kind', 'starts_at', 'duration_minutes'],
            'description': 'برای رویداد چندروزه (مثل استارتاپ‌ویکند) «مدت» را به دقیقه وارد کنید؛ '
                           'مثلاً ۲ روز = ۲۸۸۰ و ۳ روز = ۴۳۲۰. تاریخ پایان خودکار محاسبه و به‌صورت بازه نمایش داده می‌شود.',
        }),
        ('🤝 انجمن‌های همکار', {
            'fields': ['associations'],
            'description': 'رویداد مشترک می‌تواند با چند انجمن برگزار شود. فقط انجمن‌های فعال نمایش داده می‌شوند.',
        }),
        ('اطلاعات حضوری', {'fields': ['venue_name', 'venue_address'], 'description': 'برای حالت ترکیبی نیز نام و نشانی محل را وارد کنید.'}),
        ('اطلاعات آنلاین', {'fields': ['platform', 'live_url', 'recording_url'], 'description': 'برای حالت ترکیبی، لینک پخش زنده نیز الزامی است.'}),
        ('ظرفیت و قیمت', {'fields': ['capacity', 'price']}),
        ('مدرک (همیشه رایگان)', {
            'fields': ['certificate_template'],
            'description': 'قالب مدرک این وبینار را آپلود کنید. بعد از برگزاری، شرکت‌کننده‌های تأییدشده می‌توانند '
                           'نام خود را وارد و مدرک را دریافت کنند. بدون قالب، مدرکی صادر نمی‌شود.',
        }),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('speakers')

    @admin.display(description='اساتید')
    def speakers_display(self, obj):
        return obj.speakers_text or '—'

    @admin.display(description='زمان برگزاری', ordering='starts_at')
    def when_display(self, obj):
        return obj.when_text

    @admin.display(description='ظرفیت')
    def seats_display(self, obj):
        return f'{obj.seats_taken} / {obj.capacity}'

    @admin.display(description='قیمت')
    def price_display(self, obj):
        return 'رایگان' if obj.is_free else f'{obj.price:,} تومان'


def confirm_webinar_payment(modeladmin, request, queryset):
    """تأیید پرداخت وبینار و صدور کد رزرو (فاکتور برای کاربر فعال می‌شود)."""
    ok = skipped = 0
    for reg in queryset.select_related('webinar', 'student'):
        if reg.status != WebinarRegistration.PENDING:
            skipped += 1
            continue
        reg.confirm()
        ok += 1
    if ok:
        messages.success(request, f'✅ پرداخت {ok} ثبت‌نام تأیید و کد رزرو صادر شد.')
    if skipped:
        messages.info(request, f'ℹ️ {skipped} مورد در انتظار پرداخت نبود و رد شد.')


confirm_webinar_payment.short_description = '✅ تأیید پرداخت وبینار (صدور کد رزرو)'


def cancel_webinar_registration(modeladmin, request, queryset):
    count = 0
    for reg in queryset.exclude(status=WebinarRegistration.CANCELLED):
        reg.cancel()
        count += 1
    messages.warning(request, f'🗑️ {count} ثبت‌نام لغو و ظرفیت آزاد شد.')


cancel_webinar_registration.short_description = '🗑️ لغو ثبت‌نام (آزادسازی ظرفیت)'


def export_registrations_excel(modeladmin, request, queryset):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = 'ثبت‌نام وبینار'
    ws.sheet_view.rightToLeft = True
    ws.append(['وبینار', 'نام', 'موبایل', 'کد ملی', 'وضعیت', 'کد رزرو', 'مبلغ', 'کد پیگیری', 'تاریخ ثبت‌نام'])
    for r in queryset.select_related('webinar', 'student'):
        ws.append([
            r.webinar.title, r.student.name, r.student.phone_number, r.student.national_code or '',
            r.get_status_display(), r.reservation_code or '', r.amount_due, r.tracking_code,
            timezone.localtime(r.created_at).strftime('%Y-%m-%d %H:%M'),
        ])
    resp = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    resp['Content-Disposition'] = 'attachment; filename="webinar-registrations.xlsx"'
    wb.save(resp)
    return resp


export_registrations_excel.short_description = '📥 خروجی اکسل شرکت‌کننده‌ها'


@admin.register(WebinarRegistration)
class WebinarRegistrationAdmin(admin.ModelAdmin):
    list_display = ['student', 'webinar', 'status_badge', 'reservation_code', 'amount_due', 'tracking_code', 'created_at']
    list_filter = ['status', 'webinar']
    search_fields = ['student__name', 'student__phone_number', 'reservation_code', 'tracking_code', 'webinar__title']
    list_select_related = ['student', 'webinar']
    readonly_fields = ['webinar', 'student', 'reservation_code', 'amount_due', 'tracking_code',
                       'created_at', 'confirmed_at', 'cancelled_at', 'certificate_name', 'certificate_file',
                       'certificate_tracking_code', 'certificate_issued_at']
    actions = [confirm_webinar_payment, cancel_webinar_registration, export_registrations_excel]

    def has_add_permission(self, request):
        return False

    @admin.display(description='وضعیت', ordering='status')
    def status_badge(self, obj):
        color = {'confirmed': '#16a34a', 'pending': '#d97706', 'cancelled': '#dc2626'}[obj.status]
        return format_html('<b style="color:{}">{}</b>', color, obj.get_status_display())
