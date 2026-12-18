# <img src="../Frontend/src/assets/favicon.png" width="32" alt=""> IntentRouter

[VolgaAsk](../../README.md) · [Запуск проекта](../../README.md#запуск)

Сервис определяет, хочет ли пользователь получить ответ, оформить документ или продолжить заполнение. Состояние диалога хранит [Backend](../Backend/README.md).

## Контракт

Внутренний `POST /intent` принимает вопрос, режим и контекст. Например, для уточнения источника нужен предыдущий ответ.

```json
{
  "question": "В каком документе это написано?",
  "mode": "auto",
  "history": [
    {"question": "Как получить отлично по РИТМ?", "answer": "Необходимо набрать 90 баллов."}
  ]
}
```

Поле `action` задаёт действие, `topic` и `kind` уточняют тему и тип запроса, `search_query` передаёт формулировку для поиска, `reply` содержит ответ для диалогового перехода. Для продолжения заполнения передаются `document_state` и `routing_question`.

Устаревший выбор может вернуть `409`. При некорректном ответе модели проверьте логи `intent-router` и параметры `VOLGATECH_BASE_URL`, `VOLGATECH_MODEL`, `VOLGATECH_API_KEY`.

## Проверка

Выполните из корня проекта в отдельном окружении Python 3.11+.

```powershell
python -m pip install -e ./src/llm -e "./src/IntentRouter[test]"
python -m pytest -q src/IntentRouter/tests
```

Для отдельного запуска задайте переменные API в окружении и выполните `python -m uvicorn intent_router.runtime:app --port 8001`. Тесты с реальной моделью включаются через `INTENT_TEST_VOLGATECH=1`.
