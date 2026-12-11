import { z } from 'zod'

import { apiClient } from '@/infrastructure/http/client'

import { ObservabilityApi } from './interface-observability-api'
import { ExternalLink, ExternalLinkSchema } from '../types'

export class ObservabilityApiAdapter implements ObservabilityApi {
  async getLinks(): Promise<ExternalLink[]> {
    const res = await apiClient.get('/observability/links')
    return z.array(ExternalLinkSchema).parse(res.data.links)
  }
}
