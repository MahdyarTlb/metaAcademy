"""ادمین وبینارها و ثبت‌نام‌های وبینار."""
from django.contrib import admin, messages
from django.http import HttpResponse
from django.utils import timezone
from django.utils.html import format_html

from .geocoding import geocode_address
from .models import Webinar, WebinarRegistration, WebinarSpeaker


class WebinarRegistrationInline(admin.TabularInline):
    model = WebinarRegistration
    extra = 0
    can_delete = False
    fields = ['student', 'status', 'reservation_code', 'amount_due', 'tracking_code', 'created_at']
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


def resolve_coordinates(obj, changed_data, geocode=geocode_address):
    """
    تصمیم می‌گیرد مختصات وبینار بعد از ذخیره‌ی ادمین چه شود.
    مختصات فقط از روی آدرس خودکار پر می‌شود که ادمین همان لحظه دستی دست‌شان نزده باشد؛ اگر آدرس عوض شده
    و مختصات پیدا نشود، مختصات قدیمی پاک می‌شود تا «مکانِ اشتباه و ثابت» نمایش داده نشود.

    خروجی: (status, result) با status یکی از: 'skip' | 'found' | 'cleared' | 'missing'
    """
    if obj.kind == Webinar.KIND_ONLINE or not (obj.venue_address or '').strip():
        return 'skip', None
    if (obj.neshan_link or '').strip():
        return 'skip', None          # لینک دستیِ نشان اولویت دارد؛ نیازی به جست‌وجوی خودکار نیست
    coords_edited = 'venue_lat' in changed_data or 'venue_lng' in changed_data
    address_changed = 'venue_address' in changed_data or 'venue_name' in changed_data
    if coords_edited or not (address_changed or not obj.has_map_point):
        return 'skip', None
    had_point = obj.has_map_point
    res = geocode(obj.venue_address, obj.venue_name)
    if res:
        obj.venue_lat, obj.venue_lng = res['lat'], res['lng']
        return 'found', res
    if had_point and address_changed:
        obj.venue_lat = obj.venue_lng = None
        return 'cleared', None
    return 'missing', None


def _report(request, obj, status, res):
    if status == 'found':
        link = obj.neshan_url
        note = '' if res['exact'] else ' (فقط تا سطح خیابان/محله پیدا شد؛ دقت را روی نقشه بررسی کنید)'
        messages.success(request, format_html(
            'مختصات از روی آدرس پیدا شد: «{}»{} — <a href="{}" target="_blank" rel="noopener">بررسی روی نشان</a>. '
            'اگر دقیق نبود، عرض و طول جغرافیایی را دستی اصلاح کنید.', res['label'], note, link))
    elif status == 'cleared':
        messages.warning(request, 'آدرس تغییر کرد ولی مختصات جدیدش پیدا نشد؛ مختصات قبلی پاک شد تا مکان اشتباه '
                                  'نمایش داده نشود. عرض و طول جغرافیایی را از نقشه‌ی نشان دستی وارد کنید.')
    elif status == 'missing':
        messages.warning(request, 'مختصات آدرس پیدا نشد (یا اتصال به سرویس جست‌وجو برقرار نبود). '
                                  'عرض و طول جغرافیایی را از نقشه‌ی نشان دستی وارد کنید تا دکمه‌ی نشان و نقشه نمایش داده شود.')


@admin.action(description='پیداکردن مختصات از روی آدرس (حداکثر ۵ وبینار)')
def geocode_webinars(modeladmin, request, queryset):
    items = list(queryset[:5])
    if queryset.count() > 5:
        messages.warning(request, 'فقط ۵ وبینار اول پردازش شد (محدودیت سرویس جست‌وجو).')
    for w in items:
        if w.kind == Webinar.KIND_ONLINE or not (w.venue_address or '').strip():
            continue
        res = geocode_address(w.venue_address, w.venue_name)
        if res:
            w.venue_lat, w.venue_lng = res['lat'], res['lng']
            w.save(update_fields=['venue_lat', 'venue_lng'])
            messages.success(request, format_html('{}: «{}» — <a href="{}" target="_blank" rel="noopener">بررسی روی نشان</a>',
                                                 w.title, res['label'], w.neshan_url))
        else:
            messages.warning(request, f'{w.title}: مختصات پیدا نشد؛ دستی وارد کنید.')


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
        ('اطلاعات حضوری', {'fields': ['venue_name', 'venue_address', 'neshan_link', 'neshan_embed_url', ('venue_lat', 'venue_lng')], 'description': 'برای حالت ترکیبی نیز نام و نشانی محل را وارد کنید. «لینک نشان» را از اپ/سایت نشان (اشتراک‌گذاری مکان) کپی کنید؛ دکمه‌ی «مسیریابی با نشان» و نقشه‌ی صفحه دقیقاً از همین لینک ساخته می‌شود. مختصات فقط وقتی لینکی نگذاشته‌اید استفاده می‌شود.'}),
        ('اطلاعات آنلاین', {'fields': ['platform', 'live_url', 'recording_url'], 'description': 'برای حالت ترکیبی، لینک پخش زنده نیز الزامی است.'}),
        ('ظرفیت و قیمت', {'fields': ['capacity', 'price']}),
        ('مدرک (همیشه رایگان)', {
            'fields': ['certificate_template'],
            'description': 'قالب مدرک این وبینار را آپلود کنید. بعد از برگزاری، شرکت‌کننده‌های تأییدشده می‌توانند '
                           'نام خود را وارد و مدرک را دریافت کنند. بدون قالب، مدرکی صادر نمی‌شود.',
        }),
    ]

    def get_queryset(self, request):
        return Webinar.with_seats(super().get_queryset(request).prefetch_related('speakers'))

    def save_model(self, request, obj, form, change):
        status, res = resolve_coordinates(obj, form.changed_data)
        super().save_model(request, obj, form, change)
        _report(request, obj, status, res)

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
    actions = [confirm_webinar_payment, cancel_webinar_registration, export_registrations_excel, geocode_webinars]

    def has_add_permission(self, request):
        return False

    @admin.display(description='وضعیت', ordering='status')
    def status_badge(self, obj):
        color = {'confirmed': '#16a34a', 'pending': '#d97706', 'cancelled': '#dc2626'}[obj.status]
        return format_html('<b style="color:{}">{}</b>', color, obj.get_status_display())
