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
    PushStatusResponse,
    RecaptchaMobileStatusResponse,
    RegistrarBindingResponse,
    TaskStatus,
    TokenResponse,
    VoipStatusResponse,
)

__version__ = "1.10.0"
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
    "PushStatusResponse",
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
]
