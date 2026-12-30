// HS 口径助手 · Web 版服务端
// 零依赖：只用 Node 内置模块。启动：
//   node webapp/server.mjs            → http://127.0.0.1:8787
//   PORT=9000 node webapp/server.mjs
//
// 联网能力说明（重要）：
//   1) UN Comtrade 公开接口：无需 key，服务端代理（浏览器直连会被 CORS 挡）。
//   2) 海关总署统计站：证书链异常（self signed in chain），服务端只做「可达性探测」，
//      不代取数据——避免代理登录态、也避免被反爬封禁。取数仍走浏览器端助手。

import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import tls from "node:tls";
import { SOURCES, recommend, runSource } from "./sources.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const PORT = Number(process.env.PORT || 8787);
const HOST = process.env.HOST || "127.0.0.1";

/* ---------------- 鉴权与限流配置 ----------------
 * ACCESS_CODES 为空 = 开放模式（仅本机开发用）
 * 多个邀请码用逗号分隔：ACCESS_CODES=tea2024,friend-a
 */
const ACCESS_CODES = (process.env.ACCESS_CODES || "").split(",").map(x => x.trim()).filter(Boolean);
const ACCESS_CODES_FILE = process.env.ACCESS_CODES_FILE || "";
const ALLOW_OPEN = process.env.ALLOW_OPEN === "1";

/* 一人一码 + 有效期：[{"code":"tea2024","name":"张三","expires":"2026-12-31"}] */
function loadCodeFile(file) {
  if (!file) return [];
  try {
    const arr = JSON.parse(fs.readFileSync(file, "utf8"));
    return (Array.isArray(arr) ? arr : []).filter(x => x && x.code);
  } catch (e) {
    console.error(`[auth] 读取 ${file} 失败：${e.message}`);
    return [];
  }
}
let CODE_TABLE = loadCodeFile(ACCESS_CODES_FILE);
const hasAuth = () => ACCESS_CODES.length > 0 || CODE_TABLE.length > 0;
function codeValid(c) {
  if (!c) return false;
  if (ACCESS_CODES.includes(c)) return true;
  const row = CODE_TABLE.find(x => x.code === c);
  if (!row) return false;
  if (row.expires) {
    const today = new Date().toISOString().slice(0, 10);
    if (row.expires < today) return false;   // 过期
  }
  return true;
}
const TRUST_PROXY = process.env.TRUST_PROXY === "1";
const RL_API = Number(process.env.RL_API_PER_MIN || 60);      // 普通 API：每分钟
const RL_XCHECK = Number(process.env.RL_XCHECK_PER_MIN || 10); // 联网校验：每分钟（上游有限流）

const UPSTREAM = new Map();   // ip -> 已发出的上游请求数
function countUpstream(ip) { UPSTREAM.set(ip, (UPSTREAM.get(ip) || 0) + 1); }

const RL = new Map();
let rlSweep = 0;
function hitLimit(key, limit, windowMs = 60_000) {
  const now = Date.now();
  let r = RL.get(key);
  if (!r || now > r.reset) { r = { n: 0, reset: now + windowMs }; RL.set(key, r); }
  r.n++;
  if (++rlSweep % 2000 === 0) {
    for (const [k, v] of RL) if (now > v.reset) RL.delete(k);
  }
  if (r.n > limit) return { ok: false, retryAfter: Math.max(1, Math.ceil((r.reset - now) / 1000)) };
  return { ok: true, remaining: limit - r.n };
}

function clientIp(req) {
  if (TRUST_PROXY) {
    const xf = String(req.headers["x-forwarded-for"] || "").split(",")[0].trim();
    if (xf) return xf;
  }
  return req.socket.remoteAddress || "unknown";
}

function getCode(req, u) {
  return String(req.headers["x-access-code"] || u.searchParams.get("code") || "").trim();
}
// 优先用「未截断」的目录（由 data/full_index/full_index.txt 重建）；
// 退化到 codebook_full 时注意：那份的品名在 14 字左右被截断过。
const CATALOG_CANDIDATES = [
  process.env.CATALOG,
  path.join(ROOT, "data/catalog_2024.json"),
  path.join(ROOT, "data/codebook_full/codebook_2024.json")
].filter(Boolean);
const CATALOG_PATH = CATALOG_CANDIDATES.find(f => fs.existsSync(f));
const PUBLIC_DIR = path.join(__dirname, "public");

/* ---------------- 码表加载 ---------------- */
let CODES = [];          // [{code,name,unit}]
let BY_PREFIX = new Map(); // 4位目 -> [codes]
function loadCatalog() {
  const t0 = Date.now();
  if (!CATALOG_PATH) { console.error("找不到目录文件，请用 CATALOG 指定"); process.exit(1); }
  const raw = JSON.parse(fs.readFileSync(CATALOG_PATH, "utf8"));
  console.log(`[catalog] 使用 ${path.relative(ROOT, CATALOG_PATH)}`);
  CODES = (raw.codes || []).map(c => ({
    code: String(c.code), name: c.name || "", unit: c.unit || "", qty: c.qty || "", sub: c.sub || ""
  }));
  BY_PREFIX = new Map();
  CODES.forEach(c => {
    const p = c.code.slice(0, 4);
    if (!BY_PREFIX.has(p)) BY_PREFIX.set(p, []);
    BY_PREFIX.get(p).push(c);
  });
  console.log(`[catalog] ${CODES.length} 码 / ${BY_PREFIX.size} 目，用时 ${Date.now() - t0}ms`);
}
loadCatalog();

/* ---------------- 多版本目录（按年份） ----------------
 * 约定：data/catalog_<年>.json。没有该年就用默认目录，并在响应里说明。
 */
const CATALOG_DIR = path.dirname(CATALOG_PATH);
const DEFAULT_YEAR = (() => {
  const m = String(CATALOG_PATH).match(/catalog_(\d{4})/);
  return m ? m[1] : String(new Date().getFullYear());
})();
const YEAR_CACHE = new Map();

function availableYears() {
  const out = [];
  try {
    for (const f of fs.readdirSync(CATALOG_DIR)) {
      const m = f.match(/^catalog_(\d{4})\.json$/);
      if (m) out.push(m[1]);
    }
  } catch (e) {}
  if (!out.includes(DEFAULT_YEAR)) out.push(DEFAULT_YEAR);
  return [...new Set(out)].sort();
}

function pickCatalog(year) {
  const y = String(year || "").slice(0, 4);
  if (!y || y === DEFAULT_YEAR) return { LIST: CODES, IDX: BY_PREFIX, year: DEFAULT_YEAR, exact: true };
  const f = path.join(CATALOG_DIR, `catalog_${y}.json`);
  if (!fs.existsSync(f)) {
    YEAR_CACHE.delete(y);   // 文件被删 → 清缓存，避免继续命中旧内容
    return { LIST: CODES, IDX: BY_PREFIX, year: DEFAULT_YEAR, exact: false, requested: y };
  }
  const mt = fs.statSync(f).mtimeMs;
  const hit = YEAR_CACHE.get(y);
  if (hit && hit.mtimeMs === mt) return { ...hit, exact: true };
  const raw = JSON.parse(fs.readFileSync(f, "utf8"));
  const list = (raw.codes || []).map(c => ({ code: String(c.code), name: c.name || "", unit: c.unit || "", qty: c.qty || "", sub: c.sub || "" }));
  const idx = new Map();
  list.forEach(c => { const p = c.code.slice(0, 4); if (!idx.has(p)) idx.set(p, []); idx.get(p).push(c); });
  const rec = { LIST: list, IDX: idx, mtimeMs: mt };
  YEAR_CACHE.set(y, rec);
  return { ...rec, year: y, exact: true };
}

/* ---------------- 简易缓存 ---------------- */
const CACHE = new Map();
const TTL = 10 * 60 * 1000;
function cached(key, fn) {
  const hit = CACHE.get(key);
  if (hit && Date.now() - hit.t < TTL) return Promise.resolve(hit.v);
  return fn().then(v => { CACHE.set(key, { t: Date.now(), v }); return v; });
}

/* ---------------- 工具 ---------------- */
const norm = s => String(s || "").replace(/[\s\u3000（）()【】\[\]「」"'“”‘’、,，。.]/g, "");
const SEC_HEADERS = {
  "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer",
  "x-frame-options": "SAMEORIGIN"
};
const json = (res, code, obj, extra) => {
  const body = JSON.stringify(obj);
  res.writeHead(code, {
    "content-type": "application/json; charset=utf-8",
    "access-control-allow-origin": "*",
    "cache-control": "no-store",
    ...SEC_HEADERS,
    ...(extra || {})
  });
  res.end(body);
};

/* ---------------- 同义词（口语 → 目录写法） ---------------- */
const SYNONYMS = [
  ["光伏板", "光电池"], ["光伏组件", "光电池"], ["光伏电池", "光电池"],
  ["太阳能电池", "光电池"], ["太阳能板", "光电池"], ["光伏", "光电池"],
  ["锂电", "锂离子"], ["锂电池", "锂离子"], ["储能电池", "锂离子"], ["动力电池", "锂离子"],
  ["棉花", "未梳的棉花"], ["汽车零件", "8708"], ["汽配", "8708"], ["汽车零部件", "8708"],
  ["芯片", "集成电路"], ["手机", "智能手机"], ["空调", "空气调节器"],
  ["无人机", "无人驾驶航空器"], ["化肥", "肥料"], ["铜材", "铜"], ["铝材", "铝"]
].sort((a, b) => b[0].length - a[0].length);

function applySynonym(q) {
  for (const [from, to] of SYNONYMS) {
    const f = norm(from);
    if (f && q.includes(f) && norm(to) !== f) return { from, to, q2: q.split(f).join(norm(to)) };
  }
  return null;
}

/* ---------------- 口语别名（与离线原型 ALIAS_HEAD 同一张表） ----------------
 * 用户嘴上说的是「茶叶」「咖啡豆」，目录写的是「每件净重不超过3千克的茉莉花茶」。
 * 别名直接指到 4 位目，再把该目下全部 8 位码展开出来 —— 比双字打分的近似命中可靠。 */
const ALIAS_HEAD = {
  "茶叶": "0902", "茶": "0902", "绿茶": "0902", "红茶": "0902", "花茶": "0902",
  "乌龙茶": "0902", "乌龙": "0902", "龙井": "0902", "碧螺春": "0902", "铁观音": "0902",
  "大红袍": "0902", "茉莉花茶": "0902", "普洱茶": "0902",
  "咖啡": "0901", "咖啡豆": "0901",
  "运动鞋": "6404", "运动鞋靴": "6404",
  "汽车零件": "8708", "汽车配件": "8708",
  "黄金": "7108", "金子": "7108",
  "光伏": "8501", "光电池": "8541", "太阳能电池": "8541",
  "沙发": "9401", "瓷砖": "6907", "橙子": "0805", "食糖": "1701", "白糖": "1701",
  "麻绳": "5607", "涤纶": "5402", "毛衣": "6110", "针织衫": "6110", "牛仔裤": "6203",
  "泳衣": "6112", "珠宝": "7113", "首饰": "7113", "U盘": "8523", "u盘": "8523",
  "钉子": "7317", "挖掘机": "8429", "牙签": "4421", "胶水": "3506", "头盔": "6506",
  "护目镜": "9004", "手机": "8517", "笔记本电脑": "8471", "空调": "8415",
  "冰箱": "8418", "洗衣机": "8450", "锂电池": "8507", "蓄电池": "8507",
  "方便面": "1902", "面条": "1902", "快熟面": "1902", "意面": "1902"
};

/* 6 位子目名索引：code.slice(0,6) → 子目名（来自 catalog 的 sub 字段） */
const SUB6_CACHE = new WeakMap();
function sub6Of(LIST) {
  let m = SUB6_CACHE.get(LIST);
  if (m) return m;
  m = new Map();
  for (const c of LIST) { const k = c.code.slice(0, 6); if (c.sub && !m.has(k)) m.set(k, c.sub); }
  SUB6_CACHE.set(LIST, m);
  return m;
}

/* ---------------- 码族搜索 ---------------- */
function searchIn(qRaw, noSyn, LIST, IDX) {
  const q = norm(qRaw);
  if (!q) return { hits: [], note: "请输入品名或编码" };

  if (!/^\d+$/.test(q) && !noSyn) {
    const syn = applySynonym(q);
    if (syn) {
      const r = searchIn(syn.q2, true, LIST, IDX);
      if (r.hits.length) {
        r.note = `已把「${syn.from}」按目录写法「${syn.to}」检索。` + (r.note || "");
        r.mode = "synonym";
        return r;
      }
    }
  }

  // 口语别名：精确等于 → 直接指到 4 位目，展开该目全部 8 位码
  if (Object.prototype.hasOwnProperty.call(ALIAS_HEAD, q)) {
    const head = ALIAS_HEAD[q];
    const h = IDX.get(head);
    if (h && h.length) {
      return { hits: h, mode: "alias",
        note: `按口语词「${q}」→ ${head} 目，已展开该目全部 ${h.length} 个 8 位码（目录里没有「${q}」这两个字，是对到手写别名表）。` };
    }
  }

  // 纯数字：2/4/6/8 位
  if (/^\d{2,8}$/.test(q)) {
    if (q.length === 8) {
      const hit = LIST.find(c => c.code === q);
      return hit ? { hits: [hit], note: "" } : { hits: [], note: "目录里没有这个 8 位码" };
    }
    const pre = q.length === 2 ? q : q.slice(0, 4);
    let hits;
    if (q.length === 2) hits = LIST.filter(c => c.code.startsWith(q));
    else if (q.length === 4) hits = IDX.get(q) || [];
    else hits = LIST.filter(c => c.code.startsWith(q));
    return { hits, note: hits.length ? "" : "该范围内没有码" };
  }

  // 品名：逐字包含 → 双字近似
  const exact = LIST.filter(c => c.name.includes(q));
  if (exact.length) return { hits: exact, note: "", mode: "name" };

  // 6 位子目名包含 → 展开该子目下全部 8 位码
  const S6 = sub6Of(LIST);
  const subHit = [];
  for (const [s6, sn] of S6) if (sn.includes(q)) subHit.push(s6);
  if (subHit.length) {
    const set = new Set(subHit);
    const rows = LIST.filter(c => set.has(c.code.slice(0, 6)));
    if (rows.length) return { hits: rows, mode: "sub6",
      note: `按 6 位子目名「${S6.get(subHit[0])}」匹配，已展开该子目下全部 ${rows.length} 个 8 位码。` };
  }

  // 长句（>8 字）：句内完整包含某个子目名 / 品名时才命中，取最长的那个，其余描述不参与
  if (q.length > 8) {
    let bestSub = "", bestCode = "";
    for (const [s6, sn] of S6) {
      const n = norm(sn);
      if (n.length >= 4 && q.includes(n) && n.length > bestSub.length) { bestSub = n; bestCode = s6; }
    }
    if (bestSub) {
      const rows = LIST.filter(c => c.code.slice(0, 6) === bestCode);
      if (rows.length) return { hits: rows, mode: "sub6",
        note: `长句里只认出了子目「${bestSub}」，已展开到该子目下全部 ${rows.length} 个 8 位码；其余描述未参与匹配。` };
    }
    let bestName = "";
    for (const c of LIST) {
      const n = norm(c.name);
      if (n.length >= 4 && q.includes(n) && n.length > bestName.length) bestName = n;
    }
    if (bestName) {
      const rows = LIST.filter(c => norm(c.name) === bestName);
      if (rows.length) return { hits: rows, mode: "name",
        note: `长句里只认出了品名「${bestName}」，其余描述未参与匹配。` };
    }
    return { hits: [], mode: "miss", note: "这句话里没认出目录中的品名或子目名，建议转人工（不猜）" };
  }

  const bgs = [];
  for (let i = 0; i + 2 <= q.length; i++) bgs.push(q.slice(i, i + 2));
  const scored = [];
  LIST.forEach(c => {
    let sc = 0;
    bgs.forEach(b => { if (c.name.includes(b)) sc++; });
    if (sc > 0) scored.push({ c, sc });
  });
  if (!scored.length) return { hits: [], note: "未命中，建议转人工（不猜）" };
  scored.sort((a, b) => b.sc - a.sc);
  return { hits: scored.slice(0, 30).map(x => x.c), note: "以下为近似候选，请逐条核对", mode: "fuzzy" };
}

function searchCodes(qRaw, noSyn) { return searchIn(qRaw, noSyn, CODES, BY_PREFIX); }

/* ---------------- 查询计划 ---------------- */
function buildPlan(p) {
  const codes = String(p.codes || "").split(/[,，\s]+/).filter(Boolean);
  const y1 = Number(p.y1), y2 = Number(p.y2);
  const groups = String(p.groups || "").split(/[,，\s]+/).filter(Boolean);
  if (!codes.length) throw new Error("缺少 codes");
  if (!(y1 >= 2000 && y2 >= y1)) throw new Error("年份不合法");
  if (groups.length + 1 > 5) throw new Error(`分组 ${groups.length + 1} 个，超过平台上限 5`);
  if (codes.length > 500) throw new Error(`8 位码 ${codes.length} 个，超过单次 500，请拆批`);

  const plans = [];
  for (let y = y1; y <= y2; y++) {
    plans.push({
      idx: plans.length + 1,
      year: y, startMonth: 1, endMonth: 12,
      currencyType: p.currency === "rmb" ? "rmb" : "usd",
      codeLength: 8,
      codes,
      groups,
      partner: p.partner || "",
      byMonth: p.byMonth === "1" || p.byMonth === "true",
      batch: 1, batches: 1
    });
  }
  return plans;
}

function paramString(x) {
  const a = [
    "year=" + x.year, "startMonth=" + x.startMonth, "endMonth=" + x.endMonth,
    "currencyType=" + x.currencyType, "codeLength=" + x.codeLength,
    "outerField1=CODE_TS", "selectTableState=2"
  ];
  if (x.partner) a.push("partner=" + x.partner);
  x.groups.forEach((g, i) => a.push("outerField" + (i + 2) + "=" + g));
  a.push("outerValue1=" + encodeURIComponent((x.codes || []).join(",")));
  return a.join("&");
}

/* ---------------- 国际口径参考表（HS2/4/6 英文名 + 标准单位） ----------------
 * 来源：UN Comtrade 参考文件，首次约 2MB，落盘缓存后不再重复拉。
 */
const REF_URL = "https://comtradeapi.un.org/files/v1/app/reference/HS.json";
const REF_CACHE_FILE = path.join(ROOT, "data", "hs_reference.json");
let REF = null;

async function getReference() {
  if (REF) return REF;
  let raw = null;
  if (fs.existsSync(REF_CACHE_FILE)) {
    try { raw = JSON.parse(fs.readFileSync(REF_CACHE_FILE, "utf8")); } catch (e) { raw = null; }
  }
  if (!raw) {
    const r = await fetch(REF_URL, { headers: { accept: "application/json" } });
    if (!r.ok) throw new Error("参考表拉取失败 HTTP " + r.status);
    raw = await r.json();
    try { fs.writeFileSync(REF_CACHE_FILE, JSON.stringify(raw)); } catch (e) {}
  }
  const map = new Map();
  (raw.results || []).forEach(x => {
    if (!x.id) return;
    map.set(String(x.id), {
      id: String(x.id),
      text: String(x.text || "").replace(/^\d+\s*-\s*/, ""),
      parent: String(x.parent || ""),
      level: Number(x.aggrLevel || String(x.id).length),
      unit: x.standardUnitAbbr && x.standardUnitAbbr !== "n/a" ? x.standardUnitAbbr : ""
    });
  });
  REF = map;
  console.log(`[reference] ${map.size} 条国际口径`);
  return REF;
}

function refChain(map, code) {
  const out = [];
  let cur = code;
  for (let i = 0; i < 4 && cur; i++) {
    const n = map.get(cur);
    if (!n) break;
    out.unshift(n);
    cur = n.parent && n.parent !== "#" ? n.parent : "";
  }
  return out;
}

/* ---------------- 联网：UN Comtrade ---------------- */
async function comtrade(hs, year, reporter = "156", flow = "X") {
  const url = "https://comtradeapi.un.org/public/v1/preview/C/A/HS" +
    `?reporterCode=${encodeURIComponent(reporter)}&period=${encodeURIComponent(year)}` +
    `&partnerCode=0&cmdCode=${encodeURIComponent(hs)}&flowCode=${encodeURIComponent(flow)}`;
  const r = await fetch(url, { headers: { "accept": "application/json" } });
  if (!r.ok) throw new Error("Comtrade HTTP " + r.status);
  const d = await r.json();
  const row = (d.data || [])[0];
  if (!row) return { found: false, note: "Comtrade 没有这个组合的数据（可能是该年无贸易或编码不在其版本内）" };
  return {
    found: true,
    source: "UN Comtrade public API",
    url,
    fetchedAt: new Date().toISOString(),
    reporterCode: row.reporterCode,
    partnerCode: row.partnerCode,
    cmdCode: row.cmdCode,
    year: row.refYear,
    flow: row.flowCode,
    valueUSD: row.primaryValue,
    netWeightKg: row.netWgt,
    unitPriceUSDPerKg: (row.netWgt > 0 ? row.primaryValue / row.netWgt : null)
  };
}

/* ---------------- 联网：海关站可达性探测 ---------------- */
function probeCustoms() {
  return new Promise(resolve => {
    const started = Date.now();
    const req = httpsRequest("stats.customs.gov.cn", "/", res => {
      res.resume();
      resolve({ reachable: true, status: res.statusCode, ms: Date.now() - started });
    }, err => resolve({ reachable: false, error: String(err.code || err.message), ms: Date.now() - started }));
    req.setTimeout(8000, () => { req.destroy(); resolve({ reachable: false, error: "timeout" }); });
  });
}
import https from "node:https";
function httpsRequest(host, pathname, onRes, onErr) {
  const req = https.request({
    host, path: pathname, method: "GET", timeout: 8000,
    // 官方站证书链异常（self signed in chain）。这里只做「能否连上」的探测，
    // 不传输任何数据，因此放宽校验；取数仍由用户浏览器完成。
    rejectUnauthorized: false
  }, onRes);
  req.on("error", onErr);
  req.end();
  return req;
}

/* ---------------- 路由 ---------------- */
const server = http.createServer(async (req, res) => {
  const u = new URL(req.url, "http://x");
  const p = u.pathname;

  try {
    // ---- 静态资源不需要码（页面要能打开，再让用户输入）----
    const isApi = p.startsWith("/api/");

    // ---- 鉴权：除 /api/health 外的 API 都要邀请码 ----
    if (isApi && p !== "/api/health" && hasAuth()) {   // 注意：用 hasAuth()，否则只配文件时校验会被跳过
      const code = getCode(req, u);
      if (!codeValid(code)) {
        return json(res, 401, {
          ok: false, error: "unauthorized",
          hint: "需要邀请码。在页面顶部输入，或在请求头加 X-Access-Code。"
        });
      }
    }

    // ---- 限流 ----
    if (isApi) {
      const ip = clientIp(req);
      const isX = p === "/api/xcheck";
      const r = hitLimit((isX ? "x:" : "a:") + ip, isX ? RL_XCHECK : RL_API);
      if (!r.ok) {
        return json(res, 429, { ok: false, error: "rate_limited", retryAfter: r.retryAfter },
          { "retry-after": String(r.retryAfter) });
      }
    }

    if (p === "/api/health") {
      return json(res, 200, {
        ok: true, codes: CODES.length, books: BY_PREFIX.size,
        uptime: Math.round(process.uptime()) + "s",
        version: "web-0.2",
        authRequired: hasAuth(),
        authMode: hasAuth() ? (CODE_TABLE.length ? "codes-file" : "shared") : "open",
        rl: { api: RL_API + "/min", xcheck: RL_XCHECK + "/min" }
      });
    }

    if (p === "/api/auth") {
      return json(res, 200, { ok: true, authRequired: hasAuth(),
        authMode: hasAuth() ? (CODE_TABLE.length ? "codes-file" : "shared") : "open" });
    }

    if (p === "/api/codes") {
      const cat = pickCatalog(u.searchParams.get("year"));
      const { hits, note, mode } = searchIn(u.searchParams.get("q") || "", false, cat.LIST, cat.IDX);
      const extra = cat.exact ? "" : `（你要的是 ${cat.requested} 年版，但本地只有 ${cat.year} 年版，已用后者）`;
      return json(res, 200, {
        ok: true, count: hits.length, mode: mode || "code",
        catalogYear: cat.year, note: (note || "") + extra, hits: hits.slice(0, 60)
      });
    }

    if (p === "/api/catalogs") {
      return json(res, 200, { ok: true, years: availableYears(), default: DEFAULT_YEAR,
        note: "把 catalog_<年>.json 放进 data/ 即自动生效" });
    }

    if (p === "/api/plan") {
      const q = Object.fromEntries(u.searchParams.entries());
      const plans = buildPlan(q);
      return json(res, 200, {
        ok: true, total: plans.length,
        plans: plans.map(x => ({ ...x, params: paramString(x) }))
      });
    }

    if (p === "/api/usage") {
      const ip = clientIp(req);
      return json(res, 200, {
        ok: true,
        upstreamCalls: UPSTREAM.get(ip) || 0,
        limits: { api: RL_API + "/min", xcheck: RL_XCHECK + "/min" },
        note: "每次点击数据源查询发出 1 次上游请求；命中缓存不发出"
      });
    }

    if (p === "/api/sources") {
      const r = recommend(u.searchParams.get("need"));
      return json(res, 200, { ok: true, ...r });
    }

    if (p === "/api/source/query") {
      const id = u.searchParams.get("id") || "";
      if (!SOURCES.some(x => x.id === id)) return json(res, 400, { ok: false, error: "未知数据源" });
      const ctx = Object.fromEntries(u.searchParams.entries());
      const key = "src:" + id + ":" + JSON.stringify(ctx);
      const prev = CACHE.get(key);
      const hit = !!(prev && Date.now() - prev.t < TTL);
      if (!hit) countUpstream(clientIp(req));
      const v = await cached(key, () => runSource(id, ctx));
      const ip = clientIp(req);
      return json(res, 200, { ...v, cached: hit, upstreamCalls: UPSTREAM.get(ip) || 0 });
    }

    if (p === "/api/hs6") {
      const map = await getReference();
      const code = (u.searchParams.get("code") || "").replace(/\D/g, "");
      const from = (u.searchParams.get("from") || "").replace(/\D/g, "");
      const q = (u.searchParams.get("q") || "").trim();

      if (code || from) {
        const hs6 = code ? code.slice(0, 6) : from.slice(0, 6);
        const node = map.get(hs6);
        return json(res, 200, {
          ok: true, hs6, found: !!node,
          nameEN: node ? node.text : "",
          unit: node ? node.unit : "",
          chain: refChain(map, hs6).map(x => ({ code: x.id, name: x.text })),
          note: node ? "" : "国际口径里没有这个 6 位码"
        });
      }

      if (q) {
        const esc = q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        const wordRe = new RegExp("\\b" + esc + "\\b", "i");   // 先按整词
        const loose = q.toLowerCase();
        const strong = [], weak = [];
        for (const n of map.values()) {
          if (n.level !== 6) continue;
          if (wordRe.test(n.text)) strong.push({ code: n.id, name: n.text, unit: n.unit });
          else if (n.text.toLowerCase().includes(loose)) weak.push({ code: n.id, name: n.text, unit: n.unit });
          if (strong.length >= 30) break;
        }
        const hit = strong.length ? strong : weak.slice(0, 30);
        return json(res, 200, {
          ok: true, count: hit.length, hits: hit, mode: strong.length ? "word" : "loose",
          note: hit.length ? "" : "英文品名里没有匹配，换个说法试试"
        });
      }
      return json(res, 400, { ok: false, error: "缺少 code / from / q" });
    }

    if (p === "/api/xcheck") {
      let hs = (u.searchParams.get("hs") || "").replace(/\D/g, "");
      const year = u.searchParams.get("year") || "2023";
      const reporter = u.searchParams.get("reporter") || "156";
      if (!hs) return json(res, 400, { ok: false, error: "缺少 hs" });
      let note = "";
      if (hs.length > 6) {          // Comtrade 公开接口到 HS6
        note = `已按 HS6「${hs.slice(0, 6)}」查询（Comtrade 公开接口只到 6 位，8 位码需自行归并到 6 位）。`;
        hs = hs.slice(0, 6);
      }
      const key = `ct:${reporter}:${hs}:${year}`;
      const v = await cached(key, () => comtrade(hs, year, reporter));
      return json(res, 200, { ok: true, hsQueried: hs, ...v, note: note || v.note || "" });
    }

    if (p === "/api/customs-probe") {
      const key = "probe:customs";
      const v = await cached(key, probeCustoms);
      return json(res, 200, { ok: true, ...v });
    }

    // 三个页面互通的入口（原型与工作台在仓库根目录，不在 public 里）
    const APP_PAGES = {
      "/prototype": path.join(ROOT, "HS出口数据口径助手_MVP原型_v0.1.html"),
      "/workbench": path.join(ROOT, "HS口径助手_分析工作台_v0.3.html")
    };
    if (APP_PAGES[p]) {
      if (!fs.existsSync(APP_PAGES[p])) return json(res, 404, { ok: false, error: "页面不存在" });
      res.writeHead(200, { "content-type": "text/html; charset=utf-8", ...SEC_HEADERS });
      return fs.createReadStream(APP_PAGES[p]).pipe(res);
    }

    // 静态文件
    let file = p === "/" ? "/index.html" : p;
    const full = path.join(PUBLIC_DIR, path.normalize(file).replace(/^(\.\.[/\\])+/, ""));
    if (!full.startsWith(PUBLIC_DIR) || !fs.existsSync(full)) {
      res.writeHead(404, { "content-type": "text/plain; charset=utf-8" });
      return res.end("404");
    }
    const ext = path.extname(full).toLowerCase();
    const type = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                   ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8" }[ext]
              || "application/octet-stream";
    res.writeHead(200, { "content-type": type });
    fs.createReadStream(full).pipe(res);
  } catch (e) {
    json(res, 500, { ok: false, error: String(e.message || e) });
  }
});

/* ---------------- 启动前安全检查 ---------------- */
(function guard() {
  const isLoopback = ["127.0.0.1", "localhost", "::1"].includes(HOST);
  if (!isLoopback && !hasAuth() && !ALLOW_OPEN) {
    console.error("\n  ✗ 拒绝启动：你正在对外监听（HOST=" + HOST + "），但没有设置邀请码。");
    console.error("    请设置 ACCESS_CODES=xxx 或 ACCESS_CODES_FILE=codes.json");
    console.error("    确实要开放（不建议）：ALLOW_OPEN=1\n");
    process.exit(1);
  }
  if (!isLoopback && TRUST_PROXY !== true && process.env.TRUST_PROXY !== "1") {
    console.warn("  ⚠ 对外监听但未开 TRUST_PROXY=1：限流会按反代 IP 计，一个人就能打满全站。");
  }
  if (!isLoopback && ACCESS_CODES.length) {
    console.warn("  ⚠ 你用的是共享邀请码，无法单独封禁某个人；人多建议改用 ACCESS_CODES_FILE。");
  }
  if (ACCESS_CODES_FILE && !CODE_TABLE.length) {
    console.error("  ✗ ACCESS_CODES_FILE 指向的文件读不出有效邀请码，已退出。");
    process.exit(1);
  }
})();

server.listen(PORT, HOST, () => {
  console.log(`\n  HS 口径助手 · Web 版  →  http://${HOST}:${PORT}\n`);
});
