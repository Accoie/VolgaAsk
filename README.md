# VolgaAsk

Чат-помощник Волгатеха: отвечает на вопросы по документам университета и помогает оформлять заявления.

## Архитектура C4

- [Контекст системы (C4, уровень 1)](docs/c4/c4_context.png)
- **Контейнеры (C4, уровень 2)**
  - [Chat - чат и генерация документов](docs/c4/c4_container/c4_container_chat.png)
  - [Catalog - управление документами и шаблонами](docs/c4/c4_container/c4_container_catalog.png)
  - [Recognition - распознавание заявлений](docs/c4/c4_container/c4_container_recognition.png)

## Сервисы

| Путь | Назначение |
|---|---|
| `src/Frontend/` | Веб-интерфейс чата, истории и управления документами |
| `src/Backend/` | ASP.NET Core API, учётные записи и чаты |
| `src/IntentRouter/` | Определение намерения по реплике, истории и этапу диалога |
| `src/RagService/` | Поиск по базе знаний и генерация ответов |
| `src/DocumentIndexer/` | Обработка, проверка и индексация PDF |
| `src/KnowledgeDatabase/` | Подключение RAG и индексатора к PostgreSQL. Для запуска без Docker установите `pip install -e ./src/KnowledgeDatabase` и задайте `DATABASE_URL` |
| `src/DocumentActualizer/` | Обновление каталога нормативных PDF |
| [`src/Embeddings/`](src/Embeddings/README.md) | Общий сервис векторизации запросов, документов и шаблонов |
| `src/TemplateManagement/` | Каталог МФЦ, импорт бланков, редактор, компоненты и публикация шаблонов |
| `src/DocumentGenerator/` | Диалоговое заполнение и создание DOCX |
| `src/DocumentReview/` | Проверка и анализ готовых документов |
| `src/DocumentRecognizer/` | Распознавание заявлений из JPEG, PNG, DOCX, PDF и TXT по опубликованным шаблонам |

Сервисы запускаются через Docker Compose из корня репозитория. Корневой `docker-compose.yml` определяет RabbitMQ и подключает конфигурации приложений из `src/`. Очередь `document_processing` обрабатывает индексацию и удаление PDF базы знаний. DocumentReview получает задания из `document_review`, а Backend сохраняет отчёты из `document_review_results`.

## Быстрый запуск

1. Создайте `.env` на основе `.env.example` и заполните все переменные. `WEB_PORT` задаёт внешний порт интерфейса. `VOLGAASK_VOLUME_PREFIX` задаёт префикс имён томов. Укажите в `VOLGAASK_EXTERNAL_VOLUMES` значение `true` для уже созданных внешних томов или `false`, если томами управляет Compose. При обновлении существующей установки используйте префикс её томов.
2. Запустите контейнеры:

   ```powershell
   docker compose up -d --build
   ```

3. Используйте порт из `WEB_PORT`. Чат доступен по адресу `http://localhost:<WEB_PORT>/`, Swagger — по пути `/swagger`.

Для компьютера без NVIDIA можно запустить Compose с CPU-конфигурацией:

```powershell
docker compose -f docker-compose.yml -f compose.cpu.yml up -d --build
```

Список сервисов текущей конфигурации показывает `docker compose config --services`. Шаблонами управляет `template-management`, заявления распознаёт `document-recognizer`. После переименования или удаления сервиса проверьте оставшиеся контейнеры через `docker compose ps -a`. Если все лишние контейнеры проекта устарели, добавьте `--remove-orphans` к команде запуска с полным набором Compose-файлов проекта.

Для первого запуска нужны интернет и свободное место для образов и моделей. Настройки и пароли храните в `.env`, не добавляйте его в Git.

Каталог `storage/` хранит локальные данные приложения и исключён из Git. Базу знаний можно наполнить через интерфейс управления документами. Тестовые PDF для RAG лежат в `src/RagService/tests/data/documents/`.

Определение намерения, ответы RAG и заполнение документов используют API Волгатеха. Укажите ключ `VOLGATECH_API_KEY`, адрес `VOLGATECH_BASE_URL` и модель `VOLGATECH_MODEL`. Для распознавания заявлений задайте `VOLGATECH_RECOGNITION_MODEL`. Имя модели Ollama задаётся через `OLLAMA_MODEL`.

Исходники каждого Python-модуля лежат в его папке `src/`. Общие интерфейсы и провайдеры Волгатеха, Ollama и GigaChat находятся в `src/llm/src/`. Для запуска Python-сервисов вне Docker установите этот пакет в их окружение командой `python -m pip install -e ./src/llm` из корня проекта. Для локального запуска IntentRouter установите пакеты командой `python -m pip install -e ./src/llm -e "./src/IntentRouter[test]" --config-settings editable_mode=strict` и выполните `python -m uvicorn intent_router.runtime:app --port 8001`. В Docker Compose IntentRouter запускается отдельным сервисом `intent-router`.

Backend передаёт IntentRouter реплику, историю и текущий этап диалога через `POST /intent`. По полученному решению Backend отправляет справочный вопрос в RagService или выполняет шаг оформления в DocumentGenerator. Backend хранит черновик, обрабатывает уточнения и сохраняет готовый DOCX. Семантический поиск шаблонов выполняется внутри DocumentGenerator при выборе документа.

DocumentReview использует `qwen3.5:27b` через API Волгатеха для подбора замен в тексте DOCX. В GigaChat передаётся только обезличенный текст с явного разрешения пользователя. DocumentIndexer использует `VOLGATECH_DOCUMENT_MODEL` для оценки качества распознанного текста по выборке. OCR PDF выполняется локально.

## Возможности

- Вход обязателен. Первый администратор создаётся в пустой базе из `ADMIN_LOGIN`, `ADMIN_NAME` и `ADMIN_PASSWORD`.
- Студент работает со своими чатами и документами. Сотрудник также обрабатывает заявления. Администратор создаёт аккаунты, меняет роли и блокирует доступ.
- Только для локального тестирования при работающей `app-db` выполните `docker compose run --rm --no-deps -e ASPNETCORE_ENVIRONMENT=Development backend --seed-university`. У `s000123250` и `demo.employee` общий пароль `aaaaaa123`.
- Сотрудники и администраторы могут добавлять документы и настраивать шаблоны через раздел **Управление документами**.
- Чат помогает заполнить заявление, формирует DOCX и позволяет просмотреть, скачать или доработать документ.

Подробности о сервисах и их настройке описаны в README соответствующих каталогов.

Тесты `src/DocumentActualizer` запускаются из его папки с `src` в `PYTHONPATH`.

```powershell
cd src/DocumentActualizer
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -q
```

Для тестов каталога бланков МФЦ установите TemplateManagement и запустите его набор тестов из корня проекта.

```powershell
python -m pip install -e ./src/llm -e ./src/TemplateContracts -e "./src/TemplateManagement[api,test]" --config-settings editable_mode=strict lxml-stubs
python -m pytest -q src/TemplateManagement/tests
```
