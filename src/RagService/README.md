### `RagService/`

#### `src/`

| Папка | За что отвечает |
|-------|-----------------|
| `configs/` | Пути, имена моделей, параметры БД |
| `processing/` | Эмбеддинг запроса, поиск, ранжирование и генерация |
| `database/` | Подключение к pgvector и модель поискового фрагмента |
| `utils/` | Вспомогательные утилиты |
| `scripts/` | Скрипты для запуска |

#### `tests/`

`test_search.py` проверяет, что нужные фрагменты документов попадают в top-5 по 20 контрольным вопросам; ожидаемые подстроки и вопросы лежат в `tests/data/questions.json`.

#### `data/`

Локальный кеш моделей находится в `data/models/`. Исходный корпус лежит в `../../storage/kb/bootstrap/`. Публикацией и удалением фрагментов занимается отдельный DocumentIndexer.

## Запуск

```bash
# Из корня VolgaAsk
docker compose up -d --build
docker compose exec rag python -m scripts.search "Кто избирает ректора?" --top-k 5
```
## Оценка качества поиска и генерации

Набор `tests/data/rag_eval.json` содержит 25 вопросов по пяти PDF. Исходные копии лежат в `tests/data/documents`, а готовые чанки и эмбеддинги — в `tests/data/search_corpus.json.gz`. Фикстура проверяет SHA-256 копий PDF и сопоставляет ответы с локальными чанками по имени файла, номеру чанка и страницам. После замены PDF обнови снимок чанков и сверь разметку.

Тесты и оценка поиска работают без PostgreSQL. Хранилище в памяти считает косинусную близость и отдаёт связь устава с приказом № 528. Поиск использует реальные модели эмбеддингов и реранкинга из `RagService/data/models`. Полнотекстовые выдержки PostgreSQL в этой оценке отсутствуют. Для запуска pytest из корня проекта в PowerShell:

```powershell
cd src/RagService
.\.venv\Scripts\python.exe -m pip install -e ../llm
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m pytest -q
```

Для полного прогона метрик из папки `RagService` выполни `.\.venv\Scripts\python.exe -X utf8 tests/evaluate_rag.py`. Можно также использовать образ `rag` из корня проекта:

```powershell
$rag = (Resolve-Path .\src\RagService).Path
$evalArgs = @('run', '--rm', '--no-deps', '-T', '-v', "${rag}:/eval:ro",
    '-e', 'PYTHONPATH=/eval/src:/app/src', '-e', 'OMP_NUM_THREADS=4', '-e', 'MKL_NUM_THREADS=4',
    'rag', 'python', '/eval/tests/evaluate_rag.py')
docker compose @evalArgs
docker compose @evalArgs --generation | Set-Content -Encoding utf8 rag-eval.json
```

Для проверки связанных документов добавь `--case U05 --case L01`. Поиск измеряется по Hit Rate@5, Recall@5, Precision@5 и MRR@5. Precision считается относительно размеченных чанков и числа возвращённых результатов. Отдельно отчёт показывает Recall после поиска поправок и наличие приказа в результатах U05 и L01.

С флагом `--generation` Qwen отвечает дважды: по результатам поиска на фикстуре и по эталонным фрагментам. DeepSeek оценивает точность ответа (Answer Accuracy) и его подтверждаемость переданным контекстом (Faithfulness). Генератор и оценщик в pytest замоканы. Отчёт содержит ответы, оценки и медианы времени. Для замера генерации без параллельных запросов используй `--jobs 1`.
