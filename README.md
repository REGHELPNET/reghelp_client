# REGHelp Python SDK for Push Tokens, CAPTCHA, Play Integrity & Email APIs

![Python](https://img.shields.io/badge/python-3.8%2B-blue.svg)
![Version](https://img.shields.io/badge/version-1.11.3-green.svg)
![License](https://img.shields.io/badge/license-MIT-blue.svg)

REGHelp Python Client is an asynchronous Python SDK for the REGHelp Key API. Use it to integrate mobile testing and automation workflows for iOS and Android push tokens, VoIP push, reCAPTCHA Mobile, Google Play Integrity, iCloud Hide My Email, Gmail OAuth, webhooks, and task status polling.

```bash
pip install reghelp-client
```

## What You Can Automate

| API area | Supported workflows |
| --- | --- |
| Push Token API | APNS, FCM, Telegram iOS/Android push tokens, VoIP push tokens |
| CAPTCHA API | reCAPTCHA Mobile, challenge status polling |
| Device Attestation | Google Play Integrity tokens for Android testing flows |
| Provider Registrar API | Client-owned sessions, Android profile binding, bound Integrity and Key Attestation |
| Email API | iCloud Hide My Email, Gmail OAuth, email verification code polling |
| Integration tooling | Async Python client, typed Pydantic models, retries, webhooks |

Built for QA engineers, mobile automation teams, and backend developers who need a typed `async`/`await` Python client for REGHelp services.

Русская версия ниже: асинхронный Python SDK для REGHelp Key API, push-токенов, reCAPTCHA Mobile, Play Integrity, iCloud HME, Gmail OAuth и webhook-интеграций.

---

## 📑 Table of contents / Содержание

1. [Features](#-features)
2. [Installation](#-installation)
3. [Quick start](#-quick-start)
4. [Paid task idempotency](#paid-task-idempotency)
5. [What's new](#-whats-new-in-171)
6. [Environment variables](#-environment-variables)
7. [Testing](#-testing)
8. [Contributing](#-contributing)
9. [FAQ](#-faq)
10. [Changelog](#-changelog)

---

## 🇬🇧 English

Modern asynchronous Python library for interacting with the REGHelp Key API. It supports all services: Push tokens, Email, Integrity, VoIP Push and Recaptcha Mobile.

### 🚀 Features

* **Asynchronous first** – full `async`/`await` support powered by `httpx`.
* **Type-safe** – strict typing with Pydantic data models.
* **Retries with exponential back-off** built-in; status polls also survive a temporary HTTP 503 and honour `Retry-After`.
* **Smart rate-limit handling** (provider-configurable).
* **Async context-manager** for automatic resource management.
* **Webhook support** out of the box.
* **Comprehensive error handling** with dedicated exception classes.
* **Exactly-once paid intents** through `request_id` / `Idempotency-Key`.

### Provider registrar API

Client applications own `registrar_session_id`; the SDK owns HTTP transport and
provider routes. The same binding is reused for Android profile, Play Integrity
and Key Attestation:

```python
binding = await client.start_registrar(
    "whatsapp", "client-session-id", "wa", 262708500
)
integrity_task = await client.get_bound_integrity_token(
    "whatsapp",
    "client-session-id",
    "wa",
    nonce,
    262708500,
    token_type="std",
)
integrity = await client.get_bound_integrity_status(
    "whatsapp", integrity_task.id, "client-session-id"
)
```

Application code must use these public methods and must not call `_make_request`
or assemble Key API URLs directly.

### Paid task idempotency

Every paid task-creation method accepts `request_id`. The SDK sends it as the
`Idempotency-Key` header, and the Key API returns the original task for a replay
of the same intent instead of creating a second debit.

```python
from uuid import uuid4

intent_id = str(uuid4())

try:
    task = await client.get_push_token(
        app_name="tgiOS",
        app_device=AppDevice.IOS,
        request_id=intent_id,
    )
except NetworkError:
    # The server may have committed the first request before the connection was
    # lost. Retry the whole SDK call with the SAME logical intent id.
    task = await client.get_push_token(
        app_name="tgiOS",
        app_device=AppDevice.IOS,
        request_id=intent_id,
    )
```

If `request_id` is omitted, the SDK generates a UUID and reuses it across its
built-in 429/timeout/network retries. If application code retries the whole SDK
method after losing the response, it must retain and pass the original
`request_id`. Reusing one key with different parameters is rejected.

This contract applies to `get_push_token`, `get_voip_token`, `get_email`,
`get_integrity_token`, `get_attestation_token`, and
`get_recaptcha_mobile_token`.

### 🆕 What's new in 1.11.3

Reception works on Android too: a Telegram notification sent to an issued FCM
token comes back from `get_pushes()` exactly as it does on iOS. Two things
differ, and the docs now say so throughout.

A body is readable only when the token was registered without a secret.
`account.registerDevice` takes one, and with a 256-byte key -- mandatory for
FCM (`token_type=2`) and VoIP (`token_type=9`), and always present in the
official clients -- Telegram encrypts the body: the ciphertext arrives in
`payload["p"]`, next to whatever the transport adds of its own
(`google.c.sender.id` on FCM). We never see that key and cannot decrypt for
you, so on Android expect ciphertext unless you registered the token yourself
without a secret.

`pushType` is an APNs field: it is empty on Android, where FCM carries no such
thing, and `messageId` is hex only on APNs.

Upgrade with `python -m pip install --upgrade reghelp-client==1.11.3`.

### 🆕 What's new in 1.11.0

Read the notifications that arrived on an issued push token with
`get_pushes()` and `wait_for_push()`. After a token is issued the worker keeps
its APNs or FCM session open for a while and stores whatever arrives on it -- a
Telegram verification code, for instance. It is free: the token is the paid
result, and reading the bodies never changes the task, charges or refunds.

```python
received = await client.wait_for_push(task.id, timeout=90)

if not received.listened:
    print("nothing listened on this task: no window")
elif received.pushes:
    first = received.pushes[0]
    print(f"{first.receivedAt} type={first.pushType}: {first.payload}")
else:
    print(f"reception ended: {received.pushesClosed}")
```

`wait_for_push` returns as soon as there is something to read, or as soon as
nothing more can arrive: reception closed (`pushesClosed`), or there was no
window at all (`pushesUntil` absent, `listened` false). Reception works on both
platforms -- iOS over APNs and Android over FCM; a window does not open for
every task even within one platform, so check `listened` before waiting on a
code. `PushListResponse` also carries `pushesCount`, everything that arrived,
while `pushes` holds the last few bodies -- `dropped` says how many were pushed
out.

A 503 on `/push/getPushes` is now repeated like a `getStatus` read: both are
GET reads that write nothing.

Upgrade with `python -m pip install --upgrade reghelp-client==1.11.0`.

### 🆕 What's new in 1.10.0

The Cloudflare Turnstile service is closed, and its SDK surface is removed:
`get_turnstile_token`, `get_turnstile_status`, the `TurnstileStatusResponse`
and `TurnstileRequest` models, and the `"turnstile"` service name in
`wait_for_result`. The API has answered these calls with HTTP 503 since
2025-12, so working code is not affected. Code that still references the
removed names fails with `AttributeError` or `ImportError` after the upgrade;
`wait_for_result(..., "turnstile")` raises `InvalidParameterError`. Delete
those calls.

Upgrade with `python -m pip install --upgrade reghelp-client==1.10.0`.

### What was new in 1.9.0

Status polling now survives a temporary HTTP 503. The API answers 503 with a
`Retry-After` header when it cannot read the task store for a few seconds (for
example while the database switches its primary node). The task itself keeps
running, so the SDK no longer treats this as a failure:

* `get_*_status` repeats the request up to `max_retries` times and waits for
  the server's `Retry-After` (capped at 30 s); without the header it uses the
  usual exponential back-off.
* `wait_for_result` keeps polling through a 503 window until its own `timeout`.
  A single poll, including its retries, never outlives that `timeout`.
* If the status stays unavailable after all retries, `get_*_status` raises the
  new `ServiceUnavailableError` (`status_code` 503, `retry_after` in seconds).
  It is a subclass of `ExternalServiceError`, so existing handlers keep working.

```python
from reghelp_client import ServiceUnavailableError

try:
    status = await client.get_push_status(task.id)
except ServiceUnavailableError as e:
    # The status could not be read; the task is not lost. Ask again later.
    await asyncio.sleep(e.retry_after or 2)
```

What is **not** repeated on 503: a disabled service (`ServiceDisabledError`),
maintenance mode (`MaintenanceModeError`) and every task-creating call
(`get_push_token`, `get_email`, …). For those a 503 does not prove the task was
not created — retry them yourself with the same `request_id`
(see [Paid task idempotency](#paid-task-idempotency)).

Upgrade note: on `get_*_status` a 503 used to surface as `ExternalServiceError`
with `status_code` 502. It is now `ServiceUnavailableError` with `status_code`
503. Code that compares `status_code == 502` for this case needs a change.

Upgrade with `python -m pip install --upgrade reghelp-client==1.9.0`.

### What was new in 1.8.0

Read available email addresses per application with `get_email_stock()`:

```python
from reghelp_client import EmailType, RegHelpClient

async with RegHelpClient("YOUR_API_KEY") as client:
    stock = await client.get_email_stock("tg", EmailType.ICLOUD)
    print(stock.appName, stock.count, stock.updatedAt)
```

Use `tg` for Telegram, `ig` for Instagram, `wa` for WhatsApp, or another
configured application code. Supported aliases are resolved by the API;
`stock.appName` contains the canonical code. `EmailStockResponse` is exported
from the package root and `updatedAt` is a timezone-aware `datetime`.
This authenticated `GET /email/getStock` call is free: it creates no task,
reserves no address and does not debit balance. Stock is a snapshot, refreshed
about every 30 seconds with an API cache of 10 seconds; it does not guarantee
that an address will still be available when you allocate it.
A successful `count=0` means no addresses are currently available.
Disabled services (currently Gmail) raise `ServiceDisabledError`; missing or
stale stock raises `ExternalServiceError` (`UPSTREAM_ERROR`).

Upgrade with `python -m pip install --upgrade reghelp-client==1.8.0`.

### 🆕 What's new in 1.7.1

* Documented the paid-task idempotency contract and safe retry pattern.
* Exported `EmailType` from the package root, matching the public README examples.

### 🆕 What's new in 1.4.0

* ⚠️ **Breaking** — `get_integrity_token()` now requires a mandatory
  `app_version_code: int` argument (the APK `versionCode` of the target
  app). The Key API rejects Integrity requests without it since the
  2026-05 release. The parameter is positional **after `nonce`**, so
  callers that already use keyword-only `ref`/`webhook`/`token_type`
  upgrade without other changes.
* Added `IntegrityTokenType.CLASSIC` for explicit Classic-flow selection
  (`MEETS_STRONG_INTEGRITY`, ~1-3s). Standard/Express remains
  `IntegrityTokenType.STD` (`MEETS_DEVICE_INTEGRITY`, ~300-600ms).
* `token_type` accepts strings (`"classic"`, `"std"`, `"standard"`,
  `"express"`, case-insensitive) and validates them client-side.
* `IntegrityRequest` Pydantic model gained `app_version_code` (alias
  `appVersionCode`) with `1..2_147_483_647` range validation.

### What was new in 1.3.4

* Improved GitHub and PyPI package metadata for discovery: clearer English summary, expanded keywords, and updated project links.
* Added a search-friendly README intro for Push Token API, CAPTCHA API, Play Integrity, Turnstile, reCAPTCHA Mobile, iCloud HME, Gmail OAuth, APNS, and FCM workflows.
* Synchronized `reghelp_client.__version__` with the package version.

### What was new in 1.3.3

* `proxy` parameter in `get_recaptcha_mobile_token()` and `RecaptchaMobileRequest` model is now **optional** (`None` by default). Proxy parameters are only included in the request when explicitly provided.
* Added `processing` status to `TaskStatus` enum — Recaptcha Mobile API returns this status while a task is being executed.

### What was new in 1.3.1

* `wait_for_result` now returns task data even when `status="error"`, so your code can decide how to handle failures.
* All `get_*_status` methods return the full API payload instead of raising when `status="error"`.
* `set_push_status` treats HTTP 200 responses with a valid balance as success, even if `status="error"`.
* `get_turnstile_token` accepts new `actor` and `scope` parameters and forwards them to the API.

### What was new in 1.2.4

* Added support for the `submitted` task status in client models.
* Masked `apiKey` in debug logs.
* Preserved `task_id` across 429 retries for better diagnostics.
* Generalized rate-limit messaging (limits are provider-controlled).
* Updated documentation and examples (no longer read tokens from create responses).

### What was new in 1.2.3

* **Improved error handling for `TASK_NOT_FOUND`** – when task ID is known, it returns `TaskNotFoundError` with the specific ID; otherwise it raises a generic `RegHelpError` instead of the confusing "unknown" message.

### What was new in 1.2.2

* **Fixed `TaskNotFoundError`** – now shows the real task ID instead of "unknown" when a task is not found.
* **Improved error handling** – better reporting for status methods with correct task context.

### What was new in 1.2.1

* **Increased proxy configuration limits** – proxy address up to 255 characters, login up to 128, password up to 256.
* **Enhanced `ProxyConfig` validation** – improved support for long domain names and credentials.

### What was new in 1.2.0

* **Standard Integrity tokens** – request them via `get_integrity_token(..., token_type="std")`.
* **`IntegrityTokenType` enum** for type-safe token selection.
* Public exports for `AppDevice`, `IntegrityStatusResponse`, `VoipStatusResponse`, `IntegrityTokenType` from the package root.
* `get_integrity_token()` switched to keyword-only parameters for new options while staying backward compatible.

### 📦 Installation

```bash
pip install reghelp-client
```

For development:

```bash
pip install "reghelp-client[dev]"
```

### 🔧 Quick start

```python
import asyncio
from uuid import uuid4
from reghelp_client import RegHelpClient, AppDevice, EmailType

async def main():
    async with RegHelpClient("your_api_key") as client:
        # Check balance
        balance = await client.get_balance()
        print(f"Balance: {balance.balance} {balance.currency}")
        
        # Get Telegram iOS push token
        task = await client.get_push_token(
            app_name="tgiOS",
            app_device=AppDevice.IOS,
            request_id=str(uuid4()),
        )
        print(f"Task created: {task.id}")
        
        # Wait for result
        result = await client.wait_for_result(task.id, "push")
        print(f"Push token: {result.token}")

if __name__ == "__main__":
    asyncio.run(main())
```

---

# RU Русская версия

Современная асинхронная Python библиотека для работы с REGHelp Key API. Поддерживает все сервисы: Push tokens, Email, Integrity, VoIP Push, Recaptcha Mobile.

## 🚀 Возможности

- **Асинхронность**: Полная поддержка async/await
- **Типизация**: Полная типизация с Pydantic моделями
- **Retry логика**: Автоматические повторы с exponential backoff; опрос статуса переживает временный HTTP 503 и учитывает `Retry-After`
- **Rate limiting**: Умная обработка rate limits (динамические лимиты провайдера)
- **Context manager**: Поддержка async context manager
- **Webhook support**: Поддержка webhook уведомлений
- **Comprehensive error handling**: Детальная обработка всех ошибок API
- **Идемпотентные списания**: `request_id` защищает платную задачу от повторной оплаты

### Идемпотентность платных задач

Все методы создания платных задач принимают `request_id`. SDK передаёт его в
заголовке `Idempotency-Key`: повтор того же намерения возвращает исходную задачу
и не создаёт второе списание.

```python
from uuid import uuid4

intent_id = str(uuid4())

try:
    task = await client.get_push_token(
        app_name="tgiOS",
        app_device=AppDevice.IOS,
        request_id=intent_id,
    )
except NetworkError:
    # Первый запрос мог успеть сохраниться до обрыва соединения.
    # Повторяем с тем же идентификатором логической операции.
    task = await client.get_push_token(
        app_name="tgiOS",
        app_device=AppDevice.IOS,
        request_id=intent_id,
    )
```

Без `request_id` SDK сам создаёт UUID и сохраняет его во всех встроенных
повторах после 429/timeout/network error. Если ваш код повторяет весь вызов
метода после потерянного ответа, сохраните и передайте исходный `request_id`.
Один ключ с другими параметрами будет отклонён.

Контракт действует для `get_push_token`, `get_voip_token`, `get_email`,
`get_integrity_token`, `get_attestation_token` и
`get_recaptcha_mobile_token`.

### 🆕 Что нового в 1.11.3

Приём работает и на Android: уведомление Telegram, пришедшее на выданный
FCM-токен, читается через `get_pushes()` ровно так же, как на iOS. Отличий
два, и теперь они описаны везде в документации.

Тело читаемо только тогда, когда токен зарегистрирован без секрета. У
`account.registerDevice` есть поле `secret`, и с 256-байтным ключом — а для FCM
(`token_type=2`) и VoIP (`token_type=9`) он обязателен и всегда есть у
официальных клиентов — Telegram шифрует тело: шифртекст приходит в
`payload["p"]`, рядом с тем, что добавляет сам транспорт (на FCM
`google.c.sender.id`). Ключа у нас нет и расшифровать за вас мы не можем, так
что на Android ждите шифртекст, если только не зарегистрировали токен сами и
без секрета.

`pushType` — поле APNs: на Android оно пустое, потому что в FCM такого поля
нет, а `messageId` шестнадцатеричный только на APNs.

Обновление: `python -m pip install --upgrade reghelp-client==1.11.3`.

### 🆕 Что нового в 1.11.0

Уведомления, принятые на выданный push-токен, читаются методами `get_pushes()`
и `wait_for_push()`. После выдачи токена воркер какое-то время держит его
сессию с APNs или FCM и сохраняет всё, что на токен приходит, — например код
подтверждения Telegram. Бесплатно: оплачен сам токен, а чтение тел не меняет
статус задачи, не списывает и не возвращает деньги.

```python
received = await client.wait_for_push(task.id, timeout=90)

if not received.listened:
    print("приёма по этой задаче не было: окна нет")
elif received.pushes:
    first = received.pushes[0]
    print(f"{first.receivedAt} type={first.pushType}: {first.payload}")
else:
    print(f"приём закончился: {received.pushesClosed}")
```

`wait_for_push` возвращает управление сразу, как только читать есть что либо
ждать больше нечего: приём закрыт (`pushesClosed`) или окна не было вовсе
(`pushesUntil` отсутствует, `listened` ложно). Приём работает на обеих
платформах — на iOS через APNs и на Android через FCM; окно открывается не на
каждой задаче и внутри одной платформы, поэтому проверяйте `listened`, прежде
чем ждать код. В
`PushListResponse` есть и `pushesCount` — сколько уведомлений пришло всего,
тогда как `pushes` держит последние тела; `dropped` говорит, сколько вытеснено.

HTTP 503 на `/push/getPushes` теперь повторяется так же, как на `getStatus`:
оба — GET-чтения, которые ничего не пишут.

Обновление: `python -m pip install --upgrade reghelp-client==1.11.0`.

### 🆕 Что нового в 1.10.0

Сервис Cloudflare Turnstile закрыт, его методы удалены из SDK:
`get_turnstile_token`, `get_turnstile_status`, модели
`TurnstileStatusResponse` и `TurnstileRequest`, имя сервиса `"turnstile"` в
`wait_for_result`. API отвечал на эти вызовы HTTP 503 с декабря 2025 года,
поэтому работающий код обновление не затронет. Код, который всё ещё
обращается к удалённым именам, после обновления упадёт с `AttributeError` или
`ImportError`; `wait_for_result(..., "turnstile")` бросит
`InvalidParameterError`. Уберите эти вызовы.

Обновление: `python -m pip install --upgrade reghelp-client==1.10.0`.

### Что было нового в 1.9.0

Опрос статуса переживает временный HTTP 503. API отвечает 503 с заголовком
`Retry-After`, когда несколько секунд не может прочитать хранилище задач
(например, пока база переключает главный узел). Сама задача при этом
продолжает выполняться, поэтому SDK больше не считает это отказом:

* `get_*_status` повторяет запрос до `max_retries` раз и ждёт столько, сколько
  сервер указал в `Retry-After` (не больше 30 секунд); без заголовка —
  обычная растущая задержка.
* `wait_for_result` продолжает опрос во время 503 до своего `timeout`. Один
  опрос вместе с повторами не выходит за этот `timeout`.
* Если статус остаётся недоступным после всех повторов, `get_*_status`
  бросает новое исключение `ServiceUnavailableError` (`status_code` 503,
  `retry_after` в секундах). Это наследник `ExternalServiceError`, старые
  обработчики продолжают работать.

Не повторяются при 503: отключённый сервис (`ServiceDisabledError`), режим
обслуживания (`MaintenanceModeError`) и все запросы, создающие задачу
(`get_push_token`, `get_email` и другие). Для них 503 не доказывает, что задача
не создана — повторяйте их сами с тем же `request_id`
(см. «Идемпотентность платных задач»).

При обновлении: раньше 503 на `get_*_status` приходил как
`ExternalServiceError` с `status_code` 502, теперь это
`ServiceUnavailableError` с `status_code` 503. Код, который для этого случая
сравнивает `status_code == 502`, нужно поправить.

Обновление: `python -m pip install --upgrade reghelp-client==1.9.0`.

### Что было нового в 1.8.0

`await client.get_email_stock("tg", EmailType.ICLOUD)` возвращает
`EmailStockResponse` с полями `service`, `appName`, `count`, `updatedAt`, `status`.
Коды приложений: Telegram — `tg`, Instagram — `ig`, WhatsApp — `wa`.
Запрос бесплатный, не создаёт задачу и не резервирует адрес. `count=0` —
корректный остаток; отключённый Gmail возвращает `ServiceDisabledError`,
недоступные или устаревшие данные — `ExternalServiceError`, а не ноль.
`updatedAt` содержит время наблюдения в UTC. Обновление остатков — примерно
раз в 30 секунд, кеш API — 10 секунд. Остаток не гарантирует последующую выдачу.

Обновление: `python -m pip install --upgrade reghelp-client==1.8.0`.

### 🆕 Что нового в 1.7.1

* Добавлена документация безопасного повтора платных запросов через `request_id`.
* `EmailType` экспортируется из корня пакета, как показано в примерах README.

### 🆕 Что нового в 1.3.4

* Улучшены метаданные пакета для GitHub и PyPI: англоязычный summary, расширенные keywords и актуальные ссылки проекта.
* Добавлен SEO-friendly верх README для Push Token API, CAPTCHA API, Play Integrity, Turnstile, reCAPTCHA Mobile, iCloud HME, Gmail OAuth, APNS и FCM.
* Версия `reghelp_client.__version__` синхронизирована с версией пакета.

### Что нового в 1.3.3

* Параметр `proxy` в `get_recaptcha_mobile_token()` и модели `RecaptchaMobileRequest` стал **необязательным** (по умолчанию `None`). Прокси-параметры добавляются в запрос только при явной передаче.
* Добавлен статус `processing` в перечисление `TaskStatus` — API Recaptcha Mobile возвращает этот статус в процессе выполнения задачи.

### Что было нового в 1.3.1

* `wait_for_result` возвращает объект статуса даже при `status="error"`, позволяя клиентскому коду принять решение самостоятельно.
* Методы `get_*_status` больше не выбрасывают исключение при `status="error"`, а отдают полный ответ API.
* `set_push_status` учитывает ответы с корректным балансом при HTTP 200, даже если `status="error"`.
* `get_turnstile_token` поддерживает параметры `actor` и `scope` (прокидываются в API).

### Что было нового в 1.2.4

* Поддержан новый статус задач `submitted` в `TaskStatus`.
* Добавлено маскирование `apiKey` в debug-логах.
* Ретраи при `429` сохраняют `task_id` для диагностики.
* Обновлена документация, примеры и сообщения `RateLimitError`.

### Что было нового в 1.2.3

* Улучшена обработка ошибки `TASK_NOT_FOUND`.

### Что было нового в 1.2.1

* **Увеличенные лимиты для прокси конфигурации** — адрес прокси теперь может содержать до 255 символов, логин до 128 символов, а пароль до 256 символов.
* **Улучшенная валидация ProxyConfig** — расширенная поддержка длинных доменных имен и данных аутентификации.

### Что было нового в 1.2.0

* **Стандартные Integrity-токены** — используйте параметр `token_type="std"` в методе `get_integrity_token()`.
* Новый перечислитель **IntegrityTokenType** для строгой типизации.
* Экспорт `AppDevice`, `IntegrityStatusResponse`, `VoipStatusResponse`, `IntegrityTokenType` из корневого пакета.
* Сигнатура `get_integrity_token()` использует keyword-only параметры для новых опций, сохраняя совместимость с существующим кодом.

## 📦 Установка

```bash
pip install reghelp-client
```

Или для разработки:

```bash
pip install reghelp-client[dev]
```

## 🔧 Быстрый старт

```python
import asyncio
from uuid import uuid4
from reghelp_client import RegHelpClient, AppDevice, EmailType

async def main():
    async with RegHelpClient("your_api_key") as client:
        # Проверить баланс
        balance = await client.get_balance()
        print(f"Баланс: {balance.balance} {balance.currency}")
        
        # Получить push токен для Telegram iOS
        task = await client.get_push_token(
            app_name="tgiOS",
            app_device=AppDevice.IOS,
            request_id=str(uuid4()),
        )
        print(f"Задача создана: {task.id}")
        
        # Ждать результат
        result = await client.wait_for_result(task.id, "push")
        print(f"Push токен: {result.token}")

if __name__ == "__main__":
    asyncio.run(main())
```

## 📚 Документация API

### Инициализация клиента

```python
from reghelp_client import RegHelpClient

# Базовое использование
client = RegHelpClient("your_api_key")

# С кастомными настройками
client = RegHelpClient(
    api_key="your_api_key",
    base_url="https://api.reghelp.net",
    timeout=30.0,
    max_retries=3,
    retry_delay=1.0
)

# Использование как context manager (рекомендуется)
async with RegHelpClient("your_api_key") as client:
    # Ваш код здесь
    pass
```

### 📱 Push Tokens

#### Получение push токена

```python
from reghelp_client import AppDevice

# Для Telegram iOS
task = await client.get_push_token(
    app_name="tgiOS",
    app_device=AppDevice.IOS,
    app_version="10.9.2",
    app_build="25345",
    ref="my_ref_tag",
    request_id="stable-client-operation-id",
)

# Для Telegram Android
task = await client.get_push_token(
    app_name="tg",
    app_device=AppDevice.ANDROID
)

# Проверить статус
status = await client.get_push_status(task.id)
if status.status == "done":
    print(f"Токен: {status.token}")
```

#### Поддерживаемые приложения

| Platform | app_name | Bundle ID |
|----------|----------|-----------|
| Android | `tg` | `org.telegram.messenger` |
| Android | `tg_beta` | `org.telegram.messenger.beta` |
| Android | `tg_web` | `org.telegram.messenger.web` |
| Android | `tg_x` | `org.thunderdog.challegram` |
| iOS | `tgiOS` | `ph.telegra.Telegraph` |

#### Принятые на токен уведомления

После выдачи токена воркер какое-то время держит его сессию с APNs или FCM и
сохраняет всё, что на токен приходит, — например код подтверждения Telegram.
Читается отдельным адресом и ничего не стоит: оплачен сам токен.

```python
# Дождаться первого уведомления или конца приёма
received = await client.wait_for_push(task.id, timeout=90)

if not received.listened:
    print("приёма по этой задаче не было: окна нет")
elif received.pushes:
    first = received.pushes[0]
    print(f"{first.receivedAt} type={first.pushType}: {first.payload}")
    if received.dropped:
        print(f"ещё {received.dropped} тел вытеснено, всего {received.pushesCount}")
else:
    print(f"приём закончился: {received.pushesClosed}")

# Или один снимок без ожидания
snapshot = await client.get_pushes(task.id)
```

`wait_for_push` возвращает управление сразу, как только читать есть что либо
ждать больше нечего: приём закрыт (`pushesClosed`) или окна не было вовсе
(`pushesUntil` отсутствует, `listened` ложно). Приём работает на обеих
платформах — на iOS через APNs и на Android через FCM; окно открывается не на
каждой задаче и внутри одной платформы, поэтому проверяйте `listened`, прежде
чем ждать код. Чтение не меняет статус задачи, не списывает и не возвращает
деньги.

Открытым текстом или шифртекстом — решает ваша регистрация устройства. У
`account.registerDevice` есть поле `secret`: без него (так можно для обычного
APNs, `token_type=1`) Telegram шлёт уведомление открытым текстом и код лежит в
`aps.alert`; с 256-байтным ключом — а для FCM (`token_type=2`) и VoIP
(`token_type=9`) он обязателен — Telegram шифрует тело: шифртекст приходит в
поле `p`, и прочитать его может только владелец ключа. Ключа у нас нет,
расшифровать за вас мы не можем. На Android ключ обязателен, поэтому шифрованное
тело там обычный случай, а `pushType` пуст: в FCM такого поля нет.

Полное описание адреса, поля ответа и коды остановки —
<https://reghelp.net/api-docs#push-getpushes>.

#### Отметка неуспешного токена

```python
from reghelp_client import PushStatusType

# Если токен оказался неработающим
await client.set_push_status(
    task_id="task_id",
    phone_number="+15551234567",
    status=PushStatusType.NOSMS
)
```

### 📧 Email Service

```python
from reghelp_client import EmailType

# Получить временный email
email_task = await client.get_email(
    app_name="tg",
    app_device=AppDevice.IOS,
    phone="+15551234567",
    email_type=EmailType.ICLOUD,
    request_id="stable-client-operation-id",
)

print(f"Email: {email_task.email}")

# Ждать код подтверждения
email_status = await client.wait_for_result(email_task.id, "email")
print(f"Код: {email_status.code}")
```

### 🔒 Integrity Service

```python
import base64
from reghelp_client import AppDevice, IntegrityTokenType

# Сгенерируйте URL-safe Base64 nonce (16-500 символов)
nonce = base64.urlsafe_b64encode(b"your_nonce_data").decode()

# Classic flow — MEETS_STRONG_INTEGRITY (~1-3s).
# Передача app_version_code (APK versionCode) обязательна с 1.4.0.
integrity_task = await client.get_integrity_token(
    app_name="tg",
    app_device=AppDevice.ANDROID,
    nonce=nonce,
    app_version_code=12345,  # versionCode целевого APK
    request_id="stable-client-operation-id",
)

result = await client.wait_for_result(integrity_task.id, "integrity")
print(f"Integrity token: {result.token}")

# Standard/Express flow — MEETS_DEVICE_INTEGRITY (~300-600ms).
fast_task = await client.get_integrity_token(
    app_name="tg",
    app_device=AppDevice.ANDROID,
    nonce=nonce,
    app_version_code=12345,
    token_type=IntegrityTokenType.STD,  # или строкой "std"
)
```

Узнать актуальный `versionCode` целевого APK можно командой
`aapt dump badging <apk> | grep versionCode` или в Play Console.
Список поддерживаемых приложений и их `cloudProjectNumber` —
<https://reghelp.net/en/api-docs/>.

### 🤖 Recaptcha Mobile

```python
from reghelp_client import ProxyConfig, ProxyType

# Решить recaptcha без прокси (proxy необязателен)
recaptcha_task = await client.get_recaptcha_mobile_token(
    app_name="org.telegram.messenger",
    app_device=AppDevice.ANDROID,
    app_key="6Lc-recaptcha-site-key",
    app_action="login",
    request_id="stable-client-operation-id",
)

# Или с прокси (поддерживает длинные значения)
proxy = ProxyConfig(
    type=ProxyType.HTTP,
    address="very-long-proxy-domain-name.example.com",  # до 255 символов
    port=8080,
    login="very_long_username_up_to_128_chars",  # до 128 символов
    password="very_long_password_up_to_256_characters"  # до 256 символов
)

recaptcha_task = await client.get_recaptcha_mobile_token(
    app_name="org.telegram.messenger",
    app_device=AppDevice.ANDROID,
    app_key="6Lc-recaptcha-site-key",
    app_action="login",
    proxy=proxy,
)

# Ждать результат
result = await client.wait_for_result(recaptcha_task.id, "recaptcha")
print(f"Recaptcha токен: {result.token}")
```

### 📞 VoIP Push

```python
# Получить VoIP push токен
voip_task = await client.get_voip_token(
    app_name="tgiOS",
    ref="voip_ref"
)

# Ждать результат
result = await client.wait_for_result(voip_task.id, "voip")
print(f"VoIP токен: {result.token}")
```

### 🔄 Автоматическое ожидание результата

```python
# Автоматически ждать выполнения задачи
result = await client.wait_for_result(
    task_id="task_id",
    service="push",  # push, email, integrity, recaptcha, voip
    timeout=180.0,   # максимальное время ожидания
    poll_interval=2.0  # интервал между проверками
)
```

Временный HTTP 503 от API ожидание не прерывает: опрос продолжается до
`timeout`. По истечении `timeout` бросается `TimeoutError` из
`reghelp_client.exceptions`; если последним ответом был 503, он лежит в
`__cause__`.

### 🪝 Webhook поддержка

```python
# Создать задачу с webhook
task = await client.get_push_token(
    app_name="tgiOS",
    app_device=AppDevice.IOS,
    webhook="https://yourapp.com/webhook"
)

# Когда задача завершится, на указанный URL придет POST запрос
# с JSON данными аналогичными ответу get_status
```

## 🚨 Обработка ошибок

```python
from reghelp_client import (
    RegHelpError,
    RateLimitError,
    ServiceUnavailableError,
    UnauthorizedError,
    TaskNotFoundError,
    NetworkError
)

try:
    task = await client.get_push_token("tgiOS", AppDevice.IOS)
except RateLimitError:
    print("Превышен лимит запросов")
except UnauthorizedError:
    print("Неверный API ключ")
except TaskNotFoundError as e:
    print(f"Задача не найдена: {e.task_id}")
except NetworkError as e:
    print(f"Сетевая ошибка: {e}")
except RegHelpError as e:
    print(f"API ошибка: {e}")

# Чтение статуса: 503 означает «статус временно не прочитать», задача не потеряна
try:
    status = await client.get_push_status(task.id)
except ServiceUnavailableError as e:
    await asyncio.sleep(e.retry_after or 2)  # и спросить ещё раз
```

`ServiceUnavailableError` — наследник `ExternalServiceError`, поэтому ловите
его раньше, если эти случаи нужно различать.

## ⚙️ Конфигурация

### Логирование

```python
import logging

# Включить debug логи
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger("reghelp_client")
```

### Кастомный HTTP клиент

```python
import httpx

# Использовать свой HTTP клиент
custom_client = httpx.AsyncClient(
    timeout=60.0,
    verify=False  # отключить SSL проверку (не рекомендуется)
)

client = RegHelpClient(
    api_key="your_api_key",
    http_client=custom_client
)
```

## 🧪 Примеры для разных случаев

### Массовое получение токенов

```python
import asyncio

async def get_multiple_tokens():
    async with RegHelpClient("your_api_key") as client:
        # Создать несколько задач параллельно
        tasks = await asyncio.gather(*[
            client.get_push_token("tgiOS", AppDevice.IOS)
            for _ in range(5)
        ])
        
        # Ждать все результаты
        results = await asyncio.gather(*[
            client.wait_for_result(task.id, "push")
            for task in tasks
        ])
        
        for i, result in enumerate(results):
            print(f"Токен {i+1}: {result.token}")
```

### Работа с балансом

```python
async def manage_balance():
    async with RegHelpClient("your_api_key") as client:
        balance = await client.get_balance()
        
        if balance.balance < 10:
            print("Низкий баланс! Пополните аккаунт")
            return
            
        print(f"Текущий баланс: {balance.balance} {balance.currency}")
```

### Обработка длительных операций

```python
async def long_running_task():
    async with RegHelpClient("your_api_key") as client:
        task = await client.get_push_token("tgiOS", AppDevice.IOS)
        
        # Проверять статус с кастомным интервалом
        while True:
            status = await client.get_push_status(task.id)
            
            if status.status == "done":
                print(f"Готово! Токен: {status.token}")
                break
            elif status.status == "error":
                print(f"Ошибка: {status.message}")
                break
                
            print(f"Статус: {status.status}")
            await asyncio.sleep(5)  # проверять каждые 5 секунд
```

## 📋 Требования

- Python 3.8+
- httpx >= 0.27.0
- pydantic >= 2.0.0

## 📄 Лицензия

MIT License. См. [LICENSE](LICENSE) для деталей.

## 🤝 Поддержка

- Документация: https://reghelp.net/api-docs
- Поддержка: support@reghelp.net
- Issues: https://github.com/REGHELPNET/reghelp_client/issues

---

## 🌐 Environment variables / Переменные окружения

| Variable | Description | Example |
|----------|-------------|---------|
| `REGHELP_API_KEY` | Your personal API key | `demo_123abc` |
| `REGHELP_BASE_URL` | Override base URL if you host a private mirror | `https://api.reghelp.net` |
| `REGHELP_TIMEOUT` | Default request timeout in seconds | `30` |
| `REGHELP_MAX_RETRIES` | Max automatic retries on network errors | `3` |

> 💡 *Tip:* you can create a `.env` file and load it with [python-dotenv](https://github.com/theskumar/python-dotenv).

---

## 🧪 Testing / Тестирование

```bash
# clone repo and install dev extras
git clone https://github.com/REGHELPNET/reghelp_client.git
cd reghelp_client
pip install -e ".[dev]"

# unit tests + coverage
pytest -v --cov=reghelp_client --cov-report=term-missing
```

Additional commands:

* **Formatting** – `black reghelp_client/ tests/`
* **Linting** – `ruff check reghelp_client/ tests/ examples/`
* **Type checking** – `mypy reghelp_client/`

---

## 🛠️ Contributing / Вклад

1. Fork the repository and create your branch: `git checkout -b feat/my-feature`  
2. Install dev dependencies: `pip install -e ".[dev]"`  
3. Run `pre-commit install` to enable hooks.  
4. Ensure tests & linters pass: `pytest && ruff check . && mypy .`  
5. Submit a pull-request with a clear description of your changes.

We follow **Conventional Commits** for commit messages and the **Black** code style.

---

## ❓ FAQ / Часто задаваемые вопросы

<details>
<summary>How do I increase the request timeout?</summary>

```python
client = RegHelpClient("api_key", timeout=60.0)
```

</details>

<details>
<summary>Does the client support synchronous code?</summary>

No, the library is asynchronous-first. You can run it in synchronous code with `asyncio.run()`.

</details>

<details>
<summary>What is the difference between `Integrity` and `SafetyNet`?</summary>

`Integrity` refers to Google Play Integrity API while SafetyNet is deprecated. REGHelp supports the new Integrity API.

</details>

---

## 🗒️ Changelog

See [CHANGELOG.md](CHANGELOG.md) for a complete release history.
