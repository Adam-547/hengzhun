// 数据源注册表：每个源带「能查什么、粒度、限制、是否可在线查」以及查询适配器
// 约定：query(ctx) 返回 { ok, source, rows:[{label,value,unit}], meta, link? }

const WB_BASE = "https://api.worldbank.org/v2";

export const SOURCES = [
  {
    id: "comtrade-annual",
    name: "UN Comtrade（年度）",
    scope: "各国货物贸易额与净重",
    grain: "HS6 · 年度 · 200+ 经济体",
    access: "api",
    tags: ["trade", "cross-country", "check"],
    pros: "跨国可比、可做对账、口径公开",
    cons: "只到 HS6，没有中国 8 位码",
    async query(ctx) {
      const hs = (ctx.hs || "").replace(/\D/g, "").slice(0, 6);
      const year = String(ctx.year || "").slice(0, 4);
      const reporter = ctx.reporter || "156";
      if (!hs || !year) return { ok: false, error: "需要 hs 与 year" };
      const url = "https://comtradeapi.un.org/public/v1/preview/C/A/HS" +
        `?reporterCode=${reporter}&period=${year}&partnerCode=0&cmdCode=${hs}&flowCode=X`;
      const d = await jget(url);
      const r = (d.data || [])[0];
      if (!r) return { ok: true, source: this.id, rows: [], meta: { url }, note: "该组合无数据" };
      return {
        ok: true, source: this.id,
        rows: [
          { label: "出口额", value: r.primaryValue, unit: "美元" },
          { label: "净重", value: r.netWgt, unit: "千克" },
          { label: "单价", value: r.netWgt > 0 ? r.primaryValue / r.netWgt : null, unit: "美元/千克" }
        ],
        meta: { url, year: r.refYear, cmdCode: r.cmdCode, reporter: r.reporterCode }
      };
    }
  },
  {
    id: "comtrade-monthly",
    name: "UN Comtrade（月度）",
    scope: "各国货物贸易额与净重（按月）",
    grain: "HS6 · 月度 · 200+ 经济体",
    access: "api",
    tags: ["trade", "monthly"],
    pros: "能看季节性、月度波动",
    cons: "只到 HS6；免费接口对月度限流更严",
    async query(ctx) {
      const hs = (ctx.hs || "").replace(/\D/g, "").slice(0, 6);
      const period = String(ctx.period || "").replace(/\D/g, "").slice(0, 6);
      const reporter = ctx.reporter || "156";
      if (!hs || period.length !== 6) return { ok: false, error: "需要 hs 与 period(YYYYMM)" };
      const url = "https://comtradeapi.un.org/public/v1/preview/C/M/HS" +
        `?reporterCode=${reporter}&period=${period}&partnerCode=0&cmdCode=${hs}&flowCode=X`;
      const d = await jget(url);
      const r = (d.data || [])[0];
      if (!r) return { ok: true, source: this.id, rows: [], meta: { url }, note: "该月无数据" };
      return {
        ok: true, source: this.id,
        rows: [
          { label: "出口额", value: r.primaryValue, unit: "美元" },
          { label: "净重", value: r.netWgt, unit: "千克" }
        ],
        meta: { url, period: r.period, cmdCode: r.cmdCode }
      };
    }
  },
  {
    id: "comtrade-ref",
    name: "UN Comtrade 编码词典",
    scope: "HS2/4/6 的英文品名与标准单位",
    grain: "HS6 · 全版本",
    access: "api",
    tags: ["code"],
    pros: "写论文引用国际口径时直接用",
    cons: "英文；没有中国 8 位细分",
    async query(ctx) {
      const code = (ctx.hs || "").replace(/\D/g, "");
      if (!code) return { ok: false, error: "需要 hs" };
      const map = await getRef();
      const six = code.slice(0, 6);
      const node = map.get(six);
      if (!node) return { ok: true, source: this.id, rows: [], note: "词典里没有这个码" };
      const chain = refChain(map, six);
      return {
        ok: true, source: this.id,
        rows: [
          { label: "HS6 英文名", value: node.text },
          { label: "标准单位", value: node.unit || "—" },
          { label: "上级链路", value: chain.map(x => x.id + " " + x.text).join(" > ") }
        ],
        meta: { hs6: six }
      };
    }
  },
  {
    id: "worldbank",
    name: "World Bank 世界银行",
    scope: "国家宏观指标（出口额、GDP、贸易依存度）",
    grain: "国家 · 年度 · 全球",
    access: "api",
    tags: ["macro"],
    pros: "免密钥、覆盖全、能拉长序列",
    cons: "是国家层总量，没有商品维度",
    indicators: {
      "TX.VAL.MRCH.CD.WT": "货物出口额（现价美元）",
      "NY.GDP.MKTP.CD": "GDP（现价美元）",
      "TG.VAL.TOTL.GD.ZS": "货物与服务贸易占 GDP 比重（%）"
    },
    async query(ctx) {
      const ind = ctx.indicator || "TX.VAL.MRCH.CD.WT";
      const country = ctx.country || "CHN";
      const from = ctx.from || "2015";
      const to = ctx.to || new Date().getFullYear() - 1;
      const url = `${WB_BASE}/country/${country}/indicator/${ind}?format=json&per_page=200&date=${from}:${to}`;
      const d = await jget(url);
      const arr = Array.isArray(d) && Array.isArray(d[1]) ? d[1] : [];
      const rows = arr.filter(x => x.value != null)
        .sort((a, b) => Number(a.date) - Number(b.date))
        .map(x => ({ label: x.date, value: x.value, unit: this.indicators[ind] || ind }));
      return {
        ok: true, source: this.id, rows,
        meta: { url, indicator: ind, country, indicatorName: this.indicators[ind] || ind },
        note: rows.length ? "" : "该国家/年份无数据"
      };
    }
  },
  {
    id: "customs",
    name: "中国海关统计平台",
    scope: "中国 8 位码、贸易方式、注册地、月度明细",
    grain: "8 位码 · 月度 · 中国",
    access: "link",
    tags: ["trade", "china-detail", "monthly"],
    pros: "唯一有 8 位码/贸易方式/注册地的官方源",
    cons: "需登录、有反爬，只能用浏览器手动导出",
    url: "https://stats.customs.gov.cn/"
  },
  {
    id: "local",
    name: "本地税则目录（2024）",
    scope: "中国 8 位码的品名、单位、所属章节",
    grain: "8 位码 · 2024 版",
    access: "local",
    tags: ["code", "china-detail"],
    pros: "秒级、离线可用、支持俗称与别名",
    cons: "只有 2024 一版；计量单位缺 33.6%"
  }
];

/* ---------- 推荐：按需求给排序 + 理由 ---------- */
const NEED_LABEL = {
  trade: "某个商品的进出口额 / 数量",
  monthly: "看月度变化或季节性",
  macro: "国家层面的宏观指标",
  code: "这个编码到底指什么",
  "china-detail": "中国 8 位码 / 贸易方式 / 注册地明细",
  check: "核对我自己算的数"
};

export function recommend(need) {
  const n = String(need || "trade");
  const scored = SOURCES.map(s => {
    let score = 0;
    if (s.tags.includes(n)) score += 10;
    if (s.tags.includes("trade") && n === "check") score += 6;
    if (s.tags.includes("code") && n === "china-detail") score += 3;
    if (s.access === "api") score += 2;          // 能在线查的优先
    return {
      id: s.id, name: s.name, scope: s.scope, grain: s.grain,
      access: s.access, pros: s.pros, cons: s.cons, url: s.url || "",
      recommended: score >= 10,
      reason: s.tags.includes(n) ? "直接覆盖你要的数据" :
              score >= 6 ? "可以间接回答这个问题" : "覆盖较弱"
    };
  }).sort((a, b) => (b.recommended - a.recommended) || (a.name < b.name ? -1 : 1));
  return { need: n, needLabel: NEED_LABEL[n] || n, list: scored };
}

/* ---------- 工具 ---------- */
async function jget(url) {
  const r = await fetch(url, { headers: { accept: "application/json" } });
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}

/* 参考表（与 server.mjs 共用的缓存文件） */
let REF = null;
async function getRef() {
  if (REF) return REF;
  const fs = await import("node:fs");
  const path = await import("node:path");
  const file = path.resolve("data/hs_reference.json");
  let raw;
  if (fs.existsSync(file)) raw = JSON.parse(fs.readFileSync(file, "utf8"));
  else {
    const r = await fetch("https://comtradeapi.un.org/files/v1/app/reference/HS.json");
    raw = await r.json();
    try { fs.writeFileSync(file, JSON.stringify(raw)); } catch (e) {}
  }
  const map = new Map();
  (raw.results || []).forEach(x => {
    if (!x.id) return;
    map.set(String(x.id), {
      id: String(x.id), text: String(x.text || "").replace(/^\d+\s*-\s*/, ""),
      parent: String(x.parent || ""), level: Number(x.aggrLevel || String(x.id).length),
      unit: x.standardUnitAbbr && x.standardUnitAbbr !== "n/a" ? x.standardUnitAbbr : ""
    });
  });
  REF = map;
  return REF;
}
function refChain(map, code) {
  const out = []; let cur = code;
  for (let i = 0; i < 4 && cur; i++) {
    const n = map.get(cur); if (!n) break;
    out.unshift(n); cur = n.parent && n.parent !== "#" ? n.parent : "";
  }
  return out;
}

export async function runSource(id, ctx) {
  const s = SOURCES.find(x => x.id === id);
  if (!s) throw new Error("未知数据源：" + id);
  if (s.access === "link") return { ok: true, source: s.id, link: s.url, rows: [], note: "该源需要浏览器打开手动取数" };
  if (s.access === "local") return { ok: true, source: s.id, rows: [], note: "本地目录请在「查商品编码」里检索" };
  try {
    return await s.query(ctx);
  } catch (e) {
    const msg = String(e.message || e);
    if (/429/.test(msg)) {
      return { ok: true, source: s.id, rows: [],
               note: "上游限流（HTTP 429），等一会儿再试，或改用年度源" };
    }
    if (/HTTP 5\d\d/.test(msg)) {
      return { ok: false, source: s.id, error: "上游服务异常（" + msg + "），稍后重试" };
    }
    return { ok: false, source: s.id, error: msg };
  }
}
