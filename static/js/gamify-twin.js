/* ═══════════════════════════════════════════════════════
   همزاد دیجیتال: تب «همزاد من» + کارت خلاصه‌ی کنار ویدیو

   - رادار مهارت‌ها (SVG)، تحلیل، نوار تسلط، تکامل و نشان‌ها
   - داده از GET game_twin؛ بعد از هر پاسخ کوییز/مأموریت کهنه می‌شود و
     دفعه‌ی بعد که تب/کارت دیده شد دوباره گرفته می‌شود.
   - همه‌ی متن‌ها با textContent درج می‌شوند.
   ═══════════════════════════════════════════════════════ */
(function () {
    "use strict";

    var G = window.ParseXGame;
    if (!G) return;
    var config = G.config;
    var el = G.el,
        clear = G.clear,
        fa = G.fa;
    var SVG_NS = "http://www.w3.org/2000/svg";
    var MIN_RADAR_AXES = 3;
    var MAX_RADAR_AXES = 10; // بیشتر از این، برچسب‌ها روی هم می‌افتند → خلاصه‌ی دسته‌ای
    var BADGE_PREVIEW = 10;

    // وضعیت باز/بسته بعد از تازه‌شدن داده‌ها هم حفظ می‌شود
    var view = { analysis: false, badges: false, group: null };

    // مفهوم‌ها بر اساس «دسته»؛ اگر دسته‌ای تعریف نشده باشد، به‌ترتیب دوره تکه می‌شوند
    function groupSkills(skills) {
        var named = skills.some(function (s) {
            return s.group;
        });
        var size = Math.ceil(skills.length / 8);
        var groups = [],
            byName = {};
        skills.forEach(function (s, i) {
            var name = named ? s.group || "سایر" : "بخش " + fa(Math.floor(i / size) + 1);
            if (!byName[name]) {
                byName[name] = { name: name, skills: [] };
                groups.push(byName[name]);
            }
            byName[name].skills.push(s);
        });
        groups.forEach(function (g) {
            var started = g.skills.filter(function (s) {
                return s.attempts > 0;
            });
            var sum = function (list) {
                return list.reduce(function (t, s) {
                    return t + s.mastery;
                }, 0);
            };
            g.started = started.length;
            g.mastery = sum(g.skills) / g.skills.length; // پوشش کل دسته
            g.percent = Math.round(g.mastery * 100);
            g.status = !started.length ? "new" : sum(started) / started.length < 0.4 ? "weak" : "mid";
        });
        return groups;
    }

    // ─── بارگذاری مشترک (کش + کهنه‌شدن) ───
    var cache = null,
        stale = true,
        pending = null;

    function loadTwin() {
        if (cache && !stale) return Promise.resolve(cache);
        if (pending) return pending;
        pending = G.request(G.urlFor("twin")).then(
            function (data) {
                cache = data;
                stale = false;
                pending = null;
                G.twin = data;
                return data;
            },
            function (error) {
                pending = null;
                throw error;
            },
        );
        return pending;
    }
    G.loadTwin = loadTwin;
    function invalidate() {
        stale = true;
    }
    G.on("quiz", invalidate);
    G.on("attempt", invalidate);
    G.on("hint", invalidate);

    // ─── ابزارها ───
    function svg(tag, attrs) {
        var node = document.createElementNS(SVG_NS, tag);
        Object.keys(attrs || {}).forEach(function (k) {
            node.setAttribute(k, attrs[k]);
        });
        return node;
    }

    function shorten(text, max) {
        text = String(text);
        return text.length > max ? text.slice(0, max - 1) + "…" : text;
    }

    function button(text, className) {
        var b = el("button", className, text);
        b.type = "button";
        return b;
    }

    function sessionNumber() {
        return config.session_number;
    }

    // رفتن به یک مأموریت (همین جلسه: انتخاب مستقیم؛ جلسه‌ی دیگر: باز کردن همان صفحه)
    function goMissions(next) {
        if (next && next.session_number !== undefined && next.session_number !== sessionNumber()) {
            location.href = location.pathname.replace(/\/\d+\/?$/, "/" + next.session_number + "/") + "#missions";
            return;
        }
        G.pendingChallenge = next ? next.challenge_id : null;
        G.showTab("missions");
    }

    // ─── رادار ───
    function renderRadar(skills, opts) {
        var n = skills.length;
        var rtl = window.getComputedStyle(document.body).direction === "rtl";
        var R = opts.radius;
        var box = opts.box;
        var root = svg("svg", {
            viewBox: -box.w / 2 + " " + -box.h / 2 + " " + box.w + " " + box.h,
            class: "gm-radar",
            role: "img",
            "aria-label":
                "نقشه مهارت‌ها: " +
                skills
                    .map(function (s) {
                        return s.name + " " + fa(s.percent) + " درصد";
                    })
                    .join("، "),
        });
        function pt(i, r) {
            return [Math.sin((2 * Math.PI * i) / n) * r, -Math.cos((2 * Math.PI * i) / n) * r];
        }
        function poly(r, cls) {
            return svg("polygon", {
                class: cls,
                points: skills
                    .map(function (_, i) {
                        return pt(i, r).join(",");
                    })
                    .join(" "),
            });
        }
        [0.25, 0.5, 0.75, 1].forEach(function (k) {
            root.appendChild(poly(R * k, "gm-radar-grid"));
        });
        skills.forEach(function (_, i) {
            var p = pt(i, R);
            root.appendChild(svg("line", { class: "gm-radar-grid", x1: 0, y1: 0, x2: p[0], y2: p[1] }));
        });
        root.appendChild(
            svg("polygon", {
                class: "gm-radar-area",
                points: skills
                    .map(function (s, i) {
                        return pt(i, R * Math.max(s.mastery, 0.04)).join(",");
                    })
                    .join(" "),
            }),
        );
        skills.forEach(function (s, i) {
            var p = pt(i, R * Math.max(s.mastery, 0.04));
            var red = s.status === "weak" || s.status === "new"; // ضعیف یا هنوز شروع‌نشده → قرمز
            root.appendChild(
                svg("circle", { class: "gm-radar-dot" + (red ? " is-weak" : ""), cx: p[0], cy: p[1], r: opts.dot }),
            );
            var lp = pt(i, R + opts.labelGap);
            // در صفحه‌ی راست‌به‌چپ، start/end در SVG برعکس عمل می‌کنند؛ پس جابه‌جا می‌شوند
            // تا برچسب‌های دو طرف همیشه به سمت بیرونِ نمودار باز شوند (نه روی هم).
            var anchor = lp[0] > 12 ? (rtl ? "end" : "start") : lp[0] < -12 ? (rtl ? "start" : "end") : "middle";
            var cosv = Math.cos((2 * Math.PI * i) / n);
            var dy = cosv > 0.9 ? -6 : cosv < -0.9 ? 8 : 0; // برچسب رأس بالا/پایین کمی دورتر
            var text = svg("text", {
                class: "gm-radar-label" + (red ? " is-weak" : ""),
                x: lp[0],
                y: lp[1] + 4 + dy,
                "text-anchor": anchor,
                "font-size": opts.font,
            });
            text.textContent = shorten(s.name, opts.maxLabel);
            root.appendChild(text);
        });
        if (opts.onSelect) {
            // هر قطاع نمودار (همراه برچسبش) قابل کلیک است
            var far = R + opts.labelGap + 40;
            var at = function (angle) {
                return Math.sin((2 * Math.PI * angle) / n) * far + "," + -Math.cos((2 * Math.PI * angle) / n) * far;
            };
            skills.forEach(function (s, i) {
                var hit = svg("polygon", {
                    class: "gm-radar-hit",
                    points: ["0,0", at(i - 0.5), at(i), at(i + 0.5)].join(" "),
                });
                var tip = svg("title");
                tip.textContent = s.name + " — " + fa(s.percent) + "٪";
                hit.appendChild(tip);
                hit.addEventListener("click", function () {
                    opts.onSelect(s);
                });
                root.appendChild(hit);
            });
        }
        return root;
    }

    function relativeDay(days) {
        if (days === null || days === undefined) return "هنوز";
        if (days <= 0) return "امروز";
        if (days === 1) return "دیروز";
        return fa(days) + " روز پیش";
    }

    function attemptsInfo(skills) {
        var total = 0,
            last = null;
        skills.forEach(function (s) {
            total += s.attempts;
            if (s.days_since !== null && (last === null || s.days_since < last)) last = s.days_since;
        });
        return { total: total, last: last };
    }

    // ─── کارت‌ها ───
    function card(title) {
        var c = el("div", "gm-card gm-twin-card");
        if (title) {
            var h = el("h2", "gm-twin-title", title);
            c.appendChild(h);
        }
        return c;
    }

    function radarCard(data) {
        var c = card("🕸 نقشه مهارت‌ها");
        if (data.skills.length < MIN_RADAR_AXES) {
            c.appendChild(
                el(
                    "p",
                    "gm-muted",
                    "نقشه‌ی رادار وقتی دست‌کم " + fa(MIN_RADAR_AXES) + " مفهوم در دوره باشد نشان داده می‌شود.",
                ),
            );
            return c;
        }
        var body = el("div", "gm-radar-body");
        c.appendChild(body);
        drawRadarBody(body, data.skills);
        var info = attemptsInfo(data.skills);
        var legend = el("p", "gm-radar-legend");
        legend.appendChild(el("span", "gm-legend-dot"));
        legend.appendChild(document.createTextNode(" قرمز: مفهوم ضعیف یا هنوز شروع‌نشده"));
        c.appendChild(legend);
        c.appendChild(
            el(
                "p",
                "gm-twin-meta",
                info.total
                    ? "بر اساس " + fa(info.total) + " تلاش ثبت‌شده · آخرین به‌روزرسانی: " + relativeDay(info.last)
                    : "هنوز تلاشی ثبت نشده؛ با اولین مأموریت یا کوییز، رادار شکل می‌گیرد.",
            ),
        );
        return c;
    }

    function bigRadar(items, onSelect) {
        var wrap = el("div", "gm-radar-wrap");
        wrap.appendChild(
            renderRadar(items, {
                radius: 120,
                box: { w: 460, h: 340 },
                labelGap: 20,
                dot: 4.5,
                font: 14,
                maxLabel: 16,
                onSelect: onSelect,
            }),
        );
        return wrap;
    }

    // مفهوم‌های کم: همان رادار ساده. مفهوم‌های زیاد: خلاصه‌ی دسته‌ها ← جزئیات هر دسته
    function drawRadarBody(body, skills) {
        clear(body);
        if (skills.length <= MAX_RADAR_AXES) {
            body.appendChild(bigRadar(skills));
            return;
        }
        var groups = groupSkills(skills);
        var current = groups.filter(function (g) {
            return g.name === view.group;
        })[0];
        function open(g) {
            view.group = g ? g.name : null;
            drawRadarBody(body, skills);
            var focus = body.querySelector(".gm-radar-back, .gm-group-chip");
            if (focus) focus.focus({ preventScroll: true });
        }
        if (!current) {
            if (groups.length >= MIN_RADAR_AXES) body.appendChild(bigRadar(groups, open));
            body.appendChild(el("p", "gm-twin-meta gm-radar-help", "برای دیدن جزئیات، روی یک دسته بزن."));
            var chips = el("div", "gm-group-chips");
            groups.forEach(function (g) {
                var red = g.status === "weak" || g.status === "new";
                var chip = button("", "gm-group-chip" + (red ? " is-weak" : ""));
                chip.appendChild(el("span", null, g.name));
                chip.appendChild(el("small", null, fa(g.percent) + "٪ · " + fa(g.started) + " از " + fa(g.skills.length)));
                chip.addEventListener("click", function () {
                    open(g);
                });
                chips.appendChild(chip);
            });
            body.appendChild(chips);
            return;
        }
        var head = el("div", "gm-radar-head");
        head.appendChild(el("b", null, current.name));
        var back = button("→ همه‌ی دسته‌ها", "gm-btn gm-btn-ghost gm-radar-back");
        back.addEventListener("click", function () {
            open(null);
        });
        head.appendChild(back);
        body.appendChild(head);
        if (current.skills.length >= MIN_RADAR_AXES && current.skills.length <= MAX_RADAR_AXES) {
            body.appendChild(bigRadar(current.skills));
        }
        var list = el("div", "gm-sk-list gm-scroll");
        current.skills.forEach(function (s) {
            list.appendChild(skillRow(s));
        });
        body.appendChild(list);
    }

    // دکمه‌ی «ادامه / بستن» برای بخش‌های بلند
    function expander(key, closedText, openText, onChange) {
        var b = button("", "gm-btn gm-btn-ghost gm-btn-block gm-expander");
        function sync() {
            b.textContent = view[key] ? openText + " ▴" : closedText + " ▾";
            b.setAttribute("aria-expanded", view[key] ? "true" : "false");
            onChange(view[key]);
        }
        b.addEventListener("click", function () {
            view[key] = !view[key];
            sync();
        });
        sync();
        return b;
    }

    // فقط چند سطحِ اطراف سطح فعلی؛ بقیه با دکمه باز می‌شوند
    var STAGES_AROUND = 5;

    function stageItem(s) {
        var item = el("div", "gm-stage" + (s.current ? " is-current" : s.reached ? " is-done" : ""));
        if (s.current) item.setAttribute("aria-current", "step");
        item.setAttribute("data-tier", s.tier);
        item.appendChild(el("div", "gm-stage-orb", s.icon));
        item.appendChild(el("div", "gm-stage-label", "سطح " + fa(s.stage)));
        item.appendChild(el("div", "gm-stage-name", s.title));
        return item;
    }

    function stagesCard(data) {
        var c = card("🐍 تکامل همزاد");
        var all = data.stages;
        var current = 0;
        all.forEach(function (s, i) {
            if (s.current) current = i;
        });
        var start = Math.max(0, Math.min(current - 2, all.length - STAGES_AROUND));
        var row = el("div", "gm-stages");
        var expanded = false;
        function draw() {
            clear(row);
            row.classList.toggle("is-all", expanded);
            (expanded ? all : all.slice(start, start + STAGES_AROUND)).forEach(function (s) {
                row.appendChild(stageItem(s));
            });
        }
        draw();
        c.appendChild(row);
        if (all.length > STAGES_AROUND) {
            var more = button("", "gm-btn gm-btn-ghost gm-btn-block gm-expander");
            var label = function () {
                more.textContent = expanded ? "بستن فهرست سطح‌ها ▲" : "نمایش همه‌ی " + fa(all.length) + " سطح ▼";
                more.setAttribute("aria-expanded", expanded ? "true" : "false");
            };
            more.addEventListener("click", function () {
                expanded = !expanded;
                draw();
                label();
                if (window.PXIcons) window.PXIcons.decorate(row);
            });
            label();
            c.appendChild(more);
        }
        var p = data.profile;
        c.appendChild(
            el(
                "p",
                "gm-twin-meta",
                p.is_max
                    ? "به بالاترین سطح رسیدی 👑"
                    : "الان: " + p.title + " · " + fa(p.xp_to_next) + " XP تا سطح " + fa(p.level + 1),
            ),
        );
        return c;
    }

    function skillRow(s) {
        var row = el("div", "gm-sk is-" + s.status);
        var top = el("div", "gm-sk-top");
        top.appendChild(el("span", null, s.name));
        top.appendChild(el("span", "gm-sk-pct", s.attempts ? fa(s.percent) + "٪" : "۰٪ — هنوز شروع نشده"));
        row.appendChild(top);
        var bar = el("div", "gm-bar");
        bar.setAttribute("role", "progressbar");
        bar.setAttribute("aria-valuemin", "0");
        bar.setAttribute("aria-valuemax", "100");
        bar.setAttribute("aria-valuenow", String(s.percent));
        bar.setAttribute("aria-label", s.name);
        var fill = el("i");
        fill.style.width = Math.max(3, s.percent) + "%";
        bar.appendChild(fill);
        row.appendChild(bar);
        return row;
    }

    function analysisCard(data) {
        var c = card("🎯 تحلیل همزاد از وضعیت تو");
        var tip = el("div", "gm-tip");
        tip.appendChild(el("b", null, "نتیجه: "));
        tip.appendChild(document.createTextNode(data.insight.headline));
        c.appendChild(tip);
        var started = data.skills.filter(function (s) {
            return s.attempts > 0;
        }).length;
        var strong = data.skills.filter(function (s) {
            return s.status === "strong";
        }).length;
        var stats = el("div", "gm-twin-stats");
        [
            [data.skills.length, "مفهوم"],
            [started, "شروع‌شده"],
            [strong, "قوی"],
        ].forEach(function (pair) {
            var box = el("div", "gm-twin-stat");
            box.appendChild(el("b", null, fa(pair[0])));
            box.appendChild(el("span", null, pair[1]));
            stats.appendChild(box);
        });
        c.appendChild(stats);
        if (data.next) {
            c.appendChild(el("p", "gm-twin-meta", data.next.message));
            var go = button("مأموریت پیشنهادی: «" + data.next.title + "» ←", "gm-btn gm-btn-primary gm-btn-block");
            go.addEventListener("click", function () {
                goMissions(data.next);
            });
            c.appendChild(go);
        }

        var details = el("div", "gm-twin-details");
        if (data.insight.lines.length) {
            var ul = el("ul", "gm-twin-lines");
            data.insight.lines.forEach(function (line) {
                ul.appendChild(el("li", null, line));
            });
            details.appendChild(ul);
        }
        var list = el("div", "gm-sk-list gm-scroll");
        var grouped = data.skills.length > MAX_RADAR_AXES;
        (grouped ? groupSkills(data.skills) : [{ skills: data.skills }]).forEach(function (g) {
            if (grouped) list.appendChild(el("h3", "gm-sk-group", g.name));
            g.skills.forEach(function (s) {
                list.appendChild(skillRow(s));
            });
        });
        details.appendChild(list);
        c.appendChild(
            expander("analysis", "ادامه‌ی تحلیل", "بستن تحلیل", function (open) {
                details.hidden = !open;
            }),
        );
        c.appendChild(details);
        return c;
    }

    function badgesCard(data) {
        var c = card("🏅 نشان‌ها");
        var earned = data.badges.filter(function (b) {
            return b.earned;
        }).length;
        c.appendChild(
            el("p", "gm-twin-meta gm-twin-meta-top", fa(earned) + " از " + fa(data.badges.length) + " نشان کسب شده"),
        );
        var grid = el("div", "gm-badges");
        // اول کسب‌شده‌ها؛ بقیه تا وقتی «همه» باز نشده پنهان‌اند
        var ordered = data.badges
            .filter(function (b) {
                return b.earned;
            })
            .concat(
                data.badges.filter(function (b) {
                    return !b.earned;
                }),
            );
        var extra = [];
        ordered.forEach(function (b, i) {
            var item = el("div", "gm-badge" + (b.earned ? "" : " is-locked"));
            item.title = b.description + (b.earned ? "" : " (هنوز کسب نشده)");
            item.appendChild(el("div", "gm-badge-orb", b.icon || "🏅"));
            item.appendChild(el("div", "gm-badge-name", b.title));
            grid.appendChild(item);
            if (i >= Math.max(BADGE_PREVIEW, earned)) extra.push(item);
        });
        if (!data.badges.length) grid.appendChild(el("p", "gm-muted", "نشانی تعریف نشده است."));
        c.appendChild(grid);
        if (extra.length) {
            c.appendChild(
                expander("badges", "همه‌ی نشان‌ها", "نمایش کمتر", function (open) {
                    extra.forEach(function (item) {
                        item.hidden = !open;
                    });
                }),
            );
        }
        return c;
    }

    // ═══════════════════════════════════════════════════════
    //  تب «همزاد من»
    // ═══════════════════════════════════════════════════════
    function renderTwinPanel(container, data) {
        clear(container);
        var layout = el("div", "gm-twin");
        var a = el("div", "gm-twin-col");
        var b = el("div", "gm-twin-col");
        a.appendChild(radarCard(data));
        a.appendChild(stagesCard(data));
        b.appendChild(analysisCard(data));
        b.appendChild(badgesCard(data));
        layout.appendChild(a);
        layout.appendChild(b);
        container.appendChild(layout);
    }

    function showTwinPanel(container) {
        var fresh = cache && !stale;
        if (!cache) G.showLoading(container);
        loadTwin()
            .then(function (data) {
                G.renderProfile(data.profile);
                renderTwinPanel(container, data);
            })
            .catch(function (error) {
                if (!cache)
                    G.showError(container, error, function () {
                        showTwinPanel(container);
                    });
            });
        return fresh;
    }

    G.registerPanel("twin", { show: showTwinPanel });

    // ═══════════════════════════════════════════════════════
    //  کارت خلاصه‌ی کنار ویدیو
    // ═══════════════════════════════════════════════════════
    function renderSummary(host, data) {
        clear(host);
        var c = el("div", "gm-card gm-twin-card");
        var h = el("h2", "gm-twin-title", "🧬 دوقلوی دیجیتال");
        h.appendChild(el("span", "gm-twin-sub", "(خلاصه)"));
        c.appendChild(h);
        var axes = data.skills.length > MAX_RADAR_AXES ? groupSkills(data.skills) : data.skills;
        if (axes.length >= MIN_RADAR_AXES) {
            var wrap = el("div", "gm-radar-wrap is-small");
            wrap.appendChild(
                renderRadar(axes, {
                    radius: 78,
                    box: { w: 320, h: 250 },
                    labelGap: 16,
                    dot: 4,
                    font: 12.5,
                    maxLabel: 11,
                }),
            );
            c.appendChild(wrap);
        }
        var tip = el("div", "gm-tip");
        tip.appendChild(el("b", null, data.next ? "پیشنهاد امروز: " : "وضعیت: "));
        tip.appendChild(document.createTextNode(data.next ? data.next.message : data.insight.headline));
        c.appendChild(tip);
        var go = button("برو به مأموریت‌ها ←", "gm-btn gm-btn-primary gm-btn-block");
        go.addEventListener("click", function () {
            goMissions(data.next);
        });
        // جلسه‌ی بدون مأموریت و بدون پیشنهاد، دکمه‌ای ندارد
        if (data.next || config.challenges_count) c.appendChild(go);
        host.appendChild(c);
    }

    function showSummary(container) {
        var host = container.querySelector("[data-gm-twin-summary]");
        if (!host) return;
        if (!config.session_open && !cache) {
            /* کارت برای جلسه‌ی بسته هم همزاد را نشان می‌دهد */
        }
        loadTwin()
            .then(function (data) {
                renderSummary(host, data);
            })
            .catch(function () {
                if (!cache) clear(host); // خطا در کارت کناری مهم نیست؛ ویدیو را خراب نکن
            });
    }

    G.registerPanel("video", { show: showSummary });
})();
