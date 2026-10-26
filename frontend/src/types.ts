export type ToolStatus = 'running' | 'waiting_approval' | 'complete' | 'error'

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

export interface VideoPlayerRecord {
  playUrl: string
  mode: 'live' | 'playback'
  deviceSn: string
  channelId: number
  startTime?: string
  endTime?: string
  toolCallId: string
}

export interface ApprovalRequest {
  approval_id: string
  action: string
  tool_name: string
  tool_call_id: string
  device_sn: string
  risk_level: string
  summary: string
  expires_at: string
  status: 'pending' | 'executing' | 'completed' | 'rejected' | 'failed' | 'expired'
}

export interface JWebPlayerOptions {
  container: HTMLElement
  prefixPath: string
}

export interface JWebPlayerInstance {
  on(event: string, listener: (value?: unknown) => void): void
  FullScreen(): void
  once(event: string, listener: (value?: unknown) => void): void
  Play(options: { url: string; deviceName?: string }): Promise<void>
  Stop(): void
  Destroy(): Promise<void>
}

export type JWebPlayerConstructor = new (
  options: JWebPlayerOptions,
) => JWebPlayerInstance

declare global {
  interface Window {
    JWebPlayer?: JWebPlayerConstructor
  }
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  reasoningContent?: string
  tools?: ToolCall[]
  images?: SnapshotImage[]
  videos?: VideoPlayerRecord[]
  approval?: ApprovalRequest
  status?: 'streaming' | 'waiting_approval' | 'complete' | 'error'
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
  deviceName?: string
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

export interface TraceContext {
  runId: string
  traceId: string
  durationMs?: number
}

export interface ScheduleDraft {
  title: string
  instructions: string
  schedule_expression: string
  schedule_display: string
  timezone: string
  needs_clarification: boolean
  clarification_question: string
  warnings: string[]
}

export interface ScheduledTask {
  id: string
  title: string
  instructions: string
  schedule: string
  status: 'active' | 'paused'
  created_at: string
  next_run_at?: string | null
  last_run_at?: string | null
  last_run?: ScheduledTaskRun | null
}

export interface ScheduledTaskRun {
  id: string
  task_id: string
  scheduled_for: string
  status: 'running' | 'succeeded' | 'failed' | 'blocked' | 'missed'
  started_at?: string | null
  finished_at?: string | null
  result_summary: string
  error: string
}

export type TaskFilter = 'active' | 'paused' | 'all'

export interface AlarmMessage {
  id: string
  event_id: string
  message_type: string
  alarm_time: string
  device_sn: string
  device_name: string
  channel_id: string
  alarm_type: string
  alarm_status: string
  message_data: Record<string, unknown>
  received_at: string
}

export interface AlarmTypeSummary {
  alarm_type: string
  count: number
}

export interface AlarmMessageListResponse {
  messages: AlarmMessage[]
  alarm_types: string[]
  alarm_type_summary: AlarmTypeSummary[]
  total: number
  page: number
  page_size: number
}
