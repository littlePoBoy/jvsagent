import { afterEach, describe, expect, it, vi } from 'vitest'

import { createOfflineAlertStream } from './useOfflineAlerts'
import type { AlarmMessage } from '../types'

const message: AlarmMessage = {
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

class FakeEventSource {
  listeners = new Map<string, (event: MessageEvent<string>) => void>()
  close = vi.fn()
  url: string

  constructor(url: string) {
    this.url = url
  }

  addEventListener(type: string, listener: (event: MessageEvent<string>) => void) {
    this.listeners.set(type, listener)
  }

  emit(data: AlarmMessage, eventType = 'device_offline') {
    this.listeners.get(eventType)?.({
      data: JSON.stringify(data),
    } as MessageEvent<string>)
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('设备离线 SSE', () => {
  it('连接消息事件流并对重复事件去重', () => {
    const source = vi.fn(function EventSourceMock(url: string) {
      return new FakeEventSource(url)
    })
    vi.stubGlobal('EventSource', source)
    const onAlert = vi.fn()

    const stop = createOfflineAlertStream('http://localhost:8000', onAlert)
    const stream = source.mock.results[0].value as FakeEventSource

    expect(stream.url).toBe('http://localhost:8000/api/v1/messages/events')
    expect(source).toHaveBeenCalledWith(
      'http://localhost:8000/api/v1/messages/events',
      { withCredentials: true },
    )
    stream.emit(message)
    stream.emit(message)
    stream.emit(
      {
        ...message,
        id: 'message-2',
        event_id: 'event-2',
        message_type: 'device_login_message',
      },
      'device_online',
    )

    expect(onAlert).toHaveBeenCalledTimes(2)
    expect(onAlert).toHaveBeenNthCalledWith(1, message)
    expect(onAlert).toHaveBeenNthCalledWith(
      2,
      expect.objectContaining({
        event_id: 'event-2',
        message_type: 'device_login_message',
      }),
    )

    stop()
    expect(stream.close).toHaveBeenCalledOnce()
  })
})
