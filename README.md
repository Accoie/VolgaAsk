# VolgaAsk

VolgaAsk помогает студентам Волгатеха найти ответ в университетских документах и оформить заявление. Сотрудники управляют базой знаний, публикуют шаблоны и сверяют распознанные заявления с оригиналами.

[Запуск](#запуск) · [Первый вход](#первый-вход) · [Модули](#модули) · [Диагностика](#диагностика) · [План развития](ROADMAP.md)

## Запуск

Понадобятся Docker с поддержкой Linux-контейнеров, современный Docker Compose v2 с поддержкой `include` и `!reset`, доступ к реестрам образов, моделям и API Волгатеха. Команды приведены для PowerShell из корня репозитория.

### 1. Настройте окружение

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Заполните обязательные поля [образца](.env.example) в локальном `.env`. Секреты храните вне Git.

| Переменные | Что указать |
| --- | --- |
| `WEB_PORT` | Свободный порт интерфейса, например `8080` |
| `APP_DB_PASSWORD`, `RAG_DB_PASSWORD` | Отдельные пароли для основной БД и базы знаний |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | Логин и пароль брокера задач |
| `ADMIN_LOGIN`, `ADMIN_NAME`, `ADMIN_PASSWORD` | Логин, имя и пароль первого администратора |
| `VOLGATECH_BASE_URL`, `VOLGATECH_API_KEY` | Адрес API, например `https://aiweb.volgatech.net/api`, и выданный ключ |
| `VOLGATECH_MODEL` | Доступная модель для чата, маршрутизации и заполнения документов |
| `VOLGATECH_ANONYMIZATION_MODEL` | Необязательно. Модель обезличивания перед внешней проверкой. По умолчанию используется `VOLGATECH_MODEL` |
| `VOLGATECH_DOCUMENT_MODEL`, `VOLGATECH_RECOGNITION_MODEL` | Модели для оценки читаемости PDF и извлечения полей заявлений соответственно |
| `OLLAMA_MODEL` | Имя модели, которую загрузит служба `model` для Ollama |
| `VOLGAASK_VOLUME_PREFIX`, `VOLGAASK_EXTERNAL_VOLUMES` | Для новой установки, например, `volgaask` и `false`. Значение `true` предполагает заранее созданные внешние тома |

> [!IMPORTANT]
> При обновлении сохраните имена томов и пароли существующих БД. С другим префиксом Compose может подключить пустые тома. Перед обновлением сделайте резервную копию обеих БД и каталога `storage`.

### 2. Выберите способ запуска

**Без NVIDIA** используйте дополнительный файл конфигурации.

```powershell
docker compose -f docker-compose.yml -f compose.cpu.yml config --quiet
docker compose -f docker-compose.yml -f compose.cpu.yml up -d --build
```

**С NVIDIA**, если Docker имеет доступ к видеокарте, достаточно основной конфигурации.

```powershell
docker compose config --quiet
docker compose up -d --build
```

В обоих случаях чат использует API Волгатеха. [Настройка CPU](compose.cpu.yml) снимает требование GPU для Ollama. При первом запуске загрузка моделей может занять время.

### 3. Проверьте запуск

```powershell
docker compose ps -a
docker compose logs --tail 80 backend web kb-init model
```

Для одноразовых задач `kb-init` и `model` статус `Exited (0)` означает успех. Откройте [интерфейс](http://127.0.0.1:8080/) на порту `WEB_PORT`. После входа описание API доступно по пути `/swagger`.

## Первый вход

При первом запуске Backend создаёт администратора по параметрам `ADMIN_LOGIN`, `ADMIN_NAME` и `ADMIN_PASSWORD`. Для этого логин должен быть свободен, а в системе не должно быть активного администратора. Изменение `.env` не меняет пароль существующей записи.

После входа создайте учётные записи в панели администратора. Для ответов с источниками добавьте PDF в базу знаний и дождитесь завершения индексации. Для оформления заявлений опубликуйте [шаблон](src/Core/TemplateManagement/README.md). Готовый DOCX можно скачать сразу или отдельно [проверить в GigaChat](src/Core/DocumentReview/README.md).

## Модули

Браузер обращается к Backend через nginx. Backend проверяет права, хранит состояние диалога и вызывает внутренние сервисы. Индексация и проверка готовых файлов идут через RabbitMQ.

| Модуль | Служба Compose | Назначение |
| --- | --- | --- |
| [Frontend](src/Frontend/README.md) | `web` | Чат, профиль и рабочие экраны сотрудников |
| [Backend](src/Backend/README.md) | `backend` | Авторизация, API, история и управление задачами |
| [IntentRouter](src/Core/IntentRouter/README.md) | `intent-router` | Выбор сценария и уточнение запроса |
| [RagService](src/Core/RagService/README.md) | `rag` | Поиск по базе знаний и ответы со ссылками на PDF |
| [DocumentActualizer](src/Core/DocumentActualizer/README.md) | `document-actualizer` | Обновление каталога открытых документов портала |
| [DocumentIndexer](src/Core/DocumentIndexer/README.md) | `kb-init`, `document-indexer` | Подготовка базы знаний и индексация PDF |
| [Embeddings](src/Core/Embeddings/README.md) | `embeddings` | Общая модель векторизации |
| [TemplateManagement](src/Core/TemplateManagement/README.md) | `template-management` | Редактор компонентов, публикация и поиск шаблонов |
| [DocumentGenerator](src/Core/DocumentGenerator/README.md) | `generator` | Заполнение шаблона в чате и сборка DOCX |
| [DocumentReview](src/Core/DocumentReview/README.md) | `reviewer` | Проверка копии документа по запросу |
| [DocumentRecognizer](src/Core/DocumentRecognizer/README.md) | `document-recognizer` | Извлечение полей из входящих заявлений |

Общие библиотеки Python — [клиенты моделей](src/Core/Shared/LLM/README.md), [контракты шаблонов](src/Core/Shared/TemplateContracts/README.md) и [подключение к базе знаний](src/Core/Shared/KnowledgeDatabase/README.md). Для локальных тестов создайте отдельное окружение Python 3.11+ для каждого модуля и выполните команды из его README.

Схемы C4 — [контекст](docs/c4/c4_context.png), [контейнеры](docs/c4/c4_container/c4_container.png), [чат](docs/c4/c4_container/c4_container_chat.png), [каталог](docs/c4/c4_container/c4_container_catalog.png), [распознавание](docs/c4/c4_container/c4_container_recognition.png). Текущий состав служб задаёт [Docker Compose](docker-compose.yml).

## Диагностика

| Симптом | Что проверить |
| --- | --- |
| Интерфейс не открывается | `WEB_PORT`, состояние `web` и `backend`, доступность `app-db` |
| PDF долго ожидает индексации | Завершение `kb-init`, состояние `embeddings`, логи `document-indexer` и [очередь RabbitMQ](http://127.0.0.1:15672/) |
| Чат не завершает ответ | Логи `backend`, `intent-router` и `rag`, доступность API и права ключа на выбранную модель |
| Шаблон не находится | Проверьте, что версия опубликована и доступна для поиска |

```powershell
docker compose logs --tail 100 backend intent-router rag
docker compose logs --tail 100 embeddings document-indexer
```

Для остановки с сохранением контейнеров и данных выполните `docker compose stop`.
