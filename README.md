# VolgaAsk

[![CI](https://github.com/Accoie/VolgaAsk/actions/workflows/ci.yml/badge.svg)](https://github.com/Accoie/VolgaAsk/actions/workflows/ci.yml)

VolgaAsk помогает студентам Волгатеха найти ответ в университетских документах и оформить заявление. Сотрудники управляют базой знаний, публикуют шаблоны и сверяют распознанные заявления с оригиналами.

[Как работает система](#как-работает-система) / [Запуск](#запуск) / [Первый вход](#первый-вход) / [Модули](#модули) / [План развития](ROADMAP.md)

## Как работает система

Браузер загружает интерфейс из [nginx](src/Nginx/README.md). Запросы к `/api` и `/swagger` nginx передаёт в [Backend](src/Backend/README.md). Backend проверяет права пользователя, загружает историю чата и выбирает следующий шаг. Сервисы Core отвечают за отдельные задачи.

| Сценарий | Как проходит запрос |
| --- | --- |
| Вопрос об учёбе | [IntentRouter](src/Core/IntentRouter/README.md) определяет цель вопроса. [RagService](src/Core/RagService/README.md) ищет фрагменты PDF и передаёт ответ по частям. Из чата можно открыть страницу источника. |
| Оформление документа | [DocumentGenerator](src/Core/DocumentGenerator/README.md) выбирает опубликованный шаблон. Backend подставляет доступные данные профиля. Генератор запрашивает недостающие поля и собирает DOCX. |
| Обработка входящего заявления | [DocumentRecognizer](src/Core/DocumentRecognizer/README.md) извлекает значения из загруженного файла. Сотрудник сверяет их с оригиналом и сохраняет заявление в архив. |

**Откуда берутся документы.** Для справочных ответов сотрудник добавляет PDF в базу знаний. Поиск становится доступен после индексации. Для создания и распознавания заявлений сотрудник отдельно публикует шаблон с полями в [редакторе](src/Core/TemplateManagement/README.md).

## Запуск

Понадобятся Docker с поддержкой Linux-контейнеров, современный Docker Compose v2 с поддержкой `include`, доступ к реестрам образов, моделям и API Волгатеха. Начните в корне репозитория. После перехода в `src` выполняйте все команды Docker Compose из этого каталога.

### 1. Настройте окружение

При обновлении со старой версии перенесите корневой `.env` в `src/.env` до создания файла из образца. Каталог `storage` остаётся в корне репозитория.

```powershell
Set-Location src
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Заполните обязательные поля [образца](src/.env.example) в локальном `src/.env`. Секреты храните вне Git.

Сервисы подключают только нужные им группы настроек через `env_file`. В [rabbitmq.env](src/env/rabbitmq.env) и [volgatech.env](src/env/volgatech.env) хранятся ссылки на переменные из `src/.env`. Вводить значения в этих двух файлах не нужно. Например, `RABBITMQ_USER` из `src/.env` передаётся в контейнер как `RABBITMQ__USER`. В Backend это свойство `RabbitMqOptions.User`, а в Python — `RabbitMQOptions.user`.

| Переменные | Что указать |
| --- | --- |
| `WEB_PORT` | Свободный порт интерфейса, например `8080` |
| `APP_DB_PASSWORD`, `RAG_DB_PASSWORD` | Отдельные пароли для основной БД и базы знаний |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | Логин и пароль брокера задач |
| `ADMIN_LOGIN`, `ADMIN_NAME`, `ADMIN_PASSWORD` | Логин, имя и пароль первого администратора |
| `VOLGATECH_BASE_URL`, `VOLGATECH_API_KEY` | Адрес API Волгатеха и выданный ключ |
| `VOLGATECH_MODEL` | Модель для чата, маршрутизации, заполнения документов и обезличивания перед внешней проверкой |
| `VOLGATECH_DOCUMENT_MODEL`, `VOLGATECH_RECOGNITION_MODEL` | Модели для оценки читаемости PDF и извлечения полей заявлений соответственно |
| `VOLGAASK_VOLUME_PREFIX`, `VOLGAASK_EXTERNAL_VOLUMES` | Для новой установки, например, `volgaask` и `false`. Значение `true` предполагает заранее созданные внешние тома |

Перед обновлением сделайте резервную копию обеих БД и каталога `storage`. Сохраните имена томов и пароли БД.

### 2. Запустите сервисы

```powershell
docker compose config --quiet
docker compose up -d --build
```

Чат использует API Волгатеха. При первом запуске загрузка моделей может занять время.

### 3. Проверьте запуск

```powershell
docker compose ps -a
docker compose logs --tail 80 nginx backend kb-init
```

Для одноразовой задачи `kb-init` статус `Exited (0)` означает успех. Откройте [интерфейс](http://127.0.0.1:8080/) на порту `WEB_PORT`. После входа описание API доступно по пути `/swagger`.

Для остановки с сохранением данных выполните `docker compose stop`.

### Публикация через tuna в Docker

Сначала запустите VolgaAsk. Основной проект создаёт сеть `volgaask_publication`, в которую из приложения входит только Nginx.

Для публикации скопируйте `src/Tuna/.env.example` в `src/Tuna/.env`. Укажите [ключ tuna](https://my.tuna.am/api_keys?lang=ru) с правом запуска туннелей в `TUNA_API_KEY` и имя закреплённого поддомена без доменной зоны в `TUNA_SUBDOMAIN`.

Из папки `src/Tuna` выполните `docker compose up -d`. Адрес появится в `docker compose logs tuna`. После запуска Docker туннель восстановится автоматически. Для запуска при входе в Windows включите автозапуск Docker Desktop.

Команда `docker compose down` в `src/Tuna` закрывает публикацию. Сайт остаётся доступным локально. Сборка и запуск из `src` не управляют туннелем.

Публичный адрес открывает разделы согласно ролям VolgaAsk. Swagger закрыт. Используйте тестовые данные и уникальные пароли.

## Первый вход

При первом запуске Backend создаёт администратора по параметрам `ADMIN_LOGIN`, `ADMIN_NAME` и `ADMIN_PASSWORD`. Для этого логин должен быть свободен, а в системе не должно быть активного администратора. Изменение `.env` не меняет пароль существующей записи.

После входа создайте учётные записи в панели администратора. Для ответов с источниками добавьте PDF в базу знаний и дождитесь завершения индексации. Для оформления заявлений опубликуйте [шаблон](src/Core/TemplateManagement/README.md). Готовый DOCX можно скачать сразу или отдельно [проверить в GigaChat](src/Core/DocumentReview/README.md).

## Модули

В `app-db` хранятся учётные записи, профили, чаты и архив заявлений. В PostgreSQL с расширением `pgvector` хранятся каталог документов, поисковый индекс и данные шаблонов. Через RabbitMQ Backend передаёт фоновые задания на индексацию PDF и проверку готовых DOCX.

| Модуль | Служба Compose | Назначение |
| --- | --- | --- |
| [Nginx](src/Nginx/README.md) | `nginx` | Входная точка на порту `WEB_PORT`, маршрутизация запросов и ограничение частоты входа |
| [Frontend](src/Frontend/README.md) | `frontend` (только сборка) | Сборка интерфейса React для образа nginx |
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

Схемы C4 — [контекст](docs/c4/c4_context.png), [контейнеры](docs/c4/c4_container/c4_container.png), [чат](docs/c4/c4_container/c4_container_chat.png), [каталог](docs/c4/c4_container/c4_container_catalog.png), [распознавание](docs/c4/c4_container/c4_container_recognition.png). Текущий состав служб задаёт [Docker Compose](src/docker-compose.yml).
