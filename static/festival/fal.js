/* فال حافظ (مودال) — کاملاً سمت مرورگر؛ چیزی ذخیره یا ارسال نمی‌شود. متن‌ها با textContent درج می‌شوند. */
(function () {
  "use strict";
  var DATA = window.FESTIVAL_HAFEZ || [];
  var modal = document.getElementById("fxFal");
  var openers = document.querySelectorAll("[data-fal-open]");
  if (!modal || !openers.length || !DATA.length) return;

  var $ = function (s) { return modal.querySelector(s); };
  var box = $(".fx-modal-box"), side = $(".fx-fal-side"), medal = $(".fx-fal-medal");
  var go = $("[data-fal-go]"), hint = $("[data-fal-hint]");
  var out = $("[data-fal-out]"), title = $("[data-fal-title]"), beyts = $("[data-fal-beyts]");
  var tabir = $("[data-fal-tabir]"), alt = $("[data-fal-alt]"), copy = $("[data-fal-copy]");
  var bag = [], current = null, busy = false, lastFocus = null, timer = null;

  /* کادر «اگه حافظ برنامه‌نویس بود…» زیر تعبیر اصلی ساخته می‌شود */
  var dev = document.createElement("div");
  dev.className = "fx-dev";
  dev.hidden = true;
  dev.innerHTML = '<div class="fx-dev-head"><span class="fx-dev-ico" aria-hidden="true">&lt;/&gt;</span><b>اگه حافظ برنامه‌نویس بود…</b><small>صرفاً جنبه‌ی سرگرمی 😄</small></div><p class="fx-dev-text" data-fal-dev></p>';
  var devText = dev.querySelector("[data-fal-dev]");
  var tabirBox = tabir.parentNode;
  tabirBox.parentNode.insertBefore(dev, tabirBox.nextSibling);

  function fa(n) { return Number(n).toLocaleString("fa-IR"); }
  function next() {
    if (!bag.length) {
      bag = DATA.map(function (_, i) { return i; });
      for (var i = bag.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)), t = bag[i]; bag[i] = bag[j]; bag[j] = t; }
    }
    return DATA[bag.pop()];
  }
  function show(f) {
    current = f;
    title.textContent = "حافظ شیرازی · غزل " + fa(f.n);
    beyts.textContent = "";
    f.b.forEach(function (pair, i) {
      var row = document.createElement("div");
      row.className = "fx-beyt";
      row.style.setProperty("--d", (i * 0.25 + 0.05) + "s");
      pair.forEach(function (h) { var s = document.createElement("span"); s.textContent = h; row.appendChild(s); });
      beyts.appendChild(row);
    });
    tabir.textContent = f.t || "";
    alt.textContent = f.a || "";
    alt.hidden = !f.a;
    devText.textContent = f.p || "";
    dev.hidden = !f.p;
    side.hidden = true;
    out.hidden = false;
    out.classList.remove("is-in"); void out.offsetWidth; out.classList.add("is-in");
    box.scrollTop = 0;
  }
  function draw() {
    if (busy) return;
    busy = true;
    out.hidden = true; side.hidden = false;
    hint.textContent = "در حال گشودن دیوان…";
    go.disabled = true;
    medal.classList.add("is-shaking");
    timer = setTimeout(function () {
      medal.classList.remove("is-shaking");
      show(next());
      hint.textContent = "نیتت را در دل بگو، بعد روی دکمه بزن.";
      go.disabled = false; busy = false;
    }, 1100);
  }
  function reset() {
    clearTimeout(timer); busy = false;
    medal.classList.remove("is-shaking");
    go.disabled = false;
    hint.textContent = "نیتت را در دل بگو، بعد روی دکمه بزن.";
    side.hidden = false; out.hidden = true;
  }
  function open() {
    lastFocus = document.activeElement;
    reset();
    modal.hidden = false;
    document.body.classList.add("fx-lock");
    requestAnimationFrame(function () { modal.classList.add("is-open"); go.focus(); });
  }
  function close() {
    clearTimeout(timer);
    modal.classList.remove("is-open");
    modal.hidden = true;
    document.body.classList.remove("fx-lock");
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  [].forEach.call(openers, function (b) { b.addEventListener("click", open); });
  [].forEach.call(modal.querySelectorAll("[data-fal-close]"), function (b) { b.addEventListener("click", close); });
  go.addEventListener("click", draw);
  $("[data-fal-again]").addEventListener("click", draw);
  document.addEventListener("keydown", function (e) {
    if (modal.hidden) return;
    if (e.key === "Escape") { close(); return; }
    if (e.key === "Tab") {   /* نگه‌داشتن فوکوس داخل مودال */
      var f = [].filter.call(modal.querySelectorAll("button"), function (b) { return !b.disabled && b.offsetParent !== null; });
      if (!f.length) return;
      var first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  copy.addEventListener("click", function () {
    if (!current) return;
    var text = current.b.map(function (p) { return p.join("\n"); }).join("\n\n") + "\n— حافظ شیرازی\n\nتعبیر: " + (current.t || "") + (current.p ? "\n\nاگه حافظ برنامه‌نویس بود: " + current.p : "");
    var done = function () { var o = copy.textContent; copy.textContent = "کپی شد ✓"; setTimeout(function () { copy.textContent = o; }, 1500); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, done);
    else {
      var ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); } catch (e) {} document.body.removeChild(ta); done();
    }
  });
})();
