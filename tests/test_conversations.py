"""会话列表与历史接口测试。"""

from fastapi.testclient import TestClient

from app.main import app
from app.memory.conversation import ConversationStore, conversation_store


class TestConversations:
    def test_lists_conversations_with_first_user_message_as_title(self):
        old_store = conversation_store._conversations
        conversation_store._conversations = ConversationStore()._conversations
        try:
            first = conversation_store.create()
            conversation_store.add_message(first.id, "assistant", "您好")
            conversation_store.add_message(first.id, "user", "查看 camera-001 的设备信息")

            second = conversation_store.create()
            conversation_store.add_message(second.id, "user", "巡检所有设备")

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
        finally:
            conversation_store._conversations = old_store

    def test_returns_a_conversation_history(self):
        old_store = conversation_store._conversations
        conversation_store._conversations = ConversationStore()._conversations
        try:
            conversation = conversation_store.create()
            conversation_store.add_message(conversation.id, "user", "查看设备状态")
            conversation_store.add_message(conversation.id, "assistant", "设备在线")

            with TestClient(app) as client:
                response = client.get(f"/api/v1/conversations/{conversation.id}/history")

            assert response.status_code == 200
            assert response.json() == {
                "conversation_id": conversation.id,
                "messages": conversation.messages,
            }
        finally:
            conversation_store._conversations = old_store
