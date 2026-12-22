# DocumentReview

[VolgaAsk](../../../README.md) / [Запуск проекта](../../../README.md#запуск)

Фоновый обработчик проверяет уже созданный DOCX. В чате задача появляется только после нажатия «Проверить в GigaChat». Скачивание доступно независимо от проверки.

## Путь данных

1. [Backend](../../Backend/README.md) проверяет владельца файла и записывает задание в `document_review_outbox`. Обработчик получает команду из очереди `document_review` и открывает файл из `/storage` в режиме чтения.
2. Обработчик заменяет размеченные значения полей локально. Для поиска замен в свободном тексте он обращается к модели `VOLGATECH_ANONYMIZATION_MODEL` (по умолчанию используется `VOLGATECH_MODEL`) через API Волгатеха.
3. Перед отправкой в GigaChat сервис проверяет полученные замены и остаточные данные. В свободном тексте могут остаться персональные данные. Для внешней проверки требуется явное `allow_external=true`. Если подготовка копии не прошла проверку, отправка блокируется.
4. Обработчик сохраняет отчёт в журнале SQLite на томе `review_results`, публикует результат в `document_review_results` и подтверждает получение задания. Backend показывает отчёт у файла. При повторной доставке команды используется сохранённый результат. Подтверждённые записи очищаются при обработке новых команд через сутки после публикации.

[Карточка документа](../../Frontend/src/chat/DocumentCard.tsx) запрашивает статус у Backend, пока проверка выполняется. Отчёт отображается отдельно от исходного DOCX.

## Подключение GigaChat

Задайте `VOLGATECH_BASE_URL` и `VOLGATECH_API_KEY` в корневом `.env`. В локальном файле `src/Core/DocumentReview/.env` укажите `GIGACHAT_CREDENTIALS`. При необходимости измените `GIGACHAT_SCOPE` (по умолчанию `GIGACHAT_API_PERS`) и `GIGACHAT_MODEL` (по умолчанию `GigaChat`). В Compose путь к сертификатам задаёт `GIGACHAT_CA_BUNDLE`.

```powershell
docker compose up -d --build reviewer
docker compose logs --tail 80 reviewer
```

Лимит текста для обезличивания — 10 000 символов.

## Проверка

Выполните из корня проекта в отдельном окружении Python 3.11+.

```powershell
python -m pip install -e ./src/Core/Shared/LLM -e ./src/Core/Shared/TemplateContracts -e "./src/Core/DocumentReview[test]"
python -m pytest -q src/Core/DocumentReview/tests
```

Для ручной проверки выполните `python -m document_review.cli .\sample.docx` с настроенным API Волгатеха. Флаг `--allow-external` дополнительно разрешает обращение к GigaChat.
