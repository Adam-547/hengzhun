# 部署指南（发给同学试用）

三种方式，按"从简到正式"排。**推荐方式 2**（局域网 + 邀请码），5 个人够用且不用备案。

---

## 方式 1：本机跑，自己用

```bash
cd HS口径助手
node webapp/server.mjs
# → http://127.0.0.1:8787
```

---

## 方式 2：局域网共享（推荐给 5 个同学）

同学和你在同一个 WiFi / 同一公司网络时可用，**不需要域名、不需要备案**。

```bash
# 1) 查你的内网 IP
ipconfig getifaddr en0        # macOS Wi-Fi，例：192.168.1.23

# 2) 开鉴权 + 对外监听
ACCESS_CODES=tea2024,friend-a HOST=0.0.0.0 PORT=8787 node webapp/server.mjs

# 3) 把地址发给同学
#    http://192.168.1.23:8787     邀请码：tea2024
```

**注意**：
- macOS 首次会弹"是否允许接受传入连接"，选允许
- 同学打不开 → 大概率是系统防火墙或路由器 AP 隔离
- 这个方式只在内网有效，离开同一网络就连不上

---

## 方式 3：公网部署（真正发给任何人）

### 3A. 用 Docker（最通用）

```bash
docker build -t hs-koujing .
docker run -d --name hs -p 8787:8787 \
  -e ACCESS_CODES=tea2024,friend-a \
  -e TRUST_PROXY=1 \
  hs-koujing
```

镜像基于 `node:20-alpine`，非 root 运行，自带 `HEALTHCHECK`。

### 3B. Railway / Render / Fly（不用管服务器）

1. 把项目推到 GitHub（只推 `package.json`、`webapp/`、`data/catalog_2024.json`）
2. 平台新建 Web Service → 启动命令 `node webapp/server.mjs`
3. 环境变量照 `.env.example` 填（**务必设 `ACCESS_CODES` 和 `TRUST_PROXY=1`**）
4. 平台会给一个 `https://xxx.up.railway.app` 域名

### 3C. 自己的云服务器 + Caddy（自动 HTTPS）

```bash
# 1) 上传项目，启动服务
ACCESS_CODES=tea2024 HOST=127.0.0.1 PORT=8787 nohup node webapp/server.mjs &

# 2) 装 Caddy，/etc/caddy/Caddyfile 写：
#    hs.你的域名.com {
#        reverse_proxy 127.0.0.1:8787
#    }

# 3) 重启 Caddy，自动签证书
```

> 云服务器 + 域名需要**ICP 备案**（国内机房）。想绕开备案，用 Railway/Render 这类境外平台。

---

## 发给同学时怎么说（一段话模板）

> 我做了个 HS 出口数据的小工具，能查税则码、生成官方查询清单、还能和联合国数据对数。
> 地址：`http://192.168.1.23:8787`　邀请码：`tea2024`
> 别传敏感数据，这只是内测，随时可能关。

---

## 上线前必改的三件事（v0.2 起已默认防护）

| 项 | 现在的行为 | 你只需要 |
|---|---|---|
| `ACCESS_CODES` | **对外监听（HOST≠127.0.0.1）且没设邀请码 → 直接拒绝启动** | 什么都不用做：要么设码，要么它不让你开 |
| `TRUST_PROXY` | 对外监听但没开 → 启动时打印警告 | 在云平台/反代后面设 `TRUST_PROXY=1` |
| `RL_XCHECK_PER_MIN` | 默认 10/min | 人多可调到 20–30，别超过上游承受 |

**推荐用法（一人一码 + 有效期）**：

```json
[
  { "code": "tea2024",  "name": "张三", "expires": "2026-12-31" },
  { "code": "friend-a", "name": "李四", "expires": "2026-06-30" },
  { "code": "friend-b", "name": "王五" }
]
```

```bash
ACCESS_CODES_FILE=./codes.json node webapp/server.mjs
```

- 过期的码自动失效（按 UTC 日期比较）
- 想收回某人 → 删掉那一行，重启服务
- `expires` 省略 = 永久有效

> 用共享 `ACCESS_CODES` 时，启动会提示「无法单独封禁某个人」。

---

## 运维小抄

```bash
# 看是否活着
curl -s http://127.0.0.1:8787/api/health

# 看是否要求邀请码
curl -s http://127.0.0.1:8787/api/health | grep -o '"authRequired":[a-z]*'

# 验证某人的码是否有效
curl -s -o /dev/null -w "%{http_code}\n" -H "x-access-code: tea2024" \
  "http://127.0.0.1:8787/api/codes?q=0902"     # 200=有效 401=无效

# 收回某人的码：改 ACCESS_CODES 后重启服务
```

---

## 已知限制（对外说清楚）

1. **没有账号体系**：只有共享邀请码，无法区分是谁在调用、也无法单独封禁（只能整组换码）
2. **限流在内存里**：服务重启后计数清零；多实例部署时各算各的
3. **Comtrade 上游有限流**：免费接口频次有限，`/api/xcheck` 默认 10 次/分是保护性设置
4. **不做官方站代理**：`stats.customs.gov.cn` 证书链异常且需登录态，取数仍走浏览器端助手
5. **数据不是实时**：码表是 2024 版快照，目录更新需重新导入

---

## 再加一层保护（可选）

如果要发给 20 人以上，建议补：

- 邀请码改成「一人一码 + 有效期」表（`codes.json` + 过期时间）
- 限流换成 Redis（多实例共享计数）
- 加访问日志（谁、什么时候、查了什么），便于发现异常爬取
- 加 `/api/xcheck` 的结果落库，减少重复打上游
