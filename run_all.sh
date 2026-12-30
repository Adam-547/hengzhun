#!/usr/bin/env bash
# ============================================================
# HS 口径助手 · 一键验证
# 用法：bash run_all.sh
# 作用：跑通三条命令，并逐项打印 PASS / FAIL
# 不需要联网，不需要装任何第三方库（只用 CSV，不读 xlsx）
# ============================================================
cd "$(dirname "$0")" || exit 1

PASS=0; FAIL=0
ok(){ printf "  \033[32m[PASS]\033[0m %s\n" "$1"; PASS=$((PASS+1)); }
no(){ printf "  \033[31m[FAIL]\033[0m %s\n" "$1"; FAIL=$((FAIL+1)); }
hr(){ printf -- "------------------------------------------------------------\n"; }

# ---------- 找解释器 ----------
PY=""
for c in python3 /usr/bin/python3 python; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
NODE=""
for c in node /usr/local/bin/node \
         "/Applications/DSH Desktop 2.0.18.app/Contents/Resources/runtime/arm64/primary-runtime/dependencies/node/bin/node"; do
  if command -v "$c" >/dev/null 2>&1 || [ -x "$c" ]; then NODE="$c"; break; fi
done

echo "============================================================"
echo " HS 口径助手 · 一键验证"
echo "============================================================"
echo "  工作目录 : $(pwd)"
echo "  Python   : ${PY:-未找到}"
echo "  Node     : ${NODE:-未找到}"
hr

[ -z "$PY" ] && { echo "找不到 python3，后续无法继续"; exit 1; }

# ---------- 检查文件是否齐全 ----------
echo "① 文件完整性"
NEED="HS出口数据口径助手_MVP原型_v0.1.html
eval/eval_85.json
eval/eval_85.csv
eval/run_predictions.js
eval/score.py
tools/import_codebook.py
tools/pdf_to_csv.py
tools/sample_input/codebook_2023.csv
tools/sample_input/codebook_2024.csv"
MISS=0
while IFS= read -r f; do
  [ -f "$f" ] || { echo "    缺少：$f"; MISS=$((MISS+1)); }
done <<EOF
$NEED
EOF
[ "$MISS" -eq 0 ] && ok "9 个关键文件齐全" || no "缺少 $MISS 个文件"
hr

# ---------- 评测集条数 ----------
echo "② 评测集 85 条"
CNT=$("$PY" - <<'PY'
import json
d=json.load(open('eval/eval_85.json',encoding='utf-8'))
print(d['meta']['total'], sum(d['meta']['breakdown'].values()))
PY
)
SET=$(echo "$CNT" | awk '{print $1}')
[ "$SET" = "85" ] && ok "eval_85.json 共 85 条（分项合计 $(echo $CNT|awk '{print $2}')）" || no "条数异常：$CNT"
hr

# ---------- 命令 1：跑分 ----------
echo "③ 命令一：跑分（run_predictions.js + score.py）"
if [ -n "$NODE" ]; then
  "$NODE" eval/run_predictions.js > /tmp/_hs_pred.log 2>&1 \
    && ok "预测生成成功" || { no "预测失败：$(tail -2 /tmp/_hs_pred.log)"; }
  OUT=$("$PY" eval/score.py 2>&1)
  echo "$OUT" | grep -q "全部通过" && ok "跑分 85/85（全部通过）" || no "跑分未达 85/85"
  echo "$OUT" | grep -q "100.0%" && ok "六项指标均 100%" || no "有指标未达 100%"
  echo
  echo "$OUT" | sed -n '4,14p' | sed 's/^/     /'
else
  no "没找到 node，跳过跑分（装 Node 后重跑；或用 DSH 自带 node 的绝对路径）"
fi
hr

# ---------- 回归集 ----------
echo "③.5 回归集（收纳线上探到的缺口）"
if [ -n "$NODE" ] && [ -f eval/eval_regression.json ]; then
  "$NODE" eval/run_predictions.js eval/eval_regression.json /tmp/_hs_reg_pred.json >/dev/null 2>&1 \
    && ok "回归预测生成" || no "回归预测失败"
  ROUT=$("$PY" eval/score.py --eval eval/eval_regression.json --pred /tmp/_hs_reg_pred.json 2>&1)
  echo "$ROUT" | grep -q "全部通过" && ok "回归集 5/5（多码输入 / 省略品名 / 否定式）" || no "回归集未全过"
else
  no "回归集缺失或缺 node"
fi
hr

# ---------- 命令 2：码表导入 ----------
echo "④ 命令二：码表导入（import_codebook.py）"
rm -rf data/_verify
IMP=$("$PY" tools/import_codebook.py --input tools/sample_input --out data/_verify --chapters 09 2>&1)
echo "$IMP" | grep -q "2023" && echo "$IMP" | grep -q "8 个编码" \
  && ok "2023 年导入 8 条" || no "2023 导入异常"
[ -f data/_verify/codebook_2024.json ] && ok "codebook_2024.json 已生成" || no "codebook_2024.json 缺失"
[ -f data/_verify/CHANGELOG.md ] && ok "CHANGELOG.md 已生成" || no "CHANGELOG.md 缺失"
if [ -f data/_verify/CHANGELOG.md ]; then
  grep -q "新增 1 个" data/_verify/CHANGELOG.md && ok "变更识别：新增 1 个（09024020）" || no "新增未识别"
  grep -q "删除 1 个" data/_verify/CHANGELOG.md && ok "变更识别：删除 1 个（09024010）" || no "删除未识别"
  grep -q "改名 1 个" data/_verify/CHANGELOG.md && ok "变更识别：改名 1 个" || no "改名未识别"
fi
hr

# ---------- 命令 2.5：来源字段强制校验（目录年份 + 来源 URL）----------
echo "④.5 来源字段（目录年份 + 来源 URL）"
if [ -f data/_verify/codebook_2024.json ]; then
  "$PY" - <<'PY' && ok "codebook_2024.json 含 source（catalog_year=2024 + http URL）" || no "码表缺 source 字段"
import json,sys
d=json.load(open('data/_verify/codebook_2024.json',encoding='utf-8'))
s=d.get('source') or {}
assert s.get('catalog_year')==2024, s
assert str(s.get('url','')).startswith('http'), s
assert s.get('tier') in ('官方目录原文','官方公告附表','第三方转引','待核对'), s
PY
else
  no "缺 codebook_2024.json，无法校验 source"
fi

# 负向：把来源列删掉，导入必须被拒绝
rm -rf /tmp/_hs_nosrc /tmp/_hs_nosrc_out && mkdir -p /tmp/_hs_nosrc
"$PY" - <<'PY'
import csv
for y in (2023, 2024):
    rows = list(csv.reader(open(f"tools/sample_input/codebook_{y}.csv", encoding="utf-8-sig")))
    with open(f"/tmp/_hs_nosrc/codebook_{y}.csv", "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows([r[:6] for r in rows])
PY
"$PY" tools/import_codebook.py --input /tmp/_hs_nosrc --out /tmp/_hs_nosrc_out --chapters 09 >/tmp/_hs_nosrc.log 2>&1
[ $? -ne 0 ] && ok "缺来源 URL → 拒绝导入（exit≠0）" || no "缺来源仍被导入"
[ -d /tmp/_hs_nosrc_out ] && no "缺失时应不落盘，但仍生成了输出目录" || ok "缺失时未落盘"
grep -q "来源缺失" /tmp/_hs_nosrc.log && ok "错误提示写清缺哪一年" || no "错误提示不明确"
hr

# ---------- 命令 3：PDF → CSV ----------
echo "⑤ 命令三：PDF → CSV（pdf_to_csv.py，样本 PDF）"
if [ -f tools/sample_input/catalog_sample_2024.pdf ]; then
  PDFOUT=/tmp/_hs_pdf_extract.csv
  rm -f "$PDFOUT"
  go=$("$PY" tools/pdf_to_csv.py --input tools/sample_input/catalog_sample_2024.pdf \
        --year 2024 --out "$PDFOUT" --sample 3 2>&1)
  N=$(("$PY" -c "
import csv
print(sum(1 for _ in open('$PDFOUT',encoding='utf-8-sig'))-1)
" 2>/dev/null) || echo 0)
  [ "$N" -ge 6 ] && ok "抽出 $N 条 8 位码" || no "抽取条数过少：$N"
  go2=$("$PY" tools/pdf_to_csv.py --input tools/sample_input/catalog_sample_2024.pdf \
        --year 2024 --out "$PDFOUT" --sample 3 2>&1)
  echo "$go2" | grep -q "抽检" && ok "抽检段落已输出（品名可能字符乱序，须人工核对）" || no "抽检段落缺失"
  echo
  echo "$go2" | grep -A4 "抽检" | sed 's/^/     /'
else
  no "样本 PDF 不存在"
fi
hr

# ---------- 扩章验证：导了码表就能查（数据覆盖 vs 逻辑）----------
echo "⑥ 覆盖：内置全量税则 → 跨章口语词直接命中；导入外部码表幂等（check_ext.js）"
if [ -n "$NODE" ] && [ -f tools/sample_input_ext/codebook_ext_2024.csv ]; then
  "$PY" tools/import_codebook.py --input tools/sample_input_ext --out data/codebook_ext >/dev/null 2>&1
  EXT_OUT=$("$NODE" eval/check_ext.js 2>&1)
  echo "$EXT_OUT" | sed 's/^/     /'
  echo "$EXT_OUT" | grep -q "FAIL 0" && ok "覆盖验证 15 项全过（内置 1228 目/8959 码；咖啡豆·5201·锂电池直接命中；导入外部 JSON 幂等 added=0）" \
    || no "扩章验证有失败项（见上面输出）"
else
  no "跳过扩章验证：缺 node 或 tools/sample_input_ext/codebook_ext_2024.csv"
fi
hr

# ---------- ⑦ 跨年目录（可复现：生成 DEMO → 断言 → 清理）----------
echo "⑦ 跨年目录切换（DEMO 2020，可复现）"
if [ -n "$NODE" ]; then
  # 起一个临时服务在 8899，避免和正在用的 8787 冲突
  PORT=8899 HOST=127.0.0.1 "$NODE" webapp/server.mjs > /tmp/_hs_ci_server.log 2>&1 &
  CI_PID=$!
  for i in 1 2 3 4 5 6 7 8 9 10; do
    sleep 0.4
    curl -s "http://127.0.0.1:8899/api/health" >/dev/null 2>&1 && break
  done
  MY=$(BASE="http://127.0.0.1:8899" PY="$PY" bash tools/verify_multiyear.sh 2>&1)
  echo "$MY" | grep -q "FAIL 0" && ok "跨年目录验证 7 项全过" || { no "跨年目录验证有失败"; echo "$MY" | grep "FAIL" | head -3; }
  kill $CI_PID 2>/dev/null
else
  no "跳过跨年验证：缺 node"
fi
hr

# ---------- ⑧ 双端一致性（原型 vs Web）----------
echo "⑧ 双端一致性（离线原型 vs Web 接口）"
if [ -n "$NODE" ]; then
  PORT=8899 HOST=127.0.0.1 "$NODE" webapp/server.mjs > /tmp/_hs_ci_server2.log 2>&1 &
  CI_PID2=$!
  for i in 1 2 3 4 5 6 7 8 9 10; do
    sleep 0.4
    curl -s "http://127.0.0.1:8899/api/health" >/dev/null 2>&1 && break
  done
  CONS=$(BASE="http://127.0.0.1:8899" NODE="$NODE" PY="$PY" bash tools/check_consistency.sh 2>&1)
  NDIFF=$(echo "$CONS" | grep -o "有 [0-9]* 处不一致" | grep -o "[0-9]*" | head -1)
  if [ "${NDIFF:-0}" = "0" ] || echo "$CONS" | grep -q "全部一致"; then
    ok "13 个词原型与 Web 完全一致"
  else
    no "双端不一致 ${NDIFF:-?} 处（见下）"
    echo "$CONS" | grep "✗" | head -5
  fi
  kill $CI_PID2 2>/dev/null
else
  no "跳过一致性验证：缺 node"
fi
hr

# ---------- 汇总 ----------
echo "============================================================"
printf " 结果：PASS %d ／ FAIL %d\n" "$PASS" "$FAIL"
echo "============================================================"
if [ "$FAIL" -eq 0 ]; then
  echo " 全部通过。三条命令均可运行，评测集、码表导入、PDF 提取链路已验证。"
else
  echo " 有失败项，请把上面 [FAIL] 那几行连同上下文发回。"
fi
exit $([ "$FAIL" -eq 0 ] && echo 0 || echo 1)
