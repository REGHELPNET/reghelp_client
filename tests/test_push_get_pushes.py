"""Notifications received on an issued push token live on their own endpoint.

The paid result of a push task is the token; reception is an add-on. These tests
pin that down: the SDK reads it from ``/push/getPushes``, never confuses it with
the status, and a wait ends as soon as the answer cannot change.
"""

from typing import Any, Dict, List

import httpx

from reghelp_client import PushListResponse, RegHelpClient, TaskStatus
from reghelp_client.exceptions import TimeoutError as RegHelpTimeoutError

PUSH_BODY: Dict[str, Any] = {
    "aps": {
        "alert": {"title": "Telegram", "body": "Login code: 12345"},
        "mutable-content": 1,
    },
    "msg_id": "7",
    "from_id": "777000",
}


def _client(http: httpx.AsyncClient, **kwargs: object) -> RegHelpClient:
    kwargs.setdefault("retry_delay", 0.001)
    return RegHelpClient("test-key", http_client=http, **kwargs)  # type: ignore[arg-type]


async def test_pushes_are_read_from_their_own_endpoint() -> None:
    seen: List[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(
            200,
            json={
                "id": "t1",
                "status": "done",
                "pushes": [
                    {
                        "receivedAt": "2026-12-13T05:25:57.127000Z",
                        "pushType": 8,
                        "messageId": "236aabe8",
                        "payload": PUSH_BODY,
                    }
                ],
                "pushesUntil": "2026-12-13T05:26:43.046000Z",
                "pushesClosed": "window",
                "pushesCount": 1,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with _client(http) as client:
            received = await client.get_pushes("t1")

    assert seen == ["/push/getPushes"]
    assert isinstance(received, PushListResponse)
    assert received.status == TaskStatus.DONE
    assert received.pushesCount == 1
    assert received.dropped == 0
    assert received.listened is True
    assert received.finished is True
    body = received.pushes[0]
    assert body.pushType == 8
    assert body.messageId == "236aabe8"
    assert body.payload == PUSH_BODY
    assert body.receivedAt.tzinfo is not None
    assert body.receivedAt.utcoffset().total_seconds() == 0


async def test_a_task_nobody_listened_on_carries_no_window() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "t2", "status": "done", "pushesCount": 0})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with _client(http) as client:
            received = await client.get_pushes("t2")

    assert received.pushes == []
    assert received.pushesUntil is None
    assert received.listened is False
    assert received.finished is False


async def test_count_above_stored_bodies_reports_what_was_dropped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "t3",
                "status": "done",
                "pushes": [
                    {
                        "receivedAt": "2026-12-13T05:25:57.127000Z",
                        "messageId": "a1",
                        "payload": {"raw": "AAEC"},
                    }
                ],
                "pushesUntil": "2026-12-13T05:26:43.046000Z",
                "pushesCount": 9,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with _client(http) as client:
            received = await client.get_pushes("t3")

    assert received.dropped == 8
    assert received.pushes[0].pushType is None
    assert received.pushes[0].payload == {"raw": "AAEC"}


async def test_an_unexpected_status_string_still_reads() -> None:
    """A status the enum does not know must not cost the caller the bodies."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "t4", "status": "unknown", "pushesCount": 0})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with _client(http) as client:
            received = await client.get_pushes("t4")

    assert received.status == "unknown"


async def test_wait_returns_on_the_first_notification() -> None:
    polls: List[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        polls.append(1)
        if len(polls) < 3:
            return httpx.Response(
                200,
                json={
                    "id": "t5",
                    "status": "done",
                    "pushes": [],
                    "pushesUntil": "2026-12-13T05:26:43.046000Z",
                    "pushesCount": 0,
                },
            )
        return httpx.Response(
            200,
            json={
                "id": "t5",
                "status": "done",
                "pushes": [
                    {
                        "receivedAt": "2026-12-13T05:25:57.127000Z",
                        "pushType": 8,
                        "messageId": "236aabe8",
                        "payload": PUSH_BODY,
                    }
                ],
                "pushesUntil": "2026-12-13T05:26:43.046000Z",
                "pushesCount": 1,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with _client(http) as client:
            received = await client.wait_for_push("t5", timeout=5.0, poll_interval=0.001)

    assert len(polls) == 3
    assert received.pushes[0].payload == PUSH_BODY


async def test_wait_stops_at_once_when_nothing_can_arrive() -> None:
    """A closed window, or none at all, ends the wait on the first read."""
    polls: List[str] = []

    def closed(request: httpx.Request) -> httpx.Response:
        polls.append("closed")
        return httpx.Response(
            200,
            json={
                "id": "t6",
                "status": "done",
                "pushes": [],
                "pushesUntil": "2026-12-13T05:26:43.046000Z",
                "pushesClosed": "window",
                "pushesCount": 0,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(closed)) as http:
        async with _client(http) as client:
            received = await client.wait_for_push("t6", timeout=5.0, poll_interval=0.001)
    assert len(polls) == 1
    assert received.finished is True

    def never_listened(request: httpx.Request) -> httpx.Response:
        polls.append("no-window")
        return httpx.Response(200, json={"id": "t7", "status": "done", "pushesCount": 0})

    async with httpx.AsyncClient(transport=httpx.MockTransport(never_listened)) as http:
        async with _client(http) as client:
            received = await client.wait_for_push("t7", timeout=5.0, poll_interval=0.001)
    assert polls[-1] == "no-window"
    assert received.listened is False


async def test_wait_times_out_while_the_window_is_open_and_empty() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "t8",
                "status": "done",
                "pushes": [],
                "pushesUntil": "2026-12-13T05:26:43.046000Z",
                "pushesCount": 0,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with _client(http) as client:
            try:
                await client.wait_for_push("t8", timeout=0.05, poll_interval=0.001)
            except RegHelpTimeoutError:
                pass
            else:  # pragma: no cover - the wait must not succeed here
                raise AssertionError("an open empty window must time out")


async def test_a_503_does_not_end_the_wait() -> None:
    calls: List[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(503, json={"detail": "EXTERNAL_ERROR"})
        return httpx.Response(
            200,
            json={
                "id": "t9",
                "status": "done",
                "pushes": [
                    {
                        "receivedAt": "2026-12-13T05:25:57.127000Z",
                        "messageId": "b2",
                        "payload": PUSH_BODY,
                    }
                ],
                "pushesUntil": "2026-12-13T05:26:43.046000Z",
                "pushesCount": 1,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with _client(http, max_retries=0) as client:
            received = await client.wait_for_push("t9", timeout=5.0, poll_interval=0.001)

    assert len(calls) >= 3
    assert received.pushes[0].messageId == "b2"


async def test_a_503_on_getpushes_is_a_failed_read_not_a_lost_request() -> None:
    """The SDK repeats it, as it does a getStatus read: nothing was written."""
    calls: List[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if len(calls) < 3:
            return httpx.Response(503, json={"detail": "EXTERNAL_ERROR"})
        return httpx.Response(200, json={"id": "t10", "status": "done", "pushesCount": 0})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with _client(http, max_retries=3) as client:
            received = await client.get_pushes("t10")

    assert calls == ["/push/getPushes"] * 3
    assert received.pushesCount == 0
