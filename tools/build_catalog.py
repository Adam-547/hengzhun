#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从 full_index.txt 重建 catalog_<year>.json（这样仓库里不用提交 2MB 的码表）

full_index.txt 每行格式：编码|品名|计量单位|补充说明
用法：
  python3 tools/build_catalog.py                       # 默认读 data/full_index/full_index.txt，年 2024
  python3 tools/build_catalog.py --input x.txt --year 2020
"""
import argparse, json, re, sys, os

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="data/full_index/full_index.txt")
    ap.add_argument("--year", default="2024")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    if not os.path.exists(a.input):
        sys.exit(f"找不到 {a.input}（这是从官方目录整理出的文本，不入库）")

    rows, bad = [], 0
    with open(a.input, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            p = line.split("|")
            code = p[0].strip()
            if not re.fullmatch(r"\d{8}", code):
                bad += 1
                continue
            rows.append({
                "code": code,
                "name": p[1].strip() if len(p) > 1 else "",
                "unit": p[2].strip() if len(p) > 2 else "",
                "qty": "第一数量",
                "sub": p[3].strip() if len(p) > 3 else ""   # 6 位子目名（来自 full_index 第 4 列）
            })

    out = a.out or f"data/catalog_{a.year}.json"
    json.dump({
        "year": int(a.year),
        "source": {"tier": "官方目录原文（full_index 汇总）", "note": "由 full_index.txt 重建，品名未截断；sub=6 位子目名"},
        "count": len(rows),
        "codes": rows
    }, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"写出 {out}：{len(rows)} 条" + (f"（跳过 {bad} 行格式不符）" if bad else ""))

if __name__ == "__main__":
    main()
