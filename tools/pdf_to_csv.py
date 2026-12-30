#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PDF 目录 → 码表 CSV 提取器 v0.1
把《海关统计商品目录》PDF 里的「8 位码 + 品名 + 计量单位」抽成 import_codebook.py 能吃的 CSV。

依赖：macOS 自带 PDFKit（无需 pip）；也可用 pdfminer（若已安装）。
用法：
  python3 pdf_to_csv.py --input 目录2024.pdf --year 2024 --out 2024.csv
  python3 pdf_to_csv.py --input ./pdf目录 --out all.csv
  python3 pdf_to_csv.py --input x.pdf --year 2024 --out x.csv --debug   # 打印未解析行

产出：
  <out>.csv            可直接喂 import_codebook.py
  <out>.unparsed.txt   没能解析的原文片段（人工抽查用）
"""
import argparse, csv, os, re, subprocess, sys, tempfile, json

UNITS = ["千克", "公斤", "个", "只", "台", "辆", "米", "平方米", "立方米", "吨",
         "升", "套", "张", "副", "双", "件", "打", "克拉", "千瓦时", "度"]

CODE_RE = re.compile(r"(?<!\d)(\d{8})(?!\d)")


def pdf_text_macos(path):
    """用 macOS PDFKit 抽全文（自带，无依赖）"""
    js = r'''
ObjC.import('Foundation'); ObjC.import('Quartz');
function run(argv){
  var url = $.NSURL.fileURLWithPath(argv[0]);
  var doc = $.PDFDocument.alloc.initWithURL(url);
  if (!doc.js) return 'ERR';
  return ObjC.unwrap(doc.string);
}'''
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(js)
        jspath = f.name
    try:
        r = subprocess.run(["osascript", "-l", "JavaScript", jspath, os.path.abspath(path)],
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip()[:300])
        return r.stdout
    finally:
        os.unlink(jspath)


def pdf_text_pdfminer(path):
    from pdfminer.high_level import extract_text
    return extract_text(path)


def get_text(path):
    if sys.platform == "darwin":
        try:
            t = pdf_text_macos(path)
            if t and t != "ERR":
                return t
        except Exception as e:
            print(f"  ! PDFKit 失败（{e}），改用 pdfminer", file=sys.stderr)
    return pdf_text_pdfminer(path)


def extract(text):
    """按 8 位码切块，每块里找单位；返回 (records, unparsed)"""
    recs, bad = [], []
    marks = [(m.start(), m.group(1)) for m in CODE_RE.finditer(text)]
    for i, (pos, code) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        chunk = text[pos + 8:end]
        chunk = re.sub(r"\s+", " ", chunk).strip()
        if not chunk:
            continue

        unit = next((u for u in UNITS if u in chunk), "")
        # 品名 = 单位之前的部分（去掉尾部的税率/数字噪声）
        name = chunk.split(unit)[0] if unit else chunk
        name = re.sub(r"[\d\s.,%]+$", "", name).strip(" .:：")

        # 太短的片段大概率是表格列/页码噪声
        if len(name) < 2:
            bad.append(f"{code} | {chunk[:60]}")
            continue
        recs.append({"code": code, "name": name[:80], "unit": unit})
    return recs, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--year", type=int, default=0)
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--sample", type=int, default=0, help="随机抽 N 条打印，人工核对字符顺序")
    args = ap.parse_args()

    files = []
    if os.path.isdir(args.input):
        files = [os.path.join(args.input, f) for f in sorted(os.listdir(args.input))
                 if f.lower().endswith(".pdf")]
    else:
        files = [args.input]
    if not files:
        print("没找到 PDF", file=sys.stderr)
        return 2

    all_recs, all_bad = [], []
    for path in files:
        year = args.year
        if not year:
            m = re.search(r"(19|20)\d{2}", os.path.basename(path))
            year = int(m.group(0)) if m else 0
        print(f"  解析 {os.path.basename(path)} …", flush=True)
        text = get_text(path)
        recs, bad = extract(text)
        for r in recs:
            r["year"] = year
        all_recs += recs
        all_bad += bad
        print(f"    → {len(recs)} 条，未解析 {len(bad)} 段", flush=True)

    # 去重（同一码同一年的第一条为准）
    seen, uniq = set(), []
    for r in all_recs:
        k = (r["year"], r["code"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)

    with open(args.out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["年份", "商品编码", "商品名称", "计量单位", "数量类型", "备注"])
        for r in sorted(uniq, key=lambda x: (x["year"], x["code"])):
            w.writerow([r["year"] or "", r["code"], r["name"], r["unit"], "", "PDF提取"])

    badpath = os.path.splitext(args.out)[0] + ".unparsed.txt"
    with open(badpath, "w", encoding="utf-8") as f:
        f.write("\n".join(all_bad))

    print()
    print(f"  写出 {len(uniq)} 条 → {args.out}")
    print(f"  未解析 {len(all_bad)} 段 → {badpath}")
    if all_bad:
        print("  提示：未解析多为表头/页码/税率数字，抽查前 5 条确认不是漏码：")
        for b in all_bad[:5]:
            print("    ", b[:90])
    if args.sample:
        import random
        random.seed(7)
        picked = random.sample(uniq, min(args.sample, len(uniq)))
        if args.sample > len(uniq):
            print(f"\n  ⚠ 本次只抽出 {len(uniq)} 条，不足 --sample {args.sample}，已全部抽检")
        print(f"\n  — 抽检 {len(picked)} 条（重点看品名有没有字符乱序）—")
        for r in picked:
            print(f"    {r['code']}  {r['name']}  [{r['unit'] or '单位缺失'}]")

    missing_unit = sum(1 for r in uniq if not r["unit"])
    if missing_unit:
        print(f"  ⚠ {missing_unit} 条没识别到计量单位，导入器会给出警告，建议人工补")
    return 0


if __name__ == "__main__":
    sys.exit(main())
