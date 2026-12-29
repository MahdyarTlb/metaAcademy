/* اسلایدر مدرسین: swipe در موبایل + کلیدهای جهت‌دار (به اسلایدر موجود در home.html وصل می‌شود و چیزی از آن را عوض نمی‌کند) */
(function () {
  'use strict';
  var box = document.querySelector('.instructor-slider-container');
  var next = document.getElementById('nextInstructor');
  var prev = document.getElementById('prevInstructor');
  if (!box || !next || !prev) return;

  var x0 = null, y0 = null;
  box.addEventListener('touchstart', function (e) {
    var t = e.touches[0]; x0 = t.clientX; y0 = t.clientY;
  }, { passive: true });
  box.addEventListener('touchend', function (e) {
    if (x0 === null) return;
    var t = e.changedTouches[0], dx = t.clientX - x0, dy = t.clientY - y0;
    x0 = null;
    if (Math.abs(dx) < 45 || Math.abs(dx) < Math.abs(dy) * 1.2) return;   // حرکت کوتاه یا بیشتر عمودی = اسکرول
    // صفحه راست‌به‌چپ است: کارت بعدی از سمت چپ می‌آید، پس کشیدن انگشت به راست = مدرس بعدی
    (dx > 0 ? next : prev).click();
  }, { passive: true });

  box.setAttribute('tabindex', '0');
  box.setAttribute('aria-roledescription', 'carousel');
  box.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowLeft') next.click();
    else if (e.key === 'ArrowRight') prev.click();
  });
})();
