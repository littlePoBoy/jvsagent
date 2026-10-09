import type { DeviceListItem } from '../types'

export interface DeviceMentionGroup {
  label: string
  online: boolean
  devices: DeviceListItem[]
}

export interface DeviceMentionSuggestions {
  query: string
  start: number
  groups: DeviceMentionGroup[]
}

export function getDeviceMentionSuggestions(
  value: string,
  devices: DeviceListItem[],
): DeviceMentionSuggestions | null {
  const match = /@([^\s@]*)$/.exec(value)
  if (!match) {
    return null
  }

  const query = match[1].toLowerCase()
  const start = value.length - match[0].length
  const normalized = devices
    .map((device) => ({
      device,
      id: String(device.deviceSn ?? '').trim(),
      name: String(device.deviceName ?? '').trim(),
      online: device.deviceState === 1,
    }))
    .filter(
      ({ id, name }) =>
        id.length > 0 &&
        (id.toLowerCase().includes(query) || name.toLowerCase().includes(query)),
    )

  const onlineDevices = normalized.filter(({ online }) => online).map(({ device }) => device)
  const offlineDevices = normalized.filter(({ online }) => !online).map(({ device }) => device)

  return {
    query: match[1],
    start,
    groups: [
      { label: '在线', online: true, devices: onlineDevices },
      { label: '离线', online: false, devices: offlineDevices },
    ].filter((group) => group.devices.length > 0),
  }
}

export function replaceDeviceMentionsWithSn(
  value: string,
  devices: DeviceListItem[],
): string {
  const replacements = new Map<string, string>()
  for (const device of devices) {
    const name = String(device.deviceName ?? '').trim()
    const sn = String(device.deviceSn ?? '').trim()
    if (name.length > 0 && sn.length > 0 && name !== sn && !replacements.has(name)) {
      replacements.set(name, sn)
    }
  }

  const names = [...replacements.keys()].sort((a, b) => b.length - a.length)
  if (names.length === 0) {
    return value
  }

  const pattern = new RegExp(
    `@(${names.map((name) => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`,
    'g',
  )
  return value.replace(pattern, (_match, name: string) => `@${replacements.get(name)}`)
}
