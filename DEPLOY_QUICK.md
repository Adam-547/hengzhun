# 5 分钟上线（拿到一个能点开的链接）

> 面试官不会双击 HTML 文件。**一个能点开的 URL，比 10 个离线文件有用。**

## 一、推 GitHub

```bash
cd HS口径助手
git init && git add . && git commit -m "feat: HS 出口数据口径助手 v1.0"
git remote add origin git@github.com:<你>/hs-koujing.git
git push -u origin main
```

> `data/catalog_2024.json`（938KB）**要一起提交**——部署时服务端要读它。
> `.gitignore` 已放行，原始抓取文件（`full_index/`）仍然排除。

## 二、Render 部署（免费，最省事）

1. 打开 https://render.com → GitHub 登录
2. **New → Blueprint** → 选你的仓库（根目录已有 `render.yaml`）
3. 等 1–2 分钟，拿到 `https://hs-koujing-xxxx.onrender.com`
4. 打开链接 → 输入邀请码 `demo2026`

> 免费额度：15 分钟无访问会休眠，冷启动 5–10 秒。介意的话用 Railway（有 $5 额度）。

## 三、Railway 部署（备选）

1. https://railway.app → New Project → Deploy from GitHub
2. 会自动读 `railway.json`，启动命令 `node webapp/server.mjs`
3. Variables 里加：`ACCESS_CODES=demo2026`、`TRUST_PROXY=1`、`HOST=0.0.0.0`
4. Settings → Networking → Generate Domain

## 四、部署后必做三件事

| 做 | 为什么 |
|---|---|
| 改 `ACCESS_CODES` | `demo2026` 是公开的，谁都能用 |
| 确认 `TRUST_PROXY=1` | 否则限流按反代 IP 算，一个人打满全站 |
| 把 URL 填进 README 与简历 | 不然部署了也没人看 |

## 五、自检（部署完跑一遍）

```bash
URL=https://你的域名
curl -s $URL/api/health                       # 应返回 authRequired:true
curl -s -o /dev/null -w "%{http_code}\n" "$URL/api/codes?q=0902"                  # 401
curl -s -o /dev/null -w "%{http_code}\n" -H "x-access-code: demo2026" "$URL/api/codes?q=0902"  # 200
```

三条都对，就可以把链接发出去了。

## 六、简历里怎么写

项目经历最后加一句：

> 在线演示：https://hs-koujing-xxxx.onrender.com（邀请码 demo2026）

⚠️ 别写「可提供离线 HTML」——那听起来像作业。
