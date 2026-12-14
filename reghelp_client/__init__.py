"""
REGHelp Python Client Library

Modern asynchronous library for interacting with the REGHelp Key API.
Supports all services: Push, Email, Integrity, VoIP Push,
Recaptcha Mobile and Android Key Attestation.
"""

from .client import RegHelpClient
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
    ProxyType,
    PushListResponse,
    PushStatusResponse,
    PushStatusType,
    RecaptchaMobileStatusResponse,
    ReceivedPush,
    RegistrarBindingResponse,
    TaskStatus,
    TokenResponse,
    VoipStatusResponse,
)

# TimeoutError stays in reghelp_client.exceptions: exported here, it would
# shadow the built-in TimeoutError after `from reghelp_client import *`.

__version__ = "1.13.0"
__all__ = [
    "RegHelpClient",
    "BalanceResponse",
    "AppParamsResponse",
    "RegistrarBindingResponse",
    "BoundArtifactTaskResponse",
    "BoundIntegrityStatusResponse",
    "BoundAttestationStatusResponse",
    "TokenResponse",
    "TaskStatus",
    "ProxyType",
    "ProxyConfig",
    "EmailGetResponse",
    "EmailType",
    "PushListResponse",
    "PushStatusResponse",
    "PushStatusType",
    "ReceivedPush",
    "EmailStatusResponse",
    "EmailStockResponse",
    "RecaptchaMobileStatusResponse",
    "IntegrityStatusResponse",
    "VoipStatusResponse",
    "AttestationStatusResponse",
    "IntegrityTokenType",
    "AppDevice",
    "RegHelpError",
    "RateLimitError",
    "ServiceDisabledError",
    "ServiceUnavailableError",
    "MaintenanceModeError",
    "TaskNotFoundError",
    "InvalidParameterError",
    "ExternalServiceError",
    "InsufficientFundsError",
    "UnauthorizedError",
    "NetworkError",
]
