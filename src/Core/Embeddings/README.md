# Embeddings

[VolgaAsk](../../../README.md) / [Запуск проекта](../../README.md)

Один экземпляр `deepvk/USER2-base` на CPU обслуживает [индексацию PDF](../DocumentIndexer/README.md), [поиск ответов](../RagService/README.md) и [каталог шаблонов](../TemplateManagement/README.md). Модель загружается до начала приёма запросов и хранится в `storage/models/deepvk--USER2-base`.

[Клиент](../Shared/LLM/src/embeddings.py) отправляет тексты в `POST /encode` и получает по одному вектору на текст. Индексатор сохраняет векторы фрагментов, а поисковые сервисы сравнивают вектор запроса с векторами фрагментов или названий шаблонов.

## Проверка работающего сервиса

Выполните из каталога `src` с настроенным `src/.env`.

```powershell
docker compose up -d --build --wait embeddings
$base = "http://127.0.0.1:8010"
Invoke-RestMethod "$base/health"
$body = @{ texts = @("Как оформить справку?"); prompt = "search_query" } | ConvertTo-Json
$vectors = Invoke-RestMethod "$base/encode" -Method Post -ContentType "application/json; charset=utf-8" -Body $body
$vectors[0].Count
```

Ожидаемая размерность одного вектора — `768`. Для `POST /encode` передайте от 1 до 32 текстов одного назначения. Для запроса используйте `search_query`, для индексируемых фрагментов и названий шаблонов — `search_document`. Порядок векторов соответствует порядку текстов.

Внутри Compose клиенты используют `EMBEDDINGS_URL=http://embeddings:8000`.

## Тесты без загрузки модели

Выполните из корня репозитория в активном виртуальном окружении Python.

```powershell
python -m pip install uv==0.8.22
uv pip install -e ./src/Core/Shared/Settings -e ./src/Core/Shared/LLM -e "./src/Core/Embeddings[test]"
Push-Location src/Core/Embeddings
try {
    python -m pytest -q tests
} finally {
    Pop-Location
}
```
