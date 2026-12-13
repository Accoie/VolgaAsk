# Общая модель эмбеддингов

Из корня проекта выполните `docker compose up -d --build --wait embeddings`. Сервис загружает одну CPU-копию `deepvk/USER2-base` из `storage/models/deepvk--USER2-base`. При первом запуске без локальной модели требуется доступ к Hugging Face. Запускайте один процесс Uvicorn, чтобы не дублировать веса.

В Compose клиенты используют `EMBEDDINGS_URL=http://embeddings:8000`. Для локальных Python-процессов значение по умолчанию — `http://127.0.0.1:8010`. Установите общий клиент командой `python -m pip install -e ./src/llm`.

`GET /health` доступен после загрузки модели. `POST /encode` принимает JSON вида `{"texts":["Отпуск"],"prompt":"search_query"}` и возвращает массив векторов размерности 768. Для названий шаблонов и фрагментов документов используйте `search_document`. Максимальный пакет — 32 текста.

Общий Dockerfile собирает цели `embeddings`, `rag` и `indexer` с одним слоем CPU PyTorch. Выполните `docker compose build embeddings rag kb-init`. RAG использует собственный CrossEncoder для ранжирования, индексатор использует Docling.

Для контрактных тестов перейдите в `src/Embeddings` и выполните `../RagService/.venv/Scripts/python.exe -m pytest -q tests` в окружении RAG с установленными pytest и llm.
