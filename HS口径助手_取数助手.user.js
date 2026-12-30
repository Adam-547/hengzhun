// ==UserScript==
// @name         HS 口径助手 · 取数助手
// @namespace    hs-koujing
// @version      0.1
// @description  在海关统计数据在线查询平台上，按「查询计划」逐条填表并导出 CSV。人在回路：不联网、不上传、不碰账号凭证。
// @match        https://stats.customs.gov.cn/*
// @match        http://stats.customs.gov.cn/*
// @grant        none
// @run-at       document-idle
// ==/UserScript==

/*
 * 设计原则（和产品三条铁律一致）
 *   1. 不生成数字：只操作页面控件，数据由官方页面产出
 *   2. 不碰凭证：不读取、不转发任何登录信息；所有请求都由你自己的浏览器发出
 *   3. 人在回路：每步可暂停/停止；找不到控件就停下等你处理，绝不盲点
 *
 * 为什么需要「校准」：
 *   官方页面的元素 id/class 会随版本变化，脚本无法预知。
 *   所以第一次使用时，你点 3 次目标控件，脚本记住选择器并存在本地。
 */

(function () {
  "use strict";

  const CFG_KEY = "hs_fetch_cfg_v1";
  const PLAN_KEY = "hs_fetch_plan";
  const MIN_GAP = 3000;      // 两次查询最小间隔（毫秒）
  const MAX_ITEMS = 50;      // 单次最多跑多少条，防止误操作

  const STEPS = [
    { key: "year",   label: "① 年份控件",   desc: "点一下页面上的「年份」输入框或下拉框" },
    { key: "codes",  label: "② 商品编码框", desc: "点一下填 8 位码的输入框（多码用逗号分隔的那个）" },
    { key: "query",  label: "③ 查询按钮",   desc: "点一下「查询」按钮" },
    { key: "export", label: "④ 导出按钮",   desc: "点一下「导出 / 下载 CSV」按钮（没有可跳过）" }
  ];

  const sleep = ms => new Promise(r => setTimeout(r, ms));

  /* ---------------- 选择器 ---------------- */
  function cssPath(el) {
    if (!el || el.nodeType !== 1) return "";
    if (el.id) return "#" + CSS.escape(el.id);
    const parts = [];
    let cur = el, depth = 0;
    while (cur && cur.nodeType === 1 && depth < 6) {
      let s = cur.nodeName.toLowerCase();
      if (cur.getAttribute && cur.getAttribute("name")) {
        s += '[name="' + cur.getAttribute("name") + '"]';
      } else {
        const cls = (cur.className || "").toString().trim().split(/\s+/).filter(Boolean)[0];
        if (cls) s += "." + CSS.escape(cls);
      }
      parts.unshift(s);
      const parent = cur.parentElement;
      if (!parent) break;
      const sibs = [...parent.children].filter(x => x.nodeName === cur.nodeName);
      if (sibs.length > 1) parts[0] += ":nth-of-type(" + (sibs.indexOf(cur) + 1) + ")";
      cur = parent; depth++;
    }
    return parts.join(" > ");
  }

  function q(sel) {
    try { return sel ? document.querySelector(sel) : null; } catch (e) { return null; }
  }

  /* ---------------- 配置读写 ---------------- */
  function loadCfg() {
    try { return JSON.parse(localStorage.getItem(CFG_KEY) || "{}"); } catch (e) { return {}; }
  }
  function saveCfg(c) {
    try { localStorage.setItem(CFG_KEY, JSON.stringify(c)); } catch (e) {}
  }

  /* ---------------- 计划 ---------------- */
  function loadPlan() {
    let raw = localStorage.getItem(PLAN_KEY);
    if (!raw) return null;
    try {
      const p = JSON.parse(raw);
      if (!p || !p.codes || !p.codes.length) return null;
      return p;
    } catch (e) { return null; }
  }

  function expandPlan(p) {
    const items = [];
    for (let y = +p.y1; y <= +p.y2; y++) items.push({ year: y, plan: p });
    return items;
  }

  /* ---------------- 填值 ---------------- */
  function setValue(el, val) {
    if (!el) return false;
    const tag = el.tagName.toLowerCase();
    if (tag === "select") {
      const opt = [...el.options].find(o => o.value === String(val) || o.textContent.trim() === String(val));
      if (!opt) return false;
      el.value = opt.value;
    } else {
      el.focus();
      el.value = String(val);
    }
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  }

  /* ---------------- 状态机 ---------------- */
  const S = {
    cfg: loadCfg(),
    plan: null,
    items: [],
    idx: 0,
    running: false,
    paused: false,
    calibrating: null
  };

  /* ---------------- 面板 ---------------- */
  const panel = document.createElement("div");
  panel.style.cssText = [
    "position:fixed", "right:16px", "bottom:16px", "width:330px", "z-index:2147483647",
    "background:#fff", "border:1px solid #d8dee6", "border-radius:12px",
    "box-shadow:0 8px 28px rgba(20,30,50,.16)", "font:13px/1.6 -apple-system,'PingFang SC',sans-serif",
    "color:#1b1f24", "overflow:hidden"
  ].join(";");

  panel.innerHTML = `
    <div style="padding:10px 14px;background:#1f6feb;color:#fff;font-weight:600;display:flex;justify-content:space-between;align-items:center">
      <span>HS 取数助手 <span style="opacity:.75;font-weight:400">v0.1</span></span>
      <span id="hs_min" style="cursor:pointer;opacity:.85">—</span>
    </div>
    <div id="hs_body" style="padding:12px 14px">
      <div id="hs_status" style="font-size:12.5px;color:#5b6673;margin-bottom:8px">未开始</div>
      <div id="hs_progress" style="height:6px;background:#eef1f5;border-radius:4px;overflow:hidden;margin-bottom:10px">
        <div id="hs_bar" style="height:100%;width:0;background:#1f6feb;transition:width .2s"></div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <button id="hs_cal" style="flex:1;padding:6px 8px;border:1px solid #d8dee6;background:#fff;border-radius:8px;cursor:pointer">校准控件</button>
        <button id="hs_start" style="flex:1;padding:6px 8px;border:1px solid #1f6feb;background:#1f6feb;color:#fff;border-radius:8px;cursor:pointer">开始取数</button>
      </div>
      <div style="display:flex;gap:6px;margin-top:6px">
        <button id="hs_pause" style="flex:1;padding:6px 8px;border:1px solid #d8dee6;background:#fff;border-radius:8px;cursor:pointer">暂停</button>
        <button id="hs_stop" style="flex:1;padding:6px 8px;border:1px solid #d8dee6;background:#fff;border-radius:8px;cursor:pointer">停止</button>
        <button id="hs_plan" style="flex:1;padding:6px 8px;border:1px solid #d8dee6;background:#fff;border-radius:8px;cursor:pointer">读计划</button>
      </div>
      <div id="hs_log" style="margin-top:9px;max-height:132px;overflow:auto;font-size:11.5px;color:#5b6673;
        background:#f8fafc;border:1px solid #eef1f5;border-radius:8px;padding:7px 9px;white-space:pre-wrap"></div>
      <div style="margin-top:8px;font-size:11px;color:#8b95a3">
        只在本页操作控件。
      </div>
    </div>`;
  document.body.appendChild(panel);

  const $ = id => panel.querySelector("#" + id);
  function log(msg) {
    const box = $("hs_log");
    box.textContent = ("[" + new Date().toLocaleTimeString() + "] " + msg + "\n" + box.textContent).slice(0, 4000);
  }
  function status(msg) { $("hs_status").textContent = msg; }
  function progress(i, n) { $("hs_bar").style.width = (n ? (i / n * 100) : 0) + "%"; }

  $("hs_min").onclick = () => {
    const b = $("hs_body");
    b.style.display = b.style.display === "none" ? "block" : "none";
    $("hs_min").textContent = b.style.display === "none" ? "+" : "—";
  };

  /* ---------------- 校准 ---------------- */
  function startCalibrate() {
    S.calibrating = { i: 0, cfg: {} };
    status("校准中：" + STEPS[0].label);
    log("按下 " + STEPS[0].desc);
    document.addEventListener("click", onCalibrateClick, true);
  }

  function onCalibrateClick(ev) {
    if (!S.calibrating) return;
    ev.preventDefault();
    ev.stopPropagation();
    const el = ev.target;
    const step = STEPS[S.calibrating.i];
    const sel = cssPath(el);
    S.calibrating.cfg[step.key] = sel;
    log("已记录 " + step.label + " → " + sel);

    S.calibrating.i++;
    if (S.calibrating.i >= STEPS.length) {
      document.removeEventListener("click", onCalibrateClick, true);
      S.cfg = Object.assign(loadCfg(), S.calibrating.cfg);
      saveCfg(S.cfg);
      status("校准完成，可以开始取数");
      log("校准完成。选择器已保存在本机。");
      S.calibrating = null;
    } else {
      const nxt = STEPS[S.calibrating.i];
      status("校准中：" + nxt.label);
      log("接着按 " + nxt.desc);
    }
  }

  /* ---------------- 执行 ---------------- */
  async function run() {
    const plan = loadPlan();
    if (!plan) { alert("没有读到查询计划。请先在主工具点「导出计划给取数助手」。"); return; }
    if (!S.cfg.year || !S.cfg.codes || !S.cfg.query) {
      alert("还没校准控件。点「校准控件」，依次点年份框、编码框、查询按钮、导出按钮。");
      return;
    }
    S.plan = plan;
    S.items = expandPlan(plan);
    if (S.items.length > MAX_ITEMS) {
      alert("这条计划要跑 " + S.items.length + " 次，超过上限 " + MAX_ITEMS + " 次。请先拆分年份。");
      return;
    }
    S.running = true; S.paused = false; S.idx = 0;
    log("开始：" + S.items.length + " 次查询");
    status("运行中 0/" + S.items.length);

    for (; S.idx < S.items.length; S.idx++) {
      if (!S.running) break;
      while (S.paused && S.running) await sleep(300);
      if (!S.running) break;

      const it = S.items[S.idx];
      status("运行中 " + (S.idx + 1) + "/" + S.items.length + " ｜ " + it.year + " 年");
      progress(S.idx, S.items.length);

      const yEl = q(S.cfg.year), cEl = q(S.cfg.codes);
      if (!yEl || !cEl) { log("找不到年份或编码控件，已暂停。请重新校准。"); S.paused = true; break; }

      if (!setValue(yEl, it.year)) { log("年份控件不接受 " + it.year + "，已暂停。"); S.paused = true; break; }
      await sleep(300);
      if (!setValue(cEl, it.plan.codes.join(","))) { log("编码框填不进去，已暂停。"); S.paused = true; break; }
      await sleep(500);

      const btn = q(S.cfg.query);
      if (!btn) { log("找不到查询按钮，已暂停。"); S.paused = true; break; }
      btn.click();
      log(it.year + " 年：已提交查询");

      await sleep(Math.max(MIN_GAP, 3000));

      const ex = q(S.cfg.export);
      if (ex) { ex.click(); log(it.year + " 年：已点击导出"); }
      else { log(it.year + " 年：没配置导出按钮，跳过（请手动导出）"); }

      await sleep(1200);
    }

    S.running = false;
    if (S.idx >= S.items.length) {
      status("完成 " + S.items.length + "/" + S.items.length);
      progress(S.items.length, S.items.length);
      log("全部完成。文件在浏览器下载目录，用主工具生成的合并脚本拼接即可。");
    } else {
      status("已停止于 " + (S.idx + 1) + "/" + S.items.length);
    }
  }

  /* ---------------- 事件 ---------------- */
  $("hs_cal").onclick = () => { if (S.running) return alert("先停止当前任务"); startCalibrate(); };
  $("hs_start").onclick = () => { if (S.running) return; run(); };
  $("hs_pause").onclick = () => {
    if (!S.running) return;
    S.paused = !S.paused;
    status(S.paused ? "已暂停" : "继续运行");
    log(S.paused ? "已暂停" : "已继续");
  };
  $("hs_stop").onclick = () => { S.running = false; S.paused = false; status("已停止"); log("已停止"); };
  $("hs_plan").onclick = () => {
    const p = loadPlan();
    if (!p) { log("本机没有计划。请在主工具里点「导出计划给取数助手」。"); return; }
    log("计划：" + p.y1 + "–" + p.y2 + "，码 " + p.codes.length + " 个，币制 " + (p.currency || "未指定"));
    status("已读计划：" + (p.y2 - p.y1 + 1) + " 次查询");
  };

  /* ---------------- 启动提示 ---------------- */
  const p0 = loadPlan();
  status(p0 ? "已发现计划（" + (p0.y2 - p0.y1 + 1) + " 次查询），先校准再开始" : "等待计划：先在主工具导出");
})();
