from __future__ import annotations

import asyncio
import logging

import pytest
from stars_bot import Clock

from starboard.ext.stars.tasks import Edited, MessageEvent, MessageTasks, OriginalDeleted, PostDeleted, StarsChanged

A = StarsChanged(guild_id=1, channel_id=10, message_id=100)
B = StarsChanged(guild_id=1, channel_id=10, message_id=101)
C = StarsChanged(guild_id=2, channel_id=20, message_id=102)
A_EDITED = Edited(guild_id=1, channel_id=10, message_id=100)
A_DELETED = OriginalDeleted(guild_id=1, channel_id=10, message_id=100)
A_POST_DELETED = PostDeleted(guild_id=1, channel_id=10, message_id=100, post_id=600)


class Steps:
    """A step that tells the test when it starts and finishes only when the test lets it go."""

    def __init__(self) -> None:
        self.started: asyncio.Queue[MessageEvent] = asyncio.Queue()
        self.finished: asyncio.Queue[MessageEvent] = asyncio.Queue()
        self.go = asyncio.Semaphore(0)
        self.running = 0
        self.most_running = 0
        self.failing = False
        self.follow_ups: dict[MessageEvent, MessageEvent] = {}

    async def step(self, event: MessageEvent) -> MessageEvent | None:
        self.running += 1
        self.most_running = max(self.most_running, self.running)
        self.started.put_nowait(event)
        try:
            await self.go.acquire()
            if self.failing:
                raise RuntimeError("the step broke")
        finally:
            self.running -= 1
        self.finished.put_nowait(event)
        return self.follow_ups.get(event)

    async def next_started(self) -> MessageEvent:
        async with asyncio.timeout(2):
            return await self.started.get()

    async def let_one_finish(self) -> MessageEvent:
        self.go.release()
        async with asyncio.timeout(2):
            return await self.finished.get()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def steps() -> Steps:
    return Steps()


@pytest.fixture
def tasks(clock: Clock, steps: Steps) -> MessageTasks:
    return MessageTasks(steps.step, wait=1, limit=2, sleep=clock.sleep)


async def test_waits_a_second_and_folds_the_events_that_arrived_meanwhile(
    tasks: MessageTasks, clock: Clock, steps: Steps
) -> None:
    tasks.hand_over(A)
    tasks.hand_over(A)
    tasks.hand_over(A)

    assert await clock.wake() == [1]
    assert await steps.next_started() == A
    assert await steps.let_one_finish() == A
    assert steps.started.empty()
    assert len(tasks) == 0


async def test_runs_one_step_at_a_time_per_message(tasks: MessageTasks, clock: Clock, steps: Steps) -> None:
    tasks.hand_over(A)
    await clock.wake()
    await steps.next_started()

    tasks.hand_over(A)
    tasks.hand_over(A)
    assert len(tasks) == 1
    await steps.let_one_finish()
    assert await clock.wake() == [1]
    assert await steps.next_started() == A
    await steps.let_one_finish()

    assert steps.most_running == 1
    assert steps.started.empty()
    assert len(tasks) == 0


async def test_runs_at_most_the_limit_of_steps_at_once(tasks: MessageTasks, clock: Clock, steps: Steps) -> None:
    for event in (A, B, C):
        tasks.hand_over(event)
    await clock.wake(3)
    first = {await steps.next_started(), await steps.next_started()}

    await steps.let_one_finish()
    third = await steps.next_started()

    assert first | {third} == {A, B, C}
    assert steps.most_running == 2
    await steps.let_one_finish()
    await steps.let_one_finish()
    assert len(tasks) == 0


async def test_a_message_gets_a_new_task_after_its_last_one_ended(
    tasks: MessageTasks, clock: Clock, steps: Steps
) -> None:
    tasks.hand_over(A)
    await clock.wake()
    await steps.next_started()
    await steps.let_one_finish()
    assert len(tasks) == 0

    tasks.hand_over(A)

    assert len(tasks) == 1
    assert await clock.wake() == [1]
    assert await steps.next_started() == A
    await steps.let_one_finish()


async def test_a_failing_step_is_logged_and_the_queue_goes_on(
    tasks: MessageTasks, clock: Clock, steps: Steps, caplog: pytest.LogCaptureFixture
) -> None:
    steps.failing = True
    tasks.hand_over(A)
    await clock.wake()
    await steps.next_started()
    tasks.hand_over(A)

    with caplog.at_level(logging.ERROR, logger="starboard.ext.stars.tasks"):
        steps.go.release()
        await clock.wake()
    steps.failing = False
    await steps.next_started()
    await steps.let_one_finish()

    assert "A step for message 100 of guild 1 failed" in caplog.text
    assert len(tasks) == 0


async def test_closing_lets_running_steps_finish(tasks: MessageTasks, clock: Clock, steps: Steps) -> None:
    tasks.hand_over(A)
    await clock.wake()
    await steps.next_started()

    closing = asyncio.create_task(tasks.close(timeout=2))
    assert await steps.let_one_finish() == A
    async with asyncio.timeout(2):
        await closing

    assert len(tasks) == 0


async def test_closing_still_handles_the_event_a_running_step_returns(
    tasks: MessageTasks, clock: Clock, steps: Steps
) -> None:
    steps.follow_ups[A] = B
    tasks.hand_over(A)
    await clock.wake()
    await steps.next_started()

    closing = asyncio.create_task(tasks.close(timeout=2))
    assert await steps.let_one_finish() == A
    await clock.wake()
    assert await steps.next_started() == B
    await steps.let_one_finish()
    async with asyncio.timeout(2):
        await closing

    assert len(tasks) == 0


async def test_takes_no_events_once_closed(tasks: MessageTasks, steps: Steps) -> None:
    await tasks.close(timeout=2)

    tasks.hand_over(A)

    assert len(tasks) == 0
    assert steps.started.empty()


async def test_closing_cancels_steps_that_take_too_long(
    tasks: MessageTasks, clock: Clock, steps: Steps, caplog: pytest.LogCaptureFixture
) -> None:
    tasks.hand_over(A)
    tasks.hand_over(B)
    await clock.wake()
    await steps.next_started()

    with caplog.at_level(logging.WARNING, logger="starboard.ext.stars.tasks"):
        await tasks.close(timeout=0)

    assert steps.running == 0
    assert steps.finished.empty()
    assert len(tasks) == 0
    assert "Cancelling 2 message tasks that did not finish within 0 seconds" in caplog.text


async def test_an_event_a_step_returns_goes_to_its_own_message(tasks: MessageTasks, clock: Clock, steps: Steps) -> None:
    steps.follow_ups[A] = B
    tasks.hand_over(A)
    await clock.wake()
    await steps.next_started()

    assert await steps.let_one_finish() == A
    assert len(tasks) == 1
    await clock.wake()
    assert await steps.next_started() == B
    await steps.let_one_finish()
    assert len(tasks) == 0


async def test_edits_fold_into_one_edit(tasks: MessageTasks, clock: Clock, steps: Steps) -> None:
    tasks.hand_over(A_EDITED)
    tasks.hand_over(A_EDITED)

    assert await clock.wake() == [1]
    assert await steps.next_started() == A_EDITED
    await steps.let_one_finish()
    assert steps.started.empty()


@pytest.mark.parametrize("events", [[A_EDITED, A, A_EDITED], [A, A_EDITED]], ids=["edit-first", "stars-first"])
async def test_edits_and_stars_fold_into_stars_changed(
    tasks: MessageTasks, clock: Clock, steps: Steps, events: list[MessageEvent]
) -> None:
    for event in events:
        tasks.hand_over(event)

    assert await clock.wake() == [1]
    assert await steps.next_started() == A
    await steps.let_one_finish()
    assert steps.started.empty()
    assert len(tasks) == 0


@pytest.mark.parametrize("deletion", [A_DELETED, A_POST_DELETED], ids=["original", "post"])
async def test_a_deletion_runs_without_waiting(
    tasks: MessageTasks, clock: Clock, steps: Steps, deletion: MessageEvent
) -> None:
    tasks.hand_over(deletion)

    assert await steps.next_started() == deletion
    await steps.let_one_finish()
    assert clock.sleepers == []
    assert len(tasks) == 0


async def test_a_deletion_waits_its_turn_behind_a_running_step(tasks: MessageTasks, clock: Clock, steps: Steps) -> None:
    tasks.hand_over(A)
    await clock.wake()
    await steps.next_started()

    tasks.hand_over(A_DELETED)
    assert steps.started.empty()
    await steps.let_one_finish()

    assert await steps.next_started() == A_DELETED
    await steps.let_one_finish()
    assert clock.sleepers == []
    assert steps.most_running == 1


async def test_stars_do_not_fold_across_a_deletion(tasks: MessageTasks, clock: Clock, steps: Steps) -> None:
    for event in (A, A_DELETED, A_EDITED):
        tasks.hand_over(event)

    assert await clock.wake() == [1]
    assert await steps.next_started() == A
    await steps.let_one_finish()
    assert await steps.next_started() == A_DELETED
    await steps.let_one_finish()
    assert await clock.wake() == [1]
    assert await steps.next_started() == A_EDITED
    await steps.let_one_finish()
    assert len(tasks) == 0
