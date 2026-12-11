import { AdminChatToken, LogoutResponse, Me } from '../types'

export interface AuthApi {
  getMe(): Promise<Me>
  logout(): Promise<LogoutResponse>
  issueAdminChatToken(): Promise<AdminChatToken>
  refreshAdminChatToken(): Promise<AdminChatToken>
  logoutAdminChat(): Promise<void>
}
