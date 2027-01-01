# DocumentActualizer

[VolgaAsk](../../../README.md) / [Запуск проекта](../../README.md)

Каждые пять минут служба `document-actualizer` проверяет [раздел документов Волгатеха](https://www.volgatech.net/about_the_university/documents/). Результат виден сотруднику на вкладке «С портала». Чтобы PDF появился в ответах чата, сотрудник выбирает его для добавления в базу знаний.

## Как обновляется каталог

- Каталог формируется по ссылкам из HTML. Новый адрес считается отдельной записью. Предпросмотр загружает PDF в память по запросу сотрудника.
- Кнопка «Проверить портал» обновляет список ссылок сразу. В течение 15 секунд повторные запросы используют результат последней проверки.
- Раз в час для уже добавленных документов служба отправляет GET с `If-None-Match`, если сохранён ETag. При ответе `304` проверка заканчивается. При `200` служба вычисляет SHA-256 потока и запоминает новый ETag.
- Если SHA-256 отличается от опубликованной версии, в базе знаний появляется кнопка «Обновить». Сотрудник может открыть новую версию до замены.
- Записи хранятся в `kb_catalog_document`, сведения о синхронизации в `kb_catalog_sync`. Пустая выдача не очищает каталог.

По команде «Добавить» или «Обновить» [DocumentActualizer](src/api.py) сохраняет выбранный PDF в `storage/kb/uploads`. При обновлении он проверяет, что на портале по-прежнему предложенная редакция. Если файл снова изменился, сервис сразу сохраняет актуальные SHA-256 и ETag, удаляет временный файл и возвращает 409. Карточка обновляется без ожидания следующего обхода. При совпадении версии Backend ставит документ в очередь. [Индексатор](../DocumentIndexer/README.md) заменяет прежнюю версию только после успешной обработки и переносит связи с другими документами.

## Запуск и проверка

[DocumentIndexer](../DocumentIndexer/README.md) подготавливает БД при запуске. DocumentActualizer ждёт готовности схемы. Служба получает параметры подключения из [конфигурации Compose](docker-compose.yml).

Выполните из каталога `src`.

```powershell
docker compose up -d --build document-actualizer
docker compose logs --tail 80 document-actualizer
```

Для локальных тестов в PowerShell из корня проекта установите зависимости в отдельное окружение Python.

```powershell
python -m pip install fastapi requests beautifulsoup4 -e ./src/Core/Shared/Settings -e ./src/Core/Shared/KnowledgeDatabase
$previousPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "src/Core/DocumentActualizer/src"
    python -m unittest discover -s src/Core/DocumentActualizer/tests -q
} finally {
    $env:PYTHONPATH = $previousPath
}
```

Тесты проверяют обработку ссылок и сохранение каталога без обращения к рабочему порталу.
