export function reportDashboardAccessError(status, service) {
  if ([401, 403].includes(status) && typeof window !== 'undefined') window.dispatchEvent(new CustomEvent('portal:dashboard-access-error', { detail: { status, service } }))
}

export function reportDashboardReady(service) {
  if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent('portal:dashboard-kpi', { detail: { service, eventType: 'dashboard_view' } }))
}

export function reportSettlementResult(condition) {
  if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent('portal:dashboard-kpi', { detail: { service: 'settlement', eventType: 'settlement_result_view', condition } }))
}
