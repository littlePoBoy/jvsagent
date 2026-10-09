import { describe, expect, it } from 'vitest'

import type { DeviceListItem } from '../types'
import {
  getDeviceMentionSuggestions,
  replaceDeviceMentionsWithSn,
} from './deviceMentions'

describe('设备 @ 联想', () => {
  const devices: DeviceListItem[] = [
    { deviceSn: 'camera-offline', deviceName: '仓库摄像头', deviceState: 0 },
    { deviceSn: 'camera-online', deviceName: '大厅摄像头', deviceState: 1 },
    { deviceSn: 'door-unknown' },
    { deviceSn: '', deviceState: 1 },
  ]

  it('输入 @ 时返回全部设备，在线排在离线上面', () => {
    expect(getDeviceMentionSuggestions('查看 @', devices)).toEqual({
      query: '',
      start: 3,
      groups: [
        {
          label: '在线',
          online: true,
          devices: [
            { deviceSn: 'camera-online', deviceName: '大厅摄像头', deviceState: 1 },
          ],
        },
        {
          label: '离线',
          online: false,
          devices: [
            { deviceSn: 'camera-offline', deviceName: '仓库摄像头', deviceState: 0 },
            { deviceSn: 'door-unknown' },
          ],
        },
      ],
    })
  })

  it('按设备 ID 过滤且保持在线优先', () => {
    const result = getDeviceMentionSuggestions('查看 @CAMERA', devices)

    expect(result?.query).toBe('CAMERA')
    expect(result?.start).toBe(3)
    expect(result?.groups.flatMap((group) => group.devices)).toEqual([
      { deviceSn: 'camera-online', deviceName: '大厅摄像头', deviceState: 1 },
      { deviceSn: 'camera-offline', deviceName: '仓库摄像头', deviceState: 0 },
    ])
  })

  it('按设备名称过滤', () => {
    const result = getDeviceMentionSuggestions('查看 @大厅', devices)

    expect(result?.query).toBe('大厅')
    expect(result?.groups.flatMap((group) => group.devices)).toEqual([
      { deviceSn: 'camera-online', deviceName: '大厅摄像头', deviceState: 1 },
    ])
  })

  it('没有活动的 @ 查询时不显示联想', () => {
    expect(getDeviceMentionSuggestions('查看 camera', devices)).toBeNull()
    expect(getDeviceMentionSuggestions('查看 @camera ', devices)).toBeNull()
  })
})

describe('设备 @ 提交内容', () => {
  const devices: DeviceListItem[] = [
    { deviceSn: 'camera-001', deviceName: '大厅摄像头', deviceState: 1 },
    { deviceSn: 'camera-002', deviceName: '大厅', deviceState: 1 },
    { deviceSn: 'camera-003' },
  ]

  it('输入框保留设备名称，提交内容替换为设备 SN', () => {
    expect(
      replaceDeviceMentionsWithSn('重启 @大厅摄像头，再查看 @大厅', devices),
    ).toBe('重启 @camera-001，再查看 @camera-002')
  })

  it('保留直接输入的设备 SN', () => {
    expect(replaceDeviceMentionsWithSn('查看 @camera-003', devices)).toBe(
      '查看 @camera-003',
    )
  })

  it('优先匹配较长的设备名称，避免名称前缀误替换', () => {
    expect(replaceDeviceMentionsWithSn('查看 @大厅摄像头', devices)).toBe(
      '查看 @camera-001',
    )
  })

  it('不会把替换后的 SN 再匹配成另一台设备名称', () => {
    const devicesWithNestedNames: DeviceListItem[] = [
      { deviceSn: 'camera-b', deviceName: 'camera-a' },
      { deviceSn: 'camera-c', deviceName: 'camera-b' },
    ]

    expect(
      replaceDeviceMentionsWithSn('查看 @camera-a', devicesWithNestedNames),
    ).toBe('查看 @camera-b')
  })
})
