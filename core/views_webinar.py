"""وبینارها: لیست، جزئیات، ثبت‌نام، لغو، پرداخت و فاکتور."""
from django.contrib import messages
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import TemplateView

from django.http import JsonResponse
from django.utils import timezone

from . import certificate_dates, discounts, webinar_certificate, webinar_invoice
from .forms import CertificateForm
from .models import DiscountRedemption, Webinar, WebinarRegistration
from .templatetags.persian import price_fa
from .views import MSG_DISCOUNT_THROTTLED, StudentSessionRequiredMixin, _discount_throttled

CARD_NUMBER = '6219-8613-1566-5793'
CARD_HOLDER = 'مهدیار طالبی (پارس ایکس)'


def _registration(student, webinar):
    return WebinarRegistration.objects.filter(webinar=webinar, student=student).first()


class WebinarBaseMixin(StudentSessionRequiredMixin):
    """کاربر باید وارد شده باشد (وگرنه به صفحه‌ی ورود می‌رود) و وبینار باید فعال باشد."""

    def get_webinar(self, slug):
        return get_object_or_404(Webinar, slug=slug, is_active=True)


class WebinarPublicMixin(StudentSessionRequiredMixin):
    """صفحه‌های عمومی: مشاهده برای همه آزاد است. اگر کاربر وارد شده باشد request.student ست می‌شود، وگرنه None."""

    def dispatch(self, request, *args, **kwargs):
        request.student = self.get_authenticated_student(request)
        return super(StudentSessionRequiredMixin, self).dispatch(request, *args, **kwargs)


class WebinarListView(WebinarPublicMixin, TemplateView):
    template_name = 'webinar_list.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        student = self.request.student
        webinars = list(
            Webinar.with_seats(Webinar.objects.filter(is_active=True))
            .prefetch_related('associations', 'speakers')
            .order_by('-starts_at')
        )
        mine = {}
        if student:
            mine = {r.webinar_id: r for r in
                    WebinarRegistration.objects.filter(student=student).exclude(status=WebinarRegistration.CANCELLED)}
        for w in webinars:
            w.my_registration = mine.get(w.pk)
        upcoming = sorted((w for w in webinars if not w.is_past), key=lambda w: w.starts_at)
        past = [w for w in webinars if w.is_past]            # جدیدترین اول (ordering مدل)
        ctx.update({'upcoming': upcoming, 'past': past, 'title': 'وبینارها'})
        return ctx


class WebinarDetailView(WebinarPublicMixin, View):
    template_name = 'webinar_detail.html'

    def get(self, request, slug):
        webinar = get_object_or_404(
            Webinar.with_seats(Webinar.objects.prefetch_related('associations', 'speakers')), slug=slug, is_active=True)
        reg = _registration(request.student, webinar) if request.student else None
        if reg and reg.is_cancelled:
            reg_active = None
        else:
            reg_active = reg
        # ظرفیت یک‌بار محاسبه می‌شود تا تمپلیت کوئری تکراری نزند
        seats_taken = webinar.seats_taken
        seats_left = max(0, webinar.capacity - seats_taken)
        seats_percent = min(100, round(seats_taken * 100 / webinar.capacity)) if webinar.capacity else 100
        return render(request, self.template_name, {
            'webinar': webinar,
            'registration': reg_active,
            'was_cancelled': bool(reg and reg.is_cancelled),
            'title': webinar.title,
            'is_logged_in': bool(request.student),
            'speakers': webinar.get_speakers(),
            'seats_taken': seats_taken,
            'seats_left': seats_left,
            'seats_percent': seats_percent,
        })


class WebinarRegisterView(WebinarBaseMixin, View):
    def dispatch(self, request, *args, **kwargs):
        # مهمان بعد از ورود باید به صفحه‌ی خود وبینار برگردد (این آدرس فقط POST می‌پذیرد)
        if not self.get_authenticated_student(request):
            messages.info(request, 'برای ثبت‌نام در وبینار ابتدا وارد شوید یا ثبت‌نام کنید.')
            detail = reverse('core:webinar_detail', args=[kwargs['slug']])
            return redirect(f"{reverse('core:check_view')}?next={detail}")
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, slug):
        student = request.student
        with transaction.atomic():
            webinar = get_object_or_404(Webinar.objects.select_for_update(), slug=slug, is_active=True)
            reg = _registration(student, webinar)

            if reg and not reg.is_cancelled:
                messages.info(request, 'شما قبلاً برای این وبینار ثبت‌نام کرده‌اید.')
                return redirect(webinar.get_absolute_url())
            if webinar.is_started:
                messages.error(request, 'زمان ثبت‌نام این وبینار تمام شده است.')
                return redirect(webinar.get_absolute_url())
            if webinar.is_full:
                messages.error(request, 'ظرفیت این وبینار تکمیل شده است.')
                return redirect(webinar.get_absolute_url())

            if reg is None:
                reg = WebinarRegistration(webinar=webinar, student=student)
            reg.amount_due = webinar.price
            reg.tracking_code = ''
            reg.cancelled_at = None
            if webinar.is_free:
                reg.confirm(save=True)
            else:
                reg.status = WebinarRegistration.PENDING
                reg.reservation_code = None
                reg.confirmed_at = None
                reg.save()

        if reg.is_confirmed:
            messages.success(request, f'✅ ثبت‌نام شما انجام شد. کد رزرو: {reg.reservation_code}')
            return redirect(webinar.get_absolute_url())
        messages.info(request, 'صندلی شما رزرو شد. برای نهایی‌شدن، هزینه را پرداخت کنید.')
        return redirect('core:webinar_payment', slug=slug)


class WebinarCancelView(WebinarBaseMixin, View):
    def post(self, request, slug):
        with transaction.atomic():
            webinar = get_object_or_404(Webinar.objects.select_for_update(), slug=slug, is_active=True)
            reg = _registration(request.student, webinar)
            if not reg or reg.is_cancelled:
                messages.info(request, 'ثبت‌نام فعالی برای لغو وجود ندارد.')
                return redirect(webinar.get_absolute_url())
            if not reg.can_cancel:
                messages.error(request, 'بعد از شروع وبینار امکان لغو وجود ندارد.')
                return redirect(webinar.get_absolute_url())
            paid = bool(reg.tracking_code) and reg.amount_due > 0
            reg.cancel()
        msg = 'ثبت‌نام شما لغو شد و ظرفیت آزاد شد.'
        if paid:
            msg += ' برای بازگشت هزینه با پشتیبانی تماس بگیرید.'
        messages.success(request, msg)
        return redirect(webinar.get_absolute_url())


class WebinarPaymentView(WebinarBaseMixin, View):
    template_name = 'webinar_payment.html'

    def _guard(self, request, webinar):
        reg = _registration(request.student, webinar)
        if not reg or reg.is_cancelled:
            messages.info(request, 'ابتدا برای وبینار ثبت‌نام کنید.')
            return None, redirect(webinar.get_absolute_url())
        if reg.is_confirmed or webinar.is_free:
            return None, redirect(webinar.get_absolute_url())
        return reg, None

    def _render(self, request, webinar, reg, discount_code='', error=None):
        ctx = {
            'webinar': webinar, 'registration': reg, 'student': request.student,
            'card_number': CARD_NUMBER, 'card_holder': CARD_HOLDER,
            'final': webinar.price,
            'discount_code': discount_code,
            'apply_url': reverse('core:webinar_discount', args=[webinar.slug]),
            'title': 'پرداخت هزینه‌ی وبینار',
        }
        if error:
            ctx['discount_error'] = error
        return render(request, self.template_name, ctx)

    def get(self, request, slug):
        webinar = self.get_webinar(slug)
        reg, resp = self._guard(request, webinar)
        return resp or self._render(request, webinar, reg)

    def post(self, request, slug):
        webinar = self.get_webinar(slug)
        reg, resp = self._guard(request, webinar)
        if resp:
            return resp
        if reg.tracking_code:
            messages.info(request, 'کد پیگیری قبلاً ثبت شده؛ منتظر تأیید پشتیبانی باشید.')
            return redirect(webinar.get_absolute_url())
        if webinar.is_started:
            messages.error(request, 'زمان ثبت‌نام این وبینار تمام شده است.')
            return redirect(webinar.get_absolute_url())

        tracking = request.POST.get('tracking_code', '').strip()
        code_raw = request.POST.get('discount_code', '').strip()
        final = webinar.price
        if code_raw:
            if _discount_throttled(request.student.pk):
                return self._render(request, webinar, reg, code_raw, MSG_DISCOUNT_THROTTLED)
            try:
                final = discounts.quote(code_raw, reg)['final']
            except discounts.DiscountError as e:
                return self._render(request, webinar, reg, code_raw, str(e))
        if final > 0 and len(tracking) < 4:
            messages.error(request, 'کد پیگیری معتبر وارد کنید.')
            return self._render(request, webinar, reg, code_raw)

        try:
            with transaction.atomic():
                if code_raw:
                    result = discounts.redeem(code_raw, reg)
                    final = result['final']
                else:
                    DiscountRedemption.objects.filter(webinar_registration=reg).delete()
                    result = None
                    final = webinar.price
                reg.amount_due = final
                if final > 0:
                    reg.tracking_code = tracking[:50]
                    reg.save(update_fields=['amount_due', 'tracking_code'])
                else:
                    # تخفیف ۱۰۰٪: صندلی از قبل رزرو است → همین‌جا تأیید می‌شود
                    reg.tracking_code = f'DISCOUNT-{result["code"]}'[:50]
                    reg.confirm(save=False)
                    reg.save(update_fields=['amount_due', 'tracking_code', 'status', 'reservation_code',
                                            'confirmed_at', 'cancelled_at'])
        except discounts.DiscountError as e:
            return self._render(request, webinar, reg, code_raw, str(e))

        if reg.is_confirmed:
            messages.success(request, f'✅ ثبت‌نام شما با کد تخفیف نهایی شد. کد رزرو: {reg.reservation_code}')
        else:
            messages.success(request, '✅ کد پیگیری ثبت شد. بعد از تأیید پرداخت توسط پشتیبانی، فاکتور و کد رزرو شما صادر می‌شود.')
        return redirect(webinar.get_absolute_url())


class WebinarDiscountView(WebinarBaseMixin, View):
    """پیش‌نمایش کد تخفیف وبینار (JSON)؛ چیزی ثبت نمی‌کند."""

    def post(self, request, slug):
        webinar = self.get_webinar(slug)
        reg = _registration(request.student, webinar)
        if not reg or reg.is_cancelled or reg.is_confirmed or reg.tracking_code or webinar.is_free:
            return JsonResponse({'ok': False, 'message': 'این پرداخت دیگر قابل ویرایش نیست.'}, status=409)
        if _discount_throttled(request.student.pk):
            return JsonResponse({'ok': False, 'message': MSG_DISCOUNT_THROTTLED}, status=429)
        try:
            q = discounts.quote(request.POST.get('discount_code', ''), reg)
        except discounts.DiscountError as e:
            return JsonResponse({'ok': False, 'message': str(e)}, status=400)
        return JsonResponse({
            'ok': True, 'code': q['code'],
            'total': q['total'], 'discount': q['discount'], 'final': q['final'],
            'total_display': price_fa(q['total']),
            'discount_display': price_fa(q['discount']),
            'final_display': price_fa(q['final']),
            'message': 'کد تخفیف اعمال شد.' if q['final'] else 'کد تخفیف اعمال شد؛ مبلغی برای پرداخت نمانده است.',
        })


class WebinarInvoiceView(WebinarBaseMixin, View):
    """فاکتور JPG؛ فقط برای ثبت‌نام تأییدشده. ?download=1 → دانلود."""

    def get(self, request, slug):
        webinar = self.get_webinar(slug)
        reg = _registration(request.student, webinar)
        if not (reg and reg.is_confirmed):
            raise Http404
        data = webinar_invoice.render_invoice(reg)
        resp = HttpResponse(data, content_type='image/jpeg')
        resp['Cache-Control'] = 'private, no-store, max-age=0'
        if request.GET.get('download'):
            resp['Content-Disposition'] = f'attachment; filename="invoice-{reg.reservation_code}.jpg"'
        return resp


class WebinarCertificateView(WebinarBaseMixin, View):
    """مدرک وبینار (همیشه رایگان): نام فارسی (+ کد ملی اگر در پروفایل نیست) → صدور → دانلود."""
    template_name = 'webinar_certificate.html'

    def _reg(self, request, webinar):
        reg = _registration(request.student, webinar)
        if not (reg and reg.is_confirmed):
            raise Http404
        return reg

    def _render(self, request, webinar, reg, form=None):
        student = request.student
        mode = 'download' if reg.has_certificate else (
            'form' if reg.can_get_certificate else
            ('no_template' if not webinar.has_certificate else 'not_ready'))
        if mode == 'form' and form is None:
            form = CertificateForm(profile_code=student.national_code)
        code = student.national_code or ''
        return render(request, self.template_name, {
            'webinar': webinar, 'registration': reg, 'student': student, 'mode': mode, 'form': form,
            'profile_code': code if (code.isdigit() and len(code) == 10) else '',
            'certificate_url': reverse('core:webinar_certificate_image', args=[webinar.slug]),
            'title': 'مدرک وبینار',
        })

    def get(self, request, slug):
        webinar = self.get_webinar(slug)
        return self._render(request, webinar, self._reg(request, webinar))

    def post(self, request, slug):
        webinar = self.get_webinar(slug)
        reg = self._reg(request, webinar)
        if reg.has_certificate:
            messages.error(request, 'مدرک این وبینار قبلاً صادر شده است.')
            return redirect('core:webinar_certificate', slug=slug)
        if not reg.can_get_certificate:
            messages.error(request, 'مدرک بعد از برگزاری وبینار قابل صدور است.')
            return redirect('core:webinar_certificate', slug=slug)
        student = request.student
        form = CertificateForm(request.POST, profile_code=student.national_code)
        if not form.is_valid():
            return self._render(request, webinar, reg, form=form)
        if not form.profile_code:
            student.national_code = form.cleaned_data['national_code']
            student.save(update_fields=['national_code'])
        try:
            webinar_certificate.issue(reg, form.cleaned_data['name'])
            messages.success(request, '✅ مدرک شما صادر شد.')
        except Exception as e:
            messages.error(request, f'خطا در ساخت مدرک: {e}')
        return redirect('core:webinar_certificate', slug=slug)


class WebinarCertificateImageView(WebinarBaseMixin, View):
    """تصویر مدرک با تاریخ همین لحظه. ?download=1 → دانلود."""

    def get(self, request, slug):
        webinar = self.get_webinar(slug)
        reg = _registration(request.student, webinar)
        if not (reg and reg.is_confirmed and reg.has_certificate):
            raise Http404
        try:
            data = certificate_dates.render_with_current_date(reg.certificate_file, 'fa', erase=True)
        except (FileNotFoundError, OSError):
            raise Http404
        resp = HttpResponse(data, content_type='image/jpeg')
        resp['Cache-Control'] = 'private, no-store, max-age=0'
        if request.GET.get('download'):
            resp['Content-Disposition'] = f'attachment; filename="webinar-certificate-{slug}.jpg"'
        return resp
