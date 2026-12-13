FROM node:22-bookworm-slim AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY src src
COPY static static
COPY tsconfig.json vite.config.ts ./
RUN DATABASE_URL=postgresql://localhost/aoe REDIS_URL=redis://localhost npm run build && npm prune --omit=dev

FROM node:22-bookworm-slim
WORKDIR /app
COPY --from=builder /app/build build
COPY --from=builder /app/node_modules node_modules
COPY package.json ./
USER node
ENV HOST=0.0.0.0 PORT=3000
CMD ["node","build"]
