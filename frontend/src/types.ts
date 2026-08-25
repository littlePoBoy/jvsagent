export type ToolStatus = 'running' | 'complete' | 'error'

export interface ToolCall {
  id: string
  name: string
  status: ToolStatus
  detail?: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  reasoningContent?: string
  tools?: ToolCall[]
  status?: 'streaming' | 'complete' | 'error'
}

export interface StreamEvent {
  event: string
  data: Record<string, unknown>
}
