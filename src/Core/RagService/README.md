# RagService

[VolgaAsk](../../../README.md) / [Запуск проекта](../../../README.md#запуск)

Сервис ищет подтверждения в базе знаний Волгатеха и формирует ответ с источниками. За индексацию и удаление PDF отвечает [DocumentIndexer](../DocumentIndexer/README.md).

## Как формируется ответ

1. Backend отправляет вопрос и контекст в `POST /chat`. Для уточнений используется поисковая формулировка от [IntentRouter](../IntentRouter/README.md).
2. [Embeddings](../Embeddings/README.md) строит вектор запроса. Сервис выбирает фрагменты из PostgreSQL с pgvector и уточняет порядок результатов моделью `sshalimov04/ru-reranker-edge-150m`.
3. Для документов из основной выдачи сервис ищет связанные поправки по вектору вопроса и векторам найденных фрагментов. Он берёт первые совпадения из каждого списка, затем вторые и так далее, пропуская дубликаты. Повторный вызов реранкера для поправок не требуется.
4. Модель Волгатеха получает вопрос и отобранный контекст. Сервис передаёт ответ потоком SSE. Сведения о документах и страницах позволяют открыть исходный PDF из чата.

Если пользователь спрашивает «В каком документе это написано?», Backend передаёт историю и источники предыдущего ответа. Когда они доступны, [AnswerService](src/processing/answer_service.py) возвращает названия и страницы из этой реплики без повторного поиска.

## Проверка поиска

После запуска проекта и индексации PDF выполните из каталога `src` запрос по содержимому загруженного документа.

```powershell
docker compose exec rag python -m scripts.search "Кто избирает ректора?" --top-k 5
```

## Проверка

Выполните из корня проекта в отдельном окружении Python 3.11+.

```powershell
python -m pip install -e ./src/Core/Shared/Settings -e ./src/Core/Shared/LLM -e ./src/Core/Shared/KnowledgeDatabase -e "./src/Core/RagService[dev]"
python -m pytest -q src/Core/RagService/tests
```

Тесты PostgreSQL требуют отдельной БД в `TEST_KB_DATABASE_URL`. Для поиска по контрольному набору запустите `embeddings`, задайте `$env:EMBEDDINGS_URL = "http://127.0.0.1:8010"` и повторите pytest.

### Оценка качества

[Разметка](tests/data/rag_eval.json) содержит 80 вопросов по восьми PDF. [Снимок фрагментов](tests/data/search_corpus.json.gz) позволяет проверить поиск в памяти без PostgreSQL. После замены PDF обновите снимок и разметку, поскольку проверяются контрольные суммы файлов.

Все команды Docker Compose ниже выполняйте из каталога `src`. Для двух примеров со связанными документами выполните команды при запущенном `embeddings` и собранном образе `rag`.

```powershell
$rag = (Resolve-Path ./Core/RagService).Path
$evalArgs = @('run', '--rm', '--no-deps', '-T', '-v', "${rag}:/eval:ro",
    '-e', 'PYTHONPATH=/eval/src:/app/src', '-e', 'OMP_NUM_THREADS=4', '-e', 'MKL_NUM_THREADS=4',
    'rag', 'python', '/eval/tests/evaluate_rag.py')
docker compose @evalArgs --case U05 --case L01
```

Для всего набора выполните `docker compose @evalArgs`. Отчёт показывает долю вопросов с попаданием, полноту, точность и обратный ранг первого верного фрагмента в первой пятёрке. Для времени поиска и поиска с дополнением контекста выводятся среднее, медиана и 95-й процентиль. В тесте используется точный поиск по векторам в памяти и добавление связанных поправок. Полнотекстовые выдержки из PostgreSQL в замер не входят.

[Исходный замер](tests/data/retrieval_baseline.json) фиксирует выдачу по каждому вопросу до внедрения гибридного поиска. Идентификаторы фрагментов соответствуют порядку загрузки снимка в `FixtureSearch`. При наличии связанных поправок тестовый вызов `expand` повторно кодирует вопрос, поэтому время с поправками не равно задержке чата.

Флаг `--generation` включает внешние вызовы моделей для генерации и оценки ответов по найденным и эталонным фрагментам. Для последовательного запуска добавьте `--jobs 1`.

### Проверка поиска в PostgreSQL

Для отдельного тестового экземпляра базы в контейнере `pgvector` один раз создайте базу и загрузите снимок. Загрузчик использует модели DocumentIndexer, проверяет имя базы и отказывается дописывать данные в непустой корпус.

```powershell
$rag = (Resolve-Path ./Core/RagService).Path
$testArgs = @('run', '--rm', '--no-deps', '-T', '-v', "${rag}:/eval:ro",
    '-e', 'TEST_KB_DATABASE_URL=postgresql+psycopg://rag_service@pgvector:5432/rag_service_test')
docker compose exec -T pgvector createdb -U rag_service rag_service_test
docker compose exec -T pgvector psql -U rag_service -d rag_service_test -c "CREATE EXTENSION vector"
docker compose @testArgs document-indexer python /eval/tests/load_postgres_corpus.py
```

Повторные замеры выполняйте с теми же `$testArgs` при запущенном `embeddings`.

```powershell
docker compose @testArgs -e PYTHONPATH=/eval/src:/app/src -e OMP_NUM_THREADS=4 -e MKL_NUM_THREADS=4 -e OPENBLAS_NUM_THREADS=1 -e 'PGOPTIONS=-c default_transaction_read_only=on' rag python /eval/tests/evaluate_postgres.py
```

[Исходный замер](tests/data/retrieval_postgres.json) и [замер без реранкинга поправок](tests/data/retrieval_vector_amendments.json) получены через тот же метод поиска, что и в чате. Поле `top5` относится к пяти фрагментам после реранкинга, `expanded_recall` учитывает поправки. Поле `context_id_recall` дополнительно учитывает идентификаторы источников коротких полнотекстовых выдержек. Совпадение идентификатора не гарантирует, что в выдержку попал сам ответ.

### Сравнение пяти методов

Используйте загруженную тестовую базу и переменную `$testArgs` из предыдущего раздела.

```powershell
docker compose @testArgs -e PYTHONPATH=/eval/src:/app/src -e OMP_NUM_THREADS=4 -e MKL_NUM_THREADS=4 -e OPENBLAS_NUM_THREADS=1 -e 'PGOPTIONS=-c default_transaction_read_only=on' rag python /eval/tests/compare_retrieval.py
```

[Результаты](tests/data/retrieval_comparison.json) содержат выдачу и метрики по каждому вопросу. BM25 вычисляется отдельно в Python по текстам из PostgreSQL. Для BM25, векторного поиска и реранжирования учитываются первые пять результатов. Для сравнения при равном объёме из реранжированной двадцатки берётся столько же фрагментов, сколько получилось после добавления поправок к первой пятёрке. Короткие выдержки и генерация ответов исключены. Полное совпадение означает, что найдены все размеченные фрагменты вопроса.

### Эксперимент с гибридным поиском

Для методов 6–8 добавьте `--hybrid` после `/eval/tests/compare_retrieval.py` в предыдущей команде. [Результаты](tests/data/retrieval_hybrid.json) содержат списки кандидатов и метрики. BM25 и векторный поиск отдают по 20 фрагментов. Для каждого идентификатора складываются значения `1 / (60 + позиция)` из списков, в которых он присутствует. Позиции начинаются с единицы. При равенстве оценок приоритет имеет порядок первого появления, начиная с векторного списка.

Метод 6 берёт первую пятёрку RRF. Метод 7 повторно ранжирует первые 20 результатов RRF и оставляет пять. Метод 8 дополняет их связанными поправками. Получение коротких выдержек и генерация ответов отключены во всех восьми вариантах.
