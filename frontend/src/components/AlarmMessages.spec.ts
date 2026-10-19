// @vitest-environment jsdom

import { createApp, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

import AlarmMessages from './AlarmMessages.vue'
import { fetchAlarmMessages } from '../composables/useAlarmMessages'
import type { AlarmMessage, AlarmMessageListResponse } from '../types'

vi.mock('../composables/useAlarmMessages', () => ({
  fetchAlarmMessages: vi.fn(),
}))

const message: AlarmMessage = {
  id: 'message-1',
  event_id: 'event-1',
  message_type: 'alarm',
  alarm_time: '2026-10-19T09:00:00+08:00',
  device_sn: 'camera-1',
  device_name: '大厅摄像头',
  channel_id: '1',
  alarm_type: 'motion',
  alarm_status: 'active',
  message_data: { deviceSn: 'camera-1' },
  received_at: '2026-10-19T09:00:01+08:00',
}

const response: AlarmMessageListResponse = {
  messages: [message],
  alarm_types: ['motion', 'offline'],
  total: 41,
  page: 1,
  page_size: 20,
}

afterEach(() => {
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

describe('报警消息页面', () => {
  it('展示报警消息并按报警类型筛选', async () => {
    vi.mocked(fetchAlarmMessages).mockResolvedValue(response)

    const root = document.createElement('div')
    document.body.append(root)
    const app = createApp(AlarmMessages, {
      apiBaseUrl: 'http://localhost:8000',
    })
    app.mount(root)
    await Promise.resolve()
    await nextTick()

    expect(root.textContent).toContain('报警消息')
    expect(root.textContent).toContain('大厅摄像头')
    expect(root.querySelector('table.alarm-table')).not.toBeNull()
    expect(root.querySelectorAll('.alarm-table th')).toHaveLength(8)
    expect(fetchAlarmMessages).toHaveBeenCalledWith(
      'http://localhost:8000',
      '',
      1,
      20,
    )
    expect(root.textContent).toContain('共 41 条消息')
    expect(root.textContent).toContain('第 1 / 3 页')

    const select = root.querySelector<HTMLSelectElement>('.alarm-filter select')
    expect(select).not.toBeNull()
    select!.value = 'offline'
    select!.dispatchEvent(new Event('change'))
    await Promise.resolve()
    await nextTick()

    expect(fetchAlarmMessages).toHaveBeenLastCalledWith(
      'http://localhost:8000',
      'offline',
      1,
      20,
    )

    const nextPage = Array.from(root.querySelectorAll('button')).find(
      (button) => button.textContent?.trim() === '下一页',
    )
    nextPage?.click()
    await Promise.resolve()
    await nextTick()

    expect(fetchAlarmMessages).toHaveBeenLastCalledWith(
      'http://localhost:8000',
      'offline',
      2,
      20,
    )
    app.unmount()
  })
})
