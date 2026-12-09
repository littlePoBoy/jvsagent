import { apiFetch } from '../utils/apiFetch'
import type { ConversationHistory, ConversationSummary } from '../types'

async function fetchJson<T>(url: string): Promise<T> {
  const response = await apiFetch(url)
  if (!response.ok) {
    throw new Error(`请求失败（${response.status}）`)
  }
  return response.json() as Promise<T>
}

export async function fetchConversations(apiBaseUrl: string): Promise<ConversationSummary[]> {
  const response = await fetchJson<{ conversations: ConversationSummary[] }>(
    `${apiBaseUrl}/api/v1/conversations`,
  )
  return response.conversations
}

export function fetchConversationHistory(
  apiBaseUrl: string,
  conversationId: string,
): Promise<ConversationHistory> {
  return fetchJson<ConversationHistory>(
    `${apiBaseUrl}/api/v1/conversations/${conversationId}/history`,
  )
}
