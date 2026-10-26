from __future__ import annotations

import asyncio
from typing import Any

MessageEvent = dict[str, Any]


class MessageEventBroker:
    """在单个应用进程内向 SSE 客户端广播消息事件。"""

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[MessageEvent]] = set()

    def subscribe(self) -> asyncio.Queue[MessageEvent]:
        queue: asyncio.Queue[MessageEvent] = asyncio.Queue()
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[MessageEvent]) -> None:
        self._subscribers.discard(queue)

    def publish(self, event: MessageEvent) -> None:
        for queue in tuple(self._subscribers):
            queue.put_nowait(event)


message_event_broker = MessageEventBroker()
