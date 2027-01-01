# ChatService

[Backend](../../Backend/README.md) вызывает внутренний `POST /chat` для действия `chat` после классификации в [IntentRouter](../IntentRouter/README.md). Запрос содержит вопрос и историю. Описание функций VolgaAsk и прав разных ролей входит в системный промпт ChatService.

История передаётся модели парами сообщений с ролями `user` и `assistant`. Последнее сообщение содержит текущий вопрос. Название модели берётся из настроек провайдера Волгатеха. Сервис не читает базу знаний и не изменяет черновик.

После завершения потока от модели сервис возвращает ответ одной JSON-строкой. При пустом ответе возвращается HTTP 502, при сбое провайдера — HTTP 503. Незавершённый ответ в историю не попадает.

## Проверка из корня проекта

```powershell
python -m pip install -e ./src/Core/Shared/Settings -e ./src/Core/Shared/LLM -e "./src/Core/ChatService[test]"
python -m pytest -q src/Core/ChatService/tests
```
