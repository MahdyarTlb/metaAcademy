from django.views.generic import TemplateView, CreateView, ListView, DetailView, View
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib import messages
from django.contrib.auth.hashers import make_password, check_password
from django.utils import timezone
from django.core.validators import ValidationError
from django.urls import reverse_lazy, reverse
from django.shortcuts import redirect, render, get_object_or_404
from .models import (
    Student,
    VideoLink,
    Signature,
    Bootcamp,
    Enrollment,
    Session,
    PaymentRequest,
    ReferralSource,
    DiscountRedemption,
    enroll_student,
)
from . import discounts
from . import certificates_en
from . import certificate_dates
from .utils import preview_signature_on_template, generate_certificate_for_student
from .forms import (
    StudentForm,
    ExcelUploadForm,
    CheckForm,
    SetPasswordForm,
    LoginPasswordForm,
    CertificateForm,
    PaymentForm,
    StudentProfileForm,
    EnglishCertificateForm,
)
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from django.http import HttpResponse, Http404, request
from django.contrib.admin.views.decorators import staff_member_required
from datetime import datetime
from django.db import IntegrityError, transaction
from django.views.decorators.csrf import ensure_csrf_cookie, csrf_exempt
from django.utils.decorators import method_decorator
from django.contrib.auth.decorators import login_required
from urllib.parse import urlencode
from django.db.models import Count, Q, Prefetch, Min, Max
import traceback
import secrets


def csrf_failure(request, reason=""):

    from django.http import HttpResponseForbidden

    return HttpResponseForbidden("CSRF FAILED")


class HomeView(TemplateView):
    template_name = "home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        bootcamps = (
            Bootcamp.objects.filter(is_active=True)
            .prefetch_related("associations")
            .order_by("order", "-created_at")
        )

        context["bootcamps"] = bootcamps
        context["bootcamps_count"] = bootcamps.count()

        context["stats"] = {
            "bootcamps": bootcamps.count(),
            "sessions": Session.objects.filter(bootcamp__in=bootcamps).count(),
            "enrollments": Enrollment.objects.filter(
                bootcamp__in=bootcamps, is_active=True
            ).count(),
            "instructors": bootcamps.exclude(teacher="")
            .values("teacher")
            .distinct()
            .count(),
        }

        context["instructors"] = list(
            bootcamps.exclude(teacher="").values_list("teacher", flat=True).distinct()
        )
        context["home_webinars"] = home_webinars()
        return context


def home_webinars(limit=3):
    """وبینارهای صفحه‌ی اصلی: اول پیش‌رو‌ترین‌ها (نزدیک‌ترین اول)، اگر کم بود با آخرین برگزارشده‌ها پر می‌شود."""
    from .models import Webinar

    pool = list(
        Webinar.objects.filter(is_active=True)
        .prefetch_related("associations", "speakers")
        .order_by("-starts_at")[:30]
    )
    upcoming = sorted((w for w in pool if not w.is_past), key=lambda w: w.starts_at)
    past = [w for w in pool if w.is_past]  # از قبل به ترتیب جدیدترین
    picked = (upcoming + past)[:limit]
    for w in picked:
        w.home_is_next = bool(upcoming) and w is upcoming[0]
    return picked


ABOUT_TEAM = [
    {
        "name": " دکتر عطیه منعمی بیدگلی",
        "bio": ["عضو هیئت علمی دانشکده فنی مهندسی دانشگاه خوارزمی"],
        "role": "استاد راهنما",
        "photo": "img/team/ostad.webp",
        "github": "https://github.com/Monemi",
        "linkedin": "https://www.linkedin.com/in/atieh-monemi-3b0a4b1b9/",
    },
    {
        "name": "مهدیار طالبی",
        "bio": [
            "دانشجوی مهندسی کامپیوتر دانشگاه خوارزمی",
            "فینالیست دو دوره‌ی پیاپی المپیک بین‌المللی \n Python/Django (۲۰۲۵ و ۲۰۲۶)",
            "دانش‌آموخته Computer Science دانشگاه هاروارد",
        ],
        "role": "بنیان گذار و تیم لیدر",
        "photo": "img/team/ax.webp",
        "github": "https://github.com/MahdyarTlb",
        "linkedin": "https://linkedin.com/in/mahdyar-tlb",
    },
    {
        "name": "امین صفری",
        "bio": ["دانشجوی علوم کامپیوتر دانشگاه خوارزمی"],
        "role": "مدیر مارکتینگ و عملیات",
        "photo": "img/team/ax2.webp",
        "github": "https://github.com/Amin-Safari",
        "linkedin": "https://www.linkedin.com/in/amin%D9%80safari/",
    },
    {
        "name": "امید حسینی",
        "bio": ["دانشجوی مهندسی برق دانشگاه خوارزمی"],
        "role": "مدیر آموزش",
        "photo": "img/team/omid.webp",
        "linkedin": "https://www.linkedin.com/in/omid-hosseini-479601218"

    },
    {
        "name": "امیر مهدی اکبری",
        "bio": ["دانشجوی مهندسی کامپیوتر دانشگاه خوارزمی"],
        "role": "تکنیکال لید & AI",
        "photo": "img/team/amir.webp",
        "github": "https://github.com/amir-akbari361",
        "linkedin": "https://www.linkedin.com/in/amir-akbari361",
    },
    {
        "name": "کمیل آهنکوبی",
        "bio": [
            "دانش‌آموخته Computer Science دانشگاه هاروارد",
            "توسعه‌دهنده وب \n (Python & React)",
            "بازی‌ساز (Godot & Blender)",
        ],
        "role": "لیدر و برنامه نویس Verse ",
        "photo": "img/team/komeil.webp",
        "github": "https://github.com/Komeil-Ahankoobi",
    },
    {
        "name": "علی آرزومندی",
        "bio": [
            "دانشجوی مهندسی کامپیوتر دانشگاه خوارزمی",
            "دانش‌آموخته Computer Science دانشگاه هاروارد",
            "توسعه‌دهنده وب \n (Python & React)",
        ],
        "role": "مدیر فنی",
        "photo": "img/team/ali.webp",
        "github": "https://github.com/Ali-Arezoomandi",
    },
    
    {
        "name": " امیر نویدی",
        "bio": ["دانشجوی پزشکی دانشگاه علوم پزشکی تهران"],
        "role": "مشاور راهبردی",
        "photo": "img/team/doki.webp",
    },
]
ABOUT_CONTACTS = [
    {
        "kind": "telegram",
        "icon": "telegram",
        "label": "کانال تلگرام",
        "value": "@parse_X",
        "url": "https://t.me/parse_X",
        "external": True,
    },
    {
        "kind": "bale",
        "icon": "bale",
        "label": "کانال بله",
        "value": "@parse_X",
        "url": "https://ble.ir/parse_X",
        "external": True,
    },
    {
        "kind": "phone",
        "icon": "phone",
        "label": "شماره تماس",
        "value": "09392810391",
        "url": "tel:+989392810391",
        "external": False,
    },
    {
        "kind": "mail",
        "icon": "mail",
        "label": "ایمیل",
        "value": "parsexCo@gmail.com",
        "url": "mailto:parsexCo@gmail.com",
        "external": False,
    },
]

def get_team():
    team = []
    for m in ABOUT_TEAM:
        bio = m.get("bio") or []
        if isinstance(bio, str):
            bio = [bio]
        team.append({**m, "bio": bio})
    return team
class AboutView(TemplateView):
    template_name = "about.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["team"] = ABOUT_TEAM
        ctx["contacts"] = ABOUT_CONTACTS
        return ctx


class DigitalTwinView(TemplateView):
    """صفحه‌ی ارائه‌ی همزاد دیجیتال یادگیری (عمومی)."""

    template_name = "digital_twin.html"

    def get_context_data(self, **kwargs):
        from . import gamify as g

        ctx = super().get_context_data(**kwargs)
        fa = lambda n: str(n).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
        ctx["twin_config"] = {
            "decay": g.DECAY_PER_DAY,
            "strong": g.STRONG_THRESHOLD,
            "mid": g.MID_THRESHOLD,
            "prereq": g.PREREQ_THRESHOLD,
            "review_days": g.REVIEW_AFTER_DAYS,
            "decay_loss_percent": fa(round((1 - g.DECAY_PER_DAY) * 100)),
            "review_days_fa": fa(g.REVIEW_AFTER_DAYS),
            "strong_percent_fa": fa(round(g.STRONG_THRESHOLD * 100)),
            "mid_percent_fa": fa(round(g.MID_THRESHOLD * 100)),
            "prereq_percent_fa": fa(round(g.PREREQ_THRESHOLD * 100)),
        }
        return ctx


class BootcampListView(ListView):
    model = Bootcamp
    template_name = "bootcamp_list.html"
    context_object_name = "bootcamps"

    def get_queryset(self):
        return Bootcamp.objects.filter(is_active=True).prefetch_related("associations")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "دوره‌ها"
        return context


class BootcampDetailView(DetailView):
    model = Bootcamp
    template_name = "bootcamp_detail.html"
    context_object_name = "bootcamp"
    slug_field = "slug"
    slug_url_kwarg = "slug"

    def get_queryset(self):
        return Bootcamp.objects.filter(is_active=True).prefetch_related("associations")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        ref = self.request.GET.get("ref")
        if ref:
            self.request.session["ref_code"] = ref
        context["ref"] = ref or self.request.session.get("ref_code", "")

        student_id = self.request.session.get("auth_student_id")
        enrollment = None
        if student_id:
            enrollment = Enrollment.objects.filter(
                student_id=student_id,
                bootcamp=self.object,
            ).first()

        # is_enrolled فقط وقتی True که ثبت‌نام فعال باشه (پرداخت تأیید شده)
        context["is_enrolled"] = bool(enrollment and enrollment.is_active)

        # برای تشخیص حالت pending توی تمپلیت
        context["enrollment"] = enrollment
        context["is_pending"] = bool(enrollment and not enrollment.is_active)

        context["sessions"] = self.object.sessions.all()
        return context


class RegisterView(CreateView):
    model = Student
    form_class = StudentForm
    template_name = "register.html"

    def get_initial(self):
        initial = super().get_initial()
        next_url = self.request.GET.get("next") or self.request.session.get(
            "next_url", ""
        )
        if next_url:
            initial["next"] = next_url
        if phone := self.request.GET.get("phone"):
            initial["phone_number"] = phone
        if email := self.request.GET.get("email"):
            initial["email"] = email

        ref = self.request.GET.get("ref")
        if ref:
            self.request.session["ref_code"] = ref

        return initial

    def form_valid(self, form):
        response = super().form_valid(form)
        student = form.instance

        ref_code = self.request.session.get("ref_code")
        if ref_code:
            source = ReferralSource.objects.filter(code=ref_code).first()
            if source:
                student.referred_by = source
                student.save(update_fields=["referred_by"])

        # هر حساب دانشجویی نشست نقش انجمن را از دست می‌دهد.
        self.request.session.pop("association_id", None)
        self.request.session["account_role"] = "student"
        self.request.session["auth_student_id"] = student.pk
        self.request.session["student_name"] = student.name
        self.request.session["student_age"] = student.age
        self.request.session["student_phone"] = student.phone_number
        self.request.session["student_email"] = student.email or ""
        self.request.session["student_reshte"] = student.reshte
        self.request.session["student_school"] = student.school
        self.request.session["student_city"] = student.city
        self.request.session["student_moaref"] = student.moaref or ""

        messages.success(self.request, f"✅ خوش آمدی {student.name}!")

        return response

    def form_invalid(self, form):
        existing = getattr(form, "existing_student", None)
        if existing:
            # کاربر قبلاً ثبت‌نام کرده → ذخیره‌ی اطلاعات توی سشن
            self.request.session.pop("association_id", None)
            self.request.session["account_role"] = "student"
            self.request.session["auth_student_id"] = existing.pk
            self.request.session["student_name"] = existing.name
            self.request.session["student_age"] = existing.age
            self.request.session["student_phone"] = existing.phone_number
            self.request.session["student_email"] = existing.email or ""
            self.request.session["student_reshte"] = existing.reshte
            self.request.session["student_school"] = existing.school
            self.request.session["student_city"] = existing.city
            self.request.session["student_moaref"] = existing.moaref or ""

            messages.warning(
                self.request,
                f"⚠️ این شماره موبایل قبلاً برای {existing.name} ثبت شده است. "
                f"شما به پنل کاربری هدایت شدید.",
            )

            # اگه next داشتیم، ذخیره کن برای بعد از تأیید
            next_url = self.request.POST.get("next")
            if next_url:
                self.request.session["next_url"] = next_url

            return redirect("core:dashboard")

        messages.error(self.request, "خطا در ثبت‌نام! لطفاً اطلاعات را بررسی کنید.")
        return super().form_invalid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "ثبت‌نام"
        context["next"] = self.request.GET.get("next", "")
        return context

    def get_success_url(self):
        next_url = self.request.POST.get("next") or self.request.session.get("next_url")
        self.request.session.pop("next_url", None)
        return next_url or reverse("core:success")


class StudentsView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = Student
    template_name = "students.html"
    context_object_name = "students"
    paginate_by = 50

    def handle_no_permission(self):
        messages.error(self.request, "شما دسترسی به این صفحه ندارید!")
        return redirect("core:home")

    def test_func(self):
        return self.request.user.is_staff

    def get_queryset(self):
        qs = (
            Student.objects.prefetch_related(
                Prefetch(
                    "enrollments",
                    queryset=Enrollment.objects.select_related("bootcamp").order_by(
                        "-created_at"
                    ),
                )
            )
            .annotate(
                enrollments_total=Count("enrollments", distinct=True),
                certified_total=Count(
                    "enrollments",
                    filter=Q(enrollments__is_certified=True),
                    distinct=True,
                ),
            )
            .order_by("-created_at")
        )

        # ─── فیلتر بر اساس دوره ───
        bootcamp_slug = self.request.GET.get("bootcamp")
        if bootcamp_slug:
            qs = qs.filter(enrollments__bootcamp__slug=bootcamp_slug)

        # ─── جستجو ───
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(name__icontains=q)
                | Q(phone_number__icontains=q)
                | Q(national_code__icontains=q)
                | Q(email__icontains=q)
                | Q(city__icontains=q)
                | Q(school__icontains=q)
            )

        # ─── فیلتر با/بدون مدرک ───
        cert_filter = self.request.GET.get("cert")
        if cert_filter == "yes":
            qs = qs.filter(enrollments__is_certified=True).distinct()
        elif cert_filter == "no":
            qs = qs.exclude(enrollments__is_certified=True).distinct()

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        qs = self.get_queryset()

        # آمار کلی (روی همه‌ی دیتابیس، نه فقط فیلترشده)
        context["total_count"] = qs.count()
        context["certificate_count"] = Enrollment.objects.filter(
            is_certified=True
        ).count()
        context["enrollment_count"] = Enrollment.objects.count()
        context["bootcamps_all"] = Bootcamp.objects.filter(is_active=True).order_by(
            "order", "title"
        )
        context["title"] = "لیست دانش‌آموزان"

        # فیلترهای فعلی برای حفظ در pagination و UI
        context["current_bootcamp"] = self.request.GET.get("bootcamp", "")
        context["current_q"] = self.request.GET.get("q", "")
        context["current_cert"] = self.request.GET.get("cert", "")

        return context


# ==========================================================================
# پنل کاربری با ورود واقعی (شماره/ایمیل + رمز عبور)
# ==========================================================================
class CheckView(View):
    template_name = "check.html"

    def get(self, request):
        # ← جدید: ذخیره‌ی next توی سشن تا بعد از لاگین گم نشه
        next_url = request.GET.get("next")
        if next_url:
            request.session["next_url"] = next_url

        if request.GET.get("reset"):
            request.session.pop("pending_student_id", None)

        student_id = request.session.get("auth_student_id")
        if student_id:
            student = Student.objects.filter(pk=student_id).first()
            if student:
                # ← جدید: اگه لاگین بود و next داشتیم، برو همونجا
                next_url = request.session.pop("next_url", None)
                if next_url:
                    return redirect(next_url)
                return redirect("core:dashboard")
            request.session.pop("auth_student_id", None)

        form = CheckForm()
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "next": next_url or "",
            },
        )

    def post(self, request):
        # ← جدید: نگه‌داشتن next از فرم
        next_url = request.POST.get("next") or request.session.get("next_url", "")
        if next_url:
            request.session["next_url"] = next_url

        form = CheckForm(request.POST)
        context = {"form": form, "next": next_url}

        if form.is_valid():
            identifier = form.cleaned_data["identifier"].strip()
            is_phone = identifier.isdigit() and len(identifier) == 11

            try:
                if is_phone:
                    student = Student.objects.get(phone_number=identifier)
                else:
                    student = Student.objects.get(email=identifier)

                request.session["pending_student_id"] = student.pk

                if student.password:
                    return redirect("core:login_password")
                return redirect("core:set_password")

            except Student.DoesNotExist:
                # ← جدید: کاربر جدید → بفرست به ثبت‌نام با پیش‌پر کردن فیلد
                messages.info(
                    request, "به پارس ایکس خوش آمدید! لطفاً تکمیل ثبت‌نام کنید."
                )

                params = {}
                if is_phone:
                    params["phone"] = identifier
                else:
                    params["email"] = identifier
                if next_url:
                    params["next"] = next_url

                return redirect(f"{reverse('core:register')}?{urlencode(params)}")

        return render(request, self.template_name, context)


class EnrollView(View):

    def _attach_referral(self, request, enrollment, student):
        """منبع معرفی رو روی Enrollment و (اگه لازم بود) روی Student ست می‌کنه."""
        ref_code = request.session.pop("ref_code", None)
        if not ref_code:
            return

        source = ReferralSource.objects.filter(code=ref_code).first()
        if not source:
            return

        # روی Enrollment
        enrollment.referral_source = source
        enrollment.save(update_fields=["referral_source"])

        # روی Student (اگه قبلاً منبعی نداشته)
        if not student.referred_by:
            student.referred_by = source
            student.save(update_fields=["referred_by"])

    def get(self, request, slug):
        bootcamp = get_object_or_404(Bootcamp, slug=slug, is_active=True)

        # ذخیره‌ی ref توی سشن
        ref = request.GET.get("ref")
        if ref:
            request.session["ref_code"] = ref

        student_id = request.session.get("auth_student_id")
        if not student_id:
            return redirect(
                f"{reverse('core:check_view')}?next={request.get_full_path()}"
            )
        student = get_object_or_404(Student, pk=student_id)

        # اگه قبلاً Enrollment داره، همون رو چک کن
        existing = Enrollment.objects.filter(student=student, bootcamp=bootcamp).first()
        if existing:
            self._attach_referral(request, existing, student)
            if existing.is_active:
                messages.info(request, "قبلاً در این دوره ثبت‌نام کرده‌اید.")
                return redirect("core:bootcamp_panel", slug=slug)
            return redirect("core:registration_payment", slug=slug)

        with_cert = request.GET.get("cert") == "1"

        # ─── مسیر دوره‌ی پولی ───
        if bootcamp.price > 0:
            if not bootcamp.can_register:
                messages.warning(request, "ظرفیت این دوره تکمیل شده.")
                return redirect(bootcamp.get_absolute_url())

            enrollment = Enrollment.objects.create(
                student=student,
                bootcamp=bootcamp,
                with_certificate=with_cert,
                is_active=False,
            )
            self._attach_referral(request, enrollment, student)  # ← اینجا
            return redirect("core:registration_payment", slug=slug)

        # ─── مسیر دوره‌ی رایگان ───
        try:
            enrollment = enroll_student(student, bootcamp, with_certificate=with_cert)
            self._attach_referral(request, enrollment, student)  # ← اینجا
        except ValidationError as e:
            messages.warning(request, e.message)
            return redirect(bootcamp.get_absolute_url())

        if with_cert and bootcamp.certificate_fee > 0:
            return redirect("core:certificate_payment", slug=slug)
        return redirect("core:bootcamp_panel", slug=slug)


class PendingStudentMixin:
    """کمک‌کننده برای صفحات تعیین/ورود رمز عبور که به pending_student_id نیاز دارند."""

    def get_pending_student(self, request):
        student_id = request.session.get("pending_student_id")
        if not student_id:
            return None
        return Student.objects.filter(pk=student_id).first()


class SetPasswordView(PendingStudentMixin, View):
    """تعیین رمز عبور برای اولین بار (کاربرانی که قبل از این قابلیت ثبت‌نام کرده‌اند)."""

    template_name = "check_password.html"

    def get(self, request):
        student = self.get_pending_student(request)
        if not student:
            messages.warning(
                request, "ابتدا شماره موبایل یا ایمیل خود را در پنل کاربری وارد کنید."
            )
            return redirect("core:check_view")
        if student.password:
            return redirect("core:login_password")

        form = SetPasswordForm()
        return render(
            request,
            self.template_name,
            {"form": form, "mode": "set", "student": student},
        )

    def post(self, request):
        student = self.get_pending_student(request)
        if not student:
            messages.warning(
                request, "ابتدا شماره موبایل یا ایمیل خود را در پنل کاربری وارد کنید."
            )
            return redirect("core:check_view")

        form = SetPasswordForm(request.POST)
        if form.is_valid():
            student.password = make_password(form.cleaned_data["password1"])
            student.save(update_fields=["password"])

            request.session.pop("pending_student_id", None)
            request.session.pop("association_id", None)
            request.session["account_role"] = "student"
            request.session["auth_student_id"] = student.pk

            messages.success(
                request, "✅ رمز عبور شما با موفقیت تنظیم شد و وارد پنل شدید."
            )
            next_url = request.session.pop("next_url", None)
            return redirect(next_url or "core:dashboard")

        return render(
            request,
            self.template_name,
            {"form": form, "mode": "set", "student": student},
        )


class LoginPasswordView(PendingStudentMixin, View):
    """ورود با رمز عبور برای کاربرانی که قبلاً رمز تعیین کرده‌اند."""

    template_name = "check_password.html"

    def get(self, request):
        student = self.get_pending_student(request)
        if not student:
            messages.warning(
                request, "ابتدا شماره موبایل یا ایمیل خود را در پنل کاربری وارد کنید."
            )
            return redirect("core:check_view")
        if not student.password:
            return redirect("core:set_password")

        form = LoginPasswordForm()
        return render(
            request,
            self.template_name,
            {"form": form, "mode": "login", "student": student},
        )

    def post(self, request):
        student = self.get_pending_student(request)
        if not student:
            messages.warning(
                request, "ابتدا شماره موبایل یا ایمیل خود را در پنل کاربری وارد کنید."
            )
            return redirect("core:check_view")

        if not student.password:
            return redirect("core:set_password")

        form = LoginPasswordForm(request.POST)
        if form.is_valid():
            entered_password = form.cleaned_data["password"]
            if check_password(entered_password, student.password):
                request.session.pop("pending_student_id", None)
                request.session.pop("association_id", None)
                request.session["account_role"] = "student"
                request.session["auth_student_id"] = student.pk
                next_url = request.session.pop("next_url", None)
                return redirect(next_url or "core:dashboard")
            form.add_error("password", "رمز عبور اشتباه است.")

        return render(
            request,
            self.template_name,
            {"form": form, "mode": "login", "student": student},
        )


class LogoutView(View):
    def get(self, request):
        request.session.pop("auth_student_id", None)
        request.session.pop("pending_student_id", None)
        request.session.pop("account_role", None)
        messages.info(request, "از حساب کاربری خارج شدید.")
        return redirect("core:check_view")


class SuccessView(TemplateView):
    template_name = "success.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        request = self.request

        # ---- اطلاعات دانشجو از سشن ----
        context["name"] = request.session.get("student_name", "")
        context["age"] = request.session.get("student_age", "")
        context["phone"] = request.session.get("student_phone", "")
        context["reshte"] = request.session.get("student_reshte", "")
        context["school"] = request.session.get("student_school", "")
        context["city"] = request.session.get("student_city", "")
        context["moaref"] = request.session.get("student_moaref", "")

        # ---- دوره‌ای که همین حالا ثبت‌نام کرده ----
        enrolled_slug = request.session.get("enrolled_bootcamp")
        enrolled_bootcamp = None
        if enrolled_slug:
            enrolled_bootcamp = Bootcamp.objects.filter(slug=enrolled_slug).first()
        context["enrolled_bootcamp"] = enrolled_bootcamp

        # ---- لیست همه‌ی دوره‌های این دانشجو ----
        student_id = request.session.get("auth_student_id")
        all_bootcamps = []
        if student_id:
            all_bootcamps = list(
                Bootcamp.objects.filter(
                    enrollments__student_id=student_id,
                    is_active=True,
                ).distinct()
            )
        context["all_bootcamps"] = all_bootcamps
        context["bootcamps_count"] = len(all_bootcamps)

        # پاک‌کردن سشن دوره، تا رفرش صفحه دوباره نشونش نده
        request.session.pop("enrolled_bootcamp", None)

        return context


class StudentSessionRequiredMixin:
    """
    چک می‌کنه دانشجو لاگین کرده.
    - اگه لاگین نکرده → به صفحه‌ی ورود با ?next برمی‌گردونه
    - اگه لاگین کرده → request.student رو ست می‌کنه
    """

    def get_authenticated_student(self, request):
        """اگه کاربر لاگین باشه Student رو برمی‌گردونه، وگرنه None."""
        student_id = request.session.get("auth_student_id")
        if not student_id:
            return None
        student = Student.objects.filter(pk=student_id).first()
        if not student:
            request.session.pop("auth_student_id", None)
            return None
        return student

    def redirect_to_login(self, request):
        """ریدایرکت به صفحه‌ی ورود با ذخیره‌ی مسیر فعلی."""
        return redirect(f"{reverse('core:check_view')}?next={request.path}")

    def dispatch(self, request, *args, **kwargs):
        student = self.get_authenticated_student(request)
        if not student:
            return self.redirect_to_login(request)
        request.student = student
        return super().dispatch(request, *args, **kwargs)


class EnrolledStudentRequiredMixin(StudentSessionRequiredMixin):
    """
    چک می‌کنه دانشجو لاگین کرده و در دوره ثبت‌نام کرده.
    - اگه لاگین نکرده → صفحه‌ی ورود
    - اگه در دوره ثبت‌نام نکرده → صفحه‌ی دوره
    - اگه ثبت‌نام تأیید نشده و صفحه هم صفحه‌ی پرداخت نیست → صفحه‌ی پرداخت
    - وگرنه → request.bootcamp و request.enrollment رو ست می‌کنه
    """

    def dispatch(self, request, *args, **kwargs):
        # ─── مرحله ۱: چک لاگین ───
        student = self.get_authenticated_student(request)
        if not student:
            return self.redirect_to_login(request)
        request.student = student

        # ─── مرحله ۲: چک ثبت‌نام در دوره ───
        slug = kwargs.get("slug")
        if not slug:
            # این mixin فقط برای ویوهایی هست که slug دارن
            messages.error(request, "دوره‌ای انتخاب نشده است.")
            return redirect("core:bootcamp_list")

        bootcamp = get_object_or_404(Bootcamp, slug=slug, is_active=True)
        enrollment = Enrollment.objects.filter(
            student=student, bootcamp=bootcamp
        ).first()

        if not enrollment:
            messages.warning(request, "ابتدا در این دوره ثبت‌نام کنید.")
            return redirect(bootcamp.get_absolute_url())

        # ─── مرحله ۳: اگه پرداخت تأیید نشده → صفحه‌ی پرداخت ───
        current_url_name = (
            request.resolver_match.url_name if request.resolver_match else None
        )
        if not enrollment.is_active and current_url_name not in (
            "registration_payment",
            "registration_discount",
        ):
            messages.info(
                request, "برای دسترسی به دوره، ابتدا هزینه‌ی ثبت‌نام را پرداخت کنید."
            )
            return redirect("core:registration_payment", slug=slug)

        # ─── مرحله ۴: ست کردن روی request ───
        request.bootcamp = bootcamp
        request.enrollment = enrollment

        # حالا dispatch اصلی (View) رو صدا می‌زنیم؛
        # چون StudentSessionRequiredMixin.dispatch دوباره لاگین چک می‌کنه،
        # این بار مستقیم میریم به والدِ والد.
        return super(StudentSessionRequiredMixin, self).dispatch(
            request, *args, **kwargs
        )


DISCOUNT_ATTEMPTS_PER_MINUTE = 10


def _discount_throttled(student_id):
    """سقف تلاش برای وارد کردن کد تخفیف (جلوگیری از حدس‌زدن کدها)."""
    from django.core.cache import cache

    key = f"discount-try:{student_id}"
    cache.add(key, 0, 60)
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, 60)
        count = 1
    return count > DISCOUNT_ATTEMPTS_PER_MINUTE


MSG_DISCOUNT_THROTTLED = "تعداد تلاش‌ها زیاد است؛ یک دقیقه صبر کن و دوباره امتحان کن."


def _money_context(enrollment):
    bootcamp = enrollment.bootcamp
    cert = bootcamp.certificate_fee if enrollment.with_certificate else 0
    return {
        "price": bootcamp.price,
        "certificate_fee": cert,
        "total": discounts.registration_total(enrollment),
    }


class RegistrationPaymentView(EnrolledStudentRequiredMixin, View):
    template_name = "registration_payment.html"

    def _render(self, request, discount_code="", error=None):
        enrollment = request.enrollment
        ctx = {
            "bootcamp": request.bootcamp,
            "student": request.student,
            "enrollment": enrollment,
            "discount_code": discount_code,
            "apply_url": reverse(
                "core:registration_discount", args=[request.bootcamp.slug]
            ),
        }
        ctx.update(_money_context(enrollment))
        ctx["final"] = ctx["total"]
        if error:
            ctx["discount_error"] = error
        return render(request, self.template_name, ctx)

    def get(self, request, slug):
        enrollment = request.enrollment
        bootcamp = request.bootcamp

        # ثبت‌نام فعال → پنل
        if enrollment.is_active:
            messages.info(request, "ثبت‌نام شما قبلاً تأیید شده است.")
            return redirect("core:bootcamp_panel", slug=slug)

        # قبلاً کد فرستاده → برگرد به صفحه‌ی دوره
        if enrollment.registration_payment_submitted:
            messages.info(
                request, "درخواست پرداخت شما قبلاً ثبت شده و در انتظار تأیید است."
            )
            return redirect(bootcamp.get_absolute_url())

        return self._render(request)

    def post(self, request, slug):
        enrollment = request.enrollment
        bootcamp = request.bootcamp

        # گارد: قبلاً فرستاده
        if enrollment.registration_payment_submitted:
            messages.warning(
                request, "کد پیگیری قبلاً ثبت شده. منتظر تأیید پشتیبانی باشید."
            )
            return redirect(bootcamp.get_absolute_url())

        # گارد: قبلاً تأیید شده
        if enrollment.is_active:
            return redirect("core:bootcamp_panel", slug=slug)

        tracking = request.POST.get("tracking_code", "").strip()
        code_raw = request.POST.get("discount_code", "").strip()

        # ─── مبلغ نهایی (با پیش‌نمایش بدون قفل) ───
        total = discounts.registration_total(enrollment)
        final = total
        if code_raw:
            if _discount_throttled(request.student.pk):
                return self._render(request, code_raw, MSG_DISCOUNT_THROTTLED)
            try:
                final = discounts.quote(code_raw, enrollment)["final"]
            except discounts.DiscountError as e:
                return self._render(request, code_raw, str(e))

        if final > 0 and len(tracking) < 4:
            messages.error(request, "کد پیگیری معتبر وارد کنید.")
            return self._render(request, code_raw)

        # ─── ذخیره (استفاده از کد با قفل؛ اگر در این فاصله پر شد، خطا) ───
        try:
            with transaction.atomic():
                result = None
                if code_raw:
                    result = discounts.redeem(code_raw, enrollment)
                    final = result["final"]
                else:
                    DiscountRedemption.objects.filter(enrollment=enrollment).delete()
                    final = total

                enrollment.registration_amount_due = final
                enrollment.certificate_in_registration = (
                    enrollment.with_certificate and bootcamp.certificate_fee > 0
                )
                enrollment.registration_payment_submitted = True
                if final > 0:
                    enrollment.registration_tracking_code = tracking
                    fields = ["registration_tracking_code"]
                else:
                    # تخفیف ۱۰۰٪: چیزی برای پرداخت نیست → همین‌جا فعال می‌شود
                    enrollment.registration_tracking_code = (
                        f'DISCOUNT-{result["code"]}' if result else "DISCOUNT-FREE"
                    )
                    fields = ["registration_tracking_code"]
                    locked = Bootcamp.objects.select_for_update().get(pk=bootcamp.pk)
                    if (
                        locked.remaining_capacity is not None
                        and locked.remaining_capacity <= 0
                    ):
                        raise discounts.DiscountError("ظرفیت این دوره تکمیل شده است.")
                    enrollment.is_active = True
                    enrollment.registration_paid_at = timezone.now()
                    fields += ["is_active", "registration_paid_at"]
                    if locked.remaining_capacity is not None:
                        locked.remaining_capacity -= 1
                        locked.save(update_fields=["remaining_capacity"])
                enrollment.save(
                    update_fields=fields
                    + [
                        "registration_amount_due",
                        "certificate_in_registration",
                        "registration_payment_submitted",
                    ]
                )
        except discounts.DiscountError as e:
            return self._render(request, code_raw, str(e))

        if enrollment.is_active:
            messages.success(request, "✅ ثبت‌نام شما با کد تخفیف فعال شد.")
            return redirect("core:bootcamp_panel", slug=slug)
        messages.success(
            request,
            "✅ درخواست پرداخت ثبت شد. پس از تأیید پشتیبانی، ثبت‌نام فعال می‌شود.",
        )
        return redirect(bootcamp.get_absolute_url())


class RegistrationDiscountView(EnrolledStudentRequiredMixin, View):
    """پیش‌نمایش کد تخفیف (JSON) برای دکمه‌ی «اعمال» در صفحه‌ی پرداخت. چیزی ثبت نمی‌کند."""

    stage = discounts.STAGE_REGISTRATION

    def post(self, request, slug):
        from django.http import JsonResponse
        from .templatetags.persian import price_fa

        enrollment = request.enrollment
        if self.stage == discounts.STAGE_REGISTRATION:
            settled = enrollment.is_active or enrollment.registration_payment_submitted
        else:
            settled = (
                enrollment.certificate_in_registration
                or enrollment.is_certified
                or PaymentRequest.objects.filter(enrollment=enrollment).exists()
            )
        if settled:
            return JsonResponse(
                {"ok": False, "message": "این پرداخت دیگر قابل ویرایش نیست."},
                status=409,
            )
        if _discount_throttled(request.student.pk):
            return JsonResponse(
                {"ok": False, "message": MSG_DISCOUNT_THROTTLED}, status=429
            )
        try:
            q = discounts.quote(
                request.POST.get("discount_code", ""), enrollment, self.stage
            )
        except discounts.DiscountError as e:
            return JsonResponse({"ok": False, "message": str(e)}, status=400)
        return JsonResponse(
            {
                "ok": True,
                "code": q["code"],
                "total": q["total"],
                "discount": q["discount"],
                "final": q["final"],
                "total_display": price_fa(q["total"]),
                "discount_display": price_fa(q["discount"]),
                "final_display": price_fa(q["final"]),
                "message": (
                    "کد تخفیف اعمال شد."
                    if q["final"]
                    else "کد تخفیف اعمال شد؛ مبلغی برای پرداخت نمانده است."
                ),
            }
        )


class CertificateDiscountView(RegistrationDiscountView):
    """همان پیش‌نمایش، برای مرحله‌ی پرداخت مدرک."""

    stage = discounts.STAGE_CERTIFICATE


class StudentDashboardView(StudentSessionRequiredMixin, TemplateView):
    template_name = "student_dashboard.html"

    @staticmethod
    def _game_level(student, enrollments):
        """سطح سراسری؛ فقط اگر دانشجو در دوره‌ی گیمیفای‌شده‌ای ثبت‌نام فعال دارد."""
        from . import gamify

        if not any(e.is_active and e.bootcamp.is_gamified for e in enrollments):
            return None
        return gamify.student_level(student.pk)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        student = self.request.student
        enrollments = Enrollment.objects.filter(student=student).select_related(
            "bootcamp"
        )
        context.update(
            {
                "student": student,
                "enrollments": enrollments,
                "enrollments_count": enrollments.count(),
                "game_level": self._game_level(student, enrollments),
                "webinar_registrations": (
                    student.webinar_registrations.exclude(status="cancelled")
                    .select_related("webinar")
                    .order_by("-webinar__starts_at")
                ),
                "title": "پنل کاربری",
            }
        )
        return context


class BootcampPanelView(EnrolledStudentRequiredMixin, TemplateView):
    template_name = "bootcamp_panel.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        bootcamp = self.request.bootcamp
        enrollment = self.request.enrollment
        sessions = list(bootcamp.sessions.all())
        if bootcamp.is_gamified:
            from . import gamify as g

            for session in sessions:
                blocked_by = g.first_incomplete_prerequisite_session(
                    enrollment, session
                )
                session.can_access = blocked_by is None
                session.locked_by_number = blocked_by.number if blocked_by else None
        else:
            for session in sessions:
                session.can_access = True
                session.locked_by_number = None

        total = len(sessions)
        passed = enrollment.passed_sessions_count

        context.update(
            {
                "bootcamp": bootcamp,
                "enrollment": enrollment,
                "sessions": sessions,
                "total_sessions": total,
                "progress_percent": int(passed / total * 100) if total else 0,
                "title": bootcamp.title,
                "cert_state": enrollment.certificate_state,
            }
        )
        return context


class SessionDetailView(EnrolledStudentRequiredMixin, TemplateView):
    template_name = "session_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        bootcamp = self.request.bootcamp
        number = self.kwargs.get("number")
        session = get_object_or_404(Session, bootcamp=bootcamp, number=number)

        bounds = bootcamp.sessions.aggregate(
            first=Min("number"),
            last=Max("number"),
        )
        next_session_locked = False
        if bootcamp.is_gamified:
            from . import gamify as g

            next_session_locked = not g.session_stages_completed(
                self.request.enrollment, session
            )

        context.update(
            {
                "session": session,
                "bootcamp": bootcamp,
                "total_sessions": bootcamp.sessions.count(),
                "first_session_number": bounds["first"] or 0,
                "last_session_number": bounds["last"] or 0,
                "next_session_locked": next_session_locked,
                "title": session.title,
            }
        )
        return context


def _save_certificate_identity(enrollment, student, form):
    """
    نام فارسیِ واردشده روی «ثبت‌نام» ذخیره می‌شود (نام پروفایل دست نمی‌خورد).
    کد ملی از پروفایل می‌آید؛ فقط اگر پروفایل نداشت و کاربر وارد کرد، روی پروفایل ذخیره می‌شود.
    """
    enrollment.certificate_name = form.cleaned_data["name"]
    enrollment.save(update_fields=["certificate_name"])
    if not form.profile_code:
        student.national_code = form.cleaned_data["national_code"]
        student.save(update_fields=["national_code"])


class CertificateView(EnrolledStudentRequiredMixin, View):
    template_name = "certificate.html"

    def _build_context(self, request, form=None, en_form=None):
        enrollment = request.enrollment
        student = request.student
        bootcamp = request.bootcamp
        fee = bootcamp.certificate_fee
        payment = PaymentRequest.objects.filter(enrollment=enrollment).first()

        base = {
            "student": student,
            "bootcamp": bootcamp,
            "enrollment": enrollment,
            "fee": fee,
            "cert_state": enrollment.certificate_state,
            "profile_code": (
                student.national_code
                if (student.national_code or "").isdigit()
                and len(student.national_code) == 10
                else ""
            ),
        }

        # حالت ۱: مدرک آمادهی دانلود
        if enrollment.is_certified and enrollment.certificate_file:
            base.update(
                {
                    "mode": "download",
                    "certificate_url": reverse(
                        "core:certificate_image", args=[bootcamp.slug, "fa"]
                    ),
                    "certificate_en_url": (
                        reverse("core:certificate_image", args=[bootcamp.slug, "en"])
                        if enrollment.certificate_file_en
                        else ""
                    ),
                    "en_available": bool(certificates_en.english_title(bootcamp)),
                    "en_form": en_form or EnglishCertificateForm(),
                }
            )
            return base

        if (
            enrollment.is_certified
            and not enrollment.certificate_file
            and not enrollment.is_completed
        ):
            # پرداخت مدرک تأیید شده، ولی هنوز همه‌ی جلسات برگزار نشده
            base.update({"mode": "not_ready", "payment_verified": True})
            return base

        if enrollment.is_certified and not enrollment.certificate_file:
            if form is None:
                form = CertificateForm(profile_code=student.national_code)
            base.update(
                {
                    "mode": "form",
                    "form": form,
                    "needs_payment": False,
                    "already_paid": True,
                }
            )
            return base

        # حالت ۲: در انتظار تأیید پرداخت
        if fee > 0 and payment:
            base.update({"mode": "pending", "payment": payment})
            return base

        # حالت ۲b: مدرک پولی و هنوز پرداخت نشده. پرداخت در هر زمان (حتی قبل از پایان دوره) باز است،
        # فقط وقتی ثبت‌نام دوره بسته شده نمی‌شود پرداخت کرد.
        if fee > 0 and not enrollment.certificate_paid:
            base.update(
                {"mode": "unpaid" if bootcamp.is_registration_open else "pay_closed"}
            )
            return base

        # حالت ۳: هنوز دوره تموم نشده
        if not enrollment.is_completed:
            base.update({"mode": "not_ready"})
            return base

        # حالت ۵: رایگان → فرم نام + کد ملی
        if form is None:
            form = CertificateForm(profile_code=student.national_code)
        base.update(
            {
                "mode": "form",
                "form": form,
                "already_paid": enrollment.certificate_in_registration,
            }
        )
        return base

    def get(self, request, slug):
        enrollment = request.enrollment
        bootcamp = request.bootcamp
        fee = bootcamp.certificate_fee
        payment = PaymentRequest.objects.filter(enrollment=enrollment).exists()

        # اگه پولی و کاربر با مدرک ثبتنام کرده و پرداخت ثبت نشده → برو صفحهی پرداخت
        if (
            fee > 0
            and enrollment.with_certificate
            and not payment
            and not enrollment.is_certified
            and not enrollment.certificate_in_registration
            and bootcamp.is_registration_open
        ):
            return redirect("core:certificate_payment", slug=slug)

        return render(request, self.template_name, self._build_context(request))

    def post(self, request, slug):
        enrollment = request.enrollment
        student = request.student
        bootcamp = request.bootcamp
        fee = bootcamp.certificate_fee

        if enrollment.is_certified and enrollment.certificate_file:
            messages.error(request, "❌ مدرک این دوره قبلاً صادر شده است.")
            return redirect("core:certificate", slug=slug)

        # ─── گارد: اگه پولی و پرداخت تأیید نشده، مدرک صادر نکن ───
        if fee > 0 and not (
            enrollment.is_certified or enrollment.certificate_in_registration
        ):
            messages.error(
                request, "برای صدور این مدرک، ابتدا هزینه را پرداخت و تأیید کنید."
            )
            return redirect("core:certificate", slug=slug)

        # ─── فقط مدرک رایگان ───
        form = CertificateForm(request.POST, profile_code=student.national_code)
        if not form.is_valid():
            return render(
                request, self.template_name, self._build_context(request, form=form)
            )

        _save_certificate_identity(enrollment, student, form)

        if not enrollment.is_completed:
            messages.error(
                request,
                f"هنوز همه‌ی جلسات دوره برگزار نشده ({enrollment.passed_sessions_count} از "
                f"{bootcamp.sessions.count()}). مدرک بعد از برگزاری آخرین جلسه قابل صدور است.",
            )
            return redirect("core:certificate", slug=slug)

        try:
            cert_content = generate_certificate_for_student(enrollment)
            enrollment.certificate_file.save(
                cert_content.name, cert_content, save=False
            )
            enrollment.is_certified = True
            enrollment.certificate_issued_at = timezone.now()
            enrollment.with_certificate = True
            enrollment.save(
                update_fields=[
                    "certificate_file",
                    "is_certified",
                    "certificate_issued_at",
                    "with_certificate",
                ]
            )
            messages.success(request, "✅ مدرک شما با موفقیت صادر شد.")
        except Exception as e:
            messages.error(request, f"خطا در ساخت مدرک: {e}")

        return redirect("core:certificate", slug=slug)


class CertificateImageView(EnrolledStudentRequiredMixin, View):
    """
    تصویر مدرک با «تاریخ همین لحظه» (پویا).
    فایل ذخیره‌شده دست نمی‌خورد؛ هر بار که کاربر مدرک را می‌بیند، دانلود یا چاپ می‌کند،
    تاریخ بالا-چپ با تاریخ امروز بازنویسی می‌شود. ?download=1 → دانلود.
    """

    def get(self, request, slug, lang):
        enrollment = request.enrollment
        if lang == "en":
            stored = enrollment.certificate_file_en
            erase = not request.bootcamp.certificate_template_en
        elif lang == "fa":
            stored = enrollment.certificate_file
            erase = True
        else:
            raise Http404
        if not (enrollment.is_certified and stored):
            raise Http404
        try:
            data = certificate_dates.render_with_current_date(stored, lang, erase=erase)
        except (FileNotFoundError, OSError):
            raise Http404
        resp = HttpResponse(data, content_type="image/jpeg")
        resp["Cache-Control"] = "private, no-store, max-age=0"
        if request.GET.get("download"):
            resp["Content-Disposition"] = (
                f'attachment; filename="certificate-{lang}-{slug}.webp"'
            )
        return resp


class CertificateEnglishView(CertificateView):
    """صدور مدرک انگلیسی (بعد از صدور مدرک فارسی)."""

    def get(self, request, slug):
        return redirect("core:certificate", slug=slug)

    def post(self, request, slug):
        enrollment = request.enrollment
        if not (enrollment.is_certified and enrollment.certificate_file):
            messages.error(request, "ابتدا باید مدرک فارسی صادر شود.")
            return redirect("core:certificate", slug=slug)
        if not certificates_en.english_title(request.bootcamp):
            messages.error(
                request,
                "عنوان انگلیسی این دوره هنوز ثبت نشده؛ با پشتیبانی تماس بگیرید.",
            )
            return redirect("core:certificate", slug=slug)
        if enrollment.certificate_file_en:
            messages.error(request, "مدرک انگلیسی قبلاً صادر شده است.")
            return redirect("core:certificate", slug=slug)

        form = EnglishCertificateForm(request.POST)
        if not form.is_valid():
            ctx = self._build_context(request, en_form=form)
            ctx["open_en"] = True
            return render(request, self.template_name, ctx)
        try:
            certificates_en.issue_english_certificate(
                enrollment, form.cleaned_data["name_en"]
            )
            messages.success(request, "✅ مدرک انگلیسی شما صادر شد.")
        except Exception as e:
            messages.error(request, f"خطا در ساخت مدرک انگلیسی: {e}")
        return redirect(reverse("core:certificate", args=[slug]) + "?lang=en")


MSG_CERT_PAYMENT_CLOSED = (
    "ثبت‌نام این دوره بسته شده و امکان پرداخت هزینه‌ی مدرک دیگر وجود ندارد."
)


class CertificatePaymentView(EnrolledStudentRequiredMixin, View):
    """صفحهی جدا برای پرداخت هزینهی مدرک + ثبت اطلاعات چاپ روی مدرک (با کد تخفیف)."""

    template_name = "certificate_payment.html"

    def _render(self, request, form, discount_code="", error=None):
        enrollment = request.enrollment
        fee = request.bootcamp.certificate_fee
        ctx = {
            "form": form,
            "student": request.student,
            "bootcamp": request.bootcamp,
            "enrollment": enrollment,
            "fee": fee,
            "final": fee,
            "discount_code": discount_code,
            "apply_url": reverse(
                "core:certificate_discount", args=[request.bootcamp.slug]
            ),
        }
        if error:
            ctx["discount_error"] = error
        return render(request, self.template_name, ctx)

    def get(self, request, slug):
        enrollment = request.enrollment
        student = request.student

        # اگه مدرک صادر شده، برو صفحهی مدرک
        if enrollment.is_certified and enrollment.certificate_file:
            return redirect("core:certificate", slug=slug)

        # اگه پرداخت قبلاً ثبت شده (یا همراه ثبت‌نام / با تخفیف کامل تسویه شده)، برو صفحهی مدرک
        if (
            enrollment.certificate_in_registration
            or PaymentRequest.objects.filter(enrollment=enrollment).exists()
        ):
            return redirect("core:certificate", slug=slug)

        # پرداخت مدرک تا پایان دوره باز است؛ فقط وقتی ثبت‌نام دوره بسته شده، بسته می‌شود
        if not request.bootcamp.is_registration_open:
            messages.warning(request, MSG_CERT_PAYMENT_CLOSED)
            return redirect("core:bootcamp_panel", slug=slug)

        return self._render(request, None)

    def post(self, request, slug):
        enrollment = request.enrollment
        student = request.student

        if enrollment.certificate_in_registration:
            return redirect("core:certificate", slug=slug)

        if not request.bootcamp.is_registration_open:
            messages.warning(request, MSG_CERT_PAYMENT_CLOSED)
            return redirect("core:bootcamp_panel", slug=slug)

        # نام و کد ملی اینجا گرفته نمی‌شود؛ بعد از تأیید پرداخت، در صفحه‌ی مدرک وارد می‌شود.
        form = None
        tracking = request.POST.get("tracking_code", "").strip()
        code_raw = request.POST.get("discount_code", "").strip()

        # ─── مبلغ نهایی (پیش‌نمایش بدون قفل) ───
        fee = request.bootcamp.certificate_fee
        final = fee
        if code_raw:
            if _discount_throttled(student.pk):
                return self._render(request, form, code_raw, MSG_DISCOUNT_THROTTLED)
            try:
                final = discounts.quote(
                    code_raw, enrollment, discounts.STAGE_CERTIFICATE
                )["final"]
            except discounts.DiscountError as e:
                return self._render(request, form, code_raw, str(e))

        if final > 0 and not tracking:
            messages.error(request, "کد پیگیری پرداخت را وارد کنید.")
            return self._render(request, form, code_raw)

        # ─── ذخیره ───
        try:
            with transaction.atomic():
                if code_raw:
                    final = discounts.redeem(
                        code_raw, enrollment, discounts.STAGE_CERTIFICATE
                    )["final"]
                else:
                    DiscountRedemption.objects.filter(enrollment=enrollment).delete()
                    final = fee

                if final > 0:
                    PaymentRequest.objects.update_or_create(
                        enrollment=enrollment,
                        defaults={"tracking_code": tracking, "amount_due": final},
                    )
                else:
                    # تخفیف کامل: چیزی برای پرداخت نیست؛ مدرک بدون پرداخت تسویه می‌شود
                    enrollment.with_certificate = True
                    enrollment.certificate_in_registration = True
                    enrollment.save(
                        update_fields=[
                            "with_certificate",
                            "certificate_in_registration",
                        ]
                    )
        except discounts.DiscountError as e:
            return self._render(request, form, code_raw, str(e))

        if final > 0:
            messages.success(
                request,
                "✅ درخواست پرداخت شما ثبت شد. پس از تأیید توسط پشتیبانی، مدرک صادر میشود.",
            )
        else:
            messages.success(
                request,
                "✅ کد تخفیف اعمال شد و مبلغی برای پرداخت نمانده. مدرک پس از پایان دوره قابل دریافت است.",
            )
        return redirect("core:certificate", slug=slug)


class ProfileEditView(StudentSessionRequiredMixin, View):
    template_name = "profile_edit.html"

    def get(self, request):
        form = StudentProfileForm(instance=request.student)
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "student": request.student,
                "title": "ویرایش پروفایل",
            },
        )

    def post(self, request):
        form = StudentProfileForm(request.POST, instance=request.student)
        if form.is_valid():
            form.save()
            # آپدیت سشن‌ها برای هماهنگی
            request.session["student_name"] = request.student.name
            request.session["student_age"] = request.student.age
            request.session["student_email"] = request.student.email or ""
            request.session["student_reshte"] = request.student.reshte
            request.session["student_school"] = request.student.school
            request.session["student_city"] = request.student.city
            request.session["student_moaref"] = request.student.moaref or ""

            messages.success(request, "✅ اطلاعات پروفایل با موفقیت به‌روزرسانی شد.")
            return redirect("core:dashboard")

        messages.error(request, "لطفاً خطاهای فرم را برطرف کنید.")
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "student": request.student,
                "title": "ویرایش پروفایل",
            },
        )


@login_required(login_url="/admins/admin")
def admin_dashboard(request):
    # ========== آمار ==========
    total_students = Student.objects.count()
    active_students = Student.objects.filter(national_code__isnull=False).count() + 150
    has_signature = Signature.objects.exists()

    # ========== پردازش آپلود امضا ==========
    if request.method == "POST" and request.FILES.get("signature_image"):
        sig, created = Signature.objects.get_or_create(user=request.user)
        sig.image = request.FILES["signature_image"]
        sig.save()
        messages.success(request, "✅ امضا با موفقیت آپلود شد")
        return redirect("core:admin_dashboard")

    # ========== ساخت پیشنمایش (فقط روی قالب خالی) ==========
    preview_image_url = None
    signature = Signature.objects.first()

    if signature:
        try:
            preview_image_url = preview_signature_on_template(
                signature.image.path, "static/img/certificate_template.webp"
            )
        except Exception as e:
            import traceback

            error_detail = traceback.format_exc()
            print(f"خطای پیشنمایش: {error_detail}")
            messages.error(request, f"خطا در ساخت پیشنمایش: {e}")

    context = {
        "total_students": total_students,
        "active_students": active_students,
        "has_signature": has_signature,
        "signature": signature,
        "preview_image_url": preview_image_url,
    }
    return render(request, "admin_dashboard.html", context)


def payment_request_view(request):
    student_id = request.session.get("auth_student_id")
    if not student_id:
        messages.error(request, "لطفاً ابتدا وارد سیستم شوید")
        return redirect("core:check")

    try:
        student = Student.objects.get(pk=student_id)
    except Student.DoesNotExist:
        request.session.pop("auth_student_id", None)
        messages.error(request, "کاربر یافت نشد")
        return redirect("core:check")

    # اگر قبلاً تایید شده
    if student.is_certified:
        messages.info(
            request, "شما قبلاً پرداخت خود را ثبت کرده‌اید و مدرک شما فعال است."
        )
        return redirect("core:certificate")

    # اگر قبلاً درخواست داده ولی هنوز تایید نشده
    if hasattr(student, "payment_request"):
        messages.warning(request, "درخواست شما قبلاً ثبت شده و در انتظار تأیید است.")
        return redirect("core:certificate")

    if request.method == "POST":
        form = PaymentForm(request.POST)

        if form.is_valid():
            payment = form.save(commit=False)
            payment.student = student
            payment.save()
            messages.success(
                request,
                "✅ درخواست شما ثبت شد. پس از تأیید واحد حسابداری، مدرک شما فعال می‌شود.",
            )
            return redirect("core:certificate")
    else:
        form = PaymentForm()

    return render(request, "payment.html", {"form": form, "student": student})


class CertificateVerifyView(TemplateView):
    template_name = "certificate_verify.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "استعلام مدرک"
        return context

    def post(self, request):
        code = request.POST.get("tracking_code", "").strip()

        # پاک کردن کاراکترهای غیرعددی + تبدیل اعداد فارسی
        code = code.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
        code = "".join(ch for ch in code if ch.isdigit())

        context = {
            "title": "استعلام مدرک",
            "query": request.POST.get("tracking_code", ""),
        }

        # ─── اعتبارسنجی ورودی ───
        if not code:
            context["error"] = "کد رهگیری را وارد کنید."
            return render(request, self.template_name, context)

        if len(code) != 7:
            context["error"] = "کد رهگیری باید ۷ رقم باشد."
            return render(request, self.template_name, context)

        # ─── جستجو ───
        enrollment = (
            Enrollment.objects.select_related("student", "bootcamp")
            .filter(tracking_code=code, is_certified=True)
            .first()
        )

        if not enrollment:
            from .models import WebinarRegistration

            wreg = (
                WebinarRegistration.objects.select_related("student", "webinar")
                .filter(
                    certificate_tracking_code=code, certificate_issued_at__isnull=False
                )
                .first()
            )
            if wreg:
                context["webinar_reg"] = wreg
                return render(request, self.template_name, context)
            context["not_found"] = True
            return render(request, self.template_name, context)

        context["enrollment"] = enrollment
        context["student"] = enrollment.student
        context["bootcamp"] = enrollment.bootcamp
        return render(request, self.template_name, context)


@staff_member_required
def export_excel(request):
    """خروجی اکسل از همه‌ی ثبت‌نام‌ها (per Enrollment)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    enrollments = Enrollment.objects.select_related(
        "student", "bootcamp", "student__referred_by"
    ).order_by("-created_at")

    wb = Workbook()
    ws = wb.active
    ws.title = "ثبت‌نام‌ها"

    # استایل‌ها
    header_font = Font(name="Bidad", size=12, bold=True, color="FFFFFF")
    header_fill = PatternFill(
        start_color="4CAF50", end_color="4CAF50", fill_type="solid"
    )
    header_align = Alignment(horizontal="center", vertical="center")
    cell_font = Font(name="Bidad", size=11)
    cell_align = Alignment(horizontal="center", vertical="center")
    border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    headers = [
        "ردیف",
        "نام و نام خانوادگی",
        "سن",
        "شماره تلفن",
        "کدملی",
        "ایمیل",
        "دوره",
        "با مدرک",
        "مدرک صادر شده",
        "رشته تحصیلی",
        "مدرسه",
        "شهر",
        "معرف",
        "کد معرف",
        "تاریخ ثبت",
    ]

    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = border

    for row, e in enumerate(enrollments, 2):
        s = e.student
        ref_code = s.referred_by.code if s.referred_by else ""
        created_local = timezone.localtime(e.created_at)

        values = [
            row - 1,
            s.name,
            s.age,
            s.phone_number,
            s.national_code or "",
            s.email or "",
            e.bootcamp.slug,
            "بله" if e.with_certificate else "خیر",
            "بله" if e.is_certified else "خیر",
            s.reshte,
            s.school,
            s.city,
            s.moaref or "",
            ref_code,
            created_local.strftime("%Y/%m/%d %H:%M"),
        ]

        for c, val in enumerate(values, 1):
            cell = ws.cell(row=row, column=c, value=val)
            cell.font = cell_font
            cell.alignment = cell_align
            cell.border = border

    # عرض ستون‌ها
    widths = {
        "A": 8,
        "B": 25,
        "C": 8,
        "D": 16,
        "E": 14,
        "F": 22,
        "G": 18,
        "H": 10,
        "I": 14,
        "J": 22,
        "K": 22,
        "L": 14,
        "M": 18,
        "N": 14,
        "O": 20,
    }
    for c, w in widths.items():
        ws.column_dimensions[c].width = w
    ws.row_dimensions[1].height = 30

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = (
        f'attachment; filename=enrollments_{datetime.now().strftime("%Y%m%d_%H%M")}.xlsx'
    )
    wb.save(response)
    return response


# ═══════════════════════════════════════════════════════
#  توابع کمکی پارس
# ═══════════════════════════════════════════════════════

HEADER_MAP = [
    ("name", ["نام و نام خانوادگی", "نام و نام", "نام"]),
    ("age", ["سن"]),
    ("phone", ["شماره تلفن", "شماره موبایل", "موبایل", "تلفن"]),
    ("email", ["ایمیل", "email"]),
    ("national_code", ["کدملی", "کد ملی"]),
    ("is_certified", ["is_certified", "مدرک صادر", "گواهی"]),
    ("reshte", ["رشته"]),
    ("school", ["دانشگاه/مدرسه", "مدرسه", "دانشگاه"]),
    ("city", ["شهر"]),
    ("moaref", ["نحوه آشنایی", "معرف"]),
    ("created_at", ["تاریخ ثبت", "تاریخ"]),
    ("bootcamp", ["slug دوره", "دوره", "bootcamp"]),
    ("with_certificate", ["با مدرک"]),
    ("referral_code", ["کد معرف", "referral"]),
]


def _detect_columns(headers):
    col = {}
    for idx, raw in enumerate(headers):
        h = str(raw).strip() if raw else ""
        if not h:
            continue
        h_lower = h.lower()
        for key, patterns in HEADER_MAP:
            if key in col:
                continue
            for p in patterns:
                if p.lower() in h_lower:
                    if key == "moaref" and "کد" in h:
                        continue
                    if key == "is_certified" and "با" in h:
                        continue
                    col[key] = idx
                    break
    return col


def _norm_phone(raw):
    if raw is None:
        return None
    s = str(raw).strip().replace(" ", "").replace("-", "").replace("+98", "0")
    s = s.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    if s.endswith(".0"):
        s = s[:-2]
    if s and not s.startswith("0") and len(s) == 10:
        s = "0" + s
    if len(s) != 11 or not s.startswith("09"):
        return None
    return s


def _parse_int(raw, default=1, lo=1, hi=120):
    try:
        n = int(float(raw))
        return n if lo <= n <= hi else default
    except (ValueError, TypeError):
        return default


def _parse_date(raw):
    if not raw:
        return None
    if isinstance(raw, datetime):
        return raw
    s = str(raw).strip()
    for fmt in ("%Y/%m/%d %H:%M", "%Y-%m-%d %H:%M", "%Y/%m/%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _to_bool(raw):
    if raw is None:
        return False
    return str(raw).strip().lower() in ("true", "1", "بله", "بلی", "yes", "دارد")


# ═══════════════════════════════════════════════════════
#  ویو اصلی
# ═══════════════════════════════════════════════════════


@staff_member_required
def import_excel(request):
    if request.method != "POST":
        return render(request, "import_excel.html", {"form": ExcelUploadForm()})

    form = ExcelUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, "❌ فرمت فایل صحیح نیست!")
        return render(request, "import_excel.html", {"form": form})

    excel_file = request.FILES["excel_file"]
    if not excel_file.name.endswith((".xlsx", ".xls")):
        messages.error(request, "❌ فرمت فایل باید .xlsx یا .xls باشد!")
        return redirect("core:import_excel")

    try:
        wb = openpyxl.load_workbook(excel_file, data_only=True, read_only=True)
        ws = wb.active

        headers = [cell.value for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        col = _detect_columns(headers)

        if "name" not in col or "phone" not in col:
            messages.error(request, "❌ ستون‌های «نام» و «شماره تلفن» ضروری هستند!")
            return redirect("core:import_excel")

        is_legacy = "bootcamp" not in col
        default_bootcamp = None
        if is_legacy:
            default_bootcamp = Bootcamp.objects.filter(slug="python-basic").first()
            if not default_bootcamp:
                messages.error(request, '❌ بوت‌کمپ "python-basic" پیدا نشد.')
                return redirect("core:import_excel")

        # ═══════════════════════════════════════════════════
        #  مرحله ۱ — پارس همه ردیف‌ها در حافظه
        # ═══════════════════════════════════════════════════
        parsed = []
        errors = []
        seen_phones = {}

        def gv(row, key):
            if key not in col:
                return None
            i = col[key]
            if i >= len(row):
                return None
            v = row[i]
            if v is None:
                return None
            return str(v).strip() if isinstance(v, str) else v

        for ridx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not row or not any(row):
                continue
            try:
                name = str(gv(row, "name") or "").strip()
                if not name:
                    errors.append(f"ردیف {ridx}: نام خالی")
                    continue

                phone = _norm_phone(gv(row, "phone"))
                if not phone:
                    errors.append(f'ردیف {ridx}: شماره «{gv(row, "phone")}» نامعتبر')
                    continue

                if phone in seen_phones:
                    errors.append(
                        f"ردیف {ridx}: شماره {phone} تکراری در فایل (ردیف {seen_phones[phone]})"
                    )
                    continue
                seen_phones[phone] = ridx

                parsed.append(
                    {
                        "row_idx": ridx,
                        "name": name,
                        "phone": phone,
                        "age": _parse_int(gv(row, "age")),
                        "national_code": (
                            str(gv(row, "national_code")).strip() or None
                        ),
                        "email": (
                            (str(gv(row, "email")).strip().lower() or None)
                            if gv(row, "email")
                            else None
                        ),
                        "reshte": str(gv(row, "reshte") or "ثبت نشده").strip(),
                        "school": str(gv(row, "school") or "ثبت نشده").strip(),
                        "city": str(gv(row, "city") or "ثبت نشده").strip(),
                        "moaref": (
                            (str(gv(row, "moaref")).strip() or None)
                            if gv(row, "moaref")
                            else None
                        ),
                        "created_at": _parse_date(gv(row, "created_at")),
                        "is_cert": _to_bool(gv(row, "is_certified")),
                        "with_cert": (
                            _to_bool(gv(row, "with_certificate"))
                            if "with_certificate" in col
                            else _to_bool(gv(row, "is_certified"))
                        ),
                        "referral_code": (
                            (str(gv(row, "referral_code")).strip() or None)
                            if "referral_code" in col
                            else None
                        ),
                        "bootcamp_slug": (
                            (str(gv(row, "bootcamp")).strip() or None)
                            if not is_legacy
                            else None
                        ),
                    }
                )
            except Exception as e:
                errors.append(f"ردیف {ridx}: {e}")

        if not parsed:
            messages.warning(request, "⚠️ هیچ ردیف معتبری پیدا نشد.")
            for err in errors[:10]:
                messages.warning(request, f"⚠️ {err}")
            return redirect("core:students")

        # ═══════════════════════════════════════════════════
        #  مرحله ۲ — Prefetch در ۴ کوئری
        # ═══════════════════════════════════════════════════
        phones = list(seen_phones.keys())

        students_by_phone = {
            s.phone_number: s for s in Student.objects.filter(phone_number__in=phones)
        }

        if is_legacy:
            bootcamps_by_slug = {default_bootcamp.slug: default_bootcamp}
        else:
            slugs = {d["bootcamp_slug"] for d in parsed if d["bootcamp_slug"]}
            bootcamps_by_slug = {
                b.slug: b for b in Bootcamp.objects.filter(slug__in=slugs)
            }

        ref_codes = {d["referral_code"] for d in parsed if d["referral_code"]}
        referral_by_code = (
            {r.code: r for r in ReferralSource.objects.filter(code__in=ref_codes)}
            if ref_codes
            else {}
        )

        existing_ids = [s.pk for s in students_by_phone.values()]
        enrollments_by_key = (
            {
                (e.student_id, e.bootcamp_id): e
                for e in Enrollment.objects.filter(student_id__in=existing_ids)
            }
            if existing_ids
            else {}
        )

        # ═══════════════════════════════════════════════════
        #  مرحله ۳ — تصمیم‌گیری در حافظه
        # ═══════════════════════════════════════════════════
        students_to_create = []
        students_to_update = []
        students_created_at = {}  # phone → datetime

        for d in parsed:
            phone = d["phone"]
            student = students_by_phone.get(phone)

            if student is None:
                student = Student(
                    phone_number=phone,
                    name=d["name"],
                    age=d["age"],
                    national_code=d["national_code"],
                    email=d["email"],
                    reshte=d["reshte"],
                    school=d["school"],
                    city=d["city"],
                    moaref=d["moaref"],
                )
                if d["referral_code"] and d["referral_code"] in referral_by_code:
                    student.referred_by = referral_by_code[d["referral_code"]]

                students_to_create.append(student)
                students_by_phone[phone] = student

                if d["created_at"]:
                    students_created_at[phone] = d["created_at"]
            else:
                changed = False
                for f, v in [
                    ("name", d["name"]),
                    ("age", d["age"]),
                    ("national_code", d["national_code"]),
                    ("email", d["email"]),
                    ("reshte", d["reshte"]),
                    ("school", d["school"]),
                    ("city", d["city"]),
                    ("moaref", d["moaref"]),
                ]:
                    if v and not getattr(student, f):
                        setattr(student, f, v)
                        changed = True
                if d["referral_code"] and not student.referred_by:
                    src = referral_by_code.get(d["referral_code"])
                    if src:
                        student.referred_by = src
                        changed = True
                if changed:
                    students_to_update.append(student)

        # ═══════════════════════════════════════════════════
        #  مرحله ۴ — اجرای bulk (اتمی)
        # ═══════════════════════════════════════════════════
        with transaction.atomic():
            if students_to_create:
                Student.objects.bulk_create(students_to_create, batch_size=500)

            if students_to_update:
                Student.objects.bulk_update(
                    students_to_update,
                    [
                        "name",
                        "age",
                        "national_code",
                        "email",
                        "reshte",
                        "school",
                        "city",
                        "moaref",
                        "referred_by",
                    ],
                    batch_size=500,
                )

            # created_at سفارشی (کم پیش میاد)
            for phone, dt in students_created_at.items():
                if timezone.is_naive(dt):
                    dt = timezone.make_aware(dt)
                student = students_by_phone[phone]
                Student.objects.filter(pk=student.pk).update(created_at=dt)
                student.created_at = dt

            # ═══════════════════════════════════════════════
            #  مرحله ۵ — Enrollmentها
            # ═══════════════════════════════════════════════
            existing_codes = set(
                Enrollment.objects.exclude(tracking_code__isnull=True).values_list(
                    "tracking_code", flat=True
                )
            )

            def _gen_code():
                while True:
                    code = "".join(secrets.choice("0123456789") for _ in range(7))
                    if code not in existing_codes:
                        existing_codes.add(code)
                        return code

            enrollments_to_create = []
            enrollments_to_update = []

            for d in parsed:
                student = students_by_phone[d["phone"]]

                if is_legacy:
                    bootcamp = default_bootcamp
                else:
                    bootcamp = bootcamps_by_slug.get(d["bootcamp_slug"])
                    if not bootcamp:
                        errors.append(
                            f'ردیف {d["row_idx"]}: بوت‌کمپ «{d["bootcamp_slug"]}» پیدا نشد'
                        )
                        continue

                key = (student.pk, bootcamp.pk)
                enrollment = enrollments_by_key.get(key)
                created_at = student.created_at or timezone.now()

                if enrollment is None:
                    # ─── جدید: کد رهگیری برای کاربرانی که با مدرک آنلاین می‌شن ───
                    tracking = _gen_code() if d["is_cert"] else None

                    enrollment = Enrollment(
                        student=student,
                        bootcamp=bootcamp,
                        with_certificate=d["with_cert"] or d["is_cert"],
                        is_active=True,
                        is_certified=d["is_cert"],
                        registration_payment_submitted=True,
                        registration_paid_at=created_at,
                        certificate_issued_at=created_at if d["is_cert"] else None,
                        tracking_code=tracking,  # ← اینجا
                    )
                    enrollments_to_create.append(enrollment)
                    enrollments_by_key[key] = enrollment
                else:
                    changed = []
                    if d["is_cert"] and not enrollment.is_certified:
                        enrollment.is_certified = True
                        enrollment.certificate_issued_at = created_at
                        changed += ["is_certified", "certificate_issued_at"]

                    # ─── جدید: اگه مدرک داره ولی کد رهگیری نداره ───
                    if enrollment.is_certified and not enrollment.tracking_code:
                        enrollment.tracking_code = _gen_code()
                        changed.append("tracking_code")

                    if (
                        d["with_cert"] or d["is_cert"]
                    ) and not enrollment.with_certificate:
                        enrollment.with_certificate = True
                        changed.append("with_certificate")
                    if not enrollment.is_active:
                        enrollment.is_active = True
                        changed.append("is_active")
                    if changed:
                        enrollments_to_update.append(enrollment)

            if enrollments_to_create:
                Enrollment.objects.bulk_create(enrollments_to_create, batch_size=500)

            if enrollments_to_update:
                Enrollment.objects.bulk_update(
                    enrollments_to_update,
                    [
                        "is_certified",
                        "certificate_issued_at",
                        "with_certificate",
                        "is_active",
                        "tracking_code",
                    ],  # ← tracking_code اضافه شد
                    batch_size=500,
                )

        # ═══════════════════════════════════════════════════
        #  گزارش
        # ═══════════════════════════════════════════════════
        summary = []
        if students_to_create:
            summary.append(f"👤 {len(students_to_create)} دانشجوی جدید")
        if students_to_update:
            summary.append(f"✏️ {len(students_to_update)} دانشجوی به‌روزشده")
        if enrollments_to_create:
            summary.append(f"📚 {len(enrollments_to_create)} ثبت‌نام جدید")
        if enrollments_to_update:
            summary.append(f"🔄 {len(enrollments_to_update)} ثبت‌نام به‌روزشده")

        if summary:
            messages.success(request, "✅ " + " — ".join(summary))
        else:
            messages.info(request, "ℹ️ تغییری اعمال نشد.")

        for err in errors[:8]:
            messages.warning(request, f"⚠️ {err}")
        if len(errors) > 8:
            messages.info(request, f"و {len(errors) - 8} خطای دیگر.")

        return redirect("core:students")

    except Exception as e:
        traceback.print_exc()
        messages.error(request, f"❌ خطا در پردازش فایل: {e}")
        return redirect("core:import_excel")
