#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把「计量单位」合并进 catalog_2024.json
背景：当前目录有 3,011 条（33.6%）缺计量单位，导致「数量不可加总」体检对它们失效。

用法：
  # 1) 从官方目录/税则导出带单位的表（csv 或 xlsx），至少两列：商品编码、计量单位
  python3 tools/merge_units.py --units 单位表.xlsx --dry-run          # 先看会改多少
  python3 tools/merge_units.py --units 单位表.xlsx                    # 正式写入
  python3 tools/merge_units.py --units 单位表.xlsx --out data/catalog_2024.json.bak  # 改到另一份

  # 2) 单位表列名可自动识别：商品编码/编码/code，计量单位/单位/unit
  # 3) 支持一码多单位（如「千克/个」），原样写入，不做拆分
"""
import argparse, csv, json, os, re, sys
from collections import Counter

ALIAS = {
    "code": ["商品编码", "编码", "8位码", "hs编码", "hscode", "code", "商品编号"],
    "unit": ["计量单位", "单位", "法定单位", "unit", "计量单位（第一）", "第一计量单位"],
    "unit2": ["第二计量单位", "第二单位", "unit2"],
}


def norm(s):
    return re.sub(r"[\s\u3000（）()【】:：]", "", str(s or "")).lower()


def read_table(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".csv", ".txt"):
        for enc in ("utf-8-sig", "utf-8", "gbk"):
            try:
                with open(path, newline="", encoding=enc) as f:
                    rows = list(csv.reader(f))
                return rows[0], rows[1:]
            except UnicodeDecodeError:
                continue
        raise SystemExit("CSV 编码无法识别")
    if ext in (".xlsx", ".xlsm", ".xls"):
        try:
            from openpyxl import load_workbook
        except ImportError:
            raise SystemExit("读 Excel 需要 openpyxl：pip install openpyxl")
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        all_rows = list(ws.iter_rows(values_only=True))
        wb.close()
        if not all_rows:
            raise SystemExit("Excel 是空的")
        head = [str(x) if x is not None else "" for x in all_rows[0]]
        body = [[("" if c is None else c) for c in r] for r in all_rows[1:]]
        return head, body
    raise SystemExit("只支持 csv / xlsx")


def map_cols(headers):
    idx = {}
    for i, h in enumerate(headers):
        idx.setdefault(norm(h), i)
    out = {}
    for k, names in ALIAS.items():
        for nm in names:
            if norm(nm) in idx:
                out[k] = idx[norm(nm)]
                break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--units", required=True, help="带计量单位的 csv/xlsx")
    ap.add_argument("--catalog", default="data/catalog_2024.json", help="目标目录 JSON")
    ap.add_argument("--out", default="", help="输出路径（默认覆盖 catalog）")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if not os.path.exists(a.catalog):
        raise SystemExit(f"找不到目录文件：{a.catalog}")

    head, body = read_table(a.units)
    m = map_cols(head)
    if m.get("code") is None or m.get("unit") is None:
        raise SystemExit(f"单位表里找不到「商品编码」或「计量单位」列。当前表头：{head}")

    unit_map = {}
    conflicts = []
    for r in body:
        code = str(r[m["code"]] if m["code"] < len(r) else "").strip()
        unit = str(r[m["unit"]] if m["unit"] < len(r) else "").strip()
        unit2 = str(r[m["unit2"]] if m.get("unit2") is not None and m["unit2"] < len(r) else "").strip()
        if not re.fullmatch(r"\d{8}", code):
            continue
        u = unit
        if unit2 and unit2 not in unit:
            u = (unit + "/" + unit2) if unit else unit2
        if not u:
            continue
        if code in unit_map and unit_map[code] != u:
            conflicts.append((code, unit_map[code], u))
            continue
        unit_map[code] = u

    cat = json.load(open(a.catalog, encoding="utf-8"))
    codes = cat.get("codes", [])
    filled, already, still, missing_in_units = 0, 0, 0, 0
    for c in codes:
        code = c.get("code")
        cur = (c.get("unit") or "").strip()
        new = unit_map.get(code)
        if new:
            if cur == new:
                already += 1
            elif not cur:
                c["unit"] = new; filled += 1
            else:
                c["unit"] = new; filled += 1
                conflicts.append((code, cur, new))
        else:
            if cur:
                already += 1
            else:
                still += 1

    extra = set(unit_map) - {c.get("code") for c in codes}

    print("=" * 56)
    print(" 计量单位合并报告" + ("（dry-run，不写文件）" if a.dry_run else ""))
    print("=" * 56)
    print(f"  单位表有效行      {len(unit_map):>6}")
    print(f"  目录总条数        {len(codes):>6}")
    print(f"  本次补齐          {filled:>6}")
    print(f"  原本就有且一致    {already:>6}")
    print(f"  仍缺单位          {still:>6}")
    print(f"  单位表里多出的码  {len(extra):>6}" + (f"（例：{list(extra)[:5]}）" if extra else ""))
    if conflicts:
        print(f"  冲突（原值 → 新值）{len(conflicts):>5} 条，前 5 条：")
        for code, old, new in conflicts[:5]:
            print(f"      {code}: {old or '(空)'} → {new}")
    pct = (len(codes) - still) / len(codes) * 100 if codes else 0
    print(f"\n  合并后单位覆盖率  {pct:.1f}%")

    if a.dry_run:
        print("\n  未写文件。去掉 --dry-run 再跑一次即生效。")
        return 0

    out = a.out or a.catalog
    cat["unit_merged_at"] = __import__("datetime").datetime.now().isoformat(timespec="seconds")
    json.dump(cat, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"\n  已写入 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
