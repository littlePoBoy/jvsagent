// @vitest-environment jsdom

import { createApp, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { JWebPlayerOptions, VideoPlayerRecord } from '../types'
import VideoPlayer from './VideoPlayer.vue'

const video: VideoPlayerRecord = {
  playUrl: 'wss://video.example.com/live?token=abc',
  mode: 'live',
  deviceSn: 'camera-001',
  channelId: 0,
  toolCallId: 'call-1',
}

interface TestJWebPlayer {
  options: JWebPlayerOptions
  listeners: Map<string, Array<(value?: unknown) => void>>
  Play: ReturnType<typeof vi.fn>
  FullScreen: ReturnType<typeof vi.fn>
  Stop: ReturnType<typeof vi.fn>
  Destroy: ReturnType<typeof vi.fn>
}

function emit(instance: TestJWebPlayer, event: string, value?: unknown) {
  for (const listener of [...(instance.listeners.get(event) ?? [])]) {
    listener(value)
  }
}

afterEach(() => {
  vi.restoreAllMocks()
  delete window.JWebPlayer
  document.body.innerHTML = ''
})

describe('VideoPlayer', () => {
  it('等待 codec_loaded 后播放，卸载时释放播放器', async () => {
    const instances: TestJWebPlayer[] = []

    class FakeJWebPlayer {
      options: JWebPlayerOptions
      listeners = new Map<string, Array<(value?: unknown) => void>>()
      Play = vi.fn(async () => {})
      FullScreen = vi.fn()
      Stop = vi.fn()
      Destroy = vi.fn(async () => {})

      constructor(options: JWebPlayerOptions) {
        this.options = options
        instances.push(this as unknown as TestJWebPlayer)
      }

      on(event: string, listener: (value?: unknown) => void) {
        this.listeners.set(event, [...(this.listeners.get(event) ?? []), listener])
      }

      once(event: string, listener: (value?: unknown) => void) {
        this.on(event, listener)
      }
    }

    window.JWebPlayer = FakeJWebPlayer
    const root = document.createElement('div')
    document.body.append(root)

    const app = createApp(VideoPlayer, { video })
    app.mount(root)
    await nextTick()

    expect(instances).toHaveLength(1)
    expect(instances[0].options.prefixPath).toBe('/websdk/')
    expect(instances[0].options.container).toBe(
      root.querySelector('.video-player-container'),
    )
    expect(instances[0].Play).not.toHaveBeenCalled()

    emit(instances[0], 'codec_loaded')
    await nextTick()
    await nextTick()

    expect(instances[0].Play).toHaveBeenCalledWith({
      url: video.playUrl,
      deviceName: video.deviceSn,
    })
    await Promise.resolve()
    await nextTick()

    const fullscreenButton = root.querySelector<HTMLButtonElement>('.video-fullscreen-button')
    expect(fullscreenButton).not.toBeNull()
    expect(fullscreenButton?.getAttribute('aria-label')).toBe('全屏或退出全屏')
    fullscreenButton?.click()
    expect(instances[0].FullScreen).toHaveBeenCalledOnce()

    app.unmount()
    expect(instances[0].Stop).toHaveBeenCalledOnce()
    expect(instances[0].Destroy).toHaveBeenCalledOnce()
  })

  it('WebSDK 未加载时显示错误状态', async () => {
    const root = document.createElement('div')
    document.body.append(root)

    const app = createApp(VideoPlayer, { video })
    app.mount(root)
    await nextTick()

    expect(root.textContent).toContain('视频播放组件未加载')
    app.unmount()
  })

  it('播放失败时显示 SDK 的具体错误', async () => {
    const instances: TestJWebPlayer[] = []

    class FailingJWebPlayer {
      options: JWebPlayerOptions
      listeners = new Map<string, Array<(value?: unknown) => void>>()
      Play = vi.fn(async () => {
        throw new Error('播放地址已过期')
      })
      FullScreen = vi.fn()
      Stop = vi.fn()
      Destroy = vi.fn(async () => {})

      constructor(options: JWebPlayerOptions) {
        this.options = options
        instances.push(this as unknown as TestJWebPlayer)
      }

      on(event: string, listener: (value?: unknown) => void) {
        this.listeners.set(event, [...(this.listeners.get(event) ?? []), listener])
      }

      once(event: string, listener: (value?: unknown) => void) {
        this.on(event, listener)
      }
    }

    window.JWebPlayer = FailingJWebPlayer
    const root = document.createElement('div')
    document.body.append(root)

    const app = createApp(VideoPlayer, { video })
    app.mount(root)
    await nextTick()

    emit(instances[0], 'codec_loaded')
    await nextTick()
    await Promise.resolve()
    await nextTick()

    expect(root.textContent).toContain('播放地址已过期')
    app.unmount()
  })
})
