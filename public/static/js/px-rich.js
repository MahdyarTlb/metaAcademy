/* رندر مشترک متن مأموریت (سایت + پیش‌نمایش ادمین).
   متن خام هیچ‌وقت تغییر نمی‌کند؛ فقط موقع نمایش به HTML امن تبدیل می‌شود.
   نشانه‌گذاری:
     `کد`            → کد درون‌خطی (چپ‌به‌راست، ایزوله)
     ```...```        → بلوک کد چندخطی
     **پررنگ**        → پررنگ
     خط شروع با «- » → فهرست نقطه‌ای،  «1. » → فهرست شماره‌دار
     خط خالی          → پاراگراف جدید
   کلمات لاتین بدون بک‌تیک هم ایزوله می‌شوند تا علامت‌ها جابه‌جا نشوند. */
(function () {
  'use strict';
  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  // یک عبارت لاتین پشت‌سرهم (مثل Ali Arezoomandi یا Windows 10) باید «یک تکه» ایزوله شود؛
  // اگر هر کلمه جدا ایزوله شود، در جمله‌ی فارسی ترتیب کلمه‌ها برعکس دیده می‌شود.
  // عبارت تا رسیدن به حرف فارسی/عربی یا ** ادامه دارد.
  var LATIN_RUN = /(?:\d+(?:\.\d+)?[ \t]*)?[A-Za-z_$](?:(?:(?!\*\*)[^\u0590-\u08FF\u200C-\u200F\uFB1D-\uFEFF\n])*(?:(?!\*\*)[A-Za-z0-9_$)\]}%+#]))?/g;

  function count(s, ch) { return s.split(ch).length - 1; }

  // پرانتز یا براکتی که بازشدنش بیرون از عبارت است، جزو عبارت حساب نمی‌شود
  function trimRun(run) {
    var pairs = { ')': '(', ']': '[', '}': '{' };
    for (;;) {
      var last = run.charAt(run.length - 1);
      if (pairs[last] && count(run, last) > count(run, pairs[last])) run = run.slice(0, -1);
      else if (/[A-Za-z0-9_$)\]}%+#]/.test(last)) return run;
      else run = run.slice(0, -1);
    }
  }

  function isolateLatin(text) {
    var out = '', done = 0, m;
    LATIN_RUN.lastIndex = 0;
    while ((m = LATIN_RUN.exec(text))) {
      var start = m.index, end = start + trimRun(m[0]).length;
      // متن داخل کوتیشن ("Hello, World!") همراه کوتیشن‌هایش یک تکه است
      var quote = text.charAt(start - 1);
      if (quote === '"' || quote === "'") {
        var close = /^[!?.…]*["']/.exec(text.slice(end));
        if (close && close[0].slice(-1) === quote) { start -= 1; end += close[0].length; }
      }
      out += esc(text.slice(done, start)) + '<bdi dir="ltr">' + esc(text.slice(start, end)) + '</bdi>';
      done = LATIN_RUN.lastIndex = end;
    }
    return out + esc(text.slice(done));
  }

  function inline(raw) {
    var parts = String(raw).split('`'), out = '';
    var unclosed = parts.length % 2 === 0;   // بک‌تیک بسته‌نشده → همان‌طور که هست نمایش داده شود
    for (var i = 0; i < parts.length; i++) {
      if (i % 2 === 1 && !(unclosed && i === parts.length - 1)) {
        out += '<code dir="ltr">' + esc(parts[i]) + '</code>';
      } else {
        var t = (i % 2 === 1 ? '`' : '') + parts[i];
        out += isolateLatin(t).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
      }
    }
    return out;
  }
  function render(text) {
    var src = String(text || '').replace(/\r\n?/g, '\n');
    var lines = src.split('\n'), html = '', list = null, i = 0;
    function closeList() { if (list) { html += '</' + list + '>'; list = null; } }
    while (i < lines.length) {
      var line = lines[i];
      if (/^\s*```/.test(line)) {
        var buf = []; i++;
        while (i < lines.length && !/^\s*```/.test(lines[i])) { buf.push(lines[i]); i++; }
        i++; closeList();
        html += '<pre class="px-code" dir="ltr"><code>' + esc(buf.join('\n')) + '</code></pre>';
        continue;
      }
      var m;
      if ((m = /^\s*[-•*]\s+(.*)$/.exec(line))) {
        if (list !== 'ul') { closeList(); html += '<ul>'; list = 'ul'; }
        html += '<li>' + inline(m[1]) + '</li>';
      } else if ((m = /^\s*(?:\d+|[۰-۹]+)[.)]\s+(.*)$/.exec(line))) {
        if (list !== 'ol') { closeList(); html += '<ol>'; list = 'ol'; }
        html += '<li>' + inline(m[1]) + '</li>';
      } else if (line.trim()) {
        closeList(); html += '<p>' + inline(line.trim()) + '</p>';
      } else { closeList(); }
      i++;
    }
    closeList();
    return html;
  }
  window.PXRich = { render: render, escape: esc };
})();
