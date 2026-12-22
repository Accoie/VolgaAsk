# RagService

[VolgaAsk](../../../README.md) / [Запуск проекта](../../../README.md#запуск)

Сервис ищет подтверждения в базе знаний Волгатеха и формирует ответ с источниками. За индексацию и удаление PDF отвечает [DocumentIndexer](../DocumentIndexer/README.md).

## Как формируется ответ

1. Backend отправляет вопрос и контекст в `POST /chat`. Для уточнений используется поисковая формулировка от [IntentRouter](../IntentRouter/README.md).
2. [Embeddings](../Embeddings/README.md) строит вектор запроса. Сервис выбирает фрагменты из PostgreSQL с pgvector и уточняет порядок результатов моделью `sshalimov04/ru-reranker-edge-150m`.
3. Модель Волгатеха получает вопрос и отобранный контекст. Сервис передаёт ответ потоком SSE. Сведения о документах и страницах позволяют открыть исходный PDF из чата.

Если пользователь спрашивает «В каком документе это написано?», Backend передаёт историю и источники предыдущего ответа. Когда они доступны, [AnswerService](src/processing/answer_service.py) возвращает названия и страницы из этой реплики без повторного поиска.

## Проверка поиска

После запуска проекта и индексации PDF выполните из корня репозитория запрос по содержимому загруженного документа.

```powershell
docker compose exec rag python -m scripts.search "Кто избирает ректора?" --top-k 5
```

## Проверка

Выполните из корня проекта в отдельном окружении Python 3.11+.

```powershell
python -m pip install -e ./src/Core/Shared/LLM -e ./src/Core/Shared/KnowledgeDatabase -e "./src/Core/RagService[dev]"
python -m pytest -q src/Core/RagService/tests
```

Тесты PostgreSQL требуют отдельной БД в `TEST_KB_DATABASE_URL`. Для поиска по контрольному набору запустите `embeddings`, задайте `$env:EMBEDDINGS_URL = "http://127.0.0.1:8010"` и повторите pytest.

### Оценка качества

[Разметка](tests/data/rag_eval.json) содержит 25 вопросов по пяти PDF. [Снимок фрагментов](tests/data/search_corpus.json.gz) позволяет проверить поиск в памяти без PostgreSQL. После замены PDF обновите снимок и разметку, поскольку проверяются контрольные суммы файлов.

Для двух примеров со связанными документами выполните команды при запущенном `embeddings` и собранном образе `rag`.

```powershell
$rag = (Resolve-Path ./src/Core/RagService).Path
$evalArgs = @('run', '--rm', '--no-deps', '-T', '-v', "${rag}:/eval:ro",
    '-e', 'PYTHONPATH=/eval/src:/app/src', '-e', 'OMP_NUM_THREADS=4', '-e', 'MKL_NUM_THREADS=4',
    'rag', 'python', '/eval/tests/evaluate_rag.py')
docker compose @evalArgs --case U05 --case L01
```

Для всего набора выполните `docker compose @evalArgs`. Отчёт показывает долю вопросов с попаданием, полноту, точность и обратный ранг первого верного фрагмента в первой пятёрке.

Флаг `--generation` включает внешние вызовы моделей для генерации и оценки ответов по найденным и эталонным фрагментам. Для последовательного запуска добавьте `--jobs 1`.
