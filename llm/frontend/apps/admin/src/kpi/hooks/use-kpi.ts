import { useQuery, useMutation } from '@tanstack/react-query'

import { kpiService } from '../services'

export function useKpiOverview() {
  return useQuery({
    queryKey: ['kpi', 'overview'],
    queryFn: () => kpiService.getOverview(),
  })
}

export function useKpiUsers() {
  return useQuery({
    queryKey: ['kpi', 'users'],
    queryFn: () => kpiService.getUsers(),
  })
}

export function useDataIntegrations() {
  return useQuery({
    queryKey: ['kpi', 'data-integrations'],
    queryFn: () => kpiService.getDataIntegrations(),
  })
}

export function useSettlementInfo() {
  return useQuery({
    queryKey: ['kpi', 'settlement-info'],
    queryFn: () => kpiService.getSettlementInfo(),
  })
}

export function useTourism() {
  return useQuery({
    queryKey: ['kpi', 'tourism'],
    queryFn: () => kpiService.getTourism(),
  })
}

export function useExportKpiCsv() {
  return useMutation({
    mutationFn: () => kpiService.exportCsv(),
  })
}

export function useDatasourceStats() {
  return useQuery({
    queryKey: ['kpi', 'datasource-stats'],
    queryFn: () => kpiService.getDatasourceStats(),
  })
}

export function useTokenUsage() {
  return useQuery({
    queryKey: ['kpi', 'token-usage'],
    queryFn: () => kpiService.getTokenUsage(),
  })
}

