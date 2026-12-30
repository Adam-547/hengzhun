# 给工具 AI 的指令包

> 直接复制下面「指令 A / B / C」中的任意一段发给执行方即可。三段相互独立，可分开跑。
> 工程包位置：`~/Downloads/HS口径助手`（同内容副本在 `~/Documents/HS口径助手`）

---

## 指令 A ｜ 跑通并核验（必做，约 5 分钟）

```
你现在要在 macOS 上验证一个本地工程包，不要联网、不要 pip install、不要改代码。

【工作目录】
~/Downloads/HS口径助手

【第一步：确认目录存在】
执行：cd ~/Downloads/HS口径助手 && ls
应能看到：HS出口数据口径助手_MVP原型_v0.1.html、README.md、VERIFY.md、run_all.sh、
         eval/、tools/、data/
如果目录不存在，先去 ~/Documents/HS口径助手，用
  cp -R ~/Documents/HS口径助手 ~/Downloads/HS口径助手
复制一份再继续。两边都没有则报告「工程包缺失」并停止。

【第二步：一条命令验证】
执行：cd ~/Downloads/HS口径助手 && bash run_all.sh
（若 node 不在 PATH，脚本会自动尝试 DSH 自带 node 的绝对路径）

【第三步：判断结果】
成功标准全部满足：
  1) 末尾出现「结果：PASS 13 ／ FAIL 0」
  2) 退出码为 0（可再加 echo $? 确认）
  3) 输出中包含这一行：合计  85    85   100.0%
  4) 输出中包含：变更识别：新增 1 个 / 删除 1 个 / 改名 1 个
  5) 输出中包含：抽出 8 条 8 位码
  6) 附加校验（v0.1.1 新增）：确认 09023010/09024010 的品名是「乌龙茶」，不是「花茶」
     执行：grep -n "乌龙茶" data/codebook/codebook_2024.json | head -3

【第四步：确认产物真的落盘】
依次执行并记录结果：
  ls -l data/_verify/              → 应有 codebook_2023.json、codebook_2024.json、codebook_index.json、CHANGELOG.md
  cat data/_verify/CHANGELOG.md    → 应含「新增 1 个：09024020」「删除 1 个：09024010」「改名 1 个」
  ls -l eval/predictions.json      → 应存在且约 17KB
  head -3 eval/scorecard.md        → 应能看到分项通过率
  ls -l /tmp/_hs_pdf_extract.csv   → 应存在

【第五步：汇报（严格按这个格式）】
  工程包路径：<路径>
  run_all.sh：PASS x / FAIL y，退出码 z
  评测集条数：<数字>
  跑分：<通过数>/<总数>，六项指标是否全 100%
  码表导入：2023=<条数>，2024=<条数>，CHANGELOG 识别到 新增/删除/改名 各几个
  PDF 提取：抽出几条，抽检段落是否输出
  产物落盘：data/_verify/ 与 eval/predictions.json 是否存在
  失败项原文：<(若有 FAIL，原样贴出该行及上下文 3 行)>

【禁止事项】
  - 不要 pip install 任何包（脚本只用标准库 + 只读 CSV）
  - 不要改成读 .xlsx（会触发 openpyxl 依赖）
  - 不要修改 eval/ 或 tools/ 下的代码
  - 不要把 catalog_sample_2024.pdf 当成真实海关目录，它是合成样本
  - 不要把「85/85」写成「产品效果好」，它是过拟合结果
  - 不要用本包内置的 8 条码表做真实结论，它是演示数据，品名必须逐年对官方目录
```

---

## 指令 B ｜ 接真实码表（需要先准备好数据）

```
你要把真实《海关统计商品目录》导入成按年份版本化的 JSON。不要联网抓取，用本地文件。

【前提】
你手上已有：某一年的目录数据，格式为 CSV 或 Excel，至少含这几列（列名可中英文）：
  年份 / 商品编码（8 位）/ 商品名称 / 计量单位
若只有 PDF，先走指令 B-2 提取。

【B-1 从 CSV/Excel 导入】
1) 生成空白模板，先看格式：
   cd ~/Downloads/HS口径助手
   python3 tools/import_codebook.py --template ~/Desktop/码表模板.csv
2) 把数据整理成模板格式（可整章导入，不必一次全量）
3) 导入（先用 --dry-run 试跑）：
   python3 tools/import_codebook.py --input <你的文件或目录> --out data/codebook --dry-run
4) 确认无 error 后正式导入：
   python3 tools/import_codebook.py --input <你的文件或目录> --out data/codebook
5) 只导某一章（推荐先这样验证管线，例如第 09 章茶）：
   python3 tools/import_codebook.py --input <文件> --out data/codebook --chapters 09
6) 看年度变更：
   cat data/codebook/CHANGELOG.md

【B-2 从 PDF 提取（官方目录多为 PDF）】
   python3 tools/pdf_to_csv.py --input <目录.pdf> --year 2024 --out /tmp/2024.csv --sample 20
   → 必看 --sample 20 打出的 20 条：品名可能字符乱序（实测「其他绿茶」会读成「其他 茶…绿」）
   → 乱序严重的，改用人工整理，不要直接入库
   然后把 /tmp/2024.csv 走 B-1 的导入步骤。

【验收标准】
  - 每个年份生成一个 codebook_<年份>.json，count 与官方目录条数一致
  - codebook_index.json 的 total_codes 等于各年之和
  - CHANGELOG.md 能逐条列出相邻年度的 新增 / 删除 / 改名 / 改计量单位
  - 随机抽 20 条，品名与官方目录逐字一致（这一步必须人工确认）

【禁止事项】
  - 不要用 PDF 提取结果直接入库而不抽检
  - 不要把不同年份的码表混在一张 CSV 里而不写「年份」列
  - 不要手工补造不存在的 8 位码
```

---

## 指令 C ｜ 写 20 条盲测集（防过拟合，这是最有价值的一条）

> 关键：执行方**没有看过** `eval/run_predictions.js` 的实现，所以由它出题才能验证是否真过拟合。

```
你要为这个产品写一份「盲测集」，用于检验现有评测集是否过拟合。

【必须先读】
1) ~/Downloads/HS口径助手/VERIFY.md 的第 4 节（三个边界）
2) ~/Downloads/HS口径助手/eval/eval_85.json 的 meta 和任意 2 条示例（只为看懂格式）

【禁止读】
  eval/run_predictions.js、eval/score.py 的实现细节。
  你的任务是「按业务常识出题」，不是「照着实现出题」。

【要产出】
文件：~/Downloads/HS口径助手/eval/blind_20.json
格式与 eval_85.json 完全一致：{ "meta": {...}, "items": [ {id, category, input, expected, notes} ] }
要求：
  - 20 条，五个分项各 4 条，category 取值必须是：
    A_intent / B_codes / C_unavailable / D_checks / E_adversarial
  - expected 字段只用这几种：status、codes、params{y1,y2,currency,groups,byMonth,partner}、
    judge、checks、clarify、refuse
  - 题目要「像真实用户会问的」，不要照抄 eval_85 的句子
  - 至少 4 条是「刁钻但合理」的：年份跨 2015 边界、分组超 5 个、要求跨年合并、
    品名只给一半信息、要求它给数字
  - 每条写一句 notes 说明你期望它怎么做

【写完后跑分】
  cd ~/Downloads/HS口径助手
  node eval/run_predictions.js eval/blind_20.json eval/blind_pred.json
  python3 eval/score.py --eval eval/blind_20.json --pred eval/blind_pred.json

【汇报】
  - 盲测通过率（x/20）与分项通过率
  - 与 85 条那套（100%）的差距
  - 你认为差距主要来自「实现真的弱」还是「你的期望写得和产品设计不一致」，逐条说明失败的 5 条以内
  - 结论一句话：这套 100% 是过拟合 / 不是过拟合

【注意】
  如果盲测通过率明显低于 85 条那套，这是**预期结果**，不要为了让分数好看去改题。
```

---

## 附：如果只想手动点一点（不跑命令）

双击 `~/Downloads/HS口径助手/HS出口数据口径助手_MVP原型_v0.1.html`，商品填 `0902`，点「生成查询计划 + 口径体检」，即可看到 8 个码、10 条年度查询、八项体检、脚注串。
