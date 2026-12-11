import { dehydrate, HydrationBoundary, QueryClient } from '@tanstack/react-query'
import { z } from 'zod'

import { adminServerGet } from '@/infrastructure/http/server'
import { KpiOverviewSchema, KpiUserMetricsSchema, TokenUsageSchema } from '@/kpi/types'
import { ExternalLinkSchema } from '@/observability/types'

import DashboardClient from './dashboard-client'

const dashboardQueries = [
  {
    key: ['kpi', 'overview'],
    path: '/kpis/overview',
    parse: (value: unknown) => KpiOverviewSchema.parse(value),
  },
  {
    key: ['kpi', 'users'],
    path: '/kpis/users',
    parse: (value: unknown) => KpiUserMetricsSchema.parse(value),
  },
  {
    key: ['kpi', 'datasource-stats'],
    path: '/datasources/stats',
    parse: (value: unknown) => value,
  },
  {
    key: ['kpi', 'token-usage'],
    path: '/token-usage',
    parse: (value: unknown) => TokenUsageSchema.parse(value),
  },
  {
    key: ['system', 'health-ready'],
    path: '/health/ready',
    parse: (value: unknown) => value,
  },
  {
    key: ['observability', 'links'],
    path: '/observability/links',
    parse: (value: unknown) =>
      z.array(ExternalLinkSchema).parse((value as { links?: unknown }).links),
  },
] as const

export default async function DashboardPage() {
  const queryClient = new QueryClient()

  await Promise.all(
    dashboardQueries.map(async ({ key, path, parse }) => {
      try {
        queryClient.setQueryData(key, parse(await adminServerGet<unknown>(path)))
      } catch {
        // 한 서비스의 장애가 dashboard 전체 SSR을 막지 않도록 client query에 복구를 맡긴다.
      }
    })
  )

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <DashboardClient />
    </HydrationBoundary>
  )
}
