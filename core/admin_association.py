"""ادمین انجمن‌ها: ساخت انجمن و اختصاص کد تخفیف یکتا (دوره / وبینار) به هر انجمن."""
from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from django.utils.html import format_html

from . import association_notifications as notify
from .models import (
    Association,
    AssociationCollaborationRequest,
    AssociationHubSettings,
    AssociationJoinRequest,
    AssociationPost,
    AssociationPostComment,
    DiscountCode,
)
from .templatetags.persian import to_fa_digits

class AssociationCodeForm(forms.ModelForm):
    class Meta:
        model = DiscountCode
        fields = ['scope', 'code', 'kind', 'value', 'max_uses', 'expires_at', 'is_active']
        labels = {'scope': 'مخصوص'}


class AssociationCodeFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        seen = set()
        for form in self.forms:
            if not hasattr(form, 'cleaned_data') or form.cleaned_data.get('DELETE'):
                continue
            scope = form.cleaned_data.get('scope')
            if not scope:
                continue
            if scope in seen:
                raise forms.ValidationError(
                    'برای هر انجمن فقط یک کد دوره و یک کد وبینار می‌شود تعریف کرد.')
            seen.add(scope)


class AssociationCodeInline(admin.TabularInline):
    """کدهای تخفیف اختصاصی انجمن (حداکثر یکی برای دوره و یکی برای وبینار)."""
    model = DiscountCode
    form = AssociationCodeForm
    formset = AssociationCodeFormSet
    fk_name = 'association'
    extra = 0
    max_num = 2
    verbose_name = 'کد تخفیف اختصاصی'
    verbose_name_plural = 'کدهای تخفیف اختصاصی (یکی برای دوره، یکی برای وبینار)'
    fields = ['scope', 'code', 'kind', 'value', 'max_uses', 'expires_at', 'is_active', 'usage',
              'restriction']
    readonly_fields = ['usage', 'restriction']

    def get_queryset(self, request):
        # تعداد استفاده و محدودیت‌ها بدون کوئری جداگانه برای هر ردیف
        return (super().get_queryset(request)
                .annotate(redemptions_total=Count('redemptions'))
                .prefetch_related('allowed_bootcamps', 'allowed_webinars'))

    @admin.display(description='محدود به')
    def restriction(self, obj):
        if not obj.pk:
            return '—'
        titles = obj.restriction_titles()
        return '، '.join(titles) if titles else 'همه (از صفحه‌ی «کدهای تخفیف» قابل تغییر)'

    @admin.display(description='استفاده')
    def usage(self, obj):
        if not obj.pk:
            return '—'
        return f'{to_fa_digits(obj.used_count)} از {to_fa_digits(obj.max_uses)}'


@admin.register(Association)
class AssociationAdmin(admin.ModelAdmin):
    list_display = ['name', 'organization', 'city', 'contact_name', 'contact_phone',
                    'course_code_display', 'webinar_code_display', 'total_uses_display',
                    'is_active', 'created_at']
    list_filter = ['is_active', 'city']
    search_fields = ['name', 'organization', 'city', 'contact_name', 'contact_phone']
    readonly_fields = ['created_at']
    inlines = [AssociationCodeInline]
    fieldsets = (
        ('انجمن', {'fields': ('name', 'slug', 'organization', 'city', 'is_active')}),
        ('نماینده', {'fields': ('contact_name', 'contact_phone', 'contact_email')}),
        ('پروفایل عمومی (در فهرست انجمن‌ها نمایش داده می‌شود)', {
            'fields': ('description', 'logo', 'telegram_url', 'bale_url',
                       'instagram_url', 'website_url'),
        }),
        ('داخلی', {'fields': ('note', 'created_at')}),
    )

    def get_queryset(self, request):
        return (super().get_queryset(request)
                .annotate(total_uses_annotated=Count('discount_codes__redemptions'))
                .prefetch_related('discount_codes'))

    def _code_cell(self, obj, scope):
        # از prefetch استفاده می‌کنیم (بدون کوئری اضافه برای هر ردیف)
        for c in obj.discount_codes.all():
            if c.scope == scope:
                color = '#047857' if c.is_active else '#b91c1c'
                return format_html('<code style="color:{}">{}</code>', color, c.code)
        return '—'

    @admin.display(description='کد دوره')
    def course_code_display(self, obj):
        return self._code_cell(obj, DiscountCode.SCOPE_COURSE)

    @admin.display(description='کد وبینار')
    def webinar_code_display(self, obj):
        return self._code_cell(obj, DiscountCode.SCOPE_WEBINAR)

    @admin.display(description='مجموع استفاده')
    def total_uses_display(self, obj):
        annotated = getattr(obj, 'total_uses_annotated', None)
        return to_fa_digits(annotated if annotated is not None else obj.total_uses)


@admin.register(AssociationPost)
class AssociationPostAdmin(admin.ModelAdmin):
    """هر پست قبل از نمایش عمومی باید توسط مدیر سایت «تأیید» شود."""

    list_display = ['title', 'association', 'kind', 'status', 'is_published', 'created_at']
    list_filter = ['status', 'kind', 'is_published', 'association']
    search_fields = ['title', 'body', 'association__name']
    list_select_related = ['association']
    actions = ['approve_posts', 'reject_posts']
    readonly_fields = ['poster_preview', 'reviewed_by', 'reviewed_at', 'created_at']
    fieldsets = (
        ('محتوا', {'fields': ('association', 'kind', 'title', 'body',
                              'poster_image', 'poster_preview', 'external_url')}),
        ('تأیید و انتشار', {
            'fields': ('status', 'rejection_reason', 'is_published'),
            'description': 'فقط پست «تأیید شده» + «منتشر شده» برای عموم نمایش داده می‌شود.',
        }),
        ('سوابق', {'fields': ('reviewed_by', 'reviewed_at', 'created_at')}),
    )

    @admin.display(description='پیش‌نمایش تصویر')
    def poster_preview(self, obj):
        if obj and obj.pk and obj.poster_image:
            return format_html(
                '<img src="{}" alt="" style="max-height:260px;max-width:100%;border-radius:8px">',
                obj.poster_image.url,
            )
        return '—'

    def save_model(self, request, obj, form, change):
        status_changed = change and 'status' in form.changed_data
        if status_changed:
            obj.reviewed_by = request.user
            obj.reviewed_at = timezone.now()
        super().save_model(request, obj, form, change)
        if status_changed:
            notify.post_reviewed(obj)

    def _review(self, request, queryset, status):
        changed = list(queryset.exclude(status=status).select_related('association'))
        for post in changed:
            post.status = status
            post.reviewed_by = request.user
            post.reviewed_at = timezone.now()
            post.save(update_fields=['status', 'reviewed_by', 'reviewed_at'])
            notify.post_reviewed(post)
        return len(changed)

    @admin.action(description='✅ تأیید پست‌های انتخاب‌شده')
    def approve_posts(self, request, queryset):
        count = self._review(request, queryset, AssociationPost.MODERATION_APPROVED)
        self.message_user(request, f'{count} پست تأیید شد.', messages.SUCCESS)

    @admin.action(description='⛔ رد پست‌های انتخاب‌شده')
    def reject_posts(self, request, queryset):
        count = self._review(request, queryset, AssociationPost.MODERATION_REJECTED)
        self.message_user(
            request,
            f'{count} پست رد شد. برای نمایش دلیل رد به نماینده، هر پست را باز و «دلیل رد» را پر کنید.',
            messages.WARNING,
        )


@admin.register(AssociationCollaborationRequest)
class AssociationCollaborationRequestAdmin(admin.ModelAdmin):
    list_display = ['title', 'association', 'topic', 'status', 'created_at']
    list_filter = ['topic', 'status', 'association']
    search_fields = ['title', 'description', 'association__name']
    list_editable = ['status']
    list_select_related = ['association']

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change and ({'status', 'admin_reply'} & set(form.changed_data)):
            notify.collab_updated(obj)


@admin.register(AssociationHubSettings)
class AssociationHubSettingsAdmin(admin.ModelAdmin):
    """تنظیمات سراسری هاب (فقط یک ردیف)."""

    list_display = ['__str__', 'posts_enabled', 'comments_enabled', 'collab_enabled',
                    'reps_bale_url', 'reps_telegram_url']
    fieldsets = (
        ('قابلیت‌های انجمن‌ها (روشن/خاموش)', {
            'fields': ('posts_enabled', 'comments_enabled', 'collab_enabled', 'comments_require_approval'),
            'description': 'قابلیتِ خاموش در سایت و پنل با نشان «به‌زودی» دیده می‌شود و هیچ انجمنی نمی‌تواند از آن استفاده کند؛ '
                           'داده‌های قبلی (پست‌ها، نظرها، درخواست‌ها) پاک نمی‌شوند.',
        }),
        ('گروه نمایندگان', {'fields': ('reps_bale_url', 'reps_telegram_url', 'welcome_text')}),
    )

    def has_add_permission(self, request):
        return not AssociationHubSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AssociationJoinRequest)
class AssociationJoinRequestAdmin(admin.ModelAdmin):
    """درخواست‌های عضویت انجمن جدید؛ تأیید = ساخت خودکار «انجمن» فعال."""

    list_display = ['name', 'organization', 'city', 'contact_name', 'contact_phone',
                    'status', 'created_at']
    list_filter = ['status', 'city']
    search_fields = ['name', 'organization', 'contact_name', 'contact_phone']
    actions = ['approve_requests', 'reject_requests']
    readonly_fields = ['name', 'organization', 'city', 'contact_name', 'contact_phone',
                       'contact_email', 'description', 'telegram_url', 'status',
                       'association', 'reviewed_by', 'reviewed_at', 'created_at']
    fieldsets = (
        ('اطلاعات ثبت‌شده', {'fields': ('name', 'organization', 'city', 'description',
                                         'telegram_url', 'created_at')}),
        ('نماینده', {'fields': ('contact_name', 'contact_phone', 'contact_email')}),
        ('بررسی', {
            'fields': ('status', 'admin_note', 'association', 'reviewed_by', 'reviewed_at'),
            'description': 'تأیید و رد از طریق اکشن‌های لیست انجام می‌شود تا انجمن به‌درستی ساخته شود.',
        }),
    )

    def has_add_permission(self, request):
        return False

    @admin.action(description='✅ تأیید و ساخت انجمن')
    def approve_requests(self, request, queryset):
        created = 0
        for join in queryset.filter(status=AssociationJoinRequest.STATUS_PENDING):
            if Association.objects.filter(name__iexact=join.name).exists():
                self.message_user(
                    request, f'«{join.name}»: انجمنی با این نام وجود دارد؛ ساخته نشد.',
                    messages.WARNING)
                continue
            if Association.objects.filter(contact_phone=join.contact_phone).exists():
                self.message_user(
                    request, f'«{join.name}»: این شماره قبلاً برای انجمن دیگری ثبت شده؛ ساخته نشد.',
                    messages.WARNING)
                continue
            with transaction.atomic():
                assoc = Association.objects.create(
                    name=join.name,
                    organization=join.organization,
                    city=join.city,
                    contact_name=join.contact_name,
                    contact_phone=join.contact_phone,
                    contact_email=join.contact_email,
                    description=join.description,
                    telegram_url=join.telegram_url,
                    is_active=True,
                )
                join.association = assoc
                join.status = AssociationJoinRequest.STATUS_APPROVED
                join.reviewed_by = request.user
                join.reviewed_at = timezone.now()
                join.save()
            notify.join_reviewed(join)
            created += 1
        if created:
            self.message_user(request, f'{created} انجمن ساخته شد.', messages.SUCCESS)

    @admin.action(description='⛔ رد درخواست‌های انتخاب‌شده')
    def reject_requests(self, request, queryset):
        count = 0
        for join in queryset.filter(status=AssociationJoinRequest.STATUS_PENDING):
            join.status = AssociationJoinRequest.STATUS_REJECTED
            join.reviewed_by = request.user
            join.reviewed_at = timezone.now()
            join.save()
            notify.join_reviewed(join)
            count += 1
        self.message_user(request, f'{count} درخواست رد شد.', messages.WARNING)


@admin.register(AssociationPostComment)
class AssociationPostCommentAdmin(admin.ModelAdmin):
    """نظرهای نمایندگان زیر پست‌ها؛ ادمین می‌تواند تأیید یا مخفی (رد) کند."""

    list_display = ['short_body', 'post', 'author', 'status', 'created_at']
    list_filter = ['status', 'author']
    search_fields = ['body', 'post__title', 'author__name']
    list_select_related = ['post', 'author']
    actions = ['approve_comments', 'hide_comments']
    readonly_fields = ['post', 'author', 'body', 'created_at']
    fields = ['post', 'author', 'body', 'status', 'created_at']

    def has_add_permission(self, request):
        return False

    @admin.display(description='نظر')
    def short_body(self, obj):
        return obj.body if len(obj.body) <= 60 else obj.body[:60] + '…'

    @admin.action(description='✅ تأیید نظرهای انتخاب‌شده')
    def approve_comments(self, request, queryset):
        count = queryset.exclude(status=AssociationPost.MODERATION_APPROVED).update(
            status=AssociationPost.MODERATION_APPROVED)
        self.message_user(request, f'{count} نظر تأیید شد.', messages.SUCCESS)

    @admin.action(description='🙈 مخفی‌کردن (رد) نظرهای انتخاب‌شده')
    def hide_comments(self, request, queryset):
        count = queryset.exclude(status=AssociationPost.MODERATION_REJECTED).update(
            status=AssociationPost.MODERATION_REJECTED)
        self.message_user(request, f'{count} نظر مخفی شد.', messages.WARNING)
