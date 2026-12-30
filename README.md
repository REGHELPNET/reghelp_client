# REGHelp Python Client

![Python](https://img.shields.io/badge/python-3.8%2B-blue.svg)
![Version](https://img.shields.io/badge/version-1.16.0-green.svg)
![License](https://img.shields.io/badge/license-MIT-blue.svg)

Asynchronous Python client for the REGHelp Key API (`https://api.reghelp.net`):
push and VoIP push tokens, notifications received on an issued token, iCloud and
Gmail addresses with verification codes, Google Play Integrity tokens, Android
Key Attestation, reCAPTCHA Mobile and the universal and provider registrar APIs.

```bash
pip install reghelp-client
```

Русская версия — [ниже](#русская-версия).

## Contents

1. [Quick start](#quick-start)
2. [API key](#api-key)
3. [Client setup](#client-setup)
4. [How tasks work](#how-tasks-work)
5. [Balance](#balance)
6. [Push tokens](#push-tokens)
7. [Notifications received on a token](#notifications-received-on-a-token)
8. [VoIP push tokens](#voip-push-tokens)
9. [Email](#email)
10. [Play Integrity](#play-integrity)
11. [Android Key Attestation](#android-key-attestation)
12. [reCAPTCHA Mobile](#recaptcha-mobile)
13. [Universal registrar API](#universal-registrar-api)
14. [Provider registrar API](#provider-registrar-api)
    — [One device profile for Integrity and Attestation](#one-device-profile-for-integrity-and-attestation)
15. [Webhooks](#webhooks)
16. [Safe retries of paid requests](#safe-retries-of-paid-requests)
17. [Automatic retries](#automatic-retries)
18. [Errors](#errors)
19. [Logging](#logging)

## Quick start

```python
import asyncio
import os
from uuid import uuid4

from reghelp_client import AppDevice, RegHelpClient


async def main() -> None:
    async with RegHelpClient(os.environ["REGHELP_API_KEY"]) as client:
        balance = await client.get_balance()
        print(f"Balance: {balance.balance} {balance.currency}")

        task = await client.get_push_token(
            app_name="tgiOS",
            app_device=AppDevice.IOS,
            request_id=str(uuid4()),
        )
        result = await client.wait_for_result(task.id, "push")
        if result.status == "done":
            print(f"Push token: {result.token}")
        else:
            print(f"Task failed: {result.message}")


asyncio.run(main())
```

## API key

Sign up at [reghelp.net](https://reghelp.net), top up the balance and copy the
API key from your dashboard. Every request carries it as the `apiKey` query
parameter; the client adds it for you.

The client does not read environment variables. Keep the key out of your code
and pass it in yourself, for example from `os.environ["REGHELP_API_KEY"]`.

## Client setup

```python
from reghelp_client import RegHelpClient

client = RegHelpClient(
    api_key="your_api_key",
    base_url="https://api.reghelp.net",  # default
    timeout=30.0,       # seconds per HTTP request, default 30
    max_retries=3,      # automatic retries, default 3
    retry_delay=1.0,    # base delay in seconds, doubled on every retry
    http_client=None,   # your own httpx.AsyncClient, optional
)
```

Use the client as an async context manager, or call `await client.close()`
when you are done. A client created with your own `http_client` leaves that
client open: closing it is up to you.

`await client.health_check()` returns `True` when the API answers `GET /health`
with HTTP 200. It needs no API key and never raises.

## How tasks work

Every paid service works the same way:

1. A `get_*_token` / `get_email` call creates a task and returns its `id`,
   the `price` and your remaining `balance`.
2. You read the result with the matching `get_*_status(task_id)` call, wait for
   it with `wait_for_result(task_id, service)`, or receive a
   [webhook](#webhooks).

Task statuses (`TaskStatus`): `wait`, `pending`, `submitted`, `running`,
`processing`, `done`, `error`, `timeout`. Only `done`, `error` and `timeout`
are final (`TaskStatus.is_final`). `timeout` is reported only for
[email](#email) tasks; handle it the same way as `error`.

A status call returns the response as is, even when `status` is `error` or
`timeout`: check `status` and read `message` for the reason. It raises only
when the request itself fails (see [Errors](#errors)).

```python
result = await client.wait_for_result(
    task_id=task.id,
    service="push",    # push, voip, email, integrity, attestation, recaptcha
    timeout=180.0,     # default 180 s
    poll_interval=2.0, # default 2 s
)
```

`wait_for_result` returns once the task reaches a final status. When the
`timeout` argument runs out first it raises
`reghelp_client.exceptions.TimeoutError`; the task keeps running, and you can
read it later with `get_*_status`. That exception is about the wait itself and
is unrelated to the `timeout` task status, which is returned like any other
final status.

## Balance

```python
balance = await client.get_balance()
print(balance.balance, balance.currency)
```

## Push tokens

```python
from reghelp_client import AppDevice

task = await client.get_push_token(
    app_name="tgiOS",
    app_device=AppDevice.IOS,
    app_version="10.9.2",   # optional
    app_build="25345",      # optional
    ref="my_ref_tag",       # optional
    webhook="https://example.com/reghelp-webhook",  # optional
    request_id="stable-operation-id",               # optional
)

status = await client.get_push_status(task.id)
if status.status == "done":
    print(status.token)
```

| Platform | `app_name` | Application |
|----------|------------|-------------|
| Android | `tg` | `org.telegram.messenger` |
| Android | `tg_beta` | `org.telegram.messenger.beta` |
| Android | `tg_web` | `org.telegram.messenger.web` |
| Android | `tg_x` | `org.thunderdog.challegram` |
| iOS | `tgiOS` | `ph.telegra.Telegraph` |

### Reporting a token that did not work

```python
from reghelp_client import PushStatusType

accepted = await client.set_push_status(
    task_id=task.id,
    phone_number="+15551234567",   # E.164
    status=PushStatusType.NOSMS,   # NOSMS, FLOOD, BANNED, TWO_FA ("2FA")
)
```

The report goes to `/push/setStatus` and is used for refunds under the service
rules. The method returns `True` when the API accepted it.

## Notifications received on a token

After a push token is issued, notifications sent to it are collected for a
limited time and can be read back, for example a Telegram verification code.
Reading them is free: the token is the paid result, and these calls never
change the task, charge or refund. They work with tasks from both
`get_push_token` and `get_voip_token`.

```python
received = await client.wait_for_push(task.id, timeout=90)

if not received.listened:
    print("no reception for this task")
elif received.pushes:
    first = received.pushes[0]
    print(first.receivedAt, first.pushType, first.payload)
else:
    print(f"reception ended: {received.pushesClosed}")

snapshot = await client.get_pushes(task.id)   # one read, no waiting
```

`get_pushes` calls `GET /push/getPushes` and returns `PushListResponse`:

| Field | Meaning |
|-------|---------|
| `id`, `status` | Task id and task status. |
| `pushes` | Up to 8 most recent notifications, in arrival order (`ReceivedPush`). |
| `pushesCount` | How many arrived in total, including bodies no longer stored. |
| `pushesUntil` | End of reception, UTC. Absent when this task has no reception. |
| `pushesClosed` | Set once reception has ended. `window` means its time ran out; any other code means it stopped earlier. |

Helpers: `listened` is `pushesUntil is not None`, `finished` is
`pushesClosed is not None`, `dropped` is `pushesCount - len(pushes)`.

`ReceivedPush` fields: `receivedAt` (UTC), `pushType` (APNs notification type,
empty on Android), `messageId` (hex on APNs), `payload` (the body as delivered;
`{"raw": "<base64>"}` when the body is not a JSON object).

Reception is not opened for every task. When `pushesUntil` is absent, nothing
will arrive for this task: that is a normal answer, not an error, so check
`listened` before waiting for a code.

`wait_for_push` (defaults: `timeout=90`, `poll_interval=2`) returns as soon as
a notification is stored, reception has ended, or the task has no reception.
If reception is still open and empty when `timeout` runs out, it raises
`reghelp_client.exceptions.TimeoutError`.

Whether the body is readable depends on how the token was registered with
Telegram. `account.registerDevice` takes a `secret`. Without it, which plain
APNs (`token_type=1`) allows, Telegram sends the alert in the clear and the code
is in `payload["aps"]["alert"]`. With a 256-byte key, which FCM (`token_type=2`)
and VoIP (`token_type=9`) require and official clients always set, Telegram
encrypts the body: the ciphertext is in `payload["p"]`, next to fields the
transport adds itself (`google.c.sender.id` on FCM). REGHelp does not have your
key and cannot decrypt it. On Android an encrypted body is therefore the normal
case.

## VoIP push tokens

```python
task = await client.get_voip_token(
    app_name="tgiOS",
    ref="voip_ref",       # optional
    webhook=None,         # optional
    request_id=None,      # optional
)
result = await client.wait_for_result(task.id, "voip")
print(result.token)
```

## Email

```python
from reghelp_client import AppDevice, EmailType

stock = await client.get_email_stock("tg", EmailType.ICLOUD)
print(stock.appName, stock.count, stock.updatedAt)

email_task = await client.get_email(
    app_name="tg",
    app_device=AppDevice.IOS,
    phone="+15551234567",          # E.164
    email_type=EmailType.ICLOUD,   # ICLOUD or GMAIL
    request_id="stable-operation-id",
)
print(email_task.email)

email_status = await client.wait_for_result(email_task.id, "email")
print(email_status.code)
```

`get_email_stock` (`GET /email/getStock`) is free: it creates no task, reserves
no address and does not touch the balance. `count` is the number of addresses
available at `updatedAt` (UTC); `count=0` is a valid answer. Stock is not a
reservation, so the address may be gone by the time you call `get_email`.
Application codes: `tg` (Telegram), `ig` (Instagram), `wa` (WhatsApp);
`stock.appName` returns the canonical code. A disabled email type raises
`ServiceDisabledError`; when the stock cannot be read the call raises
`ExternalServiceError`.

`EmailGetResponse` carries `id`, `email`, `service`, `product`, `price`,
`balance`. `EmailStatusResponse` adds `email` and `code` to the task status.

When the code does not arrive in time, the task ends with
`message == "TIMEOUT"` and `status` either `timeout` or `error`. Both are
final and `code` stays empty, so check for `done` before reading it:

```python
if email_status.status == TaskStatus.DONE:
    print(email_status.code)
else:  # TaskStatus.ERROR or TaskStatus.TIMEOUT
    print("no code:", email_status.message)
```

## Play Integrity

```python
import base64
from reghelp_client import AppDevice, IntegrityTokenType

nonce = base64.urlsafe_b64encode(b"your-nonce-bytes").decode()  # 16-500 chars

task = await client.get_integrity_token(
    app_name="tg",
    app_device=AppDevice.ANDROID,
    nonce=nonce,
    app_version_code=12345,                 # required: versionCode of the target APK
    token_type=IntegrityTokenType.STD,      # optional, see below
    android_sdk=35,                         # optional: matching Android API level
    request_id="stable-operation-id",
)
result = await client.wait_for_result(task.id, "integrity")
print(result.token)
```

* `app_version_code` is required, an integer from 1 to 2 147 483 647. Read it
  with `aapt dump badging <apk> | grep versionCode` or in Play Console.
* `token_type`: omit it or pass `IntegrityTokenType.CLASSIC` for a classic
  Play Integrity request; pass `IntegrityTokenType.STD` (or `"std"`,
  `"standard"`, `"express"`) for a standard request. Other values raise
  `InvalidParameterError` before anything is sent.
* `android_sdk`: optional integer from 1 to 100. A matching Integrity profile
  is required; if none is available, the API returns HTTP 409 with
  `INTEGRITY_SDK_UNAVAILABLE`. Omit it to use the default profile selection.

Supported applications and their `cloudProjectNumber` are listed at
<https://reghelp.net/api-docs>.

## Android Key Attestation

```python
task = await client.get_attestation_token(
    authkey="<challenge from Google>",   # required, hex or base64, 4-512 chars
    package_name=None,                   # optional
    apk_version_code=None,               # optional, 1..2147483647
    apk_signature_sha256=None,           # optional, 32-byte hex
    verified_boot_key=None,              # optional, 32-byte hex
    verified_boot_hash=None,             # optional, 32-byte hex
    enc=None,                            # optional base64 payload to sign
    request_id="stable-operation-id",
)
result = await client.wait_for_result(task.id, "attestation")
```

This call is standalone: the chain is built from the API's own defaults, not
from a device profile of yours. To get a chain that belongs to the same device
as your Play Integrity tokens, use the [registrar API](#provider-registrar-api)
instead.

Only `authkey` is required; omitted fields are filled in by the API. When the
task is `done`, `AttestationStatusResponse` carries:

* `authorization` — the X.509 certificate chain, base64 of the concatenated DER;
* `leafPrivateKeyB64` — the leaf private key, base64 PKCS#8;
* `sign` — a base64 ECDSA signature of `enc` with the leaf key, when `enc` was sent.

`keyboxDeviceId` is always `None` here and is kept for compatibility.

## reCAPTCHA Mobile

```python
from reghelp_client import AppDevice, ProxyConfig, ProxyType

task = await client.get_recaptcha_mobile_token(
    app_name="org.telegram.messenger",
    app_device=AppDevice.ANDROID,
    app_key="6Lc-your-site-key",
    app_action="login",
    proxy=ProxyConfig(            # optional
        type=ProxyType.HTTP,      # HTTP, HTTPS, SOCKS4, SOCKS5
        address="proxy.example.com",
        port=8080,
        login="user",             # optional
        password="secret",        # optional, up to 128 characters
    ),
    request_id="stable-operation-id",
)
result = await client.wait_for_result(task.id, "recaptcha")
print(result.token)
```

A `ProxyConfig` with a password longer than 128 characters raises
`pydantic.ValidationError` when it is created, before any request.

## Universal registrar API

Use `/registrar/*` for any connected Android app with Integrity and
Attestation enabled. One `registrar_session_id` (6–160 characters) holds the
device profile for both task types. `start_universal_registrar` binds it;
`get_universal_integrity_token` can also open a session when you provide
`app_name`. Attestation requires an existing binding.

```python
session = "my-session-0001"
binding = await client.start_universal_registrar(session, "wa")
integrity_task = await client.get_universal_integrity_token(
    session, request_hash=request_hash, token_type="std",
)
integrity = await client.get_universal_integrity_status(integrity_task.id, session)

attestation_task = await client.get_universal_attestation_token(
    session, authkey, enc=body_base64,
)
attestation = await client.get_universal_attestation_status(attestation_task.id, session)
# Poll both status methods until status is "done" or "error".
# On done, attestation.authorization is the chain and attestation.sign signs enc.
```

For Classic Integrity, pass `nonce=...` and `token_type="classic"` instead of
`request_hash`. The optional `app_version_code` checks the chosen app build.
Integrity and Attestation create calls also accept `ref`, `webhook` and
`request_id`. `enc` is a Base64 query value; the API accepts at most **16,384
characters**, including an 8,192-character body. The HTTP client URL-encodes
it. An unknown binding returns HTTP 404. Status calls require the same session
and task ID. The older `/{provider}/*` methods below remain available and use
their own bindings.

| Method | Endpoint | Returns |
|--------|----------|---------|
| `start_universal_registrar(session, app_name, app_version_code=None)` | `/registrar/start` | `RegistrarBindingResponse` |
| `get_universal_registrar_binding(session)` | `/registrar/getBinding` | `RegistrarBindingResponse` |
| `get_universal_integrity_token(session, *, request_hash, token_type="std", ...)` | `/registrar/integrity/getToken` | `BoundArtifactTaskResponse` |
| `get_universal_integrity_status(task_id, session)` | `/registrar/integrity/getStatus` | `BoundIntegrityStatusResponse` |
| `get_universal_attestation_token(session, authkey, *, enc=None, ...)` | `/registrar/attestation/getToken` | `BoundArtifactTaskResponse` |
| `get_universal_attestation_status(task_id, session)` | `/registrar/attestation/getStatus` | `BoundAttestationStatusResponse` |

## Provider registrar API

The registrar API ties several artifacts to one session that you own: a device
profile, Play Integrity tokens and Key Attestation chains. You choose the
`registrar_session_id` (6–160 characters); every call with that id works on the
same binding. `provider` names the provider namespace, for example `whatsapp`.

### One device profile for Integrity and Attestation

A binding pins one Android device profile to your session, and both the Play
Integrity tokens and the Key Attestation chains of that session are issued for
that profile. The device and build properties the chain attests — Android
version, security patch level, verified boot values and the package — come from
the same profile the Integrity tokens are computed on, so the two artifacts
describe one device rather than two unrelated ones.

What this means for your code:

* `start_registrar` pins the profile. `get_bound_integrity_token` pins one too
  when the session has none yet, so either call can open a session.
* `get_bound_attestation_token` never pins one. Call it after the session has a
  profile, otherwise the API answers HTTP 409 with `PROFILE_NOT_BOUND`. After
  that, Integrity and Attestation can be requested in any order and as often as
  you need.
* `profile_id` names the pinned profile and `device_profile` carries its
  properties: `model`, `device`, `brand`, `manufacturer`, `product`,
  `fingerprint`, `build_id`, `android_sdk`, `android_version`, `hardware`,
  `board`, `total_ram`, `os_patch`, `boot_patch`, `vendor_patch`. Fields the
  profile does not have are left out. Use them for the device properties your
  own client reports, so it matches the device the artifacts were issued for.
* `lease_until` is when the session's hold on that profile expires, as an
  ISO-8601 time. Every call on the session pushes it further out; a session
  left idle past it can be given a different profile.
* A status call that reports `status == "error"` with
  `message == "PROFILE_MISMATCH"` means the result does not belong to the
  session's current profile. Start a new session rather than using it.

```python
params = await client.get_provider_app_params("whatsapp", "wa")
print(params.versionCode, params.versionName)

binding = await client.start_registrar(
    "whatsapp", "my-session-0001", "wa", params.versionCode,
    request_id="stable-operation-id",
)
print(binding.status, binding.profile_id, binding.device_profile)

task = await client.get_bound_integrity_token(
    "whatsapp", "my-session-0001", "wa", nonce, params.versionCode,
    token_type="std",
)
integrity = await client.get_bound_integrity_status("whatsapp", task.id, "my-session-0001")

att_task = await client.get_bound_attestation_token(
    "whatsapp", "my-session-0001", authkey, "wa", params.versionCode,
    apk_signature_sha256="<32-byte hex>",   # optional, filled in by the API when omitted
    enc=None,
)
attestation = await client.get_bound_attestation_status(
    "whatsapp", att_task.id, "my-session-0001"
)
```

| Method | Endpoint | Returns |
|--------|----------|---------|
| `get_provider_app_params(provider, app_name)` | `/{provider}/appParams` | `AppParamsResponse` |
| `start_registrar(provider, session, app_name, app_version_code, *, request_id)` | `/{provider}/registrar/start` | `RegistrarBindingResponse` |
| `get_registrar_binding(provider, session)` | `/{provider}/registrar/getBinding` | `RegistrarBindingResponse` |
| `get_bound_integrity_token(provider, session, app_name, nonce, app_version_code, *, token_type, request_id)` | `/{provider}/integrity/getToken` | `BoundArtifactTaskResponse` |
| `get_bound_integrity_status(provider, task_id, session)` | `/{provider}/integrity/getStatus` | `BoundIntegrityStatusResponse` |
| `get_bound_attestation_token(provider, session, authkey, app_name, app_version_code, apk_signature_sha256, *, enc, request_id)` | `/{provider}/attestation/getToken` | `BoundArtifactTaskResponse` |
| `get_bound_attestation_status(provider, task_id, session)` | `/{provider}/attestation/getStatus` | `BoundAttestationStatusResponse` |

* `AppParamsResponse`: `app`, `versionCode` and `versionName` of the current
  application build, `params` (application parameters, pass them on as they
  are), `nativeFieldsStale` (`True` when part of `params` still matches an
  older build, `nativeFieldsVersionCode`).
* `start_registrar` is idempotent: repeating it for the same session returns
  the same binding. `RegistrarBindingResponse` carries `status`,
  `registrarSessionId`, `profile_id`, `device_profile` (device and build
  properties), `keyboxDeviceId`, `lease_until`, `message`, `detail`.
  `provider` and `appName` are not sent by the API and stay `None`.
* `get_registrar_binding` for an unknown session returns `status ==
  "not_found"` instead of raising.
* Bound status calls return the response as is, including `error`, `reason`,
  `message` and `detail` when the task failed.
* `BoundAttestationStatusResponse.keyboxDeviceId` is an opaque `kb_<hex>` id of
  the attestation key bound to the session: stable while the binding keeps that
  key, empty when none is bound. `rebind_required` (`rebindRequired` in older
  responses) set to `True` means that key is no longer available: the next
  attestation task in the session gets a new key and a different
  `keyboxDeviceId`.
* `apk_signature_sha256` is optional: omitted, the API fills it in for the
  application's current release.
* `get_bound_integrity_token` takes no `android_sdk`: in a registrar session
  the Android API level comes from the bound profile.
* `provider` must match `^[a-z][a-z0-9_-]{0,63}$`, and session ids, app names
  and nonces must not be empty; `app_version_code` must be 1..2147483647.
  Invalid values raise `InvalidParameterError` before anything is sent.
* The API accepts `ref` and `webHook` on the registrar create calls; this
  client does not send them.

## Webhooks

Pass `webhook="https://..."` to any task-creating method. When the task
finishes, the API sends a `POST` with a JSON body carrying the task `id` and
`status` to that URL. Treat it as a signal and read the full result with the
matching `get_*_status` call. The URL must be reachable from the internet:
`localhost` and private addresses are not called.

## Safe retries of paid requests

Every task-creating method accepts `request_id`. The client sends it as the
`Idempotency-Key` header: a repeat with the same key and the same parameters
returns the original task instead of creating and charging a second one. The
same key with different parameters is rejected.

```python
from uuid import uuid4
from reghelp_client import NetworkError

intent_id = str(uuid4())
try:
    task = await client.get_push_token("tgiOS", AppDevice.IOS, request_id=intent_id)
except NetworkError:
    # The first request may have been accepted before the connection dropped.
    task = await client.get_push_token("tgiOS", AppDevice.IOS, request_id=intent_id)
```

Without `request_id` the client generates one key per call and keeps it for
its own automatic retries. If your code repeats the whole call after losing a
response, pass the original `request_id` yourself.

Applies to `get_push_token`, `get_voip_token`, `get_email`,
`get_integrity_token`, `get_attestation_token`, `get_recaptcha_mobile_token`,
`start_registrar`, `get_bound_integrity_token` and
`get_bound_attestation_token`.

## Automatic retries

The client repeats a request up to `max_retries` times, waiting
`retry_delay * 2**attempt` seconds, when:

* the API answers HTTP 429;
* the request times out;
* the connection fails.

Task-creating requests keep their `Idempotency-Key` on every retry, so a retry
never charges twice.

HTTP 503 is repeated only on reads that change nothing: `get_*_status` and
`get_pushes`. The client waits for the `Retry-After` value when the API sends
one (at most 30 s). A disabled service (`SERVICE_DISABLED`) and maintenance mode
(`MAINTENANCE_MODE`) are not repeated. `wait_for_result` and `wait_for_push`
keep polling through a temporary 503 until their own `timeout`.

When all retries are used up the client raises `RateLimitError`,
`TimeoutError`, `NetworkError` or `ServiceUnavailableError`. A 503 on a
task-creating call is raised at once: it does not prove the task was not
created, so repeat it yourself with the same `request_id`.

## Errors

All exceptions derive from `RegHelpError` (`message`, `status_code`).

| Exception | When |
|-----------|------|
| `UnauthorizedError` | HTTP 401, invalid API key. |
| `InsufficientFundsError` | HTTP 402, balance too low for a paid request. |
| `RateLimitError` | HTTP 429 after all retries. |
| `InvalidParameterError` | `INVALID_PARAM` from the API, or an argument rejected before sending (`parameter`). |
| `TaskNotFoundError` | `TASK_NOT_FOUND`, the task does not exist for this key (`task_id`). |
| `ServiceDisabledError` | `SERVICE_DISABLED`, the service is turned off for now. |
| `MaintenanceModeError` | `MAINTENANCE_MODE`. |
| `ExternalServiceError` | `EXTERNAL_ERROR` or `UPSTREAM_ERROR`, the request could not be completed. |
| `ServiceUnavailableError` | Temporary HTTP 503 on a status read after all retries (`retry_after`). Subclass of `ExternalServiceError`. |
| `NetworkError` | Connection failed after all retries (`original_error`). |
| `reghelp_client.exceptions.TimeoutError` | Request timed out after all retries, or `wait_for_result` / `wait_for_push` ran out of time (`timeout`). |

`TimeoutError` is imported from `reghelp_client.exceptions` only, so that
`from reghelp_client import *` does not shadow the built-in `TimeoutError`.
Everything else, `NetworkError` included, is also exported from
`reghelp_client`.

```python
import asyncio
from reghelp_client import (
    InsufficientFundsError,
    NetworkError,
    RateLimitError,
    RegHelpError,
    ServiceUnavailableError,
    UnauthorizedError,
)

try:
    task = await client.get_push_token("tgiOS", AppDevice.IOS)
except UnauthorizedError:
    print("invalid API key")
except InsufficientFundsError:
    print("top up the balance")
except RateLimitError:
    print("too many requests, slow down")
except NetworkError as e:
    print(f"network error: {e}")
except RegHelpError as e:
    print(f"API error: {e}")

try:
    status = await client.get_push_status(task.id)
except ServiceUnavailableError as e:
    await asyncio.sleep(e.retry_after or 2)   # the task is not lost, ask again
```

## Logging

The client logs to the `reghelp_client` logger. At `DEBUG` level it logs every
request with the API key masked.

```python
import logging
logging.getLogger("reghelp_client").setLevel(logging.DEBUG)
```

## Requirements

Python 3.8+, `httpx >= 0.27.0`, `pydantic >= 2.0.0`, `typing-extensions >= 4.5.0`.

## Support

* API reference: <https://reghelp.net/api-docs>
* Support: support@reghelp.net, Telegram [@reghelp](https://t.me/reghelp)
* Issues: <https://github.com/REGHELPNET/reghelp_client/issues>
* Release history: [CHANGELOG.md](CHANGELOG.md)

MIT License, see [LICENSE](LICENSE).

---

# Русская версия

Асинхронный Python-клиент для REGHelp Key API (`https://api.reghelp.net`):
push- и VoIP-токены, уведомления, пришедшие на выданный токен, адреса iCloud и
Gmail с кодами подтверждения, токены Google Play Integrity, Android Key
Attestation, reCAPTCHA Mobile и API регистратора.

```bash
pip install reghelp-client
```

## Быстрый старт

```python
import asyncio
import os
from uuid import uuid4

from reghelp_client import AppDevice, RegHelpClient


async def main() -> None:
    async with RegHelpClient(os.environ["REGHELP_API_KEY"]) as client:
        balance = await client.get_balance()
        print(f"Баланс: {balance.balance} {balance.currency}")

        task = await client.get_push_token(
            app_name="tgiOS",
            app_device=AppDevice.IOS,
            request_id=str(uuid4()),
        )
        result = await client.wait_for_result(task.id, "push")
        if result.status == "done":
            print(f"Push-токен: {result.token}")
        else:
            print(f"Задача не выполнена: {result.message}")


asyncio.run(main())
```

## API-ключ

Зарегистрируйтесь на [reghelp.net](https://reghelp.net), пополните баланс и
скопируйте ключ в личном кабинете. Ключ уходит в каждом запросе параметром
`apiKey`, клиент подставляет его сам.

Переменные окружения клиент не читает. Не храните ключ в коде, передавайте его
сами, например из `os.environ["REGHELP_API_KEY"]`.

## Настройка клиента

```python
from reghelp_client import RegHelpClient

client = RegHelpClient(
    api_key="your_api_key",
    base_url="https://api.reghelp.net",  # по умолчанию
    timeout=30.0,       # таймаут одного HTTP-запроса, с, по умолчанию 30
    max_retries=3,      # число автоматических повторов, по умолчанию 3
    retry_delay=1.0,    # базовая пауза, с, удваивается с каждым повтором
    http_client=None,   # свой httpx.AsyncClient, необязательно
)
```

Используйте клиент как асинхронный контекстный менеджер или вызовите
`await client.close()` в конце. Переданный вами `http_client` клиент не
закрывает — это ваша забота.

`await client.health_check()` возвращает `True`, если API отвечает на
`GET /health` кодом 200. Ключ не нужен, исключений метод не бросает.

## Как устроены задачи

Все платные сервисы работают одинаково:

1. Вызов `get_*_token` / `get_email` создаёт задачу и возвращает её `id`,
   цену `price` и остаток `balance`.
2. Результат читается методом `get_*_status(task_id)`, ожидается через
   `wait_for_result(task_id, service)` или приходит [вебхуком](#вебхуки).

Статусы задачи (`TaskStatus`): `wait`, `pending`, `submitted`, `running`,
`processing`, `done`, `error`, `timeout`. Конечные — только `done`, `error` и
`timeout` (`TaskStatus.is_final`). Статус `timeout` бывает только у задач
[почты](#почта); обращайтесь с ним так же, как с `error`.

Метод статуса возвращает ответ как есть, даже при `status == "error"` или
`"timeout"`: проверяйте `status`, причина лежит в `message`. Исключение бывает,
только если не удался сам запрос (см. [Ошибки](#ошибки)).

```python
result = await client.wait_for_result(
    task_id=task.id,
    service="push",    # push, voip, email, integrity, attestation, recaptcha
    timeout=180.0,     # по умолчанию 180 с
    poll_interval=2.0, # по умолчанию 2 с
)
```

`wait_for_result` возвращает ответ, когда задача дошла до конечного статуса.
Если раньше истёк аргумент `timeout`, бросается
`reghelp_client.exceptions.TimeoutError`; задача при этом продолжает
выполняться, её можно прочитать позже через `get_*_status`. Это исключение
относится к самому ожиданию и не связано со статусом задачи `timeout`: он
возвращается как любой другой конечный статус.

## Баланс

```python
balance = await client.get_balance()
print(balance.balance, balance.currency)
```

## Push-токены

```python
from reghelp_client import AppDevice

task = await client.get_push_token(
    app_name="tgiOS",
    app_device=AppDevice.IOS,
    app_version="10.9.2",   # необязательно
    app_build="25345",      # необязательно
    ref="my_ref_tag",       # необязательно
    webhook="https://example.com/reghelp-webhook",  # необязательно
    request_id="stable-operation-id",               # необязательно
)

status = await client.get_push_status(task.id)
if status.status == "done":
    print(status.token)
```

| Платформа | `app_name` | Приложение |
|-----------|------------|------------|
| Android | `tg` | `org.telegram.messenger` |
| Android | `tg_beta` | `org.telegram.messenger.beta` |
| Android | `tg_web` | `org.telegram.messenger.web` |
| Android | `tg_x` | `org.thunderdog.challegram` |
| iOS | `tgiOS` | `ph.telegra.Telegraph` |

### Отметка неработающего токена

```python
from reghelp_client import PushStatusType

accepted = await client.set_push_status(
    task_id=task.id,
    phone_number="+15551234567",   # E.164
    status=PushStatusType.NOSMS,   # NOSMS, FLOOD, BANNED, TWO_FA ("2FA")
)
```

Отметка уходит в `/push/setStatus` и служит для возврата по правилам сервиса.
Метод возвращает `True`, если API её принял.

## Уведомления, пришедшие на токен

После выдачи push-токена уведомления на него какое-то время собираются, и их
можно прочитать — например, код подтверждения Telegram. Чтение бесплатное:
оплачен сам токен, эти вызовы не меняют задачу, не списывают и не возвращают
деньги. Работают с задачами `get_push_token` и `get_voip_token`.

```python
received = await client.wait_for_push(task.id, timeout=90)

if not received.listened:
    print("по этой задаче приёма нет")
elif received.pushes:
    first = received.pushes[0]
    print(first.receivedAt, first.pushType, first.payload)
else:
    print(f"приём закончился: {received.pushesClosed}")

snapshot = await client.get_pushes(task.id)   # одно чтение без ожидания
```

`get_pushes` вызывает `GET /push/getPushes` и возвращает `PushListResponse`:

| Поле | Значение |
|------|----------|
| `id`, `status` | Идентификатор и статус задачи. |
| `pushes` | До 8 последних уведомлений в порядке прихода (`ReceivedPush`). |
| `pushesCount` | Сколько пришло всего, включая тела, которые уже не хранятся. |
| `pushesUntil` | Конец приёма, UTC. Нет поля — по задаче приёма нет. |
| `pushesClosed` | Появляется, когда приём закончился. `window` — истекло время приёма; любой другой код — приём остановился раньше. |

Помощники: `listened` — `pushesUntil is not None`, `finished` —
`pushesClosed is not None`, `dropped` — `pushesCount - len(pushes)`.

Поля `ReceivedPush`: `receivedAt` (UTC), `pushType` (тип уведомления APNs, на
Android пусто), `messageId` (шестнадцатеричный на APNs), `payload` (тело как
пришло; `{"raw": "<base64>"}`, если тело не JSON-объект).

Приём открывается не для каждой задачи. Если `pushesUntil` нет, по этой задаче
ничего не придёт: это обычный ответ, не ошибка. Проверяйте `listened`, прежде
чем ждать код.

`wait_for_push` (по умолчанию `timeout=90`, `poll_interval=2`) возвращает
ответ, как только сохранено уведомление, приём закончился или приёма по задаче
нет. Если к концу `timeout` приём ещё открыт и пуст, бросается
`reghelp_client.exceptions.TimeoutError`.

Читаемо ли тело, зависит от того, как токен зарегистрирован в Telegram. У
`account.registerDevice` есть поле `secret`. Без него (так можно для обычного
APNs, `token_type=1`) Telegram шлёт уведомление открытым текстом, код лежит в
`payload["aps"]["alert"]`. С 256-байтным ключом — он обязателен для FCM
(`token_type=2`) и VoIP (`token_type=9`) и всегда есть у официальных клиентов —
Telegram шифрует тело: шифртекст лежит в `payload["p"]` рядом с полями самого
транспорта (на FCM `google.c.sender.id`). Вашего ключа у REGHelp нет,
расшифровать тело мы не можем. Поэтому на Android шифрованное тело — обычный
случай.

## VoIP-токены

```python
task = await client.get_voip_token(
    app_name="tgiOS",
    ref="voip_ref",       # необязательно
    webhook=None,         # необязательно
    request_id=None,      # необязательно
)
result = await client.wait_for_result(task.id, "voip")
print(result.token)
```

## Почта

```python
from reghelp_client import AppDevice, EmailType

stock = await client.get_email_stock("tg", EmailType.ICLOUD)
print(stock.appName, stock.count, stock.updatedAt)

email_task = await client.get_email(
    app_name="tg",
    app_device=AppDevice.IOS,
    phone="+15551234567",          # E.164
    email_type=EmailType.ICLOUD,   # ICLOUD или GMAIL
    request_id="stable-operation-id",
)
print(email_task.email)

email_status = await client.wait_for_result(email_task.id, "email")
print(email_status.code)
```

`get_email_stock` (`GET /email/getStock`) бесплатный: не создаёт задачу, не
резервирует адрес и не трогает баланс. `count` — сколько адресов было доступно
на момент `updatedAt` (UTC); `count=0` — корректный ответ. Остаток — не бронь:
к вызову `get_email` адрес может закончиться. Коды приложений: `tg` (Telegram),
`ig` (Instagram), `wa` (WhatsApp); в `stock.appName` возвращается канонический
код. Отключённый тип почты даёт `ServiceDisabledError`; если остаток прочитать
не удалось — `ExternalServiceError`.

`EmailGetResponse` содержит `id`, `email`, `service`, `product`, `price`,
`balance`. `EmailStatusResponse` добавляет к статусу задачи `email` и `code`.

Если код не пришёл вовремя, задача заканчивается с `message == "TIMEOUT"` и
статусом `timeout` или `error`. Оба статуса конечные, `code` остаётся пустым,
поэтому перед чтением кода проверяйте `done`:

```python
if email_status.status == TaskStatus.DONE:
    print(email_status.code)
else:  # TaskStatus.ERROR или TaskStatus.TIMEOUT
    print("кода нет:", email_status.message)
```

## Play Integrity

```python
import base64
from reghelp_client import AppDevice, IntegrityTokenType

nonce = base64.urlsafe_b64encode(b"your-nonce-bytes").decode()  # 16-500 символов

task = await client.get_integrity_token(
    app_name="tg",
    app_device=AppDevice.ANDROID,
    nonce=nonce,
    app_version_code=12345,                 # обязательно: versionCode целевого APK
    token_type=IntegrityTokenType.STD,      # необязательно, см. ниже
    android_sdk=35,                         # необязательно: Android API level профиля
    request_id="stable-operation-id",
)
result = await client.wait_for_result(task.id, "integrity")
print(result.token)
```

* `app_version_code` обязателен, целое от 1 до 2 147 483 647. Узнать его можно
  командой `aapt dump badging <apk> | grep versionCode` или в Play Console.
* `token_type`: не передавайте или передайте `IntegrityTokenType.CLASSIC` для
  классического запроса Play Integrity; `IntegrityTokenType.STD` (или `"std"`,
  `"standard"`, `"express"`) — для стандартного. Другие значения дают
  `InvalidParameterError` до отправки запроса.
* `android_sdk`: необязательное целое от 1 до 100. Если подходящего профиля
  нет, API вернёт HTTP 409 с `INTEGRITY_SDK_UNAVAILABLE`. Без параметра
  действует обычный выбор профиля.

Поддерживаемые приложения и их `cloudProjectNumber` —
<https://reghelp.net/api-docs>.

## Android Key Attestation

```python
task = await client.get_attestation_token(
    authkey="<challenge от Google>",     # обязательно, hex или base64, 4-512 символов
    package_name=None,                   # необязательно
    apk_version_code=None,               # необязательно, 1..2147483647
    apk_signature_sha256=None,           # необязательно, 32 байта hex
    verified_boot_key=None,              # необязательно, 32 байта hex
    verified_boot_hash=None,             # необязательно, 32 байта hex
    enc=None,                            # необязательно, base64 для подписи
    request_id="stable-operation-id",
)
result = await client.wait_for_result(task.id, "attestation")
```

Обязателен только `authkey`, остальное API заполнит само. Когда задача в
`done`, в `AttestationStatusResponse` есть:

* `authorization` — цепочка сертификатов X.509, base64 от склеенных DER;
* `leafPrivateKeyB64` — приватный ключ листового сертификата, base64 PKCS#8;
* `sign` — подпись ECDSA поля `enc` листовым ключом в base64, если `enc` был передан.

`keyboxDeviceId` здесь всегда `None` и оставлен для совместимости.

Этот вызов самостоятельный: цепочка строится на значениях API по умолчанию, а
не на вашем профиле устройства. Цепочку того же устройства, что и ваши токены
Play Integrity, даёт [API регистратора](#api-регистратора).

## reCAPTCHA Mobile

```python
from reghelp_client import AppDevice, ProxyConfig, ProxyType

task = await client.get_recaptcha_mobile_token(
    app_name="org.telegram.messenger",
    app_device=AppDevice.ANDROID,
    app_key="6Lc-your-site-key",
    app_action="login",
    proxy=ProxyConfig(            # необязательно
        type=ProxyType.HTTP,      # HTTP, HTTPS, SOCKS4, SOCKS5
        address="proxy.example.com",
        port=8080,
        login="user",             # необязательно
        password="secret",        # необязательно, до 128 символов
    ),
    request_id="stable-operation-id",
)
result = await client.wait_for_result(task.id, "recaptcha")
print(result.token)
```

`ProxyConfig` с паролем длиннее 128 символов бросает
`pydantic.ValidationError` уже при создании, до запроса.

## Универсальный API регистратора

Методы `/registrar/*` работают для любого подключённого Android-приложения,
у которого включены Integrity и Attestation. Один `registrar_session_id`
закрепляет профиль для обеих задач. Вызовите
`start_universal_registrar(session, app_name)`, затем
`get_universal_integrity_token(session, request_hash=..., token_type="std")`
и `get_universal_attestation_token(session, authkey, enc=body_base64)`.
Опросите соответствующие `get_universal_*_status(task_id, session)` до
`done` или `error`. При `done` поле `authorization` содержит цепочку, а
`sign` — подпись переданного `enc`.

Для Classic используйте `nonce=...` и `token_type="classic"`. Версия
приложения необязательна. `enc` передаётся в Base64 и может содержать до
**16 384 символов**; тело длиной 8192 символа проходит без обрезки.
Таблица всех шести методов приведена в [английской части](#universal-registrar-api).
Старые методы с `provider` продолжают работать со своими привязками.

## API регистратора

API регистратора привязывает несколько результатов к одной вашей сессии:
профиль устройства, токены Play Integrity и цепочки Key Attestation.
`registrar_session_id` (6–160 символов) выбираете вы; все вызовы с этим
идентификатором работают с одной привязкой. `provider` — пространство
провайдера, например `whatsapp`.

### Один профиль устройства для Integrity и аттестации

Привязка закрепляет за сессией один профиль Android-устройства, и токены Play
Integrity и цепочки Key Attestation этой сессии выпускаются на этот профиль.
Свойства устройства и сборки, которые подтверждает цепочка — версия Android,
уровень патча безопасности, значения verified boot, пакет приложения — берутся
из того же профиля, на котором считаются токены Integrity. Поэтому оба
результата описывают одно устройство, а не два разных.

Что это значит на практике:

* Профиль закрепляет `start_registrar`, а также `get_bound_integrity_token`,
  если у сессии профиля ещё нет. Открыть сессию можно любым из двух.
* `get_bound_attestation_token` профиль не закрепляет. Вызывайте его, когда у
  сессии уже есть профиль, иначе API ответит HTTP 409 с `PROFILE_NOT_BOUND`.
  Дальше Integrity и аттестацию можно запрашивать в любом порядке и сколько
  нужно.
* `profile_id` называет закреплённый профиль, а `device_profile` несёт его
  свойства: `model`, `device`, `brand`, `manufacturer`, `product`,
  `fingerprint`, `build_id`, `android_sdk`, `android_version`, `hardware`,
  `board`, `total_ram`, `os_patch`, `boot_patch`, `vendor_patch`.
  Отсутствующие в профиле поля не приходят. Используйте их для свойств
  устройства, которые сообщает ваш клиент, чтобы они совпадали с устройством
  выданных результатов.
* `lease_until` — время (ISO-8601), до которого профиль закреплён за сессией.
  Каждый вызов сессии продлевает его; простоявшая дольше сессия может получить
  другой профиль.
* `status == "error"` с `message == "PROFILE_MISMATCH"` в ответе статуса
  значит, что результат не принадлежит текущему профилю сессии. Заводите новую
  сессию, а не используйте такой результат.

```python
params = await client.get_provider_app_params("whatsapp", "wa")
print(params.versionCode, params.versionName)

binding = await client.start_registrar(
    "whatsapp", "my-session-0001", "wa", params.versionCode,
    request_id="stable-operation-id",
)
print(binding.status, binding.profile_id, binding.device_profile)

task = await client.get_bound_integrity_token(
    "whatsapp", "my-session-0001", "wa", nonce, params.versionCode,
    token_type="std",
)
integrity = await client.get_bound_integrity_status("whatsapp", task.id, "my-session-0001")

att_task = await client.get_bound_attestation_token(
    "whatsapp", "my-session-0001", authkey, "wa", params.versionCode,
    apk_signature_sha256="<32 байта hex>",  # необязательно, API подставит сам
    enc=None,
)
attestation = await client.get_bound_attestation_status(
    "whatsapp", att_task.id, "my-session-0001"
)
```

Методы и адреса — в [таблице английской версии](#provider-registrar-api).

* `AppParamsResponse`: `app`, `versionCode` и `versionName` текущей сборки
  приложения, `params` (параметры приложения, передавайте их как есть),
  `nativeFieldsStale` (`True`, если часть `params` ещё соответствует более
  старой сборке `nativeFieldsVersionCode`).
* `start_registrar` идемпотентен: повтор для той же сессии возвращает ту же
  привязку. `RegistrarBindingResponse` содержит `status`,
  `registrarSessionId`, `profile_id`, `device_profile` (свойства устройства и
  сборки), `keyboxDeviceId`, `lease_until`, `message`, `detail`. `provider` и
  `appName` API не отдаёт, они остаются `None`.
* `get_registrar_binding` для неизвестной сессии возвращает
  `status == "not_found"`, а не исключение.
* Статусы привязанных задач возвращаются как есть, вместе с `error`, `reason`,
  `message` и `detail`, если задача не удалась.
* `BoundAttestationStatusResponse.keyboxDeviceId` — непрозрачный идентификатор
  `kb_<hex>` ключа аттестации, привязанного к сессии: не меняется, пока
  привязка держит этот ключ, пустой, если ключ не привязан. `rebind_required`
  (`rebindRequired` в старых ответах), равный `True`, значит: ключ больше
  недоступен, следующая задача аттестации в этой сессии получит новый ключ и
  другой `keyboxDeviceId`.
* `apk_signature_sha256` необязателен: без него API подставит подпись текущего
  релиза приложения.
* У `get_bound_integrity_token` нет `android_sdk`: в сессии регистратора
  уровень Android API берётся из привязанного профиля.
* `provider` должен подходить под `^[a-z][a-z0-9_-]{0,63}$`, идентификатор
  сессии, имя приложения и nonce не могут быть пустыми, `app_version_code` —
  1..2147483647. Неверные значения дают `InvalidParameterError` до отправки.
* API принимает `ref` и `webHook` у создающих вызовов регистратора, этот клиент
  их не отправляет.

## Вебхуки

Передайте `webhook="https://..."` в любой метод, создающий задачу. Когда задача
завершится, API отправит на этот адрес `POST` с JSON, где есть `id` и `status`
задачи. Считайте его сигналом и читайте полный результат соответствующим
`get_*_status`. Адрес должен быть доступен из интернета: на `localhost` и
частные адреса запрос не уходит.

## Безопасный повтор платных запросов

Все методы, создающие задачу, принимают `request_id`. Клиент передаёт его в
заголовке `Idempotency-Key`: повтор с тем же ключом и теми же параметрами
возвращает исходную задачу, а не создаёт и не оплачивает вторую. Тот же ключ с
другими параметрами API отклоняет.

```python
from uuid import uuid4
from reghelp_client import NetworkError

intent_id = str(uuid4())
try:
    task = await client.get_push_token("tgiOS", AppDevice.IOS, request_id=intent_id)
except NetworkError:
    # Первый запрос мог быть принят до обрыва соединения.
    task = await client.get_push_token("tgiOS", AppDevice.IOS, request_id=intent_id)
```

Без `request_id` клиент создаёт один ключ на вызов и сохраняет его во всех
своих автоматических повторах. Если ваш код повторяет весь вызов после
потерянного ответа, передайте исходный `request_id` сами.

Касается `get_push_token`, `get_voip_token`, `get_email`,
`get_integrity_token`, `get_attestation_token`, `get_recaptcha_mobile_token`,
`start_registrar`, `get_bound_integrity_token` и
`get_bound_attestation_token`.

## Автоматические повторы

Клиент повторяет запрос до `max_retries` раз с паузой
`retry_delay * 2**attempt` секунд, если:

* API ответил HTTP 429;
* истёк таймаут запроса;
* не удалось соединение.

Запросы, создающие задачу, сохраняют `Idempotency-Key` при каждом повторе,
поэтому повтор не спишет деньги дважды.

HTTP 503 повторяется только на чтениях, которые ничего не меняют: `get_*_status`
и `get_pushes`. Клиент ждёт столько, сколько указал `Retry-After`, если API его
прислал (не больше 30 с). Отключённый сервис (`SERVICE_DISABLED`) и режим
обслуживания (`MAINTENANCE_MODE`) не повторяются. `wait_for_result` и
`wait_for_push` продолжают опрос во время временного 503 до своего `timeout`.

Когда повторы исчерпаны, клиент бросает `RateLimitError`, `TimeoutError`,
`NetworkError` или `ServiceUnavailableError`. 503 на создании задачи
бросается сразу: он не доказывает, что задача не создана, поэтому повторите
вызов сами с тем же `request_id`.

## Ошибки

Все исключения наследуют `RegHelpError` (`message`, `status_code`).

| Исключение | Когда |
|------------|-------|
| `UnauthorizedError` | HTTP 401, неверный API-ключ. |
| `InsufficientFundsError` | HTTP 402, на балансе не хватает денег. |
| `RateLimitError` | HTTP 429 после всех повторов. |
| `InvalidParameterError` | `INVALID_PARAM` от API или аргумент, отклонённый до отправки (`parameter`). |
| `TaskNotFoundError` | `TASK_NOT_FOUND`, задачи нет у этого ключа (`task_id`). |
| `ServiceDisabledError` | `SERVICE_DISABLED`, сервис сейчас выключен. |
| `MaintenanceModeError` | `MAINTENANCE_MODE`. |
| `ExternalServiceError` | `EXTERNAL_ERROR` или `UPSTREAM_ERROR`, запрос не удалось выполнить. |
| `ServiceUnavailableError` | Временный HTTP 503 на чтении статуса после всех повторов (`retry_after`). Наследник `ExternalServiceError`. |
| `NetworkError` | Соединение не удалось после всех повторов (`original_error`). |
| `reghelp_client.exceptions.TimeoutError` | Таймаут запроса после всех повторов или истёк `timeout` у `wait_for_result` / `wait_for_push` (`timeout`). |

`TimeoutError` импортируется только из `reghelp_client.exceptions`, чтобы
`from reghelp_client import *` не перекрывал встроенный `TimeoutError`.
Остальные, включая `NetworkError`, есть и в корне `reghelp_client`.

```python
import asyncio
from reghelp_client import (
    InsufficientFundsError,
    NetworkError,
    RateLimitError,
    RegHelpError,
    ServiceUnavailableError,
    UnauthorizedError,
)

try:
    task = await client.get_push_token("tgiOS", AppDevice.IOS)
except UnauthorizedError:
    print("неверный API-ключ")
except InsufficientFundsError:
    print("пополните баланс")
except RateLimitError:
    print("слишком много запросов, снизьте частоту")
except NetworkError as e:
    print(f"сетевая ошибка: {e}")
except RegHelpError as e:
    print(f"ошибка API: {e}")

try:
    status = await client.get_push_status(task.id)
except ServiceUnavailableError as e:
    await asyncio.sleep(e.retry_after or 2)   # задача не потеряна, спросите ещё раз
```

## Логирование

Клиент пишет в логгер `reghelp_client`. На уровне `DEBUG` он логирует каждый
запрос, API-ключ при этом маскируется.

```python
import logging
logging.getLogger("reghelp_client").setLevel(logging.DEBUG)
```

## Требования

Python 3.8+, `httpx >= 0.27.0`, `pydantic >= 2.0.0`, `typing-extensions >= 4.5.0`.

## Поддержка

* Документация API: <https://reghelp.net/api-docs>
* Поддержка: support@reghelp.net, Telegram [@reghelp](https://t.me/reghelp)
* Issues: <https://github.com/REGHELPNET/reghelp_client/issues>
* История версий: [CHANGELOG.md](CHANGELOG.md)

Лицензия MIT, см. [LICENSE](LICENSE).
