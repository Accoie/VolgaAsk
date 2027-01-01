# Backend

[VolgaAsk](../../README.md) / [Запуск проекта](../README.md)

API на ASP.NET Core 10 связывает браузер с сервисами обработки документов и чата. Внешняя точка входа — [nginx](../Nginx/README.md).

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

1. [ChatsController](Api/Controllers/ChatsController.cs) принимает `POST /api/chats/{id}/messages` и передаёт команду в [SendMessageUseCase](Application/UseCases/Chats/SendMessageUseCase.cs). [ChatWriteLockRepository](Infrastructure/Persistence/Chats/ChatWriteLockRepository.cs) проверяет владельца и блокирует параллельную обработку в этом чате. [ChatSnapshotRepository](Infrastructure/Persistence/Chats/ChatSnapshotRepository.cs) по токену блокировки загружает чат и последние реплики для ответа.
2. [GenerateReplyUseCase](Application/UseCases/Chats/GenerateReplyUseCase.cs) собирает контекст и вызывает [RouteMessageUseCase](Application/UseCases/Chats/RouteMessageUseCase.cs). Выбор предложенного варианта и подтверждение продолжают заполнение без повторной классификации. Для свободного текста сценарий определяет [IntentRouter](../Core/IntentRouter/README.md).
3. Backend сам обрабатывает отмену, уточнение и показ каталога. Для обычного разговора и вопросов о возможностях он вызывает [ChatService](../Core/ChatService/README.md).
4. [StreamKnowledgeAnswerUseCase](Application/UseCases/Chats/StreamKnowledgeAnswerUseCase.cs) передаёт ответ [RagService](../Core/RagService/README.md) клиенту по SSE. При оформлении документа [DocumentFormFiller](Application/Services/Documents/DocumentFormFiller.cs) запрашивает из профиля только поля, которые нужны [генератору](../Core/DocumentGenerator/README.md). [ChatTurnWriter](Application/Services/Chats/ChatTurnWriter.cs) сохраняет ответ через [ChatRepository](Infrastructure/Persistence/Chats/ChatRepository.cs). При запросе истории по тому же пути методом `GET` сообщения читает [ChatHistoryRepository](Infrastructure/Persistence/Chats/ChatHistoryRepository.cs).
5. Готовый DOCX доступен по `GET /api/chats/{chatId}/files/{fileId}`. Суффикс `/review` запускает проверку через `POST` и возвращает состояние через `GET`. Для страницы источника используется `GET /api/chats/{chatId}/files/sources/{turnId}/{documentId}`.

### Как работает автозаполнение

[DocumentFormFiller](Application/Services/Documents/DocumentFormFiller.cs) получает от генератора список `requestedKeys`. [DocumentProfileRepository](Infrastructure/Persistence/Profiles/DocumentProfileRepository.cs) читает эти значения по идентификатору владельца чата. Backend передаёт их генератору вместе с текущей сессией. Один и тот же шаблон можно использовать для разных студентов, потому что компонент хранит ключ источника, а профиль выбирается при заполнении.

## Где менять код

- [Api/Program.cs](Api/Program.cs) — запуск приложения и инициализация БД.
- [Api/Bindings](Api/Bindings/) — регистрация зависимостей и настройка сервисов.
- [Api/Middleware](Api/Middleware/) — порядок обработки HTTP-запросов и формат ошибок.
- [Api/Controllers](Api/Controllers/) — маршруты и преобразование HTTP-запросов.
- [Application/UseCases](Application/UseCases/) — отдельные действия с точкой входа `ExecuteAsync`. Например, [CreateChatUseCase](Application/UseCases/Chats/CreateChatUseCase.cs) создаёт чат, а [GetChatHistoryUseCase](Application/UseCases/Chats/GetChatHistoryUseCase.cs) загружает его историю.
- [Application/Ports](Application/Ports/) — репозитории прикладных моделей и контракты сервисов, сгруппированные по предметным областям. Репозитории, которые возвращают только проекции для чтения, используют суффикс `ReadRepository` при наличии одноимённого доменного репозитория.
- [Domain](Domain/) — [сущности](Domain/Entities/), [объекты-значения](Domain/ValueObjects/), правила и [интерфейсы репозиториев](Domain/Repositories/).
- [Infrastructure](Infrastructure/) — EF Core, клиенты сервисов и очереди.

## Сборка

Из корня проекта с .NET SDK 10 выполните сборку. Настройки анализаторов находятся в [Directory.Build.props](Directory.Build.props).

```powershell
dotnet build src/Backend/VolgaAsk.Backend.sln
dotnet test src/Backend/VolgaAsk.Backend.sln --no-build
```

Для интеграционных тестов чата и поиска по архиву задайте `TEST_ARCHIVE_DATABASE` со строкой подключения к отдельной тестовой PostgreSQL. Без неё эти тесты пропускаются.
