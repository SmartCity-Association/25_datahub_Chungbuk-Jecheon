import {
  KpiOverviewResponse,
  KpiUserMetrics,
  KpiPublicDataMetrics,
  KpiCompletedEventMetrics,
  TokenUsage,
} from '../types'

export interface KpiApi {
  getOverview(): Promise<KpiOverviewResponse>
  getUsers(): Promise<KpiUserMetrics>
  getDataIntegrations(): Promise<KpiPublicDataMetrics>
  getSettlementInfo(): Promise<KpiCompletedEventMetrics>
  getTourism(): Promise<KpiCompletedEventMetrics>
  getDatasourceStats(): Promise<any>
  getTokenUsage(): Promise<TokenUsage>
  exportCsv(): Promise<void>
}

