FROM node:22-bookworm-slim AS dependencies
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts

FROM dependencies AS builder
COPY src src
COPY static static
COPY tsconfig.json vite.config.ts ./
ENV DATABASE_URL=postgresql://localhost/aoe REDIS_URL=""

FROM builder AS build-admin
RUN npm run build:admin && find build -type f -name '*.map*' -delete

FROM builder AS build-public
RUN npm run build && find build -type f -name '*.map*' -delete

FROM dependencies AS production-deps
RUN npm prune --omit=dev --ignore-scripts

FROM node:22-bookworm-slim AS runtime
WORKDIR /app
COPY --from=production-deps /app/node_modules node_modules
COPY package.json ./
USER node
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3000
CMD ["node","build"]

FROM runtime AS admin
COPY --from=build-admin /app/build/admin build

# The default runtime has no owner routes, hooks or browser bundles.
FROM runtime AS public
COPY --from=build-public /app/build/public build
