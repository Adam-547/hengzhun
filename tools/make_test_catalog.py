#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成「测试用历史目录」（DEMO，仅供验证跨年版逻辑，不可用于任何结论）

为什么需要它：跨年目录切换能力必须可复现，不能依赖某次手工造的临时文件。

用法：
  python3 tools/make_test_catalog.py --year 2020
  python3 tools/make_test_catalog.py --year 2020 --from data/catalog_2024.json --out data/catalog_2020.json

生成内容：以 2024 版为底，做两处可验证的差异——
  1) 删除 09021011（2024 才有的茉莉花茶线）
  2) 增加 09021010（虚构的「2020 版口径」，仅测试用）
并写入 "demo": true 与 source.tier="DEMO 测试数据"
"""
import argparse, json, sys, os

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", default="data/catalog_2024.json")
    ap.add_argument("--year", default="2020")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    if not os.path.exists(a.src):
        sys.exit(f"找不到 {a.src}")
    d = json.load(open(a.src, encoding="utf-8"))
    codes = [c for c in d["codes"] if c["code"] != "09021011"]
    codes.append({"code": "09021010", "name": "花茶（DEMO：2020 版口径）",
                  "unit": "千克", "qty": "第一数量"})
    out = a.out or f"data/catalog_{a.year}.json"
    json.dump({
        "year": int(a.year),
        "demo": True,
        "source": {"tier": "DEMO 测试数据", "note": "仅供验证跨年版切换，禁止用于结论"},
        "count": len(codes),
        "codes": codes
    }, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"已生成 {out}：{len(codes)} 条（DEMO，含 09021010，已去 09021011）")

if __name__ == "__main__":
    main()
