# DocumentIndexer

Воркер формирует поисковый индекс из локальных PDF. Он проверяет текст, при необходимости запускает локальное OCR и записывает фрагменты в PostgreSQL. RagService читает таблицу `chunks` и строит запросы той же моделью `deepvk/USER2-base`. Формат индекса включает векторы размерности 768.

Дату документа, дату вступления в силу и список изменяемых документов указывает сотрудник при добавлении PDF в базу знаний. Воркер переносит в чанки дату документа и признак поправки по сохранённым связям. RAG использует связи для поиска поправок, а даты и названия берёт из метаданных базы знаний.

## Запуск через Docker

Задайте `RABBITMQ_USER` и `RABBITMQ_PASSWORD` в корневом `.env`. Management UI доступен на [localhost:15672](http://127.0.0.1:15672).

Из корня VolgaAsk:

```powershell
docker compose build kb-init
docker compose up -d rabbitmq document-indexer backend
```

`kb-init` создаёт отсутствующие таблицы PostgreSQL и готовит каталоги хранения. Backend записывает команду в outbox вместе с добавлением документа или запросом на удаление. Фоновый издатель подтверждает публикацию в постоянной очереди `document_processing` и повторяет отправку при сбоях брокера.

Backend сохраняет загруженные сотрудником и скачанные с портала PDF в `storage/kb/raw/` до регистрации. Дубликаты определяются по SHA-256 сохранённого файла. Команда индексации содержит `message_id`, `message_type`, `document_id` и относительный `file_path`. Воркер обрабатывает один PDF за раз и подтверждает доставку после сохранения результата. Ошибка обработки переводит документ в `failed`. Сбой сохранения результата допускает повторную доставку.

Документ со статусом `deleting` сразу исключается из RAG. Воркер удаляет записи, а после коммита удаляет исходный файл.

Перед обновлением с версии, использующей `staging/`, приостановите добавление документов и дождитесь обработки отложенных команд старым воркером. Затем обновите Backend и DocumentIndexer вместе.

Модель эмбеддингов и токенизатор хранятся в общем каталоге `storage/models/` в корне VolgaAsk.

## Локальное окружение Python

Из папки `DocumentIndexer`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install --config-settings editable_mode=strict -e ../llm
.\.venv\Scripts\python.exe -m pip install -e .
```

В VS Code выберите `DocumentIndexer/.venv/Scripts/python.exe` через **Python: Select Interpreter**. Для запуска воркера на хосте задайте `DATABASE_URL`, `PGPASSWORD`, `VOLGATECH_API_KEY`, `RABBITMQ_HOST`, `RABBITMQ_USER` и `RABBITMQ_PASSWORD`. Для брокера на нестандартном порту задайте `RABBITMQ_PORT`. Выполните `python src/worker.py init` и `python src/worker.py` в этом окружении. Для сканов нужны OCRmyPDF и русский Tesseract. В Docker они установлены в образе.

### Тесты

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q
```

Для интеграционных тестов задайте `TEST_KB_DATABASE_URL` с адресом отдельной PostgreSQL с pgvector и `TEST_RABBITMQ_URL` с адресом отдельного тестового брокера. Тесты создают отдельные схемы БД и очищают очередь `document_processing` тестового брокера. Проверка издателя также требует .NET SDK.
