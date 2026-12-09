import { afterEach, describe, expect, it, vi } from 'vitest'

import { fetchAlarmMessages } from './useAlarmMessages'
import type { AlarmMessageListResponse } from '../types'

const response: AlarmMessageListResponse = {
  messages: [],
  alarm_types: ['motion', 'offline'],
  alarm_type_summary: [
    { alarm_type: 'motion', count: 1 },
    { alarm_type: 'offline', count: 1 },
  ],
  total: 0,
  page: 1,
  page_size: 20,
}

afterEach(() => vi.unstubAllGlobals())

describe('报警消息接口', () => {
  it('按报警类型查询消息', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(new Response(JSON.stringify(response), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)

    await expect(
      fetchAlarmMessages('http://localhost:8000', 'motion & noise'),
    ).resolves.toEqual(response)
    expect(fetchMock).toHaveBeenCalledWith(
      'http://localhost:8000/api/v1/messages?page=1&page_size=20&alarm_type=motion+%26+noise',
      expect.objectContaining({ credentials: 'include' }),
    )
  })
})
