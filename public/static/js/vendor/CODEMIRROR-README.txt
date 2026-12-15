codemirror-js.bundle.js — ویرایشگر کد (CodeMirror 6) برای تب «مأموریت‌ها»

- مجوز: MIT — Copyright (C) 2018-2021 by Marijn Haverbeke <marijn@haverbeke.berlin> and others
  (https://codemirror.net/ ، پکیج‌های @codemirror/* و @lezer/*)
- نسخه‌های استفاده‌شده: codemirror 6.0.1، @codemirror/view 6.43.15، @codemirror/state 6.7.6،
  @codemirror/lang-javascript 6.2.2، @codemirror/language 6.13.1، @codemirror/commands 6.11.1
- این فایل یک باندل آماده است (بدون نیاز به npm روی سرور). برای ساخت دوباره:

    npm init -y
    npm i codemirror@6.0.1 @codemirror/lang-javascript@6.2.2 @codemirror/state @codemirror/view \
          @codemirror/language @codemirror/commands @codemirror/autocomplete @lezer/highlight esbuild
    npx esbuild codemirror-entry.js --bundle --minify --format=iife --target=es2019 \
          --legal-comments=none --outfile=codemirror-js.bundle.js

  فایل ورودی در src/codemirror-entry.js است.
