# DocumentIndexer

[VolgaAsk](../../../README.md) / [Запуск проекта](../../README.md)

Сервис превращает PDF в поисковые фрагменты с номерами страниц. [RagService](../RagService/README.md) использует этот индекс для ответов и ссылок на оригинал.

## Жизненный цикл PDF

1. Новые PDF хранятся в `storage/kb/uploads`, ранее добавленные остаются в `storage/kb/raw`. Backend отправляет `index_document` в очередь `document_processing`. Документ получает состояние `queued`.
2. Обработчик переводит документ в `indexing`. Для чтения PDF используются Docling и Tesseract. Ограничение — 2000 страниц.
3. Модель `VOLGATECH_DOCUMENT_MODEL` оценивает читаемость по выборке из начала, середины и конца документа. Для этого фрагменты текста передаются в API Волгатеха.
4. Обработчик разбивает текст на фрагменты и передаёт их в [Embeddings](../Embeddings/README.md) пакетами до 32 элементов. [DocumentIndexer](src/indexer.py) сохраняет текст, векторы и номера страниц в PostgreSQL. После перехода в `ready` документ доступен для поиска.
5. Для удаления используется команда `delete_document` и промежуточное состояние `deleting`.

## Запуск обработчика

При запуске DocumentIndexer подключает расширение `vector`, обновляет старую схему и создаёт недостающие таблицы. После завершения транзакции сервис отмечает готовность схемы во временной файловой системе контейнера. Compose проверяет эту отметку перед запуском зависимых сервисов. При перезапуске контейнера отметка сбрасывается.

Статус `healthy` означает готовность схемы. Обработчик начинает получать задания из RabbitMQ только после успешного ответа `GET /health` от Embeddings.

Выполните из каталога `src`.

```powershell
docker compose up -d --build document-indexer
docker compose logs --tail 80 document-indexer
```

При временном сбое обработчик делает до трёх попыток. Некорректные команды и необработанные задания попадают в очередь `document_processing_failed`.

## Проверка

Выполните из корня проекта в отдельном окружении Python 3.11+.

```powershell
python -m pip install uv==0.8.22
uv pip install -e ./src/Core/Shared/Settings -e ./src/Core/Shared/Messaging -e ./src/Core/Shared/LLM -e ./src/Core/Shared/KnowledgeDatabase -e "./src/Core/DocumentIndexer[test]"
python -m pytest -q src/Core/DocumentIndexer/tests
```

Для локального OCR установите Tesseract и задайте `TESSDATA_PREFIX` для языковых данных. Интеграционные тесты используют `TEST_KB_DATABASE_URL`. Указывайте только отдельный экземпляр PostgreSQL с pgvector для тестов.
