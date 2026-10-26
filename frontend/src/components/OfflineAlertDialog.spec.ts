// @vitest-environment jsdom

import { createApp, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

import OfflineAlertDialog from './OfflineAlertDialog.vue'
import type { AlarmMessage } from '../types'

const alert: AlarmMessage = {
  id: 'message-1',
  event_id: 'event-1',
  message_type: 'device_alarm_message',
  alarm_time: '2026-10-26T10:00:00+08:00',
  device_sn: 'camera-1',
  device_name: '大厅摄像头',
  channel_id: '1',
  alarm_type: 'offline',
  alarm_status: 'start',
  message_data: { alarmType: 'offline' },
  received_at: '2026-10-26T10:00:01+08:00',
}

afterEach(() => {
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

describe('设备离线弹窗', () => {
  it('展示设备信息并发出关闭和查看操作', async () => {
    const onClose = vi.fn()
    const onView = vi.fn()
    const root = document.createElement('div')
    document.body.append(root)

    const app = createApp(OfflineAlertDialog, {
      alert,
      onClose,
      onView,
    })
    app.mount(root)
    await nextTick()

    expect(root.querySelector('[role="alertdialog"]')).not.toBeNull()
    expect(root.textContent).toContain('设备离线')
    expect(root.textContent).toContain('大厅摄像头')
    expect(root.textContent).toContain('camera-1')

    root.querySelector<HTMLButtonElement>('.offline-alert-close')?.click()
    root.querySelector<HTMLButtonElement>('.offline-alert-view')?.click()

    expect(onClose).toHaveBeenCalledOnce()
    expect(onView).toHaveBeenCalledOnce()
    app.unmount()
  })

  it('展示设备上线信息', async () => {
    const root = document.createElement('div')
    document.body.append(root)

    const app = createApp(OfflineAlertDialog, {
      alert: {
        ...alert,
        message_type: 'device_login_message',
      },
    })
    app.mount(root)
    await nextTick()

    expect(root.textContent).toContain('设备上线')
    expect(root.textContent).toContain('上线时间')
    app.unmount()
  })
})
