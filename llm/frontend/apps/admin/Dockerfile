FROM node:22-alpine AS base

# 1. Prune Stage: 슬라이싱 단계
FROM base AS pruner-admin
RUN apk add --no-cache libc6-compat
WORKDIR /app
RUN npm install -g turbo@^2.0.4
COPY . .
RUN turbo prune admin --docker --out-dir /app/admin-out

# 2. Dependency Stage: 의존성 설치 단계
FROM base AS installer-admin
RUN apk add --no-cache libc6-compat
WORKDIR /app

# 슬라이싱된 package.json 및 lock 파일 복사
COPY --from=pruner-admin /app/admin-out/json/ .
COPY --from=pruner-admin /app/admin-out/yarn.lock ./yarn.lock

# BuildKit의 호스트 캐시 마운트를 통해 패키지 다운로드 대폭 가속
# 캐시 폴더를 chatbot과 공유(/root/.yarn-cache)하고, 오프라인 우선 + 네트워크 동시성으로 설치 가속
RUN --mount=type=cache,target=/root/.yarn-cache \
    YARN_CACHE_FOLDER=/root/.yarn-cache \
    yarn install --frozen-lockfile --prefer-offline --network-concurrency 16

# 3. Builder Stage: 소스 코드를 복사하고 빌드 수행
FROM installer-admin AS builder-admin
WORKDIR /app

# pruner 단계의 실제 소스 코드 파일 복사
COPY --from=pruner-admin /app/admin-out/full/ .
COPY postcss.config.mjs .
COPY tsconfig.base.json .

ENV NEXT_TELEMETRY_DISABLED=1
ARG ADMIN_API_INTERNAL_URL=http://admin-api:8003
ARG ADMIN_API_DEV_URL=http://admin-api:8003
ARG NEXT_PUBLIC_API_BASE_URL=/api/admin
ARG NEXT_PUBLIC_AUTH_ENABLED=true
ARG NEXT_PUBLIC_TENANT_NAME
ENV ADMIN_API_INTERNAL_URL=${ADMIN_API_INTERNAL_URL}
ENV ADMIN_API_DEV_URL=${ADMIN_API_DEV_URL}
ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL}
ENV NEXT_PUBLIC_AUTH_ENABLED=${NEXT_PUBLIC_AUTH_ENABLED}
ENV NEXT_PUBLIC_TENANT_NAME=${NEXT_PUBLIC_TENANT_NAME}

# 빌드 시 Next.js 캐시 마운트 적용 및 Turborepo 캐시 활용
RUN --mount=type=cache,target=/app/apps/admin/.next/cache \
    yarn turbo run build --filter=admin...

# 4. Runner Stage: 프로덕션 이미지 실행 단계
FROM base AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

RUN addgroup --system --gid 1001 nodejs
RUN adduser --system --uid 1001 nextjs

COPY --from=builder-admin /app/apps/admin/public ./apps/admin/public
COPY --from=builder-admin --chown=nextjs:nodejs /app/apps/admin/.next/standalone ./
COPY --from=builder-admin --chown=nextjs:nodejs /app/apps/admin/.next/static ./apps/admin/.next/static

USER nextjs

EXPOSE 3000
ENV PORT=3000
ENV HOSTNAME="0.0.0.0"

CMD ["sh", "-c", "exec node apps/admin/server.js"]
