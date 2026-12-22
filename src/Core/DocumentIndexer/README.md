# DocumentIndexer

[VolgaAsk](../../../README.md) · [Запуск проекта](../../../README.md#запуск)

Сервис превращает PDF в поисковые фрагменты с номерами страниц. [RagService](../RagService/README.md) использует этот индекс для ответов и ссылок на оригинал.

## Жизненный цикл PDF

1. Backend размещает исходник в `storage/kb/raw` и отправляет `index_document` в очередь `document_processing`. Документ получает состояние `queued`.
2. Обработчик переводит документ в `indexing`. Для чтения PDF используются Docling и Tesseract. Ограничение — 2000 страниц.
3. Модель `VOLGATECH_DOCUMENT_MODEL` оценивает читаемость по выборке из начала, середины и конца документа. Для этого фрагменты текста передаются в API Волгатеха.
4. Обработчик разбивает текст на фрагменты и передаёт их в [Embeddings](../Embeddings/README.md) пакетами до 32 элементов. После публикации документ получает статус `ready`. При статусе `failed` причину ошибки ищите в журнале обработчика.
5. Для удаления используется команда `delete_document` и промежуточное состояние `deleting`.

## Запуск обработчика

Задача `kb-init` и постоянный обработчик используют один образ. При первом отдельном запуске соберите его до запуска службы.

```powershell
docker compose build kb-init
docker compose up -d rabbitmq document-indexer
docker compose logs --tail 80 kb-init document-indexer
```

При временном сбое обработчик делает до трёх попыток. Некорректные команды и необработанные задания попадают в очередь `document_processing_failed`. Если БД недоступна при записи статуса, сверяйте эту очередь с журналом обработчика.

Если обработка остановилась на `queued`, проверьте доступность RabbitMQ и успешное завершение `kb-init`. Для ошибок OCR проверьте файлы языков `rus`, `eng` и `osd` в каталоге Tesseract.

## Проверка

Выполните из корня проекта в отдельном окружении Python 3.11+.

```powershell
python -m pip install -e ./src/Core/Shared/LLM -e ./src/Core/Shared/KnowledgeDatabase -e "./src/Core/DocumentIndexer[test]"
python -m pytest -q src/Core/DocumentIndexer/tests
```

Для локального OCR установите Tesseract и задайте `TESSDATA_PREFIX` для языковых данных. Интеграционные тесты используют `TEST_KB_DATABASE_URL`. Указывайте только отдельный экземпляр PostgreSQL с pgvector для тестов.
