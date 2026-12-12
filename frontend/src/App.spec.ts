// @vitest-environment jsdom

import { createApp, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from './App.vue'
import { streamChat, submitApprovalDecision } from './composables/useChatStream'
import { fetchConversationHistory, fetchConversations } from './composables/useConversations'
import { fetchDevices } from './composables/useDevices'
import { createOfflineAlertStream } from './composables/useOfflineAlerts'
import { createScheduledTask, previewScheduledTask } from './composables/useScheduledTasks'

vi.mock('./composables/useChatStream', () => ({
  readConversationId: vi.fn().mockReturnValue(null),
  streamChat: vi.fn(),
  submitApprovalDecision: vi.fn(),
}))

vi.mock('./composables/useConversations', () => ({
  fetchConversationHistory: vi.fn(),
  fetchConversations: vi.fn().mockResolvedValue([]),
}))

vi.mock('./composables/useDevices', () => ({
  fetchDevices: vi.fn().mockResolvedValue({ total: 0, items: [] }),
}))

vi.mock('./composables/useOfflineAlerts', () => ({
  createOfflineAlertStream: vi.fn(() => vi.fn()),
}))

vi.mock('./composables/useScheduledTasks', () => ({
  fetchScheduledTasks: vi.fn().mockResolvedValue([]),
  previewScheduledTask: vi.fn(),
  createScheduledTask: vi.fn(),
  setScheduledTaskStatus: vi.fn(),
  deleteScheduledTask: vi.fn(),
}))

const scheduleDraft = {
  title: '设备状态汇总',
  instructions: '汇总在线和离线设备',
  schedule_expression: '0 9 * * *',
  schedule_display: '每天 09:00',
  timezone: 'Asia/Shanghai',
  needs_clarification: false,
  clarification_question: '',
  warnings: [],
}

const scheduledTask = {
  id: 'task-1',
  title: '每天早上 9 点汇总在线和离线设备',
  instructions: '每天早上 9 点汇总在线和离线设备，并发送状态简报。',
  schedule: '每天 09:00',
  status: 'active' as const,
  created_at: '2026-10-08T09:00:00+08:00',
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.clearAllMocks()
  Reflect.deleteProperty(HTMLElement.prototype, 'scrollTo')
  localStorage.clear()
  document.body.innerHTML = ''
})

describe('设备离线提醒', () => {
  it('在当前页面展示设备离线弹窗', async () => {
    vi.mocked(createOfflineAlertStream).mockImplementation((_apiBaseUrl, onAlert) => {
      onAlert({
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
      })
      return vi.fn()
    })

    const root = document.createElement('div')
    document.body.append(root)
    const app = createApp(App)
    app.mount(root)
    await nextTick()

    expect(root.querySelector('.offline-alert-dialog')).not.toBeNull()
    expect(root.textContent).toContain('设备离线')
    expect(root.textContent).toContain('大厅摄像头')
    app.unmount()
  })
})

describe('历史会话导航', () => {
  it('从其他功能页点击当前会话可以返回对话页', async () => {
    vi.mocked(fetchConversations).mockResolvedValueOnce([
      {
        conversation_id: 'conv-1',
        title: '@12221S8GAR8Y 查询设备信息',
        created_at: '2026-12-12T10:00:00+08:00',
      },
    ])
    vi.mocked(fetchConversationHistory).mockResolvedValueOnce({
      conversation_id: 'conv-1',
      messages: [
        { role: 'user', content: '查询设备信息', timestamp: '2026-12-12T10:00:00+08:00' },
      ],
    })

    const root = document.createElement('div')
    document.body.append(root)
    Object.defineProperty(HTMLElement.prototype, 'scrollTo', {
      configurable: true,
      value: vi.fn(),
    })
    const app = createApp(App)
    app.mount(root)
    await Promise.resolve()
    await nextTick()
    await Promise.resolve()
    await nextTick()

    // 打开历史会话，进入对话页。
    root.querySelector<HTMLButtonElement>('.conversation-item')?.click()
    await Promise.resolve()
    await nextTick()
    await Promise.resolve()
    await nextTick()
    expect(root.querySelector('.chat-panel')).not.toBeNull()

    // 切到定时任务页。
    root.querySelector<HTMLButtonElement>('.sidebar-menu-item')?.click()
    await nextTick()
    expect(root.querySelector('.tasks-panel')).not.toBeNull()
    expect(root.querySelector('.chat-panel')).toBeNull()

    // 再次点击当前会话，应回到对话页而不是停留在定时任务页。
    root.querySelector<HTMLButtonElement>('.conversation-item')?.click()
    await nextTick()
    expect(root.querySelector('.chat-panel')).not.toBeNull()
    expect(root.querySelector('.tasks-panel')).toBeNull()

    app.unmount()
  })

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

  it('展示敏感操作确认卡片并提交审批', async () => {
    vi.mocked(streamChat).mockImplementation(async ({ onEvent }) => {
      onEvent({
        event: 'tool_start',
        data: { tool_call_id: 'call-reboot', tool_name: 'reboot_device' },
      })
      onEvent({
        event: 'approval_required',
        data: {
          approval_id: 'approval-1',
          action: 'device_reboot',
          tool_name: 'reboot_device',
          tool_call_id: 'call-reboot',
          device_sn: 'camera-001',
          risk_level: 'high',
          summary: '重启设备',
          expires_at: '2026-09-29T18:00:00Z',
        },
      })
    })
    vi.mocked(submitApprovalDecision).mockImplementation(async ({ onEvent }) => {
      onEvent({
        event: 'tool_complete',
        data: {
          tool_call_id: 'call-reboot',
          tool_name: 'reboot_device',
          content: '设备 camera-001 的重启指令已下发。',
        },
      })
      onEvent({
        event: 'done',
        data: { conversation_id: 'conversation-1', reply: '已下发' },
      })
    })

    const root = document.createElement('div')
    document.body.append(root)
    Object.defineProperty(HTMLElement.prototype, 'scrollTo', {
      configurable: true,
      value: vi.fn(),
    })
    const app = createApp(App)
    app.mount(root)
    await nextTick()

    const input = root.querySelector<HTMLTextAreaElement>('#chat-input')
    const form = root.querySelector<HTMLFormElement>('.composer form')
    input!.value = '重启 camera-001'
    input!.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    form!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await nextTick()
    await Promise.resolve()

    expect(root.querySelector('.approval-card')).not.toBeNull()
    expect(root.textContent).toContain('设备 SN：camera-001')

    root.querySelector<HTMLButtonElement>('.approval-confirm')?.click()
    await nextTick()
    await Promise.resolve()

    expect(submitApprovalDecision).toHaveBeenCalledWith(
      expect.objectContaining({
        approvalId: 'approval-1',
        decision: 'approve',
        deviceSn: 'camera-001',
      }),
    )
    app.unmount()
  })
})

describe('巡检快照预览', () => {
  it('工具过程下方展示快照，并支持双击预览', async () => {
    vi.mocked(streamChat).mockImplementation(async ({ onEvent }) => {
      onEvent({
        event: 'tool_start',
        data: { tool_call_id: 'call-snapshot', tool_name: 'inspect_device_scene' },
      })
      onEvent({
        event: 'tool_complete',
        data: { tool_call_id: 'call-snapshot', content: '抓图完成' },
      })
      onEvent({
        event: 'snapshot',
        data: {
          tool_call_id: 'call-snapshot',
          image_url: 'https://images.example.com/snapshot.png',
          device_sn: 'camera-001',
        },
      })
    })

    const root = document.createElement('div')
    document.body.append(root)
    Object.defineProperty(HTMLElement.prototype, 'scrollTo', {
      configurable: true,
      value: vi.fn(),
    })
    const app = createApp(App)
    app.mount(root)
    await nextTick()

    const input = root.querySelector<HTMLTextAreaElement>('#chat-input')
    const form = root.querySelector<HTMLFormElement>('.composer form')
    input!.value = '巡检 camera-001'
    input!.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    form!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await nextTick()
    await Promise.resolve()
    await nextTick()

    const toolProcess = root.querySelector<HTMLElement>('details.tool-process')
    const snapshotList = root.querySelector<HTMLElement>('.snapshot-list')
    expect(toolProcess).not.toBeNull()
    expect(snapshotList).not.toBeNull()
    expect(
      toolProcess!.compareDocumentPosition(snapshotList!) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBe(Node.DOCUMENT_POSITION_FOLLOWING)

    const snapshot = root.querySelector<HTMLImageElement>('.snapshot img')
    expect(snapshot).not.toBeNull()
    snapshot!.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }))
    await nextTick()

    const preview = root.querySelector<HTMLDivElement>('.snapshot-preview-overlay')
    const previewImage = preview?.querySelector<HTMLImageElement>('img')
    expect(preview).not.toBeNull()
    expect(previewImage?.src).toBe('https://images.example.com/snapshot.png')

    previewImage!.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }))
    await nextTick()

    expect(root.querySelector('.snapshot-preview-overlay')).toBeNull()
    app.unmount()
  })
})

describe('Agent 思考过程', () => {
  it('默认折叠思考过程，仅显示思考效果', async () => {
    vi.mocked(streamChat).mockImplementation(async ({ onEvent }) => {
      onEvent({
        event: 'reasoning',
        data: { reasoning_content: '先确认设备状态' },
      })
    })

    const root = document.createElement('div')
    document.body.append(root)
    Object.defineProperty(HTMLElement.prototype, 'scrollTo', {
      configurable: true,
      value: vi.fn(),
    })
    const app = createApp(App)
    app.mount(root)
    await nextTick()

    const input = root.querySelector<HTMLTextAreaElement>('#chat-input')
    const form = root.querySelector<HTMLFormElement>('.composer form')
    input!.value = '检查设备状态'
    input!.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    form!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await nextTick()
    await Promise.resolve()
    await nextTick()

    const reasoning = root.querySelector<HTMLDetailsElement>('details.reasoning')
    expect(reasoning).not.toBeNull()
    expect(reasoning?.open).toBe(false)
    expect(reasoning?.querySelector('summary')?.classList.contains('typing')).toBe(true)
    expect(reasoning?.querySelector('summary')?.textContent?.trim()).toBe('正在思考')
    app.unmount()
  })
})

describe('Agent 工具调用过程', () => {
  it('默认收起工具过程，只显示加载状态', async () => {
    let finishStream: (() => void) | undefined
    vi.mocked(streamChat).mockImplementation(async ({ onEvent }) => {
      onEvent({
        event: 'tool_start',
        data: { tool_call_id: 'call-device', tool_name: 'get_device_info' },
      })
      await new Promise<void>((resolve) => {
        finishStream = resolve
      })
      onEvent({
        event: 'tool_complete',
        data: { tool_call_id: 'call-device', content: '设备状态正常' },
      })
    })

    const root = document.createElement('div')
    document.body.append(root)
    Object.defineProperty(HTMLElement.prototype, 'scrollTo', {
      configurable: true,
      value: vi.fn(),
    })
    const app = createApp(App)
    app.mount(root)
    await nextTick()

    const input = root.querySelector<HTMLTextAreaElement>('#chat-input')
    const form = root.querySelector<HTMLFormElement>('.composer form')
    input!.value = '查看设备信息'
    input!.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    form!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await nextTick()
    await Promise.resolve()
    await nextTick()

    const tools = root.querySelector<HTMLDetailsElement>('details.tool-process')
    expect(tools).not.toBeNull()
    expect(tools?.open).toBe(false)
    expect(tools?.querySelector('summary')?.textContent?.trim()).toBe('加载工具中')
    expect(tools?.querySelector('.tool-list')).not.toBeNull()

    finishStream?.()
    await Promise.resolve()
    await nextTick()

    expect(tools?.open).toBe(false)
    expect(tools?.querySelector('summary')?.textContent?.trim()).toBe('加载工具完成')
    app.unmount()
  })
})

describe('设备 @ 联想', () => {
  it('输入框显示设备名称，提交给后台时使用设备 SN', async () => {
    vi.mocked(fetchDevices).mockResolvedValue({
      total: 1,
      page: 1,
      items: [
        {
          deviceSn: 'camera-001',
          deviceName: '大厅摄像头',
          deviceState: 1,
        },
      ],
    })

    const root = document.createElement('div')
    document.body.append(root)
    Object.defineProperty(HTMLElement.prototype, 'scrollTo', {
      configurable: true,
      value: vi.fn(),
    })
    const app = createApp(App)
    app.mount(root)
    await nextTick()
    await Promise.resolve()
    await nextTick()

    const input = root.querySelector<HTMLTextAreaElement>('#chat-input')
    input!.value = '@'
    input!.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()

    const option = root.querySelector<HTMLButtonElement>('.mention-option')
    expect(option?.textContent?.replace(/\s+/g, ' ').trim()).toBe('大厅摄像头 SN：camera-001')

    option?.click()
    await nextTick()

    expect(input!.value).toBe('@大厅摄像头 ')

    const form = root.querySelector<HTMLFormElement>('.composer form')
    form!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await nextTick()
    await Promise.resolve()

    expect(input!.value).toBe('')
    expect(root.textContent).toContain('@大厅摄像头')
    expect(streamChat).toHaveBeenCalledWith(
      expect.objectContaining({ message: '@camera-001' }),
    )
    app.unmount()
  })

  it('定时任务输入框支持相同的设备 @ 联想和回车提交', async () => {
    vi.mocked(fetchDevices).mockResolvedValue({
      total: 1,
      page: 1,
      items: [
        {
          deviceSn: 'camera-001',
          deviceName: '大厅摄像头',
          deviceState: 1,
        },
      ],
    })

    const root = document.createElement('div')
    document.body.append(root)
    const app = createApp(App)
    app.mount(root)
    await nextTick()
    await Promise.resolve()
    await nextTick()

    root.querySelector<HTMLButtonElement>('.sidebar-menu-item')?.click()
    await nextTick()

    const input = root.querySelector<HTMLTextAreaElement>('#scheduled-task-input')
    expect(input?.placeholder).toBe('安排任务')

    input!.value = '@'
    input!.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()

    const option = root.querySelector<HTMLButtonElement>('.mention-option')
    expect(option?.textContent?.replace(/\s+/g, ' ').trim()).toBe('大厅摄像头 SN：camera-001')

    option?.click()
    await nextTick()
    expect(input!.value).toBe('@大厅摄像头 ')

    vi.mocked(previewScheduledTask).mockResolvedValue(scheduleDraft)
    vi.mocked(createScheduledTask).mockResolvedValue({
      ...scheduledTask,
      title: '@大厅摄像头',
      instructions: '@大厅摄像头 ',
    })
    input!.dispatchEvent(new KeyboardEvent('keydown', {
      key: 'Enter',
      bubbles: true,
      cancelable: true,
    }))
    await Promise.resolve()
    await nextTick()
    await Promise.resolve()
    await nextTick()

    expect(previewScheduledTask).toHaveBeenCalledWith('http://localhost:8000', '@camera-001')
    expect(root.querySelector('.task-item')?.textContent).toContain('@大厅摄像头')
    expect(input!.value).toBe('')
    app.unmount()
  })
})

describe('定时任务', () => {
  it('从新建会话下方打开定时任务并创建任务', async () => {
    const root = document.createElement('div')
    document.body.append(root)

    const app = createApp(App)
    app.mount(root)
    await nextTick()

    const menu = root.querySelector<HTMLButtonElement>('.sidebar-menu-item')
    expect(menu?.textContent?.replace(/\s+/g, ' ').trim()).toBe('定时任务')

    menu?.click()
    await nextTick()

    expect(root.querySelector('.chat-panel')).toBeNull()
    expect(root.querySelector('.tasks-panel')).not.toBeNull()
    expect(root.textContent).toContain('让 JVS Agent 帮你安排任务')

    const recommendationsToggle = root.querySelector<HTMLButtonElement>('.task-recommendations-toggle')
    const recommendationsList = root.querySelector<HTMLElement>('.recommendation-list')
    const recommendationsIcon = recommendationsToggle?.querySelector('.task-recommendations-toggle-icon')
    expect(recommendationsToggle?.getAttribute('aria-expanded')).toBe('true')
    expect(recommendationsIcon?.textContent?.trim()).toBe('>')
    expect(recommendationsIcon?.classList.contains('expanded')).toBe(true)
    expect(recommendationsList?.style.display).not.toBe('none')

    recommendationsToggle?.click()
    await nextTick()

    expect(recommendationsToggle?.getAttribute('aria-expanded')).toBe('false')
    expect(recommendationsIcon?.classList.contains('expanded')).toBe(false)
    expect(recommendationsList?.style.display).toBe('none')

    recommendationsToggle?.click()
    await nextTick()

    expect(recommendationsToggle?.getAttribute('aria-expanded')).toBe('true')
    expect(recommendationsIcon?.classList.contains('expanded')).toBe(true)
    expect(recommendationsList?.style.display).not.toBe('none')

    const input = root.querySelector<HTMLTextAreaElement>('#scheduled-task-input')
    const form = root.querySelector<HTMLFormElement>('.task-composer')
    input!.value = '每天早上 9 点汇总在线和离线设备，并发送状态简报。'
    input!.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    vi.mocked(previewScheduledTask).mockResolvedValue(scheduleDraft)
    vi.mocked(createScheduledTask).mockResolvedValue(scheduledTask)
    form!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await Promise.resolve()
    await nextTick()
    await Promise.resolve()
    await nextTick()

    const task = root.querySelector('.task-item')
    expect(task).not.toBeNull()
    expect(task?.textContent).toContain('每天早上 9 点汇总在线和离线设备')
    expect(task?.textContent).toContain('每天 09:00')
    expect(createScheduledTask).toHaveBeenCalledWith(
      'http://localhost:8000',
      '每天早上 9 点汇总在线和离线设备，并发送状态简报。',
      scheduleDraft,
    )
    expect(localStorage.getItem('jvs-agent-scheduled-tasks')).toBeNull()

    app.unmount()
  })
})

describe('服务版本', () => {
  it('在服务状态旁展示当前 commit id', async () => {
    const commit = '7bb41ffa40298e32234b2eef297f7b1ed950efa0'
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ status: 'ok', version: commit }),
    })
    vi.stubGlobal('fetch', fetchMock)

    const root = document.createElement('div')
    document.body.append(root)
    const app = createApp(App)
    app.mount(root)

    await vi.waitFor(() => {
      expect(root.querySelector('.connection .commit-id')?.textContent).toContain('7bb41ff')
    })
    expect(root.querySelector('.connection .commit-id')?.getAttribute('title')).toBe(commit)
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/version'),
      expect.objectContaining({ credentials: 'include' }),
    )
    app.unmount()
  })
})
