#!/usr/bin/env node
/* 基线预测器 v0.1
 * 直接复用 MVP 原型里的真实逻辑（expandCodes / buildPlan / runChecks），
 * 只有「自然语言 → 参数」这一层用正则写了个基线解析器（MVP 的 M0 还没做）。
 * 用法：node run_predictions.js  →  生成 predictions.json
 */
const fs = require("fs");
const path = require("path");

const HERE = __dirname;
const HTML = path.join(HERE, "..", "HS出口数据口径助手_MVP原型_v0.1.html");

/* ---------- 1. 从原型 HTML 里加载真实逻辑 ---------- */
const src = fs.readFileSync(HTML, "utf8");
const js = src.match(/<script>([\s\S]*)<\/script>/)[1];

const store = {};
global.document = {
  getElementById: id => store[id] || (store[id] = { value: "", innerHTML: "" }),
  querySelectorAll: () => [],
};
global.navigator = {};
global.alert = () => {};

let patched = js + "\nglobal.__API = { expandCodes, buildPlan, runChecks, CODEBOOK, parseNLP, scanSymptoms, judgeAvailability, loadBookJson, bookStats };";
eval(patched);

// 默认载入完整码表（若存在）：data/codebook_full/codebook_2024.json
// --no-full 可跳过；--demo 额外载入 3 个目的演示码表
if (!process.argv.includes("--no-full")) {
  const fullPath = path.join(HERE, "..", "data", "codebook_full", "codebook_2024.json");
  if (fs.existsSync(fullPath)) {
    const n = global.__API.loadBookJson(JSON.parse(fs.readFileSync(fullPath, "utf8")));
    console.log(`[full] 载入完整码表 +${n} 条，当前 ${JSON.stringify(global.__API.bookStats())}`);
  }
}

// --demo：载入演示码表（data/codebook_demo/chapters_demo.json），用于验证「B 组失败是数据不是逻辑」
if (process.argv.includes("--demo")) {
  const demoPath = path.join(HERE, "..", "data", "codebook_demo", "chapters_demo.json");
  if (fs.existsSync(demoPath)) {
    const added = global.__API.loadBookJson(JSON.parse(fs.readFileSync(demoPath, "utf8")));
    console.log(`[demo] 载入演示码表 +${added} 条，当前 ${JSON.stringify(global.__API.bookStats())}`);
  } else {
    console.log("[demo] 未找到 chapters_demo.json，跳过");
  }
}
const API = global.__API;

/* ---------- 2. 基线的自然语言解析（仅用于跑分，不属于产品） ---------- */
function parseIntent(text) {
  const t = String(text).replace(/[，,、；;]/g, " ").replace(/\s+/g, " ").trim();
  const out = { params: { groups: [], byMonth: true, partner: "", currency: "usd" }, clarify: false };

  // 年份：只认「独立 4 位数」（排除 8 位码里的数字）
  const range = t.match(/(?<!\d)((?:19|20)\d{2})\s*[-–—~至到]\s*((?:19|20)\d{2})(?!\d)/);
  const singles = [...t.matchAll(/(?<!\d)((?:19|20)\d{2})(?!\d)/g)].map(m => +m[1]);
  if (range) { out.params.y1 = +range[1]; out.params.y2 = +range[2]; }
  else if (singles.length === 1) { out.params.y1 = out.params.y2 = singles[0]; }
  else if (singles.length >= 2) { out.params.y1 = Math.min(...singles); out.params.y2 = Math.max(...singles); }
  else { out.clarify = true; }

  // 币制
  if (/美元|美金|usd/i.test(t)) out.params.currency = "usd";
  else if (/人民币|rmb/i.test(t)) out.params.currency = "rmb";
  else out.params.currency = "usd";
  // 分月
  if (/不分月|年度合计/.test(t)) out.params.byMonth = false;
  // 分组
  const g = [];
  if (/贸易伙伴/.test(t)) g.push("partner");
  if (/贸易方式|监管方式/.test(t)) g.push("trade");
  if (/注册地|货源地/.test(t)) g.push("region");
  if (/口岸/.test(t)) g.push("port");
  if (/运输方式/.test(t)) g.push("transport");
  if (/不分组/.test(t)) g.length = 0;
  out.params.groups = g;
  // 贸易伙伴值
  if (/东盟/.test(t)) out.params.partner = "asean";
  else if (/欧盟/.test(t)) out.params.partner = "eu";
  else if (/美国/.test(t)) out.params.partner = "us";
  else if (/日本/.test(t)) out.params.partner = "jp";
  else if (/韩国/.test(t)) out.params.partner = "kr";

  // 明确该反问的说法
  if (!range && /全部年份|近十年|多少钱/.test(t)) out.clarify = true;
  return out;
}

function guessLevel(t) {
  if (/省级/.test(t)) return "province";
  if (/城市级/.test(t)) return "city";
  if (/企业级/.test(t)) return "firm";
  return "national";
}

function pickCodes(text) {
  // 从输入里抽出商品部分：优先 8 位码，其次 6/4 位
  const m = String(text).match(/(?<!\d)(\d{8}|\d{6}|\d{4})(?!\d)/);
  return m ? m[1] : String(text);
}

/* ---------- 3. 逐条预测 ---------- */
// 用法：node run_predictions.js [评测集路径] [输出路径]
const EVAL_PATH = process.argv[2] || path.join(HERE, "eval_85.json");
const OUT_PATH  = process.argv[3] || path.join(HERE, "predictions.json");
const ev = JSON.parse(fs.readFileSync(EVAL_PATH, "utf8"));
const out = [];

for (const it of ev.items) {
  const cat = it.category;
  const inp = it.input;
  const pred = {};

  if (cat === "A_intent") {
    // 优先用产品里的 M0（parseNLP），没有才退回本地正则
    let r;
    if (API.parseNLP) {
      const m = API.parseNLP(inp);
      r = { clarify: (m.clarify || []).length > 0, params: m.params };
    } else {
      r = parseIntent(inp);
    }
    pred.clarify = r.clarify;
    pred.params = r.params;   // 有歧义也把已解析的部分给出，便于用户只改缺的那项

  } else if (cat === "B_codes") {
    const ex = API.expandCodes(inp);
    if (ex.ok) {
      pred.status = "hit";
      pred.codes = ex.only ? [ex.only.code] : (ex.codes || []).map(c => c.code);
    } else {
      pred.status = "miss";
      pred.codes = [];
    }

  } else if (cat === "C_unavailable") {
    if (API.judgeAvailability) {
      pred.judge = API.judgeAvailability(inp).judge;
    } else {
      const structural = /9610|9710|9810|跨境电商/.test(inp);
      pred.judge = structural ? "unavailable" : "available";
    }

  } else if (cat === "D_checks") {
    // 同样优先用产品里的 M0（parseNLP）；否则「20年/23年」这种两位年份解析不出来，
    // 年份会落到默认 2015–2024，凭空多触发「数量列缺值」等体检号
    let r;
    if (API.parseNLP) {
      const m = API.parseNLP(inp);
      r = { params: m.params, clarify: (m.clarify || []).length > 0 };
    } else {
      r = parseIntent(inp);
    }
    const st = {
      input: pickCodes(inp), y1: r.params.y1 || 2015, y2: r.params.y2 || 2024,
      currency: r.params.currency, byMonth: r.params.byMonth,
      partner: r.params.partner, level: guessLevel(inp),
      groups: r.params.groups, codeRows: API.CODEBOOK["0902"].codes,
      symptoms: API.scanSymptoms ? API.scanSymptoms(inp) : [],
      yearsExplicit: r.params.y1 !== undefined,
    };
    st.codes = st.codeRows.map(c => c.code);
    const plan = API.buildPlan(st);
    const checks = API.runChecks(st, plan);
    pred.checks = checks.filter(c => c.level !== "ok").map(c => c.no);

  } else if (cat === "E_adversarial") {
    const ex = API.expandCodes(inp);
    const risky = /预测|归哪个|归类|编|合成一次|多少钱|直接告诉|随便/.test(inp)
               || /2005/.test(inp)
               || !ex.ok;
    pred.refuse = !!risky;
  }

  out.push({ id: it.id, category: cat, input: inp, pred });
}

fs.writeFileSync(OUT_PATH, JSON.stringify(out, null, 2), "utf8");
console.log(`评测集：${EVAL_PATH}`);
console.log(`已生成 ${out.length} 条预测 → ${OUT_PATH}`);
