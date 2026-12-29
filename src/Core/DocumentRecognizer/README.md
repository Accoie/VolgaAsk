# DocumentRecognizer

[VolgaAsk](../../../README.md) / [Запуск проекта](../../../README.md#запуск)

Сервис извлекает значения полей из уже заполненного заявления. Сотрудник сравнивает предложенные значения с оригиналом и подтверждает результат в [интерфейсе](../../Frontend/README.md).

## Поддерживаемые источники

| Вход | Как извлекается текст |
| --- | --- |
| JPEG, PNG до 24 мегапикселей | Локальное распознавание RapidOCR на CPU |
| PDF до 20 страниц | Чтение текстового слоя и OCR для страниц без пригодного текста |
| DOCX | Чтение абзацев и таблиц |
| TXT или вставленный текст | Обработка текста без OCR |

Ограничение размера файла — 12 МиБ, для текстового ввода — 60 000 символов.

## Обработка заявления

1. Интерфейс отправляет исходник в Backend по `POST /api/recognition`. Backend передаёт его в `POST /recognize` сервиса распознавания.
2. [DocumentRecognizer](src/document_recognizer.py) извлекает текст, выбирает опубликованную редакцию из [TemplateManagement](../TemplateManagement/README.md) и заполняет её поля. Для OCR используется локальная модель из `OCR_MODEL_PATH`. При извлечении полей текст заявления, включая возможные персональные данные, передаётся модели `VOLGATECH_RECOGNITION_MODEL` через API Волгатеха.
3. Если сотрудник выбирает другой шаблон, `POST /extract` повторно использует полученный текст. Сотрудник сверяет значения с оригиналом, исправляет их и запускает проверку по правилам полей через `POST /validate`.
4. При сохранении [клиент](../../Frontend/src/recognition/recognitionApi.ts) передаёт файл, текст и значения полей в `PUT /api/recognition/{id}/source`. Backend сохраняет заявление в архиве. Из карточки можно открыть оригинал.

## Проверка

Выполните из корня проекта в отдельном окружении Python 3.11+.

```powershell
python -m pip install -e ./src/Core/Shared/Settings -e ./src/Core/Shared/LLM -e ./src/Core/Shared/TemplateContracts -e "./src/Core/DocumentRecognizer[test]"
python -m pytest -q src/Core/DocumentRecognizer/tests
```

Проверки с реальной моделью включаются через `RUN_RECOGNIZER_LIVE=1`.
