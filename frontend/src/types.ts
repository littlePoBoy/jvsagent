export type ToolStatus = 'running' | 'complete' | 'error'

export interface ToolCall {
  id: string
  name: string
  status: ToolStatus
  detail?: string
}

export interface SnapshotImage {
  url: string
  deviceSn: string
  toolCallId: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  reasoningContent?: string
  tools?: ToolCall[]
  images?: SnapshotImage[]
  status?: 'streaming' | 'complete' | 'error'
}

export interface ConversationSummary {
  conversation_id: string
  title: string
  created_at: string
}

export interface ConversationHistoryMessage {
  role: 'user' | 'assistant'
  content: string
  timestamp: string
}

export interface ConversationHistory {
  conversation_id: string
  messages: ConversationHistoryMessage[]
}

export interface DeviceListItem {
  deviceState?: number
  [key: string]: unknown
}

export interface DeviceListResponse {
  total: number
  page: number
  items: DeviceListItem[]
}

export interface StreamEvent {
  event: string
  data: Record<string, unknown>
}
