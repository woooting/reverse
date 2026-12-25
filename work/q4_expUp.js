(function () {

    // 后端拉取配置
    ;(function ensureRankConfigLoaded() {
    // 如果页面/其它脚本已注入过，就不重复拉取
    if (window.__YRX_RANK_TIERS__ && window.__YRX_GATE_CONFIG__) return;

    try {
      const xhr = new XMLHttpRequest();
      // 同步请求：保证后续代码执行时配置已就绪
      xhr.open("GET", "/api/rank-config.js", false);
      xhr.send(null);

      if (xhr.status >= 200 && xhr.status < 300) {
        // 执行返回的 JS（它会写 window.__YRX_RANK_TIERS__/__YRX_GATE_CONFIG__）
        // 注意：若你站点有严格 CSP 禁止 eval/new Function，会失败（见方案 B）
        (0, Function)(xhr.responseText)();
      }
    } catch (e) {
      // 静默失败，让你的 fallback tiers 兜底
    }
  })();


    // =========================
    // 固定配置：等级阈值 / 段位映射 / 每级升级所需经验
    // =========================

    // window.__YRX_RANK_TIERS__
    // 兜底配置，理论上可以完全不管
    const FALLBACK_TIERS = [
        {key: "qi_refine_1", name: "凡人", min_exp: 0, icon: "qi1"},
        {key: "qi_refine_2", name: "炼气一层", min_exp: 80, icon: "qi2"},
        {key: "qi_refine_3", name: "炼气二层", min_exp: 160, icon: "qi3"},
        {key: "qi_refine_4", name: "炼气三层", min_exp: 260, icon: "qi4"},
        {key: "qi_refine_5", name: "炼气四层", min_exp: 400, icon: "qi5"},
        {key: "qi_refine_6", name: "炼气五层", min_exp: 600, icon: "qi6"},
        {key: "qi_refine_7", name: "炼气六层", min_exp: 850, icon: "qi7"},
        {key: "qi_refine_8", name: "炼气七层", min_exp: 1200, icon: "qi8"},
        {key: "qi_refine_9", name: "炼气八层", min_exp: 1700, icon: "qi9"},

        {key: "foundation_early", name: "筑基初期", min_exp: 2400, icon: "foundation1"},
        {key: "foundation_mid", name: "筑基中期", min_exp: 3400, icon: "foundation2"},
        {key: "foundation_late", name: "筑基后期", min_exp: 4800, icon: "foundation3"},

        {key: "core_early", name: "金丹初期", min_exp: 6500, icon: "core1"},
        {key: "core_mid", name: "金丹中期", min_exp: 9000, icon: "core2"},
        {key: "core_late", name: "金丹后期", min_exp: 12000, icon: "core3"},

        {key: "nascent_early", name: "元婴初期", min_exp: 16000, icon: "nascent1"},
        {key: "nascent_mid", name: "元婴中期", min_exp: 21000, icon: "nascent2"},
        {key: "nascent_late", name: "元婴后期", min_exp: 27000, icon: "nascent3"},

        {key: "spirit_early", name: "化神初期", min_exp: 35000, icon: "spirit1"},
        {key: "spirit_mid", name: "化神中期", min_exp: 45000, icon: "spirit2"},
        {key: "spirit_late", name: "化神后期", min_exp: 58000, icon: "spirit3"},

        {key: "ascend_early", name: "炼虚初期", min_exp: 74000, icon: "ascend1"},
        {key: "ascend_mid", name: "炼虚中期", min_exp: 95000, icon: "ascend2"},
        {key: "ascend_late", name: "炼虚后期", min_exp: 120000, icon: "ascend3"},

        {key: "mahayana", name: "大乘期", min_exp: 150000, icon: "mahayana"},
    ];

    // =========================
    // 破境 Gate（可配置）
    // - 允许后端注入 window.__YRX_GATE_CONFIG__
    // - 只维护 gates（以及可选 order / finalKey）
    // - toLevelStart / capValue 全部从 TIERS 派生
    // =========================
  // window.__YRX_GATE_CONFIG__
  // 兜底配置，理论上可以完全不管，从后端就拉了
const FALLBACK_GATE_CONFIG = {
        gates: {
            foundation_early: {label: "炼气 → 筑基"},
            core_early: {label: "筑基 → 金丹"},
            nascent_early: {label: "金丹 → 元婴"},
            spirit_early: {label: "元婴 → 化神"},
            ascend_early: {label: "化神 → 炼虚"},
            mahayana: {label: "炼虚 → 大乘"},
        },
        // order 可省略：省略时会按 TIERS 中出现顺序（level）自动排序
        // finalKey 可省略：省略时默认取 order 的最后一个
        // finalKey: "mahayana",
    };


    function normalizeTiers(input) {
        const arr = Array.isArray(input) ? input : [];
        const tiers = (arr.length ? arr : FALLBACK_TIERS)
            .map(t => ({
                key: String(t.key || "").trim(),
                name: String(t.name || "").trim(),
                min_exp: Number(t.min_exp || 0),
                icon: (t.icon == null ? null : String(t.icon)),
            }))
            .filter(t => t.key && Number.isFinite(t.min_exp));

        // 保证按 min_exp 升序（与你 python 逻辑一致）
        tiers.sort((a, b) => a.min_exp - b.min_exp);

        // 基础校验：min_exp 单调不减、key 不重复
        const seen = new Set();
        let last = -Infinity;
        for (const t of tiers) {
            if (seen.has(t.key)) throw new Error(`[YRX] duplicated tier key: ${t.key}`);
            seen.add(t.key);
            if (t.min_exp < last) throw new Error(`[YRX] tier min_exp not sorted: ${t.key}`);
            last = t.min_exp;
        }
        return tiers;
    }

    // upper_bound: 返回第一个 > x 的索引
    function upperBound(arr, x) {
        let lo = 0, hi = arr.length;
        while (lo < hi) {
            const mid = (lo + hi) >> 1;
            if (arr[mid] <= x) lo = mid + 1;
            else hi = mid;
        }
        return lo;
    }

    function buildTierRuntime(tiers) {
        const startExps = tiers.map(t => t.min_exp); // 0-index
        const metaByIdx = tiers.map(t => ({key: t.key, name: t.name, icon: t.icon}));

        const MAX_LEVEL = tiers.length;
        const MAX_TOTAL_EXP = startExps[MAX_LEVEL - 1] ?? 0;

        function clampTotalExp(x) {
            return Math.min(MAX_TOTAL_EXP, Math.max(0, Number(x) || 0));
        }

        function idxByTotalExp(totalExp) {
            const t = clampTotalExp(totalExp);
            const ub = upperBound(startExps, t);
            return Math.max(0, ub - 1); // 0..MAX_LEVEL-1
        }

        function getLevelByTotalExp(totalExp) {
            return idxByTotalExp(totalExp) + 1; // 1..MAX_LEVEL
        }

        function getStartExpByLevel(lv) {
            const idx = (Number(lv) || 1) - 1;
            return startExps[idx] ?? startExps[0] ?? 0;
        }

        // needExp：Lv -> Lv+1 的差值；最后一级返回 null
        function getNeedExpByLevel(lv) {
            const idx = (Number(lv) || 1) - 1;
            if (idx < 0 || idx >= startExps.length - 1) return null;
            const d = startExps[idx + 1] - startExps[idx];
            return (Number.isFinite(d) && d > 0) ? d : null;
        }

        function getMetaByLevel(lv) {
            const idx = (Number(lv) || 1) - 1;
            return metaByIdx[idx] || {};
        }

        function findLevelByTierKey(tierKey) {
            const i = tiers.findIndex(t => t.key === tierKey);
            return i >= 0 ? (i + 1) : null;
        }

        return {
            tiers,
            startExps,
            MAX_LEVEL,
            MAX_TOTAL_EXP,
            clampTotalExp,
            getLevelByTotalExp,
            getStartExpByLevel,
            getNeedExpByLevel,
            getMetaByLevel,
            findLevelByTierKey,
            idxByTotalExp,
        };
    }

    // ✅ 你可以让后端直接注入：window.__YRX_RANK_TIERS__ = [...]
    const TIERS = normalizeTiers(window.__YRX_RANK_TIERS__);
    const RT = buildTierRuntime(TIERS);

    // 旧代码里用到的这些变量，仍然保留同名“派生结果”
    const MAX_LEVEL = RT.MAX_LEVEL;
    const MAX_TOTAL_EXP = RT.MAX_TOTAL_EXP;

    function clampTotalExp(x) {
        return RT.clampTotalExp(x);
    }

    function clampTotalExp(x) {
        return Math.min(MAX_TOTAL_EXP, Math.max(0, Number(x) || 0));
    }

    function clamp(n, min, max) {
        n = Number(n);
        if (!Number.isFinite(n)) return min;
        return Math.max(min, Math.min(max, n));
    }

    function escapeHtml(str) {
        return String(str)
            .replaceAll("&", "&amp;")
            .replaceAll("<", "&lt;")
            .replaceAll(">", "&gt;")
            .replaceAll('"', "&quot;")
            .replaceAll("'", "&#039;");
    }

    function removeExisting() {
        const old = document.querySelector(".yrx-mask");
        if (old) old.remove();
    }

    function applyTierStyle(badgeEl, tierKey) {
        const map = window.tierStyleMap || (typeof tierStyleMap !== "undefined" ? tierStyleMap : null);
        const s = map && map[tierKey];
        if (!s) return;
        badgeEl.style.backgroundColor = s.bg;
        badgeEl.style.border = `1px solid ${s.bd}`;
        badgeEl.style.color = s.fg;
    }

    function setRealmUI({tierKey, tierName, level}, {badgeEl, lvEl}) {
        if (tierName) badgeEl.textContent = tierName;
        if (level != null) lvEl.textContent = `Lv.${level}`;
        if (tierKey) applyTierStyle(badgeEl, tierKey);

        badgeEl.classList.remove("up");
        void badgeEl.offsetWidth;
        badgeEl.classList.add("up");
    }

    function buildSparks(modal, count) {
        const sparks = document.createElement("div");
        sparks.className = "yrx-sparks";
        const N = count || 14;
        for (let i = 0; i < N; i++) {
            const p = document.createElement("i");
            const a = Math.round((360 / N) * i + (Math.random() * 12 - 6));
            const r = Math.round(80 + Math.random() * 70);
            const d = Math.round(Math.random() * 160);
            p.style.setProperty("--a", a + "deg");
            p.style.setProperty("--r", r + "px");
            p.style.setProperty("--d", d + "ms");
            sparks.appendChild(p);
        }
        modal.appendChild(sparks);
    }

    function animateNumber(el, from, to, ms) {
        from = Number(from) || 0;
        to = Number(to) || 0;
        ms = Number(ms) || 700;
        const start = performance.now();

        function tick(now) {
            const t = Math.min(1, (now - start) / ms);
            const eased = 1 - Math.pow(1 - t, 3);
            el.textContent = Math.round(from + (to - from) * eased);
            if (t < 1) requestAnimationFrame(tick);
        }

        requestAnimationFrame(tick);
    }

    function setFill(fillEl, pct, ms) {
        fillEl.style.transition = `width ${ms}ms cubic-bezier(.2,.9,.2,1)`;
        void fillEl.offsetWidth;
        fillEl.style.width = pct + "%";
    }

    function waitTransitionEnd(el, timeoutMs) {
        const t = Number(timeoutMs) || 1000;
        return new Promise((resolve) => {
            let done = false;
            const timer = setTimeout(() => {
                if (done) return;
                done = true;
                el.removeEventListener("transitionend", onEnd);
                resolve();
            }, t);

            function onEnd(e) {
                if (done) return;
                if (e.target === el && e.propertyName === "width") {
                    done = true;
                    clearTimeout(timer);
                    el.removeEventListener("transitionend", onEnd);
                    resolve();
                }
            }

            el.addEventListener("transitionend", onEnd);
        });
    }

    function buildExpSegments({level, currentExp, needExp, gainExp, getNeedExp}) {
        let lv = Number(level) || 1;
        let cur = Math.max(0, Number(currentExp) || 0);
        let need = Number(needExp);
        let gain = Math.max(0, Number(gainExp) || 0);

        // 顶层（need=null）或异常，直接返回一个 noAnim
        if (!Number.isFinite(need) || need <= 0) {
            return [{
                levelBefore: lv, levelAfter: lv,
                needBefore: 1, needAfter: 1,
                expFrom: 1, expTo: 1,
                pctFrom: 100, pctTo: 100,
                levelUp: false, noAnim: true
            }];
        }

        // cur 超出 need 的纠偏
        if (cur >= need) cur = cur % need;

        const segs = [];
        while (gain > 0) {
            const toUp = need - cur;
            const take = Math.min(gain, toUp);

            const fromCur = cur;
            const toCur = cur + take;

            const fromPct = (fromCur / need) * 100;
            const toPct = (toCur / need) * 100;

            const willLevelUp = (toCur >= need);

            const nextNeed = willLevelUp
                ? (getNeedExp ? Number(getNeedExp(lv + 1)) : need)
                : need;

            segs.push({
                levelBefore: lv,
                levelAfter: willLevelUp ? (lv + 1) : lv,
                needBefore: need,
                needAfter: (Number.isFinite(nextNeed) && nextNeed > 0) ? nextNeed : need,
                expFrom: fromCur,
                expTo: willLevelUp ? need : toCur,
                pctFrom: clamp(fromPct, 0, 100),
                pctTo: clamp(willLevelUp ? 100 : toPct, 0, 100),
                levelUp: willLevelUp,
            });

            gain -= take;

            if (willLevelUp) {
                lv += 1;
                cur = 0;

                const n2 = getNeedExp ? Number(getNeedExp(lv)) : nextNeed;
                need = (Number.isFinite(n2) && n2 > 0) ? n2 : need;
            } else {
                cur = toCur;
            }

            if (segs.length > 80) break;
        }

        if (segs.length === 0) {
            const pct = clamp((cur / need) * 100, 0, 100);
            segs.push({
                levelBefore: lv, levelAfter: lv,
                needBefore: need, needAfter: need,
                expFrom: cur, expTo: cur,
                pctFrom: pct, pctTo: pct,
                levelUp: false, noAnim: true
            });
        }

        return segs;
    }

    function deriveStateFromTotalExp(totalExp) {
        const t = clampTotalExp(totalExp);
        const lv = RT.getLevelByTotalExp(t);

        const start = RT.getStartExpByLevel(lv);
        const nextStart = (lv < MAX_LEVEL) ? RT.getStartExpByLevel(lv + 1) : null;

        const curExp = t - start;
        const needExp = (nextStart != null) ? (nextStart - start) : null;

        const meta = RT.getMetaByLevel(lv);
        return {
            level: lv,
            tierKey: meta.key,
            tierName: meta.name,
            startExp: start,
            nextStart,
            currentExp: curExp,
            needExp,
            totalExp: t
        };
    }

    function normalizeGateConfig(rawCfg) {
        const cfg = rawCfg && typeof rawCfg === "object" ? rawCfg : {};
        const gatesIn = cfg.gates && typeof cfg.gates === "object" ? cfg.gates : {};
        const gates = {};

        for (const [k, v] of Object.entries(gatesIn)) {
            if (!k) continue;
            const item = (v && typeof v === "object") ? v : {};
            gates[k] = {
                // label：展示文案
                label: item.label != null ? String(item.label) : "",
                // capTierKey：卡境界点（默认就是 gate 自己的 key；你也可以让它卡在别的 tierKey）
                capTierKey: item.capTierKey != null ? String(item.capTierKey) : k,
            };
        }

        // 如果 gates 为空，用兜底配置
        const finalGates = Object.keys(gates).length ? gates : FALLBACK_GATE_CONFIG.gates;

        // order：优先用配置；否则按 TIERS 里的 level 自动排序（避免你再维护 GATE_ORDER）
        let order = Array.isArray(cfg.order) ? cfg.order.map(String) : null;
        if (!order || !order.length) {
            order = Object.keys(finalGates).slice().sort((a, b) => {
                const la = RT.findLevelByTierKey(finalGates[a].capTierKey || a) ?? 1e9;
                const lb = RT.findLevelByTierKey(finalGates[b].capTierKey || b) ?? 1e9;
                return la - lb;
            });
        } else {
            // 清理无效 key（不在 gates 里）
            order = order.filter(k => finalGates[k]);
        }

        const finalKey = (cfg.finalKey != null ? String(cfg.finalKey) : null);

        return {gates: finalGates, order, finalKey};
    }

// 后端可注入 window.__YRX_GATE_CONFIG__；不注入则用兜底
    const _GATE_CFG = normalizeGateConfig(window.__YRX_GATE_CONFIG__);

// 兼容你原来的变量名（减少后续改动）
    const BREAK_GATES = _GATE_CFG.gates;
    const GATE_ORDER = _GATE_CFG.order;

// 给每个 gate 自动补齐 toLevelStart（= capTierKey 在 TIERS 中的 level）
    for (const k of GATE_ORDER) {
        const capTierKey = BREAK_GATES[k].capTierKey || k;
        const lv = RT.findLevelByTierKey(capTierKey);
        if (!lv) throw new Error(`[YRX] gate capTierKey not found in TIERS: ${capTierKey}`);
        BREAK_GATES[k].toLevelStart = lv;
    }

// “最终 gate key”：可配置；否则取 GATE_ORDER 最后一个
    const FINAL_GATE_KEY = _GATE_CFG.finalKey || (GATE_ORDER.length ? GATE_ORDER[GATE_ORDER.length - 1] : null);

    function expandUnlockedFromMaxKey(maxKey) {

        if (maxKey == null || maxKey === "" || maxKey === "null" || maxKey === "None") {
            return new Set(GATE_ORDER);
        }

        if (!GATE_ORDER.includes(maxKey)) {
            return new Set(GATE_ORDER);
        }

        const s = new Set();
        for (const k of GATE_ORDER) {
            if (k === maxKey) break;
            s.add(k);
        }
        return s;
    }

    function loadUnlockedGates(extraList, unlockedGateMaxKey) {
        const s = new Set();

        try {
            const arr = [];
            arr.forEach(k => s.add(k));
        } catch (e) {
        }

        if (Array.isArray(extraList)) extraList.forEach(k => s.add(k));

        const fromMax = expandUnlockedFromMaxKey(unlockedGateMaxKey);
        for (const k of fromMax) s.add(k);

        return s;
    }

    function applyGateCaps(totalExp, unlockedSet) {
        const t = clampTotalExp(totalExp);
        let lockedGateKey = null;
        let capValue = null;

        for (const k of GATE_ORDER) {
            if (!unlockedSet.has(k)) {
                lockedGateKey = k;
                const toLv = BREAK_GATES[k].toLevelStart;
                capValue = RT.getStartExpByLevel(toLv) ?? null;
                break;
            }
        }


        const capReached = (capValue != null) && (t >= capValue);

        // 关键：卡住时用于“段位/等级推导”的有效经验用 cap-1，防止显示跳到下一境界
        const effectiveTotal = (capValue == null)
            ? t
            : Math.min(t, Math.max(0, capValue - 1));

        // overflow 只算真正超过 cap 的部分
        const overflow = (capValue == null) ? 0 : Math.max(0, t - capValue);

        return {
            effectiveTotal,
            overflow,
            lockedGateKey,
            capValue,
            capReached,
            lockedLabel: lockedGateKey ? BREAK_GATES[lockedGateKey].label : null
        };
    }

    // =========================
    // 主入口
    // =========================
    window.expUpAlert = function (msg, opts) {
        removeExisting();

        const options = (typeof msg === "object" && msg) ? msg : (opts || {});
        const message = (typeof msg === "string") ? msg : (options.message || "操作成功");

        const title = options.title || "通关结算";
        const subtitle = options.subtitle || "灵息归位，修为精进。";
        const autoCloseMs = Number(options.autoCloseMs || 0);

        // ===== 预处理：仅用 totalExp(通关前) + gainExp + 破境信息 推导动画输入 =====
        if (options && options.totalExp != null) {
            const totalBefore = clampTotalExp(options.totalExp);
            const gainRaw = Math.max(0, Number(options.gainExp ?? options.expGained ?? 0));

            const totalAfterUncapped = totalBefore + gainRaw;
            const totalAfter = clampTotalExp(totalAfterUncapped);
            const capWaste = Math.max(0, totalAfterUncapped - totalAfter);

            const gainActual = Math.max(0, gainRaw - capWaste); // 实际写入总经验的增量（大乘封顶后为 0）
            options.gainExpDisplay = gainActual;

            // 大乘封顶提示（不宣称“已是大乘段位”，因为用户可能还在卡境界）
            if (capWaste > 0 || (totalBefore >= MAX_TOTAL_EXP && gainRaw > 0)) {
                options.__yrxHint = (options.__yrxHint ? (options.__yrxHint + "<br>") : "")
                    + `经验已封顶（上限 ${MAX_TOTAL_EXP}），溢出的 +${capWaste} 已为您计入总经验值`;
            }

            const breakthroughKey = options.breakthroughKey || null;
            const unlockedBefore = loadUnlockedGates(options.unlockedGates, options.unlockedGateMaxKey);

            if (!breakthroughKey) {
                // 普通题：不解锁
                const capBefore = applyGateCaps(totalBefore, unlockedBefore);
                const capAfter = applyGateCaps(totalAfter, unlockedBefore);

                const effBefore = capBefore.effectiveTotal;
                const effAfter = capAfter.effectiveTotal;

                const st = deriveStateFromTotalExp(effBefore);

                options.level = st.level;
                options.tierKey = options.tierKey || st.tierKey;
                options.tierName = options.tierName || st.tierName;

                options.currentExp = st.currentExp;
                options.needExp = st.needExp;

                // 动画用有效增长（可能为 0），显示用 gainExpDisplay（可能 >0）
                options.gainExp = Math.max(0, effAfter - effBefore);

                // Gate 卡住提示：达到 cap 就提示（即使 overflow=0）
                options.__yrxCapReached = !!capAfter.capReached;
                // capNeedExp 必须用“卡住点”的等级来算（capAfter.effectiveTotal = cap-1）
                if (capAfter.capReached) {
                    const capSt = deriveStateFromTotalExp(capAfter.effectiveTotal);
                    options.__yrxCapNeedExp = capSt.needExp; // 例如炼气八层应是 700
                } else {
                    options.__yrxCapNeedExp = null;
                }

                if (capAfter.lockedGateKey && capAfter.capReached) {
                    options.__yrxHint = (options.__yrxHint ? (options.__yrxHint + "<br>") : "")
                        + `破境受阻：需要完成 <b>${capAfter.lockedLabel}</b> 破境题`;

                    // overflow>0 才展示淤积数
                    if (capAfter.overflow > 0) {
                        options.__yrxOverflowLine = `经验淤积 +${capAfter.overflow}`;
                    }
                }

                window.__yrx_last_total_exp = totalAfter;
            } else {
                // 破境题：解锁对应 gate，并回溯动画起点
                const gate = BREAK_GATES[breakthroughKey];

                if (!gate) {
                    // 未知 key：当普通题处理（保底）
                    const capBefore = applyGateCaps(totalBefore, unlockedBefore);
                    const st = deriveStateFromTotalExp(capBefore.effectiveTotal);

                    options.level = st.level;
                    options.tierKey = options.tierKey || st.tierKey;
                    options.tierName = options.tierName || st.tierName;
                    options.currentExp = st.currentExp;
                    options.needExp = st.needExp;

                    options.gainExp = gainActual;
                } else {
                    const unlockedAfter = new Set(unlockedBefore);
                    unlockedAfter.add(breakthroughKey);

                    const capAfterUnlocked = applyGateCaps(totalAfter, unlockedAfter);
                    const effAfterUnlocked = capAfterUnlocked.effectiveTotal;
                    const capTotal = RT.getStartExpByLevel(gate.toLevelStart) ?? 0;
                    const rawAnimStart = Math.max(0, capTotal - 1);
                    const animStartTotal = Math.min(rawAnimStart, effAfterUnlocked); // 防止异常数据导致“起点 > 终点”

                    const st0 = deriveStateFromTotalExp(animStartTotal);
                    options.level = st0.level;
                    options.tierKey = options.tierKey || st0.tierKey;
                    options.tierName = options.tierName || st0.tierName;

                    options.currentExp = st0.currentExp;
                    options.needExp = st0.needExp;

                    options.gainExp = Math.max(0, effAfterUnlocked - animStartTotal);

                    options.__yrxHint = (options.__yrxHint ? (options.__yrxHint + "<br>") : "")
                        + `破境成功：<b>${gate.label}</b>`;

                    // 释放淤积提示
                    const effBeforeLocked = applyGateCaps(totalBefore, unlockedBefore).effectiveTotal;
                    const released = Math.max(0, effAfterUnlocked - effBeforeLocked - gainActual);
                    if (released > 0) {
                        options.__yrxOverflowLine = `释放淤积 +${released}`;
                    }

                    // 解锁后仍可能被下一 gate 卡住（达到 cap 才提示）
                    if (capAfterUnlocked.lockedGateKey && capAfterUnlocked.capReached) {
                        options.__yrxHint += `<br>下一重桎梏：需要完成 <b>${capAfterUnlocked.lockedLabel}</b> 破境题`;
                        if (capAfterUnlocked.overflow > 0) {
                            // 若你希望同时显示新的淤积，这里也可以覆盖/追加
                            // options.__yrxOverflowLine = (options.__yrxOverflowLine ? options.__yrxOverflowLine + " · " : "") + `经验淤积 +${capAfterUnlocked.overflow}`;
                        }
                    }

                    // 用于“卡住后强制 100%”
                    options.__yrxCapReached = !!capAfterUnlocked.capReached;
                    options.__yrxCapNeedExp = deriveStateFromTotalExp(capAfterUnlocked.effectiveTotal).needExp;

                    window.__yrx_last_total_exp = totalAfter;
                }
            }
        }

        // =========================
        // UI 构建
        // =========================
        const mask = document.createElement("div");
        mask.className = "yrx-mask";

        const modal = document.createElement("div");
        modal.className = "yrx-modal";

        modal.innerHTML = `
      <div class="yrx-top">
  <div class="yrx-top-left">
    <img class="yrx-brand-logo" src="/static/new_match/images/logo.png" alt="猿人学">
  </div>

  <div class="yrx-top-center">
    <span class="yrx-top-title">${escapeHtml(title)}</span>
  </div>
    <div class="yrx-top-right">
  <button class="yrx-x" aria-label="close">×</button>
  </div>
</div>


      <div class="yrx-body">
        <div class="yrx-msg">${escapeHtml(message)}</div>
        <div class="yrx-submsg">${escapeHtml(subtitle)}</div>

        <div class="yrx-reward">
          <div class="yrx-row">
            <div class="yrx-realm">
              <span class="yrx-tier-badge" id="yrxTierBadge">-</span>
              <span class="yrx-lvnum" id="yrxLvNum">Lv.-</span>
            </div>

            <div class="yrx-xpadd">
              <div class="yrx-xpline">本次经验 +<span class="yrx-xpnum">0</span></div>
              <div class="yrx-overflowline"></div>
            </div>
          </div>

          <div class="yrx-bar">
            <div class="yrx-bar-fill"></div>
            <div class="yrx-bar-label"><span class="em">0</span>/0</div>
          </div>

          <div class="yrx-bar-meta">
            <span>0%</span><span>100%</span>
          </div>
        </div>

        <div class="yrx-hint"></div>
      </div>

      <div class="yrx-actions">
        <button class="yrx-btn" onclick="location.href='/'">继续修行</button>
        <button class="yrx-btn primary">好的</button>
      </div>
    `;

        mask.appendChild(modal);
        document.body.appendChild(mask);

        function close() {
            mask.style.animation = "yrxFadeIn .18s ease-out reverse both";
            modal.style.animation = "yrxPopIn .22s cubic-bezier(.2,.9,.2,1) reverse both";
            setTimeout(() => mask.remove(), 160);
            // document.removeEventListener("keydown", onKeydown);
        }

        const closeBtn = modal.querySelector(".yrx-x");
        const btns = modal.querySelectorAll(".yrx-btn");

        closeBtn.addEventListener("click", close);
        btns.forEach(b => b.addEventListener("click", close));
        // mask.addEventListener("click", (e) => { if (e.target === mask) close(); });

        // function onKeydown(e) { if (e.key === "Escape") close(); }
        // document.addEventListener("keydown", onKeydown);

        // DOM refs
        const fillEl = modal.querySelector(".yrx-bar-fill");
        const labelEl = modal.querySelector(".yrx-bar-label");
        const xpNumEl = modal.querySelector(".yrx-xpnum");
        const tierBadgeEl = modal.querySelector("#yrxTierBadge");
        const lvNumEl = modal.querySelector("#yrxLvNum");
        const overflowLineEl = modal.querySelector(".yrx-overflowline");
        const hintEl = modal.querySelector(".yrx-hint");

        function setLabel(cur, need) {
            labelEl.classList.remove("pop");
            void labelEl.offsetWidth;
            labelEl.innerHTML = `<span class="em">${Math.max(0, Math.floor(cur))}</span>/${Math.max(1, Math.floor(need))}`;
            labelEl.classList.add("pop");
        }

        function playLevelUpFX() {
            modal.classList.add("levelup");
            buildSparks(modal, 14);
            setTimeout(() => modal.classList.remove("levelup"), 1200);
        }

        // 经验数字显示（只显示一次）
        const displayGain = Number.isFinite(Number(options.gainExpDisplay))
            ? Number(options.gainExpDisplay)
            : Math.max(0, Number(options.gainExp || 0));
        if (xpNumEl) animateNumber(xpNumEl, 0, displayGain, 720);

        if (overflowLineEl) {
            if (options.__yrxOverflowLine) {
                overflowLineEl.style.display = "block";
                overflowLineEl.innerHTML = options.__yrxOverflowLine;
            } else {
                overflowLineEl.style.display = "none";
            }
        }

        if (hintEl) {
            if (options.__yrxHint) {
                hintEl.style.display = "block";
                hintEl.innerHTML = options.__yrxHint;
            } else {
                hintEl.style.display = "none";
            }
        }

        // =========================
        // 动画序列（经验模式）
        // =========================
        (async function run() {
            const level = Number(options.level ?? 1) || 1;
            const currentExp = Math.max(0, Number(options.currentExp ?? 0));
            const gainExp = Math.max(0, Number(options.gainExp ?? 0));

            const meta0 = RT.getMetaByLevel(level) || {};
            setRealmUI(
                {
                    tierKey: options.tierKey || meta0.key,
                    tierName: options.tierName || meta0.name || "-",
                    level: level
                },
                {badgeEl: tierBadgeEl, lvEl: lvNumEl}
            );

            const getNeedExp = (lv) => RT.getNeedExpByLevel(lv);

            // needExp：优先 options.needExp（由 totalExp 推导），否则从固定表取
            let needExp = options.needExp;
            if (needExp == null) needExp = getNeedExp(level);

            // 顶层（needExp 为空）或已经封顶：直接满格
            if (needExp == null || level >= MAX_LEVEL) {
                setFill(fillEl, 100, 260);
                setLabel(1, 1);
                if (autoCloseMs > 0) setTimeout(close, autoCloseMs);
                return;
            }

            const segs = buildExpSegments({
                level,
                currentExp,
                needExp,
                gainExp,
                getNeedExp
            });

            // 初始化
            fillEl.style.width = segs[0].pctFrom + "%";
            setLabel(segs[0].expFrom, segs[0].needBefore);

            for (let i = 0; i < segs.length; i++) {
                const s = segs[i];

                if (s.noAnim) {
                    fillEl.style.width = s.pctTo + "%";
                    setLabel(s.expTo, s.needBefore);
                    continue;
                }

                // 如果宽度几乎不变，避免 transitionend 不触发导致 await 卡死
                const sameWidth = Math.abs((s.pctTo - s.pctFrom)) < 0.0001;

                requestAnimationFrame(() => setFill(fillEl, s.pctTo, 850));
                if (!sameWidth) await waitTransitionEnd(fillEl, 950);
                setLabel(s.expTo, s.needBefore);

                if (s.levelUp) {
                    playLevelUpFX();

                    const lvAfter = s.levelAfter;
                    const metaAfter = RT.getMetaByLevel(lvAfter) || {};
                    setRealmUI(
                        {tierKey: metaAfter.key, tierName: metaAfter.name || "-", level: lvAfter},
                        {badgeEl: tierBadgeEl, lvEl: lvNumEl}
                    );

                    await new Promise(r => setTimeout(r, 220));

                    // reset for next level
                    fillEl.style.transition = "none";
                    fillEl.style.width = "0%";
                    void fillEl.offsetWidth;
                    setLabel(0, s.needAfter);

                    await new Promise(r => setTimeout(r, 140));
                }
            }

            // Gate 卡住且到顶：视觉拉满（但不升级）
            if (options.__yrxCapReached && Number.isFinite(Number(options.__yrxCapNeedExp)) && options.__yrxCapNeedExp > 0) {
                setFill(fillEl, 100, 240);
                setLabel(options.__yrxCapNeedExp, options.__yrxCapNeedExp);
            }
            if (
                FINAL_GATE_KEY &&
                options.totalExp >= MAX_TOTAL_EXP &&
                options.breakthroughKey === FINAL_GATE_KEY &&
                options.unlockedGateMaxKey === FINAL_GATE_KEY
            ) {
                setFill(fillEl, 100, 240);
                setLabel(1, 1);
            }
            if (autoCloseMs > 0) setTimeout(close, autoCloseMs);
        })();
    };
})();
