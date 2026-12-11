import { adaptSettlementFacilities } from '@/utils/settlementDatamart.mjs'
import { loadBoundaries } from '@/utils/boundaries'
import { datamartError } from './errors.mjs'

async function request(path) {
  const response = await fetch(path, { credentials: 'same-origin', cache: 'no-store' })
  if (!response.ok) throw await datamartError(response)
  return response.json()
}

export default { visualSettlement: {
  getBoundaries: loadBoundaries,
  getDataset: () => request('/api/datamart/settlement.json'),
  getFacilities: () => request('/api/datamart/facilities.json?service=settlement').then(adaptSettlementFacilities),
} }
