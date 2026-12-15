/* ═══════════════════════════════════════════════════════
   تب «کوییز سریع»: ۶ نوع سوال با کشیدن‌ورها کردن (SortableJS) و کلیک

   نوع‌ها: fill_blank، order_lines، match_pairs (تخته‌ی جایگاه‌ها)،
           find_bug، predict_output، true_false (انتخابی)

   - جواب درست هرگز به مرورگر فرستاده نمی‌شود؛ تصحیح فقط سمت سرور است.
   - کشیدن اختیاری است: روی تکه‌ها کلیک هم همان کار را می‌کند (موبایل و دسترس‌پذیری).
   - کمبو و تایمر فقط نمایشی‌اند و روی XP اثر ندارند.

   وابسته به gamify.js (ParseXGame) و دکمه‌های gamify-missions.css.
   همه‌ی متن‌ها با textContent درج می‌شوند.
   ═══════════════════════════════════════════════════════ */
(function () {
    "use strict";

    var G = window.ParseXGame;
    if (!G) return;
    var config = G.config;
    var el = G.el,
        clear = G.clear,
        fa = G.fa;

    var LABELS = {
        fill_blank: "تکمیل کد با کشیدن",
        order_lines: "مرتب‌سازی خطوط کد",
        match_pairs: "جفت‌کردن",
        find_bug: "باگ‌یاب",
        predict_output: "خروجی چیه؟",
        true_false: "درست / غلط",
    };
    var BLANK_MARK = "___";

    var data = null; // پاسخ GET کوییز: {quiz, questions}
    var view = null;
    var currentId = null;
    var qstate = {}; // questionId → {attempts, result, status}
    var run = { combo: 0, xp: 0, firstTry: 0, concepts: {} };
    var sortables = [];
    var timer = { handle: null, started: 0, frozen: false, hiddenMs: 0, hiddenAt: 0 };

    // ─── ابزارها ───
    function richText(container, text) {
        String(text || "")
            .split("\n")
            .forEach(function (line) {
                if (!line.trim()) return;
                var p = el("p");
                line.split("`").forEach(function (part, i) {
                    if (!part) return;
                    p.appendChild(i % 2 ? el("code", null, part) : document.createTextNode(part));
                });
                container.appendChild(p);
            });
    }

    function button(text, className) {
        var b = el("button", className, text);
        b.type = "button";
        return b;
    }

    var sortableLoader = null;
    function loadSortable() {
        if (window.Sortable) return Promise.resolve(true);
        if (!sortableLoader) {
            sortableLoader = new Promise(function (resolve) {
                var script = document.createElement("script");
                script.src = config.assets.sortable;
                script.onload = function () {
                    resolve(true);
                };
                script.onerror = function () {
                    resolve(false);
                }; // بدون کشیدن هم کار می‌کند (کلیک)
                document.head.appendChild(script);
            });
        }
        return sortableLoader;
    }

    function questionById(id) {
        return (
            (data ? data.questions : []).filter(function (q) {
                return q.id === id;
            })[0] || null
        );
    }
    function st(id) {
        return qstate[id] || (qstate[id] = { attempts: 0, result: null, status: "idle", ctl: null });
    }

    // ─── تایمر نمایشی ───
    function startTimer(label) {
        stopTimer();
        timer.started = Date.now();
        timer.frozen = false;
        timer.hiddenMs = 0;
        timer.hiddenAt = document.hidden ? Date.now() : 0;
        var tick = function () {
            var sec = elapsedSeconds();
            label.textContent = fa(("0" + Math.floor(sec / 60)).slice(-2) + ":" + ("0" + (sec % 60)).slice(-2));
        };
        tick();
        timer.handle = setInterval(function () {
            if (!document.body.contains(label)) return stopTimer();
            tick();
        }, 1000);
    }
    function stopTimer() {
        if (timer.handle) clearInterval(timer.handle);
        timer.handle = null;
    }
    // زمانی که تب پنهان بوده حساب نمی‌شود (سرعت واقعی حل، نه زمان باز بودن صفحه)
    function elapsedSeconds() {
        var hidden = timer.hiddenMs + (timer.hiddenAt ? Date.now() - timer.hiddenAt : 0);
        return Math.min(86400, Math.max(0, Math.round((Date.now() - timer.started - hidden) / 1000)));
    }
    document.addEventListener("visibilitychange", function () {
        if (document.hidden) timer.hiddenAt = Date.now();
        else if (timer.hiddenAt) {
            timer.hiddenMs += Date.now() - timer.hiddenAt;
            timer.hiddenAt = 0;
        }
    });
    function speedLine(speed) {
        var icons = { excellent: "⚡", good: "👍", average: "⏱", slow: "🐢" };
        return el("div", "gm-banner-sub", (icons[speed.key] || "⏱") + " سرعت این سوال: " + speed.label);
    }

    // ═══════════════════════════════════════════════════════
    //  تخته‌ی جایگاه‌ها (fill_blank، order_lines، match_pairs)
    // ═══════════════════════════════════════════════════════
    function createBoard(chips, slotCount) {
        var assign = [];
        for (var i = 0; i < slotCount; i++) assign.push(-1);
        var board = {
            chips: chips,
            assign: assign,
            slotOf: function (chip) {
                return assign.indexOf(chip);
            },
            firstEmpty: function () {
                return assign.indexOf(-1);
            },
            isFull: function () {
                return assign.indexOf(-1) < 0;
            },
            text: function (slot) {
                return assign[slot] >= 0 ? chips[assign[slot]] : null;
            },
            place: function (chip, slot) {
                if (slot < 0 || slot >= assign.length || chip < 0 || chip >= chips.length) return;
                var from = assign.indexOf(chip);
                var occupant = assign[slot];
                if (from === slot) return;
                if (from >= 0)
                    assign[from] = occupant; // جابه‌جایی؛ اگر خالی بود -1 می‌شود
                else if (occupant >= 0) {
                    /* متصدی قبلی به سینی برمی‌گردد */
                }
                assign[slot] = chip;
            },
            remove: function (chip) {
                var s = assign.indexOf(chip);
                if (s >= 0) assign[s] = -1;
            },
            clearAll: function () {
                for (var k = 0; k < assign.length; k++) assign[k] = -1;
            },
        };
        return board;
    }

    function destroySortables() {
        sortables.forEach(function (s) {
            try {
                s.destroy();
            } catch (e) {
                /* ignore */
            }
        });
        sortables = [];
    }

    /**
     * رندر تخته: جایگاه‌ها را در slotEls و تکه‌ها را در trayEl می‌چیند.
     * ctl: {board, locked, onChange, slotEls, trayEl, codeChips}
     */
    function renderBoard(ctl) {
        destroySortables();
        var board = ctl.board;
        ctl.slotEls.forEach(function (slotEl, si) {
            clear(slotEl);
            slotEl.className = slotEl.className
                .replace(/\b(is-filled|is-armed)\b/g, "")
                .replace(/\s+/g, " ")
                .trim();
            var chip = board.assign[si];
            if (chip >= 0) {
                slotEl.classList.add("is-filled");
                var node = chipEl(board.chips[chip], chip, ctl);
                node.addEventListener("click", function () {
                    if (ctl.locked) return;
                    board.remove(chip);
                    ctl.armed = si; // همان جایگاه آماده‌ی پر شدن مجدد می‌شود
                    ctl.onChange();
                });
                slotEl.appendChild(node);
            } else if (!ctl.locked) {
                if (ctl.armed === si) slotEl.classList.add("is-armed");
                slotEl.onclick = function () {
                    // لمس جایگاه خالی = «این‌جا را پر کن»
                    ctl.armed = ctl.armed === si ? null : si;
                    renderBoard(ctl);
                };
            }
            if (chip >= 0 || ctl.locked) slotEl.onclick = null;
        });
        clear(ctl.trayEl);
        board.chips.forEach(function (text, ci) {
            var used = board.slotOf(ci) >= 0;
            var node = chipEl(text, ci, ctl);
            if (used) {
                node.classList.add("is-used");
                node.disabled = true;
                if (ctl.colors) node.style.setProperty("--pc", ctl.colors[board.slotOf(ci)]);
            }
            node.addEventListener("click", function () {
                if (ctl.locked || used) return;
                var slot =
                    ctl.armed !== null && ctl.armed !== undefined && board.assign[ctl.armed] === -1
                        ? ctl.armed
                        : board.firstEmpty();
                if (slot < 0) return;
                ctl.armed = null;
                board.place(ci, slot);
                ctl.onChange();
            });
            ctl.trayEl.appendChild(node);
        });
        if (!ctl.locked && window.Sortable) wireSortable(ctl);
    }

    function chipEl(text, index, ctl) {
        var node = button(text, "gm-chip-piece" + (ctl.codeChips ? " is-code" : ""));
        node.dataset.chip = String(index);
        node.setAttribute("dir", ctl.codeChips ? "ltr" : "auto");
        if (ctl.colors) {
            var slot = ctl.board.slotOf(index);
            if (slot >= 0) {
                node.style.setProperty("--pc", ctl.colors[slot]);
                node.classList.add("has-color");
            }
        }
        return node;
    }

    function wireSortable(ctl) {
        var common = {
            animation: 120,
            sort: false,
            delay: 60,
            delayOnTouchOnly: true,
            touchStartThreshold: 4,
            ghostClass: "is-ghost",
            chosenClass: "is-chosen",
            dragClass: "is-dragging",
        };
        var refresh = function () {
            setTimeout(ctl.onChange, 0);
        }; // بعد از پایان رویداد خود Sortable

        ctl.slotEls.forEach(function (slotEl, si) {
            sortables.push(
                window.Sortable.create(
                    slotEl,
                    Object.assign({}, common, {
                        group: { name: "gm-" + ctl.id, pull: true, put: true },
                        onAdd: function (evt) {
                            ctl.armed = null;
                            ctl.board.place(parseInt(evt.item.dataset.chip, 10), si);
                            refresh();
                        },
                    }),
                ),
            );
        });
        sortables.push(
            window.Sortable.create(
                ctl.trayEl,
                Object.assign({}, common, {
                    group: { name: "gm-" + ctl.id, pull: "clone", put: true },
                    filter: ".is-used",
                    preventOnFilter: true,
                    onAdd: function (evt) {
                        ctl.board.remove(parseInt(evt.item.dataset.chip, 10)); // از جایگاه به سینی برگشت
                        refresh();
                    },
                }),
            ),
        );
    }

    // ═══════════════════════════════════════════════════════
    //  سازنده‌ی بدنه‌ی هر نوع سوال → کنترلر {isComplete, answer, lock, markWrong, clearMarks}
    // ═══════════════════════════════════════════════════════
    var builders = {};

    function boardController(q, body, board, layout) {
        var ctl = {
            id: q.id,
            board: board,
            locked: false,
            slotEls: [],
            trayEl: el("div", "gm-tray"),
            codeChips: layout.codeChips,
            colors: layout.colors || null,
            armed: null,
            onChange: null,
        };
        layout.build(body, ctl);
        var tray = el("div", "gm-tray-wrap");
        tray.appendChild(ctl.trayEl);
        tray.appendChild(el("p", "gm-tray-hint", "تکه‌ها را بکش و رها کن، یا یک جایگاه را لمس کن و بعد روی تکه بزن."));
        body.appendChild(tray);
        var api = {
            isComplete: function () {
                return board.isFull();
            },
            answer: layout.answer,
            lock: function () {
                ctl.locked = true;
                renderBoard(ctl);
                body.classList.add("is-locked");
            },
            markWrong: function () {
                body.classList.add("is-wrong");
            },
            clearMarks: function () {
                body.classList.remove("is-wrong");
            },
        };
        ctl.onChange = function () {
            api.clearMarks();
            renderBoard(ctl);
            if (api.onChange) api.onChange();
        };
        renderBoard(ctl);
        return api;
    }

    builders.fill_blank = function (q, body) {
        var board = createBoard(q.options, q.blanks);
        return boardController(q, body, board, {
            codeChips: true,
            build: function (container, ctl) {
                var pre = el("pre", "gm-code gm-code-template");
                pre.setAttribute("dir", "ltr");
                q.template.split(BLANK_MARK).forEach(function (part, i, parts) {
                    pre.appendChild(document.createTextNode(part));
                    if (i < parts.length - 1) {
                        var slot = el("span", "gm-slot gm-slot-inline");
                        slot.dataset.slot = String(i);
                        ctl.slotEls.push(slot);
                        pre.appendChild(slot);
                    }
                });
                container.appendChild(pre);
            },
            answer: function () {
                return {
                    blanks: board.assign.map(function (c) {
                        return board.chips[c];
                    }),
                };
            },
        });
    };

    builders.order_lines = function (q, body) {
        var board = createBoard(q.lines, q.slots);
        return boardController(q, body, board, {
            codeChips: true,
            build: function (container, ctl) {
                var list = el("ol", "gm-order");
                for (var i = 0; i < q.slots; i++) {
                    var row = el("li", "gm-order-row");
                    row.appendChild(el("span", "gm-order-num", fa(i + 1)));
                    var slot = el("div", "gm-slot gm-slot-line");
                    slot.dataset.slot = String(i);
                    slot.setAttribute("dir", "ltr");
                    ctl.slotEls.push(slot);
                    row.appendChild(slot);
                    list.appendChild(row);
                }
                container.appendChild(list);
            },
            answer: function () {
                return {
                    order: board.assign.map(function (c) {
                        return board.chips[c];
                    }),
                };
            },
        });
    };

    var PAIR_COLORS = ["#ff8a5c", "#5eead4", "#a78bfa", "#ffc857", "#ff7a7a", "#7cc4ff", "#f78fd0", "#9be564"];

    builders.match_pairs = function (q, body) {
        var board = createBoard(q.rights, q.lefts.length);
        var colors = q.lefts.map(function (_, i) {
            return PAIR_COLORS[i % PAIR_COLORS.length];
        });
        return boardController(q, body, board, {
            codeChips: true,
            colors: colors,
            build: function (container, ctl) {
                var list = el("div", "gm-pairs");
                q.lefts.forEach(function (left, i) {
                    var row = el("div", "gm-pair");
                    row.style.setProperty("--pc", colors[i]);
                    var l = el("code", "gm-pair-left", left);
                    l.setAttribute("dir", "ltr");
                    row.appendChild(l);
                    row.appendChild(el("span", "gm-pair-link"));
                    var slot = el("div", "gm-slot gm-slot-pair");
                    slot.dataset.slot = String(i);
                    slot.setAttribute("dir", "ltr");
                    ctl.slotEls.push(slot);
                    row.appendChild(slot);
                    list.appendChild(row);
                });
                container.appendChild(list);
            },
            answer: function () {
                return {
                    pairs: q.lefts.map(function (left, i) {
                        return [left, board.text(i)];
                    }),
                };
            },
        });
    };

    // ─── انتخابی‌ها ───
    function choiceController(body, getAnswer) {
        var api = {
            selected: null,
            isComplete: function () {
                return api.selected !== null;
            },
            answer: function () {
                return getAnswer(api.selected);
            },
            lock: function () {
                body.classList.add("is-locked");
                Array.prototype.forEach.call(body.querySelectorAll("button"), function (b) {
                    b.disabled = true;
                });
            },
            markWrong: function () {
                body.classList.add("is-wrong");
            },
            clearMarks: function () {
                body.classList.remove("is-wrong");
            },
            onChange: null,
        };
        return api;
    }

    function codeBlock(text) {
        var pre = el("pre", "gm-code");
        pre.setAttribute("dir", "ltr");
        pre.appendChild(el("code", null, text));
        return pre;
    }

    builders.find_bug = function (q, body) {
        var api = choiceController(body, function (index) {
            return { line: index + 1 };
        });
        var box = el("div", "gm-bug-lines");
        box.setAttribute("role", "radiogroup");
        box.setAttribute("dir", "ltr");
        var buttons = q.code_lines.map(function (line, i) {
            var b = button("", "gm-bug-line");
            b.setAttribute("role", "radio");
            b.setAttribute("aria-checked", "false");
            b.appendChild(el("span", "gm-bug-num", String(i + 1)));
            b.appendChild(el("code", null, line || " "));
            b.addEventListener("click", function () {
                api.selected = i;
                buttons.forEach(function (x, j) {
                    x.classList.toggle("is-selected", j === i);
                    x.setAttribute("aria-checked", j === i ? "true" : "false");
                });
                api.clearMarks();
                if (api.onChange) api.onChange();
            });
            box.appendChild(b);
            return b;
        });
        body.appendChild(box);
        body.appendChild(el("p", "gm-tray-hint", "روی خطی که باگ دارد کلیک کن."));
        return api;
    };

    builders.predict_output = function (q, body) {
        var api = choiceController(body, function (index) {
            return { choice: q.options[index] };
        });
        body.appendChild(codeBlock(q.code));
        var box = el("div", "gm-options");
        box.setAttribute("role", "radiogroup");
        var buttons = q.options.map(function (option, i) {
            var b = button(option, "gm-option");
            b.setAttribute("role", "radio");
            b.setAttribute("aria-checked", "false");
            b.setAttribute("dir", "ltr");
            b.addEventListener("click", function () {
                api.selected = i;
                buttons.forEach(function (x, j) {
                    x.classList.toggle("is-selected", j === i);
                    x.setAttribute("aria-checked", j === i ? "true" : "false");
                });
                api.clearMarks();
                if (api.onChange) api.onChange();
            });
            box.appendChild(b);
            return b;
        });
        body.appendChild(box);
        return api;
    };

    builders.true_false = function (q, body) {
        var api = choiceController(body, function (index) {
            return { value: index === 0 };
        });
        body.appendChild(el("p", "gm-statement", q.statement));
        if (q.code) body.appendChild(codeBlock(q.code));
        var box = el("div", "gm-options gm-options-tf");
        box.setAttribute("role", "radiogroup");
        var buttons = ["✓ درست", "✗ نادرست"].map(function (label, i) {
            var b = button(label, "gm-option");
            b.setAttribute("role", "radio");
            b.setAttribute("aria-checked", "false");
            b.addEventListener("click", function () {
                api.selected = i;
                buttons.forEach(function (x, j) {
                    x.classList.toggle("is-selected", j === i);
                    x.setAttribute("aria-checked", j === i ? "true" : "false");
                });
                api.clearMarks();
                if (api.onChange) api.onChange();
            });
            box.appendChild(b);
            return b;
        });
        body.appendChild(box);
        return api;
    };

    // ═══════════════════════════════════════════════════════
    //  پنل
    // ═══════════════════════════════════════════════════════
    G.registerPanel("quiz", {
        init: function (container) {
            if (!config.session_open) return G.closedMessage(container);
            load(container);
        },
    });

    function load(container) {
        G.showLoading(container);
        Promise.all([G.request(G.urlFor("quiz")), loadSortable()])
            .then(function (results) {
                data = results[0];
                G.quiz = data;
                updateTabCount();
                if (!data.questions.length) {
                    clear(container).appendChild(
                        G.stateBox("⚡", "برای این جلسه هنوز کوییزی نیست", "به‌زودی اضافه می‌شود."),
                    );
                    return;
                }
                build(container);
                var first =
                    data.questions.filter(function (q) {
                        return !q.done;
                    })[0] || data.questions[0];
                select(first.id);
            })
            .catch(function (error) {
                G.showError(container, error, function () {
                    load(container);
                });
            });
    }

    function updateTabCount() {
        var quiz = data.quiz;
        G.setTabCount("quiz", quiz.total ? fa(quiz.done) + " از " + fa(quiz.total) : "");
    }

    function build(container) {
        clear(container);
        var layout = el("div", "gm-quest");
        var main = el("div", "gm-quest-main");
        var side = el("div", "gm-quest-side");
        layout.appendChild(main);
        layout.appendChild(side);
        container.appendChild(layout);

        var listCard = el("div", "gm-card");
        var head = el("div", "gm-head");
        head.appendChild(el("h2", null, "🧩 کوییز این جلسه"));
        listCard.appendChild(head);
        var list = el("ul", "gm-quest-list");
        listCard.appendChild(list);
        var reward = el("div", "gm-card");
        side.appendChild(listCard);
        side.appendChild(reward);
        view = { main: main, list: list, reward: reward, summary: null };
        renderSide();
    }

    function renderSide() {
        var quiz = data.quiz;
        clear(view.list);
        data.questions.forEach(function (q, i) {
            var item = el("li");
            var b = button("", "gm-quest-item" + (q.id === currentId ? " is-active" : "") + (q.done ? " is-done" : ""));
            b.setAttribute("aria-current", q.id === currentId ? "true" : "false");
            var info = el("div", "gm-quest-item-info");
            info.appendChild(el("div", "gm-item-title", LABELS[q.qtype] || q.qtype));
            info.appendChild(el("div", "gm-item-sub", "سوال " + fa(i + 1)));
            b.appendChild(info);
            b.appendChild(el("span", "gm-quest-xp", "+" + fa(q.xp) + " XP"));
            b.appendChild(el("span", "gm-quest-dot", q.done ? "✓" : ""));
            b.addEventListener("click", function () {
                select(q.id);
            });
            item.appendChild(b);
            view.list.appendChild(item);
        });

        var box = clear(view.reward);
        var head = el("div", "gm-head");
        head.appendChild(el("h2", null, "🎁 پاداش تکمیل"));
        box.appendChild(head);
        box.appendChild(el("p", "gm-muted", "هر " + fa(quiz.total) + " سوال را درست بزنی:"));
        var ul = el("ul", "gm-reward-list");
        ul.appendChild(
            el(
                "li",
                null,
                "⭐ +" + fa(quiz.bonus_xp) + " XP جایزه‌ی اضافه" + (quiz.bonus_awarded ? " (دریافت شد ✓)" : ""),
            ),
        );
        ul.appendChild(el("li", null, "🏅 نشان «کوییزباز»"));
        var names = {};
        data.questions.forEach(function (q) {
            names[q.concept] = true;
        });
        ul.appendChild(el("li", null, "🧬 به‌روزرسانی تسلط " + Object.keys(names).join("، ")));
        box.appendChild(ul);
    }

    // ─── انتخاب سوال ───
    function select(id) {
        var q = questionById(id);
        if (!q) return;
        currentId = id;
        destroySortables();
        renderSide();
        var main = clear(view.main);
        if (view.summary) {
            view.summary = null;
        }
        var state = st(id);
        state.status = "idle";

        var card = el("div", "gm-card gm-qz-card");

        // نوار بالا: دایره‌های پیشرفت، نوع، کمبو، تایمر
        var top = el("div", "gm-qz-top");
        var dots = el("div", "gm-qz-dots");
        data.questions.forEach(function (other, i) {
            var d = button(
                other.done ? "✓" : fa(i + 1),
                "gm-qz-dot" + (other.id === id ? " is-current" : "") + (other.done ? " is-done" : ""),
            );
            d.setAttribute("aria-label", "سوال " + fa(i + 1));
            d.addEventListener("click", function () {
                select(other.id);
            });
            dots.appendChild(d);
        });
        top.appendChild(dots);
        top.appendChild(el("span", "gm-pill gm-qz-type", LABELS[q.qtype] || q.qtype));
        var combo = el("span", "gm-qz-badge gm-qz-combo");
        var clock = el("span", "gm-qz-badge gm-qz-clock");
        top.appendChild(el("span", "gm-qz-spacer"));
        top.appendChild(combo);
        top.appendChild(clock);
        card.appendChild(top);
        updateCombo(combo);
        startTimer(clock);

        var prompt = el("h2", "gm-qz-prompt");
        prompt.appendChild(document.createTextNode(q.prompt));
        card.appendChild(prompt);
        if (q.done)
            card.appendChild(
                el("p", "gm-qz-done-note", "✓ این سوال را قبلاً درست جواب داده‌ای؛ دوباره زدنش XP ندارد."),
            );

        var body = el("div", "gm-qz-body");
        card.appendChild(body);
        var ctl = builders[q.qtype] ? builders[q.qtype](q, body) : null;
        state.ctl = ctl;

        // دکمه‌ها
        var actions = el("div", "gm-actions");
        var check = button("✓ بررسی", "gm-btn gm-btn-primary");
        var next = button("سوال بعدی ←", "gm-btn gm-btn-submit");
        next.hidden = true;
        var info = el("span", "gm-actions-info");
        actions.appendChild(check);
        actions.appendChild(next);
        actions.appendChild(info);
        card.appendChild(actions);

        var banner = el("div", "gm-banner");
        banner.setAttribute("role", "status");
        banner.hidden = true;
        card.appendChild(banner);
        main.appendChild(card);

        var ui = { q: q, check: check, next: next, info: info, banner: banner, combo: combo, body: body, busy: false };
        view.ui = ui;

        if (!ctl) {
            body.appendChild(el("p", "gm-muted", "این نوع سوال پشتیبانی نمی‌شود."));
            check.disabled = true;
            return;
        }
        ctl.onChange = function () {
            refresh(ui);
        };
        check.addEventListener("click", function () {
            submit(ui);
        });
        next.addEventListener("click", function () {
            goNext();
        });
        refresh(ui);

        if (data.quiz.completed) renderSummary(null);
    }

    function refresh(ui) {
        var ctl = st(ui.q.id).ctl;
        var locked = st(ui.q.id).status === "correct";
        ui.check.disabled = ui.busy || locked || !ctl || !ctl.isComplete();
        var attempts = st(ui.q.id).attempts;
        ui.info.textContent = locked ? "" : attempts ? "تلاش " + fa(attempts + 1) : "";
    }

    function updateCombo(node) {
        node.hidden = run.combo < 2;
        node.textContent = "🔥 کمبو ×" + fa(run.combo);
    }

    // ─── ثبت پاسخ ───
    function showBanner(ui, kind, text, extras) {
        var banner = clear(ui.banner);
        banner.hidden = false;
        banner.className = "gm-banner is-" + kind;
        banner.appendChild(el("div", "gm-banner-text", text));
        (extras || []).forEach(function (node) {
            banner.appendChild(node);
        });
    }

    function submit(ui) {
        var q = ui.q;
        var state = st(q.id);
        var ctl = state.ctl;
        if (ui.busy || !ctl || !ctl.isComplete()) return;
        ui.busy = true;
        ui.check.classList.add("is-loading");
        refresh(ui);
        var previousLevel = config.profile ? config.profile.level : 0;

        G.request(G.urlFor("answer", q.id), {
            method: "POST",
            body: { answer: ctl.answer(), duration_sec: elapsedSeconds() },
        })
            .then(function (result) {
                state.attempts += 1;
                state.result = result;
                data.quiz = result.quiz;
                G.renderProfile(result.profile);
                updateTabCount();
                var wasDone = q.done;
                if (result.correct) {
                    state.status = "correct";
                    q.done = true;
                    timer.frozen = true;
                    stopTimer();
                    run.xp += result.xp_gained + result.bonus_xp;
                    if (result.attempt_no === 1 && !wasDone) {
                        run.combo += 1;
                        run.firstTry += 1;
                    } else {
                        run.combo = 0;
                    }
                    run.concepts[result.concept.name] = result.mastery_after;
                    ctl.lock();
                } else {
                    run.combo = 0;
                    ctl.markWrong();
                }
                updateCombo(ui.combo);
                G.emit("quiz", result);
                if (currentId !== q.id) return;
                renderSide();
                showResult(ui, result, result.profile.level > previousLevel);
            })
            .catch(function (error) {
                showBanner(ui, "bad", error.message);
            })
            .then(function () {
                ui.busy = false;
                ui.check.classList.remove("is-loading");
                if (currentId === q.id) refresh(ui);
            });
    }

    function showResult(ui, result, leveledUp) {
        var extras = [];
        if (result.correct) {
            if (result.explanation) {
                var why = el("div", "gm-qz-explain");
                why.appendChild(el("strong", null, "چرا؟ "));
                var holder = el("div");
                richText(holder, result.explanation);
                while (holder.firstChild) why.appendChild(holder.firstChild);
                extras.push(why);
            }
            if (result.bonus_xp)
                extras.push(el("div", "gm-banner-sub", "🎁 جایزه‌ی تکمیل کوییز: +" + fa(result.bonus_xp) + " XP"));
            if (result.new_badges && result.new_badges.length) {
                var chips = el("div", "gm-chips");
                result.new_badges.forEach(function (b) {
                    chips.appendChild(el("span", "gm-pill gm-pill-ok", (b.icon || "🏅") + " " + b.title));
                });
                extras.push(chips);
            }
            if (result.speed) extras.push(speedLine(result.speed));
            var gain = result.xp_gained ? "+" + fa(result.xp_gained) + " XP" : "بدون XP (قبلاً گرفته بودی)";
            showBanner(ui, "ok", "✓ درست! " + gain, extras);
            ui.next.hidden = data.quiz.completed;
            ui.next.textContent = nextUnanswered() ? "سوال بعدی ←" : "مشاهده‌ی نتیجه ←";
            ui.next.hidden = false;
            if (data.quiz.completed) {
                ui.next.hidden = true;
                renderSummary(result);
            }
        } else {
            var hint = ui.q.done ? "" : st(ui.q.id).attempts === 1 ? " تلاش‌های بعدی نصف امتیاز دارند." : "";
            showBanner(ui, "bad", "✗ درست نبود؛ دوباره فکر کن و تلاش کن." + hint, extras);
        }
    }

    function nextUnanswered() {
        var list = data.questions;
        var start = list.findIndex(function (q) {
            return q.id === currentId;
        });
        for (var i = 1; i <= list.length; i++) {
            var q = list[(start + i) % list.length];
            if (!q.done) return q;
        }
        return null;
    }

    function goNext() {
        var q = nextUnanswered();
        if (q) select(q.id);
        else renderSummary(null);
    }

    // ─── پایان کوییز ───
    function renderSummary(result) {
        if (view.summary) view.summary.remove();
        var card = el("div", "gm-card gm-qz-summary");
        card.appendChild(el("h2", null, "🎉 کوییز امروز کامل شد!"));
        var stats = el("div", "gm-qz-stats");
        function stat(label, value) {
            var box = el("div", "gm-qz-stat");
            box.appendChild(el("b", null, value));
            box.appendChild(el("span", null, label));
            stats.appendChild(box);
        }
        stat("سوال درست", fa(data.quiz.done) + " از " + fa(data.quiz.total));
        if (run.xp) stat("XP این دور", "+" + fa(run.xp));
        stat("درست در تلاش اول", fa(run.firstTry));
        card.appendChild(stats);
        var names = Object.keys(run.concepts);
        if (names.length) {
            card.appendChild(
                el(
                    "p",
                    "gm-muted",
                    "🧬 همزاد تو به‌روز شد: " +
                        names
                            .map(function (n) {
                                return n + " (٪" + fa(Math.round(run.concepts[n] * 100)) + ")";
                            })
                            .join("، "),
                ),
            );
        }
        var go = button("دیدن دوقلوی دیجیتال←", "gm-btn gm-btn-ghost");
        go.addEventListener("click", function () {
            G.showTab("twin");
        });
        card.appendChild(go);
        view.main.appendChild(card);
        view.summary = card;
        if (result) card.scrollIntoView && card.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
})();
