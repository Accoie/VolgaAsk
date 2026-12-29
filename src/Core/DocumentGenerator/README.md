# DocumentGenerator

[VolgaAsk](../../../README.md) / [Запуск проекта](../../../README.md#запуск)

Сервис заполняет опубликованный шаблон по ходу диалога и возвращает готовый DOCX в [Backend](../../Backend/README.md).

## От запроса до файла

1. [TemplateManagement](../TemplateManagement/README.md) возвращает кандидатов из опубликованных шаблонов. [TemplateSelector](src/form_filling/template_selector.py) выбирает единственное точное совпадение по названию. В остальных случаях модель выбирает из кандидатов или просит пользователя уточнить запрос.
2. Генератор читает описание полей и возвращает Backend ключи источников в `requestedKeys`. Backend запрашивает значения из профиля владельца чата и продолжает ту же сессию.
3. Генератор по очереди запрашивает недостающие обязательные поля. Для `choice` пользователь может нажать кнопку с вариантом ответа. Между сообщениями Backend хранит выбранную редакцию и уже введённые значения в черновике чата.
4. Когда данных достаточно, [DocumentGenerator](src/document_generator.py) загружает файл выбранной редакции, подставляет значения и возвращает DOCX. [Проверку в GigaChat](../DocumentReview/README.md) пользователь запускает отдельно.

## Внутренний API

`POST /message` принимает `question` и `mode`. Для следующих шагов Backend передаёт `session` и доступные значения `profile`. При выборе из списка Backend передаёт в `selectedTemplateId` идентификатор предложенной редакции шаблона. Режимы `start`, `select`, `continue` и `revise` отвечают за начало, выбор, продолжение и правки. `confirm` поддерживает повторную попытку создания.

Ответ содержит `answer`, `state`, `session` и `file`. Пока файл не готов, `file` равен `null`. У готового файла есть название `title` и содержимое `content` в Base64. Сохранение файла и проверку доступа выполняет Backend.

## Настройка

Служба Compose — `generator`. Для отдельного процесса используйте [образец окружения](.env.example). `TEMPLATE_URL` должен указывать на доступный экземпляр TemplateManagement. При запуске из корня репозитория укажите `TEMPLATE_URL` и `VOLGATECH_BASE_URL` в `src/.env`. При запуске из каталога `src/Core/DocumentGenerator` сервис читает локальный `.env`. Адрес в образце предполагает локальный запуск этой службы на порту 8002.

## Проверка

Выполните из корня проекта в отдельном окружении Python 3.11+.

```powershell
python -m pip install -e ./src/Core/Shared/Settings -e ./src/Core/Shared/LLM -e ./src/Core/Shared/TemplateContracts -e "./src/Core/DocumentGenerator[api,test]"
python -m pytest -q src/Core/DocumentGenerator/tests
```

При `RUN_GENERATOR_LIVE=1` тесты отправляют запросы в API Волгатеха.
