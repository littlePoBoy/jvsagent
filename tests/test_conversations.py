"""会话列表与历史接口测试。"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.memory.conversation import ConversationStore, conversation_store


@pytest.fixture
def isolated_conversation_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        conversation_store,
        "database_path",
        tmp_path / "conversations.db",
    )
    monkeypatch.setattr(conversation_store, "_conversations", {})
    conversation_store.initialize()
    return conversation_store


class TestConversations:
    def test_lists_conversations_with_first_user_message_as_title(
        self, isolated_conversation_store
    ):
        first = isolated_conversation_store.create()
        isolated_conversation_store.add_message(first.id, "assistant", "您好")
        isolated_conversation_store.add_message(
            first.id, "user", "查看 camera-001 的设备信息"
        )

        second = isolated_conversation_store.create()
        isolated_conversation_store.add_message(second.id, "user", "巡检所有设备")

        with TestClient(app) as client:
            response = client.get("/api/v1/conversations")

        assert response.status_code == 200
        assert response.json()["conversations"] == [
            {
                "conversation_id": second.id,
                "title": "巡检所有设备",
                "created_at": second.created_at,
            },
            {
                "conversation_id": first.id,
                "title": "查看 camera-001 的设备信息",
                "created_at": first.created_at,
            },
        ]

    def test_returns_a_conversation_history(self, isolated_conversation_store):
        conversation = isolated_conversation_store.create()
        isolated_conversation_store.add_message(
            conversation.id, "user", "查看设备状态"
        )
        isolated_conversation_store.add_message(conversation.id, "assistant", "设备在线")

        with TestClient(app) as client:
            response = client.get(
                f"/api/v1/conversations/{conversation.id}/history"
            )

        assert response.status_code == 200
        assert response.json() == {
            "conversation_id": conversation.id,
            "messages": conversation.messages,
        }

    def test_conversation_history_survives_store_restart(self, tmp_path: Path):
        database_path = tmp_path / "conversations.db"
        store = ConversationStore(database_path)
        conversation = store.create()
        store.add_message(conversation.id, "user", "查看设备状态")
        store.add_message(conversation.id, "assistant", "设备在线")

        reopened = ConversationStore(database_path)

        assert reopened.get_history(conversation.id) == conversation.messages
        assert reopened.list_conversations() == [
            {
                "conversation_id": conversation.id,
                "title": "查看设备状态",
                "created_at": conversation.created_at,
            }
        ]
