import { apiFetch } from '../utils/apiFetch'
import type { AlarmMessageListResponse } from '../types'

const DEFAULT_PAGE_SIZE = 20

export async function fetchAlarmMessages(
  apiBaseUrl: string,
  alarmType = '',
  page = 1,
  pageSize = DEFAULT_PAGE_SIZE,
): Promise<AlarmMessageListResponse> {
  const query = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  })
  if (alarmType) {
    query.set('alarm_type', alarmType)
  }
  const response = await apiFetch(`${apiBaseUrl}/api/v1/messages?${query.toString()}`)
  if (!response.ok) {
    throw new Error(`请求失败（${response.status}）`)
  }
  return response.json() as Promise<AlarmMessageListResponse>
}
