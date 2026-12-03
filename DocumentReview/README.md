# DocumentReview

## 1. Установка и общая конфигурация

Для локального запуска нужен Python 3.11+. Выполните команды в PowerShell из папки `DocumentReview`.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ../llm -e .
$env:VOLGATECH_API_KEY = "<ключ API Волгатеха>"
```

| Переменная | Назначение |
|---|---|
| `VOLGATECH_API_KEY` | Обязательный ключ для обезличивания и повторной проверки |
| `VOLGATECH_BASE_URL` | Адрес API. По умолчанию `https://aiweb.volgatech.net/api` |
| `VOLGATECH_DOCUMENT_MODEL` | Модель для работы с документами. По умолчанию `deepseek-r1:8b` |

Задавайте переменные Волгатеха в окружении до запуска. Оба сценария принимают локальный путь, ссылку `file://` или прямую ссылку HTTP(S) на текстовый DOCX размером до 16 МиБ.

Для запуска тестов установите дополнительные зависимости и выполните `pytest`.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest tests -q
```

Для ручной проверки реальных моделей настройте API Волгатеха и GigaChat. Тесты из `manual_tests` создают вымышленные заявления и отправляют запросы провайдерам.

```powershell
$env:RUN_DOCUMENT_REVIEW_LIVE = "1"
.\.venv\Scripts\python.exe -m pytest manual_tests -q
Remove-Item Env:RUN_DOCUMENT_REVIEW_LIVE
```

## 2. Anonymize - обезличивание документов

Anonymize создаёт обезличенную копию и **возвращает URL для скачивания DOCX**.

1. Python собирает копию из текста документа, таблиц и колонтитулов. Оформление упрощается, исходные метаданные, комментарии, изображения и вложения исключаются.
2. Регулярные выражения находят поддерживаемые форматы подписанных реквизитов. Python подставляет вымышленные значения. Для остальных абзацев DeepSeek предлагает точечные замены.
3. Python проверяет исходные фрагменты и применяет замены к копии. Готовый DOCX хранится в памяти и выдаётся по локальной HTTP-ссылке.

### CLI

```powershell
.\.venv\Scripts\python.exe -m document_review.anonymize_cli "C:\путь\заявление.docx" --ttl 300
```

CLI печатает URL и остаётся запущенным на время действия ссылки. `--ttl` задаёт срок в секундах, по умолчанию 300.

### Python

```python
from document_review.anonymizer import DocumentAnonymizer

with DocumentAnonymizer(ttl_seconds=300) as service:
    url = service.anonymize(r"C:\путь\заявление.docx")
    print(url)
    input("Скачайте файл по ссылке и нажмите Enter")
```

Ссылка доступна на том же компьютере через `127.0.0.1`. По истечении TTL запрос возвращает HTTP 404. При выходе из `with` или вызове `close()` сервер останавливается, копии удаляются из памяти, а все его ссылки становятся недоступны.

## 3. Review - юридическая и бухгалтерская проверка

Review **возвращает текстовый отчёт** с юридическими и бухгалтерскими замечаниями. Обработка идёт в памяти, временные ссылки здесь не используются.

1. Сервис создаёт обезличенную копию с помощью того же алгоритма.
2. Python проверяет, не остались ли в копии исходные телефоны и email. Затем DeepSeek сравнивает абзацы оригинала и копии, проверяя утечки и изменения содержания.
3. После успешной проверки и с явного разрешения сервис передаёт в GigaChat только обезличенный текст. При обнаружении проблемы или неопределённом вердикте отправка блокируется.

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
