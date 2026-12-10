"""
همه‌ی دستورهای ساخت/پاک‌سازی داده‌ی نمونه اینجاست (فقط محیط توسعه).

    gamify_demo.py       دوره‌ی js-demo با مأموریت و کوییز        → manage.py seed_gamify_demo
    certificate_demo.py  دوره‌ی cert-demo برای مدرک فارسی/انگلیسی → manage.py seed_certificate_demo
    badges.py            فهرست کامل نشان‌ها (روی سایت واقعی هم مجاز)  → manage.py seed_badges
    purge_demo.py        پاک‌کردن دوره‌ها و دانشجوهای نمونه            → manage.py purge_demo_courses
    js_course/           محتوای دوره‌ی جاوااسکریپت (۱۰ جلسه)
    reset_gamify.py      پاک‌سازی داده‌های گیمیفیکیشن               → manage.py reset_gamify
    all.py               اجرای همه‌ی seedها                         → manage.py seed_all

فایل‌های داخل management/commands فقط ورودی‌های نازک‌اند (جنگو دستورها را فقط از آن مسیر پیدا می‌کند).
"""
