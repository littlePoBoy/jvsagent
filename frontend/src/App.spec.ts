// @vitest-environment jsdom

import { createApp, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from './App.vue'

vi.mock('./composables/useChatStream', () => ({
  readConversationId: vi.fn().mockReturnValue(null),
  streamChat: vi.fn(),
}))

vi.mock('./composables/useConversations', () => ({
  fetchConversationHistory: vi.fn(),
  fetchConversations: vi.fn().mockResolvedValue([]),
}))

vi.mock('./composables/useDevices', () => ({
  fetchDevices: vi.fn().mockResolvedValue({ total: 0, items: [] }),
}))

afterEach(() => {
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

describe('历史会话导航', () => {
  it('可以折叠和展开历史会话列表', async () => {
    const root = document.createElement('div')
    document.body.append(root)

    const app = createApp(App)
    app.mount(root)
    await nextTick()

    const toggle = root.querySelector<HTMLButtonElement>('.conversation-history-toggle')
    const list = root.querySelector<HTMLElement>('.conversation-history-list')

    expect(toggle).not.toBeNull()
    expect(list).not.toBeNull()
    expect(toggle?.getAttribute('aria-expanded')).toBe('true')
    expect(toggle?.querySelector('.conversation-history-toggle-icon')?.textContent?.trim()).toBe('>')
    expect(toggle?.querySelector('.conversation-history-toggle-icon')?.classList.contains('expanded')).toBe(true)
    expect(list?.style.display).not.toBe('none')

    toggle?.click()
    await nextTick()

    expect(toggle?.getAttribute('aria-expanded')).toBe('false')
    expect(toggle?.querySelector('.conversation-history-toggle-icon')?.textContent?.trim()).toBe('>')
    expect(toggle?.querySelector('.conversation-history-toggle-icon')?.classList.contains('expanded')).toBe(false)
    expect(list?.style.display).toBe('none')

    toggle?.click()
    await nextTick()

    expect(toggle?.getAttribute('aria-expanded')).toBe('true')
    expect(toggle?.querySelector('.conversation-history-toggle-icon')?.textContent?.trim()).toBe('>')
    expect(toggle?.querySelector('.conversation-history-toggle-icon')?.classList.contains('expanded')).toBe(true)
    expect(list?.style.display).not.toBe('none')

    app.unmount()
  })
})
