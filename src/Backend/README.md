# <img src="../Frontend/src/assets/favicon.png" width="32" alt=""> Backend

[VolgaAsk](../../README.md) · [Запуск проекта](../../README.md#запуск)

API на ASP.NET Core 8 связывает браузер с сервисами обработки документов и чата. Внешняя точка входа — nginx из [Frontend](../Frontend/README.md).

## Доступ и данные

После входа браузер получает cookie. Студент работает со своим профилем, чатами и файлами. Сотрудник также управляет документами, шаблонами и заявлениями. Администратор имеет профиль сотрудника и управляет учётными записями.

Для входа студента используется латинская `s` и номер студента. Имя в профиле берётся из записи студента или сотрудника в `app-db`.

| Маршрут | Назначение |
| --- | --- |
| `POST /api/auth/login`, `POST /api/auth/logout` | Начать и завершить сеанс |
| `GET /api/auth/me`, `GET /api/auth/profile` | Получить текущую учётную запись и полный профиль |
| `GET /api/accounts`, `POST /api/accounts` | Найти или создать учётную запись |
| `PUT /api/accounts/{id}/role`, `PUT /api/accounts/{id}/access` | Изменить роль или доступ |
| `/api/kb`, `/api/templates` | Управлять базой знаний и шаблонами |
| `/api/recognition`, `/api/applications` | Распознать заявление и работать с сохранёнными результатами |

### Как проходит сообщение

1. `POST /api/chats/{id}/messages` принимает сообщение. Backend проверяет владельца чата и выбирает сценарий через [IntentRouter](../IntentRouter/README.md).
2. Справочный запрос получает [RagService](../RagService/README.md). При оформлении документа Backend запрашивает нужные значения из профиля текущего пользователя и вызывает [генератор](../DocumentGenerator/README.md).
3. Клиент читает поток SSE. Историю можно восстановить через `GET` по тому же пути.
4. Готовый DOCX доступен по `GET /api/chats/{chatId}/files/{fileId}`. Суффикс `/review` запускает проверку через `POST` и возвращает состояние через `GET`. Для страницы источника используется `GET /api/chats/{chatId}/files/sources/{turnId}/{documentId}`.

## Где менять код

- [Controllers](Controllers/) — маршруты и преобразование HTTP-запросов.
- [Application](Application/) — сценарии использования и интерфейсы зависимостей.
- [Domain](Domain/) — бизнес-правила и типы предметной области.
- [Infrastructure](Infrastructure/) — EF Core, клиенты сервисов и очереди.

## Сборка

Из корня проекта с .NET SDK 8 выполните сборку. Настройки анализаторов находятся в [Directory.Build.props](Directory.Build.props).

```powershell
dotnet build src/Backend/VolgaAsk.Api.csproj
```

> [!IMPORTANT]
> При первом запуске Backend создаёт схему в пустой БД. `EnsureCreatedAsync` не обновляет существующую схему при изменении моделей.
