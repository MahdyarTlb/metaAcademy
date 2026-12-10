r"""
افزودن سه کلید «پوستر / گفت‌وگو / درخواست همکاری» به مدل AssociationHubSettings در core/models.py
بدون جایگزینی کل فایل (تغییرات دیگر تیم در models.py دست‌نخورده می‌ماند). چندبار اجرا کردنش بی‌خطر است.

    python tools\patch_models_hub_flags.py            # روی core\models.py
    python tools\patch_models_hub_flags.py path\to\models.py
"""
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "core/models.py"

FIELDS = '''    posts_enabled = models.BooleanField(
        default=False,
        verbose_name="پوستر و اطلاعیه‌ی انجمن‌ها فعال باشد",
        help_text="خاموش = در سایت و پنل «به‌زودی» نمایش داده می‌شود و هیچ انجمنی نمی‌تواند پوستر ثبت کند. داده‌های قبلی پاک نمی‌شوند.",
    )
    comments_enabled = models.BooleanField(
        default=False,
        verbose_name="گفت‌وگوی نمایندگان (نظر زیر پست‌ها) فعال باشد",
        help_text="خاموش = بخش گفت‌وگو «به‌زودی» نمایش داده می‌شود و نظر جدیدی ثبت نمی‌شود.",
    )
    collab_enabled = models.BooleanField(
        default=False,
        verbose_name="ارسال درخواست همکاری از پنل فعال باشد",
        help_text="خاموش = بخش درخواست همکاری در پنل «به‌زودی» نمایش داده می‌شود.",
    )
'''

raw = open(PATH, encoding="utf-8", newline="").read()
crlf = "\r\n" in raw
text = raw.replace("\r\n", "\n")

start = text.find("class AssociationHubSettings(models.Model)")
if start == -1:
    sys.exit("خطا: کلاس AssociationHubSettings در این فایل پیدا نشد.")
end = text.find("\nclass ", start + 10)
block = text[start:end if end != -1 else len(text)]

if "posts_enabled" in block:
    print("تغییری لازم نیست: کلیدها از قبل در models.py هستند.")
    sys.exit(0)

anchor = "    comments_require_approval = models.BooleanField("
if anchor not in block:
    sys.exit("خطا: محل درج (comments_require_approval) پیدا نشد؛ فایل با نسخه‌ی مورد انتظار فرق دارد.")

new_block = block.replace(anchor, FIELDS + anchor, 1)
text = text[:start] + new_block + text[start + len(block):]
open(PATH, "w", encoding="utf-8", newline="").write(text.replace("\n", "\r\n") if crlf else text)
print("انجام شد: سه کلید به AssociationHubSettings اضافه شد.")
