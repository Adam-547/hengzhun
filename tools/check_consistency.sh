#!/usr/bin/env bash
# 「两个入口一致性」检查：离线原型 expandCodes  vs  Web /api/codes
# 背景：同一个词在原型和网页给出不同答案，是这类双端产品最容易出的错。
# 前置：webapp/server.mjs 已在 127.0.0.1:8787 运行（BASE 可覆盖）
set -u
BASE="${BASE:-http://127.0.0.1:8787}"
NODE="${NODE:-node}"
PY="${PY:-python3}"
cd "$(dirname "$0")/.." || exit 1

TERMS="茶叶 咖啡豆 运动鞋 锂电池 储能电池 光伏板 汽车零件 棉花 芯片 空调 无人机 0902 85076000"

echo "=== 入口一致性检查（原型 vs Web）==="
echo "  术语            原型    Web   一致"
echo "  ------------------------------------------"

# 一次性算原型结果
PROTO=$("$NODE" -e '
const fs=require("fs");
const store={};global.document={getElementById:id=>store[id]||(store[id]={value:"",innerHTML:"",textContent:""}),querySelectorAll:()=>[]};
global.navigator={};global.alert=()=>{};
const src=fs.readFileSync("HS出口数据口径助手_MVP原型_v0.1.html","utf8");
let c=src.match(/<script>([\s\S]*)<\/script>/)[1];
c+="\nglobal.__A={expandCodes};";eval(c);
const terms=process.argv.slice(1);
const out={};
terms.forEach(t=>{const r=global.__A.expandCodes(t);out[t]=r.ok?(r.only?1:(r.codes||[]).length):0;});
process.stdout.write(JSON.stringify(out));
' $TERMS)

bad=0
for t in $TERMS; do
  p=$("$PY" -c "import json,sys;print(json.loads(sys.argv[1]).get(sys.argv[2],0))" "$PROTO" "$t")
  w=$(curl -s --get --data-urlencode "q=$t" "$BASE/api/codes" | "$PY" -c "import sys,json;d=json.load(sys.stdin);print(d.get('count',0))")
  if [ "$p" = "$w" ]; then mark="✓"; else mark="✗"; bad=$((bad+1)); fi
  printf "  %-14s %4s %5s   %s\n" "$t" "$p" "$w" "$mark"
done

echo "  ------------------------------------------"
if [ "$bad" -eq 0 ]; then echo "  全部一致（$bad 处差异）"; else echo "  有 $bad 处不一致"; fi
exit $([ "$bad" -eq 0 ] && echo 0 || echo 1)
