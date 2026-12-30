# 交接说明（给负责上线的 AI）

> 当前版本：**v5.2 · 衡准 HENGZHUN**
> 目录：`~/Downloads/HS口径助手`（备份在 `~/Documents/HS口径助手`）

---

## 一、这次改了什么（相对上一版）

| 模块 | 变化 |
|---|---|
| 品牌 | 产品改名 **衡准 HENGZHUN**；三页分别叫 **立目 / 观澜 / 问源** |
| 视觉 | 全站深色玻璃主题 + 六色环绕光斑 + 圆形彩带 |
| 立目 | 首屏 392px，**大刻度盘 490px**，六个功能落在刻度上随盘 72s 旋转，悬停暂停 |
| 观澜 | 六个功能**散开**在右侧，各自随波摆动 |
| 问源 | 四个功能散开，各自泛涟漪 |
| 水印字 | 立/澜/源 作背景，**左上实 → 右下虚**的对角渐隐 |
| 数据源 | 新增 `webapp/sources.mjs` 注册表（6 源）+ `/api/sources`、`/api/source/query` |
| 现场查找 | 新增 `/api/hs6`（HS2/4/6 英文名与标准单位） |
| 文档 | 新增 `COST.md`（成本与调用说明）、`DATA.md`（数据来源与补齐） |

---

## 二、上线前必看（三条硬约束）

1. **`package.json` 里不能加 `"type": "module"`**
   —— 一旦加了，`eval/*.js`（CommonJS）会立刻报 `require is not defined`，`run_all.sh` 挂 4 项。

2. **`data/catalog_2024.json` 必须一起提交**（1.2MB）
   —— 服务端启动要读它；`.gitignore` 已放行这个文件。
   —— 原始抓取目录 `data/full_index/`、`data/codebook*/`、`data/_verify/` 仍应排除。

3. **对外监听必须设邀请码**，否则服务会**拒绝启动**（这是故意的）：
   ```bash
   ACCESS_CODES=xxx node webapp/server.mjs          # 共享码
   ACCESS_CODES_FILE=./codes.json node webapp/server.mjs   # 一人一码+有效期
   ```
   反代/云平台后面还要加 `TRUST_PROXY=1`，否则限流按反代 IP 计。

---

## 三、别覆盖的文件（由你那边维护）

- `tools/import_codebook.py`（来源强制校验那套）
- `run_all.sh`
- `README.md` 的工程包章节
- `eval/blind_review.md`

这次我只改了：三个 HTML、`webapp/*`、`docs/*`、`README_公开版.md`、`DATA.md`、`COST.md`、简历与作品集 PDF。

---

## 四、部署三步

```bash
# 1) 本地确认
bash run_all.sh                     # 应 PASS 22 / FAIL 0
node webapp/server.mjs              # → http://127.0.0.1:8787

# 2) 推 GitHub（仓库根就是这个目录）
git add . && git commit -m "feat: 衡准 v5.2"
git push

# 3) Render / Railway 一键部署
#    render.yaml、railway.json、Dockerfile 都已备好
#    启动命令：node webapp/server.mjs
#    环境变量：ACCESS_CODES / TRUST_PROXY=1 / HOST=0.0.0.0
```

---

## 五、上线后自检

```bash
URL=https://你的域名
curl -s $URL/api/health                                  # authRequired:true
curl -s -o /dev/null -w "%{http_code}\n" "$URL/api/codes?q=0902"                        # 401
curl -s -o /dev/null -w "%{http_code}\n" -H "x-access-code: xxx" "$URL/api/codes?q=0902" # 200
curl -s "$URL/api/sources?need=trade" | head -c 120      # 推荐列表
curl -s "$URL/api/hs6?from=0902" | head -c 120           # 国际口径
```

三条页面路由：`/`（问源）、`/prototype`（立目）、`/workbench`（观澜）。

---

## 六、已知边界（别在文案里承诺）

- 只有 **2024 一个目录版本**，跨年版对照做不了
- **计量单位缺 33.6%**，那些码的数量不可加总
- 盲测 55% / 70% / 65%，对真人口语仍弱
- 取数助手（Tampermonkey）**没有在真实站点验证过**
- Comtrade 月度源偶发 429，已做友好降级
