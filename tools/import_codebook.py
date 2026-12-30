#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HS 码表导入器 v0.1
把逐年《海关统计商品目录》的 Excel/CSV 转成「按年份版本化」的 JSON，并输出年度变更报告。

用法：
  python3 import_codebook.py --input ./sample_input --out ../data/codebook
  python3 import_codebook.py --input ./2024.xlsx --out ../data/codebook --year 2024
  python3 import_codebook.py --input ./sample_input --out ../data/codebook --dry-run

输入要求（列名可自动识别中英文/大小写）：
  年份 / 编码 / 品名 / 计量单位 / 数量类型 / 备注 / 来源URL / 来源类型 / 别名
  - 编码：8 位数字（统计用商品编码）
  - 计量单位：千克、个、台、米…（同一编码一年只能有一个主单位）
  - 数量类型：第一数量 / 第二数量 / 留空
  - 来源URL：**必填**，必须是可以点开的 http(s) 链接；整年缺失就拒绝导入
  - 来源类型：官方目录原文 / 官方公告附表 / 第三方转引 / 待核对（不填按「待核对」）
  - 别名：**选填**，多个用「、」或「|」隔开（如「咖啡豆|咖啡」）。目录里写的是
    法定品名（「未焙炒咖啡，未浸除咖啡碱」），用户嘴上说的是「咖啡豆」——别名就是
    把口语词接到法定品名上的桥。别名会同时汇总成「目级别名」（该 4 位目所有别名）。

  为什么强制来源：同一个 8 位码在不同年份可能指不同茶类（09023020 普洱茶已拆成
  09023031/09023039；09021010 花茶已拆成 09021011/09021019）。第三方站点常把
  多年份的码混在一页，没有「目录年份 + 来源 URL」就分不清是哪一年的口径。

输出：
  <out>/codebook_<year>.json   逐年版本（含 source: catalog_year / url / tier）
  <out>/codebook_index.json    索引
  <out>/CHANGELOG.md           相邻年度差异（新增/删除/改名/改单位）
"""
import argparse, csv, json, os, re, sys, hashlib
from datetime import datetime, timezone, timedelta

TZ = timezone(timedelta(hours=8))

ALIAS = {
    "year":  ["年份", "年度", "year", "Year", "YEAR"],
    "code":  ["编码", "商品编码", "8位码", "8位编码", "hs编码", "hscode", "hs_code",
              "code", "Code", "CODE", "商品编号"],
    "name":  ["品名", "商品名称", "名称", "goods", "name", "Name", "description", "商品描述"],
    "unit":  ["计量单位", "单位", "unit", "Unit", "UNIT", "法定单位"],
    "qty":   ["数量类型", "第几数量", "数量", "qty", "quantity", "quantity_type"],
    "note":  ["备注", "说明", "note", "Note", "remark"],
    "src_url":  ["来源URL", "来源链接", "来源", "数据来源", "url", "URL",
                 "source_url", "sourceurl", "链接"],
    "src_type": ["来源类型", "来源等级", "证据类型", "source_type", "srctype"],
    "alias":   ["别名", "俗称", "常用名", "关键词", "alias", "aliases", "keywords"],
}
# 来源类型（证据等级）：前三档是可用的，第四档表示还没核到原文
TIER_OK = {"官方目录原文", "官方公告附表", "第三方转引", "待核对"}
TIER_DEFAULT = "待核对"
UNIT_HINT = {"千克", "公斤", "个", "只", "台", "辆", "米", "平方米", "立方米",
             "吨", "升", "套", "张", "副", "双", "件", "千克/个", "个/千克"}


def now():
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


def norm_header(h):
    return re.sub(r"[\s\u3000（）()【】\[\]:：]", "", str(h or "")).lower()


def map_columns(headers):
    """把表头映射到标准字段；返回 {std: 原始列名 或 None}"""
    idx = {}
    for i, h in enumerate(headers):
        idx.setdefault(norm_header(h), i)
    out = {}
    for std, names in ALIAS.items():
        hit = None
        for nm in names:
            k = norm_header(nm)
            if k in idx:
                hit = idx[k]
                break
        out[std] = hit
    return out


def read_rows(path):
    """返回 (headers, rows) ；支持 .csv/.xlsx/.xls"""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".csv", ".txt"):
        for enc in ("utf-8-sig", "utf-8", "gbk"):
            try:
                with open(path, newline="", encoding=enc) as f:
                    rd = list(csv.reader(f))
                if rd:
                    return rd[0], rd[1:]
            except UnicodeDecodeError:
                continue
        raise RuntimeError(f"CSV 编码无法识别：{path}")
    if ext in (".xlsx", ".xlsm", ".xls"):
        try:
            from openpyxl import load_workbook
        except ImportError:
            raise RuntimeError("读 Excel 需要 openpyxl：pip install openpyxl")
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        rows = [[c for c in r] for r in ws.iter_rows(values_only=True)]
        wb.close()
        if not rows:
            return [], []
        return rows[0], rows[1:]
    raise RuntimeError(f"不支持的文件类型：{ext}")


def clean(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="", help="文件或目录")
    ap.add_argument("--out", default="", help="输出目录")
    ap.add_argument("--year", type=int, default=0, help="单文件时指定年份（优先用表里的年份列）")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--strict", action="store_true", help="有 error 就退出非 0")
    ap.add_argument("--template", default="", help="生成空白模板 CSV 到指定路径后退出")
    ap.add_argument("--chapters", default="", help="只保留指定章，如 09 或 09,10")
    ap.add_argument("--source-url", default="",
                    help="来源 URL（CSV 里没有「来源URL」列时用；必填）")
    ap.add_argument("--source-type", default="",
                    help="来源类型：官方目录原文 / 官方公告附表 / 第三方转引 / 待核对")
    args = ap.parse_args()

    # ---- 生成空白模板 ----
    if args.template:
        with open(args.template, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["年份", "商品编码", "商品名称", "计量单位", "数量类型", "备注",
                        "来源URL", "来源类型", "别名"])
            w.writerow(["2024", "09021010", "示例：花茶（内包装每件净重≤3kg）", "千克", "第一数量", "",
                        "https://example.gov.cn/2024目录.pdf", "官方目录原文", "示例：花茶|香片"])
        print(f"模板已生成：{args.template}")
        print("  注意：来源URL 必填（目录年份取「年份」列）；缺来源的年份会被拒绝导入。")
        print("        别名 选填（多个用「、」或「|」隔开），是把口语词接到法定品名上的桥。")
        return 0

    if not args.input or not args.out:
        print("需要 --input 和 --out（用 --template 时可只给 --template）", file=sys.stderr)
        return 2

    files = []
    if os.path.isdir(args.input):
        for f in sorted(os.listdir(args.input)):
            if os.path.splitext(f)[1].lower() in (".csv", ".txt", ".xlsx", ".xlsm", ".xls"):
                files.append(os.path.join(args.input, f))
    else:
        files = [args.input]
    if not files:
        print("没找到输入文件", file=sys.stderr)
        return 2

    by_year = {}      # year -> {"codes": {...}, "src": [...]}
    errors, warnings = [], []

    for path in files:
        headers, rows = read_rows(path)
        m = map_columns(headers)
        if m["code"] is None or m["name"] is None:
            errors.append(f"{os.path.basename(path)}：找不到「编码」或「品名」列，已跳过")
            continue
        for ln, r in enumerate(rows, start=2):
            def g(k):
                i = m.get(k)
                return clean(r[i]) if (i is not None and i < len(r)) else ""

            code, name = g("code"), g("name")
            if not code and not name:
                continue  # 空行

            y_raw = g("year")
            if y_raw:
                mm = re.search(r"(19|20)\d{2}", y_raw)
                year = int(mm.group(0)) if mm else 0
            else:
                year = args.year
                if not year:
                    mm2 = re.search(r"(19|20)\d{2}", os.path.basename(path))
                    if mm2:
                        year = int(mm2.group(0))
            if not year:
                errors.append(f"{os.path.basename(path)} 第 {ln} 行：缺年份")
                continue
            if not (1992 <= year <= 2100):
                errors.append(f"{os.path.basename(path)} 第 {ln} 行：年份 {year} 非法")
                continue

            if args.chapters:
                chapters = [c.strip().zfill(2) for c in args.chapters.split(",") if c.strip()]
                if code[:2] not in chapters:
                    continue

            if not re.fullmatch(r"\d{8}", code):
                errors.append(f"{os.path.basename(path)} 第 {ln} 行：编码「{code}」不是 8 位数字")
                continue

            unit = g("unit")
            if not unit:
                warnings.append(f"{year} {code}：缺计量单位")
            elif unit not in UNIT_HINT:
                warnings.append(f"{year} {code}：计量单位「{unit}」不在常见集合，请人工确认")

            qty = g("qty")
            if qty and qty not in ("第一数量", "第二数量"):
                warnings.append(f"{year} {code}：数量类型「{qty}」非标准写法")

            y = by_year.setdefault(year, {"codes": {}, "src": set(), "urls": set(), "types": set()})
            y["src"].add(os.path.basename(path))
            src_url = g("src_url") or args.source_url
            src_type = g("src_type") or args.source_type
            if src_url:
                y["urls"].add(src_url)
            if src_type:
                y["types"].add(src_type)
            if code in y["codes"]:
                errors.append(f"{year} 年编码 {code} 重复（{os.path.basename(path)} 第 {ln} 行）")
                continue
            alias_raw = g("alias")
            alias_list = [a.strip() for a in re.split(r"[、|｜/,;/]+", alias_raw) if a.strip()]
            y["codes"][code] = {"code": code, "name": name, "unit": unit, "qty": qty,
                               "note": g("note"), "alias": alias_list}
            for a in alias_list:
                y.setdefault("alias", set()).add(a)

    if not by_year:
        print("没有可导入的数据", file=sys.stderr)
        for e in errors:
            print("  [错误]", e, file=sys.stderr)
        return 2

    # ---- 来源强制校验：每年必须有「目录年份 + 来源 URL」----
    fatal, tier_of, urls_of = [], {}, {}
    for year in sorted(by_year):
        y = by_year[year]
        urls = sorted(u for u in y["urls"] if u and not u.startswith("#"))
        bad = [u for u in urls if not re.match(r"^https?://\S+$", u)]
        if not urls:
            fatal.append(f"{year} 年缺来源 URL：CSV 加「来源URL」列（或加 --source-url）")
            continue
        if bad:
            fatal.append(f"{year} 年来源 URL 不是 http(s) 链接：{bad[0]}")
            continue
        urls_of[year] = urls

        tier = (sorted(y["types"])[0] if y["types"] else TIER_DEFAULT)
        if tier not in TIER_OK:
            warnings.append(f"{year} 年来源类型「{tier}」不在 {sorted(TIER_OK)} 内，已按「{TIER_DEFAULT}」记录")
            tier = TIER_DEFAULT
        elif not y["types"]:
            warnings.append(f"{year} 年未标来源类型，已按「{TIER_DEFAULT}」记录")
        if tier.startswith("官方") and ".gov.cn" not in urls[0]:
            warnings.append(f"{year} 年标为「{tier}」但 URL 域名不含 gov.cn，请复核：{urls[0]}")
        tier_of[year] = tier

        # 防止贴错年份：文件名里的年份要和表内「年份」列一致
        for fn in y["src"]:
            mm = re.search(r"(19|20)\d{2}", fn)
            if mm and int(mm.group(0)) != year:
                warnings.append(f"{fn} 里是 {year} 年的数据，但文件名写着 {mm.group(0)}，请确认没贴错年份")

    if fatal:
        print("导入已中止：来源字段不完整（每一年都必须写清「目录年份 + 来源 URL」）", file=sys.stderr)
        for f in fatal:
            print("  [来源缺失]", f, file=sys.stderr)
        print("  填法：CSV 增加「来源URL」列，或命令行加 --source-url https://...", file=sys.stderr)
        return 1

    # ---- 写文件 ----
    os.makedirs(args.out, exist_ok=True)
    index = {"generated_at": now(), "years": [], "files": {}, "total_codes": 0}
    written = []
    for year in sorted(by_year):
        codes = [by_year[year]["codes"][c] for c in sorted(by_year[year]["codes"])]
        payload = {
            "year": year,
            "source": {
                "catalog_year": year,          # 这是哪一年的目录口径
                "url": urls_of[year][0],
                "urls": urls_of[year],
                "tier": tier_of[year],
                "recorded_at": now(),
            },
            "source_files": sorted(by_year[year]["src"]),
            "imported_at": now(),
            "alias": sorted(by_year[year].get("alias", set())),   # 目级别名（该年所有编码的别名并集）
            "count": len(codes),
            "sha256": hashlib.sha256(
                json.dumps(codes, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16],
            "codes": codes,
        }
        fn = f"codebook_{year}.json"
        if not args.dry_run:
            with open(os.path.join(args.out, fn), "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        written.append((year, len(codes), fn))
        index["years"].append(year)
        index["files"][str(year)] = fn
        index.setdefault("sources", {})[str(year)] = {
            "catalog_year": year, "url": urls_of[year][0], "tier": tier_of[year]}
        index["total_codes"] += len(codes)

    # ---- 年度变更 ----
    yl = sorted(by_year)
    lines = [f"# 码表变更报告", "", f"生成时间：{now()}", "",
             "## 来源（目录年份 + 来源 URL）", ""]
    for y in sorted(by_year):
        lines.append(f"- {y}：{tier_of[y]} — {urls_of[y][0]}")
    lines.append("")
    lines.append("> 同一个 8 位码在不同年份可能指不同茶类；引用前先看这一段的年份与来源。")
    lines.append("")
    if len(yl) < 2:
        lines.append("只有 1 个年份，无相邻年度差异可比较。")
    for a, b in zip(yl, yl[1:]):
        A, B = by_year[a]["codes"], by_year[b]["codes"]
        added = sorted(set(B) - set(A))
        removed = sorted(set(A) - set(B))
        renamed = [c for c in sorted(set(A) & set(B)) if A[c]["name"] != B[c]["name"]]
        reunitted = [c for c in sorted(set(A) & set(B)) if A[c]["unit"] != B[c]["unit"]]
        lines += [f"## {a} → {b}", ""]
        lines.append(f"- 新增 {len(added)} 个" + (f"：{', '.join(added[:20])}" if added else ""))
        lines.append(f"- 删除 {len(removed)} 个" + (f"：{', '.join(removed[:20])}" if removed else ""))
        lines.append(f"- 改名 {len(renamed)} 个")
        for c in renamed[:20]:
            lines.append(f"    - `{c}`：{A[c]['name']} → **{B[c]['name']}**")
        lines.append(f"- 改计量单位 {len(reunitted)} 个")
        for c in reunitted[:20]:
            lines.append(f"    - `{c}`：{A[c]['unit']} → **{B[c]['unit']}**")
        lines.append("")
        if added or removed or renamed or reunitted:
            lines.append("> 提示：跨年比对前必须先看这张表——码变了，数量不一定能直接相加。")
            lines.append("")

    if not args.dry_run:
        with open(os.path.join(args.out, "codebook_index.json"), "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=2)
        with open(os.path.join(args.out, "CHANGELOG.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    # ---- 控制台摘要 ----
    print("=" * 58)
    print(" HS 码表导入报告" + ("（dry-run，未写文件）" if args.dry_run else ""))
    print("=" * 58)
    for year, n, fn in written:
        print(f"  {year}   {n:>5} 个编码   → {fn}")
        print(f"         来源：{tier_of[year]} ｜ {urls_of[year][0]}")
    print(f"  合计   {index['total_codes']:>5} 条")
    print()
    print(f"  错误 {len(errors)} 条 ｜ 警告 {len(warnings)} 条")
    for e in errors[:10]:
        print("   [错误]", e)
    for w in warnings[:10]:
        print("   [警告]", w)
    if len(errors) > 10 or len(warnings) > 10:
        print("   …（其余略，可加 --strict 让错误中断流程）")
    if yl and len(yl) >= 2:
        if args.dry_run:
            print(f"\n  将写出：CHANGELOG.md（{yl[0]}–{yl[-1]}）—— 本次为 dry-run，未落盘")
        else:
            print(f"\n  变更报告已写出：CHANGELOG.md（{yl[0]}–{yl[-1]}）")

    if errors and args.strict:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
