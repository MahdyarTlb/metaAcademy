"""
ادمین بخش گیمیفیکیشن و همزاد دیجیتال.
این ماژول در انتهای core/admin.py ایمپورت می‌شه تا مدل‌ها ثبت بشن.
"""
import json

from django import forms
from django.contrib import admin, messages
from django.urls import reverse
from django.utils.html import format_html

from . import sandbox
from .models import (
    Concept, Challenge, ChallengeTest, QuizQuestion,
    ChallengeAttempt, QuizAttempt, TwinSkill, GameProfile, XPEvent,
    Badge, EnrollmentBadge,
)
from .models import ChallengeSolution, challenge_public_text, challenge_solutions, uses_comparison
from .quiz_schemas import EXAMPLES, examples_as_text, FILL_BLANK

_CODE_ATTRS = {
    'dir': 'ltr',
    'style': 'font-family:monospace; width:100%; text-align:left;',
}


def gamify_links(session):
    """لینک‌های افزودن سریع مأموریت/سوال برای یک جلسه (در صفحه‌ی جلسه)."""
    if not session or not session.pk:
        return 'اول جلسه را ذخیره کنید، بعد مأموریت و سوال اضافه کنید.'
    add_challenge = reverse('admin:core_challenge_add') + f'?session={session.pk}'
    add_quiz = reverse('admin:core_quizquestion_add') + f'?session={session.pk}'
    return format_html(
        '<a class="button" href="{}">➕ مأموریت جدید</a> &nbsp; '
        '<a class="button" href="{}">➕ سوال کوییز جدید</a>',
        add_challenge, add_quiz,
    )


# ─── Concept ────────────────────────────────────────────────

@admin.register(Concept)
class ConceptAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'bootcamp', 'group', 'order']
    list_filter = ['bootcamp']
    search_fields = ['name', 'slug']
    prepopulated_fields = {'slug': ('name',)}
    filter_horizontal = ['prerequisites']
    list_editable = ['group', 'order']

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        # فقط مفهوم‌های همین دوره به‌عنوان پیش‌نیاز (وقتی در حال ویرایش هستیم)
        if db_field.name == 'prerequisites':
            obj_id = request.resolver_match.kwargs.get('object_id')
            if obj_id:
                bootcamp_id = (Concept.objects.filter(pk=obj_id)
                               .values_list('bootcamp_id', flat=True).first())
                kwargs['queryset'] = Concept.objects.filter(
                    bootcamp_id=bootcamp_id).exclude(pk=obj_id)
        return super().formfield_for_manytomany(db_field, request, **kwargs)


# ─── Challenge + Tests ─────────────────────────────────────

def _normalize_newlines(form, names):
    """مرورگر Enter را \r\n می‌فرستد؛ برای یکدست‌بودن متن ذخیره‌شده، همه \n می‌شود."""
    for name in names:
        val = form.cleaned_data.get(name)
        if isinstance(val, str):
            form.cleaned_data[name] = val.replace('\r\n', '\n').replace('\r', '\n')


class ChallengeSolutionForm(forms.ModelForm):
    def clean(self):
        cleaned = super().clean()
        _normalize_newlines(self, ['code'])
        return cleaned

    class Meta:
        model = ChallengeSolution
        fields = '__all__'
        widgets = {'code': forms.Textarea(attrs={**_CODE_ATTRS, 'rows': 8})}


class ChallengeSolutionInline(admin.StackedInline):
    model = ChallengeSolution
    form = ChallengeSolutionForm
    extra = 0
    fields = ['code', 'order']


class ChallengeAdminForm(forms.ModelForm):
    def clean(self):
        cleaned = super().clean()
        _normalize_newlines(self, ['description', 'starter_code', 'solution_code', 'hint', 'sample_calls'])
        return cleaned

    class Meta:
        model = Challenge
        fields = '__all__'
        widgets = {
            'description': forms.Textarea(attrs={'rows': 7, 'dir': 'rtl', 'style': 'width:100%; max-width:800px;'}),
            'hint': forms.Textarea(attrs={'rows': 3, 'dir': 'rtl', 'style': 'width:100%; max-width:800px;'}),
            'starter_code': forms.Textarea(attrs={**_CODE_ATTRS, 'rows': 8}),
            'solution_code': forms.Textarea(attrs={**_CODE_ATTRS, 'rows': 8}),
            'sample_calls': forms.Textarea(attrs={'rows': 4, 'dir': 'ltr', 'style': 'width:100%; max-width:800px;'}),
        }


@admin.register(Challenge)
class ChallengeAdmin(admin.ModelAdmin):
    form = ChallengeAdminForm
    list_display = ['title', 'session', 'concept', 'difficulty', 'xp', 'grading', 'is_active']
    list_filter = ['session__bootcamp', 'concept', 'difficulty', 'is_active']
    search_fields = ['title', 'description']
    list_select_related = ['session', 'session__bootcamp', 'concept']
    autocomplete_fields = ['session']
    inlines = [ChallengeSolutionInline]

    class Media:
        css = {'all': ('css/admin-challenge-editor.css',)}
        js = ('js/px-rich.js', 'js/vendor/codemirror-js.bundle.js',
              'js/admin-challenge-editor.js')

    fieldsets = (
        ('شناسه', {'fields': ('session', 'concept', 'title', 'difficulty', 'xp', 'order', 'is_active')}),
        ('صورت مأموریت', {'fields': ('description', 'starter_code', 'hint')}),
        ('راه‌حل مرجع (ملاک تصحیح)', {
            'fields': ('solution_code', 'sample_calls'),
            'description': (
                'کد دانشجو اجرا و نتیجه‌اش با راه‌حل‌ها مقایسه می‌شود (نه متن کد): خروجی console.log، '
                'متغیرهایی که اسمشان در صورت مأموریت یا کد اولیه آمده، و ورودی‌های نمونه‌ی تابع. '
                'پس اسم متغیر یا تابعِ لازم را حتماً در صورت مأموریت بنویسید. '
                'بعد از «ذخیره» می‌بینید دقیقاً چه چیزهایی بررسی می‌شود.'),
        }),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('tests', 'extra_solutions')

    @admin.display(description='تصحیح')
    def grading(self, obj):
        if not uses_comparison(obj):
            return 'تست قدیمی'
        count = len(challenge_solutions(obj))
        return f'{count} راه‌حل' if count else '⚠ بدون راه‌حل'

    actions = ['verify_reference_solution']

    def _check_solution(self, request, challenge):
        """راه‌حل مرجع را با تست‌های خود مأموریت اجرا می‌کند و نتیجه را پیام می‌دهد."""
        if challenge_solutions(challenge) and uses_comparison(challenge):
            self._check_comparison(request, challenge)
            return
        tests = list(challenge.tests.all())
        if not challenge.solution_code.strip():
            messages.warning(request, f'«{challenge.title}»: راه‌حل مرجع خالی است، تست‌ها راستی‌آزمایی نشدند.')
            return
        if not tests:
            messages.warning(request, f'«{challenge.title}»: هنوز تستی تعریف نشده است.')
            return
        messages.warning(
            request, f'«{challenge.title}» هنوز با تست‌های قدیمی تصحیح می‌شود، نه با راه‌حل مرجع. '
            'برای تصحیح مقایسه‌ای «ورودی‌های نمونه‌ی تابع» را پر کنید.')
        try:
            results = sandbox.run_tests(challenge.solution_code, sandbox.tests_from_models(tests))
        except sandbox.SandboxUnavailable:
            messages.error(request, 'موتور اجرای کد (mini-racer) روی سرور نصب نیست.')
            return
        failed = [t for t, r in zip(tests, results) if not r['passed']]
        if not failed:
            messages.success(request, f'«{challenge.title}»: راه‌حل مرجع همه‌ی {len(tests)} تست را قبول شد ✓')
            return
        detail = '؛ '.join(f'«{t.description}»' for t in failed)
        messages.error(request, f'«{challenge.title}»: راه‌حل مرجع این تست‌ها را پاس نکرد: {detail}')

    def _check_comparison(self, request, challenge):
        """هر راه‌حل را اجرا می‌کند و می‌گوید از دانشجو چه چیزهایی بررسی می‌شود."""
        calls = sandbox.parse_calls(challenge.sample_calls)
        for number, code in enumerate(challenge_solutions(challenge), 1):
            try:
                ref = sandbox.observe_reference(code, calls, challenge_public_text(challenge))
            except sandbox.NoReference as e:
                messages.error(request, f'«{challenge.title}» راه‌حل {number}: {e}')
                continue
            except sandbox.SandboxUnavailable:
                messages.error(request, 'موتور اجرای کد (mini-racer) روی سرور نصب نیست.')
                return
            parts = []
            if ref['logs']:
                parts.append(f"{len(ref['logs'])} خط console.log")
            if ref['required']:
                parts.append('متغیرها و تابع‌ها: ' + '، '.join(ref['required']))
            broken = [c for c, r in zip(calls, ref['calls']) if r['value'] == sandbox.THROWS]
            if calls:
                parts.append(f'{len(calls)} فراخوانی')
            messages.success(
                request, f'«{challenge.title}» راه‌حل {number} ✓ بررسی می‌شود: ' + ' | '.join(parts))
            if broken:
                messages.warning(
                    request, 'این فراخوانی‌ها در راه‌حل مرجع خطا می‌دهند (اگر عمدی نیست اصلاح کنید): '
                    + '، '.join(broken))

    @admin.action(description='اجرای راه‌حل مرجع (راستی‌آزمایی)')
    def verify_reference_solution(self, request, queryset):
        for challenge in queryset.prefetch_related('tests'):
            self._check_solution(request, challenge)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # بعد از ذخیره‌ی تست‌ها، اگه راه‌حل مرجع هست بلافاصله راستی‌آزمایی می‌شه
        if challenge_solutions(form.instance):
            self._check_solution(request, form.instance)

    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        if request.GET.get('session'):
            initial['session'] = request.GET['session']
        return initial


class ChallengeInline(admin.TabularInline):
    """نمایش مأموریت‌های یک جلسه داخل صفحه‌ی جلسه."""
    model = Challenge
    fields = ['title', 'concept', 'difficulty', 'xp', 'order', 'is_active']
    extra = 0
    show_change_link = True


# ─── QuizQuestion ──────────────────────────────────────────

class QuizQuestionForm(forms.ModelForm):
    class Meta:
        model = QuizQuestion
        fields = '__all__'
        widgets = {
            'payload': forms.Textarea(attrs={**_CODE_ATTRS, 'rows': 14}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk and not self.initial.get('payload'):
            self.initial['payload'] = json.dumps(
                EXAMPLES[FILL_BLANK], ensure_ascii=False, indent=2)


@admin.register(QuizQuestion)
class QuizQuestionAdmin(admin.ModelAdmin):
    form = QuizQuestionForm
    list_display = ['prompt', 'qtype', 'session', 'concept', 'difficulty', 'xp', 'is_active']
    list_filter = ['session__bootcamp', 'qtype', 'concept', 'difficulty', 'is_active']
    search_fields = ['prompt']
    list_select_related = ['session', 'session__bootcamp', 'concept']
    autocomplete_fields = ['session']
    readonly_fields = ['payload_examples']
    fieldsets = (
        ('شناسه', {'fields': ('session', 'concept', 'qtype', 'prompt', 'difficulty', 'xp', 'is_active')}),
        ('محتوا', {'fields': ('payload', 'payload_examples', 'explanation')}),
    )

    @admin.display(description='مثال ساختار هر نوع')
    def payload_examples(self, obj):
        return format_html(
            '<pre dir="ltr" style="text-align:left; max-height:320px; overflow:auto;">{}</pre>',
            examples_as_text(),
        )

    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        if request.GET.get('session'):
            initial['session'] = request.GET['session']
        return initial


class QuizQuestionInline(admin.TabularInline):
    """نمایش سوال‌های یک جلسه (افزودن از بخش «بانک سوال کوییز» یا دکمه‌ی بالا)."""
    model = QuizQuestion
    fields = ['prompt', 'qtype', 'concept', 'difficulty', 'xp', 'is_active']
    readonly_fields = ['prompt', 'qtype', 'concept']
    extra = 0
    show_change_link = True
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


# ─── Badge ─────────────────────────────────────────────────

BADGE_RULE_HELP = (
    '<div dir="rtl"><b>شرط دریافت</b> را انتخاب کن و در «مقدار» عدد را بنویس. هر وقت دانشجو به آن عدد برسد، نشان خودکار به او داده می‌شود.'
    '<ul style="margin:6px 0 0;padding-inline-start:18px">'
    '<li><b>مأموریت‌های حل‌شده</b>: مقدار = تعداد مأموریتِ مختلف. مثال: ۱۰</li>'
    '<li><b>بدون راهنما</b>: همان، فقط مأموریت‌هایی که بدون راهنما حل شده‌اند.</li>'
    '<li><b>سوال‌های کوییز</b>: مقدار = تعداد سوالِ درست‌جواب‌داده‌شده. با «نوع سوال» می‌شود فقط یک نوع (مثلاً باگ‌یاب) را حساب کرد.</li>'
    '<li><b>کامل‌زدن کوییز</b>: مقدار = چند بار همه‌ی سوال‌های یک کوییز را درست زده.</li>'
    '<li><b>streak</b>: مقدار = تعداد روزهای پیاپی تمرین.</li>'
    '<li><b>مجموع XP / سطح</b>: سراسری، یعنی جمع همه‌ی دوره‌ها.</li>'
    '<li><b>پاسخ‌های سریع</b>: هر پاسخ درست که سرعتش «عالی» باشد (هر سوال/مأموریت یک بار).</li>'
    '<li><b>اولین تلاش</b> / <b>مأموریت سخت</b> / <b>پشتکار</b> (حل بعد از ۳ تلاش) / <b>مفهوم مسلط‌شده</b> (۷۰٪ به بالا): مقدار = تعداد.</li>'
    '<li><b>تسلط روی مفهوم</b>: مقدار = درصد (۱ تا ۱۰۰)؛ «مفهوم» را هم انتخاب کن.</li>'
    '</ul>'
    '<p style="margin:6px 0 0">«فقط برای دوره» را خالی بگذاری، نشان برای همه‌ی دوره‌های بازی‌وار است. '
    'نشان تازه فقط وقتی به دانشجو داده می‌شود که فعالیت بعدی‌اش را انجام دهد.</p></div>'
)


@admin.register(Badge)
class BadgeAdmin(admin.ModelAdmin):
    list_display = ['icon', 'title', 'rule_text', 'earned_count', 'order', 'is_active']
    list_editable = ['order', 'is_active']
    list_filter = ['is_active', 'rule', 'bootcamp']
    search_fields = ['title', 'description']
    readonly_fields = ['rule_text']
    fieldsets = (
        ('نمایش', {'fields': ('title', 'description', 'icon', 'order', 'is_active')}),
        ('شرط دریافت', {
            'fields': ('rule', 'threshold', 'qtype', 'concept', 'bootcamp', 'rule_text'),
            'description': BADGE_RULE_HELP,
        }),
        ('پیشرفته', {'fields': ('code',), 'classes': ('collapse',)}),
    )

    class Media:
        js = ('js/admin-badge-rule.js',)

    def get_queryset(self, request):
        from django.db.models import Count
        return (super().get_queryset(request)
                .select_related('bootcamp', 'concept')
                .annotate(_earned=Count('earned_by')))

    @admin.display(description='شرط')
    def rule_text(self, obj):
        return obj.rule_summary() if obj.pk else 'بعد از ذخیره نمایش داده می‌شود'

    @admin.display(description='دریافت‌کننده‌ها', ordering='_earned')
    def earned_count(self, obj):
        return getattr(obj, '_earned', 0)


# ─── داده‌های ثبت‌شده توسط سیستم (فقط مشاهده) ───────────────

class ReadOnlyAdmin(admin.ModelAdmin):
    """این داده‌ها فقط توسط سیستم ساخته می‌شن؛ در ادمین فقط دیده یا حذف می‌شن."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(ChallengeAttempt)
class ChallengeAttemptAdmin(ReadOnlyAdmin):
    list_display = ['enrollment', 'challenge', 'passed', 'attempt_no', 'hints_used', 'duration_sec', 'created_at']
    list_filter = ['passed', 'challenge__session__bootcamp']
    search_fields = ['enrollment__student__name', 'challenge__title']
    list_select_related = ['enrollment__student', 'challenge']


@admin.register(QuizAttempt)
class QuizAttemptAdmin(ReadOnlyAdmin):
    list_display = ['enrollment', 'question', 'correct', 'attempt_no', 'created_at']
    list_filter = ['correct', 'question__qtype']
    search_fields = ['enrollment__student__name', 'question__prompt']
    list_select_related = ['enrollment__student', 'question']


@admin.register(TwinSkill)
class TwinSkillAdmin(ReadOnlyAdmin):
    list_display = ['enrollment', 'concept', 'mastery_percent', 'attempts_count', 'last_practiced']
    list_filter = ['concept__bootcamp', 'concept']
    search_fields = ['enrollment__student__name']
    list_select_related = ['enrollment__student', 'concept']

    @admin.display(description='تسلط', ordering='mastery')
    def mastery_percent(self, obj):
        return f'{round(obj.mastery * 100)}٪'


@admin.register(GameProfile)
class GameProfileAdmin(ReadOnlyAdmin):
    list_display = ['enrollment', 'xp_total', 'streak_days', 'best_streak', 'last_active_date']
    search_fields = ['enrollment__student__name']
    list_select_related = ['enrollment__student']


@admin.register(XPEvent)
class XPEventAdmin(ReadOnlyAdmin):
    list_display = ['enrollment', 'amount', 'reason', 'created_at']
    list_filter = ['reason']
    search_fields = ['enrollment__student__name']
    list_select_related = ['enrollment__student']


@admin.register(EnrollmentBadge)
class EnrollmentBadgeAdmin(ReadOnlyAdmin):
    list_display = ['enrollment', 'badge', 'earned_at']
    list_filter = ['badge']
    search_fields = ['enrollment__student__name']
    list_select_related = ['enrollment__student', 'badge']
