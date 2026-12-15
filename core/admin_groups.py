"""
گروه‌بندی رنگی داشبورد ادمین.

همه‌ی مدل‌های برنامه‌ی core در جنگو زیر یک سرتیتر («CORE») می‌آیند. اینجا همان فهرست را در چند گروه
با اسم فارسی و رنگ جدا نشان می‌دهیم (فقط نمایش؛ دسترسی‌ها همان دسترسی‌های جنگو می‌مانند و هر کاربر فقط
مدل‌هایی را می‌بیند که اجازه‌شان را دارد، پس یک گروهِ بی‌دسترسی اصلاً دیده نمی‌شود).

اضافه‌کردن مدل به یک گروه: object_name آن را در GROUPS بنویس. مدلی که در هیچ گروهی نباشد، خودکار
زیر «🧩 سایر» می‌آید و گم نمی‌شود. رنگ هر گروه در static/css/admin-groups.css است (کلاس app-<کلید>).
"""

GROUPS = [
    # (کلید CSS، عنوان، مدل‌ها) — ترتیب گروه‌ها = ترتیب نمایش
    ('grp_courses', '📚 مدیریت دوره‌ها',
     ['Bootcamp', 'Session', 'Concept', 'Challenge', 'QuizQuestion', 'Signature']),
    ('grp_students', '👥 دانشجویان، ثبت‌نام و پرداخت',
     ['Student', 'Enrollment', 'PaymentRequest', 'ReferralSource']),
    ('grp_webinars', '🎥 وبینارها و رویدادها',
     ['Webinar', 'WebinarRegistration']),
    ('grp_discounts', '🏷 کدهای تخفیف',
     ['CourseDiscountCode', 'WebinarDiscountCode', 'CourseDiscountRedemption', 'WebinarDiscountRedemption']),
    ('grp_assoc', '🤝 انجمن‌های علمی',
     ['Association', 'AssociationJoinRequest', 'AssociationCollaborationRequest',
      'AssociationPost', 'AssociationPostComment', 'AssociationHubSettings']),
    ('grp_game', '🎮 گیمیفیکیشن و همزاد دیجیتال',
     ['Badge', 'EnrollmentBadge', 'GameProfile', 'XPEvent', 'TwinSkill', 'ChallengeAttempt', 'QuizAttempt']),
]
MISC = ('grp_misc', '🧩 سایر')
APP_RENAMES = {'auth': '🔐 کاربران و دسترسی'}
GROUPED_APP = 'core'


def group_app_list(apps):
    """app_list پیش‌فرض ادمین را می‌گیرد و فهرست گروه‌بندی‌شده برمی‌گرداند."""
    core = next((a for a in apps if a['app_label'] == GROUPED_APP), None)
    if core is None:
        return apps
    by_name = {m['object_name']: m for m in core['models']}
    out, used = [], set()

    def block(key, name, models):
        return {'name': name, 'app_label': key, 'app_url': '#', 'has_module_perms': True, 'models': models}

    for key, name, names in GROUPS:
        models = [by_name[n] for n in names if n in by_name]
        used.update(n for n in names if n in by_name)
        if models:
            out.append(block(key, name, models))
    leftovers = [m for n, m in sorted(by_name.items()) if n not in used]
    if leftovers:
        out.append(block(MISC[0], MISC[1], leftovers))
    for app in apps:
        if app['app_label'] == GROUPED_APP:
            continue
        if app['app_label'] in APP_RENAMES:
            app = dict(app, name=APP_RENAMES[app['app_label']])
        out.append(app)
    return out


def install(site):
    """get_app_list سایت ادمین را با نسخه‌ی گروه‌بندی‌شده عوض می‌کند (فقط برای داشبورد، نه صفحه‌ی هر اپ)."""
    if getattr(site, '_grouped_app_list_installed', False):
        return
    original = site.get_app_list

    def get_app_list(request, app_label=None):
        apps = original(request, app_label)
        return apps if app_label is not None else group_app_list(apps)

    site.get_app_list = get_app_list
    site._grouped_app_list_installed = True
