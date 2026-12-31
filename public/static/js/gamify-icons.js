/* ═══════════════════════════════════════════════════════
   آیکون‌های گیمیفیکیشن (SVG داخلی؛ بدون وابستگی و بدون CDN)

   متن‌ها در بقیه‌ی فایل‌ها با textContent درج می‌شوند و ممکن است ایموجی یا نماد
   (✓ ← ▶ …) داشته باشند. این فایل هر ایموجی/نمادِ شناخته‌شده را با آیکون SVG
   هم‌سبک جایگزین می‌کند (در رندر اول و هر تغییر بعدی). ایموجی ناشناخته (مثلاً
   آیکون سفارشی یک نشان) همان‌طور می‌ماند.

   آیکون‌های خطی با currentColor کشیده می‌شوند؛ آیکون‌های تصویری (تکامل همزاد) رنگی‌اند.
   API: PXIcons.decorate(node)، PXIcons.observe(root)، PXIcons.create(name)
   ═══════════════════════════════════════════════════════ */
(function () {
  'use strict';

  var C = { coral: '#ff8a5c', gold: '#ffc857', mint: '#5eead4', violet: '#a78bfa', red: '#ff7a7a', ink: '#1a1020' };

  // ─── آیکون‌های خطی (۲۴×۲۴) ───
  var LINE = {
    'check': '<path d="M5 12.5l4.5 4.5L19 7.5" stroke-width="2.4"/>',
    'cross': '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11" stroke-width="2.4"/>',
    'arrow-left': '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    'arrow-right': '<path d="M5 12h14M13 6l6 6-6 6"/>',
    'swap': '<path d="M4 9h14M14 5l4 4-4 4M20 15H6M10 11l-4 4 4 4"/>',
    'play': '<path d="M8 5.5v13l11-6.5z" fill="currentColor"/>',
    'undo': '<path d="M4 4v6h6"/><path d="M4.6 10A8 8 0 1 1 6 17.2"/>',
    'circle': '<circle cx="12" cy="12" r="6.5"/>',
    'lock': '<rect x="5" y="11" width="14" height="9" rx="2.5"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    'bulb': '<path d="M9 17h6M10 20.5h4M12 3a6 6 0 0 0-3.6 10.8c.6.5 1.1 1.2 1.1 2v.2h5v-.2c0-.8.5-1.5 1.1-2A6 6 0 0 0 12 3z"/>',
    'thumb': '<path d="M7 11v9H4v-9zM7 11l3.6-7c1.7 0 2.8 1.2 2.4 2.9L12.5 9H18a2 2 0 0 1 2 2.4l-1.2 6.6a2.5 2.5 0 0 1-2.4 2H7"/>',
    'turtle': '<path d="M3 15.5a8 6.5 0 0 1 16 0z"/><path d="M19 14.5c1.6-.3 2.6-1.3 2.6-2.6M6.5 15.5v3M15.5 15.5v3M11 15.5V10M7.5 15.5l1.5-3.5M14.5 15.5L13 12"/>',
    'clipboard': '<rect x="5" y="5" width="14" height="16" rx="2.5"/><path d="M9 5V3.8h6V5M9 11h6M9 15h4"/>',
    'web': '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M12 8l4 2.3v4.4L12 17l-4-2.3v-4.4zM12 3v5M20 7.5l-4 2.8M20 16.5l-4-1.8M12 21v-4M4 16.5l4-1.8M4 7.5l4 2.8"/>',
    'target': '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r=".9" fill="currentColor"/>',
    'chat': '<path d="M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-7l-4.5 4v-4H6a2 2 0 0 1-2-2z"/>',
    'building': '<path d="M3 20.5h18M5.5 20.5V10M9.5 20.5V10M14.5 20.5V10M18.5 20.5V10M3 10l9-6.5 9 6.5z"/>',
    'pin': '<path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
    'calendar': '<rect x="4" y="5.5" width="16" height="14.5" rx="2.5"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>',
    'note': '<path d="M6 3.5h9l4 4V20.5H6z"/><path d="M14.5 3.5V8H19M9 13h7M9 17h5"/>',
    'warning': '<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17.2v.1" stroke-width="2.2"/>',
    'timer': '<circle cx="12" cy="13.5" r="7.5"/><path d="M12 9.5v4l2.5 1.5M9.5 3h5"/>',
    'hourglass': '<path d="M6.5 3.5h11M6.5 20.5h11M8 3.5c0 5 4 5.5 4 8.5s-4 3.5-4 8.5M16 3.5c0 5-4 5.5-4 8.5s4 3.5 4 8.5"/>',
    'clapper': '<rect x="4" y="10" width="16" height="10.5" rx="2"/><path d="M3.8 9.4l-.7-3.4 16.2-3.4.7 3.4zM8.6 8.4L7.4 5.2M13.4 7.4l-1.2-3.2M18.2 6.4L17 3.2"/>',
    'swords': '<path d="M5 5l11 11M5 5v3.5M5 5h3.5M19 5L8 16M19 5v3.5M19 5h-3.5M14 17l3.5 3.5M10 17l-3.5 3.5"/>',
    'dna': '<path d="M8 3c0 4.5 8 5 8 9s-8 4.5-8 9M16 3c0 4.5-8 5-8 9s8 4.5 8 9M9.1 6.6h5.8M8.4 12h7.2M9.1 17.4h5.8"/>',
    'puzzle': '<path d="M10 4.5a2 2 0 1 1 4 0V7h4v4h-2.5a2 2 0 1 0 0 4H18v4h-4v-2.5a2 2 0 1 0-4 0V19H6v-4h2.5a2 2 0 1 0 0-4H6V7h4z"/>',
    'gift': '<rect x="4" y="9" width="16" height="11.5" rx="2"/><path d="M12 9v11.5M4 13.5h16M12 9C8.5 9 8 5 10.3 5S12 9 12 9zM12 9c3.5 0 4-4 1.7-4S12 9 12 9z"/>',
    'brain': '<path d="M12 4.5v15M10.5 4A3.5 3.5 0 0 0 7 7.5 3 3 0 0 0 5 10.4c0 1 .5 1.8 1.2 2.3A3.2 3.2 0 0 0 7.5 17.6 3 3 0 0 0 10.5 20h1.5M13.5 4A3.5 3.5 0 0 1 17 7.5a3 3 0 0 1 2 2.9c0 1-.5 1.8-1.2 2.3a3.2 3.2 0 0 1-1.3 4.9 3 3 0 0 1-3 2.4H12"/>',
    'bug': '<ellipse cx="12" cy="14" rx="4.5" ry="5.8"/><path d="M9 8.6a3 3 0 0 1 6 0M12 8.6v11.2M4 12l4.2 1.5M20 12l-4.2 1.5M4.5 19l3.8-2.5M19.5 19l-3.8-2.5M5.5 6l3.2 2.6M18.5 6l-3.2 2.6"/>',
    'medal': '<circle cx="12" cy="14.5" r="5.5"/><path d="M8.3 3.5l2.8 6M15.7 3.5l-2.8 6"/><path d="M12 11.8l1 2h2.1l-1.7 1.4.6 2.1-2-1.2-2 1.2.6-2.1L8.9 13.8H11z" fill="currentColor" stroke-width="1"/>',
    'rocket': '<path d="M14 4.2c3.5-.7 5.8-.7 5.8-.2 0 3-.9 7-4.9 10.6L9.4 9.2C10.7 6.8 12.2 5.2 14 4.2z"/><circle cx="14.6" cy="9.4" r="1.4"/><path d="M9.4 9.2L6 10.4 4 14l3.8-.6M14.8 14.6l-1.2 3.6-3.6 2 .6-3.8M5 19.2c0-1.4.8-2.4 2-3"/>'
  };

  // ─── آیکون‌های رنگی (۲۴×۲۴) ───
  var ART24 = {
    'bolt': '<path d="M13.2 2.8L5 13.6h5.6l-1 7.6 8.4-11h-5.6z" fill="' + C.gold + '" stroke="' + C.gold + '" stroke-width="1.2"/>',
    'star': '<path d="M12 3.2l2.7 5.5 6 .9-4.4 4.2 1 6L12 17l-5.3 2.8 1-6L3.3 9.6l6-.9z" fill="' + C.gold + '" stroke="' + C.gold + '" stroke-width="1"/>',
    'fire': '<path d="M12 2.8c1.1 3.6 5.4 5.7 5.4 10.4a5.4 5.4 0 0 1-10.8 0c0-2.2 1.1-3.4 2.2-4.5.2 1.3.9 2.1 1.7 2.5C10.2 8.3 10.5 5.5 12 2.8z" fill="' + C.coral + '" stroke="none"/><path d="M12 12c.9 1.3 2.2 1.9 2.2 3.5a2.2 2.2 0 0 1-4.4 0c0-1.3 1.3-2 2.2-3.5z" fill="' + C.gold + '" stroke="none"/>',
    'party': '<path d="M3.5 20.5l4.2-11.6 7.4 7.4z" fill="' + C.gold + '" stroke="none"/><path d="M6 15l3 3M5 18l1.8 1.8" stroke="' + C.coral + '" stroke-width="1.6"/><path d="M13 4.5v2.5M19.5 8.5L17.8 10M20 14h-2.4M16 3.5l.8 1.6" stroke="' + C.mint + '" stroke-width="1.8"/><circle cx="18.3" cy="5.2" r="1.2" fill="' + C.coral + '" stroke="none"/><circle cx="10.5" cy="4.5" r="1" fill="' + C.violet + '" stroke="none"/>'
  };

  // ─── تصویرهای رنگی سطح‌ها و نشان‌ها (۴۸×۴۸) ───
  // سطح‌ها: قطب‌نما ۱–۴، ذره‌بین ۵–۸، ابزار ۹–۱۲، جام ۱۳–۱۶، تاج ۱۷–۲۰
  var ART48 = {
    'egg': '<ellipse cx="24" cy="43" rx="11" ry="2.6" fill="#000" opacity=".22"/><path d="M24 5c-8 0-13 11-13 20 0 8 5.8 14 13 14s13-6 13-14C37 16 32 5 24 5z" fill="#f6ecd2"/><path d="M12.4 22l5 3.5 4.6-4.5 5 4.6 4.8-4 3.8 3" fill="none" stroke="#d9c79a" stroke-width="1.6" stroke-linejoin="round"/><circle cx="19" cy="14" r="2.2" fill="#e8d9ae"/><circle cx="30" cy="32" r="2.6" fill="#e8d9ae"/><circle cx="18" cy="33" r="1.6" fill="#e8d9ae"/><path d="M17 11c1.5-2.5 3.5-3.8 5-4" stroke="#fff" stroke-width="2" stroke-linecap="round" fill="none" opacity=".7"/>',
    'hatchling': '<ellipse cx="24" cy="43" rx="12" ry="2.6" fill="#000" opacity=".22"/><circle cx="24" cy="21" r="12" fill="' + C.gold + '"/><path d="M14 17c2-5 6-7 10-7" stroke="#ffe29a" stroke-width="3" stroke-linecap="round" fill="none"/><circle cx="19.5" cy="20" r="2" fill="' + C.ink + '"/><circle cx="28.5" cy="20" r="2" fill="' + C.ink + '"/><circle cx="20.1" cy="19.3" r=".7" fill="#fff"/><circle cx="29.1" cy="19.3" r=".7" fill="#fff"/><path d="M21.5 24l2.5 3.2 2.5-3.2z" fill="' + C.coral + '"/><path d="M11.5 31l3.5-3 3 3.5 3-3.5 3 3.5 3-3.5 3 3.5 3.5-3 .5 0c-.9 7.5-6.2 11.5-13.5 11.5S11.6 38 11.5 31z" fill="#f6ecd2"/><path d="M13 23c-3 1-4 3-3.5 5.5M35 23c3 1 4 3 3.5 5.5" stroke="' + C.gold + '" stroke-width="3" stroke-linecap="round" fill="none"/>',
    'snake': '<ellipse cx="24" cy="44" rx="13" ry="2.6" fill="#000" opacity=".22"/><path d="M11 40c-5 0-6.500-5-3-7.500s10-1.500 14-4.500 3.500-8-1-9.500-8-.5-7.500-5S19 8 25 8" fill="none" stroke="#2fbfa9" stroke-width="8.500" stroke-linecap="round" stroke-linejoin="round"/><path d="M11 40c-5 0-6.500-5-3-7.500s10-1.500 14-4.500 3.500-8-1-9.500-8-.5-7.500-5S19 8 25 8" fill="none" stroke="' + C.mint + '" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/><path d="M11 40c-5 0-6.500-5-3-7.500" fill="none" stroke="#b6fff2" stroke-width="2" stroke-linecap="round" stroke-dasharray="1 5" opacity=".9"/><ellipse cx="31" cy="9.500" rx="7.500" ry="6" fill="' + C.mint + '"/><circle cx="31.500" cy="7.500" r="2.200" fill="#fff"/><circle cx="32" cy="7.500" r="1.100" fill="' + C.ink + '"/><path d="M38 10l5 1.500M38 11l5 3" stroke="' + C.red + '" stroke-width="1.500" stroke-linecap="round"/>',
    'dragon': '<ellipse cx="24" cy="44" rx="13" ry="2.600" fill="#000" opacity=".22"/><path d="M4 30C4 18 12 9 23 9c5 0 9 2 12 5.500l8-1.500-3.500 7c1 4.500-.5 9-4 12.500-4.500 4.500-11 5.500-16.500 3.500L14 41v-7c-6-1-10-2.500-10-4z" fill="' + C.violet + '"/><path d="M13 10.500L10 2l7.500 5zM24 9l.5-8.500 5 7.500z" fill="' + C.gold + '"/><path d="M20 38c4 1 9-.5 12-3.500 2.500-2.500 3.500-5.500 3-8.500l7-6" fill="none" stroke="#c9b8ff" stroke-width="2" stroke-linecap="round" opacity=".6"/><circle cx="27" cy="19" r="3.500" fill="#fff"/><circle cx="27.800" cy="19.200" r="1.800" fill="' + C.ink + '"/><path d="M12 26c3 2 6 2.500 9 2" stroke="' + C.ink + '" stroke-width="1.800" stroke-linecap="round" fill="none" opacity=".55"/><circle cx="38" cy="22" r="1.200" fill="' + C.ink + '" opacity=".6"/><path d="M16 32l1.500 3 1.500-3M22 33l1.500 3 1.500-3" fill="#fff"/><path d="M42 12c3-1 5.500 0 6 2.500-2.500-.5-4.500-.5-6-2.500z" fill="' + C.coral + '"/>',
    'crown': '<ellipse cx="24" cy="44.5" rx="13" ry="2.4" fill="#000" opacity=".22"/><path d="M24 42C13 42 5 34 5 24c0-4 1-7 3-10M24 42c11 0 19-8 19-18 0-4-1-7-3-10" fill="none" stroke="#2fbfa9" stroke-width="1.600" stroke-linecap="round"/><g fill="' + C.mint + '"><ellipse cx="16.7" cy="38.0" rx="3.300" ry="1.600" transform="rotate(-117 16.7 38.0)"/><ellipse cx="14.7" cy="42.4" rx="3.300" ry="1.600" transform="rotate(-193 14.7 42.4)"/><ellipse cx="10.9" cy="33.6" rx="3.300" ry="1.600" transform="rotate(-92 10.9 33.6)"/><ellipse cx="7.2" cy="36.6" rx="3.300" ry="1.600" transform="rotate(-168 7.2 36.6)"/><ellipse cx="7.8" cy="27.2" rx="3.300" ry="1.600" transform="rotate(-65 7.8 27.2)"/><ellipse cx="3.1" cy="28.3" rx="3.300" ry="1.600" transform="rotate(-141 3.1 28.3)"/><ellipse cx="7.9" cy="20.3" rx="3.300" ry="1.600" transform="rotate(-37 7.9 20.3)"/><ellipse cx="3.2" cy="19.0" rx="3.300" ry="1.600" transform="rotate(-113 3.2 19.0)"/><ellipse cx="10.9" cy="14.4" rx="3.300" ry="1.600" transform="rotate(-12 10.9 14.4)"/><ellipse cx="7.2" cy="11.4" rx="3.300" ry="1.600" transform="rotate(-88 7.2 11.4)"/><ellipse cx="31.3" cy="38.0" rx="3.300" ry="1.600" transform="rotate(-63 31.3 38.0)"/><ellipse cx="33.3" cy="42.4" rx="3.300" ry="1.600" transform="rotate(13 33.3 42.4)"/><ellipse cx="37.1" cy="33.6" rx="3.300" ry="1.600" transform="rotate(-88 37.1 33.6)"/><ellipse cx="40.8" cy="36.6" rx="3.300" ry="1.600" transform="rotate(-12 40.8 36.6)"/><ellipse cx="40.2" cy="27.2" rx="3.300" ry="1.600" transform="rotate(-115 40.2 27.2)"/><ellipse cx="44.9" cy="28.3" rx="3.300" ry="1.600" transform="rotate(-39 44.9 28.3)"/><ellipse cx="40.1" cy="20.3" rx="3.300" ry="1.600" transform="rotate(-143 40.1 20.3)"/><ellipse cx="44.8" cy="19.0" rx="3.300" ry="1.600" transform="rotate(-67 44.8 19.0)"/><ellipse cx="37.1" cy="14.4" rx="3.300" ry="1.600" transform="rotate(-168 37.1 14.4)"/><ellipse cx="40.8" cy="11.4" rx="3.300" ry="1.600" transform="rotate(-92 40.8 11.4)"/></g><path d="M13 31l-2-16 7.500 6L24 11l5.500 10 7.500-6-2 16z" fill="' + C.gold + '"/><rect x="13" y="30" width="22" height="6" rx="2" fill="#f5a524"/><circle cx="11" cy="14.500" r="2.400" fill="' + C.coral + '"/><circle cx="24" cy="10.500" r="2.600" fill="' + C.violet + '"/><circle cx="37" cy="14.500" r="2.400" fill="' + C.coral + '"/><circle cx="24" cy="33" r="1.800" fill="' + C.red + '"/><circle cx="18" cy="33" r="1.300" fill="#fff6d6"/><circle cx="30" cy="33" r="1.300" fill="#fff6d6"/><path d="M24 .5l1.100 3 3 1.100-3 1.100-1.100 3-1.100-3-3-1.100 3-1.100z" fill="#fff6d6"/>',
    'compass': '<ellipse cx="24" cy="44.5" rx="13" ry="2.4" fill="#000" opacity=".22"/><circle cx="24" cy="6" r="3.6" fill="none" stroke="#f5a524" stroke-width="2.6"/><circle cx="24" cy="25" r="17" fill="' + C.gold + '"/><circle cx="24" cy="25" r="12.6" fill="#f6ecd2"/><path d="M24 14v2.6M24 33.4V36M13 25h2.6M32.4 25H35" stroke="#b79a5c" stroke-width="1.6" stroke-linecap="round"/><path d="M31 18l-4.4 9.6-5.200-5.200z" fill="' + C.coral + '"/><path d="M17 32l4.400-9.600 5.200 5.200z" fill="' + C.violet + '"/><circle cx="24" cy="25" r="2.200" fill="' + C.ink + '"/><path d="M11.500 19c2-4.500 6-7.500 10.500-8" stroke="#fff3c4" stroke-width="2.200" stroke-linecap="round" fill="none"/>',
    'magnifier': '<ellipse cx="24" cy="44.5" rx="13" ry="2.4" fill="#000" opacity=".22"/><path d="M29.500 29.500L40 40" stroke="' + C.violet + '" stroke-width="7" stroke-linecap="round"/><path d="M29 29l3.500 3.500" stroke="#c9b8ff" stroke-width="7"/><circle cx="20" cy="20" r="15.500" fill="' + C.mint + '"/><circle cx="20" cy="20" r="11.200" fill="#123b42"/><path d="M17 15.500L12.500 20l4.500 4.500M23 15.500l4.500 4.500-4.500 4.500" fill="none" stroke="#b6fff2" stroke-width="2.600" stroke-linecap="round" stroke-linejoin="round"/><path d="M8.500 15c1.500-3.500 4.500-6 8-7" stroke="#fff" stroke-width="1.800" stroke-linecap="round" fill="none" opacity=".75"/><path d="M39 6l1.500 3.800 3.800 1.500-3.800 1.500L39 16.600l-1.500-3.800-3.800-1.500 3.800-1.500z" fill="' + C.gold + '"/>',
    'craft': '<ellipse cx="24" cy="44.5" rx="13" ry="2.4" fill="#000" opacity=".22"/><g fill="' + C.mint + '"><rect x="28.200" y="4" width="5.600" height="8" rx="1.400" transform="rotate(0 31 17)"/><rect x="28.200" y="4" width="5.600" height="8" rx="1.400" transform="rotate(45 31 17)"/><rect x="28.200" y="4" width="5.600" height="8" rx="1.400" transform="rotate(90 31 17)"/><rect x="28.200" y="4" width="5.600" height="8" rx="1.400" transform="rotate(135 31 17)"/><rect x="28.200" y="4" width="5.600" height="8" rx="1.400" transform="rotate(180 31 17)"/><rect x="28.200" y="4" width="5.600" height="8" rx="1.400" transform="rotate(225 31 17)"/><rect x="28.200" y="4" width="5.600" height="8" rx="1.400" transform="rotate(270 31 17)"/><rect x="28.200" y="4" width="5.600" height="8" rx="1.400" transform="rotate(315 31 17)"/><circle cx="31" cy="17" r="10"/></g><circle cx="31" cy="17" r="4" fill="#123b42"/><g transform="rotate(45 20 28)"><rect x="17" y="22" width="6" height="22" rx="3" fill="#c9854a"/><path d="M18.600 25v15" stroke="#e8ad74" stroke-width="1.600" stroke-linecap="round"/><path d="M9 16.500c0-1.400 1.100-2.500 2.500-2.500h14c3.500 0 6.500 1.800 7.500 5.500-2-1.200-4-1.500-6-1v3c0 1.400-1.100 2.500-2.500 2.500h-13c-1.400 0-2.500-1.100-2.500-2.500z" fill="#c3c8d6"/><path d="M12 17h12" stroke="#fff" stroke-width="1.800" stroke-linecap="round" opacity=".8"/></g>',
    'trophy': '<ellipse cx="24" cy="44.5" rx="13" ry="2.4" fill="#000" opacity=".22"/><path d="M13 9H6c0 8 3.500 12 10 12.500M35 9h7c0 8-3.500 12-10 12.500" fill="none" stroke="#f5a524" stroke-width="3.400" stroke-linecap="round"/><path d="M12 5h24v12c0 8-5 14-12 14S12 25 12 17z" fill="' + C.gold + '"/><rect x="21" y="30" width="6" height="7" fill="#f5a524"/><rect x="14" y="36" width="20" height="7" rx="2" fill="' + C.violet + '"/><rect x="19" y="38.500" width="10" height="2" rx="1" fill="#e4dcff"/><path d="M24 10.500l2.300 4.700 5.200.7-3.800 3.600.9 5.200-4.600-2.500-4.600 2.500.9-5.200-3.800-3.600 5.200-.7z" fill="#fff6d6"/><path d="M15.500 8v9c0 3 .8 5.500 2.200 7.500" stroke="#ffe29a" stroke-width="2.200" stroke-linecap="round" fill="none"/>'
  };

  // ─── نگاشت ایموجی/نماد → آیکون ───
  var MAP = {
    '🎬': 'clapper', '⚔️': 'swords', '⚔': 'swords', '⚡': 'bolt', '🧬': 'dna',
    '✓': 'check', '✔': 'check', '✗': 'cross', '✖': 'cross', '←': 'arrow-left', '→': 'arrow-right', '↔': 'swap',
    '▶': 'play', '↺': 'undo', '○': 'circle', '🔒': 'lock', '💡': 'bulb', '👍': 'thumb', '🐢': 'turtle',
    '🔥': 'fire', '🎉': 'party', '🧩': 'puzzle', '🎁': 'gift', '⭐': 'star', '⚠️': 'warning', '⚠': 'warning',
    '📋': 'clipboard', '🕸': 'web', '🎯': 'target', '💬': 'chat', '🏛': 'building', '📍': 'pin',
    '📆': 'calendar', '📝': 'note', '🧠': 'brain', '🐞': 'bug', '🏅': 'medal', '🚀': 'rocket',
    '🧭': 'compass', '🔍': 'magnifier', '🛠️': 'craft', '🛠': 'craft', '🏆': 'trophy',
    '🥚': 'egg', '🐣': 'hatchling', '🐍': 'snake', '🐉': 'dragon', '👑': 'crown', '⏱': 'timer', '⏳': 'hourglass'
  };

  function escapeRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }
  var keys = Object.keys(MAP).sort(function (a, b) { return b.length - a.length; });
  var PATTERN = new RegExp('(' + keys.map(function (k) { return escapeRe(k) + '\\uFE0F?'; }).join('|') + ')', 'g');
  var QUICK = new RegExp(keys.map(function (k) { return escapeRe(k.charAt(0)); }).join('|'));

  var SVG_NS = 'http://www.w3.org/2000/svg';
  var SKIP = 'script, style, textarea, input, svg, pre, code, .cm-editor, .gm-code, [data-no-icon]';

  function markup(name) {
    if (ART48[name]) return { vb: '0 0 48 48', body: ART48[name], mode: 'art' };
    if (ART24[name]) return { vb: '0 0 24 24', body: ART24[name], mode: 'art24' };
    if (LINE[name]) return { vb: '0 0 24 24', body: LINE[name], mode: 'line' };
    return null;
  }

  // ساخت المان SVG از رشته‌ی ثابتِ بالا (محتوای کاربر هرگز اینجا وارد نمی‌شود)
  function create(name) {
    var m = markup(name);
    if (!m) return null;
    var doc = new DOMParser().parseFromString(
      '<svg xmlns="' + SVG_NS + '" viewBox="' + m.vb + '"' +
      (m.mode === 'line' ? ' fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"' : '') +
      '>' + m.body + '</svg>', 'image/svg+xml');
    var node = document.importNode(doc.documentElement, true);
    node.setAttribute('aria-hidden', 'true');
    node.setAttribute('focusable', 'false');
    var wrap = document.createElement('span');
    wrap.className = 'gm-ico gm-ico-' + m.mode;
    wrap.setAttribute('data-ico', name);
    wrap.setAttribute('aria-hidden', 'true');
    wrap.appendChild(node);
    return wrap;
  }

  function decorateText(node) {
    var text = node.nodeValue;
    if (!text || !QUICK.test(text)) return;
    PATTERN.lastIndex = 0;
    var frag = document.createDocumentFragment();
    var last = 0, match, changed = false;
    while ((match = PATTERN.exec(text))) {
      var key = match[0].replace(/️$/, '');
      var icon = create(MAP[match[0]] || MAP[key]);
      if (!icon) continue;
      if (match.index > last) frag.appendChild(document.createTextNode(text.slice(last, match.index)));
      frag.appendChild(icon);
      last = match.index + match[0].length;
      changed = true;
    }
    if (!changed) return;
    if (last < text.length) frag.appendChild(document.createTextNode(text.slice(last)));
    node.parentNode.replaceChild(frag, node);
  }

  function decorate(root) {
    if (!root) return;
    if (root.nodeType === 3) {
      if (root.parentNode && !(root.parentNode.closest && root.parentNode.closest(SKIP))) decorateText(root);
      return;
    }
    if (root.nodeType !== 1) return;
    if (root.closest && root.closest(SKIP)) return;
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        var p = n.parentNode;
        if (p && p.closest && p.closest(SKIP)) return NodeFilter.FILTER_REJECT;
        return QUICK.test(n.nodeValue || '') ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
      }
    });
    var found = [];
    while (walker.nextNode()) found.push(walker.currentNode);
    found.forEach(decorateText);
  }

  function observe(root) {
    decorate(root);
    if (!window.MutationObserver) return;
    var busy = false;
    var observer = new MutationObserver(function (records) {
      if (busy) return;
      busy = true;
      try {
        records.forEach(function (r) {
          Array.prototype.forEach.call(r.addedNodes, function (n) { decorate(n); });
        });
      } finally { busy = false; }
    });
    observer.observe(root, { childList: true, subtree: true });
  }

  window.PXIcons = { create: create, decorate: decorate, observe: observe, has: function (c) { return !!MAP[c]; } };
})();
