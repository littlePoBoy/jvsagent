import { afterEach, describe, expect, it, vi } from 'vitest'

import { fetchDevices } from './useDevices'

afterEach(() => vi.unstubAllGlobals())

describe('设备列表接口', () => {
  it('获取设备列表', async () => {
    const devices = {
      total: 2,
      page: 1,
      items: [
        { deviceSn: 'camera-001', deviceState: 1 },
        { deviceSn: 'camera-002', deviceState: 0 },
      ],
    }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify(devices), { status: 200 })),
    )

    await expect(fetchDevices('http://localhost:8000')).resolves.toEqual(devices)
    expect(fetch).toHaveBeenCalledWith(
      'http://localhost:8000/api/v1/devices?page_size=500',
      expect.objectContaining({ credentials: 'include' }),
    )
  })

  it('设备列表接口失败时显示状态码', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 502 })))

    await expect(fetchDevices('http://localhost:8000')).rejects.toThrow('请求失败（502）')
  })
})
