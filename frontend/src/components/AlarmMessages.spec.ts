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
  alarm_type_summary: [
    { alarm_type: 'motion', count: 28 },
    { alarm_type: 'offline', count: 11 },
    { alarm_type: '', count: 2 },
  ],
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

    expect(root.textContent).toContain('消息列表')
    expect(root.textContent).toContain('大厅摄像头')
    expect(root.querySelector('.alarms-content')?.firstElementChild).toBe(
      root.querySelector('.alarm-summary-section'),
    )
    expect(root.querySelector('table.alarm-table')).not.toBeNull()
    expect(root.querySelectorAll('.alarm-table th')).toHaveLength(6)
    expect(root.querySelectorAll('.alarm-summary-card')).toHaveLength(3)
    expect(root.textContent).not.toContain('未分类')
    expect(
      root.querySelector('.alarm-summary-card strong')?.textContent?.trim(),
    ).toBe('28')
    expect(fetchAlarmMessages).toHaveBeenCalledWith(
      'http://localhost:8000',
      '',
      1,
      10,
    )
    expect(root.textContent).toContain('共 41 条消息')
    expect(root.textContent).toContain('第 1 / 5 页')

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
      10,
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
      10,
    )
    app.unmount()
  })

  it('报警类型展示 online 和 offline', async () => {
    vi.mocked(fetchAlarmMessages).mockResolvedValue({
      ...response,
      messages: [
        {
          ...message,
          message_type: 'device_login_message',
          alarm_type: '',
        },
        {
          ...message,
          id: 'message-2',
          event_id: 'event-2',
          message_type: 'device_logout_message',
          alarm_type: '',
        },
      ],
      alarm_types: [],
      alarm_type_summary: [
        { alarm_type: 'online', count: 1 },
        { alarm_type: 'offline', count: 1 },
      ],
      total: 2,
    })

    const root = document.createElement('div')
    document.body.append(root)
    const app = createApp(AlarmMessages, {
      apiBaseUrl: 'http://localhost:8000',
    })
    app.mount(root)
    await Promise.resolve()
    await nextTick()

    const labels = Array.from(root.querySelectorAll('.alarm-type')).map(
      (element) => element.textContent?.trim(),
    )
    expect(labels).toEqual(['online', 'offline'])
    expect(root.textContent).toContain('online')
    expect(root.textContent).toContain('offline')
    app.unmount()
  })
})
