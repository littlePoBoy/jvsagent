import { afterEach, describe, expect, it, vi } from 'vitest'

import { fetchConversationHistory, fetchConversations } from './useConversations'

afterEach(() => vi.unstubAllGlobals())

describe('会话接口', () => {
  it('获取会话标题列表', async () => {
    const conversations = [
      {
        conversation_id: 'conversation-1',
        title: '查看 camera-001 状态',
        created_at: '2026-08-25T09:00:00',
      },
    ]
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ conversations }), { status: 200 }),
      ),
    )

    await expect(fetchConversations('http://localhost:8000')).resolves.toEqual(conversations)
  })

  it('获取已选会话的历史消息', async () => {
    const history = {
      conversation_id: 'conversation-1',
      messages: [{ role: 'user', content: '查看设备状态', timestamp: '2026-08-25T09:00:00' }],
    }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify(history), { status: 200 })),
    )

    await expect(
      fetchConversationHistory('http://localhost:8000', 'conversation-1'),
    ).resolves.toEqual(history)
  })

  it('会话接口失败时显示状态码', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 500 })))

    await expect(fetchConversations('http://localhost:8000')).rejects.toThrow('请求失败（500）')
  })
})
