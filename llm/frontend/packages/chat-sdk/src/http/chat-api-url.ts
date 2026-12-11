export function getChatApiUrl(): string | null {
  const url = process.env.CHAT_API_URL?.trim().replace(/\/+$/, '')
  return url || null
}
