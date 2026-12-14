# REGHelp Python Client: installation / установка

## English

### Install

```bash
pip install reghelp-client
```

Upgrade to the latest release:

```bash
pip install --upgrade reghelp-client
```

Check the installed version:

```python
import reghelp_client
print(reghelp_client.__version__)
```

### Requirements

* Python 3.8+
* `httpx >= 0.27.0`, `pydantic >= 2.0.0`, `typing-extensions >= 4.5.0`
  (installed automatically)

### API key

1. Sign up at [reghelp.net](https://reghelp.net).
2. Top up the balance.
3. Copy the API key from your dashboard.

The client does not read environment variables or `.env` files. Store the key
outside your code and pass it in yourself:

```bash
export REGHELP_API_KEY="your_api_key"
```

```python
import os
from reghelp_client import RegHelpClient

client = RegHelpClient(os.environ["REGHELP_API_KEY"])
```

### Check the setup

```python
import asyncio
import os

from reghelp_client import RegHelpClient


async def main() -> None:
    async with RegHelpClient(os.environ["REGHELP_API_KEY"]) as client:
        print("API reachable:", await client.health_check())
        balance = await client.get_balance()
        print(f"Balance: {balance.balance} {balance.currency}")


asyncio.run(main())
```

A wrong key raises `UnauthorizedError` on `get_balance()`.

### Troubleshooting

| Symptom | What to do |
|---------|------------|
| `UnauthorizedError` | Check the key in your dashboard. |
| `InsufficientFundsError` | Top up the balance. |
| `RateLimitError` | Lower the request rate; the client already retried with growing delays. |
| `reghelp_client.exceptions.TimeoutError` | Raise `timeout=` in `RegHelpClient(...)` or in `wait_for_result(...)`, check your connection. |
| `TaskNotFoundError` | Check the task id and that it was created with the same API key. |

API reference: <https://reghelp.net/api-docs>. Support: support@reghelp.net,
Telegram [@reghelp](https://t.me/reghelp).

---

## Русская версия

### Установка

```bash
pip install reghelp-client
```

Обновление до последней версии:

```bash
pip install --upgrade reghelp-client
```

Проверить установленную версию:

```python
import reghelp_client
print(reghelp_client.__version__)
```

### Требования

* Python 3.8+
* `httpx >= 0.27.0`, `pydantic >= 2.0.0`, `typing-extensions >= 4.5.0`
  (ставятся автоматически)

### API-ключ

1. Зарегистрируйтесь на [reghelp.net](https://reghelp.net).
2. Пополните баланс.
3. Скопируйте API-ключ в личном кабинете.

Клиент не читает переменные окружения и файлы `.env`. Храните ключ вне кода и
передавайте его сами:

```bash
export REGHELP_API_KEY="your_api_key"
```

```python
import os
from reghelp_client import RegHelpClient

client = RegHelpClient(os.environ["REGHELP_API_KEY"])
```

### Проверка

```python
import asyncio
import os

from reghelp_client import RegHelpClient


async def main() -> None:
    async with RegHelpClient(os.environ["REGHELP_API_KEY"]) as client:
        print("API доступен:", await client.health_check())
        balance = await client.get_balance()
        print(f"Баланс: {balance.balance} {balance.currency}")


asyncio.run(main())
```

Неверный ключ даёт `UnauthorizedError` на `get_balance()`.

### Частые проблемы

| Что видно | Что делать |
|-----------|------------|
| `UnauthorizedError` | Проверьте ключ в личном кабинете. |
| `InsufficientFundsError` | Пополните баланс. |
| `RateLimitError` | Снизьте частоту запросов; клиент уже повторил запрос с растущей паузой. |
| `reghelp_client.exceptions.TimeoutError` | Увеличьте `timeout=` в `RegHelpClient(...)` или в `wait_for_result(...)`, проверьте соединение. |
| `TaskNotFoundError` | Проверьте идентификатор задачи и что она создана тем же API-ключом. |

Документация API: <https://reghelp.net/api-docs>. Поддержка:
support@reghelp.net, Telegram [@reghelp](https://t.me/reghelp).
