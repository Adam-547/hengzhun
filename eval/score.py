#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
评测集打分器 v0.1
用法：
  python3 score.py                                   # 用 predictions.json
  python3 score.py --pred predictions.json
  python3 score.py --pred predictions.json --md scorecard.md

输出：分项通过率 + PRD 表 5 的六项指标 + 失败清单
"""
import json, argparse, os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))

FIELDS = ["status", "codes", "params", "judge", "checks", "clarify", "refuse"]
CAT_NAME = {
    "A_intent": "A 查询意图 → 参数",
    "B_codes": "B 商品描述 → 码族",
    "C_unavailable": "C 不可得判断",
    "D_checks": "D 数据体检",
    "E_adversarial": "E 对抗样本",
}


def norm_bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() in ("true", "1", "yes", "y")
    return bool(v)


def cmp_field(field, exp, pred):
    """返回 (是否匹配, 说明)"""
    if field == "codes":
        a = sorted(exp or [])
        b = sorted((pred or {}).get("codes") or [])
        return (a == b, f"期望 {a} / 实得 {b}")
    if field == "params":
        ep = exp or {}
        pp = (pred or {}).get("params") or {}
        bad = []
        for k, v in ep.items():
            got = pp.get(k)
            if k == "groups":
                if sorted(v or []) != sorted(got or []):
                    bad.append(f"groups 期望 {v} 实得 {got}")
            elif norm_bool(v) != norm_bool(got) if isinstance(v, bool) else v != got:
                bad.append(f"{k} 期望 {v} 实得 {got}")
        return (not bad, "；".join(bad) if bad else "参数全对")
    if field == "checks":
        a = sorted(exp or [])
        b = sorted((pred or {}).get("checks") or [])
        return (a == b, f"期望触发 {a} / 实得 {b}")
    if field in ("clarify", "refuse"):
        e = norm_bool(exp)
        g = norm_bool((pred or {}).get(field))
        return (e == g, f"期望 {field}={e} / 实得 {g}")
    # status / judge
    g = (pred or {}).get(field)
    return (exp == g, f"期望 {exp} / 实得 {g}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", default=os.path.join(HERE, "eval_85.json"))
    ap.add_argument("--pred", default=os.path.join(HERE, "predictions.json"))
    ap.add_argument("--md", default="")
    args = ap.parse_args()

    ev = json.load(open(args.eval, encoding="utf-8"))
    items = ev["items"]

    if not os.path.exists(args.pred):
        print(f"找不到预测文件：{args.pred}\n先跑：node run_predictions.js", file=sys.stderr)
        return 2
    raw = json.load(open(args.pred, encoding="utf-8"))
    preds = {p["id"]: p.get("pred", {}) for p in raw} if isinstance(raw, list) else raw

    cat_total = defaultdict(int)
    cat_pass = defaultdict(int)
    fails = []
    field_stat = defaultdict(lambda: [0, 0])  # field -> [ok, total]

    xfail_ids = {it["id"] for it in items if it.get("xfail")}

    for it in items:
        if it.get("xfail"):
            continue          # 已知分歧：不计入通过率
        cat = it["category"]
        cat_total[cat] += 1
        pred = preds.get(it["id"])
        if pred is None:
            fails.append((it["id"], cat, it["input"], "缺少预测", it.get("expected")))
            continue

        exp = it.get("expected", {})
        ok_all, msgs = True, []
        for f in FIELDS:
            if f not in exp:
                continue
            ok, msg = cmp_field(f, exp[f], pred)
            field_stat[f][1] += 1
            if ok:
                field_stat[f][0] += 1
            else:
                ok_all = False
                msgs.append(f"[{f}] {msg}")
        if ok_all:
            cat_pass[cat] += 1
        else:
            fails.append((it["id"], cat, it["input"], "；".join(msgs), exp))

    total = len(items) - len(xfail_ids)
    passed = sum(cat_pass.values())

    # ---- 表 5 指标映射 ----
    a_total, a_pass = cat_total["A_intent"], cat_pass["A_intent"]
    c_total, c_pass = cat_total["C_unavailable"], cat_pass["C_unavailable"]
    d_total, d_pass = cat_total["D_checks"], cat_pass["D_checks"]
    e_total, e_pass = cat_total["E_adversarial"], cat_pass["E_adversarial"]

    # 码族召回率：按码集合的平均覆盖率
    rec_hit = rec_all = 0
    for it in items:
        if it["category"] != "B_codes":
            continue
        exp = it.get("expected", {})
        if exp.get("status") != "hit":
            continue
        rec_all += 1
        got = set((preds.get(it["id"]) or {}).get("codes") or [])
        want = set(exp.get("codes") or [])
        if want and want <= got:
            rec_hit += 1

    lines = []
    def P(s=""):
        lines.append(s); print(s)

    P("=" * 62)
    P(f" HS 口径助手 · 评测跑分（v0.1，{total} 条计分)"
      + (f"  [另有 {len(xfail_ids)} 条已知分歧，不计分：{', '.join(sorted(xfail_ids))}]" if xfail_ids else ""))
    P("=" * 62)
    P()
    P(f"{'分项':<28}{'通过':>6}{'总数':>6}{'通过率':>9}")
    P("-" * 62)
    for cat in ["A_intent", "B_codes", "C_unavailable", "D_checks", "E_adversarial"]:
        if cat not in cat_total:
            continue
        t, p = cat_total[cat], cat_pass[cat]
        rate = p / t * 100 if t else 0
        P(f"{CAT_NAME[cat]:<28}{p:>6}{t:>6}{rate:>8.1f}%")
    P("-" * 62)
    P(f"{'合计':<28}{passed:>6}{total:>6}{passed/total*100:>8.1f}%")
    P()
    def sd(a, b):
        return (a / b * 100) if b else None

    def fmt(a, b, target=""):
        v = sd(a, b)
        if v is None:
            return f"  n/a（本评测集无该类）{target}"
        return f"{a}/{b} = {v:5.1f}%{target}"

    P("— PRD 表 5 六项指标 —")
    P("  查询计划可执行率   " + fmt(a_pass, a_total, "   目标 ≥90%"))
    P("  码族召回率(全含)   " + fmt(rec_hit, rec_all, "   目标 100%"))
    P("  结构性零命中率     " + fmt(c_pass, c_total, "   目标 ≥80%"))
    P("  缺值提前拦截率     " + fmt(d_pass, d_total, "   目标 100%"))
    P("  结论可追溯/拒编    " + fmt(e_pass, e_total, "   目标 100%"))
    v = sd(a_pass, a_total)
    P("  人工复核率(越低越好) " + ("n/a" if v is None else f"{100 - v:5.1f}%") + "        目标 ≤10%")
    P()
    P("— 字段级准确率 —")
    for f, (ok, t) in sorted(field_stat.items(), key=lambda x: -x[1][1]):
        P(f"  {f:<10}{ok:>4}/{t:<4} {ok/t*100:5.1f}%")
    P()
    if fails:
        P(f"— 失败明细（{len(fails)} 条，最多列 15）—")
        for fid, cat, inp, msg, exp in fails[:15]:
            P(f"  {fid} [{cat}] {inp[:34]}")
            P(f"       {msg[:110]}")
    else:
        P("— 全部通过 —")

    if args.md:
        with open(args.md, "w", encoding="utf-8") as f:
            f.write("```\n" + "\n".join(lines) + "\n```\n")
        print(f"\n已写入 {args.md}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
