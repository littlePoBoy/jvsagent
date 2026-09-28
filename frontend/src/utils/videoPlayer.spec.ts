import { describe, expect, it } from 'vitest'

import { readVideoPlayer } from './videoPlayer'

describe('视频播放事件解析', () => {
  it('解析实况 WSS 播放地址并使用默认通道', () => {
    expect(
      readVideoPlayer(
        {
          mode: 'live',
          device_sn: 'camera-001',
          play_url: 'wss://video.example.com/live?token=abc',
        },
        'call-1',
      ),
    ).toEqual({
      playUrl: 'wss://video.example.com/live?token=abc',
      mode: 'live',
      deviceSn: 'camera-001',
      channelId: 0,
      startTime: undefined,
      endTime: undefined,
      toolCallId: 'call-1',
    })
  })

  it('解析回放地址和时间范围', () => {
    expect(
      readVideoPlayer(
        {
          mode: 'playback',
          device_sn: 'camera-002',
          channel_id: 3,
          play_url: 'wss://video.example.com/playback?token=abc',
          start_time: '2026-09-28 10:00:00',
          end_time: '2026-09-28 11:00:00',
        },
        'call-2',
      ),
    ).toEqual({
      playUrl: 'wss://video.example.com/playback?token=abc',
      mode: 'playback',
      deviceSn: 'camera-002',
      channelId: 3,
      startTime: '2026-09-28 10:00:00',
      endTime: '2026-09-28 11:00:00',
      toolCallId: 'call-2',
    })
  })

  it('拒绝非 WSS 或无效播放地址', () => {
    expect(
      readVideoPlayer({ play_url: 'ws://video.example.com/live' }, 'call-1'),
    ).toBeNull()
    expect(
      readVideoPlayer({ play_url: 'https://video.example.com/live' }, 'call-2'),
    ).toBeNull()
    expect(readVideoPlayer({ play_url: 'not-a-url' }, 'call-3')).toBeNull()
  })

  it('忽略无效通道号并回退到通道零', () => {
    expect(
      readVideoPlayer(
        {
          mode: 'live',
          channel_id: -1,
          play_url: 'wss://video.example.com/live',
        },
        'call-4',
      )?.channelId,
    ).toBe(0)
  })
})
