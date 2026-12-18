# <img src="../Frontend/src/assets/favicon.png" width="32" alt=""> llm

[VolgaAsk](../../README.md) · [Запуск проекта](../../README.md#запуск)

Общий пакет Python для обращения к языковым моделям и [Embeddings](../Embeddings/README.md). Прикладные сервисы выбирают модель, формируют запрос и решают, какие данные разрешено передавать.

| Модуль | Назначение |
| --- | --- |
| [volgatech.py](src/volgatech.py) | Запросы к API Волгатеха и чтение потока ответа |
| [gigachat.py](src/gigachat.py) | Авторизация и запросы для [проверки документов](../DocumentReview/README.md) |
| [ollama.py](src/ollama.py) | Обращение к модели Ollama |
| [embeddings.py](src/embeddings.py) | Векторизация запросов и документов, проверка размерности результата |
| [conversation.py](src/conversation.py) | Представление диалога |

## Подключение

Установите `python -m pip install -e ./src/llm` из корня проекта в том же окружении, что и вызывающий сервис. Для API Волгатеха задайте `VOLGATECH_BASE_URL` и `VOLGATECH_API_KEY`. Имя модели зависит от задачи и задаётся в сервисе. Для векторизации укажите `EMBEDDINGS_URL`.

## Проверка

Выполните из корня проекта в отдельном окружении Python 3.11+.

```powershell
python -m pip install -e "./src/llm[test]"
python -m pytest -q src/llm/tests
```

Тесты подменяют сетевые ответы и проверяют обработку потока, ошибок и авторизации. Контракт векторов дополнительно проверяется в [тестах Embeddings](../Embeddings/tests/).
