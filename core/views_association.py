from django import forms
from django.contrib import messages
from django.core.cache import cache
from django.core.files.uploadedfile import UploadedFile
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from . import association_notifications as notify
from .association_stats import code_stats
from .models import (
    Association,
    AssociationCollaborationRequest,
    AssociationHubSettings,
    AssociationJoinRequest,
    AssociationPost,
    AssociationPostComment,
    DiscountCode,
)

# کلید سشن ورود نماینده انجمن (تنها کلید معتبر؛ mixin و کلید قدیمی حذف شدند)
SESSION_KEY = "association_id"

# محدودیت تلاش ناموفق ورود (به‌ازای هر IP)
LOGIN_MAX_FAILURES = 10
LOGIN_WINDOW_SECONDS = 15 * 60

# حداکثر تعداد ثبت فرم «عضویت انجمن جدید» از یک IP در هر ساعت
JOIN_MAX_PER_HOUR = 5
JOIN_WINDOW_SECONDS = 60 * 60

# حداکثر نظر ثبت‌شده توسط هر انجمن در ساعت، و حداکثر طول هر نظر
COMMENT_MAX_PER_HOUR = 10
COMMENT_WINDOW_SECONDS = 60 * 60
COMMENT_MAX_LENGTH = 1000

# حداکثر حجم تصویر پوستر
MAX_POSTER_BYTES = 3 * 1024 * 1024

LOGIN_FAIL_MESSAGE = (
    "برای این شماره، انجمن فعالی پیدا نشد. "
    "اگر انجمن شما غیرفعال شده است با پشتیبانی تماس بگیرید."
)
LOGIN_BLOCKED_MESSAGE = "تعداد تلاش‌های ناموفق زیاد بود؛ چند دقیقه دیگر دوباره امتحان کنید."


# ───────────────────────── کمکی‌ها ─────────────────────────


def get_association(request):
    """فقط سشنی که صریحاً با نقش انجمن وارد شده، معتبر است."""
    if request.session.get("account_role") != "association":
        return None
    assoc_id = request.session.get(SESSION_KEY)
    if not assoc_id:
        return None
    assoc = Association.objects.filter(pk=assoc_id, is_active=True).first()
    if assoc is None:
        request.session.pop(SESSION_KEY, None)
    return assoc


COMING_SOON_MESSAGE = "این بخش به‌زودی فعال می‌شود."


def get_features(hub=None):
    """
    قابلیت‌های فعالِ بخش انجمن‌ها (کلیدها در «تنظیمات هاب انجمن‌ها»).
    پیش‌فرض (بدون تنظیمات): همه «به‌زودی» و غیرفعال؛ داده‌های موجود پاک نمی‌شوند.
    """
    if hub is None:
        hub = AssociationHubSettings.current()
    return {
        "posts": bool(hub and hub.posts_enabled),
        "comments": bool(hub and hub.comments_enabled),
        "collab": bool(hub and hub.collab_enabled),
    }


def _to_pk(value):
    value = (value or "").strip()
    return int(value) if value.isdigit() else None


def _client_ip(request):
    # پشت nginx/proxy آی‌پی واقعی در X-Forwarded-For می‌آید.
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = forwarded.split(",")[0].strip() if forwarded else ""
    return (ip or request.META.get("REMOTE_ADDR") or "unknown").replace(" ", "")


def _fail_key(request):
    return f"assoc_login_fail:{_client_ip(request)}"


def _login_blocked(request):
    return cache.get(_fail_key(request), 0) >= LOGIN_MAX_FAILURES


def _register_login_failure(request):
    key = _fail_key(request)
    cache.add(key, 0, LOGIN_WINDOW_SECONDS)
    try:
        cache.incr(key)
    except ValueError:  # کلید بین add و incr منقضی شد
        cache.set(key, 1, LOGIN_WINDOW_SECONDS)


def _join_key(request):
    return f"assoc_join:{_client_ip(request)}"


def _join_blocked(request):
    return cache.get(_join_key(request), 0) >= JOIN_MAX_PER_HOUR


def _register_join_hit(request):
    key = _join_key(request)
    cache.add(key, 0, JOIN_WINDOW_SECONDS)
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, JOIN_WINDOW_SECONDS)


# ───────────────────────── فرم‌ها ─────────────────────────


class AssociationLoginForm(forms.Form):
    phone = forms.CharField(
        label="شماره موبایل نماینده انجمن",
        max_length=11,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "مثلاً 09120001101",
                "dir": "ltr",
                "inputmode": "tel",
            }
        ),
    )

    def clean_phone(self):
        phone = (self.cleaned_data.get("phone") or "").strip()
        if not phone.isdigit() or len(phone) != 11 or not phone.startswith("09"):
            raise forms.ValidationError(
                "شماره موبایل را به صورت ۱۱ رقمی با اعداد انگلیسی (مثل 0912...) وارد کنید."
            )
        return phone


class AssociationProfileEditForm(forms.ModelForm):
    class Meta:
        model = Association
        fields = ["name", "organization", "city", "contact_name", "contact_email"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "organization": forms.TextInput(attrs={"class": "form-control"}),
            "city": forms.TextInput(attrs={"class": "form-control"}),
            "contact_name": forms.TextInput(attrs={"class": "form-control"}),
            "contact_email": forms.EmailInput(
                attrs={"class": "form-control", "dir": "ltr"}
            ),
        }


class AssociationPostForm(forms.ModelForm):
    remove_poster = forms.BooleanField(
        label="حذف تصویر فعلی پوستر",
        required=False,
    )

    class Meta:
        model = AssociationPost
        fields = ["kind", "title", "body", "poster_image", "external_url"]
        widgets = {
            "kind": forms.Select(attrs={"class": "form-control"}),
            "title": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "عنوان پوستر یا اطلاعیه"}
            ),
            "body": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "توضیحات کوتاه و دقیق",
                }
            ),
            "poster_image": forms.ClearableFileInput(
                attrs={"class": "form-control", "accept": "image/*"}
            ),
            "external_url": forms.URLInput(
                attrs={
                    "class": "form-control",
                    "dir": "ltr",
                    "placeholder": "https://...",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not (self.instance and self.instance.pk and self.instance.poster_image):
            self.fields.pop("remove_poster", None)

    def clean_poster_image(self):
        image = self.cleaned_data.get("poster_image")
        # فقط فایل تازه آپلودشده بررسی می‌شود (نه تصویر قبلی ذخیره‌شده)
        if isinstance(image, UploadedFile) and image.size > MAX_POSTER_BYTES:
            limit_mb = MAX_POSTER_BYTES // (1024 * 1024)
            raise forms.ValidationError(
                f"حجم تصویر نباید بیشتر از {limit_mb} مگابایت باشد."
            )
        return image

    def save(self, commit=True):
        instance = super().save(commit=False)
        if self.cleaned_data.get("remove_poster") and instance.poster_image:
            instance.poster_image.delete(save=False)
            instance.poster_image = None
        if commit:
            instance.save()
        return instance


class AssociationCollaborationForm(forms.ModelForm):
    class Meta:
        model = AssociationCollaborationRequest
        fields = ["topic", "title", "description"]
        widgets = {
            "topic": forms.Select(attrs={"class": "form-control"}),
            "title": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "موضوع درخواست همکاری یا کارگاه",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "شرح پیشنهاد، زمان‌بندی یا نیازها",
                }
            ),
        }


class AssociationJoinForm(forms.ModelForm):
    class Meta:
        model = AssociationJoinRequest
        fields = [
            "name",
            "organization",
            "city",
            "contact_name",
            "contact_phone",
            "contact_email",
            "description",
            "telegram_url",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "organization": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "مثلاً دانشگاه خوارزمی"}
            ),
            "city": forms.TextInput(attrs={"class": "form-control"}),
            "contact_name": forms.TextInput(attrs={"class": "form-control"}),
            "contact_phone": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "dir": "ltr",
                    "inputmode": "tel",
                    "placeholder": "09120000000",
                }
            ),
            "contact_email": forms.EmailInput(
                attrs={"class": "form-control", "dir": "ltr"}
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "معرفی کوتاه انجمن و زمینه‌ی فعالیت",
                }
            ),
            "telegram_url": forms.URLInput(
                attrs={"class": "form-control", "dir": "ltr", "placeholder": "https://t.me/..."}
            ),
        }

    def clean_name(self):
        name = " ".join((self.cleaned_data.get("name") or "").split())
        if Association.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError(
                "انجمنی با این نام قبلاً ثبت شده است. اگر نماینده‌ی آن هستید وارد پنل شوید."
            )
        if AssociationJoinRequest.objects.filter(
            name__iexact=name, status=AssociationJoinRequest.STATUS_PENDING
        ).exists():
            raise forms.ValidationError("درخواستی با این نام در حال بررسی است.")
        return name

    def clean_contact_phone(self):
        phone = (self.cleaned_data.get("contact_phone") or "").strip()
        if Association.objects.filter(contact_phone=phone).exists():
            raise forms.ValidationError("این شماره قبلاً برای یک انجمن ثبت شده است.")
        if AssociationJoinRequest.objects.filter(
            contact_phone=phone, status=AssociationJoinRequest.STATUS_PENDING
        ).exists():
            raise forms.ValidationError("درخواستی با این شماره در حال بررسی است.")
        return phone


class AssociationCommentForm(forms.Form):
    body = forms.CharField(
        label="نظر شما",
        min_length=2,
        max_length=COMMENT_MAX_LENGTH,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "نظر یا پیشنهاد همکاری خود را بنویسید...",
                "maxlength": COMMENT_MAX_LENGTH,
            }
        ),
    )

    def clean_body(self):
        return (self.cleaned_data.get("body") or "").strip()


# ───────────────────────── ورود / خروج ─────────────────────────


class AssociationLoginView(View):
    template_name = "association_login.html"

    def _ctx(self, form):
        hub = AssociationHubSettings.current()
        return {"form": form, "hub": hub, "features": get_features(hub)}

    def get(self, request):
        if get_association(request):
            return redirect("core:association_panel")
        return render(request, self.template_name, self._ctx(AssociationLoginForm()))

    def post(self, request):
        form = AssociationLoginForm(request.POST)

        if _login_blocked(request):
            form.add_error("phone", LOGIN_BLOCKED_MESSAGE)
            return render(request, self.template_name, self._ctx(form), status=429)

        if not form.is_valid():
            return render(request, self.template_name, self._ctx(form))

        phone = form.cleaned_data["phone"]
        assoc = Association.objects.filter(contact_phone=phone, is_active=True).first()
        if not assoc:
            # پیام یکسان برای «شماره ناموجود» و «انجمن غیرفعال»؛ وجود شماره لو نمی‌رود.
            _register_login_failure(request)
            form.add_error("phone", LOGIN_FAIL_MESSAGE)
            return render(request, self.template_name, self._ctx(form))

        request.session.cycle_key()  # جلوگیری از session fixation
        # ورود انجمن باید جایگزین هویت قبلی (مثلاً دانشجو) شود.
        request.session.pop("auth_student_id", None)
        request.session.pop("student_name", None)
        request.session["account_role"] = "association"
        request.session[SESSION_KEY] = assoc.pk
        messages.success(request, f"خوش آمدید؛ وارد پنل «{assoc.name}» شدید.")
        return redirect("core:association_panel")


class AssociationLogoutView(View):
    def get(self, request):
        request.session.pop(SESSION_KEY, None)
        if request.session.get("account_role") == "association":
            request.session.pop("account_role", None)
        messages.info(request, "از پنل انجمن خارج شدید.")
        return redirect("core:association_login")


# ───────────────────────── پنل انجمن ─────────────────────────


def _code_card_payload(code_obj):
    if not code_obj:
        return None
    stats = code_stats(code_obj)
    used = stats["used"]
    remaining = max(0, code_obj.max_uses - used)
    is_expired = bool(code_obj.expires_at and timezone.now() >= code_obj.expires_at)
    is_usable = bool(code_obj.is_active and not is_expired and remaining > 0)
    percent = min(100, round(used * 100 / code_obj.max_uses)) if code_obj.max_uses else 0
    return {
        "obj": code_obj,
        "percent": percent,
        "used_count": used,
        "remaining_uses": remaining,
        "is_usable": is_usable,
        "stats": stats,
        "restriction": code_obj.restriction_titles(),
        "scope_label": (
            "وبینارها و رویدادها"
            if code_obj.scope == DiscountCode.SCOPE_WEBINAR
            else "دوره‌ها و بوت‌کمپ‌ها"
        ),
    }


class AssociationPanelView(View):
    template_name = "association_panel.html"

    def _build_context(
        self,
        request,
        assoc,
        *,
        profile_form=None,
        post_form=None,
        editing_post=None,
        collab_form=None,
    ):
        codes = list(
            DiscountCode.objects.filter(association=assoc).prefetch_related(
                "allowed_bootcamps", "allowed_webinars"
            )
        )
        course_code = next(
            (c for c in codes if c.scope == DiscountCode.SCOPE_COURSE), None
        )
        webinar_code = next(
            (c for c in codes if c.scope == DiscountCode.SCOPE_WEBINAR), None
        )

        posts = list(
            AssociationPost.objects.filter(association=assoc).order_by("-created_at")
        )
        joint_bootcamps = list(assoc.bootcamps.filter(is_active=True))
        joint_webinars = list(assoc.webinars.filter(is_active=True))
        post_stats = {
            "total": len(posts),
            "approved": sum(1 for p in posts if p.status == AssociationPost.MODERATION_APPROVED),
            "pending": sum(1 for p in posts if p.status == AssociationPost.MODERATION_PENDING),
            "rejected": sum(1 for p in posts if p.status == AssociationPost.MODERATION_REJECTED),
        }
        hub = AssociationHubSettings.current()
        return {
            "association": assoc,
            "post_stats": post_stats,
            "hub": hub,
            "features": get_features(hub),
            "course_code_info": _code_card_payload(course_code),
            "webinar_code_info": _code_card_payload(webinar_code),
            "total_uses": assoc.total_uses,
            "joint_bootcamps": joint_bootcamps,
            "joint_webinars": joint_webinars,
            "joint_total": len(joint_bootcamps) + len(joint_webinars),
            "profile_form": profile_form or AssociationProfileEditForm(instance=assoc),
            "post_form": post_form or AssociationPostForm(),
            "editing_post": editing_post,
            "collab_form": collab_form or AssociationCollaborationForm(),
            "posts": posts,
            "collab_requests": list(
                AssociationCollaborationRequest.objects.filter(
                    association=assoc
                ).order_by("-created_at")
            ),
        }

    def get(self, request):
        assoc = get_association(request)
        if not assoc:
            return redirect("core:association_login")

        editing_post = None
        edit_pk = _to_pk(request.GET.get("edit_post"))
        if edit_pk is not None and get_features()["posts"]:
            editing_post = get_object_or_404(
                AssociationPost, pk=edit_pk, association=assoc
            )

        ctx = self._build_context(
            request,
            assoc,
            post_form=(
                AssociationPostForm(instance=editing_post) if editing_post else None
            ),
            editing_post=editing_post,
        )
        return render(request, self.template_name, ctx)

    def post(self, request):
        assoc = get_association(request)
        if not assoc:
            return redirect("core:association_login")

        action = request.POST.get("action")

        features = get_features()
        if action in ("save_post", "toggle_post", "delete_post") and not features["posts"]:
            messages.info(request, COMING_SOON_MESSAGE)
            return redirect(reverse("core:association_panel") + "#posts")
        if action == "create_collab" and not features["collab"]:
            messages.info(request, COMING_SOON_MESSAGE)
            return redirect(reverse("core:association_panel") + "#collab")

        if action == "edit_profile":
            form = AssociationProfileEditForm(request.POST, instance=assoc)
            if form.is_valid():
                form.save()
                messages.success(request, "اطلاعات انجمن با موفقیت به‌روزرسانی شد.")
                return redirect("core:association_panel")
            ctx = self._build_context(request, assoc, profile_form=form)
            return render(request, self.template_name, ctx)

        if action == "save_post":
            editing_post = None
            post_pk = _to_pk(request.POST.get("post_id"))
            if post_pk is not None:
                editing_post = get_object_or_404(
                    AssociationPost, pk=post_pk, association=assoc
                )

            form = AssociationPostForm(
                request.POST, request.FILES, instance=editing_post
            )
            if form.is_valid():
                post_obj = form.save(commit=False)
                post_obj.association = assoc
                # هر پست جدید یا ویرایش‌شده باید دوباره توسط مدیر سایت تأیید شود.
                needs_review = editing_post is None or form.has_changed()
                if needs_review:
                    post_obj.status = AssociationPost.MODERATION_PENDING
                    post_obj.rejection_reason = ""
                    post_obj.reviewed_by = None
                    post_obj.reviewed_at = None
                post_obj.save()
                if needs_review:
                    notify.post_submitted(post_obj)
                    messages.success(
                        request,
                        "محتوا ثبت شد و پس از تأیید مدیر سایت نمایش عمومی داده می‌شود.",
                    )
                else:
                    messages.info(request, "تغییری در محتوا ثبت نشد.")
                return redirect("core:association_panel")

            ctx = self._build_context(
                request, assoc, post_form=form, editing_post=editing_post
            )
            return render(request, self.template_name, ctx)

        if action in ("toggle_post", "delete_post"):
            post_obj = get_object_or_404(
                AssociationPost,
                pk=_to_pk(request.POST.get("post_id")),
                association=assoc,
            )
            if action == "toggle_post":
                post_obj.is_published = not post_obj.is_published
                post_obj.save(update_fields=["is_published"])
                if not post_obj.is_published:
                    messages.success(request, "محتوا مخفی شد.")
                elif post_obj.status == AssociationPost.MODERATION_APPROVED:
                    messages.success(request, "محتوا دوباره منتشر شد.")
                else:
                    messages.info(
                        request,
                        "این محتوا هنوز تأیید نشده است و پس از تأیید مدیر نمایش داده می‌شود.",
                    )
            else:
                if post_obj.poster_image:
                    post_obj.poster_image.delete(save=False)
                post_obj.delete()
                messages.success(request, "محتوا حذف شد.")
            return redirect("core:association_panel")

        if action == "create_collab":
            form = AssociationCollaborationForm(request.POST)
            if form.is_valid():
                req_obj = form.save(commit=False)
                req_obj.association = assoc
                req_obj.save()
                notify.collab_submitted(req_obj)
                messages.success(request, "درخواست همکاری شما با موفقیت ثبت شد.")
                return redirect("core:association_panel")
            ctx = self._build_context(request, assoc, collab_form=form)
            return render(request, self.template_name, ctx)

        return redirect("core:association_panel")


# ───────────────────────── فهرست انجمن‌ها و بورد ─────────────────────────


class AssociationDirectoryView(TemplateView):
    """
    فهرست انجمن‌های همکار و بورد پوسترها برای همه قابل مشاهده است،
    اما فقط پست‌های «تأیید شده + منتشر شده» نمایش داده می‌شوند.
    """

    template_name = "association_list.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        kind_filter = self.request.GET.get("kind", "").strip()
        valid_kinds = {k for k, _ in AssociationPost.KIND_CHOICES}

        # هر شمارش با subquery جدا (به‌جای سه Count روی سه join هم‌زمان که ضرب دکارتی می‌ساخت و صفحه را هنگ می‌کرد)
        from django.db.models import IntegerField, OuterRef, Subquery
        from django.db.models.functions import Coalesce
        from .models import Bootcamp, Webinar

        def _count(qs):
            return Coalesce(
                Subquery(
                    qs.order_by().values("association").annotate(c=Count("pk")).values("c"),
                    output_field=IntegerField(),
                ),
                0,
            )

        associations = (
            Association.objects.filter(is_active=True)
            .annotate(
                active_bootcamps_count=_count(
                    Bootcamp.associations.through.objects.filter(
                        association=OuterRef("pk"), bootcamp__is_active=True
                    )
                ),
                active_webinars_count=_count(
                    Webinar.associations.through.objects.filter(
                        association=OuterRef("pk"), webinar__is_active=True
                    )
                ),
                posts_count=_count(
                    AssociationPost.objects.filter(
                        association=OuterRef("pk"),
                        status=AssociationPost.MODERATION_APPROVED,
                        is_published=True,
                    )
                ),
            )
            .order_by("name")
        )

        posts_qs = AssociationPost.public().select_related("association").order_by(
            "-created_at"
        )
        if kind_filter in valid_kinds:
            posts_qs = posts_qs.filter(kind=kind_filter)

        features = get_features()
        association_list = list(associations)
        ctx.update(
            {
                "features": features,
                "associations": association_list,
                "stats": {
                    "associations": len(association_list),
                    "joint": sum(
                        a.active_bootcamps_count + a.active_webinars_count
                        for a in association_list
                    ),
                    "posts": sum(a.posts_count for a in association_list),
                },
                "posts": posts_qs[:24] if features["posts"] else [],
                "kind_filter": kind_filter,
                "kind_choices": AssociationPost.KIND_CHOICES,
            }
        )
        return ctx


# ───────────────────────── ثبت‌نام انجمن جدید ─────────────────────────


class AssociationJoinView(View):
    """فرم عمومی عضویت انجمن؛ فقط درخواست می‌سازد و ادمین باید تأیید کند."""

    template_name = "association_join.html"

    def _ctx(self, form):
        return {"form": form, "features": get_features()}

    def get(self, request):
        return render(request, self.template_name, self._ctx(AssociationJoinForm()))

    def post(self, request):
        if _join_blocked(request):
            form = AssociationJoinForm(request.POST)
            form.add_error(None, "تعداد درخواست‌ها زیاد بود؛ بعداً دوباره تلاش کنید.")
            return render(request, self.template_name, self._ctx(form), status=429)

        form = AssociationJoinForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, self._ctx(form))

        join = form.save()
        _register_join_hit(request)
        notify.join_submitted(join)
        messages.success(
            request,
            "درخواست عضویت انجمن ثبت شد. پس از بررسی تیم پارس ایکس، نتیجه اعلام می‌شود.",
        )
        return redirect("core:association_list")


# ───────────────────────── صفحه‌ی عمومی هر انجمن ─────────────────────────


class AssociationDetailView(TemplateView):
    template_name = "association_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        assoc = Association.objects.filter(
            slug=kwargs["slug"], is_active=True
        ).first()
        if assoc is None:
            raise Http404("انجمن پیدا نشد.")

        kind_filter = self.request.GET.get("kind", "").strip()
        valid_kinds = {k for k, _ in AssociationPost.KIND_CHOICES}
        posts_qs = AssociationPost.public().filter(association=assoc).order_by(
            "-created_at"
        )
        if kind_filter in valid_kinds:
            posts_qs = posts_qs.filter(kind=kind_filter)

        features = get_features()
        ctx.update(
            {
                "assoc": assoc,
                "features": features,
                "posts": posts_qs[:24] if features["posts"] else [],
                "kind_filter": kind_filter,
                "kind_choices": AssociationPost.KIND_CHOICES,
                "bootcamps": assoc.bootcamps.filter(is_active=True).order_by(
                    "order", "-created_at"
                ),
                "webinars": assoc.webinars.filter(is_active=True).order_by(
                    "-starts_at"
                ),
            }
        )
        return ctx


# ───────────────────────── صفحه‌ی پست و گفت‌وگوی نمایندگان ─────────────────────────


def _comment_key(assoc):
    return f"assoc_comment:{assoc.pk}"


def _comment_blocked(assoc):
    return cache.get(_comment_key(assoc), 0) >= COMMENT_MAX_PER_HOUR


def _register_comment_hit(assoc):
    key = _comment_key(assoc)
    cache.add(key, 0, COMMENT_WINDOW_SECONDS)
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, COMMENT_WINDOW_SECONDS)


class AssociationPostDetailView(View):
    """
    صفحه‌ی عمومیِ یک پست (فقط پست‌های تأییدشده + منتشرشده).
    نظرها فقط برای نمایندگان واردشده و staff دیده می‌شود و فقط نماینده‌ها می‌توانند نظر بگذارند.
    """

    template_name = "association_post_detail.html"

    def _post_or_404(self, pk):
        if not get_features()["posts"]:
            raise Http404("بخش پوستر و اطلاعیه هنوز فعال نیست.")
        return get_object_or_404(
            AssociationPost.public().select_related("association"), pk=pk
        )

    def _viewer(self, request):
        user = getattr(request, "user", None)
        is_staff = bool(user is not None and user.is_authenticated and user.is_staff)
        return get_association(request), is_staff

    def _context(self, request, post, form=None):
        viewer, is_staff = self._viewer(request)
        can_read = viewer is not None or is_staff
        comments = []
        if can_read:
            qs = post.comments.select_related("author")
            if not is_staff:
                # نمایندگان: نظرهای تأییدشده + نظرهای «در انتظار»ِ خودشان (رد/مخفی فقط برای ادمین)
                qs = qs.filter(
                    Q(status=AssociationPost.MODERATION_APPROVED)
                    | Q(author=viewer, status=AssociationPost.MODERATION_PENDING)
                )
            comments = list(qs)
        approved_count = post.comments.filter(
            status=AssociationPost.MODERATION_APPROVED
        ).count()
        return {
            "post": post,
            "features": get_features(),
            "viewer": viewer,
            "can_read_comments": can_read,
            "can_comment": viewer is not None,
            "comments": comments,
            "approved_count": approved_count,
            "comment_form": form or AssociationCommentForm(),
            "max_length": COMMENT_MAX_LENGTH,
        }

    def get(self, request, pk):
        post = self._post_or_404(pk)
        return render(request, self.template_name, self._context(request, post))

    def post(self, request, pk):
        post = self._post_or_404(pk)
        viewer, _ = self._viewer(request)
        if viewer is None:
            messages.info(request, "برای ثبت نظر، با شماره‌ی نماینده وارد پنل انجمن شوید.")
            return redirect("core:association_login")

        action = request.POST.get("action")
        detail_url = reverse("core:association_post_detail", args=[post.pk])

        if action in ("delete_comment", "add_comment") and not get_features()["comments"]:
            messages.info(request, COMING_SOON_MESSAGE)
            return redirect(f"{detail_url}#comments")

        if action == "delete_comment":
            comment = get_object_or_404(
                AssociationPostComment,
                pk=_to_pk(request.POST.get("comment_id")),
                post=post,
                author=viewer,
            )
            comment.delete()
            messages.success(request, "نظر شما حذف شد.")
            return redirect(f"{detail_url}#comments")

        if action != "add_comment":
            return redirect(detail_url)

        if _comment_blocked(viewer):
            messages.error(request, "تعداد نظرهای شما در این ساعت به سقف رسیده است؛ کمی بعد دوباره تلاش کنید.")
            return redirect(f"{detail_url}#comments")

        form = AssociationCommentForm(request.POST)
        if not form.is_valid():
            return render(
                request, self.template_name, self._context(request, post, form=form)
            )

        hub = AssociationHubSettings.current()
        needs_approval = bool(hub and hub.comments_require_approval)
        comment = AssociationPostComment.objects.create(
            post=post,
            author=viewer,
            body=form.cleaned_data["body"],
            status=(
                AssociationPost.MODERATION_PENDING
                if needs_approval
                else AssociationPost.MODERATION_APPROVED
            ),
        )
        _register_comment_hit(viewer)
        notify.comment_added(comment)
        if needs_approval:
            messages.success(request, "نظر شما ثبت شد و پس از تأیید ادمین برای بقیه نمایش داده می‌شود.")
        else:
            messages.success(request, "نظر شما ثبت شد.")
        return redirect(f"{detail_url}#comments")
