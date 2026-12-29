"""
جلسه‌های ۳۱ تا ۴۴: DOM، رویداد، localStorage و پروژه.

کد اولیه‌ی هر مأموریت صفحه را با document.body.innerHTML می‌سازد. ورودی‌های نمونه رفتار
کاربر را شبیه‌سازی می‌کنند ($click، $type، $submit، $key و …). داخل راه‌حل مرجع از اسم
متغیرهایی که در صورت مأموریت نیامده استفاده کن تا اجباری نشوند.
"""
from .base import lesson, M, TF, PO, FB, OL, MP, FBUG


def page(html):
    return f"// صفحه‌ی این مأموریت (پاکش نکن)\ndocument.body.innerHTML = '{html}';\n\n"


def dom(title, description, html, code, hint, difficulty, calls, alternatives=()):
    return M(title, description, page(html), page(html) + code, hint, difficulty, calls,
             [page(html) + alt for alt in alternatives])


_H = '<h1 id="title">سلام</h1><p class="note">یک</p><p class="note">دو</p>'
_LIST = '<ul id="list"><li>الف</li><li>ب</li></ul>'
_BOX = '<div id="box" class="card">جعبه</div><button id="btn">بزن</button>'
_FORM = '<form id="form"><input id="name" name="name"><button>ثبت</button></form><p id="msg"></p>'
_TODO = '<form id="form"><input id="task"><button>افزودن</button></form><ul id="list"></ul><span id="count">0</span>'

LESSONS = [
    lesson('dom', 'آشنایی با DOM', 'document و درخت عناصر صفحه.', [
        dom('اولین تغییر', 'متن عنصر با id `title` را به `خوش آمدی` تغییر بده.', _H,
            'document.getElementById("title").textContent = "خوش آمدی";', 'getElementById و textContent', 1, ['$text("#title")']),
        dom('شمردن عناصر', 'تعداد پاراگراف‌ها (`p`) را چاپ کن و سپس تعداد فرزندهای body را.', _H,
            'console.log(document.querySelectorAll("p").length);\nconsole.log(document.body.children.length);',
            'querySelectorAll و children', 1, []),
        dom('گشتن در درخت', 'با children، متن اولین و آخرین `li` لیست را چاپ کن.', _LIST,
            'const listEl = document.getElementById("list");\nconsole.log(listEl.firstElementChild.textContent);\nconsole.log(listEl.lastElementChild.textContent);',
            'firstElementChild و lastElementChild', 2, []),
    ], [
        TF('DOM', 'DOM نمایش درختیِ صفحه در JavaScript است.', True, 'هر تگ یک گره است.'),
        FB('ریشه', '___.getElementById("x");', ['document'], ['document', 'window', 'html'], 'متدهای DOM روی document.'),
    ]),
    lesson('selectors', 'انتخاب عناصر صفحه', 'getElementById، querySelector و querySelectorAll.', [
        dom('با کلاس', 'متن همه‌ی عناصر با کلاس `note` را هر کدام در یک خط چاپ کن.', _H,
            'document.querySelectorAll(".note").forEach((p) => console.log(p.textContent));', 'querySelectorAll(".note")', 1, [],
            ['for (const p of document.getElementsByClassName("note")) console.log(p.textContent);']),
        dom('سلکتور ترکیبی', 'متن `li` دوم داخل `#list` را به `جیم` تغییر بده.', _LIST,
            'document.querySelector("#list li:nth-child(2)").textContent = "جیم";', ':nth-child(2) یا :last-child', 2, ['$texts("#list li")']),
        dom('تابع انتخابگر', 'تابع `textOf(selector)` متن اولین عنصر منطبق را بدهد و اگر نبود `""`.', _H,
            'function textOf(selector) {\n  const found = document.querySelector(selector);\n  return found ? found.textContent : "";\n}',
            'querySelector ممکن است null بدهد.', 2, ['textOf("#title")', 'textOf(".note")', 'textOf("#nope")']),
    ], [
        MP('سلکتور', [['#a', 'با id'], ['.a', 'با کلاس'], ['a', 'با نام تگ']], 'مثل CSS.'),
        TF('querySelector', 'querySelector همه‌ی موارد منطبق را برمی‌گرداند.', False, 'فقط اولین مورد.'),
    ]),
    lesson('content', 'تغییر محتوای عناصر', 'textContent، innerHTML و ویژگی‌ها.', [
        dom('متن پررنگ', 'داخل `#box` با innerHTML این را بگذار: `<b>مهم</b>`', _BOX,
            'document.querySelector("#box").innerHTML = "<b>مهم</b>";', 'innerHTML', 1, ['$html("#box")', '$count("#box b")']),
        dom('ویژگی‌ها', 'به لینک `#link` مقدار href برابر `https://parse-x.ir` و title برابر `سایت` بده.', '<a id="link">برو</a>',
            'const linkEl = document.querySelector("#link");\nlinkEl.setAttribute("href", "https://parse-x.ir");\nlinkEl.title = "سایت";',
            'setAttribute یا a.href', 2, ['document.querySelector("#link").getAttribute("href")', 'document.querySelector("#link").title']),
        dom('استایل', 'رنگ متن `#title` را `red` و اندازه‌ی فونت را `30px` کن.', _H,
            'const h = document.querySelector("#title");\nh.style.color = "red";\nh.style.fontSize = "30px";', 'style.fontSize', 2,
            ['document.querySelector("#title").style.color', 'document.querySelector("#title").style.fontSize']),
    ], [
        TF('امنیت', 'گذاشتن متن کاربر با innerHTML می‌تواند خطر XSS داشته باشد.', True, 'برای متن از textContent استفاده کن.', d=2),
        FB('فقط متن', 'el.___ = "سلام";', ['textContent'], ['textContent', 'innerHTML', 'value'], 'متن ساده.'),
    ]),
    lesson('elements', 'ساخت و مدیریت عناصر', 'createElement، append و remove.', [
        dom('آیتم جدید', 'یک `li` با متن `ج` بساز و به انتهای `#list` اضافه کن.', _LIST,
            'const newItem = document.createElement("li");\nnewItem.textContent = "ج";\ndocument.querySelector("#list").appendChild(newItem);',
            'createElement و appendChild', 1, ['$texts("#list li")']),
        dom('حذف', 'اولین آیتم `#list` را حذف کن.', _LIST,
            'document.querySelector("#list li").remove();', 'remove()', 1, ['$texts("#list li")', '$count("li")']),
        dom('رندر آرایه', 'تابع `render(items)` لیست `#list` را خالی و برای هر عضو یک `li` بسازد.', _LIST,
            'function render(items) {\n  const ul = document.querySelector("#list");\n  ul.innerHTML = "";\n  items.forEach((t) => {\n    const li = document.createElement("li");\n    li.textContent = t;\n    ul.append(li);\n  });\n}',
            'اول innerHTML = ""', 3, ['render(["x", "y", "z"])', '$texts("#list li")', 'render([])', '$count("li")']),
    ], [
        OL('ساخت عنصر', ['const p = document.createElement("p");', 'p.textContent = "hi";', 'document.body.appendChild(p);'],
           ['document.body.create("p");'], 'بساز، پر کن، اضافه کن.'),
        TF('createElement', 'عنصر ساخته‌شده بلافاصله در صفحه دیده می‌شود.', False, 'باید به صفحه اضافه شود.'),
    ]),
    lesson('classlist', 'کار با classList', 'add، remove، toggle و contains.', [
        dom('افزودن کلاس', 'به `#box` کلاس `active` اضافه و کلاس `card` را حذف کن.', _BOX,
            'const boxEl = document.querySelector("#box");\nboxEl.classList.add("active");\nboxEl.classList.remove("card");',
            'classList.add / remove', 1, ['$classes("#box")']),
        dom('بررسی', 'چاپ کن آیا `#box` کلاس `card` دارد؟ و آیا کلاس `dark` دارد؟', _BOX,
            'const list = document.querySelector("#box").classList;\nconsole.log(list.contains("card"));\nconsole.log(list.contains("dark"));',
            'contains', 1, []),
        dom('روشن و خاموش', 'تابع `toggleDark()` کلاس `dark` را روی body عوض کند و وضعیت تازه (true/false) را برگرداند.', _BOX,
            'function toggleDark() {\n  return document.body.classList.toggle("dark");\n}', 'toggle مقدار برمی‌گرداند.', 2,
            ['toggleDark()', 'toggleDark()', 'toggleDark()', 'document.body.classList.contains("dark")']),
    ], [
        PO('خروجی چیست؟', 'const s = new Set(["a"]);\nconsole.log(s.has("a"));', ['true', 'false', 'a'], 0,
           'مثل classList.contains، عضویت را می‌پرسد.'),
        MP('متدها', [['add', 'افزودن'], ['remove', 'حذف'], ['toggle', 'برعکس کردن'], ['contains', 'بررسی']], 'classList'),
    ]),
    lesson('events', 'آشنایی با Event', 'addEventListener و آبجکت رویداد.', [
        dom('اولین کلیک', 'با کلیک روی `#btn` متن `#box` برابر `کلیک شد` شود.', _BOX,
            'document.querySelector("#btn").addEventListener("click", () => {\n  document.querySelector("#box").textContent = "کلیک شد";\n});',
            'addEventListener("click", ...)', 1, ['$text("#box")', '$click("#btn")', '$text("#box")']),
        dom('شمارنده', 'هر کلیک روی `#plus` عدد `#num` را یکی زیاد کند.', '<span id="num">0</span><button id="plus">+</button>',
            'let n = 0;\ndocument.querySelector("#plus").addEventListener("click", () => {\n  n += 1;\n  document.querySelector("#num").textContent = n;\n});',
            'یک متغیر بیرون از تابع', 2, ['$click("#plus")', '$click("#plus")', '$click("#plus")', '$text("#num")'],
            ['document.querySelector("#plus").onclick = () => {\n  const s = document.querySelector("#num");\n  s.textContent = Number(s.textContent) + 1;\n};']),
        dom('event.target', 'روی `#list` **یک** شنونده بگذار؛ با کلیک روی هر `li` متنش را چاپ کن.', _LIST,
            'document.querySelector("#list").addEventListener("click", (e) => {\n  if (e.target.tagName === "LI") console.log(e.target.textContent);\n});',
            'event delegation', 3, ['$click("li:first-child")', '$click("li:last-child")', '$click("#list")']),
    ], [
        FB('شنونده', 'btn.___("click", handler);', ['addEventListener'], ['addEventListener', 'onEvent', 'listen'], 'ثبت رویداد.'),
        TF('فراخوانی زودهنگام', 'در addEventListener باید نوشت handler() با پرانتز.', False, 'خود تابع را بده، نه نتیجه‌اش را.'),
    ]),
    lesson('mouse_keyboard', 'رویدادهای Mouse و Keyboard', 'dblclick، mouseenter، mouseleave و keydown.', [
        dom('ورود و خروج', 'با mouseenter روی `#box` کلاس `hover` اضافه و با mouseleave حذف شود.', _BOX,
            'const boxEl = document.querySelector("#box");\nboxEl.addEventListener("mouseenter", () => boxEl.classList.add("hover"));\nboxEl.addEventListener("mouseleave", () => boxEl.classList.remove("hover"));',
            'دو شنونده', 2, ['$fire("#box", "mouseenter")', '$classes("#box")', '$fire("#box", "mouseleave")', '$classes("#box")']),
        dom('دابل‌کلیک', 'با dblclick روی `#box` متنش `دوبار!` شود.', _BOX,
            'document.querySelector("#box").addEventListener("dblclick", (e) => {\n  e.target.textContent = "دوبار!";\n});',
            'نام رویداد dblclick است.', 1, ['$click("#box")', '$text("#box")', '$fire("#box", "dblclick")', '$text("#box")']),
        dom('کلید Enter', 'در `#name` وقتی کلید Enter زده شد، مقدار ورودی را در `#msg` بنویس.', _FORM,
            'document.querySelector("#name").addEventListener("keydown", (e) => {\n  if (e.key === "Enter") document.querySelector("#msg").textContent = e.target.value;\n});',
            'event.key', 2, ['$type("#name", "سارا")', '$key("#name", "a")', '$text("#msg")', '$key("#name", "Enter")', '$text("#msg")']),
    ], [
        MP('رویداد', [['click', 'کلیک'], ['dblclick', 'دو بار کلیک'], ['keydown', 'فشردن کلید'], ['mouseenter', 'ورود موس']], 'رویدادهای رایج.'),
        PO('خروجی چیست؟', 'const e = { key: "Escape" };\nconsole.log(e.key === "Esc");', ['true', 'false', 'undefined'], 1,
           'نام کلید دقیقاً Escape است.', d=2),
    ]),
    lesson('input_events', 'رویدادهای Input و Form', 'input، change، focus و blur.', [
        dom('پیش‌نمایش زنده', 'هر بار `#name` تغییر کرد (رویداد input) مقدارش را در `#msg` بنویس.', _FORM,
            'document.querySelector("#name").addEventListener("input", (e) => {\n  document.querySelector("#msg").textContent = e.target.value;\n});',
            'رویداد input', 1, ['$type("#name", "ali")', '$text("#msg")', '$type("#name", "")', '$text("#msg")']),
        dom('شمارنده‌ی حرف', 'زیر ورودی، تعداد حرف‌ها را در `#msg` نشان بده.', _FORM,
            'const field = document.querySelector("#name");\nfield.addEventListener("input", () => {\n  document.querySelector("#msg").textContent = field.value.length;\n});',
            'value.length', 2, ['$type("#name", "سلام")', '$text("#msg")', '$type("#name", "abcdefg")', '$text("#msg")']),
        dom('پذیرش قوانین', 'دکمه‌ی `#go` فقط وقتی تیک `#ok` خورده فعال باشد (رویداد change).',
            '<input type="checkbox" id="ok"><button id="go" disabled>ادامه</button>',
            'document.querySelector("#ok").addEventListener("change", (e) => {\n  document.querySelector("#go").disabled = !e.target.checked;\n});',
            'e.target.checked', 3, ['document.querySelector("#go").disabled', '$check("#ok")', 'document.querySelector("#go").disabled',
                                    '$check("#ok")', 'document.querySelector("#go").disabled']),
    ], [
        TF('input و change', 'رویداد input با هر تغییر حرف رخ می‌دهد.', True, 'change معمولاً بعد از ترک فیلد.'),
        FB('مقدار ورودی', 'const text = input.___;', ['value'], ['value', 'textContent', 'innerHTML'], 'مقدار فیلد در value است.'),
    ]),
    lesson('submit', 'مدیریت ارسال فرم', 'submit، preventDefault و اعتبارسنجی.', [
        dom('جلوگیری از رفرش', 'با submit فرم `#form` رفرش را بگیر و `ثبت شد` را در `#msg` بنویس.', _FORM,
            'document.querySelector("#form").addEventListener("submit", (e) => {\n  e.preventDefault();\n  document.querySelector("#msg").textContent = "ثبت شد";\n});',
            'e.preventDefault()', 1, ['$submit("#form")', '$text("#msg")']),
        dom('اعتبارسنجی', 'اگر `#name` (بدون فاصله‌ی دو سر) خالی بود در `#msg` بنویس `نام لازم است`، وگرنه `سلام نام`.', _FORM,
            'document.querySelector("#form").addEventListener("submit", (e) => {\n  e.preventDefault();\n  const v = document.querySelector("#name").value.trim();\n  document.querySelector("#msg").textContent = v ? "سلام " + v : "نام لازم است";\n});',
            'trim()', 2, ['$submit("#form")', '$text("#msg")', '$type("#name", "  ")', '$submit("#form")', '$text("#msg")',
                          '$type("#name", " رضا ")', '$click("button")', '$text("#msg")']),
        dom('پاک‌کردن فرم', 'بعد از ارسال، مقدار `#name` را در `#msg` بنویس و فرم را reset کن.', _FORM,
            'const formEl = document.querySelector("#form");\nformEl.addEventListener("submit", (e) => {\n  e.preventDefault();\n  document.querySelector("#msg").textContent = document.querySelector("#name").value;\n  formEl.reset();\n});',
            'form.reset()', 3, ['$type("#name", "x")', '$submit("#form")', '$text("#msg")', 'document.querySelector("#name").value']),
    ], [
        TF('preventDefault', 'preventDefault رفتار پیش‌فرض مرورگر را متوقف می‌کند.', True, 'مثلاً ارسال و رفرش فرم.'),
        FBUG('🐞 صفحه رفرش می‌شود', ['form.addEventListener("submit", (e) => {', '  e.preventDefault;', '});'], [2],
             'پرانتز فراخوانی فراموش شده است.'),
    ]),
    lesson('window_events', 'رویدادهای Window', 'load، resize، scroll و keydown سراسری.', [
        dom('آماده‌ام', 'با رویداد load پنجره در `#box` بنویس `آماده`.', _BOX,
            'window.addEventListener("load", () => {\n  document.querySelector("#box").textContent = "آماده";\n});',
            'window.addEventListener("load", …)', 1, ['$fire("window", "load")', '$text("#box")']),
        dom('واکنش‌گرا', 'با resize: اگر `window.innerWidth` کمتر از ۶۰۰ بود در `#box` بنویس `موبایل` وگرنه `دسکتاپ`.', _BOX,
            'window.addEventListener("resize", () => {\n  document.querySelector("#box").textContent = window.innerWidth < 600 ? "موبایل" : "دسکتاپ";\n});',
            'window.innerWidth', 2, ['$resize(400)', '$text("#box")', '$resize(1200)', '$text("#box")']),
        dom('دکمه‌ی بالا', 'با scroll: وقتی `window.scrollY` بیشتر از ۲۰۰ است کلاس `show` به `#btn` اضافه و وگرنه حذف شود.', _BOX,
            'window.addEventListener("scroll", () => {\n  document.querySelector("#btn").classList.toggle("show", window.scrollY > 200);\n});',
            'toggle(name, شرط)', 3, ['scrollTo(0, 500)', '$classes("#btn")', 'scrollTo(0, 10)', '$classes("#btn")']),
    ], [
        MP('رویداد window', [['load', 'بارگذاری کامل'], ['resize', 'تغییر اندازه'], ['scroll', 'پیمایش']], 'رویدادهای پنجره.'),
        TF('window', 'window شیء سراسری مرورگر است.', True, 'document هم عضوی از آن است.'),
    ]),
    lesson('storage', 'آشنایی با Local Storage', 'setItem، getItem و removeItem.', [
        M('ذخیره‌ی ساده', 'کلید `theme` را با مقدار `dark` ذخیره کن، سپس بخوان و چاپ کن.', '',
          'localStorage.setItem("theme", "dark");\nconsole.log(localStorage.getItem("theme"));', 'setItem و getItem', 1,
          ['localStorage.getItem("theme")']),
        M('عددها متن می‌شوند', 'کلید `count` را با عدد `5` ذخیره کن و نوع مقدار خوانده‌شده را چاپ کن.', '',
          'localStorage.setItem("count", 5);\nconsole.log(typeof localStorage.getItem("count"));', 'همه چیز رشته ذخیره می‌شود.', 2,
          ['localStorage.getItem("count")']),
        M('شمارنده‌ی بازدید', 'تابع `visit()` کلید `visits` را یکی زیاد کند و عدد تازه را برگرداند.', 'function visit() {\n}\n',
          'function visit() {\n  const n = Number(localStorage.getItem("visits") || 0) + 1;\n  localStorage.setItem("visits", n);\n  return n;\n}',
          'getItem برای کلید ناموجود null است.', 3, ['visit()', 'visit()', 'visit()', 'localStorage.getItem("visits")']),
    ], [
        PO('خروجی چیست؟', 'const m = new Map();\nconsole.log(m.get("x") ?? "نیست");', ['null', 'نیست', 'undefined'], 1,
           'مثل getItem، کلید ناموجود مقدار ندارد (getItem مقدار null می‌دهد).', d=2),
        TF('ماندگاری', 'داده‌ی localStorage با بستن تب پاک می‌شود.', False, 'برخلاف sessionStorage می‌ماند.'),
    ]),
    lesson('storage_json', 'JSON و مدیریت اطلاعات در Local Storage', 'ذخیره‌ی آرایه و آبجکت.', [
        M('ذخیره‌ی آبجکت', 'آبجکت `user` را با کلید `user` به‌صورت JSON ذخیره کن.', 'const user = { name: "Mina", level: 3 };\n',
          'const user = { name: "Mina", level: 3 };\nlocalStorage.setItem("user", JSON.stringify(user));', 'JSON.stringify', 1,
          ['JSON.parse(localStorage.getItem("user"))']),
        M('بارگذاری امن', 'تابع `load(key)` آرایه‌ی ذخیره‌شده را برگرداند و اگر نبود `[]`.', 'function load(key) {\n}\n',
          'function load(key) {\n  return JSON.parse(localStorage.getItem(key)) || [];\n}', 'JSON.parse(null) برابر null است.', 2,
          ['load("none")', 'localStorage.setItem("n", "[1,2]")', 'load("n")']),
        M('افزودن به لیست', 'تابع `addItem(text)` متن را به آرایه‌ی کلید `items` اضافه کند.', 'function addItem(text) {\n}\n',
          'function addItem(text) {\n  const all = JSON.parse(localStorage.getItem("items") || "[]");\n  all.push(text);\n  localStorage.setItem("items", JSON.stringify(all));\n}',
          'بخوان، اضافه کن، ذخیره کن.', 3, ['addItem("a")', 'addItem("b")', 'localStorage.getItem("items")']),
    ], [
        PO('خروجی چیست؟', 'console.log(String({ a: 1 }));', ['{a:1}', '[object Object]', '1'], 1,
           'برای همین باید JSON.stringify کرد.', d=2),
        FB('برگرداندن', 'const list = JSON.___(localStorage.getItem("list"));', ['parse'], ['parse', 'stringify', 'load'], 'متن به داده.'),
    ]),
    lesson('storage_manage', 'مدیریت اطلاعات ذخیره‌شده', 'به‌روزرسانی، حذف و پاک‌سازی.', [
        M('حذف یک کلید', 'کلید `token` را حذف کن و تعداد کلیدهای باقی‌مانده را چاپ کن.',
          'localStorage.setItem("token", "123");\nlocalStorage.setItem("lang", "fa");\n',
          'localStorage.setItem("token", "123");\nlocalStorage.setItem("lang", "fa");\nlocalStorage.removeItem("token");\nconsole.log(localStorage.length);',
          'removeItem و length', 1, ['localStorage.getItem("token")', 'localStorage.getItem("lang")']),
        M('پاک‌سازی کامل', 'تابع `logout()` همه‌ی داده‌ها را پاک کند.', 'function logout() {\n}\n',
          'function logout() {\n  localStorage.clear();\n}', 'clear()', 1,
          ['localStorage.setItem("a", "1")', 'logout()', 'localStorage.length']),
        M('ویرایش رکورد', 'تابع `rename(id, title)` عنوان رکورد با آن id را در آرایه‌ی کلید `notes` عوض کند.',
          'localStorage.setItem("notes", JSON.stringify([{ id: 1, title: "a" }, { id: 2, title: "b" }]));\n\nfunction rename(id, title) {\n}\n',
          'localStorage.setItem("notes", JSON.stringify([{ id: 1, title: "a" }, { id: 2, title: "b" }]));\nfunction rename(id, title) {\n  const all = JSON.parse(localStorage.getItem("notes"));\n  const next = all.map((x) => (x.id === id ? { ...x, title } : x));\n  localStorage.setItem("notes", JSON.stringify(next));\n}',
          'بخوان، map کن، ذخیره کن.', 3, ['rename(2, "تازه")', 'JSON.parse(localStorage.getItem("notes"))']),
    ], [
        MP('متد storage', [['setItem', 'ذخیره'], ['getItem', 'خواندن'], ['removeItem', 'حذف یک کلید'], ['clear', 'حذف همه']], 'چهار متد اصلی.'),
        TF('حذف', 'removeItem همه‌ی کلیدها را پاک می‌کند.', False, 'فقط همان کلید را.'),
    ]),
    lesson('todo', 'ساخت پروژه To-Do List', 'ترکیب DOM، رویداد و localStorage.', [
        dom('افزودن کار', 'با ارسال فرم، متن `#task` (اگر خالی نبود) به‌صورت `li` به `#list` اضافه و ورودی خالی شود.', _TODO,
            'document.querySelector("#form").addEventListener("submit", (e) => {\n  e.preventDefault();\n  const input = document.querySelector("#task");\n  const text = input.value.trim();\n  if (!text) return;\n  const li = document.createElement("li");\n  li.textContent = text;\n  document.querySelector("#list").append(li);\n  input.value = "";\n});',
            'submit و createElement', 2, ['$type("#task", "نان")', '$submit("#form")', '$submit("#form")', '$type("#task", "شیر")',
                                         '$submit("#form")', '$texts("#list li")', 'document.querySelector("#task").value']),
        dom('تیک و حذف', 'کلیک روی هر `li` کلاس `done` را عوض کند و دابل‌کلیک آن را حذف کند (روی `#list` شنونده بگذار).',
            '<ul id="list"><li>a</li><li>b</li></ul>',
            'const listEl = document.querySelector("#list");\nlistEl.addEventListener("click", (e) => {\n  if (e.target.tagName === "LI") e.target.classList.toggle("done");\n});\nlistEl.addEventListener("dblclick", (e) => {\n  if (e.target.tagName === "LI") e.target.remove();\n});',
            'event delegation', 2, ['$click("li")', '$count("li.done")', '$fire("li:last-child", "dblclick")', '$texts("li")']),
        dom('نسخه‌ی کامل', 'تابع‌های `add(text)` و `removeAt(i)` کارها را در کلید `todos` نگه دارند و `#list` و `#count` را به‌روز کنند.', _TODO,
            'const read = () => JSON.parse(localStorage.getItem("todos") || "[]");\nfunction save(all) {\n  localStorage.setItem("todos", JSON.stringify(all));\n  const ul = document.querySelector("#list");\n  ul.innerHTML = "";\n  all.forEach((t) => {\n    const li = document.createElement("li");\n    li.textContent = t;\n    ul.append(li);\n  });\n  document.querySelector("#count").textContent = all.length;\n}\nfunction add(text) {\n  save([...read(), text]);\n}\nfunction removeAt(i) {\n  save(read().filter((_, j) => j !== i));\n}',
            'یک تابع مشترک برای ذخیره و رندر بساز.', 3, ['add("a")', 'add("b")', '$texts("li")', 'removeAt(0)', '$texts("li")',
                                                        '$text("#count")', 'localStorage.getItem("todos")']),
    ], [
        OL('جریان افزودن کار', ['const todos = JSON.parse(localStorage.getItem("todos") || "[]");', 'todos.push(text);',
                               'localStorage.setItem("todos", JSON.stringify(todos));', 'render(todos);'],
           ['localStorage.setItem("todos", todos);'], 'بخوان، اضافه کن، ذخیره کن، نمایش بده.', d=3),
        TF('رندر', 'بعد از تغییر داده باید صفحه دوباره رندر شود.', True, 'DOM خودکار از داده خبر ندارد.'),
    ]),
]
