"""One device profile per registrar session: binding fields and call order."""

from typing import Any, Dict, List

import httpx
import pytest

from reghelp_client import RegHelpClient
from reghelp_client.exceptions import RegHelpError

BINDING: Dict[str, Any] = {
    "status": "pending_integrity",
    "registrarSessionId": "session-0001",
    "profile_id": "prof-42",
    "device_profile": {
        "profile_id": "prof-42",
        "model": "Pixel 8",
        "brand": "google",
        "android_sdk": 35,
        "os_patch": "2026-11-05",
    },
    "keyboxDeviceId": "kb_00ff11",
    "lease_until": "2026-12-14T21:30:00+00:00",
}


async def test_binding_carries_profile_lease_and_keybox() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/whatsapp/registrar/start"
        return httpx.Response(200, json=BINDING)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http) as client:
            binding = await client.start_registrar(
                "whatsapp", "session-0001", "wa", 251234000
            )

    assert binding.profile_id == "prof-42"
    assert binding.lease_until == "2026-12-14T21:30:00+00:00"
    assert binding.keyboxDeviceId == "kb_00ff11"
    assert binding.device_profile["model"] == "Pixel 8"
    # The API does not send these two.
    assert binding.provider is None
    assert binding.appName is None


async def test_attestation_before_a_profile_is_pinned() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(409, json={"detail": "PROFILE_NOT_BOUND"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http, max_retries=0) as client:
            with pytest.raises(RegHelpError) as excinfo:
                await client.get_bound_attestation_token(
                    "whatsapp", "session-0001", "challenge", "wa", 251234000
                )

    assert "PROFILE_NOT_BOUND" in str(excinfo.value)


@pytest.mark.parametrize("signature", [None, "ab" * 32])
async def test_apk_signature_is_optional(signature: Any) -> None:
    calls: List[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"status": "success", "id": "t1"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http) as client:
            await client.get_bound_attestation_token(
                "whatsapp", "session-0001", "challenge", "wa", 251234000, signature
            )

    params = calls[0].url.params
    if signature is None:
        assert "apkSignatureSha256" not in params
    else:
        assert params["apkSignatureSha256"] == signature


async def test_bound_integrity_status_reports_profile_mismatch() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"id": "t1", "status": "error", "message": "PROFILE_MISMATCH"}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http) as client:
            status = await client.get_bound_integrity_status(
                "whatsapp", "t1", "session-0001"
            )

    assert status.status == "error"
    assert status.message == "PROFILE_MISMATCH"


async def test_bound_integrity_rejects_unknown_token_type() -> None:
    calls: List[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"status": "success", "id": "t1"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http) as client:
            with pytest.raises(RegHelpError):
                await client.get_bound_integrity_token(
                    "whatsapp",
                    "session-0001",
                    "wa",
                    "a" * 32,
                    251234000,
                    token_type="premium",
                )

    assert calls == []
