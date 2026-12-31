/* ═══════════════════════════════════════════════════════
   هسته‌ی فرانت‌اند گیمیفیکیشن (صفحه‌ی جلسه)

   - تب‌ها (با لینک مستقیم #missions / #quiz / #twin و صفحه‌کلید)
   - نوار وضعیت بازیکن
   - کلاینت API (CSRF، خطاها)
   - ثبت پنل‌ها: هر مرحله‌ی بعدی یک فایل جدا است که با
     ParseXGame.registerPanel('missions' | 'quiz' | 'twin', {...}) پنل را جایگزین می‌کند.

   همه‌ی متن‌های پویا با textContent درج می‌شوند (بدون innerHTML) تا XSS ممکن نباشد.
   ═══════════════════════════════════════════════════════ */
(function () {
  'use strict';

  var configEl = document.getElementById('game-config');
  var root = document.getElementById('gm-root');
  if (!configEl || !root) return;

  var config;
  try { config = JSON.parse(configEl.textContent); } catch (e) { return; }
  if (!config.enabled) return;

  // تبِ بدون دکمه (مثلاً مأموریت در جلسه‌ای که مأموریت ندارد) وجود ندارد
  var TABS = ['video', 'missions', 'quiz', 'twin'].filter(function (tab) {
    return !!root.querySelector('[data-tab="' + tab + '"]');
  });
  var DIGITS = '۰۱۲۳۴۵۶۷۸۹';

  // ─── ابزارهای کمکی ───
  function fa(value) {
    return String(value).replace(/\d/g, function (d) { return DIGITS[d]; });
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
    return node;
  }

  function getCookie(name) {
    var match = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'));
    return match ? decodeURIComponent(match[1]) : '';
  }

  function ApiError(code, message, status, extra) {
    this.name = 'ApiError';
    this.code = code;
    this.message = message;
    this.status = status;
    this.retryAfter = extra && extra.retry_after ? extra.retry_after : 0;
    this.limit = extra && extra.limit ? extra.limit : 0;
  }
  ApiError.prototype = Object.create(Error.prototype);

  function request(url, options) {
    options = options || {};
    var headers = { 'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest' };
    var init = { method: options.method || 'GET', headers: headers, credentials: 'same-origin' };
    if (options.body !== undefined) {
      headers['Content-Type'] = 'application/json';
      headers['X-CSRFToken'] = getCookie('csrftoken');
      init.body = JSON.stringify(options.body);
    }
    return fetch(url, init).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (data) {
        if (!response.ok) {
          var failure = new ApiError(data.error || 'http_' + response.status,
            data.message || 'خطایی رخ داد. دوباره تلاش کن.', response.status, data);
          if (failure.code === 'rate_limited') showRateLimit(failure.retryAfter || 60, failure.limit);
          throw failure;
        }
        return data;
      });
    }, function () {
      throw new ApiError('network', 'اتصال به سرور برقرار نشد. اینترنتت را بررسی کن.', 0);
    });
  }

  function urlFor(name, id) {
    var template = config.urls[name];
    return id === undefined ? template : template.replace('{id}', encodeURIComponent(id));
  }

  // ─── رویدادها ───
  var listeners = {};
  function on(name, fn) { (listeners[name] = listeners[name] || []).push(fn); }
  function emit(name, payload) {
    (listeners[name] || []).forEach(function (fn) {
      try { fn(payload); } catch (e) { if (window.console) console.error(e); }
    });
  }

  // ─── نوار وضعیت ───
  function setText(key, value) {
    var node = root.querySelector('[data-gm="' + key + '"]');
    if (node) node.textContent = value;
  }

  function renderProfile(profile) {
    if (!profile) return;
    var previous = config.profile;
    var previousLevel = previous ? previous.level : 0;
    config.profile = profile;
    setText('avatar', profile.icon || '🧭');
    var avatar = root.querySelector('[data-gm="avatar"]');
    if (avatar) avatar.setAttribute('data-tier', String(profile.tier || 1));
    setText('level', 'سطح ' + fa(profile.level) + ' — ' + profile.title);
    setText('xp', fa(profile.xp) + (profile.next_level_xp ? ' / ' + fa(profile.next_level_xp) : '') + ' XP');
    setText('xp-next', profile.is_max
      ? 'به بالاترین سطح رسیدی 👑'
      : fa(profile.xp_to_next) + ' XP تا سطح ' + fa(profile.level + 1));
    setText('streak', fa(profile.streak_days));
    setText('solved', fa(profile.solved_challenges));
    var bar = root.querySelector('[data-gm="bar"]');
    if (bar) bar.style.width = Math.max(0, Math.min(100, profile.percent)) + '%';
    var track = root.querySelector('.gm-bar');
    if (track) track.setAttribute('aria-valuenow', String(profile.percent));
    if (previousLevel && profile.level > previousLevel) {
      emit('levelup', { from: previousLevel, to: profile.level, profile: profile });
      setTimeout(function () { showLevelUp(previous, profile); }, 500);   // اول نتیجه‌ی جواب دیده شود
    } else if (previousLevel && profile.level < previousLevel) {
      // XP کم شد (مثلاً خرید راهنما) و از مرز سطح پایین‌تر رفت
      emit('leveldown', { from: previousLevel, to: profile.level, profile: profile });
      setTimeout(function () { showLevelDown(previous, profile); }, 500);
    }
  }

  // ─── مودال‌ها (ارتقای سطح و نشان تازه) — با صف، تا همزمان فقط یکی باز باشد ───
  var modalOpen = false;
  var modalQueue = [];

  function confettiPieces(parent) {
    var colors = ['#ff8a5c', '#ffc857', '#5eead4', '#a78bfa', '#ff7a7a'];
    for (var i = 0; i < 28; i++) {
      var piece = el('i', 'gm-confetti');
      piece.style.left = (Math.random() * 100) + '%';
      piece.style.background = colors[i % colors.length];
      piece.style.animationDelay = (Math.random() * 0.6) + 's';
      piece.style.animationDuration = (1.6 + Math.random() * 1.4) + 's';
      parent.appendChild(piece);
    }
  }

  function rainDrops(parent) {
    for (var i = 0; i < 22; i++) {
      var drop = el('i', 'gm-rain');
      drop.style.left = (Math.random() * 100) + '%';
      drop.style.animationDelay = (Math.random() * 1.2) + 's';
      drop.style.animationDuration = (1.1 + Math.random() * 1.1) + 's';
      parent.appendChild(drop);
    }
  }

  // build(box) محتوا را داخل جعبه می‌چیند و متن دکمه‌ی بستن را برمی‌گرداند
  function openModal(kind, build) {
    if (modalOpen) { modalQueue.push([kind, build]); return; }
    modalOpen = true;
    var previousFocus = document.activeElement;
    var overlay = el('div', 'gm-modal-overlay');
    var box = el('div', 'gm-modal is-' + kind);
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-labelledby', 'gm-modal-title');
    if (kind === 'level' || kind === 'badge') confettiPieces(box);   // کانفتی فقط برای جشن
    if (kind === 'down') rainDrops(box);                             // باران برای افت سطح
    var closeText = build(box);

    var close = el('button', 'gm-modal-btn', closeText || 'ادامه');
    close.type = 'button';
    box.appendChild(close);
    overlay.appendChild(box);
    document.body.appendChild(overlay);
    document.body.classList.add('gm-modal-lock');
    if (window.PXIcons) window.PXIcons.decorate(overlay);

    var done = function () {
      document.removeEventListener('keydown', onKey, true);
      overlay.remove();
      document.body.classList.remove('gm-modal-lock');
      modalOpen = false;
      if (previousFocus && previousFocus.focus && document.body.contains(previousFocus)) previousFocus.focus();
      var next = modalQueue.shift();
      if (next) openModal(next[0], next[1]);
    };
    var onKey = function (event) {
      if (event.key === 'Escape') { event.preventDefault(); done(); }
      else if (event.key === 'Tab') { event.preventDefault(); close.focus(); }   // فوکوس داخل مودال می‌ماند
    };
    document.addEventListener('keydown', onKey, true);
    close.addEventListener('click', done);
    overlay.addEventListener('click', function (event) { if (event.target === overlay) done(); });
    close.focus();
  }

  function showLevelUp(previous, profile) {
    openModal('level', function (box) {
      var evolved = !!previous && previous.tier < profile.tier;
      var icons = el('div', 'gm-modal-icons');
      if (evolved) {
        icons.appendChild(el('span', 'gm-modal-old', previous.icon));
        icons.appendChild(el('span', 'gm-modal-arrow', '←'));
      }
      icons.appendChild(el('span', 'gm-modal-icon', profile.icon));
      box.appendChild(icons);
      box.appendChild(el('div', 'gm-modal-kicker', 'ارتقای سطح 🎉'));
      var title = el('h2', 'gm-modal-title', 'تبریک! به سطح ' + fa(profile.level) + ' رسیدی');
      title.id = 'gm-modal-title';
      box.appendChild(title);
      box.appendChild(el('div', 'gm-modal-rank', profile.title));
      box.appendChild(el('p', 'gm-modal-text', evolved
        ? 'همزاد دیجیتالت تکامل پیدا کرد! نتیجه‌ی تمرین‌های مداومته؛ همین‌طور ادامه بده.'
        : 'تلاش‌هات نتیجه داد و همزادت قوی‌تر شد. همین‌طور ادامه بده!'));
      box.appendChild(el('p', 'gm-modal-sub', profile.is_max
        ? 'به بالاترین سطح رسیدی 👑'
        : fa(profile.xp_to_next) + ' XP تا سطح ' + fa(profile.level + 1)));
      return 'ادامه می‌دم';
    });
  }

  function showLevelDown(previous, profile) {
    openModal('down', function (box) {
      var devolved = !!previous && previous.tier > profile.tier;
      var icons = el('div', 'gm-modal-icons');
      if (devolved) {
        icons.appendChild(el('span', 'gm-modal-old', previous.icon));
        icons.appendChild(el('span', 'gm-modal-arrow gm-modal-arrow-down', '←'));
      }
      icons.appendChild(el('span', 'gm-modal-icon', profile.icon));
      box.appendChild(icons);
      box.appendChild(el('div', 'gm-modal-kicker', 'افت سطح 📉'));
      var title = el('h2', 'gm-modal-title', 'اوه نه! به سطح ' + fa(profile.level) + ' سقوط کردی');
      title.id = 'gm-modal-title';
      box.appendChild(title);
      box.appendChild(el('div', 'gm-modal-rank', profile.title));
      box.appendChild(el('p', 'gm-modal-text', devolved
        ? 'همزاد دیجیتالت یک مرحله پسرفت کرد و حسابی ناراحته 😢 هزینه‌ی راهنما XP تو را از مرز سطح قبلی پایین‌تر برد.'
        : 'XP تو از مرز سطح ' + fa(from) + ' پایین‌تر رفت و همزادت کمی غمگین شد 😢'));
      box.appendChild(el('p', 'gm-modal-sub', fa(profile.xp_to_next) +
        ' XP تا برگشت به سطح ' + fa(profile.level + 1) + ' — با حل مأموریت و کوییز جبران کن.'));
      return 'جبران می‌کنم';
    });
  }

  function showBadges(badges) {
    openModal('badge', function (box) {
      var many = badges.length > 1;
      var row = el('div', 'gm-modal-badges');
      badges.forEach(function (b) { row.appendChild(el('span', 'gm-modal-badge', b.icon || '🏅')); });
      box.appendChild(row);
      box.appendChild(el('div', 'gm-modal-kicker', many ? 'نشان‌های جدید 🏅' : 'نشان جدید 🏅'));
      var title = el('h2', 'gm-modal-title', many
        ? 'آفرین! ' + fa(badges.length) + ' نشان تازه گرفتی'
        : 'آفرین! نشان «' + badges[0].title + '» رو گرفتی');
      title.id = 'gm-modal-title';
      box.appendChild(title);
      if (many) {
        var list = el('ul', 'gm-modal-list');
        badges.forEach(function (b) {
          var li = el('li');
          li.appendChild(el('b', null, b.title));
          if (b.description) li.appendChild(document.createTextNode(' — ' + b.description));
          list.appendChild(li);
        });
        box.appendChild(list);
      } else if (badges[0].description) {
        box.appendChild(el('p', 'gm-modal-text', badges[0].description));
      }
      box.appendChild(el('p', 'gm-modal-sub', 'می‌تونی همه‌ی نشان‌هات رو توی تب «همزاد من» ببینی.'));
      return 'عالیه';
    });
  }

  // سقف تعداد در دقیقه: مودال هشدار با شمارش معکوس
  var rateLimitActive = false;
  function showRateLimit(seconds, limit) {
    if (rateLimitActive) return;            // چند درخواست ردشده پشت‌سرهم، فقط یک مودال
    rateLimitActive = true;
    openModal('warn', function (box) {
      box.appendChild(el('div', 'gm-modal-icons gm-modal-icon', '⏱'));
      box.appendChild(el('div', 'gm-modal-kicker', 'کمی آهسته‌تر'));
      var title = el('h2', 'gm-modal-title', 'از سقف مجاز در دقیقه عبور کردی');
      title.id = 'gm-modal-title';
      box.appendChild(title);
      box.appendChild(el('p', 'gm-modal-text', 'در هر دقیقه حداکثر ' + (limit ? fa(limit) + ' ' : '') +
        'پاسخ ثبت می‌شود. پیش از ارسال بعدی، چند لحظه به جواب فکر کن.'));
      var count = el('p', 'gm-modal-count');
      box.appendChild(count);
      var left = seconds;
      var tick = function () {
        if (!document.body.contains(count)) { rateLimitActive = false; return; }
        if (left > 0) {
          count.textContent = 'لطفاً ' + fa(left) + ' ثانیه صبر کن';
          left -= 1;
          setTimeout(tick, 1000);
        } else {
          count.textContent = 'حالا می‌تونی دوباره تلاش کنی ✓';
          count.className = 'gm-modal-count is-ready';
        }
      };
      setTimeout(tick, 0);                 // بعد از اضافه‌شدن مودال به صفحه شروع می‌شود
      return 'باشه، صبر می‌کنم';
    });
  }

  // نشان‌های تازه بعد از هر پاسخ (کوییز یا مأموریت)؛ بعد از مودال سطح نشان داده می‌شوند
  function celebrateBadges(result) {
    if (result && result.new_badges && result.new_badges.length) {
      emit('badge', result.new_badges);
      setTimeout(function () { showBadges(result.new_badges); }, 700);
    }
  }

  // ─── شمارنده‌ی روی تب ───
  function setTabCount(tab, text) {
    var node = root.querySelector('[data-gm-count="' + tab + '"]');
    if (node) node.textContent = text || '';
  }

  // ─── وضعیت‌های عمومی پنل ───
  function stateBox(icon, title, text, retry) {
    var box = el('div', 'gm-state');
    box.appendChild(el('div', 'gm-state-icon', icon));
    box.appendChild(el('h3', null, title));
    if (text) box.appendChild(el('p', null, text));
    if (retry) {
      var button = el('button', 'gm-retry', 'تلاش دوباره');
      button.type = 'button';
      button.addEventListener('click', retry);
      box.appendChild(button);
    }
    return box;
  }

  function showLoading(container) {
    var box = el('div', 'gm-skeleton');
    box.setAttribute('aria-busy', 'true');
    for (var i = 0; i < 3; i++) box.appendChild(el('span'));
    clear(container).appendChild(box);
  }

  function showError(container, error, retry) {
    var locked = error.code === 'session_locked';
    var login = error.status === 401;
    clear(container).appendChild(stateBox(
      locked ? '🔒' : '⚠️',
      locked ? 'این بخش هنوز باز نشده' : login ? 'نشست شما تمام شده' : 'مشکلی پیش آمد',
      error.message,
      locked || login ? null : retry));
  }

  // ─── پنل‌ها ───
  var panels = {};      // نام → {init(container, game), show(container, game)}
  var inited = {};

  function registerPanel(name, handlers) {
    panels[name] = handlers;
    inited[name] = false;
    // اگر پنل همین الان باز است (فایل دیرتر لود شده)، دوباره رندر شود
    if (current === name) activate(name);
  }

  function panelEl(name) { return root.querySelector('[data-panel="' + name + '"]'); }

  // ─── تب‌ها ───
  var current = null;

  function normalize(name) {
    name = String(name || '').replace(/^#/, '');
    return TABS.indexOf(name) >= 0 ? name : 'video';
  }

  function activate(name) {
    var container = panelEl(name);
    var handlers = panels[name];
    if (!container || !handlers) return;
    if (!inited[name]) {
      inited[name] = true;
      if (handlers.init) handlers.init(container, game);
    }
    if (handlers.show) handlers.show(container, game);
  }

  function showTab(name, options) {
    name = normalize(name);
    current = name;
    TABS.forEach(function (tab) {
      var button = root.querySelector('[data-tab="' + tab + '"]');
      var panel = panelEl(tab);
      var selected = tab === name;
      if (button) {
        button.setAttribute('aria-selected', selected ? 'true' : 'false');
        button.tabIndex = selected ? 0 : -1;
      }
      if (panel) panel.hidden = !selected;
    });
    if (!options || options.updateHash !== false) {
      try {
        history.replaceState(null, '', name === 'video' ? location.pathname + location.search : '#' + name);
      } catch (e) { /* مرورگر قدیمی */ }
    }
    activate(name);
    emit('tab', name);
  }

  function wireTabs() {
    var buttons = TABS.map(function (tab) { return root.querySelector('[data-tab="' + tab + '"]'); });
    buttons.forEach(function (button, index) {
      if (!button) return;
      button.addEventListener('click', function () {
        showTab(TABS[index]);
        if (button.scrollIntoView) button.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      });
      button.addEventListener('keydown', function (event) {
        // در RTL فلش چپ = بعدی و فلش راست = قبلی (جهت دیداری)
        var step = event.key === 'ArrowLeft' ? 1 : event.key === 'ArrowRight' ? -1 : 0;
        var target = event.key === 'Home' ? 0 : event.key === 'End' ? TABS.length - 1 : null;
        if (!step && target === null) return;
        event.preventDefault();
        var next = target !== null ? target : (index + step + TABS.length) % TABS.length;
        showTab(TABS[next]);
        if (buttons[next]) buttons[next].focus();
      });
    });
    window.addEventListener('hashchange', function () {
      var wanted = normalize(location.hash);
      if (wanted !== current) showTab(wanted, { updateHash: false });
    });
  }

  // ═══════════════════════════════════════════════════════
  //  پنل‌های پیش‌فرض (مرحله ۴: فقط‌خواندنی؛ مراحل ۵ تا ۷ جایگزینشان می‌کنند)
  // ═══════════════════════════════════════════════════════

  function closedMessage(container) {
    clear(container).appendChild(stateBox('🔒', 'این جلسه هنوز باز نشده',
      config.challenges_count
        ? 'بعد از برگزاری جلسه، مأموریت‌ها و کوییز فعال می‌شوند.'
        : 'بعد از برگزاری جلسه، کوییز فعال می‌شود.'));
  }

  // ─── API عمومی برای فایل‌های مراحل بعد ───
  var game = {
    config: config,
    state: null, quiz: null, twin: null,
    request: request, urlFor: urlFor, ApiError: ApiError,
    fa: fa, el: el, clear: clear,
    stateBox: stateBox, showLoading: showLoading, showError: showError, closedMessage: closedMessage,
    renderProfile: renderProfile, setTabCount: setTabCount,
    registerPanel: registerPanel, showTab: showTab,
    on: on, emit: emit, showBadges: showBadges, showLevelUp: showLevelUp, showLevelDown: showLevelDown, showRateLimit: showRateLimit
  };
  window.ParseXGame = game;

  // ─── شروع ───
  on('quiz', celebrateBadges);
  on('attempt', celebrateBadges);
  if (window.PXIcons) window.PXIcons.observe(root);
  wireTabs();
  renderProfile(config.profile);
  if (config.challenges_count) setTabCount('missions', fa(config.challenges_count));
  if (config.quiz_count) setTabCount('quiz', fa(config.quiz_count));
  showTab(normalize(location.hash), { updateHash: false });
})();
