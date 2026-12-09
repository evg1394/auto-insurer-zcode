# n8n и AutoInsurer

n8n — отдельный продукт для автоматизации. CRM не устанавливает его и работает без него. Связка даёт:

- утреннюю сводку в Telegram или на почту;
- контроль продлений и создание задач;
- уведомления о новых заявках и смене этапов;
- отчёты в Google Sheets;
- автоматическую отправку сообщений (с согласия клиента).

## 1. Какой вариант выбрать

### Вариант A — Node.js 24 + n8n 2.50.8, без Docker (рекомендуется)

Подходит для обычного ПК. Не требует WSL и Docker. Занимает около 2 ГБ после установки.

### Вариант B — n8n 3.x в Docker

Только для продвинутых: нужны WSL2, Docker Desktop, виртуализация и права администратора.
Занимает ещё около 2 ГБ. Для соло-CRM обычно не нужен.

## 2. Установка варианта A

1. Скачайте **Node.js 24 LTS** с https://nodejs.org (Windows Installer, x64). Установите с параметрами по умолчанию.
2. Откройте PowerShell и создайте папку:
   ```powershell
   mkdir D:\AutoInsurer\n8n
   cd D:\AutoInsurer\n8n
   npm init -y
   npm install n8n@2.50.8
   ```
3. Запустите n8n:
   ```powershell
   npx n8n start
   ```
4. Откройте http://127.0.0.1:5678 и создайте свой аккаунт.

Данные n8n храните в отдельной папке, например `D:\AutoInsurer\data\n8n`:

```powershell
$env:N8N_USER_FOLDER = 'D:\AutoInsurer\data\n8n'
npx n8n start
```

Проверка версии Node:

```powershell
node --version
```

Должно быть **v24** или новее. Node 22 n8n 2.50.8 не поддерживает.

## 3. Токен CRM для n8n

1. В CRM: **Интеграции** → блок **«Автоматизация — n8n и другие локальные сценарии»**.
2. Нажмите **«Создать API-токен»**.
3. Скопируйте токен (он показывается один раз).
4. В n8n создайте credential типа **Header Auth**:
   - Name: `Authorization`
   - Value: `Bearer <токен>`
5. Адрес CRM: `http://127.0.0.1:8898`.

Токен создаётся **в CRM** и вставляется **в n8n**, а не наоборот.

## 4. Проверка связи

В n8n добавьте узел **HTTP Request**:

- Method: `GET`
- URL: `http://127.0.0.1:8898/api/automation/ping`
- Authentication: Header Auth с токеном.

Ответ `{"ok": true}` означает, что связь есть.

## 5. Полезные запросы

| Что | Запрос |
|---|---|
| Сводка дня | `GET /api/automation/daily` |
| Продления | `GET /api/automation/renewals?window=60` |
| Просрочки | `GET /api/automation/tasks/overdue?days=2` |
| События | `GET /api/automation/events?since=<ISO>` |
| Клиенты | `GET /api/clients` |
| Заявки | `GET /api/requests` |
| Задачи | `GET /api/tasks` |
| Создать задачу | `POST /api/tasks` |
| Создать клиента | `POST /api/clients` |
| Создать заявку | `POST /api/clients/{id}/requests` |

Для повторных POST/PUT/PATCH/DELETE передавайте `Idempotency-Key` — повтор не создаст дубль.

## 6. Первые три сценария

1. **Утренняя сводка**: Schedule Trigger (08:30) → HTTP Request `/api/automation/daily` → Telegram/Email.
2. **Контроль продлений**: Schedule Trigger → `/api/automation/renewals?window=60` → фильтр `without_task` → `POST /api/tasks`.
3. **События**: Schedule Trigger каждые 10 минут → `/api/automation/events?since=...` → уведомление; сохраняйте время последнего события.

## 7. Безопасность

- n8n слушает только `127.0.0.1`, не открывайте его в интернет.
- Не публикуйте API-токен в workflow и скриншотах; храните в credentials.
- Токен даёт широкий доступ к CRM. При подозрении создайте новый — старый отключится.
- Для Telegram-бота, принимающего сообщения, нужен публичный HTTPS-адрес (туннель). Отправка сообщений работает без него.

## 8. Ограничения

- n8n не работает, если компьютер выключен.
- Автообновление n8n не настроено: обновляйте вручную после проверки.
- Данные n8n (SQLite, credentials) храните отдельно и включайте в резервную копию.
- Docker-вариант 3.x требует WSL2 и Docker Desktop; это отдельная инфраструктура.
