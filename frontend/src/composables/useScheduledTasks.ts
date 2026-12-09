import { apiFetch } from '../utils/apiFetch'
import type {
  ScheduleDraft,
  ScheduledTask,
  ScheduledTaskRun,
  TaskFilter,
} from '../types'

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(url, init)
  if (!response.ok) {
    throw new Error(`请求失败（${response.status}）`)
  }
  if (response.status === 204) {
    return undefined as T
  }
  return response.json() as Promise<T>
}

function jsonRequest(body: unknown): RequestInit {
  return {
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }
}

export function previewScheduledTask(
  apiBaseUrl: string,
  prompt: string,
): Promise<ScheduleDraft> {
  return requestJson(`${apiBaseUrl}/api/v1/scheduled-tasks/preview`, {
    method: 'POST',
    ...jsonRequest({ prompt }),
  })
}

export function createScheduledTask(
  apiBaseUrl: string,
  prompt: string,
  draft: ScheduleDraft,
): Promise<ScheduledTask> {
  return requestJson(`${apiBaseUrl}/api/v1/scheduled-tasks`, {
    method: 'POST',
    ...jsonRequest({ prompt, draft }),
  })
}

export async function fetchScheduledTasks(
  apiBaseUrl: string,
  filter: TaskFilter = 'all',
): Promise<ScheduledTask[]> {
  const query = filter === 'all' ? '' : `?status=${filter}`
  console.info("query",query)
  const response = await requestJson<{ tasks: ScheduledTask[] }>(
    `${apiBaseUrl}/api/v1/scheduled-tasks${query}`,
  )
  return response.tasks
}

export async function fetchScheduledTaskRuns(
  apiBaseUrl: string,
  taskId: string,
): Promise<ScheduledTaskRun[]> {
  const response = await requestJson<{ runs: ScheduledTaskRun[] }>(
    `${apiBaseUrl}/api/v1/scheduled-tasks/${encodeURIComponent(taskId)}/runs`,
  )
  return response.runs
}

export function setScheduledTaskStatus(
  apiBaseUrl: string,
  taskId: string,
  status: ScheduledTask['status'],
): Promise<ScheduledTask> {
  const action = status === 'active' ? 'resume' : 'pause'
  return requestJson(
    `${apiBaseUrl}/api/v1/scheduled-tasks/${encodeURIComponent(taskId)}/${action}`,
    { method: 'POST' },
  )
}

export function deleteScheduledTask(
  apiBaseUrl: string,
  taskId: string,
): Promise<void> {
  return requestJson(
    `${apiBaseUrl}/api/v1/scheduled-tasks/${encodeURIComponent(taskId)}`,
    { method: 'DELETE' },
  )
}
