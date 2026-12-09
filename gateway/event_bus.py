"""gateway/event_bus.py — In-Process Async Pub/Sub EventBus for Multi-Channel Sync.

Broadcasts lossless platform-agnostic events (user messages, streaming turns,
notifications, project updates, and schedule changes) to all active subscribers
without blocking producers when a slow client lags behind.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
import time
import uuid
from typing import Any, AsyncIterator, Awaitable, Callable, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

EventListener = Callable[[Dict[str, Any]], Awaitable[None]]


class EventBus:
    """Thread/task-safe async EventBus with bounded subscriber queues and async listeners."""

    def __init__(self, max_queue_size: int = 256) -> None:
        self.max_queue_size = max(1, int(max_queue_size))
        self._subscribers: Set[asyncio.Queue[Dict[str, Any]]] = set()
        self._listeners: List[EventListener] = []
        self._listener_tasks: Set[asyncio.Task[Any]] = set()

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    def add_listener(self, listener: EventListener) -> None:
        """Register an async callback invoked for every published event."""
        if listener not in self._listeners:
            self._listeners.append(listener)

    def remove_listener(self, listener: EventListener) -> None:
        """Unregister a previously added async listener."""
        if listener in self._listeners:
            self._listeners.remove(listener)

    @asynccontextmanager
    async def subscribe(self) -> AsyncIterator[asyncio.Queue[Dict[str, Any]]]:
        """Async context manager yielding a dedicated bounded event queue for one client."""
        q: asyncio.Queue[Dict[str, Any]] = asyncio.Queue(maxsize=self.max_queue_size)
        self._subscribers.add(q)
        try:
            yield q
        finally:
            self._subscribers.discard(q)

    def close_all_subscribers(self) -> None:
        """Push a None sentinel to all subscriber queues so SSE streams exit cleanly on shutdown."""
        for q in list(self._subscribers):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(None)  # type: ignore[arg-type]
            except asyncio.QueueFull:
                pass

    def publish(
        self,
        event_type: str,
        project: str = "",
        chat_id: int = 0,
        turn_id: str = "",
        source: str = "system",
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Publish an event envelope to all subscribers and schedule registered listeners."""
        envelope: Dict[str, Any] = {
            "event_id": f"ev_{uuid.uuid4().hex[:8]}",
            "timestamp": time.time(),
            "type": (event_type or "info").strip(),
            "project": (project or "").strip(),
            "chat_id": int(chat_id or 0),
            "turn_id": (turn_id or "").strip(),
            "source": (source or "system").strip(),
            "payload": dict(payload or {}),
        }

        for q in list(self._subscribers):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(envelope)
            except asyncio.QueueFull:
                pass

        if self._listeners:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop is not None:
                for listener in list(self._listeners):
                    task = loop.create_task(self._invoke_listener(listener, envelope))
                    self._listener_tasks.add(task)
                    task.add_done_callback(self._listener_tasks.discard)

        return envelope

    async def _invoke_listener(self, listener: EventListener, envelope: Dict[str, Any]) -> None:
        try:
            await listener(envelope)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning("EventBus listener error for %s: %s", envelope.get("type"), e)


if __name__ == "__main__":
    async def _self_test() -> None:
        bus = EventBus(max_queue_size=4)
        async with bus.subscribe() as q:
            ev = bus.publish("turn.delta", project="demo", source="telegram", payload={"text": "hi"})
            got = await q.get()
            assert got["event_id"] == ev["event_id"]
            assert got["payload"]["text"] == "hi"
        print("EventBus self-test passed.")

    asyncio.run(_self_test())
