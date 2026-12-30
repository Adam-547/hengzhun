# HS 口径助手 · Web 版
# 构建：docker build -t hs-koujing .
# 运行：docker run -p 8787:8787 -e ACCESS_CODES=tea2024 hs-koujing
FROM node:20-alpine

WORKDIR /app

# 只复制运行需要的东西（码表 + 服务 + 前端）
COPY package.json ./
COPY webapp ./webapp
COPY data/catalog_2024.json ./data/catalog_2024.json

ENV NODE_ENV=production \
    PORT=8787 \
    HOST=0.0.0.0 \
    CATALOG=/app/data/catalog_2024.json

# 非 root 运行
RUN addgroup -S app && adduser -S app -G app && chown -R app:app /app
USER app

EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:'+(process.env.PORT||8787)+'/api/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

CMD ["node", "webapp/server.mjs"]
