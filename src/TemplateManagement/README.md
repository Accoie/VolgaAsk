# TemplateManagement

Сервис ведёт каталог бланков МФЦ Волгатеха и управляет шаблонами от импорта до публикации. Он принимает DOCX и PDF, хранит исходники, готовит редактируемую копию, управляет компонентами и выдаёт DOCX для предпросмотра в браузере.

Backend направляет запросы `/api/templates` в TemplateManagement. IntentRouter читает опубликованный каталог через `GET /templates/published`. DocumentGenerator и DocumentRecognizer используют общий Python-пакет для чтения каталога и проверки полей. Генератор также использует операции с DOCX из этого пакета.

При запуске TemplateManagement создаёт таблицы каталога. Для запуска вне Docker задайте `TEMPLATE_DSN` и `TEMPLATE_STORAGE_ROOT`. DocumentGenerator должен использовать ту же БД и каталог файлов. Существующие установки продолжают использовать текущую схему БД и каталог `storage/templates/`.

Из корня репозитория запустите сервис командой `docker compose up -d --build template-management`. Для локальной проверки установите пакет и запустите тесты.

```powershell
python -m pip install -e "./src/TemplateManagement[api,test]" --config-settings editable_mode=strict
python -m pytest -q src/TemplateManagement/tests
```
