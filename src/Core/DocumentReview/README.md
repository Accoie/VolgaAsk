# DocumentReview

[VolgaAsk](../../../README.md) / [Запуск проекта](../../../README.md#запуск)

Фоновый обработчик проверяет уже созданный DOCX. В чате задача появляется только после нажатия «Проверить формулировки». Скачивание доступно независимо от проверки.

## Путь данных

1. [Backend](../../Backend/README.md) проверяет владельца файла и записывает задание в `document_review_outbox`. Обработчик получает команду из очереди `document_review` и открывает файл из `/storage` в режиме чтения.
2. DocumentReview извлекает из DOCX названия компонентов и значения. Модель Волгатеха по названиям выбирает поля с пояснениями заявителя, затем получает текст бланка с пронумерованными маркерами вместо заполненных значений и отдельно ответы для выбранных полей. Она проверяет стиль, согласование и формат вставки с учётом соседнего текста. Исправления относятся только к значениям полей.
3. Если найдены замечания, GigaChat получает только названия полей и типы ошибок и предлагает рекомендации. Текст ответов и бланк в GigaChat не передаются. Если замечаний нет или подходящих полей не найдено, внешний запрос не выполняется.
4. Обработчик публикует результат в `document_review_results` и подтверждает задание только после подтверждения публикации от RabbitMQ. Backend сохраняет отчёт в сообщении чата. При повторной доставке задания проверка может выполниться повторно.

[Карточка документа](../../Frontend/src/chat/DocumentCard.tsx) запрашивает статус у Backend, пока проверка выполняется. Отчёт отображается отдельно от исходного DOCX.

## Подключение GigaChat

Задайте `VOLGATECH_BASE_URL` и `VOLGATECH_API_KEY` в `src/.env`. В локальном файле `src/Core/DocumentReview/.env` укажите `GIGACHAT_CREDENTIALS`. При необходимости измените `GIGACHAT_SCOPE` (по умолчанию `GIGACHAT_API_PERS`) и `GIGACHAT_MODEL` (по умолчанию `GigaChat`). В Compose путь к сертификатам задаёт `GIGACHAT_CA_BUNDLE`.

Выполните из каталога `src`.

```powershell
docker compose up -d --build reviewer
docker compose logs --tail 80 reviewer
```

Лимит текста для обезличивания — 10 000 символов.

## Проверка

Выполните из корня проекта в отдельном окружении Python 3.11+.

```powershell
python -m pip install -e ./src/Core/Shared/Settings -e ./src/Core/Shared/Messaging -e ./src/Core/Shared/LLM -e ./src/Core/Shared/TemplateContracts -e "./src/Core/DocumentReview[test]"
python -m pytest -q src/Core/DocumentReview/tests
```

Для ручной проверки выполните `python -m document_review.cli .\sample.docx` с настроенным API Волгатеха. Флаг `--allow-external` дополнительно разрешает обращение к GigaChat.
