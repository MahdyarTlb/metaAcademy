/* موتور بازی‌های آموزشی نمونه‌ی جشنواره — همه‌چیز سمت مرورگر؛ هیچ درخواستی به سرور نمی‌رود و چیزی ذخیره نمی‌شود.
   کشیدن‌ورها‌کردن با SortableJS (../js/vendor/Sortable.min.js) و کلیک هم همان کار را می‌کند. متن‌ها با textContent درج می‌شوند. */
(function () {
  "use strict";

  var QUESTIONS = window.FESTIVAL_QUESTIONS || [];
  var h1 = document.querySelector(".fx-page-head h1");
  if (h1 && h1.textContent.replace(/\s+/g, " ").trim() === "بازی‌های آموزشی جاوااسکریپت") {
    h1.textContent = "";
    h1.appendChild(document.createTextNode("بازی‌های آموزشی "));
    var hl = document.createElement("span"); hl.className = "hl"; hl.textContent = "برنامه‌نویسی";
    h1.appendChild(hl);
  }
  /* کارت هدیه: به‌جای آدرس سایت زیر دکمه‌ی عضویت، کد تخفیف (متن ثابت) نشان داده می‌شود */
  var urlLine = document.querySelector(".fx-cta-url");
  if (urlLine) {
    var gift = document.createElement("div");
    gift.className = "fx-gift";
    gift.innerHTML =
      '<span class="fx-gift-top"><svg class="fx-deco" width="26" height="26" aria-hidden="true"><use href="#fx-pomegranate"/></svg> هدیه‌ای از طرف ما به شما</span>' +
      '<b class="fx-gift-code" dir="ltr">YALDA</b>' +
      '<span class="fx-gift-note">به مناسبت شب یلدا؛ این کد تخفیف را هنگام عضویت و خرید در سایت استفاده کن.</span>';
    urlLine.replaceWith(gift);
  }

  var list = document.getElementById("fxList");
  if (!list || !QUESTIONS.length) return;

  var KINDS = {
    fill_blank: "تکمیل کد با کشیدن",
    order_lines: "مرتب‌سازی خطوط کد",
    match_pairs: "جفت‌کردن",
    find_bug: "باگ‌یاب",
    predict_output: "خروجی چیه؟",
    true_false: "درست / غلط"
  };
  var COLORS = ["var(--coral)", "var(--mint)", "var(--gold)", "#a78bfa", "#60a5fa"];

  var solved = 0, points = 0, firstTry = 0;
  var barFill = document.getElementById("fxBarFill");
  var progressText = document.getElementById("fxProgressText");
  var finalCard = document.getElementById("fxFinal");

  function fa(n) { return Number(n).toLocaleString("fa-IR"); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  /* متن با `کد` درون‌خطی */
  function rich(node, text) {
    String(text).split("`").forEach(function (part, i) {
      if (!part) return;
      node.appendChild(i % 2 ? el("code", null, part) : document.createTextNode(part));
    });
    return node;
  }
  function shuffle(arr, avoid) {
    var a = arr.slice(), tries = 0;
    do {
      for (var i = a.length - 1; i > 0; i--) {
        var j = Math.floor(Math.random() * (i + 1)), t = a[i]; a[i] = a[j]; a[j] = t;
      }
      tries++;
    } while (avoid && a.join("\u0001") === avoid.join("\u0001") && tries < 20);
    return a;
  }
  function chip(text) {
    var b = el("button", "fx-chip", text);
    b.type = "button";
    return b;
  }

  /* ─── تخته‌ی جایگاه‌ها: کشیدن یا کلیک بین سینی و جایگاه‌ها (برای تکمیل کد و جفت‌کردن) ─── */
  function slotBoard(slots, tray, group, onChange) {
    function refresh() {
      slots.forEach(function (s) { s.classList.toggle("is-filled", s.children.length > 0); });
      onChange();
    }
    function toTray(c) { tray.appendChild(c); refresh(); }
    function place(c) {
      var free = slots.filter(function (s) { return !s.children.length; })[0];
      if (free) { free.appendChild(c); refresh(); }
    }
    function wire(c) {
      c.addEventListener("click", function () {
        if (c.disabled) return;
        if (c.parentNode === tray) place(c); else toTray(c);
      });
    }
    if (window.Sortable) {
      var opts = { group: { name: group, pull: true, put: true }, animation: 150 };
      Sortable.create(tray, Object.assign({}, opts, { onAdd: refresh, onRemove: refresh }));
      slots.forEach(function (s) {
        Sortable.create(s, Object.assign({}, opts, {
          onAdd: function (evt) {
            [].slice.call(s.children).forEach(function (k) { if (k !== evt.item) tray.appendChild(k); });
            refresh();
          },
          onRemove: refresh
        }));
      });
    }
    return { wire: wire, refresh: refresh };
  }

  function lockChips(root) {
    [].forEach.call(root.querySelectorAll(".fx-chip"), function (c) { c.disabled = true; });
  }

  /* ─── سازنده‌ی هر نوع بازی: {isComplete, isCorrect, lock} ─── */
  var BUILD = {
    fill_blank: function (q, body) {
      var pre = el("pre", "fx-code"), slots = [];
      q.code.split("___").forEach(function (part, i, all) {
        pre.appendChild(document.createTextNode(part));
        if (i < all.length - 1) { var s = el("span", "fx-slot"); slots.push(s); pre.appendChild(s); }
      });
      var wrap = el("div", "fx-tray-wrap"), tray = el("div", "fx-tray");
      wrap.appendChild(tray);
      wrap.appendChild(el("p", "fx-hint", "تکه‌ها را بکش روی جای خالی (یا رویشان کلیک کن)."));
      body.appendChild(pre); body.appendChild(wrap);
      var board = slotBoard(slots, tray, "fb", function () { api.onChange(); });
      shuffle(q.chips).forEach(function (t) { var c = chip(t); board.wire(c); tray.appendChild(c); });
      var api = {
        onChange: function () {},
        isComplete: function () { return slots.every(function (s) { return s.children.length; }); },
        isCorrect: function () { return slots.every(function (s, i) { return s.firstChild && s.firstChild.textContent === q.answers[i]; }); },
        lock: function () { lockChips(body); }
      };
      return api;
    },

    order_lines: function (q, body) {
      var ul = el("ul", "fx-order");
      body.appendChild(ul);
      shuffle(q.lines, q.lines).forEach(function (line) {
        var li = el("li"), code = el("code", null, line);
        var up = el("button", "fx-mv", "▲"), down = el("button", "fx-mv", "▼");
        up.type = down.type = "button";
        up.setAttribute("aria-label", "بالا"); down.setAttribute("aria-label", "پایین");
        up.onclick = function () { if (li.previousElementSibling) ul.insertBefore(li, li.previousElementSibling); };
        down.onclick = function () { if (li.nextElementSibling) ul.insertBefore(li.nextElementSibling, li); };
        li.appendChild(code); li.appendChild(up); li.appendChild(down);
        ul.appendChild(li);
      });
      body.appendChild(el("p", "fx-hint", "خطوط را بکش یا با دکمه‌های ▲▼ جابه‌جا کن."));
      if (window.Sortable) Sortable.create(ul, { animation: 150, filter: ".fx-mv", preventOnFilter: false });
      return {
        isComplete: function () { return true; },
        isCorrect: function () {
          return [].map.call(ul.querySelectorAll("code"), function (c) { return c.textContent; }).join("\n") === q.lines.join("\n");
        },
        lock: function () {
          [].forEach.call(ul.querySelectorAll(".fx-mv"), function (b) { b.disabled = true; });
          if (window.Sortable && Sortable.get(ul)) Sortable.get(ul).option("disabled", true);
        }
      };
    },

    match_pairs: function (q, body) {
      var box = el("div", "fx-pairs"), slots = [];
      q.pairs.forEach(function (p, i) {
        var row = el("div", "fx-pair"), slot = el("div", "fx-slot");
        row.style.setProperty("--pc", COLORS[i % COLORS.length]);
        row.appendChild(el("div", "fx-pair-left" + (q.leftFa ? " is-fa" : ""), p.left));
        row.appendChild(el("div", "fx-pair-link"));
        row.appendChild(slot); slots.push(slot); box.appendChild(row);
      });
      var wrap = el("div", "fx-tray-wrap"), tray = el("div", "fx-tray");
      wrap.appendChild(tray);
      wrap.appendChild(el("p", "fx-hint", "خروجی‌ها را بکش جلوی عبارت درستشان."));
      body.appendChild(box); body.appendChild(wrap);
      var board = slotBoard(slots, tray, "mp", function () { api.onChange(); });
      shuffle(q.pairs.map(function (p) { return p.right; })).forEach(function (t) { var c = chip(t); board.wire(c); tray.appendChild(c); });
      var api = {
        onChange: function () {},
        isComplete: function () { return slots.every(function (s) { return s.children.length; }); },
        isCorrect: function () { return slots.every(function (s, i) { return s.firstChild && s.firstChild.textContent === q.pairs[i].right; }); },
        lock: function () { lockChips(body); }
      };
      return api;
    },

    find_bug: function (q, body) {
      var box = el("div", "fx-bugs"), sel = null, btns = [];
      q.lines.forEach(function (line, i) {
        var b = el("button", "fx-bug");
        b.type = "button";
        b.appendChild(el("span", null, String(i + 1)));
        b.appendChild(el("code", null, line));
        b.onclick = function () {
          sel = i;
          btns.forEach(function (x, j) { x.classList.toggle("is-selected", j === i); });
        };
        btns.push(b); box.appendChild(b);
      });
      body.appendChild(box);
      return {
        isComplete: function () { return sel !== null; },
        isCorrect: function () { return sel === q.bug; },
        lock: function () { btns.forEach(function (b) { b.disabled = true; }); }
      };
    },

    predict_output: function (q, body) { return choice(q, body, false); },
    true_false: function (q, body) { return choice(q, body, true); }
  };

  function choice(q, body, tf) {
    if (q.code) body.appendChild(el("pre", "fx-code", q.code));
    var box = el("div", "fx-opts" + (tf ? " is-tf" : "")), sel = null, btns = [];
    q.options.forEach(function (t, i) {
      var b = el("button", "fx-opt" + (tf ? "" : " is-code"), t);
      b.type = "button";
      b.onclick = function () { sel = i; btns.forEach(function (x, j) { x.classList.toggle("is-selected", j === i); }); };
      btns.push(b); box.appendChild(b);
    });
    body.appendChild(box);
    return {
      isComplete: function () { return sel !== null; },
      isCorrect: function () { return sel === q.answer; },
      lock: function () { btns.forEach(function (b) { b.disabled = true; }); }
    };
  }

  /* ─── کارت هر سوال ─── */
  function card(q, index) {
    var c = el("article", "fx-card"), top = el("div", "fx-card-top");
    top.appendChild(el("span", "fx-num", fa(index + 1)));
    if (q.topic) top.appendChild(el("span", "fx-topic", q.topic));
    top.appendChild(el("span", "fx-kind", KINDS[q.type] || q.type));
    c.appendChild(top);
    c.appendChild(rich(el("p", "fx-prompt"), q.prompt));

    var body = el("div", "fx-body");
    c.appendChild(body);
    var game = BUILD[q.type](q, body);

    var actions = el("div", "fx-actions");
    var check = el("button", "btn btn-primary btn-small", "بررسی پاسخ");
    check.type = "button";
    var reveal = el("button", "btn btn-ghost btn-small", "نمایش پاسخ");
    reveal.type = "button"; reveal.hidden = true;
    actions.appendChild(check); actions.appendChild(reveal);
    var fb = el("p", "fx-feedback"); fb.hidden = true;
    c.appendChild(actions); c.appendChild(fb);

    var wrong = 0, done = false;

    function say(kind, nodes) {
      fb.className = "fx-feedback " + kind;
      fb.textContent = "";
      nodes.forEach(function (n) { fb.appendChild(n); });
      fb.hidden = false;
    }
    function finish(gained, intro) {
      done = true;
      game.lock();
      body.classList.remove("is-wrong"); body.classList.add("is-locked");
      c.classList.add("is-solved");
      check.hidden = reveal.hidden = true;
      var ex = rich(el("span", "fx-explain"), q.explain);
      say("is-ok", [document.createTextNode(intro + " "), ex]);
      solved++; points += gained; if (gained === 10) firstTry++;
      updateProgress();
    }

    check.onclick = function () {
      if (done) return;
      if (!game.isComplete()) {
        wrong++;   /* تلاش ناقص هم حساب می‌شود تا کسی گیر نکند */
        say("is-bad", [document.createTextNode("اول جواب را کامل کن. اگر نمی‌دانی، دکمه‌ی «نمایش پاسخ» را بزن.")]);
        if (wrong >= 2) reveal.hidden = false;
        return;
      }
      if (game.isCorrect()) {
        finish(wrong === 0 ? 10 : 5, wrong === 0 ? "✓ آفرین، همان دفعه‌ی اول!" : "✓ درست شد!");
      } else {
        wrong++;
        body.classList.add("is-wrong");
        c.classList.remove("is-shake"); void c.offsetWidth; c.classList.add("is-shake");
        say("is-bad", [document.createTextNode("✗ هنوز درست نیست. "), rich(el("span"), q.hint)]);
        if (wrong >= 2) reveal.hidden = false;
      }
    };
    reveal.onclick = function () {
      if (done) return;
      finish(0, "پاسخ: " + q.reveal + ".");
    };
    /* هر تغییر در جواب، حالت قرمز قبلی را برمی‌دارد */
    game.onChange = function () { body.classList.remove("is-wrong"); };
    body.addEventListener("click", function () { body.classList.remove("is-wrong"); });
    return c;
  }

  function setText(sel, txt) {
    var n = finalCard && finalCard.querySelector(sel);
    if (n) n.textContent = txt;
  }

  function updateProgress() {
    var total = QUESTIONS.length;
    barFill.style.width = Math.round((solved / total) * 100) + "%";
    progressText.textContent = "";
    progressText.appendChild(document.createTextNode(fa(solved) + " از " + fa(total) + " · "));
    progressText.appendChild(el("span", "fx-pts", fa(points) + " امتیاز"));
    if (solved === total && finalCard) {
      setText("[data-score]", fa(points) + " از " + fa(total * 10));
      setText("[data-first]", fa(firstTry) + " از " + fa(total));
      var pct = points / (total * 10), msg;
      if (pct >= 0.8) msg = "عالی بودی! دست‌گرمی‌ات خوب است؛ آماده‌ای برای مسیر جدی‌تر.";
      else if (pct >= 0.5) msg = "خوب بود! با کمی تمرین حرفه‌ای می‌شوی؛ و تمرین، همان کاری است که پارس ایکس را برایش ساخته‌ایم.";
      else msg = "اشکالی ندارد! یادگیری از همین اشتباه‌ها شروع می‌شود؛ پارس ایکس دقیقاً برای همین ساخته شده است.";
      setText("[data-msg]", msg);
      finalCard.classList.add("is-show");
      confetti();
      setTimeout(function () { finalCard.scrollIntoView({ behavior: "smooth", block: "start" }); }, 450);
    }
  }

  /* بارانِ نمادهای شب یلدا و روز مرد؛ برای کسانی که انیمیشن کم می‌خواهند نمایش داده نمی‌شود */
  function confetti() {
    var box = document.getElementById("fxConfetti");
    if (!box || (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches)) return;
    var NS = "http://www.w3.org/2000/svg", syms = ["fx-pomegranate", "fx-pistachio", "fx-watermelon", "fx-mustache"];
    box.textContent = "";
    for (var i = 0; i < 28; i++) {
      var s = document.createElementNS(NS, "svg"), u = document.createElementNS(NS, "use"), w = 22 + Math.random() * 26;
      u.setAttribute("href", "#" + syms[i % syms.length]);
      s.appendChild(u);
      s.setAttribute("width", w); s.setAttribute("height", w * 0.8);
      s.setAttribute("class", "fx-conf");
      s.style.left = (Math.random() * 96) + "%";
      s.style.setProperty("--dur", (3.2 + Math.random() * 2.6) + "s");
      s.style.setProperty("--del", (Math.random() * 1.4) + "s");
      s.style.setProperty("--rot", (Math.random() * 540 - 270) + "deg");
      box.appendChild(s);
    }
    setTimeout(function () { box.textContent = ""; }, 8500);
  }

  QUESTIONS.forEach(function (q, i) { list.appendChild(card(q, i)); });
  updateProgress();

  var again = document.getElementById("fxAgain");
  if (again) again.onclick = function () { location.reload(); };
})();
