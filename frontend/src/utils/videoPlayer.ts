import type { VideoPlayerRecord } from '../types'

export function readVideoPlayer(
  data: Record<string, unknown>,
  toolCallId: string,
): VideoPlayerRecord | null {
  const playUrl = String(data.play_url ?? '').trim()
  try {
    const parsedUrl = new URL(playUrl)
    if (parsedUrl.protocol !== 'wss:') {
      return null
    }
  } catch {
    return null
  }

  const mode = data.mode === 'playback' ? 'playback' : 'live'
  const channelValue = Number(data.channel_id ?? 0)
  return {
    playUrl,
    mode,
    deviceSn: String(data.device_sn ?? ''),
    channelId:
      Number.isInteger(channelValue) && channelValue >= 0 ? channelValue : 0,
    startTime: String(data.start_time ?? '') || undefined,
    endTime: String(data.end_time ?? '') || undefined,
    toolCallId,
  }
}
