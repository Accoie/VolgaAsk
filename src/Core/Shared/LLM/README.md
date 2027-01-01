# llm

[VolgaAsk](../../../../README.md) / [Запуск проекта](../../../README.md)

Общий пакет Python для обращения к языковым моделям и [Embeddings](../../Embeddings/README.md). Прикладные сервисы выбирают модель, формируют запрос и решают, какие данные разрешено передавать.

| Модуль | Назначение |
| --- | --- |
| [exceptions.py](src/exceptions.py) | Исключения провайдеров Волгатеха и GigaChat |
| [exception_handlers.py](src/exception_handlers.py) | HTTP-статусы и безопасные сообщения об ошибках модели для API и потоковых ответов |
| [http_api.py](src/http_api.py) | Создание приложения FastAPI и подключение обработчиков |
| [volgatech.py](src/volgatech.py) | Запросы к API Волгатеха и чтение потока ответа |
| [gigachat.py](src/gigachat.py) | Авторизация и запросы для [проверки документов](../../DocumentReview/README.md) |
| [embeddings.py](src/embeddings.py) | Векторизация запросов и документов, проверка размерности результата |
| [conversation.py](src/conversation.py) | Представление диалога |

Например, [генератор](../../DocumentGenerator/src/form_filling/template_selector.py) задаёт инструкцию и допустимые идентификаторы шаблонов. Клиент модели отправляет запрос и разбирает JSON. Генератор сверяет выбранный идентификатор со списком кандидатов.

## Подключение

Установите `python -m pip install -e ./src/Core/Shared/Settings -e ./src/Core/Shared/LLM` из корня проекта в том же окружении, что и вызывающий сервис. Для API Волгатеха задайте `VOLGATECH_BASE_URL` и `VOLGATECH_API_KEY`. Имя модели зависит от задачи и задаётся в сервисе. Для векторизации укажите `EMBEDDINGS_URL`.

## Проверка

Выполните из корня проекта в отдельном окружении Python 3.11+.

```powershell
python -m pip install -e ./src/Core/Shared/Settings -e "./src/Core/Shared/LLM[test]"
python -m pytest -q src/Core/Shared/LLM/tests
```

Тесты подменяют сетевые ответы и проверяют обработку потока, ошибок и авторизации. Контракт векторов дополнительно проверяется в [тестах Embeddings](../../Embeddings/tests/).
