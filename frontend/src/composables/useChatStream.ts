import { apiFetch } from '../utils/apiFetch'
import type { StreamEvent, TraceContext } from '../types'

interface ParsedFrames {
  events: StreamEvent[]
  remainder: string
}

interface StreamChatOptions {
  apiBaseUrl: string
  message: string
  conversationId: string | null
  onEvent: (event: StreamEvent) => void
  onTraceContext?: (context: TraceContext) => void
  signal?: AbortSignal
}

interface ApprovalDecisionOptions {
  apiBaseUrl: string
  approvalId: string
  decision: 'approve' | 'reject'
  deviceSn: string
  onEvent: (event: StreamEvent) => void
  signal?: AbortSignal
}

export function readConversationId(value: unknown): string | null {
  return typeof value === 'string' && value.length > 0 ? value : null
}

export function readTraceContext(event: StreamEvent): TraceContext | null {
  if (event.event !== 'done') {
    return null
  }
  const runId = readConversationId(event.data.run_id)
  const traceId = readConversationId(event.data.trace_id)
  if (!runId || !traceId) {
    return null
  }
  const durationMs =
    typeof event.data.duration_ms === 'number' ? event.data.duration_ms : undefined
  return { runId, traceId, ...(durationMs === undefined ? {} : { durationMs }) }
}

export function parseSseFrames(buffer: string): ParsedFrames {
  const events: StreamEvent[] = []
  let remainder = buffer

  while (true) {
    const delimiterIndex = remainder.indexOf('\n\n')
    if (delimiterIndex === -1) {
      break
    }

    const frame = remainder.slice(0, delimiterIndex)
    remainder = remainder.slice(delimiterIndex + 2)

    const fields = new Map(
      frame
        .split('\n')
        .filter((line) => line.includes(':'))
        .map((line) => {
          const separatorIndex = line.indexOf(':')
          return [line.slice(0, separatorIndex), line.slice(separatorIndex + 1).trim()]
        }),
    )
    const event = fields.get('event')
    const data = fields.get('data')
    if (!event || !data) {
      continue
    }

    try {
      events.push({ event, data: JSON.parse(data) as Record<string, unknown> })
    } catch {
      // 忽略格式错误的帧，继续处理后续服务端事件。
    }
  }

  return { events, remainder }
}

async function consumeSseResponse(
  response: Response,
  onEvent: (event: StreamEvent) => void,
  onTraceContext?: (context: TraceContext) => void,
): Promise<void> {
  if (!response.body) {
    throw new Error('浏览器不支持流式响应')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) {
        break
      }

      buffer += decoder.decode(value, { stream: true })
      const parsed = parseSseFrames(buffer)
      buffer = parsed.remainder
      parsed.events.forEach((event) => {
        onEvent(event)
        const traceContext = readTraceContext(event)
        if (traceContext) {
          onTraceContext?.(traceContext)
        }
      })
    }

    const trailing = parseSseFrames(`${buffer}${decoder.decode()}\n\n`)
    trailing.events.forEach((event) => {
      onEvent(event)
      const traceContext = readTraceContext(event)
      if (traceContext) {
        onTraceContext?.(traceContext)
      }
    })
  } finally {
    reader.releaseLock()
  }
}

async function responseError(response: Response): Promise<Error> {
  try {
    const body = (await response.json()) as { detail?: string }
    return new Error(body.detail ?? `请求失败（${response.status}）`)
  } catch {
    return new Error(`请求失败（${response.status}）`)
  }
}

export async function streamChat(options: StreamChatOptions): Promise<void> {
  const response = await apiFetch(`${options.apiBaseUrl}/api/v1/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      message: options.message,
      conversation_id: options.conversationId,
    }),
    signal: options.signal,
  })

  if (!response.ok) {
    throw await responseError(response)
  }

  await consumeSseResponse(response, options.onEvent, options.onTraceContext)
}

export async function submitApprovalDecision(
  options: ApprovalDecisionOptions,
): Promise<void> {
  const response = await apiFetch(
    `${options.apiBaseUrl}/api/v1/approvals/${encodeURIComponent(options.approvalId)}/decision`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        decision: options.decision,
        device_sn: options.deviceSn,
      }),
      signal: options.signal,
    },
  )

  if (!response.ok) {
    throw await responseError(response)
  }

  await consumeSseResponse(response, options.onEvent)
}
