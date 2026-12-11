import { apiClient } from '@/infrastructure/http/client'

import { KpiApi } from './interface-kpi-api'
import {
  KpiOverviewSchema,
  KpiOverviewResponse,
  KpiUserMetricsSchema,
  KpiUserMetrics,
  KpiPublicDataMetricsSchema,
  KpiPublicDataMetrics,
  KpiCompletedEventMetricsSchema,
  KpiCompletedEventMetrics,
  TokenUsageSchema,
  TokenUsage,
} from '../types'

export class KpiApiAdapter implements KpiApi {
  async getOverview(): Promise<KpiOverviewResponse> {
    const res = await apiClient.get('/kpis/overview')
    return KpiOverviewSchema.parse(res.data)
  }

  async getUsers(): Promise<KpiUserMetrics> {
    const res = await apiClient.get('/kpis/users')
    return KpiUserMetricsSchema.parse(res.data)
  }

  async getDataIntegrations(): Promise<KpiPublicDataMetrics> {
    const res = await apiClient.get('/kpis/data-integrations')
    return KpiPublicDataMetricsSchema.parse(res.data)
  }

  async getSettlementInfo(): Promise<KpiCompletedEventMetrics> {
    const res = await apiClient.get('/kpis/settlement-info')
    return KpiCompletedEventMetricsSchema.parse(res.data)
  }

  async getTourism(): Promise<KpiCompletedEventMetrics> {
    const res = await apiClient.get('/kpis/tourism')
    return KpiCompletedEventMetricsSchema.parse(res.data)
  }

  async getDatasourceStats(): Promise<any> {
    const res = await apiClient.get('/datasources/stats')
    return res.data
  }

  async getTokenUsage(): Promise<TokenUsage> {
    const res = await apiClient.get('/token-usage')
    return TokenUsageSchema.parse(res.data)
  }

  async exportCsv(): Promise<void> {
    const res = await apiClient.get('/kpis/export', {
      params: { format: 'csv' },
      responseType: 'blob',
    })
    
    // 파일 다운로드 브라우저 처리 로직
    const blob = new Blob([res.data], { type: 'text/csv' })
    const url = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    // Content-Disposition 헤더에서 파일명을 추출할 수도 있지만, 우선 기본값 사용
    link.setAttribute('download', `kpi-export-${new Date().toISOString().slice(0,10)}.csv`)
    document.body.appendChild(link)
    link.click()
    link.parentNode?.removeChild(link)
    window.URL.revokeObjectURL(url)
  }
}

