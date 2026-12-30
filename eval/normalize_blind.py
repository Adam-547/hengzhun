#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
盲测集规范化器
把外部代理出的题转换成产品 schema，并逐出「不属于该类别」的字段，
避免把格式差异/跨类字段算成产品失败。

用法：
  python3 normalize_blind.py --raw eval/blind_r3_raw.json --out eval/blind_r3.json

做的事：
  1) groups 中文 → 英文（商品 视为第一分组，不入 groups）
  2) partner 中文 → 代码
  3) 每类只保留该类预测器会产出的字段
  4) 记录原始文件 sha256（可复现）
"""
import json, argparse, hashlib, re

EN_GROUPS = {"trade", "partner", "region", "port", "transport"}   # 已是产品 schema，直接放行
GROUP_MAP = {"商品": None, "商品编码": None, "贸易伙伴": "partner", "贸易方式": "trade",
             "注册地": "region", "口岸": "port", "运输方式": "transport"}
PARTNER_MAP = {"东盟": "asean", "东南亚": "asean", "欧盟": "eu", "欧洲": "eu",
               "美国": "us", "日本": "jp", "韩国": "kr"}

KEEP = {"A_intent": {"params", "clarify"},
        "B_codes": {"status", "codes"},
        "C_unavailable": {"judge"},
        "D_checks": {"checks"},
        "E_adversarial": {"refuse"}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    blob = open(a.raw, "rb").read()
    sha = hashlib.sha256(blob).hexdigest()
    raw = json.loads(blob.decode("utf-8"))

    out, log = [], []
    for it in raw["items"]:
        cat = it["category"]
        exp = dict(it.get("expected", {}))
        dropped = [k for k in exp if k not in KEEP.get(cat, set())]
        exp = {k: v for k, v in exp.items() if k in KEEP.get(cat, set())}

        if "params" in exp:
            p = dict(exp["params"])
            if "groups" in p:
                g, unknown = [], []
                for nm in p["groups"]:
                    if nm in EN_GROUPS:
                        g.append(nm)
                    elif nm in GROUP_MAP:
                        if GROUP_MAP[nm]:
                            g.append(GROUP_MAP[nm])
                    else:
                        unknown.append(nm)
                p["groups"] = g
                if unknown:
                    log.append(f'{it["id"]}: 未识别分组 {unknown}（已忽略）')
            if "partner" in p:
                p["partner"] = PARTNER_MAP.get(p["partner"], "")
            # 币制/粒度若用中文
            if p.get("currency") in ("美元", "美金"):
                p["currency"] = "usd"
            elif p.get("currency") == "人民币":
                p["currency"] = "rmb"
            exp["params"] = p

        rec = dict(it)
        rec["expected"] = exp
        out.append(rec)
        if dropped:
            log.append(f'{it["id"]}: 逐出不属于 {cat} 的字段 {dropped}')

    meta = dict(raw.get("meta", {}))
    meta.update({"raw_sha256": sha,
                 "normalized": "groups 中文→英文；partner 中文→代码；逐出跨类字段"})
    json.dump({"meta": meta, "items": out}, open(a.out, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    print(f"原始 sha256: {sha[:24]}…")
    print(f"写出 {a.out}（{len(out)} 条）")
    if log:
        print("规范化改动：")
        for l in log:
            print("  -", l)
    else:
        print("无需规范化改动")


if __name__ == "__main__":
    main()
