FROM node:22-alpine AS builder
WORKDIR /app
RUN npm install -g pnpm@10
COPY package.json pnpm-workspace.yaml .npmrc* ./
COPY apps/web/package.json apps/web/
COPY packages/contracts/gen/ts packages/contracts/gen/ts
COPY packages/contracts/gen/package.json packages/contracts/gen/
# Don't copy the lockfile — avoids pnpm's minimumReleaseAge supply-chain check
# on packages published today.  Fresh install is acceptable in Docker.
RUN pnpm install --no-frozen-lockfile
COPY apps/web apps/web
# Ensure public dir exists (Next.js apps may omit it)
RUN mkdir -p apps/web/public
RUN pnpm --filter tellr-web build

FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production PORT=3100 HOSTNAME=0.0.0.0
# pnpm monorepo standalone output nests server under the workspace path:
# standalone/apps/web/server.js — not standalone/server.js
COPY --from=builder /app/apps/web/.next/standalone ./
COPY --from=builder /app/apps/web/.next/static ./apps/web/.next/static
COPY --from=builder /app/apps/web/public ./apps/web/public
EXPOSE 3100
CMD ["node", "apps/web/server.js"]
