# MedHub Admin Service

HTTP-сервис на Go для административной части [MedHub](../README.md). Предоставляет защищённый JWT административный API, поиск и удаление записей, статистику за диапазон дат и Redis-лимитеры публикаций. HTML-интерфейс расположен в Python-приложении и обращается к сервису через HTTP.

## Стек и устройство

- Go 1.26.2, стандартный `net/http` и JSON.
- PostgreSQL через `pgx/pgxpool`, параметризованные SQL-запросы.
- Redis через `go-redis`: атомарные дневные и часовые счётчики.
- Интерфейсы между handler-, service- и storage-слоями.
- `context.Context` передаётся от HTTP-запроса до операций БД.
- JWT HS256 через `golang-jwt/jwt/v5`, bcrypt для паролей администраторов.
- Middleware `RequireAdmin` проверяет `Authorization: Bearer <token>` администратора, `RequireService` — сервисный токен FastAPI со scope `limiter`.
- Структурированные JSON-логи через `log/slog`.
- Четыре запроса статистики выполняются параллельно в горутинах с ожиданием через `sync.WaitGroup`.

Сервис использует общую с FastAPI базу `medhub`. Перед обращением к API необходимо применить миграции из `fastapi-app/alembic`; отдельных Go-миграций нет.

## Локальный запуск

Для запуска всего проекта используйте [Docker Compose](../README.md#быстрый-запуск). Для запуска Go-процесса на хосте потребуются Go 1.26.2, PostgreSQL с применёнными миграциями и Redis на `localhost:6379` для работы лимитеров.

Windows PowerShell:

```powershell
cd admin-services
Copy-Item cmd/.env.example .env
```

Linux / macOS:

```bash
cd admin-services
cp cmd/.env.example .env
```

Файл `.env` должен находиться в `admin-services`, поскольку конфигурация читается относительно рабочего каталога.

| Переменная | Назначение |
| --- | --- |
| `PROD_DB_URL` | PostgreSQL DSN, например `postgresql://postgres:change-me@localhost:5432/medhub` |
| `SECRET_KEY` | Секрет подписи административного и сервисного JWT; должен совпадать с `SECRET_KEY_GO` в `fastapi-app/.env` |
| `ADMIN_REGISTRATION_TOKEN` | Временный токен для `POST /admin/register`; пустое значение отключает регистрацию |

DSN Go-сервиса использует схему `postgresql://`; префикс `postgresql+asyncpg://` относится только к Python-приложению.

```bash
go mod download
go run ./cmd
```

Сервис слушает порт **8001**; другой адрес задаётся переменной `ADMIN_ADDR`, например `:8012`. Проверка сборки:

```bash
go build ./...
```

## Создание локального администратора

Учётная запись администратора отделена от обычного пользователя MedHub. Регистрация отключена, пока не задан `ADMIN_REGISTRATION_TOKEN`: задайте длинное случайное значение, примените миграции, запустите Go-сервис и передайте токен в заголовке `X-Admin-Registration-Token`.

PowerShell:

```powershell
$adminBody = @{
    login = 'local-admin'
    password = 'replace-with-a-strong-password'
} | ConvertTo-Json

Invoke-RestMethod -Method Post `
    -Uri 'http://localhost:8001/admin/register' `
    -Headers @{ 'X-Admin-Registration-Token' = 'value-of-ADMIN_REGISTRATION_TOKEN' } `
    -ContentType 'application/json' `
    -Body $adminBody
```

Linux / macOS:

```bash
curl -X POST http://localhost:8001/admin/register \
  -H 'Content-Type: application/json' \
  -H 'X-Admin-Registration-Token: value-of-ADMIN_REGISTRATION_TOKEN' \
  -d '{"login":"local-admin","password":"replace-with-a-strong-password"}'
```

Успешная регистрация возвращает `201`; без токена ответ — `403`, с неверным токеном — `401`. В базе может быть только один администратор. После регистрации очистите `ADMIN_REGISTRATION_TOKEN` и перезапустите сервис. Затем откройте [форму входа FastAPI](http://localhost:8000/admin/login). `POST /admin/login` возвращает `access_token` и `token_type`; JWT действует 24 часа.

## HTTP API

| Метод | Путь | Назначение / параметры |
| --- | --- | --- |
| `POST` | `/admin/register` | Регистрация: JSON `login`, `password`, заголовок `X-Admin-Registration-Token` |
| `POST` | `/admin/login` | Вход: JSON `login`, `password` |
| `GET` | `/admin/users` | Фильтры `user_id`, `email`, `username` |
| `DELETE` | `/admin/users/{id}` | Удаление пользователя |
| `GET` | `/admin/articles` | Фильтры `article_id`, `user_id`, `title`, `public_date` (`YYYY-MM-DD`) |
| `DELETE` | `/admin/articles/{id}` | Удаление статьи |
| `GET` | `/admin/comments` | Фильтры `article_id`, `user_id`, `public_date` (`YYYY-MM-DD`) |
| `DELETE` | `/admin/comments/{id}` | Удаление комментария |
| `GET` | `/admin/moderation/articles` | Очередь модерации, фильтр `status` (`pending`, `rejected`, `published`) |
| `GET` | `/admin/moderation/articles/{id}` | Статья целиком для модератора |
| `PUT` | `/admin/moderation/articles/{id}` | JSON `title`, `preview`, `content`, `tags`, `difficulty` (`easy`, `medium`, `hard`) |
| `POST` | `/admin/moderation/articles/{id}/publish` | Публикация; `422`, если не выставлена сложность |
| `POST` | `/admin/moderation/articles/{id}/reject` | Отклонение статьи, ожидающей модерации |
| `GET` | `/admin/statistics` | Счётчики и топ-3 за полуинтервал `date_from <= created_at < date_to` |
| `POST` | `/limiter/{user_id}/articles` | Дневной лимит статей: `204` или `429` |
| `POST` | `/limiter/{user_id}/{article_id}/comments` | Часовой лимит комментариев: `204` или `429` |

Маршруты чтения и удаления `/admin/*` требуют Bearer-токен администратора (`RequireAdmin`). Limiter-маршруты требуют сервисный Bearer-токен со scope `limiter` (`RequireService`), который FastAPI подписывает общим секретом. Вход открыт, регистрация защищена `ADMIN_REGISTRATION_TOKEN`.

## Тесты

Тесты покрывают handler-, service- и storage-слои, включая JWT, лимитеры, фильтры, удаление и статистику. PostgreSQL-тесты читают `internal/storage/postgres/.env.tests` и очищают таблицы через `TRUNCATE`; Redis-тесты используют `localhost:6379` и удаляют созданные ключи.

Перед полным запуском подготовьте отдельную тестовую базу, укажите её в `TEST_DB_URL` и запустите Redis:

```bash
go test ./...
go vet ./...
```

Без Redis пакет `internal/storage/redis` завершится ошибкой подключения. Остальные пакеты можно проверить отдельно:

```bash
go test ./internal/handler ./internal/service ./internal/storage/postgres
```

## Ограничения текущей реализации

- Redis-клиент использует жёстко заданный адрес `redis:6379`, рассчитанный на Compose. Для запуска на хосте адрес нужно изменить. Ключи лимитера живут 24 часа (`EXPIRE`).
- Go-сервис напрямую изменяет PostgreSQL и не уведомляет Python-приложение: кеш сбрасывает административный интерфейс FastAPI, а прямые вызовы Go API кеш не инвалидируют.

Общие ограничения перечислены в [главном README](../README.md#текущее-состояние-и-ограничения).
