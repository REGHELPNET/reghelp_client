"""
Data models for the REGHelp Client Library.

Contains Pydantic models for typing API requests and responses.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, HttpUrl
from typing_extensions import Literal


class TaskStatus(str, Enum):
    """Task statuses.

    ``DONE``, ``ERROR`` and ``TIMEOUT`` are final (see :attr:`is_final`).
    ``TIMEOUT`` is reported only for email tasks, when the verification code
    did not arrive in time; handle it the same way as ``ERROR``.
    """

    WAIT = "wait"
    PENDING = "pending"
    SUBMITTED = "submitted"
    RUNNING = "running"
    PROCESSING = "processing"
    DONE = "done"
    ERROR = "error"
    TIMEOUT = "timeout"

    @property
    def is_final(self) -> bool:
        """True when the task will not change any more."""
        return self in _FINAL_TASK_STATUSES


_FINAL_TASK_STATUSES = frozenset({TaskStatus.DONE, TaskStatus.ERROR, TaskStatus.TIMEOUT})


class ProxyType(str, Enum):
    """Proxy types."""

    HTTP = "http"
    HTTPS = "https"
    SOCKS4 = "socks4"
    SOCKS5 = "socks5"


class AppDevice(str, Enum):
    """Supported devices."""

    IOS = "iOS"
    ANDROID = "Android"


class EmailType(str, Enum):
    """Email provider types."""

    ICLOUD = "icloud"
    GMAIL = "gmail"


# Integrity token type enumeration
class IntegrityTokenType(str, Enum):
    """Integrity token types.

    - ``CLASSIC`` — classic Play Integrity request, the default (no ``type``
      parameter is sent).
    - ``STD`` — standard Play Integrity request (``type=std`` is sent).
    """

    CLASSIC = "classic"
    STD = "std"


class PushStatusType(str, Enum):
    """Status types for push setStatus."""

    NOSMS = "NOSMS"
    FLOOD = "FLOOD"
    BANNED = "BANNED"
    TWO_FA = "2FA"


# Base response models
class BaseResponse(BaseModel):
    """Base API response model."""

    status: str = Field(..., description="Response status")


class BalanceResponse(BaseResponse):
    """Response for balance request."""

    balance: float = Field(..., description="Current balance")
    currency: str = Field(..., description="Balance currency")


class TokenResponse(BaseResponse):
    """Response for token request."""

    id: str = Field(..., description="Task ID")
    service: str = Field(..., description="Service code")
    product: str = Field(..., description="Product type")
    price: float = Field(..., description="Service price")
    balance: float = Field(..., description="Remaining balance")


class AppParamsResponse(BaseModel):
    """Current parameters of a registrar provider application."""

    status: Optional[str] = Field(None, description="API response status")
    app: Optional[str] = Field(None, description="Application code")
    params: Dict[str, Any] = Field(
        default_factory=dict, description="Application parameters, passed on as is"
    )
    nativeFieldsStale: Optional[bool] = Field(
        None, description="True when part of params still matches an older build"
    )
    nativeFieldsVersionCode: Optional[int] = Field(
        None, description="Version code that part of params matches"
    )
    versionCode: Optional[int] = Field(None, description="Current application version code")
    versionName: Optional[str] = Field(None, description="Current application version name")


class RegistrarBindingResponse(BaseModel):
    """Android profile bound to one client-owned registrar session.

    Both the Play Integrity tokens and the Key Attestation chains of that
    session are issued for this one profile.
    """

    status: str = Field(..., description="Binding status")
    provider: Optional[str] = Field(
        None, description="Not sent by the API; kept for compatibility"
    )
    appName: Optional[str] = Field(
        None, description="Not sent by the API; kept for compatibility"
    )
    registrarSessionId: Optional[str] = Field(None, description="Client registrar session ID")
    profile_id: Optional[str] = Field(None, description="Bound Android profile ID")
    device_profile: Dict[str, Any] = Field(
        default_factory=dict, description="Bound Android device/build profile"
    )
    keyboxDeviceId: Optional[str] = Field(
        None, description="Opaque id of the attestation key bound to this session"
    )
    lease_until: Optional[str] = Field(
        None,
        description=(
            "When the session's hold on the profile expires (ISO-8601). "
            "Every call on the session extends it."
        ),
    )
    message: Optional[str] = Field(None, description="Error or status message")
    detail: Optional[str] = Field(None, description="Additional error detail")


class BoundArtifactTaskResponse(BaseModel):
    """Task accepted through a provider registrar binding."""

    id: str = Field(..., description="Task ID")
    status: Optional[str] = Field(None, description="Task creation status")
    service: Optional[str] = Field(None, description="Service code")
    product: Optional[str] = Field(None, description="Product type")
    price: Optional[float] = Field(None, description="Service price")
    balance: Optional[float] = Field(None, description="Remaining balance")


class BoundIntegrityStatusResponse(BaseModel):
    """Play Integrity result tied to a registrar binding."""

    id: Optional[str] = Field(None, description="Task ID")
    status: TaskStatus = Field(..., description="Task status")
    token: Optional[str] = Field(None, description="Integrity token")
    registrarSessionId: Optional[str] = Field(None, description="Client registrar session ID")
    profile_id: Optional[str] = Field(None, description="Bound Android profile ID")
    device_profile: Dict[str, Any] = Field(
        default_factory=dict, description="Bound Android device/build profile"
    )
    message: Optional[str] = Field(None, description="Error or status message")
    detail: Optional[str] = Field(None, description="Additional error detail")
    error: Optional[str] = Field(None, description="Provider error")
    reason: Optional[str] = Field(None, description="Provider error reason")


class BoundAttestationStatusResponse(BaseModel):
    """Android Key Attestation result tied to a registrar binding."""

    id: Optional[str] = Field(None, description="Task ID")
    status: TaskStatus = Field(..., description="Task status")
    authorization: Optional[str] = Field(None, description="Base64 DER certificate chain")
    sign: Optional[str] = Field(None, description="Optional ECDSA signature")
    leafPrivateKeyB64: Optional[str] = Field(None, description="Base64 PKCS#8 leaf key")
    keyboxDeviceId: Optional[str] = Field(
        None,
        description=(
            "Opaque 'kb_<hex>' id of the attestation key bound to this session. "
            "Stable while the binding keeps that key, different after a rebind, "
            "and only meaningful within this session. Empty means no key is bound."
        ),
    )
    registrarSessionId: Optional[str] = Field(None, description="Client registrar session ID")
    profile_id: Optional[str] = Field(None, description="Bound Android profile ID")
    device_profile: Dict[str, Any] = Field(
        default_factory=dict, description="Bound Android device/build profile"
    )
    rebind_required: Optional[bool] = Field(
        None,
        description=(
            "The bound attestation key is no longer available; the next attestation "
            "task in this session gets a new key"
        ),
    )
    rebindRequired: Optional[bool] = Field(None, description="Legacy rebind marker")
    message: Optional[str] = Field(None, description="Error or status message")
    detail: Optional[str] = Field(None, description="Additional error detail")
    error: Optional[str] = Field(None, description="Provider error")
    reason: Optional[str] = Field(None, description="Provider error reason")


class BaseStatusResponse(BaseModel):
    """Base model for task status."""

    id: str = Field(..., description="Task ID")
    status: TaskStatus = Field(..., description="Task status")
    message: Optional[str] = Field(None, description="Error or status message")


class PushStatusResponse(BaseStatusResponse):
    """Status of push token task."""

    token: Optional[str] = Field(None, description="Push token")


class ReceivedPush(BaseModel):
    """One notification received on an issued push token."""

    receivedAt: datetime = Field(..., description="Arrival time, UTC")
    pushType: Optional[int] = Field(
        None, description="APNs notification type, 8 for a message; absent on FCM"
    )
    messageId: str = Field(
        ..., description="Notification id: hex on APNs, the transport's own id on FCM"
    )
    payload: Dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Body as the transport delivered it. Registered with a secret (mandatory "
            "for FCM and VoIP), the ciphertext arrives in a 'p' field and only that "
            "key reads it; without one the alert is in the clear. "
            '{"raw": "<base64>"} when the body is not a JSON object'
        ),
    )


class PushListResponse(BaseModel):
    """Notifications received on the token of one push task.

    Separate from :class:`PushStatusResponse` on purpose: the paid result is the
    token, and reading this never changes the task, charges or refunds. ``status``
    is a plain string rather than :class:`TaskStatus` so an unexpected value from
    the API cannot turn a readable answer into a validation error; it still
    compares equal to the enum, as ``TaskStatus`` is a ``str`` enum.
    """

    id: str = Field(..., description="Task ID")
    status: str = Field(..., description="Stored task status")
    pushes: List[ReceivedPush] = Field(
        default_factory=list, description="Up to 8 most recent notifications, in arrival order"
    )
    pushesUntil: Optional[datetime] = Field(
        None,
        description=(
            "End of reception, UTC; absent when this task has no reception, "
            "which is a normal answer"
        ),
    )
    pushesClosed: Optional[str] = Field(
        None,
        description=(
            "Set once reception has ended: 'window' when its time ran out, another "
            "code when it stopped earlier"
        ),
    )
    pushesCount: int = Field(0, description="How many arrived in total, dropped bodies included")

    @property
    def listened(self) -> bool:
        """Whether this task has reception at all."""
        return self.pushesUntil is not None

    @property
    def finished(self) -> bool:
        """Whether nothing more can arrive, so polling can stop."""
        return self.pushesClosed is not None

    @property
    def dropped(self) -> int:
        """Bodies that arrived but are no longer stored."""
        return max(self.pushesCount - len(self.pushes), 0)


class EmailStockResponse(BaseResponse):
    """Available addresses for an application; reading stock does not reserve any."""

    service: EmailType
    appName: str = Field(..., description="Canonical application code")
    count: int = Field(..., ge=0, strict=True, description="Available address count")
    updatedAt: datetime = Field(..., description="UTC inventory observation timestamp")
    status: Literal["success"]


class EmailGetResponse(BaseResponse):
    """Response for getting email request."""

    id: str = Field(..., description="Task ID")
    email: str = Field(..., description="Email address")
    service: str = Field(..., description="Email service type")
    product: str = Field(..., description="Product type")
    price: float = Field(..., description="Service price")
    balance: float = Field(..., description="Remaining balance")


class EmailStatusResponse(BaseStatusResponse):
    """Status of email task.

    ``code`` is set when ``status`` is ``done``. A task whose code did not
    arrive in time ends with ``message == "TIMEOUT"`` and ``status`` either
    ``timeout`` or ``error``; both are final.
    """

    email: Optional[str] = Field(None, description="Email address")
    code: Optional[str] = Field(None, description="Verification code")


class IntegrityStatusResponse(BaseStatusResponse):
    """Status of integrity token task."""

    token: Optional[str] = Field(None, description="Integrity token")


class RecaptchaMobileStatusResponse(BaseStatusResponse):
    """Status of Recaptcha Mobile task."""

    token: Optional[str] = Field(None, description="Recaptcha token")


class VoipStatusResponse(BaseStatusResponse):
    """Status of VoIP push task."""

    token: Optional[str] = Field(None, description="VoIP push token")


class AttestationStatusResponse(BaseStatusResponse):
    """Status of Android Key Attestation task.

    When ``status == TaskStatus.DONE`` the response carries the X.509
    certificate chain (DER, base64), an optional ECDSA signature over the
    caller's ``enc`` payload and the leaf private key.
    """

    authorization: Optional[str] = Field(
        None, description="Base64-encoded X.509 cert chain (DER concatenation)."
    )
    sign: Optional[str] = Field(
        None, description="Base64 ECDSA signature over the request's `enc` field."
    )
    leafPrivateKeyB64: Optional[str] = Field(
        None, description="Base64-encoded leaf private key (PKCS#8)."
    )
    keyboxDeviceId: Optional[str] = Field(
        None,
        description="Always None for plain attestation tasks; kept for compatibility.",
    )


# Request parameter models
class ProxyConfig(BaseModel):
    """Proxy configuration."""

    type: ProxyType = Field(..., description="Proxy type")
    address: str = Field(..., min_length=1, max_length=255, description="Proxy address")
    port: int = Field(..., ge=1, le=65535, description="Proxy port")
    login: Optional[str] = Field(None, max_length=128, description="Proxy login")
    password: Optional[str] = Field(None, max_length=128, description="Proxy password")

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for request parameters."""
        result = {
            "proxyType": self.type.value,
            "proxyAddress": self.address,
            "proxyPort": self.port,
        }
        if self.login:
            result["proxyLogin"] = self.login
        if self.password:
            result["proxyPassword"] = self.password
        return result


class PushTokenRequest(BaseModel):
    """Push token request parameters."""

    app_name: str = Field(..., description="Application name")
    app_device: AppDevice = Field(..., description="Device type")
    app_version: Optional[str] = Field(None, description="Application version")
    app_build: Optional[str] = Field(None, description="Build number")
    ref: Optional[str] = Field(None, description="Referral code")
    webhook: Optional[HttpUrl] = Field(None, description="Webhook URL")


class EmailRequest(BaseModel):
    """Email request parameters."""

    app_name: str = Field(..., description="Application name")
    app_device: AppDevice = Field(..., description="Device type")
    phone: str = Field(..., description="Phone number in E.164 format")
    email_type: EmailType = Field(..., description="Email provider type")
    ref: Optional[str] = Field(None, description="Referral code")
    webhook: Optional[HttpUrl] = Field(None, description="Webhook URL")


class IntegrityRequest(BaseModel):
    """Integrity token request parameters."""

    app_name: str = Field(..., description="Application name")
    app_device: AppDevice = Field(..., description="Device type")
    nonce: str = Field(..., min_length=16, max_length=500, description="Nonce for integrity")
    app_version_code: int = Field(
        ...,
        ge=1,
        le=2_147_483_647,
        alias="appVersionCode",
        description="APK versionCode of the target app (required). Sent as appVersionCode.",
    )
    token_type: Optional[IntegrityTokenType] = Field(
        None,
        alias="type",
        description=(
            "Integrity token type. Omit or pass 'classic' for a classic request; "
            "pass 'std' for a standard request."
        ),
    )
    android_sdk: Optional[int] = Field(
        None, ge=1, le=100, strict=True, alias="androidSdk",
        description="Optional Android API level of the Integrity profile.",
    )
    ref: Optional[str] = Field(None, description="Referral code")
    webhook: Optional[HttpUrl] = Field(None, description="Webhook URL")


class RecaptchaMobileRequest(BaseModel):
    """Recaptcha Mobile token request parameters."""

    app_name: str = Field(..., description="Application name")
    app_device: AppDevice = Field(..., description="Device type")
    app_key: str = Field(..., description="reCAPTCHA key")
    app_action: str = Field(..., description="Action (e.g., login)")
    proxy: Optional[ProxyConfig] = Field(None, description="Proxy configuration")
    ref: Optional[str] = Field(None, description="Referral code")
    webhook: Optional[HttpUrl] = Field(None, description="Webhook URL")


class VoipRequest(BaseModel):
    """VoIP push token request parameters."""

    app_name: str = Field(..., description="Application name")
    ref: Optional[str] = Field(None, description="Referral code")
    webhook: Optional[HttpUrl] = Field(None, description="Webhook URL")
