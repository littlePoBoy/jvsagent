// @vitest-environment jsdom

import { createApp, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

import ScheduledTasks from './ScheduledTasks.vue'
import {
  fetchScheduledTaskRuns,
  fetchScheduledTasks,
} from '../composables/useScheduledTasks'
import type { ScheduledTask, ScheduledTaskRun } from '../types'

vi.mock('./AgentComposer.vue', () => ({
  default: {
    name: 'AgentComposer',
    template: '<form class="composer-form"><slot /></form>',
  },
}))

vi.mock('../composables/useScheduledTasks', () => ({
  fetchScheduledTasks: vi.fn(),
  fetchScheduledTaskRuns: vi.fn(),
  previewScheduledTask: vi.fn(),
  createScheduledTask: vi.fn(),
  setScheduledTaskStatus: vi.fn(),
  deleteScheduledTask: vi.fn(),
}))

const task: ScheduledTask = {
  id: 'task-1',
  title: '每日设备状态简报',
  instructions: '汇总在线和离线设备',
  schedule: '每天 09:00',
  status: 'active',
  created_at: '2026-10-08T08:00:00+08:00',
  last_run_at: '2026-10-08T09:00:02+08:00',
}

const run: ScheduledTaskRun = {
  id: 'run-1',
  task_id: 'task-1',
  scheduled_for: '2026-10-08T09:00:00+08:00',
  status: 'succeeded',
  started_at: '2026-10-08T09:00:00+08:00',
  finished_at: '2026-10-08T09:00:02+08:00',
  result_summary: '10 台设备在线，2 台离线。',
  error: '',
}

afterEach(() => {
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

describe('定时任务推荐', () => {
  it('将每日报警消息汇总放在推荐列表首位', async () => {
    vi.mocked(fetchScheduledTasks).mockResolvedValue([])

    const root = document.createElement('div')
    document.body.append(root)
    const app = createApp(ScheduledTasks, {
      apiBaseUrl: 'http://localhost:8000',
      deviceList: null,
      isLoadingDevices: false,
      deviceError: '',
    })
    app.mount(root)
    await Promise.resolve()
    await nextTick()

    const recommendations = Array.from(root.querySelectorAll('.recommendation'))
    expect(recommendations[0]?.textContent).toContain('每日报警消息汇总')
    app.unmount()
  })
})

describe('定时任务执行结果', () => {
  it('不在任务卡片展示结果，点击后展开执行记录', async () => {
    vi.mocked(fetchScheduledTasks).mockResolvedValue([{ ...task, last_run: run }])
    vi.mocked(fetchScheduledTaskRuns).mockResolvedValue([run])

    const root = document.createElement('div')
    document.body.append(root)
    const app = createApp(ScheduledTasks, {
      apiBaseUrl: 'http://localhost:8000',
      deviceList: null,
      isLoadingDevices: false,
      deviceError: '',
    })
    app.mount(root)
    await Promise.resolve()
    await nextTick()

    expect(root.querySelector('.task-last-run')).toBeNull()
    expect(root.textContent).not.toContain('10 台设备在线，2 台离线。')

    root.querySelector<HTMLButtonElement>('.task-history-toggle')?.click()
    await Promise.resolve()
    await nextTick()

    expect(fetchScheduledTaskRuns).toHaveBeenCalledWith('http://localhost:8000', 'task-1')
    expect(root.querySelector('.task-run-item')?.textContent).toContain('10 台设备在线，2 台离线。')
    app.unmount()
  })
})
