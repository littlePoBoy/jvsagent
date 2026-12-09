// @vitest-environment jsdom

import { createApp, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import Root from './Root.vue'
import { fetchAuthStatus, login } from './composables/useAuth'

vi.mock('./App.vue', () => ({
  default: { name: 'App', template: '<div class="app-shell">app</div>' },
}))

vi.mock('./composables/useAuth', () => ({
  fetchAuthStatus: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
}))

function mountRoot() {
  const root = document.createElement('div')
  document.body.append(root)
  const app = createApp(Root)
  app.mount(root)
  return { app, root }
}

beforeEach(() => {
  vi.mocked(fetchAuthStatus).mockResolvedValue({ authenticated: false, enabled: true })
  vi.mocked(login).mockResolvedValue({ authenticated: true, enabled: true })
})

afterEach(() => {
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

describe('访问密码拦截', () => {
  it('未登录时显示登录页，输入密码后进入应用', async () => {
    const { app, root } = mountRoot()

    await vi.waitFor(() => expect(root.querySelector('#access-password')).not.toBeNull())
    expect(root.querySelector('.app-shell')).toBeNull()

    const input = root.querySelector<HTMLInputElement>('#access-password')!
    input.value = 'secret-password'
    input.dispatchEvent(new Event('input'))
    await nextTick()

    root
      .querySelector('form')!
      .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))

    await vi.waitFor(() => expect(root.querySelector('.app-shell')).not.toBeNull())
    expect(login).toHaveBeenCalledWith('secret-password')
    app.unmount()
  })

  it('已有有效会话时直接进入应用', async () => {
    vi.mocked(fetchAuthStatus).mockResolvedValue({ authenticated: true, enabled: true })
    const { app, root } = mountRoot()

    await vi.waitFor(() => expect(root.querySelector('.app-shell')).not.toBeNull())
    expect(root.querySelector('#access-password')).toBeNull()
    app.unmount()
  })

  it('接口返回 401 时退回登录页', async () => {
    vi.mocked(fetchAuthStatus).mockResolvedValue({ authenticated: true, enabled: true })
    const { app, root } = mountRoot()

    await vi.waitFor(() => expect(root.querySelector('.app-shell')).not.toBeNull())
    window.dispatchEvent(new Event('jvs:unauthorized'))

    await vi.waitFor(() => expect(root.querySelector('#access-password')).not.toBeNull())
    app.unmount()
  })
})
