# 发布到 GitHub（照做即可）

## 一、为什么这样传

| 传 | 不传 |
|---|---|
| `webapp/`、`eval/`、`tools/`、`docs/`、单文件 HTML、取数助手 | `data/catalog_*.json`（2MB，用脚本重建） |
| README（含截图）、LICENSE、.gitignore | `data/full_index/`、`data/_verify/`、任何「待核对」数据 |

理由：仓库是给**面试官看的代码与思路**，不是数据分发渠道。数据用脚本从官方重建，反而显得专业。

## 二、初始化

```bash
cd ~/Downloads/HS口径助手

git init
git add .
git status          # 确认 data/ 下的 JSON 没被加入（.gitignore 已排除）
git commit -m "feat: HS 出口数据口径助手 v0.7（码族搜索 / 查询计划 / 口径体检 / 联网校验）"

# 在 GitHub 建空仓库后
git remote add origin git@github.com:<你的用户名>/hs-koujing.git
git branch -M main
git push -u origin main
```

**提交前必查**：

> 注意：以下自检必须在 `git init` + `git add -A` **之后**执行；空目录里没有 `.git`，这些命令无输出。

```bash
git ls-files | grep -E "catalog_.*\.json|full_index|codes\.json" && echo "⚠ 有数据文件被跟踪" || echo "✓ 数据未入库"
git ls-files | grep -i "\.env$" && echo "⚠ .env 被跟踪" || echo "✓ 无敏感配置"
```

## 三、把 README_公开版.md 变成 README.md

仓库里的 README 是门面：

```bash
git mv README.md README_内部.md      # 内部工程说明留档
git mv README_公开版.md README.md
git commit -m "docs: 换成对外 README（含截图与已知不足）"
```

## 四、给 README 加「在线演示」

两条路：

1. **Railway / Render**：连仓库 → 启动命令 `node webapp/server.mjs` →
   环境变量 `ACCESS_CODES=demo2026`、`TRUST_PROXY=1` → 拿到 `https://xxx.up.railway.app`
2. 把链接加到 README 顶部：`🔗 在线演示：https://xxx.up.railway.app （邀请码 demo2026）`

> 免费额度会休眠，冷启动 5–10 秒；README 里说明一句即可。

## 五、仓库设置建议

- **Description**：`输入一句取数需求 → 官方查询清单 + 口径体检。HS 出口统计口径工具。`
- **Topics**：`hs-code` `customs` `trade-data` `product-management` `nodejs` `data-quality`
- 关掉 Issues（小项目没人管会显得荒废）
- 加 `CITATION.cff`？不需要

## 六、面试时怎么用

> 「我做了个 HS 出口取数的口径工具，能查 8,957 个税则码、生成官方查询清单、
> 还能和联合国数据对数。仓库在这儿，演示链接在这儿，85 条评测集跑分在这儿。」

三句话，每句都能点开验证——比简历上写「熟悉数据分析」有力得多。

## 七、优先级提醒

```
简历（一页 PDF）  ≫  作品集 PDF  ≫  GitHub 仓库
```

HR 平均 30 秒筛一份简历，**GitHub 是给过了初筛之后的面试官看的**。
先把简历和 3 分钟演示练熟，再回来美化仓库。
