from app.agent.tools.device import get_device_details, get_device_info, list_devices, rename_device
from app.agent.tools.encoding import set_video_encoding
from app.agent.tools.patrol import inspect_device_scene, start_patrol
from app.agent.tools.platform import get_api_docs
from app.agent.tools.playback import get_playback_url
from app.agent.tools.ptz import control_ptz


def all_tools():
    """返回所有注册的工具列表。"""
    return [
        list_devices,
        get_device_details,
        inspect_device_scene,
        # control_ptz,
        # set_video_encoding,
        # get_device_info,
        # rename_device,
        # get_playback_url,
        # start_patrol,
        # get_api_docs,
    ]
