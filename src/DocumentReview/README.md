# DocumentReview

## Установка и конфигурация

Для локального запуска нужен Python 3.11+. Выполните команды в PowerShell из папки `DocumentReview`.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --config-settings editable_mode=strict -e ../llm -e .
$env:VOLGATECH_API_KEY = "<ключ API Волгатеха>"
```

| Переменная | Назначение |
|---|---|
| `VOLGATECH_API_KEY` | Обязательный ключ для обезличивания и повторной проверки |
| `VOLGATECH_BASE_URL` | Адрес API. По умолчанию `https://aiweb.volgatech.net/api` |
| `VOLGATECH_DOCUMENT_MODEL` | Модель для работы с документами |

Задавайте переменные Волгатеха в окружении до запуска. CLI принимает локальный путь, ссылку `file://` или прямую ссылку HTTP(S) на текстовый DOCX размером до 16 МиБ.

В VS Code для папки `DocumentReview` выберите интерпретатор `.venv\Scripts\python.exe`. Режим `editable_mode=strict` позволяет Pylance найти пакеты `document_review` и `llm` после переноса исходников в плоский `src`.

Для запуска тестов установите дополнительные зависимости и выполните `pytest`.

```powershell
.\.venv\Scripts\python.exe -m pip install --config-settings editable_mode=strict -e ".[test]"
.\.venv\Scripts\python.exe -m pytest tests -q
```

Для ручной проверки реальных моделей настройте API Волгатеха и GigaChat. Тесты из `manual_tests` создают вымышленные заявления и отправляют запросы провайдерам.

```powershell
$env:RUN_DOCUMENT_REVIEW_LIVE = "1"
.\.venv\Scripts\python.exe -m pytest manual_tests -q
Remove-Item Env:RUN_DOCUMENT_REVIEW_LIVE
```

## Юридическая и бухгалтерская проверка

DocumentReview возвращает текстовый отчёт. Оригинальный DOCX сохраняется в исходном виде, а обезличенный текст хранится только в оперативной памяти.

1. Генератор отмечает в DOCX значения компонентов при подстановке. Reviewer один раз извлекает абзацы, границы компонентов и ячеек таблиц и по подписи и формату поля заменяет ФИО, ИНН, телефон, email и паспортные реквизиты. DeepSeek ищет личные данные в оставшемся тексте, включая свободные поля и текст самого бланка. Для документов без разметки используются подписанные реквизиты и модель.
2. Python ищет сохранившиеся исходные телефоны и email. Затем DeepSeek сравнивает оригинал и копию, проверяя утечки и изменения содержания.
3. Только после успешной проверки и с явного разрешения сервис передаёт в GigaChat обезличенный текст. При обнаружении проблемы или неопределённом вердикте отправка блокируется.

### Структура кода

- `document_review_service.py` — порядок проверки и вызов GigaChat.
- `docx_input/` — загрузка DOCX и извлечение текста с разметкой компонентов.
- `anonymization/` — подбор и применение замен, проверка результата.
- `instructions/` — инструкции для обезличивания, повторной проверки и внешнего анализа.

### Настройка GigaChat

Задайте переменные в окружении или в `.env` текущего рабочего каталога. Значения из окружения имеют приоритет.

| Переменная | Назначение |
|---|---|
| `GIGACHAT_CREDENTIALS` | Обязательный ключ авторизации GigaChat для внешнего анализа |
| `GIGACHAT_SCOPE` | Тип доступа. По умолчанию `GIGACHAT_API_PERS` |
| `GIGACHAT_MODEL` | Модель анализа. По умолчанию `GigaChat` |
| `GIGACHAT_CA_BUNDLE` | Необязательный путь к доверенным сертификатам в формате PEM |

### CLI

```powershell
.\.venv\Scripts\python.exe -m document_review.cli "C:\путь\заявление.docx"
.\.venv\Scripts\python.exe -m document_review.cli "C:\путь\заявление.docx" --allow-external
```

Без `--allow-external` CLI проверяет качество обезличивания и печатает JSON с полями `safe` и `verdict`. Флаг разрешает отправить проверенный текст этого документа в GigaChat и выводит текстовый отчёт.

### Python

```python
from document_review import DocumentReviewService

service = DocumentReviewService()
source = r"C:\путь\заявление.docx"

# Проверка обезличивания без вызова GigaChat
result = service.check(source)
print(result.verdict)

# Полный цикл с разрешением внешней отправки
report = service.review(source, allow_external=True)
print(report)
```

Вызов `review()` выполняет полный цикл самостоятельно. Промпт запрашивает до 100 слов в разделах «Ошибки» и «Исправления» или фразу «По проверяемой части документа замечаний нет».
