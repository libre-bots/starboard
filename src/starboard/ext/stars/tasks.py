from __future__ import annotations

import asyncio
import collections
import logging
from collections.abc import Awaitable, Callable

import msgspec

__all__ = ["Edited", "MessageEvent", "MessageTasks", "OriginalDeleted", "PostDeleted", "StarsChanged"]

_LOGGER = logging.getLogger(__name__)


class StarsChanged(msgspec.Struct, frozen=True):
    """The reactions of an original message changed, on the message itself or on its post."""

    guild_id: int
    channel_id: int
    message_id: int


class Edited(msgspec.Struct, frozen=True):
    """An original message was edited in a guild that syncs edits."""

    guild_id: int
    channel_id: int
    message_id: int


class OriginalDeleted(msgspec.Struct, frozen=True):
    """An original message was deleted."""

    guild_id: int
    channel_id: int
    message_id: int


class PostDeleted(msgspec.Struct, frozen=True):
    """The post `post_id` of the original `message_id` was deleted, by hand or with its channel."""

    guild_id: int
    channel_id: int
    message_id: int
    post_id: int
    with_channel: bool = False


type MessageEvent = StarsChanged | Edited | OriginalDeleted | PostDeleted


class MessageTasks:
    """One task per message that has events to handle, so that the steps of a message never overlap.

    The first event of a message starts its task and later ones queue behind it. Before "stars changed" and "edited"
    the task waits `wait` seconds and folds every such event of the message that arrived meanwhile into one, "stars
    changed" if any of them is; deletions run as soon as it is their turn. The task runs `step` with the event; an
    event the step returns is handed over to its own message's task. A task ends when its queue is empty. At most
    `limit` steps run at once; the other tasks wait with their events queued. `sleep` waits the seconds it is given,
    `asyncio.sleep` unless a test stands in for it.
    """

    def __init__(
        self,
        step: Callable[[MessageEvent], Awaitable[MessageEvent | None]],
        *,
        wait: float = 1,
        limit: int = 10,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._step = step
        self._wait = wait
        self._sleep = sleep
        self._working = asyncio.Semaphore(limit)
        self._queues: dict[tuple[int, int], collections.deque[MessageEvent]] = {}
        self._tasks: set[asyncio.Task[None]] = set()
        self._closing = False

    def __len__(self) -> int:
        """The number of messages that have a task now."""
        return len(self._queues)

    def hand_over(self, event: MessageEvent) -> None:
        """Queue `event` for its message's task, starting the task when the message has none.

        Once `close` has begun, the event is dropped.
        """
        if self._closing:
            _LOGGER.debug("Dropped an event for message %s, because the bot is stopping", event.message_id)
            return
        self._queue_event(event)

    async def close(self, timeout: float) -> None:
        """Take no more events and give the tasks up to `timeout` seconds to finish their queues; cancel the rest.

        The events that running steps return are still handled within that time.
        """
        self._closing = True
        try:
            async with asyncio.timeout(timeout):
                while self._tasks:
                    await asyncio.wait(set(self._tasks))
        except TimeoutError:
            unfinished = set(self._tasks)
            if not unfinished:
                return
            _LOGGER.warning(
                "Cancelling %d message tasks that did not finish within %g seconds", len(unfinished), timeout
            )
            for task in unfinished:
                task.cancel()
            await asyncio.wait(unfinished)

    def _queue_event(self, event: MessageEvent) -> None:
        key = (event.guild_id, event.message_id)
        if (queue := self._queues.get(key)) is not None:
            queue.append(event)
            return
        self._queues[key] = collections.deque([event])
        task = asyncio.create_task(self._work_through_queue(key), name=f"starboard message {event.message_id}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _work_through_queue(self, key: tuple[int, int]) -> None:
        queue = self._queues[key]
        try:
            while queue:
                if isinstance(queue[0], StarsChanged | Edited):
                    await self._sleep(self._wait)
                async with self._working:
                    event = queue.popleft()
                    if isinstance(event, StarsChanged | Edited):
                        while queue and isinstance(queue[0], StarsChanged | Edited):
                            if isinstance(queue.popleft(), StarsChanged):
                                event = StarsChanged(
                                    guild_id=event.guild_id, channel_id=event.channel_id, message_id=event.message_id
                                )
                    try:
                        follow_up = await self._step(event)
                    except Exception:
                        _LOGGER.exception("A step for message %s of guild %s failed", event.message_id, event.guild_id)
                        follow_up = None
                if follow_up is not None:
                    self._queue_event(follow_up)
        finally:
            # Nothing awaits between the queue running empty and this, so no event can slip in unseen.
            del self._queues[key]
