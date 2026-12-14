"""Root exports and the proxy password limit (1.12.0)."""

import builtins
import re
from pathlib import Path
from typing import Any, Dict, List

import httpx
import pytest
from pydantic import ValidationError

import reghelp_client
from reghelp_client import (
    AppDevice,
    NetworkError,
    ProxyConfig,
    ProxyType,
    PushStatusType,
    RegHelpClient,
    RegHelpError,
    exceptions,
    models,
)
from reghelp_client.exceptions import InvalidParameterError


def test_network_error_exported_from_root() -> None:
    assert NetworkError is exceptions.NetworkError
    assert issubclass(NetworkError, RegHelpError)
    assert "NetworkError" in reghelp_client.__all__


def test_push_status_type_exported_from_root() -> None:
    assert PushStatusType is models.PushStatusType
    assert PushStatusType.TWO_FA.value == "2FA"
    assert "PushStatusType" in reghelp_client.__all__


def test_timeout_error_not_exported_from_root() -> None:
    # Exported at the root, it would shadow the built-in after `import *`.
    assert "TimeoutError" not in reghelp_client.__all__
    namespace: Dict[str, Any] = {}
    exec("from reghelp_client import *", namespace)
    assert "TimeoutError" not in namespace
    assert namespace["NetworkError"] is exceptions.NetworkError
    assert namespace["PushStatusType"] is models.PushStatusType
    assert builtins.TimeoutError is not exceptions.TimeoutError


def test_all_names_resolve() -> None:
    for name in reghelp_client.__all__:
        assert hasattr(reghelp_client, name), name


def test_proxy_password_up_to_128_chars() -> None:
    proxy = ProxyConfig(
        type=ProxyType.HTTP, address="p.example.com", port=8080, password="p" * 128
    )
    assert proxy.to_dict()["proxyPassword"] == "p" * 128


def test_proxy_password_over_128_chars_rejected() -> None:
    with pytest.raises(ValidationError):
        ProxyConfig(type=ProxyType.HTTP, address="p.example.com", port=8080, password="p" * 129)


async def test_proxy_password_limit_sends_nothing() -> None:
    calls: List[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, json={"status": "success", "id": "t1"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http) as client:
            with pytest.raises(ValidationError):
                await client.get_recaptcha_mobile_token(
                    app_name="org.telegram.messenger",
                    app_device=AppDevice.ANDROID,
                    app_key="6Lc",
                    app_action="login",
                    proxy=ProxyConfig(
                        type=ProxyType.HTTP,
                        address="p.example.com",
                        port=8080,
                        password="p" * 129,
                    ),
                )
    assert calls == []


def test_version_matches_pyproject() -> None:
    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    declared = re.search(r'^version = "([^"]+)"', pyproject.read_text(), re.M)
    assert declared is not None
    assert reghelp_client.__version__ == declared.group(1)


async def test_integrity_android_sdk_is_optional_and_forwarded() -> None:
    calls: List[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"id": "task", "service": "tg", "product": "integrity",
                                         "price": 1, "balance": 9, "status": "success"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        async with RegHelpClient("test-key", http_client=http) as client:
            args = ("tg", AppDevice.ANDROID, "YWJjZGVmZ2hpamts", 1)
            await client.get_integrity_token(*args)
            await client.get_integrity_token(*args, android_sdk=35)
            for value in (0, 101, "35", True):
                with pytest.raises(InvalidParameterError):
                    await client.get_integrity_token(*args, android_sdk=value)
    assert len(calls) == 2
    assert "androidSdk" not in calls[0].url.params
    assert calls[1].url.params["androidSdk"] == "35"
