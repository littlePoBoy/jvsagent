import type { AlarmMessage } from '../types'

function readAlertId(message: AlarmMessage): string {
  return message.event_id || message.id
}

export function createOfflineAlertStream(
  apiBaseUrl: string,
  onAlert: (message: AlarmMessage) => void,
): () => void {
  if (typeof EventSource === 'undefined') {
    return () => {}
  }

  const source = new EventSource(`${apiBaseUrl}/api/v1/messages/events`, { withCredentials: true })
  const seenAlertIds = new Set<string>()

  const handleAlert = (event: MessageEvent<string>) => {
    let message: AlarmMessage
    try {
      message = JSON.parse(event.data) as AlarmMessage
    } catch {
      return
    }

    const alertId = readAlertId(message)
    if (!alertId || seenAlertIds.has(alertId)) {
      return
    }
    seenAlertIds.add(alertId)
    onAlert(message)
  }

  source.addEventListener('device_offline', handleAlert)
  source.addEventListener('device_online', handleAlert)

  return () => source.close()
}
