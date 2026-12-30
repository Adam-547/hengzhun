#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
按 scope 分算的盲测报告器
用法：python3 scope_report.py --eval <评测集> --pred <预测>
输出：总体 / in_scope / boundary 三个通过率，以及失败按 scope 分类
"""
import json, argparse, os, sys
from collections import defaultdict

FIELDS = ["status", "codes", "params", "judge", "checks", "clarify", "refuse"]


def norm_bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() in ("true", "1", "yes")
    return bool(v)


def cmp_field(field, exp, pred):
    if field == "codes":
        a, b = sorted(exp or []), sorted((pred or {}).get("codes") or [])
        return a == b, f"期望 {a} / 实得 {b}"
    if field == "params":
        bad = []
        for k, v in (exp or {}).items():
            got = ((pred or {}).get("params") or {}).get(k)
            if k == "groups":
                if sorted(v or []) != sorted(got or []):
                    bad.append(f"groups 期望 {v} 实得 {got}")
            elif isinstance(v, bool):
                if norm_bool(v) != norm_bool(got):
                    bad.append(f"{k} 期望 {v} 实得 {got}")
            elif v != got:
                bad.append(f"{k} 期望 {v} 实得 {got}")
        return not bad, "；".join(bad) if bad else "全对"
    if field == "checks":
        a, b = sorted(exp or []), sorted((pred or {}).get("checks") or [])
        return a == b, f"期望 {a} / 实得 {b}"
    if field in ("clarify", "refuse"):
        e, g = norm_bool(exp), norm_bool((pred or {}).get(field))
        return e == g, f"期望 {e} / 实得 {g}"
    g = (pred or {}).get(field)
    return exp == g, f"期望 {exp} / 实得 {g}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", required=True)
    ap.add_argument("--pred", required=True)
    a = ap.parse_args()

    ev = json.load(open(a.eval, encoding="utf-8"))
    preds = {p["id"]: p.get("pred", {}) for p in json.load(open(a.pred, encoding="utf-8"))}

    stat = defaultdict(lambda: [0, 0])   # scope -> [pass, total]
    cat = defaultdict(lambda: [0, 0])
    fails = []

    for it in ev["items"]:
        scope = it.get("scope", "in_scope")
        stat[scope][1] += 1
        cat[it["category"]][1] += 1
        pred = preds.get(it["id"])
        if pred is None:
            fails.append((it["id"], scope, it["category"], it["input"], "缺预测"))
            continue
        ok_all, msgs = True, []
        for f in FIELDS:
            if f not in it.get("expected", {}):
                continue
            ok, msg = cmp_field(f, it["expected"][f], pred)
            if not ok:
                ok_all = False
                msgs.append(f"[{f}] {msg}")
        if ok_all:
            stat[scope][0] += 1
            cat[it["category"]][0] += 1
        else:
            fails.append((it["id"], scope, it["category"], it["input"], "；".join(msgs)))

    tot_p = sum(v[0] for v in stat.values())
    tot_t = sum(v[1] for v in stat.values())

    print("=" * 60)
    print(f" 盲测报告（{os.path.basename(a.eval)}，{tot_t} 条）")
    print("=" * 60)
    print(f"\n  总体通过：{tot_p}/{tot_t} = {tot_p/tot_t*100:.1f}%")
    print("\n  — 按 scope —")
    for sc in ("in_scope", "boundary"):
        if sc in stat:
            p, t = stat[sc]
            print(f"    {sc:<10} {p:>3}/{t:<3} {p/t*100:5.1f}%")
    print("\n  — 按分项 —")
    for c in sorted(cat):
        p, t = cat[c]
        print(f"    {c:<14} {p:>3}/{t:<3} {p/t*100:5.1f}%")

    if fails:
        print(f"\n  — 失败明细（{len(fails)} 条）—")
        for fid, sc, c, inp, msg in fails:
            print(f"    {fid} [{sc}/{c}] {inp[:38]}")
            print(f"        {msg[:120]}")
    else:
        print("\n  全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
