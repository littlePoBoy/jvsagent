import { describe, expect, it } from 'vitest'

import { parseSseFrames, readConversationId } from './useChatStream'

describe('parseSseFrames', () => {
  it('保留不完整帧，并解析已完成的事件', () => {
    const result = parseSseFrames(
      'event: text\ndata: {"content":"你好"}\n\nevent: done\ndata: {"reply":"好',
    )

    expect(result.events).toEqual([{ event: 'text', data: { content: '你好' } }])
    expect(result.remainder).toBe('event: done\ndata: {"reply":"好')
  })

  it('忽略无效 JSON 事件，继续解析后续帧', () => {
    const result = parseSseFrames(
      'event: text\ndata: invalid\n\nevent: error\ndata: {"error":"请求失败"}\n\n',
    )

    expect(result.events).toEqual([
      { event: 'error', data: { error: '请求失败' } },
    ])
  })

  it('仅接受非空字符串会话 ID', () => {
    expect(readConversationId('conversation-1')).toBe('conversation-1')
    expect(readConversationId(undefined)).toBeNull()
    expect(readConversationId('')).toBeNull()
  })
})
