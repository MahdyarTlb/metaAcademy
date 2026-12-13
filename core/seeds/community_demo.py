"""
داده‌ی نمونه‌ی تمیز برای تست هم‌زمان «انجمن‌ها»، «دوره‌ها» و «وبینارها» (فقط DEBUG):

    python manage.py seed_community_demo            # ساخت
    python manage.py seed_community_demo --reset    # پاک‌کردن نمونه‌ی قبلی و ساخت دوباره
    python manage.py seed_community_demo --purge    # فقط پاک‌کردن

فقط داده‌های خودش را می‌سازد/پاک می‌کند (با نشانگر): انجمن‌ها با یادداشت داخلی «[community-demo]»،
دوره/وبینار با پیشوند slug «cdemo-»، کدها با پیشوند «CD-»، دانشجوها با شماره‌ی 0916000xxxx.
به seed_webinar_demo / seed_association_demo دست نمی‌زند.
همه‌ی دانشجوهای نمونه رمز  demo1234  دارند. سناریوها در پایان اجرا چاپ می‌شود.
"""
import datetime
from io import BytesIO

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw

from core import discounts
from core.models import (
    Association,
    AssociationCollaborationRequest as Collab,
    AssociationHubSettings,
    AssociationJoinRequest,
    AssociationPost as Post,
    AssociationPostComment,
    Bootcamp,
    DiscountCode,
    DiscountRedemption,
    Enrollment,
    Student,
    Webinar,
    WebinarRegistration,
    WebinarSpeaker,
)

MARKER = "[community-demo]"
PREFIX = "cdemo-"
CODE_PREFIX = "CD-"
STUDENT_PHONE_PREFIX = "0916000"
PASSWORD = "demo1234"
HUB_MARK = "[دمو]"

PALETTE = [
    ((255, 138, 92), (229, 111, 66)),
    ((94, 234, 212), (38, 166, 154)),
    ((255, 200, 87), (232, 140, 40)),
    ((150, 140, 255), (88, 80, 214)),
    ((255, 122, 170), (212, 64, 118)),
    ((110, 190, 255), (48, 118, 222)),
]

# ───────────────────────── انجمن‌ها ─────────────────────────
ASSOCIATIONS = [
    dict(key="khu", name="انجمن علمی مهندسی کامپیوتر دانشگاه خوارزمی", organization="دانشگاه خوارزمی",
         city="تهران", contact_name="نرگس موسوی", phone="09160002201", email="khu.cs@example.com",
         description="برگزارکننده‌ی رویدادهای برنامه‌نویسی، مسابقات الگوریتم و کارگاه‌های تخصصی برای دانشجویان مهندسی کامپیوتر.",
         telegram="https://t.me/demo_khu_cs", bale="https://ble.ir/demo_khu_cs",
         instagram="https://instagram.com/demo_khu_cs", website="https://example.com/khu-cs"),
    dict(key="sbu", name="انجمن علمی هوش مصنوعی دانشگاه شهید بهشتی", organization="دانشگاه شهید بهشتی",
         city="تهران", contact_name="امیر حسینی", phone="09160002202", email="sbu.ai@example.com",
         description="گردهمایی علاقه‌مندان یادگیری ماشین و بینایی کامپیوتر؛ از ژورنال‌کلاب هفتگی تا پروژه‌های تیمی.",
         telegram="https://t.me/demo_sbu_ai", bale="", instagram="https://instagram.com/demo_sbu_ai", website=""),
    dict(key="tbz", name="انجمن علمی علوم کامپیوتر دانشگاه تبریز", organization="دانشگاه تبریز",
         city="تبریز", contact_name="سارا قاسمی", phone="09160002203", email="tbz.cs@example.com",
         description="انجمنی برای آشنایی دانشجویان با مبانی علوم کامپیوتر، ریاضیات گسسته و مسیرهای پژوهشی.",
         telegram="https://t.me/demo_tbz_cs", bale="https://ble.ir/demo_tbz_cs", instagram="", website=""),
    dict(key="iut", name="انجمن علمی مهندسی نرم‌افزار دانشگاه صنعتی اصفهان", organization="دانشگاه صنعتی اصفهان",
         city="اصفهان", contact_name="محمد کریمی", phone="09160002204", email="iut.se@example.com",
         description="تمرکز بر توسعه‌ی وب، DevOps و کار تیمی؛ هر ترم چند هکاتون و بوت‌کمپ داخلی برگزار می‌کنیم.",
         telegram="https://t.me/demo_iut_se", bale="", instagram="https://instagram.com/demo_iut_se",
         website="https://example.com/iut-se"),
    dict(key="shz", name="انجمن علمی علم داده دانشگاه شیراز", organization="دانشگاه شیراز",
         city="شیراز", contact_name="الهام رضایی", phone="09160002205", email="shz.ds@example.com",
         description="تحلیل داده، مصورسازی و مسابقات داده‌محور؛ مناسب برای دانشجویان آمار، ریاضی و کامپیوتر.",
         telegram="", bale="https://ble.ir/demo_shz_ds", instagram="https://instagram.com/demo_shz_ds", website=""),
    dict(key="um", name="انجمن علمی کارآفرینی و فناوری دانشگاه فردوسی مشهد", organization="دانشگاه فردوسی مشهد",
         city="مشهد", contact_name="پویا نوری", phone="09160002206", email="",
         description="", telegram="https://t.me/demo_um_ent", bale="", instagram="", website=""),
    dict(key="off", name="انجمن علمی نمونه‌ی غیرفعال", organization="دانشگاه نمونه", city="رشت",
         contact_name="نماینده‌ی غیرفعال", phone="09160002207", email="off@example.com",
         description="این انجمن غیرفعال است و نباید در سایت دیده شود.", telegram="", bale="", instagram="",
         website="", active=False),
]

# ───────────────────────── دوره‌ها ─────────────────────────
BOOTCAMPS = [
    dict(slug="python-basic", title="بوت‌کمپ مقدماتی پایتون (مشترک)", teacher="مهندس آرش نظری", price=450_000,
         summary="شروع برنامه‌نویسی با پایتون به‌صورت پروژه‌محور و گیمیفای‌شده؛ برگزارشده با همکاری چند انجمن علمی.",
         description="در این بوت‌کمپ مبانی پایتون را از صفر تا ساخت چند پروژه‌ی کاربردی یاد می‌گیرید.",
         assoc=["khu", "sbu"], start_in=14),
    dict(slug="web-fundamentals", title="بوت‌کمپ HTML و CSS (مشترک)", teacher="مهندس سمیرا اکبری", price=300_000,
         summary="ساخت صفحه‌های وب مدرن و ریسپانسیو؛ دوره‌ی مشترک سه انجمن علمی.",
         description="از ساختار صفحه تا چیدمان با Flexbox و Grid و ساخت یک پورتفولیوی واقعی.",
         assoc=["khu", "iut", "shz"], start_in=21),
    dict(slug="solo-course", title="دوره‌ی نمونه بدون انجمن همکار", teacher="مهندس رضا نجفی", price=200_000,
         summary="این دوره هیچ انجمن همکاری ندارد (برای مقایسه در صفحه‌ها).",
         description="دوره‌ی کنترلی برای تست نبودن برچسب «با همکاری».", assoc=[], start_in=30),
]

# ───────────────────────── وبینارها / رویدادها ─────────────────────────
WEBINARS = [
    dict(slug="ai-intro", title="آشنایی با هوش مصنوعی برای دانشجویان", event_type="webinar", kind="online",
         speaker="دکتر سارا احمدی", speaker_title="پژوهشگر یادگیری ماشین", price=0, capacity=200,
         summary="مسیر یادگیری هوش مصنوعی از صفر؛ ابزارها، منابع و فرصت‌های پژوهشی.",
         description="وبینار رایگان با پرسش و پاسخ زنده. مناسب دانشجویان سال اول و دوم.",
         extra_speakers=[("مهندس الهام رضایی", "تحلیلگر داده"), ("دکتر مهدی کامیاب", "مدیر تیم داده")],
         assoc=["sbu"], start_in=6, minutes=90),
    dict(slug="gamification-workshop", title="کارگاه آشنایی با گیمیفیکیشن در آموزش", event_type="gamification_workshop",
         kind="in_person", speaker="مهندس نیما صادقی", speaker_title="طراح تجربه‌ی یادگیری", price=120_000,
         capacity=40, venue="سالن همایش دانشکده‌ی مهندسی", address="تهران، میدان شهدا، دانشکده‌ی مهندسی، طبقه‌ی دوم",
         summary="چطور با بازی‌وارسازی انگیزه‌ی یادگیری را بالا ببریم؟ کارگاه عملی و گروهی.",
         description="مفاهیم پایه‌ی گیمیفیکیشن، نمونه‌های موفق و طراحی یک مکانیک بازی‌گونه برای کلاس.",
         assoc=["khu", "tbz"], start_in=9, minutes=180),
    dict(slug="startup-weekend", title="استارتاپ‌ویکند دانشجویی (دو روزه)", event_type="startup_weekend",
         kind="in_person", speaker="تیم پارس ایکس", speaker_title="برگزارکنندگان", price=250_000, capacity=60,
         venue="مرکز نوآوری دانشگاه", address="تهران، مرکز رشد و نوآوری، سالن اصلی",
         summary="از ایده تا پیچ در ۴۸ ساعت؛ رویداد مشترک سه انجمن علمی.",
         description="تیم‌سازی، اعتبارسنجی ایده، ساخت MVP و ارائه‌ی نهایی به داوران.",
         extra_speakers=[("مهندس نیما صادقی", "طراح تجربه‌ی یادگیری"), ("دکتر سارا احمدی", "داور و منتور")],
         assoc=["khu", "iut", "um"], start_in=20, minutes=2880),
    dict(slug="data-workshop", title="کارگاه تحلیل داده با پایتون", event_type="workshop", kind="online",
         speaker="مهندس الهام رضایی", speaker_title="تحلیلگر داده", price=80_000, capacity=80,
         summary="تمیزکردن داده و مصورسازی با pandas و matplotlib.",
         description="کارگاه عملی؛ لپ‌تاپ همراه داشته باشید. فایل‌های تمرین پیش از کارگاه ارسال می‌شود.",
         assoc=["shz"], start_in=3, minutes=150),
    dict(slug="past-joint", title="وبینار برگزارشده: مسیر شغلی در هوش مصنوعی", event_type="webinar", kind="online",
         speaker="دکتر مهدی کامیاب", speaker_title="مدیر تیم داده", price=0, capacity=300,
         summary="وبینار برگزارشده با همکاری دو انجمن؛ فایل ضبط‌شده در دسترس است.",
         description="نمونه‌ی وبینار گذشته با قالب مدرک (مدرک هنوز صادر نشده تا فرایند صدور را تست کنید).",
         assoc=["sbu", "shz"], start_in=-12, minutes=75, recording=True, template=True),
    dict(slug="full-capacity", title="کارگاه ظرفیت‌تکمیل (دو نفره)", event_type="workshop", kind="online",
         speaker="مهندس آرش نظری", speaker_title="مدرس پایتون", price=60_000, capacity=2,
         summary="ظرفیت این کارگاه کامل شده است؛ برای تست پیام «ظرفیت تکمیل».",
         description="فقط دو نفر؛ هر دو ثبت‌نام قطعی دارند.", assoc=["tbz"], start_in=5, minutes=60),
    dict(slug="no-association", title="وبینار نمونه بدون انجمن همکار", event_type="webinar", kind="online",
         speaker="مهندس رضا نجفی", speaker_title="مهندس داده", price=0, capacity=100,
         summary="وبینار کنترلی بدون برچسب «با همکاری».", description="برای مقایسه در لیست وبینارها.",
         assoc=[], start_in=8, minutes=60),
    dict(slug="inactive-joint", title="وبینار غیرفعال (نباید دیده شود)", event_type="webinar", kind="online",
         speaker="مهندس رضا نجفی", speaker_title="", price=0, capacity=10, summary="غیرفعال.",
         description="این وبینار غیرفعال است.", assoc=["khu"], start_in=4, minutes=60, active=False),
]

# ───────────────────────── کدهای تخفیف انجمن‌ها ─────────────────────────
# (انجمن، scope، کد، kind، مقدار، سقف، منقضی؟، محدود به slugها)
CODES = [
    ("khu", "course", "KHU-C", "percent", 20, 20, False, []),
    ("khu", "webinar", "KHU-W", "percent", 30, 10, False, ["gamification-workshop", "startup-weekend"]),
    ("sbu", "course", "SBU-C", "percent", 15, 10, False, ["python-basic"]),
    ("sbu", "webinar", "SBU-W", "fixed", 20_000, 10, False, []),
    ("tbz", "course", "TBZ-C", "percent", 10, 10, False, []),
    ("tbz", "webinar", "TBZ-W", "percent", 50, 10, True, []),            # منقضی
    ("iut", "course", "IUT-C", "percent", 25, 3, False, []),             # ظرفیتش پر می‌شود
    ("shz", "webinar", "SHZ-W", "percent", 100, 5, False, []),           # رایگان
    ("off", "course", "OFF-C", "percent", 10, 5, False, []),             # انجمن غیرفعال
]

# ───────────────────────── پست‌ها ─────────────────────────
A, P, R = Post.MODERATION_APPROVED, Post.MODERATION_PENDING, Post.MODERATION_REJECTED
POSTS = [
    # (انجمن، نوع، عنوان، متن، وضعیت، چند روز پیش، تصویر؟، منتشر؟، دلیل رد، لینک)
    ("khu", "poster", "ثبت‌نام کارگاه گیمیفیکیشن آغاز شد", "ظرفیت محدود است؛ برای ثبت‌نام زودتر از بقیه اقدام کنید. گواهی حضور برای همه‌ی شرکت‌کنندگان صادر می‌شود.", A, 2, True, True, "", "https://example.com/khu/gamification"),
    ("khu", "announcement", "فراخوان همکاری در برگزاری استارتاپ‌ویکند", "از دانشجویان علاقه‌مند به کار تیمی برای بخش‌های اجرایی، محتوا و تبلیغات دعوت می‌کنیم.", A, 5, False, True, "", ""),
    ("khu", "promo", "معرفی کانال تلگرام انجمن", "اخبار مسابقات، کارگاه‌ها و فرصت‌های کارآموزی را در کانال ما دنبال کنید.", A, 11, True, True, "", "https://t.me/demo_khu_cs"),
    ("sbu", "poster", "وبینار مسیر شغلی در هوش مصنوعی (ضبط‌شده)", "فایل ضبط‌شده‌ی وبینار برای ثبت‌نام‌شدگان در دسترس است.", A, 12, True, True, "", ""),
    ("sbu", "announcement", "ژورنال‌کلاب هفتگی هوش مصنوعی", "هر پنجشنبه ساعت ۱۶ یک مقاله‌ی روز را با هم بررسی می‌کنیم؛ ورود برای همه آزاد است.", A, 3, False, True, "", ""),
    ("sbu", "poster", "پوستر مسابقه‌ی طبقه‌بندی تصاویر", "مسابقه‌ی تیمی با جایزه‌ی ویژه؛ ثبت‌نام تا پایان هفته باز است.", P, 1, True, True, "", ""),
    ("tbz", "announcement", "کارگاه ریاضیات گسسته برای ورودی‌های جدید", "ویژه‌ی دانشجویان سال اول؛ حل تمرین و رفع اشکال به‌صورت گروهی.", A, 4, False, True, "", ""),
    ("tbz", "promo", "تبلیغ دوره‌ی مشترک پایتون", "با کد تخفیف انجمن در بوت‌کمپ پایتون ثبت‌نام کنید.", A, 7, True, True, "", ""),
    ("iut", "poster", "هکاتون دو روزه‌ی توسعه‌ی وب", "تیم‌های دو تا چهار نفره؛ جوایز نقدی و فرصت مصاحبه‌ی شغلی.", A, 6, True, True, "", "https://example.com/iut/hackathon"),
    ("iut", "announcement", "ثبت‌نام بوت‌کمپ HTML و CSS", "این دوره با همکاری سه انجمن علمی برگزار می‌شود و تخفیف ویژه‌ی اعضا دارد.", A, 9, False, True, "", ""),
    ("iut", "poster", "پوستر تبلیغاتی نامناسب", "محتوای این پست باید اصلاح شود.", R, 8, True, True, "تصویر خارج از چارچوب انجمن‌های علمی است؛ لطفاً پوستر مرتبط بارگذاری کنید.", ""),
    ("shz", "poster", "کارگاه تحلیل داده با پایتون", "کارگاه عملی با pandas؛ لپ‌تاپ همراه داشته باشید.", A, 1, True, True, "", ""),
    ("shz", "announcement", "اطلاعیه‌ی مخفی‌شده توسط انجمن", "این اطلاعیه موقتاً توسط انجمن مخفی شده است.", A, 15, False, False, "", ""),
    ("um", "promo", "معرفی انجمن کارآفرینی و فناوری", "ما تازه شروع کرده‌ایم! با ما در ساخت جامعه‌ی استارتاپی دانشگاه همراه شوید.", A, 2, True, True, "", ""),
    ("um", "announcement", "پیشنهاد ایده برای استارتاپ‌ویکند", "ایده‌های خود را برای رویداد مشترک ارسال کنید.", P, 0, False, True, "", ""),
]

# نظرها: (اندیس پست، انجمن نویسنده، متن، وضعیت، چند روز پیش)
COMMENTS = [
    (0, "sbu", "عالیه! می‌شه کارگاه رو به‌صورت مشترک در دانشگاه ما هم برگزار کنید؟", A, 1),
    (0, "tbz", "ما هم برای همکاری آمادگی داریم؛ سخنران مهمان از تبریز می‌فرستیم.", A, 1),
    (0, "khu", "ممنون از هر دو انجمن؛ به‌زودی از طریق گروه نمایندگان هماهنگ می‌کنیم.", A, 0),
    (1, "iut", "بخش اجرایی را می‌توانیم کمک کنیم. چه زمانی جلسه‌ی هماهنگی دارید؟", A, 4),
    (4, "khu", "ممکنه ارائه‌ی یکی از جلسات را ما برعهده بگیریم؟", A, 2),
    (8, "um", "هکاتون عالی به نظر می‌رسه؛ برای تیم‌سازی دانشجوهای مشهد هم کمک می‌کنیم.", A, 5),
    (11, "sbu", "این کارگاه با موضوع ما هم‌پوشانی دارد؛ یک جلسه‌ی مشترک می‌چینیم؟", P, 0),
    (3, "iut", "نظر نامناسب (مخفی‌شده توسط ادمین)", R, 8),
]

# درخواست‌های همکاری: (انجمن، موضوع، عنوان، توضیح، وضعیت، پاسخ، چند روز پیش)
COLLABS = [
    ("khu", Collab.TOPIC_STARTUP_WEEKEND, "برگزاری استارتاپ‌ویکند دو روزه", "سه انجمن آماده‌ی همکاری‌اند؛ نیاز به سالن و داور داریم.", Collab.STATUS_APPROVED, "عالی؛ تاریخ را با شما هماهنگ می‌کنیم.", 20),
    ("sbu", Collab.TOPIC_JOINT_COURSE, "دوره‌ی مشترک یادگیری ماشین", "یک بوت‌کمپ ۴ هفته‌ای با تمرکز بر پروژه.", Collab.STATUS_IN_REVIEW, "", 6),
    ("tbz", Collab.TOPIC_PERK_REQUEST, "درخواست تخفیف ویژه برای اعضا", "حدود ۸۰ عضو فعال داریم و می‌خواهیم کد جداگانه داشته باشیم.", Collab.STATUS_PENDING, "", 2),
    ("iut", Collab.TOPIC_GAMIFICATION_WORKSHOP, "کارگاه گیمیفیکیشن برای اعضای انجمن", "یک کارگاه اختصاصی دو ساعته در دانشگاه صنعتی اصفهان.", Collab.STATUS_APPROVED, "ثبت شد؛ هفته‌ی آینده تماس می‌گیریم.", 9),
    ("shz", Collab.TOPIC_CONTENT_COOP, "تولید محتوای تعاملی علم داده", "مجموعه‌ی نوت‌بوک‌های تعاملی برای مبتدی‌ها.", Collab.STATUS_DECLINED, "در حال حاضر ظرفیت تولید محتوا نداریم؛ ترم آینده دوباره پیشنهاد دهید.", 14),
    ("um", Collab.TOPIC_WORKSHOP_EVENT, "وبینار کارآفرینی دانشجویی", "با حضور دو مهمان از اکوسیستم استارتاپی.", Collab.STATUS_PENDING, "", 1),
]

# درخواست‌های عضویت
JOINS = [
    dict(name="انجمن علمی مهندسی برق دانشگاه گیلان", organization="دانشگاه گیلان", city="رشت",
         contact_name="کامران یوسفی", contact_phone="09160003301", contact_email="join1@example.com",
         description="تازه تأسیس شده‌ایم و می‌خواهیم در رویدادهای مشترک شرکت کنیم.",
         status=AssociationJoinRequest.STATUS_PENDING, note="", days=1),
    dict(name="انجمن علمی ریاضیات کاربردی دانشگاه یزد", organization="دانشگاه یزد", city="یزد",
         contact_name="مینا صفایی", contact_phone="09160003302", contact_email="join2@example.com",
         description="", status=AssociationJoinRequest.STATUS_PENDING, note="", days=3),
    dict(name="انجمن علمی نمونه‌ی ردشده", organization="دانشگاه نمونه", city="اراک",
         contact_name="نماینده", contact_phone="09160003303", contact_email="",
         description="", status=AssociationJoinRequest.STATUS_REJECTED,
         note="اطلاعات تماس قابل راستی‌آزمایی نبود.", days=10),
]

STUDENT_NAMES = ["علی رضایی", "سارا محمدی", "رضا کریمی", "مریم احمدی", "امید حسینی", "نگار صادقی",
                 "پارسا نوری", "هانیه اکبری", "کیان موسوی", "ترانه قاسمی", "آرین فرهادی", "یلدا رحیمی"]


# ───────────────────────── تصویر نمونه (بدون متن؛ مستقل از فونت) ─────────────────────────
def _gradient(size, c1, c2):
    w, h = size
    img = Image.new("RGB", size, c1)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    return img


def _shapes(img, idx, scale):
    w, h = img.size
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    d.ellipse((w * 0.55, -h * 0.25, w * 1.15, h * 0.55), fill=(255, 255, 255, 46))
    d.ellipse((-w * 0.2, h * 0.5, w * 0.35, h * 1.2), fill=(0, 0, 0, 38))
    kind = idx % 3
    cx, cy, r = w * 0.5, h * 0.5, min(w, h) * 0.22
    if kind == 0:
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, 230), width=int(10 * scale))
        d.ellipse((cx - r / 3, cy - r / 3, cx + r / 3, cy + r / 3), fill=(255, 255, 255, 230))
    elif kind == 1:
        d.rounded_rectangle((cx - r, cy - r, cx + r, cy + r), radius=int(r / 3), outline=(255, 255, 255, 230),
                            width=int(10 * scale))
        d.line((cx - r / 2, cy, cx + r / 2, cy), fill=(255, 255, 255, 230), width=int(10 * scale))
    else:
        d.polygon([(cx, cy - r), (cx + r, cy + r * 0.8), (cx - r, cy + r * 0.8)], outline=(255, 255, 255, 230),
                  width=int(10 * scale))
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def make_logo(idx):
    c1, c2 = PALETTE[idx % len(PALETTE)]
    img = _shapes(_gradient((256, 256), c1, c2), idx, 1)
    buf = BytesIO()
    img.save(buf, "PNG")
    return ContentFile(buf.getvalue(), name=f"{PREFIX}logo-{idx}.webp")


def make_poster(idx):
    c1, c2 = PALETTE[(idx * 5 + 1) % len(PALETTE)]
    img = _shapes(_gradient((1200, 675), c1, c2), idx + 1, 3)
    buf = BytesIO()
    img.save(buf, "JPEG", quality=84)
    return ContentFile(buf.getvalue(), name=f"{PREFIX}poster-{idx}.webp")


class Command(BaseCommand):
    help = "ساخت داده‌ی نمونه‌ی هم‌زمان انجمن‌ها، دوره‌ها و وبینارها (فقط DEBUG)"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="پاک‌کردن نمونه‌ی قبلی و ساخت دوباره")
        parser.add_argument("--purge", action="store_true", help="فقط پاک‌کردن داده‌ی نمونه")
        parser.add_argument(
            "--features", action="store_true",
            help="قابلیت‌های «به‌زودی» (پوستر، گفت‌وگو، درخواست همکاری) را برای دمو روشن کن",
        )

    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError("این دستور فقط در DEBUG=True اجرا می‌شود.")
        exists = Association.objects.filter(note=MARKER).exists()
        if opts["purge"]:
            with transaction.atomic():
                self.wipe()
            self.stdout.write(self.style.SUCCESS("داده‌ی نمونه‌ی انجمن/وبینار پاک شد."))
            return
        if exists and not opts["reset"]:
            self.stdout.write(self.style.WARNING("داده‌ی نمونه از قبل هست. برای ساخت دوباره: --reset"))
            return
        with transaction.atomic():
            self.wipe()
            self.build(features=opts["features"])
        self.report(features=opts["features"])

    # ── پاک‌کردن (فقط داده‌های نشانه‌دار) ──
    def wipe(self):
        DiscountRedemption.objects.filter(code__code__startswith=CODE_PREFIX).delete()
        for w in Webinar.objects.filter(slug__startswith=PREFIX):
            for f in (w.certificate_template, w.cover_image):
                if f:
                    f.delete(save=False)
        Webinar.objects.filter(slug__startswith=PREFIX).delete()
        Bootcamp.objects.filter(slug__startswith=PREFIX).delete()
        Student.objects.filter(phone_number__startswith=STUDENT_PHONE_PREFIX).delete()
        DiscountCode.objects.filter(code__startswith=CODE_PREFIX).delete()
        for p in Post.objects.filter(association__note=MARKER):
            if p.poster_image:
                p.poster_image.delete(save=False)
        for a in Association.objects.filter(note=MARKER):
            if a.logo:
                a.logo.delete(save=False)
        Association.objects.filter(note=MARKER).delete()
        AssociationJoinRequest.objects.filter(contact_phone__startswith="0916000330").delete()
        hub = AssociationHubSettings.current()
        if hub and hub.welcome_text.startswith(HUB_MARK):
            hub.delete()

    # ── ساخت ──
    def build(self, features=False):
        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        day = datetime.timedelta(days=1)

        # هاب نمایندگان
        if AssociationHubSettings.current() is None:
            AssociationHubSettings(
                reps_bale_url="https://ble.ir/join/demo-reps",
                reps_telegram_url="https://t.me/+demo_reps_group",
                welcome_text=f"{HUB_MARK} به گروه نمایندگان انجمن‌ها خوش آمدید؛ برای هماهنگی رویدادها و تبادل تجربه به گروه بپیوندید.",
                posts_enabled=features, comments_enabled=features, collab_enabled=features,
            ).save()

        # انجمن‌ها
        assoc = {}
        for i, spec in enumerate(ASSOCIATIONS):
            a = Association.objects.create(
                name=spec["name"], organization=spec["organization"], city=spec["city"],
                contact_name=spec["contact_name"], contact_phone=spec["phone"], contact_email=spec["email"],
                description=spec["description"], telegram_url=spec["telegram"], bale_url=spec["bale"],
                instagram_url=spec["instagram"], website_url=spec["website"],
                is_active=spec.get("active", True), note=MARKER)
            if spec["key"] != "um":  # «um» عمداً بدون لوگو تا حالت پیش‌فرض دیده شود
                a.logo.save(f"{PREFIX}logo-{i}.webp", make_logo(i), save=True)
            assoc[spec["key"]] = a

        # دانشجوها
        students = []
        for i, name in enumerate(STUDENT_NAMES, start=1):
            students.append(Student.objects.create(
                name=name, age=20 + i % 6, phone_number=f"{STUDENT_PHONE_PREFIX}{i:04d}",
                reshte="کامپیوتر", password=make_password(PASSWORD)))

        # دوره‌ها
        bootcamps = {}
        for spec in BOOTCAMPS:
            b = Bootcamp.objects.create(
                slug=PREFIX + spec["slug"], title=spec["title"], teacher=spec["teacher"], price=spec["price"],
                summary=spec["summary"], description=spec["description"], is_active=True,
                start_date=(now + spec["start_in"] * day).date())
            b.associations.set([assoc[k] for k in spec["assoc"]])
            bootcamps[spec["slug"]] = b

        # وبینارها
        webinars = {}
        for spec in WEBINARS:
            w = Webinar(
                slug=PREFIX + spec["slug"], title=spec["title"], summary=spec["summary"],
                description=spec["description"], kind=spec["kind"], event_type=spec["event_type"],
                starts_at=now + spec["start_in"] * day, duration_minutes=spec["minutes"],
                capacity=spec["capacity"], price=spec["price"], is_active=spec.get("active", True),
                platform="aparat")
            if spec["kind"] == "online":
                w.live_url = "https://www.aparat.com/"
            else:
                w.venue_name, w.venue_address = spec.get("venue", ""), spec.get("address", "")
                w.venue_lat, w.venue_lng = "35.689200", "51.389000"   # نمونه: مرکز تهران
                # لینک‌های تستی نشان: کتابخانه‌ی مرکزی و دانشکده‌ی فنی (به‌صورت یک‌درمیان)
                w.neshan_link = ["https://nshn.ir/65_bvFCTIx15QI", "https://nshn.ir/ee_bvFZZOx1Lx5"][len(spec.get("venue", "")) % 2]
            if spec.get("recording"):
                w.recording_url = "https://www.aparat.com/"
            w.save()
            # اساتید: استاد اصلی + اساتید همراه (اختیاری) برای نمایش حالت «چند استاد»
            speakers = [(spec["speaker"], spec.get("speaker_title", ""))] + list(spec.get("extra_speakers", []))
            for order, (sp_name, sp_title) in enumerate(speakers):
                WebinarSpeaker.objects.create(webinar=w, name=sp_name, title=sp_title, order=order)
            if spec.get("template"):
                from core.seeds.webinar_demo import make_template
                w.certificate_template.save("t.webp", make_template(w.title), save=True)
            w.associations.set([assoc[k] for k in spec["assoc"]])
            webinars[spec["slug"]] = w

        # کدهای تخفیف انجمن‌ها
        codes = {}
        for key, scope, code, kind, value, max_uses, expired, only in CODES:
            c = DiscountCode.objects.create(
                association=assoc[key], scope=scope, code=CODE_PREFIX + code, kind=kind, value=value,
                max_uses=max_uses, expires_at=now - day if expired else None)
            if only:
                (c.allowed_webinars if scope == "webinar" else c.allowed_bootcamps).set(
                    [(webinars if scope == "webinar" else bootcamps)[s] for s in only])
            codes[code] = c

        # ثبت‌نام دوره‌ها با کد تخفیف (برای آمار پنل)
        def course_use(code, student_idx, bootcamp_slug, days_ago):
            enr = Enrollment.objects.create(student=students[student_idx], bootcamp=bootcamps[bootcamp_slug])
            discounts.redeem(CODE_PREFIX + code, enr)
            DiscountRedemption.objects.filter(enrollment=enr).update(created_at=now - days_ago * day)

        for idx, slug, ago in [(0, "python-basic", 1), (1, "python-basic", 3), (2, "web-fundamentals", 5),
                               (3, "web-fundamentals", 12), (4, "python-basic", 25)]:
            course_use("KHU-C", idx, slug, ago)
        course_use("SBU-C", 5, "python-basic", 2)
        course_use("SBU-C", 6, "python-basic", 9)
        course_use("TBZ-C", 7, "web-fundamentals", 4)
        for idx, slug, ago in [(8, "python-basic", 1), (9, "web-fundamentals", 6), (10, "python-basic", 15)]:
            course_use("IUT-C", idx, slug, ago)
        Enrollment.objects.create(student=students[11], bootcamp=bootcamps["solo-course"])

        # ثبت‌نام وبینارها
        def reg(slug, student_idx, status="confirmed", code=None, tracking="", days_ago=None):
            w = webinars[slug]
            r = WebinarRegistration.objects.create(
                webinar=w, student=students[student_idx], amount_due=w.price, tracking_code=tracking)
            if code:
                res = discounts.redeem(CODE_PREFIX + code, r)
                r.amount_due = res["final"]
                r.save(update_fields=["amount_due"])
                if days_ago is not None:
                    DiscountRedemption.objects.filter(webinar_registration=r).update(created_at=now - days_ago * day)
            if status == "confirmed":
                r.confirm()
            elif status == "cancelled":
                r.cancel()
            return r

        for i in range(6):
            reg("ai-intro", i)
        reg("ai-intro", 6, "cancelled")
        reg("gamification-workshop", 0, code="KHU-W", days_ago=2, tracking="DEMO-PAY-1")
        reg("gamification-workshop", 3, code="SBU-W", days_ago=3, tracking="DEMO-PAY-2")
        reg("gamification-workshop", 8, "pending")
        reg("startup-weekend", 1, code="KHU-W", days_ago=1, tracking="DEMO-PAY-3")
        reg("startup-weekend", 9, "pending", tracking="REF-DEMO-9")
        reg("data-workshop", 2, code="SBU-W", days_ago=4, tracking="DEMO-PAY-4")
        reg("data-workshop", 4, code="SHZ-W", days_ago=6)
        for i in range(4):
            reg("past-joint", i)
        reg("full-capacity", 6, tracking="DEMO-PAY-5")
        reg("full-capacity", 7, tracking="DEMO-PAY-6")
        reg("full-capacity", 8, "pending")

        # پست‌ها
        posts = []
        for i, (key, kind, title, body, status, ago, image, published, reason, link) in enumerate(POSTS):
            p = Post.objects.create(
                association=assoc[key], kind=kind, title=title, body=body, status=status,
                is_published=published, rejection_reason=reason, external_url=link)
            if image:
                p.poster_image.save(f"{PREFIX}poster-{i}.webp", make_poster(i), save=True)
            if status != P:
                Post.objects.filter(pk=p.pk).update(reviewed_at=now - ago * day)
            Post.objects.filter(pk=p.pk).update(created_at=now - ago * day - datetime.timedelta(hours=3))
            posts.append(p)

        # نظرها
        for post_idx, key, body, status, ago in COMMENTS:
            c = AssociationPostComment.objects.create(
                post=posts[post_idx], author=assoc[key], body=body, status=status)
            AssociationPostComment.objects.filter(pk=c.pk).update(created_at=now - ago * day)

        # درخواست‌های همکاری و عضویت
        for key, topic, title, desc, status, reply, ago in COLLABS:
            r = Collab.objects.create(association=assoc[key], topic=topic, title=title, description=desc,
                                      status=status, admin_reply=reply)
            Collab.objects.filter(pk=r.pk).update(created_at=now - ago * day)
        for j in JOINS:
            r = AssociationJoinRequest.objects.create(
                name=j["name"], organization=j["organization"], city=j["city"], contact_name=j["contact_name"],
                contact_phone=j["contact_phone"], contact_email=j["contact_email"], description=j["description"],
                status=j["status"], admin_note=j["note"])
            AssociationJoinRequest.objects.filter(pk=r.pk).update(created_at=now - j["days"] * day)

    def report(self, features=False):
        out = self.stdout.write
        hub = AssociationHubSettings.current()
        if hub and not (hub.posts_enabled or hub.comments_enabled or hub.collab_enabled):
            out(self.style.WARNING(
                "توجه: پوستر/گفت‌وگو/درخواست همکاری الان «به‌زودی» است (پست‌ها و نظرهای نمونه ساخته شده‌اند ولی نمایش داده نمی‌شوند). "
                "برای دیدن‌شان: seed_community_demo --reset --features یا روشن‌کردن از ادمین ← تنظیمات هاب انجمن‌ها."))
        elif hub and not features and not hub.welcome_text.startswith(HUB_MARK):
            out(self.style.WARNING("تنظیمات هاب از قبل وجود داشت و تغییر نکرد؛ قابلیت‌ها را از ادمین روشن/خاموش کنید."))
        out(self.style.SUCCESS(
            f"{len(ASSOCIATIONS)} انجمن، {len(BOOTCAMPS)} دوره، {len(WEBINARS)} وبینار/رویداد، "
            f"{len(CODES)} کد تخفیف، {len(POSTS)} پست، {len(COMMENTS)} نظر و {len(STUDENT_NAMES)} دانشجوی نمونه ساخته شد."))
        out("")
        out("ورود نماینده‌ها (فقط شماره‌ی موبایل) در /associations/panel/ :")
        for a in ASSOCIATIONS:
            note = "  ← غیرفعال (ورود رد می‌شود)" if a.get("active") is False else ""
            out(f"  {a['phone']}  {a['name']}{note}")
        out("")
        out(f"دانشجوها: 09160000001 تا 09160000012 — رمز {PASSWORD}  (وبینارها: /webinars/ ، دوره‌ها: /bootcamps/)")
        out("")
        out("سناریوهای پیشنهادی:")
        out("  • فهرست انجمن‌ها: /associations/ — ۶ انجمن فعال؛ «انجمن غیرفعال» دیده نمی‌شود؛ انجمن مشهد بدون لوگو/توضیح است")
        out("  • پنل 09160002201 (خوارزمی): دو کد، یکی محدود به کارگاه گیمیفیکیشن/استارتاپ‌ویکند؛ آمار ۷/۳۰ روز")
        out("  • پنل 09160002204 (اصفهان): کد دوره با ظرفیت ۳ از ۳ (پر)؛ پست ردشده با دلیل رد")
        out("  • پنل 09160002203 (تبریز): کد وبینار منقضی؛ درخواست تخفیف در انتظار")
        out("  • بورد: ۱ پست در انتظار تأیید، ۱ ردشده، ۱ مخفی‌شده؛ زیر پست اول ۳ نظر (۱ نظر در انتظار زیر پست یازدهم)")
        out("  • وبینارها: استارتاپ‌ویکند ۲روزه با ۳ انجمن؛ کارگاه ظرفیت‌تکمیل؛ وبینار برگزارشده (قالب مدرک دارد، مدرک صادر نشده)")
        out("  • ادمین: درخواست‌های عضویت (۲ در انتظار، ۱ ردشده)، تأیید پست‌ها، نظرها، کدهای تخفیف")
        out("  • پاک‌سازی: python manage.py seed_community_demo --purge")
