"""An email task whose code did not arrive in time ends with status ``timeout``."""

from typing import List

import httpx
import pytest

from reghelp_client import EmailStatusResponse, RegHelpClient, TaskStatus

TIMED_OUT = {
    "id": "t1",
    "status": "timeout",
    "email": "a@example.test",
    "code": None,
    "message": "TIMEOUT",
}


def test_timeout_status_parses() -> None:
    status = EmailStatusResponse.model_validate(TIMED_OUT)

    assert status.status == TaskStatus.TIMEOUT
    assert status.status == "timeout"
    assert status.message == "TIMEOUT"
    assert status.email == "a@example.test"
    assert status.code is None


def test_final_statuses() -> None:
    final = {status for status in TaskStatus if status.is_final}

    assert final == {TaskStatus.DONE, TaskStatus.ERROR, TaskStatus.TIMEOUT}


async def test_get_email_status_returns_timeout_as_is() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/email/getStatus"
        return httpx.Response(200, json=TIMED_OUT)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http) as client:
            status = await client.get_email_status("t1")

    assert status.status == TaskStatus.TIMEOUT
    assert status.message == "TIMEOUT"


@pytest.mark.parametrize("final_status", ["timeout", "error"])
async def test_wait_for_result_stops_on_failed_email_task(final_status: str) -> None:
    calls: List[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(
                200, json={"id": "t1", "status": "wait", "email": "a@example.test"}
            )
        return httpx.Response(200, json={**TIMED_OUT, "status": final_status})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http) as client:
            # The wait's own deadline is far away: only a final status ends it.
            result = await client.wait_for_result(
                "t1", "email", timeout=30.0, poll_interval=0.001
            )

    assert isinstance(result, EmailStatusResponse)
    assert result.status == final_status
    assert result.status.is_final
    assert result.message == "TIMEOUT"
    assert result.code is None
    assert calls == ["/email/getStatus"] * 2
