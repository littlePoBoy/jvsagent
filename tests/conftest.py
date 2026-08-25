import pytest


@pytest.fixture
def mock_device_response():
    """模拟设备 API 返回的设备信息。"""
    return {
        "data": {
            "device_id": "camera-001",
            "name": "大厅摄像头",
            "model": "DS-2CD2143G2-I",
            "status": "online",
            "ip": "192.168.1.100",
            "firmware": "V5.7.0",
        }
    }


@pytest.fixture
def mock_patrol_response():
    """模拟巡检 API 返回。"""
    return {
        "data": {
            "devices": [
                {"device_id": "camera-001", "online": True, "health": "95%"},
                {"device_id": "camera-002", "online": False, "health": "N/A"},
            ]
        }
    }
