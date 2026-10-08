import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  createScheduledTask,
  deleteScheduledTask,
  fetchScheduledTaskRuns,
  fetchScheduledTasks,
  previewScheduledTask,
  setScheduledTaskStatus,
} from './useScheduledTasks'
import type { ScheduleDraft, ScheduledTask, ScheduledTaskRun } from '../types'

const task: ScheduledTask = {
  id: 'task-1',
  title: '每日设备状态简报',
  instructions: '汇总在线和离线设备，并发送状态简报。',
  schedule: '每天 09:00',
  status: 'active',
  created_at: '2026-10-08T09:00:00+08:00',
}

const draft: ScheduleDraft = {
  title: task.title,
  instructions: task.instructions,
  schedule_expression: '0 9 * * *',
  schedule_display: task.schedule,
  timezone: 'Asia/Shanghai',
  needs_clarification: false,
  clarification_question: '',
  warnings: [],
}

afterEach(() => vi.unstubAllGlobals())

describe('定时任务接口', () => {
  it('解析并创建任务', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify(draft), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(task), { status: 201 }))
    vi.stubGlobal('fetch', fetchMock)

    await expect(previewScheduledTask('http://localhost:8000', '每天早上 9 点汇总')).resolves.toEqual(draft)
    await expect(
      createScheduledTask('http://localhost:8000', '每天早上 9 点汇总', draft),
    ).resolves.toEqual(task)

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      'http://localhost:8000/api/v1/scheduled-tasks/preview',
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('查询、暂停和删除任务', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ tasks: [task] }), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ ...task, status: 'paused' }), { status: 200 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetchMock)

    await expect(fetchScheduledTasks('http://localhost:8000')).resolves.toEqual([task])
    await expect(setScheduledTaskStatus('http://localhost:8000', 'task-1', 'paused')).resolves.toMatchObject({
      status: 'paused',
    })
    await expect(deleteScheduledTask('http://localhost:8000', 'task-1')).resolves.toBeUndefined()
  })

  it('获取任务执行记录', async () => {
    const runs: ScheduledTaskRun[] = [
      {
        id: 'run-1',
        task_id: 'task-1',
        scheduled_for: '2026-10-08T09:00:00+08:00',
        status: 'succeeded',
        started_at: '2026-10-08T09:00:00+08:00',
        finished_at: '2026-10-08T09:00:02+08:00',
        result_summary: '设备状态正常',
        error: '',
      },
    ]
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify({ runs }), { status: 200 })),
    )

    await expect(fetchScheduledTaskRuns('http://localhost:8000', 'task-1')).resolves.toEqual(runs)
  })

  it('接口失败时保留状态码', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 500 })))

    await expect(fetchScheduledTasks('http://localhost:8000')).rejects.toThrow('请求失败（500）')
  })
})
