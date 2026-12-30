#!/usr/bin/env node
/* 覆盖验证（v0.1.5）：原型已内置《进出口税则（2024）》全量 8,957 个 8 位码。
 *   1) 不导入任何东西，跨章口语词（咖啡豆 / 5201 / 锂电池）就直接命中；
 *   2) 再导入外部 codebook JSON（4 条）→ 幂等：added=0，目/码数不变，不丢码不覆盖；
 *   3) 原有 0902 口径不受影响（乌龙茶 2 条），且「咖啡」只命中 0901 没串章。
 * 用法： node eval/check_ext.js [ext_codebook.json]
 * 注：v0.1.4 时代的断言（内置 1 目 8 码 → 导入后 4 目 12 码）已作废，勿再拿旧数对照。
 */
const fs = require("fs");
const path = require("path");
const HERE = __dirname;
const HTML = path.join(HERE, "..", "HS出口数据口径助手_MVP原型_v0.1.html");
const EXT = process.argv[2] || path.join(HERE, "..", "data", "codebook_ext", "codebook_2024.json");

const src = fs.readFileSync(HTML, "utf8");
const js = src.match(/<script>([\s\S]*)<\/script>/)[1];
const store = {};
global.document = { getElementById: id => store[id] || (store[id] = { value: "", innerHTML: "" }), querySelectorAll: () => [] };
global.navigator = {};
global.alert = () => {};
eval(js + "\nglobal.__API={expandCodes,loadBookJson,bookStats,CODEBOOK,parseNLP};");
const API = global.__API;

/* 两条真实入口：
   1 商品框直接填词/码  -> expandCodes(raw)
   2 一句话（parseNLP）  -> 抽出 item -> expandCodes(item)  */
const Q = [
  { q: "咖啡豆出口，2024年的", mode: "nlp",
    expect: ["09011100", "09011200", "09012100", "09012200", "09019010", "09019020"] },
  { q: "4位目5201下面都有哪些8位码", mode: "nlp", expect: ["52010000"] },
  { q: "储能柜里那种锂电池，2024年出口", mode: "nlp",
    // v0.1.9 同义词层上线后：口语「锂电池」→ 目录写法「锂离子」，精确到 85076000，
    // 不再退化成整个 8507 目（原期望是 9 条，属于没有同义词时的宽松行为）
    expect: ["85076000"] },
  { q: "锂离子蓄电池", mode: "direct", expect: ["85076000"] },
  { q: "09011100", mode: "direct", expect: ["09011100"] },
];
const codesOf = r => !r.ok ? [] : (r.only ? [r.only.code] : (r.codes || []).map(c => c.code));
const probe = it => it.mode === "nlp"
  ? API.expandCodes(API.parseNLP(it.q).params.item || it.q)
  : API.expandCodes(it.q);

let pass = 0, fail = 0;
const t = (ok, msg) => { if (ok) { pass++; console.log("  [PASS] " + msg); } else { fail++; console.log("  [FAIL] " + msg); } };

console.log("=== 不导入任何码表（内置 2024 税则全量） ===");
let st = API.bookStats();
console.log("  已载入 " + st.books + " 个目 / " + st.codes + " 个码");
t(st.books === 1228 && st.codes === 8957, "内置 1228 个目 / 8957 个码（纯 2024 版税则，已剔除 0902 旧统计口径 2 码）");

for (const it of Q) {
  const r = probe(it);
  const got = codesOf(r).sort().join(",");
  console.log("  「" + it.q + "」-> " + (r.ok ? got : "未命中"));
  t(got === it.expect.slice().sort().join(","),
    "「" + it.q + "」= " + it.expect.join(",") + "（" + it.expect.length + " 条）");
}

console.log("");
console.log("=== 再导入外部码表 JSON（应幂等） ===");
const obj = JSON.parse(fs.readFileSync(EXT, "utf8"));
const added = API.loadBookJson(obj);
st = API.bookStats();
console.log("  外部 JSON " + obj.count + " 条：" + obj.codes.map(c => c.code).join(","));
console.log("  新增 " + added + " 个编码；已载入 " + st.books + " 个目 / " + st.codes + " 个码");
t(added === 0, "导入重复码表 → 新增 0 条（幂等，不覆盖已有 2024 税则码）");
t(st.books === 1228 && st.codes === 8957, "导入后目/码数不变（1228 / 8957），没丢码");

console.log("");
console.log("=== 导入后复算 ===");
for (const it of Q) {
  const r = probe(it);
  const got = codesOf(r).sort().join(",");
  t(got === it.expect.slice().sort().join(","), "「" + it.q + "」结果不变");
}
const teaAfter = codesOf(API.expandCodes("乌龙茶")).slice().sort().join(",");
t(teaAfter === "09023010,09024010", "0902「乌龙茶」仍展开 2 条（09023010/09024010），没被全量目录带偏");
const coffeeOnly = codesOf(API.expandCodes("咖啡"));
t(coffeeOnly.length === 6 && coffeeOnly.every(c => c.indexOf("0901") === 0), "「咖啡」只命中 0901 的 6 码，没串到 0902");

console.log("");
console.log("PASS " + pass + " / FAIL " + fail);
process.exit(fail ? 1 : 0);
