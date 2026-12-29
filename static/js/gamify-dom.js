/* ═══════════════════════════════════════════════════════
   مرورگر شبیه‌سازی‌شده برای مأموریت‌های DOM، رویداد و localStorage

   سرور (core/sandbox.py) و Web Worker مرورگر (gamify-runner.js) هر دو همین فایل را
   اجرا می‌کنند تا «اجرای کد» و «ثبت و بررسی» یک رفتار داشته باشند.

   این یک مرورگر کامل نیست: فقط بخشی که در درس‌ها استفاده می‌شود.
   - صفحه در ابتدا خالی است؛ هر مأموریت در کد اولیه‌اش document.body.innerHTML را می‌سازد.
   - سلکتورها: tag، #id، .class، [attr]، [attr="v"]، :checked، :first-child،
     :last-child، :nth-child(n)، فرزند (>) و نواده (فاصله) و ویرگول.
   - کمکی‌های ورودی‌های نمونه: $click، $type، $check، $submit، $key، $fire،
     $resize، $text، $texts، $html، $count، $classes
   ═══════════════════════════════════════════════════════ */
(function (root) {
  'use strict';
  if (root.__px_dom) return;

  var VOID = { area: 1, base: 1, br: 1, col: 1, embed: 1, hr: 1, img: 1, input: 1, link: 1, meta: 1, source: 1, wbr: 1 };
  var NO_BUBBLE = { focus: 1, blur: 1, load: 1, resize: 1, mouseenter: 1, mouseleave: 1 };

  function domError(name, message) {
    var e = new Error(message);
    e.name = name;
    return e;
  }

  // ─── رویدادها ───
  class PXEvent {
    constructor(type, init) {
      init = init || {};
      this.type = String(type);
      this.bubbles = init.bubbles === undefined ? !NO_BUBBLE[this.type] : !!init.bubbles;
      this.cancelable = init.cancelable === undefined ? true : !!init.cancelable;
      this.defaultPrevented = false;
      this.target = null;
      this.currentTarget = null;
      this.detail = init.detail === undefined ? null : init.detail;
      for (var key in init) if (!(key in this)) this[key] = init[key];
      Object.defineProperty(this, '_stop', { value: false, writable: true });
    }
    preventDefault() { if (this.cancelable) this.defaultPrevented = true; }
    stopPropagation() { this._stop = true; }
  }

  var listenerStore = new WeakMap();
  function listenersOf(target, type) {
    var map = listenerStore.get(target);
    if (!map) { map = new Map(); listenerStore.set(target, map); }
    var list = map.get(type);
    if (!list) { list = []; map.set(type, list); }
    return list;
  }
  function addListener(target, type, fn, options) {
    if (typeof fn !== 'function') return;
    var list = listenersOf(target, String(type));
    for (var i = 0; i < list.length; i++) if (list[i].fn === fn) return;
    list.push({ fn: fn, once: !!(options && options.once) });
  }
  function removeListener(target, type, fn) {
    var list = listenersOf(target, String(type));
    for (var i = 0; i < list.length; i++) if (list[i].fn === fn) { list.splice(i, 1); return; }
  }
  function dispatch(target, event) {
    if (!(event instanceof PXEvent)) throw new TypeError('dispatchEvent یک Event می‌خواهد');
    event.target = target;
    var node = target;
    while (node) {
      event.currentTarget = node;
      var handler = node['on' + event.type];
      if (typeof handler === 'function') handler.call(node, event);
      listenersOf(node, event.type).slice().forEach(function (entry) {
        if (entry.once) removeListener(node, event.type, entry.fn);
        entry.fn.call(node, event);
      });
      if (event._stop || !event.bubbles) break;
      if (node === root) node = null;
      else if (node === doc) node = root;
      else if (node === doc.documentElement) node = doc;
      else node = node.parentNode;
    }
    event.currentTarget = null;
    return !event.defaultPrevented;
  }

  // ─── گره‌ها ───
  class PXNode {
    #parent = null;
    static setParent(node, parent) { node.#parent = parent; }
    get parentNode() { return this.#parent; }
    get parentElement() { return this.#parent instanceof PXElement ? this.#parent : null; }
    get nextElementSibling() { return sibling(this, 1); }
    get previousElementSibling() { return sibling(this, -1); }
    remove() {
      var p = this.parentNode;
      if (p) p.removeChild(this);
    }
    before(...items) { var p = this.parentNode; if (p) items.forEach((x) => p.insertBefore(toNode(x), this)); }
    after(...items) {
      var p = this.parentNode;
      if (!p) return;
      var list = p.childNodes;
      var next = list[list.indexOf(this) + 1] || null;
      items.forEach((x) => p.insertBefore(toNode(x), next));
    }
    replaceWith(...items) { this.before(...items); this.remove(); }
    addEventListener(type, fn, options) { addListener(this, type, fn, options); }
    removeEventListener(type, fn) { removeListener(this, type, fn); }
    dispatchEvent(event) { return dispatch(this, event); }
  }

  function sibling(node, step) {
    var p = node.parentNode;
    if (!p) return null;
    var list = p.childNodes;
    for (var i = list.indexOf(node) + step; i >= 0 && i < list.length; i += step) {
      if (list[i] instanceof PXElement) return list[i];
    }
    return null;
  }

  class PXText extends PXNode {
    constructor(text) { super(); this.data = String(text); }
    get nodeType() { return 3; }
    get textContent() { return this.data; }
    set textContent(v) { this.data = String(v); }
  }

  function toNode(x) { return x instanceof PXNode ? x : new PXText(x); }

  var NODE_LIMIT = 3000;

  class PXElement extends PXNode {
    #tag; #attrs = new Map(); #children = []; #value = null; #checked = null; #style = null;
    constructor(tag) { super(); this.#tag = String(tag).toLowerCase(); }

    get nodeType() { return 1; }
    get tagName() { return this.#tag.toUpperCase(); }
    get nodeName() { return this.tagName; }
    get childNodes() { return this.#children.slice(); }
    get children() { return this.#children.filter((c) => c instanceof PXElement); }
    get childElementCount() { return this.children.length; }
    get firstElementChild() { return this.children[0] || null; }
    get lastElementChild() { var c = this.children; return c[c.length - 1] || null; }
    get firstChild() { return this.#children[0] || null; }
    get lastChild() { return this.#children[this.#children.length - 1] || null; }

    // ─── ویژگی‌ها ───
    getAttribute(name) { name = String(name).toLowerCase(); return this.#attrs.has(name) ? this.#attrs.get(name) : null; }
    setAttribute(name, value) { this.#attrs.set(String(name).toLowerCase(), String(value)); }
    hasAttribute(name) { return this.#attrs.has(String(name).toLowerCase()); }
    removeAttribute(name) { this.#attrs.delete(String(name).toLowerCase()); }
    toggleAttribute(name, force) {
      var on = force === undefined ? !this.hasAttribute(name) : !!force;
      if (on) this.setAttribute(name, ''); else this.removeAttribute(name);
      return on;
    }
    getAttributeNames() { return Array.from(this.#attrs.keys()); }

    get id() { return this.getAttribute('id') || ''; }
    set id(v) { this.setAttribute('id', v); }
    get className() { return this.getAttribute('class') || ''; }
    set className(v) { this.setAttribute('class', v); }
    get classList() { return classListOf(this); }
    get name() { return this.getAttribute('name') || ''; }
    set name(v) { this.setAttribute('name', v); }
    get type() { return this.getAttribute('type') || (this.#tag === 'input' ? 'text' : this.#tag === 'button' ? 'submit' : ''); }
    set type(v) { this.setAttribute('type', v); }
    get placeholder() { return this.getAttribute('placeholder') || ''; }
    set placeholder(v) { this.setAttribute('placeholder', v); }
    get href() { return this.getAttribute('href') || ''; }
    set href(v) { this.setAttribute('href', v); }
    get src() { return this.getAttribute('src') || ''; }
    set src(v) { this.setAttribute('src', v); }
    get alt() { return this.getAttribute('alt') || ''; }
    set alt(v) { this.setAttribute('alt', v); }
    get title() { return this.getAttribute('title') || ''; }
    set title(v) { this.setAttribute('title', v); }
    get disabled() { return this.hasAttribute('disabled'); }
    set disabled(v) { this.toggleAttribute('disabled', !!v); }
    get hidden() { return this.hasAttribute('hidden'); }
    set hidden(v) { this.toggleAttribute('hidden', !!v); }

    get value() {
      if (this.#value !== null) return this.#value;
      if (this.#tag === 'textarea') return this.textContent;
      if (this.#tag === 'select') {
        var options = this.querySelectorAll('option');
        var chosen = options.filter((o) => o.hasAttribute('selected'))[0] || options[0];
        return chosen ? chosen.value : '';
      }
      if (this.#tag === 'option') return this.hasAttribute('value') ? this.getAttribute('value') : this.textContent;
      return this.getAttribute('value') || '';
    }
    set value(v) { this.#value = String(v); }
    get checked() { return this.#checked === null ? this.hasAttribute('checked') : this.#checked; }
    set checked(v) { this.#checked = !!v; }

    get dataset() {
      var el = this;
      var attr = (key) => 'data-' + String(key).replace(/[A-Z]/g, (c) => '-' + c.toLowerCase());
      var prop = (name) => name.slice(5).replace(/-([a-z])/g, (m, c) => c.toUpperCase());
      return new Proxy({}, {
        get: (t, k) => (typeof k === 'string' && el.hasAttribute(attr(k)) ? el.getAttribute(attr(k)) : undefined),
        set: (t, k, v) => { el.setAttribute(attr(k), v); return true; },
        has: (t, k) => el.hasAttribute(attr(k)),
        deleteProperty: (t, k) => { el.removeAttribute(attr(k)); return true; },
        ownKeys: () => el.getAttributeNames().filter((n) => n.indexOf('data-') === 0).map(prop),
        getOwnPropertyDescriptor: (t, k) => (el.hasAttribute(attr(k))
          ? { value: el.getAttribute(attr(k)), writable: true, enumerable: true, configurable: true } : undefined)
      });
    }

    get style() {
      if (!this.#style) {
        var style = {};
        Object.defineProperties(style, {
          setProperty: { value: (k, v) => { style[camel(k)] = String(v); } },
          getPropertyValue: { value: (k) => style[camel(k)] || '' },
          removeProperty: { value: (k) => { delete style[camel(k)]; } }
        });
        this.#style = style;
      }
      return this.#style;
    }

    // ─── درخت ───
    insertBefore(node, ref) {
      if (!(node instanceof PXNode)) throw new TypeError('فقط عنصر یا متن را می‌شود اضافه کرد');
      for (var p = this; p; p = p.parentNode) if (p === node) throw domError('HierarchyRequestError', 'عنصر نمی‌تواند داخل خودش برود');
      if (node instanceof PXElement && node.tagName === '#FRAGMENT') {
        node.childNodes.forEach((c) => this.insertBefore(c, ref));
        return node;
      }
      if (node === ref) return node;
      node.remove();
      var at = ref ? this.#children.indexOf(ref) : this.#children.length;
      if (at < 0) throw domError('NotFoundError', 'عنصر مرجع فرزند این عنصر نیست');
      if (this.#children.length >= NODE_LIMIT) throw new RangeError('تعداد عنصرهای صفحه خیلی زیاد شد');
      this.#children.splice(at, 0, node);
      PXNode.setParent(node, this);
      return node;
    }
    appendChild(node) { return this.insertBefore(node, null); }
    append(...items) { items.forEach((x) => this.appendChild(toNode(x))); }
    prepend(...items) { var first = this.#children[0] || null; items.forEach((x) => this.insertBefore(toNode(x), first)); }
    removeChild(node) {
      var at = this.#children.indexOf(node);
      if (at < 0) throw domError('NotFoundError', 'این عنصر فرزند این والد نیست');
      this.#children.splice(at, 1);
      PXNode.setParent(node, null);
      return node;
    }
    replaceChild(node, old) { this.insertBefore(node, old); this.removeChild(old); return old; }
    replaceChildren(...items) { this.#children.slice().forEach((c) => this.removeChild(c)); this.append(...items); }
    cloneNode(deep) {
      var copy = new PXElement(this.#tag);
      this.#attrs.forEach((v, k) => copy.setAttribute(k, v));
      if (deep) this.#children.forEach((c) => copy.appendChild(c instanceof PXElement ? c.cloneNode(true) : new PXText(c.data)));
      return copy;
    }
    contains(node) { for (; node; node = node.parentNode) if (node === this) return true; return false; }

    // ─── متن و HTML ───
    get textContent() { return this.#children.map((c) => c.textContent).join(''); }
    set textContent(v) {
      this.replaceChildren();
      if (v !== null && v !== '') this.appendChild(new PXText(v));
    }
    get innerText() { return this.textContent; }
    set innerText(v) { this.textContent = v; }
    get innerHTML() { return this.#children.map(serialize).join(''); }
    set innerHTML(v) { this.replaceChildren(); parseInto(this, String(v)); }
    get outerHTML() { return serialize(this); }
    get __pxHTML() { return serialize(this); }
    insertAdjacentHTML(where, html) {
      var box = new PXElement('div');
      parseInto(box, String(html));
      var nodes = box.childNodes;
      where = String(where).toLowerCase();
      if (where === 'beforeend') this.append(...nodes);
      else if (where === 'afterbegin') this.prepend(...nodes);
      else if (where === 'beforebegin') this.before(...nodes);
      else if (where === 'afterend') this.after(...nodes);
      else throw domError('SyntaxError', 'جای درج نامعتبر است: ' + where);
    }

    // ─── انتخاب ───
    matches(selector) { return parseSelector(selector).some((chain) => matchChain(this, chain, chain.length - 1)); }
    closest(selector) { for (var n = this; n instanceof PXElement; n = n.parentNode) if (n.matches(selector)) return n; return null; }
    querySelectorAll(selector) {
      var chains = parseSelector(selector), out = [];
      (function walk(node) {
        node.children.forEach((child) => {
          if (chains.some((chain) => matchChain(child, chain, chain.length - 1))) out.push(child);
          walk(child);
        });
      })(this);
      return out;
    }
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
    getElementsByClassName(name) { return this.querySelectorAll('.' + String(name).trim().split(/\s+/).join('.')); }
    getElementsByTagName(name) { return this.querySelectorAll(name); }

    // ─── رفتارهای پیش‌فرض ───
    click() {
      if (this.disabled) return;
      var toggle = this.#tag === 'input' && (this.type === 'checkbox' || this.type === 'radio');
      if (toggle) this.checked = this.type === 'radio' ? true : !this.checked;
      var allowed = dispatch(this, new PXEvent('click'));
      if (toggle) { dispatch(this, new PXEvent('input')); dispatch(this, new PXEvent('change')); }
      if (allowed && this.type === 'submit' && (this.#tag === 'button' || this.#tag === 'input')) {
        var form = this.closest('form');
        if (form) form.requestSubmit();
      }
    }
    focus() { if (doc.activeElement === this) return; doc.activeElement = this; dispatch(this, new PXEvent('focus')); }
    blur() { if (doc.activeElement !== this) return; doc.activeElement = doc.body; dispatch(this, new PXEvent('blur')); }
    requestSubmit() { return dispatch(this, new PXEvent('submit')); }
    submit() {}
    reset() {
      this.querySelectorAll('input, textarea, select').forEach((field) => { field.#value = null; field.#checked = null; });
      dispatch(this, new PXEvent('reset'));
    }
    get elements() {
      var list = this.querySelectorAll('input, textarea, select, button');
      list.forEach((field) => { if (field.name) list[field.name] = field; });
      return list;
    }
  }

  function camel(k) { return String(k).replace(/-([a-z])/g, (m, c) => c.toUpperCase()); }

  function classListOf(el) {
    var read = () => el.className.split(/\s+/).filter(Boolean);
    var write = (list) => { el.setAttribute('class', list.join(' ')); };
    var check = (name) => {
      name = String(name);
      if (!name || /\s/.test(name)) throw domError('InvalidCharacterError', 'نام کلاس نباید خالی یا فاصله‌دار باشد');
      return name;
    };
    var api = {
      add: (...names) => { var l = read(); names.forEach((n) => { check(n); if (l.indexOf(String(n)) < 0) l.push(String(n)); }); write(l); },
      remove: (...names) => { names.forEach(check); write(read().filter((c) => names.map(String).indexOf(c) < 0)); },
      contains: (name) => read().indexOf(String(name)) >= 0,
      toggle: (name, force) => {
        check(name);
        var on = force === undefined ? !api.contains(name) : !!force;
        if (on) api.add(name); else api.remove(name);
        return on;
      },
      replace: (a, b) => {
        if (!api.contains(a)) return false;
        write(read().map((c) => (c === String(a) ? check(b) : c)));
        return true;
      },
      item: (i) => read()[i] || null,
      forEach: (fn) => read().forEach(fn),
      toString: () => el.className,
      [Symbol.iterator]: () => read()[Symbol.iterator]()
    };
    Object.defineProperty(api, 'length', { get: () => read().length });
    Object.defineProperty(api, 'value', { get: () => el.className });
    return api;
  }

  // ─── HTML ───
  var ENTITIES = { '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'", '&nbsp;': '\u00a0', '&amp;': '&' };
  function decode(s) { return s.replace(/&(lt|gt|quot|#39|nbsp|amp);/g, (m) => ENTITIES[m]); }
  function escapeText(s) { return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }

  function serialize(node) {
    if (node instanceof PXText) return escapeText(node.data);
    var tag = node.tagName.toLowerCase();
    var attrs = node.getAttributeNames().map((n) => ' ' + n + '="' + escapeText(node.getAttribute(n)).replace(/"/g, '&quot;') + '"').join('');
    if (VOID[tag]) return '<' + tag + attrs + '>';
    return '<' + tag + attrs + '>' + node.childNodes.map(serialize).join('') + '</' + tag + '>';
  }

  function parseInto(parent, html) {
    var token = /<!--[\s\S]*?-->|<\/([a-zA-Z][\w-]*)\s*>|<([a-zA-Z][\w-]*)((?:\s+[^\s"'<>\/=]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?)*)\s*(\/?)>|([^<]+|<)/g;
    var stack = [parent], m;
    while ((m = token.exec(html))) {
      var top = stack[stack.length - 1];
      if (m[1]) {
        for (var i = stack.length - 1; i > 0; i--) {
          if (stack[i].tagName.toLowerCase() === m[1].toLowerCase()) { stack.length = i; break; }
        }
      } else if (m[2]) {
        var el = new PXElement(m[2]);
        var attr = /([^\s"'<>\/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?/g, a;
        while ((a = attr.exec(m[3]))) el.setAttribute(a[1], decode(a[2] !== undefined ? a[2] : a[3] !== undefined ? a[3] : a[4] || ''));
        top.appendChild(el);
        if (!VOID[m[2].toLowerCase()] && !m[4]) stack.push(el);
      } else if (m[5]) {
        top.appendChild(new PXText(decode(m[5])));
      }
    }
  }

  // ─── سلکتور ───
  var PART = /^(?:(\*|[a-zA-Z][\w-]*)|#([\w\u0080-\uffff-]+)|\.([\w\u0080-\uffff-]+)|\[([\w-]+)(?:=(?:"([^"]*)"|'([^']*)'|([^\]]*)))?\]|:(checked|disabled|first-child|last-child)|:nth-child\((\d+)\))/;

  function parseSelector(selector) {
    var text = String(selector).trim();
    var bad = () => domError('SyntaxError', 'سلکتور «' + selector + '» پشتیبانی نمی‌شود یا نادرست است');
    var chains = [], chain = [], step = { tests: [], combinator: null };
    var push = () => { if (!step.tests.length) throw bad(); chain.push(step); };
    while (text) {
      var m = PART.exec(text);
      if (m) {
        step.tests.push(m);
        text = text.slice(m[0].length);
        continue;
      }
      var comma = /^\s*,\s*/.exec(text), combinator = /^(\s*>\s*|\s+)/.exec(text);
      if (comma) { push(); chains.push(chain); chain = []; step = { tests: [], combinator: null }; text = text.slice(comma[0].length); }
      else if (combinator) { push(); step = { tests: [], combinator: combinator[0].trim() || ' ' }; text = text.slice(combinator[0].length); }
      else throw bad();
    }
    push();
    chains.push(chain);
    return chains;
  }

  function matchStep(el, step) {
    return step.tests.every((m) => {
      if (m[1]) return m[1] === '*' || el.tagName === m[1].toUpperCase();
      if (m[2]) return el.id === m[2];
      if (m[3]) return el.classList.contains(m[3]);
      if (m[4]) {
        if (!el.hasAttribute(m[4])) return false;
        var want = m[5] !== undefined ? m[5] : m[6] !== undefined ? m[6] : m[7];
        return want === undefined || el.getAttribute(m[4]) === want;
      }
      if (m[8] === 'checked') return !!el.checked;
      if (m[8] === 'disabled') return el.disabled;
      var siblings = el.parentNode ? el.parentNode.children : [el];
      if (m[8] === 'first-child') return siblings[0] === el;
      if (m[8] === 'last-child') return siblings[siblings.length - 1] === el;
      return siblings.indexOf(el) === Number(m[9]) - 1;
    });
  }

  function matchChain(el, chain, i) {
    if (!matchStep(el, chain[i])) return false;
    if (i === 0) return true;
    var parent = el.parentNode;
    if (chain[i].combinator === '>') return parent instanceof PXElement && matchChain(parent, chain, i - 1);
    for (; parent instanceof PXElement; parent = parent.parentNode) if (matchChain(parent, chain, i - 1)) return true;
    return false;
  }

  // ─── document ───
  var html = new PXElement('html'), head = new PXElement('head'), body = new PXElement('body');
  html.append(head, body);

  var doc = {};
  Object.defineProperties(doc, {
    documentElement: { value: html },
    head: { value: head },
    body: { value: body },
    activeElement: { value: body, writable: true },
    title: { value: '', writable: true },
    readyState: { value: 'complete' },
    createElement: { value: (tag) => new PXElement(tag) },
    createTextNode: { value: (text) => new PXText(text) },
    createDocumentFragment: { value: () => new PXElement('#fragment') },
    getElementById: { value: (id) => html.querySelectorAll('*').filter((e) => e.id === String(id))[0] || null },
    querySelector: { value: (s) => (html.matches(s) ? html : html.querySelector(s)) },
    querySelectorAll: { value: (s) => html.querySelectorAll(s) },
    getElementsByClassName: { value: (n) => html.getElementsByClassName(n) },
    getElementsByTagName: { value: (n) => html.getElementsByTagName(n) },
    addEventListener: { value: (t, f, o) => addListener(doc, t, f, o) },
    removeEventListener: { value: (t, f) => removeListener(doc, t, f) },
    dispatchEvent: { value: (e) => dispatch(doc, e) }
  });

  // ─── localStorage ───
  var data = new Map();
  var storage = {};
  Object.defineProperties(storage, {
    getItem: { value: (k) => (data.has(String(k)) ? data.get(String(k)) : null) },
    setItem: { value: (k, v) => {
      if (data.size >= 500 || String(v).length > 200000) throw domError('QuotaExceededError', 'حافظه پر شد');
      data.set(String(k), String(v));
    } },
    removeItem: { value: (k) => { data.delete(String(k)); } },
    clear: { value: () => { data.clear(); } },
    key: { value: (i) => Array.from(data.keys())[i] || null },
    length: { get: () => data.size }
  });

  // ─── کمکی‌های ورودی نمونه (رفتار کاربر را شبیه‌سازی می‌کنند) ───
  function need(selector) {
    var el = doc.querySelector(selector);
    if (!el) throw new Error('عنصر ' + selector + ' در صفحه پیدا نشد');
    return el;
  }
  function keyInit(key) { return { key: String(key), code: String(key).length === 1 ? 'Key' + String(key).toUpperCase() : String(key) }; }

  var helpers = {
    $click: (s) => { need(s).click(); },
    $type: (s, text) => {
      var el = need(s);
      el.focus();
      el.value = text;
      dispatch(el, new PXEvent('input'));
      dispatch(el, new PXEvent('change'));
    },
    $check: (s) => { need(s).click(); },
    // true یعنی کد preventDefault را صدا زده و صفحه دوباره بارگذاری نمی‌شود
    $submit: (s) => !need(s).requestSubmit(),
    $key: (s, key) => {
      var el = s === 'window' ? root : s === 'document' ? doc : need(s);
      dispatch(el, new PXEvent('keydown', keyInit(key)));
      dispatch(el, new PXEvent('keyup', keyInit(key)));
    },
    $fire: (s, type, init) => {
      var el = s === 'window' ? root : s === 'document' ? doc : need(s);
      var event = new PXEvent(type, init);
      dispatch(el, event);
      return event.defaultPrevented;
    },
    $resize: (width, height) => {
      root.innerWidth = width;
      if (height !== undefined) root.innerHeight = height;
      dispatch(root, new PXEvent('resize'));
    },
    $text: (s) => { var el = doc.querySelector(s); return el ? el.textContent : null; },
    $texts: (s) => doc.querySelectorAll(s).map((el) => el.textContent),
    $html: (s) => { var el = doc.querySelector(s); return el ? el.innerHTML : null; },
    $count: (s) => doc.querySelectorAll(s).length,
    $classes: (s) => { var el = doc.querySelector(s); return el ? Array.from(el.classList) : null; }
  };

  function define(name, value) {
    Object.defineProperty(root, name, { value: value, writable: true, enumerable: false, configurable: true });
  }
  define('window', root);
  define('document', doc);
  define('localStorage', storage);
  define('Event', PXEvent);
  define('CustomEvent', PXEvent);
  define('addEventListener', (t, f, o) => addListener(root, t, f, o));
  define('removeEventListener', (t, f) => removeListener(root, t, f));
  define('dispatchEvent', (e) => dispatch(root, e));
  define('innerWidth', 1280);
  define('innerHeight', 720);
  define('scrollX', 0);
  define('scrollY', 0);
  define('scrollTo', (x, y) => {
    var opts = typeof x === 'object' && x ? x : { left: x, top: y };
    root.scrollX = opts.left || 0;
    root.scrollY = opts.top || 0;
    dispatch(root, new PXEvent('scroll'));
  });
  if (!root.location || !root.importScripts) {
    define('location', { href: 'https://parse-x.ir/lesson', pathname: '/lesson', search: '', hash: '' });
  }
  define('alert', (message) => { if (root.console) root.console.log('alert: ' + String(message)); });
  define('confirm', () => true);
  define('prompt', () => null);
  Object.keys(helpers).forEach((name) => define(name, helpers[name]));
  define('__px_dom', true);
})(typeof self !== 'undefined' ? self : globalThis);
