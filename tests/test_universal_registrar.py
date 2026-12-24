"""The universal Registrar API shares one session across both task types."""

import httpx
import pytest

from reghelp_client import RegHelpClient
from reghelp_client.exceptions import InvalidParameterError


@pytest.mark.parametrize("enc_length", [8192, 16384])
async def test_universal_registrar_flow_and_large_enc(enc_length: int) -> None:
    paths = []
    enc = "A" * enc_length

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        params = request.url.params
        paths.append(path)
        assert params["registrarSessionId"] == "session-0001"
        if path == "/registrar/start":
            assert params["appName"] == "wa"
            assert "appVersionCode" not in params
            return httpx.Response(200, json={"status": "pending_integrity", "registrarSessionId": "session-0001"})
        if path == "/registrar/getBinding":
            return httpx.Response(200, json={"status": "bound", "profile_id": "prof-42"})
        if path == "/registrar/integrity/getToken":
            assert params["type"] == "std"
            assert params["requestHash"] == "hash-example"
            assert "nonce" not in params
            return httpx.Response(200, json={"id": "integrity-task", "status": "success"})
        if path == "/registrar/integrity/getStatus":
            assert params["id"] == "integrity-task"
            return httpx.Response(200, json={"id": "integrity-task", "status": "done", "token": "token-example"})
        if path == "/registrar/attestation/getToken":
            assert params["authkey"] == "YWJjZA=="
            assert params["enc"] == enc
            assert params["ref"] == "developer-code"
            assert params["webHook"] == "https://example.test/hook"
            assert request.headers["Idempotency-Key"] == "stable-operation-id"
            assert "appName" not in params
            return httpx.Response(200, json={"id": "attestation-task", "status": "success"})
        assert path == "/registrar/attestation/getStatus"
        assert params["id"] == "attestation-task"
        return httpx.Response(200, json={"id": "attestation-task", "status": "done", "authorization": "chain", "sign": "signature"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http) as client:
            binding = await client.start_universal_registrar("session-0001", "wa")
            assert binding.registrarSessionId == "session-0001"
            assert (await client.get_universal_registrar_binding("session-0001")).profile_id == "prof-42"
            task = await client.get_universal_integrity_token("session-0001", request_hash="hash-example")
            assert (await client.get_universal_integrity_status(task.id, "session-0001")).token == "token-example"
            att_task = await client.get_universal_attestation_token(
                "session-0001", "YWJjZA==", enc=enc, ref="developer-code",
                webhook="https://example.test/hook", request_id="stable-operation-id",
            )
            assert (await client.get_universal_attestation_status(att_task.id, "session-0001")).sign == "signature"

    assert paths == [
        "/registrar/start", "/registrar/getBinding", "/registrar/integrity/getToken",
        "/registrar/integrity/getStatus", "/registrar/attestation/getToken",
        "/registrar/attestation/getStatus",
    ]


async def test_universal_enc_over_limit_is_rejected_before_request() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        pytest.fail("oversized enc must not be sent")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http) as client:
            with pytest.raises(InvalidParameterError):
                await client.get_universal_attestation_token(
                    "session-0001", "YWJjZA==", enc="A" * 16385
                )


async def test_universal_classic_uses_nonce() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/registrar/integrity/getToken"
        assert request.url.params["type"] == "classic"
        assert request.url.params["nonce"] == "classic-nonce"
        assert "requestHash" not in request.url.params
        return httpx.Response(200, json={"id": "t1"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http) as client:
            await client.get_universal_integrity_token(
                "session-0001", nonce="classic-nonce", token_type="classic"
            )


async def test_whatsapp_route_preserves_8192_character_body_signature() -> None:
    enc = "A" * 8192

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/whatsapp/attestation/getToken":
            assert request.url.params["enc"] == enc
            return httpx.Response(200, json={"id": "attestation-task"})
        assert request.url.path == "/whatsapp/attestation/getStatus"
        return httpx.Response(200, json={"id": "attestation-task", "status": "done", "sign": "signature"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http) as client:
            task = await client.get_bound_attestation_token(
                "whatsapp", "session-0001", "YWJjZA==", "wa", 251234000, enc=enc
            )
            status = await client.get_bound_attestation_status(
                "whatsapp", task.id, "session-0001"
            )
    assert status.sign == "signature"
