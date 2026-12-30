# Changelog

## [1.16.0] - 2026-12-31

### Added

- `TaskStatus.TIMEOUT` (`"timeout"`): the final status of an email task whose
  verification code did not arrive in time. `message` is `"TIMEOUT"`. Handle it
  the same way as `error`. Other services do not report this status.
- `TaskStatus.is_final`: true for `done`, `error` and `timeout`.

### Fixed

- `get_email_status` and `wait_for_result` raised a pydantic `ValidationError`
  on an email task with status `timeout`. `get_email_status` now returns the
  response like any other status, and `wait_for_result` returns it at once, as
  it does for `error`.

### Upgrade note

- Code that treats only `done` and `error` as final should include `timeout`,
  or use `TaskStatus.is_final`. An email task whose code did not arrive in time
  can end with either `timeout` or `error`; `message` is `"TIMEOUT"` in both.

## [1.15.0] - 2026-12-24

### Added

- Six `get_universal_*` / `start_universal_registrar` methods for the
  `/registrar` API. One `registrar_session_id` links a device profile,
  Standard or Classic Play Integrity, and Key Attestation for any connected app.
- Standard Integrity sends `requestHash` (or `nonce`); Classic sends `nonce`.
  App version, reference, webhook and idempotency key are optional.
- Universal attestation forwards Base64 `enc` up to 16,384 characters and
  exposes the resulting body signature as `BoundAttestationStatusResponse.sign`.

### Verified

- The universal and existing WhatsApp attestation methods preserve an
  8,192-character `enc` and parse `sign` from `getStatus`.
- Existing provider-scoped registrar methods and signatures remain available.

## [1.14.0] - 2026-12-14

### Added

- `RegistrarBindingResponse.lease_until`: when the session's hold on its device
  profile expires, as an ISO-8601 time. Every call on the session extends it.
- `RegistrarBindingResponse.keyboxDeviceId`, which the binding response carries
  next to the profile.

### Fixed

- `get_bound_attestation_token` no longer requires `apk_signature_sha256`: the
  API fills it in for the application's current release when it is omitted. The
  parameter now defaults to `None`, so calls that pass it keep working.

### Documentation

- The README explains the one device profile a registrar session pins: both the
  Play Integrity tokens and the Key Attestation chains of that session are
  issued for it, which call pins it, that `get_bound_attestation_token` answers
  HTTP 409 `PROFILE_NOT_BOUND` without one, what `device_profile` carries, and
  what `PROFILE_MISMATCH` means.
- `get_attestation_token` is documented as standalone: its chain comes from the
  API's defaults, not from a device profile of yours.
- The README no longer promises `provider` and `appName` on a binding response:
  the API does not send them.

## [1.13.0] - 2026-12-14

### Added

- `get_integrity_token(..., android_sdk=35)` optionally selects an Android API
  level. The client validates 1..100 and sends `androidSdk`; when no matching
  Integrity profile is available, the API returns HTTP 409
  `INTEGRITY_SDK_UNAVAILABLE`. Existing calls keep the default selection.
- `IntegrityRequest.android_sdk` (`androidSdk` alias) models the same option.

## [1.12.0] - 2026-12-14

### Added

- `NetworkError` and `PushStatusType` are exported from `reghelp_client`, so
  `from reghelp_client import NetworkError, PushStatusType` works. The old
  imports from `reghelp_client.exceptions` and `reghelp_client.models` keep
  working.

### Fixed

- `ProxyConfig.password` is limited to 128 characters, the API's limit. A
  longer password used to pass validation and the API refused the request; now
  `ProxyConfig` raises `pydantic.ValidationError` when it is created.

### Documentation

- README and INSTALL rewritten as a client reference for the Key API: every
  method with its parameters, response fields, task statuses, retries, errors
  and webhooks. Release notes now live only in this file.
- The README no longer lists environment variables: the client never read
  them. Pass the API key to `RegHelpClient` yourself.
- Examples import `NetworkError` and `PushStatusType` from `reghelp_client`.
  `TimeoutError` stays in `reghelp_client.exceptions` only, so that
  `from reghelp_client import *` does not shadow the built-in `TimeoutError`.
- Docstrings describe the API contract only.
- `basic_usage.py` catches the client's own `TimeoutError` (it caught
  `asyncio.TimeoutError`, which the client never raises) and reads
  notifications received on the token.

## [1.11.3] - 2026-12-14

### Documentation

- Documented that reception works on Android (FCM) as well as iOS (APNs).
- On Android the registration key is mandatory, so an encrypted body is the
  normal case there; `pushType` is empty on FCM and `messageId` is hex only on
  APNs.

No code changed in this release.

## [1.11.2] - 2026-12-14

### Documentation

- The docstrings say it too, not only the README: `get_pushes` and
  `wait_for_push` now state that a registered 256-byte secret makes Telegram
  encrypt the body, and that the ciphertext arrives in `payload["p"]`. Reading
  the method in an editor no longer promises a readable code.

No code changed in this release.

## [1.11.1] - 2026-12-14

### Documentation

- Say what decides whether a received push is readable. `account.registerDevice`
  takes a `secret`: register the token without one, as plain APNs
  (`token_type=1`) allows, and Telegram sends the alert in the clear with the
  code in `aps.alert`; register it with a 256-byte key -- mandatory for FCM
  (`token_type=2`) and VoIP (`token_type=9`), and always present in the official
  clients -- and Telegram encrypts the body: the ciphertext arrives in a `p`
  field, next to whatever the transport adds of its own (`google.c.sender.id` on
  FCM). REGHelp does not have that key and cannot decrypt the body. A readable alert is a
  property of the registration, not of the platform.
- `ReceivedPush.pushType` is an APNs field and is absent on FCM;
  `messageId` is hex on APNs and the transport's own id on FCM.
- README links the endpoint reference at
  <https://reghelp.net/api-docs#push-getpushes>.

No code changed in this release.

## [1.11.0] - 2026-12-13

### Added

- `get_pushes(task_id)` reads the notifications received on an issued push
  token from `GET /push/getPushes`, and `wait_for_push(task_id)` polls it until
  a notification arrives or reception ends. Both are free: the paid result of a
  push task is the token, and these calls never change the task, charge or
  refund.
- Models `PushListResponse` and `ReceivedPush`, with `listened`, `finished` and
  `dropped` for the three questions a caller actually has: was anything
  listening, can anything still arrive, and how many bodies were pushed out
  past the stored limit.

### Changed

- A 503 on `/push/getPushes` is now repeated like one on a `getStatus` read:
  both are GET reads that write nothing, so a failed read is not a lost
  request. Before this, a 503 there surfaced at once as `ExternalServiceError`
  and ended a wait.
- `PushStatusResponse` is unchanged: notifications never appear on
  `/push/getStatus`.

### Notes

- Reception is not opened for every task, so `pushesUntil` can be absent --
  that is a normal answer, and `listened` is the field to check before waiting
  on a verification code.

## [1.10.0] - 2026-12-03

### Removed

- The Cloudflare Turnstile service is closed. Removed `get_turnstile_token`,
  `get_turnstile_status`, the `TurnstileStatusResponse` and `TurnstileRequest`
  models, and the `"turnstile"` service name in `wait_for_result` (it now
  raises `InvalidParameterError`). The API has answered these calls with
  HTTP 503 since 2025-12.
- The Turnstile README section, the `basic_usage.py` example and the
  `turnstile` / `cloudflare-turnstile` package keywords.

## [1.9.0] - 2026-11-22

### Changed

- `get_*_status` calls repeat the request on a temporary HTTP 503 (up to
  `max_retries`, waiting for the server's `Retry-After` when sent, capped at
  30 s). A disabled service and maintenance mode are not repeated; requests
  other than `getStatus` are not repeated on 503.
- `wait_for_result` no longer gives the task up on a temporary 503: it keeps
  polling until its own `timeout`. A single poll, including its retries, is
  cut off at that `timeout`.
- On `get_*_status`, a 503 that used to surface as `ExternalServiceError`
  (`status_code` 502) or a bare `RegHelpError` (non-JSON body) now surfaces as
  `ServiceUnavailableError` (`status_code` 503). Catch it before
  `ExternalServiceError` if the two need different handling.

### Added

- `ServiceUnavailableError` (subclass of `ExternalServiceError`, `status_code`
  503, `retry_after`) raised when a status read stays unavailable after all
  retries.

## [1.8.0] - 2026-09-10

### Added

- Async `get_email_stock(app_name, email_type)` for `GET /email/getStock`.
- Exported `EmailStockResponse` with canonical `appName`, nonnegative `count`,
  UTC `updatedAt`, `service` and `status`. Reading stock creates no task or charge.
- English/Russian README examples, upgrade instructions and stock semantics.

### Fixed

- Map `UPSTREAM_ERROR` to `ExternalServiceError` while retaining `EXTERNAL_ERROR`
  compatibility. Disabled services still raise `ServiceDisabledError`.
- Synchronized package metadata, public version and README badge at 1.8.0.

## [1.7.1] - 2026-08-14

### Changed

- Documented what `Idempotency-Key` means, when to reuse `request_id`, and how
  to safely repeat a paid task after an ambiguous network failure.

### Fixed

- Exported `EmailType` from the package root so the documented
  `from reghelp_client import EmailType` import works.

## [1.7.0] - 2026-08-14

### Added

- Every paid task-creation method now accepts an optional `request_id=`. The
  value is sent as `Idempotency-Key`, so callers can safely retry the same
  logical task after an ambiguous timeout without creating a second charge.

### Changed

- When `request_id` is omitted, the SDK generates a UUID once per logical
  method call and reuses it across all internal transport retries. Explicitly
  pass the original `request_id` when retrying the whole SDK method after the
  caller lost the response.

## [1.6.1] - 2026-07-21

### Added

- `InsufficientFundsError` (HTTP 402 / `INSUFFICIENT_FUNDS`) — paid endpoints now
  raise a typed insufficient-balance error instead of a generic `RegHelpError`;
  exported from the package root. The `UNAUTHORIZED` / `NOT_AUTHORIZED` error
  ids now raise `UnauthorizedError`.

### Changed

- `request_id=` on the provider registrar methods (`start_registrar()`,
  `get_bound_integrity_token()`, `get_bound_attestation_token()`) now travels
  as the HTTP header **`Idempotency-Key: <request_id>`** instead of the
  `requestId` query parameter. The Key API reads this header to dedupe paid
  task creation: replaying the same key with the same request returns the
  original response without a second charge, while a different fingerprint under the same key is rejected with
  HTTP 422. Public method signatures are unchanged — existing callers passing
  `request_id=` keep working, the value simply moves from the query string to a
  header. The header is preserved verbatim across every retry (429 / timeout /
  network), so an idempotent request keeps its key on re-send.

### Fixed

- `get_registrar_binding()` now reliably parses the Key API's structured
  `not_found` response (`{"status": "not_found", "registrarSessionId": ...,
  "profile_id": null, "device_profile": {}}`) into a
  `RegistrarBindingResponse` with `status == "not_found"` — a normal readable
  state, not a raised exception. `RegistrarBindingResponse.status` is a
  required field, so callers can always branch on it.

## [1.6.0] - 2026-07-20

### Added

- Public provider registrar API: `get_provider_app_params()`,
  `start_registrar()`, `get_registrar_binding()`, bound Play Integrity and
  bound Android Key Attestation task/status methods.
- Typed response models for registrar bindings and bound artifacts.
- Provider names are validated before a request is built.

## [1.5.2] - 2026-05-20

### Changed

- Docs: the attestation service is described as Android Key Attestation; it
  works for any package. No code or wire-format changes.

## [1.5.1] - 2026-05-20

### Removed

- `post_attestation_feedback()`: clients no longer need to report attestation
  verdicts.

## [1.5.0] - 2026-05-20

### Added

- New service **`attestation`**: Android Key Attestation certificate chains.
  Backward-compatible additive change: `1.4.x` code keeps working.

  ```python
  async with RegHelpClient(api_key) as client:
      task = await client.get_attestation_token(authkey="<base64-challenge>")
      result = await client.wait_for_result(task.id, service="attestation")
      cert_chain_der_b64 = result.authorization
      leaf_private_key_b64 = result.leafPrivateKeyB64
  ```

- `AttestationStatusResponse` Pydantic model exposing `authorization`,
  `sign`, `leafPrivateKeyB64`.

- `wait_for_result(..., service="attestation")` now polls attestation
  tasks in addition to push/email/integrity/recaptcha/turnstile/voip.

## [1.4.0] - 2026-05-18

### ⚠️ Breaking

- `get_integrity_token()` теперь требует обязательный параметр
  `app_version_code: int` — APK `versionCode` целевого приложения. Key API
  отклоняет запросы без него. Параметр расположен **позиционно после
  `nonce`**, чтобы пайплайны, использующие keyword-only `ref`/`webhook`/
  `token_type`, продолжали работать без правок.

  ```python
  # Было (1.3.x):
  await client.get_integrity_token(app, device, nonce, token_type="std")

  # Стало (1.4.0):
  await client.get_integrity_token(
      app, device, nonce, app_version_code=12345, token_type="std"
  )
  ```

### Added

- `IntegrityTokenType.CLASSIC` — явное значение для классического запроса.
  На сетевом уровне это
  значение по-прежнему передаётся как **отсутствие** параметра `type`
  (Classic — поведение по умолчанию Key API), поэтому Python-код может
  выбирать тип токена единообразно: `CLASSIC` или `STD`.
- `IntegrityRequest.app_version_code` (alias `appVersionCode`) — добавлен
  в Pydantic-модель с валидацией диапазона `1..2_147_483_647`.
- Расширенный docstring для `IntegrityTokenType` и
  `get_integrity_token()` — описаны классический и стандартный запросы.

### Changed

- `token_type` теперь принимает не только `IntegrityTokenType`, но и
  строки `"classic"`, `"std"`, `"standard"`, `"express"` (case-insensitive).
  Неизвестные значения отклоняются `InvalidParameterError`.
- Валидация `app_version_code` выполняется до отправки запроса, без
  лишнего round-trip к Key API.

### Migration notes

| Сценарий                                       | Что делать                                            |
| ---------------------------------------------- | ----------------------------------------------------- |
| Classic-токен для текущей сборки               | Добавить `app_version_code=<APK versionCode>`         |
| Standard/Express                               | `token_type="std"` + `app_version_code=...`            |
| Передача через `IntegrityRequest` (Pydantic)   | Передавать поле `app_version_code` (или `appVersionCode` через alias) |

Получить актуальный `versionCode` целевого APK можно через `aapt dump
badging <apk>` или из Play Console. Список поддерживаемых приложений и
их актуальных `cloudProjectNumber` — на странице
<https://reghelp.net/en/api-docs/>.

## [1.3.4] - 2026-05-06

### Changed
- Updated package metadata, the README introduction, PyPI keywords and project URLs.

### Fixed
- Synchronized `reghelp_client.__version__` with the published package version.

## [1.3.3] - 2026-02-21

### Changed
- Параметр `proxy` в `get_recaptcha_mobile_token()` и модели `RecaptchaMobileRequest` стал необязательным (`Optional[ProxyConfig] = None`). Прокси-параметры добавляются в запрос только если переданы явно.

### Fixed
- Добавлен статус `processing` в перечисление `TaskStatus` — API Recaptcha Mobile возвращает этот статус в процессе выполнения задачи.

## [1.3.1] - 2025-09-28

### Changed
- `wait_for_result` теперь возвращает ответ задачи даже при `status="error"`, позволяя клиенту самостоятельно интерпретировать ошибки.
- Методы `*_getStatus` больше не поднимают исключение при `status="error"`, а возвращают полное тело ответа.
- `set_push_status` считает успешным ответ при наличии корректного баланса и HTTP 200, даже если `status="error"`.

### Added
- Поддержаны новые параметры `actor` и `scope` в `get_turnstile_token`.

## [1.2.4] - 2025-09-19

### Added
- Поддержан новый статус задач `submitted` в `TaskStatus`.

### Changed
- Логи больше не содержат открытого `apiKey`: в debug‑логах ключ маскируется.
- Ретраи при `429` сохраняют `task_id` для корректной диагностики ошибок.
- Сообщение `RateLimitError` больше не называет фиксированный лимит.
- Документация и примеры обновлены: убран вывод токена из ответа создания задачи (нужно получать через `getStatus`/`wait_for_result`).

### Fixed
- Тексты в README/примерaх приведены в соответствие текущим параметрам и ответам Key API.

## [1.2.3] - 2025-01-13

### Improved
- Улучшена логика обработки ошибки TASK_NOT_FOUND:
  - Когда task_id известен: возвращается TaskNotFoundError с конкретным ID
  - Когда task_id неизвестен: возвращается общая RegHelpError вместо "unknown"
- Исключена путаница с сообщениями содержащими "unknown"

## [1.2.2] - 2025-01-13

### Fixed
- Исправлена ошибка TaskNotFoundError: теперь показывает реальный ID задачи вместо "unknown"
- Все методы *_status теперь правильно передают task_id для лучшей диагностики ошибок

## [1.2.1] - 2025-01-13

### Enhanced
- Увеличены лимиты для конфигурации прокси:
  - Адрес прокси: до 255 символов (ранее без ограничений, теперь с валидацией)
  - Логин прокси: до 128 символов
  - Пароль прокси: до 256 символов
- Улучшена валидация ProxyConfig для поддержки длинных доменных имен и данных аутентификации

## [1.1.4] - 2025-01-13

### Fixed
- Исправлена структура пакета для правильной публикации на PyPI
- Исправлен workflow для GitHub Actions
- Убраны предупреждения в pyproject.toml
- Синхронизированы версии между файлами

### Changed
- Переход на использование только pyproject.toml (убран setup.py)
- Улучшена структура проекта
- Обновлен workflow для автоматической публикации

## [1.1.5] - 2025-07-14

### Fixed
- Исправлена ошибка сборки: wheel без полей Name/Version (требовалась setuptools>=61)

### Changed
- Обновлена минимальная версия setuptools до 61.0 в pyproject.toml
- Версия пакета увеличена до 1.1.5

## [1.2.0] - 2025-07-20

### Added
- Экспорт `AppDevice`, `IntegrityStatusResponse`, `VoipStatusResponse`, `IntegrityTokenType` в корневом пакете для удобного импорта:
  ```python
  from reghelp_client import AppDevice, IntegrityStatusResponse
  ```
- Новый перечислитель `IntegrityTokenType` (`STD = "std"`).
- Поддержка необязательного параметра `type=std` в методе `get_integrity_token()`
  и модели `IntegrityRequest` (поле `token_type`).

### Changed
- Сигнатура `get_integrity_token()` стала keyword-only для новых параметров
  (`token_type`, `ref`, `webhook`) — это сохраняет обратную совместимость
  для существующего позиционного вызова.

### Fixed
- Исправлена проблема импорта `AppDevice` из корневого модуля.

### Migration notes
Если вы ранее вызывали `get_integrity_token()` позиционно:

```python
await client.get_integrity_token(app, device, nonce, ref="my_ref")
```

–– продолжайте использовать тот же вызов – поведение не изменилось. Для
получения стандартного Integrity-токена теперь можно указать:

```python
await client.get_integrity_token(app, device, nonce, token_type="std")
```

## [1.0.0] - 2025-01-12

### Added
- Первый релиз REGHelp Python Client
- Поддержка всех сервисов REGHelp API
- Асинхронная архитектура с httpx
- Полная типизация с Pydantic
- Обработка ошибок и retry логика
- Документация и примеры использования
