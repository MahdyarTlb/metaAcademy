"""اطلاع‌رسانی ایمیلی بخش انجمن‌ها (به تیم و به نماینده‌ها).

- گیرندگان تیم: `settings.ASSOCIATION_NOTIFY_EMAILS` (اختیاری، لیست ایمیل)؛
  اگر تعریف نشده باشد، ایمیل ابرکاربران فعال استفاده می‌شود.
- ارسال با `send_mail(fail_silently=True)` انجام می‌شود تا خطای SMTP هیچ‌وقت
  صفحه یا ادمین را خراب نکند. برای ارسال واقعی، EMAIL_* در settings تنظیم شود.
"""
import logging
import threading

from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def admin_recipients():
    configured = getattr(settings, "ASSOCIATION_NOTIFY_EMAILS", None)
    if configured:
        return list(configured)
    return list(
        User.objects.filter(is_superuser=True, is_active=True)
        .exclude(email="")
        .values_list("email", flat=True)
    )


# بک‌اندهایی که شبکه ندارند و فوری‌اند (تست‌ها از locmem استفاده می‌کنند)؛ برای این‌ها هم‌زمان می‌فرستیم.
_SYNC_BACKENDS = ("locmem", "console", "dummy", "filebased")


def _background_enabled():
    return not any(name in getattr(settings, "EMAIL_BACKEND", "") for name in _SYNC_BACKENDS)


def _deliver(subject, body, recipients):
    """ارسال واقعی. خطا فقط لاگ می‌شود (قبلاً fail_silently=True آن را کاملاً پنهان می‌کرد)."""
    try:
        send_mail(
            subject,
            body,
            getattr(settings, "DEFAULT_FROM_EMAIL", None),
            recipients,
            fail_silently=False,
        )
    except Exception:
        logger.exception("association notification failed: %s", subject)


def _send(subject, body, recipients):
    """ایمیل را بدون معطل‌کردن درخواست می‌فرستد (thread پس‌زمینه)."""
    recipients = [r for r in recipients if r]
    if not recipients:
        return False
    if _background_enabled():
        threading.Thread(
            target=_deliver, args=(subject, body, recipients), daemon=True, name="association-mail"
        ).start()
    else:
        _deliver(subject, body, recipients)
    return True


def notify_admins(subject, body):
    return _send(f"[Parse-X انجمن‌ها] {subject}", body, admin_recipients())


def notify_representative(email, subject, body):
    return _send(f"[Parse-X] {subject}", body, [email])


# ───────────── پیام‌های آماده ─────────────


def post_submitted(post):
    notify_admins(
        f"پست جدید در انتظار تأیید: {post.title}",
        f"انجمن «{post.association.name}» یک {post.get_kind_display()} ثبت کرد و منتظر تأیید است.\n\n"
        f"عنوان: {post.title}\n\n"
        "برای بررسی: ادمین ← پوستر/اطلاعیه انجمن ← فیلتر «در انتظار تأیید».",
    )


def collab_submitted(req):
    notify_admins(
        f"درخواست همکاری جدید: {req.title}",
        f"انجمن «{req.association.name}» درخواست همکاری ثبت کرد.\n\n"
        f"محور: {req.get_topic_display()}\nعنوان: {req.title}\n\n{req.description}",
    )


def join_submitted(join):
    notify_admins(
        f"درخواست عضویت انجمن جدید: {join.name}",
        f"درخواست عضویت یک انجمن جدید ثبت شد.\n\n"
        f"نام: {join.name}\nدانشگاه/سازمان: {join.organization or '—'}\nشهر: {join.city or '—'}\n"
        f"نماینده: {join.contact_name} ({join.contact_phone})\n\n"
        "برای بررسی: ادمین ← درخواست‌های عضویت انجمن‌ها.",
    )


def post_reviewed(post):
    """به نماینده: نتیجه‌ی بررسی پست (تأیید / رد). برای وضعیت «در انتظار» ایمیل نمی‌رود."""
    email = post.association.contact_email
    if not email:
        return
    if post.status == post.MODERATION_APPROVED:
        notify_representative(
            email,
            f"پست شما تأیید شد: {post.title}",
            f"پست «{post.title}» تأیید شد و اکنون در سایت نمایش داده می‌شود.",
        )
    elif post.status == post.MODERATION_REJECTED:
        reason = f"\n\nدلیل: {post.rejection_reason}" if post.rejection_reason else ""
        notify_representative(
            email,
            f"پست شما رد شد: {post.title}",
            f"پست «{post.title}» تأیید نشد.{reason}\n\n"
            "می‌توانید آن را از پنل انجمن ویرایش و دوباره ارسال کنید.",
        )


def collab_updated(req):
    email = req.association.contact_email
    if not email:
        return
    reply = f"\n\nپاسخ تیم: {req.admin_reply}" if req.admin_reply else ""
    notify_representative(
        email,
        f"به‌روزرسانی درخواست همکاری: {req.title}",
        f"وضعیت درخواست «{req.title}»: {req.get_status_display()}.{reply}",
    )


def join_reviewed(join):
    email = join.contact_email
    if not email:
        return
    if join.status == join.STATUS_APPROVED:
        notify_representative(
            email,
            f"انجمن «{join.name}» تأیید شد",
            "درخواست عضویت انجمن شما تأیید شد. با همین شماره موبایل می‌توانید وارد پنل انجمن شوید.",
        )
    elif join.status == join.STATUS_REJECTED:
        note = f"\n\nتوضیح: {join.admin_note}" if join.admin_note else ""
        notify_representative(
            email,
            f"درخواست عضویت «{join.name}» تأیید نشد",
            f"متأسفانه درخواست عضویت انجمن شما در حال حاضر تأیید نشد.{note}",
        )


def comment_added(comment):
    """نظر جدید: اگر نیاز به تأیید دارد به تیم؛ وگرنه به نمایندگی که پست مال اوست (اگر خودش ننوشته)."""
    post = comment.post
    if comment.status == comment.post.MODERATION_PENDING:
        notify_admins(
            f"نظر جدید در انتظار تأیید: {post.title}",
            f"انجمن «{comment.author.name}» زیر پست «{post.title}» نظر گذاشت و منتظر تأیید است.\n\n{comment.body}",
        )
        return
    owner = post.association
    if owner.pk == comment.author_id or not owner.contact_email:
        return
    notify_representative(
        owner.contact_email,
        f"نظر جدید زیر پست شما: {post.title}",
        f"انجمن «{comment.author.name}» زیر پست «{post.title}» نظر گذاشت:\n\n{comment.body}\n\n"
        "برای مشاهده و پاسخ، وارد سایت شوید و صفحه‌ی پست را باز کنید.",
    )
