import { ExternalLink } from '../types'

export interface ObservabilityApi {
  getLinks(): Promise<ExternalLink[]>
}
