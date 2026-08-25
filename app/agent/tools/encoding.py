from __future__ import annotations

from langchain_core.tools import tool

from app.agent.tools._http import device_api_request


@tool
def set_video_encoding(
    device_id: str,
    codec: str = "H.264",
    resolution: str = "1080p",
    bitrate: int = 4096,
    fps: int = 25,
) -> str:
    """设置设备的视频编码参数。

    Args:
        device_id: 设备 ID
        codec: 编码格式，可选值: H.264, H.265, MJPEG
        resolution: 分辨率，可选值: 720p, 1080p, 2K, 4K
        bitrate: 码率，单位 kbps，默认 4096
        fps: 帧率，默认 25
    """
    valid_codecs = ("H.264", "H.265", "MJPEG")
    valid_resolutions = ("720p", "1080p", "2K", "4K")

    if codec not in valid_codecs:
        return f"错误: 无效的编码格式 '{codec}'，可选值: {', '.join(valid_codecs)}"
    if resolution not in valid_resolutions:
        return f"错误: 无效的分辨率 '{resolution}'，可选值: {', '.join(valid_resolutions)}"

    result = device_api_request(
        "PUT",
        f"/devices/{device_id}/encoding",
        json={
            "codec": codec,
            "resolution": resolution,
            "bitrate": bitrate,
            "fps": fps,
        },
    )
    if "error" in result:
        return f"编码设置失败: {result['error']}"
    return f"设备 {device_id} 视频编码已设置: {codec}, {resolution}, {bitrate}kbps, {fps}fps"
