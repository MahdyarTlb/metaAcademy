"""جلسه‌های ۲۲ تا ۳۰: شرط، حلقه و متدهای مرتبه‌بالا."""
from .base import lesson, M, TF, PO, FB, OL, MP, FBUG

_PRODUCTS = 'const products = [\n  { name: "pen", price: 20, stock: 5 },\n  { name: "bag", price: 300, stock: 0 },\n  { name: "book", price: 120, stock: 2 },\n];\n'

LESSONS = [
    lesson('conditions', 'دستورات شرطی', 'if، else if و else.', [
        M('مثبت یا منفی', 'تابع `sign(n)` یکی از `"مثبت"`، `"منفی"` یا `"صفر"` را برگرداند.', 'function sign(n) {\n}\n',
          'function sign(n) {\n  if (n > 0) return "مثبت";\n  if (n < 0) return "منفی";\n  return "صفر";\n}', 'if و return', 1,
          ['sign(5)', 'sign(-2)', 'sign(0)']),
        M('بزرگ‌ترین سه عدد', 'بدون Math.max، تابع `max3(a, b, c)` را بنویس.', 'function max3(a, b, c) {\n}\n',
          'function max3(a, b, c) {\n  let m = a;\n  if (b > m) m = b;\n  if (c > m) m = c;\n  return m;\n}', 'یک متغیر «بزرگ‌ترین تا الان»', 2,
          ['max3(1, 2, 3)', 'max3(9, 2, 3)', 'max3(1, 8, 8)', 'max3(-5, -2, -9)']),
        M('دمای هوا', 'متغیر `temp` داده شده: بالای ۳۰ چاپ کن `گرم`، از ۱۵ تا ۳۰ `معتدل`، وگرنه `سرد`.', 'const temp = 15;\n',
          'const temp = 15;\nif (temp > 30) {\n  console.log("گرم");\n} else if (temp >= 15) {\n  console.log("معتدل");\n} else {\n  console.log("سرد");\n}',
          'else if'),
    ], [
        PO('خروجی چیست؟', 'if ("") console.log("A"); else console.log("B");', ['A', 'B', 'خطا'], 1, 'رشته‌ی خالی falsy است.'),
        FBUG('🐞 همیشه بله!', ['let x = 1;', 'if (x = 2) {', '  console.log("بله");', '}'], [2], '= مقداردهی است نه مقایسه.'),
    ]),
    lesson('switch', 'Switch و Ternary', 'switch/case و عملگر سه‌تایی.', [
        M('روز هفته', 'تابع `dayName(n)`: ۱→`شنبه`، ۲→`یکشنبه`، ۳→`دوشنبه`، بقیه `نامشخص`. با switch بنویس.', 'function dayName(n) {\n}\n',
          'function dayName(n) {\n  switch (n) {\n    case 1: return "شنبه";\n    case 2: return "یکشنبه";\n    case 3: return "دوشنبه";\n    default: return "نامشخص";\n  }\n}',
          'default را فراموش نکن.', 1, ['dayName(1)', 'dayName(3)', 'dayName(9)']),
        M('یک‌خطی', 'با ternary تابع `access(age)` برای ۱۸ و بیشتر `"مجاز"` وگرنه `"غیرمجاز"` برگرداند.', 'function access(age) {\n}\n',
          'function access(age) {\n  return age >= 18 ? "مجاز" : "غیرمجاز";\n}', 'شرط ? الف : ب', 1, ['access(18)', 'access(10)']),
        M('گروه‌بندی case', 'تابع `season(month)`: ماه ۱-۳ `بهار`، ۴-۶ `تابستان`، ۷-۹ `پاییز`، ۱۰-۱۲ `زمستان`، وگرنه null.',
          'function season(month) {\n}\n',
          'function season(month) {\n  switch (month) {\n    case 1: case 2: case 3: return "بهار";\n    case 4: case 5: case 6: return "تابستان";\n    case 7: case 8: case 9: return "پاییز";\n    case 10: case 11: case 12: return "زمستان";\n    default: return null;\n  }\n}',
          'case های پشت‌سرهم', 2, ['season(1)', 'season(6)', 'season(9)', 'season(12)', 'season(13)']),
    ], [
        PO('خروجی چیست؟', 'switch (1) {\n  case 1: console.log("a");\n  case 2: console.log("b"); break;\n}', ['a', 'a b', 'b'], 1,
           'بدون break به case بعدی می‌ریزد.', d=2),
        TF('مقایسه در switch', 'switch با === مقایسه می‌کند.', True, 'بدون تبدیل نوع.'),
    ]),
    lesson('logic', 'منطق تصمیم‌گیری', 'ترکیب شرط‌ها، ||، ?? و ?.', [
        M('مقدار جایگزین', 'تابع `nickname(user)` مقدار `user.nick` را برگرداند؛ اگر user یا nick نبود `"ناشناس"`. (رشته‌ی خالی قبول است.)',
          'function nickname(user) {\n}\n', 'function nickname(user) {\n  return user?.nick ?? "ناشناس";\n}', '?. و ??', 2,
          ['nickname({ nick: "x" })', 'nickname({ nick: "" })', 'nickname({})', 'nickname(null)']),
        M('هزینه‌ی ارسال', 'تابع `shipping(total, isMember)`: اعضا یا خرید ۵۰۰ به بالا رایگان (۰)؛ خرید ۲۰۰ به بالا ۲۰؛ بقیه ۵۰.',
          'function shipping(total, isMember) {\n}\n',
          'function shipping(total, isMember) {\n  if (isMember || total >= 500) return 0;\n  return total >= 200 ? 20 : 50;\n}',
          'اول حالت رایگان', 2, ['shipping(100, true)', 'shipping(500, false)', 'shipping(200, false)', 'shipping(199, false)']),
        M('سال کبیسه', 'تابع `isLeap(y)`: بخش‌پذیر بر ۴ و نه بر ۱۰۰، یا بخش‌پذیر بر ۴۰۰.', 'function isLeap(y) {\n}\n',
          'function isLeap(y) {\n  return (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;\n}', 'با && و ||', 3,
          ['isLeap(2024)', 'isLeap(1900)', 'isLeap(2000)', 'isLeap(2023)']),
    ], [
        PO('خروجی چیست؟', 'console.log(0 || 5, 0 ?? 5);', ['5 0', '0 0', '5 5'], 0, '?? فقط null و undefined را رد می‌کند.', d=3),
        MP('نتیجه', [['true && false', 'false'], ['true || false', 'true'], ['!0', 'مقدار درست (true)']], 'عملگرهای منطقی.'),
    ]),
    lesson('for_while', 'حلقه‌های for و while', 'تکرار با شمارنده و شرط.', [
        M('شمارش', 'عددهای ۱ تا ۵ را هر کدام در یک خط چاپ کن.', '', 'for (let i = 1; i <= 5; i++) console.log(i);',
          'for (let i = 1; i <= 5; i++)', 1, alternatives=['let i = 1;\nwhile (i <= 5) console.log(i++);']),
        M('شمارش معکوس', 'با while از ۳ تا ۱ چاپ کن و در آخر `پرتاب!`.', '',
          'let n = 3;\nwhile (n > 0) {\n  console.log(n);\n  n--;\n}\nconsole.log("پرتاب!");', 'شرط n > 0'),
        M('جمع ۱ تا n', 'تابع `sumTo(n)` جمع ۱ تا n را برگرداند.', 'function sumTo(n) {\n}\n',
          'function sumTo(n) {\n  let s = 0;\n  for (let i = 1; i <= n; i++) s += i;\n  return s;\n}', 'جمع‌کننده بیرون حلقه', 2,
          ['sumTo(4)', 'sumTo(0)', 'sumTo(100)']),
    ], [
        PO('خروجی چیست؟', 'let c = 0;\nfor (let i = 0; i < 3; i++) c++;\nconsole.log(c);', ['2', '3', '4'], 1, 'i = 0,1,2'),
        FB('حلقه', '___ (let i = 0; i < 3; i___) {}', ['for', '++'], ['for', 'while', '++', '--'], 'ساختار for.'),
    ]),
    lesson('other_loops', 'سایر حلقه‌ها', 'for…of، for…in و do…while.', [
        M('حرف به حرف', 'با for…of حرف‌های `"کتاب"` را جدا چاپ کن.', '', 'for (const ch of "کتاب") console.log(ch);', 'for (const x of …)'),
        M('کلید و مقدار', 'با for…in برای هر کلید `prices` خطی به شکل `tea: 20` چاپ کن.', 'const prices = { tea: 20, coffee: 45 };\n',
          'const prices = { tea: 20, coffee: 45 };\nfor (const k in prices) console.log(`${k}: ${prices[k]}`);', 'template literal', 2),
        M('حداقل یک بار', 'با do…while تابع `digits(n)` تعداد رقم‌های عدد نامنفی را برگرداند (صفر یک رقم دارد).', 'function digits(n) {\n}\n',
          'function digits(n) {\n  let c = 0;\n  do {\n    c++;\n    n = Math.floor(n / 10);\n  } while (n > 0);\n  return c;\n}',
          'در هر دور n را بر ۱۰ تقسیم کن.', 3, ['digits(0)', 'digits(7)', 'digits(12345)']),
    ], [
        MP('کدام حلقه؟', [['for…of', 'مقدارها'], ['for…in', 'کلیدها'], ['do…while', 'حداقل یک اجرا']], 'کاربرد هرکدام.'),
        PO('خروجی چیست؟', 'let n = 9;\ndo { n++; } while (n < 5);\nconsole.log(n);', ['9', '10', '5'], 1, 'بدنه یک بار اجرا می‌شود.', d=2),
    ]),
    lesson('loop_control', 'کنترل حلقه‌ها', 'break، continue و حلقه‌ی تو در تو.', [
        M('رد کردن فردها', 'با continue فقط عددهای زوج ۱ تا ۱۰ را چاپ کن.', '',
          'for (let i = 1; i <= 10; i++) {\n  if (i % 2) continue;\n  console.log(i);\n}', 'اگر فرد بود continue'),
        M('توقف', 'تابع `firstNegative(arr)` اولین عدد منفی را برگرداند، وگرنه null.', 'function firstNegative(arr) {\n}\n',
          'function firstNegative(arr) {\n  let found = null;\n  for (const n of arr) {\n    if (n < 0) { found = n; break; }\n  }\n  return found;\n}',
          'break', 2, ['firstNegative([3, -1, -5])', 'firstNegative([1, 2])', 'firstNegative([])']),
        M('مثلث ستاره', 'با حلقه‌ی تو در تو مثلثی ۴ خطی از `*` چاپ کن (خط i شامل i ستاره).', '',
          'for (let i = 1; i <= 4; i++) {\n  let line = "";\n  for (let j = 0; j < i; j++) line += "*";\n  console.log(line);\n}',
          'حلقه‌ی داخلی خط را می‌سازد.', 3),
    ], [
        PO('خروجی چیست؟', 'for (let i = 0; i < 4; i++) {\n  if (i === 2) break;\n  console.log(i);\n}', ['0 1', '0 1 3', '0 1 2'], 0, 'break حلقه را تمام می‌کند.'),
        TF('continue', 'continue کل حلقه را متوقف می‌کند.', False, 'فقط همان دور را رد می‌کند.'),
    ]),
    lesson('foreach_map', 'متدهای forEach و map', 'اجرا روی هر عنصر و ساخت آرایه‌ی تازه.', [
        M('چاپ شماره‌دار', 'با forEach اعضای `tasks` را به شکل `1. خرید` چاپ کن.', 'const tasks = ["خرید", "ورزش"];\n',
          'const tasks = ["خرید", "ورزش"];\ntasks.forEach((t, i) => console.log(`${i + 1}. ${t}`));', 'ورودی دوم forEach اندیس است.'),
        M('دو برابر', 'تابع `doubleAll(arr)` با map آرایه‌ی دو برابر برگرداند.', 'function doubleAll(arr) {\n}\n',
          'function doubleAll(arr) {\n  return arr.map((n) => n * 2);\n}', 'map', 1, ['doubleAll([1, 2, 3])', 'doubleAll([])']),
        M('فهرست برچسب', 'از `products` آرایه‌ی `labels` با متن‌هایی مثل `pen - 20` بساز و چاپش کن.', _PRODUCTS,
          _PRODUCTS + 'const labels = products.map((p) => `${p.name} - ${p.price}`);\nconsole.log(labels);', 'products.map', 2),
    ], [
        PO('خروجی چیست؟', 'console.log([1, 2].forEach((x) => x * 2));', ['2,4', 'undefined', '1,2'], 1, 'forEach چیزی برنمی‌گرداند.', d=2),
        TF('map', 'map آرایه‌ی جدید می‌سازد.', True, 'آرایه‌ی اصلی تغییر نمی‌کند.'),
    ]),
    lesson('filter_find', 'متدهای filter و find', 'انتخاب چند عنصر یا اولین عنصر.', [
        M('موجودها', 'تابع `inStock(list)` نام کالاهای دارای stock بیشتر از صفر را برگرداند.', 'function inStock(list) {\n}\n',
          'function inStock(list) {\n  return list.filter((p) => p.stock > 0).map((p) => p.name);\n}', 'filter سپس map', 2,
          ['inStock([{ name: "a", stock: 1 }, { name: "b", stock: 0 }])', 'inStock([])']),
        M('اولین گران', 'از `products` اولین کالای با قیمت بالای ۱۰۰ را در `expensive` بریز و نامش را چاپ کن.', _PRODUCTS,
          _PRODUCTS + 'const expensive = products.find((p) => p.price > 100);\nconsole.log(expensive.name);', 'find'),
        M('جست‌وجوی متن', 'تابع `search(words, q)` کلمه‌هایی را بدهد که بدون توجه به بزرگی حروف شامل q هستند.',
          'function search(words, q) {\n}\n',
          'function search(words, q) {\n  return words.filter((w) => w.toLowerCase().includes(q.toLowerCase()));\n}', 'toLowerCase و includes', 3,
          ['search(["Java", "Python", "JavaScript"], "java")', 'search(["a"], "z")']),
    ], [
        PO('خروجی چیست؟', 'console.log([1, 5, 9].find((x) => x > 3));', ['5', '5,9', 'true'], 0, 'find فقط اولین مورد.'),
        MP('خروجی هر متد', [['filter', 'آرایه'], ['find', 'یک عنصر یا undefined'], ['findIndex', 'اندیس یا ‎-1']], 'تفاوت‌ها.'),
    ]),
    lesson('reduce', 'متدهای some، every و reduce', 'پرسش از آرایه و خلاصه‌کردن آن.', [
        M('بررسی نمره‌ها', 'برای `grades` چاپ کن: آیا کسی زیر ۱۰ هست؟ و آیا همه زیر یا مساوی ۲۰ هستند؟', 'const grades = [15, 9, 18];\n',
          'const grades = [15, 9, 18];\nconsole.log(grades.some((g) => g < 10));\nconsole.log(grades.every((g) => g <= 20));', 'some و every'),
        M('مجموع سبد', 'تابع `cartTotal(items)` جمع `price * qty` را با reduce حساب کند.', 'function cartTotal(items) {\n}\n',
          'function cartTotal(items) {\n  return items.reduce((s, i) => s + i.price * i.qty, 0);\n}', 'مقدار اولیه‌ی ۰', 2,
          ['cartTotal([{ price: 10, qty: 2 }, { price: 5, qty: 1 }])', 'cartTotal([])']),
        M('شمارش تکرار', 'تابع `countBy(arr)` آبجکتی از «مقدار: تعداد» برگرداند.', 'function countBy(arr) {\n}\n',
          'function countBy(arr) {\n  return arr.reduce((acc, x) => {\n    acc[x] = (acc[x] || 0) + 1;\n    return acc;\n  }, {});\n}',
          'انباره را آبجکت خالی بگیر.', 3, ['countBy(["a", "b", "a"])', 'countBy([])']),
    ], [
        PO('خروجی چیست؟', 'console.log([1, 2, 3].reduce((a, b) => a + b, 10));', ['6', '16', '10'], 1, 'از ۱۰ شروع می‌شود.'),
        TF('every روی خالی', '`[].every(x => x > 0)` برابر true است.', True, 'هیچ عنصری شرط را نقض نمی‌کند.', d=3),
    ]),
]
