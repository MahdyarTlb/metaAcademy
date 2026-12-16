"""اطلاع‌رسانی بخش انجمن‌ها — ارسال ایمیل کاملاً حذف شده است.

این ماژول عمداً هیچ ایمیلی نمی‌فرستد، هیچ thread پس‌زمینه‌ای نمی‌سازد و به SMTP وصل نمی‌شود
(ارسال ایمیل باعث کندی و رفرش‌شدن صفحه‌ی ثبت‌نام انجمن‌ها می‌شد).

نام توابع نگه داشته شده تا فراخوانی‌های موجود در views_association.py و admin_association.py
بدون تغییر کار کنند؛ همه‌ی آن‌ها بلافاصله و بی‌صدا برمی‌گردند.
"""


def _noop(*args, **kwargs):
    return False


def admin_recipients():
    return []


def notify_admins(subject, body):
    return False


def notify_representative(email, subject, body):
    return False


# پیام‌های آماده (همه بی‌اثر)
post_submitted = _noop
collab_submitted = _noop
join_submitted = _noop
post_reviewed = _noop
collab_updated = _noop
join_reviewed = _noop
comment_added = _noop


def __getattr__(name):
    """اگر جایی تابع اطلاع‌رسانی دیگری صدا زده شود، به‌جای خطا بی‌اثر برمی‌گردد."""
    if name.startswith("__"):
        raise AttributeError(name)
    return _noop
