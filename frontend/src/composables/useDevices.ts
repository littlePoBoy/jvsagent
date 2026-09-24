import type { DeviceListResponse } from '../types'

export async function fetchDevices(apiBaseUrl: string): Promise<DeviceListResponse> {
  const response = await fetch(`${apiBaseUrl}/api/v1/devices?page_size=500`)
  if (!response.ok) {
    throw new Error(`请求失败（${response.status}）`)
  }

  return response.json() as Promise<DeviceListResponse>
}
