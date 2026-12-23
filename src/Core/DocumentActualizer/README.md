# DocumentActualizer

[VolgaAsk](../../../README.md) / [Запуск проекта](../../../README.md#запуск)

Раз в час служба `document-actualizer` проверяет [раздел документов Волгатеха](https://www.volgatech.net/about_the_university/documents/). Результат виден сотруднику на вкладке «С портала». Чтобы PDF появился в ответах чата, сотрудник выбирает его для добавления в базу знаний.

## Как обновляется каталог

- Обработчик проверяет домен ссылки и перенаправлений, сигнатуру PDF и размер файла до 48 МиБ.
- Для повторного запроса используется ETag. При ответе `304` повторная загрузка содержимого не нужна.
- При изменении адреса совпадение SHA-256 помогает найти прежнюю запись. Неоднозначные совпадения автоматически не объединяются.
- Записи хранятся в `kb_catalog`, сведения о синхронизации — в `kb_sync`. Пустая выдача не очищает каталог.

Изменения в каталоге можно проследить от [запуска синхронизации](src/main.py) до [сопоставления записей](src/catalog_update.py). Синхронизация сохраняет только метаданные. При предпросмотре [DocumentActualizer](src/api.py) отдаёт PDF из памяти. Только по команде «Добавить» он сверяет контрольную сумму и сохраняет выбранный файл в `storage/kb/uploads`. Backend регистрирует документ и ставит задание на [индексацию](../DocumentIndexer/README.md).

## Запуск и проверка

[DocumentIndexer](../DocumentIndexer/README.md) подготавливает БД задачей `kb-init`. Служба получает параметры подключения из [конфигурации Compose](docker-compose.yml).

```powershell
docker compose up -d --build document-actualizer
docker compose logs --tail 80 document-actualizer
```

Для локальных тестов в PowerShell из корня проекта установите зависимости в отдельное окружение Python.

```powershell
python -m pip install requests beautifulsoup4 sqlalchemy "psycopg[binary]"
$previousPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "src/Core/DocumentActualizer/src"
    python -m unittest discover -s src/Core/DocumentActualizer/tests -q
} finally {
    $env:PYTHONPATH = $previousPath
}
```

Тесты проверяют обработку ссылок и сохранение каталога без обращения к рабочему порталу.
