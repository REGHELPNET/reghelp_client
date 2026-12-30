"""
Main client for the REGHelp API.

Provides an asynchronous interface to work with all REGHelp services.
"""

import asyncio
import logging
import re
from types import TracebackType
from typing import Any, Dict, Optional, Type, Union, cast
from uuid import uuid4

import httpx

from .exceptions import (
    ExternalServiceError,
    InsufficientFundsError,
    InvalidParameterError,
    MaintenanceModeError,
    NetworkError,
    RateLimitError,
    RegHelpError,
    ServiceDisabledError,
    ServiceUnavailableError,
    TaskNotFoundError,
    UnauthorizedError,
)
from .exceptions import (
    TimeoutError as RegHelpTimeoutError,
)
from .models import (
    AppDevice,
    AppParamsResponse,
    AttestationStatusResponse,
    BalanceResponse,
    BoundArtifactTaskResponse,
    BoundAttestationStatusResponse,
    BoundIntegrityStatusResponse,
    EmailGetResponse,
    EmailStatusResponse,
    EmailStockResponse,
    EmailType,
    IntegrityStatusResponse,
    IntegrityTokenType,
    ProxyConfig,
    PushListResponse,
    PushStatusResponse,
    PushStatusType,
    RecaptchaMobileStatusResponse,
    RegistrarBindingResponse,
    TaskStatus,
    TokenResponse,
    VoipStatusResponse,
)

logger = logging.getLogger(__name__)


class RegHelpClient:
    """
    Asynchronous client for working with the REGHelp API.

    Supports all services: Push, Email, Integrity, VoIP Push, Recaptcha Mobile.
    """

    DEFAULT_BASE_URL = "https://api.reghelp.net"
    DEFAULT_TIMEOUT = 30.0
    DEFAULT_MAX_RETRIES = 3
    DEFAULT_RETRY_DELAY = 1.0
    _PROVIDER_RE = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
    # Upper bound for a server-sent Retry-After hint, in seconds.
    MAX_RETRY_AFTER = 30.0
    # HTTP 503 with one of these ids is a deliberate state, not a transient
    # failure, so it is never retried.
    _NON_TRANSIENT_503_IDS = frozenset({"SERVICE_DISABLED", "MAINTENANCE_MODE"})

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_delay: float = DEFAULT_RETRY_DELAY,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        """
        Initialize the client.

        Args:
            api_key: API key for authentication
            base_url: Base API URL (default https://api.reghelp.net)
            timeout: Request timeout in seconds
            max_retries: Maximum number of retries on errors
            retry_delay: Delay between retries in seconds
            http_client: Custom HTTP client (optional)
        """
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_delay = retry_delay

        # Create HTTP client if not provided
        if http_client is None:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(timeout),
                limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
                follow_redirects=True,
            )
            self._owns_http_client = True
        else:
            self._http_client = http_client
            self._owns_http_client = False

    async def __aenter__(self) -> "RegHelpClient":
        """Async context manager entry."""
        return self

    async def __aexit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc_val: Optional[BaseException],
        exc_tb: Optional[TracebackType],
    ) -> None:
        """Async context manager exit."""
        await self.close()

    async def close(self) -> None:
        """Close HTTP client."""
        if self._owns_http_client:
            await self._http_client.aclose()

    def _build_url(self, endpoint: str) -> str:
        """Build full URL for endpoint."""
        return f"{self.base_url}/{endpoint.lstrip('/')}"

    @classmethod
    def _provider_endpoint(cls, provider: str, endpoint: str) -> str:
        """Build a provider-scoped API path without permitting path injection."""
        normalized = str(provider or "").strip().lower()
        if not cls._PROVIDER_RE.fullmatch(normalized):
            raise InvalidParameterError(
                "provider must match ^[a-z][a-z0-9_-]{0,63}$"
            )
        return f"/{normalized}/{endpoint.lstrip('/')}"

    @staticmethod
    def _required_text(value: str, name: str) -> str:
        normalized = str(value or "").strip()
        if not normalized:
            raise InvalidParameterError(f"{name} is required")
        return normalized

    @staticmethod
    def _positive_version_code(value: int) -> int:
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 1
            or value > 2_147_483_647
        ):
            raise InvalidParameterError(
                "app_version_code must be an int in range 1..2_147_483_647"
            )
        return value

    def _build_params(self, **kwargs: Any) -> Dict[str, str]:
        """Build request parameters with API key."""
        params = {"apiKey": self.api_key}
        for key, value in kwargs.items():
            if value is not None:
                if isinstance(value, bool):
                    params[key] = str(value).lower()
                else:
                    params[key] = str(value)
        return params

    @staticmethod
    def _idempotency_headers(request_id: Optional[str]) -> Dict[str, str]:
        """Build the ``Idempotency-Key`` header block for paid task creation.

        The public ``request_id=`` argument is the canonical idempotency token.
        It travels as an HTTP header (``Idempotency-Key``) rather than a query
        parameter so the Key API can dedupe repeated paid task creation. When the caller omits ``request_id``, generate one
        once for this logical SDK call; ``_make_request`` then preserves the
        same header across its internal retries. Callers retrying the whole SDK
        method after an ambiguous network outcome should pass their original
        ``request_id`` explicitly.
        """
        token = str(request_id or "").strip()
        return {"Idempotency-Key": token or str(uuid4())}

    def _map_error_code(
        self, error_id: str, status_code: int, task_id: Optional[str] = None
    ) -> RegHelpError:
        """Map error codes to corresponding exceptions."""
        if status_code == 401:
            return UnauthorizedError()

        if status_code == 402 or error_id == "INSUFFICIENT_FUNDS":
            return InsufficientFundsError()

        if error_id in ("UNAUTHORIZED", "NOT_AUTHORIZED"):
            return UnauthorizedError()

        if error_id == "RATE_LIMIT":
            return RateLimitError()
        elif error_id == "SERVICE_DISABLED":
            return ServiceDisabledError("unknown")
        elif error_id == "MAINTENANCE_MODE":
            return MaintenanceModeError()
        elif error_id == "TASK_NOT_FOUND":
            if task_id:
                return TaskNotFoundError(task_id)
            else:
                # If task_id is unknown, use generic error
                return RegHelpError("Task not found", status_code=status_code)
        elif error_id == "INVALID_PARAM":
            return InvalidParameterError()
        elif error_id in ("EXTERNAL_ERROR", "UPSTREAM_ERROR"):
            return ExternalServiceError()
        else:
            return RegHelpError(f"Unknown error: {error_id}", status_code=status_code)

    @staticmethod
    def _is_read_only_poll(endpoint: str, method: str) -> bool:
        """True for the GET reads a client polls, which are safe to repeat.

        ``.../getStatus`` and ``/push/getPushes``: neither creates a task, moves
        money nor writes anything, so a 503 on them is a failed read rather than
        a lost request, and repeating it cannot cost the caller twice.
        """
        if method.upper() != "GET":
            return False
        path = endpoint.rstrip("/")
        return path.endswith("/getStatus") or path.endswith("/getPushes")

    @classmethod
    def _retry_after_seconds(cls, response: httpx.Response) -> Optional[float]:
        """Parse a ``Retry-After`` header given in seconds; ignore other forms."""
        raw = response.headers.get("Retry-After")
        if raw is None:
            return None
        try:
            value = float(raw.strip())
        except ValueError:
            return None
        if value < 0 or value != value:  # negative or NaN
            return None
        return min(value, cls.MAX_RETRY_AFTER)

    async def _make_request(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        retry_count: int = 0,
        task_id: Optional[str] = None,
        *,
        allow_error_status: bool = False,
        method: str = "GET",
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Execute HTTP request with error handling and retry logic.

        ``method`` is GET by default (every endpoint in this client takes
        query-string params over GET). With ``method="POST"`` params still go
        on the query string and the body stays empty.

        ``headers`` carries request-scoped HTTP headers (e.g. the
        ``Idempotency-Key`` used by paid task-creation endpoints). It is
        preserved verbatim across every retry so an idempotent request keeps
        the same key on a 429/timeout/network re-send.

        HTTP 503 on a ``.../getStatus`` or ``/push/getPushes`` read is treated
        as temporary: the request is repeated up to
        ``max_retries`` times, waiting for the server's ``Retry-After`` when it
        is sent, and then surfaces as ``ServiceUnavailableError``. Other
        endpoints are not repeated on 503.
        """
        url = self._build_url(endpoint)
        request_params = self._build_params(**(params or {}))

        try:
            # Mask apiKey in logs
            masked_params = dict(request_params)
            if "apiKey" in masked_params:
                api_key_value = masked_params["apiKey"]
                if isinstance(api_key_value, str) and len(api_key_value) > 8:
                    masked_params["apiKey"] = f"{api_key_value[:4]}***{api_key_value[-4:]}"
                else:
                    masked_params["apiKey"] = "***"

            logger.debug(f"Making {method} request to {url} with params: {masked_params}")

            if method.upper() == "POST":
                response = await self._http_client.post(
                    url, params=request_params, headers=headers
                )
            else:
                response = await self._http_client.get(
                    url, params=request_params, headers=headers
                )

            # Check status code
            if response.status_code == 200:
                try:
                    data: Dict[str, Any] = response.json()

                    # Check for errors in response
                    if data.get("status") == "error" and not allow_error_status:
                        error_id = data.get("id") or data.get("detail", "UNKNOWN_ERROR")
                        raise self._map_error_code(error_id, response.status_code, task_id)

                    return data

                except ValueError as e:
                    raise RegHelpError(f"Invalid JSON response: {e}") from e

            elif response.status_code == 429:
                if retry_count < self.max_retries:
                    await asyncio.sleep(self.retry_delay * (2**retry_count))
                    return await self._make_request(
                        endpoint,
                        params,
                        retry_count + 1,
                        task_id,
                        allow_error_status=allow_error_status,
                        method=method,
                        headers=headers,
                    )
                else:
                    raise RateLimitError()

            elif response.status_code == 401:
                raise UnauthorizedError()

            elif response.status_code == 503 and self._is_read_only_poll(endpoint, method):
                error_id = ""
                try:
                    error_data = response.json()
                    if isinstance(error_data, dict):
                        error_id = str(error_data.get("id") or error_data.get("detail") or "")
                except ValueError:
                    pass  # a proxy answered instead of the API; still temporary

                if error_id in self._NON_TRANSIENT_503_IDS:
                    raise self._map_error_code(error_id, response.status_code, task_id)

                retry_after = self._retry_after_seconds(response)
                if retry_count < self.max_retries:
                    delay = (
                        retry_after
                        if retry_after is not None
                        else self.retry_delay * (2**retry_count)
                    )
                    await asyncio.sleep(delay)
                    return await self._make_request(
                        endpoint,
                        params,
                        retry_count + 1,
                        task_id,
                        allow_error_status=allow_error_status,
                        method=method,
                        headers=headers,
                    )
                raise ServiceUnavailableError(retry_after=retry_after)

            else:
                # Try to get error details from response
                try:
                    error_data = response.json()
                    error_id = error_data.get("id") or error_data.get("detail", "HTTP_ERROR")
                    raise self._map_error_code(error_id, response.status_code, task_id)
                except ValueError as e:
                    raise RegHelpError(
                        f"HTTP {response.status_code}: {response.text}",
                        status_code=response.status_code,
                    ) from e

        except httpx.TimeoutException as e:
            if retry_count < self.max_retries:
                await asyncio.sleep(self.retry_delay * (2**retry_count))
                return await self._make_request(
                    endpoint,
                    params,
                    retry_count + 1,
                    task_id,
                    allow_error_status=allow_error_status,
                    method=method,
                    headers=headers,
                )
            else:
                raise RegHelpTimeoutError(self.timeout) from e

        except httpx.RequestError as e:
            if retry_count < self.max_retries:
                await asyncio.sleep(self.retry_delay * (2**retry_count))
                return await self._make_request(
                    endpoint,
                    params,
                    retry_count + 1,
                    task_id,
                    allow_error_status=allow_error_status,
                    method=method,
                    headers=headers,
                )
            else:
                raise NetworkError(f"Network error: {e}", original_error=e) from e

    # Health check
    async def health_check(self) -> bool:
        """
        Check API availability.

        Returns:
            True if API is available
        """
        try:
            # Health endpoint doesn't require API key
            url = self._build_url("/health")
            response = await self._http_client.get(url)
            return response.status_code == 200
        except Exception:
            return False

    # Balance operations
    async def get_balance(self) -> BalanceResponse:
        """
        Get current account balance.

        Returns:
            Balance information
        """
        data = await self._make_request("/balance")
        return BalanceResponse(**data)

    # Universal registrar operations
    async def start_universal_registrar(
        self,
        registrar_session_id: str,
        app_name: str,
        app_version_code: Optional[int] = None,
        *,
        request_id: Optional[str] = None,
    ) -> RegistrarBindingResponse:
        """Bind one device profile for Integrity and Attestation under ``/registrar``."""
        params: Dict[str, Any] = {
            "registrarSessionId": self._required_text(registrar_session_id, "registrar_session_id"),
            "appName": self._required_text(app_name, "app_name"),
        }
        if app_version_code is not None:
            params["appVersionCode"] = self._positive_version_code(app_version_code)
        data = await self._make_request(
            "/registrar/start", params, headers=self._idempotency_headers(request_id)
        )
        return RegistrarBindingResponse(**data)

    async def get_universal_registrar_binding(
        self, registrar_session_id: str
    ) -> RegistrarBindingResponse:
        """Read an existing universal binding; an unknown session returns HTTP 404."""
        data = await self._make_request(
            "/registrar/getBinding",
            {"registrarSessionId": self._required_text(registrar_session_id, "registrar_session_id")},
            allow_error_status=True,
        )
        return RegistrarBindingResponse(**data)

    async def get_universal_integrity_token(
        self,
        registrar_session_id: str,
        *,
        app_name: Optional[str] = None,
        request_hash: Optional[str] = None,
        nonce: Optional[str] = None,
        app_version_code: Optional[int] = None,
        token_type: Union[IntegrityTokenType, str] = IntegrityTokenType.STD,
        ref: Optional[str] = None,
        webhook: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> BoundArtifactTaskResponse:
        """Create a Standard or Classic Integrity task on the universal binding."""
        raw_type = token_type.value if isinstance(token_type, IntegrityTokenType) else str(token_type)
        mode = raw_type.strip().lower()
        if mode in {"std", "standard", "express"}:
            mode = "std"
            if not (request_hash or nonce):
                raise InvalidParameterError("request_hash or nonce is required for Standard Integrity")
        elif mode in {"classic", "default"}:
            mode = "classic"
            if not nonce:
                raise InvalidParameterError("nonce is required for Classic Integrity")
        else:
            raise InvalidParameterError("token_type must be 'std' or 'classic'")
        params: Dict[str, Any] = {
            "registrarSessionId": self._required_text(registrar_session_id, "registrar_session_id"),
            "type": mode,
        }
        if app_name is not None:
            params["appName"] = self._required_text(app_name, "app_name")
        if request_hash is not None:
            params["requestHash"] = self._required_text(request_hash, "request_hash")
        if nonce is not None:
            params["nonce"] = self._required_text(nonce, "nonce")
        if app_version_code is not None:
            params["appVersionCode"] = self._positive_version_code(app_version_code)
        if ref is not None:
            params["ref"] = ref
        if webhook is not None:
            params["webHook"] = webhook
        data = await self._make_request(
            "/registrar/integrity/getToken", params,
            headers=self._idempotency_headers(request_id),
        )
        return BoundArtifactTaskResponse(**data)

    async def get_universal_integrity_status(
        self, task_id: str, registrar_session_id: str
    ) -> BoundIntegrityStatusResponse:
        """Poll a universal Integrity task, including its error payload."""
        task = self._required_text(task_id, "task_id")
        data = await self._make_request(
            "/registrar/integrity/getStatus",
            {"id": task, "registrarSessionId": self._required_text(registrar_session_id, "registrar_session_id")},
            task_id=task,
            allow_error_status=True,
        )
        return BoundIntegrityStatusResponse(**data)

    async def get_universal_attestation_token(
        self,
        registrar_session_id: str,
        authkey: str,
        *,
        app_name: Optional[str] = None,
        app_version_code: Optional[int] = None,
        apk_signature_sha256: Optional[str] = None,
        enc: Optional[str] = None,
        ref: Optional[str] = None,
        webhook: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> BoundArtifactTaskResponse:
        """Create a universal Key Attestation task, optionally signing ``enc``."""
        params: Dict[str, Any] = {
            "registrarSessionId": self._required_text(registrar_session_id, "registrar_session_id"),
            "authkey": self._required_text(authkey, "authkey"),
        }
        if app_name is not None:
            params["appName"] = self._required_text(app_name, "app_name")
        if app_version_code is not None:
            params["appVersionCode"] = self._positive_version_code(app_version_code)
        if apk_signature_sha256 is not None:
            params["apkSignatureSha256"] = apk_signature_sha256
        if enc is not None:
            if len(enc) > 16384:
                raise InvalidParameterError("enc must be at most 16384 characters")
            params["enc"] = enc
        if ref is not None:
            params["ref"] = ref
        if webhook is not None:
            params["webHook"] = webhook
        data = await self._make_request(
            "/registrar/attestation/getToken", params,
            headers=self._idempotency_headers(request_id),
        )
        return BoundArtifactTaskResponse(**data)

    async def get_universal_attestation_status(
        self, task_id: str, registrar_session_id: str
    ) -> BoundAttestationStatusResponse:
        """Poll a universal Key Attestation task for the chain and optional sign."""
        task = self._required_text(task_id, "task_id")
        data = await self._make_request(
            "/registrar/attestation/getStatus",
            {"id": task, "registrarSessionId": self._required_text(registrar_session_id, "registrar_session_id")},
            task_id=task,
            allow_error_status=True,
        )
        return BoundAttestationStatusResponse(**data)

    # Provider registrar operations
    async def get_provider_app_params(
        self,
        provider: str,
        app_name: str,
    ) -> AppParamsResponse:
        """Get the current parameters of a provider application (pass ``params`` on as is)."""
        app = self._required_text(app_name, "app_name")
        data = await self._make_request(
            self._provider_endpoint(provider, "/appParams"),
            {"app": app},
        )
        return AppParamsResponse(**data)

    async def start_registrar(
        self,
        provider: str,
        registrar_session_id: str,
        app_name: str,
        app_version_code: int,
        *,
        request_id: Optional[str] = None,
    ) -> RegistrarBindingResponse:
        """Idempotently bind an Android profile to a client-owned registrar session."""
        params: Dict[str, Any] = {
            "registrarSessionId": self._required_text(
                registrar_session_id, "registrar_session_id"
            ),
            "appName": self._required_text(app_name, "app_name"),
            "appVersionCode": self._positive_version_code(app_version_code),
        }
        data = await self._make_request(
            self._provider_endpoint(provider, "/registrar/start"),
            params,
            headers=self._idempotency_headers(request_id),
        )
        return RegistrarBindingResponse(**data)

    async def get_registrar_binding(
        self,
        provider: str,
        registrar_session_id: str,
    ) -> RegistrarBindingResponse:
        """Read the profile binding for a client-owned registrar session.

        An unknown session is a normal, readable outcome — the Key API returns
        ``{"status": "not_found", "registrarSessionId": ..., "profile_id": null,
        "device_profile": {}}`` with HTTP 200. This is parsed into a
        :class:`RegistrarBindingResponse` with ``status == "not_found"`` rather
        than raised as an error, so callers can branch on the status field.
        """
        data = await self._make_request(
            self._provider_endpoint(provider, "/registrar/getBinding"),
            {
                "registrarSessionId": self._required_text(
                    registrar_session_id, "registrar_session_id"
                )
            },
            allow_error_status=True,
        )
        return RegistrarBindingResponse(**data)

    async def get_bound_integrity_token(
        self,
        provider: str,
        registrar_session_id: str,
        app_name: str,
        nonce: str,
        app_version_code: int,
        *,
        token_type: Optional[Union[IntegrityTokenType, str]] = None,
        request_id: Optional[str] = None,
    ) -> BoundArtifactTaskResponse:
        """Create a Play Integrity task on the registrar session's bound profile.

        Pins a profile to the session when it has none yet, so this may be the
        first call of a session. The Android API level comes from the bound
        profile; there is no ``android_sdk`` parameter here.
        """
        params: Dict[str, Any] = {
            "registrarSessionId": self._required_text(
                registrar_session_id, "registrar_session_id"
            ),
            "appName": self._required_text(app_name, "app_name"),
            "nonce": self._required_text(nonce, "nonce"),
            "appVersionCode": self._positive_version_code(app_version_code),
        }
        if token_type is not None:
            raw_type = (
                token_type.value if isinstance(token_type, IntegrityTokenType) else str(token_type)
            )
            normalized_type = raw_type.strip().lower()
            if normalized_type in {"std", "standard", "express"}:
                params["type"] = "std"
            elif normalized_type in {"classic", "default"}:
                params["type"] = "classic"
            else:
                raise InvalidParameterError(
                    f"Unsupported integrity token_type: {raw_type!r}. "
                    "Expected 'classic' or 'std'."
                )
        data = await self._make_request(
            self._provider_endpoint(provider, "/integrity/getToken"),
            params,
            headers=self._idempotency_headers(request_id),
        )
        return BoundArtifactTaskResponse(**data)

    async def get_bound_integrity_status(
        self,
        provider: str,
        task_id: str,
        registrar_session_id: str,
    ) -> BoundIntegrityStatusResponse:
        """Poll a bound Play Integrity task without losing provider error payloads."""
        task = self._required_text(task_id, "task_id")
        data = await self._make_request(
            self._provider_endpoint(provider, "/integrity/getStatus"),
            {
                "id": task,
                "registrarSessionId": self._required_text(
                    registrar_session_id, "registrar_session_id"
                ),
            },
            task_id=task,
            allow_error_status=True,
        )
        return BoundIntegrityStatusResponse(**data)

    async def get_bound_attestation_token(
        self,
        provider: str,
        registrar_session_id: str,
        authkey: str,
        app_name: str,
        app_version_code: int,
        apk_signature_sha256: Optional[str] = None,
        *,
        enc: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> BoundArtifactTaskResponse:
        """Create a Key Attestation task on the registrar session's bound profile.

        The session must already have a profile: call ``start_registrar`` or
        ``get_bound_integrity_token`` first, otherwise the API answers HTTP 409
        with ``PROFILE_NOT_BOUND``. The chain is issued for that profile, so it
        matches the Play Integrity tokens of the same session.

        ``apk_signature_sha256`` is optional: omitted, the API fills it in for
        the application's current release.
        """
        params: Dict[str, Any] = {
            "registrarSessionId": self._required_text(
                registrar_session_id, "registrar_session_id"
            ),
            "authkey": self._required_text(authkey, "authkey"),
            "appName": self._required_text(app_name, "app_name"),
            "appVersionCode": self._positive_version_code(app_version_code),
        }
        if apk_signature_sha256:
            params["apkSignatureSha256"] = apk_signature_sha256
        if enc:
            params["enc"] = enc
        data = await self._make_request(
            self._provider_endpoint(provider, "/attestation/getToken"),
            params,
            headers=self._idempotency_headers(request_id),
        )
        return BoundArtifactTaskResponse(**data)

    async def get_bound_attestation_status(
        self,
        provider: str,
        task_id: str,
        registrar_session_id: str,
    ) -> BoundAttestationStatusResponse:
        """Poll a bound Key Attestation task without losing rebind markers."""
        task = self._required_text(task_id, "task_id")
        data = await self._make_request(
            self._provider_endpoint(provider, "/attestation/getStatus"),
            {
                "id": task,
                "registrarSessionId": self._required_text(
                    registrar_session_id, "registrar_session_id"
                ),
            },
            task_id=task,
            allow_error_status=True,
        )
        return BoundAttestationStatusResponse(**data)

    # Push operations
    async def get_push_token(
        self,
        app_name: str,
        app_device: AppDevice,
        app_version: Optional[str] = None,
        app_build: Optional[str] = None,
        ref: Optional[str] = None,
        webhook: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> TokenResponse:
        """
        Create task for getting push token.

        Args:
            app_name: Application name (tg, tg_beta, tg_x, tgiOS)
            app_device: Device type (iOS/Android)
            app_version: Application version (optional)
            app_build: Build number (optional)
            ref: Referral tag (optional)
            webhook: URL for webhook notifications (optional)
            request_id: Stable idempotency key for retrying the same paid task intent.

        Returns:
            Information about created task
        """
        params = {
            "appName": app_name,
            "appDevice": app_device.value,
        }

        if app_version:
            params["appVersion"] = app_version
        if app_build:
            params["appBuild"] = app_build
        if ref:
            params["ref"] = ref
        if webhook:
            params["webHook"] = webhook

        data = await self._make_request(
            "/push/getToken",
            params,
            headers=self._idempotency_headers(request_id),
        )
        return TokenResponse(**data)

    async def get_push_status(self, task_id: str) -> PushStatusResponse:
        """
        Get push token task status.

        Args:
            task_id: Task ID

        Returns:
            Task status
        """
        data = await self._make_request(
            "/push/getStatus",
            {"id": task_id},
            task_id=task_id,
            allow_error_status=True,
        )
        return PushStatusResponse(**data)

    async def get_pushes(self, task_id: str) -> PushListResponse:
        """
        Get the notifications received on an issued push token.

        Free: the paid result is the token, so this call never changes the task,
        charges or refunds, and it may be polled faster than the status.

        ``pushesUntil`` absent means this task has no reception and no
        notification will appear for it. That is a normal answer, not an error.
        ``pushesClosed`` set means reception has ended and polling can stop.

        Whether a body is readable depends on how the token was registered with
        Telegram: ``account.registerDevice`` takes a ``secret``. Without one,
        which plain APNs (``token_type=1``) allows, Telegram sends the alert in
        the clear with the code in ``aps.alert``. With a 256-byte key, required
        for FCM (``token_type=2``) and VoIP (``token_type=9``) and always set by
        the official clients, Telegram encrypts the body: the ciphertext arrives
        in a ``p`` field, next to fields the transport adds itself
        (``google.c.sender.id`` on FCM). REGHelp does not have that key and
        cannot decrypt the body.

        Args:
            task_id: Task ID of /push/getToken or /pushVoip/getToken

        Returns:
            Notifications stored for the task
        """
        data = await self._make_request(
            "/push/getPushes",
            {"id": task_id},
            task_id=task_id,
            allow_error_status=True,
        )
        return PushListResponse(**data)

    async def wait_for_push(
        self,
        task_id: str,
        timeout: float = 90.0,
        poll_interval: float = 2.0,
    ) -> PushListResponse:
        """
        Poll ``get_pushes`` until a notification arrives or reception ends.

        Returns as soon as there is something to read, so a caller waiting for a
        verification code gets it without waiting out the whole window. Returns
        just as readily when nothing can arrive any more -- reception ended, or
        the task has no reception -- instead of polling to the deadline for an
        answer that cannot change.

        A temporary HTTP 503 does not end the wait: polling continues until
        ``timeout``, as in ``wait_for_result``.

        What arrives is the body as the transport delivered it: readable only if
        the token was registered without a ``secret``; otherwise the ciphertext
        sits in ``payload['p']`` and is yours to decrypt. See ``get_pushes``.

        Args:
            task_id: Task ID of /push/getToken or /pushVoip/getToken
            timeout: Maximum wait time in seconds
            poll_interval: Interval between checks in seconds

        Returns:
            The last answer read, whether or not it carries notifications

        Raises:
            RegHelpTimeoutError: If the window is still open and empty at timeout
        """
        start_time = asyncio.get_event_loop().time()
        last_unavailable: Optional[ServiceUnavailableError] = None

        while True:
            elapsed = asyncio.get_event_loop().time() - start_time
            if elapsed > timeout:
                raise RegHelpTimeoutError(timeout) from last_unavailable

            remaining = timeout - elapsed
            try:
                received = await asyncio.wait_for(
                    self.get_pushes(task_id), timeout=max(remaining, 0.001)
                )
            except asyncio.TimeoutError:
                raise RegHelpTimeoutError(timeout) from last_unavailable
            except ServiceUnavailableError as e:
                last_unavailable = e
                pause = max(poll_interval, e.retry_after or 0.0)
                remaining = timeout - (asyncio.get_event_loop().time() - start_time)
                if remaining <= 0:
                    raise RegHelpTimeoutError(timeout) from e
                await asyncio.sleep(min(pause, remaining))
                continue

            # Something to read, or nothing more can come: either way, done.
            if received.pushes or received.finished or not received.listened:
                return received

            remaining = timeout - (asyncio.get_event_loop().time() - start_time)
            if remaining <= 0:
                raise RegHelpTimeoutError(timeout) from last_unavailable
            await asyncio.sleep(min(poll_interval, remaining))

    async def set_push_status(
        self,
        task_id: str,
        phone_number: str,
        status: PushStatusType,
    ) -> bool:
        """
        Report a push token that did not work, for a refund under the service rules.

        Args:
            task_id: Task ID
            phone_number: Phone number in E.164 format
            status: Failure reason

        Returns:
            True if operation successful
        """
        params = {
            "id": task_id,
            "number": phone_number,
            "status": status.value,
        }

        data = await self._make_request(
            "/push/setStatus",
            params,
            allow_error_status=True,
        )
        if data.get("status") == "success" and "balance" in data:
            return True

        if data.get("status") == "error" and "balance" in data:
            return True

        if data.get("status") == "success":
            if data.get("price") is not None and data.get("balance") is not None:
                return True

        return False

    # VoIP Push operations
    async def get_voip_token(
        self,
        app_name: str,
        ref: Optional[str] = None,
        webhook: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> TokenResponse:
        """
        Create task for getting VoIP push token.

        Args:
            app_name: Application name
            ref: Referral tag (optional)
            webhook: URL for webhook notifications (optional)
            request_id: Stable idempotency key for retrying the same paid task intent.

        Returns:
            Information about created task
        """
        params = {"appName": app_name}

        if ref:
            params["ref"] = ref
        if webhook:
            params["webHook"] = webhook

        data = await self._make_request(
            "/pushVoip/getToken",
            params,
            headers=self._idempotency_headers(request_id),
        )
        return TokenResponse(**data)

    async def get_voip_status(self, task_id: str) -> VoipStatusResponse:
        """
        Get VoIP push token task status.

        Args:
            task_id: Task ID

        Returns:
            Task status
        """
        data = await self._make_request(
            "/pushVoip/getStatus",
            {"id": task_id},
            task_id=task_id,
            allow_error_status=True,
        )
        return VoipStatusResponse(**data)

    # Email operations
    async def get_email_stock(
        self, app_name: str, email_type: EmailType
    ) -> EmailStockResponse:
        """Read available address count without allocating a task or charging balance.

        ``app_name`` is an application code (e.g. tg, ig, wa) or supported alias.
        A disabled email type raises ServiceDisabledError; stock that cannot be
        read raises ExternalServiceError. A successful count of zero is valid.
        """
        data = await self._make_request(
            "/email/getStock", {"appName": app_name, "type": email_type.value}
        )
        return EmailStockResponse(**data)

    async def get_email(
        self,
        app_name: str,
        app_device: AppDevice,
        phone: str,
        email_type: EmailType,
        ref: Optional[str] = None,
        webhook: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> EmailGetResponse:
        """
        Get temporary email address.

        Args:
            app_name: Application name
            app_device: Device type
            phone: Phone number in E.164 format
            email_type: Email provider type (icloud/gmail)
            ref: Referral tag (optional)
            webhook: URL for webhook notifications (optional)
            request_id: Stable idempotency key for retrying the same paid task intent.

        Returns:
            Information about email address
        """
        params = {
            "appName": app_name,
            "appDevice": app_device.value,
            "phone": phone,
            "type": email_type.value,
        }

        if ref:
            params["ref"] = ref
        if webhook:
            params["webHook"] = webhook

        data = await self._make_request(
            "/email/getEmail",
            params,
            headers=self._idempotency_headers(request_id),
        )
        return EmailGetResponse(**data)

    async def get_email_status(self, task_id: str) -> EmailStatusResponse:
        """
        Get email task status.

        Args:
            task_id: Task ID

        Returns:
            Task status with verification code. When the code did not arrive
            in time the task ends with ``message == "TIMEOUT"`` and ``status``
            either ``timeout`` or ``error``; handle both the same way.
        """
        data = await self._make_request(
            "/email/getStatus",
            {"id": task_id},
            task_id=task_id,
            allow_error_status=True,
        )
        return EmailStatusResponse(**data)

    # Integrity operations
    async def get_integrity_token(
        self,
        app_name: str,
        app_device: AppDevice,
        nonce: str,
        app_version_code: int,
        *,
        ref: Optional[str] = None,
        webhook: Optional[str] = None,
        token_type: Optional[Union[IntegrityTokenType, str]] = None,
        request_id: Optional[str] = None,
        android_sdk: Optional[int] = None,
    ) -> TokenResponse:
        """
        Get Google Play Integrity token.

        Args:
            app_name: Application name (e.g. ``tg``, ``wa``, ``instagram``).
            app_device: Device type (currently only ``AppDevice.ANDROID`` is
                meaningful for Play Integrity).
            nonce: Nonce string (URL-safe Base64, 16-500 characters).
            app_version_code: **Required** APK ``versionCode`` of the target
                app. Range: 1..2_147_483_647.
            ref: Referral tag (optional).
            webhook: URL for webhook notifications (optional).
            request_id: Stable idempotency key for retrying the same paid task intent.
            token_type: Integrity token type. Omit or pass
                :attr:`IntegrityTokenType.CLASSIC` for a classic request. Pass
                :attr:`IntegrityTokenType.STD` (or "std", "standard",
                "express") for a standard request.
            android_sdk: Optional Android API level (1..100). When supplied,
                the task uses a matching Integrity profile or the API returns
                ``INTEGRITY_SDK_UNAVAILABLE``.

        Returns:
            Information about the created task.
        """
        if not isinstance(app_version_code, int) or isinstance(app_version_code, bool):
            raise InvalidParameterError("app_version_code must be a positive integer")
        if app_version_code < 1 or app_version_code > 2_147_483_647:
            raise InvalidParameterError(
                "app_version_code must be in range 1..2_147_483_647"
            )
        if android_sdk is not None and (
            type(android_sdk) is not int or not 1 <= android_sdk <= 100
        ):
            raise InvalidParameterError("android_sdk must be an int in range 1..100")

        params: Dict[str, Any] = {
            "appName": app_name,
            "appDevice": app_device.value,
            "nonce": nonce,
            "appVersionCode": app_version_code,
        }

        # Optional type parameter. Classic is the default on the server side,
        # so only forward `type` for the Standard/Express flow.
        if token_type is not None:
            raw_type = (
                token_type.value if isinstance(token_type, IntegrityTokenType) else str(token_type)
            )
            normalized = raw_type.strip().lower()
            if normalized in {"std", "standard", "express"}:
                params["type"] = "std"
            elif normalized in {"", "classic", "default"}:
                pass  # Classic is the default — omit `type` on the wire.
            else:
                raise InvalidParameterError(
                    f"Unsupported integrity token_type: {raw_type!r}. "
                    "Expected 'classic' or 'std'."
                )

        if ref:
            params["ref"] = ref
        if webhook:
            params["webHook"] = webhook

        if android_sdk is not None:
            params["androidSdk"] = android_sdk

        data = await self._make_request(
            "/integrity/getToken",
            params,
            headers=self._idempotency_headers(request_id),
        )
        return TokenResponse(**data)

    async def get_integrity_status(self, task_id: str) -> IntegrityStatusResponse:
        """
        Get integrity token task status.

        Args:
            task_id: Task ID

        Returns:
            Task status
        """
        data = await self._make_request(
            "/integrity/getStatus",
            {"id": task_id},
            task_id=task_id,
            allow_error_status=True,
        )
        return IntegrityStatusResponse(**data)

    # Attestation operations (Android Key Attestation)
    async def get_attestation_token(
        self,
        authkey: str,
        *,
        verified_boot_key: Optional[str] = None,
        verified_boot_hash: Optional[str] = None,
        apk_version_code: Optional[int] = None,
        package_name: Optional[str] = None,
        apk_signature_sha256: Optional[str] = None,
        enc: Optional[str] = None,
        ref: Optional[str] = None,
        webhook: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> TokenResponse:
        """Create an Android Key Attestation task.

        The result is an X.509 certificate chain with the KeyMint attestation
        extension (OID 1.3.6.1.4.1.11129.2.1.17) over the given challenge.

        Args:
            authkey: Challenge nonce from Google. Hex or base64, 4-512 chars.
                The **only required** field: the API fills in every field you
                omit.
            verified_boot_key: Optional 32-byte hex.
            verified_boot_hash: Optional 32-byte hex.
            apk_version_code: Override the embedded APK versionCode.
                Range 1..2_147_483_647.
            package_name: Override the embedded package name.
            apk_signature_sha256: Override the embedded APK signature digest
                (32-byte hex).
            enc: Optional base64 payload to ECDSA-sign with the leaf key.
                Returned as ``sign`` in the status response.
            ref: Referral tag.
            webhook: Webhook URL fired when the task completes.
            request_id: Stable idempotency key for retrying the same paid task intent.

        Returns:
            :class:`TokenResponse` with ``id`` to poll for the cert chain.
        """
        params: Dict[str, Any] = {"authkey": authkey}
        if verified_boot_key:
            params["verifiedBootKey"] = verified_boot_key
        if verified_boot_hash:
            params["verifiedBootHash"] = verified_boot_hash
        if apk_version_code is not None:
            if (
                not isinstance(apk_version_code, int)
                or isinstance(apk_version_code, bool)
                or apk_version_code < 1
                or apk_version_code > 2_147_483_647
            ):
                raise InvalidParameterError(
                    "apk_version_code must be an int in range 1..2_147_483_647"
                )
            params["apkVersionCode"] = apk_version_code
        if package_name:
            params["packageName"] = package_name
        if apk_signature_sha256:
            params["apkSignatureSha256"] = apk_signature_sha256
        if enc:
            params["enc"] = enc
        if ref:
            params["ref"] = ref
        if webhook:
            params["webHook"] = webhook

        data = await self._make_request(
            "/attestation/getToken",
            params,
            headers=self._idempotency_headers(request_id),
        )
        return TokenResponse(**data)

    async def get_attestation_status(self, task_id: str) -> AttestationStatusResponse:
        """Fetch attestation task status.

        When ``status == TaskStatus.DONE`` the response includes
        ``authorization`` (base64 DER cert chain), ``leafPrivateKeyB64``
        and — if the original request carried ``enc`` — the ECDSA ``sign``.
        ``keyboxDeviceId`` is always None here and kept for compatibility; the
        registrar API reports it for bound sessions.
        """
        data = await self._make_request(
            "/attestation/getStatus",
            {"id": task_id},
            task_id=task_id,
            allow_error_status=True,
        )
        return AttestationStatusResponse(**data)

    # Recaptcha Mobile operations
    async def get_recaptcha_mobile_token(
        self,
        app_name: str,
        app_device: AppDevice,
        app_key: str,
        app_action: str,
        proxy: Optional[ProxyConfig] = None,
        ref: Optional[str] = None,
        webhook: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> TokenResponse:
        """
        Solve mobile reCAPTCHA challenge.

        Args:
            app_name: Application name
            app_device: Device type
            app_key: reCAPTCHA key
            app_action: Action (e.g., "login")
            proxy: Proxy configuration (optional)
            ref: Referral tag (optional)
            webhook: URL for webhook notifications (optional)
            request_id: Stable idempotency key for retrying the same paid task intent.

        Returns:
            Information about created task
        """
        params = {
            "appName": app_name,
            "appDevice": app_device.value,
            "appKey": app_key,
            "appAction": app_action,
        }

        if proxy is not None:
            params.update(proxy.to_dict())

        if ref:
            params["ref"] = ref
        if webhook:
            params["webHook"] = webhook

        data = await self._make_request(
            "/RecaptchaMobile/getToken",
            params,
            headers=self._idempotency_headers(request_id),
        )
        return TokenResponse(**data)

    async def get_recaptcha_mobile_status(self, task_id: str) -> RecaptchaMobileStatusResponse:
        """
        Get Recaptcha Mobile task status.

        Args:
            task_id: Task ID

        Returns:
            Task status
        """
        data = await self._make_request(
            "/RecaptchaMobile/getStatus",
            {"id": task_id},
            task_id=task_id,
            allow_error_status=True,
        )
        return RecaptchaMobileStatusResponse(**data)

    # Utility methods
    async def wait_for_result(
        self,
        task_id: str,
        service: str,
        timeout: float = 180.0,
        poll_interval: float = 2.0,
    ) -> Union[
        PushStatusResponse,
        EmailStatusResponse,
        IntegrityStatusResponse,
        RecaptchaMobileStatusResponse,
        VoipStatusResponse,
        AttestationStatusResponse,
    ]:
        """
        Wait for task completion with automatic polling.

        Args:
            task_id: Task ID
            service: Service type ('push', 'voip', 'email', 'integrity',
                'attestation', 'recaptcha')
            timeout: Maximum wait time in seconds
            poll_interval: Interval between checks in seconds

        Returns:
            Task result once the status is final: ``done``, ``error`` or
            ``timeout``. A failed task is returned, not raised: check
            ``status`` and read ``message``. ``timeout`` is reported only for
            email tasks whose code did not arrive in time.

        Raises:
            TimeoutError: If the wait itself ran out of ``timeout`` before the
                task reached a final status
            RegHelpError: For other errors

        A temporary HTTP 503 from the status endpoint does not end the wait:
        polling continues until ``timeout``.
        """
        start_time = asyncio.get_event_loop().time()

        # Map services to status getting methods
        status_methods = {
            "push": self.get_push_status,
            "email": self.get_email_status,
            "integrity": self.get_integrity_status,
            "recaptcha": self.get_recaptcha_mobile_status,
            "voip": self.get_voip_status,
            "attestation": self.get_attestation_status,
        }

        method = status_methods.get(service)
        if not method:
            raise InvalidParameterError(f"Unknown service: {service}")

        last_unavailable: Optional[ServiceUnavailableError] = None

        while True:
            current_time = asyncio.get_event_loop().time()
            if current_time - start_time > timeout:
                # Chain the last 503 so the caller can tell "task is slow"
                # from "status could not be read".
                raise RegHelpTimeoutError(timeout) from last_unavailable

            # One poll may itself repeat a 503 and wait for Retry-After, so it
            # is bounded by what is left of the caller's timeout.
            remaining = timeout - (current_time - start_time)
            try:
                status_response = await asyncio.wait_for(
                    method(task_id), timeout=max(remaining, 0.001)
                )
            except asyncio.TimeoutError:
                raise RegHelpTimeoutError(timeout) from last_unavailable
            except ServiceUnavailableError as e:
                # The status read failed, the task did not: keep polling until
                # the caller's own deadline instead of giving the task up.
                last_unavailable = e
                pause = max(poll_interval, e.retry_after or 0.0)
                remaining = timeout - (asyncio.get_event_loop().time() - start_time)
                if remaining <= 0:
                    raise RegHelpTimeoutError(timeout) from e
                await asyncio.sleep(min(pause, remaining))
                continue

            last_unavailable = None

            if TaskStatus(status_response.status).is_final:
                return cast(
                    Union[
                        PushStatusResponse,
                        EmailStatusResponse,
                        IntegrityStatusResponse,
                        RecaptchaMobileStatusResponse,
                        VoipStatusResponse,
                        AttestationStatusResponse,
                    ],
                    status_response,
                )

            await asyncio.sleep(poll_interval)
