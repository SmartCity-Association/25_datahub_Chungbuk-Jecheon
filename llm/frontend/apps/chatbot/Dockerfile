FROM node:22-alpine AS base

# 1. Prune Stage: 슬라이싱 단계
FROM base AS pruner-chatbot
RUN apk add --no-cache libc6-compat
WORKDIR /app
RUN npm install -g turbo@^2.0.4
COPY . .
RUN turbo prune chatbot --docker --out-dir /app/chatbot-out

# 2. Dependency Stage: 의존성 설치 단계
FROM base AS installer-chatbot
RUN apk add --no-cache libc6-compat
WORKDIR /app

# 슬라이싱된 package.json 및 lock 파일 복사
COPY --from=pruner-chatbot /app/chatbot-out/json/ .
COPY --from=pruner-chatbot /app/chatbot-out/yarn.lock ./yarn.lock

# BuildKit의 호스트 캐시 마운트를 통해 패키지 다운로드 대폭 가속
RUN --mount=type=cache,target=/root/.yarn-chatbot \
    YARN_CACHE_FOLDER=/root/.yarn-chatbot \
    yarn install --frozen-lockfile

# 3. Builder Stage: 소스 코드를 복사하고 빌드 수행
FROM installer-chatbot AS builder-chatbot
WORKDIR /app

# pruner 단계의 실제 소스 코드 파일 복사
COPY --from=pruner-chatbot /app/chatbot-out/full/ .

ENV NEXT_TELEMETRY_DISABLED=1

# 테넌트별 브랜딩 값. NEXT_PUBLIC_ 변수는 빌드 시점에 클라이언트 번들로 인라인되므로
# build arg로 받아 빌드 전에 ENV 로 노출해야 한다. (compose 의 ${TENANT_NAME} 주입)
ARG NEXT_PUBLIC_TENANT_NAME
ENV NEXT_PUBLIC_TENANT_NAME=${NEXT_PUBLIC_TENANT_NAME}

# 빌드 시 Next.js 캐시 마운트 적용 및 Turborepo 캐시 활용
RUN --mount=type=cache,target=/app/apps/chatbot/.next/cache \
    yarn turbo run build --filter=chatbot...

# 4. Runner Stage: 프로덕션 이미지 실행 단계
FROM base AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

RUN addgroup --system --gid 1001 nodejs
RUN adduser --system --uid 1001 nextjs

COPY --from=builder-chatbot /app/apps/chatbot/public ./apps/chatbot/public
COPY --from=builder-chatbot --chown=nextjs:nodejs /app/apps/chatbot/.next/standalone ./
COPY --from=builder-chatbot --chown=nextjs:nodejs /app/apps/chatbot/.next/static ./apps/chatbot/.next/static

USER nextjs

EXPOSE 3000
ENV PORT=3000
ENV HOSTNAME="0.0.0.0"

CMD ["sh", "-c", "exec node apps/chatbot/server.js"]
