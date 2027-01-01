# KnowledgeDatabase

[VolgaAsk](../../../../README.md) / [Запуск проекта](../../../README.md)

Общая библиотека подключения [DocumentActualizer](../../DocumentActualizer/README.md), [DocumentIndexer](../../DocumentIndexer/README.md) и [RagService](../../RagService/README.md) к PostgreSQL с pgvector. Схему базы знаний при запуске подготавливает DocumentIndexer. Учётные записи и чаты хранятся отдельно в `app-db`.

## Подключение из Python

Установите библиотеку из корня проекта в окружение потребителя.

```powershell
python -m pip install -e ./src/Core/Shared/Settings -e ./src/Core/Shared/KnowledgeDatabase
$env:DATABASE_URL = "postgresql+psycopg://rag_service@127.0.0.1:5432/rag_service"
```

В примере используется опубликованный локальный порт `pgvector`. Задайте `PGPASSWORD` в окружении процесса значением `RAG_DB_PASSWORD`. В сети Compose адресом БД служит `pgvector`.

[Функция `create_db_engine`](knowledge_database.py) принимает адрес явно или читает `DATABASE_URL`. Тайм-аут подключения составляет пять секунд. При выдаче соединения из пула SQLAlchemy проверяет его доступность.

## Проверка

Для проверки подключения выполните в Python при запущенном PostgreSQL.

```python
from knowledge_database import create_db_engine

engine = create_db_engine()
with engine.connect() as connection:
    print(connection.dialect.name)
engine.dispose()
```

Ожидаемый вывод — `postgresql`. Проверки работы с индексом находятся в наборах тестов обоих потребителей.
