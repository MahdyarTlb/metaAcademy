import re

from django import forms
from .models import Student, PaymentRequest, Session
from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError


def normalize_phone(value):
    """ارقام فارسی و عربی را انگلیسی می‌کند و فرمت 09xxxxxxxxx را بررسی می‌کند."""
    table = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    phone = (value or "").strip().translate(table)
    if not re.fullmatch(r"09[0-9]{9}", phone):
        raise ValidationError("شماره موبایل باید ۱۱ رقم باشد و با 09 شروع شود.")
    return phone


class StudentForm(forms.ModelForm):
    password1 = forms.CharField(
        label="رمز عبور",
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "حداقل ۶ کاراکتر",
            }
        ),
    )
    password2 = forms.CharField(
        label="تکرار رمز عبور",
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "رمز عبور را دوباره وارد کنید",
            }
        ),
    )

    bootcamp_slug = forms.CharField(required=False, widget=forms.HiddenInput())

    class Meta:
        model = Student
        fields = [
            "name",
            "age",
            "phone_number",
            "email",
            "reshte",
            "school",
            "city",
            "moaref",
        ]
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "نام کامل فارسی برای صدور مدرک",
                }
            ),
            "age": forms.NumberInput(
                attrs={"class": "form-control", "min": 1, "max": 120}
            ),
            "phone_number": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": " با اعداد انگلیسی 09123456789",
                }
            ),
            "email": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "email@gmail.com"}
            ),
            "reshte": forms.TextInput(attrs={"class": "form-control"}),
            "school": forms.TextInput(attrs={"class": "form-control"}),
            "city": forms.TextInput(attrs={"class": "form-control"}),
            "moaref": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["phone_number"].required = True
        self.fields["phone_number"].error_messages = {
            "required": "شماره تلفن الزامی است."
        }
        self.existing_student = None

    def clean_phone_number(self):
        return normalize_phone(self.cleaned_data.get("phone_number"))

    def clean(self):
        cleaned_data = super().clean()
        p1 = cleaned_data.get("password1")
        p2 = cleaned_data.get("password2")
        phone = cleaned_data.get("phone_number")

        if p1 and len(p1) < 6:
            self.add_error("password1", "رمز عبور باید حداقل ۶ کاراکتر باشد.")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "رمز عبور و تکرار آن یکسان نیستند.")
        if phone:
            existing_student = Student.objects.filter(phone_number=phone).first()
            if existing_student:
                self.add_error("phone_number", "این شماره موبایل قبلاً ثبت شده است.")
                self.existing_student = existing_student
        return cleaned_data

    def save(self, commit=True):
        student = super().save(commit=False)
        student.password = make_password(self.cleaned_data["password1"])
        if commit:
            student.save()
        return student


class CheckForm(forms.Form):
    identifier = forms.CharField(
        label="شماره موبایل یا ایمیل",
        max_length=254,
        widget=forms.TextInput(
            attrs={
                "placeholder": "09123456789 یا example@gmail.com",
                "dir": "ltr",
                "class": "check-input",
            }
        ),
    )

    def clean_identifier(self):
        value = (self.cleaned_data.get("identifier") or "").strip()

        # ایمیل: با حرف انگلیسی شروع شده یا @ دارد
        if "@" in value or re.match(r"[A-Za-z]", value):
            if not re.fullmatch(r"[A-Za-z0-9._%+-]+@gmail\.com", value, re.IGNORECASE):
                raise ValidationError("ایمیل باید به شکل example@gmail.com باشد.")
            return value

        return normalize_phone(value)


class SetPasswordForm(forms.Form):
    password1 = forms.CharField(
        label="رمز عبور جدید",
        widget=forms.PasswordInput(
            attrs={
                "class": "check-input",
                "placeholder": "حداقل ۶ کاراکتر",
            }
        ),
    )
    password2 = forms.CharField(
        label="تکرار رمز عبور",
        widget=forms.PasswordInput(
            attrs={
                "class": "check-input",
                "placeholder": "رمز عبور را دوباره وارد کنید",
            }
        ),
    )

    def clean(self):
        cleaned_data = super().clean()
        p1 = cleaned_data.get("password1")
        p2 = cleaned_data.get("password2")

        if p1 and len(p1) < 6:
            raise forms.ValidationError("رمز عبور باید حداقل ۶ کاراکتر باشد.")
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError("رمز عبور و تکرار آن یکسان نیستند.")
        return cleaned_data


class LoginPasswordForm(forms.Form):
    password = forms.CharField(
        label="رمز عبور",
        widget=forms.PasswordInput(
            attrs={
                "class": "check-input",
                "placeholder": "رمز عبور خود را وارد کنید",
            }
        ),
    )


class ExcelUploadForm(forms.Form):
    excel_file = forms.FileField(
        label="فایل اکسل",
        help_text="فایل با فرمت .xlsx و شامل ستون‌های: نام, سن, تلفن, رشته, مدرسه, شهر, معرف",
        widget=forms.FileInput(attrs={"class": "form-control", "accept": ".xlsx,.xls"}),
    )


class CertificateForm(forms.Form):
    name = forms.CharField(
        max_length=50,
        label="نام و نام خانوادگی (فارسی)",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "نام و نام خانوادگی را همان‌طور که روی مدرک چاپ شود بنویسید",
                "autocomplete": "off",
            }
        ),
    )

    national_code = forms.CharField(
        max_length=10,
        min_length=10,
        label="کد ملی",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "کد ملی خود را وارد کنید",
                "pattern": "[0-9]{10}",
                "title": "کد ملی باید ۱۰ رقم باشد",
            }
        ),
    )

    def clean_name(self):
        from .certificates_en import is_valid_persian_name, normalize_persian_name

        value = normalize_persian_name(self.cleaned_data["name"])
        if not is_valid_persian_name(value):
            raise ValidationError(
                "نام باید فارسی باشد: فقط حروف فارسی و فاصله (بدون حروف انگلیسی و عدد). نام انگلیسی را در مدرک انگلیسی وارد کنید."
            )
        return value

    def __init__(self, *args, profile_code=None, **kwargs):
        """
        profile_code: کد ملیِ ثبت‌شده در پروفایل. اگر معتبر (۱۰ رقم) باشد دوباره پرسیده نمی‌شود
        و از همان استفاده می‌شود؛ وگرنه فیلد کد ملی نمایش داده می‌شود.
        نام هرگز از پروفایل پر نمی‌شود: کاربر باید آن را دوباره وارد کند.
        """
        super().__init__(*args, **kwargs)
        code = (profile_code or "").strip()
        self.profile_code = code if (len(code) == 10 and code.isdigit()) else None
        if self.profile_code:
            del self.fields["national_code"]

    def clean_national_code(self):
        national_code = self.cleaned_data.get("national_code")
        # حذف فاصله‌ها
        national_code = national_code.replace(" ", "")
        # بررسی اینکه فقط عدد باشد
        if not national_code.isdigit():
            raise ValidationError("کد ملی باید فقط شامل اعداد باشد")
        # بررسی طول
        if len(national_code) != 10:
            raise ValidationError("کد ملی باید دقیقاً ۱۰ رقم باشد")

        return national_code


class EnglishCertificateForm(forms.Form):
    name_en = forms.CharField(
        max_length=60,
        label="نام و نام خانوادگی (انگلیسی)",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "dir": "ltr",
                "placeholder": "Ali Rezaei",
                "autocomplete": "off",
            }
        ),
    )

    def clean_name_en(self):
        from .certificates_en import is_valid_latin_name

        value = " ".join(self.cleaned_data["name_en"].split())
        if not is_valid_latin_name(value):
            raise ValidationError(
                "فقط حروف انگلیسی، فاصله، نقطه و خط‌تیره مجاز است (مثلاً Ali Rezaei)."
            )
        return value


class SessionForm(forms.ModelForm):
    class Meta:
        model = Session
        fields = [
            "number",
            "title",
            "description",
            "session_type",
            "date",
            "video_url",
            "chat_url",
            "location",
            "is_live",
        ]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 3}),
        }


class PaymentForm(forms.ModelForm):
    class Meta:
        model = PaymentRequest
        fields = ["tracking_code"]
        widgets = {
            "tracking_code": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "مثلاً 1234567890",
                    "dir": "ltr",
                }
            )
        }
        labels = {"tracking_code": "کد پیگیری پرداخت"}


class StudentProfileForm(forms.ModelForm):
    """فرم ویرایش پروفایل — بدون شماره موبایل (آیدی یکتا) و رمز."""

    class Meta:
        model = Student
        fields = [
            "name",
            "age",
            "national_code",
            "email",
            "reshte",
            "school",
            "city",
            "moaref",
        ]
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "profile-input",
                    "placeholder": "نام و نام خانوادگی کامل",
                }
            ),
            "age": forms.NumberInput(
                attrs={"class": "profile-input", "min": 1, "max": 99}
            ),
            "national_code": forms.TextInput(
                attrs={
                    "class": "profile-input",
                    "placeholder": "۱۰ رقم — مثلاً 1234567890",
                    "dir": "ltr",
                    "maxlength": 10,
                }
            ),
            "email": forms.EmailInput(
                attrs={
                    "class": "profile-input",
                    "placeholder": "email@example.com",
                    "dir": "ltr",
                }
            ),
            "reshte": forms.TextInput(
                attrs={"class": "profile-input", "placeholder": "رشته تحصیلی / پایه"}
            ),
            "school": forms.TextInput(
                attrs={"class": "profile-input", "placeholder": "دانشگاه / مدرسه"}
            ),
            "city": forms.TextInput(
                attrs={"class": "profile-input", "placeholder": "شهر"}
            ),
            "moaref": forms.TextInput(
                attrs={"class": "profile-input", "placeholder": "چطور با ما آشنا شدی؟"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["national_code"].required = False
        self.fields["email"].required = False
        self.fields["moaref"].required = False

    def clean_national_code(self):
        code = self.cleaned_data.get("national_code", "").strip()
        if not code:
            return None
        code = code.replace(" ", "").replace("-", "")
        if not code.isdigit():
            raise ValidationError("کد ملی باید فقط شامل اعداد باشد.")
        if len(code) != 10:
            raise ValidationError("کد ملی باید دقیقاً ۱۰ رقم باشد.")

        # چک تکراری نبودن — خود دانشجو رو نادیده بگیر
        qs = Student.objects.filter(national_code=code)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("این کد ملی قبلاً ثبت شده است.")
        return code

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip()
        if not email:
            return None
        qs = Student.objects.filter(email=email)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("این ایمیل قبلاً ثبت شده است.")
        return email
