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
    """Task statuses."""

    WAIT = "wait"
    PENDING = "pending"
    SUBMITTED = "submitted"
    RUNNING = "running"
    PROCESSING = "processing"
    DONE = "done"
    ERROR = "error"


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

    - ``CLASSIC`` — default flow (omit ``type`` parameter on the wire).
      Returns a long-lived strong-integrity token (MEETS_STRONG_INTEGRITY)
      after Play Integrity Classic request (typically 1-3s).
    - ``STD`` — Standard/Express flow (``type=std`` on the wire). Returns a
      shorter-lived device-integrity token (MEETS_DEVICE_INTEGRITY) via the
      cached device token path (typically 200-600ms).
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
    """Server-maintained application metadata for a registrar provider."""

    status: Optional[str] = Field(None, description="API response status")
    app: Optional[str] = Field(None, description="Application flavor")
    params: Dict[str, Any] = Field(default_factory=dict, description="Opaque app parameters")
    nativeFieldsStale: Optional[bool] = Field(
        None, description="Whether native capture-derived fields need refresh"
    )
    nativeFieldsVersionCode: Optional[int] = Field(
        None, description="Version code represented by native fields"
    )
    versionCode: Optional[int] = Field(None, description="Current application version code")
    versionName: Optional[str] = Field(None, description="Current application version name")


class RegistrarBindingResponse(BaseModel):
    """Android profile bound to one client-owned registrar session."""

    status: str = Field(..., description="Binding status")
    provider: Optional[str] = Field(None, description="Provider namespace")
    appName: Optional[str] = Field(None, description="Application flavor")
    registrarSessionId: Optional[str] = Field(None, description="Client registrar session ID")
    profile_id: Optional[str] = Field(None, description="Bound Android profile ID")
    device_profile: Dict[str, Any] = Field(
        default_factory=dict, description="Bound Android device/build profile"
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
            "Opaque 'kb_<hex>' token for the keybox serving this session. Stable "
            "while the session keeps its keybox, different after a rebind, and "
            "unrelated to the token another session gets for the same keybox. "
            "Empty means no keybox is bound."
        ),
    )
    registrarSessionId: Optional[str] = Field(None, description="Client registrar session ID")
    profile_id: Optional[str] = Field(None, description="Bound Android profile ID")
    device_profile: Dict[str, Any] = Field(
        default_factory=dict, description="Bound Android device/build profile"
    )
    rebind_required: Optional[bool] = Field(None, description="Binding must be refreshed")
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
    """One notification the worker received on an issued APNs token."""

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
            "End of the reception window, UTC; absent when the task was not listened on "
            "-- reception works on iOS (APNs) and is being rolled out on Android (FCM), "
            "and even within one platform a task can land on a node without it"
        ),
    )
    pushesClosed: Optional[str] = Field(
        None, description="Why reception stopped: window, limit, transport, protocol, ..."
    )
    pushesCount: int = Field(0, description="How many arrived in total, dropped bodies included")

    @property
    def listened(self) -> bool:
        """Whether the worker listened on this token at all."""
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
    """Status of email task."""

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

    When ``status == TaskStatus.DONE`` the response carries the full
    `SignResponse` payload from attestation-server: the X.509 certificate
    chain (DER, base64), an optional ECDSA signature over the caller's
    ``enc`` payload, the ephemeral leaf private key, and the keybox
    device id.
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
        description=(
            "Always None: the server stopped disclosing which keybox served a "
            "plain attestation task. Kept so existing callers keep importing."
        ),
    )


# Request parameter models
class ProxyConfig(BaseModel):
    """Proxy configuration."""

    type: ProxyType = Field(..., description="Proxy type")
    address: str = Field(..., min_length=1, max_length=255, description="Proxy address")
    port: int = Field(..., ge=1, le=65535, description="Proxy port")
    login: Optional[str] = Field(None, max_length=128, description="Proxy login")
    password: Optional[str] = Field(None, max_length=256, description="Proxy password")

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
        description=(
            "APK versionCode of the target app (mandatory). Sent as appVersionCode. "
            "Must match the version used when the request package is signed."
        ),
    )
    token_type: Optional[IntegrityTokenType] = Field(
        None,
        alias="type",
        description=(
            "Integrity token type. Omit or pass 'classic' for Classic flow "
            "(MEETS_STRONG_INTEGRITY). Pass 'std' for Standard/Express flow "
            "(MEETS_DEVICE_INTEGRITY)."
        ),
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
