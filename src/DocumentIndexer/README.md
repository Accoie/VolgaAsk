# DocumentIndexer

Воркер формирует поисковый индекс из PDF. Он скачивает документы из каталога, проверяет текст, запускает локальное OCR при необходимости и записывает фрагменты в PostgreSQL. RagService читает таблицу `chunks` и строит запросы той же моделью `deepvk/USER2-base`. Формат индекса включает векторы размерности 768.

## Запуск через Docker

Из корня VolgaAsk:

```powershell
docker compose build kb-init
docker compose up -d document-indexer
```

`kb-init` создаёт схему и каталоги хранения. PDF попадает в очередь, когда сотрудник добавляет его в базу знаний. Воркер использует тот же образ, PostgreSQL с pgvector и DeepSeek на API Волгатеха для проверки выборки текста. Образ можно собрать командой `docker compose build kb-init`.

## Локальное окружение Python

Из папки `DocumentIndexer`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -e ../llm -e .
```

В VS Code выберите `DocumentIndexer/.venv/Scripts/python.exe` через **Python: Select Interpreter**. Для запуска воркера на хосте задайте `DATABASE_URL`, `KB_DSN`, `PGPASSWORD` и `VOLGATECH_API_KEY`, затем выполните `python src/worker.py init` и `python src/worker.py` в этом окружении. Для сканов на хосте также нужны OCRmyPDF и русский Tesseract. В Docker они установлены в образе.
