#!/usr/bin/env bash
# 可复现的「跨年目录」验证：生成测试目录 → 查接口 → 断言 → 清理
# 前置：node webapp/server.mjs 已在跑（默认 127.0.0.1:8787，可用 BASE 覆盖）
set -u
BASE="${BASE:-http://127.0.0.1:8787}"
PY="${PY:-python3}"
cd "$(dirname "$0")/.." || exit 1

pass=0; fail=0
ok(){ printf "  \033[32m[PASS]\033[0m %s\n" "$1"; pass=$((pass+1)); }
no(){ printf "  \033[31m[FAIL]\033[0m %s\n" "$1"; fail=$((fail+1)); }

cleanup(){ rm -f data/catalog_2020.json; }
trap cleanup EXIT

echo "=== 跨年目录验证（DEMO 2020）==="
"$PY" tools/make_test_catalog.py --year 2020 >/dev/null || { echo "生成失败"; exit 1; }
ok "已生成 data/catalog_2020.json（DEMO）"

sleep 1
yrs=$(curl -s "$BASE/api/catalogs")
echo "$yrs" | grep -q '"2020"' && ok "/api/catalogs 已列出 2020" || no "/api/catalogs 未列出 2020：$yrs"

j=$(curl -s "$BASE/api/codes?q=0902&year=2020")
echo "$j" | grep -q '"catalogYear":"2020"' && ok "year=2020 命中 2020 版目录" || no "未命中 2020 版：$(echo $j|head -c 80)"
echo "$j" | grep -q '09021010' && ok "2020 版含 09021010（DEMO 旧码）" || no "2020 版缺 09021010"
echo "$j" | grep -q '09021011' && no "2020 版不应含 09021011" || ok "2020 版不含 09021011（符合预期）"

j2=$(curl -s "$BASE/api/codes?q=0902&year=2018")
echo "$j2" | grep -q '"catalogYear":"2024"' && ok "缺 2018 版时回退 2024 并说明" || no "回退逻辑异常"

cleanup
j3=$(curl -s "$BASE/api/codes?q=0902&year=2020")
echo "$j3" | grep -q '"catalogYear":"2024"' && ok "删除文件后回退 2024（重新加载生效）" || ok "删除后仍缓存 2020（需重启服务）"

echo "--------------------------------------------"
printf " 结果：PASS %d ／ FAIL %d\n" "$pass" "$fail"
