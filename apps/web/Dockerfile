FROM node:22-alpine AS builder
WORKDIR /app
RUN npm install -g pnpm
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml* ./
COPY apps/web/package.json apps/web/
COPY packages/contracts/gen/ts packages/contracts/gen/ts
COPY packages/contracts/gen/package.json packages/contracts/gen/
RUN pnpm install --frozen-lockfile || pnpm install
COPY apps/web apps/web
RUN pnpm --filter tellr-web build

FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production
COPY --from=builder /app/apps/web/.next/standalone ./
COPY --from=builder /app/apps/web/.next/static ./.next/static
COPY --from=builder /app/apps/web/public ./public 2>/dev/null || true
EXPOSE 3100
CMD ["node", "server.js"]
